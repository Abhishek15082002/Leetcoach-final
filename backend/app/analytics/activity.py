"""Daily activity: heatmap (GitHub-style squares) and solving streaks.

Days are counted in the USER's time zone: a solve at 11:30 pm in India is 6 pm UTC,
and must count for the Indian date, or streaks would break for no reason.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from app.analytics.mastery import ACCEPTED, Attempt


@dataclass
class DayActivity:
    date: date
    solved: int  # distinct problems accepted that day
    submissions: int  # all attempts that day


@dataclass
class Streaks:
    current: int
    longest: int
    last_active: date | None


def local_date(moment: datetime, tz: ZoneInfo) -> date:
    if moment.tzinfo is None:  # SQLite hands back naive datetimes; we always store UTC
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(tz).date()


def heatmap(attempts: list[Attempt], tz: ZoneInfo, days: int, today: date) -> list[DayActivity]:
    """One entry per day for the last `days` days (oldest first), zeros included."""
    start = today - timedelta(days=days - 1)
    submissions: dict[date, int] = {}
    solved: dict[date, set[int]] = {}
    for a in attempts:
        d = local_date(a.submitted_at, tz)
        if not start <= d <= today:
            continue
        submissions[d] = submissions.get(d, 0) + 1
        if a.status == ACCEPTED:
            solved.setdefault(d, set()).add(a.problem_id)

    return [
        DayActivity(d, len(solved.get(d, ())), submissions.get(d, 0))
        for d in (start + timedelta(days=i) for i in range(days))
    ]


def streaks(attempts: list[Attempt], tz: ZoneInfo, today: date) -> Streaks:
    """A streak day = at least one accepted submission. The current streak is still alive
    if the last active day is today OR yesterday (you haven't missed today yet)."""
    active = sorted({local_date(a.submitted_at, tz) for a in attempts if a.status == ACCEPTED})
    if not active:
        return Streaks(0, 0, None)

    longest = run = 1
    for prev, cur in zip(active, active[1:], strict=False):
        run = run + 1 if cur - prev == timedelta(days=1) else 1
        longest = max(longest, run)

    current = 0
    active_set = set(active)
    day = today if today in active_set else today - timedelta(days=1)
    while day in active_set:
        current += 1
        day -= timedelta(days=1)

    return Streaks(current=current, longest=longest, last_active=active[-1])
