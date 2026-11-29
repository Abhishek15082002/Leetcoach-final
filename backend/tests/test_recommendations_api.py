from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.connectors.leetcode import SubmissionRecord
from app.models import Platform, Problem, Profile, Recommendation, Submission, Tag
from app.services.user_sync import sync_user


@pytest.fixture
def setup(db: Session) -> Profile:
    platform = Platform(slug="leetcode", name="LeetCode")
    array, graph = Tag(slug="array", name="Array"), Tag(slug="graph", name="Graph")
    db.add_all([platform, array, graph])
    db.flush()
    for i in range(1, 21):
        p = Problem(platform_id=platform.id, slug=f"p{i}", title=f"P{i}", difficulty="Medium",
                    ac_rate=40.0 + i, is_paid_only=False)
        p.tags = [graph] if i > 15 else [array]
        db.add(p)
    profile = Profile(platform_id=platform.id, username="rahul", history_mode="full")
    db.add(profile)
    db.flush()
    db.add(Submission(profile_id=profile.id, problem_id=1, external_id="1", status="Accepted",
                      submitted_at=datetime.now(UTC) - timedelta(days=2)))
    db.commit()
    return profile


def count_recs(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Recommendation))


def test_today_returns_reasons_and_skips_solved(client: TestClient, setup, db: Session) -> None:
    body = client.get("/users/rahul/recommendations/today?n=4").json()

    slugs = [p["slug"] for p in body["problems"]]
    assert len(slugs) == 4 and "p1" not in slugs
    for p in body["problems"]:
        assert p["reason"] and p["url"].startswith("https://leetcode.com/")


def test_recommendations_are_logged_once_per_week(client: TestClient, setup, db: Session) -> None:
    client.get("/users/rahul/recommendations/today?n=3")
    client.get("/users/rahul/recommendations/today?n=3")  # same picks again

    assert count_recs(db) == 3


def test_topic_mode_and_unknown_topic(client: TestClient, setup) -> None:
    body = client.get("/users/rahul/recommendations/topics/graph?n=3").json()
    assert {p["slug"] for p in body["problems"]} <= {"p16", "p17", "p18", "p19", "p20"}
    assert client.get("/users/rahul/recommendations/topics/nope").status_code == 404


def test_sync_marks_recommendation_solved(client: TestClient, setup, db: Session) -> None:
    picked = client.get("/users/rahul/recommendations/today?n=1").json()["problems"][0]["slug"]

    class FakeLeetCode:  # the user solves the recommended problem, then we sync
        def username_exists(self, u):
            return True

        def get_recent_accepted(self, u, limit=20):
            ts = int(datetime.now(UTC).timestamp()) + 60
            return [SubmissionRecord(id="999", slug=picked, timestamp=ts)]

    result = sync_user(db, FakeLeetCode(), "rahul")

    assert result.recommendations_solved == 1
    rec = db.scalar(select(Recommendation))
    assert rec.solved_at is not None
