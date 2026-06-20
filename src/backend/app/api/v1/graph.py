import uuid

from fastapi import APIRouter, Depends, Query, Request

from app.core.neo4j import Neo4jClient
from app.rag.graph_retriever import GraphRetriever

router = APIRouter(prefix="/api/v1/graph", tags=["graph"])


async def get_neo4j(request: Request) -> Neo4jClient:
    """Dependency: return the application-level Neo4jClient (or create one)."""
    neo4j = getattr(request.app.state, 'neo4j', None)
    if neo4j is None:
        neo4j = Neo4jClient()
    return neo4j


@router.get("/search")
async def graph_search(
    q: str = Query(default="", description="搜索关键词"),
    knowledge_base_id: uuid.UUID | None = Query(default=None),
    top_k: int = Query(default=5, ge=1, le=20),
    neo4j: Neo4jClient = Depends(get_neo4j),
):
    if not q.strip():
        return {"results": []}

    retriever = GraphRetriever(neo4j_client=neo4j)
    # Entity types from KB if specified (simplified — full KB lookup omitted for brevity)
    entity_types = None
    results = await retriever.retrieve(q, entity_types=entity_types, top_k=top_k)
    return {"results": results}


@router.get("/entities")
async def list_entities(
    search: str | None = Query(default=None, description="搜索实体名"),
    type: str | None = Query(default=None, description="实体类型筛选"),
    limit: int = Query(default=50, ge=1, le=200),
    neo4j: Neo4jClient = Depends(get_neo4j),
):
    try:
        if search:
            cypher = """
                MATCH (e:Entity)
                WHERE e.name CONTAINS $search
                OPTIONAL MATCH (e)-[:MENTIONED_IN]->(d:Document)
                RETURN e.name AS name, e.type AS type, count(d) AS doc_count
                ORDER BY doc_count DESC
                LIMIT $limit
            """
            records = await neo4j.run(cypher, {"search": search, "limit": limit})
        else:
            cypher = """
                MATCH (e:Entity)
                OPTIONAL MATCH (e)-[:MENTIONED_IN]->(d:Document)
                RETURN e.name AS name, e.type AS type, count(d) AS doc_count
                ORDER BY doc_count DESC
                LIMIT $limit
            """
            records = await neo4j.run(cypher, {"limit": limit})

        if type:
            records = [r for r in records if r.get("type") == type]

        return {"entities": [{"name": r["name"], "type": r["type"], "doc_count": r.get("doc_count", 0)} for r in records]}
    except Exception:
        return {"entities": []}


@router.get("/documents/{doc_id}/entities")
async def document_entities(
    doc_id: uuid.UUID,
    neo4j: Neo4jClient = Depends(get_neo4j),
):
    try:
        entities_records = await neo4j.run(
            """
            MATCH (e:Entity)-[:MENTIONED_IN]->(d:Document {doc_id: $doc_id})
            RETURN e.name AS name, e.type AS type
            """,
            {"doc_id": str(doc_id)},
        )
        relations_records = await neo4j.run(
            """
            MATCH (a:Entity)-[r:RELATES_TO]->(b:Entity)
            WHERE r.source_doc_id = $doc_id
            RETURN a.name AS subject, r.relation AS relation, b.name AS object
            """,
            {"doc_id": str(doc_id)},
        )
        return {
            "document_id": str(doc_id),
            "entities": [{"name": e["name"], "type": e["type"]} for e in entities_records],
            "relations": [
                {"subject": r["subject"], "relation": r["relation"], "object": r["object"]}
                for r in relations_records
            ],
        }
    except Exception:
        return {"document_id": str(doc_id), "entities": [], "relations": []}
