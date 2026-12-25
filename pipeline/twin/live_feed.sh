#!/bin/sh
# live_feed.sh — start|stop|status|restart the twin's live-feed daemon (lane L1). No absolute paths: everything is
# resolved from this file's location. Logs: logs/twin_live.log · pid: data/twin/live/.pid · files: data/twin/live/*.json
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
PY=${PYTHON:-python3}
PIDF="$ROOT/data/twin/live/.pid"
LOG="$ROOT/logs/twin_live.log"
NOHUP_LOG="$ROOT/logs/twin_live.nohup.log"

alive() { [ -f "$PIDF" ] && pid=$(cat "$PIDF" 2>/dev/null) && [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; }

start() {
  if alive; then echo "live_feed already running (pid $(cat "$PIDF"))"; return 0; fi
  mkdir -p "$ROOT/data/twin/live" "$ROOT/logs"
  cd "$ROOT" || exit 1
  nohup "$PY" "$HERE/live_feed.py" >>"$NOHUP_LOG" 2>&1 &
  sleep 2
  if alive; then echo "live_feed started (pid $(cat "$PIDF")) — log: logs/twin_live.log"; else echo "live_feed failed to start; see logs/twin_live.nohup.log"; tail -5 "$NOHUP_LOG" 2>/dev/null; return 1; fi
}

stop() {
  if ! alive; then echo "live_feed not running"; rm -f "$PIDF"; return 0; fi
  pid=$(cat "$PIDF"); kill -TERM "$pid" 2>/dev/null
  for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  if kill -0 "$pid" 2>/dev/null; then kill -KILL "$pid" 2>/dev/null; echo "live_feed killed (pid $pid)"; else echo "live_feed stopped (pid $pid)"; fi
  rm -f "$PIDF"
}

status() {
  if alive; then echo "live_feed running (pid $(cat "$PIDF"))"; else echo "live_feed not running"; fi
  if [ -f "$ROOT/data/twin/live/status.json" ]; then
    "$PY" - "$ROOT/data/twin/live/status.json" <<'PY'
import json, sys, datetime
s = json.load(open(sys.argv[1])); now = datetime.datetime.now(datetime.timezone.utc)
print(f"status.json t={s.get('t')} pid={s.get('pid')}")
for name, src in sorted(s.get("sources", {}).items()):
    age = "-"
    if src.get("t"):
        try: age = f"{(now - datetime.datetime.fromisoformat(src['t'])).total_seconds():.0f}s"
        except Exception: pass
    print(f"  {name:10s} ok={str(src.get('ok')):5s} n={str(src.get('n')):6s} age={age:>6s} every={src.get('every_s')}s src={src.get('src') or '-'} err={src.get('err') or '-'}")
PY
  fi
  [ -f "$LOG" ] && { echo "last log lines:"; tail -3 "$LOG"; }
}

case "${1:-}" in
  start) start ;;
  stop) stop ;;
  restart) stop; start ;;
  status) status ;;
  *) echo "usage: $0 start|stop|status|restart"; exit 2 ;;
esac
