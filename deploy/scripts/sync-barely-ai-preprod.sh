#!/usr/bin/env bash
# Create/update preprod ConfigMap + Secret for barely-ai (#194 / #169 follow-up).
# Does not print secret values. Requires kubectl context for piggies-vetpharma-preprod.
set -euo pipefail

NS="${PREPROD_NAMESPACE:-piggies-vetpharma-preprod}"
SCORE_HEAD_FILE="${SCORE_HEAD_FILE:-}"
KEV_API_KEY="${KEV_API_KEY:-}"
FINSENTQWEN_API_KEY="${FINSENTQWEN_API_KEY:-}"
CM_NAME="${BARELY_AI_SCORE_HEAD_CM:-piggies-finsentqwen-score-head}"
SECRET_NAME="${BARELY_AI_SECRET:-piggies-barely-ai}"

die() { echo "ERROR: $*" >&2; exit 1; }
need() { [[ -n "${!1:-}" ]] || die "set $1"; }

need SCORE_HEAD_FILE
need KEV_API_KEY
need FINSENTQWEN_API_KEY
[[ -f "$SCORE_HEAD_FILE" ]] || die "SCORE_HEAD_FILE not found: $SCORE_HEAD_FILE"

command -v kubectl >/dev/null || die "kubectl not on PATH"
kubectl -n "$NS" get ns "$NS" >/dev/null

# Validate score-head shape without dumping weights.
python3 - "$SCORE_HEAD_FILE" <<'PY'
import json, sys
from pathlib import Path
raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
w = raw["score_weight"]
assert isinstance(w, list) and len(w) == 3, "score_weight must have 3 rows"
assert all(isinstance(r, list) and len(r) == 5120 for r in w), "each score_weight row must be 5120"
print("OK score-head shape 3x5120")
PY

# Server-side apply avoids last-applied-configuration annotation (score head ~284KiB
# exceeds the 256KiB annotation limit on client-side apply).
kubectl -n "$NS" create configmap "$CM_NAME" \
  --from-file=finsentqwen-score-head.json="$SCORE_HEAD_FILE" \
  --dry-run=client -o yaml | kubectl apply --server-side --force-conflicts -f -

kubectl -n "$NS" create secret generic "$SECRET_NAME" \
  --from-literal=KEV_API_KEY="$KEV_API_KEY" \
  --from-literal=FINSENTQWEN_API_KEY="$FINSENTQWEN_API_KEY" \
  --dry-run=client -o yaml | kubectl apply --server-side --force-conflicts -f -

echo "OK ConfigMap/$CM_NAME and Secret/$SECRET_NAME in $NS"
echo "Next: helm upgrade with barelyAi.enabled=true (see values.preprod.yaml)"
