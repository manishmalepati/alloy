"""Game dates and the worldwide end-of-day cutoff."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
KRILLION_LAUNCH = date(2026, 7, 16)
CHAINLE_LAUNCH = date(2026, 8, 20)
POST_DELAY = timedelta(minutes=5)


def puzzle_number(game: str, puzzle_date: date) -> int | None:
    launch = {"krillion": KRILLION_LAUNCH, "chainle": CHAINLE_LAUNCH}.get(game)
    if launch is None or puzzle_date < launch:
        return None
    return (puzzle_date - launch).days + 1


def eastern_date(now: datetime) -> date:
    return _aware(now).astimezone(EASTERN).date()


def window_start(puzzle_date: date) -> datetime:
    """Both games release their date's puzzle at midnight Eastern."""
    return datetime.combine(puzzle_date, time.min, EASTERN).astimezone(UTC)


def cutoff(puzzle_date: date) -> datetime:
    """Midnight UTC-12 at the end of the puzzle date."""
    return datetime.combine(puzzle_date + timedelta(days=1), time(12), UTC)


def publish_at(puzzle_date: date) -> datetime:
    return cutoff(puzzle_date) + POST_DELAY


def latest_due_date(now: datetime) -> date:
    """Most recent date whose delayed cutoff has passed."""
    current = _aware(now).astimezone(UTC)
    candidate = current.date() - timedelta(days=1)
    if current >= publish_at(candidate):
        return candidate
    return candidate - timedelta(days=1)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("datetime must have a timezone")
    return value
