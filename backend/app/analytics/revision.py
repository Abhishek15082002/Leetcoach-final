"""Spaced repetition: re-solve problems just before you'd forget them.

Memory fades fast at first, then slower. So the gaps grow: after you first solve a problem,
revise it 3 days later, then 7, then 21, then 60. Each time you re-solve it (on a later day)
it moves to the next, longer gap. After the last gap it counts as "locked in".

Problems you struggled with (low score) come first: those are the ones you'd forget.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from zoneinfo import ZoneInfo

from app.analytics.activity import local_date
from app.analytics.mastery import ACCEPTED, Attempt, ProblemStats

INTERVALS_DAYS = [3, 7, 21, 60]


@dataclass
class RevisionItem:
    problem_id: int
    stage: int  # how many times re-solved on a later day (0 = only the first solve)
    last_solved: date
    due: date
    overdue_days: int
    priority: float
    reason: str


@dataclass
class RevisionQueue:
    due: list[RevisionItem]
    due_total: int
    upcoming_7_days: int
    locked_in: int


def revision_queue(
    attempts: list[Attempt],
    stats: dict[int, ProblemStats],
    tz: ZoneInfo,
    today: date,
    classics: set[int] = frozenset(),
    n: int = 5,
) -> RevisionQueue:
    ac_days: dict[int, set[date]] = {}
    for a in attempts:
        if a.status == ACCEPTED:
            ac_days.setdefault(a.problem_id, set()).add(local_date(a.submitted_at, tz))

    due, upcoming, locked = [], 0, 0
    for pid, days in ac_days.items():
        stage = len(days) - 1
        if stage >= len(INTERVALS_DAYS):
            locked += 1
            continue
        last = max(days)
        due_on = last + timedelta(days=INTERVALS_DAYS[stage])
        if due_on > today:
            if due_on <= today + timedelta(days=7):
                upcoming += 1
            continue

        st = stats.get(pid)
        struggle = 1 - st.score if st else 0.0
        overdue = (today - due_on).days
        priority = (
            2.0 * struggle
            + min(overdue, 30) / 30
            + (0.5 if pid in classics else 0.0)
            + 0.3 * (len(INTERVALS_DAYS) - stage) / len(INTERVALS_DAYS)  # early stages fade faster
        )
        due.append(RevisionItem(pid, stage, last, due_on, overdue, round(priority, 3),
                                _reason(st, stage, last, today, pid in classics)))

    due.sort(key=lambda r: -r.priority)
    return RevisionQueue(due=due[:n], due_total=len(due), upcoming_7_days=upcoming,
                         locked_in=locked)


def _reason(st: ProblemStats | None, stage: int, last: date, today: date, classic: bool) -> str:
    ago = (today - last).days
    if st and st.wrong_before_ac >= 2:
        n = st.wrong_before_ac
        text = f"You needed {n} wrong attempts on this - re-solve it to lock it in."
    elif st and st.minutes_to_ac and st.minutes_to_ac > 60 and not st.first_try:
        text = "This one took you a long time - a re-solve makes it stick."
    elif stage == 0:
        text = f"Solved {ago} days ago - a quick first revision stops you forgetting it."
    else:
        text = f"Revision {stage + 1} of {len(INTERVALS_DAYS)}: last solved {ago} days ago."
    if classic:
        text += " A classic interview problem."
    return text
