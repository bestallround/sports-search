# Sports Search API

Autonomous sports search prototype — FastAPI + PostgreSQL.

## Prerequisites

- Python 3.12+
- Docker (for PostgreSQL)

## Quick start

```bash
# 1. Start PostgreSQL
docker compose up -d

# 2. Create virtualenv and install dependencies
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env

# 4. Seed sample data
PYTHONPATH=src python scripts/seed_sample_data.py

# 5. Run API server
PYTHONPATH=src uvicorn sports_search.main:app --reload
```

API docs: http://localhost:8000/docs

## Team workflow

- See `docs/git-workflow.md` for branch, commit, and PR conventions.
- Use `.github/pull_request_template.md` when opening PRs.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check + DB connectivity |
| POST | `/search` | Search static sports documents |

### Search example

```bash
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민 어느 팀"}' | python -m json.tool
```

## Architecture

```
POST /search
  → QueryUnderstandingService   (rule-based; optional OpenAI)
  → PostgresSearchService       (FTS + pg_trgm)
  → RerankerService             (pass-through)
  → ResultComposer              (flat JSON)
```

## Optional: LLM query understanding

Set `OPENAI_API_KEY` in `.env` to enable OpenAI-based query parsing instead of the rule-based fallback.

## Project layout

```
src/sports_search/
  api/routes/       # FastAPI routers
  db/               # SQLAlchemy models + session
  models/           # Pydantic schemas
  pipeline/         # Search pipeline stages
  config.py
  main.py
scripts/
  seed_sample_data.py
  init_db.sql
```
