"""Discord commands, daily scheduling, and message delivery."""

import asyncio
import logging
import os
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import tasks
from dotenv import load_dotenv

from alloy.calendar import (
    KRILLION_LAUNCH,
    cutoff,
    eastern_date,
    latest_due_date,
    publish_at,
    puzzle_number,
    window_start,
)
from alloy.daily import Entry, aggregate, marker, render_pages
from alloy.parsers import parse_share
from alloy.storage import GuildConfig, Store

LOG = logging.getLogger(__name__)
CATCHUP_DAYS = 7
_PART = re.compile(r"\((\d+)/(\d+)\)")
_MENTION = re.compile(r"<@(\d+)>")


def parse_date(value: str | None, default: date) -> date:
    if value is None:
        return default
    return date.fromisoformat(value)


class AlloyTree(app_commands.CommandTree):
    async def on_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        LOG.error("Command failed: %s", error, exc_info=(type(error), error, error.__traceback__))
        message = "Alloy could not complete that command. Check the bot logs."
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)


class AlloyBot(discord.Client):
    def __init__(self, store: Store, dev_guild_id: int | None = None) -> None:
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents)
        self.tree = AlloyTree(self)
        self.store = store
        self.dev_guild_id = dev_guild_id
        self._locks: dict[int, asyncio.Lock] = {}

    async def setup_hook(self) -> None:
        self.tree.add_command(AlloyCommands(self))
        if self.dev_guild_id is None:
            await self.tree.sync()
        else:
            guild = discord.Object(id=self.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        self.daily_loop.start()

    async def on_ready(self) -> None:
        LOG.info("Alloy connected as %s", self.user)

    async def source_channel(self, config: GuildConfig) -> discord.TextChannel:
        channel = self.get_channel(config.channel_id)
        if channel is None:
            channel = await self.fetch_channel(config.channel_id)
        if not isinstance(channel, discord.TextChannel):
            raise ValueError(f"Configured channel {config.channel_id} is not a text channel")
        return channel

    async def collect(self, channel: discord.TextChannel, puzzle_date: date) -> list[Entry]:
        start, end = window_start(puzzle_date), cutoff(puzzle_date)
        entries = []
        # Discord history boundaries are exclusive, so request a small margin and
        # enforce the precise inclusive/exclusive interval in aggregate().
        async for message in channel.history(
            limit=None, after=start - timedelta(seconds=1), before=end + timedelta(seconds=1)
        ):
            if message.author.bot or not (start <= message.created_at < end):
                continue
            result = parse_share(message.content)
            if result is not None:
                entries.append(Entry(message.author.id, message.id, message.created_at, result))
        return entries

    async def pages_for(self, channel: discord.TextChannel, puzzle_date: date) -> list[str]:
        entries = await self.collect(channel, puzzle_date)
        return render_pages(puzzle_date, aggregate(entries, puzzle_date))

    async def _existing_messages(
        self, channel: discord.TextChannel, puzzle_date: date, wanted: int
    ) -> dict[int, discord.Message]:
        found = {}
        for part, message_id in self.store.part_ids(channel.guild.id, puzzle_date).items():
            try:
                found[part] = await channel.fetch_message(message_id)
            except discord.NotFound:
                self.store.remove_part(channel.guild.id, puzzle_date, part)

        if all(part in found for part in range(1, wanted + 1)):
            return found

        prefix = f"**{marker(puzzle_date)}**"
        async for message in channel.history(
            limit=None, after=cutoff(puzzle_date) - timedelta(seconds=1)
        ):
            if self.user is None or message.author.id != self.user.id:
                continue
            first_line = message.content.split("\n", 1)[0]
            if not first_line.startswith(prefix):
                continue
            match = _PART.search(first_line)
            part = int(match[1]) if match else 1
            if part not in found:
                found[part] = message
                self.store.set_part(channel.guild.id, puzzle_date, part, message.id)
        return found

    async def publish(self, config: GuildConfig, puzzle_date: date) -> int:
        async with self._locks.setdefault(config.guild_id, asyncio.Lock()):
            channel = await self.source_channel(config)
            pages = await self.pages_for(channel, puzzle_date)
            existing = await self._existing_messages(channel, puzzle_date, len(pages))
            for part, page in enumerate(pages, start=1):
                users = [discord.Object(id=int(user_id)) for user_id in _MENTION.findall(page)]
                mentions = discord.AllowedMentions(users=users, everyone=False, roles=False)
                current = existing.get(part)
                if current is None:
                    current = await channel.send(page, allowed_mentions=mentions)
                elif current.content != page:
                    await current.edit(content=page, allowed_mentions=mentions)
                self.store.set_part(config.guild_id, puzzle_date, part, current.id)
            for part, extra in existing.items():
                if part > len(pages):
                    await extra.delete()
                    self.store.remove_part(config.guild_id, puzzle_date, part)
            LOG.info("Published %s for guild %s", puzzle_date, config.guild_id)
            return len(pages)

    @tasks.loop(minutes=1)
    async def daily_loop(self) -> None:
        now = datetime.now(UTC)
        latest = latest_due_date(now)
        for config in self.store.configs():
            first = max(config.first_date, latest - timedelta(days=CATCHUP_DAYS - 1))
            day = first
            while day <= latest:
                if day >= config.first_date and not self.store.part_ids(config.guild_id, day):
                    try:
                        await self.publish(config, day)
                    except Exception:
                        LOG.exception("Could not publish %s for guild %s", day, config.guild_id)
                day += timedelta(days=1)

    @daily_loop.before_loop
    async def before_daily_loop(self) -> None:
        await self.wait_until_ready()


class AlloyCommands(app_commands.Group):
    def __init__(self, bot: AlloyBot) -> None:
        super().__init__(name="alloy", description="Daily game score summaries")
        self.bot = bot

    async def _admin(self, interaction: discord.Interaction) -> bool:
        member = interaction.user
        if interaction.guild is not None and isinstance(member, discord.Member):
            if member.guild_permissions.manage_guild:
                return True
        await interaction.response.send_message(
            "Manage Server permission is required.", ephemeral=True
        )
        return False

    async def _configured(
        self, interaction: discord.Interaction
    ) -> tuple[GuildConfig, discord.TextChannel] | None:
        if interaction.guild_id is None:
            await interaction.response.send_message("Use this in a server.", ephemeral=True)
            return None
        config = self.bot.store.get_config(interaction.guild_id)
        if config is None:
            await interaction.response.send_message("Run /alloy setup first.", ephemeral=True)
            return None
        try:
            return config, await self.bot.source_channel(config)
        except (discord.DiscordException, ValueError):
            await interaction.response.send_message(
                "The configured channel is unavailable. Run /alloy setup again.", ephemeral=True
            )
            return None

    @app_commands.command(name="setup", description="Set the results channel")
    @app_commands.guild_only()
    async def setup(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        if not await self._admin(interaction):
            return
        me = interaction.guild.me if interaction.guild else None
        if me is None:
            await interaction.response.send_message(
                "Could not check bot permissions.", ephemeral=True
            )
            return
        permissions = channel.permissions_for(me)
        if not (
            permissions.view_channel
            and permissions.read_message_history
            and permissions.send_messages
        ):
            await interaction.response.send_message(
                "Give Alloy View Channel, Read Message History, and Send Messages here.",
                ephemeral=True,
            )
            return
        today = eastern_date(datetime.now(UTC))
        self.bot.store.set_config(GuildConfig(interaction.guild_id, channel.id, today))
        await interaction.response.send_message(
            f"Results channel: {channel.mention}. First puzzle date: {today}.", ephemeral=True
        )

    @app_commands.command(name="status", description="Show the configured channel and puzzle IDs")
    @app_commands.guild_only()
    async def status(self, interaction: discord.Interaction) -> None:
        configured = await self._configured(interaction)
        if configured is None:
            return
        _, channel = configured
        today = eastern_date(datetime.now(UTC))
        await interaction.response.send_message(
            f"Channel: {channel.mention}\n"
            f"Eastern puzzle date: {today}\n"
            f"Krillion #{puzzle_number('krillion', today)} · "
            f"Chainle #{puzzle_number('chainle', today)}\n"
            f"Summary due: {discord.utils.format_dt(publish_at(today), 'F')}",
            ephemeral=True,
        )

    @app_commands.command(name="preview", description="Preview a date's ranking privately")
    @app_commands.guild_only()
    async def preview(
        self, interaction: discord.Interaction, puzzle_date: str | None = None
    ) -> None:
        if not await self._admin(interaction):
            return
        configured = await self._configured(interaction)
        if configured is None:
            return
        _, channel = configured
        try:
            day = parse_date(puzzle_date, eastern_date(datetime.now(UTC)))
        except ValueError:
            await interaction.response.send_message("Use a date like 2026-12-25.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            pages = await self.bot.pages_for(channel, day)
        except discord.DiscordException:
            LOG.exception("Preview failed")
            await interaction.followup.send("Could not read the results channel.", ephemeral=True)
            return
        for page in pages:
            await interaction.followup.send(
                page, ephemeral=True, allowed_mentions=discord.AllowedMentions.none()
            )

    @app_commands.command(name="refresh", description="Publish or update a finished date")
    @app_commands.guild_only()
    async def refresh(
        self, interaction: discord.Interaction, puzzle_date: str | None = None
    ) -> None:
        if not await self._admin(interaction):
            return
        configured = await self._configured(interaction)
        if configured is None:
            return
        config, _ = configured
        latest = latest_due_date(datetime.now(UTC))
        try:
            day = parse_date(puzzle_date, latest)
        except ValueError:
            await interaction.response.send_message("Use a date like 2026-12-25.", ephemeral=True)
            return
        if day > latest or day < KRILLION_LAUNCH:
            await interaction.response.send_message(
                f"Choose a finished date from {KRILLION_LAUNCH} through {latest}.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            count = await self.bot.publish(config, day)
        except (discord.DiscordException, OSError, ValueError):
            LOG.exception("Refresh failed")
            await interaction.followup.send("Could not publish the summary.", ephemeral=True)
            return
        await interaction.followup.send(f"Published {day} ({count} message(s)).", ephemeral=True)


def main() -> None:
    load_dotenv(override=False)
    token = os.getenv("DISCORD_BOT_TOKEN", "").strip()
    if not token or token == "replace-with-your-bot-token":
        raise SystemExit("Set DISCORD_BOT_TOKEN in the environment or a local .env file.")
    db_path = Path(os.getenv("ALLOY_DATABASE_PATH", "data/alloy.sqlite3"))
    dev_guild = os.getenv("ALLOY_DEV_GUILD_ID")
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    bot = AlloyBot(Store(db_path), int(dev_guild) if dev_guild else None)
    bot.run(token, log_handler=None)
