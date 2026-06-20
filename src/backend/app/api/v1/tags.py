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
        existing = await session.execute(
            select(Tag).where(Tag.name == body.name, Tag.id != tag_id)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=409, detail={"error": "ALREADY_EXISTS", "message": "标签名已存在"})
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
    if tag_ids:
        tag_result = await session.execute(select(Tag).where(Tag.id.in_(tag_ids)))
        tags = [TagResponse.model_validate(t) for t in tag_result.scalars().all()]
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
    tag_map = {}
    if body.tag_ids:
        tag_result = await session.execute(select(Tag).where(Tag.id.in_(body.tag_ids)))
        tag_map = {t.id: t for t in tag_result.scalars().all()}
    tags = []
    for tid in body.tag_ids:
        t = tag_map.get(tid)
        if t is None:
            raise HTTPException(status_code=400, detail={"error": "INVALID_TAG", "message": f"标签 {tid} 不存在"})
        dt = DocumentTag(document_id=doc_id, tag_id=tid)
        session.add(dt)
        tags.append(TagResponse.model_validate(t))
    await session.flush()
    return DocumentTagsResponse(document_id=doc_id, tags=tags)
