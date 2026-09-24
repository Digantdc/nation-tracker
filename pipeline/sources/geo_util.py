"""Shared helpers for Lane C (geo_*) fetchers. Not itself a fetcher (no slug).

Handles: rate-limit-aware dataset downloads with a durable on-disk cache (the
data.gov.sg download host enforces 5 req/min unauthenticated, and re-running a
fetcher during development must not re-spend that budget); SVY21->WGS84
reprojection; geometry simplification; property cleanup; manifest bookkeeping.
"""
import sys, os, json, time, math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import RAW, GEO, now_sgt, get_json, fetch, DGS_OPEN   # noqa: E402

GEO_CACHE = os.path.join(RAW, "_geo_cache")
os.makedirs(GEO_CACHE, exist_ok=True)

# Singapore bounding box (generous) used as a sanity check after reprojection.
SG_BBOX = (103.55, 1.10, 104.15, 1.50)  # lon_min, lat_min, lon_max, lat_max


def robust_download(dataset_id: str, *, tries: int = 10, base_sleep: float = 14.0, timeout: int = 45) -> bytes:
    """Download a data.gov.sg file dataset, cached forever on disk under
    data/raw/_geo_cache/<id>.bin. Calls poll-download directly (the dev guide
    says non-CSV formats may skip initiate-download entirely), which also
    halves our spend against the shared 5-req/min unauthenticated quota.
    Retries through 429s with a long backoff instead of common.fetch's
    generic short retry, which isn't tuned for a per-minute quota. Pass a
    larger `timeout` for multi-hundred-MB files (common.fetch defaults to 45s,
    which a big raw land-use export can exceed on a slow link)."""
    cp = os.path.join(GEO_CACHE, dataset_id + ".bin")
    if os.path.exists(cp) and os.path.getsize(cp) > 0:
        with open(cp, "rb") as f:
            return f.read()
    last = None
    for i in range(tries):
        try:
            js = get_json(f"{DGS_OPEN}/datasets/{dataset_id}/poll-download", ttl=0, retries=1, verbose=False)
            url = (js.get("data") or {}).get("url")
            if not url:
                raise RuntimeError(f"no url in poll-download response: {js}")
            data = fetch(url, ttl=0, timeout=timeout)
            if not data:
                raise RuntimeError("empty response")
            with open(cp, "wb") as f:
                f.write(data)
            return data
        except Exception as e:                                     # noqa: BLE001
            last = e
            wait = base_sleep if "429" in str(e) else 6.0
            print(f"  [geo] retry {dataset_id} ({i+1}/{tries}) in {wait:.0f}s :: {str(e)[:140]}",
                  file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"download failed after {tries} tries: {dataset_id} :: {last}")


def load_geojson(dataset_id: str, *, timeout: int = 45) -> dict:
    raw = robust_download(dataset_id, timeout=timeout)
    return json.loads(raw)


# ------------------------------------------------------------------- CRS
def _sample_xy(fc: dict):
    for f in fc.get("features", []):
        geom = f.get("geometry")
        if not geom:
            continue
        c = geom.get("coordinates")
        while isinstance(c, list) and c and isinstance(c[0], list):
            c = c[0]
        if isinstance(c, list) and len(c) >= 2 and all(isinstance(v, (int, float)) for v in c[:2]):
            return c[0], c[1]
    return None


def detect_crs(fc: dict) -> str:
    """Returns 'EPSG:4326' or 'EPSG:3414' (SVY21) by inspecting the crs member
    (when present) then falling back to coordinate-magnitude heuristics."""
    crs = fc.get("crs")
    if crs:
        blob = json.dumps(crs).upper()
        if "3414" in blob or "SVY21" in blob:
            return "EPSG:3414"
        if "4326" in blob or "CRS84" in blob or "WGS84" in blob:
            return "EPSG:4326"
    xy = _sample_xy(fc)
    if xy is None:
        return "EPSG:4326"
    x, y = xy
    if abs(x) > 1000 or abs(y) > 1000:
        return "EPSG:3414"
    return "EPSG:4326"


def _walk(coords, fn):
    if len(coords) >= 2 and isinstance(coords[0], (int, float)) and isinstance(coords[1], (int, float)):
        x, y = coords[0], coords[1]
        lon, lat = fn(x, y)
        return [lon, lat]
    return [_walk(c, fn) for c in coords]


def reproject_to_wgs84(fc: dict) -> dict:
    """Reproject a FeatureCollection from SVY21 (EPSG:3414) to WGS84 in place-ish
    (returns a new dict). No-op (feature list is still copied) if already WGS84."""
    crs = detect_crs(fc)
    feats = fc.get("features", [])
    if crs == "EPSG:4326":
        return {"type": "FeatureCollection", "features": feats}
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:3414", "EPSG:4326", always_xy=True)
    out = []
    for f in feats:
        geom = f.get("geometry")
        if geom and geom.get("coordinates") is not None:
            geom = {"type": geom["type"], "coordinates": _walk(geom["coordinates"], tr.transform)}
        elif geom and geom.get("type") == "GeometryCollection":
            geom = {"type": "GeometryCollection",
                    "geometries": [{"type": g["type"], "coordinates": _walk(g["coordinates"], tr.transform)}
                                   for g in geom.get("geometries", [])]}
        out.append({"type": "Feature", "properties": f.get("properties", {}), "geometry": geom})
    return {"type": "FeatureCollection", "features": out}


def check_bbox(fc: dict, *, label: str = "") -> None:
    """Sanity check: sampled coordinates should fall inside Singapore. Raises on
    failure so a silent reprojection bug can't ship bad geometry."""
    lo_x, lo_y, hi_x, hi_y = SG_BBOX
    bad = 0
    checked = 0
    for f in fc.get("features", [])[:200]:
        geom = f.get("geometry")
        if not geom:
            continue
        c = geom.get("coordinates")
        while isinstance(c, list) and c and isinstance(c[0], list):
            c = c[0]
        if not (isinstance(c, list) and len(c) >= 2):
            continue
        checked += 1
        x, y = c[0], c[1]
        if not (lo_x <= x <= hi_x and lo_y <= y <= hi_y):
            bad += 1
    if checked and bad / checked > 0.05:
        raise RuntimeError(f"check_bbox failed for {label}: {bad}/{checked} points outside Singapore bbox")


# ------------------------------------------------------------ simplify
def simplify_fc(fc: dict, tolerance_deg: float = 0.00005) -> dict:
    """Douglas-Peucker simplify every geometry (post-WGS84-reprojection tolerance
    in degrees; ~0.00005 deg ~= 5.5m at Singapore's latitude). Only applied to
    Polygon/MultiPolygon/LineString/MultiLineString layers that are heavy."""
    from shapely.geometry import shape, mapping
    out = []
    for f in fc.get("features", []):
        geom = f.get("geometry")
        if not geom:
            out.append(f)
            continue
        try:
            g = shape(geom).simplify(tolerance_deg, preserve_topology=True)
            out.append({"type": "Feature", "properties": f.get("properties", {}), "geometry": mapping(g)})
        except Exception:
            out.append(f)
    return {"type": "FeatureCollection", "features": out}


# ------------------------------------------------------------ properties
def remap_props(fc: dict, keymap: dict, *, keep_extra: bool = False) -> dict:
    """keymap: {new_clean_key: source_key_or_callable(props)->value}."""
    out = []
    for f in fc.get("features", []):
        p = f.get("properties", {}) or {}
        np = {}
        for nk, src in keymap.items():
            if callable(src):
                np[nk] = src(p)
            else:
                np[nk] = p.get(src)
        if keep_extra:
            for k, v in p.items():
                np.setdefault(k, v)
        out.append({"type": "Feature", "properties": np, "geometry": f.get("geometry")})
    return {"type": "FeatureCollection", "features": out}


# ------------------------------------------------------------ write + manifest
# Each geo_*.py fetcher runs as its own process, so a plain in-memory list can't
# accumulate across scripts. write_geo() instead read-modify-writes a small JSON
# "parts" file (keyed by filename, so re-running a fetcher updates its own entry
# instead of duplicating it); geo_finalize.py assembles the parts into the single
# data/raw/geo_manifest.json the lane brief asks for.
_PARTS_PATH = os.path.join(RAW, "_geo_manifest_parts.json")


def _load_parts() -> dict:
    if os.path.exists(_PARTS_PATH):
        with open(_PARTS_PATH) as f:
            return json.load(f)
    return {}


def _round_coords(coords, nd):
    if len(coords) >= 2 and isinstance(coords[0], (int, float)):
        return [round(v, nd) for v in coords]
    return [_round_coords(c, nd) for c in coords]


def round_precision(fc: dict, nd: int = 6) -> dict:
    """Round every coordinate to `nd` decimal places (default 1e-6 deg ~= 11cm at
    Singapore's latitude -- ample for a web map). Source files routinely carry
    12-13 decimals (sub-nanometre) which bloats file size for zero visual gain."""
    out = []
    for f in fc.get("features", []):
        geom = f.get("geometry")
        if geom and geom.get("coordinates") is not None:
            geom = {"type": geom["type"], "coordinates": _round_coords(geom["coordinates"], nd)}
        elif geom and geom.get("type") == "GeometryCollection":
            geom = {"type": "GeometryCollection",
                    "geometries": [{"type": g["type"], "coordinates": _round_coords(g["coordinates"], nd)}
                                   for g in geom.get("geometries", [])]}
        out.append({"type": "Feature", "properties": f.get("properties", {}), "geometry": geom})
    return {"type": "FeatureCollection", "features": out}


def write_geo(name: str, fc: dict, *, source_url: str, publisher: str, key_properties: list[str],
             label: str = "", notes: str = "") -> str:
    fc = round_precision(fc)   # every output benefits; source files carry needless precision
    check_bbox(fc, label=label or name)
    p = os.path.join(GEO, name)
    with open(p, "w") as f:
        json.dump(fc, f, separators=(",", ":"))
    size_kb = os.path.getsize(p) / 1024
    n = len(fc.get("features", []))
    entry = {
        "file": name, "features": n, "size_kb": round(size_kb, 1), "crs": "EPSG:4326",
        "source_url": source_url, "publisher": publisher, "key_properties": key_properties,
        "notes": notes, "retrieved": now_sgt(),
    }
    parts = _load_parts()
    parts[name] = entry
    with open(_PARTS_PATH, "w") as f:
        json.dump(parts, f, indent=1)
    print(f"  geo/{name}  ({n} features, {size_kb:.0f} KB)")
    return p


def manifest() -> list[dict]:
    """All write_geo() entries recorded so far, across every fetcher run this session."""
    return sorted(_load_parts().values(), key=lambda e: e["file"])
