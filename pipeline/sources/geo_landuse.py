"""Lane C (geo_*): Master Plan 2019 Land Use -> data/geo/landuse.geojson

Raw download is ~174MB (tens of thousands of individual parcels) -- far over
the brief's ~25MB budget for a map layer, so this simplifies each parcel's
geometry (the dominant size lever -- source ships far more vertices than a
web map needs) and then dissolves parcels into one (multi)polygon per
top-level LU_DESC class (residential, commercial, business parks, etc.),
per the brief's explicit fallback instruction. Runs as a background process
per the standing token/time-efficiency directive -- this is a genuinely heavy
GIS computation (union of tens of thousands of polygons), not something to
babysit turn-by-turn.
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from geo_util import load_geojson, reproject_to_wgs84, write_geo   # noqa: E402
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

LANDUSE_DS = "d_90d86daa5bfaa371668b84fa5f01424f"   # Master Plan 2019 Land Use layer
SRC = "https://data.gov.sg/datasets/{}/view"


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def main():
    log("downloading (raw ~174MB, this alone can take a while)...")
    fc = load_geojson(LANDUSE_DS, timeout=300)
    log(f"downloaded+parsed: {len(fc['features'])} parcels")

    fc = reproject_to_wgs84(fc)
    log("reprojection check done (no-op if already WGS84)")

    # simplify BEFORE union -- union cost scales with total vertex count, and this is
    # the dominant lever on file size for a dissolved layer (dissolve mainly drops
    # internal seams between same-class neighbours, not overall boundary complexity).
    groups: dict[str, list] = {}
    n_in = len(fc["features"])
    t0 = time.time()
    for i, f in enumerate(fc["features"]):
        geom = f.get("geometry")
        if not geom:
            continue
        cls = (f.get("properties", {}) or {}).get("LU_DESC") or "UNSPECIFIED"
        try:
            g = shape(geom).simplify(0.00003, preserve_topology=True)   # ~3m tolerance
            if g.is_valid and not g.is_empty:
                groups.setdefault(cls, []).append(g)
        except Exception as e:                                          # noqa: BLE001
            log(f"  skip bad geometry at {i}: {str(e)[:100]}")
        if (i + 1) % 20000 == 0:
            log(f"  simplified {i+1}/{n_in} ({time.time()-t0:.0f}s elapsed)")
    log(f"simplified all {n_in} parcels into {len(groups)} classes ({time.time()-t0:.0f}s)")

    features = []
    for cls, geoms in sorted(groups.items()):
        t1 = time.time()
        merged = unary_union(geoms)
        area_sqm = merged.area * (111_320 ** 2)   # rough deg->m conversion at SG's latitude, fine for a KPI not survey use
        features.append({
            "type": "Feature",
            "properties": {"land_use": cls, "n_parcels": len(geoms), "area_sqkm": round(area_sqm / 1e6, 3)},
            "geometry": mapping(merged),
        })
        log(f"  dissolved {cls!r}: {len(geoms)} parcels -> 1 feature ({time.time()-t1:.0f}s)")

    fc_out = {"type": "FeatureCollection", "features": features}
    write_geo("landuse.geojson", fc_out,
             source_url=SRC.format(LANDUSE_DS),
             publisher="Urban Redevelopment Authority (data.gov.sg), Master Plan 2019",
             key_properties=["land_use", "n_parcels", "area_sqkm"],
             label="landuse",
             notes=f"Raw download is ~174MB / {n_in} individual parcels -- dissolved to one feature per "
                  "top-level LU_DESC class (simplified ~3m tolerance beforehand, the dominant size lever) "
                  "per the brief's >25MB fallback instruction. area_sqkm is a rough deg-to-metre "
                  "conversion at Singapore's latitude, fine for a KPI/legend, not survey-grade.")
    log(f"done: {len(features)} land-use classes written")


if __name__ == "__main__":
    main()
