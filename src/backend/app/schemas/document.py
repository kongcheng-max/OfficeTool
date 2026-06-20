from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DocumentCreate(BaseModel):
    """上传响应 — 返回给客户端"""
    document_id: UUID
    filename: str
    size: int
    status: str
    created_at: datetime


class DocumentResponse(BaseModel):
    """文档详情"""
    id: UUID
    filename: str
    file_size: int
    file_type: str
    status: str
    progress: int
    error_msg: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class DocumentStatusResponse(BaseModel):
    """解析状态"""
    id: UUID
    status: str
    progress: int
    result: dict | None = None


class ErrorResponse(BaseModel):
    """统一错误响应"""
    error: str = Field(..., description="错误码")
    message: str = Field(..., description="错误描述")
