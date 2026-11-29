"""Interview readiness for one company: "Am I ready for Amazon?"

    readiness = 50% COVERAGE  - of the company's most-asked problems, how much (weighted by
                                how often each is asked) have you solved?
              + 50% TOPICS    - your true mastery in the topics this company asks most,
                                weighted by how much they ask each one.

Plus: per-topic verdicts, how many more problems to reach 70% coverage, and a
"ready by" date at your recent solving pace.
"""

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

from app.analytics.mastery import TopicMastery
from app.recommender.engine import EXCLUDED_TAGS

TOP_N = 50  # the company's most-asked problems are what matter
TARGET_COVERAGE = 0.7
TOPICS_SHOWN = 8
READY, NEEDS_WORK = 60, 30


@dataclass(frozen=True)
class CompanyProblem:
    problem_id: int
    frequency: int
    premium: bool
    tags: tuple[tuple[str, str], ...]


@dataclass
class TopicVerdict:
    slug: str
    name: str
    share: float  # share of this company's questions in the topic (0..1)
    mastery: int
    verdict: str  # "ready" | "needs work" | "weak"


@dataclass
class Readiness:
    score: int  # 0..100
    coverage: float
    topic_score: float
    solved_top: int
    top_count: int
    remaining_for_target: int
    pace_per_day: float
    ready_by: date | None
    topics: list[TopicVerdict] = field(default_factory=list)
    next_problem_ids: list[int] = field(default_factory=list)


def readiness(
    problems: list[CompanyProblem],
    solved: set[int],
    mastery: dict[str, TopicMastery],
    recent_solves_30d: int,
    today: date,
) -> Readiness:
    top = sorted(problems, key=lambda p: -p.frequency)[:TOP_N]
    weight = {p.problem_id: max(p.frequency, 1) for p in top}
    total = sum(weight.values()) or 1
    covered = sum(w for pid, w in weight.items() if pid in solved)
    coverage = covered / total

    # Topic mix of this company's questions, weighted by frequency.
    topic_w: dict[str, float] = {}
    names: dict[str, str] = {}
    for p in top:
        for slug, name in p.tags:
            if slug in EXCLUDED_TAGS:
                continue
            topic_w[slug] = topic_w.get(slug, 0) + weight[p.problem_id]
            names[slug] = name
    main = sorted(topic_w, key=lambda s: -topic_w[s])[:TOPICS_SHOWN]
    main_total = sum(topic_w[s] for s in main) or 1
    verdicts, topic_score = [], 0.0
    for slug in main:
        share = topic_w[slug] / main_total
        m = mastery[slug].true_mastery if slug in mastery else 0
        topic_score += share * m / 100
        verdict = "ready" if m >= READY else "needs work" if m >= NEEDS_WORK else "weak"
        verdicts.append(TopicVerdict(slug, names[slug], round(share, 3), m, verdict))

    # How many more (most-asked first) to reach the coverage target?
    unsolved = [p for p in top if p.problem_id not in solved]
    remaining, running = 0, covered
    for p in unsolved:
        if running / total >= TARGET_COVERAGE:
            break
        running += weight[p.problem_id]
        remaining += 1

    pace = recent_solves_30d / 30
    ready_by = None
    if remaining == 0:
        ready_by = today
    elif pace > 0:
        ready_by = today + timedelta(days=math.ceil(remaining / pace))

    return Readiness(
        score=round(100 * (0.5 * coverage + 0.5 * topic_score)),
        coverage=round(coverage, 3),
        topic_score=round(topic_score, 3),
        solved_top=sum(1 for p in top if p.problem_id in solved),
        top_count=len(top),
        remaining_for_target=remaining,
        pace_per_day=round(pace, 2),
        ready_by=ready_by,
        topics=verdicts,
        next_problem_ids=[p.problem_id for p in unsolved if not p.premium][:5],
    )
