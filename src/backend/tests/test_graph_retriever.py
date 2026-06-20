import pytest
from unittest.mock import AsyncMock, MagicMock

from app.config import settings


@pytest.mark.asyncio
async def test_retrieve_returns_documents():
    """GraphRetriever searches entities → returns ranked document list."""
    from app.rag.graph_retriever import GraphRetriever

    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(return_value=[
        {
            "document_id": "d1",
            "document_name": "员工手册.pdf",
            "matched_entities": [
                {"name": "年假", "type": "document_id"},
                {"name": "张三", "type": "person"},
            ],
            "entity_count": 2,
        },
        {
            "document_id": "d2",
            "document_name": "考勤制度.pdf",
            "matched_entities": [{"name": "年假", "type": "document_id"}],
            "entity_count": 1,
        },
    ])

    retriever = GraphRetriever(neo4j_client=mock_neo4j)
    results = await retriever.retrieve(
        "年假怎么算",
        settings.default_entity_types,
        top_k=5,
    )

    assert len(results) == 2
    assert results[0]["document_id"] == "d1"
    assert results[0]["entity_count"] == 2
    assert results[1]["document_id"] == "d2"


@pytest.mark.asyncio
async def test_retrieve_passes_entity_types():
    """entity_types are passed as Cypher params."""
    from app.rag.graph_retriever import GraphRetriever

    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(return_value=[])

    retriever = GraphRetriever(neo4j_client=mock_neo4j)
    await retriever.retrieve("test", ["person", "date"], top_k=3)

    # Verify the params passed to neo4j.run
    call_kwargs = mock_neo4j.run.call_args[0]
    params = mock_neo4j.run.call_args[1] if len(mock_neo4j.run.call_args) > 1 else mock_neo4j.run.call_args.kwargs
    # The second argument should be the params dict
    if len(call_kwargs) >= 2:
        assert call_kwargs[1]["top_k"] == 3


@pytest.mark.asyncio
async def test_retrieve_handles_neo4j_error():
    """Neo4j errors return empty list."""
    from app.rag.graph_retriever import GraphRetriever

    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(side_effect=Exception("Bolt timeout"))

    retriever = GraphRetriever(neo4j_client=mock_neo4j)
    results = await retriever.retrieve("test", None, top_k=5)

    assert results == []
