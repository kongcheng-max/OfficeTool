import logging
from neo4j import AsyncGraphDatabase, AsyncDriver

from app.config import settings

logger = logging.getLogger(__name__)


class Neo4jClient:
    """Async Bolt driver wrapper for Neo4j graph database."""

    def __init__(
        self,
        uri: str | None = None,
        user: str | None = None,
        password: str | None = None,
    ):
        uri = uri or settings.neo4j_uri
        user = user or settings.neo4j_user
        password = password or settings.neo4j_password
        self._driver: AsyncDriver = AsyncGraphDatabase.driver(uri, auth=(user, password))

    async def run(self, cypher: str, params: dict | None = None) -> list[dict]:
        """Execute a Cypher query and return all records as a list of dicts."""
        async with self._driver.session() as session:
            result = await session.run(cypher, params or {})
            return await result.data()

    async def ensure_indexes(self) -> None:
        """Create Neo4j indexes for Entity nodes (idempotent)."""
        indexes = [
            "CREATE INDEX entity_name_idx IF NOT EXISTS FOR (e:Entity) ON (e.name)",
            "CREATE INDEX entity_type_idx IF NOT EXISTS FOR (e:Entity) ON (e.type)",
            "CREATE INDEX entity_doc_idx  IF NOT EXISTS FOR (e:Entity) ON (e.source_doc_id)",
        ]
        for idx in indexes:
            try:
                await self.run(idx)
                logger.debug("Neo4j index ensured: %s", idx)
            except Exception:
                logger.debug("Neo4j index already exists (or unavailable): %s", idx)

    async def close(self) -> None:
        """Close the Bolt driver connection pool."""
        await self._driver.close()
