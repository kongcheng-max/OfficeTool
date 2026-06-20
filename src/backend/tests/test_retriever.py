import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.rag.retriever import Retriever


def test_rrf_fusion():
    retriever = Retriever.__new__(Retriever)
    retriever.RRF_K = 60
    vector_results = [{"chunk_id": "a", "score": 0.9, "content": "文本A"},
                      {"chunk_id": "b", "score": 0.7, "content": "文本B"}]
    bm25_results = [{"chunk_id": "b", "score": 2.1, "content": "文本B"},
                    {"chunk_id": "c", "score": 1.5, "content": "文本C"}]
    merged = retriever._rrf_fuse(vector_results, bm25_results, top_k=5)
    assert len(merged) == 3  # 3 unique chunks
    assert merged[0]["rrf_score"] > 0


def test_rrf_ranking():
    retriever = Retriever.__new__(Retriever)
    retriever.RRF_K = 60
    vector_results = [{"chunk_id": "a", "score": 0.99, "content": "匹配A"}]
    bm25_results = [{"chunk_id": "b", "score": 3.0, "content": "匹配B"}]
    merged = retriever._rrf_fuse(vector_results, bm25_results, top_k=2)
    assert len(merged) == 2


@pytest.mark.asyncio
async def test_retrieve_calls_both_paths():
    with patch("app.rag.retriever.Retriever._vector_search", new_callable=AsyncMock) as mock_vs, \
         patch("app.rag.retriever.Retriever._bm25_search", new_callable=AsyncMock) as mock_bs:
        mock_vs.return_value = [{"chunk_id": "1", "score": 0.95, "content": "测试"}]
        mock_bs.return_value = [{"chunk_id": "1", "score": 2.0, "content": "测试"}]
        retriever = Retriever.__new__(Retriever)
        retriever.embedder = AsyncMock()
        retriever.embedder.embed_query = AsyncMock(return_value=[0.1] * 1024)
        retriever.VECTOR_WEIGHT = 0.7
        retriever.BM25_WEIGHT = 0.3
        retriever.TOP_K_PER_METHOD = 20
        retriever.FINAL_TOP_K = 5
        results = await retriever.retrieve("测试查询")
        assert len(results) > 0
