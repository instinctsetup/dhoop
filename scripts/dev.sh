#!/usr/bin/env bash
# Local development, no AWS account required.
#
#   ./scripts/dev.sh
#
# Starts moto's DynamoDB stand-in on :5000, creates the table, loads every city
# once from Open-Meteo, then serves the app on http://localhost:8000
set -euo pipefail

cd "$(dirname "$0")/.."

export AWS_ENDPOINT_URL="${AWS_ENDPOINT_URL:-http://localhost:5000}"
export AWS_ACCESS_KEY_ID="${AWS_ACCESS_KEY_ID:-test}"
export AWS_SECRET_ACCESS_KEY="${AWS_SECRET_ACCESS_KEY:-test}"
export AWS_REGION="${AWS_REGION:-ap-south-1}"
export DHOOP_TABLE="${DHOOP_TABLE:-dhoop-hours}"

MOTO_BIN="$(command -v moto_server || echo "$HOME/.local/bin/moto_server")"
if [ ! -x "$MOTO_BIN" ]; then
  echo "moto_server not found. pip install -r requirements-dev.txt" >&2
  exit 1
fi

"$MOTO_BIN" -p 5000 >/tmp/dhoop-moto.log 2>&1 &
MOTO_PID=$!
trap 'kill $MOTO_PID 2>/dev/null || true' EXIT

for _ in $(seq 1 30); do
  if python - <<'PY' >/dev/null 2>&1
import urllib.request
urllib.request.urlopen("http://localhost:5000/moto-api/", timeout=1)
PY
  then break; fi
  sleep 0.5
done

python -m app.bootstrap
exec uvicorn app.api:app --host 0.0.0.0 --port 8000
