import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from app.rag.retriever import Retriever
from app.models.chunk import Chunk
from app.models.knowledge_base import KnowledgeBaseDocument


def test_rrf_fusion():
    retriever = Retriever.__new__(Retriever)
    retriever.RRF_K = 60
    retriever.VECTOR_WEIGHT = 0.7
    retriever.BM25_WEIGHT = 0.3
    retriever.GRAPH_WEIGHT = 0.15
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
    retriever.VECTOR_WEIGHT = 0.7
    retriever.BM25_WEIGHT = 0.3
    retriever.GRAPH_WEIGHT = 0.15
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
        retriever.RRF_K = 60
        retriever.VECTOR_WEIGHT = 0.7
        retriever.BM25_WEIGHT = 0.3
        retriever.GRAPH_WEIGHT = 0.15
        retriever.TOP_K_PER_METHOD = 20
        retriever.FINAL_TOP_K = 5
        results = await retriever.retrieve("测试查询")
        assert len(results) > 0


@pytest.mark.asyncio
async def test_vector_search_wired():
    """_vector_search calls milvus.search with correct params."""
    retriever = Retriever.__new__(Retriever)
    retriever.TOP_K_PER_METHOD = 20
    retriever.milvus = MagicMock()
    retriever.milvus.search = AsyncMock(return_value=[
        {"chunk_id": "c1", "score": 0.95, "content": "vector result", "document_id": "d1"},
    ])

    results = await retriever._vector_search([0.1] * 1024, kb_id=uuid.uuid4())
    assert len(results) == 1
    assert results[0]["chunk_id"] == "c1"
    assert results[0]["content"] == "vector result"
    retriever.milvus.search.assert_awaited_once()


@pytest.mark.asyncio
async def test_bm25_search_no_session_factory():
    """_bm25_search returns [] when pg_session_factory is None."""
    retriever = Retriever.__new__(Retriever)
    retriever.pg_session_factory = None
    retriever.TOP_K_PER_METHOD = 20

    results = await retriever._bm25_search("test query")
    assert results == []


@pytest.mark.asyncio
async def test_bm25_search_empty_keywords():
    """_bm25_search returns [] when query has no keywords >= 2 chars."""
    retriever = Retriever.__new__(Retriever)
    retriever.pg_session_factory = MagicMock()
    retriever.TOP_K_PER_METHOD = 20

    results = await retriever._bm25_search("a b c")
    assert results == []


@pytest.mark.asyncio
async def test_bm25_search_with_results():
    """_bm25_search returns chunk dicts from PG query."""
    retriever = Retriever.__new__(Retriever)
    retriever.TOP_K_PER_METHOD = 20

    mock_session = MagicMock()
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory.return_value.__aexit__ = AsyncMock(return_value=None)
    retriever.pg_session_factory = mock_session_factory

    chunk_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    mock_chunk = MagicMock(spec=Chunk)
    mock_chunk.id = chunk_id
    mock_chunk.content = "matching content here"
    mock_chunk.document_id = doc_id

    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = [mock_chunk]
    mock_session.execute = AsyncMock(return_value=mock_result)

    results = await retriever._bm25_search("matching content")
    assert len(results) == 1
    assert results[0]["chunk_id"] == str(chunk_id)
    assert results[0]["content"] == "matching content here"
    assert results[0]["document_id"] == str(doc_id)
    assert results[0]["score"] == 0.5


@pytest.mark.asyncio
async def test_bm25_search_with_kb_filter():
    """_bm25_search filters by kb_id when provided."""
    retriever = Retriever.__new__(Retriever)
    retriever.TOP_K_PER_METHOD = 20

    mock_session = MagicMock()
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory.return_value.__aexit__ = AsyncMock(return_value=None)
    retriever.pg_session_factory = mock_session_factory

    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    mock_chunk = MagicMock(spec=Chunk)
    mock_chunk.id = chunk_id
    mock_chunk.content = "kb filtered result"
    mock_chunk.document_id = doc_id

    # First call = kb_doc query, second call = chunk query
    kb_result = MagicMock()
    kb_result.__iter__ = MagicMock(return_value=iter([(doc_id,)]))
    chunk_result = MagicMock()
    chunk_result.scalars.return_value.all.return_value = [mock_chunk]
    mock_session.execute = AsyncMock(side_effect=[kb_result, chunk_result])

    results = await retriever._bm25_search("filtered result", kb_id=uuid.uuid4())
    assert len(results) == 1
    assert mock_session.execute.call_count == 2


@pytest.mark.asyncio
async def test_bm25_search_kb_no_docs():
    """_bm25_search returns [] when kb has no documents."""
    retriever = Retriever.__new__(Retriever)
    retriever.TOP_K_PER_METHOD = 20

    mock_session = MagicMock()
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session_factory.return_value.__aexit__ = AsyncMock(return_value=None)
    retriever.pg_session_factory = mock_session_factory

    kb_result = MagicMock()
    kb_result.__iter__ = MagicMock(return_value=iter([]))
    mock_session.execute = AsyncMock(return_value=kb_result)

    results = await retriever._bm25_search("no docs", kb_id=uuid.uuid4())
    assert results == []
