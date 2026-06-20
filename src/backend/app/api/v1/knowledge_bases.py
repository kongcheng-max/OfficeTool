import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.core.database import get_async_session
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseDocument
from app.models.document import Document
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate, KnowledgeBaseUpdate, KnowledgeBaseResponse, AddDocumentToKBRequest,
)
from app.schemas.document import DocumentResponse

router = APIRouter(prefix="/api/v1/knowledge-bases", tags=["knowledge-bases"])


@router.post("", status_code=201, response_model=KnowledgeBaseResponse)
async def create_knowledge_base(body: KnowledgeBaseCreate, session: AsyncSession = Depends(get_async_session)):
    kb = KnowledgeBase(name=body.name, description=body.description)
    session.add(kb)
    await session.flush()
    return KnowledgeBaseResponse(
        id=kb.id, name=kb.name, description=kb.description, document_count=0,
        created_at=kb.created_at, updated_at=kb.updated_at,
    )


@router.get("", response_model=list[KnowledgeBaseResponse])
async def list_knowledge_bases(session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(
        select(KnowledgeBase).order_by(KnowledgeBase.created_at.desc())
    )
    kbs = result.scalars().all()
    # Batch count documents per knowledge base
    kb_ids = [kb.id for kb in kbs]
    counts: dict = {}
    if kb_ids:
        count_query = (
            select(KnowledgeBaseDocument.knowledge_base_id, func.count().label("cnt"))
            .where(KnowledgeBaseDocument.knowledge_base_id.in_(kb_ids))
            .group_by(KnowledgeBaseDocument.knowledge_base_id)
        )
        count_result = await session.execute(count_query)
        counts = {row.knowledge_base_id: row.cnt for row in count_result}
    return [
        KnowledgeBaseResponse(
            id=kb.id, name=kb.name, description=kb.description,
            document_count=counts.get(kb.id, 0),
            created_at=kb.created_at, updated_at=kb.updated_at,
        )
        for kb in kbs
    ]


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(kb_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    kb = await session.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "知识库不存在"})
    count_result = await session.execute(
        select(func.count()).select_from(KnowledgeBaseDocument).where(KnowledgeBaseDocument.knowledge_base_id == kb_id)
    )
    doc_count = count_result.scalar() or 0
    return KnowledgeBaseResponse(
        id=kb.id, name=kb.name, description=kb.description, document_count=doc_count,
        created_at=kb.created_at, updated_at=kb.updated_at,
    )


@router.put("/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(kb_id: uuid.UUID, body: KnowledgeBaseUpdate, session: AsyncSession = Depends(get_async_session)):
    kb = await session.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "知识库不存在"})
    if body.name is not None:
        kb.name = body.name
    if body.description is not None:
        kb.description = body.description
    kb.updated_at = datetime.now(timezone.utc)
    await session.flush()
    count_result = await session.execute(
        select(func.count()).select_from(KnowledgeBaseDocument).where(KnowledgeBaseDocument.knowledge_base_id == kb_id)
    )
    doc_count = count_result.scalar() or 0
    return KnowledgeBaseResponse(
        id=kb.id, name=kb.name, description=kb.description, document_count=doc_count,
        created_at=kb.created_at, updated_at=kb.updated_at,
    )


@router.delete("/{kb_id}", status_code=204)
async def delete_knowledge_base(kb_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    kb = await session.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "知识库不存在"})
    await session.delete(kb)
    await session.flush()


@router.post("/{kb_id}/documents", status_code=201)
async def add_document_to_kb(kb_id: uuid.UUID, body: AddDocumentToKBRequest, session: AsyncSession = Depends(get_async_session)):
    kb = await session.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "知识库不存在"})
    doc = await session.get(Document, body.document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "文档不存在"})
    existing = await session.execute(
        select(KnowledgeBaseDocument).where(
            KnowledgeBaseDocument.knowledge_base_id == kb_id,
            KnowledgeBaseDocument.document_id == body.document_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail={"error": "ALREADY_EXISTS", "message": "文档已在知识库中"})
    kbd = KnowledgeBaseDocument(knowledge_base_id=kb_id, document_id=body.document_id)
    session.add(kbd)
    await session.flush()
    return {"knowledge_base_id": str(kb_id), "document_id": str(body.document_id)}


@router.delete("/{kb_id}/documents/{doc_id}", status_code=204)
async def remove_document_from_kb(kb_id: uuid.UUID, doc_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(
        select(KnowledgeBaseDocument).where(
            KnowledgeBaseDocument.knowledge_base_id == kb_id,
            KnowledgeBaseDocument.document_id == doc_id,
        )
    )
    kbd = result.scalar_one_or_none()
    if kbd is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "关联不存在"})
    await session.delete(kbd)
    await session.flush()


@router.get("/{kb_id}/documents", response_model=list[DocumentResponse])
async def list_kb_documents(kb_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)):
    kb = await session.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail={"error": "NOT_FOUND", "message": "知识库不存在"})
    result = await session.execute(
        select(KnowledgeBaseDocument).where(KnowledgeBaseDocument.knowledge_base_id == kb_id)
    )
    kbds = result.scalars().all()
    doc_ids = [kbd.document_id for kbd in kbds]
    doc_result = await session.execute(select(Document).where(Document.id.in_(doc_ids)))
    docs = doc_result.scalars().all()
    return [DocumentResponse.model_validate(d) for d in docs]
