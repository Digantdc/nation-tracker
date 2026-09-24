"""Lane C (geo_*): bonus non-HDB building footprint layer -> data/geo/buildings_all.geojson

The brief's primary buildings_3d ask (hdb_blocks.geojson, see geo_buildings.py)
is HDB-only; this is the "also grab any official building-footprint dataset
you find" bonus. CORRECTION after inspecting the actual data (2026-09-03):
URA's Master Plan 2025 Building layer is NOT a comprehensive island-wide
footprint set as its name suggests -- it is overwhelmingly HDB blocks again
(13,827 of 15,392 raw features, BLDG_TYPE "HDB"/" HDB"), which duplicate
hdb_blocks.geojson's real footprints with strictly fewer attributes (no
storeys/units/year). So this output KEEPS ONLY the non-HDB rows -- LANDMARK,
HIGHER EDUCATIONAL INSTITUTION, H&MC (health & medical care) -- ~1,565
buildings that add real new coverage rather than a redundant, weaker copy of
data already landed. Not a full city-wide building layer; URA does not
appear to publish one at that granularity as open data (checked 2026-09-03).
No storeys/height attribute exists for these either.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from geo_util import load_geojson, reproject_to_wgs84, simplify_fc, write_geo   # noqa: E402

BUILDING_DS = "d_255551acbbce32df735e14d62e067e4f"   # Master Plan 2025 Building Layer
SRC = "https://data.gov.sg/datasets/{}/view"


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main():
    log("downloading (raw ~60MB)...")
    fc = load_geojson(BUILDING_DS, timeout=180)
    log(f"downloaded+parsed: {len(fc['features'])} buildings")

    fc = reproject_to_wgs84(fc)

    feats = []
    skipped_hdb = 0
    for f in fc["features"]:
        p = f.get("properties", {}) or {}
        btype = (p.get("BLDG_TYPE") or "").strip()
        if btype.upper() == "HDB":
            skipped_hdb += 1   # redundant with hdb_blocks.geojson's real footprints + attributes
            continue
        feats.append({"type": "Feature",
                      "properties": {"building_type": btype},
                      "geometry": f.get("geometry")})
    log(f"kept {len(feats)} non-HDB buildings, skipped {skipped_hdb} HDB duplicates")
    fc = {"type": "FeatureCollection", "features": feats}
    fc = simplify_fc(fc, tolerance_deg=0.00002)   # ~2m, kept tighter than HDB's since many footprints are small
    log("simplified")

    write_geo("buildings_all.geojson", fc,
             source_url=SRC.format(BUILDING_DS),
             publisher="Urban Redevelopment Authority (data.gov.sg), Master Plan 2025",
             key_properties=["building_type"],
             label="buildings_all",
             notes="Bonus non-HDB building footprints (LANDMARK / HIGHER EDUCATIONAL INSTITUTION / H&MC) "
                  "from URA's MP2025 Building layer -- HDB-tagged rows from that source were dropped as "
                  "redundant with hdb_blocks.geojson's richer footprints+attributes. NOT a comprehensive "
                  "island-wide building set despite the source layer's name (see module docstring); no "
                  "storeys/height attribute exists for these either.")
    log(f"done: {len(feats)} buildings written")


if __name__ == "__main__":
    main()
