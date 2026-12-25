"""Sequential download queue (one process, one lane) — keeps the shared ≤3 req/min quota of pipeline/dgs_open.py.
Usage: python3 pipeline/twin/official/fetch.py [slug ...]   (default: every dataset in registry order)
Stops at once on DgsOpenStop (portal cool-down) and records it in the manifest; never retries that."""
from __future__ import annotations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from official import common as C          # noqa: E402
from official.datasets import DATASETS, BY_SLUG  # noqa: E402


def main(argv):
    slugs = argv or [d["slug"] for d in DATASETS]
    for s in slugs:
        d = BY_SLUG[s]
        if C.cached(d["id"]) is not None:
            C.log(f"cached {s}")
            C.manifest_update(s, dataset_id=d["id"], agency=d["agency"], bytes=len(C.cached(d["id"])), status="ok")
            continue
        try:
            C.fetch(s, d["id"], d["agency"])
        except C.dgs_open.DgsOpenStop:
            C.log("portal asked us to stop — queue ends here; re-run after the cool-down")
            return 2
    C.log("queue done")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
