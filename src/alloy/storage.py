"""Persistent configuration and sent-message identifiers."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True, slots=True)
class GuildConfig:
    guild_id: int
    channel_id: int
    first_date: date


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS guild_config (
                    guild_id INTEGER PRIMARY KEY,
                    channel_id INTEGER NOT NULL,
                    first_date TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS summary_message (
                    guild_id INTEGER NOT NULL,
                    puzzle_date TEXT NOT NULL,
                    part INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    PRIMARY KEY (guild_id, puzzle_date, part)
                );
                """
            )

    def _connection(self):
        return closing(sqlite3.connect(self.path, timeout=30))

    def set_config(self, config: GuildConfig) -> None:
        with self._connection() as connection, connection:
            connection.execute(
                """INSERT INTO guild_config (guild_id, channel_id, first_date)
                   VALUES (?, ?, ?)
                   ON CONFLICT(guild_id) DO UPDATE SET
                       channel_id=excluded.channel_id,
                       first_date=excluded.first_date""",
                (config.guild_id, config.channel_id, config.first_date.isoformat()),
            )

    def get_config(self, guild_id: int) -> GuildConfig | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT guild_id, channel_id, first_date FROM guild_config WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()
        return self._config_from_row(row) if row else None

    def configs(self) -> list[GuildConfig]:
        with self._connection() as connection:
            rows = connection.execute(
                "SELECT guild_id, channel_id, first_date FROM guild_config"
            ).fetchall()
        return [self._config_from_row(row) for row in rows]

    @staticmethod
    def _config_from_row(row: tuple[int, int, str]) -> GuildConfig:
        return GuildConfig(row[0], row[1], date.fromisoformat(row[2]))

    def part_ids(self, guild_id: int, puzzle_date: date) -> dict[int, int]:
        with self._connection() as connection:
            rows = connection.execute(
                """SELECT part, message_id FROM summary_message
                   WHERE guild_id = ? AND puzzle_date = ?""",
                (guild_id, puzzle_date.isoformat()),
            ).fetchall()
        return dict(rows)

    def set_part(self, guild_id: int, puzzle_date: date, part: int, message_id: int) -> None:
        with self._connection() as connection, connection:
            connection.execute(
                """INSERT INTO summary_message (guild_id, puzzle_date, part, message_id)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(guild_id, puzzle_date, part) DO UPDATE SET
                       message_id=excluded.message_id""",
                (guild_id, puzzle_date.isoformat(), part, message_id),
            )

    def remove_part(self, guild_id: int, puzzle_date: date, part: int) -> None:
        with self._connection() as connection, connection:
            connection.execute(
                """DELETE FROM summary_message
                   WHERE guild_id = ? AND puzzle_date = ? AND part = ?""",
                (guild_id, puzzle_date.isoformat(), part),
            )
