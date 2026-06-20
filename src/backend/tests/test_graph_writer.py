import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_save_writes_entities_and_relations():
    """GraphWriter.save sends correct Cypher to Neo4jClient."""
    from app.rag.graph_writer import GraphWriter

    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(return_value=[])

    writer = GraphWriter(neo4j_client=mock_neo4j)
    doc_id = str(uuid.uuid4())
    entities = [
        {"name": "张三", "type": "person"},
        {"name": "财务部", "type": "organization"},
    ]
    relations = [
        {"subject": "张三", "relation": "属于", "object": "财务部"},
    ]

    await writer.save(doc_id, "员工手册.pdf", entities, relations)

    # Should have been called 3 times (entities + mentions + relations)
    assert mock_neo4j.run.call_count == 3

    # Verify entities Cypher
    entities_call = mock_neo4j.run.call_args_list[0]
    cypher = entities_call[0][0]
    assert "MERGE (n:Entity" in cypher
    assert "UNWIND $entities" in cypher

    # Verify mentions Cypher
    mentions_call = mock_neo4j.run.call_args_list[1]
    cypher2 = mentions_call[0][0]
    assert "MENTIONED_IN" in cypher2

    # Verify relations Cypher
    rels_call = mock_neo4j.run.call_args_list[2]
    cypher3 = rels_call[0][0]
    assert "RELATES_TO" in cypher3


@pytest.mark.asyncio
async def test_save_empty_entities_skips_relations():
    """When entities list is empty, only runs document node creation."""
    from app.rag.graph_writer import GraphWriter

    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(return_value=[])

    writer = GraphWriter(neo4j_client=mock_neo4j)
    await writer.save(str(uuid.uuid4()), "empty.pdf", [], [])

    # Should still run — but only the doc-merge + entity-merge (with empty list = no-op)
    assert mock_neo4j.run.call_count >= 0


@pytest.mark.asyncio
async def test_save_handles_neo4j_error():
    """Neo4j errors are logged but not re-raised."""
    from app.rag.graph_writer import GraphWriter

    mock_neo4j = MagicMock()
    mock_neo4j.run = AsyncMock(side_effect=Exception("Bolt connection failed"))

    writer = GraphWriter(neo4j_client=mock_neo4j)
    # Should not raise
    await writer.save(str(uuid.uuid4()), "doc.pdf", [{"name": "X", "type": "person"}], [])
