import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_feedback_report(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/chat/feedback/report")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_feedback" in data
    assert "useful_rate" in data
    assert "by_knowledge_base" in data


@pytest.mark.asyncio
async def test_feedback_csv(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/chat/feedback/report/csv")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_chat_history_search(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/chat/history/search?q=test&limit=5")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
