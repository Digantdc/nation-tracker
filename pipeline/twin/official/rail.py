"""Tier A — rail/lines.json, rail/stations.json, rail/future.json (CONTRACT §3.3).
Inputs: data/geo/mrt_lines.geojson + mrt_stations.geojson + mrt_future.geojson (official MP2025 geometry, has ground_level),
data/twin/underground/stations_depth.json (research depths; null → −20 default), data/twin/rail/osm_rail.json (OSM bridge/tunnel
hints, station codes, wikidata), data/twin/raw/osm/rail_nodes.ndjson (OSM start_date → opened year), LTA MRT Station Exit."""
from __future__ import annotations
import ast, json, re
from collections import defaultdict, Counter
from pathlib import Path

import shapely
from shapely.geometry import shape, mapping, Point
from shapely.strtree import STRtree

from . import common as C
from .datasets import src, BY_SLUG

OUT = C.DATA / "rail"
DEFAULT_DEPTH = -20
VIADUCT_M = 12
LINE_SRC = "URA Master Plan 2025 rail line (data.gov.sg) via data/geo/mrt_lines.geojson"
STN_SRC = "URA Master Plan 2025 rail station (data.gov.sg) via data/geo/mrt_stations.geojson"
LINE_NAMES = {"NSL": "North South Line", "EWL": "East West Line", "NEL": "North East Line", "CCL": "Circle Line", "DTL": "Downtown Line",
              "TEL": "Thomson-East Coast Line", "JRL": "Jurong Region Line", "CRL": "Cross Island Line", "BPLRT": "Bukit Panjang LRT",
              "SKLRT": "Sengkang LRT", "PGLRT": "Punggol LRT", "CGL": "Changi Airport Branch"}
# MP2025 layer spellings → the station's published name (LTA / station signage); the official spelling is kept in name_official
ALIASES = {"Garden By The Bay": "Gardens by the Bay", "Jelepang": "Jelapang", "Harbourfront": "HarbourFront", "Macpherson": "MacPherson",
           "One North": "one-north", "Mcnair": "McNair",
           "River Valley": "Fort Canning"}   # MP2025 keeps DT20's working name; the station opened (2017) as Fort Canning
WIKIDATA_CACHE = C.DATA / "raw/official/wikidata_stations.json"   # one SPARQL query (CC0; SOURCES_TWIN row 9c)


def _list(v):
    """'lines'/'line_codes' may be real lists or python-repr strings → list."""
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    s = str(v).strip()
    if s.startswith("[") or s.startswith("{"):
        try:
            x = ast.literal_eval(s)
            return list(x) if isinstance(x, (list, tuple)) else [x]
        except Exception:  # noqa: BLE001
            try:
                return list(json.loads(s))
            except Exception:  # noqa: BLE001
                pass
    return [p.strip() for p in re.split(r"[;,/|]", s) if p.strip()]


def norm(s: str | None) -> str:
    s = (s or "").upper()
    s = re.sub(r"\b(MRT|LRT)\s+STATION\b", "", s)
    s = re.sub(r"\bSTATION\b", "", s)
    return re.sub(r"[^A-Z0-9]", "", s)


def _year(v):
    m = re.match(r"\s*(\d{4})", str(v or ""))
    return int(m.group(1)) if m else None


def _codes_of(ref):
    return [c.strip().upper() for c in re.split(r"[;,/ ]+", str(ref or "")) if re.match(r"^[A-Z]{2,3}\d{1,2}[A-Z]?$", c.strip().upper())]


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    lines_fc = json.loads((C.GEO / "mrt_lines.geojson").read_text(encoding="utf-8"))
    stn_fc = json.loads((C.GEO / "mrt_stations.geojson").read_text(encoding="utf-8"))
    fut_fc = json.loads((C.GEO / "mrt_future.geojson").read_text(encoding="utf-8"))
    depths = json.loads((C.DATA / "underground/stations_depth.json").read_text(encoding="utf-8"))
    depths = {k: (v if isinstance(v, dict) else {"depth_m": v, "source": None}) for k, v in depths.items() if not k.startswith("_")}
    osm = json.loads((C.DATA / "rail/osm_rail.json").read_text(encoding="utf-8"))["features"]
    wd_items = {}
    if WIKIDATA_CACHE.exists():
        wd_items = json.loads(WIKIDATA_CACHE.read_text(encoding="utf-8")).get("items", {})
    wd_by_code = {c: (q, v) for q, v in wd_items.items() for c in v.get("codes") or []}
    wd_by_name = {norm(re.sub(r"\s+(MRT|LRT)\s+station$", "", v.get("label") or "", flags=re.I)): (q, v) for q, v in wd_items.items() if v.get("label")}

    def wd_opened(qid, codes, name):
        hit = wd_items.get(qid) if qid else None
        if not hit:
            for c in codes:
                if c in wd_by_code:
                    qid, hit = wd_by_code[c]; break
        if not hit and norm(name) in wd_by_name:
            qid, hit = wd_by_name[norm(name)]
        if not hit:
            return None, None, None
        y = _year(hit.get("opened") or hit.get("inception"))
        return y, ("wikidata:P1619" if hit.get("opened") else "wikidata:P571") if y else None, qid

    # ---- OSM hints ------------------------------------------------------------------------------------------------
    bridge_lines, tunnel_lines, osm_stations, osm_entrances = [], [], [], []
    for f in osm:
        p, g = f["properties"], f["geometry"]
        if g["type"] == "LineString":
            if p.get("bridge") and p.get("bridge") != "no":
                bridge_lines.append(shape(g))
            if p.get("tunnel") and p.get("tunnel") != "no":
                tunnel_lines.append((shape(g), p))
        elif p.get("railway") in ("station", "halt") and (p.get("station") in (None, "subway", "light_rail", "monorail", "train") ):
            osm_stations.append(f)
        elif p.get("railway") in ("subway_entrance", "train_station_entrance"):
            osm_entrances.append(f)
    bridge_tree = STRtree(bridge_lines) if bridge_lines else None
    osm_by_name = defaultdict(list)
    for f in osm_stations:
        osm_by_name[norm(f["properties"].get("name"))].append(f)
    opened_by_name = {}
    raw_nodes = C.DATA / "raw/osm/rail_nodes.ndjson"
    if raw_nodes.exists():
        with open(raw_nodes, encoding="utf-8") as fh:
            for line in fh:
                if "start_date" not in line and "opening_date" not in line:
                    continue
                r = json.loads(line); t = r.get("t") or {}
                if t.get("railway") == "station" and t.get("name"):
                    y = _year(t.get("start_date") or t.get("opening_date"))
                    if y:
                        opened_by_name.setdefault(norm(t["name"]), y)

    # ---- official exits (LTA) ---------------------------------------------------------------------------------------
    exits_by_name, exits_by_code = defaultdict(list), defaultdict(list)
    raw = C.cached(BY_SLUG["mrt_exits"]["id"])
    n_exits = 0
    if raw:
        for f in C.load_geojson(raw):
            p = C.props_of(f); lon, lat = f["geometry"]["coordinates"][:2]
            if not C.in_bbox(lon, lat):
                continue
            label = C.clean(p.get("EXIT_CODE")) or "Exit"
            name = C.clean(p.get("STATION_NA")) or ""
            n_exits += 1
            codes = _codes_of(name) if not re.search(r"STATION", name, re.I) else []
            if codes:
                for c in codes:
                    exits_by_code[c].append([round(lon, 7), round(lat, 7), label])
            else:
                exits_by_name[norm(name)].append([round(lon, 7), round(lat, 7), label])

    # ---- stations: group official polygons by name -----------------------------------------------------------------
    groups, official_name = defaultdict(list), {}
    for f in stn_fc["features"]:
        if f.get("geometry"):
            nm = ALIASES.get(f["properties"]["name"], f["properties"]["name"])
            official_name[nm] = f["properties"]["name"]
            groups[nm].append(f)
    # stations missing from the MP2025 layer but present in OSM with a station code (e.g. Fort Canning DT20)
    fut_names = {norm(f["properties"].get("station")) for f in fut_fc["features"] if f["properties"].get("station")}
    fut_codes = {c for f in fut_fc["features"] for c in _codes_of(f["properties"].get("local_code"))}
    covered = shapely.unary_union([shapely.make_valid(shape(f["geometry"])) for fs in groups.values() for f in fs]).buffer(0.0018)
    extra = 0
    for f in osm_stations:
        p = f["properties"]
        if not _codes_of(p.get("ref")) or not p.get("name"):
            continue
        pt = shape(f["geometry"]).representative_point()
        if covered.contains(pt) or norm(p["name"]) in {norm(k) for k in groups}:
            continue
        if norm(p["name"]) in fut_names or set(_codes_of(p.get("ref"))) & fut_codes:
            continue                                   # planned / under construction → already in future.json (official)
        poly = next((x for x in osm if x["geometry"]["type"] == "Polygon" and x["properties"].get("railway") == "station"
                     and norm(x["properties"].get("name")) == norm(p["name"])), None)
        geom = poly["geometry"] if poly else mapping(pt.buffer(0.0004))
        codes = _codes_of(p.get("ref"))
        gl = "UNDERGROUND" if any(c.startswith(("DT", "NE", "CC", "TE")) for c in codes) else "ABOVEGROUND"
        line_codes = []
        for c in codes:
            pref = re.match(r"[A-Z]+", c).group(0)
            lc = {"NS": "NSL", "EW": "EWL", "NE": "NEL", "CC": "CCL", "DT": "DTL", "TE": "TEL", "CG": "CGL", "JS": "JRL", "JE": "JRL", "JW": "JRL", "CR": "CRL",
                  "BP": "BPLRT", "SE": "SKLRT", "SW": "SKLRT", "PE": "PGLRT", "PW": "PGLRT", "STC": "SKLRT", "PTC": "PGLRT"}.get(pref, pref)
            if lc not in line_codes:
                line_codes.append(lc)
        groups[p["name"]].append({"type": "Feature", "geometry": geom, "properties": {"name": p["name"], "rail_type": "MRT" if gl else "MRT",
                                  "ground_level": gl, "lines": [{"code": c} for c in line_codes], "_osm_only": True}})
        official_name[p["name"]] = None
        extra += 1
    stations, st_geoms, st_meta = [], [], []
    depth_stats = Counter()
    unmatched_codes = 0
    for name, feats in groups.items():
        geoms = []
        for f in feats:
            g = shape(f["geometry"])
            if not g.is_valid:
                g = shapely.make_valid(g)
            geoms.append(g)
        u = shapely.unary_union(geoms)
        rp = u.representative_point()
        lon, lat = round(rp.x, 7), round(rp.y, 7)
        line_codes, levels = [], {}
        for f in feats:
            gl = f["properties"].get("ground_level")
            for ln in _list(f["properties"].get("lines")):
                code = ln.get("code") if isinstance(ln, dict) else str(ln)
                if code and code not in line_codes:
                    line_codes.append(code)
                if code:
                    levels[code] = gl
        underground = any(f["properties"].get("ground_level") == "UNDERGROUND" for f in feats)
        gl = "UNDERGROUND" if underground else "ABOVEGROUND"
        d = depths.get(name) or depths.get(official_name.get(name) or "") or {}
        if underground:
            if d.get("depth_m") is not None:
                depth_m, depth_source = float(d["depth_m"]), "research"
                depth_stats["research"] += 1
            else:
                depth_m, depth_source = DEFAULT_DEPTH, "default"
                depth_stats["default"] += 1
        else:
            depth_m, depth_source = 0, "surface"
            depth_stats["surface"] += 1
        # OSM station node(s): codes, wikidata, opened
        codes, wikidata, wikipedia, name_zh, name_ms, name_ta = [], None, None, None, None, None
        cands = osm_by_name.get(norm(name), [])
        if not cands:   # by location: OSM station point inside / within 150 m of the official polygon
            for f in osm_stations:
                pt = shape(f["geometry"]).representative_point()
                if u.distance(pt) < 0.00135:
                    cands.append(f)
        for f in cands:
            p = f["properties"]
            for c in _codes_of(p.get("ref")):
                if c not in codes:
                    codes.append(c)
            wikidata = wikidata or p.get("wikidata"); wikipedia = wikipedia or p.get("wikipedia")
            name_zh = name_zh or p.get("name_zh"); name_ms = name_ms or p.get("name_ms"); name_ta = name_ta or p.get("name_ta")
        if not codes:
            unmatched_codes += 1
        # exits: official by name, else by code, else OSM entrances near the polygon
        ex = list(exits_by_name.get(norm(name), []))
        for c in codes:
            for e in exits_by_code.get(c, []):
                if e not in ex:
                    ex.append(e)
        exits_src = "LTA MRT Station Exit via data.gov.sg (%s)" % BY_SLUG["mrt_exits"]["id"] if ex else None
        if not ex:
            for f in osm_entrances:
                pt = shape(f["geometry"])
                if u.distance(pt) < 0.0018:   # ≈200 m
                    ex.append([round(pt.x, 7), round(pt.y, 7), (f["properties"].get("ref") and f"Exit {f['properties']['ref']}") or f["properties"].get("name") or "Exit"])
            exits_src = "OpenStreetMap (subway_entrance nodes)" if ex else None
        osm_only = any(f["properties"].get("_osm_only") for f in feats)
        opened, opened_src = opened_by_name.get(norm(name)), ("osm:start_date" if norm(name) in opened_by_name else None)
        if opened is None:
            opened, opened_src, wq = wd_opened(wikidata, codes, name)
            wikidata = wikidata or wq
        rec = {
            "id": "st_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_"),
            "name": name, "name_official": official_name.get(name), "codes": codes, "lines": line_codes, "line_names": [LINE_NAMES.get(c, c) for c in line_codes],
            "status": "open" if (ex and exits_src and exits_src.startswith("LTA")) or (opened and opened <= 2026) else "unverified",
            "rail_type": feats[0]["properties"].get("rail_type"), "ground_level": gl, "ground_levels": levels,
            "depth_m": depth_m, "depth_source": depth_source, "depth_confidence": d.get("confidence") if depth_source == "research" else None,
            "depth_note": d.get("note") if depth_source == "research" else ("depth unknown: drawn at the line default" if underground else None),
            "depth_ref": d.get("source") if depth_source == "research" else None, "depth_line": d.get("line") if depth_source == "research" else None,
            "lon": lon, "lat": lat, "polygon": mapping(u), "opened": opened, "opened_src": opened_src,
            "exits": ex, "exits_src": exits_src, "wikidata": wikidata, "wikipedia": wikipedia,
            "name_zh": name_zh, "name_ms": name_ms, "name_ta": name_ta, "approx": depth_source == "default",
            "src": "OpenStreetMap station (missing from the MP2025 station layer)" if osm_only else STN_SRC,
        }
        stations.append(rec); st_geoms.append(u); st_meta.append((line_codes, depth_m if depth_source == "research" else None))
    stations.sort(key=lambda r: r["name"])
    st_tree = STRtree(st_geoms)

    # ---- lines: depth from nearby stations of the same line, elev from OSM bridge ways ------------------------------
    feats_out, seg_stats = [], Counter()
    for i, f in enumerate(lines_fc["features"]):
        p, g = f["properties"], f["geometry"]
        if not g:
            continue
        codes = _list(p.get("line_codes")) or _list(p.get("line_code"))
        codes = [str(c) for c in codes]
        s = shape(g)
        gl = p.get("ground_level") or "ABOVEGROUND"
        depth_m, depth_source, elev_m, elev_source = 0, "surface", 0, "grade"
        if gl == "UNDERGROUND":
            near = []
            for j in st_tree.query(s.buffer(0.0036)):          # ≈400 m
                lc, dm = st_meta[j]
                if dm is not None and (not codes or set(lc) & set(codes)):
                    near.append(dm)
            if near:
                depth_m, depth_source = round(sum(near) / len(near), 1), f"station_depth({len(near)})"
                seg_stats["depth_from_stations"] += 1
            else:
                depth_m, depth_source = DEFAULT_DEPTH, "default"
                seg_stats["depth_default"] += 1
        else:
            if bridge_tree is not None:
                pts = [Point(c) for c in (s.coords if s.geom_type == "LineString" else [c for part in s.geoms for c in part.coords])]
                hit = 0
                for pt in pts:
                    if any(bridge_lines[k].distance(pt) < 0.00025 for k in bridge_tree.query(pt.buffer(0.00025))):
                        hit += 1
                if pts and hit / len(pts) >= 0.5:
                    elev_m, elev_source = VIADUCT_M, "osm_bridge"
                    seg_stats["viaduct"] += 1
                else:
                    seg_stats["at_grade"] += 1
        feats_out.append({"type": "Feature", "geometry": g, "properties": {
            "id": f"seg_{i}", "line_code": p.get("line_code") or (codes[0] if codes else None), "line_codes": codes,
            "line_name": p.get("line_name") or LINE_NAMES.get(codes[0] if codes else "", None), "colour": p.get("colour"),
            "rail_type": p.get("rail_type"), "shared": bool(p.get("shared")), "ground_level": gl,
            "depth_m": depth_m, "depth_source": depth_source, "elev_m": elev_m, "elev_source": elev_source,
            "approx": depth_source == "default", "source": LINE_SRC}})
    lines_out = {"type": "FeatureCollection", "src": LINE_SRC, "depth_default_m": DEFAULT_DEPTH, "viaduct_default_m": VIADUCT_M,
                 "note": "depth_m negative below ground (station research depths averaged within 400 m, else default −20 = approx); elev_m 12 where OSM tags the viaduct bridge=yes",
                 "features": feats_out}

    # ---- future -----------------------------------------------------------------------------------------------------
    fut_feats, fut_null = [], 0
    fut_by_code = {}
    for i, f in enumerate(fut_fc["features"]):
        p, g = f["properties"], f.get("geometry")
        if not g:
            fut_null += 1
            continue
        gl = p.get("ground_level")
        name = p.get("station")
        d = depths.get(name) or {}
        if gl == "UNDERGROUND":
            depth_m = float(d["depth_m"]) if d.get("depth_m") is not None else DEFAULT_DEPTH
            depth_source = "research" if d.get("depth_m") is not None else "default"
        else:
            depth_m, depth_source = 0, "surface" if gl else "unknown"
        pt = C.point_of(g)
        ex = []
        if p.get("local_code"):
            for c in _codes_of(p["local_code"]):
                ex += exits_by_code.get(c, [])
        props = {"id": f"fut_{i}", **{k: p.get(k) for k in ("station", "local_code", "line", "stage", "target_year", "status", "rail_type", "ground_level", "geometry_source")},
                 "kind": "station" if g["type"] in ("Polygon", "MultiPolygon") else "line",
                 "depth_m": depth_m, "depth_source": depth_source, "elev_m": 0, "approx": True,
                 "lon": round(pt[0], 7) if pt else None, "lat": round(pt[1], 7) if pt else None,
                 "exits": ex or None, "source": "URA Master Plan 2025 (data.gov.sg) via data/geo/mrt_future.geojson; status/target year as published by LTA"}
        fut_feats.append({"type": "Feature", "geometry": g, "properties": props})
    future_out = {"type": "FeatureCollection", "src": "URA MP2025 via data/geo/mrt_future.geojson", "note": "planned / under-construction rail: alignments and footprints are reserved sites, not as-built (APPROX)", "features": fut_feats}

    nb = C.write_json(OUT / "lines.json", lines_out)
    nb2 = C.write_json(OUT / "stations.json", stations)   # CONTRACT §3.3: a plain array of station records
    nb3 = C.write_json(OUT / "future.json", future_out)
    n_ex_official = sum(len(s["exits"]) for s in stations if s["exits_src"] and s["exits_src"].startswith("LTA"))
    stats = {"lines": len(feats_out), "segments": dict(seg_stats), "stations": len(stations), "station_depths": dict(depth_stats),
             "stations_without_codes": unmatched_codes, "stations_with_opened": sum(1 for s in stations if s["opened"]), "stations_from_osm_only": extra,
             "status_open": sum(1 for s in stations if s["status"] == "open"),
             "exits_official_rows": n_exits, "exits_attached_official": n_ex_official,
             "stations_with_exits": sum(1 for s in stations if s["exits"]), "stations_osm_exits": sum(1 for s in stations if s["exits_src"] and s["exits_src"].startswith("Open")),
             "future": len(fut_feats), "future_null_geometry": fut_null, "bytes": nb + nb2 + nb3}
    C.manifest_update("mrt_exits", rows=n_exits, outputs=["data/twin/rail/stations.json", "data/twin/rail/future.json"],
                      built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note="exits attached to stations by name/code; OSM entrances fill stations with none")
    C.manifest_update("rail_official", dataset_id="data/geo/mrt_lines.geojson+mrt_stations.geojson+mrt_future.geojson (URA MP2025, data.gov.sg)", agency="URA",
                      rows=len(feats_out) + len(stations) + len(fut_feats), bytes=nb + nb2 + nb3, status="ok",
                      outputs=["data/twin/rail/lines.json", "data/twin/rail/stations.json", "data/twin/rail/future.json"],
                      built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=json.dumps(stats))
    C.log("rail:", json.dumps(stats))
    return stats
