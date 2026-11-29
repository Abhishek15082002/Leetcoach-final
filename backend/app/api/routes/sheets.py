"""Sheets (curated problem lists) and a user's progress through them.

GET /sheets?kind=famous                 all sheets
GET /sheets/{slug}                      one sheet, grouped by section
GET /users/{username}/sheets            progress on every sheet
GET /users/{username}/sheets/{slug}     one sheet with solved / attempted / todo per problem
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.analytics.loader import load_user_data
from app.analytics.mastery import all_problem_stats
from app.db.session import get_db
from app.models import Sheet, SheetProblem

router = APIRouter(tags=["sheets"])

DbSession = Annotated[Session, Depends(get_db)]
Status = Literal["solved", "attempted", "todo"]


class SheetInfo(BaseModel):
    slug: str
    name: str
    kind: str
    description: str | None
    source: str
    source_url: str | None
    problems: int
    premium: int  # LeetCode Premium-only problems in this sheet


class SheetProblemOut(BaseModel):
    slug: str
    title: str
    difficulty: str | None
    ac_rate: float | None
    url: str
    premium: bool
    frequency: int | None = None
    status: Status | None = None  # only when viewed for a user


class Section(BaseModel):
    name: str
    problems: list[SheetProblemOut]


class SheetDetail(BaseModel):
    sheet: SheetInfo
    sections: list[Section]


class Progress(BaseModel):
    slug: str
    name: str
    kind: str
    total: int
    solved: int
    percent: float


class UserSheetDetail(SheetDetail):
    progress: Progress
    next_up: SheetProblemOut | None  # first free problem not solved yet, in sheet order


# ---------- helpers ----------

def _info(sheet: Sheet) -> SheetInfo:
    return SheetInfo(
        slug=sheet.slug, name=sheet.name, kind=sheet.kind, description=sheet.description,
        source=sheet.source, source_url=sheet.source_url, problems=len(sheet.entries),
        premium=sum(1 for e in sheet.entries if e.problem.is_paid_only),
    )


def _problem(entry: SheetProblem, status: Status | None = None) -> SheetProblemOut:
    p = entry.problem
    return SheetProblemOut(
        slug=p.slug, title=p.title, difficulty=p.difficulty,
        ac_rate=round(p.ac_rate, 1) if p.ac_rate is not None else None,
        url=f"https://leetcode.com/problems/{p.slug}/", premium=p.is_paid_only,
        frequency=entry.frequency, status=status,
    )


def _sections(sheet: Sheet, status_of=None) -> list[Section]:
    sections: dict[str, list[SheetProblemOut]] = {}
    for e in sheet.entries:
        status = status_of(e.problem_id) if status_of else None
        sections.setdefault(e.section or "Problems", []).append(_problem(e, status))
    return [Section(name=name, problems=items) for name, items in sections.items()]


def _get_sheet(db: Session, slug: str) -> Sheet:
    sheet = db.scalar(
        select(Sheet)
        .where(Sheet.slug == slug)
        .options(selectinload(Sheet.entries).selectinload(SheetProblem.problem))
    )
    if sheet is None:
        raise HTTPException(404, f"no sheet '{slug}'")
    return sheet


def _user_status(db: Session, username: str):
    data = load_user_data(db, username)
    if data is None:
        raise HTTPException(404, f"'{username}' hasn't been synced yet - POST /sync/users first")
    stats = all_problem_stats(data.attempts)
    solved = {pid for pid, s in stats.items() if s.solved}
    attempted = set(stats) - solved

    def status_of(problem_id: int) -> Status:
        if problem_id in solved:
            return "solved"
        return "attempted" if problem_id in attempted else "todo"

    return solved, status_of


# ---------- endpoints ----------

@router.get("/sheets")
def list_sheets(db: DbSession, kind: str | None = None) -> list[SheetInfo]:
    query = select(Sheet).options(selectinload(Sheet.entries).selectinload(SheetProblem.problem))
    if kind:
        query = query.where(Sheet.kind == kind)
    return [_info(s) for s in db.scalars(query.order_by(Sheet.kind.desc(), Sheet.name))]


@router.get("/sheets/{slug}")
def get_sheet(slug: str, db: DbSession) -> SheetDetail:
    sheet = _get_sheet(db, slug)
    return SheetDetail(sheet=_info(sheet), sections=_sections(sheet))


@router.get("/users/{username}/sheets")
def user_sheet_progress(username: str, db: DbSession, kind: str | None = None) -> list[Progress]:
    solved, _ = _user_status(db, username)
    query = (
        select(Sheet.slug, Sheet.name, Sheet.kind, func.count(SheetProblem.problem_id))
        .join(SheetProblem)
        .group_by(Sheet.id)
        .order_by(Sheet.kind.desc(), Sheet.name)
    )
    if kind:
        query = query.where(Sheet.kind == kind)
    totals = db.execute(query).all()
    done = dict(
        db.execute(
            select(Sheet.slug, func.count())
            .join(SheetProblem)
            .where(SheetProblem.problem_id.in_(solved))
            .group_by(Sheet.slug)
        ).all()
    ) if solved else {}
    return [
        Progress(slug=s, name=n, kind=k, total=t, solved=done.get(s, 0),
                 percent=round(100 * done.get(s, 0) / t, 1) if t else 0.0)
        for s, n, k, t in totals
    ]


@router.get("/users/{username}/sheets/{slug}")
def user_sheet(username: str, slug: str, db: DbSession) -> UserSheetDetail:
    solved, status_of = _user_status(db, username)
    sheet = _get_sheet(db, slug)
    done = sum(1 for e in sheet.entries if e.problem_id in solved)
    total = len(sheet.entries)
    next_entry = next(
        (e for e in sheet.entries if e.problem_id not in solved and not e.problem.is_paid_only),
        None,
    )
    return UserSheetDetail(
        sheet=_info(sheet),
        sections=_sections(sheet, status_of),
        progress=Progress(slug=sheet.slug, name=sheet.name, kind=sheet.kind, total=total,
                          solved=done, percent=round(100 * done / total, 1) if total else 0.0),
        next_up=_problem(next_entry, status_of(next_entry.problem_id)) if next_entry else None,
    )
