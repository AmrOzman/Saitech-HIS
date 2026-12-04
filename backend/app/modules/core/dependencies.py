from __future__ import annotations

import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core_infra.config import get_settings
from app.core_infra.database import get_db_session
from app.core_infra.security import decode_access_token
from app.modules.core.models import User
from app.modules.core.services import AccessControlService
from app.shared.exceptions import ForbiddenError, UnauthorizedError

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db_session),
) -> User:
    """Validate Bearer JWT and return the active User ORM instance."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Missing Bearer authentication token")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired authentication token") from exc

    user = (
        await session.execute(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        raise UnauthorizedError("Authenticated user not found or disabled")
    return user


def require_permissions(*required_permissions: str) -> Callable[..., User]:
    """Dependency factory enforcing RBAC permission codes on an endpoint."""

    async def _dependency(
        current_user: User = Depends(get_current_user),
        session: AsyncSession = Depends(get_db_session),
    ) -> User:
        if current_user.is_superuser:
            return current_user
        _, user_perms = await AccessControlService.get_user_roles_and_permissions(
            session, current_user
        )
        missing = [perm for perm in required_permissions if perm not in user_perms]
        if missing:
            raise ForbiddenError(f"Missing required permissions: {', '.join(missing)}")
        return current_user

    return _dependency


def require_app_mode(*allowed_modes: str) -> Callable[..., None]:
    """Dependency guarding endpoints that only apply to 'his' or 'pharmacy' mode."""

    def _dependency() -> None:
        mode = get_settings().saitech_app_mode
        if mode not in allowed_modes:
            raise ForbiddenError(
                f"Endpoint is disabled while running in '{mode}' deployment mode"
            )

    return _dependency
