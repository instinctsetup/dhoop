#!/usr/bin/env bash
# Re-run the ingest against whatever endpoint AWS_ENDPOINT_URL points at.
#   ./scripts/refresh.sh                     # local moto on :5000
#   AWS_ENDPOINT_URL= ./scripts/refresh.sh   # real AWS, using your own credentials
set -euo pipefail
cd "$(dirname "$0")/.."

export AWS_ENDPOINT_URL="${AWS_ENDPOINT_URL:-http://localhost:5000}"
export AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID:-test}"
export AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY:-test}"
export AWS_REGION="${AWS_REGION:-ap-south-1}"
export DHOOP_TABLE="${DHOOP_TABLE:-dhoop-hours}"

python -m app.bootstrap
