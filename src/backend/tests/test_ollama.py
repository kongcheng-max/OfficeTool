import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.core.ollama import OllamaClient


@pytest.mark.asyncio
async def test_ollama_client_chat():
    mock_response = {
        "message": {"role": "assistant", "content": "根据文档内容，答案是..."}
    }

    with patch("httpx.AsyncClient") as MockAsyncClient:
        mock_client = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = mock_response
        mock_client.post.return_value = mock_resp

        MockAsyncClient.return_value = mock_client

        client = OllamaClient(base_url="http://localhost:11434")
        response = await client.chat("测试问题", "测试上下文")
        assert response == "根据文档内容，答案是..."


@pytest.mark.asyncio
async def test_ollama_client_chat_stream():
    async def mock_stream():
        yield '{"message":{"content":"第一部分"}}\n'
        yield '{"message":{"content":"第二部分"}}\n'
        yield '{"message":{"content":"","done":true}}\n'

    with patch("httpx.AsyncClient") as MockAsyncClient:
        mock_client = AsyncMock()
        mock_stream_resp = MagicMock()
        mock_stream_resp.status_code = 200
        mock_stream_resp.aiter_lines = mock_stream
        mock_client.send.return_value = mock_stream_resp

        MockAsyncClient.return_value = mock_client

        client = OllamaClient(base_url="http://localhost:11434")
        chunks = []
        async for chunk in client.chat_stream("问题", "上下文"):
            chunks.append(chunk)
        assert "第一部分" in "".join(chunks)
