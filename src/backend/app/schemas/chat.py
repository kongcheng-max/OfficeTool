from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class Reference(BaseModel):
    document_name: str
    chunk_id: str
    text: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=5000)
    knowledge_base_id: UUID | None = None
    conversation_id: UUID | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class ChatResponse(BaseModel):
    answer: str
    references: list[Reference] = []
    conversation_id: str
    message_id: str


class FeedbackRequest(BaseModel):
    message_id: UUID
    feedback: str = Field(..., pattern="^(useful|not_useful)$")


class ConversationResponse(BaseModel):
    id: UUID
    title: str | None = None
    knowledge_base_id: UUID | None = None
    created_at: str
    updated_at: str
    model_config = {"from_attributes": True}

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def _dt_to_str(cls, v: object) -> str:
        """Coerce ORM datetime columns to ISO-8601 strings."""
        if isinstance(v, datetime):
            return v.isoformat()
        return str(v)


class MessageResponse(BaseModel):
    id: UUID
    role: str
    content: str
    references_json: list | None = None
    feedback: str | None = None
    created_at: str
    model_config = {"from_attributes": True}

    @field_validator("created_at", mode="before")
    @classmethod
    def _dt_to_str(cls, v: object) -> str:
        """Coerce ORM datetime columns to ISO-8601 strings."""
        if isinstance(v, datetime):
            return v.isoformat()
        return str(v)
