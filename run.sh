#!/bin/sh
# Watchdog: keep the live bot running across the five NYSE sessions.
# Usage: COMMIT8=<submitted commit first 8 hex> ./run.sh
# State/log/heartbeat live outside the repo (~/.predicted-week01*).
set -u
cd "$(dirname "$0")"
if [ -z "${COMMIT8:-}" ] && [ ! -f "$HOME/.predicted-week01.commit8" ]; then
  echo "refusing to start: set COMMIT8 or write ~/.predicted-week01.commit8" >&2
  exit 1
fi
backoff=5
while :; do
  echo "$(date -u +%FT%TZ) starting bot (backoff ${backoff}s)"
  python3 bot.py --live
  code=$?
  echo "$(date -u +%FT%TZ) bot exited code=$code; restart in ${backoff}s"
  sleep "$backoff"
  backoff=$((backoff * 2))
  [ "$backoff" -gt 120 ] && backoff=120
done
