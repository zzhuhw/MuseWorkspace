#!/bin/sh
# Foreground launcher (systemd/cron/nohup all funnel through here).
# Env: HOST (default 127.0.0.1), PORT (default 8765), VR_TOKEN,
#      VR_STATE_FILE, VR_OUTPUT_DIR.
set -eu
cd "$(dirname "$0")/.."
mkdir -p data output
exec /usr/bin/python3 server.py
