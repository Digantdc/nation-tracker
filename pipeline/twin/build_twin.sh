#!/bin/bash
# build_twin.sh — Singapore 3D twin, OSM lane (E1): download → etl_osm.py → build_terrain.py → build_tiles.py
#
#   ./pipeline/twin/build_twin.sh                  download if the extract is older than 7 days, then ETL + terrain + tiles
#   ./pipeline/twin/build_twin.sh --build-only     skip the download (use the extract on disk as is)
#   ./pipeline/twin/build_twin.sh --force          re-download even if fresh and rebuild everything
#   ./pipeline/twin/build_twin.sh --source bbbike  fallback extract (BBBike Singapore polygon: no Tekong / southern islands)
#   ./pipeline/twin/build_twin.sh --terrain        rebuild terrain v2 (Copernicus GLO-30) beside the served grid, with an md5 check; see TERRAIN
#   ./pipeline/twin/build_twin.sh --terrain-legacy old AWS-tile (SRTM) terrain: OVERWRITES the served v2 grid
#
# TERRAIN: --terrain runs pipeline/twin/dev/terrain_rebuild_v2.sh (raw tiles on disk, no download) into data/twin/terrain/rebuild_v2/. A served grid
# is never replaced by it: copy the three files over by hand to adopt a new build. With no served grid the step runs by itself and installs its result.
#
# Default source = Geofabrik malaysia-singapore-brunei (≈255 MB, daily); etl_osm.py bbox-filters it to the twin grid.
# Idempotent: every step records itself in data/twin/raw/_checkpoint.json {step: {ok, at, seconds, md5?}} and is skipped
# when its inputs are unchanged (same extract md5). Logs: logs/twin_build_<UTC stamp>.log (this script tees into it).
# Run detached for real runs:  nohup ./pipeline/twin/build_twin.sh > /dev/null 2>&1 &   then poll the log / checkpoint.
set -u
cd "$(dirname "$0")/../.." || exit 1
ROOT="$(pwd)"
RAW="$ROOT/data/twin/raw"
CKPT="$RAW/_checkpoint.json"
MAX_AGE_DAYS=7
STAMP="$(date -u +%Y%m%d_%H%M%S)"
mkdir -p "$RAW" "$ROOT/logs"
LOG="$ROOT/logs/twin_build_${STAMP}.log"
exec > >(tee -a "$LOG") 2>&1

BUILD_ONLY=0; FORCE=0; SOURCE=geofabrik; TERRAIN=0; TERRAIN_LEGACY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --build-only) BUILD_ONLY=1 ;;
    --force) FORCE=1 ;;
    --terrain) TERRAIN=1 ;;
    --terrain-legacy) TERRAIN_LEGACY=1 ;;
    --source) shift; SOURCE="${1:-geofabrik}" ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "unknown flag $1"; exit 2 ;;
  esac
  shift
done
case "$SOURCE" in
  geofabrik) PBF="$RAW/msb.osm.pbf"; URL="https://download.geofabrik.de/asia/malaysia-singapore-brunei-latest.osm.pbf" ;;
  bbbike)    PBF="$RAW/sg.osm.pbf";  URL="https://download.bbbike.org/osm/bbbike/Singapore/Singapore.osm.pbf" ;;
  *) echo "unknown --source $SOURCE (geofabrik|bbbike)"; exit 2 ;;
esac

ckpt_set() {  # step ok seconds extra_json
  python3 - "$CKPT" "$1" "$2" "$3" "${4:-{\}}" <<'PY'
import json, sys, time, os
p, step, ok, secs, extra = sys.argv[1:6]
d = json.load(open(p)) if os.path.exists(p) else {}
d[step] = {"ok": ok == "1", "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seconds": float(secs), **json.loads(extra)}
json.dump(d, open(p, "w"), indent=1)
PY
}
ckpt_get() {  # step key -> value or ""
  python3 - "$CKPT" "$1" "$2" <<'PY'
import json, sys, os
p, step, key = sys.argv[1:4]
d = json.load(open(p)) if os.path.exists(p) else {}
v = d.get(step, {}).get(key, "")
print(v if v is not None else "")
PY
}
md5_of() { md5 -q "$1" 2>/dev/null || md5sum "$1" | cut -d' ' -f1; }

echo "[build_twin] $(date -u +%FT%TZ) start root=$ROOT source=$SOURCE build_only=$BUILD_ONLY force=$FORCE log=${LOG#$ROOT/}"

# ---------------------------------------------------------------- 1. download (Geofabrik MY-SG-BN extract or BBBike fallback, ODbL)
if [ "$BUILD_ONLY" -eq 0 ]; then
  need=1
  if [ -s "$PBF" ] && [ "$FORCE" -eq 0 ]; then
    age_days=$(( ( $(date +%s) - $(stat -f %m "$PBF" 2>/dev/null || stat -c %Y "$PBF") ) / 86400 ))
    if [ "$age_days" -lt "$MAX_AGE_DAYS" ]; then echo "[build_twin] extract is ${age_days} d old (<$MAX_AGE_DAYS) — download skipped"; need=0; fi
  fi
  if [ "$need" -eq 1 ]; then
    t0=$(date +%s)
    echo "[build_twin] downloading $URL"
    if curl -L --silent --show-error --fail --retry 3 --max-time 1800 -o "$PBF.part" "$URL"; then
      mv "$PBF.part" "$PBF"
      echo "[build_twin] downloaded $(du -h "$PBF" | cut -f1) ($(curl -sI "$URL" | grep -i last-modified | tr -d '\r'))"
      ckpt_set download 1 $(( $(date +%s) - t0 )) "{\"bytes\": $(stat -f %z "$PBF" 2>/dev/null || stat -c %s "$PBF"), \"url\": \"$URL\", \"source\": \"$SOURCE\"}"
    else
      echo "[build_twin] download FAILED — keeping the previous extract if any"; rm -f "$PBF.part"
      ckpt_set download 0 $(( $(date +%s) - t0 )) "{\"url\": \"$URL\"}"
      [ -s "$PBF" ] || exit 3
    fi
  fi
fi
[ -s "$PBF" ] || { echo "[build_twin] no extract at ${PBF#$ROOT/}"; exit 3; }
PBF_MD5="$(md5_of "$PBF")"

# ---------------------------------------------------------------- 2. ETL (skip when the same extract was already parsed)
if [ "$(ckpt_get etl md5)" = "$PBF_MD5" ] && [ "$(ckpt_get etl ok)" = "True" ] && [ -s "$RAW/osm/_meta.json" ] && [ "$FORCE" -eq 0 ]; then
  echo "[build_twin] etl_osm: extract unchanged (md5 $PBF_MD5) — skipped"
else
  t0=$(date +%s)
  if python3 "$ROOT/pipeline/twin/etl_osm.py" --source "$SOURCE" --pbf "$PBF" --out "$RAW/osm"; then
    ckpt_set etl 1 $(( $(date +%s) - t0 )) "{\"md5\": \"$PBF_MD5\", \"source\": \"$SOURCE\"}"
  else
    ckpt_set etl 0 $(( $(date +%s) - t0 )) "{\"md5\": \"$PBF_MD5\"}"; echo "[build_twin] etl_osm FAILED"; exit 4
  fi
fi

# ---------------------------------------------------------------- 2b. terrain (v2 recipe → data/twin/terrain/rebuild_v2; skipped when heights.bin exists)
TER="$ROOT/data/twin/terrain"
if [ "$TERRAIN_LEGACY" -eq 1 ]; then
  echo "[build_twin] WARNING --terrain-legacy: the old AWS-tile (SRTM) build replaces the served terrain in data/twin/terrain"
  t0=$(date +%s)
  if python3 "$ROOT/pipeline/twin/build_terrain.py" --force; then
    ckpt_set terrain 1 $(( $(date +%s) - t0 )) "{\"bytes\": $(stat -f %z "$TER/heights.bin" 2>/dev/null || stat -c %s "$TER/heights.bin"), \"recipe\": \"legacy\"}"
  else
    ckpt_set terrain 0 $(( $(date +%s) - t0 )) "{}"; echo "[build_twin] build_terrain FAILED — tiles get z=0"
  fi
elif [ -s "$TER/heights.bin" ] && [ -s "$TER/terrain.json" ] && [ "$TERRAIN" -eq 0 ]; then
  echo "[build_twin] build_terrain: heights.bin exists — skipped (use --terrain to rebuild)"
else
  t0=$(date +%s); NEWT="$TER/rebuild_v2"
  bash "$ROOT/pipeline/twin/dev/terrain_rebuild_v2.sh" "$NEWT"; rc=$?        # 0 = recorded and served md5, 1 = built but different, else failed
  if [ "$rc" -le 1 ] && [ -s "$NEWT/heights.bin" ] && [ -s "$NEWT/terrain.json" ]; then
    if [ -s "$TER/heights.bin" ] && [ -s "$TER/terrain.json" ]; then
      echo "[build_twin] terrain v2 rebuilt in ${NEWT#$ROOT/} (md5 check exit $rc) — served grid left as it is"
    else
      cp "$NEWT/heights.bin" "$NEWT/heights_surface.bin" "$NEWT/terrain.json" "$TER/" && echo "[build_twin] terrain v2 installed: there was no served grid (md5 check exit $rc)"
    fi
    ckpt_set terrain 1 $(( $(date +%s) - t0 )) "{\"bytes\": $(stat -f %z "$NEWT/heights.bin" 2>/dev/null || stat -c %s "$NEWT/heights.bin"), \"md5\": \"$(md5_of "$NEWT/heights.bin")\", \"recipe\": \"v2\", \"md5_check_exit\": $rc}"
  else
    ckpt_set terrain 0 $(( $(date +%s) - t0 )) "{}"; echo "[build_twin] terrain v2 rebuild FAILED (exit $rc) — a served grid stays as it is; without one tiles get z=0"
  fi
fi

# ---------------------------------------------------------------- 3. tiles (always rebuilt when the ETL ran or outputs are missing)
if [ "$(ckpt_get tiles md5)" = "$PBF_MD5" ] && [ "$(ckpt_get tiles ok)" = "True" ] && [ -s "$ROOT/data/twin/bld/index.json" ] && [ -s "$ROOT/data/twin/roads/graph.json" ] && [ "$FORCE" -eq 0 ]; then
  echo "[build_twin] build_tiles: already built from this extract — skipped (use --force to rebuild)"
else
  t0=$(date +%s)
  if MallocLargeCache=0 python3 "$ROOT/pipeline/twin/build_tiles.py" --raw "$RAW/osm" --out "$ROOT/data/twin"; then
    ckpt_set tiles 1 $(( $(date +%s) - t0 )) "{\"md5\": \"$PBF_MD5\"}"
  else
    ckpt_set tiles 0 $(( $(date +%s) - t0 )) "{\"md5\": \"$PBF_MD5\"}"; echo "[build_twin] build_tiles FAILED"; exit 5
  fi
fi

echo "[build_twin] $(date -u +%FT%TZ) done — manifest: data/twin/manifest.json ; checkpoint: data/twin/raw/_checkpoint.json"
python3 - "$ROOT/data/twin/manifest.json" <<'PY'
import json, sys
m = json.load(open(sys.argv[1]))
print("  osm_date", m.get("osm_date"), "| source", m.get("osm_source_id"), "| extract_bbox", m.get("extract_bbox"), "| terrain", (m.get("terrain") or {}).get("ok"))
print("  bytes per folder:", {k: f"{v/1e6:.1f} MB" for k, v in m.get("bytes", {}).items()})
v = m.get("validation") or {}
print("  validation:", {k: v.get(k) for k in ("files", "features", "bad_coords")}, "errors:", len(v.get("errors", [])))
PY
