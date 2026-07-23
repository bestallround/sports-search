# API-Football 적재 (football)

[API-Football v3](https://www.api-football.com/documentation-v3)를
`https://v3.football.api-sports.io`로 호출합니다. Adapter가 fixture를
`matches`(및 팀 엔티티)로 매핑합니다. `/search`는 요청 시에도 PostgreSQL만 읽습니다.

## 설정

```bash
# .env (gitignore 대상) — 키를 커밋하지 마세요
API_FOOTBALL_KEY=your_key_here
API_FOOTBALL_BASE_URL=https://v3.football.api-sports.io
```

무료 플랜은 보통 **하루 약 100회** 요청입니다. 아래 CLI 모드는 모두 **HTTP 1회**입니다
(`--max-calls 1`).

### 무료 플랜 제한 (중요)

- `last` / `next` 쿼리 파라미터는 **사용할 수 없습니다**
- 시즌 접근이 제한됩니다 (확인된 범위: **2022–2024**). `--season 2024`를 권장합니다.
- “최근” 모드는 시즌 데이터를 **1회 호출**로 가져온 뒤, 로컬에서 `--limit`개 최신 행만 유지합니다

## 명령

```bash
# 1회 호출 — 쿼터 / 계정 확인
PYTHONPATH=src python scripts/ingest_api_football.py --mode status

# 1회 호출 — 현재 live fixture (비시즌에는 자주 비어 있음)
PYTHONPATH=src python scripts/ingest_api_football.py --mode live

# 1회 호출 — 2024 시즌 토트넘의 최신 fixture 2개
PYTHONPATH=src python scripts/ingest_api_football.py \
  --mode recent --team-id 47 --season 2024 --limit 2

# 1회 호출 — 단일 fixture
PYTHONPATH=src python scripts/ingest_api_football.py --mode fixture --fixture-id 1208401
```

`--dry-run`도 **쿼터를 소모**합니다. DB 기록만 건너뜁니다.

## 매핑

| API-Football | 우리 DB |
|--------------|---------|
| `fixture.id` | `matches.external_id` = `api-football:{id}` |
| status short (`1H`/`FT`/…) | `matches.status` (`live`/`finished`/…) |
| goals / elapsed | `home_score`, `away_score`, `minute` |
| team names (+ KR 힌트) | `entities` / aliases (없으면 자동 생성) |
| league, venue, ids | `matches.fields` JSONB |

## 쿼터 팁

- 데모에는 `--mode recent --limit 2`를 권장합니다
- `--mode live`를 반복 호출하지 마세요
- 각 호출 뒤 `quota[…] remaining=`을 확인하세요
