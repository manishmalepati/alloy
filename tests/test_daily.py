from datetime import UTC, date, datetime, timedelta

import pytest

from alloy.calendar import cutoff, window_start
from alloy.daily import Entry, aggregate, marker, render_pages
from alloy.parsers import Result

DAY = date(2026, 12, 25)
START = window_start(DAY)


def entry(user, game, puzzle, score, *, when=None, message_id=None):
    return Entry(
        user,
        message_id if message_id is not None else user,
        when if when is not None else START + timedelta(hours=1),
        Result(game, puzzle, score),
    )


def test_filters_wrong_puzzles_even_during_next_day_overlap():
    entries = [
        entry(1, "krillion", 163, 545),
        entry(2, "krillion", 162, 700),
        entry(3, "chainle", 128, 3200),
        entry(4, "chainle", 129, 5000, when=cutoff(DAY) - timedelta(hours=1)),
    ]
    result = aggregate(entries, DAY)
    assert [(x.author_id, x.score) for x in result["krillion"]] == [(1, 545)]
    assert [(x.author_id, x.score) for x in result["chainle"]] == [(3, 3200)]


def test_time_window_is_inclusive_at_start_exclusive_at_cutoff():
    result = aggregate(
        [
            entry(1, "krillion", 163, 100, when=START - timedelta(microseconds=1)),
            entry(2, "krillion", 163, 200, when=START),
            entry(3, "krillion", 163, 300, when=cutoff(DAY) - timedelta(microseconds=1)),
            entry(4, "krillion", 163, 400, when=cutoff(DAY)),
        ],
        DAY,
    )
    assert [x.author_id for x in result["krillion"]] == [3, 2]


def test_latest_share_wins_even_if_score_is_lower():
    result = aggregate(
        [
            entry(1, "krillion", 163, 600, when=START, message_id=10),
            entry(1, "krillion", 163, 500, when=START + timedelta(minutes=1), message_id=11),
        ],
        DAY,
    )
    assert result["krillion"][0].score == 500


def test_equal_timestamp_uses_message_id_to_choose_latest():
    result = aggregate(
        [
            entry(1, "krillion", 163, 600, message_id=20),
            entry(1, "krillion", 163, 500, message_id=21),
        ],
        DAY,
    )
    assert result["krillion"][0].score == 500


def test_ties_share_competition_rank_and_sort_stably():
    result = aggregate(
        [
            entry(3, "chainle", 128, 3200),
            entry(2, "chainle", 128, 3200),
            entry(4, "chainle", 128, 3000),
        ],
        DAY,
    )
    assert [(x.rank, x.author_id) for x in result["chainle"]] == [(1, 2), (1, 3), (3, 4)]


def test_same_person_can_rank_in_both_games():
    result = aggregate([entry(1, "krillion", 163, 500), entry(1, "chainle", 128, 3000)], DAY)
    assert result["krillion"][0].author_id == 1
    assert result["chainle"][0].author_id == 1


def test_naive_entry_timestamp_is_rejected():
    with pytest.raises(ValueError, match="timezone"):
        aggregate([entry(1, "krillion", 163, 500, when=datetime(2026, 12, 25))], DAY)


def test_render_empty_and_nonempty_sections():
    result = aggregate([entry(1, "krillion", 163, 545)], DAY)
    pages = render_pages(DAY, result)
    assert len(pages) == 1
    assert pages[0].startswith(f"**{marker(DAY)}**")
    assert "**Krillion #163**" in pages[0]
    assert "1. <@1> — 545" in pages[0]
    assert "**Chainle #128**\nNo entries." in pages[0]


def test_large_summary_preserves_every_player_on_multiple_pages():
    result = aggregate([entry(user, "chainle", 128, user) for user in range(1, 150)], DAY)
    pages = render_pages(DAY, result)
    assert len(pages) > 1
    assert all(len(page) <= 1900 for page in pages)
    assert all(f"<@{user}>" in "\n".join(pages) for user in range(1, 150))


def test_utc_timestamp_other_timezone_can_be_used():
    timestamp = datetime.fromisoformat("2026-12-25T00:01:00-05:00")
    result = aggregate([entry(1, "krillion", 163, 1, when=timestamp)], DAY)
    assert result["krillion"][0].score == 1
    assert timestamp.astimezone(UTC) >= START
