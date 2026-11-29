from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.leetcode import CatalogPage, CatalogProblem, TopicTag
from app.models import Problem, Tag
from app.services.catalog_sync import sync_catalog


def problem(n: int, ac_rate: float = 50.0, tags: tuple[str, ...] = ("array",)) -> CatalogProblem:
    return CatalogProblem(
        frontend_id=str(n),
        title=f"Problem {n}",
        slug=f"problem-{n}",
        difficulty="Easy",
        ac_rate=ac_rate,
        is_paid_only=False,
        topic_tags=[TopicTag(slug=t, name=t.title()) for t in tags],
    )


class FakeSource:
    """Pretends to be LeetCode: serves a fixed list of problems, page by page."""

    def __init__(self, problems: list[CatalogProblem]) -> None:
        self.problems = problems
        self.calls = 0

    def get_catalog_page(self, skip: int = 0, limit: int = 100) -> CatalogPage:
        self.calls += 1
        return CatalogPage(total=len(self.problems), problems=self.problems[skip : skip + limit])


def count(db: Session, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_first_sync_creates_problems_and_tags(db: Session) -> None:
    source = FakeSource([problem(i, tags=("array", "math")) for i in range(1, 6)])

    result = sync_catalog(db, source, page_size=2, pause=0)

    assert (result.fetched, result.created, result.updated) == (5, 5, 0)
    assert source.calls == 3  # pages of 2 + 2 + 1
    assert count(db, Problem) == 5
    assert count(db, Tag) == 2  # "array" and "math" shared, not duplicated


def test_second_sync_updates_instead_of_duplicating(db: Session) -> None:
    sync_catalog(db, FakeSource([problem(1, ac_rate=50.0)]), pause=0)

    result = sync_catalog(
        db, FakeSource([problem(1, ac_rate=61.5, tags=("dp",)), problem(2)]), pause=0
    )

    assert (result.created, result.updated) == (1, 1)
    assert count(db, Problem) == 2
    p1 = db.scalar(select(Problem).where(Problem.slug == "problem-1"))
    assert p1.ac_rate == 61.5
    assert [t.slug for t in p1.tags] == ["dp"]  # tags replaced, not appended
