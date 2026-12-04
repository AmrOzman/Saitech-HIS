from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.database import get_db_session
from app.modules.core.dependencies import get_current_user, require_permissions
from app.modules.core.models import (
    Branch,
    DocumentSequence,
    Location,
    Permission,
    Role,
    User,
    UserApprovalLevel,
    UserLocation,
)
from app.modules.core.schemas import (
    AuditLogOut,
    BranchCreate,
    BranchOut,
    CurrentUserProfileOut,
    DocumentSequenceOut,
    HospitalSettingsOut,
    HospitalSettingsUpdate,
    LocationCreate,
    LocationOut,
    LoginRequest,
    LogoutRequest,
    PaginatedResponse,
    PermissionOut,
    PublicBrandingOut,
    RefreshRequest,
    RoleCreate,
    RoleOut,
    RolePermissionsUpdate,
    TokenPairResponse,
    UserApprovalLevelInput,
    UserApprovalLevelOut,
    UserCreate,
    UserLocationInput,
    UserLocationOut,
    UserOut,
    UserRolesUpdate,
    UserUpdate,
)
from app.modules.core.services import (
    AccessControlService,
    AuditService,
    AuthService,
    CoreAdminService,
    DocumentSequenceService,
)
from app.shared.exceptions import NotFoundError

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])
core_router = APIRouter(prefix="/core", tags=["Core & Security"])


@auth_router.post("/login", response_model=TokenPairResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> TokenPairResponse:
    return await AuthService.login(
        session,
        username=payload.username,
        password=payload.password,
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@auth_router.post("/refresh", response_model=TokenPairResponse)
async def refresh_tokens(
    payload: RefreshRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> TokenPairResponse:
    return await AuthService.refresh(
        session,
        raw_refresh_token=payload.refresh_token,
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
async def logout(
    payload: LogoutRequest,
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await AuthService.logout(session, raw_refresh_token=payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@auth_router.get("/me", response_model=CurrentUserProfileOut)
async def get_my_profile(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> CurrentUserProfileOut:
    roles, perms = await AccessControlService.get_user_roles_and_permissions(session, current_user)
    locs = list(
        (
            await session.execute(
                select(UserLocation).where(UserLocation.user_id == current_user.id)
            )
        )
        .scalars()
        .all()
    )
    approvals = list(
        (
            await session.execute(
                select(UserApprovalLevel).where(
                    UserApprovalLevel.user_id == current_user.id,
                    UserApprovalLevel.is_active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    branding_row = await CoreAdminService.get_settings_record(session)
    return CurrentUserProfileOut(
        user=UserOut.model_validate(current_user),
        roles=roles,
        permissions=sorted(perms),
        locations=[UserLocationOut.model_validate(loc) for loc in locs],
        approval_levels=[UserApprovalLevelOut.model_validate(lvl) for lvl in approvals],
        branding=PublicBrandingOut.model_validate(branding_row),
    )


# ------------------------------------------------------------------------------
# White-Label Settings
# ------------------------------------------------------------------------------


@core_router.get("/settings/public", response_model=PublicBrandingOut)
async def get_public_branding(
    session: AsyncSession = Depends(get_db_session),
) -> PublicBrandingOut:
    row = await CoreAdminService.get_settings_record(session)
    return PublicBrandingOut.model_validate(row)


@core_router.get(
    "/settings",
    response_model=HospitalSettingsOut,
    dependencies=[Depends(require_permissions("core.settings.read"))],
)
async def get_hospital_settings(
    session: AsyncSession = Depends(get_db_session),
) -> HospitalSettingsOut:
    row = await CoreAdminService.get_settings_record(session)
    return HospitalSettingsOut.model_validate(row)


@core_router.put("/settings", response_model=HospitalSettingsOut)
async def update_hospital_settings(
    payload: HospitalSettingsUpdate,
    current_user: User = Depends(require_permissions("core.settings.write")),
    session: AsyncSession = Depends(get_db_session),
) -> HospitalSettingsOut:
    updated = await CoreAdminService.update_settings(
        session, payload=payload, actor_user_id=current_user.id
    )
    return HospitalSettingsOut.model_validate(updated)


# ------------------------------------------------------------------------------
# Branches & Locations
# ------------------------------------------------------------------------------


@core_router.get(
    "/branches",
    response_model=list[BranchOut],
    dependencies=[Depends(require_permissions("core.org.read"))],
)
async def list_branches(session: AsyncSession = Depends(get_db_session)) -> list[BranchOut]:
    rows = (
        await session.execute(
            select(Branch).where(Branch.deleted_at.is_(None)).order_by(Branch.code)
        )
    ).scalars().all()
    return [BranchOut.model_validate(r) for r in rows]


@core_router.post("/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
async def create_branch(
    payload: BranchCreate,
    current_user: User = Depends(require_permissions("core.org.write")),
    session: AsyncSession = Depends(get_db_session),
) -> BranchOut:
    branch = await CoreAdminService.create_branch(
        session, payload=payload, actor_user_id=current_user.id
    )
    return BranchOut.model_validate(branch)


@core_router.get(
    "/locations",
    response_model=list[LocationOut],
    dependencies=[Depends(require_permissions("core.org.read"))],
)
async def list_locations(
    branch_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[LocationOut]:
    stmt = select(Location).where(Location.deleted_at.is_(None))
    if branch_id:
        stmt = stmt.where(Location.branch_id == branch_id)
    rows = (await session.execute(stmt.order_by(Location.code))).scalars().all()
    return [LocationOut.model_validate(r) for r in rows]


@core_router.post("/locations", response_model=LocationOut, status_code=status.HTTP_201_CREATED)
async def create_location(
    payload: LocationCreate,
    current_user: User = Depends(require_permissions("core.org.write")),
    session: AsyncSession = Depends(get_db_session),
) -> LocationOut:
    loc = await CoreAdminService.create_location(
        session, payload=payload, actor_user_id=current_user.id
    )
    return LocationOut.model_validate(loc)


# ------------------------------------------------------------------------------
# Roles, Permissions & Users
# ------------------------------------------------------------------------------


@core_router.get(
    "/permissions",
    response_model=list[PermissionOut],
    dependencies=[Depends(require_permissions("core.rbac.read"))],
)
async def list_permissions(session: AsyncSession = Depends(get_db_session)) -> list[PermissionOut]:
    rows = (await session.execute(select(Permission).order_by(Permission.code))).scalars().all()
    return [PermissionOut.model_validate(r) for r in rows]


@core_router.get(
    "/roles",
    response_model=list[RoleOut],
    dependencies=[Depends(require_permissions("core.rbac.read"))],
)
async def list_roles(session: AsyncSession = Depends(get_db_session)) -> list[RoleOut]:
    rows = (
        await session.execute(select(Role).where(Role.deleted_at.is_(None)).order_by(Role.code))
    ).scalars().all()
    return [RoleOut.model_validate(r) for r in rows]


@core_router.post("/roles", response_model=RoleOut, status_code=status.HTTP_201_CREATED)
async def create_role(
    payload: RoleCreate,
    current_user: User = Depends(require_permissions("core.rbac.write")),
    session: AsyncSession = Depends(get_db_session),
) -> RoleOut:
    role = await CoreAdminService.create_role(
        session, payload=payload, actor_user_id=current_user.id
    )
    return RoleOut.model_validate(role)


@core_router.put("/roles/{role_id}/permissions", response_model=RoleOut)
async def update_role_permissions(
    role_id: uuid.UUID,
    payload: RolePermissionsUpdate,
    current_user: User = Depends(require_permissions("core.rbac.write")),
    session: AsyncSession = Depends(get_db_session),
) -> RoleOut:
    role = (
        await session.execute(select(Role).where(Role.id == role_id, Role.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if role is None:
        raise NotFoundError("Role not found")
    await CoreAdminService._set_role_permissions(
        session, role=role, permission_codes=payload.permission_codes
    )
    await AuditService.record(
        session,
        actor_user_id=current_user.id,
        action="UPDATE_ROLE_PERMISSIONS",
        schema_name="core",
        table_name="role_permissions",
        record_id=role.id,
        new_values={"permission_codes": payload.permission_codes},
    )
    await session.commit()
    return RoleOut.model_validate(role)


@core_router.get(
    "/users",
    response_model=list[UserOut],
    dependencies=[Depends(require_permissions("core.users.read"))],
)
async def list_users(session: AsyncSession = Depends(get_db_session)) -> list[UserOut]:
    rows = (
        await session.execute(select(User).where(User.deleted_at.is_(None)).order_by(User.username))
    ).scalars().all()
    return [UserOut.model_validate(r) for r in rows]


@core_router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: UserCreate,
    current_user: User = Depends(require_permissions("core.users.write")),
    session: AsyncSession = Depends(get_db_session),
) -> UserOut:
    user = await CoreAdminService.create_user(
        session, payload=payload, actor_user_id=current_user.id
    )
    return UserOut.model_validate(user)


@core_router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: uuid.UUID,
    payload: UserUpdate,
    current_user: User = Depends(require_permissions("core.users.write")),
    session: AsyncSession = Depends(get_db_session),
) -> UserOut:
    user = await CoreAdminService.update_user(
        session, user_id=user_id, payload=payload, actor_user_id=current_user.id
    )
    return UserOut.model_validate(user)


@core_router.put("/users/{user_id}/roles", response_model=list[str])
async def set_user_roles(
    user_id: uuid.UUID,
    payload: UserRolesUpdate,
    current_user: User = Depends(require_permissions("core.users.write")),
    session: AsyncSession = Depends(get_db_session),
) -> list[str]:
    return await CoreAdminService.assign_user_roles(
        session,
        user_id=user_id,
        role_codes=payload.role_codes,
        branch_id=payload.branch_id,
        actor_user_id=current_user.id,
    )


@core_router.put("/users/{user_id}/locations", response_model=list[UserLocationOut])
async def set_user_locations(
    user_id: uuid.UUID,
    locations: list[UserLocationInput],
    current_user: User = Depends(require_permissions("core.users.write")),
    session: AsyncSession = Depends(get_db_session),
) -> list[UserLocationOut]:
    rows = await CoreAdminService.assign_user_locations(
        session, user_id=user_id, locations=locations, actor_user_id=current_user.id
    )
    return [UserLocationOut.model_validate(r) for r in rows]


@core_router.put("/users/{user_id}/approval-levels", response_model=list[UserApprovalLevelOut])
async def set_user_approval_levels(
    user_id: uuid.UUID,
    levels: list[UserApprovalLevelInput],
    current_user: User = Depends(require_permissions("core.users.write")),
    session: AsyncSession = Depends(get_db_session),
) -> list[UserApprovalLevelOut]:
    rows = await CoreAdminService.assign_user_approval_levels(
        session, user_id=user_id, levels=levels, actor_user_id=current_user.id
    )
    return [UserApprovalLevelOut.model_validate(r) for r in rows]


# ------------------------------------------------------------------------------
# Document Sequences & Audit Explorer
# ------------------------------------------------------------------------------


@core_router.get(
    "/sequences",
    response_model=list[DocumentSequenceOut],
    dependencies=[Depends(require_permissions("core.settings.read"))],
)
async def list_sequences(
    branch_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> list[DocumentSequenceOut]:
    stmt = select(DocumentSequence)
    if branch_id:
        stmt = stmt.where(DocumentSequence.branch_id == branch_id)
    rows = (await session.execute(stmt.order_by(DocumentSequence.doc_type))).scalars().all()
    return [DocumentSequenceOut.model_validate(r) for r in rows]


@core_router.post(
    "/sequences/{doc_type}/allocate",
    response_model=dict[str, str | int],
    dependencies=[Depends(require_permissions("core.sequences.allocate"))],
)
async def allocate_sequence_number(
    doc_type: str,
    branch_id: uuid.UUID,
    fiscal_year: int = 0,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str | int]:
    formatted, num = await DocumentSequenceService.next_number(
        session, branch_id=branch_id, doc_type=doc_type, fiscal_year=fiscal_year
    )
    await session.commit()
    return {"formatted": formatted, "numeric_value": num}


@core_router.get(
    "/audit-logs",
    response_model=PaginatedResponse[AuditLogOut],
    dependencies=[Depends(require_permissions("core.audit.read"))],
)
async def get_audit_logs(
    schema_name: str | None = None,
    table_name: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedResponse[AuditLogOut]:
    rows, total = await AuditService.list_logs(
        session,
        schema_name=schema_name,
        table_name=table_name,
        actor_user_id=actor_user_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse(
        items=[AuditLogOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
