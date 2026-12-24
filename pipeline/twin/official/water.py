"""Tier 6 — utilities/water_official.json: GeoJSON named waterbodies from SLA National Map Polygon (Hydrographic + Coastal_Outlines folders:
rivers, canals, reservoirs, ponds, islands/coastline, runways) + MP2025 Waterbody polygons (geometry truth, unnamed → name from the SLA polygon
that overlaps most). kind ∈ reservoir|river|canal|pond|lake|marsh|drain|sea|island|coastline|runway|waterbody|…"""
from __future__ import annotations
import json, re
from collections import Counter

import shapely
from shapely.geometry import shape, box, mapping
from shapely.strtree import STRtree

from . import common as C
from .datasets import BY_SLUG, src

GRID_BOX = box(*C.BBOX)


def clip(g):
    """GeoJSON geometry clipped to the grid box (None when nothing is left); Johor / open-sea polygons get trimmed."""
    try:
        s = shape(g)
        if not s.is_valid:
            s = shapely.make_valid(s)
        if GRID_BOX.contains(s):
            return g
        c = s.intersection(GRID_BOX)
        if c.is_empty:
            return None
        if c.geom_type == "GeometryCollection":
            parts = [x for x in c.geoms if x.geom_type in ("Polygon", "MultiPolygon")]
            if not parts:
                return None
            c = shapely.unary_union(parts)
        return mapping(c)
    except Exception:  # noqa: BLE001
        return None

from . import common as C
from .datasets import BY_SLUG, src

OUT = C.DATA / "utilities"
M2_PER_DEG2 = 111000.0 * 111000.0


def kind_of(name, folder):
    n = (name or "").upper(); f = (folder or "").upper()
    if "RUNWAY" in f: return "runway"
    if "COASTAL" in f: return "island" if n.startswith(("PULAU", "P.", "SENTOSA", "ST JOHN", "KUSU", "LAZARUS", "SISTERS", "JURONG ISLAND", "CONEY")) or "ISLAND" in n or "PULAU" in n else "coastline"
    if "RESERVOIR" in n: return "reservoir"
    if "CANAL" in n: return "canal"
    if "RIVER" in n or "SUNGEI" in n or "SUNGAI" in n: return "river"
    if "DRAIN" in n: return "drain"
    if "POND" in n: return "pond"
    if "LAKE" in n: return "lake"
    if "MARSH" in n or "SWAMP" in n or "WETLAND" in n: return "marsh"
    if "SEA" in n or "STRAIT" in n or "SELAT" in n or "HARBOUR" in n or "BASIN" in n: return "sea"
    if "CBD" in f or "BUSINESS" in f: return "cbd"
    if "PARK" in f or "RESERVE" in f: return "park"
    return "waterbody"


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    stats, feats = {}, []
    kinds, folders = Counter(), Counter()
    named = []
    raw = C.cached(BY_SLUG["sla_national_map_polygon"]["id"])
    clipped_away = 0
    if raw:
        n = 0
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g or g["type"] not in ("Polygon", "MultiPolygon"):
                continue
            p = C.props_of(f)
            folder = C.clean(p.get("FOLDERPATH")) or ""
            folders[folder] += 1
            if not re.search(r"hydro|coast|runway|airport", folder, re.I):
                continue   # parks come from NParks (nature.py); CBD boundary is not water
            g = clip(g)
            if g is None:
                clipped_away += 1
                continue
            name = C.clean(p.get("NAME"))
            k = kind_of(name, folder)
            kinds[k] += 1
            try:
                s = shape(g)
                area = round(s.area * M2_PER_DEG2 / 1e4, 2)
            except Exception:  # noqa: BLE001
                s, area = None, None
            feats.append({"type": "Feature", "geometry": g, "properties": {"id": f"sla_{i}", "name": C.title(name) if name else None, "kind": k, "folder": folder,
                                                                            "symbol": C.clean(p.get("SYMBOLID")), "area_ha": area, "source": src("sla_national_map_polygon")}})
            if s is not None and name and k not in ("runway", "coastline", "island", "cbd", "park"):
                named.append((s, C.title(name), k))
            n += 1
        stats["sla"] = {"kept": n, "outside_grid_dropped": clipped_away, "folders": dict(folders), "kinds": dict(kinds)}
        C.manifest_update("sla_national_map_polygon", rows=n, outputs=["data/twin/utilities/water_official.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                          note=f"kept Hydrographic + Coastal_Outlines + Airport_Runway folders; folders seen {dict(folders)}"[:400])
    else:
        C.manifest_update("sla_national_map_polygon", status="skipped", note="not downloaded")
    raw = C.cached(BY_SLUG["mp2025_waterbody"]["id"])
    if raw:
        tree = STRtree([s for s, _, _ in named]) if named else None
        n, got_name, status = 0, 0, Counter()
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g or g["type"] not in ("Polygon", "MultiPolygon"):
                continue
            p = C.props_of(f)
            st = C.clean(p.get("PRP_STATUS")); status[st] += 1
            g = clip(g)
            if g is None:
                continue
            try:
                s = shape(g)
                if not s.is_valid:
                    s = shapely.make_valid(s)
            except Exception:  # noqa: BLE001
                continue
            name, k = None, "waterbody"
            if tree is not None:
                best = 0
                for j in tree.query(s):
                    try:
                        a = named[j][0].intersection(s).area
                    except Exception:  # noqa: BLE001
                        continue
                    if a > best and a > 0.2 * min(s.area, named[j][0].area):
                        best, name, k = a, named[j][1], named[j][2]
            if name:
                got_name += 1
            kinds[k] += 1
            feats.append({"type": "Feature", "geometry": g, "properties": {"id": f"mp25w_{i}", "name": name, "kind": k, "status": st, "planned": bool(st and "PROPOSED" in st.upper()),
                                                                            "area_ha": round(s.area * M2_PER_DEG2 / 1e4, 2), "name_source": "SLA National Map Polygon overlap" if name else None,
                                                                            "source": src("mp2025_waterbody")}})
            n += 1
        stats["mp2025_waterbody"] = {"polygons": n, "named_by_overlap": got_name, "status": dict(status)}
        C.manifest_update("mp2025_waterbody", rows=n, outputs=["data/twin/utilities/water_official.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=f"{got_name} named by SLA overlap")
    else:
        C.manifest_update("mp2025_waterbody", status="skipped", note="not downloaded")
    if feats:
        names = sorted({x["properties"]["name"] for x in feats if x["properties"]["name"] and x["properties"]["kind"] == "reservoir"})
        nb = C.write_json(OUT / "water_official.json", {"type": "FeatureCollection", "src": "SLA National Map Polygon + URA MP2025 Waterbody via data.gov.sg", "kinds": dict(kinds),
                                                        "reservoirs": names, "features": feats})
        stats["water_official"] = {"features": len(feats), "bytes": nb, "reservoirs": names, "tekong": any("TEKONG" in (x["properties"]["name"] or "").upper() for x in feats)}
    C.log("water:", json.dumps(stats)[:900])
    return stats
