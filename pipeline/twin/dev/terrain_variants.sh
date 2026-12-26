#!/usr/bin/env bash
# terrain_variants.sh - build the terrain variants (one at a time, each peaks near 3 GB) into $V/<name>/.
# Usage: [V=output/root] bash pipeline/twin/dev/terrain_variants.sh [name ...]     (no name = all; V defaults to data/twin/terrain/variants2,
# round 1 lives in data/twin/terrain/variants and was built by an older build_terrain.py). Log per variant: <dir>/build.log
# The served files in data/twin/terrain/ are never written. Exit code = number of variants that were refused or failed.
set -u
cd "$(dirname "${BASH_SOURCE[0]}")/../../.." || exit 99
V=${V:-data/twin/terrain/variants2}; C=data/twin/terrain/candidates
COP="--surface-npy $C/copdem_glo30/heights_f32.npy --source-meta $C/copdem_glo30/meta.json --source-years 2011-2015"
GED="--surface-npy $C/gedtm30_v1_2/heights_f32.npy --source-meta $C/gedtm30_v1_2/meta.json --source-years 2006-2015"
FIX="--pit-fill --platform-floor state/twin/TERRAIN_TRUTH_2026-12-26.json --water-flatten"
# "<name> <build_terrain.py flags>" - relative paths only, so plain word splitting is safe
VARIANTS=(
  "cop_raw       $COP --no-bare --pit-fill"
  "cop_fp1       $COP --footprint-dilate 1 --no-forest $FIX"
  "cop_fp1_c5    $COP --footprint-dilate 1 --canopy-m 5 $FIX"
  "cop_fp1_c10   $COP --footprint-dilate 1 --canopy-m 10 $FIX"
  "cop_fp1_c15   $COP --footprint-dilate 1 --canopy-m 15 $FIX"
  "cop_full_nf   $COP --no-forest $FIX"
  "cop_full_c5   $COP --canopy-m 5 $FIX"
  "cop_full_c10  $COP --canopy-m 10 $FIX"
  "cop_full_c15  $COP --canopy-m 15 $FIX"
  "ged_fp1       $GED --footprint-dilate 1 --no-forest $FIX"
)
bad=0
for row in "${VARIANTS[@]}"; do
  read -r -a a <<< "$row"; name=${a[0]}
  if [ $# -gt 0 ]; then case " $* " in *" $name "*) ;; *) continue ;; esac; fi
  d="$V/$name"; mkdir -p "$d"; rm -f "$d/heights.bin" "$d/heights_surface.bin" "$d/terrain.json"
  cmd=(python3 -I pipeline/twin/build_terrain.py "${a[@]:1}" --variant-name "$name" --out "$d")
  { echo "\$ ${cmd[*]}"; "${cmd[@]}"; rc=$?; echo "exit $rc"; } > "$d/build.log" 2>&1
  [ "$rc" -eq 0 ] || bad=$((bad + 1))
  echo "$name: exit $rc, $(grep -c REFUSED "$d/build.log") refused, log $d/build.log"
done
exit "$bad"
