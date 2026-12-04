from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core_infra.config import get_settings

ALL_SCHEMAS: tuple[str, ...] = ("core", "his", "lis", "pharmacy", "accountant", "hr")

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """Lazily initialize and return the singleton async SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        is_sqlite = settings.database_url.startswith("sqlite")
        connect_args = {"check_same_thread": False} if is_sqlite else {}
        _engine = create_async_engine(
            settings.database_url,
            echo=settings.database_echo,
            pool_pre_ping=not is_sqlite,
            connect_args=connect_args,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return singleton async sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


def reset_engine_cache() -> None:
    """Reset cached engine and session factory (used in tests)."""
    global _engine, _session_factory
    _engine = None
    _session_factory = None


async def ensure_schemas_exist(engine: AsyncEngine) -> None:
    """Ensure all 6 logical schemas exist on PostgreSQL (or attached on SQLite)."""
    dialect_name = engine.dialect.name
    async with engine.begin() as conn:
        if dialect_name == "postgresql":
            for schema in ALL_SCHEMAS:
                await conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema}"'))
        elif dialect_name == "sqlite":
            for schema in ALL_SCHEMAS:
                await conn.execute(text(f"ATTACH DATABASE ':memory:' AS {schema}"))


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding an async database session."""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
