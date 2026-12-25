#!/bin/sh
# Lane E2: wait for the data.gov.sg cool-down to end (pipeline/dgs_open.py blocked → exit 0 while blocked), then fetch the
# remaining datasets at a gentler 40-s spacing and build the steps that need them. Detached (nohup); log = logs/twin_official_resume.log.
cd "$(dirname "$0")/../../.." || exit 1
export NT_DGS_MIN_INTERVAL=40
while python3 pipeline/dgs_open.py blocked >/dev/null 2>&1; do
  echo "$(date '+%H:%M:%S') cool-down active: $(python3 pipeline/dgs_open.py status)"; sleep 300
done
echo "$(date '+%H:%M:%S') cool-down over — fetching the rest at 40 s spacing"
python3 pipeline/twin/official/fetch.py "$@"
rc=$?
echo "$(date '+%H:%M:%S') fetch rc=$rc"
for step in transport nature water markings pois; do
  echo "$(date '+%H:%M:%S') == build $step"; python3 pipeline/twin/etl_official.py build "$step" || echo "build $step FAILED rc=$?"
done
python3 pipeline/twin/etl_official.py purge
echo "$(date '+%H:%M:%S') resume done"
