#!/usr/bin/env bash
#
# Runner script for OpsLedger k6 load tests.
#
# What it does:
# - Resolves run metadata (RUN_ID, GIT_SHA, ready replica count, DB pool size).
# - Creates an output directory outside the repo/app container for raw events
#   and the normalized summary JSON.
# - Invokes k6 against `mixed_workload.js` and optionally posts one summary
#   payload to `/load-tests` on completion.
#
set -euo pipefail

BASE_URL="${BASE_URL:-http://opsledger.dev.internal:8080}"
SCENARIO="${SCENARIO:-baseline}"
RUN_ID="${RUN_ID:-${SCENARIO}-$(date -u +%Y%m%dT%H%M%SZ)}"
GIT_SHA="${GIT_SHA:-$(git rev-parse --short HEAD 2>/dev/null || echo unknown)}"
OUT_DIR="${OUT_DIR:-/var/tmp/opsledger-k6/${RUN_ID}}"
POST_SUMMARY="${POST_SUMMARY:-true}"

REPLICAS="$(kubectl --context=aws-k8s-dev -n opsledger-dev get deploy opsledger -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo 0)"
DB_POOL_SIZE="${DB_POOL_SIZE:-0}"

mkdir -p "$OUT_DIR"

k6 run \
  -e BASE_URL="$BASE_URL" \
  -e SCENARIO="$SCENARIO" \
  -e RUN_ID="$RUN_ID" \
  -e GIT_SHA="$GIT_SHA" \
  -e REPLICAS="$REPLICAS" \
  -e DB_POOL_SIZE="$DB_POOL_SIZE" \
  -e POST_SUMMARY="$POST_SUMMARY" \
  -e SUMMARY_OUT="${OUT_DIR}/summary.json" \
  --out "json=${OUT_DIR}/raw-events.json" \
  load-testing/k6/scenarios/mixed_workload.js

echo "Artifacts saved outside repo: ${OUT_DIR}"