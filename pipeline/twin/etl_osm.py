#!/usr/bin/env python3
"""etl_osm.py — stream the Singapore OpenStreetMap extract (PBF) into per-layer NDJSON.

Input : data/twin/raw/msb.osm.pbf  (Geofabrik malaysia-singapore-brunei extract, ODbL; --source bbbike = data/twin/raw/sg.osm.pbf)
        Only objects whose geometry touches the filter bbox (default 103.55–104.12 E / 1.10–1.50 N = the twin grid) are kept;
        tagged nodes / ways / areas entirely outside it are dropped while streaming (see pipeline/twin/README.md).
Output: data/twin/raw/osm/<layer>.ndjson   one feature per line:
        {"id":"w123"|"n123"|"r123","g":<GeoJSON geometry>,"t":{tags kept for that layer},"nodes":[osm node ids] (roads only)}
        data/twin/raw/osm/_meta.json         counts, bbox of all nodes, source file date

Layers: buildings, roads, road_nodes, rail, rail_nodes, power, water, pipelines, trees, woods, aero, ports, coastline, pois
The handler never keeps raw tag dicts for untagged nodes; node locations live in pyosmium's flex_mem index
(≈2.9 M nodes → well under 1 GB). Areas (closed ways + multipolygon relations) come from pyosmium's area
assembler so multipolygon buildings keep their holes.

Usage: python3 pipeline/twin/etl_osm.py [--source geofabrik|bbbike] [--pbf PATH] [--out DIR] [--bbox w,s,e,n|none]
                                        [--idx sparse_mem_array|flex_mem] [--supplement FILE ...]
  --source      picks the default --pbf path and the source label written to _meta.json (geofabrik = default)
  --bbox        filter box; "none" keeps everything (BBBike-sized extracts only)
  --supplement  extra .osm/.pbf files (e.g. an Overpass pull for islands outside the BBBike polygon); objects already
                seen in an earlier file are skipped (dedupe by id; the id sets are only kept when supplements exist).
Run from anywhere; paths default relative to the repo root (two levels up from this file).
"""
from __future__ import annotations
import argparse, json, os, sys, time
from pathlib import Path

import osmium

REPO = Path(__file__).resolve().parents[2]
ROUND = 7  # decimal places for coordinates (≈1 cm)
FILTER_BBOX = (103.55, 1.10, 104.12, 1.50)  # twin grid (CONTRACT §2) — everything outside is dropped while parsing
SOURCES = {
    "geofabrik": {"pbf": "data/twin/raw/msb.osm.pbf", "url": "https://download.geofabrik.de/asia/malaysia-singapore-brunei-latest.osm.pbf",
                  "label": "Geofabrik malaysia-singapore-brunei extract (download.geofabrik.de), © OpenStreetMap contributors, ODbL 1.0",
                  "note": "whole island incl. Pulau Tekong and the southern islands; bbox-filtered to the twin grid while parsing"},
    "bbbike": {"pbf": "data/twin/raw/sg.osm.pbf", "url": "https://download.bbbike.org/osm/bbbike/Singapore/Singapore.osm.pbf",
               "label": "BBBike Singapore extract (download.bbbike.org/osm/bbbike/Singapore/), © OpenStreetMap contributors, ODbL 1.0",
               "note": "fallback: polygon cuts Pulau Tekong and everything south of lat 1.2385"},
}

# ---------------------------------------------------------------- tag key sets kept per layer
COMMON = {"name", "name:en", "alt_name", "official_name", "short_name", "old_name", "wikidata", "wikipedia",
          "description", "operator", "start_date", "opening_date", "layer", "level", "tunnel", "bridge", "location",
          "ref", "website", "note"}
KEEP = {
    "buildings": COMMON | {"building", "building:levels", "building:min_level", "height", "min_height", "est_height",
                           "roof:shape", "roof:levels", "roof:height", "addr:housenumber", "addr:street", "addr:postcode",
                           "addr:unit", "addr:housename", "amenity", "office", "shop", "tourism", "leisure", "architect",
                           "levels:underground", "building:levels:underground", "brand", "government", "healthcare",
                           "man_made", "military", "religion", "public_transport", "railway", "aeroway", "power",
                           "industrial", "building:use", "building:colour", "building:material", "historic", "heritage",
                           "construction", "abandoned", "disused", "school", "capacity", "hotel", "stars", "denomination"},
    "roads": COMMON | {"highway", "lanes", "lanes:forward", "lanes:backward", "maxspeed", "oneway", "destination",
                       "destination:ref", "destination:street", "junction", "surface", "lit", "sidewalk", "cycleway",
                       "cycleway:left", "cycleway:right", "width", "access", "bus", "psv", "toll", "expressway", "indoor",
                       "area", "service", "covered", "foot", "bicycle", "motor_vehicle", "motorcar", "construction",
                       "turn:lanes", "hgv", "maxheight", "int_name", "oneway:bus", "busway", "lane_markings", "smoothness",
                       "footway", "crossing", "segregated", "handrail", "incline", "conveying", "step_count", "place"},
    "road_nodes": COMMON | {"highway", "crossing", "crossing:markings", "crossing:signals", "crossing_ref", "button_operated",
                            "traffic_signals", "traffic_signals:direction", "direction", "traffic_calming", "stop",
                            "public_transport", "bus", "shelter", "bench", "local_ref", "asset_ref", "route_ref", "enforcement",
                            "maxspeed", "noexit", "destination", "destination:ref", "exit_to", "junction", "indoor",
                            "kerb", "tactile_paving", "wheelchair", "camera:type", "surveillance", "lamp_type", "support"},
    "rail": COMMON | {"railway", "service", "usage", "gauge", "electrified", "voltage", "network", "line", "construction",
                      "construction:railway", "disused:railway", "proposed", "colour", "public_transport", "station", "subway",
                      "light_rail", "monorail", "train", "wheelchair", "railway:track_ref", "frequency", "passenger_lines",
                      "maxspeed", "embankment", "cutting", "highspeed", "railway:preserved", "area", "platform", "ele"},
    "rail_nodes": COMMON | {"railway", "network", "station", "subway", "light_rail", "monorail", "train", "public_transport",
                            "wheelchair", "ref:ns", "ref:ew", "entrance", "indoor", "line", "platform", "ele", "area",
                            "addr:housenumber", "addr:street", "addr:postcode", "building", "monorail", "funicular",
                            "name:zh", "name:ms", "name:ta", "colour", "passenger_information_display", "bin"},
    "power": COMMON | {"power", "voltage", "plant:output:electricity", "plant:source", "plant:method", "generator:source",
                       "generator:output:electricity", "generator:method", "generator:type", "cables", "circuits", "frequency",
                       "substation", "line", "height", "structure", "design", "material", "wires", "rating", "transformer",
                       "landuse", "building", "name:en", "gas", "fuel", "capacity", "ref:ema", "utility", "manufacturer"},
    "water": COMMON | {"natural", "water", "waterway", "man_made", "landuse", "intermittent", "width", "content", "water_works",
                       "reservoir_type", "salt", "wetland", "basin", "covered", "depth", "capacity", "area", "boat", "ele",
                       "dam", "lock", "tidal", "seasonal", "usage", "pump", "industrial", "plant", "building", "height",
                       "drinking_water", "fishing", "swimming", "leisure"},
    "pipelines": COMMON | {"man_made", "substance", "diameter", "pressure", "usage", "type", "pipeline", "depth", "construction",
                           "disused", "material", "flow_direction", "capacity", "seamark:type", "seamark:pipeline_submarine:category"},
    "trees": {"natural", "species", "species:en", "genus", "taxon", "height", "circumference", "diameter_crown", "leaf_type",
              "leaf_cycle", "denotation", "name", "start_date", "description", "heritage", "protected", "ref", "age"},
    "woods": COMMON | {"natural", "landuse", "wetland", "leaf_type", "leaf_cycle", "wood", "protected", "boundary", "protect_class"},
    "aero": COMMON | {"aeroway", "surface", "icao", "iata", "aerodrome", "aerodrome:type", "military", "width", "length", "type",
                      "lit", "helipad", "public_transport", "building", "landuse", "runway", "closed", "navigationaid",
                      "beacon:type", "height", "emergency", "airmark", "heading", "ele", "passengers", "owner"},
    "ports": COMMON | {"landuse", "industrial", "man_made", "amenity", "waterway", "harbour", "port", "mooring", "route",
                       "ferry", "depth", "draft", "height", "crane:type", "crane:maximum_load", "leisure", "building",
                       "shipyard", "terminal", "ferry_terminal", "boat", "ship", "cargo", "freight", "capacity", "motor_vehicle",
                       "duration", "toll", "berth", "quay", "dock", "natural", "lighthouse", "seamark"},
    "coastline": {"natural", "name", "source"},
    "pois": COMMON | {"amenity", "office", "government", "military", "tourism", "shop", "historic", "heritage", "leisure",
                      "healthcare", "religion", "denomination", "brand", "addr:housenumber", "addr:street", "addr:postcode",
                      "addr:unit", "building", "capacity", "isced:level", "school", "barrier", "diplomatic", "embassy",
                      "consulate", "country", "target", "police", "emergency", "museum", "attraction", "artwork_type",
                      "memorial", "inscription", "information", "zoo", "theme_park", "sport", "stars", "rooms", "hotel",
                      "community_centre", "community_centre:for", "social_facility", "healthcare:speciality", "beds",
                      "courthouse", "townhall:type", "marketplace", "cuisine", "library", "university", "faculty",
                      "grades", "operator:type", "ownership", "fee", "opening_hours", "phone", "email", "contact:website"},
}
SEAMARK_LAYERS = {"ports", "pipelines", "power", "water", "aero"}  # keep every seamark:* key in these layers

# ---------------------------------------------------------------- routing rules
ROAD_CLASSES = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
                "tertiary", "tertiary_link", "residential", "unclassified", "living_street", "service", "pedestrian",
                "footway", "cycleway", "path", "steps", "busway", "bus_guideway", "track", "bridleway", "corridor", "road",
                "raceway", "construction"}
ROAD_NODE_TYPES = {"traffic_signals", "crossing", "stop", "give_way", "mini_roundabout", "turning_circle", "turning_loop",
                   "motorway_junction", "bus_stop", "speed_camera", "elevator", "traffic_calming", "toll_gantry",
                   "emergency_access_point", "passing_place", "street_lamp"}
RAIL_WAY_TYPES = {"rail", "subway", "light_rail", "monorail", "funicular", "narrow_gauge", "tram", "construction", "disused",
                  "abandoned", "proposed", "miniature", "preserved"}
RAIL_NODE_TYPES = {"station", "stop", "halt", "subway_entrance", "tram_stop", "level_crossing", "crossing", "train_station_entrance",
                   "platform"}
POWER_TYPES = {"line", "cable", "minor_line", "tower", "pole", "substation", "plant", "generator", "transformer", "switch",
               "portal", "terminal", "converter", "compensator", "busbar", "bay", "catenary_mast", "insulator", "connection",
               "heliostat", "sub_station", "station"}
WATER_MANMADE = {"water_works", "reservoir_covered", "pumping_station", "wastewater_plant", "water_tower", "storage_tank",
                 "water_well", "water_tap", "pipeline_inspection", "dyke", "embankment", "groyne", "dam", "weir", "watermill",
                 "floodgate", "sluice", "monitoring_station", "reservoir"}
WATERWAY_TYPES = {"canal", "drain", "river", "stream", "ditch", "dam", "weir", "lock_gate", "sluice_gate", "floodgate", "dock",
                  "riverbank", "boatyard", "fuel", "tidal_channel", "canal", "fairway"}
WOOD_RULE = lambda t: t.get("natural") in {"wood", "wetland", "scrub", "heath", "grassland", "beach", "sand", "shoal", "reef", "mud",
                                            "cliff", "bare_rock"} or t.get("landuse") in {"forest", "orchard", "farmland", "plant_nursery",
                                            "grass", "meadow", "allotments", "cemetery", "farmyard", "greenfield", "greenhouse_horticulture",
                                            "recreation_ground", "village_green"}
PORT_MANMADE = {"pier", "breakwater", "crane", "quay", "berth", "groyne", "lighthouse", "dolphin", "mooring", "jetty", "slipway",
                "shipyard", "dry_dock", "boatyard", "wharf", "beacon", "floating_dock", "offshore_platform", "fuel_dock"}

POI_RULES = (  # (tag key, value set or "*", cat, sub-from-key)
    ("amenity", {"police"}, "police"), ("amenity", {"fire_station"}, "fire"), ("amenity", {"hospital"}, "hospital"),
    ("amenity", {"clinic", "doctors"}, "clinic"), ("amenity", {"school", "kindergarten"}, "school"),
    ("amenity", {"university", "college"}, "university"), ("amenity", {"library"}, "library"),
    ("amenity", {"community_centre", "social_centre"}, "community_club"), ("amenity", {"place_of_worship"}, "worship"),
    ("amenity", {"townhall", "public_building", "government"}, "government"), ("amenity", {"courthouse"}, "court"),
    ("amenity", {"embassy", "consulate"}, "embassy"), ("amenity", {"marketplace", "food_court"}, "hawker"),
    ("amenity", {"customs", "border_control", "immigration"}, "checkpoint"), ("amenity", {"theatre", "arts_centre", "concert_hall"}, "attraction"),
    ("amenity", {"bus_station"}, "transport"), ("amenity", {"prison", "ranger_station"}, "government"),
    ("office", {"government", "administrative"}, "government"), ("office", {"diplomatic"}, "embassy"), ("office", "*", "office"),
    ("government", "*", "government"), ("diplomatic", "*", "embassy"), ("military", "*", "military"),
    ("tourism", {"attraction", "viewpoint", "gallery", "zoo", "aquarium", "theme_park", "artwork", "information"}, "attraction"),
    ("tourism", {"museum"}, "museum"), ("tourism", {"hotel", "hostel", "guest_house", "motel", "apartment", "chalet", "resort"}, "hotel"),
    ("shop", {"mall", "department_store"}, "mall"), ("historic", "*", "monument"),
    ("leisure", {"stadium", "sports_centre", "golf_course", "water_park", "marina", "fitness_centre", "swimming_pool", "track", "ice_rink", "pitch_complex"}, "sports"),
    ("healthcare", {"hospital"}, "hospital"), ("healthcare", {"clinic", "centre", "doctor"}, "clinic"),
    ("barrier", {"border_control"}, "checkpoint"), ("man_made", {"lighthouse", "tower", "observatory"}, "attraction"),
)


def poi_cat(t: dict) -> tuple[str, str] | None:
    """Map OSM tags to the CONTRACT §3.7 category (plus additions clinic/office/transport). Returns (cat, sub) or None."""
    for key, vals, cat in POI_RULES:
        v = t.get(key)
        if v is None:
            continue
        if vals == "*" or v in vals:
            if cat == "clinic" and "polyclinic" in (t.get("name") or "").lower():
                cat = "polyclinic"
            if cat == "hawker" and v == "marketplace" and not any(w in (t.get("name") or "").lower() for w in ("hawker", "market", "food")):
                continue
            if cat == "office" and not t.get("name"):
                continue
            if cat == "attraction" and key == "man_made" and not t.get("name"):
                continue
            return cat, v
    return None


def level_min(v: str | None):
    if not v:
        return None
    vals = []
    for part in str(v).replace(",", ";").split(";"):
        part = part.strip()
        if "-" in part[1:]:
            a, b = part[1:].split("-", 1); part = part[0] + a  # "-2--1" -> -2
        try:
            vals.append(float(part))
        except ValueError:
            pass
    return min(vals) if vals else None


# ---------------------------------------------------------------- handler
class Writer:
    def __init__(self, out: Path):
        out.mkdir(parents=True, exist_ok=True)
        self.out = out
        self.files = {k: open(out / f"{k}.ndjson", "w", encoding="utf-8") for k in KEEP}
        self.counts = {k: 0 for k in KEEP}
        self.bbox = [999.0, 999.0, -999.0, -999.0]  # extent of every geometry written (= the real data extent)

    def _track(self, geom):
        b = self.bbox
        t = geom["type"]; c = geom["coordinates"]
        if t == "Point":
            pts = (c,)
        elif t == "LineString":
            pts = c
        elif t == "Polygon":
            pts = c[0]
        else:  # MultiPolygon: outer rings
            pts = [q for poly in c for q in poly[0]]
        for x, y in pts:
            if x < b[0]: b[0] = x
            if y < b[1]: b[1] = y
            if x > b[2]: b[2] = x
            if y > b[3]: b[3] = y

    def write(self, layer: str, oid: str, geom, tags: dict, extra: dict | None = None):
        keep = KEEP[layer]
        t = {k: v for k, v in tags.items() if k in keep or (layer in SEAMARK_LAYERS and k.startswith("seamark:"))}
        rec = {"id": oid, "g": geom, "t": t}
        if extra:
            rec.update(extra)
        self._track(geom)
        self.files[layer].write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.counts[layer] += 1

    def close(self):
        for f in self.files.values():
            f.close()


class Handler(osmium.SimpleHandler):
    def __init__(self, writer: Writer):
        super().__init__()
        self.w = writer
        self.n_nodes = self.n_ways = self.n_rels = self.n_areas = 0
        self.skip_nodes = self.skip_ways = self.skip_areas = 0  # tagged objects dropped by the bbox filter
        self.box = None                    # (w, s, e, n) filter or None
        self.seen_ways: set[int] = set()   # dedupe across supplement files (only filled when track_seen)
        self.seen_nodes: set[int] = set()
        self.track_seen = False            # True when supplement files follow (ids must be remembered)
        self.dedupe = False                # True while reading a supplement file
        self.t0 = time.time()
        self.bad_geom = 0

    # ---- helpers
    @staticmethod
    def tags_of(o) -> dict:
        return {t.k: t.v for t in o.tags}

    def _line(self, w):
        """Way coordinates; [] when the way lies entirely outside the filter box (counted in skip_ways)."""
        pts = []
        x0 = y0 = 999.0; x1 = y1 = -999.0
        for n in w.nodes:
            loc = n.location
            if loc.valid():
                x, y = loc.lon, loc.lat
                pts.append([round(x, ROUND), round(y, ROUND)])
                if x < x0: x0 = x
                if y < y0: y0 = y
                if x > x1: x1 = x
                if y > y1: y1 = y
        b = self.box
        if b is not None and pts and (x1 < b[0] or x0 > b[2] or y1 < b[1] or y0 > b[3]):
            self.skip_ways += 1
            return []
        return pts

    def _in_box(self, x, y):
        b = self.box
        return b is None or (b[0] <= x <= b[2] and b[1] <= y <= b[3])

    def _progress(self, what):
        if (self.n_nodes + self.n_ways + self.n_areas) % 500000 == 0:
            print(f"  … {what}: nodes {self.n_nodes} ways {self.n_ways} areas {self.n_areas} rels {self.n_rels} "
                  f"{time.time()-self.t0:.0f}s", flush=True)

    # ---- nodes
    def node(self, n):
        self.n_nodes += 1
        if len(n.tags) == 0:
            return
        loc = n.location
        if not loc.valid():
            return
        if not self._in_box(loc.lon, loc.lat):
            self.skip_nodes += 1
            return
        if self.dedupe and n.id in self.seen_nodes:
            return
        if self.track_seen:
            self.seen_nodes.add(n.id)
        t = self.tags_of(n)
        g = {"type": "Point", "coordinates": [round(loc.lon, ROUND), round(loc.lat, ROUND)]}
        oid = f"n{n.id}"
        self.route_point(oid, g, t)
        if self.n_nodes % 500000 == 0:
            self._progress("nodes")

    def route_point(self, oid, g, t, extra=None):
        hw = t.get("highway")
        if hw in ROAD_NODE_TYPES or "crossing" in t and hw is None and t.get("railway") is None:
            self.w.write("road_nodes", oid, g, t)
        rw = t.get("railway")
        if rw in RAIL_NODE_TYPES or t.get("public_transport") in {"station", "stop_position"} and (rw or t.get("subway") or t.get("light_rail") or t.get("monorail") or t.get("train")):
            self.w.write("rail_nodes", oid, g, t, extra)
        if t.get("power") in POWER_TYPES:
            self.w.write("power", oid, g, t, extra)
        if t.get("man_made") in WATER_MANMADE or t.get("natural") in {"water", "spring"} or t.get("waterway") in WATERWAY_TYPES:
            self.w.write("water", oid, g, t, extra)
        if t.get("man_made") == "pipeline" or t.get("pipeline") or t.get("seamark:type") == "pipeline_submarine":
            self.w.write("pipelines", oid, g, t, extra)
        if t.get("natural") == "tree":
            self.w.write("trees", oid, g, t)
        if "aeroway" in t:
            self.w.write("aero", oid, g, t, extra)
        if (t.get("man_made") in PORT_MANMADE or "seamark:type" in t or t.get("amenity") == "ferry_terminal" or t.get("waterway") in {"dock", "boatyard"}
                or t.get("landuse") in {"port", "harbour"} or t.get("harbour") or t.get("mooring") or t.get("leisure") == "marina"):
            self.w.write("ports", oid, g, t, extra)
        pc = poi_cat(t)
        if pc:
            self.w.write("pois", oid, g, t, {"cat": pc[0], "sub": pc[1], **(extra or {})})

    # ---- ways (linear semantics only; closed polygons come through area())
    def way(self, w):
        self.n_ways += 1
        if len(w.tags) == 0:
            return
        if self.dedupe and w.id in self.seen_ways:
            return
        if self.track_seen:
            self.seen_ways.add(w.id)
        t = self.tags_of(w)
        if t.get("area") == "yes" and t.get("highway") not in {"footway", "pedestrian", "path"}:
            return  # pure polygon → area()
        oid = f"w{w.id}"
        pts = None
        hw = t.get("highway")
        if hw in ROAD_CLASSES and t.get("area") != "yes":
            pts = self._line(w)
            if len(pts) >= 2:
                self.w.write("roads", oid, {"type": "LineString", "coordinates": pts}, t, {"nodes": [n.ref for n in w.nodes]})
        rw = t.get("railway")
        if rw in RAIL_WAY_TYPES and t.get("area") != "yes":
            pts = pts or self._line(w)
            if len(pts) >= 2:
                self.w.write("rail", oid, {"type": "LineString", "coordinates": pts}, t)
        if t.get("power") in {"line", "cable", "minor_line", "busbar", "bay", "portal"}:
            pts = pts or self._line(w)
            if len(pts) >= 2:
                self.w.write("power", oid, {"type": "LineString", "coordinates": pts}, t)
        if t.get("waterway") in WATERWAY_TYPES and not (w.is_closed() and t.get("waterway") in {"dock", "riverbank", "boatyard"}):
            pts = pts or self._line(w)
            if len(pts) >= 2:
                self.w.write("water", oid, {"type": "LineString", "coordinates": pts}, t)
        if t.get("man_made") == "pipeline" or t.get("seamark:type") == "pipeline_submarine":
            pts = pts or self._line(w)
            if len(pts) >= 2:
                self.w.write("pipelines", oid, {"type": "LineString", "coordinates": pts}, t)
        if t.get("seamark:type") == "cable_submarine" or t.get("power") == "cable" and t.get("location") == "underwater":
            pts = pts or self._line(w)
            if len(pts) >= 2 and t.get("power") != "cable":
                self.w.write("power", oid, {"type": "LineString", "coordinates": pts}, t)
        if t.get("aeroway") in {"runway", "taxiway", "taxilane", "stopway", "parking_position", "jet_bridge", "holding_position"} and not w.is_closed():
            pts = pts or self._line(w)
            if len(pts) >= 2:
                self.w.write("aero", oid, {"type": "LineString", "coordinates": pts}, t)
        if t.get("natural") == "coastline":
            pts = pts or self._line(w)
            if len(pts) >= 2:
                self.w.write("coastline", oid, {"type": "LineString", "coordinates": pts}, t)
        if ((t.get("man_made") in PORT_MANMADE and not w.is_closed()) or t.get("route") == "ferry"
                or (t.get("seamark:type") and t.get("seamark:type") not in {"pipeline_submarine", "cable_submarine"} and not w.is_closed())):
            pts = pts or self._line(w)
            if len(pts) >= 2:
                self.w.write("ports", oid, {"type": "LineString", "coordinates": pts}, t)
        if self.n_ways % 100000 == 0:
            self._progress("ways")

    def relation(self, r):
        self.n_rels += 1

    # ---- areas (closed ways with polygon tags + multipolygon relations)
    def area(self, a):
        self.n_areas += 1
        if len(a.tags) == 0:
            return
        t = self.tags_of(a)
        from_way = a.from_way()
        oid = ("w" if from_way else "r") + str(a.orig_id())
        if from_way and not self.is_polygon_tags(t):
            return  # a closed road/rail/pipe loop is linear; way() handled it
        if self.dedupe and oid in self.seen_area_ids:
            return
        if self.track_seen:
            self.seen_area_ids.add(oid)
        try:
            polys = []
            x0 = y0 = 999.0; x1 = y1 = -999.0
            for outer in a.outer_rings():
                ring = [[round(n.lon, ROUND), round(n.lat, ROUND)] for n in outer]
                if len(ring) < 4:
                    continue
                for x, y in ring:
                    if x < x0: x0 = x
                    if y < y0: y0 = y
                    if x > x1: x1 = x
                    if y > y1: y1 = y
                holes = []
                for inner in a.inner_rings(outer):
                    h = [[round(n.lon, ROUND), round(n.lat, ROUND)] for n in inner]
                    if len(h) >= 4:
                        holes.append(h)
                polys.append([ring] + holes)
        except Exception:
            self.bad_geom += 1
            return
        if not polys:
            self.bad_geom += 1
            return
        b = self.box
        if b is not None and (x1 < b[0] or x0 > b[2] or y1 < b[1] or y0 > b[3]):
            self.skip_areas += 1
            return
        g = {"type": "Polygon", "coordinates": polys[0]} if len(polys) == 1 else {"type": "MultiPolygon", "coordinates": polys}
        self.route_area(oid, g, t)
        if self.n_areas % 100000 == 0:
            self._progress("areas")

    seen_area_ids: set = set()

    @staticmethod
    def is_polygon_tags(t: dict) -> bool:
        if t.get("area") == "yes":
            return True
        if t.get("area") == "no":
            return False
        if "building" in t or "building:part" in t or "landuse" in t or "leisure" in t or "amenity" in t or "shop" in t \
                or "tourism" in t or "historic" in t or "military" in t or "office" in t or "place" in t or "boundary" in t \
                or t.get("public_transport") in {"station", "platform"} or t.get("railway") in {"station", "platform"} \
                or "healthcare" in t or "government" in t or "aerialway" in t:
            return True
        if t.get("natural") in {"water", "wood", "wetland", "scrub", "heath", "grassland", "beach", "sand", "shoal", "reef", "mud",
                                 "bare_rock", "bay", "strait", "cape", "island", "islet"}:
            return True
        if t.get("waterway") in {"dock", "riverbank", "boatyard", "dam"}:
            return True
        if t.get("man_made") in {"pier", "breakwater", "quay", "berth", "water_works", "wastewater_plant", "reservoir_covered",
                                 "storage_tank", "works", "pumping_station", "bridge", "tower", "lighthouse", "crane", "dry_dock",
                                 "shipyard", "dolphin", "floating_dock", "offshore_platform", "water_tower", "silo", "tank", "plant"}:
            return True
        if t.get("power") in {"plant", "substation", "generator", "transformer", "station", "sub_station", "compensator", "converter"}:
            return True
        if t.get("aeroway") in {"aerodrome", "apron", "terminal", "hangar", "helipad", "heliport", "runway", "taxiway", "gate", "tower",
                                "spaceport", "parking_position"}:
            return True
        if t.get("highway") in {"pedestrian", "footway", "services", "rest_area", "platform"} and t.get("area") == "yes":
            return True
        if "seamark:type" in t and t["seamark:type"] in {"anchorage", "harbour", "berth", "restricted_area", "separation_zone",
                                                        "separation_lane", "fairway", "dumping_ground", "sea_area", "precautionary_area",
                                                        "pilot_boarding", "harbour_basin", "dock", "dry_dock", "mooring", "anchor_berth",
                                                        "production_area", "inshore_traffic_zone", "military_area", "cable_area",
                                                        "pipeline_area", "marine_farm", "obstruction"}:
            return True
        return False

    def route_area(self, oid, g, t):
        c = centroid(g)
        pt = {"type": "Point", "coordinates": c}
        extra_poly = {"poly": oid}
        if "building" in t and t["building"] != "no":
            self.w.write("buildings", oid, g, t)
        elif t.get("building:part") and t.get("building:part") != "no":
            pass  # parts would double-render the parent; phase 2
        if t.get("power") in POWER_TYPES:
            self.w.write("power", oid, g, t)
        if (t.get("natural") == "water" or t.get("landuse") in {"reservoir", "basin", "salt_pond", "aquaculture"} or t.get("waterway") in {"dock", "riverbank", "dam"}
                or t.get("man_made") in WATER_MANMADE or "water" in t
                or (t.get("man_made") in {"works", "plant"} or t.get("landuse") == "industrial") and any(k in (t.get("name") or "").lower() for k in ("newater", "desalination", "waterworks", "water reclamation", "water works", "pumping"))):
            self.w.write("water", oid, g, t)
        if WOOD_RULE(t):
            self.w.write("woods", oid, g, t)
        if "aeroway" in t or t.get("military") == "airfield":
            self.w.write("aero", oid, g, t)
        if (t.get("landuse") in {"port", "harbour", "industrial"} or t.get("man_made") in PORT_MANMADE or t.get("amenity") == "ferry_terminal"
                or t.get("waterway") in {"dock", "boatyard"} or "seamark:type" in t or t.get("leisure") == "marina" or t.get("industrial") in {"port", "shipyard"}):
            self.w.write("ports", oid, g, t)
        rw = t.get("railway")
        if rw in {"station", "platform", "halt"} or t.get("public_transport") == "station":
            self.w.write("rail_nodes", oid, pt, t, extra_poly | {"polygon": g})
        if t.get("railway") in RAIL_WAY_TYPES and t.get("area") == "yes":
            pass
        if t.get("natural") == "tree" or t.get("man_made") == "pipeline":
            pass
        pc = poi_cat(t)
        if pc:
            self.w.write("pois", oid, pt, t, {"cat": pc[0], "sub": pc[1], "poly": oid, "bld": oid if "building" in t else None})


def centroid(g) -> list[float]:
    """Area-weighted centroid of the first (largest) outer ring — fine for picking points."""
    rings = g["coordinates"] if g["type"] == "Polygon" else max(g["coordinates"], key=lambda p: len(p[0]))
    ring = rings[0]
    a = cx = cy = 0.0
    for i in range(len(ring) - 1):
        x0, y0 = ring[i]; x1, y1 = ring[i + 1]
        cross = x0 * y1 - x1 * y0
        a += cross; cx += (x0 + x1) * cross; cy += (y0 + y1) * cross
    if abs(a) < 1e-14:
        xs = [p[0] for p in ring]; ys = [p[1] for p in ring]
        return [round(sum(xs) / len(xs), ROUND), round(sum(ys) / len(ys), ROUND)]
    a *= 0.5
    return [round(cx / (6 * a), ROUND), round(cy / (6 * a), ROUND)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=sorted(SOURCES), default="geofabrik", help="extract provider (sets the default --pbf and the label)")
    ap.add_argument("--pbf", default=None, help="input .osm.pbf (default by --source)")
    ap.add_argument("--out", default=str(REPO / "data/twin/raw/osm"))
    ap.add_argument("--bbox", default=",".join(map(str, FILTER_BBOX)), help='"w,s,e,n" filter box or "none"')
    ap.add_argument("--idx", default="sparse_mem_array", help="pyosmium node location index (sparse_mem_array|flex_mem|dense_mem_array)")
    ap.add_argument("--supplement", nargs="*", default=[], help="extra OSM files merged in (deduped by id)")
    args = ap.parse_args()
    src = SOURCES[args.source]
    pbf = args.pbf or str(REPO / src["pbf"])
    box = None if args.bbox.lower() == "none" else tuple(float(v) for v in args.bbox.split(","))
    out = Path(args.out)
    writer = Writer(out)
    h = Handler(writer)
    h.box = box
    t0 = time.time()
    files = [pbf] + list(args.supplement)
    h.track_seen = len(files) > 1
    rss = lambda: int(os.popen(f"ps -o rss= -p {os.getpid()}").read() or 0) // 1024
    for i, fn in enumerate(files):
        print(f"[etl_osm] reading {fn} ({os.path.getsize(fn)/1e6:.1f} MB) source={args.source} bbox={box} idx={args.idx}", flush=True)
        h.dedupe = i > 0
        h.apply_file(fn, locations=True, idx=args.idx)
        print(f"[etl_osm] done {fn}: nodes {h.n_nodes} ways {h.n_ways} rels {h.n_rels} areas {h.n_areas} bad_geom {h.bad_geom} "
              f"| dropped by bbox: nodes {h.skip_nodes} ways {h.skip_ways} areas {h.skip_areas} | {time.time()-t0:.0f}s rss {rss()} MB", flush=True)
    writer.close()
    try:
        rd = osmium.io.Reader(pbf, osmium.osm.osm_entity_bits.NOTHING)
        hdr = rd.header()
        ts = hdr.get("osmosis_replication_timestamp", "") or hdr.get("timestamp", "") or None
        rd.close()
    except Exception:
        ts = None
    def rel(f):
        try:
            return os.path.relpath(f, REPO)
        except ValueError:
            return os.path.basename(f)
    meta = {"osm_file": rel(pbf), "osm_source": args.source, "osm_source_label": src["label"], "osm_source_url": src["url"],
            "osm_timestamp": ts, "osm_file_mtime": time.strftime("%Y-%m-%d", time.gmtime(os.path.getmtime(pbf))),
            "files": [rel(f) for f in files], "filter_bbox": list(box) if box else None,
            "nodes": h.n_nodes, "ways": h.n_ways, "relations": h.n_rels, "areas": h.n_areas,
            "dropped_by_bbox": {"nodes": h.skip_nodes, "ways": h.skip_ways, "areas": h.skip_areas},
            "bad_geom": h.bad_geom, "bbox_data": [round(v, 5) for v in writer.bbox], "counts": writer.counts,
            "seconds": round(time.time() - t0, 1), "peak_rss_mb": rss(), "built": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    tmp = out / "_meta.json.tmp"
    tmp.write_text(json.dumps(meta, indent=1)); os.replace(tmp, out / "_meta.json")
    print("[etl_osm] counts:", json.dumps(writer.counts), flush=True)
    print("[etl_osm] bbox of written data:", meta["bbox_data"], "| peak rss MB", meta["peak_rss_mb"], flush=True)
    sizes = {k: os.path.getsize(out / f"{k}.ndjson") for k in KEEP}
    print("[etl_osm] bytes:", json.dumps(sizes), flush=True)


if __name__ == "__main__":
    main()
