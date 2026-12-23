#!/bin/zsh
# Singapore Nation Tracker — full refresh. Resumable: every stage checkpoints, and a
# failed stage never blocks the rest (the tab it feeds just keeps its last good JSON).
#   ./run_all.sh                 fetch everything, then build every tab
#   ./run_all.sh --build-only    skip fetching, rebuild web/data from data/raw
#   ./run_all.sh --only pnl      run one builder (or one source file) by name
#   ./run_all.sh --country cn    China's lane (pipeline/cn); --country world = the 30-country lane (pipeline/world)
#   ./run_all.sh --fresh         ignore the 24h HTTP cache
set -u
PY="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3"
DIR="$(cd "$(dirname "$0")" && pwd)"
LOG="$DIR/logs/run_$(date +%Y%m%d_%H%M).log"
ONLY=""; BUILD_ONLY=0; FETCH_ONLY=0; COUNTRY="sg"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --country) COUNTRY="$2"; shift 2;;
    --only) ONLY="$2"; shift 2;;
    --build-only) BUILD_ONLY=1; shift;;
    --fetch-only) FETCH_ONLY=1; shift;;
    --fresh) export SGNT_TTL=0; shift;;
    *) shift;;
  esac
done

run_stage() {  # run_stage <label> <script>
  local label="$1" script="$2" t0=$SECONDS
  printf "\n▸ %-28s " "$label"
  if "$PY" "$script" >> "$LOG" 2>&1; then
    printf "ok  (%ss)\n" "$((SECONDS-t0))"
  else
    printf "FAIL — see %s\n" "${LOG##*/}"
    tail -3 "$LOG" | sed 's/^/    /'
  fi
}

# a second country keeps its own source / build folders and data trees (pipeline/common.py reads the env)
export SGNT_COUNTRY="$COUNTRY"
if [[ "$COUNTRY" == "sg" ]]; then SRC_DIR="$DIR/pipeline/sources"; BLD_DIR="$DIR/pipeline/build"; WEB_SUB="";
else SRC_DIR="$DIR/pipeline/$COUNTRY/sources"; BLD_DIR="$DIR/pipeline/$COUNTRY/build"; WEB_SUB="/$COUNTRY"; LOG="$DIR/logs/run_${COUNTRY}_$(date +%Y%m%d_%H%M).log"; fi
echo "Nation Tracker [$COUNTRY] — $(date '+%Y-%m-%d %H:%M') SGT"
echo "log: $LOG"

if [[ $BUILD_ONLY -eq 0 ]]; then
  echo "\n=== SOURCES ==="
  for f in "$SRC_DIR"/*.py; do
    [[ -e "$f" ]] || continue
    b="${f:t:r}"
    [[ -n "$ONLY" && "$b" != *"$ONLY"* ]] && continue
    run_stage "$b" "$f"
  done
fi

if [[ $FETCH_ONLY -eq 0 ]]; then
  echo "\n=== BUILDERS ==="
  # _basis.json (prices, population, GDP) is read by other builders, so it goes first: on 2026-12-19 it was rebuilt after the
  # China debt page had already read an empty one, and every "% of GDP" on that page was blank for a week
  typeset -aU builders; builders=("$BLD_DIR"/build_basis.py(N) "$BLD_DIR"/*.py(N))
  for f in "${builders[@]}"; do
    [[ -e "$f" ]] || continue
    b="${f:t:r}"
    [[ "$b" == _* ]] && continue
    [[ -n "$ONLY" && "$b" != *"$ONLY"* ]] && continue
    run_stage "$b" "$f"
  done
fi

echo "\n=== FRESHNESS ==="
SGNT_DIR="$DIR" SGNT_WEB_SUB="$WEB_SUB" "$PY" - <<'EOF'
import os, json
web = os.path.join(os.environ["SGNT_DIR"], "web", "data") + os.environ.get("SGNT_WEB_SUB", "")
if os.path.isdir(web):
    rows = []
    for f in sorted(os.listdir(web)):
        if not f.endswith(".json") or f.startswith("_"): continue
        p = os.path.join(web, f)
        try:
            m = json.load(open(p)).get("meta", {})
            rows.append((f[:-5], str(m.get("generated",""))[:16].replace("T"," "),
                         len(m.get("sources", [])), f"{os.path.getsize(p)/1024:.0f}K"))
        except Exception: rows.append((f[:-5], "unreadable", 0, ""))
    w = max([len(r[0]) for r in rows] + [4])
    print(f"  {'tab'.ljust(w)}  built             src  size")
    for r in rows: print(f"  {r[0].ljust(w)}  {r[1]:<16}  {r[2]:>3}  {r[3]:>5}")
EOF
echo "\nServe:  ./serve.sh 8800   →   http://localhost:8800"
