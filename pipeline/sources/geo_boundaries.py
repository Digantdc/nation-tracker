"""Lane C (geo_*): URA Master Plan 2019 administrative boundaries.

planning_areas.geojson  - 55 Planning Areas
subzones.geojson        - ~330 Subzones (+ parent planning area + region)
regions.geojson         - 5 Development Regions

Source: data.gov.sg file datasets, Urban Redevelopment Authority, "(No Sea)"
variants (indicative polygons clipped to land, the standard analytical set).
All three already ship as EPSG:4326 (verified 2026-09-03); geo_util still runs
them through detect_crs/reproject_to_wgs84 defensively in case that changes.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from geo_util import load_geojson, reproject_to_wgs84, remap_props, write_geo  # noqa: E402

PLANNING_AREA_DS = "d_4765db0e87b9c86336792efe8a1f7a66"   # Master Plan 2019 Planning Area Boundary (No Sea)
SUBZONE_DS = "d_8594ae9ff96d0c708bc2af633048edfb"          # Master Plan 2019 Subzone Boundary (No Sea) (GEOJSON)
REGION_DS = "d_bf4d24df9129d5a8ff8cf82e20959ee0"           # Master Plan 2019 Region Boundary (No Sea) (GEOJSON)

SRC = "https://data.gov.sg/datasets/{}/view"


def main():
    # ---- planning areas (55) ---------------------------------------
    fc = reproject_to_wgs84(load_geojson(PLANNING_AREA_DS))
    fc = remap_props(fc, {
        "name": "PLN_AREA_N", "code": "PLN_AREA_C",
        "region": "REGION_N", "region_code": "REGION_C",
    })
    write_geo("planning_areas.geojson", fc, source_url=SRC.format(PLANNING_AREA_DS),
             publisher="Urban Redevelopment Authority (data.gov.sg)",
             key_properties=["name", "code", "region", "region_code"],
             label="planning_areas")

    # ---- subzones (~330) ---------------------------------------------
    fc = reproject_to_wgs84(load_geojson(SUBZONE_DS))
    fc = remap_props(fc, {
        "name": "SUBZONE_N", "code": "SUBZONE_C",
        "planning_area": "PLN_AREA_N", "planning_area_code": "PLN_AREA_C",
        "region": "REGION_N", "region_code": "REGION_C",
    })
    write_geo("subzones.geojson", fc, source_url=SRC.format(SUBZONE_DS),
             publisher="Urban Redevelopment Authority (data.gov.sg)",
             key_properties=["name", "code", "planning_area", "planning_area_code", "region", "region_code"],
             label="subzones")

    # ---- development regions (5) --------------------------------------
    fc = reproject_to_wgs84(load_geojson(REGION_DS))
    fc = remap_props(fc, {"name": "REGION_N", "code": "REGION_C"})
    write_geo("regions.geojson", fc, source_url=SRC.format(REGION_DS),
             publisher="Urban Redevelopment Authority (data.gov.sg)",
             key_properties=["name", "code"], label="regions")


if __name__ == "__main__":
    main()
