import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_dashboard_stats(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/dashboard/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "documents" in data
    assert "knowledge_bases" in data
    assert "questions" in data
    assert "parsing" in data
    # Check document stats structure
    docs = data["documents"]
    assert "total" in docs
    assert "success_rate" in docs
    # Check KB stats
    assert "total" in data["knowledge_bases"]


@pytest.mark.asyncio
async def test_dashboard_stats_with_kb_filter(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/dashboard/stats?kb_id=00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 200
