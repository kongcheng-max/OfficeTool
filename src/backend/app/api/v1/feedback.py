import csv
import io
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, case, select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_async_session
from app.models.conversation import Conversation, Message
from app.models.knowledge_base import KnowledgeBase
from app.schemas.phase03 import (
    FeedbackReport, FeedbackByKB, RecentNotUseful,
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

    # Per-KB feedback breakdown — single query (avoids N+1)
    kb_feedback_query = await session.execute(
        select(
            KnowledgeBase.id,
            KnowledgeBase.name,
            func.count(case((Message.feedback == "useful", 1))).label("useful"),
            func.count(case((Message.feedback == "not_useful", 1))).label("not_useful"),
        )
        .select_from(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .join(KnowledgeBase, Conversation.knowledge_base_id == KnowledgeBase.id)
        .where(Message.feedback.isnot(None))
        .group_by(KnowledgeBase.id, KnowledgeBase.name)
    )
    kb_stats = [
        FeedbackByKB(
            kb_id=row[0],
            kb_name=row[1],
            useful=row[2],
            not_useful=row[3],
            rate=round(row[2] / (row[2] + row[3]), 3) if (row[2] + row[3]) > 0 else 0.0,
        )
        for row in kb_feedback_query
    ]

    # Recent not_useful
    recent_result = await session.execute(
        select(Message, Conversation)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.feedback == "not_useful")
        .order_by(Message.created_at.desc())
        .limit(10)
    )
    rows = [(msg, conv) for msg, conv in recent_result]

    # Fetch latest user message per conversation in one batch query (avoids N+1)
    conv_ids = [conv.id for _, conv in rows]
    user_msgs: dict = {}
    if conv_ids:
        subq = (
            select(
                Message.conversation_id,
                func.max(Message.created_at).label("max_ts"),
            )
            .where(Message.role == "user", Message.conversation_id.in_(conv_ids))
            .group_by(Message.conversation_id)
            .subquery()
        )
        user_result = await session.execute(
            select(Message)
            .join(
                subq,
                and_(
                    Message.conversation_id == subq.c.conversation_id,
                    Message.created_at == subq.c.max_ts,
                ),
            )
            .where(Message.role == "user")
        )
        for um in user_result.scalars():
            user_msgs[um.conversation_id] = um.content

    recent = [
        RecentNotUseful(
            message_id=msg.id,
            question=user_msgs.get(conv.id, ""),
            answer_preview=msg.content[:200],
            created_at=msg.created_at.isoformat(),
        )
        for msg, conv in rows
    ]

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
        writer.writerow([str(m.id), m.role, m.content[:500], m.feedback, m.created_at.isoformat()])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=feedback_report.csv"},
    )


@router.get("/api/v1/chat/history/search")
async def search_chat_history(
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(20, ge=1, le=100),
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
