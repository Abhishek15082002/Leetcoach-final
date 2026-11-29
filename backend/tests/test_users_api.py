from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Platform, Problem, Profile, Submission, Tag


@pytest.fixture
def rahul(db: Session) -> Profile:
    """Rahul (full history): Two Sum first try, Coin Change after 2 wrong attempts."""
    platform = Platform(slug="leetcode", name="LeetCode")
    array, dp = Tag(slug="array", name="Array"), Tag(slug="dp", name="Dynamic Programming")
    db.add_all([platform, array, dp, Tag(slug="trie", name="Trie")])
    db.flush()
    two_sum = Problem(platform_id=platform.id, slug="two-sum", title="Two Sum", difficulty="Easy")
    coin = Problem(platform_id=platform.id, slug="coin-change", title="Coin", difficulty="Medium")
    two_sum.tags, coin.tags = [array], [array, dp]
    profile = Profile(platform_id=platform.id, username="Rahul", history_mode="full")
    db.add_all([two_sum, coin, profile])
    db.flush()

    now = datetime.now(UTC)
    rows = [
        (two_sum, "Accepted", now - timedelta(days=1)),
        (coin, "Wrong Answer", now - timedelta(minutes=30)),
        (coin, "Wrong Answer", now - timedelta(minutes=20)),
        (coin, "Accepted", now - timedelta(minutes=10)),
    ]
    for i, (problem, status, when) in enumerate(rows):
        db.add(Submission(profile_id=profile.id, problem_id=problem.id, external_id=str(i),
                          status=status, submitted_at=when))
    db.commit()
    return profile


def test_summary(client: TestClient, rahul: Profile) -> None:
    body = client.get("/users/rahul/summary").json()  # username is case-insensitive

    assert body["solved"] == 2
    assert body["solved_by_difficulty"] == {"Easy": 1, "Medium": 1, "Hard": 0}
    assert (body["submissions"], body["acceptance_rate"], body["first_try_rate"]) == (4, 0.5, 0.5)
    assert body["note"] is None


def test_public_history_hides_rates_that_would_be_fake(
    client: TestClient, rahul: Profile, db: Session
) -> None:
    rahul.history_mode = "public"
    db.commit()

    body = client.get("/users/rahul/summary").json()

    assert body["acceptance_rate"] is None and body["first_try_rate"] is None
    assert "cookies" in body["note"]


def test_topics(client: TestClient, rahul: Profile) -> None:
    topics = {t["slug"]: t for t in client.get("/users/rahul/topics").json()["topics"]}

    assert set(topics) == {"array", "dp"}
    assert topics["array"]["solved"] == 2
    assert topics["dp"]["avg_wrong_before_ac"] == 2.0
    assert topics["array"]["true_mastery"] > topics["dp"]["true_mastery"]


def test_topics_can_include_unstarted(client: TestClient, rahul: Profile) -> None:
    body = client.get("/users/rahul/topics?include_unstarted=true").json()
    trie = next(t for t in body["topics"] if t["slug"] == "trie")
    assert trie["level"] == "Not Started"


def test_activity(client: TestClient, rahul: Profile) -> None:
    body = client.get("/users/rahul/activity?days=30").json()

    assert len(body["heatmap"]) == 30
    assert body["streaks"]["current"] >= 1
    assert sum(d["solved"] for d in body["heatmap"]) == 2


def test_bad_timezone_is_400(client: TestClient, rahul: Profile) -> None:
    assert client.get("/users/rahul/activity?tz=Mars/Olympus").status_code == 400


def test_unsynced_user_is_404(client: TestClient, db: Session) -> None:
    response = client.get("/users/ghost/summary")
    assert response.status_code == 404
    assert "synced" in response.json()["detail"]
