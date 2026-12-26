from datetime import date

from alloy.storage import GuildConfig, Store


def test_config_and_message_parts_persist_across_reopen(tmp_path):
    path = tmp_path / "subdir" / "alloy.sqlite3"
    store = Store(path)
    first = GuildConfig(1, 10, date(2026, 12, 25))
    store.set_config(first)
    store.set_config(GuildConfig(2, 20, date(2026, 12, 26)))
    day = date(2026, 12, 25)
    store.set_part(1, day, 1, 100)
    store.set_part(1, day, 2, 200)

    reopened = Store(path)
    assert reopened.get_config(1) == first
    assert reopened.get_config(3) is None
    assert len(reopened.configs()) == 2
    assert reopened.part_ids(1, day) == {1: 100, 2: 200}
    assert reopened.part_ids(2, day) == {}

    reopened.set_part(1, day, 1, 101)
    reopened.remove_part(1, day, 2)
    assert store.part_ids(1, day) == {1: 101}


def test_reconfiguration_changes_channel_and_first_date(tmp_path):
    store = Store(tmp_path / "db.sqlite3")
    store.set_config(GuildConfig(1, 10, date(2026, 12, 25)))
    store.set_config(GuildConfig(1, 11, date(2026, 12, 26)))
    assert store.get_config(1) == GuildConfig(1, 11, date(2026, 12, 26))
