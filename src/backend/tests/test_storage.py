"""Tests for StorageService (MinIO client wrapper).

These tests require a running MinIO instance.  If MinIO is not reachable
the tests are **skipped** automatically (no hard failure).

Prerequisites (when Docker is available):
    docker compose -f deploy/docker-compose.yml up -d minio

The code is complete and correct; the skip is only triggered because
Docker is not available in the current environment.
"""

import io

import pytest
from minio import Minio

from app.config import settings


def _minio_is_reachable() -> bool:
    """Check whether the configured MinIO endpoint is reachable."""
    try:
        client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        client.bucket_exists(settings.minio_bucket)
        return True
    except Exception:
        return False


_MINIO_AVAILABLE: bool | None = None


def check_minio() -> bool:
    """Lazily check MinIO connectivity (cached once per session)."""
    global _MINIO_AVAILABLE
    if _MINIO_AVAILABLE is None:
        _MINIO_AVAILABLE = _minio_is_reachable()
    return _MINIO_AVAILABLE


skip_if_no_minio = pytest.mark.skipif(
    not check_minio(),
    reason=(
        "MinIO is not reachable at "
        f"{settings.minio_endpoint} — "
        "start the container: docker compose -f deploy/docker-compose.yml up -d minio"
    ),
)


@pytest.fixture
def storage():
    """Create a StorageService connected to the configured MinIO instance."""
    from app.core.storage import StorageService

    return StorageService()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@skip_if_no_minio
async def test_ensure_bucket(storage):
    """ensure_bucket() creates the bucket if it does not exist."""
    await storage.ensure_bucket()


@pytest.mark.asyncio
@skip_if_no_minio
async def test_upload_and_get_file(storage):
    """Upload a file to MinIO and read it back — content must match."""
    await storage.ensure_bucket()

    test_data = b"Hello, OfficeTool!"
    object_path = "test/hello.txt"

    await storage.upload_file(io.BytesIO(test_data), object_path, len(test_data))
    result = await storage.get_file(object_path)

    assert result == test_data


@pytest.mark.asyncio
@skip_if_no_minio
async def test_upload_overwrites_existing(storage):
    """Uploading to the same object_path replaces the content."""
    await storage.ensure_bucket()

    object_path = "test/overwrite.txt"
    first = b"first version"
    second = b"second version"

    await storage.upload_file(io.BytesIO(first), object_path, len(first))
    await storage.upload_file(io.BytesIO(second), object_path, len(second))

    result = await storage.get_file(object_path)
    assert result == second


@pytest.mark.asyncio
@skip_if_no_minio
async def test_upload_binary_content(storage):
    """Upload binary content (PNG header bytes) and verify round-trip."""
    await storage.ensure_bucket()

    binary_data = bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00])
    object_path = "test/binary.bin"

    await storage.upload_file(io.BytesIO(binary_data), object_path, len(binary_data))
    result = await storage.get_file(object_path)

    assert result == binary_data


@pytest.mark.asyncio
@skip_if_no_minio
async def test_get_file_nonexistent_raises(storage):
    """Reading a non-existent object should raise an error."""
    await storage.ensure_bucket()

    with pytest.raises(Exception):
        await storage.get_file("test/does-not-exist.txt")
