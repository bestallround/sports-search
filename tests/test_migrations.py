from __future__ import annotations

from sports_search.db import migrations


async def test_migrate_schema_stamps_pre_alembic_database(
    monkeypatch,
) -> None:
    calls: list[tuple[str, str]] = []

    async def existing_schema() -> tuple[bool, bool]:
        return True, False

    monkeypatch.setattr(migrations, "_schema_state", existing_schema)
    monkeypatch.setattr(
        migrations.command,
        "stamp",
        lambda _config, revision: calls.append(("stamp", revision)),
    )
    monkeypatch.setattr(
        migrations.command,
        "upgrade",
        lambda _config, revision: calls.append(("upgrade", revision)),
    )

    await migrations.migrate_schema()

    assert calls == [("stamp", "head"), ("upgrade", "head")]


async def test_migrate_schema_does_not_stamp_fresh_database(
    monkeypatch,
) -> None:
    calls: list[tuple[str, str]] = []

    async def fresh_schema() -> tuple[bool, bool]:
        return False, False

    monkeypatch.setattr(migrations, "_schema_state", fresh_schema)
    monkeypatch.setattr(
        migrations.command,
        "stamp",
        lambda _config, revision: calls.append(("stamp", revision)),
    )
    monkeypatch.setattr(
        migrations.command,
        "upgrade",
        lambda _config, revision: calls.append(("upgrade", revision)),
    )

    await migrations.migrate_schema()

    assert calls == [("upgrade", "head")]
