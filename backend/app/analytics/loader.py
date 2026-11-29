"""Load one user's data from the database, in the plain shapes the analytics functions use."""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.mastery import Attempt, ProblemInfo
from app.models import Problem, Profile, Submission, Tag, problem_tags


@dataclass
class UserData:
    profile: Profile
    attempts: list[Attempt]
    problems: dict[int, ProblemInfo]  # only the problems this user touched


def find_profile(db: Session, username: str) -> Profile | None:
    return db.scalar(select(Profile).where(func.lower(Profile.username) == username.lower()))


def load_user_data(db: Session, username: str) -> UserData | None:
    profile = find_profile(db, username)
    if profile is None:
        return None

    attempts = [
        Attempt(problem_id=pid, status=status, submitted_at=at)
        for pid, status, at in db.execute(
            select(Submission.problem_id, Submission.status, Submission.submitted_at)
            .where(Submission.profile_id == profile.id)
            .order_by(Submission.submitted_at)
        )
    ]
    problem_ids = {a.problem_id for a in attempts}
    return UserData(profile, attempts, load_problem_info(db, problem_ids))


def load_problem_info(db: Session, problem_ids: set[int]) -> dict[int, ProblemInfo]:
    if not problem_ids:
        return {}
    difficulty = dict(
        db.execute(select(Problem.id, Problem.difficulty).where(Problem.id.in_(problem_ids))).all()
    )
    tags: dict[int, list[tuple[str, str]]] = {pid: [] for pid in problem_ids}
    for pid, slug, name in db.execute(
        select(problem_tags.c.problem_id, Tag.slug, Tag.name)
        .join(Tag, Tag.id == problem_tags.c.tag_id)
        .where(problem_tags.c.problem_id.in_(problem_ids))
    ):
        tags[pid].append((slug, name))
    return {pid: ProblemInfo(difficulty.get(pid), tuple(tags[pid])) for pid in problem_ids}


def all_tags(db: Session) -> list[tuple[str, str]]:
    return [(slug, name) for slug, name in db.execute(select(Tag.slug, Tag.name))]
