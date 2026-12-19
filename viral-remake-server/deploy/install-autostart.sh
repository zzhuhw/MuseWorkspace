#!/bin/sh
# Install autostart, best available mechanism first:
#   1. systemd user unit   (systemctl --user reachable)
#   2. crontab @reboot + per-minute watchdog (crontab present)
#   3. print manual instructions (neither available — e.g. this Muse VM,
#      where PID 1 is systemd but there is no user bus and no crontab;
#      there, run deploy/ensure-running.sh from a Muse cron/hook instead)
# Note: on the Muse VM, ~/.config/systemd and crontabs live outside the
# persistent home snapshot in effect — after a VM replacement, re-run
# this script (files under ~/workspace survive).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
chmod +x "$ROOT/deploy/run-server.sh" "$ROOT/deploy/ensure-running.sh"

if systemctl --user show-environment >/dev/null 2>&1; then
  mkdir -p "$HOME/.config/systemd/user"
  cp "$ROOT/deploy/viral-remake.service" "$HOME/.config/systemd/user/"
  systemctl --user daemon-reload
  systemctl --user enable --now viral-remake.service
  echo "installed: systemd user unit viral-remake.service (enabled + started)"
  systemctl --user --no-pager status viral-remake.service | head -n 5
  exit 0
fi

if command -v crontab >/dev/null 2>&1; then
  LINE1="@reboot $ROOT/deploy/ensure-running.sh"
  LINE2="* * * * * $ROOT/deploy/ensure-running.sh"
  ( crontab -l 2>/dev/null | grep -v "viral-remake/deploy/ensure-running.sh"; \
    echo "$LINE1"; echo "$LINE2" ) | crontab -
  echo "installed: crontab @reboot + per-minute watchdog"
  "$ROOT/deploy/ensure-running.sh" && echo "server up: $(curl -s -m 3 http://127.0.0.1:${PORT:-8765}/healthz)"
  exit 0
fi

echo "no systemd user bus and no crontab on this host; nothing installed."
echo "manual options:"
echo "  start now:        $ROOT/deploy/ensure-running.sh"
echo "  systemd (root):   cp $ROOT/deploy/viral-remake.service /etc/systemd/system/ && systemctl enable --now viral-remake"
echo "  cron (any host):  @reboot $ROOT/deploy/ensure-running.sh"
echo "                    * * * * * $ROOT/deploy/ensure-running.sh"
exit 2
