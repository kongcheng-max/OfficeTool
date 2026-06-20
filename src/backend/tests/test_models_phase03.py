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
    await async_session.refresh(batch, ["items"])
    assert batch.items[0].filename == "f1.pdf"
