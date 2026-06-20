import logging
import re

from app.config import settings
from app.core.neo4j import Neo4jClient

logger = logging.getLogger(__name__)

GRAPH_SEARCH_CYPHER = """
UNWIND $keywords AS keyword
MATCH (e:Entity)
WHERE e.name CONTAINS keyword
  AND ($types IS NULL OR e.type IN $types)
MATCH (e)-[:MENTIONED_IN]->(d:Document)
RETURN d.doc_id AS document_id,
       d.filename AS document_name,
       collect(DISTINCT {name: e.name, type: e.type})[0..5] AS matched_entities,
       count(DISTINCT e) AS entity_count
ORDER BY entity_count DESC
LIMIT $top_k
"""


class GraphRetriever:
    """Retrieves relevant documents via graph traversal of extracted entities.

    Strategy:
    1. Split query into keywords (2+ character Chinese/English tokens).
    2. Search entities whose name CONTAINS any keyword.
    3. Traverse MENTIONED_IN edges to find documents.
    4. Return documents ranked by entity match count.
    """

    def __init__(self, neo4j_client: Neo4jClient | None = None):
        self.neo4j = neo4j_client or Neo4jClient()

    async def retrieve(
        self,
        query: str,
        entity_types: list[str] | None = None,
        top_k: int = 5,
    ) -> list[dict]:
        """Search graph for documents matching *query* via entity names."""
        keywords = self._tokenize(query)
        if not keywords:
            return []

        try:
            records = await self.neo4j.run(
                GRAPH_SEARCH_CYPHER,
                {
                    "keywords": keywords,
                    "types": entity_types or None,
                    "top_k": top_k,
                },
            )
            logger.debug("Graph search returned %d documents for query %r", len(records), query)
            return records
        except Exception:
            logger.warning("Graph search failed for query %r", query, exc_info=True)
            return []

    @staticmethod
    def _tokenize(query: str) -> list[str]:
        """Split query into meaningful keywords (>=2 chars)."""
        # Keep CJK characters and alphanumeric tokens
        tokens = re.findall(r'[一-鿿]+|[a-zA-Z0-9]+', query)
        return [t for t in tokens if len(t) >= 2]
