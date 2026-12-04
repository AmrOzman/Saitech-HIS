from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core_infra.config import get_settings
from app.core_infra.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    needs_password_rehash,
    verify_password,
)
from app.modules.accountant.models import CostCenter
from app.modules.core.models import (
    AuditLog,
    Branch,
    HospitalSettings,
    Location,
    Permission,
    RefreshToken,
    Role,
    RolePermission,
    User,
    UserApprovalLevel,
    UserLocation,
    UserRole,
)
from app.modules.core.models import DocumentSequence
from app.modules.core.schemas import (
    BranchCreate,
    HospitalSettingsUpdate,
    LocationCreate,
    RoleCreate,
    TokenPairResponse,
    UserApprovalLevelInput,
    UserCreate,
    UserLocationInput,
    UserUpdate,
)
from app.shared.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. SQLite) to UTC-aware for safe comparisons."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


class AuditService:
    """Append-only system audit trail service."""

    @staticmethod
    async def record(
        session: AsyncSession,
        *,
        actor_user_id: uuid.UUID | None,
        action: str,
        schema_name: str,
        table_name: str,
        record_id: str | uuid.UUID,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            actor_user_id=actor_user_id,
            action=action,
            schema_name=schema_name,
            table_name=table_name,
            record_id=str(record_id),
            old_values=old_values,
            new_values=new_values,
            ip_address=ip_address,
            user_agent=user_agent[:300] if user_agent else None,
        )
        session.add(entry)
        return entry

    @staticmethod
    async def list_logs(
        session: AsyncSession,
        *,
        schema_name: str | None = None,
        table_name: str | None = None,
        actor_user_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditLog], int]:
        stmt = select(AuditLog)
        count_stmt = select(func.count()).select_from(AuditLog)
        if schema_name:
            stmt = stmt.where(AuditLog.schema_name == schema_name)
            count_stmt = count_stmt.where(AuditLog.schema_name == schema_name)
        if table_name:
            stmt = stmt.where(AuditLog.table_name == table_name)
            count_stmt = count_stmt.where(AuditLog.table_name == table_name)
        if actor_user_id:
            stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
            count_stmt = count_stmt.where(AuditLog.actor_user_id == actor_user_id)

        total = int((await session.execute(count_stmt)).scalar_one())
        stmt = stmt.order_by(AuditLog.created_at.desc()).limit(limit).offset(offset)
        rows = list((await session.execute(stmt)).scalars().all())
        return rows, total


class DocumentSequenceService:
    """Thread-safe, gap-safe atomic document sequence generator."""

    @staticmethod
    async def next_number(
        session: AsyncSession,
        *,
        branch_id: uuid.UUID,
        doc_type: str,
        fiscal_year: int = 0,
    ) -> tuple[str, int]:
        """Atomically increment and return `(formatted_document_no, numeric_value)`.

        First generated document after `clean_seed` always gets `1` (e.g. `MRN-000001`).
        """
        stmt = (
            update(DocumentSequence)
            .where(
                DocumentSequence.branch_id == branch_id,
                DocumentSequence.doc_type == doc_type,
                DocumentSequence.fiscal_year == fiscal_year,
            )
            .values(current_value=DocumentSequence.current_value + 1)
            .returning(
                DocumentSequence.current_value,
                DocumentSequence.prefix,
                DocumentSequence.padding,
            )
        )
        result = await session.execute(stmt)
        row = result.first()
        if row is None:
            raise NotFoundError(
                f"Document sequence not configured for doc_type='{doc_type}' and branch='{branch_id}'"
            )

        value, prefix, padding = int(row[0]), str(row[1]), int(row[2])
        formatted = f"{prefix}-{value:0{padding}d}" if prefix else f"{value:0{padding}d}"
        return formatted, value


class AccessControlService:
    """Evaluates RBAC permissions, UserLocations, and UserApprovalLevel rules."""

    @staticmethod
    async def get_user_roles_and_permissions(
        session: AsyncSession, user: User
    ) -> tuple[list[str], set[str]]:
        role_stmt = (
            select(Role)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id, Role.deleted_at.is_(None))
            .options(selectinload(Role.role_permissions).selectinload(RolePermission.permission))
        )
        roles = list((await session.execute(role_stmt)).scalars().unique().all())
        role_codes = sorted({r.code for r in roles})
        if user.is_superuser:
            all_perms = set(
                (await session.execute(select(Permission.code))).scalars().all()
            )
            all_perms.add("*")
            return role_codes, all_perms

        perms: set[str] = set()
        for role in roles:
            for rp in role.role_permissions:
                perms.add(rp.permission.code)
        return role_codes, perms

    @staticmethod
    async def require_location_access(
        session: AsyncSession,
        *,
        user: User,
        location_id: uuid.UUID,
        require_transact: bool = True,
    ) -> None:
        if user.is_superuser:
            return
        stmt = select(UserLocation).where(
            UserLocation.user_id == user.id,
            UserLocation.location_id == location_id,
        )
        loc = (await session.execute(stmt)).scalar_one_or_none()
        if loc is None or not loc.can_view:
            raise ForbiddenError("User does not have access to this department/location")
        if require_transact and not loc.can_transact:
            raise ForbiddenError("User has read-only access for this department/location")

    @staticmethod
    async def require_approval_authority(
        session: AsyncSession,
        *,
        user: User,
        workflow_code: str,
        required_level: int = 1,
        amount: Decimal | None = None,
    ) -> UserApprovalLevel | None:
        if user.is_superuser:
            return None
        stmt = (
            select(UserApprovalLevel)
            .where(
                UserApprovalLevel.user_id == user.id,
                UserApprovalLevel.workflow_code == workflow_code,
                UserApprovalLevel.is_active.is_(True),
                UserApprovalLevel.approval_level >= required_level,
            )
            .order_by(UserApprovalLevel.approval_level.desc())
        )
        levels = list((await session.execute(stmt)).scalars().all())
        if not levels:
            raise ForbiddenError(
                f"User lacks approval level >= {required_level} for workflow '{workflow_code}'"
            )
        for level in levels:
            if amount is None or level.max_amount is None or amount <= level.max_amount:
                return level
        raise ForbiddenError(
            f"Requested amount {amount} exceeds user's approval limit for '{workflow_code}'"
        )


class AuthService:
    """Authentication and rotating refresh token session service."""

    @staticmethod
    async def login(
        session: AsyncSession,
        *,
        username: str,
        password: str,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairResponse:
        stmt = select(User).where(
            User.username == username,
            User.deleted_at.is_(None),
        )
        user = (await session.execute(stmt)).scalar_one_or_none()
        if user is None or not verify_password(password, user.password_hash):
            raise UnauthorizedError("Invalid username or password")
        if not user.is_active:
            raise ForbiddenError("User account is disabled")

        if needs_password_rehash(user.password_hash):
            user.password_hash = hash_password(password)

        user.last_login_at = datetime.now(timezone.utc)
        role_codes, _ = await AccessControlService.get_user_roles_and_permissions(session, user)

        settings = get_settings()
        access_token = create_access_token(
            user_id=user.id,
            username=user.username,
            roles=role_codes,
            branch_id=user.default_branch_id,
            is_service_account=user.is_service_account,
        )
        raw_refresh = generate_refresh_token()
        refresh_row = RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(raw_refresh),
            family_id=uuid.uuid4(),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.jwt_refresh_token_expire_days),
            client_ip=client_ip,
            user_agent=user_agent[:300] if user_agent else None,
        )
        session.add(refresh_row)
        await AuditService.record(
            session,
            actor_user_id=user.id,
            action="LOGIN",
            schema_name="core",
            table_name="users",
            record_id=user.id,
            ip_address=client_ip,
            user_agent=user_agent,
        )
        await session.commit()

        return TokenPairResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
        )

    @staticmethod
    async def refresh(
        session: AsyncSession,
        *,
        raw_refresh_token: str,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairResponse:
        token_hash = hash_refresh_token(raw_refresh_token)
        existing = (
            await session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        ).scalar_one_or_none()
        if existing is None:
            raise UnauthorizedError("Invalid refresh token")

        now = datetime.now(timezone.utc)
        if existing.revoked_at is not None:
            # Refresh token reuse detected -> revoke entire token family!
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == existing.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()
            raise UnauthorizedError("Refresh token reuse detected; session revoked")

        if _ensure_utc(existing.expires_at) <= now:
            raise UnauthorizedError("Refresh token expired")

        user = (
            await session.execute(
                select(User).where(User.id == existing.user_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if user is None or not user.is_active:
            raise UnauthorizedError("User account inactive or missing")

        new_raw_refresh = generate_refresh_token()
        new_hash = hash_refresh_token(new_raw_refresh)
        existing.revoked_at = now
        existing.replaced_by_hash = new_hash

        settings = get_settings()
        session.add(
            RefreshToken(
                user_id=user.id,
                token_hash=new_hash,
                family_id=existing.family_id,
                expires_at=now + timedelta(days=settings.jwt_refresh_token_expire_days),
                client_ip=client_ip,
                user_agent=user_agent[:300] if user_agent else None,
            )
        )
        role_codes, _ = await AccessControlService.get_user_roles_and_permissions(session, user)
        access_token = create_access_token(
            user_id=user.id,
            username=user.username,
            roles=role_codes,
            branch_id=user.default_branch_id,
            is_service_account=user.is_service_account,
        )
        await session.commit()
        return TokenPairResponse(
            access_token=access_token,
            refresh_token=new_raw_refresh,
            expires_in_seconds=settings.jwt_access_token_expire_minutes * 60,
        )

    @staticmethod
    async def logout(session: AsyncSession, *, raw_refresh_token: str) -> None:
        token_hash = hash_refresh_token(raw_refresh_token)
        existing = (
            await session.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
        ).scalar_one_or_none()
        if existing:
            now = datetime.now(timezone.utc)
            await session.execute(
                update(RefreshToken)
                .where(
                    RefreshToken.family_id == existing.family_id,
                    RefreshToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            await session.commit()


class CoreAdminService:
    """White-label settings, branches, locations, users, roles, and access assignments."""

    @staticmethod
    async def get_settings_record(session: AsyncSession) -> HospitalSettings:
        row = (
            await session.execute(
                select(HospitalSettings).where(HospitalSettings.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError("Hospital settings not initialized; run clean_seed first")
        return row

    @staticmethod
    async def update_settings(
        session: AsyncSession,
        *,
        payload: HospitalSettingsUpdate,
        actor_user_id: uuid.UUID,
    ) -> HospitalSettings:
        settings_row = await CoreAdminService.get_settings_record(session)
        updates = payload.model_dump(exclude_unset=True)
        old_values: dict[str, Any] = {}
        new_values: dict[str, Any] = {}
        for field, new_val in updates.items():
            old_val = getattr(settings_row, field)
            if old_val != new_val:
                old_values[field] = old_val
                new_values[field] = new_val
                setattr(settings_row, field, new_val)
        settings_row.updated_by = actor_user_id
        settings_row.version += 1

        if new_values:
            await AuditService.record(
                session,
                actor_user_id=actor_user_id,
                action="UPDATE",
                schema_name="core",
                table_name="hospital_settings",
                record_id=settings_row.id,
                old_values=old_values,
                new_values=new_values,
            )
        await session.commit()
        await session.refresh(settings_row)
        return settings_row

    @staticmethod
    async def create_branch(
        session: AsyncSession, *, payload: BranchCreate, actor_user_id: uuid.UUID
    ) -> Branch:
        exists = (
            await session.execute(select(Branch).where(Branch.code == payload.code))
        ).scalar_one_or_none()
        if exists:
            raise ConflictError(f"Branch code '{payload.code}' already exists")
        branch = Branch(
            **payload.model_dump(),
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        session.add(branch)
        await session.flush()
        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="CREATE",
            schema_name="core",
            table_name="branches",
            record_id=branch.id,
            new_values={"code": branch.code, "name_en": branch.name_en},
        )
        await session.commit()
        await session.refresh(branch)
        return branch

    @staticmethod
    async def create_location(
        session: AsyncSession, *, payload: LocationCreate, actor_user_id: uuid.UUID
    ) -> Location:
        branch = (
            await session.execute(select(Branch).where(Branch.id == payload.branch_id))
        ).scalar_one_or_none()
        if branch is None:
            raise NotFoundError("Branch not found")

        exists = (
            await session.execute(
                select(Location).where(
                    Location.branch_id == payload.branch_id,
                    Location.code == payload.code,
                )
            )
        ).scalar_one_or_none()
        if exists:
            raise ConflictError(f"Location code '{payload.code}' already exists in branch")

        data = payload.model_dump(exclude={"create_linked_cost_center"})
        loc = Location(**data, created_by=actor_user_id, updated_by=actor_user_id)
        session.add(loc)
        await session.flush()

        if payload.create_linked_cost_center:
            cc_code = f"CC-{branch.code}-{loc.code}"[:40]
            existing_cc = (
                await session.execute(select(CostCenter).where(CostCenter.code == cc_code))
            ).scalar_one_or_none()
            if existing_cc is None:
                session.add(
                    CostCenter(
                        code=cc_code,
                        name_en=loc.name_en,
                        name_ar=loc.name_ar,
                        linked_location_id=loc.id,
                        created_by=actor_user_id,
                        updated_by=actor_user_id,
                    )
                )

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="CREATE",
            schema_name="core",
            table_name="locations",
            record_id=loc.id,
            new_values={"code": loc.code, "location_type": loc.location_type},
        )
        await session.commit()
        await session.refresh(loc)
        return loc

    @staticmethod
    async def create_role(
        session: AsyncSession, *, payload: RoleCreate, actor_user_id: uuid.UUID
    ) -> Role:
        existing = (
            await session.execute(select(Role).where(Role.code == payload.code))
        ).scalar_one_or_none()
        if existing:
            raise ConflictError(f"Role '{payload.code}' already exists")

        role = Role(
            code=payload.code,
            name_en=payload.name_en,
            name_ar=payload.name_ar,
            description=payload.description,
            is_system=False,
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        session.add(role)
        await session.flush()

        if payload.permission_codes:
            await CoreAdminService._set_role_permissions(
                session, role=role, permission_codes=payload.permission_codes
            )

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="CREATE",
            schema_name="core",
            table_name="roles",
            record_id=role.id,
            new_values={"code": role.code, "permissions": payload.permission_codes},
        )
        await session.commit()
        await session.refresh(role)
        return role

    @staticmethod
    async def _set_role_permissions(
        session: AsyncSession, *, role: Role, permission_codes: list[str]
    ) -> None:
        perms = list(
            (
                await session.execute(
                    select(Permission).where(Permission.code.in_(permission_codes))
                )
            )
            .scalars()
            .all()
        )
        found_codes = {p.code for p in perms}
        missing = set(permission_codes) - found_codes
        if missing:
            raise NotFoundError(f"Unknown permission codes: {sorted(missing)}")

        existing_links = list(
            (
                await session.execute(
                    select(RolePermission).where(RolePermission.role_id == role.id)
                )
            )
            .scalars()
            .all()
        )
        for link in existing_links:
            await session.delete(link)
        await session.flush()

        for p in perms:
            session.add(RolePermission(role_id=role.id, permission_id=p.id))

    @staticmethod
    async def create_user(
        session: AsyncSession, *, payload: UserCreate, actor_user_id: uuid.UUID
    ) -> User:
        dup_username = (
            await session.execute(select(User).where(User.username == payload.username))
        ).scalar_one_or_none()
        if dup_username:
            raise ConflictError(f"Username '{payload.username}' already exists")

        if payload.email:
            dup_email = (
                await session.execute(select(User).where(User.email == payload.email))
            ).scalar_one_or_none()
            if dup_email:
                raise ConflictError(f"Email '{payload.email}' already exists")

        user = User(
            username=payload.username,
            email=str(payload.email) if payload.email else None,
            password_hash=hash_password(payload.password),
            full_name_en=payload.full_name_en,
            full_name_ar=payload.full_name_ar,
            locale=payload.locale,
            is_service_account=payload.is_service_account,
            must_change_password=payload.must_change_password,
            default_branch_id=payload.default_branch_id,
            created_by=actor_user_id,
            updated_by=actor_user_id,
        )
        session.add(user)
        await session.flush()

        if payload.role_codes:
            await CoreAdminService.assign_user_roles(
                session,
                user_id=user.id,
                role_codes=payload.role_codes,
                branch_id=payload.default_branch_id,
                actor_user_id=actor_user_id,
                commit=False,
            )
        if payload.locations:
            await CoreAdminService.assign_user_locations(
                session,
                user_id=user.id,
                locations=payload.locations,
                actor_user_id=actor_user_id,
                commit=False,
            )
        if payload.approval_levels:
            await CoreAdminService.assign_user_approval_levels(
                session,
                user_id=user.id,
                levels=payload.approval_levels,
                actor_user_id=actor_user_id,
                commit=False,
            )

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="CREATE",
            schema_name="core",
            table_name="users",
            record_id=user.id,
            new_values={"username": user.username, "roles": payload.role_codes},
        )
        await session.commit()
        await session.refresh(user)
        return user

    @staticmethod
    async def update_user(
        session: AsyncSession,
        *,
        user_id: uuid.UUID,
        payload: UserUpdate,
        actor_user_id: uuid.UUID,
    ) -> User:
        user = (
            await session.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
        ).scalar_one_or_none()
        if user is None:
            raise NotFoundError("User not found")

        updates = payload.model_dump(exclude_unset=True)
        new_password = updates.pop("new_password", None)
        if new_password:
            user.password_hash = hash_password(new_password)

        for k, v in updates.items():
            setattr(user, k, str(v) if k == "email" and v is not None else v)
        user.updated_by = actor_user_id
        user.version += 1

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="UPDATE",
            schema_name="core",
            table_name="users",
            record_id=user.id,
            new_values={k: str(v) for k, v in updates.items()},
        )
        await session.commit()
        await session.refresh(user)
        return user

    @staticmethod
    async def assign_user_roles(
        session: AsyncSession,
        *,
        user_id: uuid.UUID,
        role_codes: list[str],
        branch_id: uuid.UUID | None,
        actor_user_id: uuid.UUID,
        commit: bool = True,
    ) -> list[str]:
        roles = list(
            (
                await session.execute(
                    select(Role).where(Role.code.in_(role_codes), Role.deleted_at.is_(None))
                )
            )
            .scalars()
            .all()
        )
        if len(roles) != len(set(role_codes)):
            missing = set(role_codes) - {r.code for r in roles}
            raise NotFoundError(f"Unknown role codes: {sorted(missing)}")

        old_links = list(
            (await session.execute(select(UserRole).where(UserRole.user_id == user_id)))
            .scalars()
            .all()
        )
        for link in old_links:
            await session.delete(link)
        await session.flush()

        for role in roles:
            session.add(UserRole(user_id=user_id, role_id=role.id, branch_id=branch_id))

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="ASSIGN_ROLES",
            schema_name="core",
            table_name="user_roles",
            record_id=user_id,
            new_values={"role_codes": role_codes},
        )
        if commit:
            await session.commit()
        return sorted({r.code for r in roles})

    @staticmethod
    async def assign_user_locations(
        session: AsyncSession,
        *,
        user_id: uuid.UUID,
        locations: list[UserLocationInput],
        actor_user_id: uuid.UUID,
        commit: bool = True,
    ) -> list[UserLocation]:
        old_locs = list(
            (await session.execute(select(UserLocation).where(UserLocation.user_id == user_id)))
            .scalars()
            .all()
        )
        for link in old_locs:
            await session.delete(link)
        await session.flush()

        created: list[UserLocation] = []
        for item in locations:
            ul = UserLocation(
                user_id=user_id,
                location_id=item.location_id,
                is_default=item.is_default,
                can_view=item.can_view,
                can_transact=item.can_transact,
            )
            session.add(ul)
            created.append(ul)

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="ASSIGN_LOCATIONS",
            schema_name="core",
            table_name="user_locations",
            record_id=user_id,
            new_values={"location_ids": [str(i.location_id) for i in locations]},
        )
        if commit:
            await session.commit()
        return created

    @staticmethod
    async def assign_user_approval_levels(
        session: AsyncSession,
        *,
        user_id: uuid.UUID,
        levels: list[UserApprovalLevelInput],
        actor_user_id: uuid.UUID,
        commit: bool = True,
    ) -> list[UserApprovalLevel]:
        old_levels = list(
            (
                await session.execute(
                    select(UserApprovalLevel).where(UserApprovalLevel.user_id == user_id)
                )
            )
            .scalars()
            .all()
        )
        for lvl in old_levels:
            await session.delete(lvl)
        await session.flush()

        created: list[UserApprovalLevel] = []
        for item in levels:
            row = UserApprovalLevel(
                user_id=user_id,
                workflow_code=item.workflow_code,
                approval_level=item.approval_level,
                max_amount=item.max_amount,
                is_active=item.is_active,
            )
            session.add(row)
            created.append(row)

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="ASSIGN_APPROVAL_LEVELS",
            schema_name="core",
            table_name="user_approval_levels",
            record_id=user_id,
            new_values={
                "levels": [
                    {
                        "workflow": i.workflow_code,
                        "level": i.approval_level,
                        "max_amount": str(i.max_amount) if i.max_amount is not None else None,
                    }
                    for i in levels
                ]
            },
        )
        if commit:
            await session.commit()
        return created
