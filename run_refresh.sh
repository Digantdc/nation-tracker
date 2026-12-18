#!/bin/zsh
# Nation Tracker — weekly refresh: Singapore, then China. Run by the scheduler (README step 7); safe by hand.
# NEVER passes --fresh.
#   ./run_refresh.sh                   refresh SG then CN, retry failed fetchers once, rebuild, write a status file
#   ./run_refresh.sh --lane sg|cn      one lane only
#   ./run_refresh.sh --dry-run         print the plan, run nothing
# Exit status: 0 = every stage ok · 1 = partial (a fetcher or builder still failing after the retry pass, a raw file
# restored, or fetchers skipped because their host is blocking us; every tab keeps its last good data) · 2 = already running ·
# 3 = no network (checked up front, so an offline Mac does not spend hours retrying).
# Why a wrapper: run_all.sh always exits 0 and only prints "FAIL" per stage, so a scheduler cannot see a failed
# fetcher. This reads those lines, retries just the failed fetchers once after a pause (the data.gov.sg download
# host allows ~5 requests/min), rebuilds the lane, and turns what is left into the exit status.
# Degraded fetches: some fetchers swallow an upstream outage and still write a thin payload (an API answering 502
# made one China fetcher save 8 of 38 indicators and report ok). The wrapper clones each lane's raw JSON files before
# the pass; a file that comes back under NT_SHRINK_PCT (80) % of its old size, or with under NT_LEAF_PCT (97) % of its
# old non-null values (pipeline/raw_guard.py), counts as failed, is retried with the rest, and if it is still thin the
# previous copy is put back and the tabs are rebuilt from it. A smaller shrink (over 0.2 %, NT_SOFT_PCT 99.8) only earns
# the fetcher a retry: partial page failures usually heal on the second try (the retry re-requests only what failed).
# data.gov.sg: its datastore API answers bots with a Cloudflare bot challenge, so the ~24 fetchers that read data.gov.sg
# datasets (dgs_fetchers below) take them from the official download flow on the api-open host instead (initiate-download /
# poll-download -> CSV; pipeline/dgs_open.py: at most 3 requests a minute, one cache per dataset). They run like any other
# fetcher. That client stops by itself when the portal says stop (HTTP 429 twice, or a bot challenge) and writes a cool-down
# (python3 pipeline/dgs_open.py status). While it lasts the wrapper skips exactly those fetchers, runs everything else and
# reports the skips; a stop in the middle of a pass moves the data.gov.sg fetchers that failed on it to the skipped list (no
# retry: nothing is sent during a cool-down). It never tries to get past a challenge.
# Hosts that now want credentials: a host answering HTTP 401 wants an account, key or token this pipeline does not have (OneMap's
# search API since 2026-11-28, read by geo_roads). common.fetch raises HostBlocked at once (no retry) and the fetcher's last line
# reads "HostBlocked: ..."; the wrapper reports that fetcher as skipped (host blocking), sends no retry (it would get the same
# answer and only cost the wait) and leaves its last good output in place. Getting credentials is the owner's call.
# Env overrides (tests): NT_RUN_ALL (script to call), NT_RETRY_WAIT (seconds), NT_DGS_BLOCKED (auto|yes|no; auto = read the
# download client's cool-down, no network), NT_SHRINK_PCT, NT_LEAF_PCT, NT_SOFT_PCT (percent), NT_CURL (curl binary),
# NT_SKIP_NET_CHECK (1 = skip the reachability check).
set -u
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1
RUN_ALL="${NT_RUN_ALL:-$DIR/run_all.sh}"
RETRY_WAIT="${NT_RETRY_WAIT:-300}"
DGS_BLOCKED="${NT_DGS_BLOCKED:-auto}"
SHRINK_PCT="${NT_SHRINK_PCT:-80}"
LEAF_PCT="${NT_LEAF_PCT:-97}"
SOFT_PCT="${NT_SOFT_PCT:-99.8}"
CURL="${NT_CURL:-/usr/bin/curl}"
UA='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36'
LANES=(sg cn); DRY=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY=1; shift;;
    --lane) [[ "${2:-}" == sg || "${2:-}" == cn ]] || { echo "--lane takes sg or cn"; exit 64; }; LANES=("$2"); shift 2;;
    *) echo "usage: run_refresh.sh [--dry-run] [--lane sg|cn]"; exit 64;;
  esac
done
mkdir -p "$DIR/logs"
STATUS="$DIR/logs/refresh_last.json"
stamp() { date '+%Y-%m-%d %H:%M:%S'; }

if [[ $DRY -eq 1 ]]; then
  for lane in "${LANES[@]}"; do
    a=(); [[ "$lane" == "cn" ]] && a=(--country cn)
    note=""; [[ "$lane" == "sg" ]] && note="   (while the data.gov.sg download client is in a cool-down after a 429 or bot challenge, the fetchers that need it are skipped and the rest run one by one)"
    echo "[$lane] ${RUN_ALL:t} ${a[*]}${note}"
    echo "[$lane] then: raw files below ${SHRINK_PCT}% of their old size (or ${LEAF_PCT}% of their old values) count as failed; if any fetcher FAILed: wait ${RETRY_WAIT}s, ${RUN_ALL:t} ${a[*]} --only <name> --fetch-only (each); still-thin raw files are restored; ${RUN_ALL:t} ${a[*]} --build-only"
  done
  echo "status file: logs/refresh_last.json"
  exit 0
fi

# one refresh at a time (a stale lock whose pid is gone is cleared)
LOCK="$DIR/logs/.refresh.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  old="$(cat "$LOCK/pid" 2>/dev/null)"
  if [[ -n "$old" ]] && kill -0 "$old" 2>/dev/null; then
    echo "[$(stamp)] refresh already running (pid $old) — skipping"; exit 2
  fi
  rm -rf "$LOCK"; mkdir "$LOCK" 2>/dev/null || exit 2
fi
echo $$ > "$LOCK/pid"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/ntrefresh.XXXXXX")"
trap 'rm -rf "$LOCK" "$TMP"' EXIT
/usr/bin/caffeinate -i -w $$ >/dev/null 2>&1 &     # no idle sleep mid-run; exits with this script
command -v python3 >/dev/null || echo "[$(stamp)] WARNING: python3 not on PATH — the thin-raw-file guard is off"

# failed stages in a run_all.sh transcript, one "<S|B> <name>" per line (S = source, B = builder)
failed_stages() {
  awk '/^=== SOURCES ===/ {s="S"} /^=== BUILDERS ===/ {s="B"} /^=== FRESHNESS ===/ {s=""} $1=="▸" && $3=="FAIL" {print s, $2}' "$1"
}
# failed sources whose lines under the FAIL (run_all.sh prints the log's last 3 lines there) say "HostBlocked:" — the host
# answered HTTP 401 and wants credentials (common.HostBlocked) — one name per line
host_blocked_stages() {
  awk '/^=== SOURCES ===/ {s=1} /^=== BUILDERS ===/ || /^=== FRESHNESS ===/ {s=0}
       s && $1=="▸" {cur = ($3=="FAIL") ? $2 : ""; next}
       s && cur != "" && /HostBlocked:/ {print cur; cur=""}' "$1" | sort -u
}
# run_all.sh with the per-call freshness table dropped from the log (it prints one on every call)
quiet_run() { "$RUN_ALL" "$@" 2>&1 | awk '/^=== FRESHNESS ===/ {skip=1} !skip'; }
# SG fetchers that call the data.gov.sg datastore API
dgs_fetchers() {
  grep -lE 'dgs_datastore|datastore_retry|datastore_search|DGS_V1' "$DIR"/pipeline/sources/*.py 2>/dev/null | sed -E 's#.*/##; s#\.py$##'
}
dgs_blocked() {   # true while the data.gov.sg download client is in a cool-down (HTTP 429 twice or a bot challenge); reads a state file, sends nothing
  case "$DGS_BLOCKED" in yes) return 0;; no) return 1;; esac
  [[ -f "$DIR/pipeline/dgs_open.py" ]] && python3 "$DIR/pipeline/dgs_open.py" blocked 2>/dev/null
}
net_ok() {        # any HTTP answer (even a 403) from one of two hosts means the network is up (curl exit 0)
  [[ "${NT_SKIP_NET_CHECK:-0}" == 1 ]] && return 0
  local h; for h in https://tablebuilder.singstat.gov.sg/ https://www.gov.cn/; do
    "$CURL" -s -o /dev/null --max-time 20 -A "$UA" "$h" && return 0
  done
  return 1
}
# --- raw-file guard -------------------------------------------------------------------------------------------
raw_dir() { [[ "$1" == "cn" ]] && print -r -- "$DIR/data/cn/raw" || print -r -- "$DIR/data/raw"; }
snap_raw() {      # clone the lane's raw JSON files (top level only); APFS clones are instant and free
  local d s; d="$(raw_dir "$1")"; s="$TMP/$1.raw0"; mkdir -p "$s"
  cp -c "$d"/*.json "$s"/ 2>/dev/null || cp "$d"/*.json "$s"/ 2>/dev/null
  return 0
}
shrunk_slugs() {  # shrunk_slugs <lane> [soft]: raw files thinner than their pre-run copy (rules: pipeline/raw_guard.py)
  if [[ "${2:-}" == soft ]]; then
    python3 "$DIR/pipeline/raw_guard.py" "$TMP/$1.raw0" "$(raw_dir "$1")" "$SOFT_PCT" "$SOFT_PCT" 2>/dev/null
  else
    python3 "$DIR/pipeline/raw_guard.py" "$TMP/$1.raw0" "$(raw_dir "$1")" "$SHRINK_PCT" "$LEAF_PCT" 2>/dev/null
  fi
  return 0
}
fetcher_for() {   # fetcher_for <lane> <raw slug>: the longest fetcher name that is a prefix of the slug
  local sd best="" f b; sd="$DIR/pipeline/sources"; [[ "$1" == "cn" ]] && sd="$DIR/pipeline/cn/sources"
  for f in "$sd"/*.py(N); do b="${f:t:r}"; [[ "$2" == "$b"* && ${#b} -gt ${#best} ]] && best="$b"; done
  print -r -- "$best"
}

refresh_lane() {   # refresh_lane <sg|cn>  -> sets FAILED_<lane>, SKIPPED_<lane>, RESTORED_<lane> (space-separated names)
  local lane="$1" out="$TMP/$1.out" rc=0 n f b s clash
  local -a args skipped src_fail bld_fail still thin restored
  args=(); [[ "$lane" == "cn" ]] && args=(--country cn)
  skipped=(); still=(); restored=(); : > "$out"
  snap_raw "$lane"
  if [[ "$lane" == "sg" ]] && dgs_blocked; then
    skipped=( ${(f)"$(dgs_fetchers)"} )
    echo; echo "[$(stamp)] sg: the data.gov.sg download client is in a cool-down (HTTP 429 twice or a bot challenge; see: python3 pipeline/dgs_open.py status). Not bypassing it: skipping the ${#skipped} fetcher(s) that need it (${skipped[*]})."
    echo "[$(stamp)] ===== sg: remaining fetchers one by one (no --fresh) ====="
    for f in "$DIR"/pipeline/sources/*.py; do
      b="${f:t:r}"
      (( ${skipped[(Ie)$b]} )) && continue
      # run_all.sh --only matches by substring, so a name inside a blocked fetcher's name would drag it in
      clash=""; for n in "${skipped[@]}"; do [[ "$n" != "$b" && "$n" == *"$b"* ]] && clash="$n"; done
      if [[ -n "$clash" ]]; then
        echo "[$(stamp)] sg: $b also matches blocked fetcher $clash by name — skipped too"; skipped+=("$b"); continue
      fi
      quiet_run "${args[@]}" --only "$b" --fetch-only | tee -a "$out"
    done
    echo; echo "[$(stamp)] sg: building every tab from the raw data on disk"
    quiet_run "${args[@]}" --build-only | tee -a "$out"
  else
    echo; echo "[$(stamp)] ===== $lane: full pass (no --fresh) ====="
    "$RUN_ALL" "${args[@]}" 2>&1 | tee "$out"; rc=${pipestatus[1]}
  fi
  src_fail=( ${(f)"$(failed_stages "$out" | awk '$1=="S" {print $2}')"} )
  bld_fail=( ${(f)"$(failed_stages "$out" | awk '$1=="B" {print $2}')"} )
  [[ $rc -ne 0 ]] && bld_fail+=("run_all(rc=$rc)")
  # a fetcher that "succeeded" but left a thin raw file is treated as failed
  thin=( ${(f)"$(shrunk_slugs "$lane")"} )
  for s in "${thin[@]}"; do
    n="$(fetcher_for "$lane" "$s")"
    echo "[$(stamp)] $lane: raw/$s.json came back thin (under ${SHRINK_PCT}% of its old size or ${LEAF_PCT}% of its old values)${n:+ — fetcher $n}"
    [[ -n "$n" ]] && (( ! ${src_fail[(Ie)$n]} )) && (( ! ${skipped[(Ie)$n]} )) && src_fail+=("$n")
  done
  for s in ${(f)"$(shrunk_slugs "$lane" soft)"}; do          # any shrink: one retry (partial page failures often heal)
    (( ${thin[(Ie)$s]} )) && continue
    n="$(fetcher_for "$lane" "$s")"
    echo "[$(stamp)] $lane: raw/$s.json shrank slightly${n:+ — fetcher $n will be retried}"
    [[ -n "$n" ]] && (( ! ${src_fail[(Ie)$n]} )) && (( ! ${skipped[(Ie)$n]} )) && src_fail+=("$n")
  done
  # the download client stopped itself mid-pass (HTTP 429 twice / bot challenge): the data.gov.sg fetchers that failed on it are
  # reported as skipped, not retried (a retry sends nothing during the cool-down and only costs the wait)
  if [[ "$lane" == "sg" ]] && (( ${#src_fail} && ! ${#skipped} )) && dgs_blocked; then
    local -a dgs_now keep; dgs_now=( ${(f)"$(dgs_fetchers)"} ); keep=()
    for n in "${src_fail[@]}"; do
      if (( ${dgs_now[(Ie)$n]} )); then skipped+=("$n"); else keep+=("$n"); fi
    done
    src_fail=("${keep[@]}")
    (( ${#skipped} )) && echo "[$(stamp)] sg: the data.gov.sg download client stopped during the pass; not retrying: ${skipped[*]}"
  fi
  # a fetcher whose host now answers HTTP 401 (it wants credentials this pipeline does not have; the fetcher's last line says
  # "HostBlocked: ...") is reported as skipped (host blocking), not retried: a retry gets the same answer and costs the wait
  if (( ${#src_fail} )); then
    local -a blocked rest moved; blocked=( ${(f)"$(host_blocked_stages "$out")"} ); rest=(); moved=()
    for n in "${src_fail[@]}"; do
      if (( ${blocked[(Ie)$n]} )); then moved+=("$n"); else rest+=("$n"); fi
    done
    src_fail=("${rest[@]}"); skipped+=("${moved[@]}")
    (( ${#moved} )) && echo "[$(stamp)] $lane: host refused the request (HTTP 401: it wants credentials this pipeline does not have); not retrying, last good output kept: ${moved[*]}"
  fi
  local rebuild=0
  if (( ${#src_fail} )); then
    echo; echo "[$(stamp)] $lane: ${#src_fail} fetcher(s) failed or came back thin: ${src_fail[*]} — retrying once after ${RETRY_WAIT}s"
    sleep "$RETRY_WAIT"
    for n in "${src_fail[@]}"; do
      quiet_run "${args[@]}" --only "$n" --fetch-only | tee "$TMP/$lane.retry.out"
      [[ -n "$(failed_stages "$TMP/$lane.retry.out")" ]] && still+=("$n")
    done
    src_fail=("${still[@]}"); rebuild=1
  fi
  # still-thin raw files go back to their previous copy (the tab keeps its last good data)
  thin=( ${(f)"$(shrunk_slugs "$lane")"} )
  for s in "${thin[@]}"; do
    cp -p "$TMP/$lane.raw0/$s.json" "$(raw_dir "$lane")/$s.json" && restored+=("$s")
    echo "[$(stamp)] $lane: raw/$s.json still thin after the retry — previous copy restored"
  done
  (( ${#restored} )) && rebuild=1
  if (( rebuild )); then
    echo; echo "[$(stamp)] $lane: rebuilding every tab from the raw data on disk"
    quiet_run "${args[@]}" --build-only | tee "$out.build"
    bld_fail=( ${(f)"$(failed_stages "$out.build" | awk '$1=="B" {print $2}')"} )
  fi
  typeset -g "FAILED_${lane}=${src_fail[*]} ${bld_fail[*]}"
  typeset -g "SKIPPED_${lane}=${skipped[*]}"
  typeset -g "RESTORED_${lane}=${restored[*]}"
}

trim() { local s="$1"; s="${s#"${s%%[![:space:]]*}"}"; print -r -- "${s%"${s##*[![:space:]]}"}"; }
T0="$(stamp)"
if ! net_ok; then
  echo "[$(stamp)] no network (could not reach the Singapore or China statistics hosts) — nothing refreshed"
  printf '{"started":"%s","finished":"%s","ok":false,"error":"network unreachable"}\n' "$T0" "$(stamp)" > "$STATUS"
  exit 3
fi
FAILED_sg=""; FAILED_cn=""; SKIPPED_sg=""; SKIPPED_cn=""; RESTORED_sg=""; RESTORED_cn=""
for lane in "${LANES[@]}"; do refresh_lane "$lane"; done      # a failed SG lane never stops CN
FAILED_sg="$(trim "$FAILED_sg")"; FAILED_cn="$(trim "$FAILED_cn")"
SKIPPED_sg="$(trim "$SKIPPED_sg")"; SKIPPED_cn="$(trim "$SKIPPED_cn")"
RESTORED_sg="$(trim "$RESTORED_sg")"; RESTORED_cn="$(trim "$RESTORED_cn")"
OK=true; [[ -n "$FAILED_sg$FAILED_cn$SKIPPED_sg$SKIPPED_cn$RESTORED_sg$RESTORED_cn" ]] && OK=false
printf '{"started":"%s","finished":"%s","ok":%s,"sg_failed":"%s","cn_failed":"%s","sg_skipped":"%s","cn_skipped":"%s","sg_restored":"%s","cn_restored":"%s"}\n' \
  "$T0" "$(stamp)" "$OK" "$FAILED_sg" "$FAILED_cn" "$SKIPPED_sg" "$SKIPPED_cn" "$RESTORED_sg" "$RESTORED_cn" > "$STATUS"
echo; echo "[$(stamp)] REFRESH $([[ "$OK" == true ]] && echo OK || echo PARTIAL) — failed: sg [$FAILED_sg] cn [$FAILED_cn] · skipped (host blocking): sg [$SKIPPED_sg] cn [$SKIPPED_cn] · raw restored: sg [$RESTORED_sg] cn [$RESTORED_cn] · status file logs/refresh_last.json"
[[ "$OK" == true ]]
