#!/bin/sh
# Idempotent watchdog for hosts without a working systemd user session
# (e.g. this VM: PID 1 is systemd but `systemctl --user` has no bus).
# Safe to run every minute from cron and once at @reboot: exits quietly
# when /healthz answers, otherwise (re)starts the server detached.
# Job state is on disk (data/jobs.json), so a restart loses nothing:
# done jobs stay downloadable, queued/rendering jobs re-queue.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${PORT:-8765}"; HOST="${HOST:-127.0.0.1}"
mkdir -p "$ROOT/data" "$ROOT/output"
exec 9>"$ROOT/data/.ensure.lock"
flock -n 9 || exit 0
if curl -fsS -m 3 "http://$HOST:$PORT/healthz" >/dev/null 2>&1; then
  exit 0
fi
echo "$(date '+%F %T') healthz down on $HOST:$PORT, starting server" >>"$ROOT/data/server.log"
HOST="$HOST" PORT="$PORT" nohup "$ROOT/deploy/run-server.sh" >>"$ROOT/data/server.log" 2>&1 &
echo $! >"$ROOT/data/server.pid"
for i in 1 2 3 4 5 6 7 8 9 10; do
  sleep 1
  curl -fsS -m 3 "http://$HOST:$PORT/healthz" >/dev/null 2>&1 && exit 0
done
echo "$(date '+%F %T') server did not answer healthz within 10s" >>"$ROOT/data/server.log"
exit 1
