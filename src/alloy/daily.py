"""Pure aggregation and rendering for a day's results."""

from dataclasses import dataclass
from datetime import UTC, date, datetime

from alloy.calendar import cutoff, puzzle_number, window_start
from alloy.parsers import Game, Result

MAX_PAGE_LENGTH = 1900


@dataclass(frozen=True, slots=True)
class Entry:
    author_id: int
    message_id: int
    created_at: datetime
    result: Result


@dataclass(frozen=True, slots=True)
class RankedEntry:
    rank: int
    author_id: int
    score: int


def aggregate(entries: list[Entry], puzzle_date: date) -> dict[Game, list[RankedEntry]]:
    chosen: dict[tuple[Game, int], Entry] = {}
    start = window_start(puzzle_date)
    end = cutoff(puzzle_date)
    expected = {
        "krillion": puzzle_number("krillion", puzzle_date),
        "chainle": puzzle_number("chainle", puzzle_date),
    }
    for entry in entries:
        if entry.created_at.tzinfo is None:
            raise ValueError("entry timestamp must have a timezone")
        result = entry.result
        if not (start <= entry.created_at.astimezone(UTC) < end):
            continue
        if result.puzzle_number != expected[result.game]:
            continue
        key = (result.game, entry.author_id)
        previous = chosen.get(key)
        if previous is None or (entry.created_at, entry.message_id) > (
            previous.created_at,
            previous.message_id,
        ):
            chosen[key] = entry

    ranked: dict[Game, list[RankedEntry]] = {"krillion": [], "chainle": []}
    for game in ranked:
        scores = sorted(
            (entry for entry in chosen.values() if entry.result.game == game),
            key=lambda entry: (-entry.result.score, entry.author_id),
        )
        previous_score: int | None = None
        rank = 0
        for position, entry in enumerate(scores, start=1):
            if entry.result.score != previous_score:
                rank = position
            ranked[game].append(RankedEntry(rank, entry.author_id, entry.result.score))
            previous_score = entry.result.score
    return ranked


def marker(puzzle_date: date) -> str:
    return f"Alloy results · {puzzle_date.isoformat()}"


def render_pages(puzzle_date: date, ranked: dict[Game, list[RankedEntry]]) -> list[str]:
    """Keep every entry visible, splitting unusually large summaries into messages."""
    lines = []
    for game, title in (("krillion", "Krillion"), ("chainle", "Chainle")):
        number = puzzle_number(game, puzzle_date)
        if number is None:
            continue
        lines.append(f"**{title} #{number}**")
        if not ranked[game]:
            lines.append("No entries.")
        for entry in ranked[game]:
            lines.append(f"{entry.rank}. <@{entry.author_id}> — {entry.score:,}")
        lines.append("")

    chunks: list[str] = []
    current = ""
    for line in lines:
        addition = line + "\n"
        if current and len(current) + len(addition) > MAX_PAGE_LENGTH - 100:
            chunks.append(current.rstrip())
            current = ""
        current += addition
    chunks.append(current.rstrip())
    total = len(chunks)
    return [
        f"**{marker(puzzle_date)}**" + (f" ({index}/{total})" if total > 1 else "") + "\n" + chunk
        for index, chunk in enumerate(chunks, start=1)
    ]
