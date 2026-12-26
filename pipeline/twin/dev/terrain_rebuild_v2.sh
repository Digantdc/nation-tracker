#!/usr/bin/env bash
# terrain_rebuild_v2.sh - rebuild the terrain grid (bare-earth estimate v2, variant cop_full_c5) from the raw Copernicus tiles.
# Usage: bash pipeline/twin/dev/terrain_rebuild_v2.sh [output folder]     (default data/twin/terrain/rebuild_v2; about 1 min, peak near 3 GB)
# Never writes the served files. Exit 0 = heights.bin equals both the md5 recorded below and the served file; 1 = built, but it differs from one of them;
# 2 = a step failed. Recorded md5 = the 2026-12-27 recipe: land mask = SLA outline + OpenStreetMap coastline (the default of build_terrain.py, no flag)
# and the wider Tuas Port Phase 2 and Tekong polder boxes in the truth file (2026-12-27). The grid put in place on 2026-12-27 01:18 (c71fef7f2819643ad2ce72cddeb3b512) is older than that.
# A different md5 is expected once an input has been rebuilt: data/twin/{bld,nature,roads,utilities}, data/geo or the truth file.
# Raw tiles missing? Run step 1 once without --offline (44 MB, keyless). Decision and rollback: docs/twin/TERRAIN_SOURCES.md section 8.
set -u
cd "$(dirname "${BASH_SOURCE[0]}")/../../.." || exit 2
OUT=${1:-data/twin/terrain/rebuild_v2}
EXPECTED=9989ef1e2c1441a57f90e4a2bb126411
SERVED=data/twin/terrain
C=data/twin/terrain/candidates/copdem_glo30
mkdir -p "$OUT" || exit 2
if [ "$OUT" -ef "$SERVED" ]; then echo "refused: the output folder is the served folder"; exit 2; fi
rm -f "$OUT/heights.bin" "$OUT/heights_surface.bin" "$OUT/terrain.json"

# 1. raw tiles -> float32 surface on the twin grid (sha256 of each tile checked against downloads.json)
data/twin/raw/.venv_terrain/bin/python -I pipeline/twin/dev/terrain_fetch_copdem_glo30.py --offline || exit 2

# 2. surface -> bare-earth estimate v2
python3 -I pipeline/twin/build_terrain.py \
  --surface-npy "$C/heights_f32.npy" --source-meta "$C/meta.json" --source-years 2011-2015 \
  --canopy-m 5 --pit-fill --platform-floor state/twin/TERRAIN_TRUTH_2026-12-26.json --water-flatten \
  --variant-name cop_full_c5 --out "$OUT" || exit 2

# 3. compare
md5of() { python3 -I -c 'import hashlib,sys; print(hashlib.md5(open(sys.argv[1],"rb").read()).hexdigest())' "$1"; }
new=$(md5of "$OUT/heights.bin"); served=none; [ -s "$SERVED/heights.bin" ] && served=$(md5of "$SERVED/heights.bin")
echo "rebuilt  $new"; echo "served   $served"; echo "recorded $EXPECTED"
if [ "$new" = "$EXPECTED" ] && [ "$new" = "$served" ]; then echo "OK: identical"; exit 0; fi
if [ "$new" = "$EXPECTED" ]; then echo "SERVED FILE DIFFERS: the rebuild matches the recorded md5, the served grid is another build"; exit 1; fi
echo "DIFFERENT from the recorded md5: see the note at the top of this script"; exit 1
