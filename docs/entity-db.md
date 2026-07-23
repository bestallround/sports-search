# Entity DB (Phase D) + Match (Phase E)

sports-search용 검색 지향 스키마입니다. 이 서비스를 위해 설계했으며, 다른 앱의 기존 라이브·스코어 테이블을 재사용하지 않습니다.

> `Phase D` / `Phase E`는 구현 순서 표기입니다. 현재 상태와 전체 로드맵은 [roadmap.md](roadmap.md)를 참고하세요.

## 목표

- `손흥민` / `토트넘`을 안정적인 `entity_id`로 해석한다
- 위키 FTS만이 아니라 구조화 필드로 `player_card` / `team_card`를 제공한다
- Phase E에서 같은 `entity_id`로 실시간·최근 경기를 join한다

## 테이블

### `documents` (기존)

위키·지식 본문입니다. FTS를 유지하며, 실시간 스코어의 원천이 아닙니다.

### `entities` (Phase D)

정규화된 스포츠 객체입니다.

| 컬럼 | 타입 | 설명 |
|------|------|------|
| `id` | serial PK | 검색·경기 join 키 |
| `entity_type` | text | `player` \| `team` \| `league` \| `competition` |
| `canonical_name` | text | 표시용·정규 이름 |
| `fields` | jsonb | 카드 필드 (`team`, `position`, `nationality`, `league` 등) |
| `source_document_id` | FK → documents? | 선택적 위키 출처 |
| `source_url` | text? | |
| `created_at` / `updated_at` | timestamptz | |

고유 제약: `(entity_type, canonical_name)`.

### `entity_aliases` (Phase D)

하나의 엔티티로 해석되는 이름들입니다.

| 컬럼 | 타입 | 설명 |
|------|------|------|
| `id` | serial PK | |
| `entity_id` | FK → entities | Cascade delete |
| `alias` | text | 표시·입력 형태 (`토트넘`, `Son Heung-min`) |
| `alias_normalized` | text | 소문자·공백 정규화, exact match용 | Unique |

검색 시 조회 순서:

1. Exact `alias_normalized`
2. alias + `canonical_name`에 대한 trigram / FTS
3. Fallback: `documents` FTS (기존 경로)

### `matches` (Phase E 스키마)

| 컬럼 | 타입 | 설명 |
|------|------|------|
| `id` | serial PK | |
| `external_id` | text? unique | ingest idempotent upsert용 |
| `home_entity_id` / `away_entity_id` | FK → entities | 필수 |
| `competition_entity_id` | FK? | 리그·컵 엔티티 |
| `status` | text | `scheduled` \| `live` \| `finished` \| `cancelled` |
| `minute` / `home_score` / `away_score` | int? | |
| `kickoff_at` | timestamptz? | |
| `fields` | jsonb | 추가 정보 (라운드, 구장 등) |

## Ingest 경계

```
외부 소스 (API, 스크래퍼, 기존 앱 DB export)
        │
        ▼
  ingest / ETL adapter  ──►  이 스키마에만 기록
        │                     (entities, entity_aliases, matches)
        ▼
  /search 파이프라인은 이 DB만 읽음
        │
        ├── entity_info  → entities (+ documents fallback)
        ├── live_match   → matches WHERE status='live' by entity_id
        └── recent_matches → matches WHERE status='finished' by entity_id
```

규칙:

1. **`/search`에서 기존 라이브 DB를 직접 조회하지 않습니다.** 재사용이 필요하면 adapter로 export해 `entities` / `matches`에 upsert합니다.
2. **위키 import**는 `doc_type`이 `player` / `team`(이후 league/competition)인 `documents`에서 `entities`를 생성·갱신할 수 있습니다. 본문은 `documents`에 남습니다.
3. **라이브 ingest**가 `matches`를 소유하며, 현재 소속 같은 entity `fields`를 갱신할 수 있습니다. 카드 API를 우회하는 검색 응답 형태를 만들지 않습니다.
4. 방향은 한 방향입니다. 소스 → 이 DB. 검색은 소스로 다시 쓰지 않습니다.

## 범위 밖 (이후)

- 운영용 라이브 ingest worker / 외부 스포츠 API adapter (JSONL로 직접 ETL 가능)

## 경기 적재 + 검색 (Phase E)

```bash
# 팀 이름은 entities로 먼저 해석 (sync_entities_from_documents.py)
PYTHONPATH=src python scripts/upsert_matches_jsonl.py \
  --file data/matches_sample.jsonl
```

검색 동작:

- `live_match` → 해석된 팀 entity id에 대해 `status='live'`인 `matches`
- `recent_matches` → `status='finished'`인 `matches`, 최신 `kickoff_at` 우선
- 선수 질의는 가능하면 선수의 `fields.team`을 팀 엔티티로 해석합니다
- 경기 결과가 비면 기존처럼 `documents` FTS로 fallback합니다

## 동기화 + 조회

```bash
# documents가 있는 뒤 (seed 또는 위키 import):
PYTHONPATH=src python scripts/sync_entities_from_documents.py

# Dry-run
PYTHONPATH=src python scripts/sync_entities_from_documents.py --dry-run
```

`entity_info` 검색 동작:

1. `entities`에서 alias / fuzzy 조회 → `player_card` / `team_card` (`meta.sources`에 `entities`)
2. 엔티티 미히트 → 기존 `documents` FTS fallback (`postgres_documents`)
