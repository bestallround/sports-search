# Search Response Schema (Prototype)

Phase B (intent/routing) + Phase C (client cards) baseline.

## Goals

- Mobile clients render results with stable card components.
- Backend can route by intent before retrieval.
- Keep backward compatibility during migration (`results` + `cards`).

## Intent taxonomy (v1)

| Intent | Meaning | Example query | Retrieval path |
|--------|---------|---------------|----------------|
| `entity_info` | Player/team/league profile | `손흥민`, `토트넘` | Static docs + entity (future) |
| `live_match` | Live score / in-progress match | `토트넘 지금 스코어` | Entity DB (live) |
| `recent_matches` | Recent match history | `손흥민 최근 경기` | Entity DB (matches) |
| `general_article` | Explainer / concept article | `프리미어리그란` | Static docs |
| `unknown` | Low-confidence classification | `asdfqwer` | Static docs fallback |

## API response envelope (v1)

```json
{
  "query": "손흥민",
  "understood": {
    "original_query": "손흥민",
    "keywords": ["손흥민"],
    "entities": [{ "type": "player", "name": "손흥민" }],
    "intent": "entity_info",
    "confidence": 0.82
  },
  "cards": [],
  "results": [],
  "meta": {
    "schema_version": "v1",
    "sources": ["postgres_documents"],
    "took_ms": 120
  }
}
```

Notes:
- `results` remains for debug/legacy during prototype.
- `cards` is the primary field for mobile UI.
- `confidence` is set by the rule baseline and may be updated when LLM refine runs.
- `entities[].type` is one of: `player`, `team`, `league`, `competition`, `article`, `unknown`.
- Query understanding is hybrid: rules first; optional Bedrock Claude enrich/refine when `BEDROCK_ENABLED=true`.

## Card types (v1)

Common fields for all cards:

```json
{
  "type": "player_card",
  "id": "doc:123",
  "title": "손흥민",
  "summary": "대한민국 축구 선수 ...",
  "source_url": "https://ko.wikipedia.org/wiki/손흥민",
  "score": 1.06,
  "fields": {}
}
```

Contract rules:
- `cards` is a discriminated union keyed by `type`; each card type validates its
  own `fields` model.
- IDs are stable source IDs: `doc:{documents.id}`, `entity:{entities.id}`, or
  `match:{matches.id}`. Result ordering does not change an ID.
- `match_card.fields` requires `status`, `home_team`, and `away_team`.

### `player_card`

Use for player profile queries.

```json
{
  "type": "player_card",
  "title": "손흥민",
  "summary": "대한민국 축구 선수 ...",
  "fields": {
    "team": "토트넘 홋스퍼 FC",
    "position": "FW",
    "nationality": "대한민국"
  }
}
```

### `team_card`

Use for club/team profile queries.

```json
{
  "type": "team_card",
  "title": "토트넘 홋스퍼 FC",
  "summary": "잉글랜드 프로 축구 클럽 ...",
  "fields": {
    "league": "프리미어리그",
    "country": "잉글랜드"
  }
}
```

### `match_card`

Use for live/recent match queries.

```json
{
  "type": "match_card",
  "title": "토트넘 vs 맨시티",
  "summary": "프리미어리그 라운드 12",
  "fields": {
    "status": "live",
    "minute": 67,
    "home_team": "토트넘",
    "away_team": "맨시티",
    "home_score": 2,
    "away_score": 1,
    "started_at": "2026-07-10T14:00:00+09:00"
  }
}
```

Prototype note:
- `live_match` / `recent_matches` read from the `matches` table when team entities resolve.
- If no match rows (or team not resolved), pipeline falls back to static documents search.

### `article_card`

Use for general knowledge pages.

```json
{
  "type": "article_card",
  "title": "프리미어리그",
  "summary": "잉글랜드 최상위 리그 ...",
  "fields": {
    "doc_type": "league"
  }
}
```

## Routing rules (prototype)

```
if intent == live_match:
    route = entity_live
elif intent == recent_matches:
    route = entity_matches
else:
    route = static_documents
```

For `entity_info` on the static route:

1. Look up `entities` / `entity_aliases` first (`meta.sources` → `entities`)
2. If empty, fall back to `documents` FTS (`postgres_documents`)

## Mapping from current DB docs

Current `documents` table maps to cards like this:

| `doc_type` | Card type |
|------------|-----------|
| `player` | `player_card` |
| `team` | `team_card` |
| `match` | `match_card` |
| `league`, `competition` | `article_card` (temporary) |
| `article` (default) | `article_card` |

Temporary rule:
- Until entity extraction improves, non-player/team/match docs use `article_card`.
- Player/team card `fields` are enriched from snippet heuristics today; Phase D
  moves structured fields onto `entities` (see `docs/entity-db.md`).
- `live_match` / `recent_matches` use `matches` joined by team `entity_id` (Phase E).

## Client rendering contract

- UI should switch by `card.type`, not by free-text title.
- Render up to N cards (default N=5) in server order.
- `summary` is required; detailed fields are optional.
- If `fields.status == "live"`, show live badge in match card.
- Phase F (optional): when `AI_SUMMARY_ENABLED=true`, profile/article card summaries may be
  LLM-generated from retrieved context; `meta.sources` may include `ai_summary`.

## Versioning

- `meta.schema_version = "v1"` for this prototype.
- Additive changes only (new card fields/types) in v1.x.
- Breaking changes require `v2`.
