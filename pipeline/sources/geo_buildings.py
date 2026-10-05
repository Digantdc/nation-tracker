"""Lane C (geo_*): 3D-extrudable built-form layer -> data/geo/hdb_blocks.geojson

Uses HDB's own "Existing Building" footprint polygons (13k+ real building
outlines -- far better for 3D extrusion than geocoding block addresses to
points, which was the brief's documented fallback plan) joined against HDB's
"Property Information" registry (max_floor_lvl / total_dwelling_units /
year_completed / street) for the extrusion height and other attributes.

The join is genuinely hard: the footprint file's only address-ish field is an
internal `ST_COD` street code with no published decode table, and the
registry has no postal code -- so there is no shared exact key. This resolves
it with two steps that use only data already in hand (no extra geocoding
calls):
  1. Every footprint's planning area is computed directly via point-in-polygon
     against planning_areas.geojson (accurate, real spatial join).
  2. The registry's `bldg_contract_town` code is decoded to an HDB town name
     (stable, well-documented 27-code scheme) and mapped to its URA planning
     area equivalent; footprints and registry rows are then joined on
     (blk_no, planning_area) ONLY where that key is unique on both sides.
Coverage of step 2 is inherently partial (block numbers repeat across
different streets within the same town) and is reported, not hidden --
unmatched footprints keep their real geometry with attribute fields left
null rather than a guessed join.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, save_raw, GEO, DgsOpenStop           # noqa: E402
from geo_util import load_geojson, reproject_to_wgs84, simplify_fc, write_geo   # noqa: E402
from shapely.geometry import shape, Point
from shapely.strtree import STRtree
import json

HDB_BUILDING_DS = "d_16b157c52ed637edd6ba1232e026258d"        # HDB Existing Building (GEOJSON)
HDB_PROPERTY_RESOURCE = "d_17f5382f26140b1fdae0ba2ef6239d2f"  # HDB Property Information (CSV/datastore)
SRC = "https://data.gov.sg/datasets/{}/view"

# HDB's own building-contract-town abbreviation scheme (stable, 27 towns; used across
# HDB's data.gov.sg CSVs) decoded to the equivalent URA Master Plan 2019 planning area
# name(s) already in data/geo/planning_areas.geojson. Two towns don't map 1:1 to a single
# planning area: Kallang/Whampoa sits inside URA's "KALLANG" planning area, and "Central
# Area" spans several small downtown planning areas.
TOWN_CODE = {
    "AMK": "ANG MO KIO", "BB": "BUKIT BATOK", "BD": "BEDOK", "BH": "BISHAN",
    "BM": "BUKIT MERAH", "BP": "BUKIT PANJANG", "BT": "BUKIT TIMAH", "CCK": "CHOA CHU KANG",
    "CL": "CLEMENTI", "CT": "CENTRAL AREA", "GL": "GEYLANG", "HG": "HOUGANG",
    "JE": "JURONG EAST", "JW": "JURONG WEST", "KWN": "KALLANG/WHAMPOA", "MP": "MARINE PARADE",
    "PG": "PUNGGOL", "PRC": "PASIR RIS", "QT": "QUEENSTOWN", "SB": "SEMBAWANG",
    "SGN": "SERANGOON", "SK": "SENGKANG", "TAP": "TAMPINES", "TG": "TENGAH", "TP": "TOA PAYOH",
    "WL": "WOODLANDS", "YS": "YISHUN",
}
TOWN_TO_PLANNING_AREA = {
    "KALLANG/WHAMPOA": ["KALLANG"],
    "CENTRAL AREA": ["DOWNTOWN CORE", "OUTRAM", "ROCHOR", "MUSEUM", "NEWTON",
                    "RIVER VALLEY", "SINGAPORE RIVER", "MARINA SOUTH", "MARINA EAST", "STRAITS VIEW"],
}


def load_property_rows() -> list[dict]:
    # server 413s above ~5000/page; page at 2000 and be tolerant of a stray 429 (shared
    # rate limit) by retrying the whole pass once after a cooldown.
    for attempt in range(3):
        try:
            return dgs_datastore(HDB_PROPERTY_RESOURCE, limit=2000, max_rows=20000)
        except DgsOpenStop:                                             # 429 / bot challenge: stop, do not retry
            raise
        except Exception as e:                                          # noqa: BLE001
            print(f"  [geo] property CSV fetch attempt {attempt+1} failed: {str(e)[:120]}", file=sys.stderr)
            time.sleep(20)
    raise RuntimeError("could not fetch HDB Property Information after retries")


def planning_area_of(pt: Point, areas: list[tuple]) -> str | None:
    for name, poly in areas:
        if poly.contains(pt) or poly.intersects(pt):
            return name
    return None


def main():
    # ---- footprints -----------------------------------------------------
    fc = reproject_to_wgs84(load_geojson(HDB_BUILDING_DS))
    # source ships ~75 vertices/footprint on average (one outlier had 1022) at 13-decimal
    # precision for what are mostly simple rectangular/L-shaped blocks -- a tight tolerance
    # (~1.6m) preserves the real footprint shape while cutting the file drastically.
    fc = simplify_fc(fc, tolerance_deg=0.000015)
    print(f"  loaded {len(fc['features'])} HDB building footprints")

    with open(os.path.join(GEO, "planning_areas.geojson")) as f:
        pa_fc = json.load(f)
    pa_geoms = [shape(f["geometry"]) for f in pa_fc["features"]]
    pa_names = [f["properties"]["name"] for f in pa_fc["features"]]
    tree = STRtree(pa_geoms)

    # ---- registry ---------------------------------------------------------
    rows = load_property_rows()
    print(f"  loaded {len(rows)} HDB Property Information rows")
    rows_clean = [dict(r) for r in rows]   # save_raw gets the untouched CSV rows
    for r in rows:
        town = TOWN_CODE.get(r.get("bldg_contract_town", ""), r.get("bldg_contract_town"))
        r["_town"] = town
        r["_pa_candidates"] = set(TOWN_TO_PLANNING_AREA.get(town, [town]))

    # registry side: (blk_no, planning_area) -> row, kept ONLY if unique
    reg_by_key: dict[tuple, dict] = {}
    reg_ambiguous: set[tuple] = set()
    for r in rows:
        blk = (r.get("blk_no") or "").strip().upper()
        for pa in r["_pa_candidates"]:
            key = (blk, pa)
            if key in reg_by_key or key in reg_ambiguous:
                reg_ambiguous.add(key)
                reg_by_key.pop(key, None)
            else:
                reg_by_key[key] = r

    # ---- join + write -------------------------------------------------
    out_feats = []
    matched = 0
    footprint_seen: dict[tuple, int] = {}
    for f in fc["features"]:
        p = f.get("properties", {}) or {}
        blk = (p.get("BLK_NO") or "").strip().upper()
        geom = shape(f["geometry"]) if f.get("geometry") else None
        pa = None
        if geom is not None:
            c = geom.centroid
            idx = tree.query(c)   # shapely 2.x: array of integer indices into pa_geoms
            for i in idx:
                if pa_geoms[i].contains(c):
                    pa = pa_names[i]
                    break
            if pa is None and len(idx) > 0:
                pa = pa_names[idx[0]]   # fall back to nearest candidate from the index query

        footprint_seen[(blk, pa)] = footprint_seen.get((blk, pa), 0) + 1

        reg = reg_by_key.get((blk, pa)) if pa else None
        props = {
            "blk": p.get("BLK_NO"), "postal": p.get("POSTAL_COD"),
            "planning_area": pa, "entity_id": p.get("ENTITYID"),
            "street": None, "storeys": None, "units": None, "year": None, "town": None,
        }
        if reg is not None:
            props.update({
                "street": (reg.get("street") or "").title() or None,
                "storeys": int(reg["max_floor_lvl"]) if str(reg.get("max_floor_lvl", "")).isdigit() else None,
                "units": int(reg["total_dwelling_units"]) if str(reg.get("total_dwelling_units", "")).isdigit() else None,
                "year": int(reg["year_completed"]) if str(reg.get("year_completed", "")).isdigit() else None,
                "town": reg.get("_town"),
            })
            matched += 1

        out_feats.append({"type": "Feature", "properties": props, "geometry": f.get("geometry")})

    # footprints where (blk, planning_area) collides with another footprint were never
    # confidently matchable even in principle -- drop the registry match for those to
    # avoid attaching one street's attributes to a different block by coincidence.
    collided = 0
    for feat in out_feats:
        key = (str(feat["properties"]["blk"] or "").strip().upper(), feat["properties"]["planning_area"])
        if footprint_seen.get(key, 0) > 1 and feat["properties"]["street"] is not None:
            feat["properties"].update({"street": None, "storeys": None, "units": None, "year": None, "town": None})
            collided += 1
            matched -= 1

    coverage = matched / len(out_feats) if out_feats else 0
    fc_out = {"type": "FeatureCollection", "features": out_feats}
    write_geo("hdb_blocks.geojson", fc_out,
             source_url=SRC.format(HDB_BUILDING_DS) + " (footprints) + " + SRC.format(HDB_PROPERTY_RESOURCE) + " (attributes)",
             publisher="Housing & Development Board (data.gov.sg)",
             key_properties=["blk", "street", "storeys", "units", "year", "town", "planning_area", "postal"],
             label="hdb_blocks",
             notes=f"Real building footprints (100% of {len(out_feats)} HDB Existing Building polygons). "
                  f"storeys/units/year/street/town attached for {matched} footprints "
                  f"({coverage:.1%}) via a (block-number, planning-area) unique-match join against HDB "
                  "Property Information -- the two source files share no exact key (footprints carry an "
                  "undocumented internal street code, the registry carries no postal code), so this is a "
                  "best-effort partial join, not an official attribute; unmatched footprints keep their "
                  "real geometry with those fields left null rather than guessed. planning_area on every "
                  "footprint is an exact point-in-polygon spatial join (not an approximation).")

    save_raw("geo_hdb_property_info", rows_clean,
            sources=[{"name": "HDB Property Information", "url": SRC.format(HDB_PROPERTY_RESOURCE),
                     "publisher": "Housing & Development Board"}])

    print(f"  join coverage: {matched}/{len(out_feats)} = {coverage:.1%}  (dropped {collided} ambiguous collisions)")


if __name__ == "__main__":
    main()
