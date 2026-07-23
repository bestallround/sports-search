# 검색 응답 스키마 (프로토타입)

Phase B(의도/라우팅) + Phase C(클라이언트 카드)의 기준 문서입니다.

> `Phase B` / `Phase C`는 구현 순서 표기입니다. A–G 전체는 [roadmap.md](roadmap.md)를 참고하세요.

## 목표

- 모바일 클라이언트가 안정적인 카드 컴포넌트로 결과를 렌더링한다.
- 백엔드가 검색 전에 intent로 경로를 분기한다.
- 전환 기간에는 `results`와 `cards`를 함께 유지해 하위 호환을 지킨다.

## Intent 분류 (v1)

| Intent | 의미 | 예시 질의 | 검색 경로 |
|--------|------|-----------|-----------|
| `entity_info` | 선수·팀·리그 프로필 | `손흥민`, `토트넘` | 정적 문서 + 엔티티 |
| `live_match` | 실시간 스코어 / 진행 중 경기 | `토트넘 지금 스코어` | Entity DB (live) |
| `recent_matches` | 최근 경기 기록 | `손흥민 최근 경기` | Entity DB (matches) |
| `general_article` | 설명·개념 문서 | `프리미어리그란` | 정적 문서 |
| `unknown` | 낮은 신뢰도 분류 | `asdfqwer` | 정적 문서 fallback |

## API 응답 envelope (v1)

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

참고:
- `results`는 프로토타입 기간의 디버그·레거시 필드입니다.
- 모바일 UI의 주 필드는 `cards`입니다.
- `confidence`는 규칙 기반 값이 기본이며, LLM refine이 실행되면 갱신될 수 있습니다.
- `entities[].type`은 `player`, `team`, `league`, `competition`, `article`, `unknown` 중 하나입니다.
- 질의 이해는 하이브리드입니다. 규칙을 먼저 적용하고, `BEDROCK_ENABLED=true`이면 Bedrock Claude로 보강할 수 있습니다.

## 카드 유형 (v1)

모든 카드의 공통 필드:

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

계약 규칙:
- `cards`는 `type`을 기준으로 하는 discriminated union이며, 카드 유형마다 `fields` 모델이 검증됩니다.
- ID는 안정적인 소스 ID입니다. `doc:{documents.id}`, `entity:{entities.id}`, `match:{matches.id}`를 사용하며 결과 순서가 바뀌어도 ID는 변하지 않습니다.
- `match_card.fields`에는 `status`, `home_team`, `away_team`이 필수입니다.

### `player_card`

선수 프로필 질의에 사용합니다.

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

클럽·팀 프로필 질의에 사용합니다.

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

실시간·최근 경기 질의에 사용합니다.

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

프로토타입 참고:
- `live_match` / `recent_matches`는 팀 엔티티가 해석되면 `matches` 테이블을 조회합니다.
- 경기 행이 없거나 팀이 해석되지 않으면 정적 문서 검색으로 fallback합니다.

### `article_card`

일반 지식 페이지에 사용합니다.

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

## 라우팅 규칙 (프로토타입)

```
if intent == live_match:
    route = entity_live
elif intent == recent_matches:
    route = entity_matches
else:
    route = static_documents
```

정적 경로의 `entity_info` 처리:

1. `entities` / `entity_aliases`를 먼저 조회 (`meta.sources` → `entities`)
2. 결과가 없으면 `documents` FTS로 fallback (`postgres_documents`)

## 현재 DB 문서 매핑

현재 `documents` 테이블은 다음과 같이 카드로 매핑됩니다.

| `doc_type` | 카드 유형 |
|------------|-----------|
| `player` | `player_card` |
| `team` | `team_card` |
| `match` | `match_card` |
| `league`, `competition` | `article_card` (임시) |
| `article` (기본값) | `article_card` |

임시 규칙:
- 엔티티 추출이 개선되기 전까지 player/team/match가 아닌 문서는 `article_card`를 사용합니다.
- 선수·팀 카드의 `fields`는 현재 발췌 텍스트 휴리스틱으로 채우며, Phase D에서는 `entities`의 구조화 필드로 옮깁니다 (`docs/entity-db.md` 참고).
- `live_match` / `recent_matches`는 팀 `entity_id`로 join한 `matches`를 사용합니다 (Phase E).

## 클라이언트 렌더링 계약

- UI는 자유 텍스트 제목이 아니라 `card.type`으로 분기합니다.
- 서버가 반환한 순서대로 최대 N개(기본 5개) 카드를 렌더링합니다.
- `summary`는 필수이고, 상세 `fields`는 선택입니다.
- `fields.status == "live"`이면 match 카드에 live 뱃지를 표시합니다.
- Phase F(선택): `AI_SUMMARY_ENABLED=true`이면 프로필·문서 카드 요약이 검색 컨텍스트 기반 LLM 생성일 수 있으며, `meta.sources`에 `ai_summary`가 포함될 수 있습니다.

## 버전 관리

- 이 프로토타입의 `meta.schema_version`은 `"v1"`입니다.
- v1.x에서는 필드·유형 추가만 허용합니다.
- 호환이 깨지는 변경은 `v2`가 필요합니다.
