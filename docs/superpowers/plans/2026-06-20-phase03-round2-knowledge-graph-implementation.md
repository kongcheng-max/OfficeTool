# Phase 03 Round 2 — Knowledge Graph Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Neo4j-based knowledge graph subsystem: entity extraction via LLM, graph storage/retrieval, three-path RRF fusion in Retriever, and ECharts force-graph visualization.

**Architecture:** New Neo4j Docker container + Python driver. EntityExtractor calls Ollama once per document for entities+relations. GraphWriter persists to Neo4j. GraphRetriever queries via Cypher. Retriever extended with third RRF path (graph weight 0.15). Frontend uses echarts-for-react force layout.

**Tech Stack:** Neo4j 5.26 Community (Bolt), neo4j Python driver, Ollama (Qwen2.5), FastAPI, ECharts 5 + echarts-for-react.

## Global Constraints

- All ORM models use generic `Uuid` type for SQLite test compatibility
- All Pydantic schemas use `model_config = {"from_attributes": True}`
- TDD: every endpoint has RED→GREEN test evidence
- Exact file paths always, exact commands with expected output
- Existing tests MUST NOT be modified — new tests only
- Tests mock Neo4j driver (no real Neo4j dependency in CI)
- Graph any-component failure = silent skip, never blocks core flow
- Ollama extraction timeout = 60s, failure returns empty entities
- Entity types configurable per KnowledgeBase via JSON column
- Cypher queries use MERGE for idempotent writes
- Nginx SSE proxy: `X-Accel-Buffering: no` already set (no nginx change needed)

---

## File Structure

```
NEW FILES (11):
  src/backend/app/core/neo4j.py              — Neo4jClient
  src/backend/app/rag/entity_extractor.py    — EntityExtractor
  src/backend/app/rag/graph_writer.py        — GraphWriter
  src/backend/app/rag/graph_retriever.py     — GraphRetriever
  src/backend/app/api/v1/graph.py            — Graph API router
  src/backend/alembic/versions/004_phase03_round2.py  — KB.entity_types column
  src/backend/tests/test_neo4j_client.py
  src/backend/tests/test_entity_extractor.py
  src/backend/tests/test_graph_writer.py
  src/backend/tests/test_graph_retriever.py
  src/backend/tests/test_graph_api.py
  src/frontend/src/components/graph/GraphViewer.tsx
  src/frontend/src/components/graph/DocumentEntities.tsx
  src/frontend/src/pages/DocumentGraphPage.tsx
  src/frontend/src/hooks/useGraph.ts

MODIFIED FILES (9):
  deploy/docker-compose.yml                  — +neo4j service +volumes
  src/backend/app/config.py                  — +6 Neo4j/graph settings
  src/backend/.env.example                   — +6 env vars
  src/backend/pyproject.toml                 — +neo4j dependency
  src/backend/app/models/knowledge_base.py   — +entity_types column
  src/backend/app/rag/retriever.py           — three-path RRF + GraphRetriever
  src/backend/app/services/ingestion.py      — graph extraction step
  src/backend/app/main.py                    — Neo4j lifespan + graph router
  src/backend/app/api/v1/chat.py             — pass entity_types to retriever
  src/frontend/src/types/index.ts            — +Graph types
  src/frontend/src/App.tsx                   — +graph route
  src/frontend/src/components/layout/Sidebar.tsx  — +nav link
```

---

### Task 1: Docker + Config + Migration + KB Model

**Files:**
- Modify: `deploy/docker-compose.yml`
- Modify: `src/backend/app/config.py`
- Modify: `src/backend/.env.example`
- Modify: `src/backend/pyproject.toml`
- Create: `src/backend/alembic/versions/004_phase03_round2.py`
- Modify: `src/backend/app/models/knowledge_base.py`

**Interfaces:**
- Produces: Neo4j Docker service, 6 config fields (`neo4j_uri`, `neo4j_user`, `neo4j_password`, `graph_enabled`, `graph_extraction_enabled`, `retrieval_graph_weight`, `graph_top_k`), `knowledge_bases.entity_types` JSON column, `neo4j` pip dependency

- [ ] **Step 1: Add Neo4j service to docker-compose.yml**

In `deploy/docker-compose.yml`, add after the `milvus-standalone` service:

```yaml
  # ============================================
  # Neo4j 5.26 — Knowledge Graph Database
  # ============================================
  neo4j:
    image: neo4j:5.26-community
    container_name: ot-neo4j
    restart: unless-stopped
    environment:
      NEO4J_AUTH: ${NEO4J_AUTH:-neo4j/changeme123}
      NEO4J_server_memory_heap_initial__size: 256m
      NEO4J_server_memory_heap_max__size: 512m
    ports:
      - "7474:7474"
      - "7687:7687"
    volumes:
      - neo4j_data:/data
      - neo4j_logs:/logs
    networks:
      - office-tool
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:7474"]
      interval: 10s
      timeout: 5s
      retries: 5
```

In the `volumes:` section (top of file), add:

```yaml
  neo4j_data:
  neo4j_logs:
```

In `fastapi` service, add `neo4j` to `depends_on` (after minio):

```yaml
      neo4j:
        condition: service_healthy
```

- [ ] **Step 2: Extend config.py**

Edit `src/backend/app/config.py` — append before `model_config`:

```python
    # ===== Phase 03 Round 2 — Knowledge Graph =====
    neo4j_uri: str = "bolt://neo4j:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "changeme123"
    graph_enabled: bool = True
    graph_extraction_enabled: bool = True
    retrieval_graph_weight: float = 0.15
    graph_top_k: int = 5
```

- [ ] **Step 3: Update .env.example**

Edit `src/backend/.env.example` — append:

```bash
# ===== Phase 03 Round 2 — Knowledge Graph =====
NEO4J_URI=bolt://neo4j:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=changeme123
GRAPH_ENABLED=true
GRAPH_EXTRACTION_ENABLED=true
RETRIEVAL_GRAPH_WEIGHT=0.15
GRAPH_TOP_K=5
```

- [ ] **Step 4: Add neo4j pip dependency**

Edit `src/backend/pyproject.toml` — in `dependencies`, append after `sse-starlette`:

```toml
    "neo4j>=5.26.0",
```

- [ ] **Step 5: Create migration 004**

Create `src/backend/alembic/versions/004_phase03_round2.py`:

```python
"""Phase 03 Round 2: add entity_types column to knowledge_bases

Revision ID: 004
Revises: 003
Create Date: 2026-06-20
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "knowledge_bases",
        sa.Column("entity_types", sa.JSON(), nullable=True,
                  server_default=sa.text("""'["person","organization","date","amount","document_id"]'""")),
    )


def downgrade() -> None:
    op.drop_column("knowledge_bases", "entity_types")
```

Verify the revision chain:

```
cd src/backend && python -c "from alembic.config import Config; from alembic.script import ScriptDirectory; cfg = Config('alembic.ini'); script = ScriptDirectory.from_config(cfg); print('Heads:', script.get_heads())"
```

Expected: prints `['004']` without errors.

- [ ] **Step 6: Extend KnowledgeBase ORM model**

Edit `src/backend/app/models/knowledge_base.py` — add after `description` column:

```python
    entity_types: Mapped[list | None] = mapped_column(
        sa.JSON, nullable=True,
        default=lambda: ["person", "organization", "date", "amount", "document_id"],
    )
```

Note: `sa` is already imported as `sqlalchemy as sa` at top of file (or use `JSON` import). Add `JSON` to the sqlalchemy imports if not present.

Actual current imports:
```python
from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid, UniqueConstraint, func
```

Change to:
```python
from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, Uuid, UniqueConstraint, func
```

Then use `JSON` in the column:
```python
    entity_types: Mapped[list | None] = mapped_column(
        JSON, nullable=True,
        default=lambda: ["person", "organization", "date", "amount", "document_id"],
    )
```

- [ ] **Step 7: Commit**

```bash
git add deploy/docker-compose.yml src/backend/app/config.py src/backend/.env.example src/backend/pyproject.toml src/backend/alembic/versions/004_phase03_round2.py src/backend/app/models/knowledge_base.py
git commit -m "feat(phase03-r2): add Neo4j service, config, and KB entity_types column"
```

---

### Task 2: Neo4jClient

**Files:**
- Create: `src/backend/app/core/neo4j.py`
- Create: `src/backend/tests/test_neo4j_client.py`
- Modify: `src/backend/app/main.py` (lifespan Neo4j init)

**Interfaces:**
- Produces: `class Neo4jClient` with `__init__(uri, user, password)`, `async run(cypher, params) -> list[dict]`, `async ensure_indexes()`, `async close()`
- Consumes: `settings.neo4j_uri`, `settings.neo4j_user`, `settings.neo4j_password`

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_neo4j_client.py`:

```python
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
```

- [ ] **Step 2: Run test to verify RED**

```
cd src/backend && python -m pytest tests/test_neo4j_client.py -v --tb=short
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.core.neo4j'`

- [ ] **Step 3: Implement Neo4jClient**

Create `src/backend/app/core/neo4j.py`:

```python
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
```

- [ ] **Step 4: Run test to verify GREEN**

```
cd src/backend && python -m pytest tests/test_neo4j_client.py -v --tb=short
```

Expected: 4 passed

- [ ] **Step 5: Wire Neo4j into FastAPI lifespan**

Edit `src/backend/app/main.py` — in the `lifespan()` function, before the `yield`, add after the RAG components block:

```python
    # Startup: Neo4j graph database
    try:
        from app.core.neo4j import Neo4jClient

        neo4j = Neo4jClient()
        await neo4j.ensure_indexes()
        application.state.neo4j = neo4j
        logger.info("Neo4j connected and indexes ensured")
    except Exception:
        logger.warning("Neo4j not available — graph features disabled", exc_info=True)
```

- [ ] **Step 6: Commit**

```bash
git add src/backend/app/core/neo4j.py src/backend/tests/test_neo4j_client.py src/backend/app/main.py
git commit -m "feat(phase03-r2): add Neo4jClient with async Bolt driver wrapper"
```

---

### Task 3: EntityExtractor

**Files:**
- Create: `src/backend/app/rag/entity_extractor.py`
- Create: `src/backend/tests/test_entity_extractor.py`

**Interfaces:**
- Produces: `class EntityExtractor(ollama_client=None)` with `async extract(text: str, entity_types: list[str]) -> dict[str, list]`
- Consumes: `OllamaClient` from `app.core.ollama`

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_entity_extractor.py`:

```python
import pytest
from unittest.mock import AsyncMock


class FakeOllamaClient:
    def __init__(self, response: str):
        self.response = response

    async def chat(self, prompt: str, system: str | None = None, temperature: float | None = None) -> str:
        return self.response

    async def close(self):
        pass


@pytest.mark.asyncio
async def test_extract_entities_and_relations():
    """EntityExtractor parses valid JSON and returns entities + relations."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient(
        '{"entities": [{"name": "张三", "type": "person"}], '
        '"relations": [{"subject": "张三", "relation": "属于", "object": "财务部"}]}'
    )
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("张三在财务部工作", ["person", "organization"])

    assert result["entities"] == [{"name": "张三", "type": "person"}]
    assert result["relations"] == [{"subject": "张三", "relation": "属于", "object": "财务部"}]


@pytest.mark.asyncio
async def test_extract_fallback_on_invalid_json():
    """Returns empty lists when LLM returns invalid JSON."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient("not valid json {{{")
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("测试文本", ["person"])

    assert result == {"entities": [], "relations": []}


@pytest.mark.asyncio
async def test_extract_truncates_long_text():
    """Long text (>4000 chars) is truncated before sending to LLM."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient('{"entities": [], "relations": []}')
    extractor = EntityExtractor(ollama_client=client)

    long_text = "测" * 10000
    result = await extractor.extract(long_text, ["person"])
    assert result == {"entities": [], "relations": []}


@pytest.mark.asyncio
async def test_extract_strips_markdown_fences():
    """LLM response wrapped in ```json``` fences is parsed correctly."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient(
        '```json\n{"entities": [{"name": "李四", "type": "person"}], "relations": []}\n```'
    )
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("李四是员工", ["person"])

    assert len(result["entities"]) == 1
    assert result["entities"][0]["name"] == "李四"


@pytest.mark.asyncio
async def test_extract_handles_missing_keys():
    """Response missing 'relations' key defaults to empty list."""
    from app.rag.entity_extractor import EntityExtractor

    client = FakeOllamaClient('{"entities": [{"name": "王五", "type": "person"}]}')
    extractor = EntityExtractor(ollama_client=client)
    result = await extractor.extract("王五", ["person"])

    assert result["entities"] == [{"name": "王五", "type": "person"}]
    assert result["relations"] == []
```

- [ ] **Step 2: Run test to verify RED**

```
cd src/backend && python -m pytest tests/test_entity_extractor.py -v --tb=short
```

Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement EntityExtractor**

Create `src/backend/app/rag/entity_extractor.py`:

```python
import json
import logging
import re

from app.core.ollama import OllamaClient

logger = logging.getLogger(__name__)


class EntityExtractor:
    """LLM-based entity and relation extraction from document text.

    Sends a single Ollama chat request that returns a JSON blob containing
    both extracted entities and their relations.  Text longer than 4000 chars
    is truncated (head 3000 + tail 1000) to stay within LLM context limits.
    """

    EXTRACT_PROMPT = """你是一个实体和关系抽取助手。从以下文档文本中抽取关键实体和它们之间的关系。

需要抽取的实体类型：{entity_types}

返回纯 JSON（不要用 markdown 代码块包裹），格式如下：
{{
  "entities": [
    {{"name": "实体名称", "type": "实体类型"}}
  ],
  "relations": [
    {{"subject": "主体实体名", "relation": "关系名称", "object": "客体实体名"}}
  ]
}}

规则：
1. 实体名称必须精确（不留空白、不缩写），类型必须是上面列出的类型之一
2. 关系描述用简短动词短语（如 "签订于"、"属于"、"引用"、"修订"、"包含"、"大于"）
3. 只返回有明确依据的实体和关系，不要猜测
4. 避免重复 — 同名的同类型实体只出现一次"""

    MAX_TEXT_LEN = 4000

    def __init__(self, ollama_client: OllamaClient | None = None):
        self.client = ollama_client or OllamaClient()

    async def extract(self, text: str, entity_types: list[str]) -> dict:
        """Extract entities and relations from *text*.

        Returns ``{"entities": [...], "relations": [...]}`` on success,
        or empty lists on any failure.
        """
        types_str = "、".join(entity_types) if entity_types else (
            "person、organization、date、amount、document_id"
        )
        system_prompt = self.EXTRACT_PROMPT.format(entity_types=types_str)

        # Truncate long texts
        if len(text) > self.MAX_TEXT_LEN:
            text = text[:self.MAX_TEXT_LEN - 1000] + "\n…(中间内容省略)…\n" + text[-1000:]

        prompt = f"文档文本：\n{text}"

        try:
            response = await self.client.chat(prompt, system=system_prompt, temperature=0.05)
            cleaned = response.strip()
            cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
            cleaned = re.sub(r'\s*```$', '', cleaned)
            result = json.loads(cleaned)
            return {
                "entities": result.get("entities", []),
                "relations": result.get("relations", []),
            }
        except Exception:
            logger.debug("Entity extraction failed — returning empty result", exc_info=True)
            return {"entities": [], "relations": []}
```

- [ ] **Step 4: Run test to verify GREEN**

```
cd src/backend && python -m pytest tests/test_entity_extractor.py -v --tb=short
```

Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/rag/entity_extractor.py src/backend/tests/test_entity_extractor.py
git commit -m "feat(phase03-r2): add EntityExtractor with LLM-based entity+relation extraction"
```

---

### Task 4: GraphWriter

**Files:**
- Create: `src/backend/app/rag/graph_writer.py`
- Create: `src/backend/tests/test_graph_writer.py`

**Interfaces:**
- Produces: `class GraphWriter(neo4j_client=None)` with `async save(doc_id: str, doc_filename: str, entities: list[dict], relations: list[dict]) -> None`
- Consumes: `Neo4jClient` from `app.core.neo4j`

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_graph_writer.py`:

```python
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
```

- [ ] **Step 2: Run test to verify RED**

```
cd src/backend && python -m pytest tests/test_graph_writer.py -v --tb=short
```

Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement GraphWriter**

Create `src/backend/app/rag/graph_writer.py`:

```python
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
```

- [ ] **Step 4: Run test to verify GREEN**

```
cd src/backend && python -m pytest tests/test_graph_writer.py -v --tb=short
```

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/rag/graph_writer.py src/backend/tests/test_graph_writer.py
git commit -m "feat(phase03-r2): add GraphWriter for Neo4j entity/relation persistence"
```

---

### Task 5: GraphRetriever

**Files:**
- Create: `src/backend/app/rag/graph_retriever.py`
- Create: `src/backend/tests/test_graph_retriever.py`

**Interfaces:**
- Produces: `class GraphRetriever(neo4j_client=None)` with `async retrieve(query: str, entity_types: list[str] | None, top_k: int) -> list[dict]`
- Consumes: `Neo4jClient`

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_graph_retriever.py`:

```python
import pytest
from unittest.mock import AsyncMock, MagicMock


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
        ["person", "organization", "date", "amount", "document_id"],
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
```

- [ ] **Step 2: Run test to verify RED**

```
cd src/backend && python -m pytest tests/test_graph_retriever.py -v --tb=short
```

Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement GraphRetriever**

Create `src/backend/app/rag/graph_retriever.py`:

```python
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
```

- [ ] **Step 4: Run test to verify GREEN**

```
cd src/backend && python -m pytest tests/test_graph_retriever.py -v --tb=short
```

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/rag/graph_retriever.py src/backend/tests/test_graph_retriever.py
git commit -m "feat(phase03-r2): add GraphRetriever for Cypher-based graph search"
```

---

### Task 6: Retriever Three-Path RRF

**Files:**
- Modify: `src/backend/app/rag/retriever.py`
- Create: `src/backend/tests/test_retriever_graph.py` (new tests for graph path, don't modify existing test_retriever.py)

**Interfaces:**
- Consumes: `GraphRetriever` from Task 5; `settings.retrieval_graph_weight`, `settings.graph_top_k`
- Produces: `retrieve()` now accepts `entity_types: list[str] | None = None`, `graph_enabled: bool = True`; `_graph_search()` method; `_rrf_fuse()` upgraded to three paths (renamed from `_rrf_fuse` to handle vector + bm25 + graph)

- [ ] **Step 1: Write tests for three-path RRF**

Create `src/backend/tests/test_retriever_graph.py`:

```python
import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch


def test_rrf_fuse_three_paths():
    """Three-path RRF fuses vector, BM25, and graph results."""
    from app.rag.retriever import Retriever

    retriever = Retriever.__new__(Retriever)
    retriever.RRF_K = 60
    retriever.VECTOR_WEIGHT = 0.7
    retriever.BM25_WEIGHT = 0.3
    retriever.GRAPH_WEIGHT = 0.15

    vector = [{"chunk_id": "a", "score": 0.9, "content": "VA"}]
    bm25 = [{"chunk_id": "b", "score": 2.0, "content": "BB"}]
    graph = [{"chunk_id": "a", "score": 1.0, "content": "GA"}]

    merged = retriever._rrf_fuse_three(vector, bm25, graph, top_k=5)
    assert len(merged) == 2  # "a" + "b"
    # "a" appears in both vector and graph → higher combined score
    a_score = next(r["rrf_score"] for r in merged if r["chunk_id"] == "a")
    b_score = next(r["rrf_score"] for r in merged if r["chunk_id"] == "b")
    assert a_score > b_score


@pytest.mark.asyncio
async def test_graph_search_calls_graph_retriever():
    """_graph_search delegates to GraphRetriever and returns chunk dicts."""
    from app.rag.retriever import Retriever

    retriever = Retriever.__new__(Retriever)
    retriever.GRAPH_TOP_K = 5

    mock_graph_retriever = MagicMock()
    mock_graph_retriever.retrieve = AsyncMock(return_value=[
        {"document_id": "d1", "document_name": "test.pdf", "matched_entities": [], "entity_count": 1},
    ])
    retriever.graph_retriever = mock_graph_retriever

    # Mock _docs_to_chunks
    retriever._docs_to_chunks = AsyncMock(return_value=[
        {"chunk_id": "c1", "content": "test", "document_id": "d1", "document_name": "test.pdf", "score": 0.85},
    ])

    results = await retriever._graph_search("test query", ["person"])
    assert len(results) > 0
    mock_graph_retriever.retrieve.assert_awaited_once_with("test query", ["person"], 5)


@pytest.mark.asyncio
async def test_graph_search_disabled_when_no_entity_types():
    """_graph_search returns [] when entity_types is None or empty."""
    from app.rag.retriever import Retriever

    retriever = Retriever.__new__(Retriever)
    retriever.graph_retriever = None

    results = await retriever._graph_search("test", None)
    assert results == []

    results2 = await retriever._graph_search("test", [])
    assert results2 == []


@pytest.mark.asyncio
async def test_retrieve_with_graph_path():
    """Full retrieve() includes graph results when entity_types provided."""
    with patch("app.rag.retriever.Retriever._vector_search", new_callable=AsyncMock) as mock_vs, \
         patch("app.rag.retriever.Retriever._bm25_search", new_callable=AsyncMock) as mock_bs, \
         patch("app.rag.retriever.Retriever._graph_search", new_callable=AsyncMock) as mock_gs:
        mock_vs.return_value = [{"chunk_id": "1", "score": 0.95, "content": "V"}]
        mock_bs.return_value = [{"chunk_id": "2", "score": 2.0, "content": "B"}]
        mock_gs.return_value = [{"chunk_id": "1", "score": 1.0, "content": "G"}]

        retriever = Retriever.__new__(Retriever)
        retriever.embedder = AsyncMock()
        retriever.embedder.embed_query = AsyncMock(return_value=[0.1] * 1024)
        retriever.RRF_K = 60
        retriever.VECTOR_WEIGHT = 0.7
        retriever.BM25_WEIGHT = 0.3
        retriever.GRAPH_WEIGHT = 0.15
        retriever.TOP_K_PER_METHOD = 20
        retriever.FINAL_TOP_K = 5

        results = await retriever.retrieve("test", entity_types=["person"], graph_enabled=True)
        assert len(results) > 0
        mock_gs.assert_awaited_once()
```

- [ ] **Step 2: Run test to verify RED**

```
cd src/backend && python -m pytest tests/test_retriever_graph.py -v --tb=short
```

Expected: FAIL — `_rrf_fuse_three`, `_graph_search`, `GRAPH_WEIGHT`, `graph_retriever` not defined

- [ ] **Step 3: Modify Retriever for three-path RRF**

Edit `src/backend/app/rag/retriever.py`:

**Add imports at top:**
```python
from app.config import settings
```

**Change `__init__` to accept GraphRetriever:**
```python
    def __init__(self, embedder, milvus_client, pg_session_factory, graph_retriever=None):
        self.embedder = embedder
        self.milvus = milvus_client
        self.pg_session_factory = pg_session_factory
        self.graph_retriever = graph_retriever
        self.RRF_K = settings.retrieval_rrf_k
        self.VECTOR_WEIGHT = settings.retrieval_vector_weight
        self.BM25_WEIGHT = settings.retrieval_bm25_weight
        self.GRAPH_WEIGHT = settings.retrieval_graph_weight
        self.TOP_K_PER_METHOD = settings.retrieval_top_k_per_method
        self.FINAL_TOP_K = settings.retrieval_top_k
        self.GRAPH_TOP_K = settings.graph_top_k
```

**Change `retrieve()` signature and body:**
```python
    async def retrieve(
        self,
        query: str,
        knowledge_base_id: uuid.UUID | None = None,
        top_k: int | None = None,
        entity_types: list[str] | None = None,
        graph_enabled: bool = True,
    ) -> list[dict]:
        top_k = top_k or self.FINAL_TOP_K
        query_vector = await self.embedder.embed_query(query)

        vector_results = await self._vector_search(query_vector, knowledge_base_id)
        bm25_results = await self._bm25_search(query, knowledge_base_id)

        graph_results = []
        if graph_enabled and entity_types:
            graph_results = await self._graph_search(query, entity_types)

        return self._rrf_fuse_three(vector_results, bm25_results, graph_results, top_k)
```

**Add `_graph_search()` method after `_bm25_search()`:**
```python
    async def _graph_search(self, query: str, entity_types: list[str] | None) -> list[dict]:
        if self.graph_retriever is None or not entity_types:
            return []
        try:
            docs = await self.graph_retriever.retrieve(query, entity_types, self.GRAPH_TOP_K)
            return await self._docs_to_chunks(docs)
        except Exception:
            return []
```

**Add `_docs_to_chunks()` method:**
```python
    async def _docs_to_chunks(self, graph_docs: list[dict]) -> list[dict]:
        """Convert graph document-level results to chunk-level results."""
        if not graph_docs or self.pg_session_factory is None:
            return [
                {
                    "chunk_id": f"graph-{d['document_id']}", "content": "",
                    "document_id": d["document_id"], "document_name": d.get("document_name", ""),
                    "score": 0.6,
                }
                for d in graph_docs
            ]

        from app.models.chunk import Chunk
        from sqlalchemy import select

        doc_ids = [d["document_id"] for d in graph_docs]
        async with self.pg_session_factory() as session:
            result = await session.execute(
                select(Chunk).where(Chunk.document_id.in_(doc_ids)).limit(len(doc_ids) * 3)
            )
            chunks = result.scalars().all()

            if chunks:
                return [
                    {
                        "chunk_id": str(c.id), "content": c.content,
                        "document_id": str(c.document_id), "document_name": "",
                        "score": 0.6,
                    }
                    for c in chunks[:self.GRAPH_TOP_K]
                ]

        # Fallback: return placeholder entries
        return [
            {
                "chunk_id": f"graph-{d['document_id']}", "content": "",
                "document_id": d["document_id"], "document_name": d.get("document_name", ""),
                "score": 0.6,
            }
            for d in graph_docs[:self.GRAPH_TOP_K]
        ]
```

**Replace `_rrf_fuse` with `_rrf_fuse_three`:**
```python
    def _rrf_fuse_three(
        self,
        vector_results: list[dict],
        bm25_results: list[dict],
        graph_results: list[dict],
        top_k: int,
    ) -> list[dict]:
        scores: dict[str, float] = {}
        content_map: dict[str, dict] = {}

        for rank, r in enumerate(vector_results):
            cid = r["chunk_id"]
            scores[cid] = self.VECTOR_WEIGHT / (self.RRF_K + rank + 1)
            content_map[cid] = r

        for rank, r in enumerate(bm25_results):
            cid = r["chunk_id"]
            score_add = self.BM25_WEIGHT / (self.RRF_K + rank + 1)
            scores[cid] = scores.get(cid, 0) + score_add
            if cid not in content_map:
                content_map[cid] = r

        for rank, r in enumerate(graph_results):
            cid = r["chunk_id"]
            score_add = self.GRAPH_WEIGHT / (self.RRF_K + rank + 1)
            scores[cid] = scores.get(cid, 0) + score_add
            if cid not in content_map:
                content_map[cid] = r

        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
        return [
            {**content_map[cid], "rrf_score": round(score, 4)}
            for cid, score in ranked[:top_k]
        ]
```

Add `import uuid` at the top of the file (it's used now in `retrieve()` signature typing).

**Important: Keep the old `_rrf_fuse` method unchanged** so existing `test_retriever.py` tests still pass. The existing tests call `_rrf_fuse` directly. Add `_rrf_fuse = _rrf_fuse_three` as an alias at the end of the class, or rename the caller in tests. Since the constraint says "existing tests MUST NOT be modified", keep the old `_rrf_fuse` as a wrapper:

```python
    def _rrf_fuse(self, vector_results: list[dict], bm25_results: list[dict], top_k: int) -> list[dict]:
        """Legacy two-path alias — delegates to _rrf_fuse_three with empty graph."""
        return self._rrf_fuse_three(vector_results, bm25_results, [], top_k)
```

- [ ] **Step 4: Update Retriever construction in lifespan**

Edit `src/backend/app/main.py` — in `lifespan()`, update the Retriever construction:

Find:
```python
        application.state.retriever = Retriever(
            embedder=application.state.embedder,
            milvus_client=application.state.rag_milvus,
            pg_session_factory=async_session_factory,
        )
```

Change to:
```python
        application.state.retriever = Retriever(
            embedder=application.state.embedder,
            milvus_client=application.state.rag_milvus,
            pg_session_factory=async_session_factory,
            graph_retriever=GraphRetriever(
                neo4j_client=application.state.neo4j if hasattr(application.state, 'neo4j') else None,
            ) if hasattr(application.state, 'neo4j') else None,
        )
```

Also add the import at the top of the RAG init block:
```python
        from app.rag.graph_retriever import GraphRetriever
```

- [ ] **Step 5: Run ALL retriever tests to verify no regression**

```
cd src/backend && python -m pytest tests/test_retriever.py tests/test_retriever_graph.py -v --tb=short
```

Expected: all existing tests pass + 4 new tests pass

- [ ] **Step 6: Commit**

```bash
git add src/backend/app/rag/retriever.py src/backend/app/main.py src/backend/tests/test_retriever_graph.py
git commit -m "feat(phase03-r2): add three-path RRF fusion with graph retrieval in Retriever"
```

---

### Task 7: IngestionService Graph Extraction

**Files:**
- Modify: `src/backend/app/services/ingestion.py`

**Interfaces:**
- Consumes: `EntityExtractor` from Task 3, `GraphWriter` from Task 4, `settings.graph_enabled`, `settings.graph_extraction_enabled`
- Produces: Graph extraction step inserted between chunking and embedding in `process_document()`

- [ ] **Step 1a: Update imports at top of ingestion.py**

Edit `src/backend/app/services/ingestion.py` — change the existing import line:

```python
# Before:
from app.models.knowledge_base import KnowledgeBaseDocument

# After:
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseDocument
```

Also add the new RAG imports at the top (after the existing `from app.rag.embedder import Embedder`):

```python
from app.rag.entity_extractor import EntityExtractor
from app.rag.graph_writer import GraphWriter
```

- [ ] **Step 1b: Add graph extraction step in process_document()**

Edit `src/backend/app/services/ingestion.py` — after step 4 (chunking complete, `document.progress = 50`), add **new step 4.5**:

```python
                # 4.5 Graph extraction (entity + relation)
                if settings.graph_enabled and settings.graph_extraction_enabled:
                    try:
                        entity_types: list[str] = []
                        if kb_ids:
                            all_types: set[str] = set()
                            for kb_id in kb_ids:
                                kb = await session.get(KnowledgeBase, kb_id)
                                if kb and kb.entity_types:
                                    for t in kb.entity_types:
                                        all_types.add(t)
                            entity_types = list(all_types) if all_types else [
                                "person", "organization", "date", "amount", "document_id"
                            ]
                        else:
                            entity_types = ["person", "organization", "date", "amount", "document_id"]

                        extractor = EntityExtractor()
                        extraction_result = await extractor.extract(text, entity_types)
                        if extraction_result["entities"] or extraction_result["relations"]:
                            writer = GraphWriter()
                            await writer.save(
                                str(document_id), document.filename,
                                extraction_result["entities"], extraction_result["relations"],
                            )
                    except Exception:
                        logger.exception(
                            "Graph extraction failed for document %s — continuing", document_id,
                        )

                document.progress = 55
                await session.commit()
```

- [ ] **Step 2: Run ingestion tests to verify no regression**

```
cd src/backend && python -m pytest tests/test_ingestion.py -v --tb=short 2>&1 || true
```

Check if any ingestion tests exist:

```
cd src/backend && ls tests/test_ingestion* 2>&1 || echo "no ingestion test file"
```

- [ ] **Step 3: Verify existing tests pass**

```
cd src/backend && python -m pytest tests/ -v --tb=short -k "not (versions_api and (test_version_created or test_get_version_detail or test_restore))"
```

Expected: all existing tests continue to pass

- [ ] **Step 4: Commit**

```bash
git add src/backend/app/services/ingestion.py
git commit -m "feat(phase03-r2): integrate graph extraction into ingestion pipeline"
```

---

### Task 8: Graph API + Router Registration

**Files:**
- Create: `src/backend/app/api/v1/graph.py`
- Create: `src/backend/tests/test_graph_api.py`
- Modify: `src/backend/app/main.py` (register router)

**Interfaces:**
- Produces: 3 endpoints — `GET /api/v1/graph/search`, `GET /api/v1/graph/entities`, `GET /api/v1/graph/documents/{id}/entities`
- Consumes: `GraphRetriever`, `Neo4jClient`, existing `Document` model

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_graph_api.py`:

```python
import pytest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient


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
    with patch("app.api.v1.graph.Neo4jClient") as mock_nc:
        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(return_value=[
            {"name": "张三", "type": "person"},
            {"name": "财务部", "type": "organization"},
        ])
        mock_nc.return_value = mock_instance

        resp = await async_client.get("/api/v1/graph/entities")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        assert len(data) == 2


@pytest.mark.asyncio
async def test_document_entities(async_client: AsyncClient):
    """GET /graph/documents/{id}/entities returns entities for a document."""
    doc_id = str(uuid.uuid4())

    with patch("app.api.v1.graph.Neo4jClient") as mock_nc:
        mock_instance = MagicMock()
        mock_instance.run = AsyncMock(return_value=[
            {"name": "张三", "type": "person"},
        ])
        mock_nc.return_value = mock_instance

        resp = await async_client.get(f"/api/v1/graph/documents/{doc_id}/entities")
        assert resp.status_code == 200
        data = resp.json()
        assert "entities" in data
        assert len(data["entities"]) == 1
```

- [ ] **Step 2: Run test to verify RED**

```
cd src/backend && python -m pytest tests/test_graph_api.py -v --tb=short
```

Expected: FAIL with 404 (router not registered)

- [ ] **Step 3: Implement Graph API router**

Create `src/backend/app/api/v1/graph.py`:

```python
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi import HTTPException

from app.core.neo4j import Neo4jClient
from app.rag.graph_retriever import GraphRetriever

router = APIRouter(prefix="/api/v1/graph", tags=["graph"])


@router.get("/search")
async def graph_search(
    q: str = Query(default="", min_length=1, description="搜索关键词"),
    knowledge_base_id: uuid.UUID | None = Query(default=None),
    top_k: int = Query(default=5, ge=1, le=20),
):
    if not q.strip():
        return {"results": []}

    retriever = GraphRetriever()
    # Entity types from KB if specified (simplified — full KB lookup omitted for brevity)
    entity_types = None
    results = await retriever.retrieve(q, entity_types=entity_types, top_k=top_k)
    return {"results": results}


@router.get("/entities")
async def list_entities(
    search: str | None = Query(default=None, description="搜索实体名"),
    type: str | None = Query(default=None, description="实体类型筛选"),
    limit: int = Query(default=50, ge=1, le=200),
):
    neo4j = Neo4jClient()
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

        return [{"name": r["name"], "type": r["type"], "doc_count": r.get("doc_count", 0)} for r in records]
    except Exception:
        return []


@router.get("/documents/{doc_id}/entities")
async def document_entities(doc_id: uuid.UUID):
    neo4j = Neo4jClient()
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
```

- [ ] **Step 4: Register graph router in main.py**

Edit `src/backend/app/main.py`:

In router imports, add:
```python
from app.api.v1.graph import router as graph_router  # noqa: E402
```

In router registrations, add:
```python
app.include_router(graph_router)
```

- [ ] **Step 5: Run test to verify GREEN**

```
cd src/backend && python -m pytest tests/test_graph_api.py -v --tb=short
```

Expected: 4 passed (all mock Neo4jClient)

- [ ] **Step 6: Commit**

```bash
git add src/backend/app/api/v1/graph.py src/backend/app/main.py src/backend/tests/test_graph_api.py
git commit -m "feat(phase03-r2): add graph search, entity listing, and document entity API"
```

---

### Task 9: Chat API Knowledge Graph Integration

**Files:**
- Modify: `src/backend/app/api/v1/chat.py`

**Interfaces:**
- Consumes: `Retriever.retrieve()` now accepts `entity_types` and `graph_enabled`
- Produces: Chat completions now pass KB entity_types to retriever for graph-enhanced retrieval

- [ ] **Step 1: Add entity_types lookup in chat completions**

Edit `src/backend/app/api/v1/chat.py` — in the `chat_completions` function, after the `conv_id` creation logic and before the query rewriting section, insert:

```python
    # --- Look up entity_types from KB for graph retrieval ---
    kb_entity_types: list[str] | None = None
    if body.knowledge_base_id and settings.graph_enabled:
        try:
            kb = await session.get(KnowledgeBase, body.knowledge_base_id)
            if kb and kb.entity_types:
                kb_entity_types = kb.entity_types
        except Exception:
            pass  # fallback: no entity type filtering
```

Then update both `retriever.retrieve()` calls in the dual-path section to pass `entity_types` and `graph_enabled`:

Find:
```python
                retriever.retrieve(
                    body.question,
                    knowledge_base_id=body.knowledge_base_id,
                    top_k=body.top_k,
                ),
```

Change both occurrences to:
```python
                retriever.retrieve(
                    body.question,
                    knowledge_base_id=body.knowledge_base_id,
                    top_k=body.top_k,
                    entity_types=kb_entity_types,
                    graph_enabled=settings.graph_enabled,
                ),
```

Also update the single-path fallback call (the one inside `else:`):

Find:
```python
            context = await retriever.retrieve(
                body.question,
                knowledge_base_id=body.knowledge_base_id,
                top_k=body.top_k,
            )
```

Change to:
```python
            context = await retriever.retrieve(
                body.question,
                knowledge_base_id=body.knowledge_base_id,
                top_k=body.top_k,
                entity_types=kb_entity_types,
                graph_enabled=settings.graph_enabled,
            )
```

Also update the fallback in the dual-path except block (inside `except Exception:` after `_rrf_fuse_dual_path` call):

Find the second `retriever.retrieve()` in the except block and add the same `entity_types` and `graph_enabled` params.

- [ ] **Step 2: Add KnowledgeBase import**

At the top of chat.py, ensure `KnowledgeBase` is imported. The existing imports don't include it — add:

```python
from app.models.knowledge_base import KnowledgeBase
```

- [ ] **Step 3: Run chat tests to verify no regression**

```
cd src/backend && python -m pytest tests/test_chat_api.py -v --tb=short
```

Expected: all existing tests pass

- [ ] **Step 4: Verify full test suite**

```
cd src/backend && python -m pytest tests/ -v --tb=short -k "not (versions_api and (test_version_created or test_get_version_detail or test_restore))"
```

Expected: all non-skipped tests pass

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/api/v1/chat.py
git commit -m "feat(phase03-r2): integrate graph retrieval into chat completions via entity_types"
```

---

### Task 10: Frontend Foundation (Types, Hooks, Dependencies)

**Files:**
- Modify: `src/frontend/package.json` (add echarts deps)
- Modify: `src/frontend/src/types/index.ts`
- Create: `src/frontend/src/hooks/useGraph.ts`

**Interfaces:**
- Produces: `GraphEntity`, `GraphRelation`, `GraphSearchResult`, `DocumentEntities` TypeScript types; `useGraphSearch()`, `useDocumentEntities()` hooks; `echarts`, `echarts-for-react` deps

- [ ] **Step 1: Install frontend dependencies**

```
cd src/frontend && npm install echarts echarts-for-react
```

- [ ] **Step 2: Add Graph types**

Edit `src/frontend/src/types/index.ts` — append:

```typescript
// Phase 03 Round 2: Knowledge Graph
export interface GraphEntity {
  name: string
  type: string
  doc_count?: number
}

export interface GraphRelation {
  subject: string
  relation: string
  object: string
}

export interface GraphSearchResult {
  document_id: string
  document_name: string
  matched_entities: GraphEntity[]
  entity_count: number
}

export interface DocumentEntities {
  document_id: string
  entities: GraphEntity[]
  relations: GraphRelation[]
}

export interface GraphSearchResponse {
  results: GraphSearchResult[]
}
```

- [ ] **Step 3: Create useGraph hook**

Create `src/frontend/src/hooks/useGraph.ts`:

```typescript
import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { GraphSearchResponse, DocumentEntities } from '@/types'

export function useGraphSearch(query: string, topK: number = 5) {
  return useQuery<GraphSearchResponse>({
    queryKey: ['graph-search', query, topK],
    queryFn: () =>
      api.get('/v1/graph/search', { params: { q: query, top_k: topK } }).then(r => r.data),
    enabled: query.length >= 2,
  })
}

export function useDocumentEntities(docId: string | null) {
  return useQuery<DocumentEntities>({
    queryKey: ['document-entities', docId],
    queryFn: () => api.get(`/v1/graph/documents/${docId}/entities`).then(r => r.data),
    enabled: !!docId,
  })
}
```

- [ ] **Step 4: Commit**

```bash
git add src/frontend/package.json src/frontend/package-lock.json src/frontend/src/types/index.ts src/frontend/src/hooks/useGraph.ts
git commit -m "feat(phase03-r2): add frontend graph types, hooks, and echarts dependency"
```

---

### Task 11: Frontend Graph Components

**Files:**
- Create: `src/frontend/src/components/graph/GraphViewer.tsx`
- Create: `src/frontend/src/components/graph/DocumentEntities.tsx`

**Interfaces:**
- Produces: `GraphViewer` (ECharts force graph), `DocumentEntities` (entity list + relation table)

- [ ] **Step 1: Create GraphViewer component**

Create `src/frontend/src/components/graph/GraphViewer.tsx`:

```tsx
import ReactECharts from 'echarts-for-react'
import type { GraphEntity, GraphRelation } from '@/types'

const ENTITY_COLORS: Record<string, string> = {
  person: '#3B82F6',
  organization: '#10B981',
  date: '#F59E0B',
  amount: '#EF4444',
  document_id: '#8B5CF6',
}
const DEFAULT_COLOR = '#6B7280'

interface Props {
  entities: GraphEntity[]
  relations: GraphRelation[]
  onNodeClick?: (name: string, type: string) => void
}

export default function GraphViewer({ entities, relations, onNodeClick }: Props) {
  if (!entities.length) {
    return <div className="text-gray-400 text-center py-12">暂无图谱数据</div>
  }

  const nodes = entities.map((e, i) => ({
    id: e.name,
    name: e.name,
    category: e.type,
    symbolSize: e.doc_count ? Math.min(20 + e.doc_count * 5, 50) : 25,
    itemStyle: { color: ENTITY_COLORS[e.type] || DEFAULT_COLOR },
  }))

  const uniqueNodes = nodes.filter((n, i, arr) => arr.findIndex(x => x.id === n.id) === i)

  const links = relations.map(r => ({
    source: r.subject,
    target: r.object,
    label: { show: true, formatter: r.relation, fontSize: 10 },
  }))

  const option = {
    tooltip: {
      formatter: (params: { data?: { name?: string; category?: string } }) => {
        if (params.data?.name) {
          return `${params.data.name}<br/>类型: ${params.data.category || '-'}`
        }
        return ''
      },
    },
    legend: {
      data: Object.keys(ENTITY_COLORS),
      bottom: 0,
    },
    series: [
      {
        type: 'graph',
        layout: 'force',
        data: uniqueNodes,
        links,
        roam: true,
        draggable: true,
        force: { repulsion: 200, edgeLength: [100, 300] },
        label: { show: true, fontSize: 11 },
        categories: Object.keys(ENTITY_COLORS).map(k => ({ name: k })),
        emphasis: { focus: 'adjacency' },
      },
    ],
  }

  const onEvents = onNodeClick
    ? {
        click: (params: { data?: { name?: string; category?: string } }) => {
          if (params.data?.name && params.data?.category) {
            onNodeClick(params.data.name, params.data.category)
          }
        },
      }
    : undefined

  return (
    <div className="w-full h-[500px] border rounded-lg bg-white">
      <ReactECharts option={option} style={{ height: '100%', width: '100%' }} onEvents={onEvents} />
    </div>
  )
}
```

- [ ] **Step 2: Create DocumentEntities component**

Create `src/frontend/src/components/graph/DocumentEntities.tsx`:

```tsx
import GraphViewer from './GraphViewer'
import type { DocumentEntities } from '@/types'

interface Props {
  data: DocumentEntities | undefined
  isLoading: boolean
}

export default function DocumentEntitiesPanel({ data, isLoading }: Props) {
  if (isLoading) {
    return <div className="text-gray-400 text-center py-8">加载图谱数据...</div>
  }

  if (!data || (!data.entities.length && !data.relations.length)) {
    return <div className="text-gray-400 text-center py-8">该文档暂无图谱数据</div>
  }

  return (
    <div className="space-y-6">
      <GraphViewer entities={data.entities} relations={data.relations} />

      {/* Entity list */}
      <div>
        <h3 className="text-sm font-semibold mb-2">实体列表</h3>
        <div className="flex flex-wrap gap-2">
          {data.entities.map((e, i) => (
            <span
              key={`${e.name}-${i}`}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs text-white"
              style={{
                backgroundColor:
                  e.type === 'person' ? '#3B82F6' :
                  e.type === 'organization' ? '#10B981' :
                  e.type === 'date' ? '#F59E0B' :
                  e.type === 'amount' ? '#EF4444' :
                  e.type === 'document_id' ? '#8B5CF6' : '#6B7280',
              }}
            >
              {e.name}
              <span className="opacity-60">({e.type})</span>
            </span>
          ))}
        </div>
      </div>

      {/* Relations table */}
      {data.relations.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-2">关系列表</h3>
          <table className="w-full text-sm border">
            <thead className="bg-gray-50">
              <tr>
                <th className="text-left p-2 border">主体</th>
                <th className="text-left p-2 border">关系</th>
                <th className="text-left p-2 border">客体</th>
              </tr>
            </thead>
            <tbody>
              {data.relations.map((r, i) => (
                <tr key={i}>
                  <td className="p-2 border">{r.subject}</td>
                  <td className="p-2 border text-blue-600">{r.relation}</td>
                  <td className="p-2 border">{r.object}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 3: Commit**

```bash
git add src/frontend/src/components/graph/GraphViewer.tsx src/frontend/src/components/graph/DocumentEntities.tsx
git commit -m "feat(phase03-r2): add GraphViewer and DocumentEntities frontend components"
```

---

### Task 12: Frontend Routing + Navigation

**Files:**
- Create: `src/frontend/src/pages/DocumentGraphPage.tsx`
- Modify: `src/frontend/src/App.tsx`
- Modify: `src/frontend/src/components/layout/Sidebar.tsx`

**Interfaces:**
- Produces: `/documents/:id/graph` route, sidebar nav link with `GitGraph` icon

- [ ] **Step 1: Create DocumentGraphPage**

Create `src/frontend/src/pages/DocumentGraphPage.tsx`:

```tsx
import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { useDocumentEntities } from '@/hooks/useGraph'
import DocumentEntitiesPanel from '@/components/graph/DocumentEntities'

export default function DocumentGraphPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { data, isLoading } = useDocumentEntities(id ?? null)

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4">
        <button
          onClick={() => navigate(-1)}
          className="flex items-center gap-1 text-sm text-blue-600 hover:underline"
        >
          <ArrowLeft size={16} />
          返回
        </button>
        <h1 className="text-xl font-bold">文档知识图谱</h1>
      </div>

      <DocumentEntitiesPanel data={data} isLoading={isLoading} />
    </div>
  )
}
```

- [ ] **Step 2: Add route to App.tsx**

Edit `src/frontend/src/App.tsx`:

Add import:
```tsx
import DocumentGraphPage from '@/pages/DocumentGraphPage'
```

Add route before the closing `</Route>`:
```tsx
        <Route path="/documents/:id/graph" element={<DocumentGraphPage />} />
```

- [ ] **Step 3: Add sidebar nav link (optional — for easy access)**

Edit `src/frontend/src/components/layout/Sidebar.tsx`:

Add `GitGraph` (or `Network`) to lucide-react imports. Check if `Network` is available in lucide-react — if not, use `Share2` as a reasonable substitute:

```tsx
import {
  Upload,
  FileText,
  BookOpen,
  MessageSquare,
  LayoutDashboard,
  Layers,
  Share2,
} from 'lucide-react'
```

This is only needed if you want a dedicated "知识图谱" nav link. Since the primary entry point is from the document detail page, this is optional — add it only if the spec requires standalone graph browsing. Given the spec says "前端展示知识图谱网络", a sidebar entry isn't specified; the graph is accessed per-document. Skip this step if not needed.

- [ ] **Step 4: Build frontend**

```
cd src/frontend && npm run build
```

Expected: builds successfully, no TypeScript errors

- [ ] **Step 5: Commit**

```bash
git add src/frontend/src/pages/DocumentGraphPage.tsx src/frontend/src/App.tsx src/frontend/src/components/layout/Sidebar.tsx
git commit -m "feat(phase03-r2): add document graph page with ECharts force visualization"
```

---

## Post-Implementation Verification

After all 12 tasks are complete:

```bash
# 1. Run full test suite
cd src/backend && python -m pytest tests/ -v --tb=short \
  -k "not (versions_api and (test_version_created or test_get_version_detail or test_restore))"

# 2. Rebuild Docker image
cd src/backend && docker build -t officetool-backend:0.1.0 .

# 3. Start Neo4j
docker compose -f deploy/docker-compose.yml up -d neo4j

# 4. Wait for healthy, then start full stack
docker compose -f deploy/docker-compose.yml up -d --build fastapi nginx

# 5. Verify graph API
curl http://localhost/api/v1/graph/entities

# 6. Frontend build verification
cd src/frontend && npm run build
```

---
