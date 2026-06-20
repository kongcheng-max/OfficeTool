import asyncio
import json
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import async_session_factory, get_async_session
from app.core.dependencies import get_retriever
from app.models.conversation import Conversation, Message
from app.models.knowledge_base import KnowledgeBase
from app.schemas.chat import (
    ChatRequest,
    ConversationResponse,
    FeedbackRequest,
    MessageResponse,
)
from app.schemas.phase03 import RewriteRequest, RewriteResponse

logger = logging.getLogger(__name__)

# Generator is lightweight (wraps OllamaClient) — constructed per-request.
# Heavy RAG components (Embedder, MilvusManager, Retriever) are wired
# via FastAPI lifespan + dependency injection in app.main.
try:
    from app.rag.generator import Generator  # noqa: F401
except ImportError:
    Generator = None  # type: ignore[assignment,misc]

def _rrf_fuse_dual_path(
    results_a: list[dict],
    results_b: list[dict],
    k: int = 60,
    final_top_k: int = 5,
) -> list[dict]:
    """Reciprocal Rank Fusion across two ranked retrieval lists.

    Uses config-driven weights: vector_weight for original query (results_a),
    bm25_weight for rewritten query (results_b). Weights are normalized so
    they sum to 1.0.
    """
    from app.config import settings as _settings

    total_weight = _settings.retrieval_vector_weight + _settings.retrieval_bm25_weight
    weight_a = _settings.retrieval_vector_weight / total_weight
    weight_b = _settings.retrieval_bm25_weight / total_weight

    scores: dict[str, float] = {}
    content_map: dict[str, dict] = {}

    for rank, r in enumerate(results_a):
        cid = r["chunk_id"]
        scores[cid] = weight_a / (k + rank + 1)
        content_map[cid] = r

    for rank, r in enumerate(results_b):
        cid = r["chunk_id"]
        score_add = weight_b / (k + rank + 1)
        scores[cid] = scores.get(cid, 0.0) + score_add
        if cid not in content_map:
            content_map[cid] = r

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [
        {**content_map[cid], "rrf_score": round(score, 4)}
        for cid, score in ranked[:final_top_k]
    ]


router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


@router.post("/rewrite", response_model=RewriteResponse)
async def rewrite_query(body: RewriteRequest):
    from app.services.query_rewriter import QueryRewriter

    rewriter = QueryRewriter()
    result = await rewriter.rewrite(body.question)
    return RewriteResponse(**result)


@router.post("/completions")
async def chat_completions(
    body: ChatRequest,
    session: AsyncSession = Depends(get_async_session),
    retriever=Depends(get_retriever),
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

    # --- Look up entity_types from KB for graph retrieval ---
    kb_entity_types: list[str] | None = None
    if body.knowledge_base_id and settings.graph_enabled:
        try:
            kb = await session.get(KnowledgeBase, body.knowledge_base_id)
            if kb and kb.entity_types:
                kb_entity_types = kb.entity_types
        except Exception:
            pass  # fallback: no entity type filtering

    # --- Query rewriting (dual-path) ---
    rewritten_text = body.question
    alternatives: list[str] = []
    if settings.rewrite_enabled:
        try:
            from app.services.query_rewriter import QueryRewriter  # noqa: F811

            rewriter = QueryRewriter()
            rewrite_result = await rewriter.rewrite(body.question)
            rewritten_text = rewrite_result["rewritten"]
            alternatives = rewrite_result.get("alternatives", [])
        except Exception:
            pass  # fallback: use original question unchanged

    # --- Dual-path retrieval with RRF fusion ---
    if rewritten_text != body.question:
        # Parallel retrieval: original + rewritten queries
        try:
            original_results, rewritten_results = await asyncio.gather(
                retriever.retrieve(
                    body.question,
                    knowledge_base_id=body.knowledge_base_id,
                    top_k=body.top_k,
                    entity_types=kb_entity_types,
                    graph_enabled=settings.graph_enabled,
                ),
                retriever.retrieve(
                    rewritten_text,
                    knowledge_base_id=body.knowledge_base_id,
                    top_k=body.top_k,
                    entity_types=kb_entity_types,
                    graph_enabled=settings.graph_enabled,
                ),
            )
            context = _rrf_fuse_dual_path(
                original_results,
                rewritten_results,
                k=settings.retrieval_rrf_k,
                final_top_k=body.top_k,
            )
        except Exception:
            logger.exception(
                "Dual-path retrieval failed; falling back to single-path"
            )
            try:
                context = await retriever.retrieve(
                    body.question,
                    knowledge_base_id=body.knowledge_base_id,
                    top_k=body.top_k,
                    entity_types=kb_entity_types,
                    graph_enabled=settings.graph_enabled,
                )
            except Exception:
                context = []
    else:
        # Single-path retrieval (original behaviour)
        try:
            context = await retriever.retrieve(
                body.question,
                knowledge_base_id=body.knowledge_base_id,
                top_k=body.top_k,
                entity_types=kb_entity_types,
                graph_enabled=settings.graph_enabled,
            )
        except Exception:
            logger.exception("RAG retrieval failed; proceeding with empty context")
            context = []

    # Store user message
    user_msg = Message(conversation_id=conv_id, role="user", content=body.question)
    session.add(user_msg)
    await session.flush()

    # Generator is lightweight — constructed per-request
    generator = Generator()

    async def event_stream():
        # Emit rewritten event BEFORE any chunk events (backward-compatible —
        # existing clients ignore unknown event types)
        if rewritten_text != body.question:
            yield (
                f"event: rewritten\ndata: "
                f"{json.dumps({'original': body.question, 'rewritten': rewritten_text, 'alternatives': alternatives})}\n\n"
            )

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
