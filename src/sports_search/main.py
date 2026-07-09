from contextlib import asynccontextmanager

from fastapi import FastAPI

from sports_search.api.routes import health, search
from sports_search.db.session import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="Sports Search",
    description="Autonomous sports search API prototype",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(search.router)
