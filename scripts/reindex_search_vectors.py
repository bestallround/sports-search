"""Rebuild document search_vector with title=A / body=B weights."""

import asyncio

from sqlalchemy import text

from sports_search.db.session import engine, init_db


async def main() -> None:
    await init_db()
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                """
                UPDATE documents
                SET search_vector =
                    setweight(to_tsvector('simple', coalesce(title, '')), 'A') ||
                    setweight(to_tsvector('simple', coalesce(body, '')), 'B')
                """
            )
        )
        print(f"reindexed_rows={result.rowcount}")


if __name__ == "__main__":
    asyncio.run(main())
