import pytest
from uuid import uuid4
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_knowledge_base(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/knowledge-bases", json={"name": "法务库", "description": "合同文档"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "法务库"
    assert data["id"] is not None


@pytest.mark.asyncio
async def test_list_knowledge_bases(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/knowledge-bases")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_get_knowledge_base_not_found(async_client: AsyncClient):
    resp = await async_client.get(f"/api/v1/knowledge-bases/{uuid4()}")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_add_document_to_knowledge_base(async_client: AsyncClient):
    kb_resp = await async_client.post("/api/v1/knowledge-bases", json={"name": "测试库"})
    kb_id = kb_resp.json()["id"]
    doc_id = uuid4()
    resp = await async_client.post(f"/api/v1/knowledge-bases/{kb_id}/documents", json={"document_id": str(doc_id)})
    assert resp.status_code == 404  # doc doesn't exist yet — expected


@pytest.mark.asyncio
async def test_delete_knowledge_base(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/knowledge-bases", json={"name": "待删除"})
    kb_id = resp.json()["id"]
    del_resp = await async_client.delete(f"/api/v1/knowledge-bases/{kb_id}")
    assert del_resp.status_code == 204
