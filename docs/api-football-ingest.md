# API-Football ingest (football)

Uses [API-Football v3](https://www.api-football.com/documentation-v3) via
`https://v3.football.api-sports.io`. Adapter maps fixtures → `matches` (+ team
entities). `/search` still reads PostgreSQL only.

## Setup

```bash
# .env (gitignored) — never commit the key
API_FOOTBALL_KEY=your_key_here
API_FOOTBALL_BASE_URL=https://v3.football.api-sports.io
```

Free plans are usually **~100 requests/day**. Every CLI mode below is **1 HTTP call**
(`--max-calls 1`).

### Free-plan limits (important)

- `last` / `next` query params are **not** available
- Season access is capped (observed: **2022–2024**). Prefer `--season 2024`.
- For “recent”, we fetch one season in **1 call**, then keep `--limit` newest rows locally

## Commands

```bash
# 1 call — quota / account check
PYTHONPATH=src python scripts/ingest_api_football.py --mode status

# 1 call — currently live fixtures (often empty off-peak)
PYTHONPATH=src python scripts/ingest_api_football.py --mode live

# 1 call — newest 2 fixtures for Tottenham in season 2024
PYTHONPATH=src python scripts/ingest_api_football.py \
  --mode recent --team-id 47 --season 2024 --limit 2

# 1 call — single fixture
PYTHONPATH=src python scripts/ingest_api_football.py --mode fixture --fixture-id 1208401
```

`--dry-run` still **consumes quota**; it only skips DB writes.

## Mapping

| API-Football | Our DB |
|--------------|--------|
| `fixture.id` | `matches.external_id` = `api-football:{id}` |
| status short (`1H`/`FT`/…) | `matches.status` (`live`/`finished`/…) |
| goals / elapsed | `home_score`, `away_score`, `minute` |
| team names (+ KR hints) | `entities` / aliases (auto-create if missing) |
| league, venue, ids | `matches.fields` JSONB |

## Quota tips

- Prefer `--mode recent --limit 2` for demos
- Avoid looping `--mode live`
- Watch `quota[…] remaining=` after each call
