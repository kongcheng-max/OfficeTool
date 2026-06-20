from uuid import uuid4
from datetime import datetime, timezone
from app.schemas.knowledge_base import KnowledgeBaseCreate, KnowledgeBaseResponse
from app.schemas.chat import ChatRequest, ChatResponse, Reference


def test_knowledge_base_create_validates():
    kb = KnowledgeBaseCreate(name="测试库", description="描述")
    assert kb.name == "测试库"


def test_knowledge_base_response_from_attributes():
    now = datetime.now(timezone.utc)
    kb_id = uuid4()
    resp = KnowledgeBaseResponse(id=kb_id, name="法务库", description="", document_count=0, created_at=now, updated_at=now)
    assert resp.id == kb_id


def test_chat_request_validates():
    req = ChatRequest(question="你好", knowledge_base_id=uuid4(), top_k=5)
    assert req.question == "你好"


def test_reference_model():
    ref = Reference(document_name="test.pdf", chunk_id=str(uuid4()), text="原文内容")
    assert ref.document_name == "test.pdf"


def test_chat_response_model():
    resp = ChatResponse(answer="答案", references=[], conversation_id=str(uuid4()), message_id=str(uuid4()))
    assert resp.answer == "答案"
