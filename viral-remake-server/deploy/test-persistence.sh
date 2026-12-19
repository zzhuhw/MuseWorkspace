#!/bin/sh
# End-to-end persistence test on a scratch port/state:
#   submit -> done -> kill -9 -> restart -> status recovered -> download
#   submit -> rendering -> kill -9 -> restart -> re-queued -> done -> download
# Usage: deploy/test-persistence.sh [port]   (default 18765)
set -eu
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
PORT="${1:-18765}"; BASE="http://127.0.0.1:$PORT"
WORK="$ROOT/data/persistence-test"
export VR_STATE_FILE="$WORK/jobs.json" VR_OUTPUT_DIR="$WORK/output" HOST=127.0.0.1 PORT
rm -rf "$WORK"; mkdir -p "$WORK/output"
PID=""
start() { /usr/bin/python3 server.py >"$WORK/server-$1.log" 2>&1 & PID=$!;
  for i in $(seq 1 30); do curl -fsS -m 2 "$BASE/healthz" >/dev/null 2>&1 && return 0; sleep 0.5; done
  echo "FAIL: server did not start"; cat "$WORK/server-$1.log"; exit 1; }
kill9() { kill -9 "$PID" 2>/dev/null || true; wait "$PID" 2>/dev/null || true; sleep 0.5; }
submit() { curl -fsS -X POST "$BASE/api/jobs" -H 'Content-Type: application/json' \
  -d "{\"topic\":\"$1\",\"reference\":\"钩子痛点转折证据行动\",\"template\":\"neon\",\"tts\":false,\"carousel\":false,\"avatar\":false,\"rewrite\":false}" \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])'; }
status() { curl -fsS "$BASE/api/jobs/$1" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])'; }
wait_done() { for i in $(seq 1 120); do S=$(status "$1"); [ "$S" = done ] && return 0;
    [ "$S" = failed ] && { echo "FAIL: job $1 failed"; curl -s "$BASE/api/jobs/$1"; exit 1; }; sleep 2; done
  echo "FAIL: job $1 not done in 240s (last=$S)"; exit 1; }
download_check() { curl -fsS -o "$WORK/dl-$1.mp4" "$BASE/output/$1/final.mp4"
  A=$(sha256sum "$WORK/dl-$1.mp4" | cut -d' ' -f1); B=$(sha256sum "$WORK/output/$1/final.mp4" | cut -d' ' -f1)
  [ "$A" = "$B" ] || { echo "FAIL: download hash mismatch $1"; exit 1; }
  echo "download ok $1 $(stat -c%s "$WORK/dl-$1.mp4") bytes sha256=$A"; }
trap 'kill9' EXIT INT TERM

start 1; echo "health1: $(curl -s $BASE/healthz)"
J1=$(submit "持久化测试一"); echo "job1=$J1"; wait_done "$J1"; echo "job1 done"
kill9; echo "killed -9 (simulated crash)"
start 2; echo "health2: $(curl -s $BASE/healthz)"
[ "$(status "$J1")" = done ] || { echo "FAIL: job1 not recovered as done"; exit 1; }
echo "job1 status recovered: done"; download_check "$J1"

J2=$(submit "持久化测试二"); echo "job2=$J2"
for i in $(seq 1 30); do [ "$(status "$J2")" = rendering ] && break; sleep 0.5; done
echo "job2 status before kill: $(status "$J2")"; kill9
start 3; echo "health3: $(curl -s $BASE/healthz)"
wait_done "$J2"; echo "job2 recovered + re-rendered: done"; download_check "$J2"
curl -s "$BASE/api/jobs/$J2" | python3 -c 'import json,sys; j=json.load(sys.stdin); print("job2 notes:", j.get("notes"))'
kill9; trap - EXIT INT TERM
echo "PASS persistence test (state=$VR_STATE_FILE)"
