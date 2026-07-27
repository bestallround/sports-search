# Sports Search API

스포츠 관련 질문을 이해하고, 정적 문서와 구조화된 엔티티·경기 데이터에서 결과를 검색해 모바일용 카드 형태로 반환하는 검색 서비스 프로토타입입니다.

FastAPI와 PostgreSQL을 기반으로 하며, 검색 과정을 다음 네 단계로 분리했습니다.

```text
질의 이해(Query Understanding)
  → 검색(Search)
  → 재정렬(Rerank)
  → 응답 구성(Compose)
```

## 공개 데모

- 검색 UI: http://sports-search-prod.eba-aidt36us.ap-northeast-2.elasticbeanstalk.com
- 상태 확인: http://sports-search-prod.eba-aidt36us.ap-northeast-2.elasticbeanstalk.com/health
- Swagger API 문서: http://sports-search-prod.eba-aidt36us.ap-northeast-2.elasticbeanstalk.com/docs

> 배포 환경을 중지·삭제한 기간에는 접속할 수 없습니다.

## 주요 기능

- PostgreSQL FTS와 `pg_trgm`을 이용한 한국어 스포츠 문서 검색
- 검색 의도 분류: 선수·팀 정보, 실시간 경기, 최근 경기, 일반 문서
- 의도에 따른 정적 문서·엔티티·경기 검색 경로 분기
- 모바일 클라이언트용 `player_card`, `team_card`, `match_card`, `article_card`
- Wikipedia XML 변환 및 JSONL 적재
- 선수·팀 엔티티와 별칭 구조화
- JSONL 및 API-Football 기반 경기 데이터 적재
- 선택적 Amazon Bedrock 질의 이해·AI 요약
- 검색 로그, 무결과율·지연 시간 리포트, 골든 쿼리 평가
- 브라우저에서 직접 검색 결과를 확인할 수 있는 데모 UI

## 기술 스택

- Python 3.12
- FastAPI
- SQLAlchemy 2.0 async
- PostgreSQL 16
- Pydantic v2
- Docker Compose
- Amazon Bedrock(선택)
- AWS Elastic Beanstalk·RDS(배포 대상)

## 로컬에서 실행하기

### 준비 사항

- Python 3.12
- Docker 및 Docker Compose

### 1. PostgreSQL 실행

```bash
docker compose up -d

# PostgreSQL이 요청을 받을 수 있을 때까지 대기
until docker compose exec -T db pg_isready -U sports -d sports_search; do
  sleep 1
done
```

기본적으로 로컬의 `5432` 포트를 사용합니다. 이미 PostgreSQL이 실행 중이라면 포트 충돌 여부를 먼저 확인해 주세요.

### 2. Python 환경 구성

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
cp .env.example .env
```

### 3. 데모 데이터 준비

다음 명령 하나로 DB 스키마, 문서, 엔티티·별칭, 실시간·최근 경기 샘플을 순서대로 준비합니다.

```bash
PYTHONPATH=src python scripts/bootstrap_deploy_demo.py
```

동일 명령을 다시 실행하면 기존 문서·엔티티는 재사용하고 경기 샘플은 `external_id` 기준으로 갱신합니다.

`bootstrap_deploy_demo.py`는 데이터 적재 전에 Alembic migration을 최신 revision까지 적용합니다.

### 4. API 서버 실행

```bash
PYTHONPATH=src uvicorn sports_search.main:app --reload
```

- 검색 데모 UI: http://localhost:8000
- Swagger API 문서: http://localhost:8000/docs
- 상태 확인: http://localhost:8000/health

## 검색 결과 확인하기

브라우저에서 http://localhost:8000 을 열고 추천 검색어를 선택하거나 직접 검색할 수 있습니다. API를 직접 호출하려면 다음 명령을 사용합니다.

```bash
# 서버 및 데이터베이스 상태
curl -s http://localhost:8000/health | python -m json.tool

# 선수 정보
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민"}' | python -m json.tool

# 실시간 경기 샘플
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "토트넘 지금 스코어"}' | python -m json.tool

# 최근 경기 샘플
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "토트넘 최근 경기"}' | python -m json.tool

# 무결과 검색
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "asdfqwerzxcv"}' | python -m json.tool
```

데모 데이터 기준 기대 결과:

- `손흥민` → `player_card`
- `토트넘 지금 스코어` → `match_card` (`status: live`)
- `토트넘 최근 경기` → `match_card` (`status: finished`)
- `asdfqwerzxcv` → 빈 `cards`

전체 스모크 테스트는 HTTP 상태뿐 아니라 최상위 카드 유형과 경기 상태까지 확인합니다.

```bash
./scripts/smoke_deploy.sh http://localhost:8000
```

## API

### `GET /health`

애플리케이션과 데이터베이스 연결 상태를 반환합니다.

```json
{
  "status": "ok",
  "database": "ok"
}
```

### `POST /search`

요청:

```json
{
  "query": "손흥민"
}
```

응답은 이해된 질의, 카드 목록, 레거시 검색 결과와 실행 메타데이터로 구성됩니다. 다음은 구조를 설명하기 위한 축약 예시입니다.

```json
{
  "query": "손흥민",
  "understood": {
    "original_query": "손흥민",
    "keywords": ["손흥민"],
    "entities": [
      {
        "type": "unknown",
        "name": "손흥민"
      }
    ],
    "intent": "entity_info",
    "confidence": 0.45
  },
  "cards": [
    {
      "type": "player_card",
      "id": "entity:1",
      "title": "손흥민",
      "summary": "토트넘 홋스퍼 FC · 공격수 · 대한민국",
      "source_url": "https://ko.wikipedia.org/wiki/손흥민",
      "score": 1.0,
      "fields": {
        "team": "토트넘 홋스퍼 FC",
        "position": "공격수",
        "nationality": "대한민국",
        "entity_id": 1,
        "doc_type": "player"
      }
    }
  ],
  "results": [
    {
      "id": "entity:1",
      "title": "손흥민",
      "snippet": "토트넘 홋스퍼 FC · 공격수 · 대한민국",
      "score": 1.0,
      "url": "https://ko.wikipedia.org/wiki/손흥민",
      "doc_type": "player",
      "fields": {
        "entity_id": 1,
        "doc_type": "player"
      }
    }
  ],
  "meta": {
    "schema_version": "v1",
    "sources": ["entities"],
    "took_ms": 12,
    "route": "static_documents"
  }
}
```

일부 ID, 점수, 지연 시간과 추출 필드는 데이터 및 실행 환경에 따라 달라질 수 있습니다. 자세한 응답 계약은 [검색 응답 스키마](docs/search-response-schema.md)를 참고하세요.

## 검색 구조

```text
POST /search
  └─ QueryUnderstandingService
       규칙 기반 분석 + 선택적 Bedrock 보강
  └─ SearchRouter
       static_documents / entity_live / entity_matches
  └─ Retrieval
       EntityProfileSearchService: 엔티티·별칭
       PostgresSearchService: 문서 FTS + trigram
       EntityMatchSearchService: 실시간·최근 경기
  └─ RerankerService
       현재는 검색 순서를 유지하는 확장 지점
  └─ AiSummaryService
       선택적 Bedrock 카드 요약
  └─ ResultComposer
       카드 + 레거시 결과 + 메타데이터
```

검색 백엔드와 파이프라인 단계를 좁은 인터페이스로 분리해, 이후 OpenSearch나 별도 reranker를 추가할 수 있도록 구성했습니다.

## 데이터 구조

- `documents`: Wikipedia 등에서 가져온 정적 문서와 FTS 검색 벡터
- `entities`: 선수·팀 등 정규화된 스포츠 엔티티
- `entity_aliases`: 축약명·별칭을 canonical entity에 연결
- `matches`: 엔티티 ID로 연결된 실시간·종료 경기
- `search_logs`: 검색 의도, 경로, 소스, 지연 시간, 무결과 여부

구조와 적재 경계는 [Entity DB 설계](docs/entity-db.md)에 정리되어 있습니다.

## 의존성 및 DB migration

`pyproject.toml`이 직접 의존성의 기준이며, 실제 설치 버전은 Python 3.12에서 생성한 lock 파일로 고정합니다.

```bash
# 운영·로컬 실행
pip install -r requirements.lock

# 테스트·개발
pip install -r requirements-dev.lock
```

의존성을 변경한 뒤에는 `pip-tools`로 lock 파일을 다시 생성합니다.

```bash
pip install pip-tools
pip-compile pyproject.toml --output-file requirements.lock --strip-extras
pip-compile pyproject.toml --extra dev \
  --output-file requirements-dev.lock --strip-extras
```

DB 스키마는 Alembic으로 관리합니다.

```bash
alembic upgrade head
alembic current
alembic check
```

Alembic 도입 전에 생성된 프로토타입 DB는 `documents` 테이블이 있고 `alembic_version`이 없으면 현재 baseline으로 자동 stamp한 뒤 이후 migration을 적용합니다. 전환 전에는 DB snapshot을 생성하고 현재 모델과 스키마가 일치하는지 확인해야 합니다.

Rollback 원칙:

- 신규 migration 배포 문제는 애플리케이션을 이전 버전으로 재배포한 뒤 해당 revision의 downgrade 가능 여부를 검토합니다.
- 초기 baseline의 `alembic downgrade base`는 모든 서비스 테이블을 제거하므로 데이터가 있는 환경에서 실행하지 않습니다.
- 파괴적 변경은 별도 backup과 복구 절차 없이는 migration에 포함하지 않습니다.

## Wikipedia 데이터 적재

### JSONL 문서 적재

한 줄에 하나의 JSON 객체를 사용합니다.

```json
{"title":"손흥민","body":"...","url":"https://...","doc_type":"player"}
```

```bash
# 쓰기 없이 형식과 개수만 검증
PYTHONPATH=src python scripts/import_documents_jsonl.py \
  --file data/wiki_sample.jsonl \
  --dry-run

# 실제 적재
PYTHONPATH=src python scripts/import_documents_jsonl.py \
  --file data/wiki_sample.jsonl
```

`title`과 `body`는 필수이며, 이미 존재하는 제목은 건너뜁니다.

### Wikipedia XML 변환

```bash
python scripts/convert_wiki_xml_to_jsonl.py \
  --input data/wiki_dump_sample.xml \
  --output data/wiki_converted.jsonl
```

변환기는 다음 작업을 수행합니다.

- 일반 문서 namespace(`ns=0`)만 처리
- redirect, 날짜·연도·목록·동음이의 문서 제거
- 스포츠 분류와 infobox를 기준으로 문서 필터링
- `player`, `team`, `league`, `competition`, `article` 유형 추론
- 기본적인 Wiki markup 제거

문서를 적재한 뒤 선수·팀 엔티티와 별칭을 동기화합니다.

```bash
PYTHONPATH=src python scripts/sync_entities_from_documents.py
```

## 경기 데이터 적재

검색 요청 중에는 외부 스포츠 API를 호출하지 않습니다. 외부 데이터는 먼저 adapter를 통해 `matches` 테이블에 적재하고, 검색 파이프라인은 로컬 DB만 조회합니다.

### JSONL 샘플

```bash
PYTHONPATH=src python scripts/upsert_matches_jsonl.py \
  --file data/matches_sample.jsonl \
  --create-missing-entities
```

### API-Football

`.env`에 `API_FOOTBALL_KEY`를 설정한 뒤 실행합니다.

```bash
PYTHONPATH=src python scripts/ingest_api_football.py \
  --mode recent \
  --team-id 47 \
  --season 2024 \
  --limit 2
```

무료 요금제의 요청 한도를 고려해 한 번의 실행에서 API 호출 수를 작게 유지합니다. 자세한 내용은 [API-Football 적재 가이드](docs/api-football-ingest.md)를 참고하세요.

> 이 프로토타입은 스케줄러나 스트리밍 피드를 운영하지 않습니다. `live` 결과는 마지막 적재 시점의 DB 스냅샷입니다.

## 선택 기능: Bedrock 질의 이해

기본 규칙 분석 후 Amazon Bedrock Claude로 엔티티 유형과 모호한 의도를 보강할 수 있습니다.

```dotenv
BEDROCK_ENABLED=true
BEDROCK_REGION=ap-northeast-2
BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0
```

AWS 기본 credential chain을 사용합니다. Bedrock 호출에 실패하면 규칙 기반 결과로 fallback합니다.

## 선택 기능: AI 카드 요약

검색 결과의 제목·발췌·필드를 근거로 한국어 카드 요약을 생성합니다.
데모 UI(`/`)의 **AI 요약** 스위치로 요청마다 on/off 할 수 있습니다.
질의 이해용 `BEDROCK_ENABLED`와는 완전히 별개입니다 — AI 요약을 켜도 Claude 질의 이해는 켜지지 않습니다.

```bash
# UI 스위치와 동일: 요청 본문으로 제어 (기본값 false = off)
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민", "ai_summary": true}'
```

```dotenv
# 타임아웃·모델 등 튜닝용. on/off 게이트는 요청의 ai_summary 가 담당합니다.
# AI_SUMMARY_ENABLED 는 레거시이며 요청 게이트로는 더 이상 쓰지 않습니다.
BEDROCK_REGION=ap-northeast-2
BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0
```

- 상위 N개의 선수·팀·문서 결과만 요약
- `match_card`는 결정적 경기 데이터를 그대로 사용
- timeout, API 오류, 부적절한 출력 시 기존 검색 발췌로 fallback
- 성공한 경우 `meta.sources`에 `ai_summary` 추가

## 평가 및 운영 확인

### 자동 테스트

단위 테스트는 DB 없이 실행되며, PostgreSQL 통합 테스트는 안전을 위해 `TEST_DATABASE_URL`이 설정된 경우에만 실행됩니다.

```bash
pip install -r requirements-dev.lock

# 별도 테스트 DB를 사용하는 전체 테스트
docker compose exec -T db createdb -U sports sports_search_test
TEST_DATABASE_URL=postgresql+asyncpg://sports:sports@localhost:5432/sports_search_test \
  pytest -q
```

테스트 DB가 이미 존재한다면 `createdb` 명령은 생략합니다.

GitHub Actions는 PostgreSQL 16 서비스 컨테이너에서 전체 테스트를 자동 실행합니다.

### 골든 쿼리

```bash
PYTHONPATH=src python scripts/check_golden_queries.py
```

`docs/golden-queries.md`의 10개 질의를 대상으로 intent와 최상위 카드 유형을 확인합니다.

현재 목표 기준:

- intent: 10개 중 8개 이상
- 최상위 카드 유형: 10개 중 7개 이상

골든 쿼리 평가는 적재된 데이터에 영향을 받습니다. 저장소의 최소 데모 데이터만으로 전체 기준을 충족한다고 보장하지 않습니다.

### 검색 통계

성공한 `/search` 요청은 기본적으로 `search_logs`에 기록됩니다. 로깅 실패는 검색 응답에 영향을 주지 않습니다.

```bash
PYTHONPATH=src python scripts/report_search_stats.py --hours 24
```

확인 가능한 지표:

- 전체 검색 수
- 무결과 수와 비율
- 평균·최대 응답 시간
- 의도 및 최상위 카드 유형
- 최근 무결과 검색어

로깅을 끄려면 `.env`에 `SEARCH_LOGGING_ENABLED=false`를 설정합니다.

## 검색 랭킹

정적 문서 검색은 제목 일치를 우선합니다.

- FTS 가중치: 제목 `A`, 본문 `B`
- 점수: 제목 유사도 ×3 + 본문 유사도 ×0.5 + FTS rank
- 제목 완전 일치·부분 포함 bonus

가중치를 변경했다면 기존 데이터의 검색 벡터를 다시 생성합니다.

```bash
PYTHONPATH=src python scripts/reindex_search_vectors.py
```

## AWS 배포

배포 대상은 Elastic Beanstalk(Python 3.12)와 RDS PostgreSQL 16입니다.

```text
Client → FastAPI (Elastic Beanstalk) → PostgreSQL (RDS)
                  ↘ 선택적 Amazon Bedrock

API-Football 또는 JSONL → 오프라인 적재 → matches
```

배포 및 롤백 절차는 [AWS 배포 가이드](docs/deploy-aws.md)를 참고하세요.

현재 저장소의 데모 제약:

- 기본 데이터는 전체 Wikipedia가 아닌 소규모 샘플
- 경기 데이터는 실시간 스트림이 아닌 마지막 적재 시점의 스냅샷
- 요청 인증과 rate limiting은 프로토타입 범위에서 제외
- 엔티티·별칭 유형과 카드 필드 추출 품질은 개선 중

## 프로젝트 구조

```text
src/sports_search/
  api/routes/             API 라우터
  db/                     SQLAlchemy 모델과 세션
  ingest/                 외부 경기 데이터 adapter
  llm/                    Bedrock 호출 경계
  models/                 Pydantic 요청·응답 모델
  pipeline/               검색 파이프라인 단계
  static/                 브라우저 데모 UI
scripts/
  seed_sample_data.py
  convert_wiki_xml_to_jsonl.py
  import_documents_jsonl.py
  sync_entities_from_documents.py
  upsert_matches_jsonl.py
  ingest_api_football.py
  check_golden_queries.py
  report_search_stats.py
data/
  wiki_dump_sample.xml
  wiki_sample.jsonl
  matches_sample.jsonl
tests/                    단위·PostgreSQL 통합 테스트
```

## 관련 문서

- [로드맵 (Phase A–G)](docs/roadmap.md) — 단계 의미와 현재 상태
- [설계 결정](docs/design-decisions.md) — 왜 그렇게 설계했는지
- [검색 응답 스키마](docs/search-response-schema.md)
- [Entity DB 설계](docs/entity-db.md)
- [골든 쿼리](docs/golden-queries.md)
- [운영 체크리스트](docs/ops-checklist.md)
- [API-Football 적재 가이드](docs/api-football-ingest.md)
- [AWS 배포 가이드](docs/deploy-aws.md)
- [Git 작업 방식](docs/git-workflow.md)

## 현재 범위

이 저장소는 검색 서비스 설계와 데이터 흐름을 검증하기 위한 프로토타입입니다. 운영 환경에 필요한 인증, rate limiting, 자동 데이터 동기화와 모니터링 대시보드는 후속 개선 범위입니다.
