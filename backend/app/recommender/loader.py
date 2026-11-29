"""Build the recommender's inputs from the database."""

import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.activity import local_date
from app.analytics.loader import UserData
from app.analytics.mastery import ACCEPTED, all_problem_stats, topic_mastery
from app.models import Problem, Tag, problem_tags
from app.recommender.engine import CatalogEntry, UserView
from app.services.sheets import famous_problem_ids

RECENT_SOLVES = 50  # comfort level = median of the last 50 solves
CATALOG_TTL = 600  # seconds: the catalog changes weekly, no need to reload every request

_UTC = ZoneInfo("UTC")
_catalog_cache: tuple[float, list[CatalogEntry]] | None = None


def load_catalog(db: Session, *, use_cache: bool = True) -> list[CatalogEntry]:
    """All FREE problems with their tags (~3,300 rows). Cached in memory for 10 minutes."""
    global _catalog_cache
    if use_cache and _catalog_cache and time.monotonic() - _catalog_cache[0] < CATALOG_TTL:
        return _catalog_cache[1]

    tags: dict[int, list[tuple[str, str]]] = {}
    for pid, slug, name in db.execute(
        select(problem_tags.c.problem_id, Tag.slug, Tag.name).join(
            Tag, Tag.id == problem_tags.c.tag_id
        )
    ):
        tags.setdefault(pid, []).append((slug, name))

    classics = famous_problem_ids(db)
    catalog = [
        CatalogEntry(
            p.id, p.slug, p.title, p.difficulty, p.ac_rate, tuple(tags.get(p.id, ())),
            classic=p.id in classics,
        )
        for p in db.scalars(
            select(Problem).where(
                Problem.is_paid_only.is_(False),
                Problem.ac_rate.is_not(None),
                Problem.difficulty.is_not(None),
            )
        )
    ]
    if use_cache:
        _catalog_cache = (time.monotonic(), catalog)
    return catalog


def build_view(db: Session, data: UserData) -> UserView:
    stats = all_problem_stats(data.attempts)
    mastery = {t.slug: t for t in topic_mastery(stats, data.problems)}
    solved = {pid for pid, s in stats.items() if s.solved}
    attempted_unsolved = set(stats) - solved

    # First-accepted time per problem -> "recent solves" and "last practised per topic".
    first_ac: dict[int, datetime] = {}
    for a in data.attempts:  # already in time order
        if a.status == ACCEPTED and a.problem_id not in first_ac:
            first_ac[a.problem_id] = a.submitted_at
    recent = sorted(first_ac, key=lambda pid: first_ac[pid])[-RECENT_SOLVES:]
    ac_rates: dict[int, float] = {}
    if recent:
        rows = db.execute(select(Problem.id, Problem.ac_rate).where(Problem.id.in_(recent)))
        ac_rates = {pid: rate for pid, rate in rows}

    last_practised: dict[str, date] = {}
    for a in data.attempts:
        if a.status != ACCEPTED:
            continue
        day = local_date(a.submitted_at, _UTC)
        for slug, _ in data.problems[a.problem_id].tags:
            if slug not in last_practised or day > last_practised[slug]:
                last_practised[slug] = day

    return UserView(
        mastery=mastery,
        solved=solved,
        attempted_unsolved=attempted_unsolved,
        solved_ac_rates=[ac_rates[pid] for pid in recent if ac_rates.get(pid) is not None],
        last_practised=last_practised,
        medium_solved=sum(1 for pid in solved if data.problems[pid].difficulty == "Medium"),
    )
