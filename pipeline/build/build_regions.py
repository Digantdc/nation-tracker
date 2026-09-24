"""Regions tab + the map's choropleth join.

Writes web/data/regions.json with BOTH the tab's `blocks` and the `metrics`/`areas` payload
that web/map.js joins onto planning_areas.geojson. Area names are the join key, so they are
normalised to the Master Plan planning-area spelling here and nowhere else.
"""
import sys, os, json, math, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark, GEO, WEB
import blocks as B

PA_FILE = os.path.join(GEO, "planning_areas.geojson")
SZ_FILE = os.path.join(GEO, "subzones.geojson")
EL_FILE = os.path.join(GEO, "electoral_boundaries.geojson")

AREA = u.raw_data("society_population_area", {}) or {}
# HDB resale by town, exported by build_housing (runs earlier in the alphabet).
try:
    RESALE = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                         "..", "data", "raw", "_resale_by_town.json")))
except Exception:
    RESALE = {}
# HDB town names mostly equal planning areas; these are the ones that don't.
TOWN_ALIAS = {"CENTRAL AREA": "DOWNTOWN CORE", "KALLANG/WHAMPOA": "KALLANG"}
HDB = u.raw_data("society_hdb_resale_agg") or u.raw_data("society_hdb_resale_agg", {})
POP = u.all_series("society_population")


def norm(s):
    """Census 'area' strings carry planning-area totals as '<AREA> TOTAL' alongside subzone rows."""
    t = re.sub(r"\s+", " ", str(s or "").upper().replace("-", " ").strip())
    return re.sub(r"\s+TOTAL$", "", t)


# ---------------------------------------------------------------- geometry
def ring_area_km2(ring, lat0):
    """Shoelace on a local equirectangular projection — good to <0.5% at Singapore's latitude."""
    kx = 111.320 * math.cos(math.radians(lat0))
    ky = 110.574
    a = 0.0
    for k in range(len(ring) - 1):
        x1, y1 = ring[k][0] * kx, ring[k][1] * ky
        x2, y2 = ring[k + 1][0] * kx, ring[k + 1][1] * ky
        a += x1 * y2 - x2 * y1
    return abs(a) / 2


def feature_area_km2(geom):
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    lat0 = 1.35
    tot = 0.0
    for poly in polys:
        if not poly:
            continue
        tot += ring_area_km2(poly[0], lat0)
        for hole in poly[1:]:
            tot -= ring_area_km2(hole, lat0)
    return tot


land = {}
region_of = {}
if os.path.exists(PA_FILE):
    pa = json.load(open(PA_FILE))
    for f in pa["features"]:
        n = norm(f["properties"].get("name"))
        land[n] = feature_area_km2(f["geometry"])
        region_of[n] = f["properties"].get("region", "").title().replace(" Region", "")

# electoral divisions per planning area (centroid-in-polygon is overkill; use name overlap + bbox)
constituency = {}
if os.path.exists(EL_FILE) and os.path.exists(PA_FILE):
    el = json.load(open(EL_FILE))

    def bbox(g):
        xs, ys = [], []
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for p in polys:
            for x, y in p[0]:
                xs.append(x); ys.append(y)
        return min(xs), min(ys), max(xs), max(ys)

    ebb = [(f["properties"].get("full_name") or f["properties"].get("name"), bbox(f["geometry"])) for f in el["features"]]
    for f in json.load(open(PA_FILE))["features"]:
        n = norm(f["properties"].get("name"))
        x0, y0, x1, y1 = bbox(f["geometry"])
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        hits = [nm for nm, (a0, b0, a1, b1) in ebb if a0 <= cx <= a1 and b0 <= cy <= b1]
        if hits:
            constituency[n] = sorted(hits, key=len)[0]

# ------------------------------------------------------------- population
def area_totals(block, year, filt=None):
    rows = (AREA.get(block) or {}).get(year) or []
    out, seen = {}, set()
    for r in rows:
        a = norm(r.get("area"))
        if a not in land or (filt and not filt(r)):
            continue
        k = (a, r.get("sex"), r.get("age_band"), r.get("ethnic"))
        if k in seen:
            continue
        seen.add(k)
        out[a] = out.get(a, 0) + (r.get("value") or 0)
    return out


YEARS = sorted((AREA.get("age_sex_by_area") or {}), reverse=True)
Y = YEARS[0] if YEARS else None
Y_OLD = YEARS[-1] if len(YEARS) > 1 else None

is_tot = lambda r: r.get("sex") == "Total" and r.get("age_band") == "Total"
pop_now = area_totals("age_sex_by_area", Y, is_tot) if Y else {}
pop_old = area_totals("age_sex_by_area", Y_OLD, is_tot) if Y_OLD else {}


def age65(year):
    rows = (AREA.get("age_sex_by_area") or {}).get(year) or []
    old, tot = {}, {}
    for r in rows:
        a, band = norm(r.get("area")), str(r.get("age_band"))
        if a not in land or r.get("sex") != "Total":
            continue
        if band == "Total":
            tot[a] = r.get("value") or 0
        else:
            m = re.match(r"(\d+)", band)
            if (m and int(m.group(1)) >= 65) or "over" in band.lower() or "&" in band and "85" in band:
                old[a] = old.get(a, 0) + (r.get("value") or 0)
    return {a: old[a] / tot[a] * 100 for a in old if tot.get(a)}


old_share = age65(Y) if Y else {}


def dwelling(year, kinds):
    # The published table repeats a dwelling type once for its total and again for each flat-type
    # split, and the flat-type dimension is not carried through. First occurrence is the total.
    rows = (AREA.get("dwelling_type_by_area") or {}).get(year) or []
    seen, hit, tot = set(), {}, {}
    for r in rows:
        a, dt = norm(r.get("area")), str(r.get("dwelling_type", ""))
        if a not in land or (a, dt) in seen:
            continue
        seen.add((a, dt))
        if dt == "Total":
            tot[a] = r.get("value") or 0
        elif any(k.lower() in dt.lower() for k in kinds):
            hit[a] = hit.get(a, 0) + (r.get("value") or 0)
    return {a: hit[a] / tot[a] * 100 for a in hit if tot.get(a)}


hdb_share = dwelling(Y, ["hdb"]) if Y else {}
condo_share = dwelling(Y, ["condominium", "other apartments", "apartment"]) if Y else {}
landed_share = dwelling(Y, ["landed"]) if Y else {}

# ---------------------------------------------------------------- assemble
areas = {}
for a in sorted(set(list(land) + list(pop_now))):
    d = {}
    if pop_now.get(a):
        d["pop"] = round(pop_now[a])
    if land.get(a):
        d["land_km2"] = round(land[a], 2)
        if pop_now.get(a):
            d["density"] = round(pop_now[a] / land[a])
    if pop_old.get(a) and pop_now.get(a):
        d["pop_chg"] = round((pop_now[a] / pop_old[a] - 1) * 100, 1)
    for key, src in (("age65", old_share), ("hdb_pct", hdb_share), ("condo_pct", condo_share),
                     ("landed_pct", landed_share)):
        if src.get(a) is not None:
            d[key] = round(src[a], 1)
    r = RESALE.get(a) or next((v for k, v in RESALE.items() if norm(TOWN_ALIAS.get(k, k)) == a), None)
    if r:
        for key in ("resale", "resale_psm", "resale_5y"):
            if r.get(key) is not None:
                d[key] = r[key]
    if region_of.get(a):
        d["region"] = region_of[a]
    if constituency.get(a):
        d["constituency"] = constituency[a]
    if d:
        areas[a] = d

METRICS = [
    {"key": "pop", "label": f"Resident population {Y}", "unit": "people"},
    {"key": "density", "label": "Population density", "unit": "per km²"},
    {"key": "pop_chg", "label": f"Population change {Y_OLD}→{Y}", "unit": "%"},
    {"key": "age65", "label": "Aged 65 and over", "unit": "%"},
    {"key": "hdb_pct", "label": "Living in HDB flats", "unit": "%"},
    {"key": "condo_pct", "label": "Living in condominiums", "unit": "%"},
    {"key": "landed_pct", "label": "Living in landed property", "unit": "%"},
    {"key": "land_km2", "label": "Land area", "unit": "km²"},
    {"key": "resale", "label": "HDB resale price (12m)", "unit": "S$"},
    {"key": "resale_psm", "label": "HDB resale price per m²", "unit": "S$/m²"},
    {"key": "resale_5y", "label": "HDB resale, 5-year change", "unit": "%"},
]
METRICS = [m for m in METRICS if any(m["key"] in d for d in areas.values())]

populated = {a: d for a, d in areas.items() if d.get("pop")}
by_pop = sorted(populated, key=lambda a: -populated[a]["pop"])
by_den = sorted([a for a in populated if populated[a].get("density")], key=lambda a: -populated[a]["density"])
tot_pop = sum(d["pop"] for d in populated.values())
_median_den = by_den[len(by_den) // 2]
LAND_POP = sum(land[a] for a in populated if land.get(a))    # land under the populated areas only
res_tot = u.last(POP.get("core_indicators / Resident Population"))

verdict = (
    f"Singapore's <b>{len(land)} planning areas</b> hold <b>{tot_pop:,.0f}</b> residents across "
    f"<b>{sum(land.values()):,.0f} km²</b> of land, but they are nothing like each other: "
    f"<b>{by_pop[0].title()}</b> is the most populous at <b>{populated[by_pop[0]]['pop']:,.0f}</b>, "
    f"and <b>{by_den[0].title()}</b> the densest at <b>{populated[by_den[0]]['density']:,.0f} people per km²</b> — "
    f"<b>{populated[by_den[0]]['density']/populated[_median_den]['density']:,.0f}×</b> the median populated area. "
    f"<b>{len(land)-len(populated)}</b> of the {len(land)} areas record no resident population at all — military "
    f"ground, water catchment, the port, industrial estate and the outlying islands."
)

rows = []
for a in by_pop:
    d = areas[a]
    rows.append([a.title(), d.get("region", ""), d.get("constituency", ""), d.get("pop"), d.get("land_km2"),
                 d.get("density"), d.get("pop_chg"), d.get("age65"), d.get("hdb_pct"),
                 d.get("condo_pct"), d.get("landed_pct")])

bl = [
    B.verdict("Fifty-five Singapores", verdict),
    B.kpis([
        B.kpi("Planning areas", str(len(land))),
        B.kpi("Populated areas", str(len(populated))),
        B.kpi("Land area", f"{sum(land.values()):,.0f}", unit="km²"),
        B.kpi("Residents mapped", f"{tot_pop/1e6:,.2f}", unit="m", asof=Y),
        # The level belongs in the tile's own text: passed as `delta` it was drawn as a green
        # rise arrow, as if 290k residents were a 290k increase.
        B.kpi("Most populous", by_pop[0].title(),
              asof=f"{populated[by_pop[0]]['pop']/1000:,.0f}k residents, {Y}"),
        B.kpi("Densest", by_den[0].title(),
              asof=f"{populated[by_den[0]]['density']/1000:,.1f}k people per km², {Y}"),
    ]),
    B.section("Population by planning area",
              "Open the <a href='#map'>Map 3D</a> tab to colour and extrude these same numbers on the ground."),
    B.rank(f"Residents, {Y}", [{"name": a.title(), "value": populated[a]["pop"]} for a in by_pop[:28]],
           unit="people", width="g2"),
    B.rank("People per km²", [{"name": a.title(), "value": populated[a]["density"]} for a in by_den[:28]],
           unit="per km²", width="g2",
           note=f"Density here is residents divided by the area's URA Master Plan polygon, computed on this "
                f"tab — {LAND_POP:,.1f} km² across the {len(populated)} populated planning areas. The "
                f"<a href='#population'>Population</a> tab's national density uses SingStat's published land "
                f"area for the whole country, reclaimed and unpopulated ground included, so the two numbers "
                f"are on different denominators and will not reconcile."),
]
# A percentage change off a near-empty base is not a comparable number: Tengah went from a
# handful of residents to a town, which on a shared axis is a single bar 2,000x everything else.
# Areas under this many residents in the base year are ranked out and reported in the foot instead.
SMALL_BASE = 5000
if any(d.get("pop_chg") is not None for d in populated.values()):
    _have_chg = [a for a in populated if populated[a].get("pop_chg") is not None]
    small = sorted([a for a in _have_chg if (pop_old.get(a) or 0) < SMALL_BASE],
                   key=lambda a: -populated[a]["pop_chg"])
    chg = sorted([a for a in _have_chg if a not in set(small)], key=lambda a: -populated[a]["pop_chg"])
    shown, _seen = [], set()
    for a in chg[:14] + chg[-10:]:
        if a not in _seen:
            _seen.add(a)
            shown.append(a)
    foot = None
    if small:
        foot = (f"{len(small)} of the {len(_have_chg)} areas with a {Y_OLD} count are left out of this ranking: "
                f"they held fewer than {SMALL_BASE:,} residents in {Y_OLD}, so the percentage describes the base, "
                f"not the area. Their actual numbers, {Y_OLD} → {Y}: "
                + "; ".join(f"{a.title()} {pop_old[a]:,.0f} → {populated[a]['pop']:,.0f} residents "
                            f"({populated[a]['pop_chg']:+,.0f}%)" if abs(populated[a]['pop_chg']) >= 1000
                            else f"({populated[a]['pop_chg']:+,.1f}%)" for a in small) + ".")
    _chg_block = B.rank(f"Population change {Y_OLD} → {Y}",
                        [{"name": a.title(), "value": populated[a]["pop_chg"],
                          "color": "#38c793" if populated[a]["pop_chg"] >= 0 else "#ef3340"}
                         for a in shown], unit="%", width="g2",
                        note=f"Where Singapore is actually growing — new towns absorbing supply — and where it is "
                             f"thinning. Ranked over the {len(chg)} planning areas that already held "
                             f"{SMALL_BASE:,}+ residents in {Y_OLD}.")
    if foot:                         # blocks.rank() takes no foot=; the renderer reads the key
        _chg_block["foot"] = foot
    bl.append(_chg_block)
if hdb_share:
    bl.append(B.rank("Share living in HDB flats",
                     [{"name": a.title(), "value": hdb_share[a]} for a in
                      sorted(hdb_share, key=lambda a: -hdb_share[a])[:28]], unit="%", width="g2",
                     note="The clearest official proxy for the income character of a district."))

if RESALE:
    rs = {a: areas[a]["resale"] for a in areas if areas[a].get("resale")}
    bl.append(B.rank("HDB resale price by area, rolling 12 months",
                     [{"name": a.title(), "value": rs[a]} for a in sorted(rs, key=lambda a: -rs[a])],
                     unit="S$", width="g2",
                     note="The same numbers drive the resale colour ramp on the <a href='#map'>3D map</a>. "
                          "Full detail on the <a href='#housing'>Housing</a> tab."))

for a in areas:
    pass
rows = [r + [areas[r0].get("resale"), areas[r0].get("resale_psm")]
        for r, r0 in ((r, r[0].upper().replace("-", " ")) for r in rows)]

bl += [
    B.section("Every area, side by side"),
    B.table("Planning areas",
            ["Area", "Region", "Constituency", f"Pop {Y}", "km²", "Density", f"Δ{Y_OLD}-{Y}", "65+ %", "HDB %",
             "Condo %", "Landed %", "Resale S$", "S$/m²"],
            rows, fmt=["s", "s", "s", "int", "d1", "int", "signpct", "d1", "d1", "d1", "d1", "int", "int"], width="g1",
            foot="Constituency is the electoral division whose boundary contains the planning area's centroid — "
                 "several areas straddle two divisions, so treat it as indicative."),
]

write_web("regions", extra={"blocks": bl, "metrics": METRICS, "areas": areas},
          coverage={"start": str(Y_OLD or ""), "end": str(Y or "")},
          sources=u.sources("society_population_area", "society_population") +
                  [{"name": "URA Master Plan planning area / subzone boundaries (via data.gov.sg)",
                    "url": "https://data.gov.sg/"}],
          notes=["Land area is computed from the official Master Plan polygons on a local equirectangular "
                 "projection. Densities on this tab therefore use the Master Plan denominator, not SingStat's "
                 "published national land area used on the Population tab.",
                 "Population by planning area is published only for census and mid-decade survey years."])
ckpt_mark("build_regions", rows=len(areas))
print(f"  regions: {len(areas)} areas, {len(METRICS)} map metrics, {len(constituency)} constituency joins")
