# 골든 쿼리 (프로토타입 v1)

Phase B + C용 수동 평가 세트입니다. A–G 전체는 [roadmap.md](roadmap.md)를 참고하세요.

다음을 확인합니다.
1. intent 분류
2. 라우팅 동작
3. 최상위 카드 유형 품질

## 테스트 방법

```bash
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민"}' | python3 -m json.tool
```

각 질의에서 확인:
- `understood.intent`
- 첫 카드 `cards[0].type`
- 레거시 최상위 결과 `results[0].title`

## 질의 세트 (10개)

| # | 질의 | 기대 intent | 기대 최상위 카드 | 메모 |
|---|------|-------------|------------------|------|
| 1 | 손흥민 | `entity_info` | `player_card` | 선수 프로필 반환 |
| 2 | 토트넘 지금 스코어 | `live_match` | `match_card` | `matches`의 live 경기 |
| 3 | 프리미어리그 | `general_article` | `article_card` | 리그 설명 문서 |
| 4 | 김민재 최근 경기 | `recent_matches` | `match_card` | 선수 소속 팀의 finished 경기 |
| 5 | 메시 | `entity_info` | `player_card` | 별칭·부분 이름 질의 |
| 6 | KBO | `general_article` | `article_card` | 리그·종목 개념 질의 |
| 7 | 올림픽 | `general_article` | `article_card` | 넓은 스포츠 주제 |
| 8 | 이강인 | `entity_info` | `player_card` | 선수 프로필 |
| 9 | UEFA 챔피언스리그 | `general_article` | `article_card` | 대회 문서 |
| 10 | 서울의 역사 | `unknown` | 없음 | 비스포츠 무결과 |

## 통과 기준 (프로토타입)

각 질의에 대해:
- Intent가 기대값과 일치하는 질의가 10개 중 8개 이상
- 최상위 카드 유형이 기대값과 일치하는 질의가 10개 중 7개 이상
- 상위 3개에 날짜·노이즈 카드(`7월 8일`, `2000년`)가 없어야 함
- `live_match` / `recent_matches`는 팀 엔티티가 해석되면 `matches`에서 `match_card`를 반환 (`data/matches_sample.jsonl` + `upsert_matches_jsonl.py` 참고)

## 자동 검사

```bash
PYTHONPATH=src python scripts/check_golden_queries.py
```

## 현재 알려진 한계

- 작은 위키 샘플만 있으면 일부 엔티티(`김연아` 등)가 빠질 수 있음
- `doc_type` 품질이 불균등하면(`article` 편중) 카드 매핑이 거칠 수 있음
- 규칙 기반 intent 감지는 혼합 질의를 잘못 분류할 수 있음
- match 카드는 `matches` ingest에서 오며, 선수 최근 경기 질의는 선수 엔티티의 `fields.team`이 필요함

## 테스트 로그 템플릿

```text
Query:
Observed intent:
Expected intent:
Top card type:
Expected card type:
Top title:
Pass/Fail:
Comment:
```

예시:

```text
Query: 토트넘 지금 스코어
Observed intent: live_match
Expected intent: live_match
Top card type: match_card
Expected card type: match_card
Top title: 토트넘 vs 맨시티
Pass/Fail: Pass
Comment: matches 테이블에서 조회한 live match card
```
