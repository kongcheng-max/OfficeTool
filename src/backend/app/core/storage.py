from io import BytesIO

from minio import Minio

from app.config import settings


class StorageService:
    """MinIO object-storage service with async-compatible methods.

    Wraps the synchronous ``minio.Minio`` client so that every S3 call
    runs in a thread-pool executor, keeping the event loop free.
    Connection parameters are read from ``app.config.settings``.
    """

    def __init__(self) -> None:
        self._client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        self._bucket = settings.minio_bucket

    async def ensure_bucket(self) -> None:
        """Ensure the configured bucket exists, creating it if necessary."""
        import asyncio

        loop = asyncio.get_running_loop()
        if not await loop.run_in_executor(None, self._client.bucket_exists, self._bucket):
            await loop.run_in_executor(None, self._client.make_bucket, self._bucket)

    async def upload_file(self, data: BytesIO, path: str, size: int) -> None:
        """Upload a file to MinIO.

        Parameters
        ----------
        data:
            A ``BytesIO`` or any readable file-like object.
        path:
            The object key (path) inside the bucket.
        size:
            Total size in bytes.
        """
        import asyncio

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: self._client.put_object(
                bucket_name=self._bucket,
                object_name=path,
                data=data,
                length=size,
            ),
        )

    async def get_file(self, path: str) -> bytes:
        """Read an object from MinIO and return its content as bytes."""
        import asyncio

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self._client.get_object(self._bucket, path),
        )
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    async def delete_file(self, object_name: str) -> None:
        """Delete an object from MinIO."""
        import asyncio

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(
            None,
            lambda: self._client.remove_object(self._bucket, object_name),
        )


# ---------------------------------------------------------------------------
# Global singleton (initialised by the FastAPI lifespan handler in Task 12)
# ---------------------------------------------------------------------------

storage_service: StorageService | None = None


def get_storage() -> StorageService:
    """FastAPI dependency that returns the pre-configured StorageService.

    Raises ``RuntimeError`` if the singleton has not been initialised yet
    (the lifespan handler in ``main.py`` is responsible for that).
    """
    if storage_service is None:
        raise RuntimeError("StorageService not initialised — call during app startup first")
    return storage_service
