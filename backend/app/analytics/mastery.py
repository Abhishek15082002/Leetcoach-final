"""Topic mastery — measured by HOW you solve, not just how many.

Per problem we look at the user's attempts in time order:
    first try accepted          -> strong signal of mastery
    wrong attempts before AC    -> struggled (each one lowers the score)
    > 1 hour from first try     -> long struggle (maybe needed the editorial)
    accepted again a day+ later -> retained it (bonus)

Per topic we combine QUALITY (average problem score) with VOLUME (how much you've
done — 3 lucky first-try solves shouldn't count as "Strong").
"""

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

ACCEPTED = "Accepted"

# Harder problems say more about mastery.
DIFFICULTY_WEIGHT = {"Easy": 1.0, "Medium": 1.5, "Hard": 2.0}

# Weighted solves at which the volume factor reaches ~63% (1 - e^-1); ~95% at 3x this.
VOLUME_TARGET = 12.0

WRONG_ATTEMPT_PENALTY = 0.15
MIN_SOLVED_SCORE = 0.4
LONG_STRUGGLE = timedelta(hours=1)
LONG_STRUGGLE_FACTOR = 0.85
RETENTION_BONUS = 0.1
RETENTION_GAP = timedelta(days=1)

LEVELS = [(75, "Strong"), (50, "Proficient"), (25, "Developing"), (1, "Beginner")]


@dataclass(frozen=True)
class Attempt:
    problem_id: int
    status: str
    submitted_at: datetime


@dataclass(frozen=True)
class ProblemInfo:
    difficulty: str | None
    tags: tuple[tuple[str, str], ...]  # (slug, name)


@dataclass
class ProblemStats:
    problem_id: int
    solved: bool
    wrong_before_ac: int
    first_try: bool
    minutes_to_ac: float | None
    retained: bool
    score: float  # 0.0 (not solved) .. 1.0 (clean first-try solve)


@dataclass
class TopicMastery:
    slug: str
    name: str
    solved: int = 0
    attempted: int = 0
    first_try_rate: float | None = None  # share of solved problems accepted on 1st try
    avg_wrong_before_ac: float | None = None
    true_mastery: int = 0  # 0..100
    level: str = "Not Started"
    _weighted_scores: list[tuple[float, float]] = field(default_factory=list, repr=False)


def problem_stats(problem_id: int, attempts: list[Attempt]) -> ProblemStats:
    """`attempts` = this user's attempts on ONE problem, in time order."""
    first_ac_index = next((i for i, a in enumerate(attempts) if a.status == ACCEPTED), None)
    if first_ac_index is None:
        return ProblemStats(problem_id, False, len(attempts), False, None, False, 0.0)

    first_ac = attempts[first_ac_index].submitted_at
    wrong = first_ac_index  # every attempt before the first AC was not accepted
    struggle = first_ac - attempts[0].submitted_at
    retained = any(
        a.status == ACCEPTED and a.submitted_at - first_ac >= RETENTION_GAP
        for a in attempts[first_ac_index + 1 :]
    )

    score = max(MIN_SOLVED_SCORE, 1.0 - WRONG_ATTEMPT_PENALTY * wrong)
    if wrong and struggle > LONG_STRUGGLE:
        score *= LONG_STRUGGLE_FACTOR
    if retained:
        score = min(1.0, score + RETENTION_BONUS)

    return ProblemStats(
        problem_id=problem_id,
        solved=True,
        wrong_before_ac=wrong,
        first_try=wrong == 0,
        minutes_to_ac=struggle.total_seconds() / 60,
        retained=retained,
        score=round(score, 3),
    )


def all_problem_stats(attempts: list[Attempt]) -> dict[int, ProblemStats]:
    by_problem: dict[int, list[Attempt]] = {}
    for a in sorted(attempts, key=lambda a: a.submitted_at):
        by_problem.setdefault(a.problem_id, []).append(a)
    return {pid: problem_stats(pid, atts) for pid, atts in by_problem.items()}


def level_for(true_mastery: int) -> str:
    return next((name for threshold, name in LEVELS if true_mastery >= threshold), "Not Started")


def topic_mastery(
    stats: dict[int, ProblemStats],
    problems: dict[int, ProblemInfo],
    all_tags: list[tuple[str, str]] = (),
) -> list[TopicMastery]:
    """Mastery per topic, best first. Pass `all_tags` to also list topics never touched."""
    topics: dict[str, TopicMastery] = {slug: TopicMastery(slug, name) for slug, name in all_tags}
    wrong_counts: dict[str, list[int]] = {}

    for pid, st in stats.items():
        info = problems.get(pid)
        if info is None:
            continue
        weight = DIFFICULTY_WEIGHT.get(info.difficulty or "", 1.0)
        for slug, name in info.tags:
            t = topics.setdefault(slug, TopicMastery(slug, name))
            t.attempted += 1
            t._weighted_scores.append((weight, st.score if st.solved else 0.0))
            if st.solved:
                t.solved += 1
                wrong_counts.setdefault(slug, []).append(st.wrong_before_ac)

    for slug, t in topics.items():
        if not t.attempted:
            continue
        total_weight = sum(w for w, _ in t._weighted_scores)
        quality = sum(w * s for w, s in t._weighted_scores) / total_weight
        effective_solved = sum(w for w, s in t._weighted_scores if s > 0)
        volume = 1 - math.exp(-effective_solved / VOLUME_TARGET)
        t.true_mastery = round(100 * quality * volume)
        t.level = level_for(t.true_mastery)
        wrongs = wrong_counts.get(slug, [])
        if wrongs:
            t.first_try_rate = round(sum(1 for w in wrongs if w == 0) / len(wrongs), 3)
            t.avg_wrong_before_ac = round(sum(wrongs) / len(wrongs), 2)

    return sorted(topics.values(), key=lambda t: (-t.true_mastery, -t.solved, t.name))
