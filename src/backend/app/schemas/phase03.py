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
