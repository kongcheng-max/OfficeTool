import io
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_async_session
from app.core.storage import StorageService, get_storage
from app.models.document import Document
from app.schemas.document import DocumentCreate, DocumentResponse, DocumentStatusResponse

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])

ALLOWED_EXTENSIONS = {
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".pdf", ".odf", ".odt", ".ods", ".odp",
    ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".tif",
    ".txt", ".md", ".html", ".htm", ".xml",
    ".csv", ".json",
}


def _get_extension(filename: str) -> str:
    """Extract lowercase file extension."""
    dot_idx = filename.rfind(".")
    if dot_idx == -1:
        return ""
    return filename[dot_idx:].lower()


@router.post("/upload", status_code=201, response_model=DocumentCreate)
async def upload_document(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_async_session),
    storage: StorageService = Depends(get_storage),
):
    """Upload a document, store in MinIO, record metadata in database."""
    # 1. Validate file format
    ext = _get_extension(file.filename or "")
    if not ext or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "INVALID_FORMAT",
                "message": f"Unsupported file format: {ext or 'unknown'}",
            },
        )

    # 2. Read file content
    file_data = await file.read()

    # 3. Validate file size (max 100MB)
    max_size = 100 * 1024 * 1024
    if len(file_data) > max_size:
        raise HTTPException(
            status_code=413,
            detail={
                "error": "FILE_TOO_LARGE",
                "message": "File size exceeds 100MB limit",
            },
        )

    # 4. Store file in MinIO
    doc_id = uuid.uuid4()
    minio_path = f"raw/{doc_id}{ext}"
    await storage.ensure_bucket()
    await storage.upload_file(io.BytesIO(file_data), minio_path, len(file_data))

    # 5. Persist metadata in database
    now = datetime.now(timezone.utc)
    document = Document(
        id=doc_id,
        filename=file.filename or "unknown",
        file_type=ext.lstrip("."),
        file_size=len(file_data),
        minio_path=minio_path,
        status="pending",
        progress=0,
        created_at=now,
        updated_at=now,
    )
    session.add(document)
    await session.flush()

    return DocumentCreate(
        document_id=doc_id,
        filename=document.filename,
        size=document.file_size,
        status=document.status,
        created_at=now,
    )


@router.get("", response_model=list[DocumentResponse])
async def list_documents(session: AsyncSession = Depends(get_async_session)):
    """List all documents ordered by creation date (newest first)."""
    result = await session.execute(
        select(Document).order_by(Document.created_at.desc())
    )
    docs = result.scalars().all()
    return [DocumentResponse.model_validate(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
):
    """获取文档详情"""
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(
            status_code=404, detail={"error": "NOT_FOUND", "message": "文档不存在"}
        )
    return DocumentResponse.model_validate(document)


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
):
    """获取文档解析状态"""
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(
            status_code=404, detail={"error": "NOT_FOUND", "message": "文档不存在"}
        )

    result = None
    if document.status == "completed":
        result = {
            "markdown_url": f"/api/v1/documents/{document_id}/content.md",
            "json_url": f"/api/v1/documents/{document_id}/content.json",
        }

    return DocumentStatusResponse(
        id=document.id,
        status=document.status,
        progress=document.progress,
        result=result,
    )


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: uuid.UUID,
    session: AsyncSession = Depends(get_async_session),
    storage: StorageService = Depends(get_storage),
):
    """Delete a document and its MinIO object."""
    document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(
            status_code=404, detail={"error": "NOT_FOUND", "message": "文档不存在"}
        )
    # Delete from MinIO (best-effort)
    try:
        await storage.delete_file(document.minio_path)
    except Exception:
        pass
    await session.delete(document)
    await session.flush()
