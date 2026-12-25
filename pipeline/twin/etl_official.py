#!/usr/bin/env python3
"""etl_official.py — official Singapore layers (data.gov.sg) → data/twin/* for the 3D twin (lane E2).

  python3 pipeline/twin/etl_official.py fetch [slug ...]       sequential downloads (≤3 req/min shared quota, pipeline/dgs_open.py)
  python3 pipeline/twin/etl_official.py build <step> [...]     rail | signs | markings | pois | transport | nature | water | all
                                                           pois_remerge = official dedupe + OSM merge from the files on disk (no download)
  python3 pipeline/twin/etl_official.py purge                  delete tiled raw downloads (>5 MB) from the dgs_open cache
  python3 pipeline/twin/etl_official.py status                 manifest summary

Outputs (CONTRACT §3.3, §3.6, §3.7 + Additions 2026-12-24): rail/{lines,stations,future}.json · signs/{traffic_signs,signal_aspects,
lampposts,markings}/ + sign_codes.json · pois/{pois,categories}.json · heritage/{sites,conservation_areas}.json · transport/{bus_stops,
mrt_exits,cycling_paths,carparks}.json · nature/{parks,heritage_trees,tree_conservation}.json · utilities/water_official.json ·
official_manifest.json (rewritten after every dataset). Details + licences: pipeline/twin/README_official.md.
"""
from __future__ import annotations
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from official import common as C  # noqa: E402

STEPS = ["rail", "signs", "pois", "transport", "nature", "water", "markings"]


def run(step: str):
    if step == "rail":
        from official import rail; return rail.build()
    if step == "signs":
        from official import signs; return signs.build()
    if step == "markings":
        from official import signs; return signs.build_markings()
    if step == "pois":
        from official import pois; return pois.build()
    if step == "pois_remerge":
        from official import pois; return pois.remerge()
    if step == "transport":
        from official import transport; return transport.build()
    if step == "nature":
        from official import nature; return nature.build()
    if step == "water":
        from official import water; return water.build()
    raise SystemExit(f"unknown step {step}")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "fetch":
        from official import fetch; return fetch.main(rest)
    if cmd == "build":
        steps = STEPS if (not rest or rest == ["all"]) else rest
        for s in steps:
            C.log(f"== build {s}")
            run(s)
        return 0
    if cmd == "purge":
        from official.datasets import DATASETS
        freed = 0
        for d in DATASETS:
            if d["mb"] >= 5:
                freed += C.purge(d["id"])
        C.log(f"purged {freed/1e6:.1f} MB of raw downloads"); return 0
    if cmd == "status":
        m = C.manifest_read()
        for k, v in m["datasets"].items():
            print(f"{k:28s} {v.get('status'):7s} rows={v.get('rows')} bytes={v.get('bytes')} outputs={len(v.get('outputs') or [])}")
        return 0
    print(__doc__); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
