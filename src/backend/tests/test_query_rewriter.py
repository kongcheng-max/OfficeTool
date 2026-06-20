import pytest
from unittest.mock import AsyncMock, patch


class FakeOllamaClient:
    def __init__(self, response: str):
        self.response = response

    async def chat(self, prompt: str, system: str | None = None, temperature: float | None = None) -> str:
        return self.response

    async def close(self):
        pass


@pytest.mark.asyncio
async def test_rewrite_success():
    from app.services.query_rewriter import QueryRewriter

    client = FakeOllamaClient(
        '{"rewritten": "员工年假如何计算", "alternatives": ["年假天数计算规则"]}'
    )
    rewriter = QueryRewriter(ollama_client=client)
    result = await rewriter.rewrite("年假怎么算？")
    assert result["original"] == "年假怎么算？"
    assert result["rewritten"] == "员工年假如何计算"
    assert len(result["alternatives"]) == 1


@pytest.mark.asyncio
async def test_rewrite_fallback_on_error():
    from app.services.query_rewriter import QueryRewriter

    client = FakeOllamaClient("not valid json {{{")
    rewriter = QueryRewriter(ollama_client=client)
    result = await rewriter.rewrite("什么情况")
    assert result["rewritten"] == "什么情况"
    assert result["alternatives"] == []


@pytest.mark.asyncio
async def test_rewrite_api(async_client):
    """Test the rewrite endpoint — mock OllamaClient to avoid real LLM call."""
    with patch("app.services.query_rewriter.OllamaClient") as mock_ollama:
        mock_instance = mock_ollama.return_value
        mock_instance.chat = AsyncMock(
            return_value='{"rewritten": "员工请假流程", "alternatives": []}'
        )
        resp = await async_client.post(
            "/api/v1/chat/rewrite", json={"question": "怎么请假"}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["rewritten"] == "员工请假流程"
