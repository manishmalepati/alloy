"""Parse copied game shares from Discord's raw message content."""

import re
from dataclasses import dataclass
from typing import Literal

Game = Literal["krillion", "chainle"]


@dataclass(frozen=True, slots=True)
class Result:
    game: Game
    puzzle_number: int
    score: int


_KRILLION = re.compile(r"^Krillion\s+#(?P<number>\d+)(?=\s|$)", re.IGNORECASE)
_CHAINLE = re.compile(
    r"^Chainle\s+#(?P<number>\d+)\s*·\s*(?P<score>\d[\d,]*)(?=\s|$)",
    re.IGNORECASE,
)
_SCORE = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+)")


def _integer(value: str) -> int | None:
    # A share has a short score. This bound also keeps malformed input out of
    # Discord's message formatter and avoids huge integer conversions.
    if len(value) > 9 or not _SCORE.fullmatch(value):
        return None
    return int(value.replace(",", ""))


def parse_share(content: str) -> Result | None:
    lines = content.replace("\r\n", "\n").replace("\r", "\n").strip().split("\n")
    if not lines:
        return None
    header = lines[0].strip()

    match = _CHAINLE.match(header)
    if match:
        score = _integer(match["score"])
        if score is not None and 0 < len(match["number"]) <= 9 and int(match["number"]) > 0:
            return Result("chainle", int(match["number"]), score)
        return None

    match = _KRILLION.match(header)
    if not match or len(match["number"]) > 9 or int(match["number"]) < 1 or len(lines) < 2:
        return None
    score = _integer(lines[1].strip())
    if score is None:
        return None
    return Result("krillion", int(match["number"]), score)
