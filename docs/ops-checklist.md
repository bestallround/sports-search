# Ops Checklist (Phase G)

Minimal runbook before deploying or demoing the sports-search API.

## Pre-deploy

- [ ] PostgreSQL reachable (`DATABASE_URL` in `.env` or EB env)
- [ ] Migration applied: `alembic upgrade head`
- [ ] No model drift: `alembic check`
- [ ] App boots: `PYTHONPATH=src uvicorn sports_search.main:app`
- [ ] `GET /health` returns `database: ok`
- [ ] Sample or wiki documents imported (`seed_sample_data.py` or JSONL import)
- [ ] Entities synced: `PYTHONPATH=src python scripts/sync_entities_from_documents.py`
- [ ] (Optional) Matches upserted for live/recent demos
- [ ] (Optional) `BEDROCK_ENABLED=true` only if AWS/Bedrock credentials work in that env
- [ ] AWS: see `docs/deploy-aws.md` for EB + RDS + `smoke_deploy.sh`

## Smoke test

```bash
curl -s http://localhost:8000/health | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민"}' | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "토트넘 지금 스코어"}' | python -m json.tool
```

## Quality gate

```bash
PYTHONPATH=src python scripts/check_golden_queries.py
```

Prototype thresholds: intent >= 8/10, top card >= 7/10.

## Search analytics (no-result)

Every successful `/search` writes a `search_logs` row (disable with `SEARCH_LOGGING_ENABLED=false`).

```bash
PYTHONPATH=src python scripts/report_search_stats.py --hours 24
```

Watch:

- `no_result_rate` — rising = missing entities/docs or intent miss
- `avg_took_ms` / `max_took_ms` — Bedrock or DB hot path
- `recent_no_result_queries` — candidates for data or QU fixes

## Rollback notes

- Schema is additive (`search_logs`). Safe to leave in place.
- To stop writing logs: set `SEARCH_LOGGING_ENABLED=false` and restart.
- Feature rollout stays on short-lived branches; revert by redeploying previous `main`.
- Take a DB snapshot before applying a new migration.
- Never run `alembic downgrade base` on an environment containing data; the
  baseline downgrade removes all service tables.

## Out of scope (later)

- Dashboards / alerts (Datadog, CloudWatch)
- Request auth / rate limiting
- Log retention / PII scrubbing policies
