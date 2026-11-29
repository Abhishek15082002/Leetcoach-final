"""How a recommendation is made (pure functions, no database):

1. TOPIC NEED   — which topics should this user work on?
                  need = importance x readiness x max(weakness, rustiness)
2. COMFORT      — how hard are the problems they usually solve? (acceptance rate)
                  target = a bit harder than that ("stretch zone")
3. SCORE        — each unsolved problem in a needed topic:
                  0.45 difficulty fit + 0.40 topic need + 0.15 bridge
4. MIX          — round-robin over topics (max 2 each), + 1 challenge,
                  + 1 unfinished problem, each with a human-readable reason
"""

import math
from dataclasses import dataclass, field
from datetime import date
from statistics import median

from app.analytics.mastery import TopicMastery

# Not algorithm practice -> never recommended.
EXCLUDED_TAGS = {"database", "shell", "concurrency", "pandas"}

# Topics that come up most in coding interviews get a boost on top of their frequency.
CORE_TAGS = {
    "array", "string", "hash-table", "two-pointers", "sliding-window", "binary-search",
    "stack", "monotonic-stack", "linked-list", "tree", "binary-tree", "binary-search-tree",
    "depth-first-search", "breadth-first-search", "graph", "topological-sort", "union-find",
    "heap-priority-queue", "dynamic-programming", "greedy", "backtracking", "trie",
    "sorting", "prefix-sum", "matrix", "bit-manipulation", "shortest-path", "recursion",
}  # fmt: skip

# Learn these first: if a prerequisite is barely started, the topic is "not ready yet".
PREREQUISITES = {
    "dynamic-programming": ["recursion", "array"],
    "graph": ["breadth-first-search", "depth-first-search"],
    "topological-sort": ["graph"],
    "shortest-path": ["graph", "heap-priority-queue"],
    "union-find": ["graph"],
    "trie": ["tree", "string"],
    "segment-tree": ["binary-search", "tree"],
    "binary-indexed-tree": ["prefix-sum"],
    "backtracking": ["recursion"],
    "binary-search-tree": ["binary-tree"],
    "monotonic-stack": ["stack"],
}
PREREQ_MIN_MASTERY = 10
NOT_READY_FACTOR = 0.4

DEFAULT_COMFORT_AC = 60.0  # new user: assume comfortable around typical Easy/Medium
STRETCH = 7.0  # target this many acceptance-% points harder than comfort
CHALLENGE_STRETCH = 18.0
FIT_WIDTH = 12.0
RUST_DAYS = 30  # fully "rusty" after a month without solving in a topic

W_FIT, W_NEED, W_BRIDGE, W_CLASSIC = 0.40, 0.35, 0.10, 0.15
MAX_PER_TOPIC = 2
FOCUS_TOPICS = 6


@dataclass(frozen=True)
class CatalogEntry:
    id: int
    slug: str
    title: str
    difficulty: str
    ac_rate: float
    tags: tuple[tuple[str, str], ...]  # (slug, name)
    classic: bool = False  # on a famous sheet (Blind 75, Grind 75, NeetCode 150)


@dataclass
class UserView:
    """Everything the recommender needs to know about one user."""

    mastery: dict[str, TopicMastery]  # by tag slug
    solved: set[int]  # problem ids accepted
    attempted_unsolved: set[int]  # tried, never accepted
    solved_ac_rates: list[float]  # acceptance rates of recently solved problems
    last_practised: dict[str, date]  # tag slug -> last accepted day
    medium_solved: int = 0


@dataclass
class TopicNeed:
    slug: str
    name: str
    need: float
    why: str  # "weak" | "rusty" | "new"
    mastery: int
    days_since: int | None = None


@dataclass
class Pick:
    problem: CatalogEntry
    score: float
    kind: str  # weak-topic | rusty-topic | new-topic | challenge | unfinished | topic
    reason: str
    focus_tag: str = ""
    parts: dict[str, float] = field(default_factory=dict)


# ---------- 1. Topic need ----------

def tag_importance(catalog: list[CatalogEntry]) -> dict[str, float]:
    """0..1 — how common the topic is (log scale), boosted for core interview topics."""
    counts: dict[str, int] = {}
    for p in catalog:
        for slug, _ in p.tags:
            counts[slug] = counts.get(slug, 0) + 1
    top = max(counts.values(), default=1)
    return {
        slug: min(1.0, math.log1p(n) / math.log1p(top) * (1.3 if slug in CORE_TAGS else 0.8))
        for slug, n in counts.items()
    }


def topic_needs(
    view: UserView, importance: dict[str, float], names: dict[str, str], today: date
) -> list[TopicNeed]:
    needs = []
    for slug, imp in importance.items():
        if slug in EXCLUDED_TAGS:
            continue
        m = view.mastery.get(slug)
        mastery = m.true_mastery if m else 0
        weakness = 1 - mastery / 100

        last = view.last_practised.get(slug)
        days_since = (today - last).days if last else None
        rust = min(1.0, days_since / RUST_DAYS) if days_since is not None else 0.0

        prereqs = PREREQUISITES.get(slug, [])
        ready = all(
            (view.mastery[p].true_mastery if p in view.mastery else 0) >= PREREQ_MIN_MASTERY
            for p in prereqs
        )

        # A strong-but-rusty topic still needs revision; 0.6 keeps weakness the main driver.
        drive = max(weakness, 0.6 * rust)
        if mastery == 0:
            why = "new"
        elif weakness >= 0.6 * rust:
            why = "weak"
        else:
            why = "rusty"
        need = imp * drive * (1.0 if ready else NOT_READY_FACTOR)
        name = names.get(slug, slug)
        needs.append(TopicNeed(slug, name, round(need, 4), why, mastery, days_since))
    return sorted(needs, key=lambda n: -n.need)


# ---------- 2. Comfort level ----------

def comfort_ac_rate(view: UserView) -> float:
    """Median acceptance rate of what they solve: 70% = easy-ish, 40% = hard-ish."""
    return median(view.solved_ac_rates) if view.solved_ac_rates else DEFAULT_COMFORT_AC


def difficulty_fit(ac_rate: float, target: float) -> float:
    """1.0 at the target, falling off smoothly (bell curve) on both sides."""
    return math.exp(-(((ac_rate - target) / FIT_WIDTH) ** 2))


# ---------- 3. Scoring ----------

def score_problem(
    p: CatalogEntry, focus: TopicNeed, view: UserView, target: float
) -> tuple[float, dict[str, float]]:
    fit = difficulty_fit(p.ac_rate, target)
    if p.difficulty == "Hard" and view.medium_solved < 10:
        fit *= 0.3  # not ready for Hards yet

    others = [s for s, _ in p.tags if s != focus.slug]
    strong = [s for s in others if s in view.mastery and view.mastery[s].true_mastery >= 50]
    bridge = len(strong) / len(others) if others else 0.5

    classic = 1.0 if p.classic else 0.0
    parts = {
        "fit": round(fit, 3), "need": round(focus.need, 3), "bridge": round(bridge, 3),
        "classic": classic,
    }
    score = W_FIT * fit + W_NEED * focus.need + W_BRIDGE * bridge + W_CLASSIC * classic
    return score, parts


def eligible(p: CatalogEntry, view: UserView) -> bool:
    return p.id not in view.solved and not any(s in EXCLUDED_TAGS for s, _ in p.tags)


def _reason(kind: str, focus: TopicNeed, p: CatalogEntry, target: float) -> str:
    text = _base_reason(kind, focus, p, target)
    if p.classic and kind != "unfinished":
        text += " A classic from the famous interview sheets."
    return text


def _base_reason(kind: str, focus: TopicNeed, p: CatalogEntry, target: float) -> str:
    level = f"{p.ac_rate:.0f}% acceptance, close to your stretch level ({target:.0f}%)"
    if kind == "new-topic":
        return f"Start {focus.name}: an important topic you haven't solved yet. {level}."
    if kind == "rusty-topic":
        return f"Revise {focus.name}: you haven't solved one in {focus.days_since} days."
    if kind == "challenge":
        return f"Challenge in {focus.name}: harder than usual ({p.ac_rate:.0f}% acceptance)."
    if kind == "unfinished":
        return "You tried this before but never got it accepted - finish it."
    if kind == "topic":
        return f"Matched to your level in {focus.name}: {level}."
    return f"{focus.name} is one of your weakest important topics (mastery {focus.mastery}/100)."


# ---------- 4. The two modes ----------

def todays_plan(
    catalog: list[CatalogEntry], view: UserView, today: date, n: int = 5
) -> list[Pick]:
    names = {s: name for p in catalog for s, name in p.tags}
    needs = [t for t in topic_needs(view, tag_importance(catalog), names, today) if t.need > 0]
    focus = needs[:FOCUS_TOPICS]
    if not focus:
        return []
    comfort = comfort_ac_rate(view)
    target = comfort - STRETCH

    # Best-scoring candidates per focus topic.
    per_topic: dict[str, list[Pick]] = {}
    for t in focus:
        kind = {"new": "new-topic", "rusty": "rusty-topic"}.get(t.why, "weak-topic")
        picks = []
        for p in catalog:
            if eligible(p, view) and any(s == t.slug for s, _ in p.tags):
                score, parts = score_problem(p, t, view, target)
                picks.append(Pick(p, score, kind, _reason(kind, t, p, target), t.slug, parts))
        per_topic[t.slug] = sorted(picks, key=lambda x: -x.score)

    plan: list[Pick] = []
    used: set[int] = set()

    def take(pick: Pick) -> None:
        plan.append(pick)
        used.add(pick.problem.id)

    # Unfinished business first: a problem they tried and never solved, in a focus topic.
    for t in focus:
        unfinished = [
            p for p in catalog
            if p.id in view.attempted_unsolved and any(s == t.slug for s, _ in p.tags)
        ]
        if unfinished and len(plan) < n:
            p = unfinished[0]
            take(Pick(p, 1.0, "unfinished", _reason("unfinished", t, p, target), t.slug))
            break

    # One challenge from the neediest topic (if the plan is big enough for variety).
    challenge_slots = 1 if n >= 5 else 0

    # Round-robin: best of topic 1, best of topic 2, ... then second-best of each.
    # One pick per topic per round, MAX_PER_TOPIC rounds -> at most 2 from any topic.
    regular_slots = n - challenge_slots
    for _ in range(MAX_PER_TOPIC):
        for t in focus:
            if len(plan) >= regular_slots:
                break
            fresh = [x for x in per_topic[t.slug] if x.problem.id not in used]
            if fresh:
                take(fresh[0])

    if challenge_slots and len(plan) < n:
        hard_target = comfort - CHALLENGE_STRETCH
        t = focus[0]
        options = [
            p for p in catalog
            if eligible(p, view) and p.id not in used and any(s == t.slug for s, _ in p.tags)
        ]
        if options:
            p = max(options, key=lambda p: difficulty_fit(p.ac_rate, hard_target))
            take(Pick(p, 0.5, "challenge", _reason("challenge", t, p, target), t.slug))

    return plan[:n]


def topic_picks(
    catalog: list[CatalogEntry], view: UserView, tag_slug: str, today: date, n: int = 5
) -> list[Pick]:
    """'Pick a topic' mode: best problems in ONE topic for this user's level."""
    names = {s: name for p in catalog for s, name in p.tags}
    needs = {t.slug: t for t in topic_needs(view, tag_importance(catalog), names, today)}
    name = names.get(tag_slug, tag_slug)
    focus = needs.get(tag_slug) or TopicNeed(tag_slug, name, 0.5, "weak", 0)
    target = comfort_ac_rate(view) - STRETCH

    picks = []
    for p in catalog:
        if eligible(p, view) and any(s == tag_slug for s, _ in p.tags):
            score, parts = score_problem(p, focus, view, target)
            reason = _reason("topic", focus, p, target)
            picks.append(Pick(p, score, "topic", reason, tag_slug, parts))
    return sorted(picks, key=lambda x: -x.score)[:n]
