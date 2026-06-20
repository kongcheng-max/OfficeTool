import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.database import get_async_session
from app.models.document import Document
from app.models.knowledge_base import KnowledgeBase, KnowledgeBaseDocument
from app.models.conversation import Message
from app.schemas.phase03 import (
    DashboardStats, DocumentStats, KnowledgeBaseStats,
    QuestionStats, ParsingStats, TopQuestion,
)

router = APIRouter()


@router.get("/api/v1/dashboard/stats", response_model=DashboardStats)
async def dashboard_stats(
    kb_id: uuid.UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_async_session),
):
    # Document stats
    doc_counts = await session.execute(
        select(Document.status, func.count()).group_by(Document.status)
    )
    status_counts = {row[0]: row[1] for row in doc_counts}
    total_docs = sum(status_counts.values())
    completed = status_counts.get("completed", 0)
    failed = status_counts.get("failed", 0)
    doc_stats = DocumentStats(
        total=total_docs,
        pending=status_counts.get("pending", 0),
        processing=status_counts.get("processing", 0),
        completed=completed,
        failed=failed,
        success_rate=round(completed / total_docs, 2) if total_docs > 0 else 0.0,
    )

    # KB stats
    kb_count = await session.execute(select(func.count()).select_from(KnowledgeBase))
    kb_total = kb_count.scalar() or 0
    kbd_count = await session.execute(select(func.count()).select_from(KnowledgeBaseDocument))
    total_kb_docs = kbd_count.scalar() or 0
    kb_stats = KnowledgeBaseStats(total=kb_total, total_documents=total_kb_docs)

    # Question stats
    msg_count = await session.execute(
        select(func.count()).select_from(Message).where(Message.role == "user")
    )
    total_questions = msg_count.scalar() or 0
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    today_count = await session.execute(
        select(func.count()).select_from(Message)
        .where(Message.role == "user", Message.created_at >= today_start)
    )
    today_q = today_count.scalar() or 0
    # avg per day over last 30 days
    thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)
    recent_count = await session.execute(
        select(func.count()).select_from(Message)
        .where(Message.role == "user", Message.created_at >= thirty_days_ago)
    )
    avg_per_day = round(recent_count.scalar() / 30, 1) if recent_count.scalar() else 0.0

    # Top questions
    top_q_result = await session.execute(
        select(Message.content, func.count().label("cnt"))
        .where(Message.role == "user")
        .group_by(Message.content)
        .order_by(func.count().desc())
        .limit(settings.dashboard_top_questions)
    )
    top_questions = [TopQuestion(question=row[0], count=row[1]) for row in top_q_result]

    # Feedback counts
    useful_count = await session.execute(
        select(func.count()).select_from(Message).where(Message.feedback == "useful")
    )
    not_useful_count = await session.execute(
        select(func.count()).select_from(Message).where(Message.feedback == "not_useful")
    )
    question_stats = QuestionStats(
        total=total_questions,
        today=today_q,
        avg_per_day=avg_per_day,
        top_questions=top_questions,
        feedback_useful=useful_count.scalar() or 0,
        feedback_not_useful=not_useful_count.scalar() or 0,
    )

    # Parsing stats (simplified — avg_time not tracked yet)
    parsing_stats = ParsingStats(avg_time_ms=0.0, queue_length=status_counts.get("pending", 0) + status_counts.get("processing", 0))

    return DashboardStats(
        documents=doc_stats,
        knowledge_bases=kb_stats,
        questions=question_stats,
        parsing=parsing_stats,
    )
