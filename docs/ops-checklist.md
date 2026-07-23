# 운영 체크리스트 (Phase G)

sports-search API를 배포하거나 데모하기 전의 최소 런북입니다.

> `Phase G`는 운영·평가 단계 표기입니다. A–G 전체는 [roadmap.md](roadmap.md)를 참고하세요.

## 배포 전

- [ ] PostgreSQL 연결 가능 (`.env` 또는 EB env의 `DATABASE_URL`)
- [ ] Migration 적용: `alembic upgrade head`
- [ ] 모델 drift 없음: `alembic check`
- [ ] 앱 기동: `PYTHONPATH=src uvicorn sports_search.main:app`
- [ ] `GET /health`가 `database: ok`를 반환
- [ ] 샘플 또는 위키 문서 적재 (`seed_sample_data.py` 또는 JSONL import)
- [ ] 엔티티 동기화: `PYTHONPATH=src python scripts/sync_entities_from_documents.py`
- [ ] (선택) 실시간·최근 데모용 matches upsert
- [ ] (선택) 해당 환경에서 AWS/Bedrock 자격 증명이 동작할 때만 `BEDROCK_ENABLED=true`
- [ ] AWS: EB + RDS + `smoke_deploy.sh`는 `docs/deploy-aws.md` 참고

## 스모크 테스트

```bash
curl -s http://localhost:8000/health | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민"}' | python -m json.tool

curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "토트넘 지금 스코어"}' | python -m json.tool
```

## 품질 게이트

```bash
PYTHONPATH=src python scripts/check_golden_queries.py
```

프로토타입 기준: intent >= 8/10, 최상위 카드 >= 7/10.

## 검색 분석 (무결과)

성공한 `/search`마다 `search_logs` 행이 기록됩니다 (`SEARCH_LOGGING_ENABLED=false`로 비활성화 가능).

```bash
PYTHONPATH=src python scripts/report_search_stats.py --hours 24
```

확인할 지표:

- `no_result_rate` — 상승 시 엔티티·문서 누락 또는 intent 오분류
- `avg_took_ms` / `max_took_ms` — Bedrock 또는 DB 핫 패스
- `recent_no_result_queries` — 데이터 또는 질의 이해 개선 후보

## Rollback 참고

- 스키마는 additive (`search_logs`)입니다. 남겨 두어도 안전합니다.
- 로그 기록을 멈추려면 `SEARCH_LOGGING_ENABLED=false`로 설정하고 재시작합니다.
- 기능 배포는 단기 브랜치를 유지하고, 이전 `main`을 재배포해 되돌립니다.
- 새 migration을 적용하기 전에 DB snapshot을 만듭니다.
- 데이터가 있는 환경에서는 `alembic downgrade base`를 실행하지 않습니다. baseline downgrade는 서비스 테이블을 모두 제거합니다.

## 범위 밖 (이후)

- 대시보드 / 알림 (Datadog, CloudWatch)
- 요청 인증 / rate limiting
- 로그 보존 / PII 제거 정책
