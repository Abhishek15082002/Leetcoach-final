"""User analytics endpoints. Sync the user first (POST /sync/users/{username}).

GET /users/{username}/summary
GET /users/{username}/topics?include_unstarted=false
GET /users/{username}/activity?days=365&tz=Asia/Kolkata
"""

from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.analytics.activity import heatmap, streaks
from app.analytics.loader import UserData, all_tags, load_user_data
from app.analytics.mastery import ACCEPTED, all_problem_stats, topic_mastery
from app.db.session import get_db

router = APIRouter(prefix="/users", tags=["users"])

DbSession = Annotated[Session, Depends(get_db)]


# ---------- Response shapes (also documented automatically on /docs) ----------

class Summary(BaseModel):
    username: str
    history_mode: str  # "public" (last ~20 solves) or "full"
    last_synced_at: datetime | None
    solved: int
    solved_by_difficulty: dict[str, int]
    submissions: int
    acceptance_rate: float | None  # accepted submissions / all submissions
    first_try_rate: float | None  # solved problems accepted on the 1st attempt
    note: str | None = None


class Topic(BaseModel):
    slug: str
    name: str
    solved: int
    attempted: int
    true_mastery: int
    level: str
    first_try_rate: float | None
    avg_wrong_before_ac: float | None


class TopicsResponse(BaseModel):
    history_mode: str
    topics: list[Topic]


class Day(BaseModel):
    date: date
    solved: int
    submissions: int


class StreakInfo(BaseModel):
    current: int
    longest: int
    last_active: date | None


class ActivityResponse(BaseModel):
    timezone: str
    streaks: StreakInfo
    heatmap: list[Day]


# ---------- Helpers ----------

PUBLIC_NOTE = (
    "Only the last ~20 accepted solves are known. Connect your LeetCode cookies for the "
    "full history - true mastery needs your wrong attempts too."
)


def _load(db: Session, username: str) -> UserData:
    data = load_user_data(db, username)
    if data is None:
        raise HTTPException(404, f"'{username}' hasn't been synced yet - POST /sync/users first")
    return data


def zone_or_400(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise HTTPException(400, f"unknown time zone '{tz}' (try 'Asia/Kolkata')") from None


# ---------- Endpoints ----------

@router.get("/{username}/summary")
def get_summary(username: str, db: DbSession) -> Summary:
    data = _load(db, username)
    stats = all_problem_stats(data.attempts)
    solved = [s for s in stats.values() if s.solved]

    by_difficulty = {"Easy": 0, "Medium": 0, "Hard": 0}
    for s in solved:
        d = data.problems[s.problem_id].difficulty
        if d in by_difficulty:
            by_difficulty[d] += 1

    accepted = sum(1 for a in data.attempts if a.status == ACCEPTED)
    full = data.profile.history_mode == "full"
    return Summary(
        username=data.profile.username,
        history_mode=data.profile.history_mode,
        last_synced_at=data.profile.last_synced_at,
        solved=len(solved),
        solved_by_difficulty=by_difficulty,
        submissions=len(data.attempts),
        # Without the full history every attempt we know is accepted -> rates would be fake.
        acceptance_rate=round(accepted / len(data.attempts), 3) if full and data.attempts else None,
        first_try_rate=round(sum(s.first_try for s in solved) / len(solved), 3)
        if full and solved
        else None,
        note=None if full else PUBLIC_NOTE,
    )


@router.get("/{username}/topics")
def get_topics(username: str, db: DbSession, include_unstarted: bool = False) -> TopicsResponse:
    data = _load(db, username)
    stats = all_problem_stats(data.attempts)
    topics = topic_mastery(stats, data.problems, all_tags(db) if include_unstarted else ())
    return TopicsResponse(
        history_mode=data.profile.history_mode,
        topics=[Topic.model_validate(t, from_attributes=True) for t in topics],
    )


@router.get("/{username}/activity")
def get_activity(
    username: str,
    db: DbSession,
    days: Annotated[int, Query(ge=7, le=730)] = 365,
    tz: str = "UTC",
) -> ActivityResponse:
    data = _load(db, username)
    zone = zone_or_400(tz)
    today = datetime.now(zone).date()
    s = streaks(data.attempts, zone, today)
    return ActivityResponse(
        timezone=tz,
        streaks=StreakInfo(current=s.current, longest=s.longest, last_active=s.last_active),
        heatmap=[Day(**vars(d)) for d in heatmap(data.attempts, zone, days, today)],
    )
