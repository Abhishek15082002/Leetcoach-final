import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.leetcode import Credentials, SubmissionPage, SubmissionRecord
from app.models import Platform, Problem, Submission
from app.services.user_sync import UserNotFoundError, sync_user

COOKIES = Credentials(session="s", csrf_token="c")


def sub(id_: int, slug: str = "two-sum", status: str = "Accepted") -> SubmissionRecord:
    return SubmissionRecord(id=str(id_), slug=slug, timestamp=1_700_000_000 + id_, status=status)


class FakeLeetCode:
    """Pretend LeetCode. `history` is newest-first, like the real API, served 20 per page."""

    def __init__(self, history=(), recent=(), owner="rahul", exists=True) -> None:
        self.history, self.recent = list(history), list(recent)
        self.owner, self.exists = owner, exists
        self.pages_served = 0

    def username_exists(self, username):
        return self.exists

    def get_recent_accepted(self, username, limit=20):
        return self.recent[:limit]

    def get_signed_in_username(self, credentials):
        return self.owner

    def get_submission_page(self, credentials, offset=0, last_key=None):
        self.pages_served += 1
        chunk = self.history[offset : offset + 20]
        return SubmissionPage(
            submissions=chunk, has_next=offset + 20 < len(self.history), last_key=str(offset)
        )


@pytest.fixture
def catalog(db: Session) -> None:
    platform = Platform(slug="leetcode", name="LeetCode")
    db.add(platform)
    db.flush()
    for slug in ("two-sum", "coin-change"):
        db.add(Problem(platform_id=platform.id, slug=slug, title=slug))
    db.commit()


def stored(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Submission))


def test_public_mode_without_cookies(db: Session, catalog) -> None:
    lc = FakeLeetCode(recent=[sub(1), sub(2, "coin-change")])

    result = sync_user(db, lc, "rahul")

    assert (result.mode, result.added) == ("public", 2)
    assert stored(db) == 2


def test_full_mode_keeps_wrong_attempts(db: Session, catalog) -> None:
    history = [sub(3), sub(2, status="Wrong Answer"), sub(1, status="Time Limit Exceeded")]

    result = sync_user(db, FakeLeetCode(history=history), "rahul", COOKIES)

    assert (result.mode, result.added) == ("full", 3)
    statuses = set(db.scalars(select(Submission.status)))
    assert statuses == {"Accepted", "Wrong Answer", "Time Limit Exceeded"}


def test_cookies_of_another_user_are_not_used(db: Session, catalog) -> None:
    lc = FakeLeetCode(history=[sub(9)], recent=[sub(1)], owner="someone_else")

    result = sync_user(db, lc, "rahul", COOKIES)

    assert result.mode == "public"  # safety: never save someone_else's history as rahul's
    assert "someone_else" in result.warnings[0]
    assert lc.pages_served == 0


def test_resync_adds_only_new_and_stops_early(db: Session, catalog) -> None:
    old = [sub(i) for i in range(100, 0, -1)]  # 100 submissions = 5 pages
    sync_user(db, FakeLeetCode(history=old), "rahul", COOKIES)

    lc = FakeLeetCode(history=[sub(102), sub(101), *old])  # 2 new ones on top
    result = sync_user(db, lc, "rahul", COOKIES)

    assert result.added == 2
    assert stored(db) == 102
    assert lc.pages_served == 2  # page 1 has the new ones, page 2 has nothing new -> stop


def test_problem_missing_from_catalog_is_counted(db: Session, catalog) -> None:
    result = sync_user(db, FakeLeetCode(recent=[sub(1, "brand-new-problem")]), "rahul")

    assert (result.added, result.unknown_problems) == (0, 1)


def test_unknown_user_raises(db: Session, catalog) -> None:
    with pytest.raises(UserNotFoundError):
        sync_user(db, FakeLeetCode(exists=False), "nobody")
