from __future__ import annotations

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from sports_search.config import settings

ROOT = Path(__file__).resolve().parents[3]


def _alembic_config() -> Config:
    config = Config(ROOT / "alembic.ini")
    config.set_main_option("script_location", str(ROOT / "alembic"))
    config.set_main_option(
        "sqlalchemy.url",
        settings.database_url.replace("%", "%%"),
    )
    return config


async def _schema_state() -> tuple[bool, bool]:
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.connect() as connection:
            return await connection.run_sync(
                lambda sync_connection: (
                    inspect(sync_connection).has_table("documents"),
                    inspect(sync_connection).has_table("alembic_version"),
                )
            )
    finally:
        await engine.dispose()


async def migrate_schema(*, adopt_existing: bool = True) -> None:
    """Upgrade to head, optionally stamping the pre-Alembic prototype schema."""
    has_documents, has_alembic_version = await _schema_state()
    config = _alembic_config()

    def run() -> None:
        if adopt_existing and has_documents and not has_alembic_version:
            command.stamp(config, "head")
        command.upgrade(config, "head")

    await asyncio.to_thread(run)
