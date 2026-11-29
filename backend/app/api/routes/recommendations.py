"""Recommendations.

GET /users/{username}/recommendations/today?n=5          mixed plan across focus topics
GET /users/{username}/recommendations/topics/{tag}?n=5   best problems in one topic
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.analytics.loader import load_user_data
from app.db.session import get_db
from app.recommender.engine import Pick, todays_plan, topic_picks
from app.recommender.loader import build_view, load_catalog
from app.recommender.service import log_recommendations

router = APIRouter(prefix="/users", tags=["recommendations"])

DbSession = Annotated[Session, Depends(get_db)]
Count = Annotated[int, Query(ge=1, le=20)]


class Recommended(BaseModel):
    slug: str
    title: str
    difficulty: str
    ac_rate: float
    url: str
    tags: list[str]
    kind: str
    reason: str
    score: float
    classic: bool  # on Blind 75 / Grind 75 / NeetCode 150


class RecommendationsResponse(BaseModel):
    username: str
    history_mode: str
    problems: list[Recommended]


def _out(username: str, history_mode: str, picks: list[Pick]) -> RecommendationsResponse:
    return RecommendationsResponse(
        username=username,
        history_mode=history_mode,
        problems=[
            Recommended(
                slug=p.problem.slug,
                title=p.problem.title,
                difficulty=p.problem.difficulty,
                ac_rate=round(p.problem.ac_rate, 1),
                url=f"https://leetcode.com/problems/{p.problem.slug}/",
                tags=[name for _, name in p.problem.tags],
                kind=p.kind,
                reason=p.reason,
                score=round(p.score, 3),
                classic=p.problem.classic,
            )
            for p in picks
        ],
    )


def _context(db: Session, username: str):
    data = load_user_data(db, username)
    if data is None:
        raise HTTPException(404, f"'{username}' hasn't been synced yet - POST /sync/users first")
    return data, build_view(db, data), load_catalog(db)


@router.get("/{username}/recommendations/today")
def get_today(username: str, db: DbSession, n: Count = 5) -> RecommendationsResponse:
    data, view, catalog = _context(db, username)
    now = datetime.now(UTC)
    picks = todays_plan(catalog, view, now.date(), n)
    log_recommendations(db, data.profile.id, picks, now)
    return _out(data.profile.username, data.profile.history_mode, picks)


@router.get("/{username}/recommendations/topics/{tag_slug}")
def get_for_topic(
    username: str, tag_slug: str, db: DbSession, n: Count = 5
) -> RecommendationsResponse:
    data, view, catalog = _context(db, username)
    if not any(s == tag_slug for p in catalog for s, _ in p.tags):
        raise HTTPException(404, f"unknown topic '{tag_slug}' (use slugs like 'graph', 'trie')")
    now = datetime.now(UTC)
    picks = topic_picks(catalog, view, tag_slug, now.date(), n)
    log_recommendations(db, data.profile.id, picks, now)
    return _out(data.profile.username, data.profile.history_mode, picks)
