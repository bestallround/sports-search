from __future__ import annotations

import os
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

os.environ["BEDROCK_ENABLED"] = "false"
os.environ["AI_SUMMARY_ENABLED"] = "false"
os.environ["SEARCH_LOGGING_ENABLED"] = "false"

test_database_url = os.getenv("TEST_DATABASE_URL")
if test_database_url:
    os.environ["DATABASE_URL"] = test_database_url


@pytest_asyncio.fixture
async def db_session() -> AsyncIterator[AsyncSession]:
    if not test_database_url:
        pytest.skip("TEST_DATABASE_URL is required for PostgreSQL integration tests")

    from sports_search.db.session import async_session, engine, init_db

    await init_db()
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE search_logs, matches, entity_aliases, entities, "
                "documents RESTART IDENTITY CASCADE"
            )
        )

    async with async_session() as session:
        yield session
        await session.rollback()

    async with engine.begin() as connection:
        await connection.execute(
            text(
                "TRUNCATE search_logs, matches, entity_aliases, entities, "
                "documents RESTART IDENTITY CASCADE"
            )
        )
