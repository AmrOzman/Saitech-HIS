from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from tests.sqlite_shim import install_aiosqlite_shim_if_missing

install_aiosqlite_shim_if_missing()

try:
    import pytest
except ImportError:  # pragma: no cover
    pytest = None  # type: ignore[assignment]

from cryptography.fernet import Fernet  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine  # noqa: E402

# Set safe ephemeral test configuration BEFORE importing app modules
os.environ["SAITECH_ENVIRONMENT"] = "test"
os.environ["SAITECH_APP_MODE"] = "his"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
os.environ["JWT_SECRET_KEY"] = "test_only_jwt_secret_key_with_sufficient_length_32_plus"
os.environ["FIELD_ENCRYPTION_KEY"] = Fernet.generate_key().decode("utf-8")

from app.core_infra.config import get_settings  # noqa: E402
from app.core_infra.database import ALL_SCHEMAS, get_db_session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.seeds.clean_seed import CleanSeedOptions, run_clean_seed  # noqa: E402
from app.shared import model_registry  # noqa: E402, F401
from app.shared.base_model import Base  # noqa: E402

get_settings.cache_clear()


@asynccontextmanager
async def create_test_session(app_mode: str = "his") -> AsyncIterator[AsyncSession]:
    """Create an isolated 6-schema in-memory DB session seeded via clean_seed."""
    os.environ["SAITECH_APP_MODE"] = app_mode
    get_settings.cache_clear()

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    @event.listens_for(engine.sync_engine, "connect")
    def _attach_schemas(dbapi_conn, _connection_record) -> None:
        cursor = dbapi_conn.cursor()
        for schema in ALL_SCHEMAS:
            cursor.execute(f"ATTACH DATABASE ':memory:' AS {schema}")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async with session_factory() as session:
        await run_clean_seed(
            session,
            CleanSeedOptions(
                reset=False,
                app_mode=app_mode,
                admin_password="TestAdminPassword@123",
                currency_code="SAR",
                currency_symbol="SAR",
                default_locale="ar",
            ),
        )
        yield session

    await engine.dispose()


@asynccontextmanager
async def create_test_client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """Create an HTTP AsyncClient bound to the given test session."""
    app = create_app()

    async def _override_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db_session] = _override_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
    app.dependency_overrides.clear()


if pytest is not None:

    @pytest.fixture
    async def db_session() -> AsyncIterator[AsyncSession]:
        async with create_test_session() as session:
            yield session

    @pytest.fixture
    async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
        async with create_test_client(db_session) as ac:
            yield ac
