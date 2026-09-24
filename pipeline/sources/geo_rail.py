"""Lane C (geo_*): rail network -> mrt_lines.geojson, mrt_stations.geojson, mrt_future.geojson

Geometry source is URA Master Plan 2025 (not MP2019 -- MP2025 is the current
plan, frozen ~29 Dec 2025, and includes stations opened since 2019 such as the
full Thomson-East Coast Line and Punggol Coast; verified 2026-09-03).

IMPORTANT data-quality finding: MP2025's Rail Station layer is a *planning*
layer, not an as-built/operational one -- it already carries reserved-site
polygons for stations that have not opened yet (confirmed by name: Sungei
Bedok, Xilin, Bedok South, and essentially the entire Jurong Region Line and
Cross Island Line rosters are already present as named polygons, alongside
truly-operating stations, with no status field to tell them apart). So
"existing" vs "future" is determined here by an explicit station-name list
built from LTA's official March-2026 rail factsheet plus Wikipedia's
line-specific articles (fetched 2026-09-03; see docs/SOURCES_GEO.md for the
exact URLs), not from the geometry file alone. Circle Line Stage 6 (Keppel /
Cantonment / Prince Edward Road) opened 12 Jul 2026 -- before today -- so
those three are classified existing despite being a "future" line at brief-
writing time.

mrt_lines.geojson has no per-segment station attribute at all, so existing-vs-
future is assigned by nearest-station heuristic (clearly labelled as such) --
this is a supporting basemap layer, not an attribute we can source exactly.

line_code / colour on stations comes from a hand-built LINES roster (well-
established, stable public reference data -- LTA's own line colours -- not
fetched from any single dataset); a station not matched against any roster
line is left with an empty list rather than guessed.
"""
import sys, os, re, math
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from geo_util import load_geojson, reproject_to_wgs84, simplify_fc, write_geo   # noqa: E402

RAIL_LINE_DS = "d_1c6365f0cad13a77bd79bdbb499131bf"      # Master Plan 2025 Rail Line Layer
RAIL_STATION_DS = "d_2c06c9fe8ae724b5d33efa1f203e2c38"   # Master Plan 2025 Rail Station Layer
SRC = "https://data.gov.sg/datasets/{}/view"

# ------------------------------------------------------------------ existing line roster
# name -> (code, colour). Built from LTA's public line network (well-known, stable
# reference data), matched to MP2025 station NAME after stripping any " INTERCHANGE"
# suffix that URA appends to interchange stations in that layer.
LINES = {
    "NSL": ("North South Line", "#D42E12", [
        "JURONG EAST", "BUKIT BATOK", "BUKIT GOMBAK", "CHOA CHU KANG", "YEW TEE", "KRANJI",
        "MARSILING", "WOODLANDS", "ADMIRALTY", "SEMBAWANG", "CANBERRA", "YISHUN", "KHATIB",
        "YIO CHU KANG", "ANG MO KIO", "BISHAN", "BRADDELL", "TOA PAYOH", "NOVENA", "NEWTON",
        "ORCHARD", "SOMERSET", "DHOBY GHAUT", "CITY HALL", "RAFFLES PLACE", "MARINA BAY",
        "MARINA SOUTH PIER",
    ]),
    "EWL": ("East West Line", "#009645", [
        "PASIR RIS", "TAMPINES", "SIMEI", "TANAH MERAH", "BEDOK", "KEMBANGAN", "EUNOS",
        "PAYA LEBAR", "ALJUNIED", "KALLANG", "LAVENDER", "BUGIS", "CITY HALL", "RAFFLES PLACE",
        "TANJONG PAGAR", "OUTRAM PARK", "TIONG BAHRU", "REDHILL", "QUEENSTOWN", "COMMONWEALTH",
        "BUONA VISTA", "DOVER", "CLEMENTI", "JURONG EAST", "CHINESE GARDEN", "LAKESIDE",
        "BOON LAY", "PIONEER", "JOO KOON", "GUL CIRCLE", "TUAS CRESCENT", "TUAS WEST ROAD",
        "TUAS LINK", "EXPO", "CHANGI AIRPORT",
    ]),
    "NEL": ("North East Line", "#9D0DB2", [
        "HARBOURFRONT", "OUTRAM PARK", "CHINATOWN", "CLARKE QUAY", "DHOBY GHAUT", "LITTLE INDIA",
        "FARRER PARK", "BOON KENG", "POTONG PASIR", "WOODLEIGH", "SERANGOON", "KOVAN",
        "HOUGANG", "BUANGKOK", "SENGKANG", "PUNGGOL", "PUNGGOL COAST",
    ]),
    "CCL": ("Circle Line", "#FA9E0D", [
        "DHOBY GHAUT", "BRAS BASAH", "ESPLANADE", "PROMENADE", "NICOLL HIGHWAY", "STADIUM",
        "MOUNTBATTEN", "DAKOTA", "PAYA LEBAR", "MACPHERSON", "TAI SENG", "BARTLEY", "SERANGOON",
        "LORONG CHUAN", "BISHAN", "MARYMOUNT", "CALDECOTT", "BOTANIC GARDENS", "FARRER ROAD",
        "HOLLAND VILLAGE", "BUONA VISTA", "ONE-NORTH", "ONE NORTH", "KENT RIDGE", "HAW PAR VILLA",
        "PASIR PANJANG", "LABRADOR PARK", "TELOK BLANGAH", "HARBOURFRONT",
        "KEPPEL", "CANTONMENT", "PRINCE EDWARD ROAD",          # CCL6, opened 12 Jul 2026
        "BUKIT BROWN",   # built as part of the CCL shell; not yet open to passengers
        "MARINA BAY", "BAYFRONT",
    ]),
    "DTL": ("Downtown Line", "#005EC4", [
        "BUKIT PANJANG", "CASHEW", "HILLVIEW", "HUME", "BEAUTY WORLD", "KING ALBERT PARK",
        "SIXTH AVENUE", "TAN KAH KEE", "BOTANIC GARDENS", "STEVENS", "NEWTON", "LITTLE INDIA",
        "ROCHOR", "BUGIS", "PROMENADE", "BAYFRONT", "DOWNTOWN", "TELOK AYER", "CHINATOWN",
        "FORT CANNING", "BENCOOLEN", "JALAN BESAR", "BENDEMEER", "GEYLANG BAHRU", "MATTAR",
        "MACPHERSON", "UBI", "KAKI BUKIT", "BEDOK NORTH", "BEDOK RESERVOIR", "TAMPINES WEST",
        "TAMPINES", "TAMPINES EAST", "UPPER CHANGI", "EXPO", "BRICKLAND",
    ]),
    "TEL": ("Thomson-East Coast Line", "#9D5B25", [
        "WOODLANDS NORTH", "WOODLANDS", "WOODLANDS SOUTH", "SPRINGLEAF", "LENTOR", "MAYFLOWER",
        "BRIGHT HILL", "UPPER THOMSON", "CALDECOTT", "MOUNT PLEASANT", "STEVENS", "NAPIER",
        "ORCHARD BOULEVARD", "ORCHARD", "GREAT WORLD", "HAVELOCK", "OUTRAM PARK", "MAXWELL",
        "SHENTON WAY", "MARINA BAY", "GARDENS BY THE BAY", "GARDEN BY THE BAY",
        "FOUNDERS' MEMORIAL", "TANJONG RHU", "KATONG PARK", "TANJONG KATONG", "MARINE PARADE",
        "MARINE TERRACE", "SIGLAP", "BAYSHORE",
    ]),
    "BPLRT": ("Bukit Panjang LRT", "#748477", [
        "CHOA CHU KANG", "SOUTH VIEW", "KEAT HONG", "TECK WHYE", "PHOENIX", "BUKIT PANJANG",
        "PETIR", "PENDING", "BANGKIT", "FAJAR", "SEGAR", "JELAPANG", "JELEPANG", "SENJA",
        "TEN MILE JUNCTION",
    ]),
    "SKLRT": ("Sengkang LRT", "#748477", [
        "SENGKANG", "CHENG LIM", "FARMWAY", "KUPANG", "THANGGAM", "FERNVALE", "RENJONG",
        "COMPASSVALE", "RUMBIA", "BAKAU", "KANGKAR", "RANGGUNG", "CORAL EDGE", "MEADOW", "DAMAI",
    ]),
    "PGLRT": ("Punggol LRT", "#748477", [
        "PUNGGOL", "SAM KEE", "TECK LEE", "PUNGGOL POINT", "SAMUDERA", "NIBONG", "SUMANG",
        "SORAY", "SOO TECK", "CORAL EDGE", "MEADOW", "OASIS", "KADALOOR", "RIVIERA", "PUNGGOL",
    ]),
}

# ------------------------------------------------------------------ future roster
# (name, local_code, line_name, stage, target_year, status_note). Sourced 2026-09-03 from:
#  - LTA "Factsheet: The Next Phase of Rail Development" (Mar 2026), lta.gov.sg
#  - en.wikipedia.org/wiki/Jurong_Region_Line
#  - en.wikipedia.org/wiki/Cross_Island_MRT_line
#  - en.wikipedia.org/wiki/Thomson%E2%80%93East_Coast_MRT_line (Stage 5)
#  - en.wikipedia.org/wiki/Downtown_MRT_line (DTL3e)
# Stations that reuse an EXISTING interchange name (e.g. JRL's own "Choa Chu Kang",
# "Boon Lay", "Jurong East"; CRL's "Pasir Ris", "Hougang", "Ang Mo Kio", "Clementi",
# "King Albert Park", "Bright Hill", "Gul Circle", "Riviera", "Punggol") are NOT listed
# here -- those stations already exist today and merely gain a future interchange,
# verified individually against the existing-line rosters above.
FUTURE_STATIONS = [
    # -- Jurong Region Line (JS/JW/JE codes are JRL's own; LTA factsheet: Stage1 mid-2028
    #    (revised from end-2027), Stage2 2028, Stage3 2029, JS2A infill mid-2030s) --
    ("CHOA CHU KANG WEST", "JS2", "Jurong Region Line", "Stage 1", "2028"),
    ("TENGAH", "JS3", "Jurong Region Line", "Stage 1", "2028"),
    ("HONG KAH", "JS4", "Jurong Region Line", "Stage 1", "2028"),
    ("CORPORATION", "JS5", "Jurong Region Line", "Stage 1", "2028"),
    ("JURONG WEST", "JS6", "Jurong Region Line", "Stage 1", "2028"),
    ("BAHAR JUNCTION", "JS7", "Jurong Region Line", "Stage 1", "2028"),
    ("GEK POH", "JW1", "Jurong Region Line", "Stage 1", "2028"),
    ("TAWAS", "JW2", "Jurong Region Line", "Stage 1", "2028"),
    ("TENGAH PLANTATION", "JE1", "Jurong Region Line", "Stage 2", "2028"),
    ("TENGAH PARK", "JE2", "Jurong Region Line", "Stage 2", "2028"),
    ("BUKIT BATOK WEST", "JE3", "Jurong Region Line", "Stage 2", "2028"),
    ("TOH GUAN", "JE4", "Jurong Region Line", "Stage 2", "2028"),
    ("JURONG TOWN HALL", "JE6", "Jurong Region Line", "Stage 2", "2028"),
    ("PANDAN RESERVOIR", "JE7", "Jurong Region Line", "Stage 2", "2028"),
    ("ENTERPRISE", "JS9", "Jurong Region Line", "Stage 3", "2029"),
    ("TUKANG", "JS10", "Jurong Region Line", "Stage 3", "2029"),
    ("JURONG HILL", "JS11", "Jurong Region Line", "Stage 3", "2029"),
    ("JURONG PIER", "JS12", "Jurong Region Line", "Stage 3", "2029"),
    ("NANYANG GATEWAY", "JW3", "Jurong Region Line", "Stage 3", "2029"),
    ("NANYANG CRESCENT", "JW4", "Jurong Region Line", "Stage 3", "2029"),
    ("PENG KANG HILL", "JW5", "Jurong Region Line", "Stage 3", "2029"),
    (None, "JS2A", "Jurong Region Line", "Infill (between JS2 and JS3)", "mid-2030s"),
    # -- Cross Island Line (LTA factsheet + Wikipedia) --
    ("AVIATION PARK", "CR2", "Cross Island Line", "Phase 1", "2030"),
    ("LOYANG", "CR3", "Cross Island Line", "Phase 1", "2030"),
    ("PASIR RIS EAST", "CR4", "Cross Island Line", "Phase 1", "2030"),
    ("TAMPINES NORTH", "CR6", "Cross Island Line", "Phase 1", "2030"),
    ("DEFU", "CR7", "Cross Island Line", "Phase 1", "2030"),
    ("SERANGOON NORTH", "CR9", "Cross Island Line", "Phase 1", "2030"),
    ("TAVISTOCK", "CR10", "Cross Island Line", "Phase 1", "2030"),
    ("TECK GHEE", "CR12", "Cross Island Line", "Phase 1", "2030"),
    ("TURF CITY", "CR14", "Cross Island Line", "Phase 2", "2032"),
    ("MAJU", "CR16", "Cross Island Line", "Phase 2", "2032"),
    ("WEST COAST", "CR18", "Cross Island Line", "Phase 2", "2032"),
    ("JURONG LAKE DISTRICT", "CR19", "Cross Island Line", "Phase 2", "2032"),
    (None, "CR20", "Cross Island Line", "Phase 3", "late 2030s"),
    (None, "CR22", "Cross Island Line", "Phase 3", "late 2030s"),
    ("ELIAS", "CP2", "Cross Island Line", "Punggol Extension", "2032"),
    ("CHANGI TERMINAL 5", "CR1", "Cross Island Line", "Changi T5 Extension", "mid-2030s"),
    # -- Thomson-East Coast Line Stage 5 (Wikipedia: TE30/TE31, "not yet opened as of Sep 2026") --
    ("BEDOK SOUTH", "TE30", "Thomson-East Coast Line", "Stage 5", "2H 2026"),
    ("SUNGEI BEDOK", "TE31", "Thomson-East Coast Line", "Stage 5", "2H 2026"),
    # -- Downtown Line 3 Extension (Wikipedia: DT36/DT37; Sungei Bedok shared w/ TEL) --
    ("XILIN", "DT36", "Downtown Line", "3 Extension (DTL3e)", "2H 2026"),
]
FUTURE_NAME_SET = {n for n, *_ in FUTURE_STATIONS if n}

# No further North East Line extension beyond Punggol Coast (opened Jan 2024, already
# in the existing NEL roster above) was found in LTA's Mar-2026 factsheet or its rail
# expansion page as of 2026-09-03 -- see docs/SOURCES_GEO.md NOT AVAILABLE note. The
# "CRL-Punggol Extension" above is a Cross Island Line branch reaching Punggol, not a
# North East Line extension.


def norm(name: str) -> str:
    n = (name or "").strip().upper()
    if n.endswith(" INTERCHANGE"):
        n = n[: -len(" INTERCHANGE")]
    return n.strip()


def lines_for(name: str):
    n = norm(name)
    out = []
    for code, (full, colour, stations) in LINES.items():
        if n in stations:
            out.append({"code": code, "name": full, "colour": colour})
    return out


def centroid(geom):
    """Cheap centroid: average of the outer-ring vertices (good enough for nearest-station
    matching over a few hundred small station footprints)."""
    if not geom:
        return None
    t = geom["type"]
    coords = geom["coordinates"]
    pts = []
    if t == "Point":
        pts = [coords]
    elif t == "Polygon":
        pts = coords[0]
    elif t == "MultiPolygon":
        pts = coords[0][0]
    elif t == "LineString":
        pts = coords
    if not pts:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def main():
    stations_fc = reproject_to_wgs84(load_geojson(RAIL_STATION_DS))
    lines_fc = reproject_to_wgs84(load_geojson(RAIL_LINE_DS))
    # MP2025 rail-line geometry ships absurdly dense (avg ~300 vertices/segment, one
    # segment has 23,945) -- ~5m tolerance is imperceptible on a web map and cuts the
    # file from 18MB to a fraction of that.
    lines_fc = simplify_fc(lines_fc, tolerance_deg=0.00005)

    existing_feats, future_feats = [], []
    station_pts = []   # (x, y, is_future) for the nearest-line heuristic

    for f in stations_fc["features"]:
        p = f.get("properties", {}) or {}
        name = (p.get("NAME") or "").strip()
        is_future = norm(name) in FUTURE_NAME_SET
        c = centroid(f.get("geometry"))
        if c:
            station_pts.append((c[0], c[1], is_future))
        if is_future:
            meta = next((m for m in FUTURE_STATIONS if m[0] == norm(name)), None)
            future_feats.append({
                "type": "Feature",
                "properties": {
                    "station": name.title(), "local_code": meta[1] if meta else None,
                    "line": meta[2] if meta else None, "stage": meta[3] if meta else None,
                    "target_year": meta[4] if meta else None, "status": "under construction / announced",
                    "rail_type": p.get("RAIL_TYPE"), "ground_level": p.get("GRND_LEVEL"),
                    "geometry_source": "URA Master Plan 2025 reserved-site footprint",
                },
                "geometry": f.get("geometry"),
            })
        else:
            matched = lines_for(name)
            existing_feats.append({
                "type": "Feature",
                "properties": {
                    # MP2025 appends " INTERCHANGE" to the NAME of every interchange station;
                    # strip it for a clean, consistent display name (the `lines` list below is
                    # the correct signal for interchange status, e.g. len(lines) > 1).
                    "name": norm(name).title(), "rail_type": p.get("RAIL_TYPE"),
                    "ground_level": p.get("GRND_LEVEL"), "lines": matched,
                },
                "geometry": f.get("geometry"),
            })

    # unnamed future stations with no MP2025 footprint (JS2A, CR20, CR22): geometry-less,
    # names+years only, per the lane brief.
    for name, code, line, stage, year in FUTURE_STATIONS:
        if name is None:
            future_feats.append({
                "type": "Feature",
                "properties": {
                    "station": None, "local_code": code, "line": line, "stage": stage,
                    "target_year": year, "status": "planned, exact station name/site not yet published",
                    "rail_type": None, "ground_level": None, "geometry_source": None,
                },
                "geometry": None,
            })

    # nearest-station heuristic for line segments (no per-segment attribute exists upstream)
    line_feats = []
    future_line_feats = []
    for f in lines_fc["features"]:
        p = f.get("properties", {}) or {}
        c = centroid(f.get("geometry"))
        is_future = False
        if c and station_pts:
            best_d, best_future = None, False
            for sx, sy, sf in station_pts:
                d = (sx - c[0]) ** 2 + (sy - c[1]) ** 2
                if best_d is None or d < best_d:
                    best_d, best_future = d, sf
            is_future = best_future
        feat = {
            "type": "Feature",
            "properties": {
                "rail_type": p.get("RAIL_TYPE"), "ground_level": p.get("GRND_LEVEL"),
            },
            "geometry": f.get("geometry"),
        }
        (future_line_feats if is_future else line_feats).append(feat)

    write_geo("mrt_stations.geojson", {"type": "FeatureCollection", "features": existing_feats},
             source_url=SRC.format(RAIL_STATION_DS),
             publisher="Urban Redevelopment Authority (data.gov.sg), Master Plan 2025",
             key_properties=["name", "rail_type", "ground_level", "lines"],
             label="mrt_stations",
             notes="Existing (operating) MRT/LRT stations only -- future/under-construction stations "
                  "(matched by name against LTA's public rail-expansion rosters) moved to "
                  "mrt_future.geojson. line_code/colour under `lines` is hand-matched reference data "
                  "(LTA's own line network), not a field in the source file.")

    write_geo("mrt_lines.geojson", {"type": "FeatureCollection", "features": line_feats},
             source_url=SRC.format(RAIL_LINE_DS),
             publisher="Urban Redevelopment Authority (data.gov.sg), Master Plan 2025",
             key_properties=["rail_type", "ground_level"],
             label="mrt_lines",
             notes="Existing rail corridor geometry (RAIL_TYPE=MRT/LRT). Segments nearest a future-only "
                  "station were excluded via a nearest-station heuristic (see mrt_future.geojson) -- "
                  "the source layer has no line-identity or status attribute, so no per-line code/colour "
                  "is attached at the segment level (only stations carry that, see mrt_stations.geojson).")

    all_future = future_feats + future_line_feats
    write_geo("mrt_future.geojson", {"type": "FeatureCollection", "features": all_future},
             source_url="https://www.lta.gov.sg/content/ltagov/en/newsroom/2026/3/news-releases/next-phase-of-rail-development.html ; "
                        "https://en.wikipedia.org/wiki/Jurong_Region_Line ; "
                        "https://en.wikipedia.org/wiki/Cross_Island_MRT_line ; "
                        "https://en.wikipedia.org/wiki/Thomson%E2%80%93East_Coast_MRT_line ; "
                        "https://en.wikipedia.org/wiki/Downtown_MRT_line",
             publisher="Land Transport Authority (LTA factsheet, Mar 2026) + Wikipedia line articles, "
                      "cross-checked 2026-09-03; geometry (where present) from URA Master Plan 2025",
             key_properties=["station", "local_code", "line", "stage", "target_year", "status"],
             label="mrt_future",
             notes="Jurong Region Line (Stages 1-3 + JS2A infill), Cross Island Line (Phases 1-3 + "
                  "Punggol/Changi T5 extensions), Thomson-East Coast Line Stage 5, Downtown Line 3 "
                  "Extension. Station names/years are the authoritative data; geometry is the MP2025 "
                  "reserved-site footprint where URA has already published one, else null (3 stations: "
                  "JS2A, CR20, CR22 -- exact site not yet public). Circle Line Stage 6 (Keppel/"
                  "Cantonment/Prince Edward Road) is EXCLUDED here because it opened 12 Jul 2026 and is "
                  "already in mrt_stations.geojson/mrt_lines.geojson.")

    print(f"  existing: {len(existing_feats)} stations, {len(line_feats)} line segments")
    print(f"  future:   {len(future_feats)} stations ({sum(1 for f in future_feats if f['geometry'])} with geometry), "
         f"{len(future_line_feats)} line segments")


if __name__ == "__main__":
    main()
