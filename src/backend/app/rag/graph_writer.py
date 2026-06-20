import logging

from app.core.neo4j import Neo4jClient

logger = logging.getLogger(__name__)

ENTITIES_CYPHER = """
UNWIND $entities AS e
MERGE (n:Entity {name: e.name, type: e.type})
ON CREATE SET n.id = randomUUID(), n.source_doc_id = $doc_id
"""

MENTIONS_CYPHER = """
UNWIND $entities AS e
MATCH (n:Entity {name: e.name, type: e.type})
MERGE (d:Document {doc_id: $doc_id})
ON CREATE SET d.filename = $filename
MERGE (n)-[:MENTIONED_IN]->(d)
"""

RELATIONS_CYPHER = """
UNWIND $relations AS r
MATCH (a:Entity {name: r.subject})
MATCH (b:Entity {name: r.object})
MERGE (a)-[rel:RELATES_TO {relation: r.relation}]->(b)
ON CREATE SET rel.source_doc_id = $doc_id, rel.confidence = 1.0
"""


class GraphWriter:
    """Writes extracted entities and relations into Neo4j.

    Three separate Cypher statements are run in sequence:
    1. MERGE entity nodes (idempotent — same name+type → same node)
    2. MERGE Document reference + MENTIONED_IN edges
    3. MERGE RELATES_TO edges between entities
    """

    def __init__(self, neo4j_client: Neo4jClient | None = None):
        self.neo4j = neo4j_client or Neo4jClient()

    async def save(
        self,
        doc_id: str,
        doc_filename: str,
        entities: list[dict],
        relations: list[dict],
    ) -> None:
        """Persist entities and relations for one document."""
        try:
            # 1. Merge entity nodes
            if entities:
                await self.neo4j.run(ENTITIES_CYPHER, {"entities": entities, "doc_id": doc_id})

            # 2. Create MENTIONED_IN edges
            if entities:
                await self.neo4j.run(
                    MENTIONS_CYPHER,
                    {"entities": entities, "doc_id": doc_id, "filename": doc_filename},
                )

            # 3. Create RELATES_TO edges
            if relations:
                await self.neo4j.run(RELATIONS_CYPHER, {"relations": relations, "doc_id": doc_id})

            logger.info(
                "Graph written for doc %s: %d entities, %d relations",
                doc_id, len(entities), len(relations),
            )
        except Exception:
            logger.warning(
                "Graph write failed for doc %s — continuing", doc_id, exc_info=True,
            )
