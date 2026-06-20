import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory, get_async_session
from app.models.conversation import Conversation, Message
from app.schemas.chat import (
    ChatRequest,
    ConversationResponse,
    FeedbackRequest,
    MessageResponse,
)

logger = logging.getLogger(__name__)

# RAG components are heavy imports (FlagEmbedding, Milvus SDK).
# Make them optional so the module loads even in environments where
# those packages are not installed.  Tests mock the module-level names.
try:
    from app.rag.generator import Generator  # noqa: F401
    from app.rag.retriever import Retriever  # noqa: F401
    from app.rag.embedder import Embedder  # noqa: F401
    from app.core.milvus import MilvusManager  # noqa: F401
except ImportError:
    Generator = None  # type: ignore[assignment,misc]
    Retriever = None  # type: ignore[assignment,misc]
    Embedder = None  # type: ignore[assignment,misc]
    MilvusManager = None  # type: ignore[assignment,misc]

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


@router.post("/completions")
async def chat_completions(
    body: ChatRequest, session: AsyncSession = Depends(get_async_session)
):
    # Create or reuse conversation
    conv_id = body.conversation_id
    if conv_id is None:
        conv = Conversation(
            knowledge_base_id=body.knowledge_base_id, title=body.question[:50]
        )
        session.add(conv)
        await session.flush()
        conv_id = conv.id

    # Always construct the Generator outside the try block so it is
    # available in event_stream even when retrieval fails.
    generator = Generator()

    # Build RAG retrieval pipeline (simplified — retriever wired properly in Task 14)
    try:
        embedder = Embedder()
        milvus = MilvusManager()
        retriever = Retriever(
            embedder=embedder, milvus_client=milvus, pg_session_factory=async_session_factory
        )

        context = await retriever.retrieve(
            body.question,
            knowledge_base_id=body.knowledge_base_id,
            top_k=body.top_k,
        )
    except Exception:
        logger.exception(
            "Failed to construct RAG retrieval pipeline; proceeding with empty context"
        )
        context = []

    # Store user message
    user_msg = Message(conversation_id=conv_id, role="user", content=body.question)
    session.add(user_msg)
    await session.flush()

    async def event_stream():
        full_answer: list[str] = []
        try:
            async for token in generator.generate(body.question, context):
                full_answer.append(token)
                yield f"event: chunk\ndata: {json.dumps({'text': token})}\n\n"
        except Exception as e:
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n"
            return

        # Build references from context
        refs = [
            {
                "document_name": c.get("document_name", ""),
                "chunk_id": c.get("chunk_id", ""),
                "text": c.get("content", "")[:200],
            }
            for c in context
        ]

        # Save assistant message (wrapped in try/except — improved in Task 14)
        answer_text = "".join(full_answer)
        assistant_msg_id = None
        try:
            async with async_session_factory() as save_session:
                assistant_msg = Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=answer_text,
                    references_json=refs,
                )
                save_session.add(assistant_msg)
                await save_session.flush()
                assistant_msg_id = str(assistant_msg.id)
                await save_session.commit()
        except Exception:
            logger.exception("Failed to save assistant message")

        yield f"event: references\ndata: {json.dumps(refs)}\n\n"
        yield (
            f"event: done\ndata: "
            f"{json.dumps({'conversation_id': str(conv_id), 'message_id': assistant_msg_id})}\n\n"
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/history", response_model=list[ConversationResponse])
async def chat_history(session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(
        select(Conversation).order_by(Conversation.updated_at.desc()).limit(50)
    )
    convs = result.scalars().all()
    return [ConversationResponse.model_validate(c) for c in convs]


@router.get(
    "/history/{conv_id}/messages", response_model=list[MessageResponse]
)
async def chat_messages(
    conv_id: uuid.UUID, session: AsyncSession = Depends(get_async_session)
):
    result = await session.execute(
        select(Message)
        .where(Message.conversation_id == conv_id)
        .order_by(Message.created_at)
    )
    msgs = result.scalars().all()
    return [MessageResponse.model_validate(m) for m in msgs]


@router.post("/feedback")
async def chat_feedback(
    body: FeedbackRequest, session: AsyncSession = Depends(get_async_session)
):
    msg = await session.get(Message, body.message_id)
    if msg is None:
        raise HTTPException(
            status_code=404,
            detail={"error": "NOT_FOUND", "message": "消息不存在"},
        )
    msg.feedback = body.feedback
    await session.flush()
    return {"message_id": str(body.message_id), "feedback": body.feedback}
