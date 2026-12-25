"""Tier 4 — transport/bus_stops.json [[lon,lat,code,name|null,road|null]] (names via E1 roads/bus_stops_osm.json by code),
transport/mrt_exits.json [[lon,lat,station,exit]], transport/cycling_paths.json (GeoJSON), transport/carparks.json [{id,n,lon,lat,type,lots|null,agency}]."""
from __future__ import annotations
import json, re
from collections import Counter

from . import common as C
from .datasets import BY_SLUG, src

OUT = C.DATA / "transport"


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    stats = {}
    # ---- bus stops --------------------------------------------------------------------------------------------
    raw = C.cached(BY_SLUG["bus_stops"]["id"])
    if raw:
        names = {}
        p = C.DATA / "roads/bus_stops_osm.json"
        if p.exists():
            for row in json.loads(p.read_text(encoding="utf-8")):
                if len(row) >= 4 and row[3]:
                    names[re.sub(r"\D", "", str(row[3]))] = row[2]
        rows, named, dropped = [], 0, 0
        for f in C.load_geojson(raw):
            pr = C.props_of(f); pt = C.point_of(f.get("geometry"))
            if not pt or not C.in_bbox(*pt):
                dropped += 1; continue
            code = C.clean(pr.get("BUS_STOP_NUM")) or C.clean(pr.get("BUS_STOP_N")) or None
            nm = names.get(re.sub(r"\D", "", code or ""))
            if nm: named += 1
            rows.append([round(pt[0], 7), round(pt[1], 7), code, nm, None])
        nb = C.write_json(OUT / "bus_stops.json", rows)   # CONTRACT Addition: [[lon,lat,code,name|null,road|null]]
        stats["bus_stops"] = {"rows": len(rows), "named": named, "dropped": dropped}
        C.manifest_update("bus_stops", rows=len(rows), outputs=["data/twin/transport/bus_stops.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=f"{named} named via OSM codes")
    else:
        C.manifest_update("bus_stops", status="skipped", note="not downloaded")
    # ---- MRT exits ---------------------------------------------------------------------------------------------
    raw = C.cached(BY_SLUG["mrt_exits"]["id"])
    if raw:
        rows = []
        for f in C.load_geojson(raw):
            pr = C.props_of(f); pt = C.point_of(f.get("geometry"))
            if pt and C.in_bbox(*pt):
                st = C.clean(pr.get("STATION_NA")) or ""
                st = re.sub(r"\s+(MRT|LRT)\s+STATION$", "", st, flags=re.I)
                rows.append([round(pt[0], 7), round(pt[1], 7), C.title(st), C.clean(pr.get("EXIT_CODE"))])
        nb = C.write_json(OUT / "mrt_exits.json", rows)   # CONTRACT Addition: [[lon,lat,station,exit]]
        stats["mrt_exits"] = len(rows)
        C.manifest_update("mrt_exits", outputs=["data/twin/rail/stations.json", "data/twin/rail/future.json", "data/twin/transport/mrt_exits.json"])
    # ---- cycling paths -----------------------------------------------------------------------------------------
    raw = C.cached(BY_SLUG["cycling_paths"]["id"])
    if raw:
        feats, kinds = [], Counter()
        for i, f in enumerate(C.load_geojson(raw)):
            g = f.get("geometry")
            if not g or g["type"] not in ("LineString", "MultiLineString"):
                continue
            pr = C.props_of(f)
            kind = C.clean(pr.get("CYL_PATH")) or "cycling path"
            kinds[kind] += 1
            feats.append({"type": "Feature", "geometry": g, "properties": {"id": f"cyc_{i}", "kind": kind, "agency": C.clean(pr.get("AGENCY_MAINT")), "src": src("cycling_paths")}})
        nb = C.write_json(OUT / "cycling_paths.json", {"type": "FeatureCollection", "src": src("cycling_paths"), "kinds": dict(kinds), "features": feats})
        stats["cycling_paths"] = {"features": len(feats), "kinds": dict(kinds)}
        C.manifest_update("cycling_paths", rows=len(feats), bytes=nb, outputs=["data/twin/transport/cycling_paths.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    else:
        C.manifest_update("cycling_paths", status="skipped", note="not downloaded")
    # ---- HDB carparks (CSV, SVY21) -------------------------------------------------------------------------------
    raw = C.cached(BY_SLUG["hdb_carparks"]["id"])
    if raw:
        rows, bad = [], 0
        for r in C.dgs_open.parse_csv(raw):
            x, y = C.fnum(r.get("x_coord")), C.fnum(r.get("y_coord"))
            if x is None or y is None:
                bad += 1; continue
            lon, lat = C.svy21_to_wgs84(x, y)
            if not C.in_bbox(lon, lat):
                bad += 1; continue
            rows.append({"id": f"hdbcp_{r.get('car_park_no')}", "n": C.title(r.get("address")), "lon": round(lon, 7), "lat": round(lat, 7),
                         "type": C.title(r.get("car_park_type")), "lots": None, "agency": "HDB", "code": r.get("car_park_no"),
                         "system": C.title(r.get("type_of_parking_system")), "short_term": r.get("short_term_parking"), "free": r.get("free_parking"),
                         "night": r.get("night_parking"), "decks": C.fnum(r.get("car_park_decks")), "gantry_m": C.fnum(r.get("gantry_height")),
                         "basement": r.get("car_park_basement"), "src": src("hdb_carparks")})
        nb = C.write_json(OUT / "carparks.json", rows)   # CONTRACT Addition: [{id,n,lon,lat,type,lots|null,agency,...}]
        stats["carparks"] = {"rows": len(rows), "bad": bad}
        C.manifest_update("hdb_carparks", rows=len(rows), bytes=nb, outputs=["data/twin/transport/carparks.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note="lots null: capacity comes from the keyless realtime Carpark Availability API (lane L1)")
    else:
        C.manifest_update("hdb_carparks", status="skipped", note="not downloaded")
    C.log("transport:", json.dumps(stats)[:600])
    return stats
