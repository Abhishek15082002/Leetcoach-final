"""Remember what we recommended, and notice when it gets solved.

These rows are the ML training data for step 10:
    features = what the rules saw (fit, need, bridge, kind...)
    label    = solved within 7 days of being recommended?
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Recommendation
from app.recommender.engine import Pick

# Showing the same problem again within a week isn't a new recommendation.
DEDUPE_WINDOW = timedelta(days=7)


def log_recommendations(db: Session, profile_id: int, picks: list[Pick], now: datetime) -> None:
    recent = set(
        db.scalars(
            select(Recommendation.problem_id).where(
                Recommendation.profile_id == profile_id,
                Recommendation.recommended_at >= now - DEDUPE_WINDOW,
            )
        )
    )
    for pick in picks:
        if pick.problem.id in recent:
            continue
        db.add(
            Recommendation(
                profile_id=profile_id,
                problem_id=pick.problem.id,
                kind=pick.kind,
                focus_tag=pick.focus_tag,
                score=round(pick.score, 4),
                features={**pick.parts, "ac_rate": pick.problem.ac_rate},
                recommended_at=now,
            )
        )
    db.commit()


def record_outcomes(db: Session, profile_id: int, accepted: list[tuple[int, datetime]]) -> int:
    """Called by user sync with newly stored ACCEPTED submissions (problem_id, time).
    Marks open recommendations for those problems as solved. Returns how many."""
    if not accepted:
        return 0
    first_solve: dict[int, datetime] = {}
    for pid, at in accepted:
        if pid not in first_solve or at < first_solve[pid]:
            first_solve[pid] = at

    marked = 0
    for rec in db.scalars(
        select(Recommendation).where(
            Recommendation.profile_id == profile_id,
            Recommendation.solved_at.is_(None),
            Recommendation.problem_id.in_(first_solve),
        )
    ):
        solved_at = first_solve[rec.problem_id]
        if _aware(solved_at) >= _aware(rec.recommended_at):  # solved AFTER we suggested it
            rec.solved_at = solved_at
            marked += 1
    return marked


def _aware(moment: datetime) -> datetime:
    """SQLite returns naive datetimes; everything we store is UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
