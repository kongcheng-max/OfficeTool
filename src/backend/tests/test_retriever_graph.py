import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from app.rag.retriever import Retriever


def test_rrf_fuse_three_paths():
    """Three-path RRF fuses vector, BM25, and graph results."""
    from app.rag.retriever import Retriever

    retriever = Retriever.__new__(Retriever)
    retriever.RRF_K = 60
    retriever.VECTOR_WEIGHT = 0.7
    retriever.BM25_WEIGHT = 0.3
    retriever.GRAPH_WEIGHT = 0.15

    vector = [{"chunk_id": "a", "score": 0.9, "content": "VA"}]
    bm25 = [{"chunk_id": "b", "score": 2.0, "content": "BB"}]
    graph = [{"chunk_id": "a", "score": 1.0, "content": "GA"}]

    merged = retriever._rrf_fuse_three(vector, bm25, graph, top_k=5)
    assert len(merged) == 2  # "a" + "b"
    # "a" appears in both vector and graph -> higher combined score
    a_score = next(r["rrf_score"] for r in merged if r["chunk_id"] == "a")
    b_score = next(r["rrf_score"] for r in merged if r["chunk_id"] == "b")
    assert a_score > b_score


@pytest.mark.asyncio
async def test_graph_search_calls_graph_retriever():
    """_graph_search delegates to GraphRetriever and returns chunk dicts."""
    from app.rag.retriever import Retriever

    retriever = Retriever.__new__(Retriever)
    retriever.GRAPH_TOP_K = 5

    mock_graph_retriever = MagicMock()
    mock_graph_retriever.retrieve = AsyncMock(return_value=[
        {"document_id": "d1", "document_name": "test.pdf", "matched_entities": [], "entity_count": 1},
    ])
    retriever.graph_retriever = mock_graph_retriever

    # Mock _docs_to_chunks
    retriever._docs_to_chunks = AsyncMock(return_value=[
        {"chunk_id": "c1", "content": "test", "document_id": "d1", "document_name": "test.pdf", "score": 0.85},
    ])

    results = await retriever._graph_search("test query", ["person"])
    assert len(results) > 0
    mock_graph_retriever.retrieve.assert_awaited_once_with("test query", ["person"], 5)


@pytest.mark.asyncio
async def test_graph_search_disabled_when_no_entity_types():
    """_graph_search returns [] when entity_types is None or empty."""
    from app.rag.retriever import Retriever

    retriever = Retriever.__new__(Retriever)
    retriever.graph_retriever = None

    results = await retriever._graph_search("test", None)
    assert results == []

    results2 = await retriever._graph_search("test", [])
    assert results2 == []


@pytest.mark.asyncio
async def test_retrieve_with_graph_path():
    """Full retrieve() includes graph results when entity_types provided."""
    with patch("app.rag.retriever.Retriever._vector_search", new_callable=AsyncMock) as mock_vs, \
         patch("app.rag.retriever.Retriever._bm25_search", new_callable=AsyncMock) as mock_bs, \
         patch("app.rag.retriever.Retriever._graph_search", new_callable=AsyncMock) as mock_gs:
        mock_vs.return_value = [{"chunk_id": "1", "score": 0.95, "content": "V"}]
        mock_bs.return_value = [{"chunk_id": "2", "score": 2.0, "content": "B"}]
        mock_gs.return_value = [{"chunk_id": "1", "score": 1.0, "content": "G"}]

        retriever = Retriever.__new__(Retriever)
        retriever.embedder = AsyncMock()
        retriever.embedder.embed_query = AsyncMock(return_value=[0.1] * 1024)
        retriever.RRF_K = 60
        retriever.VECTOR_WEIGHT = 0.7
        retriever.BM25_WEIGHT = 0.3
        retriever.GRAPH_WEIGHT = 0.15
        retriever.TOP_K_PER_METHOD = 20
        retriever.FINAL_TOP_K = 5

        results = await retriever.retrieve("test", entity_types=["person"], graph_enabled=True)
        assert len(results) > 0
        mock_gs.assert_awaited_once()
