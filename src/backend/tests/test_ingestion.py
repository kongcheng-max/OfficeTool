"""Tests for the document ingestion pipeline.

These tests instantiate ``IngestionService`` directly with mocked
dependencies so that we can run without FlagEmbedding or a real Milvus.
"""

import sys
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

# ---------------------------------------------------------------------------
# Module-level mocks for optional heavy dependencies
# ---------------------------------------------------------------------------

# FlagEmbedding may not be installed — provide a fake module before any
# app import pulls it in.
if "FlagEmbedding" not in sys.modules:
    _fake_flag = MagicMock()
    _fake_flag.FlagModel = MagicMock
    sys.modules["FlagEmbedding"] = _fake_flag

# pymilvus may not be reachable in CI — prevent connection attempts.
if "pymilvus" not in sys.modules:
    _fake_pymilvus = MagicMock()
    _fake_pymilvus.connections = MagicMock()
    _fake_pymilvus.utility = MagicMock()
    _fake_pymilvus.Collection = MagicMock
    _fake_pymilvus.CollectionSchema = MagicMock
    _fake_pymilvus.FieldSchema = MagicMock
    _fake_pymilvus.DataType = MagicMock()
    sys.modules["pymilvus"] = _fake_pymilvus

from app.config import settings  # noqa: E402
from app.models.chunk import Chunk  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseDocument  # noqa: E402
from app.rag.chunker import Chunker  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

TEXT_CONTENT = (
    "第一段内容。这是测试文档的第一段。"
    "包含一些中文文本用于测试分块功能。\n\n"
    "第二段内容。这是测试文档的第二段。"
    "继续添加更多文本内容以确保有足够的文本用于分块。"
)


def make_mock_embedder(dimension: int = 1024):
    """Create a mock Embedder that returns fixed-dimension vectors."""
    mock = MagicMock()
    mock.embed_documents = AsyncMock(
        side_effect=lambda texts: [[0.1] * dimension for _ in texts]
    )
    mock.embed_query = AsyncMock(return_value=[0.1] * dimension)
    return mock


def make_mock_milvus():
    """Create a mock MilvusManager whose insert returns incrementing IDs."""
    mock = MagicMock()
    _counter = [0]

    async def _insert(collection_name, vectors, chunk_ids, document_ids, kb_ids, texts):
        start = _counter[0]
        ids = list(range(start, start + len(vectors)))
        _counter[0] += len(vectors)
        return ids

    mock.insert = AsyncMock(side_effect=_insert)
    return mock


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_process_text_document(engine, mock_storage):
    """Process a .txt document end-to-end: chunk, embed, insert, persist."""
    from app.services.ingestion import IngestionService

    # Arrange: create document in DB and upload content to mock storage
    doc_id = uuid.uuid4()
    minio_path = f"raw/{doc_id}.txt"
    mock_storage._files[minio_path] = TEXT_CONTENT.encode("utf-8")

    # Create a KB and associate the document
    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        kb = KnowledgeBase(name="Test KB", description="test")
        session.add(kb)
        await session.flush()

        doc = Document(
            id=doc_id,
            filename="test.txt",
            file_type="txt",
            file_size=len(TEXT_CONTENT.encode("utf-8")),
            minio_path=minio_path,
            status="pending",
            progress=0,
        )
        session.add(doc)
        await session.flush()

        kb_doc = KnowledgeBaseDocument(knowledge_base_id=kb.id, document_id=doc_id)
        session.add(kb_doc)
        await session.commit()

    # Build a session factory bound to the test engine
    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    mock_embedder = make_mock_embedder()
    mock_milvus = make_mock_milvus()

    service = IngestionService(
        chunker=Chunker(chunk_size=512, chunk_overlap=64),
        embedder=mock_embedder,
        milvus=mock_milvus,
    )

    # Act
    await service.process_document(doc_id, mock_storage, session_factory)

    # Assert: document status
    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = await session.get(Document, doc_id)
        assert doc is not None
        assert doc.status == "completed"
        assert doc.progress == 100
        assert doc.error_msg is None

        # Assert: chunks created
        result = await session.execute(
            select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.chunk_index)
        )
        chunks = result.scalars().all()
        assert len(chunks) >= 1, "Expected at least one chunk"
        for chunk in chunks:
            assert chunk.content
            assert chunk.token_count > 0
            assert chunk.milvus_id is not None

    # Assert: Milvus insert was called
    mock_milvus.insert.assert_called()
    # Assert: embedder was called
    mock_embedder.embed_documents.assert_called()


@pytest.mark.asyncio
async def test_process_non_text_document_pending(engine, mock_storage):
    """Non-text documents (PDF/DOCX) fall back to pending status."""
    from app.services.ingestion import IngestionService

    doc_id = uuid.uuid4()
    minio_path = f"raw/{doc_id}.pdf"
    mock_storage._files[minio_path] = b"%PDF-1.4 fake pdf content"

    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = Document(
            id=doc_id,
            filename="report.pdf",
            file_type="pdf",
            file_size=100,
            minio_path=minio_path,
            status="pending",
            progress=0,
        )
        session.add(doc)
        await session.commit()

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    service = IngestionService(
        chunker=Chunker(), embedder=make_mock_embedder(), milvus=make_mock_milvus()
    )

    await service.process_document(doc_id, mock_storage, session_factory)

    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = await session.get(Document, doc_id)
        assert doc is not None
        assert doc.status == "pending"
        assert "RAGFlow" in (doc.error_msg or "")
        assert doc.progress == 0

        # Assert: no chunks created
        result = await session.execute(
            select(Chunk).where(Chunk.document_id == doc_id)
        )
        chunks = result.scalars().all()
        assert len(chunks) == 0


@pytest.mark.asyncio
async def test_process_empty_text_failed(engine, mock_storage):
    """Empty text results in failed status."""
    from app.services.ingestion import IngestionService

    doc_id = uuid.uuid4()
    minio_path = f"raw/{doc_id}.txt"
    mock_storage._files[minio_path] = b"   "  # whitespace only

    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = Document(
            id=doc_id,
            filename="empty.txt",
            file_type="txt",
            file_size=3,
            minio_path=minio_path,
            status="pending",
            progress=0,
        )
        session.add(doc)
        await session.commit()

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    service = IngestionService(
        chunker=Chunker(), embedder=make_mock_embedder(), milvus=make_mock_milvus()
    )

    await service.process_document(doc_id, mock_storage, session_factory)

    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = await session.get(Document, doc_id)
        assert doc is not None
        assert doc.status == "failed"
        assert "无法提取" in (doc.error_msg or "")


@pytest.mark.asyncio
async def test_reingestion_clears_old_chunks(engine, mock_storage):
    """Re-ingesting a document replaces old chunks."""
    from app.services.ingestion import IngestionService

    doc_id = uuid.uuid4()
    minio_path = f"raw/{doc_id}.txt"
    mock_storage._files[minio_path] = TEXT_CONTENT.encode("utf-8")

    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = Document(
            id=doc_id,
            filename="reingest.txt",
            file_type="txt",
            file_size=len(TEXT_CONTENT.encode("utf-8")),
            minio_path=minio_path,
            status="pending",
            progress=0,
        )
        session.add(doc)
        # Pre-create stale chunks
        old_chunk = Chunk(
            id=uuid.uuid4(),
            document_id=doc_id,
            chunk_index=0,
            content="old content",
            token_count=10,
            milvus_id=999,
        )
        session.add(old_chunk)
        await session.commit()

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    service = IngestionService(
        chunker=Chunker(chunk_size=512, chunk_overlap=64),
        embedder=make_mock_embedder(),
        milvus=make_mock_milvus(),
    )

    await service.process_document(doc_id, mock_storage, session_factory)

    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = await session.get(Document, doc_id)
        assert doc.status == "completed"

        result = await session.execute(
            select(Chunk).where(Chunk.document_id == doc_id).order_by(Chunk.chunk_index)
        )
        chunks = result.scalars().all()
        assert len(chunks) >= 1, "Expected fresh chunks after re-ingestion"

        # Old chunk with milvus_id=999 should be gone
        for chunk in chunks:
            assert chunk.milvus_id != 999, "Old chunk should have been deleted"


@pytest.mark.asyncio
async def test_already_completed_skips(engine, mock_storage):
    """A document already completed is not re-ingested."""
    from app.services.ingestion import IngestionService

    doc_id = uuid.uuid4()
    minio_path = f"raw/{doc_id}.txt"
    mock_storage._files[minio_path] = TEXT_CONTENT.encode("utf-8")

    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = Document(
            id=doc_id,
            filename="done.txt",
            file_type="txt",
            file_size=100,
            minio_path=minio_path,
            status="completed",
            progress=100,
        )
        session.add(doc)
        await session.commit()

    session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    milvus_mock = make_mock_milvus()
    embedder_mock = make_mock_embedder()

    service = IngestionService(
        chunker=Chunker(), embedder=embedder_mock, milvus=milvus_mock
    )

    await service.process_document(doc_id, mock_storage, session_factory)

    # Status should remain completed
    async_session_fixture = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session_fixture() as session:
        doc = await session.get(Document, doc_id)
        assert doc.status == "completed"

    # Milvus and embedder should NOT be called
    milvus_mock.insert.assert_not_called()
    embedder_mock.embed_documents.assert_not_called()
