from uuid import UUID
from app.config import settings


class Retriever:
    def __init__(self, embedder, milvus_client, pg_session_factory):
        self.embedder = embedder
        self.milvus = milvus_client
        self.pg_session_factory = pg_session_factory
        self.RRF_K = settings.retrieval_rrf_k
        self.VECTOR_WEIGHT = settings.retrieval_vector_weight
        self.BM25_WEIGHT = settings.retrieval_bm25_weight
        self.TOP_K_PER_METHOD = settings.retrieval_top_k_per_method
        self.FINAL_TOP_K = settings.retrieval_top_k

    async def retrieve(self, query: str, knowledge_base_id: UUID | None = None, top_k: int | None = None) -> list[dict]:
        top_k = top_k or self.FINAL_TOP_K
        query_vector = await self.embedder.embed_query(query)

        vector_results = await self._vector_search(query_vector, knowledge_base_id)
        bm25_results = await self._bm25_search(query, knowledge_base_id)

        return self._rrf_fuse(vector_results, bm25_results, top_k)

    async def _vector_search(self, query_vector: list[float], kb_id: UUID | None = None) -> list[dict]:
        from app.config import settings

        kb_id_str = str(kb_id) if kb_id else None
        return await self.milvus.search(
            collection_name=settings.milvus_collection,
            query_vector=query_vector,
            top_k=self.TOP_K_PER_METHOD,
            kb_id=kb_id_str,
        )

    async def _bm25_search(self, query: str, kb_id: UUID | None = None) -> list[dict]:
        if self.pg_session_factory is None:
            return []
        from app.models.chunk import Chunk
        from app.models.knowledge_base import KnowledgeBaseDocument
        from sqlalchemy import select, or_

        async with self.pg_session_factory() as session:
            keywords = query.split()
            conditions = [Chunk.content.ilike(f"%{kw}%") for kw in keywords if len(kw) >= 2]
            if not conditions:
                return []

            stmt = select(Chunk).where(or_(*conditions)).limit(self.TOP_K_PER_METHOD)

            if kb_id:
                kb_doc_stmt = select(KnowledgeBaseDocument.document_id).where(
                    KnowledgeBaseDocument.knowledge_base_id == kb_id
                )
                kb_doc_result = await session.execute(kb_doc_stmt)
                allowed_doc_ids = [str(row[0]) for row in kb_doc_result]
                if not allowed_doc_ids:
                    return []
                stmt = stmt.where(Chunk.document_id.in_(allowed_doc_ids))

            result = await session.execute(stmt)
            chunks = result.scalars().all()

            return [
                {
                    "chunk_id": str(chunk.id),
                    "content": chunk.content,
                    "document_id": str(chunk.document_id),
                    "score": 0.5,
                }
                for chunk in chunks
            ]

    def _rrf_fuse(self, vector_results: list[dict], bm25_results: list[dict], top_k: int) -> list[dict]:
        scores = {}
        content_map = {}
        for rank, r in enumerate(vector_results):
            cid = r["chunk_id"]
            scores[cid] = self.VECTOR_WEIGHT / (self.RRF_K + rank + 1)
            content_map[cid] = r
        for rank, r in enumerate(bm25_results):
            cid = r["chunk_id"]
            score_add = self.BM25_WEIGHT / (self.RRF_K + rank + 1)
            scores[cid] = scores.get(cid, 0) + score_add
            if cid not in content_map:
                content_map[cid] = r

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [
            {**content_map[cid], "rrf_score": round(score, 4)}
            for cid, score in ranked[:top_k]
        ]
