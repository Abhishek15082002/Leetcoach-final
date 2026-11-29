from datetime import UTC, datetime, timedelta

from app.analytics.mastery import (
    Attempt,
    ProblemInfo,
    all_problem_stats,
    level_for,
    problem_stats,
    topic_mastery,
)

T0 = datetime(2026, 11, 1, 10, 0, tzinfo=UTC)


def at(minutes: float = 0, days: float = 0) -> datetime:
    return T0 + timedelta(minutes=minutes, days=days)


def att(pid: int, status: str, when: datetime) -> Attempt:
    return Attempt(pid, status, when)


def test_first_try_is_a_perfect_score() -> None:
    st = problem_stats(1, [att(1, "Accepted", at())])
    assert (st.solved, st.first_try, st.wrong_before_ac, st.score) == (True, True, 0, 1.0)


def test_each_wrong_attempt_lowers_the_score() -> None:
    st = problem_stats(1, [att(1, "Wrong Answer", at(0)), att(1, "Accepted", at(10))])
    assert (st.first_try, st.wrong_before_ac, st.score) == (False, 1, 0.85)


def test_long_struggle_lowers_it_more() -> None:
    quick = problem_stats(1, [att(1, "Wrong Answer", at(0)), att(1, "Accepted", at(10))])
    slow = problem_stats(1, [att(1, "Wrong Answer", at(0)), att(1, "Accepted", at(120))])
    assert slow.score < quick.score
    assert slow.minutes_to_ac == 120


def test_score_never_drops_below_floor_when_solved() -> None:
    attempts = [att(1, "Wrong Answer", at(i)) for i in range(10)] + [att(1, "Accepted", at(11))]
    assert problem_stats(1, attempts).score >= 0.4 * 0.85


def test_solving_again_later_gives_retention_bonus() -> None:
    once = problem_stats(1, [att(1, "Wrong Answer", at()), att(1, "Accepted", at(5))])
    again = problem_stats(
        1, [att(1, "Wrong Answer", at()), att(1, "Accepted", at(5)), att(1, "Accepted", at(days=7))]
    )
    assert again.retained and again.score > once.score


def test_never_accepted_means_unsolved() -> None:
    st = problem_stats(1, [att(1, "Time Limit Exceeded", at()), att(1, "Wrong Answer", at(3))])
    assert (st.solved, st.score, st.wrong_before_ac) == (False, 0.0, 2)


def test_volume_matters_three_easy_solves_are_not_strong() -> None:
    problems = {i: ProblemInfo("Easy", (("graph", "Graph"),)) for i in range(3)}
    stats = all_problem_stats([att(i, "Accepted", at(i)) for i in range(3)])

    graph = topic_mastery(stats, problems)[0]

    assert (graph.solved, graph.first_try_rate) == (3, 1.0)
    assert graph.level in ("Beginner", "Developing")  # perfect quality, but not enough volume


def test_struggling_lowers_topic_mastery_even_with_same_solve_count() -> None:
    tags = (("dp", "Dynamic Programming"),)
    problems = {i: ProblemInfo("Medium", tags) for i in range(20)}
    clean = all_problem_stats([att(i, "Accepted", at(i)) for i in range(20)])
    messy_attempts = []
    for i in range(20):
        start = i * 10
        messy_attempts += [att(i, "Wrong Answer", at(start)), att(i, "Wrong Answer", at(start + 1))]
        messy_attempts.append(att(i, "Accepted", at(i * 10 + 90)))
    messy = all_problem_stats(messy_attempts)

    clean_dp = topic_mastery(clean, problems)[0]
    messy_dp = topic_mastery(messy, problems)[0]

    assert clean_dp.solved == messy_dp.solved == 20
    assert clean_dp.true_mastery > messy_dp.true_mastery
    assert messy_dp.avg_wrong_before_ac == 2.0


def test_unstarted_topics_are_listed_when_asked() -> None:
    topics = topic_mastery({}, {}, all_tags=[("trie", "Trie")])
    assert [(t.slug, t.level, t.true_mastery) for t in topics] == [("trie", "Not Started", 0)]


def test_levels() -> None:
    assert [level_for(x) for x in (0, 1, 25, 50, 75, 100)] == [
        "Not Started", "Beginner", "Developing", "Proficient", "Strong", "Strong"
    ]
