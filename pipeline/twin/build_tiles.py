#!/usr/bin/env python3
"""build_tiles.py — turn the OSM NDJSON layers (etl_osm.py) + official geo layers into the CONTRACT §3 files under data/twin/.

Outputs (CONTRACT §3; lane E1 owns these):
  bld/{tx}_{ty}.json + index.json + names.json + stats.json      §3.1  (HDB attributes, planning area / subzone, land use joined)
  roads/{tx}_{ty}.json + index.json, graph.json, signals.json, crossings.json, junctions.json   §3.2
  rail/other.json (non-official railways), rail/osm_rail.json (all OSM rail ways + station/entrance nodes, for lane E2)   §3.3
  underground/road_tunnels.json, underground/pedestrian.json      §3.4
  utilities/power.json, water.json, pipelines.json                §3.5
  nature/trees/{tx}_{ty}.json + index.json (coverage "osm"), nature/woods.json   §3.6
  aero/aero.json, ports/ports.json                                §3.8
  osm_pois.json (§3.7 shape, src OpenStreetMap), nature/coastline.json, manifest.json
Clipping (CONTRACT Additions 2026-12-24): roads/graph/junctions/signals/crossings/exits/bus stops/tunnels, trees, woods, utilities,
  rail/other and osm_pois are clipped to Singapore = URA planning areas buffered 1 km (features entirely outside are dropped,
  features touching it are kept whole); buildings outside the planning areas stay with x:1. Every output is written atomically
  (.tmp → rename) so a page reading the tiles never sees a half-written file. Ground z comes from terrain/heights.bin (bilinear).
Usage: python3 pipeline/twin/build_tiles.py [--raw data/twin/raw/osm] [--out data/twin] [--only bld,roads,...] [--no-validate]
Paths relative to the repo root; absolute paths accepted. Memory stays ≈1–2 GB (buildings held once as shapely + dicts).
"""
from __future__ import annotations
import argparse, json, math, os, re, sys, time
from collections import defaultdict, Counter
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import shape, Point, mapping
from shapely.strtree import STRtree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from etl_osm import poi_cat, level_min  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
GEO = REPO / "data/geo"
LON0, LAT0, CELL = 103.55, 1.10, 0.02
TX_MAX, TY_MAX = 27, 19
BBOX = (103.55, 1.10, 104.15, 1.50)
T0 = time.time()


def log(*a):
    print(f"[build_tiles {time.time()-T0:6.0f}s]", *a, flush=True)


def dumps(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def write_json(path: Path, obj) -> int:
    """Atomic: write <name>.tmp then rename, so readers never see a partial file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dumps(obj).encode("utf-8")
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    return len(data)


EXTENT = [999.0, 999.0, -999.0, -999.0]  # bbox of everything actually written (→ manifest.extract_bbox)


def track_extent(bb):
    e = EXTENT
    if bb[0] < e[0]: e[0] = bb[0]
    if bb[1] < e[1]: e[1] = bb[1]
    if bb[2] > e[2]: e[2] = bb[2]
    if bb[3] > e[3]: e[3] = bb[3]


def flat_coords(g: dict) -> list:
    """Every [x, y] of a GeoJSON geometry (all rings / parts)."""
    t = g["type"]; c = g["coordinates"] if t != "GeometryCollection" else None
    if t == "Point":
        return [c]
    if t in ("LineString", "MultiPoint"):
        return c
    if t in ("Polygon", "MultiLineString"):
        return [q for ring in c for q in ring]
    if t == "MultiPolygon":
        return [q for poly in c for ring in poly for q in ring]
    return [q for gg in g["geometries"] for q in flat_coords(gg)]


def ndjson(raw: Path, layer: str):
    p = raw / f"{layer}.ndjson"
    if not p.exists():
        return
    with open(p, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


# ---------------------------------------------------------------- grid helpers
def tile_of(lon, lat):
    return int(math.floor((lon - LON0) / CELL)), int(math.floor((lat - LAT0) / CELL))


def tiles_for_bbox(minx, miny, maxx, maxy):
    tx0, ty0 = tile_of(minx, miny); tx1, ty1 = tile_of(maxx, maxy)
    out = []
    for tx in range(max(0, tx0), min(TX_MAX, tx1) + 1):
        for ty in range(max(0, ty0), min(TY_MAX, ty1) + 1):
            out.append((tx, ty))
    return out


def origin(tx, ty):
    return [round(LON0 + tx * CELL, 6), round(LAT0 + ty * CELL, 6)]


def enc_ring(coords, o):
    """flat ints: lon = o[0] + dx*1e-6."""
    ox, oy = o
    out = []
    for x, y in coords:
        out.append(int(round((x - ox) * 1e6))); out.append(int(round((y - oy) * 1e6)))
    return out


def ring_bbox(coords):
    xs = [c[0] for c in coords]; ys = [c[1] for c in coords]
    return min(xs), min(ys), max(xs), max(ys)


def geom_bbox(g):
    t = g["type"]
    if t == "Point":
        x, y = g["coordinates"]; return x, y, x, y
    if t == "LineString":
        return ring_bbox(g["coordinates"])
    if t == "Polygon":
        return ring_bbox(g["coordinates"][0])
    if t == "MultiPolygon":
        bs = [ring_bbox(p[0]) for p in g["coordinates"]]
        return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)
    if t == "MultiLineString":
        bs = [ring_bbox(p) for p in g["coordinates"]]
        return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)
    raise ValueError(t)


def haversine(lon1, lat1, lon2, lat2):
    R = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1; dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def line_len(coords):
    return sum(haversine(*coords[i], *coords[i + 1]) for i in range(len(coords) - 1))


class TileSet:
    """Collects compact features per tile and writes {tx}_{ty}.json + index.json."""

    def __init__(self, folder: Path, key: str, extra_index: dict | None = None, src: str | None = None):
        self.folder, self.key, self.src = folder, key, src
        self.tiles: dict[tuple, list] = defaultdict(list)
        self.seen: dict[tuple, set] = defaultdict(set)
        self.extra_index = extra_index or {}
        self.n = 0

    def add(self, feat: dict, bbox, ring_fields: list[str], geom_type: str):
        """ring_fields: keys holding coordinate lists to encode per tile (list of rings for polygons, one line otherwise)."""
        self.n += 1
        track_extent((max(bbox[0], BOX_B[0]), max(bbox[1], BOX_B[1]), min(bbox[2], BOX_B[2]), min(bbox[3], BOX_B[3])))
        for t in tiles_for_bbox(*bbox):
            if feat["i"] in self.seen[t]:
                continue
            self.seen[t].add(feat["i"])
            o = origin(*t)
            f = dict(feat)
            for k in ring_fields:
                v = feat[k]
                if geom_type == "rings":
                    f[k] = [enc_ring(r, o) for r in v]
                elif geom_type == "line":
                    f[k] = enc_ring(v, o)
            self.tiles[t].append(f)

    def write(self, extra_per_tile=None) -> dict:
        self.folder.mkdir(parents=True, exist_ok=True)
        index = {}
        total = 0
        for (tx, ty), feats in sorted(self.tiles.items()):
            obj = {"v": 1, "tx": tx, "ty": ty, "o": origin(tx, ty)}
            if self.src:
                obj["src"] = self.src
            if extra_per_tile:
                obj.update(extra_per_tile(feats))
            obj[self.key] = feats
            b = write_json(self.folder / f"{tx}_{ty}.json", obj)
            index[f"{tx}_{ty}"] = {"n": len(feats), "bytes": b}
            total += b
        idx = {"v": 1, "cell": CELL, "o": [LON0, LAT0], **self.extra_index, "tiles": index}
        total += write_json(self.folder / "index.json", idx)
        remove_stale_tiles(self.folder, index)
        return {"tiles": len(index), "features": self.n, "bytes": total}


def remove_stale_tiles(folder: Path, index: dict):
    """Delete {tx}_{ty}.json files that the new index no longer lists (after the new tiles + index are in place)."""
    for p in folder.glob("*_*.json"):
        if TILE_NAME.match(p.name) and p.stem not in index:
            p.unlink()


TILE_NAME = re.compile(r"^\d+_\d+\.json$")  # never touch bus_stops_osm.json & co.


# ---------------------------------------------------------------- parsers
NUM = re.compile(r"-?\d+(?:\.\d+)?")


def parse_num(v, lo=None, hi=None):
    if v is None:
        return None
    m = NUM.search(str(v).replace(",", "."))
    if not m:
        return None
    x = float(m.group())
    s = str(v).lower()
    if "ft" in s or "'" in s:
        x *= 0.3048
    if lo is not None and x < lo or hi is not None and x > hi:
        return None
    return x


def parse_year(v):
    if not v:
        return None
    m = re.search(r"(1[5-9]\d\d|20\d\d)", str(v))
    return int(m.group(1)) if m else None


def parse_int(v, lo=0, hi=10000):
    x = parse_num(v, lo, hi)
    return int(round(x)) if x is not None else None


def fnum(x, nd=1):
    return None if x is None else round(float(x), nd)


def name_of(t: dict):
    return t.get("name") or t.get("name:en") or t.get("official_name") or t.get("alt_name") or t.get("addr:housename")


def address_of(t: dict):
    hn, st, pc = t.get("addr:housenumber"), t.get("addr:street"), t.get("addr:postcode")
    if not (hn or st or pc):
        return None
    a = " ".join(x for x in (hn, st) if x)
    if pc:
        a = f"{a}, {pc}" if a else pc
    if t.get("addr:unit") and hn:
        a = f"{a} #{t['addr:unit']}" if not str(t['addr:unit']).startswith("#") else f"{a} {t['addr:unit']}"
    return a


def wiki_title(t: dict):
    wp = t.get("wikipedia")
    if not wp:
        return None
    if wp.startswith("en:"):
        return wp[3:]
    return wp  # other language; keep the prefix so the viewer can build the URL


# ---------------------------------------------------------------- official layers
def load_fc(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def shapes_of(feats):
    geoms = []
    for f in feats:
        g = shape(f["geometry"])
        if not g.is_valid:
            g = shapely.make_valid(g)
        geoms.append(g)
    return geoms


class Terrain:
    """Optional: data/twin/terrain/terrain.json + heights.bin (uint16 LE, build_terrain.py) or heights.png → ground z (m, bilinear)."""

    def __init__(self, folder: Path):
        self.ok = False
        self.m = {}
        meta = folder / "terrain.json"
        if not meta.exists():
            return
        try:
            self.m = json.loads(meta.read_text())
            W, H = int(self.m["w"]), int(self.m["h"])
            if self.m.get("bin"):
                raw = np.fromfile(folder / self.m["bin"], dtype="<u2")
                if raw.size != W * H:
                    raise ValueError(f"heights.bin has {raw.size} samples, expected {W}x{H}")
                self.arr = raw.reshape(H, W).astype(np.float32)
            else:
                from PIL import Image
                self.arr = np.array(Image.open(folder / "heights.png"), dtype=np.float32)
            self.h, self.w = self.arr.shape[:2]
            self.scale, self.offset = float(self.m.get("scale", 0.1)), float(self.m.get("offset", 0))
            self.ok = True
            log("terrain loaded", self.m.get("source"), self.arr.shape, "range", self.m.get("height_range_m"))
        except Exception as e:  # pragma: no cover
            log("terrain unreadable:", e)

    def z(self, lon, lat):
        if not self.ok:
            return 0.0
        w, s, e, n = self.m["bbox"]
        fx = (lon - w) / (e - w) * self.w - 0.5
        fy = (n - lat) / (n - s) * self.h - 0.5
        if not (-0.5 <= fx <= self.w - 0.5 and -0.5 <= fy <= self.h - 0.5):
            return 0.0
        x0 = min(max(int(math.floor(fx)), 0), self.w - 1); y0 = min(max(int(math.floor(fy)), 0), self.h - 1)
        x1 = min(x0 + 1, self.w - 1); y1 = min(y0 + 1, self.h - 1)
        tx = min(max(fx - x0, 0.0), 1.0); ty = min(max(fy - y0, 0.0), 1.0)
        a = self.arr
        v = (a[y0, x0] * (1 - tx) + a[y0, x1] * tx) * (1 - ty) + (a[y1, x0] * (1 - tx) + a[y1, x1] * tx) * ty
        return round(max(float(v) * self.scale + self.offset, 0.0), 1)


class SGMask:
    """Singapore = union of the URA planning areas buffered 1 km (covers Tekong, Ubin, Jurong Island, the southern islands),
    rasterised at ~55 m so point / vertex tests are O(1). Features with no vertex inside are 'outside Singapore'."""
    RES = 0.0005

    def __init__(self):
        pa = load_fc(GEO / "planning_areas.geojson")
        self.geom = shapely.unary_union(shapes_of(pa)).buffer(1000 / 111320.0)
        self.w, self.s = BOX_B[0], BOX_B[1]
        self.nx = int(math.ceil((BOX_B[2] - BOX_B[0]) / self.RES)); self.ny = int(math.ceil((BOX_B[3] - BOX_B[1]) / self.RES))
        xs = self.w + (np.arange(self.nx) + 0.5) * self.RES
        ys = self.s + (np.arange(self.ny) + 0.5) * self.RES
        X, Y = np.meshgrid(xs, ys)
        shapely.prepare(self.geom)
        self.mask = shapely.contains_xy(self.geom, X.ravel(), Y.ravel()).reshape(self.ny, self.nx)
        self.n_dropped = Counter()
        log(f"SG mask: {len(pa)} planning areas + 1 km buffer → {self.nx}x{self.ny} cells, {int(self.mask.sum())} inside")

    def inside(self, x, y) -> bool:
        i = int((x - self.w) / self.RES); j = int((y - self.s) / self.RES)
        return 0 <= i < self.nx and 0 <= j < self.ny and bool(self.mask[j, i])

    def any_inside(self, coords) -> bool:
        a = np.asarray(coords, dtype=float)
        if a.ndim != 2 or len(a) == 0:
            return False
        i = np.floor((a[:, 0] - self.w) / self.RES).astype(int); j = np.floor((a[:, 1] - self.s) / self.RES).astype(int)
        ok = (i >= 0) & (i < self.nx) & (j >= 0) & (j < self.ny)
        if not ok.any():
            return False
        return bool(self.mask[j[ok], i[ok]].any())

    def touches(self, g: dict, layer: str) -> bool:
        r = self.any_inside(flat_coords(g))
        if not r:
            self.n_dropped[layer] += 1
        return r


SG: SGMask | None = None  # built once in main()


# ---------------------------------------------------------------- §3.1 buildings
HOUSE = {"house", "detached", "semidetached_house", "terrace", "bungalow", "villa", "hut", "cabin", "static_caravan", "ger",
         "houseboat", "farm", "farm_auxiliary"}
CLASS_BY_TAG = {
    "apartments": "residential", "residential": "residential", "dormitory": "residential", "condominium": "condo",
    "commercial": "commercial", "office": "office", "retail": "retail", "kiosk": "retail", "supermarket": "retail", "shop": "retail",
    "hotel": "hotel", "industrial": "industrial", "manufacture": "industrial", "factory": "industrial", "works": "industrial",
    "warehouse": "warehouse", "storage_tank": "industrial", "silo": "industrial", "hangar": "transport",
    "civic": "civic", "public": "civic", "government": "civic", "townhall": "civic", "fire_station": "civic", "police": "civic",
    "courthouse": "civic", "community_centre": "civic", "library": "civic", "museum": "civic", "theatre": "civic",
    "school": "education", "university": "education", "college": "education", "kindergarten": "education",
    "hospital": "health", "clinic": "health", "healthcare": "health", "nursing_home": "health",
    "church": "religious", "mosque": "religious", "temple": "religious", "synagogue": "religious", "religious": "religious",
    "chapel": "religious", "shrine": "religious", "cathedral": "religious", "monastery": "religious",
    "train_station": "transport", "transportation": "transport", "station": "transport", "bus_station": "transport",
    "terminal": "transport", "ferry_terminal": "transport", "airport": "transport",
    "military": "military", "bunker": "military", "barracks": "military",
    "service": "utility", "utility": "utility", "transformer_tower": "utility", "water_tower": "utility", "substation": "utility",
    "power": "utility", "pumping_station": "utility", "reservoir_covered": "utility",
    "parking": "parking", "garage": "parking", "garages": "parking", "carport": "parking", "multi-storey_car_park": "parking",
}
AMENITY_CLASS = {"police": "civic", "fire_station": "civic", "townhall": "civic", "courthouse": "civic", "community_centre": "civic",
                 "library": "civic", "post_office": "civic", "social_facility": "civic", "embassy": "civic", "public_building": "civic",
                 "school": "education", "university": "education", "college": "education", "kindergarten": "education",
                 "hospital": "health", "clinic": "health", "doctors": "health", "dentist": "health", "nursing_home": "health",
                 "place_of_worship": "religious", "bus_station": "transport", "ferry_terminal": "transport", "parking": "parking",
                 "marketplace": "retail", "food_court": "retail", "restaurant": "retail", "cafe": "retail", "fuel": "retail",
                 "theatre": "civic", "arts_centre": "civic", "cinema": "commercial", "bank": "commercial"}
LU_CLASS = {"RESIDENTIAL": "residential", "RESIDENTIAL WITH COMMERCIAL AT 1ST STOREY": "residential", "COMMERCIAL": "commercial",
            "COMMERCIAL & RESIDENTIAL": "commercial", "COMMERCIAL / INSTITUTION": "commercial", "HOTEL": "hotel",
            "BUSINESS 1": "industrial", "BUSINESS 2": "industrial", "BUSINESS 1 - WHITE": "industrial", "BUSINESS 2 - WHITE": "industrial",
            "BUSINESS PARK": "office", "BUSINESS PARK - WHITE": "office", "EDUCATIONAL INSTITUTION": "education",
            "HEALTH & MEDICAL CARE": "health", "PLACE OF WORSHIP": "religious", "CIVIC & COMMUNITY INSTITUTION": "civic",
            "UTILITY": "utility", "PORT / AIRPORT": "transport", "TRANSPORT FACILITIES": "transport", "SPECIAL USE": "military",
            "MASS RAPID TRANSIT": "transport", "LIGHT RAPID TRANSIT": "transport"}
DEFAULT_H = {"house": 7.0, "hdb": 37.0, "industrial": 10.0, "warehouse": 10.0, "parking": 10.0, "utility": 6.0, "religious": 12.0,
             "transport": 8.0, "retail": 6.0, "education": 12.0, "health": 15.0, "civic": 12.0, "hotel": 30.0, "office": 30.0,
             "commercial": 15.0, "condo": 40.0, "residential": 20.0, "military": 6.0, "other": 10.0}
HDB_NAME = re.compile(r"^(blk|block)\s*\d", re.I)
UNIT_NAME = re.compile(r"^[#\d\-/ .]+$")  # "#01-01", "12A" … not a building name for the search index
BLD_INDEX = None  # (STRtree of OSM building polygons, ids) — filled by build_buildings, reused by build_pois


def classify(t: dict, lu: str | None, is_hdb: bool) -> str:
    if is_hdb:
        return "hdb"
    b = t.get("building") or "yes"
    if b in HOUSE:
        return "house"
    if b == "apartments":
        n = t.get("name") or ""
        if HDB_NAME.match(n):
            return "hdb"
        return "condo" if n else "residential"
    if t.get("tourism") in {"hotel", "hostel", "motel", "guest_house", "resort"}:
        return "hotel"
    if b in CLASS_BY_TAG:
        return CLASS_BY_TAG[b]
    if t.get("power"):
        return "utility"
    if t.get("military"):
        return "military"
    if t.get("amenity") in AMENITY_CLASS:
        return AMENITY_CLASS[t["amenity"]]
    if t.get("office"):
        return "office"
    if t.get("shop"):
        return "retail"
    if t.get("public_transport") or t.get("railway") or t.get("aeroway"):
        return "transport"
    if t.get("religion"):
        return "religious"
    if t.get("healthcare"):
        return "health"
    if t.get("government"):
        return "civic"
    if b in {"roof", "shelter", "canopy", "shed", "construction", "ruins", "tent", "greenhouse", "grandstand", "pavilion", "bridge"}:
        return "other"
    if lu in LU_CLASS:
        return LU_CLASS[lu]
    return "other"


def build_buildings(raw: Path, out: Path, osm_date: str, terrain: Terrain) -> dict:
    log("buildings: reading OSM polygons")
    recs = list(ndjson(raw, "buildings"))
    geoms = []
    bad = 0
    for r in recs:
        try:
            g = shape(r["g"])
            if not g.is_valid:
                g = shapely.make_valid(g)
            if g.is_empty or g.geom_type not in ("Polygon", "MultiPolygon", "GeometryCollection"):
                g = g.buffer(0)
        except Exception:
            g = Point(0, 0); bad += 1
        geoms.append(g)
    garr = np.array(geoms, dtype=object)
    log(f"buildings: {len(recs)} polygons ({bad} unreadable)")

    # ---- HDB join by footprint overlap
    hdb = load_fc(GEO / "hdb_blocks.geojson")
    hdb_geoms = shapes_of(hdb)
    tree = STRtree(garr)
    global BLD_INDEX
    BLD_INDEX = (tree, [r["id"] for r in recs])
    hdb_for: dict[int, tuple[float, dict]] = {}       # osm idx -> (overlap, hdb props)
    hdb_also: dict[int, list] = defaultdict(list)
    covered = set()
    for hi, (hf, hg) in enumerate(zip(hdb, hdb_geoms)):
        ha = hg.area
        if ha <= 0:
            continue
        best, best_ov = None, 0.0
        for oi in tree.query(hg, predicate="intersects"):
            og = garr[oi]
            try:
                inter = og.intersection(hg).area
            except Exception:
                continue
            ov = inter / ha
            ov2 = inter / og.area if og.area > 0 else 0
            if ov >= 0.35 or ov2 >= 0.5:
                covered.add(hi)
            if ov > best_ov:
                best, best_ov = int(oi), ov
        if best is not None and hi in covered:
            p = hf["properties"]
            if best in hdb_for:
                if best_ov > hdb_for[best][0]:
                    hdb_also[best].append(hdb_for[best][1]["blk"]); hdb_for[best] = (best_ov, p)
                else:
                    hdb_also[best].append(p["blk"])
            else:
                hdb_for[best] = (best_ov, p)
    uncovered = [i for i in range(len(hdb)) if i not in covered]
    log(f"buildings: HDB blocks {len(hdb)} → joined to {len(hdb_for)} OSM polygons; {len(uncovered)} official footprints without OSM polygon")

    # ---- planning area / subzone / land use by centroid (vectorised STRtree queries)
    cents = shapely.centroid(garr)
    hdb_cents = shapely.centroid(np.array([hdb_geoms[i] for i in uncovered], dtype=object)) if uncovered else np.array([], dtype=object)
    allc = np.concatenate([cents, hdb_cents]) if len(hdb_cents) else cents
    sub = load_fc(GEO / "subzones.geojson"); sub_g = shapes_of(sub)
    pa = load_fc(GEO / "planning_areas.geojson"); pa_g = shapes_of(pa)
    lu = load_fc(GEO / "landuse.geojson")
    lu_parts, lu_cls = [], []
    for f in lu:
        g = shape(f["geometry"])
        parts = g.geoms if hasattr(g, "geoms") else [g]
        for p in parts:
            if not p.is_valid:
                p = shapely.make_valid(p)
            lu_parts.append(p); lu_cls.append(f["properties"]["land_use"])
    n = len(allc)
    sz_of = [None] * n; pa_of = [None] * n; lu_of = [None] * n
    pi, gi = STRtree(sub_g).query(allc, predicate="within")
    for a, b in zip(pi.tolist(), gi.tolist()):
        sz_of[a] = sub[b]["properties"]["name"]; pa_of[a] = sub[b]["properties"]["planning_area"]
    pi, gi = STRtree(pa_g).query(allc, predicate="within")
    for a, b in zip(pi.tolist(), gi.tolist()):
        if pa_of[a] is None:
            pa_of[a] = pa[b]["properties"]["name"]
    pi, gi = STRtree(lu_parts).query(allc, predicate="within")
    for a, b in zip(pi.tolist(), gi.tolist()):
        lu_of[a] = lu_cls[b]
    log(f"buildings: joined planning area for {sum(1 for x in pa_of if x)}/{n}, land use for {sum(1 for x in lu_of if x)}/{n}")

    # ---- assemble compact features
    ts = TileSet(out / "bld", "b", src=f"osm {osm_date}")
    names, stats_cls, hist = [], Counter(), Counter()
    n_named = n_htag = n_est = n_outside = 0

    def rings_of(g):
        if g["type"] == "Polygon":
            return [g["coordinates"]]
        return g["coordinates"]  # MultiPolygon: list of polygons (each list of rings)

    zmin, zmax = [1e9], [-1e9]

    def push(feat, g):
        """Tiles the feature; returns the id the search index must use (first part id for MultiPolygons, Additions 12-24)."""
        bb = geom_bbox(g)
        polys = rings_of(g)
        z = feat.get("z", 0)
        if z < zmin[0]: zmin[0] = z
        if z > zmax[0]: zmax[0] = z
        if len(polys) == 1:
            feat["p"] = polys[0]
            ts.add(feat, bb, ["p"], "rings")
            return feat["i"]
        for k, rings in enumerate(polys):  # MultiPolygon → one feature per part (id suffixed) so the viewer extrudes each
            f2 = dict(feat); f2["i"] = f"{feat['i']}_{k}"; f2["p"] = rings
            ts.add(f2, ring_bbox(rings[0]), ["p"], "rings")
        return f"{feat['i']}_0"

    n_edge = 0
    for idx, r in enumerate(recs):
        t = r["t"]
        hdbp = hdb_for.get(idx, (0, None))[1]
        is_hdb = hdbp is not None
        if not is_hdb and not inside(geom_bbox(r["g"])):
            n_edge += 1  # polygon crosses the grid edge (JB / Batam fringe kept by the ETL bbox filter) → not tiled
            continue
        c = classify(t, lu_of[idx], is_hdb)
        h = parse_num(t.get("height"), 1, 400)
        lv = parse_num(t.get("building:levels"), 1, 150)
        if c == "residential" and pa_of[idx] is not None and ((lv or 0) >= 4 or (h or 0) >= 13 or t.get("name")):
            c = "condo"  # non-HDB high-rise residential inside Singapore = private condominium
        he = 0
        if h is not None:
            n_htag += 1
        elif lv is not None:
            h, he = lv * 3.3 + 1, 1
        elif t.get("est_height") and parse_num(t.get("est_height"), 1, 400):
            h, he = parse_num(t.get("est_height"), 1, 400), 1
        elif is_hdb and hdbp.get("storeys"):
            h, he = hdbp["storeys"] * 2.9 + 1, 1
        else:
            h, he = DEFAULT_H.get(c, 10.0), 1
        if he:
            n_est += 1
        mh = parse_num(t.get("min_height"), 0, 300)
        if mh is None and parse_num(t.get("building:min_level"), 0, 100):
            mh = parse_num(t.get("building:min_level"), 0, 100) * 3.3
        nm = name_of(t)
        if not nm and is_hdb:
            nm = f"Blk {hdbp['blk']} {hdbp['street']}"
        cx, cy = cents[idx].x, cents[idx].y
        feat = {"i": r["id"], "n": nm, "h": fnum(h), "he": he, "l": int(lv) if lv else (hdbp.get("storeys") if is_hdb else None),
                "mh": fnum(mh) if mh else 0, "t": t.get("building") or "yes", "c": c, "z": terrain.z(cx, cy),
                "a": address_of(t) or (f"{hdbp['blk']} {hdbp['street']}, {hdbp['postal']}" if is_hdb else None),
                "y": parse_year(t.get("start_date")) or (hdbp.get("year") if is_hdb else None),
                "w": t.get("wikidata"), "wp": wiki_title(t), "pa": pa_of[idx], "sz": sz_of[idx], "lu": lu_of[idx]}
        if is_hdb:
            feat["hdb"] = {"blk": hdbp["blk"], "street": hdbp["street"], "storeys": hdbp["storeys"], "units": hdbp["units"],
                           "year": hdbp["year"], "town": hdbp["town"], "postal": hdbp["postal"], "eid": hdbp["entity_id"]}
            if hdb_also.get(idx):
                feat["hdb"]["also"] = hdb_also[idx]
        for k in ("mh",):
            if not feat[k]:
                feat[k] = 0
        for extra, key in (("alt_name", "an"), ("name:en", "ne"), ("architect", "arch"), ("description", "d"), ("operator", "op"),
                           ("roof:shape", "roof"), ("levels:underground", "lu_lv"), ("building:levels:underground", "lu_lv")):
            if t.get(extra) and (key != "ne" or t.get(extra) != nm):
                feat.setdefault(key, t[extra])
        outside = pa_of[idx] is None and not is_hdb
        if outside:
            feat["x"] = 1  # outside every URA planning area → Johor Bahru / Batam parts of the extract
            n_outside += 1
        feat = {k: v for k, v in feat.items() if v is not None}
        first_id = push(feat, r["g"])
        stats_cls[c] += 1
        hist[min(int(h // 10) * 10, 300)] += 1
        if nm and not outside and not UNIT_NAME.match(nm):
            n_named += 1
            names.append([nm, round(cx, 5), round(cy, 5), "%d_%d" % tile_of(cx, cy), first_id, c, 1 if is_hdb else 0])

    # ---- official HDB footprints with no OSM polygon
    for k, hi in enumerate(uncovered):
        p = hdb[hi]["properties"]; g = hdb[hi]["geometry"]
        j = len(recs) + k
        c = hdb_cents[k]
        nm = f"Blk {p['blk']} {p['street']}"
        feat = {"i": f"hdb{p['entity_id']}", "n": nm, "h": fnum(p["storeys"] * 2.9 + 1) if p.get("storeys") else DEFAULT_H["hdb"], "he": 1,
                "l": p.get("storeys"), "mh": 0, "t": "apartments", "c": "hdb", "z": terrain.z(c.x, c.y),
                "a": f"{p['blk']} {p['street']}, {p['postal']}", "y": p.get("year"), "pa": pa_of[j] or p.get("planning_area"),
                "sz": sz_of[j], "lu": lu_of[j],
                "hdb": {"blk": p["blk"], "street": p["street"], "storeys": p["storeys"], "units": p["units"], "year": p["year"],
                        "town": p["town"], "postal": p["postal"], "eid": p["entity_id"]}}
        feat = {k2: v for k2, v in feat.items() if v is not None}
        first_id = push(feat, g)
        stats_cls["hdb"] += 1; n_est += 1; n_named += 1
        hist[min(int(feat["h"] // 10) * 10, 300)] += 1
        names.append([nm, round(c.x, 5), round(c.y, 5), "%d_%d" % tile_of(c.x, c.y), first_id, "hdb", 1])

    res = ts.write()
    log(f"buildings: {n_edge} polygons crossing the grid edge dropped")
    # names index: ≤60k rows — non-HDB names first, then HDB block names
    names.sort(key=lambda r: (r[6], r[0]))
    names = [r[:6] for r in names[:60000]]
    nb = write_json(out / "bld/names.json", names)
    total = len(recs) + len(uncovered) - n_edge
    sg_total = total - n_outside
    stats = {"total": total, "singapore": sg_total, "outside_sg_planning_areas": n_outside, "osm_polygons": len(recs), "hdb_only_footprints": len(uncovered),
             "hdb_joined": len(hdb_for), "named": n_named, "named_share": round(n_named / sg_total, 3), "with_height_tag": n_htag,
             "estimated_height": n_est, "estimated_share": round(n_est / total, 3), "by_class": dict(stats_cls.most_common()),
             "height_hist_m": {f"{k}-{k+10}" if k < 300 else "300+": v for k, v in sorted(hist.items())},
             "names_rows": len(names), "src": f"OpenStreetMap {osm_date} + HDB (data.gov.sg) + URA planning areas / subzones / Master Plan land use",
             "z_range_m": [round(zmin[0], 1), round(zmax[0], 1)] if total else [0, 0], "z_source": terrain.m.get("source") if terrain.ok else None,
             "tiles": res["tiles"], "bytes": res["bytes"] + nb}
    sb = write_json(out / "bld/stats.json", stats)
    log(f"buildings: total {total} (outside SG planning areas {n_outside}) named {n_named} height-tag {n_htag} est {n_est} hdb_joined {len(hdb_for)} "
        f"z {stats['z_range_m']} tiles {res['tiles']} bytes {res['bytes']+nb+sb}")
    return {"total": total, "singapore": sg_total, "outside_sg": n_outside, "named": n_named, "with_height_tag": n_htag, "estimated": n_est, "hdb_joined": len(hdb_for),
            "hdb_only_footprints": len(uncovered), "grid_edge_dropped": n_edge, "z_range_m": stats["z_range_m"], "tiles": res["tiles"], "bytes": res["bytes"] + nb + sb}


# ---------------------------------------------------------------- §3.2 roads
CLASS_MAP = {"bus_guideway": "busway", "track": "path", "bridleway": "path", "corridor": "footway", "road": "unclassified", "raceway": "service"}
GRAPH_CLASSES = ["motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
                 "tertiary", "tertiary_link", "residential", "unclassified", "living_street", "service", "busway"]
MAJOR = {"motorway", "trunk", "primary", "secondary", "tertiary", "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}
WALK = {"footway", "steps", "path", "pedestrian", "living_street", "corridor"}
BOX = shapely.box(LON0, LAT0, LON0 + (TX_MAX + 1) * CELL, LAT0 + (TY_MAX + 1) * CELL)
BOX_B = BOX.bounds


def inside(bb):
    return bb[0] >= BOX_B[0] and bb[1] >= BOX_B[1] and bb[2] <= BOX_B[2] and bb[3] <= BOX_B[3]


def clip_geom(g: dict):
    """GeoJSON geometry → GeoJSON clipped to the grid box (None if nothing left)."""
    bb = geom_bbox(g)
    if inside(bb):
        track_extent(bb)
        return g
    if bb[2] < BOX_B[0] or bb[0] > BOX_B[2] or bb[3] < BOX_B[1] or bb[1] > BOX_B[3]:
        return None
    track_extent((max(bb[0], BOX_B[0]), max(bb[1], BOX_B[1]), min(bb[2], BOX_B[2]), min(bb[3], BOX_B[3])))
    try:
        s = shape(g)
        if not s.is_valid:
            s = shapely.make_valid(s)
        c = s.intersection(BOX)
        if c.is_empty:
            return None
        if c.geom_type == "GeometryCollection":
            parts = [p for p in c.geoms if p.geom_type in ("Polygon", "MultiPolygon", "LineString", "MultiLineString")]
            if not parts:
                return None
            c = parts[0] if len(parts) == 1 else shapely.unary_union(parts)
        return json.loads(shapely.to_geojson(c))
    except Exception:
        return None


def parse_speed(v):
    if not v:
        return None
    x = parse_num(v, 5, 200)
    if x is None:
        return None
    if "mph" in str(v).lower():
        x *= 1.609
    return int(round(x))


def layer_depth_road(layer):
    ly = parse_int(layer, -10, 10) if layer is not None else None
    if ly is None or ly >= 0:
        return -12, "default"
    return -(10 * (-ly) + 2), "osm_layer"


def build_roads(raw: Path, out: Path, osm_date: str) -> dict:
    log("roads: reading")
    ts = TileSet(out / "roads", "r", src=f"osm {osm_date}")
    construction = []
    graph_ways = []          # (way_id int, class idx, oneway, lanes, maxspeed, name, node ids, coords)
    node_use = Counter()
    major_named = {}         # node id -> set(names)  for junction signage
    node_xy = {}
    tunnels, ped_ug = [], []
    dropped = 0
    n_tiles_feats = 0
    outside_sg = 0
    dropped_graph_nodes: set[int] = set()   # node ids of drivable ways entirely outside Singapore (JB / Batam)
    for r in ndjson(raw, "roads"):
        t = r["t"]; hw = t.get("highway")
        coords = r["g"]["coordinates"]
        bb = ring_bbox(coords)
        if not inside(bb):
            dropped += 1
            continue
        nodes = r["nodes"]
        c = CLASS_MAP.get(hw, hw)
        wid = int(r["id"][1:])
        if SG is not None and not SG.any_inside(coords):
            outside_sg += 1
            if c in GRAPH_CLASSES:
                dropped_graph_nodes.update(nodes)
            continue
        nm = t.get("name") or t.get("name:en")
        if hw == "construction":
            construction.append({"type": "Feature", "geometry": r["g"], "properties": {"id": r["id"], "name": nm, "construction": t.get("construction"),
                                                                                         "ref": t.get("ref"), "source": "OpenStreetMap"}})
            continue
        ow_raw = (t.get("oneway") or "").lower()
        ow = 1 if ow_raw in ("yes", "1", "true") or t.get("junction") in ("roundabout", "circular") and ow_raw not in ("no", "0") else 0
        if ow_raw in ("-1", "reverse"):
            coords = coords[::-1]; nodes = nodes[::-1]; ow = 1
        tun = t.get("tunnel")
        tn = 1 if tun in ("yes", "building_passage", "covered", "corridor") else 0
        br = 1 if t.get("bridge") not in (None, "no") else 0
        ly = parse_int(t.get("layer"), -10, 10) or 0
        dest = None
        if t.get("destination") or t.get("destination:ref"):
            parts = []
            if t.get("destination:ref"):
                parts.append(t["destination:ref"].replace(";", " / "))
            if t.get("destination"):
                parts.append(t["destination"].replace(";", " · "))
            dest = " — ".join(parts)
        lanes = parse_int(t.get("lanes"), 1, 20)
        ms = parse_speed(t.get("maxspeed"))
        feat = {"i": r["id"], "n": nm, "ref": t.get("ref"), "c": c, "l": lanes, "ms": ms, "ow": ow, "tn": tn, "br": br, "ly": ly, "dest": dest, "p": coords}
        if t.get("junction"):
            feat["j"] = t["junction"]
        if t.get("service"):
            feat["sv"] = t["service"]
        if t.get("level") is not None:
            feat["lv"] = t["level"]
        ts.add(feat, bb, ["p"], "line")
        n_tiles_feats += 1
        # ---- graph
        if c in GRAPH_CLASSES and t.get("motor_vehicle") != "no" and t.get("motorcar") != "no" \
                and not (c == "service" and t.get("service") in ("parking_aisle", "driveway", "drive-through", "emergency_access")):
            graph_ways.append((wid, GRAPH_CLASSES.index(c), ow, lanes, ms, nm, nodes, coords))
            for nid in nodes:
                node_use[nid] += 1
        # ---- junction signage
        if c in MAJOR and nm:
            for nid, xy in zip(nodes, coords):
                s = major_named.get(nid)
                if s is None:
                    major_named[nid] = {nm}; node_xy[nid] = xy
                else:
                    s.add(nm)
        # ---- underground
        if tun in ("yes", "building_passage") and c in MAJOR:
            d, dsrc = layer_depth_road(t.get("layer"))
            tunnels.append((nm, t.get("ref"), c, d, dsrc, coords, parse_year(t.get("start_date") or t.get("opening_date")), r["id"]))
        if c in WALK or hw in ("corridor", "elevator"):
            lv = level_min(t.get("level"))
            ug = tun in ("yes", "building_passage") or (lv is not None and lv < 0) or t.get("location") == "underground" \
                or (t.get("indoor") in ("yes", "corridor") and ly < 0) or (t.get("covered") == "yes" and ly < 0)
            if ug:
                kind = "tunnel" if tun == "yes" else "building_passage" if tun == "building_passage" else "indoor" if t.get("indoor") else "underpass"
                depth = (lv * 4 - 2) if lv is not None and lv < 0 else (-(10 * -ly + 2) if ly < 0 else -6)
                ped_ug.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": coords},
                               "properties": {"id": r["id"], "name": nm, "kind": kind, "highway": hw, "level": t.get("level"), "layer": ly,
                                              "depth_m": depth, "length_m": round(line_len(coords), 1), "source": "OpenStreetMap"}})
    res = ts.write()
    log(f"roads: {n_tiles_feats} ways tiled ({dropped} outside grid, {outside_sg} outside Singapore+1 km dropped), {len(construction)} under construction")
    write_json(out / "roads/construction.json", {"type": "FeatureCollection", "features": construction, "source": "OpenStreetMap"})

    # ---- graph: dense nodes, simplify pure shape nodes (deviation ≤ 1 m), per-segment edges
    log("roads: graph")
    nid_map: dict[int, int] = {}
    nodes_flat: list[float] = []
    edges = []
    names = {}
    signal_ids = set()
    for r in ndjson(raw, "road_nodes"):
        if r["t"].get("highway") == "traffic_signals":
            signal_ids.add(int(r["id"][1:]))
    TOL = 1.0 / 111320.0  # ≈1 m in degrees

    def dense(nid, xy):
        k = nid_map.get(nid)
        if k is None:
            k = len(nodes_flat) // 2
            nid_map[nid] = k
            nodes_flat.append(round(xy[0], 6)); nodes_flat.append(round(xy[1], 6))
        return k

    removed = 0
    for wid, ci, ow, lanes, ms, nm, nodes, coords in graph_ways:
        if len(nodes) < 2:
            continue
        # anchors = endpoints, shared nodes, signals; simplify runs between anchors
        keep = [i for i, nid in enumerate(nodes) if i == 0 or i == len(nodes) - 1 or node_use[nid] > 1 or nid in signal_ids]
        out_idx = []
        for a, b in zip(keep, keep[1:]):
            out_idx.append(a)
            if b - a > 1:
                seg = coords[a:b + 1]
                simp = shapely.LineString(seg).simplify(TOL, preserve_topology=False)
                kept = set(map(tuple, simp.coords))
                for i in range(a + 1, b):
                    if tuple(coords[i]) in kept:
                        out_idx.append(i)
                    else:
                        removed += 1
        out_idx.append(keep[-1])
        if nm:
            names[str(wid)] = nm
        for i, j in zip(out_idx, out_idx[1:]):
            a = dense(nodes[i], coords[i]); b = dense(nodes[j], coords[j])
            if a == b:
                continue
            edges.append([a, b, ci, ow, round(haversine(*coords[i], *coords[j]), 1), lanes, ms, wid])
    # ---- connectivity: weak components (union-find); drop islands < MIN_COMP nodes, re-index densely, rank components by size
    MIN_COMP = 20
    n0 = len(nodes_flat) // 2
    parent = list(range(n0))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for a, b, *_ in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    roots = [find(i) for i in range(n0)]
    size = Counter(roots)
    n_comp_before = len(size)
    largest_before = max(size.values()) / n0 if n0 else 0
    keep_roots = {r for r, k in size.items() if k >= MIN_COMP}
    rank = {r: i for i, (r, _) in enumerate(sorted(((r, k) for r, k in size.items() if r in keep_roots), key=lambda x: -x[1]))}
    remap = {}
    new_nodes: list[float] = []
    comp_of: list[int] = []
    for i in range(n0):
        r = roots[i]
        if r in keep_roots:
            remap[i] = len(new_nodes) // 2
            new_nodes.append(nodes_flat[2 * i]); new_nodes.append(nodes_flat[2 * i + 1])
            comp_of.append(rank[r])
    new_edges = [[remap[a], remap[b], *rest] for a, b, *rest in edges if a in remap and b in remap]
    dropped_nodes = n0 - len(remap)
    comp_sizes = sorted(size[r] for r in keep_roots)[::-1]
    nodes_flat, edges = new_nodes, new_edges
    nid_map = {nid: remap[k] for nid, k in nid_map.items() if k in remap}
    n_nodes = len(nodes_flat) // 2
    jb_removed = len(dropped_graph_nodes - set(nid_map.keys()))
    still_outside = 0
    if SG is not None:
        for k in range(n_nodes):
            if not SG.inside(nodes_flat[2 * k], nodes_flat[2 * k + 1]):
                still_outside += 1
    signals_idx = sorted(nid_map[s] for s in signal_ids if s in nid_map)
    graph = {"v": 1, "src": f"OpenStreetMap {osm_date}", "classes": GRAPH_CLASSES, "n_nodes": n_nodes, "n_edges": len(edges),
             "default_speed": {"motorway": 90, "trunk": 70, "primary": 60, "secondary": 50, "tertiary": 50, "residential": 40, "service": 20},
             "clip": "Singapore = URA planning areas + 1 km buffer; ways entirely outside dropped; components < %d nodes dropped" % MIN_COMP,
             "n_components": len(comp_sizes), "largest_component_share": round(comp_sizes[0] / n_nodes, 4) if n_nodes else 0,
             "component_sizes": comp_sizes[:200], "component": comp_of,
             "nodes": nodes_flat, "edges": edges, "signals": signals_idx, "names": names}
    gb = write_json(out / "roads/graph.json", graph)
    log(f"roads: graph nodes {n_nodes} edges {len(edges)} (shape nodes removed {removed}; JB/Batam nodes removed {jb_removed}; "
        f"tiny-component nodes dropped {dropped_nodes} from {n_comp_before - len(comp_sizes)} components; before: {n_comp_before} components, largest {largest_before:.1%}; "
        f"after: {len(comp_sizes)} components, largest {graph['largest_component_share']:.1%}; {still_outside} nodes still outside SG+1 km on border-crossing ways) "
        f"signals {len(signals_idx)} bytes {gb}")

    # ---- signals / crossings / exits / bus stops
    sig, cro, exits, stops = [], [], [], []
    for r in ndjson(raw, "road_nodes"):
        x, y = r["g"]["coordinates"]
        if not (BOX_B[0] <= x <= BOX_B[2] and BOX_B[1] <= y <= BOX_B[3]):
            continue
        if SG is not None and not SG.inside(x, y):
            SG.n_dropped["road_nodes"] += 1
            continue
        t = r["t"]; hw = t.get("highway")
        if hw == "traffic_signals":
            sig.append([round(x, 6), round(y, 6), r["id"]])
        elif hw == "crossing" or (hw is None and t.get("crossing")):
            cro.append([round(x, 6), round(y, 6), r["id"], t.get("crossing")])
        elif hw == "motorway_junction":
            exits.append([round(x, 6), round(y, 6), t.get("ref"), t.get("name")])
        elif hw == "bus_stop":
            stops.append([round(x, 6), round(y, 6), t.get("name"), t.get("ref") or t.get("local_ref") or t.get("asset_ref")])
    b1 = write_json(out / "roads/signals.json", sig)
    b2 = write_json(out / "roads/crossings.json", cro)
    b3 = write_json(out / "roads/exits.json", exits)
    b4 = write_json(out / "roads/bus_stops_osm.json", stops)

    # ---- junctions: nodes shared by ≥2 distinct named major roads, clustered within 80 m per name-set
    cand = defaultdict(list)
    for nid, s in major_named.items():
        if len(s) >= 2:
            cand[frozenset(s)].append(node_xy[nid])
    junctions = []
    for names_set, pts in cand.items():
        clusters = []
        for x, y in pts:
            for cl in clusters:
                if haversine(x, y, cl[0] / cl[2], cl[1] / cl[2]) < 80:
                    cl[0] += x; cl[1] += y; cl[2] += 1
                    break
            else:
                clusters.append([x, y, 1])
        for cx, cy, k in clusters:
            junctions.append({"lon": round(cx / k, 6), "lat": round(cy / k, 6), "names": sorted(names_set), "n_nodes": k})
    junctions.sort(key=lambda j: (-len(j["names"]), j["names"]))
    b5 = write_json(out / "roads/junctions.json", junctions)
    log(f"roads: signals {len(sig)} crossings {len(cro)} exits {len(exits)} bus stops {len(stops)} junctions {len(junctions)}")

    # ---- underground road tunnels merged by name/ref
    groups = defaultdict(list)
    for nm, ref, c, d, dsrc, coords, yr, wid in tunnels:
        groups[nm or ref or f"unnamed {wid}"].append((nm, ref, c, d, dsrc, coords, yr, wid))
    tun_feats = []
    for key, items in groups.items():
        depth = min(i[3] for i in items)
        dsrc = "osm_layer" if any(i[4] == "osm_layer" for i in items) else "default"
        years = [i[6] for i in items if i[6]]
        tun_feats.append({"type": "Feature", "geometry": {"type": "MultiLineString", "coordinates": [i[5] for i in items]},
                          "properties": {"name": items[0][0], "ref": next((i[1] for i in items if i[1]), None), "classes": sorted({i[2] for i in items}),
                                         "depth_m": depth, "depth_source": dsrc, "length_m": round(sum(line_len(i[5]) for i in items), 1),
                                         "opened": min(years) if years else None, "ways": len(items), "way_ids": [i[7] for i in items][:200],
                                         "source": "OpenStreetMap", "approx": False}})
    tun_feats.sort(key=lambda f: -f["properties"]["length_m"])
    b6 = write_json(out / "underground/road_tunnels.json", {"type": "FeatureCollection", "features": tun_feats,
                                                           "note": "depth_m from OSM layer (-1→-12, -2→-22, -3→-32 m); 'default' = no layer tag, -12 m assumed"})
    ped_ug.sort(key=lambda f: -f["properties"]["length_m"])
    b7 = write_json(out / "underground/pedestrian.json", {"type": "FeatureCollection", "features": ped_ug,
                                                         "note": "OSM footways with tunnel/building_passage, negative level, or underground location; depth_m default -6"})
    log(f"underground: road tunnels {len(tun_feats)} (from {len(tunnels)} ways), pedestrian links {len(ped_ug)}")
    return {"ways": n_tiles_feats, "ways_outside_sg_dropped": outside_sg, "tiles": res["tiles"], "bytes_tiles": res["bytes"], "graph_nodes": n_nodes, "graph_edges": len(edges),
            "graph_components": len(comp_sizes), "graph_largest_component_share": graph["largest_component_share"], "graph_jb_batam_nodes_removed": jb_removed,
            "graph_tiny_component_nodes_dropped": dropped_nodes, "graph_components_before_drop": n_comp_before, "graph_largest_share_before_drop": round(largest_before, 4),
            "graph_nodes_outside_sg_after": still_outside,
            "graph_bytes": gb, "signals": len(sig), "crossings": len(cro), "exits": len(exits), "bus_stops": len(stops), "junctions": len(junctions),
            "construction_ways": len(construction), "road_tunnels": len(tun_feats), "road_tunnel_ways": len(tunnels), "pedestrian_ug": len(ped_ug),
            "bytes": res["bytes"] + gb + b1 + b2 + b3 + b4 + b5 + b6 + b7}


# ---------------------------------------------------------------- §3.3 rail (non-official) + OSM rail hints for lane E2
def build_rail(raw: Path, out: Path, osm_date: str) -> dict:
    log("rail")
    official = load_fc(GEO / "mrt_lines.geojson")
    segs = []
    for f in official:
        g = shape(f["geometry"])
        segs.extend(g.geoms if hasattr(g, "geoms") else [g])
    tree = STRtree(segs)
    official_line_name = []
    for f in official:
        g = shape(f["geometry"])
        official_line_name.extend([f["properties"].get("line_name")] * (len(g.geoms) if hasattr(g, "geoms") else 1))
    NEAR = 60 / 111320.0
    ways = list(ndjson(raw, "rail"))
    other, all_feats, other_lines = [], [], []
    for r in ways:
        g = clip_geom(r["g"])
        if g is None:
            continue
        t = r["t"]
        pts = np.array([Point(x, y) for x, y in g["coordinates"]], dtype=object) if g["type"] == "LineString" else \
            np.array([Point(x, y) for part in g["coordinates"] for x, y in part], dtype=object)
        hit = tree.query(pts, predicate="dwithin", distance=NEAR)
        covered_frac = len(set(hit[0].tolist())) / max(1, len(pts))
        covered = covered_frac >= 0.5 and t.get("railway") in ("subway", "light_rail", "rail", "monorail")
        near_idx = tree.query_nearest(pts[0], max_distance=1500 / 111320.0, return_distance=False)
        near_line = official_line_name[int(near_idx[0])] if len(near_idx) else None
        ly = parse_int(t.get("layer"), -10, 10) or 0
        tun = t.get("tunnel") in ("yes", "building_passage")
        bridge = t.get("bridge") not in (None, "no")
        depth = (-(10 * -ly + 10) if ly < 0 else -20) if tun else 0
        elev = (8 + 8 * (ly - 1) if ly > 0 else 8) if bridge else 0
        props = {"id": r["id"], "name": t.get("name") or t.get("name:en"), "railway": t.get("railway"), "ref": t.get("ref"), "tunnel": t.get("tunnel"),
                 "bridge": t.get("bridge"), "layer": ly, "level": t.get("level"), "service": t.get("service"), "network": t.get("network"),
                 "operator": t.get("operator"), "construction": t.get("construction") or t.get("construction:railway"), "colour": t.get("colour"),
                 "gauge": t.get("gauge"), "electrified": t.get("electrified"), "depth_m": depth, "elev_m": elev, "official_cover": round(covered_frac, 2),
                 "covered_by_official": covered, "near_official_line": near_line, "source": "OpenStreetMap"}
        feat = {"type": "Feature", "geometry": g, "properties": props}
        all_feats.append(feat)
        if not covered and (SG is None or SG.touches(g, "rail_other")):
            nm = (props["name"] or "").lower()
            system = f"depot / yard tracks ({near_line})" if t.get("service") in ("yard", "siding", "spur", "crossover") and near_line else \
                "Sentosa Express" if "sentosa" in nm or (t.get("railway") == "monorail" and "sentosa" in (t.get("operator") or "").lower()) else \
                "Changi Airport Skytrain" if "skytrain" in nm or "changi" in nm else \
                "Rail Corridor (former KTM)" if t.get("railway") in ("abandoned", "disused") or "ktm" in nm or "keretapi" in nm else \
                props["name"] or t.get("network") or (f"{t.get('construction') or ''} under construction".strip() if t.get("railway") == "construction" else "other")
            p2 = dict(props); p2["system"] = system; p2["status"] = t.get("railway")
            p2["depth_source"] = "osm_layer" if (tun and ly < 0) else ("default" if tun else None)
            other.append({"type": "Feature", "geometry": g, "properties": p2})
            other_lines.append(shape(g))
    # stations / stops / entrances near the non-official lines
    otree = STRtree(other_lines) if other_lines else None
    other_pts, node_feats = [], []
    for r in ndjson(raw, "rail_nodes"):
        g = r["g"]; x, y = g["coordinates"]
        if not (BOX_B[0] <= x <= BOX_B[2] and BOX_B[1] <= y <= BOX_B[3]):
            continue
        t = r["t"]
        props = {"id": r["id"], "name": t.get("name") or t.get("name:en"), "railway": t.get("railway"), "ref": t.get("ref"), "network": t.get("network"),
                 "operator": t.get("operator"), "station": t.get("station"), "public_transport": t.get("public_transport"), "level": t.get("level"),
                 "layer": t.get("layer"), "wheelchair": t.get("wheelchair"), "wikidata": t.get("wikidata"), "wikipedia": t.get("wikipedia"),
                 "name_zh": t.get("name:zh"), "name_ms": t.get("name:ms"), "name_ta": t.get("name:ta"), "polygon_id": r.get("poly"), "source": "OpenStreetMap"}
        geom = r.get("polygon") or g
        node_feats.append({"type": "Feature", "geometry": geom, "properties": props})
        if otree is not None and len(otree.query(Point(x, y), predicate="dwithin", distance=150 / 111320.0)) and (SG is None or SG.inside(x, y)):
            if t.get("railway") in ("station", "stop", "halt", "subway_entrance", "platform") or t.get("public_transport") == "station":
                other_pts.append({"type": "Feature", "geometry": g, "properties": props})
    b1 = write_json(out / "rail/other.json", {"type": "FeatureCollection", "features": other + other_pts,
                                              "note": "OSM railways not matched (≥50 % of vertices within 60 m) to the official MP2025 MRT/LRT geometry: Sentosa Express, Changi Skytrain, "
                                                      "lines under construction (CRL/JRL…), the former KTM corridor; station/entrance points within 150 m of them. depth_m default -20 for tunnels."})
    b2 = write_json(out / "rail/osm_rail.json", {"type": "FeatureCollection", "features": all_feats + node_feats,
                                                 "note": "every OSM railway way (with covered_by_official flag, tunnel/layer depth hints) + every station/stop/entrance node "
                                                         "(station polygons where OSM has them) — input for lane E2's lines/stations exits."})
    log(f"rail: osm ways {len(all_feats)} → other {len(other)} lines + {len(other_pts)} points; osm_rail nodes {len(node_feats)}")
    return {"osm_rail_ways": len(all_feats), "other_lines": len(other), "other_points": len(other_pts), "rail_nodes": len(node_feats), "bytes": b1 + b2}


# ---------------------------------------------------------------- §3.5 utilities
def props_from(t: dict, keys, **fixed):
    p = {k.replace(":", "_"): t[k] for k in keys if t.get(k) is not None}
    p.update({k: v for k, v in fixed.items() if v is not None})
    return p


def kv_of(v):
    if not v:
        return None
    vals = [parse_num(x) for x in str(v).split(";")]
    vals = [x / 1000 for x in vals if x]
    return round(max(vals), 1) if vals else None


def build_utilities(raw: Path, out: Path) -> dict:
    log("utilities")
    power = []
    for r in ndjson(raw, "power"):
        if SG is not None and not SG.touches(r["g"], "power"):
            continue
        g = clip_geom(r["g"])
        if g is None:
            continue
        t = r["t"]
        kind = t.get("power") or ("cable_submarine" if t.get("seamark:type") == "cable_submarine" else "other")
        p = props_from(t, ["voltage", "operator", "name", "location", "cables", "circuits", "frequency", "substation", "ref", "layer", "tunnel",
                           "plant:source", "plant:method", "generator:source", "generator:method", "generator:type", "start_date", "wikidata", "description"],
                       id=r["id"], kind=kind, output=t.get("plant:output:electricity") or t.get("generator:output:electricity"),
                       voltage_kv=kv_of(t.get("voltage")), source="OpenStreetMap")
        power.append({"type": "Feature", "geometry": g, "properties": p})
    b1 = write_json(out / "utilities/power.json", {"type": "FeatureCollection", "features": power})
    kinds = Counter(f["properties"]["kind"] for f in power)

    water = []
    PLANT_RX = (("newater", "newater_plant"), ("desalination", "desalination_plant"), ("water reclamation", "water_reclamation_plant"),
                ("waterworks", "waterworks"), ("water works", "waterworks"))
    for r in ndjson(raw, "water"):
        if SG is not None and not SG.touches(r["g"], "water"):
            continue
        g = clip_geom(r["g"])
        if g is None:
            continue
        t = r["t"]; nm = (t.get("name") or "")
        kind = None
        low = nm.lower()
        for rx, k in PLANT_RX:
            if rx in low:
                kind = k
        if kind is None:
            if t.get("water") == "reservoir" or t.get("landuse") == "reservoir" or ("reservoir" in low and t.get("natural") == "water"):
                kind = "reservoir"
            elif t.get("man_made") == "storage_tank":
                if (t.get("content") or "") not in ("water", "drinking_water", "sewage", "wastewater") and "water" not in low:
                    continue  # oil/chemical tanks are industrial, not water
                kind = "water_tank"
            elif t.get("man_made") in ("water_works",):
                kind = "waterworks"
            elif t.get("man_made") == "reservoir_covered":
                kind = "service_reservoir"
            elif t.get("man_made"):
                kind = t["man_made"]
            elif t.get("waterway"):
                kind = t["waterway"]
            elif t.get("natural") == "water":
                kind = t.get("water") or "water"
            elif t.get("landuse"):
                kind = t["landuse"]
            else:
                kind = "water"
        p = props_from(t, ["operator", "capacity", "intermittent", "tunnel", "layer", "width", "covered", "water", "waterway", "man_made", "natural",
                           "landuse", "content", "wikidata", "wikipedia", "start_date", "description", "salt", "depth", "seamark:type", "lock", "dam"],
                       id=r["id"], kind=kind, name=t.get("name") or t.get("name:en"), source="OpenStreetMap")
        water.append({"type": "Feature", "geometry": g, "properties": p})
    b2 = write_json(out / "utilities/water.json", {"type": "FeatureCollection", "features": water})
    wk = Counter(f["properties"]["kind"] for f in water)

    pipes = []
    for r in ndjson(raw, "pipelines"):
        if SG is not None and not SG.touches(r["g"], "pipelines"):
            continue
        g = clip_geom(r["g"])
        if g is None:
            continue
        t = r["t"]
        kind = "pipeline" if t.get("man_made") == "pipeline" else "pipeline_submarine" if t.get("seamark:type") == "pipeline_submarine" else t.get("pipeline") or "pipeline"
        loc = t.get("location")
        depth = -3 if loc in ("underground",) else None
        p = props_from(t, ["substance", "location", "operator", "name", "diameter", "pressure", "layer", "tunnel", "usage", "type", "depth", "ref",
                           "construction", "material", "start_date", "description", "seamark:pipeline_submarine:category"],
                       id=r["id"], kind=kind, depth_m=depth, depth_source="default" if depth else None, source="OpenStreetMap")
        pipes.append({"type": "Feature", "geometry": g, "properties": p})
    b3 = write_json(out / "utilities/pipelines.json", {"type": "FeatureCollection", "features": pipes,
                                                       "note": "OSM man_made=pipeline (+ seamark submarine pipelines); depth_m -3 is a default for location=underground"})
    log(f"utilities: power {len(power)} {dict(kinds.most_common(8))}; water {len(water)} {dict(wk.most_common(8))}; pipelines {len(pipes)}")
    return {"power": len(power), "power_kinds": dict(kinds), "water": len(water), "water_kinds": dict(wk), "pipelines": len(pipes), "bytes": b1 + b2 + b3}


# ---------------------------------------------------------------- §3.6 nature (OSM trees + woods)
def build_nature(raw: Path, out: Path) -> dict:
    log("nature")
    per_tile = defaultdict(lambda: {"t": [], "species": {}})
    n = 0
    for r in ndjson(raw, "trees"):
        x, y = r["g"]["coordinates"]
        if not (BOX_B[0] <= x <= BOX_B[2] and BOX_B[1] <= y <= BOX_B[3]):
            continue
        if SG is not None and not SG.inside(x, y):
            SG.n_dropped["trees"] += 1
            continue
        track_extent((x, y, x, y))
        t = r["t"]
        sp = t.get("species") or t.get("species:en") or t.get("genus") or t.get("taxon") or ""
        tile = tile_of(x, y)
        d = per_tile[tile]
        si = d["species"].setdefault(sp, len(d["species"]))
        o = origin(*tile)
        d["t"].append([int(round((x - o[0]) * 1e6)), int(round((y - o[1]) * 1e6)), si, fnum(parse_num(t.get("height"), 0.5, 90)),
                       fnum(parse_num(t.get("circumference"), 0.05, 30), 2)])
        n += 1
    folder = out / "nature/trees"
    folder.mkdir(parents=True, exist_ok=True)
    index, total = {}, 0
    for (tx, ty), d in sorted(per_tile.items()):
        species = [None] * len(d["species"])
        for s, i in d["species"].items():
            species[i] = s
        b = write_json(folder / f"{tx}_{ty}.json", {"v": 1, "tx": tx, "ty": ty, "o": origin(tx, ty), "coverage": "osm", "t": d["t"], "species": species})
        index[f"{tx}_{ty}"] = {"n": len(d["t"]), "bytes": b}; total += b
    total += write_json(folder / "index.json", {"v": 1, "cell": CELL, "o": [LON0, LAT0], "coverage": "osm", "n": n, "tiles": index,
                                                "note": "OSM natural=tree only (≈5.5k); NParks trees (lane E2) replace this when present"})
    remove_stale_tiles(folder, index)
    woods = []
    for r in ndjson(raw, "woods"):
        if SG is not None and not SG.touches(r["g"], "woods"):
            continue
        g = clip_geom(r["g"])
        if g is None:
            continue
        t = r["t"]
        kind = t.get("natural") or t.get("landuse")
        woods.append({"type": "Feature", "geometry": g, "properties": props_from(t, ["name", "wetland", "leaf_type", "leaf_cycle", "operator", "wikidata", "description"],
                                                                                   id=r["id"], kind=kind, source="OpenStreetMap")})
    wb = write_json(out / "nature/woods.json", {"type": "FeatureCollection", "features": woods})
    wk = Counter(f["properties"]["kind"] for f in woods)
    log(f"nature: trees {n} in {len(index)} tiles; woods/vegetation polygons {len(woods)} {dict(wk.most_common(6))}")
    return {"trees": n, "tree_tiles": len(index), "woods": len(woods), "bytes": total + wb}


# ---------------------------------------------------------------- §3.8 airports + ports
def build_aero(raw: Path, out: Path) -> dict:
    log("aero")
    feats, airports = [], []
    for r in ndjson(raw, "aero"):
        g = clip_geom(r["g"])
        if g is None:
            continue
        t = r["t"]
        kind = t.get("aeroway") or ("military_airfield" if t.get("military") == "airfield" else "other")
        p = props_from(t, ["ref", "name", "surface", "icao", "iata", "operator", "length", "width", "lit", "type", "aerodrome", "aerodrome:type", "military",
                           "wikidata", "wikipedia", "start_date", "description", "ele", "navigationaid", "building", "heading"], id=r["id"], kind=kind, source="OpenStreetMap")
        feats.append({"type": "Feature", "geometry": g, "properties": p})
        if kind == "aerodrome":
            s = shape(g); c = s.centroid
            nm = t.get("name") or t.get("name:en") or ""
            at = (t.get("aerodrome:type") or "").lower()
            role = "military+civil" if "military" in at and ("public" in at or "civil" in at) else \
                "military" if ("military" in at or t.get("military") or "air base" in nm.lower()) else \
                "international" if t.get("aerodrome") == "international" or at == "international" else \
                "civil" if t.get("iata") or t.get("icao") else "airfield"
            airports.append({"id": r["id"], "name": nm or None, "icao": t.get("icao"), "iata": t.get("iata"), "lon": round(c.x, 6), "lat": round(c.y, 6),
                             "role": role, "operator": t.get("operator"), "wikidata": t.get("wikidata")})
    kinds = Counter(f["properties"]["kind"] for f in feats)
    b = write_json(out / "aero/aero.json", {"type": "FeatureCollection", "features": feats, "airports": airports})
    log(f"aero: {len(feats)} features {dict(kinds.most_common(10))}; airports {[(a['name'], a['icao'], a['iata'], a['role']) for a in airports]}")
    return {"features": len(feats), "airports": len(airports), "kinds": dict(kinds), "bytes": b}


PORT_WORDS = re.compile(r"terminal|port\b|wharf|shipyard|jetty|dock|marine|berth|quay|pier|harbour|harbor|container|psa|jurong port|sembcorp marine|keppel", re.I)


def build_ports(raw: Path, out: Path) -> dict:
    log("ports")
    coast = [shape(r["g"]) for r in ndjson(raw, "coastline")]
    ctree = STRtree(coast) if coast else None
    NEAR = 400 / 111320.0
    feats = []
    for r in ndjson(raw, "ports"):
        g = clip_geom(r["g"])
        if g is None:
            continue
        t = r["t"]; nm = t.get("name") or t.get("name:en") or ""
        sm = t.get("seamark:type")
        kind = None
        if t.get("landuse") in ("port", "harbour") or t.get("industrial") == "port" or t.get("port"):
            kind = "port"
        elif t.get("industrial") == "shipyard" or "shipyard" in nm.lower():
            kind = "shipyard"
        elif t.get("amenity") == "ferry_terminal":
            kind = "ferry_terminal"
        elif t.get("leisure") == "marina" or (sm == "harbour" and t.get("seamark:harbour:category") == "marina"):
            kind = "marina"
        elif t.get("route") == "ferry":
            kind = "ferry_route"
        elif t.get("man_made") in ("pier", "jetty"):
            kind = "pier"
        elif t.get("man_made") in ("breakwater", "groyne"):
            kind = "breakwater"
        elif t.get("man_made") == "crane":
            kind = "crane"
        elif t.get("man_made") in ("quay", "berth", "dolphin", "mooring", "slipway", "dry_dock", "floating_dock", "lighthouse", "offshore_platform", "wharf"):
            kind = t["man_made"]
        elif t.get("waterway") in ("dock", "boatyard"):
            kind = t["waterway"]
        elif sm:
            kind = "anchorage" if sm == "anchorage" else "berth" if sm == "berth" else "harbour" if sm == "harbour" else \
                "navaid" if sm.startswith(("buoy", "beacon", "light")) else sm
        elif t.get("landuse") == "industrial":
            if not nm:
                continue
            s = shape(g)
            near = ctree is not None and len(ctree.query(s, predicate="dwithin", distance=NEAR)) > 0
            if not (near or PORT_WORDS.search(nm)):
                continue
            kind = "industrial_waterfront"
        else:
            if t.get("man_made"):
                kind = t["man_made"]
            else:
                continue
        p = {k.replace(":", "_"): v for k, v in t.items() if k.startswith("seamark:") or k in ("operator", "ref", "depth", "draft", "capacity", "mooring", "harbour",
                                                                                               "wikidata", "wikipedia", "start_date", "description", "crane:type",
                                                                                               "crane:maximum_load", "duration", "industrial", "landuse", "man_made",
                                                                                               "amenity", "route", "height")}
        p.update({"id": r["id"], "kind": kind, "name": nm or None, "source": "OpenStreetMap"})
        feats.append({"type": "Feature", "geometry": g, "properties": p})
    kinds = Counter(f["properties"]["kind"] for f in feats)
    b = write_json(out / "ports/ports.json", {"type": "FeatureCollection", "features": feats})
    # coastline as its own small layer (sea/land for the viewer)
    cl = [{"type": "Feature", "geometry": clip_geom(r["g"]), "properties": {"id": r["id"], "source": "OpenStreetMap"}} for r in ndjson(raw, "coastline")]
    cl = [f for f in cl if f["geometry"]]
    cb = write_json(out / "nature/coastline.json", {"type": "FeatureCollection", "features": cl, "note": "OSM natural=coastline ways within the twin grid (moved from the data root 2026-12-24)"})
    old = out / "coastline.json"
    if old.exists():
        old.unlink()
    log(f"ports: {len(feats)} {dict(kinds.most_common(12))}; coastline ways {len(cl)}")
    return {"features": len(feats), "kinds": dict(kinds), "coastline_ways": len(cl), "bytes": b + cb}


# ---------------------------------------------------------------- §3.7 OSM POIs (fallback set for lane E2)
SPORTS_KEEP = {"stadium", "sports_centre", "golf_course", "water_park", "marina", "ice_rink", "track"}
ALWAYS_KEEP = {"police", "fire", "hospital", "checkpoint", "military", "embassy", "polyclinic"}


def build_pois(raw: Path, out: Path, bld_index=None) -> dict:
    log("pois")
    if bld_index is None:
        log("pois: rebuilding building index from NDJSON")
        ids, geoms = [], []
        for r in ndjson(raw, "buildings"):
            try:
                g = shape(r["g"])
                if not g.is_valid:
                    g = shapely.make_valid(g)
                ids.append(r["id"]); geoms.append(g)
            except Exception:
                pass
        bld_index = (STRtree(np.array(geoms, dtype=object)), ids)
    tree, ids = bld_index
    pa_tree = None if SG is not None else STRtree(shapes_of(load_fc(GEO / "planning_areas.geojson")))
    rows, pts = [], []
    n_outside = 0
    for r in ndjson(raw, "pois"):
        x, y = r["g"]["coordinates"]
        if not (BOX_B[0] <= x <= BOX_B[2] and BOX_B[1] <= y <= BOX_B[3]):
            continue
        t = r["t"]; cat, sub = r["cat"], r["sub"]
        nm = t.get("name") or t.get("name:en") or t.get("official_name")
        if cat == "sports" and (sub not in SPORTS_KEEP or not nm):
            continue
        if cat == "checkpoint" and sub == "border_control" and not nm:
            continue
        if not nm and cat not in ALWAYS_KEEP:
            continue
        if (SG is not None and not SG.inside(x, y)) or (pa_tree is not None and not len(pa_tree.query(Point(x, y), predicate="within"))):
            n_outside += 1  # Johor Bahru / Batam parts of the extract
            continue
        track_extent((x, y, x, y))
        props = {k: v for k, v in t.items() if k in ("operator", "wikidata", "wikipedia", "religion", "denomination", "description", "start_date", "website",
                                                      "capacity", "brand", "isced:level", "school", "diplomatic", "country", "target", "heritage", "historic",
                                                      "inscription", "memorial", "artwork_type", "information", "museum", "stars", "rooms", "beds",
                                                      "healthcare:speciality", "community_centre:for", "social_facility", "name:en", "alt_name", "official_name",
                                                      "cuisine", "opening_hours", "ownership", "operator:type", "sport", "military", "government", "office")}
        rows.append({"id": "osm_" + r["id"], "n": nm, "cat": cat, "sub": sub, "lon": round(x, 6), "lat": round(y, 6), "a": address_of(t), "src": "OpenStreetMap",
                     "bld": r.get("bld"), "poly": r.get("poly"), "props": props})
        pts.append(Point(x, y))
    if pts:
        pi, gi = tree.query(np.array(pts, dtype=object), predicate="within")
        for a, b in zip(pi.tolist(), gi.tolist()):
            if rows[a]["bld"] is None:
                rows[a]["bld"] = ids[b]
    merged, groups = [], {}
    for r in rows:  # border_control is tagged per lane: collapse to one point per checkpoint name within 1 km
        if r["cat"] != "checkpoint":
            merged.append(r); continue
        key = (r["n"] or "").split(" (")[0].strip().lower()
        hit = None
        for g in groups.get(key, []):
            if haversine(r["lon"], r["lat"], g["lon"], g["lat"]) < 1000:
                hit = g; break
        if hit is None:
            g = dict(r); g["props"] = dict(r["props"]); g["props"]["lanes_merged"] = 1; g["_sx"] = r["lon"]; g["_sy"] = r["lat"]
            g["n"] = (r["n"] or "").split(" (")[0].strip() or r["n"]
            groups.setdefault(key, []).append(g); merged.append(g)
        else:
            hit["props"]["lanes_merged"] += 1; hit["_sx"] += r["lon"]; hit["_sy"] += r["lat"]
            k = hit["props"]["lanes_merged"]; hit["lon"] = round(hit["_sx"] / k, 6); hit["lat"] = round(hit["_sy"] / k, 6)
    for g in merged:
        g.pop("_sx", None); g.pop("_sy", None)
    rows = merged
    cats = Counter(r["cat"] for r in rows)
    b = write_json(out / "osm_pois.json", rows)
    log(f"pois: {len(rows)} kept ({n_outside} outside SG planning areas dropped) {dict(cats.most_common())}")
    return {"pois": len(rows), "outside_sg_dropped": n_outside, "cats": dict(cats), "bytes": b}


# ---------------------------------------------------------------- validation + manifest
def _walk_coords(g, bad):
    t = g["type"]
    if t == "Point":
        c = g["coordinates"]
        if not (BOX_B[0] <= c[0] <= BOX_B[2] and BOX_B[1] <= c[1] <= BOX_B[3]):
            bad.append(c)
    elif t in ("LineString", "MultiPoint"):
        for c in g["coordinates"]:
            if not (BOX_B[0] <= c[0] <= BOX_B[2] and BOX_B[1] <= c[1] <= BOX_B[3]):
                bad.append(c)
    elif t in ("Polygon", "MultiLineString"):
        for ring in g["coordinates"]:
            for c in ring:
                if not (BOX_B[0] <= c[0] <= BOX_B[2] and BOX_B[1] <= c[1] <= BOX_B[3]):
                    bad.append(c)
    elif t == "MultiPolygon":
        for poly in g["coordinates"]:
            for ring in poly:
                for c in ring:
                    if not (BOX_B[0] <= c[0] <= BOX_B[2] and BOX_B[1] <= c[1] <= BOX_B[3]):
                        bad.append(c)
    elif t == "GeometryCollection":
        for gg in g["geometries"]:
            _walk_coords(gg, bad)


def _nan_hook(x):
    raise ValueError(f"non-finite number {x}")


def validate(out: Path, own: list[str]) -> dict:
    log("validate")
    report = {"files": 0, "features": 0, "bad_coords": 0, "errors": []}
    for rel in own:
        p = out / rel
        if p.is_dir():
            files = sorted(p.glob("*.json"))
        elif p.exists():
            files = [p]
        else:
            report["errors"].append(f"missing {rel}"); continue
        for f in files:
            try:
                obj = json.loads(f.read_text(encoding="utf-8"), parse_constant=_nan_hook)
            except Exception as e:
                report["errors"].append(f"{f.relative_to(out)}: {e}"); continue
            report["files"] += 1
            bad = []
            if isinstance(obj, dict) and "o" in obj and ("b" in obj or "r" in obj or "t" in obj):
                o = obj["o"]; key = "b" if "b" in obj else "r" if "r" in obj else "t"
                for feat in obj[key]:
                    report["features"] += 1
                    if key == "b":
                        flat = [v for ring in feat["p"] for v in ring]
                    elif key == "r":
                        flat = feat["p"]
                    else:
                        flat = feat[:2]
                    for k in range(0, len(flat) - 1, 2):
                        x = o[0] + flat[k] * 1e-6; y = o[1] + flat[k + 1] * 1e-6
                        if not (BOX_B[0] - 1e-6 <= x <= BOX_B[2] + 1e-6 and BOX_B[1] - 1e-6 <= y <= BOX_B[3] + 1e-6):
                            bad.append((x, y))
            elif isinstance(obj, dict) and obj.get("type") == "FeatureCollection":
                for feat in obj["features"]:
                    report["features"] += 1
                    _walk_coords(feat["geometry"], bad)
            elif isinstance(obj, dict) and "nodes" in obj and "edges" in obj:
                nd = obj["nodes"]
                for k in range(0, len(nd) - 1, 2):
                    if not (BOX_B[0] <= nd[k] <= BOX_B[2] and BOX_B[1] <= nd[k + 1] <= BOX_B[3]):
                        bad.append((nd[k], nd[k + 1]))
                report["features"] += len(obj["edges"])
            elif isinstance(obj, list) and f.name in ("signals.json", "crossings.json", "exits.json", "bus_stops_osm.json"):
                for row in obj:
                    report["features"] += 1
                    if not (BOX_B[0] <= row[0] <= BOX_B[2] and BOX_B[1] <= row[1] <= BOX_B[3]):
                        bad.append(row[:2])
            elif isinstance(obj, list) and f.name in ("osm_pois.json", "junctions.json"):
                for row in obj:
                    report["features"] += 1
                    if not (BOX_B[0] <= row["lon"] <= BOX_B[2] and BOX_B[1] <= row["lat"] <= BOX_B[3]):
                        bad.append((row["lon"], row["lat"]))
            elif isinstance(obj, list) and f.name == "names.json":
                for row in obj:
                    report["features"] += 1
                    if not (BOX_B[0] <= row[1] <= BOX_B[2] and BOX_B[1] <= row[2] <= BOX_B[3]):
                        bad.append(row[1:3])
            if bad:
                report["bad_coords"] += len(bad)
                report["errors"].append(f"{f.relative_to(out)}: {len(bad)} coords outside grid e.g. {bad[0]}")
    log(f"validate: files {report['files']} features {report['features']} bad coords {report['bad_coords']} errors {len(report['errors'])}")
    for e in report["errors"][:20]:
        log("  !", e)
    return report


def folder_bytes(out: Path):
    sizes = {}
    for d in sorted(out.iterdir()):
        if d.name in ("raw", "live"):
            continue
        if d.is_dir():
            sizes[d.name] = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
        elif d.suffix == ".json":
            sizes[d.name] = d.stat().st_size
    return sizes


OWN = ["bld", "roads", "rail/other.json", "rail/osm_rail.json", "underground/road_tunnels.json", "underground/pedestrian.json",
       "utilities/power.json", "utilities/water.json", "utilities/pipelines.json", "nature/trees", "nature/woods.json", "aero/aero.json",
       "ports/ports.json", "osm_pois.json", "nature/coastline.json"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", default=str(REPO / "data/twin/raw/osm"))
    ap.add_argument("--out", default=str(REPO / "data/twin"))
    ap.add_argument("--only", default="", help="comma list of steps: bld,roads,rail,utilities,nature,aero,ports,pois")
    ap.add_argument("--no-validate", action="store_true")
    ap.add_argument("--no-clip", action="store_true", help="skip the Singapore (planning areas + 1 km) clip")
    args = ap.parse_args()
    raw, out = Path(args.raw), Path(args.out)
    steps = set(args.only.split(",")) if args.only else {"bld", "roads", "rail", "utilities", "nature", "aero", "ports", "pois"}
    meta = json.loads((raw / "_meta.json").read_text()) if (raw / "_meta.json").exists() else {}
    osm_date = (meta.get("osm_timestamp") or meta.get("osm_file_mtime") or "unknown")[:10]
    terrain = Terrain(out / "terrain")
    global SG
    SG = None if args.no_clip else SGMask()
    counts = {}
    if "bld" in steps:
        counts["bld"] = build_buildings(raw, out, osm_date, terrain)
    if "roads" in steps:
        counts["roads"] = build_roads(raw, out, osm_date)
    if "rail" in steps:
        counts["rail"] = build_rail(raw, out, osm_date)
    if "utilities" in steps:
        counts["utilities"] = build_utilities(raw, out)
    if "nature" in steps:
        counts["nature"] = build_nature(raw, out)
    if "aero" in steps:
        counts["aero"] = build_aero(raw, out)
    if "ports" in steps:
        counts["ports"] = build_ports(raw, out)
    if "pois" in steps:
        counts["pois"] = build_pois(raw, out, BLD_INDEX)
    report = None if args.no_validate else validate(out, OWN)
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"v": 1}
    manifest.pop("extract_bbox", None)
    manifest.update({"built": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "osm_file": meta.get("osm_file"), "osm_date": osm_date,
                     "osm_source": meta.get("osm_source_label") or "BBBike Singapore extract (download.bbbike.org/osm/bbbike/Singapore/), © OpenStreetMap contributors, ODbL 1.0",
                     "osm_source_id": meta.get("osm_source", "bbbike"), "osm_source_url": meta.get("osm_source_url"),
                     "etl_filter_bbox": meta.get("filter_bbox"), "etl_data_bbox": meta.get("bbox_data"),
                     "extract_bbox": [round(v, 5) for v in EXTENT] if EXTENT[0] < EXTENT[2] else (manifest.get("extract_bbox")),
                     "extract_bbox_note": "bbox of the features actually written to the tiles/files (clipped to the grid), not the PBF header",
                     "grid": {"o": [LON0, LAT0], "cell": CELL, "tx": [0, TX_MAX], "ty": [0, TY_MAX]},
                     "clip": None if SG is None else {"rule": "URA planning areas + 1 km buffer (features touching it kept whole; buildings outside planning areas keep x:1)",
                                                      "dropped": {**((manifest.get("clip") or {}).get("dropped") or {}), **dict(SG.n_dropped)}},
                     "singapore_bbox": None if SG is None else [round(v, 5) for v in SG.geom.bounds],
                     "singapore_bbox_note": "URA planning areas + 1 km buffer (incl. Tekong, Ubin, Jurong Island, southern islands); extract_bbox also holds JB/Batam fringes inside the grid",
                     "terrain": {"ok": terrain.ok, "source": terrain.m.get("source"), "attribution": terrain.m.get("attribution"),
                                 "px_m": terrain.m.get("px_m"), "height_range_m": terrain.m.get("height_range_m")}})
    manifest.setdefault("counts", {}).update(counts)
    manifest["bytes"] = folder_bytes(out)
    if report:
        manifest["validation"] = {"files": report["files"], "features": report["features"], "bad_coords": report["bad_coords"], "errors": report["errors"][:50]}
    write_json(manifest_path, manifest)
    log("manifest written; counts:", dumps(counts))
    log("bytes per folder:", dumps(manifest["bytes"]))


if __name__ == "__main__":
    main()
