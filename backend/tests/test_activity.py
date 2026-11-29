from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from app.analytics.activity import heatmap, streaks
from app.analytics.mastery import Attempt

UTC_ZONE = ZoneInfo("UTC")
INDIA = ZoneInfo("Asia/Kolkata")
TODAY = date(2026, 11, 29)


def solved_on(*days: int, status: str = "Accepted", hour: int = 12) -> list[Attempt]:
    return [Attempt(d, status, datetime(2026, 11, d, hour, tzinfo=UTC)) for d in days]


def test_current_streak_counts_back_from_today() -> None:
    s = streaks(solved_on(26, 27, 28, 29), UTC_ZONE, TODAY)
    assert (s.current, s.longest) == (4, 4)


def test_streak_still_alive_if_last_solve_was_yesterday() -> None:
    assert streaks(solved_on(27, 28), UTC_ZONE, TODAY).current == 2


def test_streak_broken_by_a_missed_day() -> None:
    s = streaks(solved_on(10, 11, 12, 13, 14, 27), UTC_ZONE, TODAY)
    assert (s.current, s.longest) == (0, 5)


def test_wrong_attempts_do_not_count_for_streaks() -> None:
    assert streaks(solved_on(28, 29, status="Wrong Answer"), UTC_ZONE, TODAY).current == 0


def test_time_zone_moves_late_night_solve_to_the_next_day() -> None:
    late = [Attempt(1, "Accepted", datetime(2026, 11, 28, 19, 0, tzinfo=UTC))]  # 00:30 IST on 29th
    assert streaks(late, UTC_ZONE, TODAY).last_active == date(2026, 11, 28)
    assert streaks(late, INDIA, TODAY).last_active == date(2026, 11, 29)


def test_heatmap_has_every_day_and_counts_distinct_solves() -> None:
    attempts = [
        Attempt(1, "Wrong Answer", datetime(2026, 11, 29, 9, tzinfo=UTC)),
        Attempt(1, "Accepted", datetime(2026, 11, 29, 10, tzinfo=UTC)),
        Attempt(1, "Accepted", datetime(2026, 11, 29, 11, tzinfo=UTC)),  # same problem again
        Attempt(2, "Accepted", datetime(2026, 11, 27, 11, tzinfo=UTC)),
    ]
    days = heatmap(attempts, UTC_ZONE, days=7, today=TODAY)

    assert len(days) == 7 and days[0].date == date(2026, 11, 23) and days[-1].date == TODAY
    assert (days[-1].solved, days[-1].submissions) == (1, 3)
    assert days[-3].solved == 1 and days[-2].solved == 0
