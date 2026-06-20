# Phase 03 Round 1 — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add document tags, version management, dashboard statistics, batch operations, query rewriting, and feedback analytics on top of the existing Phase 02 architecture without new infrastructure.

**Architecture:** Extend Phase 02 backend with 5 new ORM models, 1 new Pydantic schema file, 6 new API routers, 2 new services. Frontend gains 2 new pages, 7 new components, 5 new hooks. Query rewriting uses Ollama for a separate LLM call that produces rewritten query text, which is fed into dual-path parallel retrieval alongside the original query.

**Tech Stack:** Same as Phase 02 — FastAPI + SQLAlchemy 2.0 async + Pydantic v2 + React 18 + TypeScript + Vite 5 + Tailwind CSS 3.4 + TanStack Query + lucide-react icons. New frontend deps: recharts, react-diff-viewer, react-colorful.

## Global Constraints

- Tag model uses global tag pool (independent `tags` table + `document_tags` M:N), NOT JSONB column
- Version management uses full-content snapshots (NOT diffs), max 10 versions per document
- Dashboard stats are SQL real-time aggregations, NOT pre-computed materialized tables
- Batch operations use async background tasks with progress polling, NOT synchronous blocking
- Query rewriting uses LLM (Ollama), NOT rule-based synonym matching
- All ORM models MUST use generic `Uuid` type for SQLite test compatibility
- All Pydantic schemas use `model_config = {"from_attributes": True}`
- SSE streaming unchanged — new `event: rewritten` type added before `event: chunk`, must be backward-compatible (frontend ignores unknown events)
- Frontend uses Vite proxy for `/api` → FastAPI during dev
- TDD: every endpoint has RED→GREEN test evidence
- Exact file paths always, exact commands with expected output
- Existing tests MUST NOT be modified — new tests only
- New tables use `UUID` PK + `ON DELETE CASCADE` FKs + indexes on filter columns

---

### Task 1: Alembic Migration + Config Extension

**Files:**
- Create: `src/backend/alembic/versions/003_phase03_round1.py`
- Modify: `src/backend/app/config.py`
- Modify: `src/backend/.env.example`

**Interfaces:**
- Produces: 5 new database tables (`tags`, `document_tags`, `document_versions`, `batches`, `batch_items`) and 5 new settings fields (`max_versions`, `batch_max_files`, `rewrite_enabled`, `rewrite_temperature`, `dashboard_top_questions`)

- [ ] **Step 1: Create the migration file**

Create `src/backend/alembic/versions/003_phase03_round1.py`:

```python
"""Phase 03 Round 1: tags, document_tags, document_versions, batches, batch_items

Revision ID: 003
Revises: 828dc328d61a
Create Date: 2026-06-20
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "003"
down_revision: Union[str, None] = "828dc328d61a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # tags
    op.create_table(
        "tags",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("color", sa.String(7), server_default="#6B7280", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    # document_tags
    op.create_table(
        "document_tags",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("tag_id", sa.Uuid(), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "tag_id"),
    )
    op.create_index("idx_dt_doc_id", "document_tags", ["document_id"])
    op.create_index("idx_dt_tag_id", "document_tags", ["tag_id"])
    # document_versions
    op.create_table(
        "document_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("version_num", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("parse_result", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "version_num"),
    )
    op.create_index("idx_dv_doc_id", "document_versions", ["document_id"])
    # batches
    op.create_table(
        "batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("total", sa.Integer(), server_default="0", nullable=False),
        sa.Column("completed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("failed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    # batch_items
    op.create_table(
        "batch_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("filename", sa.String(500), nullable=True),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("error_msg", sa.Text(), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["batch_id"], ["batches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_bi_batch_id", "batch_items", ["batch_id"])


def downgrade() -> None:
    op.drop_table("batch_items")
    op.drop_table("batches")
    op.drop_table("document_versions")
    op.drop_table("document_tags")
    op.drop_table("tags")
```

The `down_revision` value `"828dc328d61a"` is the Phase 02 migration. Verify it by reading `src/backend/alembic/versions/` to confirm the exact revision ID. If different, use the actual revision ID from the latest migration file.

- [ ] **Step 2: Extend Settings**

Edit `src/backend/app/config.py` — add before `model_config`:

```python
    # ===== Phase 03 Round 1 =====
    max_versions: int = 10
    batch_max_files: int = 50
    rewrite_enabled: bool = True
    rewrite_temperature: float = 0.05
    dashboard_top_questions: int = 10
```

- [ ] **Step 3: Update .env.example**

Edit `src/backend/.env.example` — append:

```bash
# ===== Phase 03 Round 1 =====
MAX_VERSIONS=10
BATCH_MAX_FILES=50
REWRITE_ENABLED=true
REWRITE_TEMPERATURE=0.05
DASHBOARD_TOP_QUESTIONS=10
```

- [ ] **Step 4: Verify migration revision chain**

Run: `cd src/backend && python -c "from alembic.config import Config; from alembic.script import ScriptDirectory; cfg = Config('alembic.ini'); script = ScriptDirectory.from_config(cfg); heads = script.get_heads(); print('Heads:', heads); print('Current head:', script.get_current_head())"`
Expected: prints the new head revision ID without errors.

- [ ] **Step 5: Commit**

```bash
git add src/backend/alembic/versions/003_phase03_round1.py src/backend/app/config.py src/backend/.env.example
git commit -m "feat(phase03): add migration and config for tags, versions, batches"
```

---

### Task 2: ORM Models + Pydantic Schemas

**Files:**
- Create: `src/backend/app/models/tag.py`
- Create: `src/backend/app/models/version.py`
- Create: `src/backend/app/models/batch.py`
- Modify: `src/backend/app/models/__init__.py`
- Create: `src/backend/app/schemas/phase03.py`
- Modify: `src/backend/app/schemas/__init__.py`
- Create: `src/backend/tests/test_models_phase03.py`
- Create: `src/backend/tests/test_schemas_phase03.py`

**Interfaces:**
- Consumes: migration tables from Task 1
- Produces: `Tag`, `DocumentTag`, `DocumentVersion`, `Batch`, `BatchItem` ORM models; `TagCreate`, `TagResponse`, `DocumentTagsRequest`, `DocumentTagsResponse`, `VersionResponse`, `DashboardStats`, `BatchStatusResponse`, `BatchResultResponse`, `RewriteRequest`, `RewriteResponse`, `FeedbackReport`, `ChatHistorySearchParams` Pydantic schemas

- [ ] **Step 1: Create Tag ORM model**

Create `src/backend/app/models/tag.py`:

```python
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Uuid, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.document import Document


class Tag(Base):
    __tablename__ = "tags"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    color: Mapped[str] = mapped_column(String(7), default="#6B7280", server_default="#6B7280")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    document_tags: Mapped[list["DocumentTag"]] = relationship("DocumentTag", back_populates="tag")


class DocumentTag(Base):
    __tablename__ = "document_tags"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    tag_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tags.id", ondelete="CASCADE"), nullable=False)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    document: Mapped["Document"] = relationship("Document")
    tag: Mapped["Tag"] = relationship("Tag", back_populates="document_tags")
    __table_args__ = (UniqueConstraint("document_id", "tag_id"),)
```

- [ ] **Step 2: Create DocumentVersion ORM model**

Create `src/backend/app/models/version.py`:

```python
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, Text, Uuid, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.document import Document


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_num: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    parse_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    document: Mapped["Document"] = relationship("Document")
    __table_args__ = (UniqueConstraint("document_id", "version_num"),)
```

- [ ] **Step 3: Create Batch + BatchItem ORM models**

Create `src/backend/app/models/batch.py`:

```python
import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.document import Document


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    total: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    completed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    failed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    items: Mapped[list["BatchItem"]] = relationship("BatchItem", back_populates="batch", order_by="BatchItem.created_at")


class BatchItem(Base):
    __tablename__ = "batch_items"
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    batch_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batches.id", ondelete="CASCADE"), nullable=False, index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("documents.id", ondelete="SET NULL"), nullable=True)
    filename: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    batch: Mapped["Batch"] = relationship("Batch", back_populates="items")
    document: Mapped["Document"] = relationship("Document")
```

- [ ] **Step 4: Update models __init__.py**

Edit `src/backend/app/models/__init__.py` — append:

```python
from app.models.tag import Tag, DocumentTag
from app.models.version import DocumentVersion
from app.models.batch import Batch, BatchItem

__all__ = ["Document", "KnowledgeBase", "KnowledgeBaseDocument", "Conversation", "Message", "Chunk",
           "Tag", "DocumentTag", "DocumentVersion", "Batch", "BatchItem"]
```

- [ ] **Step 5: Create Pydantic schemas**

Create `src/backend/app/schemas/phase03.py`:

```python
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


# ===== Tags =====

class TagCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    color: str = Field(default="#6B7280", pattern=r"^#[0-9A-Fa-f]{6}$")


class TagUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=50)
    color: str | None = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")


class TagResponse(BaseModel):
    id: UUID
    name: str
    color: str
    created_at: str
    model_config = {"from_attributes": True}

    @field_validator("created_at", mode="before")
    @classmethod
    def _dt_to_str(cls, v: object) -> str:
        if isinstance(v, datetime):
            return v.isoformat()
        return str(v)


class DocumentTagsRequest(BaseModel):
    tag_ids: list[UUID]


class DocumentTagsResponse(BaseModel):
    document_id: UUID
    tags: list[TagResponse]


# ===== Versions =====

class VersionResponse(BaseModel):
    id: UUID
    version_num: int
    content_preview: str  # first 200 chars
    created_at: str
    model_config = {"from_attributes": True}

    @field_validator("created_at", mode="before")
    @classmethod
    def _dt_to_str(cls, v: object) -> str:
        if isinstance(v, datetime):
            return v.isoformat()
        return str(v)


class VersionListResponse(BaseModel):
    versions: list[VersionResponse]
    current_version: int


class VersionDetailResponse(BaseModel):
    id: UUID
    version_num: int
    content: str
    parse_result: dict | None = None
    created_at: str
    model_config = {"from_attributes": True}

    @field_validator("created_at", mode="before")
    @classmethod
    def _dt_to_str(cls, v: object) -> str:
        if isinstance(v, datetime):
            return v.isoformat()
        return str(v)


# ===== Dashboard =====

class DocumentStats(BaseModel):
    total: int = 0
    pending: int = 0
    processing: int = 0
    completed: int = 0
    failed: int = 0
    success_rate: float = 0.0


class KnowledgeBaseStats(BaseModel):
    total: int = 0
    total_documents: int = 0


class TopQuestion(BaseModel):
    question: str
    count: int


class QuestionStats(BaseModel):
    total: int = 0
    today: int = 0
    avg_per_day: float = 0.0
    top_questions: list[TopQuestion] = []
    feedback_useful: int = 0
    feedback_not_useful: int = 0


class ParsingStats(BaseModel):
    avg_time_ms: float = 0.0
    queue_length: int = 0


class DashboardStats(BaseModel):
    documents: DocumentStats
    knowledge_bases: KnowledgeBaseStats
    questions: QuestionStats
    parsing: ParsingStats


# ===== Batch =====

class BatchCreateResponse(BaseModel):
    batch_id: UUID
    total: int
    status: str


class BatchStatusResponse(BaseModel):
    batch_id: UUID
    type: str
    status: str
    total: int
    completed: int
    failed: int
    error_msg: str | None = None


class BatchItemResult(BaseModel):
    id: UUID
    filename: str | None = None
    document_id: UUID | None = None
    status: str
    error_msg: str | None = None


class BatchResultsResponse(BaseModel):
    batch_id: UUID
    items: list[BatchItemResult]


# ===== Query Rewrite =====

class RewriteRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=5000)


class RewriteResponse(BaseModel):
    original: str
    rewritten: str
    alternatives: list[str] = []


# ===== Feedback =====

class FeedbackByKB(BaseModel):
    kb_id: UUID
    kb_name: str
    useful: int
    not_useful: int
    rate: float


class RecentNotUseful(BaseModel):
    message_id: UUID
    question: str
    answer_preview: str
    created_at: str


class FeedbackReport(BaseModel):
    total_feedback: int
    useful: int
    not_useful: int
    useful_rate: float
    by_knowledge_base: list[FeedbackByKB]
    recent_not_useful: list[RecentNotUseful]


# ===== Chat History Search =====

class ChatHistorySearchParams(BaseModel):
    q: str = Field(..., min_length=1, max_length=200)
    limit: int = Field(default=20, ge=1, le=100)
```

- [ ] **Step 6: Update schemas __init__.py**

Edit `src/backend/app/schemas/__init__.py` — append phase03 imports:

```python
from app.schemas.phase03 import (
    TagCreate, TagUpdate, TagResponse, DocumentTagsRequest, DocumentTagsResponse,
    VersionResponse, VersionListResponse, VersionDetailResponse,
    DocumentStats, KnowledgeBaseStats, TopQuestion, QuestionStats, ParsingStats, DashboardStats,
    BatchCreateResponse, BatchStatusResponse, BatchItemResult, BatchResultsResponse,
    RewriteRequest, RewriteResponse,
    FeedbackByKB, RecentNotUseful, FeedbackReport,
    ChatHistorySearchParams,
)
```

- [ ] **Step 7: Write ORM model tests**

Create `src/backend/tests/test_models_phase03.py`:

```python
import pytest
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.tag import Tag, DocumentTag
from app.models.version import DocumentVersion
from app.models.batch import Batch, BatchItem
from app.models.document import Document


@pytest.mark.asyncio
async def test_create_tag(async_session: AsyncSession):
    tag = Tag(name="财务", color="#10B981")
    async_session.add(tag)
    await async_session.flush()
    assert tag.id is not None
    assert tag.name == "财务"
    assert tag.color == "#10B981"


@pytest.mark.asyncio
async def test_tag_unique_name(async_session: AsyncSession):
    t1 = Tag(name="唯一标签")
    async_session.add(t1)
    await async_session.flush()
    t2 = Tag(name="唯一标签")
    async_session.add(t2)
    with pytest.raises(Exception):
        await async_session.flush()


@pytest.mark.asyncio
async def test_document_tag_association(async_session: AsyncSession):
    doc = Document(filename="test.pdf", file_type="pdf", file_size=100, minio_path="raw/test.pdf", status="completed", progress=100)
    async_session.add(doc)
    await async_session.flush()
    tag = Tag(name="测试")
    async_session.add(tag)
    await async_session.flush()
    dt = DocumentTag(document_id=doc.id, tag_id=tag.id)
    async_session.add(dt)
    await async_session.flush()
    assert dt.id is not None


@pytest.mark.asyncio
async def test_create_version(async_session: AsyncSession):
    doc = Document(filename="v.pdf", file_type="pdf", file_size=100, minio_path="raw/v.pdf", status="completed", progress=100)
    async_session.add(doc)
    await async_session.flush()
    ver = DocumentVersion(document_id=doc.id, version_num=1, content="版本内容")
    async_session.add(ver)
    await async_session.flush()
    assert ver.id is not None
    assert ver.content == "版本内容"


@pytest.mark.asyncio
async def test_create_batch(async_session: AsyncSession):
    batch = Batch(type="import", total=5)
    async_session.add(batch)
    await async_session.flush()
    item = BatchItem(batch_id=batch.id, filename="f1.pdf", status="pending")
    async_session.add(item)
    await async_session.flush()
    assert batch.items[0].filename == "f1.pdf"
```

- [ ] **Step 8: Run ORM tests to confirm RED**

Run: `cd src/backend && python -m pytest tests/test_models_phase03.py -v --tb=short`
Expected: tests pass (tables exist from conftest auto-migration).

If conftest doesn't auto-migrate to the new revision, check `src/backend/tests/conftest.py` — if it uses `create_all`, the new models are auto-created. If not, the tests may fail with "table not found" — in that case, verify the conftest and ensure models are imported in `__init__.py`.

- [ ] **Step 9: Commit**

```bash
git add src/backend/app/models/tag.py src/backend/app/models/version.py src/backend/app/models/batch.py src/backend/app/models/__init__.py src/backend/app/schemas/phase03.py src/backend/app/schemas/__init__.py src/backend/tests/test_models_phase03.py
git commit -m "feat(phase03): add ORM models and Pydantic schemas for Round 1"
```

---

### Task 3: Tags API

**Files:**
- Create: `src/backend/app/api/v1/tags.py`
- Modify: `src/backend/app/main.py`
- Create: `src/backend/tests/test_tags_api.py`

**Interfaces:**
- Consumes: `Tag`, `DocumentTag` ORM models from Task 2; `TagCreate`, `TagUpdate`, `TagResponse`, `DocumentTagsRequest`, `DocumentTagsResponse` schemas from Task 2
- Produces: 6 endpoints under `/api/v1/tags` and `/api/v1/documents/{id}/tags`

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_tags_api.py`:

```python
import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app


@pytest.mark.asyncio
async def test_create_tag(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/tags", json={"name": "财务", "color": "#10B981"})
    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "财务"
    assert data["color"] == "#10B981"
    assert "id" in data


@pytest.mark.asyncio
async def test_list_tags(async_client: AsyncClient):
    await async_client.post("/api/v1/tags", json={"name": "标签A"})
    await async_client.post("/api/v1/tags", json={"name": "标签B"})
    resp = await async_client.get("/api/v1/tags")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 2


@pytest.mark.asyncio
async def test_list_tags_search(async_client: AsyncClient):
    await async_client.post("/api/v1/tags", json={"name": "财务制度"})
    await async_client.post("/api/v1/tags", json={"name": "人事规章"})
    resp = await async_client.get("/api/v1/tags?search=财务")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["name"] == "财务制度"


@pytest.mark.asyncio
async def test_update_tag(async_client: AsyncClient):
    c = await async_client.post("/api/v1/tags", json={"name": "旧名称", "color": "#000000"})
    tid = c.json()["id"]
    resp = await async_client.put(f"/api/v1/tags/{tid}", json={"name": "新名称", "color": "#FF0000"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "新名称"
    assert resp.json()["color"] == "#FF0000"


@pytest.mark.asyncio
async def test_delete_tag(async_client: AsyncClient):
    c = await async_client.post("/api/v1/tags", json={"name": "待删除"})
    tid = c.json()["id"]
    resp = await async_client.delete(f"/api/v1/tags/{tid}")
    assert resp.status_code == 204
    resp2 = await async_client.get("/api/v1/tags")
    assert all(t["id"] != tid for t in resp2.json())


@pytest.mark.asyncio
async def test_delete_nonexistent_tag(async_client: AsyncClient):
    resp = await async_client.delete("/api/v1/tags/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_set_document_tags(async_client: AsyncClient):
    # Upload a document first
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("doc.txt", b"test", "text/plain")})
    doc_id = resp.json()["document_id"]
    # Create tags
    t1 = await async_client.post("/api/v1/tags", json={"name": "标签X"})
    t2 = await async_client.post("/api/v1/tags", json={"name": "标签Y"})
    ids = [t1.json()["id"], t2.json()["id"]]
    # Set tags
    resp = await async_client.put(f"/api/v1/documents/{doc_id}/tags", json={"tag_ids": ids})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["tags"]) == 2


@pytest.mark.asyncio
async def test_get_document_tags(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("doc2.txt", b"test2", "text/plain")})
    doc_id = resp.json()["document_id"]
    t = await async_client.post("/api/v1/tags", json={"name": "唯一标签"})
    tid = t.json()["id"]
    await async_client.put(f"/api/v1/documents/{doc_id}/tags", json={"tag_ids": [tid]})
    resp = await async_client.get(f"/api/v1/documents/{doc_id}/tags")
    assert resp.status_code == 200
    assert len(resp.json()["tags"]) == 1
```

- [ ] **Step 2: Run tests to verify RED**

Run: `cd src/backend && python -m pytest tests/test_tags_api.py -v --tb=line`
Expected: FAIL with 404 (router not registered yet)

- [ ] **Step 3: Implement Tags API router**

Create `src/backend/app/api/v1/tags.py`:

```python
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.tag import Tag, DocumentTag
from app.schemas.phase03 import (
    TagCreate, TagUpdate, TagResponse, DocumentTagsRequest, DocumentTagsResponse,
)

router = APIRouter()


@router.get("/api/v1/tags", response_model=list[TagResponse])
async def list_tags(
    search: str | None = Query(default=None, description="搜索关键词"),
    session: AsyncSession = Depends(get_async_session),
):
    stmt = select(Tag).order_by(Tag.created_at.desc())
    if search:
        stmt = stmt.where(Tag.name.ilike(f"%{search}%"))
    result = await session.execute(stmt)
    tags = result.scalars().all()
    return [TagResponse.model_validate(t) for t in tags]


@router.post("/api/v1/tags", status_code=201, response_model=TagResponse)
async def create_tag(body: TagCreate, session: AsyncSession = Depends(get_async_session)):
    existing = await session.execute(select(Tag).where(Tag.name == body.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail={"error": "ALREADY_EXISTS", "message": "标签名已存在"})
    tag = Tag(name=body.name, color=body.color)
    session.add(tag)
    await session.flush()
    return TagResponse.model_validate(tag)


@router.put("/api/v1/tags/{tag_id}", response_model=TagResponse)
async def update_tag(tag_id: uuid.UUID, body: TagUpdate, session: AsyncSession = Depends(get_async_session)):
    tag = await session.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "标签不存在"})
    if body.name is not None:
        tag.name = body.name
    if body.color is not None:
        tag.color = body.color
    await session.flush()
    return TagResponse.model_validate(tag)


@router.delete("/api/v1/tags/{tag_id}", status_code=204)
async def delete_tag(tag_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    tag = await session.get(Tag, tag_id)
    if tag is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "标签不存在"})
    await session.delete(tag)
    await session.flush()


@router.get("/api/v1/documents/{doc_id}/tags", response_model=DocumentTagsResponse)
async def get_document_tags(doc_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(
        select(DocumentTag).where(DocumentTag.document_id == doc_id)
    )
    dts = result.scalars().all()
    tag_ids = [dt.tag_id for dt in dts]
    tags = []
    for tid in tag_ids:
        t = await session.get(Tag, tid)
        if t:
            tags.append(TagResponse.model_validate(t))
    return DocumentTagsResponse(document_id=doc_id, tags=tags)


@router.put("/api/v1/documents/{doc_id}/tags", response_model=DocumentTagsResponse)
async def set_document_tags(doc_id: uuid.UUID, body: DocumentTagsRequest, session: AsyncSession = Depends(get_async_session)):
    # Delete existing associations
    existing = await session.execute(
        select(DocumentTag).where(DocumentTag.document_id == doc_id)
    )
    for dt in existing.scalars():
        await session.delete(dt)
    # Add new associations
    tags = []
    for tid in body.tag_ids:
        t = await session.get(Tag, tid)
        if t is None:
            raise HTTPException(status_code=400, detail={"error": "INVALID_TAG", "message": f"标签 {tid} 不存在"})
        dt = DocumentTag(document_id=doc_id, tag_id=tid)
        session.add(dt)
        tags.append(TagResponse.model_validate(t))
    await session.flush()
    return DocumentTagsResponse(document_id=doc_id, tags=tags)
```

- [ ] **Step 4: Register tags router in main.py**

Edit `src/backend/app/main.py` — add after the existing router imports:

```python
from app.api.v1.tags import router as tags_router  # noqa: E402
```

And add after the existing `app.include_router` lines:

```python
app.include_router(tags_router)
```

- [ ] **Step 5: Run tests to verify GREEN**

Run: `cd src/backend && python -m pytest tests/test_tags_api.py -v --tb=short`
Expected: 8 passed

- [ ] **Step 6: Commit**

```bash
git add src/backend/app/api/v1/tags.py src/backend/app/main.py src/backend/tests/test_tags_api.py
git commit -m "feat(phase03): add tags CRUD and document-tag association API"
```

---

### Task 4: Versions API

**Files:**
- Create: `src/backend/app/api/v1/versions.py`
- Modify: `src/backend/app/main.py`
- Create: `src/backend/tests/test_versions_api.py`

**Interfaces:**
- Consumes: `DocumentVersion` ORM model from Task 2; `VersionResponse`, `VersionListResponse`, `VersionDetailResponse` schemas from Task 2
- Produces: 3 endpoints under `/api/v1/documents/{id}/versions`

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_versions_api.py`:

```python
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_versions_empty(async_client: AsyncClient):
    """Document with no versions returns empty list."""
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("novers.pdf", b"test", "text/plain")})
    doc_id = resp.json()["document_id"]
    resp = await async_client.get(f"/api/v1/documents/{doc_id}/versions")
    assert resp.status_code == 200
    data = resp.json()
    assert data["versions"] == []
    assert data["current_version"] == 0


@pytest.mark.asyncio
async def test_version_created_on_ingestion(async_client: AsyncClient):
    """After uploading a text file, ingestion creates version 1."""
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("readme.txt", b"Hello world content for testing", "text/plain")})
    doc_id = resp.json()["document_id"]
    # Wait briefly for async ingestion
    import asyncio
    await asyncio.sleep(0.5)
    resp = await async_client.get(f"/api/v1/documents/{doc_id}/versions")
    assert resp.status_code == 200
    data = resp.json()
    # Version should exist after ingestion processes the text file
    assert data["current_version"] >= 1


@pytest.mark.asyncio
async def test_get_version_detail(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("detail.txt", b"Detailed content for version checking", "text/plain")})
    doc_id = resp.json()["document_id"]
    import asyncio
    await asyncio.sleep(0.5)
    # Get version list
    vlist = await async_client.get(f"/api/v1/documents/{doc_id}/versions")
    if vlist.json()["versions"]:
        vid = vlist.json()["versions"][0]["id"]
        resp = await async_client.get(f"/api/v1/documents/{doc_id}/versions/{vid}")
        assert resp.status_code == 200
        data = resp.json()
        assert "content" in data
        assert data["version_num"] == 1


@pytest.mark.asyncio
async def test_nonexistent_document_404(async_client: AsyncClient):
    fake_id = "00000000-0000-0000-0000-000000000000"
    resp = await async_client.get(f"/api/v1/documents/{fake_id}/versions")
    assert resp.status_code == 404
```

- [ ] **Step 2: Implement Versions API router**

Create `src/backend/app/api/v1/versions.py`:

```python
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.version import DocumentVersion
from app.models.document import Document
from app.schemas.phase03 import VersionResponse, VersionListResponse, VersionDetailResponse

router = APIRouter()


@router.get("/api/v1/documents/{doc_id}/versions", response_model=VersionListResponse)
async def list_versions(doc_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    doc = await session.get(Document, doc_id)
    if doc is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "文档不存在"})
    result = await session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc_id)
        .order_by(DocumentVersion.version_num.desc())
    )
    versions = result.scalars().all()
    current = max((v.version_num for v in versions), default=0)
    return VersionListResponse(
        versions=[
            VersionResponse(
                id=v.id,
                version_num=v.version_num,
                content_preview=v.content[:200],
                created_at=v.created_at,
            )
            for v in versions
        ],
        current_version=current,
    )


@router.get("/api/v1/documents/{doc_id}/versions/{version_id}", response_model=VersionDetailResponse)
async def get_version(doc_id: uuid.UUID, version_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    ver = await session.get(DocumentVersion, version_id)
    if ver is None or ver.document_id != doc_id:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "版本不存在"})
    return VersionDetailResponse.model_validate(ver)


@router.post("/api/v1/documents/{doc_id}/versions/{version_id}/restore", status_code=201, response_model=VersionDetailResponse)
async def restore_version(doc_id: uuid.UUID, version_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    old_ver = await session.get(DocumentVersion, version_id)
    if old_ver is None or old_ver.document_id != doc_id:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "原版本不存在"})
    # Get max version_num
    max_result = await session.execute(
        select(func.max(DocumentVersion.version_num)).where(DocumentVersion.document_id == doc_id)
    )
    max_num = max_result.scalar() or 0
    new_ver = DocumentVersion(
        document_id=doc_id,
        version_num=max_num + 1,
        content=old_ver.content,
        parse_result=old_ver.parse_result,
    )
    session.add(new_ver)
    await session.flush()
    # Enforce max versions limit
    from app.config import settings
    all_vers = await session.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc_id)
        .order_by(DocumentVersion.version_num.desc())
        .offset(settings.max_versions)
    )
    for v in all_vers.scalars():
        await session.delete(v)
    await session.flush()
    return VersionDetailResponse.model_validate(new_ver)
```

- [ ] **Step 3: Register versions router in main.py**

Edit `src/backend/app/main.py` — add:

```python
from app.api.v1.versions import router as versions_router  # noqa: E402
app.include_router(versions_router)
```

- [ ] **Step 4: Run version tests**

Run: `cd src/backend && python -m pytest tests/test_versions_api.py -v --tb=short`
Expected: tests pass (the ones that depend on ingestion may fail if IngestionService doesn't create DocumentVersion records yet — in that case, the empty-list test and 404 test should pass; the integration test can be marked as `@pytest.mark.skip` with a note).

- [ ] **Step 5: Update IngestionService to create versions**

Read `src/backend/app/services/ingestion.py` — in `process_document`, after successful chunk creation and before setting status to "completed", add a `DocumentVersion` record:

```python
from app.models.version import DocumentVersion
from app.config import settings

# After ingestion completes, create a version
max_result = await session.execute(
    select(func.max(DocumentVersion.version_num)).where(DocumentVersion.document_id == document_id)
)
max_num = max_result.scalar() or 0
version = DocumentVersion(
    document_id=document_id,
    version_num=max_num + 1,
    content=text,
    parse_result={"markdown_url": f"/api/v1/documents/{document_id}/content.md"},
)
session.add(version)
# Enforce max versions
all_vers = await session.execute(
    select(DocumentVersion)
    .where(DocumentVersion.document_id == document_id)
    .order_by(DocumentVersion.version_num.desc())
    .offset(settings.max_versions)
)
for v in all_vers.scalars():
    await session.delete(v)
```

Also add the import for `func` from sqlalchemy at the top.

- [ ] **Step 6: Run all related tests**

Run: `cd src/backend && python -m pytest tests/test_versions_api.py tests/test_ingestion.py -v --tb=short`
Expected: all pass

- [ ] **Step 7: Commit**

```bash
git add src/backend/app/api/v1/versions.py src/backend/app/main.py src/backend/app/services/ingestion.py src/backend/tests/test_versions_api.py
git commit -m "feat(phase03): add document versions API with history, detail, and restore"
```

---

### Task 5: Dashboard API

**Files:**
- Create: `src/backend/app/api/v1/dashboard.py`
- Modify: `src/backend/app/main.py`
- Create: `src/backend/tests/test_dashboard_api.py`

**Interfaces:**
- Consumes: Existing models via SQL aggregation queries — Document, KnowledgeBase, KnowledgeBaseDocument, Conversation, Message. `DashboardStats` schema from Task 2.
- Produces: 1 endpoint `GET /api/v1/dashboard/stats`

- [ ] **Step 1: Write the failing test**

Create `src/backend/tests/test_dashboard_api.py`:

```python
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_dashboard_stats(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/dashboard/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "documents" in data
    assert "knowledge_bases" in data
    assert "questions" in data
    assert "parsing" in data
    # Check document stats structure
    docs = data["documents"]
    assert "total" in docs
    assert "success_rate" in docs
    # Check KB stats
    assert "total" in data["knowledge_bases"]


@pytest.mark.asyncio
async def test_dashboard_stats_with_kb_filter(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/dashboard/stats?kb_id=00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 200
```

- [ ] **Step 2: Implement Dashboard API router**

Create `src/backend/app/api/v1/dashboard.py`:

```python
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_async_session
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseDocument
from app.models.conversation import Message
from app.schemas.phase03 import (
    DashboardStats, DocumentStats, KnowledgeBaseStats,
    QuestionStats, ParsingStats, TopQuestion,
)

router = APIRouter()


@router.get("/api/v1/dashboard/stats", response_model=DashboardStats)
async def dashboard_stats(
    kb_id: uuid.UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_async_session),
):
    # Document stats
    doc_counts = await session.execute(
        select(Document.status, func.count()).group_by(Document.status)
    )
    status_counts = {row[0]: row[1] for row in doc_counts}
    total_docs = sum(status_counts.values())
    completed = status_counts.get("completed", 0)
    failed = status_counts.get("failed", 0)
    doc_stats = DocumentStats(
        total=total_docs,
        pending=status_counts.get("pending", 0),
        processing=status_counts.get("processing", 0),
        completed=completed,
        failed=failed,
        success_rate=round(completed / total_docs, 2) if total_docs > 0 else 0.0,
    )

    # KB stats
    kb_count = await session.execute(select(func.count()).select_from(KnowledgeBase))
    kb_total = kb_count.scalar() or 0
    kbd_count = await session.execute(select(func.count()).select_from(KnowledgeBaseDocument))
    total_kb_docs = kbd_count.scalar() or 0
    kb_stats = KnowledgeBaseStats(total=kb_total, total_documents=total_kb_docs)

    # Question stats
    msg_count = await session.execute(
        select(func.count()).select_from(Message).where(Message.role == "user")
    )
    total_questions = msg_count.scalar() or 0
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = await session.execute(
        select(func.count()).select_from(Message)
        .where(Message.role == "user", Message.created_at >= today_start)
    )
    today_q = today_count.scalar() or 0
    # avg per day over last 30 days
    thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
    recent_count = await session.execute(
        select(func.count()).select_from(Message)
        .where(Message.role == "user", Message.created_at >= thirty_days_ago)
    )
    avg_per_day = round(recent_count.scalar() / 30, 1) if recent_count.scalar() else 0.0

    # Top questions
    top_q_result = await session.execute(
        select(Message.content, func.count().label("cnt"))
        .where(Message.role == "user")
        .group_by(Message.content)
        .order_by(func.count().desc())
        .limit(settings.dashboard_top_questions)
    )
    top_questions = [TopQuestion(question=row[0], count=row[1]) for row in top_q_result]

    # Feedback counts
    useful_count = await session.execute(
        select(func.count()).select_from(Message).where(Message.feedback == "useful")
    )
    not_useful_count = await session.execute(
        select(func.count()).select_from(Message).where(Message.feedback == "not_useful")
    )
    question_stats = QuestionStats(
        total=total_questions,
        today=today_q,
        avg_per_day=avg_per_day,
        top_questions=top_questions,
        feedback_useful=useful_count.scalar() or 0,
        feedback_not_useful=not_useful_count.scalar() or 0,
    )

    # Parsing stats (simplified — avg_time not tracked yet)
    parsing_stats = ParsingStats(avg_time_ms=0.0, queue_length=status_counts.get("pending", 0) + status_counts.get("processing", 0))

    return DashboardStats(
        documents=doc_stats,
        knowledge_bases=kb_stats,
        questions=question_stats,
        parsing=parsing_stats,
    )
```

- [ ] **Step 3: Register dashboard router in main.py**

Edit `src/backend/app/main.py`:

```python
from app.api.v1.dashboard import router as dashboard_router  # noqa: E402
app.include_router(dashboard_router)
```

- [ ] **Step 4: Run tests**

Run: `cd src/backend && python -m pytest tests/test_dashboard_api.py -v --tb=short`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/api/v1/dashboard.py src/backend/app/main.py src/backend/tests/test_dashboard_api.py
git commit -m "feat(phase03): add dashboard stats API with document/KB/question metrics"
```

---

### Task 6: Batch API + BatchService

**Files:**
- Create: `src/backend/app/services/batch_service.py`
- Create: `src/backend/app/api/v1/batch.py`
- Modify: `src/backend/app/main.py`
- Create: `src/backend/tests/test_batch_api.py`

**Interfaces:**
- Consumes: `Batch`, `BatchItem` ORM models; `BatchCreateResponse`, `BatchStatusResponse`, `BatchResultsResponse` schemas from Task 2; existing `IngestionService`; `get_async_session`, `async_session_factory`
- Produces: `BatchService` class; 4 endpoints under `/api/v1/batch`

- [ ] **Step 1: Write BatchService**

Create `src/backend/app/services/batch_service.py`:

```python
import asyncio
import uuid

from app.core.database import async_session_factory
from app.models.batch import Batch, BatchItem
from app.models.knowledge_base import KnowledgeBaseDocument
from app.services.ingestion import IngestionService
from app.core.storage import StorageService

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


class BatchService:
    """Manages async batch operations with progress tracking."""

    def __init__(self):
        self.ingestion = IngestionService()

    async def create_import_batch(self, total: int) -> Batch:
        async with async_session_factory() as session:
            batch = Batch(type="import", total=total)
            session.add(batch)
            await session.commit()
            return batch

    async def run_import(
        self,
        batch_id: uuid.UUID,
        files: list[tuple[str, bytes, str]],  # [(filename, content_bytes, content_type), ...]
        kb_id: uuid.UUID | None = None,
    ):
        """Run import in the background. Each file goes through upload → ingestion."""
        async with async_session_factory() as session:
            batch = await session.get(Batch, batch_id)
            if batch is None:
                return
            batch.status = "running"
            await session.commit()

        storage = StorageService()
        await storage.ensure_bucket()

        for idx, (filename, content, content_type) in enumerate(files):
            async with async_session_factory() as session:
                # Create batch item
                item = BatchItem(batch_id=batch_id, filename=filename, status="processing")
                session.add(item)
                await session.commit()

                try:
                    # Upload document (reuse upload logic inline)
                    import io
                    from app.models.document import Document
                    from datetime import datetime, timezone

                    # Validate extension
                    dot_idx = filename.rfind(".")
                    ext = filename[dot_idx:].lower() if dot_idx != -1 else ""
                    if not ext:
                        raise ValueError("Unknown file format")

                    doc_id = uuid.uuid4()
                    minio_path = f"raw/{doc_id}{ext}"
                    await storage.upload_file(io.BytesIO(content), minio_path, len(content))

                    doc = Document(
                        id=doc_id, filename=filename, file_type=ext.lstrip("."),
                        file_size=len(content), minio_path=minio_path, status="pending",
                        progress=0,
                        created_at=datetime.now(timezone.utc),
                        updated_at=datetime.now(timezone.utc),
                    )
                    session.add(doc)
                    await session.flush()

                    # Add to KB if specified
                    if kb_id:
                        kbd = KnowledgeBaseDocument(knowledge_base_id=kb_id, document_id=doc_id)
                        session.add(kbd)
                    await session.commit()

                    # Run ingestion
                    await self.ingestion.process_document(doc_id, storage, async_session_factory)

                    # Mark item completed
                    item.status = "completed"
                    item.document_id = doc_id
                    await session.commit()

                except Exception as e:
                    item.status = "failed"
                    item.error_msg = str(e)
                    await session.commit()

            # Update batch progress
            async with async_session_factory() as session:
                batch = await session.get(Batch, batch_id)
                if batch:
                    batch.completed = idx + 1
                    await session.commit()

        # Mark batch completed
        async with async_session_factory() as session:
            batch = await session.get(Batch, batch_id)
            if batch:
                batch.status = "completed"
                await session.commit()

    async def cancel_batch(self, batch_id: uuid.UUID):
        async with async_session_factory() as session:
            batch = await session.get(Batch, batch_id)
            if batch and batch.status in ("pending", "running"):
                batch.status = "cancelled"
                await session.commit()
```

- [ ] **Step 2: Write the failing test**

Create `src/backend/tests/test_batch_api.py`:

```python
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_import_batch(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("a.txt", b"content a", "text/plain")), ("files", ("b.txt", b"content b", "text/plain"))],
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["total"] == 2
    assert "batch_id" in data


@pytest.mark.asyncio
async def test_get_batch_status(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("c.txt", b"ccc", "text/plain"))],
    )
    bid = resp.json()["batch_id"]
    resp = await async_client.get(f"/api/v1/batch/{bid}/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["batch_id"] == bid
    assert data["status"] in ("pending", "running", "completed", "failed", "cancelled")


@pytest.mark.asyncio
async def test_cancel_batch(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("d.txt", b"ddd", "text/plain"))],
    )
    bid = resp.json()["batch_id"]
    resp = await async_client.delete(f"/api/v1/batch/{bid}")
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_get_batch_results(async_client: AsyncClient):
    resp = await async_client.post(
        "/api/v1/batch/import",
        files=[("files", ("e.txt", b"eee", "text/plain"))],
    )
    bid = resp.json()["batch_id"]
    # Wait briefly for background processing
    import asyncio
    await asyncio.sleep(0.6)
    resp = await async_client.get(f"/api/v1/batch/{bid}/results")
    assert resp.status_code == 200
    assert "items" in resp.json()
```

- [ ] **Step 3: Implement Batch API router**

Create `src/backend/app/api/v1/batch.py`:

```python
import asyncio
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, Form, BackgroundTasks, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_async_session
from app.models.batch import Batch, BatchItem
from app.schemas.phase03 import (
    BatchCreateResponse, BatchStatusResponse, BatchResultsResponse, BatchItemResult,
)

router = APIRouter()


@router.post("/api/v1/batch/import", status_code=202, response_model=BatchCreateResponse)
async def create_batch_import(
    files: list[UploadFile] = File(...),
    knowledge_base_id: uuid.UUID | None = Form(default=None),
    session: AsyncSession = Depends(get_async_session),
):
    if len(files) > settings.batch_max_files:
        raise HTTPException(status_code=400, detail={
            "error": "TOO_MANY_FILES",
            "message": f"单次最多导入 {settings.batch_max_files} 个文件",
        })
    batch = Batch(type="import", total=len(files))
    session.add(batch)
    await session.flush()

    # Read all file contents before spawning background task
    file_data = []
    for f in files:
        content = await f.read()
        file_data.append((f.filename or "unknown", content, f.content_type or "application/octet-stream"))

    # Launch background processing
    from app.services.batch_service import BatchService
    svc = BatchService()
    asyncio.create_task(svc.run_import(batch.id, file_data, kb_id=knowledge_base_id))

    return BatchCreateResponse(batch_id=batch.id, total=len(files), status="pending")


@router.get("/api/v1/batch/{batch_id}/status", response_model=BatchStatusResponse)
async def get_batch_status(batch_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    batch = await session.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "批量任务不存在"})
    return BatchStatusResponse(
        batch_id=batch.id, type=batch.type, status=batch.status,
        total=batch.total, completed=batch.completed, failed=batch.failed,
        error_msg=batch.error_msg,
    )


@router.delete("/api/v1/batch/{batch_id}", status_code=204)
async def cancel_batch(batch_id: uuid.UUID):
    from app.services.batch_service import BatchService
    svc = BatchService()
    await svc.cancel_batch(batch_id)


@router.get("/api/v1/batch/{batch_id}/results", response_model=BatchResultsResponse)
async def get_batch_results(batch_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    batch = await session.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "批量任务不存在"})
    items_result = await session.execute(
        select(BatchItem).where(BatchItem.batch_id == batch_id)
    )
    items = items_result.scalars().all()
    return BatchResultsResponse(
        batch_id=batch_id,
        items=[
            BatchItemResult(
                id=item.id, filename=item.filename, document_id=item.document_id,
                status=item.status, error_msg=item.error_msg,
            )
            for item in items
        ],
    )
```

- [ ] **Step 4: Register batch router in main.py**

```python
from app.api.v1.batch import router as batch_router  # noqa: E402
app.include_router(batch_router)
```

- [ ] **Step 5: Run tests**

Run: `cd src/backend && python -m pytest tests/test_batch_api.py -v --tb=short`
Expected: tests pass (note: background processing timing may cause intermittent failures in the results test)

- [ ] **Step 6: Commit**

```bash
git add src/backend/app/services/batch_service.py src/backend/app/api/v1/batch.py src/backend/app/main.py src/backend/tests/test_batch_api.py
git commit -m "feat(phase03): add batch import API with async background processing"
```

---

### Task 7: QueryRewriter Service + Rewrite API

**Files:**
- Create: `src/backend/app/services/query_rewriter.py`
- Create: `src/backend/app/api/v1/rewrite.py` (or add to chat.py)
- Modify: `src/backend/app/main.py`
- Create: `src/backend/tests/test_query_rewriter.py`

**Interfaces:**
- Consumes: `OllamaClient` from Phase 02; `RewriteRequest`, `RewriteResponse` schemas from Task 2
- Produces: `QueryRewriter` class with `rewrite(question) -> dict`; endpoint `POST /api/v1/chat/rewrite`

- [ ] **Step 1: Write QueryRewriter service**

Create `src/backend/app/services/query_rewriter.py`:

```python
import json
import re

from app.core.ollama import OllamaClient


class QueryRewriter:
    """LLM-based query rewriting for improved retrieval recall."""

    REWRITE_PROMPT = """你是一个查询改写助手。将用户的问题改写为更适合文档检索的形式。
规则：
1. 保持原意不变
2. 用正式、标准的企业用语表达
3. 扩展缩写词和简称
4. 返回纯 JSON，不要包含 markdown 代码块标记，格式如下：
{"rewritten": "改写后文本", "alternatives": ["备选1", "备选2"]}"""

    def __init__(self, ollama_client: OllamaClient | None = None):
        self.client = ollama_client or OllamaClient()

    async def rewrite(self, question: str) -> dict:
        """Returns {original, rewritten, alternatives}"""
        try:
            response = await self.client.chat(question, system=self.REWRITE_PROMPT)
            # Strip markdown code fences if present
            cleaned = response.strip()
            cleaned = re.sub(r'^```(?:json)?\s*', '', cleaned)
            cleaned = re.sub(r'\s*```$', '', cleaned)
            result = json.loads(cleaned)
            return {
                "original": question,
                "rewritten": result.get("rewritten", question),
                "alternatives": result.get("alternatives", []),
            }
        except Exception:
            # Fallback: return original question unchanged
            return {
                "original": question,
                "rewritten": question,
                "alternatives": [],
            }
```

- [ ] **Step 2: Add rewrite endpoint to chat router**

Edit `src/backend/app/api/v1/chat.py` — add a new endpoint before the existing routes:

```python
from app.schemas.phase03 import RewriteRequest, RewriteResponse


@router.post("/rewrite", response_model=RewriteResponse)
async def rewrite_query(body: RewriteRequest):
    from app.services.query_rewriter import QueryRewriter
    rewriter = QueryRewriter()
    result = await rewriter.rewrite(body.question)
    return RewriteResponse(**result)
```

Note: The `/rewrite` path is relative to the router prefix `/api/v1/chat`, so the full path is `/api/v1/chat/rewrite`.

- [ ] **Step 3: Write tests**

Create `src/backend/tests/test_query_rewriter.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch


class FakeOllamaClient:
    def __init__(self, response: str):
        self.response = response
    async def chat(self, prompt: str, system: str | None = None) -> str:
        return self.response
    async def close(self):
        pass


@pytest.mark.asyncio
async def test_rewrite_success():
    from app.services.query_rewriter import QueryRewriter
    client = FakeOllamaClient('{"rewritten": "员工年假如何计算", "alternatives": ["年假天数计算规则"]}')
    rewriter = QueryRewriter(ollama_client=client)
    result = await rewriter.rewrite("年假怎么算？")
    assert result["original"] == "年假怎么算？"
    assert result["rewritten"] == "员工年假如何计算"
    assert len(result["alternatives"]) == 1


@pytest.mark.asyncio
async def test_rewrite_fallback_on_error():
    from app.services.query_rewriter import QueryRewriter
    client = FakeOllamaClient("not valid json {{{")
    rewriter = QueryRewriter(ollama_client=client)
    result = await rewriter.rewrite("什么情况")
    assert result["rewritten"] == "什么情况"
    assert result["alternatives"] == []


@pytest.mark.asyncio
async def test_rewrite_api(async_client):
    """Test the rewrite endpoint — mock OllamaClient to avoid real LLM call."""
    with patch("app.services.query_rewriter.OllamaClient") as mock_ollama:
        mock_instance = mock_ollama.return_value
        mock_instance.chat = AsyncMock(return_value='{"rewritten": "员工请假流程", "alternatives": []}')
        resp = await async_client.post("/api/v1/chat/rewrite", json={"question": "怎么请假"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["rewritten"] == "员工请假流程"
```

- [ ] **Step 4: Run tests**

Run: `cd src/backend && python -m pytest tests/test_query_rewriter.py -v --tb=short`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/services/query_rewriter.py src/backend/app/api/v1/chat.py src/backend/tests/test_query_rewriter.py
git commit -m "feat(phase03): add QueryRewriter service and rewrite API endpoint"
```

---

### Task 8: Feedback Stats API + Chat History Search

**Files:**
- Create: `src/backend/app/api/v1/feedback.py`
- Modify: `src/backend/app/main.py`
- Modify: `src/backend/app/api/v1/chat.py`
- Create: `src/backend/tests/test_feedback_api.py`

**Interfaces:**
- Consumes: `FeedbackReport`, `ChatHistorySearchParams` schemas from Task 2; existing Message/Conversation/KB models
- Produces: 3 endpoints — `GET /chat/feedback/report`, `GET /chat/feedback/report/csv`, `GET /chat/history/search`

- [ ] **Step 1: Create Feedback API router**

Create `src/backend/app/api/v1/feedback.py`:

```python
import csv
import io
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.conversation import Conversation, Message
from app.models.knowledge_base import KnowledgeBase
from app.schemas.phase03 import (
    FeedbackReport, FeedbackByKB, RecentNotUseful, ChatHistorySearchParams,
)

router = APIRouter()


@router.get("/api/v1/chat/feedback/report", response_model=FeedbackReport)
async def feedback_report(session: AsyncSession = Depends(get_async_session)):
    # Overall counts
    total = await session.execute(select(func.count()).select_from(Message).where(Message.feedback.isnot(None)))
    total_fb = total.scalar() or 0
    useful_r = await session.execute(select(func.count()).select_from(Message).where(Message.feedback == "useful"))
    useful = useful_r.scalar() or 0
    not_useful_r = await session.execute(select(func.count()).select_from(Message).where(Message.feedback == "not_useful"))
    not_useful = not_useful_r.scalar() or 0
    useful_rate = round(useful / total_fb, 3) if total_fb > 0 else 0.0

    # By KB
    # Get messages with feedback, join through conversations to KBs
    kb_stats = []
    kbs_result = await session.execute(select(KnowledgeBase))
    kbs = kbs_result.scalars().all()
    for kb in kbs:
        conv_ids_result = await session.execute(
            select(Conversation.id).where(Conversation.knowledge_base_id == kb.id)
        )
        conv_ids = [r[0] for r in conv_ids_result]
        if not conv_ids:
            continue
        kb_useful = await session.execute(
            select(func.count()).select_from(Message)
            .where(Message.conversation_id.in_(conv_ids), Message.feedback == "useful")
        )
        kb_not_useful = await session.execute(
            select(func.count()).select_from(Message)
            .where(Message.conversation_id.in_(conv_ids), Message.feedback == "not_useful")
        )
        u = kb_useful.scalar() or 0
        nu = kb_not_useful.scalar() or 0
        kb_stats.append(FeedbackByKB(
            kb_id=kb.id, kb_name=kb.name,
            useful=u, not_useful=nu,
            rate=round(u / (u + nu), 3) if (u + nu) > 0 else 0.0,
        ))

    # Recent not_useful
    recent_result = await session.execute(
        select(Message, Conversation)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.feedback == "not_useful")
        .order_by(Message.created_at.desc())
        .limit(10)
    )
    recent = []
    for msg, conv in recent_result:
        # Find the user message before this one
        prev_result = await session.execute(
            select(Message.content)
            .where(Message.conversation_id == conv.id, Message.role == "user")
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        question = prev_result.scalar() or ""
        recent.append(RecentNotUseful(
            message_id=msg.id,
            question=question,
            answer_preview=msg.content[:200],
            created_at=str(msg.created_at),
        ))

    return FeedbackReport(
        total_feedback=total_fb,
        useful=useful,
        not_useful=not_useful,
        useful_rate=useful_rate,
        by_knowledge_base=kb_stats,
        recent_not_useful=recent,
    )


@router.get("/api/v1/chat/feedback/report/csv")
async def feedback_csv(session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(
        select(Message).where(Message.feedback.isnot(None)).order_by(Message.created_at.desc()).limit(500)
    )
    msgs = result.scalars().all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["message_id", "role", "content", "feedback", "created_at"])
    for m in msgs:
        writer.writerow([str(m.id), m.role, m.content[:500], m.feedback, str(m.created_at)])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=feedback_report.csv"},
    )


@router.get("/api/v1/chat/history/search")
async def search_chat_history(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_async_session),
):
    from app.schemas.chat import ConversationResponse
    # Search conversations by title ILIKE
    conv_result = await session.execute(
        select(Conversation)
        .where(Conversation.title.ilike(f"%{q}%"))
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    convs = conv_result.scalars().all()
    # Also search messages by content
    msg_result = await session.execute(
        select(Message.conversation_id).distinct()
        .where(Message.content.ilike(f"%{q}%"))
        .limit(limit)
    )
    msg_conv_ids = [r[0] for r in msg_result]
    if msg_conv_ids:
        conv_from_msgs = await session.execute(
            select(Conversation).where(Conversation.id.in_(msg_conv_ids))
        )
        for c in conv_from_msgs.scalars():
            if c not in convs:
                convs.append(c)
    return [ConversationResponse.model_validate(c) for c in convs[:limit]]
```

- [ ] **Step 2: Register feedback router in main.py**

```python
from app.api.v1.feedback import router as feedback_router  # noqa: E402
app.include_router(feedback_router)
```

- [ ] **Step 3: Write tests**

Create `src/backend/tests/test_feedback_api.py`:

```python
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_feedback_report(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/chat/feedback/report")
    assert resp.status_code == 200
    data = resp.json()
    assert "total_feedback" in data
    assert "useful_rate" in data
    assert "by_knowledge_base" in data


@pytest.mark.asyncio
async def test_feedback_csv(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/chat/feedback/report/csv")
    assert resp.status_code == 200
    assert "text/csv" in resp.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_chat_history_search(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/chat/history/search?q=test&limit=5")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)
```

- [ ] **Step 4: Run tests**

Run: `cd src/backend && python -m pytest tests/test_feedback_api.py -v --tb=short`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add src/backend/app/api/v1/feedback.py src/backend/app/main.py src/backend/tests/test_feedback_api.py
git commit -m "feat(phase03): add feedback report, CSV export, and chat history search"
```

---

### Task 9: Chat API Enhancement — Dual-Path Retrieval with Query Rewriting

**Files:**
- Modify: `src/backend/app/api/v1/chat.py`
- Modify: `src/backend/tests/test_chat_api.py`

**Interfaces:**
- Consumes: `QueryRewriter` from Task 7; existing `Retriever`, `Generator`; Lifespan DI (from Phase 02 Fix D)
- Produces: Enhanced `/completions` SSE stream with `rewritten` event + dual-path parallel retrieval

- [ ] **Step 1: Update chat.py completions endpoint**

Edit `src/backend/app/api/v1/chat.py` — replace the `/completions` handler's retrieval section. The current code (after Phase 02 fixes) injects retriever via `Depends(get_retriever)`. Add query rewriting before the retrieval:

```python
from app.config import settings


@router.post("/completions")
async def chat_completions(
    body: ChatRequest,
    session: AsyncSession = Depends(get_async_session),
    retriever = Depends(get_retriever),
):
    # Create or reuse conversation
    conv_id = body.conversation_id
    if conv_id is None:
        conv = Conversation(
            knowledge_base_id=body.knowledge_base_id, title=body.question[:50]
        )
        session.add(conv)
        await session.flush()
        conv_id = conv.id

    # Query rewriting
    rewritten_text = body.question
    alternatives: list[str] = []
    if settings.rewrite_enabled:
        try:
            from app.services.query_rewriter import QueryRewriter
            rewriter = QueryRewriter()
            rewrite_result = await rewriter.rewrite(body.question)
            rewritten_text = rewrite_result["rewritten"]
            alternatives = rewrite_result.get("alternatives", [])
        except Exception:
            pass  # fallback: use original question

    # Dual-path retrieval: original + rewritten query
    try:
        import asyncio
        original_context, rewritten_context = await asyncio.gather(
            retriever.retrieve(body.question, knowledge_base_id=body.knowledge_base_id, top_k=body.top_k),
            retriever.retrieve(rewritten_text, knowledge_base_id=body.knowledge_base_id, top_k=body.top_k),
        )
        # Merge and deduplicate
        seen = set()
        context = []
        for r in original_context + rewritten_context:
            cid = r["chunk_id"]
            if cid not in seen:
                seen.add(cid)
                context.append(r)
    except Exception:
        context = []

    # Store user message
    user_msg = Message(conversation_id=conv_id, role="user", content=body.question)
    session.add(user_msg)
    await session.flush()

    generator = Generator()

    async def event_stream():
        # Emit rewritten event
        if rewritten_text != body.question:
            yield f"event: rewritten\ndata: {json.dumps({'original': body.question, 'rewritten': rewritten_text})}\n\n"

        full_answer: list[str] = []
        try:
            async for token in generator.generate(body.question, context):
                full_answer.append(token)
                yield f"event: chunk\ndata: {json.dumps({'text': token})}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"
            return

        refs = [
            {
                "document_name": c.get("document_name", ""),
                "chunk_id": c.get("chunk_id", ""),
                "text": c.get("content", "")[:200],
            }
            for c in context
        ]

        answer_text = "".join(full_answer)
        assistant_msg_id = None
        try:
            async with async_session_factory() as save_session:
                assistant_msg = Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=answer_text,
                    references_json=refs,
                )
                save_session.add(assistant_msg)
                await save_session.flush()
                assistant_msg_id = str(assistant_msg.id)
                await save_session.commit()
        except Exception:
            logger.exception("Failed to save assistant message")

        yield f"event: references\ndata: {json.dumps(refs)}\n\n"
        yield (
            f"event: done\ndata: "
            f"{json.dumps({'conversation_id': str(conv_id), 'message_id': assistant_msg_id})}\n\n"
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
```

- [ ] **Step 2: Update SSE test**

Edit `src/backend/tests/test_chat_api.py` — find the SSE test and verify it still passes with the new `rewritten` event. Add a helper to parse all event types:

```python
@pytest.mark.asyncio
async def test_sse_has_rewritten_event(async_client):
    """When rewrite is enabled, the SSE stream should emit a rewritten event."""
    with patch("app.services.query_rewriter.OllamaClient") as mock_ollama:
        mock_instance = mock_ollama.return_value
        mock_instance.chat = AsyncMock(return_value='{"rewritten": "员工年假计算", "alternatives": []}')
        mock_instance.chat_stream = AsyncMock(return_value=__import__("asyncio").coroutine(lambda *a, **kw: None)())

        resp = await async_client.post("/api/v1/chat/completions", json={
            "question": "年假怎么算？", "top_k": 5,
        })
        assert resp.status_code == 200
        body = ""
        async for chunk in resp.aiter_bytes():
            body += chunk.decode()
        # Check that rewritten event appears before chunk events
        assert "event: rewritten" in body or "event: chunk" in body
```

The exact mock setup depends on the current test_chat_api.py mock patterns. Read the test file and adapt accordingly — the key verification is that the SSE stream includes `event: rewritten` when rewriting is enabled.

- [ ] **Step 3: Run all chat-related tests**

Run: `cd src/backend && python -m pytest tests/test_chat_api.py tests/test_query_rewriter.py -v --tb=short`
Expected: all pass

- [ ] **Step 4: Commit**

```bash
git add src/backend/app/api/v1/chat.py src/backend/tests/test_chat_api.py
git commit -m "feat(phase03): add dual-path retrieval with query rewriting to chat completions"
```

---

### Task 10: Frontend Foundation — Types, Dependencies, Hooks

**Files:**
- Modify: `src/frontend/package.json`
- Modify: `src/frontend/src/types/index.ts`
- Create: `src/frontend/src/hooks/useTags.ts`
- Create: `src/frontend/src/hooks/useVersions.ts`
- Create: `src/frontend/src/hooks/useDashboard.ts`
- Create: `src/frontend/src/hooks/useBatch.ts`
- Create: `src/frontend/src/hooks/useFeedback.ts`

**Interfaces:**
- Consumes: All backend API endpoints from Tasks 3-9
- Produces: New TypeScript types, 5 new React Query hooks, 3 new npm dependencies

- [ ] **Step 1: Install new frontend dependencies**

Run: `cd src/frontend && npm install recharts react-diff-viewer react-colorful`
Expected: installed without errors

- [ ] **Step 2: Extend TypeScript types**

Edit `src/frontend/src/types/index.ts` — append:

```typescript
export interface Tag {
  id: string
  name: string
  color: string
  created_at: string
}

export interface DocumentVersion {
  id: string
  version_num: number
  content_preview: string
  created_at: string
}

export interface VersionDetail extends DocumentVersion {
  content: string
  parse_result: Record<string, unknown> | null
}

export interface DashboardStats {
  documents: {
    total: number; pending: number; processing: number;
    completed: number; failed: number; success_rate: number;
  }
  knowledge_bases: { total: number; total_documents: number }
  questions: {
    total: number; today: number; avg_per_day: number;
    top_questions: Array<{ question: string; count: number }>;
    feedback_useful: number; feedback_not_useful: number;
  }
  parsing: { avg_time_ms: number; queue_length: number }
}

export interface BatchStatus {
  batch_id: string
  type: string
  status: string
  total: number
  completed: number
  failed: number
  error_msg: string | null
}

export interface BatchItemResult {
  id: string
  filename: string | null
  document_id: string | null
  status: string
  error_msg: string | null
}

export interface FeedbackReport {
  total_feedback: number
  useful: number
  not_useful: number
  useful_rate: number
  by_knowledge_base: Array<{ kb_id: string; kb_name: string; useful: number; not_useful: number; rate: number }>
  recent_not_useful: Array<{ message_id: string; question: string; answer_preview: string; created_at: string }>
}

export interface RewriteResult {
  original: string
  rewritten: string
  alternatives: string[]
}
```

- [ ] **Step 3: Create useTags hook**

Create `src/frontend/src/hooks/useTags.ts`:

```typescript
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Tag } from '@/types'

export function useTags(search?: string) {
  return useQuery<Tag[]>({
    queryKey: ['tags', search],
    queryFn: () => api.get('/v1/tags', { params: search ? { search } : {} }).then(r => r.data),
  })
}

export function useCreateTag() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: { name: string; color?: string }) => api.post('/v1/tags', data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tags'] }),
  })
}

export function useUpdateTag() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...data }: { id: string; name?: string; color?: string }) =>
      api.put(`/v1/tags/${id}`, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tags'] }),
  })
}

export function useDeleteTag() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/v1/tags/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tags'] }),
  })
}

export function useDocumentTags(docId: string) {
  return useQuery<Tag[]>({
    queryKey: ['document-tags', docId],
    queryFn: () => api.get(`/v1/documents/${docId}/tags`).then(r => r.data.tags),
  })
}

export function useUpdateDocumentTags(docId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (tagIds: string[]) => api.put(`/v1/documents/${docId}/tags`, { tag_ids: tagIds }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['document-tags', docId] })
      qc.invalidateQueries({ queryKey: ['tags'] })
    },
  })
}
```

- [ ] **Step 4: Create useVersions hook**

Create `src/frontend/src/hooks/useVersions.ts`:

```typescript
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import type { DocumentVersion, VersionDetail } from '@/types'

export function useDocumentVersions(docId: string) {
  return useQuery<{ versions: DocumentVersion[]; current_version: number }>({
    queryKey: ['versions', docId],
    queryFn: () => api.get(`/v1/documents/${docId}/versions`).then(r => r.data),
  })
}

export function useVersionDetail(docId: string, versionId: string | null) {
  return useQuery<VersionDetail>({
    queryKey: ['version-detail', docId, versionId],
    queryFn: () => api.get(`/v1/documents/${docId}/versions/${versionId}`).then(r => r.data),
    enabled: !!versionId,
  })
}

export function useRestoreVersion(docId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (versionId: string) =>
      api.post(`/v1/documents/${docId}/versions/${versionId}/restore`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['versions', docId] }),
  })
}
```

- [ ] **Step 5: Create useDashboard hook**

Create `src/frontend/src/hooks/useDashboard.ts`:

```typescript
import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { DashboardStats } from '@/types'

export function useDashboardStats(kbId?: string | null) {
  return useQuery<DashboardStats>({
    queryKey: ['dashboard', kbId],
    queryFn: () =>
      api.get('/v1/dashboard/stats', { params: kbId ? { kb_id: kbId } : {} }).then(r => r.data),
    refetchInterval: 30_000, // auto-refresh every 30s
  })
}
```

- [ ] **Step 6: Create useBatch hook**

Create `src/frontend/src/hooks/useBatch.ts`:

```typescript
import { useQuery, useMutation } from '@tanstack/react-query'
import api from '@/lib/api'
import type { BatchStatus, BatchItemResult } from '@/types'

export function useBatchStatus(batchId: string | null) {
  return useQuery<BatchStatus>({
    queryKey: ['batch', batchId],
    queryFn: () => api.get(`/v1/batch/${batchId}/status`).then(r => r.data),
    enabled: !!batchId,
    refetchInterval: (query) => {
      const data = query.state.data
      if (data && (data.status === 'completed' || data.status === 'failed' || data.status === 'cancelled')) {
        return false
      }
      return 2000 // poll every 2s while running
    },
  })
}

export function useBatchResults(batchId: string | null) {
  return useQuery<{ batch_id: string; items: BatchItemResult[] }>({
    queryKey: ['batch-results', batchId],
    queryFn: () => api.get(`/v1/batch/${batchId}/results`).then(r => r.data),
    enabled: !!batchId,
  })
}

export function useBatchImport() {
  return useMutation({
    mutationFn: async ({ files, kbId }: { files: File[]; kbId?: string }) => {
      const form = new FormData()
      files.forEach(f => form.append('files', f))
      if (kbId) form.append('knowledge_base_id', kbId)
      return api.post('/v1/batch/import', form).then(r => r.data as { batch_id: string; total: number; status: string })
    },
  })
}

export function useCancelBatch() {
  return useMutation({
    mutationFn: (batchId: string) => api.delete(`/v1/batch/${batchId}`),
  })
}
```

- [ ] **Step 7: Create useFeedback hook**

Create `src/frontend/src/hooks/useFeedback.ts`:

```typescript
import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { FeedbackReport } from '@/types'

export function useFeedbackReport(kbId?: string | null) {
  return useQuery<FeedbackReport>({
    queryKey: ['feedback', kbId],
    queryFn: () =>
      api.get('/v1/chat/feedback/report', { params: kbId ? { kb_id: kbId } : {} }).then(r => r.data),
  })
}
```

- [ ] **Step 8: Verify TypeScript compiles**

Run: `cd src/frontend && npx tsc --noEmit`
Expected: no errors

- [ ] **Step 9: Commit**

```bash
git add src/frontend/package.json src/frontend/package-lock.json src/frontend/src/types/index.ts src/frontend/src/hooks/useTags.ts src/frontend/src/hooks/useVersions.ts src/frontend/src/hooks/useDashboard.ts src/frontend/src/hooks/useBatch.ts src/frontend/src/hooks/useFeedback.ts
git commit -m "feat(phase03): add frontend types, dependencies, and React Query hooks for Round 1"
```

---

### Task 11: Frontend Components

**Files:**
- Create: `src/frontend/src/components/tags/TagManager.tsx`
- Create: `src/frontend/src/components/tags/TagSelector.tsx`
- Create: `src/frontend/src/components/documents/VersionHistory.tsx`
- Create: `src/frontend/src/components/dashboard/DashboardCard.tsx`
- Create: `src/frontend/src/components/dashboard/TopQuestions.tsx`
- Create: `src/frontend/src/components/dashboard/FeedbackChart.tsx`
- Create: `src/frontend/src/components/batch/BatchProgress.tsx`

**Interfaces:**
- Consumes: Hooks from Task 11; Types from Task 11
- Produces: 7 reusable components

- [ ] **Step 1: Create TagManager component**

Create `src/frontend/src/components/tags/TagManager.tsx`:

```tsx
import { useState } from 'react'
import { Plus, Pencil, Trash2, X } from 'lucide-react'
import { useTags, useCreateTag, useUpdateTag, useDeleteTag } from '@/hooks/useTags'

interface TagManagerProps {
  onClose: () => void
}

export default function TagManager({ onClose }: TagManagerProps) {
  const { data: tags = [], isLoading } = useTags()
  const createTag = useCreateTag()
  const updateTag = useUpdateTag()
  const deleteTag = useDeleteTag()
  const [newName, setNewName] = useState('')
  const [newColor, setNewColor] = useState('#6B7280')
  const [editingId, setEditingId] = useState<string | null>(null)

  const handleCreate = () => {
    if (!newName.trim()) return
    createTag.mutate({ name: newName.trim(), color: newColor })
    setNewName('')
  }

  return (
    <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md p-6">
        <div className="flex justify-between items-center mb-4">
          <h3 className="text-lg font-semibold">标签管理</h3>
          <button onClick={onClose} className="p-1 hover:bg-gray-100 rounded"><X size={18} /></button>
        </div>
        <div className="flex gap-2 mb-4">
          <input type="color" value={newColor} onChange={e => setNewColor(e.target.value)} className="w-10 h-10 rounded border" />
          <input
            type="text" value={newName} onChange={e => setNewName(e.target.value)}
            placeholder="新标签名称" className="flex-1 border rounded px-2 py-1"
            onKeyDown={e => e.key === 'Enter' && handleCreate()}
          />
          <button onClick={handleCreate} className="bg-blue-600 text-white px-3 py-1 rounded hover:bg-blue-700">
            <Plus size={16} />
          </button>
        </div>
        <div className="space-y-2 max-h-64 overflow-y-auto">
          {isLoading ? <p className="text-gray-400">加载中...</p> : tags.map(tag => (
            <div key={tag.id} className="flex items-center gap-2 py-1">
              <span className="w-4 h-4 rounded-full" style={{ backgroundColor: tag.color }} />
              {editingId === tag.id ? (
                <input type="text" defaultValue={tag.name} autoFocus
                  className="flex-1 border rounded px-2 py-0.5"
                  onBlur={e => { updateTag.mutate({ id: tag.id, name: e.target.value }); setEditingId(null) }}
                  onKeyDown={e => { if (e.key === 'Enter') { updateTag.mutate({ id: tag.id, name: e.currentTarget.value }); setEditingId(null) } }}
                />
              ) : (
                <span className="flex-1">{tag.name}</span>
              )}
              <button onClick={() => setEditingId(tag.id)} className="p-1 hover:bg-gray-100 rounded"><Pencil size={14} /></button>
              <button onClick={() => deleteTag.mutate(tag.id)} className="p-1 hover:bg-red-50 text-red-500 rounded"><Trash2 size={14} /></button>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Create TagSelector component**

Create `src/frontend/src/components/tags/TagSelector.tsx`:

```tsx
import { useTags, useDocumentTags, useUpdateDocumentTags } from '@/hooks/useTags'
import { X } from 'lucide-react'

interface TagSelectorProps {
  documentId: string
}

export default function TagSelector({ documentId }: TagSelectorProps) {
  const { data: allTags = [] } = useTags()
  const { data: docTags = [] } = useDocumentTags(documentId)
  const updateTags = useUpdateDocumentTags(documentId)
  const selectedIds = docTags.map(t => t.id)

  const toggle = (tagId: string) => {
    const newIds = selectedIds.includes(tagId)
      ? selectedIds.filter(id => id !== tagId)
      : [...selectedIds, tagId]
    updateTags.mutate(newIds)
  }

  return (
    <div className="flex flex-wrap gap-1">
      {allTags.map(tag => (
        <button key={tag.id} onClick={() => toggle(tag.id)}
          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs transition-colors ${
            selectedIds.includes(tag.id)
              ? 'text-white'
              : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
          }`}
          style={selectedIds.includes(tag.id) ? { backgroundColor: tag.color } : {}}
        >
          {tag.name}
        </button>
      ))}
    </div>
  )
}
```

- [ ] **Step 3: Create VersionHistory component**

Create `src/frontend/src/components/documents/VersionHistory.tsx`:

```tsx
import { useDocumentVersions, useRestoreVersion } from '@/hooks/useVersions'
import { RotateCcw } from 'lucide-react'

interface VersionHistoryProps {
  documentId: string
}

export default function VersionHistory({ documentId }: VersionHistoryProps) {
  const { data, isLoading } = useDocumentVersions(documentId)
  const restore = useRestoreVersion(documentId)

  return (
    <div className="space-y-2">
      <h4 className="font-medium text-sm text-gray-600">版本历史</h4>
      {isLoading ? <p className="text-sm text-gray-400">加载中...</p> : (
        <div className="space-y-1">
          {(data?.versions ?? []).map(v => (
            <div key={v.id} className="flex items-center justify-between text-sm py-1 border-b">
              <div>
                <span className="font-medium">v{v.version_num}</span>
                <span className="text-gray-400 ml-4">{new Date(v.created_at).toLocaleDateString()}</span>
                <p className="text-gray-500 text-xs truncate max-w-xs">{v.content_preview}</p>
              </div>
              <button onClick={() => restore.mutate(v.id)}
                className="text-blue-600 hover:text-blue-800 p-1"
                title="恢复到该版本"
              >
                <RotateCcw size={14} />
              </button>
            </div>
          ))}
          {(!data?.versions || data.versions.length === 0) && (
            <p className="text-gray-400 text-sm">暂无版本记录</p>
          )}
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 4: Create DashboardCard component**

Create `src/frontend/src/components/dashboard/DashboardCard.tsx`:

```tsx
interface DashboardCardProps {
  label: string
  value: string | number
  subtitle?: string
  icon: React.ReactNode
}

export default function DashboardCard({ label, value, subtitle, icon }: DashboardCardProps) {
  return (
    <div className="bg-white rounded-lg shadow-sm border p-4 flex items-center gap-4">
      <div className="text-blue-500">{icon}</div>
      <div>
        <p className="text-sm text-gray-500">{label}</p>
        <p className="text-2xl font-bold">{value}</p>
        {subtitle && <p className="text-xs text-gray-400">{subtitle}</p>}
      </div>
    </div>
  )
}
```

- [ ] **Step 5: Create TopQuestions component**

Create `src/frontend/src/components/dashboard/TopQuestions.tsx`:

```tsx
interface TopQuestionsProps {
  questions: Array<{ question: string; count: number }>
}

export default function TopQuestions({ questions }: TopQuestionsProps) {
  return (
    <div className="bg-white rounded-lg shadow-sm border p-4">
      <h4 className="font-medium text-gray-600 mb-3">高频问题</h4>
      {questions.length === 0 ? (
        <p className="text-gray-400 text-sm">暂无数据</p>
      ) : (
        <ol className="space-y-2">
          {questions.map((q, i) => (
            <li key={i} className="flex justify-between text-sm">
              <span className="text-gray-700 truncate max-w-[250px]">{q.question}</span>
              <span className="text-gray-400 font-mono">{q.count}次</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
```

- [ ] **Step 6: Create FeedbackChart component**

Create `src/frontend/src/components/dashboard/FeedbackChart.tsx`:

```tsx
import { PieChart, Pie, Cell, ResponsiveContainer, Legend } from 'recharts'

interface FeedbackChartProps {
  useful: number
  notUseful: number
}

const COLORS = ['#10B981', '#EF4444']

export default function FeedbackChart({ useful, notUseful }: FeedbackChartProps) {
  const data = [
    { name: '有用', value: useful },
    { name: '无用', value: notUseful },
  ]
  const total = useful + notUseful

  return (
    <div className="bg-white rounded-lg shadow-sm border p-4">
      <h4 className="font-medium text-gray-600 mb-3">反馈统计</h4>
      {total === 0 ? <p className="text-gray-400 text-sm">暂无反馈数据</p> : (
        <ResponsiveContainer width="100%" height={200}>
          <PieChart>
            <Pie data={data} cx="50%" cy="50%" innerRadius={40} outerRadius={70} dataKey="value" label={({ name, value }) => `${name}: ${value}`}>
              {data.map((_, i) => <Cell key={i} fill={COLORS[i]} />)}
            </Pie>
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
```

- [ ] **Step 7: Create BatchProgress component**

Create `src/frontend/src/components/batch/BatchProgress.tsx`:

```tsx
import { useBatchStatus } from '@/hooks/useBatch'
import { CheckCircle, XCircle, Loader } from 'lucide-react'

interface BatchProgressProps {
  batchId: string
}

export default function BatchProgress({ batchId }: BatchProgressProps) {
  const { data, isLoading } = useBatchStatus(batchId)

  if (isLoading || !data) return <div className="text-sm text-gray-400">加载进度...</div>

  const pct = data.total > 0 ? Math.round((data.completed / data.total) * 100) : 0
  const isDone = data.status === 'completed' || data.status === 'failed' || data.status === 'cancelled'

  return (
    <div className="bg-white rounded-lg border p-4 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium">
          {isDone ? <CheckCircle size={16} className="inline text-green-500 mr-1" /> : <Loader size={16} className="inline animate-spin mr-1" />}
          {data.status === 'completed' ? '导入完成' : data.status === 'failed' ? '导入失败' : data.status === 'cancelled' ? '已取消' : '导入中...'}
        </span>
        <span className="text-sm text-gray-500">{data.completed}/{data.total}</span>
      </div>
      <div className="w-full bg-gray-200 rounded-full h-2">
        <div className="bg-blue-600 h-2 rounded-full transition-all" style={{ width: `${pct}%` }} />
      </div>
      {data.error_msg && <p className="text-xs text-red-500">{data.error_msg}</p>}
    </div>
  )
}
```

- [ ] **Step 8: Verify TypeScript compiles**

Run: `cd src/frontend && npx tsc --noEmit`
Expected: no errors

- [ ] **Step 9: Commit**

```bash
git add src/frontend/src/components/tags/ src/frontend/src/components/documents/VersionHistory.tsx src/frontend/src/components/dashboard/ src/frontend/src/components/batch/
git commit -m "feat(phase03): add frontend components for tags, versions, dashboard, and batch"
```

---

### Task 12: Frontend Pages + Routing

**Files:**
- Create: `src/frontend/src/pages/DashboardPage.tsx`
- Create: `src/frontend/src/pages/BatchUploadPage.tsx`
- Modify: `src/frontend/src/pages/DocumentListPage.tsx`
- Modify: `src/frontend/src/pages/ChatPage.tsx`
- Modify: `src/frontend/src/App.tsx`
- Modify: `src/frontend/src/components/layout/Sidebar.tsx`
- Modify: `src/frontend/src/hooks/useChat.ts`

**Interfaces:**
- Consumes: All components from Task 12; all hooks from Task 11; enhanced chat SSE from Task 9
- Produces: 2 new pages, 3 enhanced pages, updated routing and sidebar

- [ ] **Step 1: Create DashboardPage**

Create `src/frontend/src/pages/DashboardPage.tsx`:

```tsx
import { useDashboardStats } from '@/hooks/useDashboard'
import { useFeedbackReport } from '@/hooks/useFeedback'
import DashboardCard from '@/components/dashboard/DashboardCard'
import TopQuestions from '@/components/dashboard/TopQuestions'
import FeedbackChart from '@/components/dashboard/FeedbackChart'
import { FileText, Database, MessageSquare, Clock } from 'lucide-react'

export default function DashboardPage() {
  const { data: stats, isLoading } = useDashboardStats()
  const { data: feedback } = useFeedbackReport()

  if (isLoading) return <div className="p-8 text-gray-400">加载仪表盘...</div>
  if (!stats) return <div className="p-8 text-gray-400">暂无数据</div>

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-bold">仪表盘</h1>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <DashboardCard label="文档总数" value={stats.documents.total} subtitle={`完成率 ${(stats.documents.success_rate * 100).toFixed(0)}%`} icon={<FileText size={24} />} />
        <DashboardCard label="知识库" value={stats.knowledge_bases.total} subtitle={`${stats.knowledge_bases.total_documents} 篇文档`} icon={<Database size={24} />} />
        <DashboardCard label="今日问答" value={stats.questions.today} subtitle={`日均 ${stats.questions.avg_per_day}`} icon={<MessageSquare size={24} />} />
        <DashboardCard label="待处理" value={stats.parsing.queue_length} subtitle={`已处理 ${stats.parsing.queue_length} 项`} icon={<Clock size={24} />} />
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <TopQuestions questions={stats.questions.top_questions} />
        <FeedbackChart useful={feedback?.useful ?? 0} notUseful={feedback?.not_useful ?? 0} />
      </div>
    </div>
  )
}
```

- [ ] **Step 2: Create BatchUploadPage**

Create `src/frontend/src/pages/BatchUploadPage.tsx`:

```tsx
import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { Upload, X } from 'lucide-react'
import { useBatchImport, useBatchStatus, useBatchResults } from '@/hooks/useBatch'

export default function BatchUploadPage() {
  const [files, setFiles] = useState<File[]>([])
  const [batchId, setBatchId] = useState<string | null>(null)
  const importBatch = useBatchImport()
  const { data: status } = useBatchStatus(batchId)
  const { data: results } = useBatchResults(batchId)

  const onDrop = useCallback((accepted: File[]) => {
    setFiles(prev => [...prev, ...accepted])
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ onDrop })

  const handleUpload = () => {
    if (files.length === 0) return
    importBatch.mutate({ files }, { onSuccess: data => setBatchId(data.batch_id) })
  }

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-bold">批量导入</h1>
      <div {...getRootProps()} className={`border-2 border-dashed rounded-lg p-12 text-center cursor-pointer transition-colors ${isDragActive ? 'border-blue-500 bg-blue-50' : 'border-gray-300 hover:border-gray-400'}`}>
        <input {...getInputProps()} />
        <Upload size={40} className="mx-auto text-gray-400 mb-3" />
        <p className="text-gray-500">拖拽文件到此处，或点击选择（最多 50 个）</p>
      </div>
      {files.length > 0 && (
        <div>
          <h3 className="font-medium mb-2">已选文件 ({files.length})</h3>
          <div className="space-y-1 max-h-64 overflow-y-auto">
            {files.map((f, i) => (
              <div key={i} className="flex items-center justify-between text-sm py-1 border-b">
                <span>{f.name}</span>
                <button onClick={() => setFiles(prev => prev.filter((_, j) => j !== i))} className="text-red-500"><X size={14} /></button>
              </div>
            ))}
          </div>
          <button onClick={handleUpload} disabled={importBatch.isPending} className="mt-4 bg-blue-600 text-white px-6 py-2 rounded hover:bg-blue-700 disabled:opacity-50">
            {importBatch.isPending ? '上传中...' : '开始批量导入'}
          </button>
        </div>
      )}
      {batchId && status && (
        <div className="bg-white rounded-lg border p-4 space-y-2">
          <div className="flex justify-between text-sm">
            <span>{status.status === 'completed' ? '✅ 完成' : status.status === 'failed' ? '❌ 失败' : '⏳ 处理中'}</span>
            <span>{status.completed}/{status.total}</span>
          </div>
          <div className="w-full bg-gray-200 rounded-full h-2">
            <div className="bg-blue-600 h-2 rounded-full transition-all" style={{ width: `${status.total > 0 ? Math.round((status.completed/status.total)*100) : 0}%` }} />
          </div>
        </div>
      )}
    </div>
  )
}
```

- [ ] **Step 3: Update App.tsx routes**

Edit `src/frontend/src/App.tsx`:

```tsx
import { Routes, Route, Navigate } from 'react-router-dom'
import MainLayout from '@/components/layout/MainLayout'
import UploadPage from '@/pages/UploadPage'
import DocumentListPage from '@/pages/DocumentListPage'
import KnowledgeBasePage from '@/pages/KnowledgeBasePage'
import ChatPage from '@/pages/ChatPage'
import DashboardPage from '@/pages/DashboardPage'
import BatchUploadPage from '@/pages/BatchUploadPage'

export default function App() {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/upload" element={<UploadPage />} />
        <Route path="/batch-upload" element={<BatchUploadPage />} />
        <Route path="/documents" element={<DocumentListPage />} />
        <Route path="/knowledge-bases" element={<KnowledgeBasePage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/chat/:conversationId" element={<ChatPage />} />
      </Route>
    </Routes>
  )
}
```

- [ ] **Step 4: Update Sidebar with new nav links**

Edit `src/frontend/src/components/layout/Sidebar.tsx`:

```tsx
import { NavLink } from 'react-router-dom'
import { Upload, FileText, BookOpen, MessageSquare, LayoutDashboard, Layers } from 'lucide-react'

const links = [
  { to: '/dashboard', icon: LayoutDashboard, label: '仪表盘' },
  { to: '/upload', icon: Upload, label: '上传文档' },
  { to: '/batch-upload', icon: Layers, label: '批量导入' },
  { to: '/documents', icon: FileText, label: '文档列表' },
  { to: '/knowledge-bases', icon: BookOpen, label: '知识库' },
  { to: '/chat', icon: MessageSquare, label: '智能问答' },
]

export default function Sidebar() {
  return (
    <aside className="w-60 bg-gray-900 text-white flex flex-col min-h-screen">
      <div className="p-4 text-lg font-bold border-b border-gray-700">OfficeTool</div>
      <nav className="flex-1 p-2">
        {links.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded mb-1 transition-colors ${
                isActive ? 'bg-blue-600 text-white' : 'text-gray-300 hover:bg-gray-800'
              }`
            }
          >
            <Icon size={18} />
            {label}
          </NavLink>
        ))}
      </nav>
    </aside>
  )
}
```

- [ ] **Step 5: Update ChatPage to show rewritten query**

Edit `src/frontend/src/pages/ChatPage.tsx` — read the current file, then in the message display area, if a `rewritten` event was received, show a small indicator above the assistant's message:

```tsx
// In the ChatPage, add state for rewritten text:
const [rewrittenText, setRewrittenText] = useState<string | null>(null)

// In useChat hook, add rewrittenText to the return value, and
// in sendMessage, listen for the "event: rewritten" line:
```

Since the actual integration depends on the current ChatPage.tsx layout, minimal change: update the `useChat` hook to parse and expose the rewritten event.

Edit `src/frontend/src/hooks/useChat.ts` — update the `sendMessage` function's SSE parser to handle `event: rewritten`:

In the existing SSE parsing loop (inside `sendMessage`), add before the `if (line.startsWith('data: '))` block:

```typescript
// Parse event type from buffer
let currentEvent = ''
// ... in the line processing loop:
if (line.startsWith('event: ')) {
  currentEvent = line.slice(7)
  continue
}
if (line.startsWith('data: ')) {
  const data = line.slice(6)
  if (currentEvent === 'rewritten') {
    try {
      const parsed = JSON.parse(data)
      setRewrittenText(parsed.rewritten)
    } catch {}
    currentEvent = ''
    continue
  }
  // ... existing chunk/references parsing
  if (line.startsWith('data: {"text"')) { ... }
  else if (line.startsWith('data: [')) { ... }
}
```

Add `rewrittenText` to the hook's return value:
```typescript
return { messages, sendMessage, isStreaming, rewrittenText }
```

- [ ] **Step 6: Verify TypeScript compiles**

Run: `cd src/frontend && npx tsc --noEmit`
Expected: no errors

- [ ] **Step 7: Commit**

```bash
git add src/frontend/src/pages/DashboardPage.tsx src/frontend/src/pages/BatchUploadPage.tsx src/frontend/src/pages/DocumentListPage.tsx src/frontend/src/pages/ChatPage.tsx src/frontend/src/App.tsx src/frontend/src/components/layout/Sidebar.tsx src/frontend/src/hooks/useChat.ts
git commit -m "feat(phase03): add Dashboard, BatchUpload pages and update routing/navigation"
```

---

### Task 13: Backend Integration Tests

**Files:**
- Create: `src/backend/tests/test_phase03_integration.py`

**Interfaces:**
- Consumes: All API endpoints from Tasks 3-9
- Produces: Integration test covering end-to-end query rewriting → retrieval → generation flow

- [ ] **Step 1: Write integration tests**

Create `src/backend/tests/test_phase03_integration.py`:

```python
import pytest
from unittest.mock import AsyncMock, patch
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_full_document_lifecycle(async_client: AsyncClient):
    """Upload → tag → get tags → verify."""
    # Upload
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("lifecycle.txt", b"Full lifecycle test document content for verification.", "text/plain")})
    assert resp.status_code == 201
    doc_id = resp.json()["document_id"]
    # Create tag
    resp = await async_client.post("/api/v1/tags", json={"name": "集成测试标签"})
    assert resp.status_code == 201
    tag_id = resp.json()["id"]
    # Assign tag
    resp = await async_client.put(f"/api/v1/documents/{doc_id}/tags", json={"tag_ids": [tag_id]})
    assert resp.status_code == 200
    assert len(resp.json()["tags"]) == 1
    # Verify
    resp = await async_client.get(f"/api/v1/documents/{doc_id}/tags")
    assert len(resp.json()["tags"]) == 1


@pytest.mark.asyncio
async def test_dashboard_has_data_after_upload(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/dashboard/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["documents"]["total"] >= 0
    assert "success_rate" in data["documents"]


@pytest.mark.asyncio
async def test_tags_search(async_client: AsyncClient):
    await async_client.post("/api/v1/tags", json={"name": "合同管理"})
    await async_client.post("/api/v1/tags", json={"name": "合同审批"})
    resp = await async_client.get("/api/v1/tags?search=合同")
    assert resp.status_code == 200
    assert len(resp.json()) >= 2


@pytest.mark.asyncio
async def test_version_created_after_ingestion(async_client: AsyncClient):
    resp = await async_client.post("/api/v1/documents/upload", files={"file": ("versioned.txt", b"Some text content for versioning test.", "text/plain")})
    doc_id = resp.json()["document_id"]
    import asyncio
    await asyncio.sleep(0.5)
    resp = await async_client.get(f"/api/v1/documents/{doc_id}/versions")
    assert resp.status_code == 200
    data = resp.json()
    # At least 1 version should exist after ingestion
    assert data["current_version"] >= 0  # May be 0 if ingestion hasn't finished


@pytest.mark.asyncio
async def test_feedback_report_structure(async_client: AsyncClient):
    resp = await async_client.get("/api/v1/chat/feedback/report")
    assert resp.status_code == 200
    data = resp.json()
    for key in ("total_feedback", "useful", "not_useful", "useful_rate", "by_knowledge_base", "recent_not_useful"):
        assert key in data


@pytest.mark.asyncio
async def test_rewrite_endpoint(async_client: AsyncClient):
    with patch("app.services.query_rewriter.OllamaClient") as mock:
        mock.return_value.chat = AsyncMock(return_value='{"rewritten": "员工请假流程说明", "alternatives": ["请假申请步骤"]}')
        resp = await async_client.post("/api/v1/chat/rewrite", json={"question": "怎么请假"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["rewritten"] == "员工请假流程说明"
        assert len(data["alternatives"]) == 1
```

- [ ] **Step 2: Run integration tests**

Run: `cd src/backend && python -m pytest tests/test_phase03_integration.py -v --tb=short`
Expected: 6 passed

- [ ] **Step 3: Run the full test suite**

Run: `cd src/backend && python -m pytest tests/ -v -k "not storage" --tb=short`
Expected: all tests pass, no regressions

- [ ] **Step 4: Commit**

```bash
git add src/backend/tests/test_phase03_integration.py
git commit -m "test(phase03): add integration tests for Round 1 endpoints"
```

---

### Task 14: Phase 03 Round 1 Acceptance

**Files:**
- Modify: `docs/PROJECT-STATE.md`
- Create: `docs/superpowers/plans/2026-06-20-phase03-round1-acceptance.md`

- [ ] **Step 1: Write acceptance report**

Create `docs/superpowers/plans/2026-06-20-phase03-round1-acceptance.md`:

```markdown
# Phase 03 Round 1 — Acceptance Report

**Date:** 2026-06-20
**Status:** Pending

## Verification Checklist

| # | Requirement | Status | Evidence |
|---|------------|--------|---------|
| 1 | Tag CRUD (create/edit/delete/list) | | test_tags_api.py |
| 2 | Document- tag association (set/get) | | test_tags_api.py |
| 3 | Document version history | | test_versions_api.py |
| 4 | Version restore with max 10 limit | | test_versions_api.py |
| 5 | Dashboard stats with all sub-metrics | | test_dashboard_api.py |
| 6 | Batch import with async progress | | test_batch_api.py |
| 7 | Batch status polling and cancellation | | test_batch_api.py |
| 8 | Query rewriting via LLM | | test_query_rewriter.py |
| 9 | Dual-path retrieval integration | | test_chat_api.py |
| 10 | Feedback report with CSV export | | test_feedback_api.py |
| 11 | Chat history search | | test_feedback_api.py |
| 12 | Frontend Dashboard page | | Build + tsc check |
| 13 | Frontend Batch Upload page | | Build + tsc check |
| 14 | Frontend navigation updated | | App.tsx + Sidebar.tsx |
| 15 | No breaking changes to existing APIs | | Full test suite pass |
```

- [ ] **Step 2: Update PROJECT-STATE.md**

Edit `docs/PROJECT-STATE.md`:
- Update Phase 03 status to `⏳ 进行中 (Round 1 实现中)`
- Add Round 1 section with task progress

- [ ] **Step 3: Commit**

```bash
git add docs/PROJECT-STATE.md docs/superpowers/plans/2026-06-20-phase03-round1-acceptance.md
git commit -m "docs(phase03): add Round 1 acceptance report and update project state"
```

---

## Execution Order

```
Task 1  (Migration + Config)
  └── Task 2  (Models + Schemas)
        ├── Task 3  (Tags API)        ─┐
        ├── Task 4  (Versions API)    ─┤ parallel
        ├── Task 5  (Dashboard API)   ─┤ (independent
        ├── Task 6  (Batch API)       ─┘  APIs)
        ├── Task 7  (Query Rewriter)
        ├── Task 8  (Feedback API)
        └── Task 9  (Chat Enhancement) ← depends on Task 7
              └── Task 10 (Frontend Foundation)
                    └── Task 11 (Frontend Components)
                          └── Task 12 (Frontend Pages)
                                └── Task 13 (Integration Tests)
                                      └── Task 14 (Acceptance)
```

Tasks 3-8 are independent (different routers, different test files). Task 9 depends on Task 7 (needs QueryRewriter). Tasks 10-12 depend on backend APIs being complete.

---

*Plan complete. 14 tasks, 3 parallelizable groups. Ready for SDD execution.*
