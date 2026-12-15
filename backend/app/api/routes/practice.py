"""Practice features (step 8).

GET /users/{u}/revision?n=5                          spaced-repetition: what to re-solve today
GET /users/{u}/readiness/{company_sheet}             "am I ready for Amazon?"
GET /users/{u}/plan?days=30&per_day=3&company=...    day-by-day prep plan to a deadline
GET /users/{u}/contests                              contest rating, history, next badge
GET /users/{u}/totals                                solved counts LeetCode shows publicly
"""

import time
from datetime import UTC, datetime, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.loader import UserData, load_problem_info, load_user_data
from app.analytics.mastery import ACCEPTED, all_problem_stats, topic_mastery
from app.analytics.readiness import CompanyProblem, readiness
from app.analytics.revision import revision_queue
from app.api.routes.connect import get_leetcode_client
from app.connectors.leetcode import ContestInfo, LeetCodeClient, LeetCodeError, PublicTotals
from app.db.session import get_db
from app.models import Problem, Sheet, SheetProblem
from app.recommender.engine import CatalogEntry, tag_importance, topic_needs, topic_picks
from app.recommender.loader import build_view, load_catalog
from app.recommender.plan import PlanItem, build_plan
from app.services.sheets import famous_problem_ids

router = APIRouter(prefix="/users", tags=["practice"])

DbSession = Annotated[Session, Depends(get_db)]
Client = Annotated[LeetCodeClient, Depends(get_leetcode_client)]


class ProblemOut(BaseModel):
    slug: str
    title: str
    difficulty: str | None
    ac_rate: float | None
    url: str
    tags: list[str]


def _problem(p: CatalogEntry) -> ProblemOut:
    return ProblemOut(
        slug=p.slug, title=p.title, difficulty=p.difficulty,
        ac_rate=round(p.ac_rate, 1) if p.ac_rate is not None else None,
        url=f"https://leetcode.com/problems/{p.slug}/", tags=[n for _, n in p.tags],
    )


def _load(db: Session, username: str) -> UserData:
    data = load_user_data(db, username)
    if data is None:
        raise HTTPException(404, f"'{username}' hasn't been synced yet - POST /sync/users first")
    return data


def _zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(400, f"unknown time zone '{tz}'") from None


def _all_problems(db: Session) -> dict[int, CatalogEntry]:
    """The free-problem catalog, by id (premium problems can't be opened, so never suggested)."""
    return {p.id: p for p in load_catalog(db)}


# ---------- Revision ----------

class RevisionOut(BaseModel):
    problem: ProblemOut
    stage: int
    last_solved: str
    overdue_days: int
    reason: str


class RevisionResponse(BaseModel):
    due_total: int
    upcoming_7_days: int
    locked_in: int
    items: list[RevisionOut]


@router.get("/{username}/revision")
def get_revision(
    username: str, db: DbSession, n: Annotated[int, Query(ge=1, le=20)] = 5, tz: str = "UTC"
) -> RevisionResponse:
    data = _load(db, username)
    zone = _zone(tz)
    catalog = _all_problems(db)
    q = revision_queue(
        data.attempts, all_problem_stats(data.attempts), zone, datetime.now(zone).date(),
        famous_problem_ids(db), n=n * 2,  # extra, in case some aren't in the free catalog
    )
    items = [
        RevisionOut(problem=_problem(catalog[r.problem_id]), stage=r.stage,
                    last_solved=r.last_solved.isoformat(), overdue_days=r.overdue_days,
                    reason=r.reason)
        for r in q.due if r.problem_id in catalog
    ][:n]
    return RevisionResponse(due_total=q.due_total, upcoming_7_days=q.upcoming_7_days,
                            locked_in=q.locked_in, items=items)


# ---------- Readiness ----------

class TopicVerdictOut(BaseModel):
    name: str
    share: float
    mastery: int
    verdict: str


class ReadinessResponse(BaseModel):
    company: str
    score: int
    coverage: float
    solved_top: int
    top_count: int
    remaining_for_target: int
    pace_per_day: float
    ready_by: str | None
    topics: list[TopicVerdictOut]
    next_problems: list[ProblemOut]
    note: str


def _company_sheet(db: Session, slug: str) -> Sheet:
    sheet = db.scalar(select(Sheet).where(Sheet.slug == slug))
    if sheet is None or sheet.kind != "company":
        raise HTTPException(404, f"no company sheet '{slug}' (e.g. 'company-amazon')")
    return sheet


def _recent_solves(data: UserData, days: int = 30) -> int:
    since = datetime.now(UTC) - timedelta(days=days)
    first_ac: dict[int, datetime] = {}
    for a in data.attempts:
        if a.status == ACCEPTED and a.problem_id not in first_ac:
            at = a.submitted_at if a.submitted_at.tzinfo else a.submitted_at.replace(tzinfo=UTC)
            first_ac[a.problem_id] = at
    return sum(1 for at in first_ac.values() if at >= since)


@router.get("/{username}/readiness/{company}")
def get_readiness(username: str, company: str, db: DbSession) -> ReadinessResponse:
    data = _load(db, username)
    sheet = _company_sheet(db, company)
    rows = db.execute(
        select(SheetProblem.problem_id, SheetProblem.frequency, Problem.is_paid_only)
        .join(Problem, Problem.id == SheetProblem.problem_id)
        .where(SheetProblem.sheet_id == sheet.id)
    ).all()
    info = load_problem_info(db, {pid for pid, _, _ in rows})
    problems = [CompanyProblem(pid, freq or 1, paid, info[pid].tags) for pid, freq, paid in rows]

    stats = all_problem_stats(data.attempts)
    solved = {pid for pid, s in stats.items() if s.solved}
    mastery = {t.slug: t for t in topic_mastery(stats, data.problems)}
    r = readiness(problems, solved, mastery, _recent_solves(data), datetime.now(UTC).date())
    catalog = _all_problems(db)
    return ReadinessResponse(
        company=sheet.name, score=r.score, coverage=r.coverage, solved_top=r.solved_top,
        top_count=r.top_count, remaining_for_target=r.remaining_for_target,
        pace_per_day=r.pace_per_day, ready_by=r.ready_by.isoformat() if r.ready_by else None,
        topics=[TopicVerdictOut(name=t.name, share=t.share, mastery=t.mastery, verdict=t.verdict)
                for t in r.topics],
        next_problems=[_problem(catalog[pid]) for pid in r.next_problem_ids if pid in catalog],
        note="Company data is community-reported, as of May 2022."
        + ("" if data.profile.history_mode == "full"
           else " Connect your full history for an accurate score."),
    )


# ---------- Prep plan ----------

class PlanItemOut(BaseModel):
    problem: ProblemOut
    kind: str
    reason: str


class PlanDayOut(BaseModel):
    day: int
    date: str
    items: list[PlanItemOut]


class PlanResponse(BaseModel):
    days: int
    per_day: int
    company: str | None
    plan: list[PlanDayOut]


@router.get("/{username}/plan")
def get_plan(
    username: str,
    db: DbSession,
    days: Annotated[int, Query(ge=1, le=90)] = 30,
    per_day: Annotated[int, Query(ge=1, le=10)] = 3,
    company: str | None = None,
    tz: str = "UTC",
) -> PlanResponse:
    data = _load(db, username)
    zone = _zone(tz)
    today = datetime.now(zone).date()
    catalog = load_catalog(db)
    by_id = {p.id: p for p in catalog}
    view = build_view(db, data)
    stats = all_problem_stats(data.attempts)

    def unsolved(pid: int) -> bool:
        return pid not in view.solved and pid in by_id

    # 1. Company (or Grind 75) problems, most important first.
    if company:
        sheet = _company_sheet(db, company)
        rows = db.execute(
            select(SheetProblem.problem_id, SheetProblem.frequency)
            .where(SheetProblem.sheet_id == sheet.id)
            .order_by(SheetProblem.frequency.desc())
        ).all()
        company_items = [
            PlanItem(by_id[pid], "company", f"Asked at {sheet.name} ({freq or 1}x reported).")
            for pid, freq in rows if unsolved(pid)
        ]
        company_name = sheet.name
    else:
        grind = db.scalar(select(Sheet).where(Sheet.slug == "grind-75"))
        ids = [e.problem_id for e in grind.entries] if grind else []
        company_items = [
            PlanItem(by_id[pid], "company", "Next on Grind 75.") for pid in ids if unsolved(pid)
        ]
        company_name = None

    # 2. Weak-topic problems: round-robin over the neediest topics.
    names = {s: n for p in catalog for s, n in p.tags}
    needs = topic_needs(view, tag_importance(catalog), names, today)[:6]
    per_topic = [topic_picks(catalog, view, t.slug, today, n=days) for t in needs]
    weak_items = []
    for i in range(days):
        for picks, need in zip(per_topic, needs, strict=True):
            if i < len(picks):
                weak_items.append(PlanItem(picks[i].problem, "weak",
                                           f"Builds {need.name} (mastery {need.mastery}/100)."))

    # 3. Revision.
    q = revision_queue(data.attempts, stats, zone, today, famous_problem_ids(db), n=days)
    revision_items = [PlanItem(by_id[r.problem_id], "revision", r.reason)
                      for r in q.due if r.problem_id in by_id]

    plan = build_plan(days, per_day, today, company_items, weak_items, revision_items)
    return PlanResponse(
        days=days, per_day=per_day, company=company_name,
        plan=[PlanDayOut(day=d.day, date=d.date.isoformat(),
                         items=[PlanItemOut(problem=_problem(i.problem), kind=i.kind,
                                            reason=i.reason) for i in d.items])
              for d in plan],
    )


# ---------- Contests ----------

BADGES = [("Knight", 1850), ("Guardian", 2200)]  # LeetCode's rating badges (approximate)
_contest_cache: dict[str, tuple[float, ContestInfo | None]] = {}
CONTEST_TTL = 900  # 15 minutes: contests are weekly, no need to ask LeetCode every click


class ContestResponse(BaseModel):
    participated: bool
    info: ContestInfo | None = None
    next_badge: str | None = None
    points_to_next_badge: int | None = None


@router.get("/{username}/contests")
def get_contests(username: str, client: Client) -> ContestResponse:
    key = username.lower()
    cached = _contest_cache.get(key)
    if cached and time.monotonic() - cached[0] < CONTEST_TTL:
        info = cached[1]
    else:
        try:
            info = client.get_contest_info(username)
        except LeetCodeError as e:
            if "does not exist" in str(e).lower():
                raise HTTPException(404, f"LeetCode user '{username}' does not exist") from None
            raise
        _contest_cache[key] = (time.monotonic(), info)

    if info is None:
        return ContestResponse(participated=False)
    nxt = next(((name, r) for name, r in BADGES if info.rating < r), None)
    return ContestResponse(
        participated=True, info=info,
        next_badge=nxt[0] if nxt else None,
        points_to_next_badge=round(nxt[1] - info.rating) if nxt else None,
    )


# ---------- Public totals ----------

_totals_cache: dict[str, tuple[float, PublicTotals]] = {}


@router.get("/{username}/totals")
def get_totals(username: str, client: Client) -> PublicTotals:
    """Some people hide their recent solves. Sync then finds nothing, and without these
    totals somebody with 500 solves would look like a beginner."""
    key = username.lower()
    cached = _totals_cache.get(key)
    if cached and time.monotonic() - cached[0] < CONTEST_TTL:
        return cached[1]
    try:
        totals = client.get_public_totals(username)
    except LeetCodeError as e:
        if "does not exist" in str(e).lower():
            raise HTTPException(404, f"LeetCode user '{username}' does not exist") from None
        raise HTTPException(502, "LeetCode didn't answer - try again in a minute") from None
    _totals_cache[key] = (time.monotonic(), totals)
    return totals
