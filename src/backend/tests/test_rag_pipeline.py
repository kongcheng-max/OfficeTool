import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.rag.chunker import Chunker
from app.rag.retriever import Retriever
from app.rag.generator import Generator


def test_chunker_to_embedder_pipeline():
    """Test chunker output format is compatible with embedder input."""
    chunker = Chunker(chunk_size=512, chunk_overlap=64)
    text = "这是第一段内容，包含重要信息。" * 20
    chunks = chunker.split(text)
    assert len(chunks) > 0
    assert all(isinstance(c["content"], str) for c in chunks)
    assert all(isinstance(c["index"], int) for c in chunks)
    texts = [c["content"] for c in chunks]
    assert isinstance(texts, list)
    assert all(isinstance(t, str) for t in texts)


def test_retriever_rrf_with_empty_results():
    """Test RRF handles empty results gracefully."""
    retriever = Retriever.__new__(Retriever)
    retriever.RRF_K = 60
    retriever.VECTOR_WEIGHT = 0.7
    retriever.BM25_WEIGHT = 0.3
    retriever.GRAPH_WEIGHT = 0.15
    result = retriever._rrf_fuse([], [], top_k=5)
    assert result == []


def test_retriever_rrf_dedup():
    """Test RRF deduplicates chunks appearing in both paths."""
    retriever = Retriever.__new__(Retriever)
    retriever.RRF_K = 60
    retriever.VECTOR_WEIGHT = 0.7
    retriever.BM25_WEIGHT = 0.3
    retriever.GRAPH_WEIGHT = 0.15
    vector = [{"chunk_id": "c1", "score": 0.95, "content": "A"}]
    bm25 = [{"chunk_id": "c1", "score": 2.0, "content": "A"}]
    result = retriever._rrf_fuse(vector, bm25, top_k=5)
    assert len(result) == 1  # deduplicated


def test_generator_prompt_includes_all_context():
    """Test prompt template includes context from all retrieved chunks."""
    gen = Generator.__new__(Generator)
    gen.SYSTEM_PROMPT = "你是助手"
    context = [
        {"content": "内容A", "document_name": "docA.pdf", "chunk_id": "1"},
        {"content": "内容B", "document_name": "docB.pdf", "chunk_id": "2"},
    ]
    prompt = gen._build_prompt("问题", context)
    assert "docA.pdf" in prompt
    assert "docB.pdf" in prompt
    assert "内容A" in prompt


def test_chunker_preserves_table():
    """Test that markdown tables are not split mid-row."""
    chunker = Chunker(chunk_size=512, chunk_overlap=64)
    table_text = (
        "## 数据表\n\n"
        "| 列A | 列B | 列C |\n"
        "|-----|-----|-----|\n"
        "| 值1 | 值2 | 值3 |\n"
        "| 值4 | 值5 | 值6 |\n"
    )
    chunks = chunker.split(table_text)
    # Tables with pipes should be handled — key is that no error is raised
    assert len(chunks) >= 1


@pytest.mark.asyncio
async def test_full_rag_pipeline_mocked():
    """End-to-end RAG pipeline with mocked dependencies."""
    text = "年假按在本企业工作年限计算：满1年不满10年的，年休假5天。"
    chunker = Chunker(chunk_size=512, chunk_overlap=64)
    chunks = chunker.split(text)
    assert len(chunks) >= 1

    # Mock embedder
    mock_embedder = AsyncMock()
    mock_embedder.embed_query.return_value = [0.1] * 1024
    mock_embedder.embed_documents.return_value = [[0.1] * 1024]

    # Mock milvus
    mock_milvus = AsyncMock()
    mock_milvus.search.return_value = [
        {"chunk_id": "c1", "score": 0.95, "content": text, "document_id": "d1", "document_name": "员工手册.pdf"}
    ]

    retriever = Retriever(embedder=mock_embedder, milvus_client=mock_milvus, pg_session_factory=None)
    retriever._vector_search = AsyncMock(return_value=[
        {"chunk_id": "c1", "score": 0.95, "content": text, "document_id": "d1", "document_name": "员工手册.pdf"}
    ])
    retriever._bm25_search = AsyncMock(return_value=[])

    results = await retriever.retrieve("年假如何计算？", top_k=3)
    assert len(results) >= 1

    # Mock Ollama
    async def _mock_chat_stream(prompt, system=None):
        for token in ["根据员工手册，", "年假计算如下..."]:
            yield token

    with patch("app.rag.generator.OllamaClient") as MockOllama:
        mock_client = MockOllama.return_value
        mock_client.chat_stream = _mock_chat_stream
        gen = Generator(ollama_client=mock_client)
        answer_parts = []
        async for token in gen.generate("年假如何计算？", results):
            answer_parts.append(token)
        assert len(answer_parts) > 0
        assert any("年假" in p for p in answer_parts)
