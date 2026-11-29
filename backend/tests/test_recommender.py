from datetime import date

from app.analytics.mastery import TopicMastery
from app.recommender.engine import (
    CatalogEntry,
    UserView,
    difficulty_fit,
    tag_importance,
    todays_plan,
    topic_needs,
    topic_picks,
)

TODAY = date(2026, 11, 29)
TAG_NAMES = {
    "array": "Array", "graph": "Graph", "dynamic-programming": "Dynamic Programming",
    "trie": "Trie", "database": "Database", "breadth-first-search": "BFS",
    "depth-first-search": "DFS",
}  # fmt: skip


def entry(i: int, tags: tuple[str, ...], ac: float = 55.0, diff: str = "Medium") -> CatalogEntry:
    named = tuple((t, TAG_NAMES[t]) for t in tags)
    return CatalogEntry(i, f"p{i}", f"Problem {i}", diff, ac, named)


def mastery(**levels: int) -> dict[str, TopicMastery]:
    return {s: TopicMastery(s, TAG_NAMES[s], solved=5, true_mastery=v) for s, v in levels.items()}


def view(**kw) -> UserView:
    base = dict(mastery={}, solved=set(), attempted_unsolved=set(), solved_ac_rates=[],
                last_practised={}, medium_solved=20)
    return UserView(**{**base, **kw})


# A catalog: lots of array, some graph/dp/trie, and SQL problems that must be ignored.
CATALOG = (
    [entry(i, ("array",), ac=40 + i % 40) for i in range(1, 60)]
    + [entry(100 + i, ("graph", "array"), ac=45 + i) for i in range(10)]
    + [entry(200 + i, ("dynamic-programming",), ac=50 + i) for i in range(10)]
    + [entry(300 + i, ("trie",), ac=55 + i) for i in range(5)]
    + [entry(400 + i, ("database",), ac=60) for i in range(30)]
    + [entry(500 + i, ("breadth-first-search", "depth-first-search")) for i in range(5)]
)


def test_difficulty_fit_peaks_at_target() -> None:
    assert difficulty_fit(50, 50) == 1.0
    assert difficulty_fit(60, 50) > difficulty_fit(80, 50)


def test_weak_important_topic_outranks_strong_one() -> None:
    v = view(mastery=mastery(array=90, graph=10))
    needs = {t.slug: t for t in topic_needs(v, tag_importance(CATALOG), TAG_NAMES, TODAY)}
    assert needs["graph"].need > needs["array"].need
    assert "database" not in needs


def test_strong_but_rusty_topic_is_flagged_for_revision() -> None:
    v = view(mastery=mastery(array=90), last_practised={"array": date(2026, 9, 1)})
    array = next(t for t in topic_needs(v, tag_importance(CATALOG), TAG_NAMES, TODAY)
                 if t.slug == "array")
    assert array.why == "rusty" and array.days_since == 89


def test_topic_without_prerequisites_is_held_back() -> None:
    imp = tag_importance(CATALOG)
    ready = view(mastery=mastery(**{"breadth-first-search": 40, "depth-first-search": 40}))
    not_ready = view()
    graph_ready = next(t for t in topic_needs(ready, imp, TAG_NAMES, TODAY) if t.slug == "graph")
    graph_not = next(t for t in topic_needs(not_ready, imp, TAG_NAMES, TODAY) if t.slug == "graph")
    assert graph_not.need < graph_ready.need


def test_plan_never_repeats_solved_or_sql_and_mixes_topics() -> None:
    v = view(mastery=mastery(array=60), solved={1, 2, 3}, solved_ac_rates=[60, 62, 58])

    plan = todays_plan(CATALOG, v, TODAY, n=5)

    ids = [p.problem.id for p in plan]
    assert len(plan) == 5 and len(set(ids)) == 5
    assert not {1, 2, 3} & set(ids)
    assert all(not 400 <= i < 430 for i in ids)  # no SQL problems
    focus_counts: dict[str, int] = {}
    for p in plan:
        if p.kind not in ("challenge", "unfinished"):
            focus_counts[p.focus_tag] = focus_counts.get(p.focus_tag, 0) + 1
    assert max(focus_counts.values()) <= 2
    assert all(p.reason for p in plan)


def test_plan_includes_one_challenge_and_unfinished_business() -> None:
    v = view(attempted_unsolved={300})  # tried a trie problem, never solved it

    kinds = [p.kind for p in todays_plan(CATALOG, v, TODAY, n=5)]

    assert kinds[0] == "unfinished"
    assert kinds.count("challenge") == 1


def test_beginner_gets_no_hard_problems_at_the_top() -> None:
    catalog = [entry(1, ("array",), ac=50, diff="Hard"), entry(2, ("array",), ac=58, diff="Easy")]
    picks = topic_picks(catalog, view(medium_solved=0), "array", TODAY, n=2)
    assert picks[0].problem.difficulty == "Easy"


def test_topic_mode_targets_slightly_harder_than_comfort() -> None:
    v = view(solved_ac_rates=[70] * 10)  # comfortable at 70% -> target 63%

    best = topic_picks(CATALOG, v, "array", TODAY, n=1)[0]

    assert abs(best.problem.ac_rate - 63) <= 2
    assert best.kind == "topic"
