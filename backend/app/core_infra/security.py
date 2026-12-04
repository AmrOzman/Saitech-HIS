from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core_infra.config import get_settings

try:
    from argon2 import PasswordHasher
    from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

    _ARGON2_AVAILABLE = True
    _password_hasher: PasswordHasher | None = PasswordHasher(
        time_cost=3,
        memory_cost=65536,
        parallelism=4,
        hash_len=32,
        salt_len=16,
    )
except ImportError:  # pragma: no cover
    _ARGON2_AVAILABLE = False
    _password_hasher = None


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id (or bcrypt fallback if argon2-cffi unavailable)."""
    if len(plain_password) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if _ARGON2_AVAILABLE and _password_hasher is not None:
        return _password_hasher.hash(plain_password)
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id or bcrypt hash."""
    if password_hash.startswith("$argon2"):
        if not _ARGON2_AVAILABLE or _password_hasher is None:
            return False
        try:
            return bool(_password_hasher.verify(password_hash, plain_password))
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False
    if password_hash.startswith("$2"):
        try:
            return bool(bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8")))
        except ValueError:
            return False
    return False


def needs_password_rehash(password_hash: str) -> bool:
    """Check whether stored hash should be upgraded to Argon2id."""
    if _ARGON2_AVAILABLE and _password_hasher is not None:
        if not password_hash.startswith("$argon2"):
            return True
        try:
            return _password_hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return True
    return False


def create_access_token(
    *,
    user_id: uuid.UUID,
    username: str,
    roles: list[str],
    branch_id: uuid.UUID | None = None,
    is_service_account: bool = False,
    expires_delta: timedelta | None = None,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    """Create a signed JWT access token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta or timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "username": username,
        "roles": roles,
        "branch_id": str(branch_id) if branch_id else None,
        "svc": is_service_account,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a signed JWT access token."""
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["sub", "exp", "type", "jti"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return dict(payload)


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Compute deterministic SHA-256 hex digest for storing refresh tokens safely."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _get_fernet() -> Fernet:
    settings = get_settings()
    if not settings.field_encryption_key:
        raise RuntimeError("FIELD_ENCRYPTION_KEY is not configured")
    return Fernet(settings.field_encryption_key.encode("utf-8"))


def encrypt_secret(plaintext: str) -> str:
    """Encrypt sensitive configuration/device secrets at rest using Fernet."""
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a Fernet-encrypted secret."""
    try:
        return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt secret with current FIELD_ENCRYPTION_KEY") from exc
