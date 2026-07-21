from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from sports_search.config import settings
from sports_search.db.migrations import migrate_schema

engine = create_async_engine(settings.database_url, echo=settings.app_env == "development")
async_session = async_sessionmaker(engine, expire_on_commit=False)


async def init_db() -> None:
    """Compatibility helper for scripts: migrate the database to Alembic head."""
    await migrate_schema()


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session
