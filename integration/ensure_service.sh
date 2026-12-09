#!/usr/bin/env bash
# ensure_service.sh - makes sure the poster-bank service runs on this box with the latest bank. Idempotent.
# Called by INSTA-3 (node 🏦 Start Bank Service) before bank renders. Prints ONE JSON line on stdout.
#   - first run: creates a private Python venv inside the bank folder (pillow, numpy, fonttools) and fetches fonts
#   - starts integration/serve.py on 127.0.0.1:$BANK_PORT if it is not answering, or restarts it when the code
#     changed since it was started (it only ever stops the process it started itself: .serve.pid)
#   - never touches the Poster Studio or anything else on the box
set -u
DIR="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${BANK_PORT:-8776}"
REV="$(git -C "$DIR" rev-parse --short HEAD 2>/dev/null || echo unknown)"
out() { printf '%s\n' "$1"; exit 0; }
health() { curl -s -m 5 "http://127.0.0.1:${PORT}/health" 2>/dev/null; }

if [ ! -x "$DIR/.venv/bin/python" ]; then
  PY="$(command -v python3.12 || command -v python3.11 || command -v python3)"
  [ -n "$PY" ] || out '{"ok":false,"step":"python","error":"no python3 on this box"}'
  "$PY" -m venv "$DIR/.venv" >&2 || out '{"ok":false,"step":"venv"}'
  "$DIR/.venv/bin/pip" install -q --disable-pip-version-check pillow numpy fonttools >&2 \
    || out '{"ok":false,"step":"pip","error":"could not install pillow numpy fonttools"}'
fi
"$DIR/.venv/bin/python" "$DIR/tools/fetch_fonts.py" >/dev/null 2>&1 || echo "font fetch had an error" >&2

RUNNING_REV="$(cat "$DIR/.serve.rev" 2>/dev/null || echo none)"
H="$(health)"
if [ -z "$H" ] || [ "$RUNNING_REV" != "$REV" ]; then
  if [ -f "$DIR/.serve.pid" ]; then kill "$(cat "$DIR/.serve.pid")" 2>/dev/null; sleep 1; fi
  if [ -n "$(health)" ]; then
    out "{\"ok\":false,\"step\":\"port\",\"error\":\"port ${PORT} is answering but not as our process\"}"
  fi
  cd "$DIR" || out '{"ok":false,"step":"cd"}'
  BANK_PORT="$PORT" setsid nohup "$DIR/.venv/bin/python" -m integration.serve > "$DIR/.serve.log" 2>&1 < /dev/null &
  echo $! > "$DIR/.serve.pid"
  echo "$REV" > "$DIR/.serve.rev"
  for _ in $(seq 1 40); do sleep 1; H="$(health)"; [ -n "$H" ] && break; done
  STARTED=true
else
  STARTED=false
fi
[ -n "$H" ] || out "{\"ok\":false,\"step\":\"start\",\"rev\":\"$REV\",\"log\":\"$(tail -c 300 "$DIR/.serve.log" 2>/dev/null | tr '\n"' '  ')\"}"
out "{\"ok\":true,\"rev\":\"$REV\",\"started\":$STARTED,\"health\":$H}"
