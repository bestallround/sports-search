# 로드맵 (Phase A–G)

이 문서는 sports-search 프로토타입의 **설계·구현 순서**를 정리합니다.

문서·코드에 적힌 `Phase B`, `Phase D` 같은 표기는 **앞으로 할 미완성 작업이 아니라**, 기능을 나눠 구현한 단계의 이름입니다. 현재 상태는 아래 표를 기준으로 보세요.

> 참고: Cursor 규칙의 `Phase 1` / `Phase 2+`는 초기 파이프라인 성숙도 표현입니다. 이 문서의 **A–G**와는 다른 축이니 혼동하지 마세요.

## 전체 흐름

```text
A 정적 검색 end-to-end
  → B 질문 이해 / 라우팅
  → C 응답 스키마(카드) 표준화
  → D 정적 데이터 구조화 (엔티티)
  → E 실시간·최근 경기 연동
  → F (선택) AI 요약
  → G 운영 / 평가
```

## 단계별 상태

| 단계 | 이름 | 상태 | 한 줄 설명 |
|------|------|------|------------|
| **A** | 정적 검색 E2E | 완료 | FastAPI + PostgreSQL FTS/trigram으로 문서 검색 |
| **B** | 질문 이해 / 라우팅 | 완료 | intent 분류, 규칙(+선택 Bedrock), 검색 경로 분기 |
| **C** | 카드 스키마 | 완료 | `player`/`team`/`match`/`article` 카드 계약 |
| **D** | 정적 데이터 구조화 | 완료 | `entities` + `entity_aliases`로 선수·팀 해석 |
| **E** | 경기 데이터 연동 | 완료* | `matches` + JSONL/API-Football ingest (*실시간 스트림은 아님) |
| **F** | AI 요약 | 선택 완료 | Bedrock 카드 요약, 기본 비활성 |
| **G** | 운영 / 평가 | 완료 | `search_logs`, 골든 쿼리, 스모크, CI, Alembic |

\* E의 `live`는 마지막 적재 시점의 DB 스냅샷입니다. 요청 중에 외부 스포츠 API를 호출하지 않습니다.

## 단계 상세

### A — 정적 검색 end-to-end

- **목표:** 위키 등 정적 문서를 검색해 API로 반환
- **구현:** `documents` + FTS/`pg_trgm`, `PostgresSearchService`, `/search`
- **확인:** README Quick start, `./scripts/smoke_deploy.sh`

### B — 질문 이해 / 라우팅

- **목표:** 질의를 intent로 분류하고 검색 경로를 고름
- **구현:** `QueryUnderstandingService`, `SearchRouter`
- **Intent:** `entity_info`, `live_match`, `recent_matches`, `general_article`, `unknown`
- **문서:** [검색 응답 스키마](search-response-schema.md), [골든 쿼리](golden-queries.md)

### C — 응답 스키마(카드) 표준화

- **목표:** 모바일이 `card.type`으로 렌더링할 수 있는 계약
- **구현:** typed card models, `ResultComposer`, 안정적인 `doc:`/`entity:`/`match:` ID
- **문서:** [검색 응답 스키마](search-response-schema.md)

### D — 정적 데이터 구조화

- **목표:** 선수·팀을 정규 엔티티와 별칭으로 해석
- **구현:** `entities`, `entity_aliases`, `sync_entities_from_documents.py`, entity-first 검색
- **문서:** [Entity DB 설계](entity-db.md)

### E — 실시간·최근 경기 연동

- **목표:** live/recent intent를 `matches`로 응답
- **구현:** match 스키마, JSONL/`ingest_api_football.py` adapter, `EntityMatchSearchService`
- **경계:** `/search`는 PostgreSQL만 읽음. 외부 API는 오프라인 ingest만
- **문서:** [Entity DB 설계](entity-db.md), [API-Football 적재](api-football-ingest.md)

### F — AI 요약 (선택)

- **목표:** 검색 결과 근거로 한국어 카드 요약 생성
- **구현:** `AiSummaryService` + Bedrock, `AI_SUMMARY_ENABLED`
- **기본값:** 꺼짐. 실패 시 검색 발췌로 fallback
- **문서:** README의 AI 카드 요약 섹션

### G — 운영 / 평가

- **목표:** 재현·품질·배포 가능한 프로토타입 운영
- **구현:** `search_logs`, 골든 쿼리, semantic smoke, pytest/CI, Alembic, AWS 배포 가이드
- **문서:** [운영 체크리스트](ops-checklist.md), [골든 쿼리](golden-queries.md), [AWS 배포](deploy-aws.md)

## 관련 문서와 Phase 표기

다른 문서 제목의 Phase는 아래와 같이 이 로드맵과 대응합니다.

| 문서 | Phase 표기 | 로드맵 |
|------|------------|--------|
| [design-decisions.md](design-decisions.md) | 횡단 | 핵심 설계 이유 (파이프라인·DB·ingest·카드·LLM·평가) |
| [search-response-schema.md](search-response-schema.md) | B + C | 질문 이해·카드 계약 |
| [golden-queries.md](golden-queries.md) | B + C (평가) | 품질 게이트, G와도 연결 |
| [entity-db.md](entity-db.md) | D + E | 엔티티·경기 스키마 |
| [api-football-ingest.md](api-football-ingest.md) | E ingest | 오프라인 경기 적재 |
| README AI 요약 / config | F | 선택 LLM 요약 |
| [ops-checklist.md](ops-checklist.md) | G | 배포·분석 런북 |
| [deploy-aws.md](deploy-aws.md) | 배포 (G) | EB + RDS |

## 아직 범위 밖인 것

프로토타입에서 의도적으로 남겨 둔 항목입니다.

- `/search` 인증·rate limiting
- 스케줄러 기반 실시간 피드
- 모니터링 대시보드·알림
- 대용량 위키 전체 코퍼스 운영 ingest
- OpenSearch / 학습형 reranker
