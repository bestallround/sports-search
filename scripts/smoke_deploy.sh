#!/usr/bin/env bash
# Smoke-test a deployed sports-search API base URL.
# Usage: ./scripts/smoke_deploy.sh https://your-env.elasticbeanstalk.com

set -euo pipefail

BASE_URL="${1:-}"
if [[ -z "$BASE_URL" ]]; then
  echo "Usage: $0 <base-url>" >&2
  exit 1
fi

BASE_URL="${BASE_URL%/}"

echo "==> GET /health"
curl -fsS "${BASE_URL}/health" | python -m json.tool

for query in "손흥민" "토트넘 지금 스코어" "토트넘 최근 경기" "프리미어리그"; do
  echo ""
  echo "==> POST /search query=${query}"
  curl -fsS -X POST "${BASE_URL}/search" \
    -H 'Content-Type: application/json' \
    -d "{\"query\": \"${query}\"}" | python -m json.tool | head -40
done

echo ""
echo "Smoke tests passed."
