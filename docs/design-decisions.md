# 설계 결정

이 문서는 sports-search에서 **왜 그렇게 했는지**만 짧게 정리합니다.  
구현 세부·스키마·운영 절차는 각 전용 문서를 참고하세요.

형식: **선택** → **대안** → **이유** → **한계 / 언제 바꿀지**

---

## 1. 검색을 4단계 파이프라인으로 분리

**선택:** Query Understanding → Search → Rerank → Compose

**대안:** `/search` 핸들러 하나에 질의 분석·조회·응답 조립을 몰아넣기

**이유:** 단계를 바꾸거나 교체할 때 영향 범위를 줄인다. 지금은 pass-through rerank·PostgreSQL 검색이어도, 나중에 OpenSearch나 학습형 reranker로 바꿀 여지를 남긴다.

**한계:** 단계가 늘수록 호출 경로를 따라가야 한다. 프로토타입에서는 각 단계의 책임을 얇게 유지한다.

---

## 2. 검색 엔진을 PostgreSQL FTS + `pg_trgm`으로 시작

**선택:** PostgreSQL만으로 문서·엔티티·경기 검색

**대안:** 처음부터 OpenSearch / Elasticsearch

**이유:** 프로토타입은 스키마·intent·카드 계약을 검증하는 게 우선이다. DB 하나로 로컬 재현·CI·배포를 단순하게 유지하고, `SearchService` 교체로 나중에 검색 엔진을 바꿀 수 있게 둔다.

**한계:** 대용량 코퍼스·고급 relevance에는 PostgreSQL만으로 부족할 수 있다. 그때 검색 계층만 교체하는 전제다.

---

## 3. `/search`는 외부 API를 호출하지 않음

**선택:** 검색 요청은 PostgreSQL만 읽는다

**대안:** live 질의마다 API-Football 등을 실시간 호출

**이유:** 지연·쿼터·외부 장애가 검색 응답에 직접 섞이지 않게 한다. 모바일 클라이언트가 기대하는 응답 시간·형태를 안정적으로 맞추기 쉽다.

**한계:** live는 “지금 이 순간”이 아니라 **마지막 적재 스냅샷**이다. 자동 동기화·스케줄러는 의도적으로 범위 밖이다. 자세한 경계는 [Entity DB](entity-db.md), [API-Football 적재](api-football-ingest.md)를 참고한다.

---

## 4. adapter → DB → search 경계

**선택:** ingest adapter가 `matches` 등에 upsert하고, 검색 파이프라인은 DB만 조회

**대안:** 검색 서비스가 벤더 SDK를 직접 의존

**이유:** 소스(JSONL, API-Football)를 바꿔도 검색 계약은 유지한다. 멱등 upsert·로컬 fixture·테스트가 쉬워진다.

**한계:** 최신성 보장은 ingest 주기·운영에 달린다. 검색 품질 이슈와 적재 이슈를 분리해서 봐야 한다.

---

## 5. 문서 / 엔티티 / 별칭을 분리

**선택:** `documents` + `entities` + `entity_aliases`

**대안:** 위키 문서 한 테이블에서 선수·팀·본문을 모두 검색

**이유:** `손흥민` / `토트넘`을 안정적인 `entity_id`로 해석하고, 카드 필드와 경기 join 키를 문서 FTS와 분리한다. 별칭으로 표기 흔들림을 흡수한다.

**한계:** 엔티티·별칭 데이터가 없으면 entity-first 경로가 약해진다. 스키마 상세는 [Entity DB](entity-db.md)를 참고한다.

---

## 6. 정규 컬럼과 `fields`(JSONB)를 나눔

**선택:** join·필터·상태에 쓰는 값은 컬럼, 카드 부가 정보는 `fields`

**대안:** 카드에 필요한 모든 키를 전부 정규화하거나, 전부 JSONB

**이유:** `status`, `kickoff_at`, `entity_id`처럼 질의·정렬에 쓰는 것은 SQL로 다루고, 포지션·리그 표기처럼 카드마다 다른 값은 스키마를 자주 바꾸지 않고 확장한다.

**한계:** JSONB만으로는 강한 제약·인덱스가 어렵다. 필터·정렬이 자주 필요해지면 컬럼으로 승격한다.

---

## 7. typed cards + 안정적인 결과 ID

**선택:** `player` / `team` / `match` / `article` 카드와 `doc:` / `entity:` / `match:` ID. `results`는 함께 유지

**대안:** 평탄한 문서 hit 목록만 반환

**이유:** 모바일은 `card.type`으로 렌더링할 수 있어야 한다. ID는 클라이언트가 같은 결과를 안정적으로 식별하게 한다. `results`는 디버그·하위 호환용이다.

**한계:** 카드 계약이 바뀌면 클라이언트와 함께 버전을 맞춰야 한다. 스키마는 [검색 응답 스키마](search-response-schema.md)를 참고한다.

---

## 8. 규칙 기반 QU를 기본, LLM(Bedrock)은 선택

**선택:** 규칙 intent/키워드가 기본. Bedrock 질의 이해·카드 요약은 플래그로 켬. 배포는 AWS(EB/RDS)에 맞춤

**대안:** 모든 요청을 상용 LLM API에 의존 / OpenAI를 기본 경로로 고정

**이유:** 로컬·CI에서 credential 없이도 재현 가능해야 한다. LLM 실패 시 규칙/발췌로 fallback한다. Bedrock은 배포 환경 credential chain과 맞추기 쉽고, 검색 본 경로를 LLM에 종속시키지 않는다. match 카드 요약은 점수·상태가 결정적이어야 해서 건너뛴다.

**한계:** 규칙만으로는 애매한 질의·요약 품질에 한계가 있다. LLM을 켜면 비용·지연·프롬프트 관리가 생긴다.

---

## 9. 골든 쿼리·스모크·CI·Alembic을 프로토타입에 포함

**선택:** 골든 fixture, semantic smoke, pytest/CI, Alembic migration

**대안:** “데모만 되면 된다”고 수동 확인에만 의존 / `create_all`만 사용

**이유:** intent·카드 품질을 숫자로 확인하고, 빈 DB에서도 한 번에 올릴 수 있게 한다. 스키마 변경 이력을 남긴다. 포트폴리오에서도 “동작한다”보다 “재현·회귀가 된다”가 설득력이 있다.

**한계:** fixture 범위 밖의 질의는 보장하지 않는다. 운영 모니터링 대시보드·알림은 범위 밖이다. 관련 문서: [골든 쿼리](golden-queries.md), [운영 체크리스트](ops-checklist.md), [로드맵](roadmap.md).
