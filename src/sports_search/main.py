from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sports_search.api.routes import health, search

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="Sports Search",
    description="Autonomous sports search API prototype",
    version="0.1.0",
)

app.include_router(health.router)
app.include_router(search.router)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def search_ui() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
