"""Rebuild data/geo/mrt_lines.geojson with line identity and without future corridors.

URA's Master Plan rail-line layer is alignment geometry only: no line code, and reserved
corridors for lines not yet built sit alongside the operating network. The station layer, by
contrast, carries official line codes and colours. So: snap every alignment segment to the line
shared by the operating stations nearest its two ends; segments that serve no operating station
are future/depot corridors and are dropped from the "existing" layer. Validated against LTA's
published line lengths at the end."""
import json, os, math, shutil, collections
G = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "data", "geo")
SRC, ST, FUT = (os.path.join(G, f) for f in ("mrt_lines.geojson", "mrt_stations.geojson", "mrt_future.geojson"))
RAW = os.path.join(G, "mrt_lines_mp2025_raw.geojson")
def _is_raw(path):
    """True when the file is a fresh Master Plan download (no line identity on its segments)."""
    try:
        f = json.load(open(path))["features"]
        return bool(f) and "line_code" not in (f[0].get("properties") or {})
    except Exception:
        return False

# A refetch (pipeline/sources/geo_rail.py) writes the raw Master Plan download straight to SRC, the
# path this script publishes to. Keep the untouched alignments in RAW, refreshing RAW whenever SRC
# is a newer raw download, so a fetch->build cycle always ends with the lined file on disk.
if not os.path.exists(RAW) or (os.path.exists(SRC) and _is_raw(SRC)
                               and os.path.getmtime(SRC) > os.path.getmtime(RAW)):
    shutil.copy(SRC, RAW)                       # keep the untouched Master Plan alignments

KX, KY = 111.32 * math.cos(math.radians(1.35)), 110.57
def km(a, b): return math.hypot((a[0] - b[0]) * KX, (a[1] - b[1]) * KY)
def pts(g):
    t, c = g["type"], g["coordinates"]
    return c if t == "LineString" else [p for r in c for p in r] if t in ("MultiLineString", "Polygon") \
        else [p for poly in c for r in poly for p in r] if t == "MultiPolygon" else [c]
def centroid(g):
    p = pts(g); return (sum(x for x, _ in p) / len(p), sum(y for _, y in p) / len(p))

raw = json.load(open(RAW))
stations = json.load(open(ST))["features"]
future = [f for f in json.load(open(FUT))["features"] if f.get("geometry") and f["geometry"]["type"] in ("Polygon", "MultiPolygon")]

S = []          # (centroid, {codes}, {code: (name, colour)}, name)
for f in stations:
    ls = f["properties"].get("lines") or []
    S.append((centroid(f["geometry"]), {l["code"] for l in ls}, {l["code"]: (l["name"], l["colour"]) for l in ls},
              f["properties"].get("name")))
FS = [(centroid(f["geometry"]), f["properties"].get("station")) for f in future]

def nearest(p, pool, maxkm):
    best, bd = None, maxkm
    for item in pool:
        d = km(p, item[0])
        if d < bd: best, bd = item, d
    return best, bd

MAX_ST = 1.4     # a segment end within this of an operating station "serves" it
out, dropped, unassigned = [], collections.Counter(), []
line_meta = {}
for f in raw["features"]:
    g = f["geometry"]
    if f["properties"].get("rail_type") == "RAILWAY":
        dropped["railway"] += 1; continue
    P = pts(g)
    a, b, mid = P[0], P[-1], P[len(P) // 2]
    ends = [nearest(x, S, MAX_ST) for x in (a, b, mid)]
    served = [e for e, _ in ends if e]
    if len(served) < 2:
        fut, _ = nearest(mid, FS, MAX_ST)
        dropped["future corridor" if fut else "no station within reach"] += 1
        continue
    # reserved corridor for an announced line: an unbuilt station is nearer than any operating one
    fut, fd = nearest(mid, FS, 1.0)
    if fut and fd < ends[2][1]:
        dropped["future corridor (nearer unbuilt station)"] += 1
        continue
    common = set.intersection(*[e[1] for e in served]) if served else set()
    if not common:
        # ends on different lines: take the line the two extreme ends agree on, else the midpoint's
        common = ends[0][0][1] & ends[1][0][1] if ends[0][0] and ends[1][0] else set()
    if not common:
        common = ends[2][0][1] if ends[2][0] else set()
    if not common:
        unassigned.append(f); continue
    codes = sorted(common, key=lambda c: (c.endswith("LRT"), c))
    code = codes[0]
    name, colour = next(e[2][code] for e in served if code in e[2])
    for c in codes:
        line_meta[c] = next(e[2][c] for e in served if c in e[2])
    props = {**f["properties"], "line_code": code, "line_codes": codes, "line_name": name, "colour": colour,
             "shared": len(codes) > 1}
    out.append({"type": "Feature", "properties": props, "geometry": g})

# ---- collapse parallel tracks: the source draws up- and down-track corridors as separate
# segments ~20-40 m apart, which doubles every length and thickens every line. Keep the
# longest segment per line, then drop any later segment that mostly runs alongside a kept one.
def samples(P, step=0.03):
    out = [P[0]]
    for a, b in zip(P, P[1:]):
        d = km(a, b); n = max(1, int(d / step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return out
CELL = 0.0009          # ~100 m grid for the neighbour search
def cell(p): return (int(p[0] / CELL), int(p[1] / CELL))
kept, grid = [], collections.defaultdict(list)
def near_kept(p, codes, r=0.075):
    cx, cy = cell(p)
    for code in codes:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for q in grid[(cx + dx, cy + dy, code)]:
                    if km(p, q) < r: return True
    return False
by_len = sorted(out, key=lambda f: -sum(km(a, b) for a, b in zip(pts(f["geometry"]), pts(f["geometry"])[1:])))
for f in by_len:
    codes = f["properties"]["line_codes"]
    S_ = samples(pts(f["geometry"]))
    dup = sum(near_kept(q, codes) for q in S_) / len(S_)
    if dup >= 0.6:
        dropped["parallel track"] += 1
        continue
    kept.append(f)
    for q in S_:
        for code in codes:
            grid[cell(q) + (code,)].append(q)
out = kept
json.dump({"type": "FeatureCollection", "features": out}, open(SRC, "w"), separators=(",", ":"))

# ---- validation against LTA's published line lengths
LTA = {"NSL": 45.0, "EWL": 57.2, "NEL": 20.0, "CCL": 35.7, "DTL": 41.9, "TEL": 43.0,
       "BPLRT": 7.8, "SKLRT": 10.7, "PGLRT": 10.3}
length = collections.Counter()
for f in out:
    P = pts(f["geometry"]); L_ = sum(km(x, y) for x, y in zip(P, P[1:]))
    for c in f["properties"]["line_codes"]:
        length[c] += L_
print(f"kept {len(out)} segments, dropped {dict(dropped)}, unassigned {len(unassigned)}")
print(f"{'line':<7}{'drawn km':>10}{'LTA km':>9}{'ratio':>7}   colour")
tot = ltot = 0
for c in sorted(length, key=lambda c: -length[c]):
    L = LTA.get(c); tot += length[c]; ltot += L or 0
    print(f"{c:<7}{length[c]:>10.1f}{(L or 0):>9.1f}{(length[c]/L if L else 0):>7.2f}   {line_meta[c][1]}  {line_meta[c][0]}")
print(f"{'TOTAL':<7}{tot:>10.1f}{ltot:>9.1f}{tot/ltot:>7.2f}")
val = {"segments_kept": len(out), "dropped": dict(dropped), "unassigned": len(unassigned),
       "lines": {c: {"drawn_km": round(length[c], 1), "lta_km": LTA.get(c), "name": line_meta[c][0], "colour": line_meta[c][1]}
                 for c in length}, "total_drawn_km": round(tot, 1), "total_lta_km": ltot,
       "method": "URA MP2025 alignment segments snapped to the line shared by the operating stations nearest their "
                 "ends; corridors nearer an unbuilt station dropped; parallel tracks collapsed within 75 m",
       "lta_reference": "LTA published line lengths (NSL 45, EWL 57.2, NEL 20, CCL 35.7, DTL 41.9, TEL 43, BPLRT 7.8, SKLRT 10.7, PGLRT 10.3 km)"}
json.dump(val, open(os.path.join(G, "mrt_lines_validation.json"), "w"), indent=1)
print(f"shared-corridor segments: {sum(1 for f in out if f['properties'].get('shared'))}")
# where does the residual sit? longest kept segments per over-drawn line, with their midpoints
for c in ("TEL", "CCL"):
    segs = sorted((f for f in out if c in f["properties"]["line_codes"]),
                  key=lambda f: -sum(km(x, y) for x, y in zip(pts(f["geometry"]), pts(f["geometry"])[1:])))[:4]
    for f in segs:
        P = pts(f["geometry"]); m = P[len(P)//2]
        print(f"  {c} seg {sum(km(x, y) for x, y in zip(P, P[1:])):5.1f} km  mid={m[0]:.3f},{m[1]:.3f}  {f['properties'].get('ground_level')}")
