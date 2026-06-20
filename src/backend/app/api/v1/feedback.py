import csv
import io
import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.conversation import Conversation, Message
from app.models.knowledge_base import KnowledgeBase
from app.schemas.phase03 import (
    FeedbackReport, FeedbackByKB, RecentNotUseful, ChatHistorySearchParams,
)

router = APIRouter()


@router.get("/api/v1/chat/feedback/report", response_model=FeedbackReport)
async def feedback_report(session: AsyncSession = Depends(get_async_session)):
    # Overall counts
    total = await session.execute(select(func.count()).select_from(Message).where(Message.feedback.isnot(None)))
    total_fb = total.scalar() or 0
    useful_r = await session.execute(select(func.count()).select_from(Message).where(Message.feedback == "useful"))
    useful = useful_r.scalar() or 0
    not_useful_r = await session.execute(select(func.count()).select_from(Message).where(Message.feedback == "not_useful"))
    not_useful = not_useful_r.scalar() or 0
    useful_rate = round(useful / total_fb, 3) if total_fb > 0 else 0.0

    # By KB
    # Get messages with feedback, join through conversations to KBs
    kb_stats = []
    kbs_result = await session.execute(select(KnowledgeBase))
    kbs = kbs_result.scalars().all()
    for kb in kbs:
        conv_ids_result = await session.execute(
            select(Conversation.id).where(Conversation.knowledge_base_id == kb.id)
        )
        conv_ids = [r[0] for r in conv_ids_result]
        if not conv_ids:
            continue
        kb_useful = await session.execute(
            select(func.count()).select_from(Message)
            .where(Message.conversation_id.in_(conv_ids), Message.feedback == "useful")
        )
        kb_not_useful = await session.execute(
            select(func.count()).select_from(Message)
            .where(Message.conversation_id.in_(conv_ids), Message.feedback == "not_useful")
        )
        u = kb_useful.scalar() or 0
        nu = kb_not_useful.scalar() or 0
        kb_stats.append(FeedbackByKB(
            kb_id=kb.id, kb_name=kb.name,
            useful=u, not_useful=nu,
            rate=round(u / (u + nu), 3) if (u + nu) > 0 else 0.0,
        ))

    # Recent not_useful
    recent_result = await session.execute(
        select(Message, Conversation)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.feedback == "not_useful")
        .order_by(Message.created_at.desc())
        .limit(10)
    )
    recent = []
    for msg, conv in recent_result:
        # Find the user message before this one
        prev_result = await session.execute(
            select(Message.content)
            .where(Message.conversation_id == conv.id, Message.role == "user")
            .order_by(Message.created_at.desc())
            .limit(1)
        )
        question = prev_result.scalar() or ""
        recent.append(RecentNotUseful(
            message_id=msg.id,
            question=question,
            answer_preview=msg.content[:200],
            created_at=str(msg.created_at),
        ))

    return FeedbackReport(
        total_feedback=total_fb,
        useful=useful,
        not_useful=not_useful,
        useful_rate=useful_rate,
        by_knowledge_base=kb_stats,
        recent_not_useful=recent,
    )


@router.get("/api/v1/chat/feedback/report/csv")
async def feedback_csv(session: AsyncSession = Depends(get_async_session)):
    result = await session.execute(
        select(Message).where(Message.feedback.isnot(None)).order_by(Message.created_at.desc()).limit(500)
    )
    msgs = result.scalars().all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["message_id", "role", "content", "feedback", "created_at"])
    for m in msgs:
        writer.writerow([str(m.id), m.role, m.content[:500], m.feedback, str(m.created_at)])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=feedback_report.csv"},
    )


@router.get("/api/v1/chat/history/search")
async def search_chat_history(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_async_session),
):
    from app.schemas.chat import ConversationResponse
    # Search conversations by title ILIKE
    conv_result = await session.execute(
        select(Conversation)
        .where(Conversation.title.ilike(f"%{q}%"))
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    convs = conv_result.scalars().all()
    # Also search messages by content
    msg_result = await session.execute(
        select(Message.conversation_id).distinct()
        .where(Message.content.ilike(f"%{q}%"))
        .limit(limit)
    )
    msg_conv_ids = [r[0] for r in msg_result]
    if msg_conv_ids:
        conv_from_msgs = await session.execute(
            select(Conversation).where(Conversation.id.in_(msg_conv_ids))
        )
        for c in conv_from_msgs.scalars():
            if c not in convs:
                convs.append(c)
    return [ConversationResponse.model_validate(c) for c in convs[:limit]]
