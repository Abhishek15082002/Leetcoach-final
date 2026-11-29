import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Platform, Problem, Profile, SheetProblem, Submission
from app.recommender.engine import CatalogEntry, UserView, topic_picks
from app.services.sheets import SHEETS_DIR, famous_problem_ids, seed_all

SHEET = {
    "slug": "mini-10", "name": "Mini 10", "kind": "famous", "source": "test",
    "sections": [
        {"name": "Warm-up", "problems": ["p1", "p2", "p3"]},
        {"name": "Core", "problems": ["p4", "p5", "p2", "not-a-real-problem"]},  # p2 repeated
    ],
}  # fmt: skip

COMPANY = {
    "slug": "company-acme", "name": "Acme", "kind": "company", "source": "test (MIT)",
    "sections": [{"name": "Most asked first",
                  "problems": [{"slug": "p5", "freq": 9}, {"slug": "p1", "freq": 2}]}],
}  # fmt: skip


@pytest.fixture
def sheet_dir(tmp_path: Path) -> Path:
    (tmp_path / "mini.json").write_text(json.dumps(SHEET))
    return tmp_path


@pytest.fixture
def catalog(db: Session) -> Platform:
    platform = Platform(slug="leetcode", name="LeetCode")
    db.add(platform)
    db.flush()
    for i in range(1, 6):
        db.add(Problem(platform_id=platform.id, slug=f"p{i}", title=f"P{i}", difficulty="Easy",
                       ac_rate=50.0, is_paid_only=(i == 3)))
    db.commit()
    return platform


def test_seed_skips_unknown_and_duplicates_and_is_repeatable(db, catalog, sheet_dir) -> None:
    first = seed_all(db, sheet_dir)
    second = seed_all(db, sheet_dir)

    assert first.missing == {"mini-10": ["not-a-real-problem"]}
    assert first.problems == second.problems == 5
    assert db.scalar(select(func.count()).select_from(SheetProblem)) == 5


def test_company_sheets_in_subfolder_keep_frequency(client, db, catalog, sheet_dir) -> None:
    (sheet_dir / "companies").mkdir()
    (sheet_dir / "companies" / "acme.json").write_text(json.dumps(COMPANY))

    result = seed_all(db, sheet_dir)
    body = client.get("/sheets/company-acme").json()

    assert result.sheets == 2
    problems = body["sections"][0]["problems"]
    assert [(p["slug"], p["frequency"]) for p in problems] == [("p5", 9), ("p1", 2)]
    assert [s["slug"] for s in client.get("/sheets?kind=company").json()] == ["company-acme"]


def test_sheet_api_groups_by_section(client: TestClient, db, catalog, sheet_dir) -> None:
    seed_all(db, sheet_dir)

    listing = client.get("/sheets").json()
    detail = client.get("/sheets/mini-10").json()

    assert listing[0]["problems"] == 5 and listing[0]["premium"] == 1
    assert [s["name"] for s in detail["sections"]] == ["Warm-up", "Core"]
    assert [p["slug"] for p in detail["sections"][1]["problems"]] == ["p4", "p5"]
    assert client.get("/sheets/nope").status_code == 404


def test_user_progress_and_next_up(client: TestClient, db, catalog, sheet_dir) -> None:
    seed_all(db, sheet_dir)
    profile = Profile(platform_id=catalog.id, username="rahul", history_mode="full")
    db.add(profile)
    db.flush()
    now = datetime.now(UTC)
    db.add_all([
        Submission(profile_id=profile.id, problem_id=1, external_id="1", status="Accepted",
                   submitted_at=now),
        Submission(profile_id=profile.id, problem_id=2, external_id="2", status="Wrong Answer",
                   submitted_at=now),
    ])  # fmt: skip
    db.commit()

    progress = client.get("/users/rahul/sheets").json()[0]
    detail = client.get("/users/rahul/sheets/mini-10").json()

    assert (progress["solved"], progress["total"], progress["percent"]) == (1, 5, 20.0)
    statuses = {p["slug"]: p["status"] for s in detail["sections"] for p in s["problems"]}
    assert statuses == {"p1": "solved", "p2": "attempted", "p3": "todo", "p4": "todo",
                        "p5": "todo"}
    assert detail["next_up"]["slug"] == "p2"  # first unsolved; p3 is premium -> skipped later


def test_real_sheet_files_are_valid() -> None:
    files = sorted(SHEETS_DIR.glob("**/*.json"))
    assert {f.stem for f in files} >= {"blind-75", "grind-75", "neetcode-150", "company-google"}
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        assert data["kind"] in ("famous", "company") and data["source"], f.name
        items = [p for s in data["sections"] for p in s["problems"]]
        slugs = [p if isinstance(p, str) else p["slug"] for p in items]
        if data["kind"] == "famous":
            assert len(slugs) == len(set(slugs)), f"{f.name} has duplicates"
    assert (SHEETS_DIR / "companies" / "LICENSE-hxu296.txt").exists()  # MIT notice kept


def test_famous_problems_are_classics_and_get_boosted(db, catalog, sheet_dir) -> None:
    seed_all(db, sheet_dir)
    assert famous_problem_ids(db) == {1, 2, 3, 4, 5}

    plain = CatalogEntry(10, "plain", "Plain", "Medium", 50.0, (("array", "Array"),))
    classic = CatalogEntry(11, "classic", "Classic", "Medium", 50.0, (("array", "Array"),),
                           classic=True)
    view = UserView(mastery={}, solved=set(), attempted_unsolved=set(), solved_ac_rates=[57],
                    last_practised={}, medium_solved=20)
    picks = topic_picks([plain, classic], view, "array", datetime.now(UTC).date(), n=2)

    assert picks[0].problem.slug == "classic"
    assert picks[0].parts["classic"] == 1.0
