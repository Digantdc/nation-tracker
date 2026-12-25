"""Tier 5 — nature/parks.json (GeoJSON polygons: name, type park|nature_reserve|park_connector|garden, agency, area_ha, source; PCN lines as
type park_connector), nature/heritage_trees.json [[lon,lat,species,girthM|null,heightM|null,id]] (+ meta), nature/tree_conservation.json (GeoJSON)."""
from __future__ import annotations
import json, re
from collections import Counter

import shapely
from shapely.geometry import shape

from . import common as C
from .datasets import BY_SLUG, src

OUT = C.DATA / "nature"
M2_PER_DEG2 = 111000.0 * 111000.0   # near the equator


def area_ha(g):
    try:
        return round(shape(g).area * M2_PER_DEG2 / 1e4, 2)
    except Exception:  # noqa: BLE001
        return None


def fc(feats, **meta):
    return {"type": "FeatureCollection", **meta, "features": feats}


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    stats, feats = {}, []
    types = Counter()
    # ---- NParks Parks and Nature Reserves (polygon truth) ------------------------------------------------------
    raw = C.cached(BY_SLUG["nparks_parks"]["id"])
    nparks_names = set()
    if raw:
        n = 0
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g or g["type"] not in ("Polygon", "MultiPolygon"):
                continue
            p = C.props_of(f)
            name = C.title(p.get("NAME")) or None
            nr = str(p.get("N_RESERVE") or "").strip().upper() in ("Y", "YES", "TRUE", "1") or bool(re.search(r"nature reserve|national park", name or "", re.I))
            t = "nature_reserve" if nr else "park"
            types[t] += 1
            if name:
                nparks_names.add(name.upper())
            feats.append({"type": "Feature", "geometry": g, "properties": {"id": f"nparks_{i}", "name": name, "type": t, "agency": "NParks", "code": C.clean(p.get("L_CODE")),
                                                                            "area_ha": area_ha(g), "source": src("nparks_parks")}})
            n += 1
        stats["nparks_parks"] = n
        C.manifest_update("nparks_parks", rows=n, outputs=["data/twin/nature/parks.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    else:
        C.manifest_update("nparks_parks", status="skipped", note="not downloaded")
    # ---- MP2025 Nature Reserve + National Park boundary --------------------------------------------------------
    raw = C.cached(BY_SLUG["mp2025_nature_reserves"]["id"])
    if raw:
        n = 0
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g or g["type"] not in ("Polygon", "MultiPolygon"):
                continue
            p = C.props_of(f)
            feats.append({"type": "Feature", "geometry": g, "properties": {"id": f"mp25nr_{i}", "name": C.title(p.get("NAME")) or None, "type": "nature_reserve", "agency": "URA (MP2025 boundary)",
                                                                            "classification": C.clean(p.get("CLASSIFCTN")), "area_ha": area_ha(g), "source": src("mp2025_nature_reserves")}})
            n += 1; types["nature_reserve_boundary"] += 1
        stats["mp2025_nature_reserves"] = n
        C.manifest_update("mp2025_nature_reserves", rows=n, outputs=["data/twin/nature/parks.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    else:
        C.manifest_update("mp2025_nature_reserves", status="skipped", note="not downloaded")
    # ---- MP2025 Park layer (planned + existing; no names) -------------------------------------------------------
    raw = C.cached(BY_SLUG["mp2025_parks"]["id"])
    if raw:
        n, status = 0, Counter()
        existing = shapely.unary_union([shape(x["geometry"]) for x in feats if x["properties"]["type"] == "park"]) if feats else None
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g or g["type"] not in ("Polygon", "MultiPolygon"):
                continue
            p = C.props_of(f)
            st = C.clean(p.get("PRP_STATUS")) or None
            status[st] += 1
            s = shape(g)
            # skip MP2025 polygons that merely duplicate an NParks park (≥60 % covered)
            if existing is not None and not s.is_empty:
                try:
                    if s.intersection(existing).area >= 0.6 * s.area:
                        continue
                except Exception:  # noqa: BLE001
                    pass
            feats.append({"type": "Feature", "geometry": g, "properties": {"id": f"mp25park_{i}", "name": C.title(p.get("NAME")) or None, "type": "park", "agency": "URA (MP2025 park layer)",
                                                                            "status": st, "classification": C.clean(p.get("CLASSIFCTN")), "planned": bool(st and "PROPOSED" in st.upper()),
                                                                            "area_ha": area_ha(g), "source": src("mp2025_parks")}})
            n += 1; types["park_mp2025"] += 1
        stats["mp2025_parks"] = {"added": n, "status": dict(status)}
        C.manifest_update("mp2025_parks", rows=n, outputs=["data/twin/nature/parks.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=f"polygons not already covered by an NParks park; PRP_STATUS {dict(status)}")
    else:
        C.manifest_update("mp2025_parks", status="skipped", note="not downloaded")
    # ---- Park Connector Network lines --------------------------------------------------------------------------
    raw = C.cached(BY_SLUG["park_connectors"]["id"])
    if raw:
        n = 0
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g or g["type"] not in ("LineString", "MultiLineString"):
                continue
            p = C.props_of(f)
            feats.append({"type": "Feature", "geometry": g, "properties": {"id": f"pcn_{i}", "name": C.title(p.get("NAME")) or None, "type": "park_connector", "agency": "NParks (URA MP2019 SDCP line)",
                                                                            "status": C.clean(p.get("PRP_STATUS")), "area_ha": None, "source": src("park_connectors")}})
            n += 1; types["park_connector"] += 1
        stats["park_connectors"] = n
        C.manifest_update("park_connectors", rows=n, outputs=["data/twin/nature/parks.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    else:
        C.manifest_update("park_connectors", status="skipped", note="not downloaded")
    if feats:
        nb = C.write_json(OUT / "parks.json", fc(feats, src="NParks + URA MP2025/MP2019 via data.gov.sg", types=dict(types)))
        stats["parks_json"] = {"features": len(feats), "bytes": nb, "types": dict(types)}
    # ---- Heritage Trees ----------------------------------------------------------------------------------------
    raw = C.cached(BY_SLUG["heritage_trees"]["id"])
    if raw:
        rows, bad = [], 0
        for i, f in enumerate(C.load_geojson(raw)):
            pt = C.point_of(f.get("geometry"))
            if not pt or not C.in_bbox(*pt):
                bad += 1; continue
            p = C.props_of(f)
            species = C.clean(p.get("NAME")) or C.clean(p.get("SPECIES")) or None
            girth = C.fnum(p.get("GIRTH")) or C.fnum(p.get("GRTH_SIZE"))          # not in this layer (null); kept for the row shape
            ht = C.fnum(p.get("HEIGHT"))                                            # HT is the heritage-tree ID ("HT 2007-163"), not a height
            desc = C.clean(p.get("DESCRIPTION"))
            m = re.match(r"Common Name\s*:\s*(.+?)\.(?:\s|$)", desc or "")
            common = m.group(1).strip() if m else None
            rows.append([round(pt[0], 7), round(pt[1], 7), species, girth, ht, C.clean(p.get("HT")) or f"ht_{i}", C.clean(p.get("HYPERLINK")), desc, common])
        nb = C.write_json(OUT / "heritage_trees.json", rows)   # CONTRACT Addition: [[lon,lat,species,girthM|null,heightM|null,id,url|null,desc|null,commonName|null]]
        stats["heritage_trees"] = {"rows": len(rows), "bad": bad}
        C.manifest_update("heritage_trees", rows=len(rows), bytes=nb, outputs=["data/twin/nature/heritage_trees.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                          note="row [lon,lat,species,girth|null,height|null,id,url,desc,common]; the layer carries no girth/height (HT = tree id)")
    else:
        C.manifest_update("heritage_trees", status="skipped", note="not downloaded")
    # ---- Tree Conservation Areas ------------------------------------------------------------------------------
    raw = C.cached(BY_SLUG["tree_conservation"]["id"])
    if raw:
        tfeats = []
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g:
                continue
            p = C.props_of(f)
            tfeats.append({"type": "Feature", "geometry": g, "properties": {"id": f"tca_{i}", "name": C.title(p.get("NAME")) or None, "region": C.clean(p.get("REGION")), "info": C.clean(p.get("MORE_INFO")),
                                                                             "area_ha": area_ha(g), "source": src("tree_conservation")}})
        nb = C.write_json(OUT / "tree_conservation.json", fc(tfeats, src=src("tree_conservation"), note="Tree Conservation Areas (Parks and Trees Act): felling trees with girth > 1 m needs NParks approval"))
        stats["tree_conservation"] = len(tfeats)
        C.manifest_update("tree_conservation", rows=len(tfeats), bytes=nb, outputs=["data/twin/nature/tree_conservation.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    else:
        C.manifest_update("tree_conservation", status="skipped", note="not downloaded")
    C.log("nature:", json.dumps(stats)[:800])
    return stats
