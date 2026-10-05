"""Raw-file guard for run_refresh.sh: which refreshed raw files came back thinner than their pre-run copy?

    python3 pipeline/raw_guard.py <before_dir> <after_dir> [bytes_pct=80] [leaf_pct=97]

Some fetchers swallow an upstream outage and still write a payload with most of its series missing (an API that
answered 502 made the China macro fetcher save 8 of 38 indicators and report ok). A file is "thin" when

  * it is under bytes_pct % of its old size, or
  * (files up to 20 MB, readable before and after) the number of non-null JSON leaves in its "data" payload fell
    below leaf_pct % of the old count; this catches a dropped cross-check block that barely moves the byte size, or
  * it was readable before and is not valid JSON now.

Files under 2 kB are ignored. Prints one slug (file name without .json) per line; exit status is always 0.
Legitimate refreshes keep 99.5 % or more of their leaves (measured on 76 refreshed files), so a thin file is almost
always a failed fetch; the wrapper then retries the fetcher and, if the file is still thin, puts the old copy back.
"""
import json
import os
import sys

BIG = 20 * 1024 * 1024
TINY = 2000


def leaves(x):
    """Non-null scalar count of a JSON value (iterative, so deep payloads cannot hit the recursion limit)."""
    n, stack = 0, [x]
    while stack:
        v = stack.pop()
        if isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
        elif v is not None:
            n += 1
    return n


def payload(path):
    """The "data" payload of a raw file, or None when the file is not readable JSON."""
    try:
        with open(path) as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    return doc.get("data", doc) if isinstance(doc, dict) else doc


def thin_slugs(before_dir, after_dir, bytes_pct=80.0, leaf_pct=97.0):
    out = []
    for name in sorted(os.listdir(before_dir)):
        if not name.endswith(".json"):
            continue
        old_p, new_p = os.path.join(before_dir, name), os.path.join(after_dir, name)
        old = os.path.getsize(old_p)
        if old <= TINY:
            continue
        new = os.path.getsize(new_p) if os.path.exists(new_p) else 0
        if new * 100 < old * bytes_pct:
            out.append(name[:-5])
            continue
        if old > BIG or new > BIG:
            continue
        before = payload(old_p)
        if before is None:
            continue                                  # old copy unreadable: bytes check only
        after = payload(new_p)
        if after is None or leaves(after) * 100 < leaves(before) * leaf_pct:
            out.append(name[:-5])
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 2:
        sys.exit("usage: raw_guard.py <before_dir> <after_dir> [bytes_pct=80] [leaf_pct=97]")
    b_pct = float(args[2]) if len(args) > 2 else 80.0
    l_pct = float(args[3]) if len(args) > 3 else 97.0
    for slug in thin_slugs(args[0], args[1], b_pct, l_pct):
        print(slug)
