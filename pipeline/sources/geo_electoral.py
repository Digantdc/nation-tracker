"""Lane C (geo_*): GRC/SMC electoral division boundaries -> electoral_boundaries.geojson

Combines the most recent published set (GE2025) and GE2020 into one
FeatureCollection distinguished by an `election_year` property (both sets
carry the same rough boundaries conceptually but divisions are re-drawn each
election, so they are kept as separate features rather than merged).
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from geo_util import load_geojson, reproject_to_wgs84, write_geo   # noqa: E402

DS_2025 = "d_7ddf956dfc1c59080bf95bba1c58a5d2"   # Electoral Boundary 2025 (GEOJSON)
DS_2020 = "d_6077aa5ab73d447b32f451ea224221b6"   # Electoral Boundary 2020 (GEOJSON)

SRC = "https://data.gov.sg/datasets/{}/view"


def _clean(fc: dict, year: int) -> list[dict]:
    out = []
    for f in fc.get("features", []):
        p = f.get("properties", {}) or {}
        name = p.get("ED_DESC") or p.get("Name") or p.get("Field_1")
        full = p.get("ED_DESC_FU") or name
        code = p.get("NEW_ED") or p.get("ED_CODE")
        is_grc = bool(full) and "GRC" in full.upper()
        out.append({
            "type": "Feature",
            "properties": {
                "name": name, "full_name": full, "code": code,
                "constituency_type": "GRC" if is_grc else "SMC",
                "election_year": year,
            },
            "geometry": f.get("geometry"),
        })
    return out


def main():
    fc25 = reproject_to_wgs84(load_geojson(DS_2025))
    fc20 = reproject_to_wgs84(load_geojson(DS_2020))
    feats = _clean(fc25, 2025) + _clean(fc20, 2020)
    fc = {"type": "FeatureCollection", "features": feats}
    write_geo("electoral_boundaries.geojson", fc,
             source_url=SRC.format(DS_2025) + " , " + SRC.format(DS_2020),
             publisher="Elections Department Singapore (ELD, data.gov.sg)",
             key_properties=["name", "full_name", "code", "constituency_type", "election_year"],
             label="electoral_boundaries",
             notes=f"GE2025 ({len(fc25['features'])} divisions) + GE2020 ({len(fc20['features'])} divisions) "
                  "in one FeatureCollection, distinguished by election_year. GE2025 is the current set.")
    print(f"  2025: {len(fc25['features'])} divisions, 2020: {len(fc20['features'])} divisions")


if __name__ == "__main__":
    main()
