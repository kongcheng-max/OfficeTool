from collections.abc import AsyncGenerator
from io import BytesIO

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_async_session
from app.core.storage import StorageService, get_storage
from app.main import app


class MockStorageService:
    """In-memory mock for StorageService — stores files in a dict."""

    def __init__(self) -> None:
        self._files: dict[str, bytes] = {}
        self._buckets: set[str] = set()

    async def ensure_bucket(self, bucket: str = "documents") -> None:
        self._buckets.add(bucket)

    async def upload_file(self, data: BytesIO, path: str, size: int) -> None:
        self._files[path] = data.read()

    async def get_file(self, path: str) -> bytes:
        data = self._files.get(path)
        if data is None:
            raise FileNotFoundError(f"Object not found in mock storage: {path}")
        return data


@pytest.fixture(scope="session")
def engine():
    """SQLite in-memory database engine (session-scoped for performance)."""
    return create_async_engine("sqlite+aiosqlite:///:memory:")


@pytest.fixture(autouse=True)
async def setup_db(engine):
    """Create all tables before each test, drop them after."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
def mock_storage():
    """Provide a fresh MockStorageService for each test."""
    return MockStorageService()


@pytest.fixture
async def async_client(engine, mock_storage):
    """Async HTTP client with SQLite DB and mock storage overrides."""
    async_session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    async def override_get_session() -> AsyncGenerator[AsyncSession]:
        async with async_session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    def override_get_storage() -> MockStorageService:
        return mock_storage

    app.dependency_overrides[get_async_session] = override_get_session
    app.dependency_overrides[get_storage] = override_get_storage

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    # Clean up overrides after test
    app.dependency_overrides.pop(get_async_session, None)
    app.dependency_overrides.pop(get_storage, None)


from app.models import Document  # noqa: E402 — ensure models are loaded


@pytest.fixture
async def async_session(engine):
    """Async DB session fixture for model tests."""
    async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_factory() as session:
        yield session
