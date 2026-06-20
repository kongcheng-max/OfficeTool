import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_create_tag(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/tags", json={"name": "财务", "color": "#10B981"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "财务"
    assert data["color"] == "#10B981"
    assert "id" in data


@pytest.mark.asyncio
async def test_list_tags(async_client: AsyncClient):
    await async_client.post("/api/v1/tags", json={"name": "标签A"})
    await async_client.post("/api/v1/tags", json={"name": "标签B"})
    resp = await async_client.get("/api/v1/tags")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 2


@pytest.mark.asyncio
async def test_list_tags_search(async_client: AsyncClient):
    await async_client.post("/api/v1/tags", json={"name": "财务制度"})
    await async_client.post("/api/v1/tags", json={"name": "人事规章"})
    resp = await async_client.get("/api/v1/tags?search=财务")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["name"] == "财务制度"


@pytest.mark.asyncio
async def test_update_tag(async_client: AsyncClient):
    c = await async_client.post("/api/v1/tags", json={"name": "旧名称", "color": "#000000"})
    tid = c.json()["id"]
    resp = await async_client.put(f"/api/v1/tags/{tid}", json={"name": "新名称", "color": "#FF0000"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "新名称"
    assert resp.json()["color"] == "#FF0000"


@pytest.mark.asyncio
async def test_delete_tag(async_client: AsyncClient):
    c = await async_client.post("/api/v1/tags", json={"name": "待删除"})
    tid = c.json()["id"]
    resp = await async_client.delete(f"/api/v1/tags/{tid}")
    assert resp.status_code == 204
    resp2 = await async_client.get("/api/v1/tags")
    assert all(t["id"] != tid for t in resp2.json())


@pytest.mark.asyncio
async def test_delete_nonexistent_tag(async_client: AsyncClient):
    resp = await async_client.delete("/api/v1/tags/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_set_document_tags(async_client: AsyncClient):
    # Upload a document first
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("doc.txt", b"test", "text/plain")})
    doc_id = resp.json()["document_id"]
    # Create tags
    t1 = await async_client.post("/api/v1/tags", json={"name": "标签X"})
    t2 = await async_client.post("/api/v1/tags", json={"name": "标签Y"})
    ids = [t1.json()["id"], t2.json()["id"]]
    # Set tags
    resp = await async_client.put(f"/api/v1/documents/{doc_id}/tags", json={"tag_ids": ids})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["tags"]) == 2


@pytest.mark.asyncio
async def test_update_tag_duplicate_name(async_client: AsyncClient):
    # Create two tags
    await async_client.post("/api/v1/tags", json={"name": "名称A"})
    t2 = await async_client.post("/api/v1/tags", json={"name": "名称B"})
    tid2 = t2.json()["id"]
    # Try to rename tag B to tag A's name
    resp = await async_client.put(f"/api/v1/tags/{tid2}", json={"name": "名称A"})
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_get_document_tags(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("doc2.txt", b"test2", "text/plain")})
    doc_id = resp.json()["document_id"]
    t = await async_client.post("/api/v1/tags", json={"name": "唯一标签"})
    tid = t.json()["id"]
    await async_client.put(f"/api/v1/documents/{doc_id}/tags", json={"tag_ids": [tid]})
    resp = await async_client.get(f"/api/v1/documents/{doc_id}/tags")
    assert resp.status_code == 200
    assert len(resp.json()["tags"]) == 1
