from datetime import UTC, date, datetime

import pytest

from alloy.calendar import (
    cutoff,
    eastern_date,
    latest_due_date,
    publish_at,
    puzzle_number,
    window_start,
)


@pytest.mark.parametrize(
    ("game", "day", "expected"),
    [
        ("krillion", date(2026, 7, 15), None),
        ("krillion", date(2026, 7, 16), 1),
        ("krillion", date(2026, 12, 25), 163),
        ("chainle", date(2026, 8, 19), None),
        ("chainle", date(2026, 8, 20), 1),
        ("chainle", date(2026, 12, 25), 128),
        ("unknown", date(2026, 12, 25), None),
    ],
)
def test_puzzle_numbers(game, day, expected):
    assert puzzle_number(game, day) == expected


def test_winter_window_and_cutoff():
    day = date(2026, 12, 25)
    assert window_start(day) == datetime(2026, 12, 25, 5, tzinfo=UTC)
    assert cutoff(day) == datetime(2026, 12, 26, 12, tzinfo=UTC)
    assert publish_at(day) == datetime(2026, 12, 26, 12, 5, tzinfo=UTC)


def test_summer_reset_is_four_hours_behind_utc():
    assert window_start(date(2027, 7, 1)) == datetime(2027, 7, 1, 4, tzinfo=UTC)


def test_dst_transitions_use_local_midnight():
    assert window_start(date(2027, 3, 14)) == datetime(2027, 3, 14, 5, tzinfo=UTC)
    assert window_start(date(2027, 3, 15)) == datetime(2027, 3, 15, 4, tzinfo=UTC)
    assert window_start(date(2027, 11, 7)) == datetime(2027, 11, 7, 4, tzinfo=UTC)
    assert window_start(date(2027, 11, 8)) == datetime(2027, 11, 8, 5, tzinfo=UTC)


@pytest.mark.parametrize(
    ("now", "due"),
    [
        (datetime(2026, 12, 26, 12, 4, tzinfo=UTC), date(2026, 12, 24)),
        (datetime(2026, 12, 26, 12, 5, tzinfo=UTC), date(2026, 12, 25)),
        (datetime(2026, 12, 27, 0, tzinfo=UTC), date(2026, 12, 25)),
    ],
)
def test_latest_due_date(now, due):
    assert latest_due_date(now) == due


def test_eastern_date_can_differ_from_utc_date():
    assert eastern_date(datetime(2026, 12, 26, 3, tzinfo=UTC)) == date(2026, 12, 25)


def test_naive_times_rejected():
    with pytest.raises(ValueError, match="timezone"):
        latest_due_date(datetime(2026, 12, 26))
