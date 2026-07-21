# Sports Search API

Autonomous sports search prototype — FastAPI + PostgreSQL.

**Live demo:** http://sports-search-prod.eba-aidt36us.ap-northeast-2.elasticbeanstalk.com  
(`GET /health`, `POST /search` — see [AWS deployment](docs/deploy-aws.md))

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

# 4. Seed sample data (documents → entities → demo matches)
PYTHONPATH=src python scripts/seed_sample_data.py
PYTHONPATH=src python scripts/sync_entities_from_documents.py
PYTHONPATH=src python scripts/upsert_matches_jsonl.py --file data/matches_sample.jsonl

# 5. Run API server
PYTHONPATH=src uvicorn sports_search.main:app --reload
```

Search UI: http://localhost:8000

API docs: http://localhost:8000/docs

### Local smoke (same demo as deploy)

```bash
curl -s http://localhost:8000/health | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민"}' | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "토트넘 지금 스코어"}' | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "토트넘 최근 경기"}' | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "asdfqwerzxcv"}' | python -m json.tool
```

Expect: `player_card` / live `match_card` / finished `match_card` / empty `cards` (no-result).
Or one-liner: `./scripts/smoke_deploy.sh http://localhost:8000`

## Team workflow

- See `docs/git-workflow.md` for branch, commit, and PR conventions.
- Use `.github/pull_request_template.md` when opening PRs.

## Design docs (Phase B + C)

- `docs/search-response-schema.md` — intent taxonomy and card response schema
- `docs/entity-db.md` — Phase D entities / aliases + Phase E matches draft, ingest boundary
- `docs/golden-queries.md` — 10-query manual evaluation set
- `docs/ops-checklist.md` — Phase G deploy smoke + no-result analytics
- `docs/deploy-aws.md` — Elastic Beanstalk + RDS deployment guide
- `docs/api-football-ingest.md` — API-Football adapter (1-call modes, quota tips)

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Browser search demo UI |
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
  → QueryUnderstandingService   (rules first; Bedrock LLM if enabled)
  → SearchRouter                (static vs entity_live/entity_matches)
  → EntityProfileSearchService  (entity_info → entities/aliases)
     / PostgresSearchService    (documents FTS fallback)
     / EntityMatchSearchService   (matches table for live/recent)
  → RerankerService             (pass-through)
  → AiSummaryService            (optional Bedrock card summaries)
  → ResultComposer              (cards + legacy results)
```

## Golden query check

```bash
# Requires PostgreSQL running + sample/wiki data imported
PYTHONPATH=src python scripts/check_golden_queries.py
```

Checks the 10 queries in `docs/golden-queries.md` for intent and top card type.
Default pass thresholds: intent >= 8/10, top card >= 7/10.

## Search analytics (Phase G)

Every `/search` writes a `search_logs` row (best-effort; failures never break the API).

```bash
PYTHONPATH=src python scripts/report_search_stats.py --hours 24
```

Disable with `SEARCH_LOGGING_ENABLED=false`. See `docs/ops-checklist.md`.

## AWS deployment

Production target: **Elastic Beanstalk (Python 3.12) + RDS PostgreSQL**.

| Resource | Name |
|----------|------|
| EB app / env | `sports-search` / `sports-search-prod` |
| RDS | `sports-search-db` (Postgres 16, private) |
| Public base | http://sports-search-prod.eba-aidt36us.ap-northeast-2.elasticbeanstalk.com |

Verified on deploy (sample data):

| Query | Top card |
|-------|----------|
| 손흥민 | `player_card` |
| 토트넘 지금 스코어 | `match_card` (live demo) |
| 토트넘 최근 경기 | `match_card` (finished demo) |
| 프리미어리그 | `article_card` |
| `asdfqwerzxcv` (or unknown player) | empty `cards` → logged as no-result |

```bash
pip install awsebcli
./scripts/provision_aws.sh          # first-time RDS + EB
./scripts/smoke_deploy.sh http://sports-search-prod.eba-aidt36us.ap-northeast-2.elasticbeanstalk.com
```

Full runbook: `docs/deploy-aws.md`. Architecture sketch:

```
Client → FastAPI (EB) → PostgreSQL (RDS)
              ↘ optional Bedrock (query understanding / AI summary)
Offline: API-Football or JSONL → matches table (never called from /search)
```

**Constraints / honesty for demos**

- Deployed demo seed is **sample** docs + JSONL matches, not a full wiki corpus.
- API-Football free tier ≈ **100 req/day**; live/recent rows reflect **last ingest time**, not a live feed.
- Some entity/alias typing quality still has room to improve (rules + optional Bedrock).
- No request auth / rate limiting; tear down EB/RDS when not demoing.

## Optional: LLM query understanding (Bedrock)

Set in `.env` to enable hybrid query understanding via Amazon Bedrock Claude:

```bash
BEDROCK_ENABLED=true
BEDROCK_REGION=ap-northeast-2
BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0
```

Uses the default AWS credential chain (env vars, shared profile, or instance role).

- Rules always run first (fast intent + keywords).
- Clear `live_match` / `recent_matches` keep the rule intent; LLM only types/normalizes entities.
- Ambiguous intents (`entity_info`, `general_article`, …) may be refined by the LLM.
- On error, the rule baseline is kept.

## Optional: AI card summaries (Phase F)

Generate Korean card `summary` text from retrieved title/snippet/fields via Bedrock.
Disabled by default; when off, cards keep the existing snippet-based summary.

```bash
AI_SUMMARY_ENABLED=true
BEDROCK_REGION=ap-northeast-2
BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0
```

- Runs after rerank on the top N profile/article results (`player`/`team`/`article` cards).
- Skips `match_card` rows (deterministic match data only).
- On timeout, Bedrock error, or weak output, falls back to the search snippet.
- `meta.sources` includes `ai_summary` when at least one card used generated text.
- `BEDROCK_ENABLED` is not required; query understanding and summaries are independent.

## Search ranking (title boost)

Prototype ranking prefers title matches:

- FTS: `setweight(title=A, body=B)`
- Score: title similarity ×3 + body similarity ×0.5 + FTS rank + exact/contains bonuses

After changing FTS weights, rebuild existing rows once:

```bash
PYTHONPATH=src python scripts/reindex_search_vectors.py
```

## Import Wikipedia-like JSONL data

Use this importer to load larger datasets into the `documents` table.

Expected JSONL object shape (one JSON object per line):

```json
{"title":"...", "body":"...", "url":"...", "doc_type":"..."}
```

Commands:

```bash
# Dry run (validate + count only)
PYTHONPATH=src python scripts/import_documents_jsonl.py \
  --file data/wiki_sample.jsonl --dry-run

# Actual import
PYTHONPATH=src python scripts/import_documents_jsonl.py \
  --file data/wiki_sample.jsonl
```

Notes:
- `title` and `body` are required.
- `url` or `source_url` are accepted.
- Duplicate titles already in DB are skipped.

## Convert Wikipedia XML dump to JSONL

Use this converter before import when your source is a MediaWiki XML dump.

```bash
# 1) Convert wiki XML to JSONL
python scripts/convert_wiki_xml_to_jsonl.py \
  --input data/wiki_dump_sample.xml \
  --output data/wiki_converted.jsonl

# 2) Dry-run import check
PYTHONPATH=src python scripts/import_documents_jsonl.py \
  --file data/wiki_converted.jsonl --dry-run

# 3) Actual import
PYTHONPATH=src python scripts/import_documents_jsonl.py \
  --file data/wiki_converted.jsonl
```

Converter behavior (MVP):
- Parses only main namespace pages (`ns=0`)
- Skips redirect / `#넘겨주기` pages
- Skips noise pages (date/year/list/disambiguation titles)
- Keeps sports pages via strong `[[분류:...]]` / `[[Category:...]]` signals, sports infobox templates, and careful title hints
- Drops weak matches (e.g. politicians/emperors with a single sports category, district titles like `수영구`, substring traps like `리그베다`)
- Infers `doc_type` (`player`/`team`/`league`/`competition`/`article`) from categories/templates
- Cleans basic wiki markup into plain text body

## Sync entities from documents (Phase D)

After documents are imported, materialize structured player/team entities:

```bash
PYTHONPATH=src python scripts/sync_entities_from_documents.py
```

- Upserts `entities` + `entity_aliases` from `doc_type` in (`player`, `team`)
- Fills `fields` via the same snippet heuristics used for cards
- Idempotent; safe to re-run after larger wiki imports
- `entity_info` search hits entities first, then documents FTS fallback

## Upsert matches (Phase E)

After entities exist, load live/recent rows via JSONL adapter **or** API-Football:

```bash
PYTHONPATH=src python scripts/upsert_matches_jsonl.py \
  --file data/matches_sample.jsonl

# API-Football (1 call; free tier: prefer season 2024)
PYTHONPATH=src python scripts/ingest_api_football.py \
  --mode recent --team-id 47 --season 2024 --limit 2
```

See `docs/api-football-ingest.md` for quota limits and modes.

## Project layout

```
src/sports_search/
  api/routes/       # FastAPI routers
  db/               # SQLAlchemy models + session
  models/           # Pydantic schemas
  pipeline/         # Search pipeline stages (router, composer, card_fields)
  config.py
  main.py
scripts/
  convert_wiki_xml_to_jsonl.py
  import_documents_jsonl.py
  sync_entities_from_documents.py
  upsert_matches_jsonl.py
  ingest_api_football.py
  report_search_stats.py
  check_golden_queries.py
  reindex_search_vectors.py
  seed_sample_data.py
  init_db.sql
data/
  wiki_dump_sample.xml
  wiki_sample.jsonl
  matches_sample.jsonl
```
