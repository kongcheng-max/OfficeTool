import asyncio

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_import_batch(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("a.txt", b"content a", "text/plain")), ("files", ("b.txt", b"content b", "text/plain"))],
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["total"] == 2
    assert "batch_id" in data


@pytest.mark.asyncio
async def test_get_batch_status(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("c.txt", b"ccc", "text/plain"))],
    )
    bid = resp.json()["batch_id"]
    resp = await async_client.get(f"/api/v1/batch/{bid}/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["batch_id"] == bid
    assert data["status"] in ("pending", "running", "completed", "failed", "cancelled")


@pytest.mark.asyncio
async def test_cancel_batch(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("d.txt", b"ddd", "text/plain"))],
    )
    bid = resp.json()["batch_id"]
    resp = await async_client.delete(f"/api/v1/batch/{bid}")
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_get_batch_results(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("e.txt", b"eee", "text/plain"))],
    )
    bid = resp.json()["batch_id"]
    # Wait briefly for background processing
    await asyncio.sleep(0.6)
    resp = await async_client.get(f"/api/v1/batch/{bid}/results")
    assert resp.status_code == 200
    assert "items" in resp.json()
