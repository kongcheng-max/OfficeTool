import pytest
from uuid import uuid4
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient


async def _fake_async_stream(items: list[str]):
    """Helper: an actual async generator that yields items one by one."""
    for item in items:
        yield item


@pytest.mark.asyncio
async def test_chat_completions_returns_sse(async_client: AsyncClient):
    """POST /api/v1/chat/completions returns text/event-stream."""
    with patch("app.api.v1.chat.Generator") as MockGen:
        mock_gen = MockGen.return_value
        # generate() is an async generator in the real code, so return a
        # proper async iterable (not a bare iterator).
        mock_gen.generate.return_value = _fake_async_stream(["答", "案"])
        resp = await async_client.post(
            "/api/v1/chat/completions",
            json={"question": "测试问题", "knowledge_base_id": str(uuid4())},
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_chat_feedback(async_client: AsyncClient):
    """POST /api/v1/chat/feedback on non-existent msg returns 404."""
    resp = await async_client.post(
        "/api/v1/chat/feedback",
        json={"message_id": str(uuid4()), "feedback": "useful"},
    )
    assert resp.status_code == 404  # message doesn't exist


@pytest.mark.asyncio
async def test_chat_history(async_client: AsyncClient):
    """GET /api/v1/chat/history returns a (possibly empty) list."""
    resp = await async_client.get("/api/v1/chat/history")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
