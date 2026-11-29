"""Prep plan with a deadline: "Amazon interview in 30 days, 3 problems a day."

Each day mixes three sources, so you cover what the company asks AND fix weak spots:
    company  - that company's most-asked unsolved problems (or Grind 75 order if no company)
    weak     - today's-plan style picks for your weak / rusty topics
    revision - problems due for spaced-repetition review (every 3rd day)

Nothing is stored: the plan is rebuilt from your current progress every time you open it,
so if you skip a day or solve extra, it adapts automatically.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from app.recommender.engine import CatalogEntry


@dataclass
class PlanItem:
    problem: CatalogEntry
    kind: str  # "company" | "weak" | "revision"
    reason: str


@dataclass
class PlanDay:
    day: int
    date: date
    items: list[PlanItem]


def build_plan(
    days: int,
    per_day: int,
    today: date,
    company: list[PlanItem],
    weak: list[PlanItem],
    revision: list[PlanItem],
) -> list[PlanDay]:
    queues = {"company": list(company), "weak": list(weak), "revision": list(revision)}
    used: set[int] = set()

    def take(kind: str) -> PlanItem | None:
        q = queues[kind]
        while q:
            item = q.pop(0)
            if item.problem.id not in used:
                used.add(item.problem.id)
                return item
        return None

    plan = []
    for d in range(days):
        # Pattern per day: company, weak, company, weak... ; every 3rd day the last slot revises.
        order = ["company" if i % 2 == 0 else "weak" for i in range(per_day)]
        if d % 3 == 2 and per_day >= 2:
            order[-1] = "revision"
        items = []
        for kind in order:
            item = take(kind) or take("company") or take("weak")  # fall back if a pool runs dry
            if item:
                items.append(item)
        if not items:
            break  # nothing left to schedule
        plan.append(PlanDay(day=d + 1, date=today + timedelta(days=d), items=items))
    return plan
