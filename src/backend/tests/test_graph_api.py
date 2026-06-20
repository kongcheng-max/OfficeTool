import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient

from app.main import app
from app.api.v1.graph import get_neo4j


@pytest.mark.asyncio
async def test_graph_search(async_client: AsyncClient):
    """GET /graph/search returns document matches."""
    with patch("app.api.v1.graph.GraphRetriever") as mock_gr:
        mock_instance = MagicMock()
        mock_instance.retrieve = AsyncMock(return_value=[
            {"document_id": str(uuid.uuid4()), "document_name": "test.pdf",
             "matched_entities": [{"name": "年假", "type": "document_id"}], "entity_count": 1},
        ])
        mock_gr.return_value = mock_instance

        resp = await async_client.get("/api/v1/graph/search?q=年假&top_k=5")
        assert resp.status_code == 200
        data = resp.json()
        assert "results" in data
        assert len(data["results"]) == 1


@pytest.mark.asyncio
async def test_graph_search_missing_q(async_client: AsyncClient):
    """GET /graph/search without q returns empty."""
    resp = await async_client.get("/api/v1/graph/search")
    assert resp.status_code == 200
    assert resp.json()["results"] == []


@pytest.mark.asyncio
async def test_graph_entities(async_client: AsyncClient):
    """GET /graph/entities returns entity list."""
    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(return_value=[
        {"name": "张三", "type": "person"},
        {"name": "财务部", "type": "organization"},
    ])
    app.dependency_overrides[get_neo4j] = lambda: mock_neo4j

    try:
        resp = await async_client.get("/api/v1/graph/entities")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, dict)
        assert "entities" in data
        entities = data["entities"]
        assert isinstance(entities, list)
        assert len(entities) == 2
    finally:
        app.dependency_overrides.pop(get_neo4j, None)


@pytest.mark.asyncio
async def test_document_entities(async_client: AsyncClient):
    """GET /graph/documents/{id}/entities returns entities for a document."""
    doc_id = str(uuid.uuid4())

    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(side_effect=[
        [{"name": "张三", "type": "person"}],   # entities_records
        [],                                      # relations_records
    ])
    app.dependency_overrides[get_neo4j] = lambda: mock_neo4j

    try:
        resp = await async_client.get(f"/api/v1/graph/documents/{doc_id}/entities")
        assert resp.status_code == 200
        data = resp.json()
        assert "entities" in data
        assert len(data["entities"]) == 1
    finally:
        app.dependency_overrides.pop(get_neo4j, None)
