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
