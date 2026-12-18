from datetime import UTC, datetime, time, timedelta
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import settings
from api.models.course import Deadline
from api.repositories import dashboard_repository
from api.schemas.dashboard import (
    DashboardCardsOut,
    DashboardDeadlineOut,
    DashboardDueTodayOut,
    DashboardOut,
    DueCourseCardsOut,
    RecentQuizOut,
    WeakTopicOut,
)

UPCOMING_DAYS = 14
DUE_SOON_DAYS = 3
RECENT_ATTEMPTS = 5


def _end_of_local_day(now: datetime) -> datetime:
    """Start of tomorrow in the app timezone (Africa/Cairo), as an aware UTC datetime."""
    tz = ZoneInfo(settings.ai_quota_timezone)
    local_tomorrow = now.astimezone(tz).date() + timedelta(days=1)
    return datetime.combine(local_tomorrow, time.min, tzinfo=tz).astimezone(UTC)


def _deadline_out(deadline: Deadline, course_name: str) -> DashboardDeadlineOut:
    assert deadline.due_at is not None
    return DashboardDeadlineOut(
        id=deadline.id,
        course_id=deadline.course_id,
        course_name=course_name,
        kind=deadline.kind,
        title=deadline.title,
        due_at=deadline.due_at,
    )


async def get_dashboard(
    db: AsyncSession, user_id: uuid.UUID, *, now: datetime | None = None
) -> DashboardOut:
    now = now or datetime.now(UTC)
    end_of_today = _end_of_local_day(now)

    due_rows = await dashboard_repository.due_flashcards_by_course(db, user_id, end_of_today)
    due_flashcards = [
        DueCourseCardsOut(course_id=cid, course_name=name, due_count=int(count))
        for cid, name, count in due_rows
    ]

    upcoming = [
        _deadline_out(d, name)
        for d, name in await dashboard_repository.deadlines_between(
            db, user_id, now, now + timedelta(days=UPCOMING_DAYS)
        )
    ]
    soon_cutoff = now + timedelta(days=DUE_SOON_DAYS)
    due_soon = [d for d in upcoming if d.due_at < soon_cutoff]

    next_row = await dashboard_repository.next_deadline(db, user_id, now)

    attempts = await dashboard_repository.recent_finished_attempts(db, user_id, RECENT_ATTEMPTS)
    recent = [
        RecentQuizOut(
            attempt_id=attempt.id,
            quiz_id=quiz.id,
            quiz_title=quiz.title,
            course_id=quiz.course_id,
            course_name=course_name,
            score=attempt.score or 0.0,
            weak_topics=list(attempt.weak_topics or []),
            finished_at=attempt.finished_at,
        )
        for attempt, quiz, course_name in attempts
        if attempt.finished_at is not None
    ]

    weak: list[WeakTopicOut] = []
    seen: set[tuple[uuid.UUID, str]] = set()
    for attempt, quiz, course_name in attempts:
        for topic in attempt.weak_topics or []:
            key = (quiz.course_id, topic.strip().lower())
            if key in seen:
                continue
            seen.add(key)
            weak.append(
                WeakTopicOut(
                    topic=topic,
                    course_id=quiz.course_id,
                    course_name=course_name,
                    quiz_id=quiz.id,
                    material_ids=[str(m) for m in quiz.material_ids],
                )
            )

    cards = DashboardCardsOut(
        flashcards_due_today=sum(c.due_count for c in due_flashcards),
        average_quiz_score=await dashboard_repository.average_quiz_score(db, user_id),
        next_deadline=_deadline_out(*next_row) if next_row is not None else None,
        indexed_materials=await dashboard_repository.count_indexed_materials(db, user_id),
    )

    return DashboardOut(
        cards=cards,
        upcoming_deadlines=upcoming,
        due_today=DashboardDueTodayOut(flashcards=due_flashcards, deadlines=due_soon),
        weak_topics=weak,
        recent_quizzes=recent,
    )
