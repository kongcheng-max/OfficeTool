import pytest
from unittest.mock import MagicMock, patch
from app.rag.embedder import Embedder


@pytest.mark.asyncio
async def test_embedder_embed_documents():
    with patch("app.rag.embedder.FlagModel") as MockFlag:
        mock_model = MagicMock()
        mock_model.encode.return_value = [[0.1] * 1024, [0.2] * 1024]
        MockFlag.return_value = mock_model
        embedder = Embedder.__new__(Embedder)
        embedder.model = mock_model
        vectors = await embedder.embed_documents(["文本一", "文本二"])
        assert len(vectors) == 2
        assert len(vectors[0]) == 1024


@pytest.mark.asyncio
async def test_embedder_embed_query():
    with patch("app.rag.embedder.FlagModel") as MockFlag:
        mock_model = MagicMock()
        mock_model.encode_queries.return_value = [[0.1] * 1024]
        MockFlag.return_value = mock_model
        embedder = Embedder.__new__(Embedder)
        embedder.model = mock_model
        vector = await embedder.embed_query("测试查询")
        assert len(vector) == 1024
