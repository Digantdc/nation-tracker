"""Replace the km-marker expressway reconstruction with URA's Master Plan road-name centrelines.
Falls back to the old geometry for any expressway the URA layer lacks (labelled as such)."""
import sys, os, json, re, math, shutil, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import dgs_poll_download, GEO
DS = "d_fbd803776b29cbfee6fa4063d29830e0"        # MP08 Mapsheet Major Road Name-CA (URA)
OUT = os.path.join(GEO, "roads.geojson")
OLD = os.path.join(GEO, "roads_kmmarker.geojson")
if not os.path.exists(OLD) and os.path.exists(OUT):
    shutil.copy(OUT, OLD)
KX, KY = 111.32 * math.cos(math.radians(1.35)), 110.57
def km(a, b): return math.hypot((a[0] - b[0]) * KX, (a[1] - b[1]) * KY)

raw = dgs_poll_download(DS)
g = json.loads(raw.decode("utf8", "replace"))
feats = g.get("features", [])
print("URA features:", len(feats), "| sample props:", json.dumps(feats[0]["properties"])[:300] if feats else "-")
# bounds sanity: must be WGS84 already
xs = [c[0] for f in feats for c in (f["geometry"]["coordinates"] if f["geometry"]["type"] == "LineString"
                                    else [p for r in f["geometry"]["coordinates"] for p in r])]
print("lon range:", round(min(xs), 3), round(max(xs), 3))

# the name lives in the HTML 'Description' blob on these URA KML-derived layers, or in a NAME field
def name_of(p):
    for k in ("NAME", "Name", "name", "ROAD_NAME", "RD_NAME"):
        if p.get(k) and not str(p[k]).startswith("kml_"):
            return str(p[k])
    m = re.search(r"(?:NAME|Name|ROAD_NAME)\s*</th>\s*<td>([^<]+)", p.get("Description", "") or "")
    return m.group(1).strip() if m else None

EXPR = {"PIE": "Pan Island Expressway", "AYE": "Ayer Rajah Expressway", "ECP": "East Coast Parkway",
        "CTE": "Central Expressway", "KPE": "Kallang Paya Lebar Expressway", "SLE": "Seletar Expressway",
        "TPE": "Tampines Expressway", "BKE": "Bukit Timah Expressway", "KJE": "Kranji Expressway",
        "MCE": "Marina Coastal Expressway"}
by_code = collections.defaultdict(list)
names = collections.Counter()
for f in feats:
    n = name_of(f["properties"]) or ""
    names[n] += 1
    u = n.upper()
    for code, full in EXPR.items():
        if u == code or full.upper() in u or (code in u.split() ) or u.startswith(code + " "):
            geom = f["geometry"]
            parts = [geom["coordinates"]] if geom["type"] == "LineString" else geom["coordinates"]
            by_code[code].extend(parts)
            break
print("distinct road names in layer:", len(names), "| expressways matched:", {k: len(v) for k, v in by_code.items()})

old = json.load(open(OLD))["features"] if os.path.exists(OLD) else []
out = []
for code, full in EXPR.items():
    if by_code.get(code):
        parts = by_code[code]
        L = sum(sum(km(a, b) for a, b in zip(p, p[1:])) for p in parts)
        out.append({"type": "Feature", "properties": {"code": code, "name": full, "road_class": "expressway",
                    "geometry_source": "URA Master Plan road-name centrelines (data.gov.sg)", "length_km": round(L, 1)},
                    "geometry": {"type": "MultiLineString", "coordinates": parts}})
    else:
        o = next((f for f in old if f["properties"].get("code") == code), None)
        if o:
            o["properties"]["geometry_source"] = "km-marker reconstruction (URA layer lacks this road)"
            out.append(o)
json.dump({"type": "FeatureCollection", "features": out}, open(OUT, "w"), separators=(",", ":"))
LTA = {"PIE": 42.8, "AYE": 26.5, "ECP": 19.0, "CTE": 15.8, "KPE": 12.0, "SLE": 10.8, "TPE": 14.4, "BKE": 10.0, "KJE": 8.4, "MCE": 5.0}
print(f"\n{'code':<5}{'drawn km':>10}{'LTA km':>8}   source")
for f in out:
    p = f["properties"]; pts = [c for part in (f["geometry"]["coordinates"] if f["geometry"]["type"] == "MultiLineString" else [f["geometry"]["coordinates"]]) for c in part]
    L = p.get("length_km") or sum(km(a, b) for a, b in zip(pts, pts[1:]))
    print(f"{p['code']:<5}{L:>10.1f}{LTA[p['code']]:>8.1f}   {p['geometry_source'][:60]}")
print("(drawn km counts both carriageways where the layer draws them separately)")
