from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, model_validator

AppMode = Literal["his", "pharmacy"]
EnvironmentMode = Literal["development", "staging", "production", "test"]


def _load_env_values() -> dict[str, Any]:
    """Load typed settings from .env (if present) overlaid with process environment."""
    raw: dict[str, Any] = {}
    env_path = Path(".env")
    if env_path.is_file():
        for k, v in dotenv_values(env_path).items():
            if v is not None:
                raw[k.lower()] = v
    for k, v in os.environ.items():
        raw[k.lower()] = v

    if "cors_origins" in raw and isinstance(raw["cors_origins"], str):
        val = raw["cors_origins"].strip()
        if val.startswith("["):
            raw["cors_origins"] = json.loads(val)
        else:
            raw["cors_origins"] = [item.strip() for item in val.split(",") if item.strip()]
    return raw


class Settings(BaseModel):
    """Typed application settings loaded strictly from environment / .env."""

    model_config = ConfigDict(extra="ignore")

    saitech_app_mode: AppMode = "his"
    saitech_environment: EnvironmentMode = "development"
    saitech_log_level: str = "INFO"

    database_url: str = Field(default="")
    database_sync_url: str = Field(default="")
    database_echo: bool = False

    redis_url: str = Field(default="redis://localhost:6379/0")

    jwt_secret_key: str = Field(default="")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7
    field_encryption_key: str = Field(default="")

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])

    storage_backend: Literal["local", "s3"] = "local"
    storage_local_dir: str = "./data/storage"

    lis_tcp_host: str = "0.0.0.0"
    lis_tcp_ports: str = "5100,5101,5102,5103,5104"
    lis_serial_enabled: bool = False
    lis_heartbeat_interval_seconds: int = 15

    # Seed defaults (consumed solely by clean_seed)
    seed_admin_username: str = "admin"
    seed_admin_email: str = "admin@saitech.local"
    seed_admin_password: str = Field(default="")
    seed_default_currency: str = "SAR"
    seed_currency_symbol: str = "SAR"
    seed_currency_decimals: int = 2
    seed_default_locale: Literal["ar", "en"] = "ar"

    @model_validator(mode="after")
    def validate_security_settings(self) -> "Settings":
        if self.saitech_environment != "test":
            if not self.database_url:
                raise ValueError("DATABASE_URL must be configured in environment or .env")
            if not self.jwt_secret_key or len(self.jwt_secret_key) < 32:
                raise ValueError("JWT_SECRET_KEY must be set and at least 32 characters long")
            if "CHANGE_ME" in self.jwt_secret_key or "CHANGE_ME" in self.database_url:
                raise ValueError("Placeholder CHANGE_ME credentials are not allowed")
        return self

    @property
    def effective_sync_url(self) -> str:
        if self.database_sync_url:
            return self.database_sync_url
        return (
            self.database_url.replace("+asyncpg", "+psycopg")
            .replace("+aiosqlite", "")
        )

    @property
    def parsed_lis_ports(self) -> list[int]:
        ports: list[int] = []
        for token in self.lis_tcp_ports.split(","):
            stripped = token.strip()
            if stripped:
                ports.append(int(stripped))
        return ports


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings(**_load_env_values())
