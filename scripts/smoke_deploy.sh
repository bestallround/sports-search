#!/usr/bin/env bash
# Smoke-test local or deployed sports-search API response semantics.
# Usage: ./scripts/smoke_deploy.sh https://your-env.elasticbeanstalk.com

set -euo pipefail

BASE_URL="${1:-}"
if [[ -z "$BASE_URL" ]]; then
  echo "Usage: $0 <base-url>" >&2
  exit 1
fi

BASE_URL="${BASE_URL%/}"
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

python "${SCRIPT_DIR}/smoke_api.py" "${BASE_URL}"
