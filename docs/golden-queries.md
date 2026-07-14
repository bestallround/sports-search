# Golden Queries (Prototype v1)

Manual evaluation set for Phase B + C.

Use this to verify:
1. intent classification
2. routing behavior
3. top card type quality

## How to test

```bash
curl -s -X POST http://localhost:8000/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "손흥민"}' | python3 -m json.tool
```

For each query, check:
- `understood.intent`
- first card in `cards[0].type` (once cards are implemented)
- top legacy result in `results[0].title` (current fallback)

## Query set (10)

| # | Query | Expected intent | Expected top card | Notes |
|---|-------|-----------------|-------------------|-------|
| 1 | 손흥민 | `entity_info` | `player_card` | Must return player profile |
| 2 | 토트넘 지금 스코어 | `live_match` | `match_card` | Live path returns mock match card |
| 3 | 프리미어리그 | `general_article` or `entity_info` | `article_card` | League explainer/article |
| 4 | 김민재 최근 경기 | `recent_matches` | `match_card` | Recent path returns mock match card |
| 5 | 메시 | `entity_info` | `player_card` | Alias/partial name query |
| 6 | KBO | `general_article` or `entity_info` | `article_card` | League/sport concept query |
| 7 | 올림픽 | `general_article` or `entity_info` | `article_card` | Broad sports topic |
| 8 | 이강인 | `entity_info` | `player_card` | Player profile |
| 9 | UEFA 챔피언스리그 | `general_article` or `entity_info` | `article_card` | Competition article |
| 10 | 서울의 역사 | `unknown` or `general_article` or `entity_info` | `article_card` | Non-sports query fallback |

## Pass criteria (prototype)

For each query:
- Intent matches expected in at least 8/10 queries.
- Top card type matches expected in at least 7/10 queries.
- No date/noise cards (`7월 8일`, `2000년`) in top 3.
- `live_match` / `recent_matches` return `match_card` from `matches` when team entities resolve (see `data/matches_sample.jsonl` + `upsert_matches_jsonl.py`).

## Automated check

```bash
PYTHONPATH=src python scripts/check_golden_queries.py
```

## Known current limitations

- Small wiki subset may miss entities (`김연아` etc.).
- `doc_type` quality is uneven (`article` dominates), so card mapping may be coarse.
- Rule-based intent detection can misclassify mixed queries.
- Match cards come from `matches` ingest; player recent queries need `fields.team` on the player entity.
## Suggested test log template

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

Example:

```text
Query: 토트넘 지금 스코어
Observed intent: live_match
Expected intent: live_match
Top card type: match_card
Expected card type: match_card
Top title: 토트넘 vs 맨시티
Pass/Fail: Pass
Comment: mock match card from EntitySearchService
```
