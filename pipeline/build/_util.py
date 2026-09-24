"""Shape-agnostic readers for data/raw.

Six independent lanes wrote those files, so builders must not assume one exact schema.
Everything here degrades to None rather than raising, so a missing lane costs one card,
not the whole tab.
"""
from __future__ import annotations
import os, sys, json, re, difflib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import RAW, raw_data, load_raw, num  # noqa: E402


def have(slug: str) -> bool:
    return os.path.exists(os.path.join(RAW, f"{slug}.json"))


def slugs(prefix: str = "") -> list[str]:
    return sorted(f[:-5] for f in os.listdir(RAW)
                  if f.endswith(".json") and f[:-5].startswith(prefix) and not f.startswith("_"))


def _as_points(v) -> list[dict] | None:
    """Coerce anything series-shaped into [{'t':str,'v':float}] sorted by t."""
    if isinstance(v, dict):
        if "t" in v and "v" in v:
            v = [v]
        else:                                   # {"2005": 1.2, ...} or {"2005": {"v":..}}
            out = []
            for k, val in v.items():
                n = num(val if not isinstance(val, dict) else val.get("v", val.get("value")))
                if n is not None and re.search(r"\d{4}", str(k)):
                    out.append({"t": str(k), "v": n})
            v = out
    if not isinstance(v, list) or not v:
        return None
    pts = []
    for r in v:
        if isinstance(r, dict):
            t = r.get("t") or r.get("time") or r.get("year") or r.get("period") or r.get("date") or r.get("fy")
            x = r.get("v") if "v" in r else r.get("value", r.get("val"))
            n = num(x)
            if t is not None and n is not None:
                pts.append({"t": str(t), "v": n})
        elif isinstance(r, (list, tuple)) and len(r) >= 2:
            n = num(r[1])
            if n is not None:
                pts.append({"t": str(r[0]), "v": n})
    if not pts:
        return None
    pts.sort(key=lambda d: d["t"])
    return pts


def all_series(slug: str) -> dict[str, list[dict]]:
    """Every series in a raw file, whatever nesting the lane chose."""
    d = raw_data(slug)
    out: dict[str, list[dict]] = {}
    if d is None:
        return out

    def walk(node, path):
        if isinstance(node, dict):
            if {"t", "v"} <= set(node):        # a lone point
                return
            pts = _as_points(node)
            if pts and len(pts) > 1 and path:
                out.setdefault(path, pts)
                return
            for k, v in node.items():
                if k.startswith("_"):
                    continue
                walk(v, f"{path} / {k}".strip(" /") if path else str(k))
        elif isinstance(node, list):
            pts = _as_points(node)
            if pts and path:
                out.setdefault(path, pts)

    walk(d, "")
    # top-level "series" dicts are the common case — hoist their names
    clean = {}
    for k, v in out.items():
        clean[re.sub(r"^series\s*/\s*", "", k)] = v
    return clean


def find_series(slug: str, *patterns: str, exclude: tuple = ()) -> tuple[str, list[dict]] | tuple[None, None]:
    """Best-matching series in `slug` for any of `patterns` (case-insensitive substrings,
    then fuzzy). Returns (label, points)."""
    S = all_series(slug)
    if not S:
        return None, None
    keys = list(S)
    low = {k: k.lower() for k in keys}
    for p in patterns:
        pl = p.lower()
        hits = [k for k in keys if pl in low[k] and not any(x.lower() in low[k] for x in exclude)]
        if hits:
            hits.sort(key=lambda k: (len(k), k))
            return hits[0], S[hits[0]]
    for p in patterns:
        m = difflib.get_close_matches(p.lower(), [low[k] for k in keys], n=1, cutoff=0.6)
        if m:
            k = next(k for k in keys if low[k] == m[0])
            return k, S[k]
    return None, None


def rows(slug: str) -> list[dict]:
    """Raw file that is a flat list of records (or {'data': [...]})."""
    d = raw_data(slug)
    if isinstance(d, list):
        return [r for r in d if isinstance(r, dict)]
    if isinstance(d, dict):
        for k in ("rows", "records", "data", "items"):
            if isinstance(d.get(k), list):
                return [r for r in d[k] if isinstance(r, dict)]
        # single dict of lists
        lists = [v for v in d.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
        if len(lists) == 1:
            return lists[0]
    return []


def yr(t) -> int | None:
    m = re.search(r"(19|20)\d{2}", str(t))
    return int(m.group()) if m else None


def align(points: list[dict] | None, labels: list[str]) -> list:
    """Project a series onto a label axis, matching on the 4-digit year (or exact label)."""
    if not points:
        return [None] * len(labels)
    by_exact = {str(p["t"]): p["v"] for p in points}
    by_year: dict[int, float] = {}
    for p in points:
        y = yr(p["t"])
        if y is not None:
            by_year[y] = p["v"]
    out = []
    for L in labels:
        if L in by_exact:
            out.append(by_exact[L])
        else:
            y = yr(L)
            out.append(by_year.get(y))
    return out


def year_labels(*series_lists, start: int = 2005, end: int | None = None, prefix: str = "") -> list[str]:
    ys = set()
    for s in series_lists:
        for p in (s or []):
            y = yr(p["t"])
            if y:
                ys.add(y)
    if not ys:
        return []
    lo = max(start, min(ys)); hi = end or max(ys)
    return [f"{prefix}{y}" for y in range(lo, hi + 1)]


def last(points, default=None):
    return points[-1]["v"] if points else default


def last_t(points, default=""):
    return str(points[-1]["t"]) if points else default


def yoy(points):
    if not points or len(points) < 2 or not points[-2]["v"]:
        return None
    return (points[-1]["v"] / points[-2]["v"] - 1) * 100


def cagr(points, years_back=10):
    if not points or len(points) < 2:
        return None
    a = points[max(0, len(points) - 1 - years_back)]
    n = (yr(points[-1]["t"]) or 0) - (yr(a["t"]) or 0)
    if n <= 0 or not a["v"] or a["v"] <= 0 or points[-1]["v"] <= 0:
        return None
    return ((points[-1]["v"] / a["v"]) ** (1 / n) - 1) * 100


def sources(*slugs_: str) -> list[dict]:
    seen, out = set(), []
    for s in slugs_:
        d = load_raw(s) or {}
        meta = d.get("_meta") or {}
        for src in meta.get("sources", []):
            u = src.get("url")
            if u and u not in seen:
                seen.add(u)
                out.append({"name": src.get("name") or src.get("publisher") or u,
                            "url": u, "retrieved": src.get("retrieved") or meta.get("retrieved")})
    return out


def to_annual(points, how="sum", start=2005):
    """Collapse monthly ('2005-01') or quarterly ('2005-Q1'/'2005Q1') points to calendar years.
    how: sum | last | mean | max"""
    if not points:
        return []
    buckets: dict[int, list] = {}
    for p in points:
        y = yr(p["t"])
        if y is None or y < start:
            continue
        buckets.setdefault(y, []).append(p["v"])
    out = []
    for y in sorted(buckets):
        v = buckets[y]
        out.append({"t": str(y), "v": sum(v) if how == "sum" else v[-1] if how == "last"
                    else max(v) if how == "max" else sum(v) / len(v)})
    return out


def complete_years(points, start=2005):
    """Only years with a full 12 monthly / 4 quarterly observations (avoids a stub final year)."""
    n = {}
    for p in points or []:
        y = yr(p["t"])
        if y:
            n[y] = n.get(y, 0) + 1
    if not n:
        return set()
    full = max(n.values())
    return {y for y, c in n.items() if c >= full and y >= start}


def stitch(*series_lists):
    """Splice successive vintages of the same series; later lists win on overlap."""
    out = {}
    for s in series_lists:
        for p in (s or []):
            out[str(p["t"])] = p["v"]
    return [{"t": t, "v": out[t]} for t in sorted(out)]


def pct_change(points, lag=12):
    out = []
    for k in range(lag, len(points or [])):
        a, b = points[k - lag]["v"], points[k]["v"]
        if a:
            out.append({"t": points[k]["t"], "v": (b / a - 1) * 100})
    return out
