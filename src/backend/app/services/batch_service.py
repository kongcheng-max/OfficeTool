import asyncio
import io
import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.models.batch import Batch, BatchItem
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBaseDocument
from app.core.storage import StorageService


class BatchService:
    """Manages async batch operations with progress tracking."""

    def __init__(self):
        self._ingestion = None

    def _get_ingestion(self):
        """Lazily import and create IngestionService to avoid heavy dependency
        imports (FlagEmbedding, sentence-transformers) at module load time."""
        if self._ingestion is None:
            from app.services.ingestion import IngestionService

            self._ingestion = IngestionService()
        return self._ingestion

    async def create_import_batch(self, total: int) -> Batch:
        async with async_session_factory() as session:
            batch = Batch(type="import", total=total)
            session.add(batch)
            await session.commit()
            return batch

    async def run_import(
        self,
        batch_id: uuid.UUID,
        files: list[tuple[str, bytes, str]],  # [(filename, content_bytes, content_type), ...]
        kb_id: uuid.UUID | None = None,
    ):
        """Run import in the background. Each file goes through upload -> ingestion."""
        async with async_session_factory() as session:
            batch = await session.get(Batch, batch_id)
            if batch is None:
                return
            batch.status = "running"
            await session.commit()

        storage = StorageService()
        await storage.ensure_bucket()

        failed_count = 0

        for idx, (filename, content, content_type) in enumerate(files):
            async with async_session_factory() as session:
                # Create batch item
                item = BatchItem(batch_id=batch_id, filename=filename, status="processing")
                session.add(item)
                await session.commit()

                try:
                    # Validate extension
                    dot_idx = filename.rfind(".")
                    ext = filename[dot_idx:].lower() if dot_idx != -1 else ""
                    if not ext:
                        raise ValueError("Unknown file format")

                    doc_id = uuid.uuid4()
                    minio_path = f"raw/{doc_id}{ext}"
                    await storage.upload_file(io.BytesIO(content), minio_path, len(content))

                    doc = Document(
                        id=doc_id,
                        filename=filename,
                        file_type=ext.lstrip("."),
                        file_size=len(content),
                        minio_path=minio_path,
                        status="pending",
                        progress=0,
                        created_at=datetime.now(timezone.utc),
                        updated_at=datetime.now(timezone.utc),
                    )
                    session.add(doc)
                    await session.flush()

                    # Add to KB if specified
                    if kb_id:
                        kbd = KnowledgeBaseDocument(knowledge_base_id=kb_id, document_id=doc_id)
                        session.add(kbd)
                    await session.commit()

                    # Run ingestion
                    await self._get_ingestion().process_document(doc_id, storage, async_session_factory)

                    # Mark item completed
                    item.status = "completed"
                    item.document_id = doc_id
                    await session.commit()

                except Exception as e:
                    item.status = "failed"
                    item.error_msg = str(e)
                    failed_count += 1
                    await session.commit()

            # Update batch progress
            async with async_session_factory() as session:
                batch = await session.get(Batch, batch_id)
                if batch:
                    batch.completed = idx + 1
                    batch.failed = failed_count
                    await session.commit()

        # Mark batch completed
        async with async_session_factory() as session:
            batch = await session.get(Batch, batch_id)
            if batch:
                batch.status = "completed"
                await session.commit()

    async def cancel_batch(self, batch_id: uuid.UUID, session: AsyncSession | None = None):
        if session is not None:
            batch = await session.get(Batch, batch_id)
            if batch and batch.status in ("pending", "running"):
                batch.status = "cancelled"
                await session.commit()
        else:
            async with async_session_factory() as session:
                batch = await session.get(Batch, batch_id)
                if batch and batch.status in ("pending", "running"):
                    batch.status = "cancelled"
                    await session.commit()
