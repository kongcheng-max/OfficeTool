import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestNeo4jClient:
    """Tests for Neo4jClient — all mocked, no real Neo4j."""

    def test_constructor_reads_settings(self):
        """Neo4jClient uses config defaults when no args given."""
        from app.config import settings
        from app.core.neo4j import Neo4jClient

        with patch("app.core.neo4j.AsyncGraphDatabase") as mock_db:
            Neo4jClient()
            mock_db.driver.assert_called_once_with(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
            )

    def test_constructor_respects_args(self):
        """Explicit args override settings."""
        from app.core.neo4j import Neo4jClient

        with patch("app.core.neo4j.AsyncGraphDatabase") as mock_db:
            Neo4jClient(uri="bolt://custom:7687", user="u", password="p")
            mock_db.driver.assert_called_once_with(
                "bolt://custom:7687", auth=("u", "p"),
            )

    @pytest.mark.asyncio
    async def test_run_executes_cypher(self):
        """run() executes Cypher and returns record dicts."""
        from app.core.neo4j import Neo4jClient

        mock_record = MagicMock()
        mock_record.data.return_value = {"name": "张三", "type": "person"}
        mock_result = AsyncMock()
        mock_result.data = AsyncMock(return_value=[{"name": "张三", "type": "person"}])
        mock_session = AsyncMock()
        mock_session.run = AsyncMock(return_value=mock_result)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        mock_driver = MagicMock()
        mock_driver.session.return_value = mock_session

        with patch("app.core.neo4j.AsyncGraphDatabase") as mock_db:
            mock_db.driver.return_value = mock_driver
            client = Neo4jClient()
            client._driver = mock_driver

            result = await client.run("MATCH (n) RETURN n LIMIT 1", {"limit": 1})
            assert result == [{"name": "张三", "type": "person"}]
            mock_session.run.assert_awaited_once_with("MATCH (n) RETURN n LIMIT 1", {"limit": 1})

    @pytest.mark.asyncio
    async def test_ensure_indexes_creates_three_indexes(self):
        """ensure_indexes() runs 3 CREATE INDEX statements."""
        from app.core.neo4j import Neo4jClient

        mock_driver = MagicMock()
        mock_session = AsyncMock()
        mock_result = AsyncMock()
        mock_result.data = AsyncMock(return_value=[])
        mock_session.run = AsyncMock(return_value=mock_result)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)
        mock_driver.session.return_value = mock_session

        with patch("app.core.neo4j.AsyncGraphDatabase") as mock_db:
            mock_db.driver.return_value = mock_driver
            client = Neo4jClient()
            client._driver = mock_driver

            await client.ensure_indexes()
            assert mock_session.run.await_count == 3

    @pytest.mark.asyncio
    async def test_close(self):
        """close() closes the driver."""
        from app.core.neo4j import Neo4jClient

        mock_driver = MagicMock()
        mock_driver.close = AsyncMock()

        with patch("app.core.neo4j.AsyncGraphDatabase") as mock_db:
            mock_db.driver.return_value = mock_driver
            client = Neo4jClient()
            client._driver = mock_driver

            await client.close()
            mock_driver.close.assert_awaited_once()
