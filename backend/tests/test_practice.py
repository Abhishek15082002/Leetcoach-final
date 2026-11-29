from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.analytics.mastery import Attempt, TopicMastery, all_problem_stats
from app.analytics.readiness import CompanyProblem, readiness
from app.analytics.revision import revision_queue
from app.recommender.engine import CatalogEntry
from app.recommender.plan import PlanItem, build_plan

UTC_Z = ZoneInfo("UTC")
TODAY = date(2026, 11, 29)


def ac(pid: int, day: date, status: str = "Accepted", hour: int = 12) -> Attempt:
    return Attempt(pid, status, datetime(day.year, day.month, day.day, hour, tzinfo=UTC))


def days_ago(n: int) -> date:
    return TODAY - timedelta(days=n)


# ---------- revision ----------

def test_revision_follows_growing_gaps() -> None:
    attempts = [
        ac(1, days_ago(5)),                      # solved once 5 days ago -> due (gap 3)
        ac(2, days_ago(2)),                      # solved 2 days ago -> not yet due
        ac(3, days_ago(20)), ac(3, days_ago(5)),  # re-solved: stage 1, gap 7 -> not yet due
        ac(4, days_ago(30)), ac(4, days_ago(10)),  # stage 1, last 10 days ago -> due
    ]
    q = revision_queue(attempts, all_problem_stats(attempts), UTC_Z, TODAY)
    assert sorted(r.problem_id for r in q.due) == [1, 4]
    assert q.upcoming_7_days == 2


def test_revision_puts_struggled_problems_first_and_retires_mastered() -> None:
    struggled = [ac(1, days_ago(10), "Wrong Answer", 9), ac(1, days_ago(10), "Wrong Answer", 10),
                 ac(1, days_ago(10), "Accepted", 11)]
    easy = [ac(2, days_ago(10))]
    mastered = [ac(3, days_ago(d)) for d in (200, 150, 100, 60, 1)]  # 4 re-solves -> locked in
    attempts = struggled + easy + mastered

    q = revision_queue(attempts, all_problem_stats(attempts), UTC_Z, TODAY)

    assert [r.problem_id for r in q.due] == [1, 2]
    assert "2 wrong attempts" in q.due[0].reason
    assert q.locked_in == 1


# ---------- readiness ----------

def cp(pid: int, freq: int, tags=(("array", "Array"),), premium=False) -> CompanyProblem:
    return CompanyProblem(pid, freq, premium, tags)


def topic(slug: str, m: int) -> TopicMastery:
    return TopicMastery(slug, slug.title(), true_mastery=m)


def test_readiness_weights_most_asked_problems() -> None:
    problems = [cp(1, 100), cp(2, 10), cp(3, 10)]
    solved_big = readiness(problems, {1}, {"array": topic("array", 80)}, 0, TODAY)
    solved_small = readiness(problems, {2}, {"array": topic("array", 80)}, 0, TODAY)

    assert solved_big.coverage > solved_small.coverage
    assert solved_big.score > solved_small.score
    assert solved_big.topics[0].verdict == "ready"


def test_readiness_eta_and_next_problems_skip_premium() -> None:
    problems = [cp(i, 10, premium=(i == 1)) for i in range(1, 11)]
    r = readiness(problems, set(), {}, recent_solves_30d=30, today=TODAY)  # 1 solve/day

    assert r.remaining_for_target == 7  # 70% of 10 equally-weighted problems
    assert r.ready_by == TODAY + timedelta(days=7)
    assert 1 not in r.next_problem_ids and len(r.next_problem_ids) == 5
    assert r.topics[0].verdict == "weak"


def test_readiness_without_recent_activity_has_no_eta() -> None:
    assert readiness([cp(1, 5)], set(), {}, 0, TODAY).ready_by is None


# ---------- plan ----------

def entry(i: int) -> CatalogEntry:
    return CatalogEntry(i, f"p{i}", f"P{i}", "Medium", 50.0, (("array", "Array"),))


def items(kind: str, ids) -> list[PlanItem]:
    return [PlanItem(entry(i), kind, kind) for i in ids]


def test_plan_mixes_sources_revises_every_third_day_and_never_repeats() -> None:
    plan = build_plan(6, 3, TODAY, items("company", range(1, 20)), items("weak", range(100, 120)),
                      items("revision", [200, 201]))

    assert len(plan) == 6 and all(len(d.items) == 3 for d in plan)
    assert [i.kind for i in plan[0].items] == ["company", "weak", "company"]
    assert plan[2].items[-1].kind == "revision"
    assert plan[2].date == TODAY + timedelta(days=2)
    ids = [i.problem.id for d in plan for i in d.items]
    assert len(ids) == len(set(ids))


def test_plan_falls_back_when_a_pool_runs_dry_and_stops_when_empty() -> None:
    plan = build_plan(10, 2, TODAY, items("company", [1, 2, 3]), items("weak", []), [])

    assert [len(d.items) for d in plan] == [2, 1]  # 3 problems total, then nothing left
