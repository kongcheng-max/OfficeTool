import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseDocument
from app.models.conversation import Conversation, Message
from app.models.chunk import Chunk


async def test_create_knowledge_base(async_session: AsyncSession):
    kb = KnowledgeBase(name="法务合同库", description="测试")
    async_session.add(kb)
    await async_session.flush()
    assert kb.id is not None
    assert kb.name == "法务合同库"


async def test_add_document_to_knowledge_base(async_session: AsyncSession):
    kb = KnowledgeBase(name="测试库")
    async_session.add(kb)
    await async_session.flush()

    doc = Document(filename="test.pdf", file_type="pdf", file_size=1024, minio_path="raw/test.pdf", status="completed")
    async_session.add(doc)
    await async_session.flush()

    kbd = KnowledgeBaseDocument(knowledge_base_id=kb.id, document_id=doc.id)
    async_session.add(kbd)
    await async_session.flush()

    assert kbd.knowledge_base_id == kb.id
    assert kbd.document_id == doc.id


async def test_create_conversation_with_messages(async_session: AsyncSession):
    conv = Conversation(title="测试对话")
    async_session.add(conv)
    await async_session.flush()

    msg = Message(conversation_id=conv.id, role="user", content="你好")
    async_session.add(msg)
    await async_session.flush()

    assert msg.id is not None
    assert msg.role == "user"
    assert msg.conversation_id == conv.id


async def test_create_chunk(async_session: AsyncSession):
    doc = Document(filename="test.pdf", file_type="pdf", file_size=1024, minio_path="raw/test.pdf", status="completed")
    async_session.add(doc)
    await async_session.flush()

    chunk = Chunk(document_id=doc.id, chunk_index=0, content="测试内容", token_count=4)
    async_session.add(chunk)
    await async_session.flush()

    assert chunk.id is not None
    assert chunk.chunk_index == 0
    assert chunk.token_count == 4
