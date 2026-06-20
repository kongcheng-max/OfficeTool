import asyncio
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, Form
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_async_session
from app.models.batch import Batch, BatchItem
from app.schemas.phase03 import (
    BatchCreateResponse,
    BatchStatusResponse,
    BatchResultsResponse,
    BatchItemResult,
)

router = APIRouter(prefix="/api/v1/batch", tags=["batch"])


@router.post("/import", status_code=202, response_model=BatchCreateResponse)
async def create_batch_import(
    files: list[UploadFile] = File(...),
    knowledge_base_id: uuid.UUID | None = Form(default=None),
    session: AsyncSession = Depends(get_async_session),
):
    if len(files) > settings.batch_max_files:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "TOO_MANY_FILES",
                "message": f"单次最多导入 {settings.batch_max_files} 个文件",
            },
        )
    batch = Batch(type="import", total=len(files))
    session.add(batch)
    await session.flush()

    # Read all file contents before spawning background task
    file_data = []
    for f in files:
        content = await f.read()
        file_data.append(
            (f.filename or "unknown", content, f.content_type or "application/octet-stream")
        )

    # Launch background processing
    from app.services.batch_service import BatchService

    svc = BatchService()
    asyncio.create_task(svc.run_import(batch.id, file_data, kb_id=knowledge_base_id))

    return BatchCreateResponse(batch_id=batch.id, total=len(files), status="pending")


@router.get("/{batch_id}/status", response_model=BatchStatusResponse)
async def get_batch_status(
    batch_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)
):
    batch = await session.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(
            status_code=404, detail={"error": "NOT_FOUND", "message": "批量任务不存在"}
        )
    return BatchStatusResponse(
        batch_id=batch.id,
        type=batch.type,
        status=batch.status,
        total=batch.total,
        completed=batch.completed,
        failed=batch.failed,
        error_msg=batch.error_msg,
    )


@router.delete("/{batch_id}", status_code=204)
async def cancel_batch(
    batch_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)
):
    from app.services.batch_service import BatchService

    svc = BatchService()
    await svc.cancel_batch(batch_id, session=session)


@router.get("/{batch_id}/results", response_model=BatchResultsResponse)
async def get_batch_results(
    batch_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)
):
    batch = await session.get(Batch, batch_id)
    if batch is None:
        raise HTTPException(
            status_code=404, detail={"error": "NOT_FOUND", "message": "批量任务不存在"}
        )
    items_result = await session.execute(
        select(BatchItem).where(BatchItem.batch_id == batch_id)
    )
    items = items_result.scalars().all()
    return BatchResultsResponse(
        batch_id=batch_id,
        items=[
            BatchItemResult(
                id=item.id,
                filename=item.filename,
                document_id=item.document_id,
                status=item.status,
                error_msg=item.error_msg,
            )
            for item in items
        ],
    )
