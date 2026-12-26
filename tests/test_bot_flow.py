import asyncio
from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from alloy.bot import AlloyBot, AlloyCommands, parse_date
from alloy.calendar import cutoff, window_start
from alloy.storage import GuildConfig, Store

DAY = date(2026, 12, 25)


class FakeMessage:
    def __init__(self, channel, ident, author_id, content, created_at, *, bot=False):
        self.channel = channel
        self.id = ident
        self.author = SimpleNamespace(id=author_id, bot=bot)
        self.content = content
        self.created_at = created_at
        self.edits = 0

    async def edit(self, *, content, allowed_mentions):
        self.content = content
        self.edits += 1

    async def delete(self):
        self.channel.messages.remove(self)


class FakeChannel:
    def __init__(self):
        self.guild = SimpleNamespace(id=1)
        self.messages = []
        self.next_id = 1000

    def add(self, author_id, content, created_at, *, bot=False):
        self.next_id += 1
        message = FakeMessage(self, self.next_id, author_id, content, created_at, bot=bot)
        self.messages.append(message)
        return message

    async def history(self, *, limit, after=None, before=None):
        for message in sorted(self.messages, key=lambda item: item.id, reverse=True):
            if after is not None and message.created_at <= after:
                continue
            if before is not None and message.created_at >= before:
                continue
            yield message

    async def fetch_message(self, ident):
        return next(message for message in self.messages if message.id == ident)

    async def send(self, content, *, allowed_mentions):
        return self.add(999, content, cutoff(DAY) + timedelta(minutes=5), bot=True)


def make_bot(tmp_path, channel):
    store = Store(tmp_path / "alloy.sqlite3")
    config = GuildConfig(1, 55, DAY)
    store.set_config(config)
    bot = AlloyBot(store)
    bot._connection.user = SimpleNamespace(id=999)
    bot.source_channel = AsyncMock(return_value=channel)
    return bot, config


def test_commands_register_without_connecting(tmp_path):
    bot = AlloyBot(Store(tmp_path / "db.sqlite3"))
    bot.tree.add_command(AlloyCommands(bot))
    assert [command.name for command in bot.tree.get_commands()[0].commands] == [
        "setup",
        "status",
        "preview",
        "refresh",
    ]


def test_date_input_defaults_and_validates():
    assert parse_date(None, DAY) == DAY
    assert parse_date("2026-12-24", DAY) == date(2026, 12, 24)


def test_collect_and_publish_are_idempotent(tmp_path):
    channel = FakeChannel()
    first = channel.add(1, "Krillion #163 🦐\n545\n🦑", window_start(DAY))
    channel.add(2, "Chainle #128 · 3,200 🔗", cutoff(DAY) - timedelta(minutes=1))
    channel.add(3, "Chainle #129 · 5,000 🔗", cutoff(DAY) - timedelta(minutes=1))
    channel.add(4, "Krillion #163\n700", cutoff(DAY))
    channel.add(5, "Krillion #163\n700", window_start(DAY), bot=True)
    bot, config = make_bot(tmp_path, channel)

    async def scenario():
        assert await bot.publish(config, DAY) == 1
        summary_id = bot.store.part_ids(1, DAY)[1]
        summary = await channel.fetch_message(summary_id)
        assert "<@1> — 545" in summary.content
        assert "<@2> — 3,200" in summary.content
        assert "<@3>" not in summary.content
        assert "<@4>" not in summary.content
        assert "<@5>" not in summary.content

        await bot.publish(config, DAY)
        assert bot.store.part_ids(1, DAY)[1] == summary_id
        assert summary.edits == 0

        first.content = "Krillion #163 🦐\n600\n🦑"
        await bot.publish(config, DAY)
        assert bot.store.part_ids(1, DAY)[1] == summary_id
        assert summary.edits == 1
        assert "<@1> — 600" in summary.content

    asyncio.run(scenario())


def test_recovers_summary_if_send_succeeded_before_db_write(tmp_path):
    channel = FakeChannel()
    channel.add(1, "Krillion #163\n545", window_start(DAY))
    bot, config = make_bot(tmp_path, channel)

    async def scenario():
        await bot.publish(config, DAY)
        original_id = bot.store.part_ids(1, DAY)[1]
        bot.store.remove_part(1, DAY, 1)
        await bot.publish(config, DAY)
        assert bot.store.part_ids(1, DAY)[1] == original_id
        assert len([message for message in channel.messages if message.author.bot]) == 1

    asyncio.run(scenario())


def test_refresh_removes_extra_parts_when_entries_shrink(tmp_path):
    channel = FakeChannel()
    for user in range(1, 150):
        channel.add(user, f"Chainle #128 · {user}", window_start(DAY))
    bot, config = make_bot(tmp_path, channel)

    async def scenario():
        assert await bot.publish(config, DAY) > 1
        assert len(bot.store.part_ids(1, DAY)) > 1
        channel.messages[:] = [
            message for message in channel.messages if message.author.bot or message.author.id == 1
        ]
        assert await bot.publish(config, DAY) == 1
        assert len(bot.store.part_ids(1, DAY)) == 1
        assert len([message for message in channel.messages if message.author.bot]) == 1

    asyncio.run(scenario())
