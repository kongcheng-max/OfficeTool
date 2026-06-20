import logging
import uuid
from pathlib import PurePath

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import settings
from app.core.milvus import MilvusManager
from app.core.storage import StorageService
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseDocument
from app.models.version import DocumentVersion
from app.rag.chunker import Chunker
from app.rag.embedder import Embedder
from app.rag.entity_extractor import EntityExtractor
from app.rag.graph_writer import GraphWriter

logger = logging.getLogger(__name__)

TEXT_EXTENSIONS = {".txt", ".md", ".html", ".htm", ".csv", ".json"}


class IngestionService:
    """Orchestrates document ingestion: parse -> chunk -> embed -> store vectors."""

    def __init__(
        self,
        chunker: Chunker | None = None,
        embedder: Embedder | None = None,
        milvus: MilvusManager | None = None,
    ):
        self.chunker = chunker or Chunker(
            chunk_size=settings.chunk_size, chunk_overlap=settings.chunk_overlap
        )
        self.embedder = embedder or Embedder()
        self.milvus = milvus or MilvusManager()

    async def process_document(
        self,
        document_id: uuid.UUID,
        storage_service: StorageService,
        session_factory: async_sessionmaker,
    ) -> None:
        """Full ingestion pipeline for one document.

        Steps
        -----
        1. Load Document from DB and mark it ``processing``.
        2. Read file bytes from MinIO.
        3. Decode text (plain-text formats) or bail out (non-text formats).
        4. Chunk the text.
        5. Embed the chunk texts.
        6. Look up which KBs the document belongs to.
        7. Insert vectors into Milvus (one copy per KB).  If the document
           belongs to no KB, skip Milvus and still persist Chunk records.
        8. Persist Chunk records in PostgreSQL.
        9. Mark the document ``completed`` (progress=100).
        """
        document: Document | None = None

        try:
            async with session_factory() as session:
                # 1. Load document & mark processing
                document = await session.get(Document, document_id)
                if document is None:
                    logger.error("Document %s not found in DB", document_id)
                    return

                if document.status == "completed":
                    logger.warning(
                        "Document %s is already completed — skipping re-ingestion",
                        document_id,
                    )
                    return

                document.status = "processing"
                document.progress = 10
                await session.commit()

                # 2. Read file content from MinIO
                try:
                    file_bytes = await storage_service.get_file(document.minio_path)
                except Exception as exc:
                    logger.exception("Failed to read %s from MinIO", document.minio_path)
                    document.status = "failed"
                    document.error_msg = f"无法读取文件: {exc}"
                    await session.commit()
                    return

                document.progress = 20
                await session.commit()

                # 3. Decode text from file bytes
                ext = PurePath(document.filename).suffix.lower()
                if ext in TEXT_EXTENSIONS:
                    try:
                        text = file_bytes.decode("utf-8")
                    except UnicodeDecodeError:
                        try:
                            text = file_bytes.decode("gbk")
                        except UnicodeDecodeError:
                            text = file_bytes.decode("utf-8", errors="replace")
                else:
                    # Non-text format — requires RAGFlow / external parser
                    logger.info(
                        "Document %s is non-text (%s) — marking as pending for RAGFlow",
                        document_id, ext,
                    )
                    document.status = "pending"
                    document.progress = 0
                    document.error_msg = "需要 RAGFlow 解析（非文本格式）"
                    await session.commit()
                    return

                if not text or not text.strip():
                    logger.warning("Document %s has no extractable text", document_id)
                    document.status = "failed"
                    document.error_msg = "无法提取文本内容"
                    await session.commit()
                    return

                document.progress = 30
                await session.commit()

                # 4. Chunk the text
                chunks = self.chunker.split(text)
                if not chunks:
                    logger.warning("Chunker produced 0 chunks for document %s", document_id)
                    document.status = "failed"
                    document.error_msg = "无法提取文本内容"
                    await session.commit()
                    return

                if len(chunks) > 1000:
                    logger.warning(
                        "Document %s produced %d chunks (>1000) — proceeding",
                        document_id, len(chunks),
                    )

                document.progress = 50
                await session.commit()

                # 4.5 Graph extraction (entity + relation)
                if settings.graph_enabled and settings.graph_extraction_enabled:
                    try:
                        # Look up KB associations for entity types
                        kb_result = await session.execute(
                            select(KnowledgeBaseDocument).where(
                                KnowledgeBaseDocument.document_id == document_id
                            )
                        )
                        kb_assocs_for_graph = kb_result.scalars().all()
                        graph_kb_ids = [kb.knowledge_base_id for kb in kb_assocs_for_graph]

                        entity_types: list[str] = []
                        if graph_kb_ids:
                            all_types: set[str] = set()
                            for kb_id in graph_kb_ids:
                                kb = await session.get(KnowledgeBase, kb_id)
                                if kb and kb.entity_types:
                                    for t in kb.entity_types:
                                        all_types.add(t)
                            entity_types = list(all_types) if all_types else [
                                "person", "organization", "date", "amount", "document_id"
                            ]
                        else:
                            entity_types = ["person", "organization", "date", "amount", "document_id"]

                        extractor = EntityExtractor()
                        extraction_result = await extractor.extract(text, entity_types)
                        if extraction_result["entities"] or extraction_result["relations"]:
                            writer = GraphWriter()
                            await writer.save(
                                str(document_id), document.filename,
                                extraction_result["entities"], extraction_result["relations"],
                            )
                    except Exception:
                        logger.exception(
                            "Graph extraction failed for document %s — continuing", document_id,
                        )

                document.progress = 55
                await session.commit()

                # 5. Embed the chunks
                texts = [c["content"] for c in chunks]
                try:
                    vectors = await self.embedder.embed_documents(texts)
                except Exception as exc:
                    logger.exception("Embedding failed for document %s", document_id)
                    document.status = "failed"
                    document.error_msg = f"向量化失败: {exc}"
                    await session.commit()
                    return

                if len(vectors) != len(chunks):
                    logger.error(
                        "Embedder returned %d vectors for %d chunks (document %s)",
                        len(vectors), len(chunks), document_id,
                    )
                    document.status = "failed"
                    document.error_msg = "向量化结果数量不匹配"
                    await session.commit()
                    return

                document.progress = 70
                await session.commit()

                # 6. Look up KB associations
                result = await session.execute(
                    select(KnowledgeBaseDocument).where(
                        KnowledgeBaseDocument.document_id == document_id
                    )
                )
                kb_assocs = result.scalars().all()
                kb_ids: list[uuid.UUID] = [kb.knowledge_base_id for kb in kb_assocs]

                # 7. Insert vectors into Milvus & create Chunk records
                chunk_uuids = [str(uuid.uuid4()) for _ in chunks]
                milvus_ids: list[int | None] = [None] * len(chunks)
                milvus_available = True

                if kb_ids:
                    # Insert one copy of all chunks per KB
                    for kb_id in kb_ids:
                        try:
                            inserted_ids = await self.milvus.insert(
                                collection_name=settings.milvus_collection,
                                vectors=vectors,
                                chunk_ids=chunk_uuids,
                                document_ids=[str(document_id)] * len(chunks),
                                kb_ids=[str(kb_id)] * len(chunks),
                                texts=texts,
                            )
                            # Store the first KB's milvus IDs for Chunk records
                            if milvus_ids[0] is None:
                                milvus_ids = list(inserted_ids)
                        except Exception:
                            logger.exception(
                                "Milvus insert failed for document %s KB %s",
                                document_id, kb_id,
                            )
                            milvus_available = False
                else:
                    # No KB — skip Milvus, just create Chunk records
                    logger.info(
                        "Document %s not in any KB — skipping Milvus insertion",
                        document_id,
                    )

                # 8. Delete existing chunks for this document (supports re-ingestion)
                await session.execute(
                    delete(Chunk).where(Chunk.document_id == document_id)
                )

                # 9. Create Chunk records
                for i, chunk in enumerate(chunks):
                    db_chunk = Chunk(
                        id=uuid.UUID(chunk_uuids[i]),
                        document_id=document_id,
                        chunk_index=i,
                        content=chunk["content"],
                        token_count=chunk["token_count"],
                        milvus_id=milvus_ids[i],
                    )
                    session.add(db_chunk)

                # Create a version record after successful ingestion
                max_result = await session.execute(
                    select(func.max(DocumentVersion.version_num)).where(
                        DocumentVersion.document_id == document_id
                    )
                )
                max_num = max_result.scalar() or 0
                version = DocumentVersion(
                    document_id=document_id,
                    version_num=max_num + 1,
                    content=text,
                    parse_result={
                        "markdown_url": f"/api/v1/documents/{document_id}/content.md"
                    },
                )
                session.add(version)
                # Enforce max versions limit
                all_vers = await session.execute(
                    select(DocumentVersion)
                    .where(DocumentVersion.document_id == document_id)
                    .order_by(DocumentVersion.version_num.desc())
                    .offset(settings.max_versions)
                )
                for v in all_vers.scalars():
                    await session.delete(v)

                # 10. Final status update
                document.status = "completed"
                document.progress = 100
                if not milvus_available:
                    document.error_msg = "向量存储不可用，已跳过 Milvus 写入"
                else:
                    document.error_msg = None

                await session.commit()
                logger.info(
                    "Document %s ingested successfully: %d chunks, %d KBs",
                    document_id, len(chunks), len(kb_ids),
                )

        except Exception as exc:
            logger.exception("Unhandled error during ingestion of document %s", document_id)
            # Best-effort status update in a fresh session
            try:
                async with session_factory() as session:
                    document = await session.get(Document, document_id)
                    if document is not None:
                        document.status = "failed"
                        document.error_msg = f"处理失败: {exc}"
                        await session.commit()
            except Exception:
                logger.exception("Failed to update document %s status to failed", document_id)
