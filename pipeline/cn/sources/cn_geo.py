"""Lane D (geography) — province-level boundaries for the China tracker.

Geometry source: Alibaba DataV GeoAtlas `areas_v3` (https://geo.datav.aliyun.com/areas_v3/bound/
100000_full.json). This is NOT an official publication. It is used because the Ministry of Natural
Resources' standard map service (bzdt.ch.mnr.gov.cn) publishes *images* (approved standard maps as
JPG/PDF) and a tile service that needs a registered key — it publishes no downloadable vector
province boundaries. Every surface that draws these polygons must carry that caveat; see
docs/cn/SOURCES_GEO.md and the caveat card in web/map_cn.js.

Writes:
  data/cn/geo/provinces.geojson       34 polygon features, properties:
                                      adcode, name_zh (official long name), key (cn_lib.prov_key),
                                      name_en, type, centroid [lon, lat]
  data/cn/geo/boundary_lines.geojson  the `100000_JD` line feature(s) DataV ships alongside the
                                      polygons (national boundary / South China Sea islands line)

Run: SGNT_COUNTRY=cn python3 pipeline/cn/sources/cn_geo.py
"""
import sys, os, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/

from common import fetch, save_raw, ckpt_mark, now_sgt, GEO, today          # noqa: E402
from cn_lib import PROVINCES, BY_ADCODE, MAINLAND, prov_key, prov_en, src   # noqa: E402

from shapely.geometry import shape, mapping                                 # noqa: E402
from shapely.ops import unary_union                                         # noqa: E402

URL = "https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json"
PUBLISHER = "Alibaba DataV GeoAtlas (not an official publication)"
TOL = 0.01        # simplification tolerance in degrees (~1.1 km) — a national map at zoom ~3.3
DP = 4            # coordinate decimal places kept after simplification (~11 m)
CAVEAT = ("Boundaries are Alibaba DataV GeoAtlas, not an official Chinese government publication. "
          "The Ministry of Natural Resources standard map service publishes images and keyed tiles, "
          "not downloadable vector boundaries.")


def _round(obj, dp=DP):
    """Round every coordinate in a nested GeoJSON coordinate list."""
    if isinstance(obj, (int, float)):
        return round(float(obj), dp)
    return [_round(x, dp) for x in obj]


def _dedupe(coords):
    """Rounding can collapse neighbouring vertices; drop the duplicates it creates."""
    if not coords or not isinstance(coords[0], list):
        return coords
    if isinstance(coords[0][0], list):
        return [_dedupe(c) for c in coords]
    out = [coords[0]]
    for c in coords[1:]:
        if c != out[-1]:
            out.append(c)
    return out


def _clean(geom, tol=TOL):
    """Simplify (topology-preserving) then round. Falls back to the unsimplified geometry if the
    simplification produces something invalid or empty — never silently drop a province."""
    g = shape(geom)
    try:
        s = g.simplify(tol, preserve_topology=True)
        if s.is_empty or not s.is_valid:
            s = g.simplify(tol / 5, preserve_topology=True)
        if s.is_empty:
            s = g
    except Exception:                                    # noqa: BLE001
        s = g
    m = mapping(s)
    c = _dedupe(_round(m["coordinates"]))
    return {"type": m["type"], "coordinates": c}, s


def _centroid(props, geom_shape):
    """Prefer DataV's own published centroid; fall back to a representative point inside the
    polygon (never the bare centroid, which for a crescent-shaped unit can land outside it)."""
    for k in ("centroid", "center"):
        v = props.get(k)
        if isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v):
            return [round(float(v[0]), 4), round(float(v[1]), 4)]
    try:
        p = geom_shape.representative_point()
        return [round(p.x, 4), round(p.y, 4)]
    except Exception:                                    # noqa: BLE001
        return None


def _write(path, fc):
    with open(path, "w") as f:
        json.dump(fc, f, separators=(",", ":"), ensure_ascii=False)
    return os.path.getsize(path)


def main():
    raw = json.loads(fetch(URL, ttl=7 * 86400).decode("utf8", "replace"))
    feats = raw.get("features") or []
    print(f"  downloaded {len(feats)} features from DataV")

    provinces, lines, unmatched = [], [], []
    for f in feats:
        p = f.get("properties") or {}
        g = f.get("geometry")
        if not g:
            continue
        adcode = p.get("adcode")
        gtype = g.get("type", "")
        # `100000_JD` is DataV's boundary-line feature, not a statistical unit. It ships as a
        # MultiPolygon of ten hairline slivers (the dashes drawn in the South China Sea), so it is
        # re-cast here as a MultiLineString: a line file that a line layer can draw directly, and
        # simplified an order of magnitude more gently so the short dashes survive.
        if "Line" in gtype or not isinstance(adcode, int):
            geom, _ = _clean(g, TOL / 10)
            if geom["type"] in ("Polygon", "MultiPolygon"):
                rings = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
                geom = {"type": "MultiLineString", "coordinates": [r[0] for r in rings if r and r[0]]}
            lines.append({"type": "Feature",
                          "properties": {"adcode": str(adcode), "name_zh": p.get("name") or "",
                                         "kind": "boundary_line",
                                         "label": "boundary line as published by DataV (adchar JD)"},
                          "geometry": geom})
            continue
        reg = BY_ADCODE.get(adcode)
        name_zh = reg[1] if reg else p.get("name")
        key = prov_key(name_zh) or prov_key(p.get("name"))
        if not key:
            unmatched.append((adcode, p.get("name")))
        geom, shp = _clean(g)
        provinces.append({"type": "Feature",
                          "properties": {"adcode": adcode, "name_zh": name_zh, "key": key,
                                         "name_en": prov_en(key) if key else p.get("name"),
                                         "type": reg[4] if reg else None,
                                         "centroid": _centroid(p, shp)},
                          "geometry": geom})

    # ---- verification: every one of the 34 register units must be present and keyed
    keys = [f["properties"]["key"] for f in provinces]
    missing = [p[2] for p in PROVINCES if p[2] not in keys]
    dupes = sorted({k for k in keys if keys.count(k) > 1})
    checks = [
        f"features downloaded: {len(feats)}",
        f"polygon units: {len(provinces)} (register has {len(PROVINCES)}) -> "
        f"{'OK' if len(provinces) == len(PROVINCES) else 'MISMATCH'}",
        f"every unit keyed by cn_lib.prov_key: {'OK' if not unmatched else 'FAILED ' + str(unmatched)}",
        f"register units missing from the file: {'none -> OK' if not missing else missing}",
        f"duplicate keys: {'none -> OK' if not dupes else dupes}",
        f"mainland units present (NBS reports on these): "
        f"{sum(1 for k in MAINLAND if k in keys)}/{len(MAINLAND)}",
        f"boundary line features: {len(lines)}",
    ]
    for c in checks:
        print("   ", c)

    pfc = {"type": "FeatureCollection", "crs": "EPSG:4326", "features": provinces}
    lfc = {"type": "FeatureCollection", "crs": "EPSG:4326", "features": lines}
    os.makedirs(GEO, exist_ok=True)
    kb_p = _write(os.path.join(GEO, "provinces.geojson"), pfc) / 1024
    kb_l = _write(os.path.join(GEO, "boundary_lines.geojson"), lfc) / 1024
    print(f"    provinces.geojson       {len(provinces):>3d} features  {kb_p:>8.1f} KB")
    print(f"    boundary_lines.geojson  {len(lines):>3d} features  {kb_l:>8.1f} KB")
    if kb_p > 600:
        print(f"  WARNING provinces.geojson is {kb_p:.0f} KB (> 600 KB target) — raise TOL")

    sources = [src("China province-level boundaries (areas_v3 100000_full)", URL, PUBLISHER,
                   retrieved=today(), method="json-api",
                   note=CAVEAT)]
    save_raw("cn_geo", {
        "files": [{"file": "provinces.geojson", "features": len(provinces), "size_kb": round(kb_p, 1),
                   "crs": "EPSG:4326", "simplify_tolerance_deg": TOL, "coord_decimals": DP},
                  {"file": "boundary_lines.geojson", "features": len(lines), "size_kb": round(kb_l, 1),
                   "crs": "EPSG:4326"}],
        "units": [{"adcode": f["properties"]["adcode"], "key": f["properties"]["key"],
                   "name_zh": f["properties"]["name_zh"], "name_en": f["properties"]["name_en"],
                   "type": f["properties"]["type"], "centroid": f["properties"]["centroid"]}
                  for f in provinces],
        "mainland_keys": MAINLAND,
    }, sources=sources, notes=checks + [
        CAVEAT,
        "Statistics cover the 31 mainland units; Hong Kong, Macao and Taiwan are drawn but carry no NBS data.",
        f"Geometry simplified with shapely preserve_topology at tolerance {TOL} deg and rounded to {DP} dp.",
    ])
    ok = not unmatched and not missing and len(provinces) == len(PROVINCES)
    ckpt_mark("cn_geo", ok=ok, rows=len(provinces),
              note=f"{len(provinces)} provinces, {len(lines)} boundary lines, {kb_p:.0f} KB")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main()
