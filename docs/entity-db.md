# Entity DB (Phase D) + Match draft (Phase E)

Search-oriented schema for sports-search. Designed for this service — not a
reuse of older live/score tables from other apps.

## Goals

- Resolve `손흥민` / `토트넘` to a stable `entity_id`
- Serve `player_card` / `team_card` from structured fields (not only wiki FTS)
- Join live/recent matches by the same `entity_id` in Phase E

## Tables

### `documents` (existing)

Wiki / knowledge prose. Keeps FTS. Not the source of truth for live scores.

### `entities` (Phase D)

Canonical sports object.

| Column | Type | Notes |
|--------|------|-------|
| `id` | serial PK | Join key for search + matches |
| `entity_type` | text | `player` \| `team` \| `league` \| `competition` |
| `canonical_name` | text | Display / canonical form |
| `fields` | jsonb | Card fields (`team`, `position`, `nationality`, `league`, …) |
| `source_document_id` | FK → documents? | Optional wiki provenance |
| `source_url` | text? | |
| `created_at` / `updated_at` | timestamptz | |

Unique: `(entity_type, canonical_name)`.

### `entity_aliases` (Phase D)

Names that resolve to one entity.

| Column | Type | Notes |
|--------|------|-------|
| `id` | serial PK | |
| `entity_id` | FK → entities | Cascade delete |
| `alias` | text | As shown/typed (`토트넘`, `Son Heung-min`) |
| `alias_normalized` | text | Lower/strip for exact match | Unique |

Lookup order for search:

1. Exact `alias_normalized`
2. Trigram / FTS on alias + `canonical_name`
3. Fallback: `documents` FTS (existing path)

### `matches` (Phase E schema now, wiring later)

| Column | Type | Notes |
|--------|------|-------|
| `id` | serial PK | |
| `external_id` | text? unique | Idempotent upsert from ingest |
| `home_entity_id` / `away_entity_id` | FK → entities | Required |
| `competition_entity_id` | FK? | League/cup entity |
| `status` | text | `scheduled` \| `live` \| `finished` \| `cancelled` |
| `minute` / `home_score` / `away_score` | int? | |
| `kickoff_at` | timestamptz? | |
| `fields` | jsonb | Extra (round, venue, …) |

## Ingest boundary

```
External sources (APIs, scrapers, old app DB exports)
        │
        ▼
  ingest / ETL adapters  ──►  write ONLY this schema
        │                       (entities, entity_aliases, matches)
        ▼
  /search pipeline reads this DB only
        │
        ├── entity_info  → entities (+ documents fallback)
        ├── live_match   → matches WHERE status='live' by entity_id
        └── recent_matches → matches WHERE status='finished' by entity_id
```

Rules:

1. **Do not query the old live DB from `/search`.** If reuse is needed, export
   through an adapter that upserts into `entities` / `matches`.
2. **Wiki import** may create/update `entities` from `documents` where
   `doc_type` is `player` / `team` (and later league/competition). Prose stays
   in `documents`.
3. **Live ingest** owns `matches` (and may patch entity `fields` like current
   club). It must not invent search API shapes that bypass cards.
4. One direction: source → this DB. Search never writes back to the source.

## Out of scope (later)

- Production live ingest workers / external sports API adapters (bring your own ETL into JSONL)

## Match ingest + search (Phase E)

```bash
# Resolve team names via entities first (sync_entities_from_documents.py)
PYTHONPATH=src python scripts/upsert_matches_jsonl.py \
  --file data/matches_sample.jsonl
```

Search behavior:

- `live_match` → `matches` where `status='live'` for resolved team entity id(s)
- `recent_matches` → `matches` where `status='finished'`, newest `kickoff_at` first
- Player queries resolve the player's `fields.team` to a team entity when possible
- Empty match results fall back to `documents` FTS (existing pipeline behavior)

## Sync + lookup (this step)

```bash
# After documents exist (seed or wiki import):
PYTHONPATH=src python scripts/sync_entities_from_documents.py

# Dry-run
PYTHONPATH=src python scripts/sync_entities_from_documents.py --dry-run
```

Search behavior for `entity_info`:

1. Alias / fuzzy lookup on `entities` → `player_card` / `team_card` (`meta.sources` includes `entities`)
2. If no entity hit → existing `documents` FTS fallback (`postgres_documents`)
