"""Shared helpers for the official-layer ETL (lane E2): grid encoding (CONTRACT §2), bbox validation, manifest writer,
download wrapper around pipeline/dgs_open.py (≤3 requests/min across all processes, never retried after DgsOpenStop),
KML-style Description parsing, SVY21 → WGS84."""
from __future__ import annotations
import html, json, math, os, re, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATA = REPO / "data" / "twin"
GEO = REPO / "data" / "geo"
LOGS = REPO / "logs"
MANIFEST = DATA / "official_manifest.json"
LON0, LAT0, CELL = 103.55, 1.10, 0.02
TX_MAX, TY_MAX = 27, 19
BBOX = (LON0, LAT0, LON0 + (TX_MAX + 1) * CELL, LAT0 + (TY_MAX + 1) * CELL)   # 103.55..104.11 / 1.10..1.50
LICENCE = "Singapore Open Data Licence v1.0 (data.gov.sg/open-data-licence)"
T0 = time.time()

sys.path.insert(0, str(REPO / "pipeline"))
import dgs_open  # noqa: E402


def log(*a):
    print(f"[etl_official {time.time()-T0:6.0f}s]", *a, flush=True)


def dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def write_json(path: Path, obj) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    s = dumps(obj).encode("utf-8")
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(s)
    os.replace(tmp, path)
    return len(s)


def rel(path: Path) -> str:
    return str(path.relative_to(REPO)) if path.is_absolute() else str(path)


# ---------------------------------------------------------------- grid (CONTRACT §2)
def tile_of(lon, lat):
    return int(math.floor((lon - LON0) / CELL)), int(math.floor((lat - LAT0) / CELL))


def origin(tx, ty):
    return [round(LON0 + tx * CELL, 6), round(LAT0 + ty * CELL, 6)]


def enc(lon, lat, o):
    return int(round((lon - o[0]) * 1e6)), int(round((lat - o[1]) * 1e6))


def in_bbox(lon, lat) -> bool:
    return BBOX[0] <= lon <= BBOX[2] and BBOX[1] <= lat <= BBOX[3]


def tiles_for_bbox(minx, miny, maxx, maxy):
    tx0, ty0 = tile_of(minx, miny); tx1, ty1 = tile_of(maxx, maxy)
    return [(tx, ty) for tx in range(max(0, tx0), min(TX_MAX, tx1) + 1) for ty in range(max(0, ty0), min(TY_MAX, ty1) + 1)]


class TileWriter:
    """Point fixtures → {tx_ty}.json per CONTRACT §2 with a row key (`s`, `a`, `l`…) and optional shared code lists."""

    def __init__(self, folder: Path, row_key: str, lists: dict | None = None):
        self.folder, self.row_key, self.lists = folder, row_key, lists or {}
        self.tiles: dict[tuple, list] = {}
        self.dropped = 0

    def add(self, lon, lat, *rest):
        if not in_bbox(lon, lat):
            self.dropped += 1
            return False
        key = tile_of(lon, lat)
        o = origin(*key)
        dx, dy = enc(lon, lat, o)
        self.tiles.setdefault(key, []).append([dx, dy, *rest])
        return True

    def write(self, extra: dict | None = None) -> dict:
        if self.folder.exists():
            for p in self.folder.glob("*.json"):
                p.unlink()
        idx = {}
        total = 0
        for (tx, ty), rows in sorted(self.tiles.items()):
            obj = {"v": 1, "tx": tx, "ty": ty, "o": origin(tx, ty), self.row_key: rows, **self.lists, **(extra or {})}
            nb = write_json(self.folder / f"{tx}_{ty}.json", obj)
            idx[f"{tx}_{ty}"] = {"n": len(rows), "bytes": nb}
            total += len(rows)
        write_json(self.folder / "index.json", {"v": 1, "cell": CELL, "o": [LON0, LAT0], "n": total, "tiles": idx, **(extra or {})})
        return {"tiles": len(idx), "rows": total, "dropped_outside_bbox": self.dropped}


# ---------------------------------------------------------------- manifest (CONTRACT Additions: official_manifest.json)
def manifest_read() -> dict:
    if MANIFEST.exists():
        try:
            return json.loads(MANIFEST.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    return {"v": 1, "built": None, "lane": "E2 etl-official", "datasets": {}}


def manifest_update(slug: str, **fields) -> None:
    """Merge fields for one dataset slug and rewrite the manifest atomically (written after EVERY dataset)."""
    m = manifest_read()
    d = m["datasets"].setdefault(slug, {})
    for k, v in fields.items():
        if v is not None or k not in d:
            d[k] = v
    d.setdefault("licence", LICENCE)
    d.setdefault("status", "ok")
    m["built"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    write_json(MANIFEST, m)


# ---------------------------------------------------------------- download (shared quota: pipeline/dgs_open.py)
TTL = 14 * 86400          # a file fetched this fortnight is never requested again


def fetch(slug: str, dataset_id: str, agency: str, *, note: str | None = None) -> bytes | None:
    """Download (or read from the dgs_open cache) one dataset; record it in the manifest. None when it failed."""
    try:
        t = time.time()
        data = dgs_open.download_bytes(dataset_id, ttl=TTL)
        manifest_update(slug, dataset_id=dataset_id, agency=agency, bytes=len(data), fetched=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                        status="ok", note=note)
        log(f"fetched {slug} ({dataset_id}) {len(data):,} B in {time.time()-t:.0f}s")
        return data
    except dgs_open.DgsOpenStop as e:
        manifest_update(slug, dataset_id=dataset_id, agency=agency, status="failed", note=f"portal cool-down: {e}")
        log(f"STOP {slug}: {e}")
        raise
    except Exception as e:  # noqa: BLE001
        manifest_update(slug, dataset_id=dataset_id, agency=agency, status="failed", note=f"{type(e).__name__}: {e}"[:300])
        log(f"FAILED {slug}: {type(e).__name__}: {e}")
        return None


def cached(dataset_id: str) -> bytes | None:
    """Cache-only read (no request)."""
    p = Path(dgs_open._cache_paths(dataset_id)[0])
    return p.read_bytes() if p.exists() and p.stat().st_size > 0 else None


def purge(dataset_id: str) -> int:
    """Delete the raw download once tiled (keeps the small metadata .json). Returns bytes freed."""
    p = Path(dgs_open._cache_paths(dataset_id)[0])
    if p.exists():
        n = p.stat().st_size
        p.unlink()
        return n
    return 0


def load_geojson(data: bytes) -> list[dict]:
    js = json.loads(data.decode("utf-8-sig"))
    return js.get("features") or []


# ---------------------------------------------------------------- KML-style Description tables
_TR = re.compile(r"<th[^>]*>([^<]*)</th>\s*<td[^>]*>(.*?)</td>", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")


def kml_table(desc: str | None) -> dict:
    """`<th>NAME</th><td>…</td>` pairs inside a KML Description → {NAME: text}."""
    if not desc:
        return {}
    out = {}
    for k, v in _TR.findall(desc):
        k = html.unescape(_TAG.sub("", k)).strip()
        v = html.unescape(_TAG.sub("", v)).strip()
        if k:
            out[k] = v or None
    return out


def props_of(f: dict) -> dict:
    """Feature properties with KML Description tables flattened in (direct attributes win)."""
    p = dict(f.get("properties") or {})
    if "Description" in p and isinstance(p.get("Description"), str) and "<t" in p["Description"]:
        for k, v in kml_table(p["Description"]).items():
            p.setdefault(k, v)
    return p


_MOJI = re.compile(r"â€|Ã[\x80-\xbf]|Â")


def clean(s):
    if s is None:
        return None
    s = html.unescape(str(s)).strip()
    if _MOJI.search(s):                      # double-encoded UTF-8 (seen in the STB attractions layer)
        try:
            s = s.encode("cp1252", errors="strict").decode("utf-8", errors="strict")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return s or None


ACRONYMS = {"CHIJ", "ITE", "NUS", "NTU", "SMU", "SUTD", "SIT", "SIM", "SJI", "ACS", "MGS", "SCGS", "RGS", "HCI", "NYGH", "NJC", "VJC", "TJC", "CJC",
            "SAJC", "ASRJC", "JPJC", "YIJC", "EJC", "MI", "NPS", "NEX", "HDB", "PA", "CC", "RC", "RN", "SCDF", "SPF", "NEA", "PUB", "JTC", "URA", "SLA", "LTA",
            "CPF", "MOE", "MOH", "MSF", "NLB", "CHAS", "HQ", "MRT", "LRT", "NTUC", "PCF", "SG", "AMK", "CBD", "KPE", "PIE", "AYE", "CTE", "BKE", "TPE",
            "SLE", "ECP", "MCE", "KJE", "ERP", "UOB", "OCBC", "DBS", "CPIB", "ICA", "SAF", "RSAF", "RSN", "YMCA", "YWCA", "UK", "USA", "AIA", "IRAS",
            "GIC", "MAS", "SGH", "KKH", "TTSH", "NUH", "CGH", "KTPH", "NTFGH", "SKH", "IMH", "NCC", "NHC", "NUHS", "SATA", "NKF", "JCU", "PSB", "MDIS",
            "LASALLE", "NAFA", "SOTA", "NIE", "ESSEC", "INSEAD", "CBD", "SIA", "PSA", "SBS", "SMRT", "NSRCC", "SAFRA", "OTH", "NTWU", "II", "III", "IV",
            "LLP", "PTE", "LTD", "MCST", "DBS", "KFC", "MAC", "ABC", "ISS", "UWC", "SAS", "AIS", "GESS", "NPS", "CIS", "OFS", "SJII", "ACSI", "NCS"}


def title(s):
    """'ANG MO KIO POLYCLINIC' → 'Ang Mo Kio Polyclinic' (keeps mixed-case input as is)."""
    s = clean(s)
    if not s:
        return None
    if s.upper() != s:
        return re.sub(r"\bPte\.?\s*Ltd\.?", "Pte Ltd", s, flags=re.I)
    small = {"of", "and", "the", "at", "on", "in", "for", "by", "de", "da"}
    words = []
    for i, w in enumerate(s.lower().split()):
        bare = re.sub(r"[^a-z0-9]", "", w)
        if i and w in small:
            words.append(w)
        elif re.match(r"^[a-z]\d+$|^\d", w) or bare.upper() in ACRONYMS:
            words.append(w.upper())
        else:
            words.append("-".join(re.sub(r"^([^a-z0-9]*)([a-z])", lambda m: m.group(1) + m.group(2).upper(), x) for x in w.split("-")))
    out = " ".join(words)
    return re.sub(r"\bPte\.?\s*Ltd\.?", "Pte Ltd", out, flags=re.I)


def point_of(g: dict | None):
    """Representative lon/lat of a GeoJSON geometry (Point → itself; else centroid via shapely)."""
    if not g:
        return None
    if g["type"] == "Point":
        x, y = g["coordinates"][:2]
        return float(x), float(y)
    try:
        from shapely.geometry import shape
        c = shape(g).representative_point()
        return float(c.x), float(c.y)
    except Exception:  # noqa: BLE001
        return None


_svy = None


def svy21_to_wgs84(x, y):
    global _svy
    if _svy is None:
        from pyproj import Transformer
        _svy = Transformer.from_crs(3414, 4326, always_xy=True)
    lon, lat = _svy.transform(float(x), float(y))
    return float(lon), float(lat)


def fnum(v):
    try:
        if v is None or str(v).strip() == "":
            return None
        return float(str(v).replace(",", ""))
    except ValueError:
        return None
