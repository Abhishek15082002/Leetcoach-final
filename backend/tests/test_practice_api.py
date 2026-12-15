from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.routes import practice
from app.api.routes.connect import get_leetcode_client
from app.connectors.leetcode import ContestEntry, ContestInfo, LeetCodeError, PublicTotals
from app.main import app
from app.models import Platform, Problem, Profile, Sheet, SheetProblem, Submission, Tag


@pytest.fixture
def world(db: Session) -> Profile:
    """20 array problems; Amazon asks 1-10 (1 most); rahul solved 1 and 2 (struggled on 2)."""
    platform = Platform(slug="leetcode", name="LeetCode")
    array = Tag(slug="array", name="Array")
    db.add_all([platform, array])
    db.flush()
    for i in range(1, 21):
        p = Problem(id=i, platform_id=platform.id, slug=f"p{i}", title=f"P{i}",
                    difficulty="Medium", ac_rate=40.0 + i, is_paid_only=False)
        p.tags = [array]
        db.add(p)
    amazon = Sheet(slug="company-amazon", name="Amazon", kind="company", source="test")
    db.add(amazon)
    db.flush()
    for i in range(1, 11):
        db.add(SheetProblem(sheet_id=amazon.id, problem_id=i, position=i, frequency=20 - i))
    profile = Profile(platform_id=platform.id, username="rahul", history_mode="full")
    db.add(profile)
    db.flush()
    old = datetime.now(UTC) - timedelta(days=10)
    rows = [(1, "Accepted", old), (2, "Wrong Answer", old), (2, "Wrong Answer", old),
            (2, "Accepted", old + timedelta(minutes=5))]
    for n, (pid, status, at) in enumerate(rows):
        db.add(Submission(profile_id=profile.id, problem_id=pid, external_id=str(n),
                          status=status, submitted_at=at))
    db.commit()
    return profile


def test_revision_endpoint(client: TestClient, world) -> None:
    body = client.get("/users/rahul/revision").json()

    assert body["due_total"] == 2
    assert body["items"][0]["problem"]["slug"] == "p2"  # struggled -> first
    assert "wrong attempts" in body["items"][0]["reason"]


def test_readiness_endpoint(client: TestClient, world) -> None:
    body = client.get("/users/rahul/readiness/company-amazon").json()

    assert body["company"] == "Amazon"
    assert body["solved_top"] == 2 and body["top_count"] == 10
    assert 0 < body["score"] < 100
    assert body["next_problems"][0]["slug"] == "p3"  # most-asked unsolved
    assert client.get("/users/rahul/readiness/blind-75").status_code == 404


def test_plan_endpoint_company_first_and_no_solved(client: TestClient, world) -> None:
    body = client.get("/users/rahul/plan?days=3&per_day=2&company=company-amazon").json()

    first = body["plan"][0]["items"]
    assert first[0]["kind"] == "company" and first[0]["problem"]["slug"] == "p3"
    slugs = [i["problem"]["slug"] for d in body["plan"] for i in d["items"]]
    assert "p1" not in slugs and len(slugs) == len(set(slugs))


class FakeLeetCode:
    def __init__(self, info) -> None:
        self.info, self.calls = info, 0

    def get_contest_info(self, username):
        self.calls += 1
        if isinstance(self.info, Exception):
            raise self.info
        return self.info


@pytest.fixture
def contests():
    practice._contest_cache.clear()
    yield
    practice._contest_cache.clear()
    app.dependency_overrides.pop(get_leetcode_client, None)


def test_contests_next_badge_and_cache(client: TestClient, contests) -> None:
    entry = ContestEntry(title="Weekly 1", start_time=datetime.now(UTC), rating=1700.0,
                         ranking=500, problems_solved=3, total_problems=4)
    fake = FakeLeetCode(ContestInfo(attended=5, rating=1700.4, global_ranking=1000,
                                    total_participants=100000, top_percentage=12.5,
                                    badge=None, history=[entry]))
    app.dependency_overrides[get_leetcode_client] = lambda: fake

    body = client.get("/users/rahul/contests").json()
    client.get("/users/rahul/contests")

    assert (body["next_badge"], body["points_to_next_badge"]) == ("Knight", 150)
    assert fake.calls == 1  # second call served from cache


def test_contests_none_and_unknown_user(client: TestClient, contests) -> None:
    app.dependency_overrides[get_leetcode_client] = lambda: FakeLeetCode(None)
    assert client.get("/users/newbie/contests").json() == {
        "participated": False, "info": None, "next_badge": None, "points_to_next_badge": None}

    app.dependency_overrides[get_leetcode_client] = lambda: FakeLeetCode(
        LeetCodeError("That user does not exist."))
    assert client.get("/users/ghost/contests").status_code == 404


def test_totals_are_cached_and_unknown_user_is_404(client: TestClient, contests) -> None:
    class Totals:
        calls = 0

        def get_public_totals(self, username):
            Totals.calls += 1
            if username == "ghost":
                raise LeetCodeError("That user does not exist.")
            return PublicTotals(solved=564, by_difficulty={"Easy": 206}, topics=[])

    practice._totals_cache.clear()
    app.dependency_overrides[get_leetcode_client] = Totals
    assert client.get("/users/rahul/totals").json()["solved"] == 564
    client.get("/users/rahul/totals")
    assert Totals.calls == 1
    assert client.get("/users/ghost/totals").status_code == 404
    practice._totals_cache.clear()
