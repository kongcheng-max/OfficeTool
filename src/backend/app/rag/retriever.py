from uuid import UUID
import math
from app.config import settings


class Retriever:
    RRF_K = 60
    VECTOR_WEIGHT = 0.7
    BM25_WEIGHT = 0.3
    TOP_K_PER_METHOD = 20
    FINAL_TOP_K = 5

    def __init__(self, embedder, milvus_client, pg_session_factory):
        self.embedder = embedder
        self.milvus = milvus_client
        self.pg_session_factory = pg_session_factory

    async def retrieve(self, query: str, knowledge_base_id: UUID | None = None, top_k: int | None = None) -> list[dict]:
        top_k = top_k or self.FINAL_TOP_K
        query_vector = await self.embedder.embed_query(query)

        vector_results = await self._vector_search(query_vector, knowledge_base_id)
        bm25_results = await self._bm25_search(query, knowledge_base_id)

        return self._rrf_fuse(vector_results, bm25_results, top_k)

    async def _vector_search(self, query_vector: list[float], kb_id: UUID | None = None) -> list[dict]:
        # Milvus search — placeholder, wired in Task 11
        return []

    async def _bm25_search(self, query: str, kb_id: UUID | None = None) -> list[dict]:
        # PostgreSQL tsvector search — placeholder
        return []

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
