import pytest

from alloy.parsers import Result, parse_share


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Krillion #163 🦐\n545\n🏮🏮🏮🦑", Result("krillion", 163, 545)),
        ("Krillion #162 🦐\r\n330\r\n⬛🦑🐟", Result("krillion", 162, 330)),
        ("  krillion #161 🦐\n 385 \n", Result("krillion", 161, 385)),
        ("Krillion #2\n0", Result("krillion", 2, 0)),
        (
            "Chainle #125 · 3,200 🔗\nBeat 75% of players\n🟧🟨🟩\nhttps://chainle.io/",
            Result("chainle", 125, 3200),
        ),
        ("Chainle #124 · 2,745 🔗", Result("chainle", 124, 2745)),
        ("chainle #123 · 2932", Result("chainle", 123, 2932)),
        ("Chainle #1 · 0", Result("chainle", 1, 0)),
    ],
)
def test_valid_shares(text, expected):
    assert parse_share(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "I got Krillion #163\n545",
        "> Krillion #163\n545",
        "Krillion #163",
        "Krillion #163\nnot a score",
        "Krillion #163\n1,23",
        "Krillion #163\n-1",
        "Krillion #163\n545 points",
        "Krillion #163\n\n545",
        "Krillion #1630x\n545",
        "Krillion #0\n545",
        "Krillion #9999999999\n545",
        "Krillion #163\n9999999999",
        "Chainle #125 - 3,200",
        "Chainle #125 · 3,20 🔗",
        "Chainle #125 · -1 🔗",
        "Chainle #125 · no score",
        "Chainle #125 · 3,2000 🔗",
        "Chainle #0 · 3,200 🔗",
        "Chainle #9999999999 · 3,200 🔗",
        "Chainle #125 · 9999999999 🔗",
    ],
)
def test_invalid_or_unrelated_shares(text):
    assert parse_share(text) is None
