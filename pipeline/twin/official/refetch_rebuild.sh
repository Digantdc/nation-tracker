#!/bin/sh
# Re-fetch the raw files a rebuild needs (they were purged after the first build), rebuild the dependent steps, purge again.
cd "$(dirname "$0")/../../.." || exit 1
export NT_DGS_MIN_INTERVAL=40
python3 pipeline/twin/official/fetch.py mp2025_parks sla_national_map_polygon mp2025_waterbody word_markings arrow_markings || { echo "fetch FAILED rc=$?"; exit 2; }
for step in nature water markings; do python3 pipeline/twin/etl_official.py build "$step" || echo "build $step FAILED rc=$?"; done
python3 pipeline/twin/etl_official.py purge
echo "refetch done"
