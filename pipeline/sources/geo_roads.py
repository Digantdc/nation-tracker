"""Lane C (geo_*): major road network -> roads.geojson

The URA Master Plan 2019 "Road Graphic" layer has real centerline geometry but
NO name attribute; the companion "Road Name" layer is cartographic label text
split into multiple spaced-out fragments per road ("PAN ISLAND" / "EXPRESSWAY"
as separate features) that cannot be reliably reassembled or spatially joined
back to specific segments for 6 of the 10 expressways -- verified by manual
inspection 2026-09-03, see docs/SOURCES_GEO.md.

Instead this reconstructs each expressway's route from OneMap's search index,
which carries individually-geocoded kilometre-marker points ("PIE 13KM") and,
for the two tunnel/gantry-based expressways that predate km-post signage
(KPE, MCE), numbered exit points ("KPE EXIT 3"). Concatenating those points in
order gives an accurately-positioned, correctly-named route for each
expressway using only real geocoded coordinates -- no invented geometry.
Coverage is partial where OneMap's index has gaps (see km_range in properties)
and a large jump between consecutive points is split into a separate part
rather than bridged with a straight line.
"""
import sys, os, re, time, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import get_json, RAW, HostBlocked                           # noqa: E402
from geo_util import write_geo                                          # noqa: E402
import urllib.parse

ONEMAP_SEARCH = "https://www.onemap.gov.sg/api/common/elastic/search"

EXPRESSWAYS = {
    "PIE": "Pan Island Expressway",
    "AYE": "Ayer Rajah Expressway",
    "ECP": "East Coast Parkway",
    "CTE": "Central Expressway",
    "KPE": "Kallang Paya Lebar Expressway",
    "SLE": "Seletar Expressway",
    "TPE": "Tampines Expressway",
    "BKE": "Bukit Timah Expressway",
    "KJE": "Kranji Expressway",
    "MCE": "Marina Coastal Expressway",
}
# These two are tunnel/newer expressways signed with numbered exits rather than
# kilometre posts in OneMap's index (verified empirically 2026-09-03).
EXIT_BASED = {"KPE", "MCE"}

KM_RE_TMPL = r'^{code}\s+([0-9]+(?:\.[0-9]+)?)\s*KM$'
EXIT_RE_TMPL = r'^{code}\s+EXIT\s+([0-9]+)([A-Z]?)$'

GAP_SPLIT_KM = 1.2     # split into a new LineString part if consecutive points are further apart than this (great-circle, km)


def _haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def onemap_search_all(q: str) -> list[dict]:
    out, page = [], 1
    while True:
        url = f"{ONEMAP_SEARCH}?searchVal={urllib.parse.quote(q)}&returnGeom=Y&getAddrDetails=Y&pageNum={page}"
        js = get_json(url, ttl=86400, retries=4, timeout=30)
        out.extend(js.get("results", []))
        total = js.get("totalNumPages", 1)
        if page >= total:
            break
        page += 1
        time.sleep(0.7)
    return out


def build_route(code: str) -> list[tuple]:
    """Returns ordered [(sort_key, lat, lon), ...] for one expressway code."""
    results = onemap_search_all(code)
    if code in EXIT_BASED:
        pat = re.compile(EXIT_RE_TMPL.format(code=code), re.I)
        seen, pts = {}, []
        for r in results:
            m = pat.match((r.get("SEARCHVAL") or "").strip())
            if not m:
                continue
            num, suf = int(m.group(1)), m.group(2) or ""
            key = (num, suf)
            if key in seen:
                continue
            seen[key] = True
            pts.append((num + (0.5 if suf else 0.0), float(r["LATITUDE"]), float(r["LONGITUDE"])))
        pts.sort(key=lambda t: t[0])
        return pts
    pat = re.compile(KM_RE_TMPL.format(code=code), re.I)
    seen, pts = {}, []
    for r in results:
        m = pat.match((r.get("SEARCHVAL") or "").strip())
        if not m:
            continue
        km = round(float(m.group(1)), 1)
        if km in seen:
            continue
        seen[km] = True
        pts.append((km, float(r["LATITUDE"]), float(r["LONGITUDE"])))
    pts.sort(key=lambda t: t[0])
    return pts


def split_parts(pts: list[tuple]) -> list[list[tuple]]:
    if not pts:
        return []
    parts, cur = [], [pts[0]]
    for prev, nxt in zip(pts, pts[1:]):
        d = _haversine_km(prev[1], prev[2], nxt[1], nxt[2])
        if d > GAP_SPLIT_KM:
            parts.append(cur)
            cur = []
        cur.append(nxt)
    if cur:
        parts.append(cur)
    return [p for p in parts if len(p) >= 2]


def main():
    features = []
    summary = []
    for code, name in EXPRESSWAYS.items():
        pts = build_route(code)
        parts = split_parts(pts)
        kind = "exit-based" if code in EXIT_BASED else "km-marker"
        if not parts:
            summary.append((code, name, kind, 0, "NO POINTS MATCHED"))
            time.sleep(0.6)
            continue
        coords_parts = [[[lon, lat] for _sk, lat, lon in part] for part in parts]
        geom = {"type": "LineString", "coordinates": coords_parts[0]} if len(coords_parts) == 1 \
            else {"type": "MultiLineString", "coordinates": coords_parts}
        lo = pts[0][0]
        hi = pts[-1][0]
        features.append({
            "type": "Feature",
            "properties": {
                "code": code, "name": name, "road_class": "expressway",
                "geocode_method": kind,
                "range_low": lo, "range_high": hi,
                "n_points": len(pts), "n_parts": len(parts),
            },
            "geometry": geom,
        })
        summary.append((code, name, kind, len(pts), f"{lo}-{hi} ({len(parts)} part(s))"))
        time.sleep(0.6)

    fc = {"type": "FeatureCollection", "features": features}
    write_geo("roads.geojson", fc,
             source_url="https://www.onemap.gov.sg/api/common/elastic/search",
             publisher="Singapore Land Authority (OneMap search index; km-post / exit markers)",
             key_properties=["code", "name", "road_class", "geocode_method", "range_low", "range_high"],
             label="roads",
             notes="Major expressways only (PIE/AYE/ECP/CTE/KPE/SLE/TPE/BKE/KJE/MCE). Route reconstructed "
                  "by concatenating OneMap-geocoded km-post or exit-number points in order, NOT sourced "
                  "from a single official centerline file -- URA's MP19 Road Graphic layer has accurate "
                  "geometry but no names, and its Road Name label layer could not be reliably joined back "
                  "to segments for 6 of the 10 expressways (see docs/SOURCES_GEO.md). Coverage is partial "
                  "where OneMap's index has gaps; see range_low/range_high (km, or exit number for KPE/MCE).")

    print("\n  expressway coverage:")
    for code, name, kind, n, rng in summary:
        print(f"    {code:4s} {name:32s} {kind:10s} n={n:3d}  {rng}")


if __name__ == "__main__":
    try:
        main()
    except HostBlocked as e:
        # Since 2026-11-28 OneMap's search API answers HTTP 401 {"message":"Unauthorized"}: it now wants an access token,
        # i.e. a OneMap account, which is the owner's call. Nothing has been written at this point (write_geo runs only after
        # all ten expressways are fetched), so the last good roads.geojson stays. run_refresh.sh reads the last line below
        # and reports this fetcher as skipped (host blocking) instead of retrying it.
        sys.stdout.flush()
        sys.exit(f"HostBlocked: {e}")
