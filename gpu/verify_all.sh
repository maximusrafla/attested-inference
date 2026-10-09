#!/usr/bin/env bash
# Pull every case from a Tier 1 sequence run and verify each one off the box.
#
#   CCV_APPROVED=<regulator-held dir> verify_all.sh <ip> <evidence-dir> <platform sevsnpvm|tdxvm>
#
# CCV_APPROVED (required) holds the regulator's own declaration.json, baseline.json and reference-pcrs.json.
# The verdict is judged against those, never against the operator's copy: the operator's approved/ folder is
# pulled only to be compared, and any difference is printed. CCV_CPU_ONLY=1 states that the machine has no GPU;
# without it the GPU checks are required and a missing NVIDIA token fails. CCV_CHALLENGES=<dir> supplies the
# regulator's own challenge for each case as <dir>/<case>.txt; without it the challenge is read from the
# operator's bundle, and every case is reported as having NO FRESHNESS, because the operator chose that value.
#
# Expected verdicts: accept, undeclared-gpu, root-interpreter, svc-interpreter and forged-policy-exec (an undeclared
# executable under a forged policy, CCV_FORGE_UID) are accept; every other case
# is reject. Each reject case is
# printed with the undeclared paths in its window, so the entry that case added is visible.
set -euo pipefail
IP="${1:?ip}"; EV="${2:?evidence dir}"; PLATFORM="${3:-sevsnpvm}"
HERE="$(cd "$(dirname "$0")" && pwd)"
KEY="${CCV_SSH_KEY:-$HOME/.ssh/ccverify_m1}"
PY="${CCV_PYTHON:-python}"
APPROVED="${CCV_APPROVED:-}"
if [ -z "$APPROVED" ]; then
  echo "REFUSING: set CCV_APPROVED to the regulator's own approved sets. Judging the operator's copy would let" >&2
  echo "the operator approve whatever it ran." >&2
  exit 2
fi
for f in declaration.json baseline.json reference-pcrs.json; do
  [ -f "$APPROVED/$f" ] || { echo "REFUSING: $APPROVED/$f is missing" >&2; exit 2; }
done
mkdir -p "$EV"
scp -q -r -i "$KEY" "azureuser@$IP:t1/out/." "$EV/"
scp -q -r -i "$KEY" "azureuser@$IP:t1/approved" "$EV/operator-approved"
for f in declaration.json baseline.json reference-pcrs.json; do
  cmp -s "$APPROVED/$f" "$EV/operator-approved/$f" \
    || echo "!! the operator's $f differs from the regulator's; verifying against the regulator's"
done
# Archive the signing-key sets at verification time. NVIDIA rotates its keys within days and drops the old
# ones, so without this an archived GPU token can never be re-verified (found 2026-10-07).
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
for D in "$EV"/*/; do
  [ -f "$D/maa-endpoint.txt" ] && curl -s "$(cat "$D/maa-endpoint.txt")/certs" > "$EV/maa-certs-$STAMP.json" && break
done
[ "${CCV_CPU_ONLY:-0}" = 1 ] || curl -s https://nras.attestation.nvidia.com/.well-known/jwks.json > "$EV/nvidia-jwks-$STAMP.json"

for D in "$EV"/*/; do
  L=$(basename "$D")
  [ "$L" = operator-approved ] && continue
  [ -f "$D/disclosure.json" ] || continue
  case "$L" in accept|undeclared-gpu|root-interpreter|svc-interpreter|forged-policy-exec) EXP=accept ;; *) EXP=reject ;; esac
  if [ -n "${CCV_CHALLENGES:-}" ]; then
    [ -f "$CCV_CHALLENGES/$L.txt" ] || { echo "== $L: no regulator challenge in $CCV_CHALLENGES, refusing to verify"; continue; }
    CH=$(cat "$CCV_CHALLENGES/$L.txt")
  else
    CH=$(cat "$D/challenge.txt")
    echo "== $L: NO FRESHNESS. The challenge comes from the operator's bundle, so an old quote replays unchanged."
  fi
  # Never silently skip the accelerator root: without CCV_CPU_ONLY=1 a missing token is a failed check.
  GPU=()
  if [ "${CCV_CPU_ONLY:-0}" = 1 ]; then
    GPU=(--cpu-only)
  else
    [ -f "$D/nras-token.json" ] && GPU+=(--nras-token "$D/nras-token.json")
    [ -f "$D/cc-mode.txt" ] && GPU+=(--cc-mode "$D/cc-mode.txt")
  fi
  set +e
  "$PY" "$HERE/verify_completeness.py" --disclosure "$D/disclosure.json" --quote "$D/quote.msg" \
    --signature "$D/quote.sig" --ak-pub "$D/ak.pub.pem" --challenge "$CH" \
    --pcr-values "$D/boot-pcrs.json" --ima-log "$D/ima.bin" --maa-token "$D/maa-token.jwt" \
    --reference-pcrs "$APPROVED/reference-pcrs.json" --platform "$PLATFORM" \
    --declaration "$APPROVED/declaration.json" --baseline "$APPROVED/baseline.json" \
    ${GPU[@]+"${GPU[@]}"} --expect "$EXP" --verbose > "$EV/verify-$L.txt" 2>&1
  set -e
  echo "== $L (expect $EXP): $(tail -1 "$EV/verify-$L.txt")"
  grep -E "^\[FAIL\]" "$EV/verify-$L.txt" || true
  sed -n '/undeclared measurements in the window/,/^$/p' "$EV/verify-$L.txt" | head -8
done
