# Alloy

A Discord bot that ranks daily **Krillion** and **Chainle** shares in one channel. Higher scores win. It reads the channel at the end of each worldwide calendar day and mentions players beside their scores.

## How the daily summary works

The puzzle date follows **America/New_York**, where both games reset at midnight. Puzzle numbers are calculated from their launch dates:

| Game | Puzzle #1 | Example on 2026-12-25 |
| --- | --- | --- |
| Krillion | 2026-07-16 | #163 |
| Chainle | 2026-08-20 | #128 |

For a date, Alloy accepts shares posted from that date's midnight Eastern reset until **12:00 UTC the next day**, when UTC−12 finishes the date. It posts at 12:05 UTC. Shares for the next puzzle during that overlap are excluded. Each player gets one entry per game; their latest valid share counts. Equal scores share a rank. If a date is missed while the bot is offline, it catches up on the most recent seven dates after reconnecting. Older dates can be published with `/alloy refresh`.

## Set up the bot

1. Install Python 3.11 or newer. Create a Discord application and bot in the [Discord Developer Portal](https://discord.com/developers/applications). Enable the **Message Content** privileged intent for the bot. [Discord's intent guide](https://support-dev.discord.com/hc/en-us/articles/6207308062871-What-are-Privileged-Intents) explains this requirement.
2. Install the bot in your server with the `bot` and `applications.commands` scopes. Give it **View Channel**, **Read Message History**, and **Send Messages** in the results channel.
3. Create a virtual environment and install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e '.[dev]'
   ```

   On Linux or macOS, use `.venv/bin/python` instead of `.venv\Scripts\python.exe`.

4. Copy `.env.example` to `.env` and set `DISCORD_BOT_TOKEN` to the token from the Developer Portal. `.env` and the database are ignored by Git. In production, supply the token through your host's secret environment variables and put `ALLOY_DATABASE_PATH` on a persistent disk. Run one Alloy process per database. The included Dockerfile uses `/app/data` as its persistent volume; mount a volume there and inject the token as an environment variable.
5. Start the bot with `.\.venv\Scripts\python.exe -m alloy` (or `.venv/bin/python -m alloy`). In Discord, run `/alloy setup channel:#your-results-channel` as a member with **Manage Server** permission.

Global slash commands can take time to appear. For development, set `ALLOY_DEV_GUILD_ID` to a test server ID; this registers commands directly in that server.

## Commands

| Command | Purpose |
| --- | --- |
| `/alloy setup channel:#results` | Set the channel; requires Manage Server |
| `/alloy status` | Show channel, puzzle numbers, and next summary time |
| `/alloy preview puzzle_date:2026-12-25` | Privately preview a date; requires Manage Server |
| `/alloy refresh puzzle_date:2026-12-25` | Publish or update a finished date; requires Manage Server |

The date parameter is optional for preview and refresh. Preview defaults to today's Eastern puzzle date; refresh defaults to the latest finished date. Refresh can also publish historical dates from Krillion's launch onward. A summary is edited on refresh, and large summaries are split across numbered messages so every participant appears.

## Development

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

The test suite covers share parsing, puzzle numbers, Eastern daylight saving transitions, UTC−12 cutoffs, duplicates, ties, pagination, SQLite persistence, and retry behavior. CI runs the suite on Python 3.11 and 3.12.
