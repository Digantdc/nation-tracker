#!/usr/bin/env python3
"""underground_compile.py — lanes UG-data v1 + v2: build the UNIFIED underground data contract for the SG twin.

Inputs (all under data/twin/, gitignored):
  rail/lines.json            official URA MP2025 rail geometry, per-segment ground_level (the alignment truth)
  rail/stations.json         official stations: codes, lines, per-line ground level, footprint polygon, opened
  rail/future.json           reserved alignments + stations of CRL / JRL / TEL5 / DTL3e (APPROX)
  underground/stations_depth.json   R2: {station: {depth_m|null, source, note, confidence, line?}}
  underground/depths_research.json  R2b: per-line station depths (measure), structure depth facts, published vertical relations
  underground/known.json     R2: 151 hand-researched items (tunnels, caverns, shafts, plants, …)
  underground/road_tunnels.json · pedestrian.json   E1 (OpenStreetMap, ODbL)
  utilities/pipelines.json · water.json · power.json   E1 (OpenStreetMap, ODbL)
Outputs (atomic tmp+rename, idempotent): underground/structures.json · crossings.json · profiles.json · index.json ·
structures_manifest.json — schemas in the workflow brief / README_underground.md.

Honesty: every depth carries depth_source published | interpolated | default | osm_layer and a confidence; nothing here is a
survey. Rail tunnels are the official plan alignment with depths from published platform figures (track ≈ platform − 1.5 m),
linearly interpolated between stations, else the line default. Twin bores are a schematic ±5.5 m offset; stacked bores only
where a published source says so.
v2 (research merge): depths_research.json rows set station levels (a "track" figure as is, "platform"/unspecified − 1.5 m,
"concourse" ignored; published beats default, source + confidence kept; two figures within 3 m are one level); structure facts
reach known.json items by alias or normalised-name token match (depth / diameter / length / levels overrides, unmatched facts
logged); stations not yet open (future.json footprints, CRL platforms under existing stations) get boxes at the research depth;
every published vertical relation becomes a statement in crossings.json "relations" and is cross-checked against the computed
crossings / station boxes / bore gaps — disagreements are listed in structures_manifest.json "relation_conflicts".
Run:  python3 -I pipeline/twin/underground_compile.py [--out DIR] [--quiet]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "twin"
UG_DIR = DATA / "underground"

# ----------------------------------------------------------------------------- constants (all documented in README_underground.md)
BBOX = (103.55, 1.10, 104.12, 1.50)                      # w, s, e, n — every coordinate must sit inside
KX = 111320.0 * math.cos(math.radians(1.30))             # metres per degree of longitude at Singapore
KY = 110574.0                                            # metres per degree of latitude
CELL_DEG = 0.005                                         # index.json cell (≈ 556 m)
TRACK_BELOW_PLATFORM_M = 1.5                             # track level ≈ platform level − 1.5 m
BORE_OFFSET_M = 5.5                                      # twin bores ±5.5 m from the plan alignment
BORE_DIAM_M = 5.8
STACK_GAP_M = 6.5                                        # vertical gap of stacked bores when no second figure is published
SHARED_SHIFT_M = 18.0                                    # lines sharing one MP2025 alignment are drawn this far apart (≥ 2 × 5.5 + 5.8 + 1: twin bores clear)
CLEARANCE_M = 1.0                                        # minimum clearance between two structures' envelopes when no figure is published
DIP_LEN_M = 100.0                                        # a clearance adjustment eases back to the original depth over this length either side
STATION_PIN_M = 120.0                                    # tunnel depths within this distance of a tunnel end (station / portal) are never adjusted
ROOF_MIN_M = 2.0                                         # an adjustment never lifts a structure's roof closer than this to the ground
TERMINUS_M = 200.0                                       # a tunnel ending this close to a station box centre belongs to that station (terminus / lead)
COHERENCE_M = 250.0                                      # a new adjustment within this distance of an earlier one on the same structure goes the same way
MAX_GRADE = {"rail_tunnel": 0.035, "future_rail": 0.035, "road_tunnel": 0.06}   # a dip / hump never exceeds this gradient (default 0.2 for utilities)
CONFLICT_MARGIN_M = 0.5                                  # envelopes closer than this (axis gap < rA + rB + margin) are a conflict
MOVABLE_KINDS = {"rail_tunnel", "future_rail", "road_tunnel", "sewer_tunnel", "cable_tunnel", "water_tunnel", "utility_tunnel", "gas"}
NATURAL_ORDER = {"road_tunnel": 3, "rail_tunnel": 2, "future_rail": 2, "utility_tunnel": 1, "gas": 1, "cable_tunnel": 0, "sewer_tunnel": 0, "water_tunnel": 0}
RADIUS_DEFAULT = {"road_tunnel": 3.0, "sewer_tunnel": 3.0, "cable_tunnel": 3.0, "water_tunnel": 3.0, "utility_tunnel": 3.0, "gas": 1.0}
ANCHOR_RADIUS_M = 300.0                                  # a station box this close to a future alignment anchors the tunnel depth there
ANCHOR_END_RADIUS_M = 1000.0                             # … or this close to the END of a schematic R2 polyline that the notes say ends at the station
ANCHOR_BLEND_M = 1000.0                                  # beyond the last anchor a future tunnel eases to the item depth over this length
LINE_OPENED = {"NSL": 1987, "EWL": 1987, "NEL": 2003, "CCL": 2009, "DTL": 2013, "TEL": 2020, "CRL": 2030, "RTS": 2027}
RAMP_M = 150.0                                           # approach ramp length at a portal (depth eases 0 → tunnel depth)
STATION_BOX = dict(width_m=22.0, length_m=140.0, height_m=9.0)
ROAD_W, ROAD_H = 12.0, 6.0
PED_DEFAULT_M, PED_W, PED_H = -8.0, 4.0, 3.0
CULVERT_DEFAULT_M, PIPE_DEFAULT_M, CABLE_DEFAULT_M = -3.0, -3.0, -2.0
OSM_LAYER_DEPTH = {-1: -3.0, -2: -8.0, -3: -12.0, -4: -14.0, -5: -15.0}
LINE_DEFAULT_TABLE = {"NSL": -18, "EWL": -20, "NEL": -28, "CCL": -30, "DTL": -30, "TEL": -35, "CRL": -40, "RTS": -28}
LINE_NAMES = {"NSL": "North South Line", "EWL": "East West Line", "NEL": "North East Line", "CCL": "Circle Line",
              "DTL": "Downtown Line", "TEL": "Thomson-East Coast Line", "BPLRT": "Bukit Panjang LRT",
              "SKLRT": "Sengkang LRT", "PGLRT": "Punggol LRT", "CRL": "Cross Island Line", "JRL": "Jurong Region Line",
              "RTS": "Johor Bahru–Singapore RTS Link"}
LINE_COLOURS = {"NSL": "#D42E12", "EWL": "#009645", "NEL": "#9900AA", "CCL": "#FA9E0D", "DTL": "#005EC4", "TEL": "#9D5B25",
                "BPLRT": "#748477", "SKLRT": "#748477", "PGLRT": "#748477", "CRL": "#97C616", "JRL": "#0099AA", "RTS": "#87CEFA"}
OPERATORS = {"NSL": "SMRT Trains", "EWL": "SMRT Trains", "CCL": "SMRT Trains", "TEL": "SMRT Trains", "BPLRT": "SMRT Trains",
             "NEL": "SBS Transit", "DTL": "SBS Transit", "SKLRT": "SBS Transit", "PGLRT": "SBS Transit"}
CODE_PREFIX = {"NS": "NSL", "EW": "EWL", "CG": "EWL", "NE": "NEL", "CC": "CCL", "CE": "CCL", "DT": "DTL", "TE": "TEL",
               "BP": "BPLRT", "SE": "SKLRT", "SW": "SKLRT", "PE": "PGLRT", "PW": "PGLRT", "CR": "CRL", "CP": "CRL",
               "JS": "JRL", "JE": "JRL", "JW": "JRL"}
MRT_LINES = ("NSL", "EWL", "NEL", "CCL", "DTL", "TEL")
FULLY_UNDERGROUND = ("NEL", "CCL", "DTL", "TEL")      # whole line in tunnel: official per-segment flags are overridden
# station order per service (same hand list as web/twin/js/trains.js; CCL joined into one run Dhoby Ghaut → … → Bayfront → Promenade)
SERVICES = [
    ("NSL", "NSL", ["Jurong East", "Bukit Batok", "Bukit Gombak", "Choa Chu Kang", "Yew Tee", "Kranji", "Marsiling", "Woodlands", "Admiralty",
                    "Sembawang", "Canberra", "Yishun", "Khatib", "Yio Chu Kang", "Ang Mo Kio", "Bishan", "Braddell", "Toa Payoh", "Novena",
                    "Newton", "Orchard", "Somerset", "Dhoby Ghaut", "City Hall", "Raffles Place", "Marina Bay", "Marina South Pier"]),
    ("EWL", "EWL", ["Pasir Ris", "Tampines", "Simei", "Tanah Merah", "Bedok", "Kembangan", "Eunos", "Paya Lebar", "Aljunied", "Kallang",
                    "Lavender", "Bugis", "City Hall", "Raffles Place", "Tanjong Pagar", "Outram Park", "Tiong Bahru", "Redhill", "Queenstown",
                    "Commonwealth", "Buona Vista", "Dover", "Clementi", "Jurong East", "Chinese Garden", "Lakeside", "Boon Lay", "Pioneer",
                    "Joo Koon", "Gul Circle", "Tuas Crescent", "Tuas West Road", "Tuas Link"]),
    ("EWL-CG", "EWL", ["Tanah Merah", "Expo", "Changi Airport"]),
    ("NEL", "NEL", ["HarbourFront", "Outram Park", "Chinatown", "Clarke Quay", "Dhoby Ghaut", "Little India", "Farrer Park", "Boon Keng",
                    "Potong Pasir", "Woodleigh", "Serangoon", "Kovan", "Hougang", "Buangkok", "Sengkang", "Punggol", "Punggol Coast"]),
    ("CCL", "CCL", ["Dhoby Ghaut", "Bras Basah", "Esplanade", "Promenade", "Nicoll Highway", "Stadium", "Mountbatten", "Dakota", "Paya Lebar",
                    "MacPherson", "Tai Seng", "Bartley", "Serangoon", "Lorong Chuan", "Bishan", "Marymount", "Caldecott", "Botanic Gardens",
                    "Farrer Road", "Holland Village", "Buona Vista", "one-north", "Kent Ridge", "Haw Par Villa", "Pasir Panjang", "Labrador Park",
                    "Telok Blangah", "HarbourFront", "Keppel", "Cantonment", "Prince Edward Road", "Marina Bay", "Bayfront", "Promenade"]),
    ("DTL", "DTL", ["Bukit Panjang", "Cashew", "Hillview", "Hume", "Beauty World", "King Albert Park", "Sixth Avenue", "Tan Kah Kee",
                    "Botanic Gardens", "Stevens", "Newton", "Little India", "Rochor", "Bugis", "Promenade", "Bayfront", "Downtown", "Telok Ayer",
                    "Chinatown", "Fort Canning", "Bencoolen", "Jalan Besar", "Bendemeer", "Geylang Bahru", "Mattar", "MacPherson", "Ubi",
                    "Kaki Bukit", "Bedok North", "Bedok Reservoir", "Tampines West", "Tampines", "Tampines East", "Upper Changi", "Expo"]),
    ("TEL", "TEL", ["Woodlands North", "Woodlands", "Woodlands South", "Springleaf", "Lentor", "Mayflower", "Bright Hill", "Upper Thomson",
                    "Caldecott", "Stevens", "Napier", "Orchard Boulevard", "Orchard", "Great World", "Havelock", "Outram Park", "Maxwell",
                    "Shenton Way", "Marina Bay", "Gardens by the Bay", "Tanjong Rhu", "Katong Park", "Tanjong Katong", "Marine Parade",
                    "Marine Terrace", "Siglap", "Bayshore"]),
    ("BPLRT", "BPLRT", ["Choa Chu Kang", "South View", "Keat Hong", "Teck Whye", "Phoenix", "Bukit Panjang", "Petir", "Pending", "Bangkit",
                        "Fajar", "Segar", "Jelapang", "Senja", "Bukit Panjang"]),
    ("SKLRT-E", "SKLRT", ["Sengkang", "Compassvale", "Rumbia", "Bakau", "Kangkar", "Ranggung", "Sengkang"]),
    ("SKLRT-W", "SKLRT", ["Sengkang", "Cheng Lim", "Farmway", "Kupang", "Thanggam", "Fernvale", "Layar", "Tongkang", "Renjong", "Sengkang"]),
    ("PGLRT-E", "PGLRT", ["Punggol", "Cove", "Meridian", "Coral Edge", "Riviera", "Kadaloor", "Oasis", "Damai", "Punggol"]),
    ("PGLRT-W", "PGLRT", ["Punggol", "Sam Kee", "Teck Lee", "Punggol Point", "Samudera", "Nibong", "Sumang", "Soo Teck", "Punggol"]),
]
NAME_ALIASES = {"gardenbythebay": "gardensbythebay", "rivervalley": "fortcanning", "harbourfront": "harbourfront", "onenorth": "onenorth",
                "macpherson": "macpherson"}
# research structure facts (depths_research.json "structures") → known.json item ids they describe
RESEARCH_TO_KNOWN = {
    "DTSS Phase 1 North and Spur tunnels": ["dtss_north", "dtss_spur"], "DTSS Phase 2 South (domestic) tunnel": ["dtss_south"],
    "DTSS Phase 2 Industrial tunnel": ["dtss_industrial"], "West Jurong Channel subsea water tunnel": ["water_ji_tunnel"],
    "SP North-South cable tunnel": ["cable_ns"], "SP East-West cable tunnel": ["cable_ew"],
    "Marina Bay Common Services Tunnel": ["cst_marinabay"], "Jurong Rock Caverns": ["gas_jrc"], "Battlebox Fort Canning": ["cav_battlebox"],
    "Underground Ammunition Facility Mandai": ["cav_uaf"], "KPE tunnel": ["road_kpe"], "MCE tunnel": ["road_mce"],
    "North-South Corridor": ["road_nsc"], "CRL Central Catchment Nature Reserve": ["rail_crl_ccnr"],
    "CRL1 Aviation Park to Changi East Depot": ["rail_crl1"],
}
KNOWN_KIND_MAP = {"sewer_tunnel": "sewer_tunnel", "cable_tunnel": "cable_tunnel", "water_pipeline": "water_tunnel", "gas_pipeline": "gas",
                  "services_tunnel": "utility_tunnel", "pedestrian_link": "pedestrian_link", "cavern": "cavern", "road_tunnel": "road_tunnel"}
MAJOR_KINDS = {"rail_tunnel", "rail_station", "rail_depot", "road_tunnel", "sewer_tunnel", "cable_tunnel", "water_tunnel", "utility_tunnel",
               "gas", "cavern", "shaft", "future_rail"}
CONF_RANK = {"high": 3, "medium": 2, "low": 1}
# ---- v2 research merge
LEVEL_M = STACK_GAP_M                                    # assumed floor-to-floor between basement levels (B2 → B3) = one tube + clearance; an ordering, not a survey
SAME_LEVEL_M = 3.0                                       # two published figures for one (station, line) closer than this describe one level
MEASURE_ADJ = {"track": 0.0, "platform": -TRACK_BELOW_PLATFORM_M, "unspecified": -TRACK_BELOW_PLATFORM_M, "excavation": -TRACK_BELOW_PLATFORM_M}
RELATION_RADIUS_M = 450.0                                # a published relation applies to computed crossings this close to its named station(s)
STACKED_MIN_GAP_M = 2.0                                  # bores drawn at least this far apart vertically count as "stacked"
NOMINAL_WORDS = ("nominal", "placeholder", "assumed", "guess", "unknown depth", "undisclosed", "not disclosed", "schematic")
RESEARCH_STOP = {"the", "and", "to", "of", "a", "an", "tunnel", "tunnels", "line", "mrt", "station", "under", "via", "phase", "1", "2", "3"}
RESEARCH_KIND_OK = {"sewer_tunnel": {"sewer_tunnel"}, "water_tunnel": {"water_pipeline", "water_plant", "reservoir"}, "cable_tunnel": {"cable_tunnel", "substation"},
                    "utility_tunnel": {"services_tunnel"}, "cavern": {"cavern"}, "road_tunnel": {"road_tunnel"}, "rail_tunnel": {"rail_tunnel"},
                    "future_rail": {"rail_tunnel"}, "rail_depot": {"cavern"}, "gas": {"gas_pipeline", "gas_terminal"}, "shaft": {"substation"}}
REL_LINE = re.compile(r"^(NSL|EWL|NEL|CCL|DTL|TEL|CRL)\b")
TUNNELISH = ("tunnel", "parallel", "beneath", " to ", "towards", "crossing", "seabed", "island-wide", "section", "contract")
SOURCES = [
    {"id": "mp2025", "title": "URA Master Plan 2025 rail line + station layers (data.gov.sg)", "url": "https://data.gov.sg",
     "licence": "Singapore Open Data Licence"},
    {"id": "osm", "title": "OpenStreetMap contributors", "url": "https://www.openstreetmap.org/copyright", "licence": "ODbL 1.0"},
    {"id": "wikipedia", "title": "Wikipedia station and line articles (facts only)", "url": "https://en.wikipedia.org", "licence": "CC BY-SA 4.0"},
    {"id": "wikidata", "title": "Wikidata", "url": "https://www.wikidata.org", "licence": "CC0"},
    {"id": "r2", "title": "Twin research register (docs/twin/UNDERGROUND_SOURCES.md): LTA, PUB, SP Group, JTC, EMA, NLB and engineer papers — facts only",
     "url": "docs/twin/UNDERGROUND_SOURCES.md", "licence": "facts only; each item cites its URL"},
]


# ----------------------------------------------------------------------------- small helpers
def log(*a):
    if not QUIET:
        print(*a, file=sys.stderr)


def norm(s):
    return NAME_ALIASES.get(k := re.sub(r"[^a-z0-9]", "", (s or "").lower()), k)


def slug(s):
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (s or "").lower())).strip("-") or "x"


def name_in(name, text):
    """a station name as a whole word in free text (case-insensitive): 'Woodlands' is NOT in 'Woodlands-bound' (a hyphen + lowercase
    word is a suffix) but 'Bencoolen' IS in 'Fort Canning-Bencoolen' (a hyphen + Name joins two stations); 'one-north' still matches"""
    if not name or len(name) <= 4 or not text:
        return False
    fold = lambda s: re.sub(r"-(?=[a-z])", "~", s)
    return re.search(r"(?<![\w~])" + re.escape(fold(name)) + r"(?![\w~])", fold(text), re.I) is not None


def states_depth(text, depth):
    """does free text state this depth as a figure with a unit ('~60 m deep', '18.5 m', '130 m beneath')? '12.46 km' is not 12 m"""
    if not text or not isinstance(depth, (int, float)) or depth >= 0:
        return False
    d = abs(float(depth))
    for n in {f"{d:g}", f"{d:.1f}", f"{int(round(d))}"}:
        if re.search(r"(?<![\d.])" + re.escape(n) + r"(?:\.\d+)?\s*(?:m\b|metres?\b|meters?\b|-metre)", text):
            return True
    return False


def is_nominal(item, res=None):
    """R2's depth figure is a placeholder, not a stated depth: nominal words in the item's notes or the research row's note; a
    research row that gives only a range (a range brackets a figure, it does not state one); a research row that looked and found
    no depth while R2's own notes do not state the figure; or, with no research row, notes that never state the figure"""
    notes = item.get("notes") or ""
    rnote = (res or {}).get("note") or ""
    if any(w in (notes + " " + rnote).lower() for w in NOMINAL_WORDS):
        return True
    if res is not None:
        if isinstance(res.get("depth_m"), (int, float)):
            return False                                  # research states a depth: _research_overrides decides confirm / replace
        if res.get("depth_range_m"):
            return True
    return not states_depth(notes, item.get("depth_m"))


def xy(lon, lat):
    return ((lon - BBOX[0]) * KX, (lat - BBOX[1]) * KY)


def ll(x, y):
    return (x / KX + BBOX[0], y / KY + BBOX[1])


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def r6(v):
    return round(v, 6)


def r1(v):
    return round(v + 0.0, 1)


def parts_of(geom):
    t = geom.get("type")
    if t == "LineString":
        return [geom["coordinates"]]
    if t == "MultiLineString":
        return geom["coordinates"]
    if t == "Polygon":
        return [geom["coordinates"][0]]
    if t == "MultiPolygon":
        return [max(geom["coordinates"], key=lambda rings: len(rings[0]))[0]]
    return []


def load(rel):
    p = DATA / rel
    if not p.exists():
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def point_seg(px, py, ax, ay, bx, by):
    """distance from P to segment AB, the parameter t and the foot point"""
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    fx, fy = ax + t * dx, ay + t * dy
    return math.hypot(px - fx, py - fy), t, fx, fy


def seg_intersect(a, b, c, d):
    """proper intersection of segments ab and cd → (t_ab, u_cd) or None (collinear/parallel → None)"""
    r = (b[0] - a[0], b[1] - a[1])
    s = (d[0] - c[0], d[1] - c[1])
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-9:
        return None
    qp = (c[0] - a[0], c[1] - a[1])
    t = (qp[0] * s[1] - qp[1] * s[0]) / den
    u = (qp[0] * r[1] - qp[1] * r[0]) / den
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return (min(1.0, max(0.0, t)), min(1.0, max(0.0, u)))
    return None


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def conf_min(a, b):
    return a if CONF_RANK.get(a, 1) <= CONF_RANK.get(b, 1) else b


def status_of(s):
    s = (s or "").lower()
    if "planned" in s or "proposal" in s or "announced" in s and "construction" not in s:
        return "planned"
    if any(w in s for w in ("construction", "tunnelling", "commissioning", "opening", "complete", "verify")):
        return "construction"
    return "open"


class SegGrid:
    """segments bucketed by 100 m cells for near / intersection queries"""

    def __init__(self, cell=100.0):
        self.cell = cell
        self.cells = defaultdict(list)
        self.segs = []            # (sid, x1, y1, x2, y2, z1, z2)

    def add(self, sid, x1, y1, x2, y2, z1, z2):
        i = len(self.segs)
        self.segs.append((sid, x1, y1, x2, y2, z1, z2))
        c = self.cell
        for cx in range(int(min(x1, x2) // c), int(max(x1, x2) // c) + 1):
            for cy in range(int(min(y1, y2) // c), int(max(y1, y2) // c) + 1):
                self.cells[(cx, cy)].append(i)
        return i

    def near(self, x, y, r):
        c = self.cell
        out = []
        for cx in range(int((x - r) // c), int((x + r) // c) + 1):
            for cy in range(int((y - r) // c), int((y + r) // c) + 1):
                out.extend(self.cells.get((cx, cy), ()))
        return out


# ----------------------------------------------------------------------------- rail route graph (same idea as trains.js LineGraph)
class Graph:
    def __init__(self):
        self.nodes, self.adj, self.edges, self.ngrid = [], [], [], defaultdict(list)

    def node_at(self, x, y, snap=30.0):
        kx, ky = int(x // 30), int(y // 30)
        best, bd = None, snap
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for n in self.ngrid.get((kx + dx, ky + dy), ()):
                    d = math.hypot(self.nodes[n][0] - x, self.nodes[n][1] - y)
                    if d < bd:
                        bd, best = d, n
        if best is not None:
            return best
        n = len(self.nodes)
        self.nodes.append((x, y))
        self.adj.append([])
        self.ngrid[(kx, ky)].append(n)
        return n

    def add_edge(self, a, b, pts, meta, virtual=False):
        L = dist(self.nodes[a], self.nodes[b]) if virtual else sum(dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        eid = len(self.edges)
        self.edges.append({"a": a, "b": b, "xy": pts, "len": max(L, 0.5), "meta": meta, "virtual": virtual, "dead": False})
        self.adj[a].append((b, eid, 1))
        self.adj[b].append((a, eid, -1))
        return eid

    def add_poly(self, pts, meta):
        if len(pts) < 2:
            return
        a, b = self.node_at(*pts[0]), self.node_at(*pts[-1])
        if a == b and sum(dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) < 40:
            return
        self.add_edge(a, b, pts, meta)

    def nearest(self, x, y, maxd, code=None, penalty=300.0):
        """nearest live edge (distance + penalty when the edge is not labelled with `code`)"""
        best, bestc = None, None
        for eid, e in enumerate(self.edges):
            if e["dead"] or e["virtual"]:
                continue
            pen = 0.0 if (code is None or code in (e["meta"].get("codes") or ())) else penalty
            P = e["xy"]
            for i in range(len(P) - 1):
                d, t, fx, fy = point_seg(x, y, P[i][0], P[i][1], P[i + 1][0], P[i + 1][1])
                if d < maxd and (bestc is None or d + pen < bestc):
                    best, bestc = (d, eid, i, t, fx, fy), d + pen
        return best

    def nearest_k(self, x, y, maxd, code=None, k=4, penalty=300.0):
        """up to k distinct live edges ranked by distance (+penalty when not labelled `code`)"""
        best = {}
        for eid, e in enumerate(self.edges):
            if e["dead"] or e["virtual"]:
                continue
            pen = 0.0 if (code is None or code in (e["meta"].get("codes") or ())) else penalty
            P = e["xy"]
            for i in range(len(P) - 1):
                d, t, fx, fy = point_seg(x, y, P[i][0], P[i][1], P[i + 1][0], P[i + 1][1])
                if d < maxd and (eid not in best or d + pen < best[eid][0]):
                    best[eid] = (d + pen, d, eid, i, t, fx, fy)
        return sorted(best.values())[:k]

    def split(self, eid, i, t, fx, fy):
        e = self.edges[eid]
        if t < 1e-6 and i == 0:
            return e["a"]
        if t > 1 - 1e-6 and i == len(e["xy"]) - 2:
            return e["b"]
        e["dead"] = True
        n = self.node_at(fx, fy, snap=0.5)
        p1 = e["xy"][: i + 1] + [(fx, fy)]
        p2 = [(fx, fy)] + e["xy"][i + 1:]
        self.add_edge(e["a"], n, p1, e["meta"])
        self.add_edge(n, e["b"], p2, e["meta"])
        return n

    def components(self):
        parent = list(range(len(self.nodes)))

        def find(u):
            while parent[u] != u:
                parent[u] = parent[parent[u]]
                u = parent[u]
            return u
        for e in self.edges:
            if not e["dead"]:
                ra, rb = find(e["a"]), find(e["b"])
                if ra != rb:
                    parent[ra] = rb
        return [find(u) for u in range(len(self.nodes))]

    def connect(self, maxd, code=None, anchors=()):
        """bridge the line's own components (edges labelled `code`, plus virtual links) to the nearest nodes of other components
        within maxd, nearest first (Kruskal): station-length holes in the official layer, parallel-track bundles whose ends have
        degree 2, and tunnels the layer labels with a neighbouring line's code"""
        N = len(self.nodes)
        parent = list(range(N))

        def find(u):
            while parent[u] != u:
                parent[u] = parent[parent[u]]
                u = parent[u]
            return u
        own = set()
        for e in self.edges:
            if e["dead"]:
                continue
            if e["virtual"] or code is None or code in (e["meta"].get("codes") or ()):
                ra, rb = find(e["a"]), find(e["b"])
                if ra != rb:
                    parent[ra] = rb
                if not e["virtual"]:
                    own.add(e["a"])
                    own.add(e["b"])
        cell = max(maxd, 1.0)
        grid = defaultdict(list)
        for u in range(N):
            grid[(int(self.nodes[u][0] // cell), int(self.nodes[u][1] // cell))].append(u)
        cand = []
        for i in own:
            xi, yi = self.nodes[i]
            cx, cy = int(xi // cell), int(yi // cell)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j in grid.get((cx + dx, cy + dy), ()):
                        if j == i or find(i) == find(j):
                            continue
                        d = math.hypot(xi - self.nodes[j][0], yi - self.nodes[j][1])
                        if d <= maxd:
                            cand.append((d, i, j))
        cand.sort()
        added = 0
        for d, i, j in cand:
            ri, rj = find(i), find(j)
            if ri == rj:
                continue
            parent[ri] = rj
            self.add_edge(i, j, [self.nodes[i], self.nodes[j]], {"virtual": True}, virtual=True)
            added += 1
        # shortcuts: a loose end of the line's own geometry links to its 2 nearest own nodes within 300 m
        # (connectivity alone can leave a route going the long way round a station-length hole)
        deg = defaultdict(int)
        for e in self.edges:
            if not e["dead"] and not e["virtual"] and (code is None or code in (e["meta"].get("codes") or ())):
                deg[e["a"]] += 1
                deg[e["b"]] += 1
        short = min(maxd, 300.0)
        for i in [n for n, d in deg.items() if d == 1]:
            xi, yi = self.nodes[i]
            adj = {v for v, _, _ in self.adj[i]}
            near = sorted((math.hypot(xi - self.nodes[j][0], yi - self.nodes[j][1]), j) for j in own if j != i and j not in adj)
            for d, j in near[:2]:
                if d > short:
                    break
                self.add_edge(i, j, [self.nodes[i], self.nodes[j]], {"virtual": True}, virtual=True)
                adj.add(j)
                added += 1
            # a loose end within 500 m of a station of this line joins the station node (official geometry stops at box edges)
            if anchors:
                d, j = min((math.hypot(xi - self.nodes[j][0], yi - self.nodes[j][1]), j) for j in anchors)
                if d <= min(maxd, 500.0) and j not in adj and j != i:
                    self.add_edge(i, j, [self.nodes[i], self.nodes[j]], {"virtual": True}, virtual=True)
                    added += 1
        # any loose end (whatever its label) closes a hole of up to 250 m to the nearest node: station-length breaks
        # between differently labelled official segments otherwise leave a tunnel joined at one end only
        alldeg = defaultdict(int)
        for e in self.edges:
            if not e["dead"] and not e["virtual"]:
                alldeg[e["a"]] += 1
                alldeg[e["b"]] += 1
        hole = min(maxd, 250.0)
        cell2 = max(hole, 1.0)
        grid2 = defaultdict(list)
        for u in range(N):
            grid2[(int(self.nodes[u][0] // cell2), int(self.nodes[u][1] // cell2))].append(u)
        for i in [n for n, d in alldeg.items() if d == 1]:
            xi, yi = self.nodes[i]
            adj = {v for v, _, _ in self.adj[i]}
            cx, cy = int(xi // cell2), int(yi // cell2)
            near = []
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j in grid2.get((cx + dx, cy + dy), ()):
                        if j != i and j not in adj:
                            d = math.hypot(xi - self.nodes[j][0], yi - self.nodes[j][1])
                            if d <= hole:
                                near.append((d, j))
            for d, j in sorted(near)[:1]:
                self.add_edge(i, j, [self.nodes[i], self.nodes[j]], {"virtual": True}, virtual=True)
                added += 1
        return added

    def path(self, a, b, code=None, penalty=1.6, prefer_ug=None, corridor=None):
        import heapq
        INF = float("inf")
        distv = {a: 0.0}
        prev = {}
        heap = [(0.0, a)]
        done = set()
        while heap:
            d, u = heapq.heappop(heap)
            if u in done:
                continue
            done.add(u)
            if u == b:
                break
            for v, eid, dr in self.adj[u]:
                e = self.edges[eid]
                if e["dead"]:
                    continue
                own = code is None or e["virtual"] or code in (e["meta"].get("codes") or ())
                mult = 1.15 if e["virtual"] else (1.0 if own else penalty)
                if prefer_ug is not None and not e["virtual"] and bool(e["meta"].get("ug")) != prefer_ug:
                    mult *= 2.0
                if corridor is not None and v != b:
                    vx, vy = self.nodes[v]
                    if math.hypot(vx - corridor[0], vy - corridor[1]) + math.hypot(vx - corridor[2], vy - corridor[3]) > corridor[4]:
                        continue
                nd = d + e["len"] * mult
                if nd < distv.get(v, INF):
                    distv[v] = nd
                    prev[v] = (u, eid, dr)
                    heapq.heappush(heap, (nd, v))
        if b not in distv:
            return None
        out, u = [], b
        while u != a:
            pu, eid, dr = prev[u]
            out.append((eid, dr))
            u = pu
        out.reverse()
        return out, sum(self.edges[eid]["len"] for eid, _ in out)          # geometric length (the detour test needs metres, not cost)


# ----------------------------------------------------------------------------- the compiler
class Compiler:
    def __init__(self, out_dir):
        self.out = Path(out_dir)
        self.t0 = time.time()
        self.structures = []
        self.ids = set()
        self.notes = []            # build notes for the manifest
        self.merged = {"rail_items": [], "road_items": [], "future_items": [], "research_facts": []}
        self.routes = {}           # key → route dict
        self.lines_json = load("rail/lines.json") or {"features": []}
        self.stations = load("rail/stations.json") or []
        self.future = load("rail/future.json") or {"features": []}
        self.depths = load("underground/stations_depth.json") or {}
        self.research = load("underground/depths_research.json") or {"stations": [], "structures": [], "relations": []}
        self.known = load("underground/known.json") or []
        self.road_tunnels = load("underground/road_tunnels.json") or {"features": []}
        self.pedestrian = load("underground/pedestrian.json") or {"features": []}
        self.pipelines = load("utilities/pipelines.json") or {"features": []}
        self.water = load("utilities/water.json") or {"features": []}
        self.power = load("utilities/power.json") or {"features": []}
        self.line_defaults = self._line_defaults()
        self.station_by_norm = {}
        for s in self.stations:
            if s.get("name") and s.get("lon") is not None:
                self.station_by_norm.setdefault(norm(s["name"]), s)
        self.future_stations = self._future_station_list()  # underground MP2025 reserved-site station footprints not yet open
        self.stacked = self._stacked_from_relations()      # (code, station norm) → True
        self.elevated_override = self._elevated_overrides()
        self.profiles = {}
        self.station_tally = Counter()
        self.crossings = []
        self.inherit_count = Counter()
        self.derived = {}
        self.depots = []
        # v2 research merge bookkeeping
        self.research_used, self.research_skipped, self.research_overrides = set(), set(), []
        self._ov_logged = set()
        self.multi_line_upper = set()        # (code, station norm): a shared "TEL/DTL" figure is the LOWER platform; the other line sits above
        self.station_wide_owner = {}         # station norm → (owner line, [other lines], reason): a figure given for the whole station is one line's level
        self.future_levels = []              # platform levels of stations not yet open (tunnel anchors + boxes share them)
        self.item_profiles = {}              # known future rail item id → anchored depth profile along its polyline
        self.station_anchor_z = {}           # (code, station norm) → track depth the tunnel carries at that station (validation)
        self.clearance = {"rounds": 0, "pairs_checked": 0, "conflicts_first_round": 0, "conflicts_last_round": 0, "moves": [], "unresolved": [], "already_clear": 0}
        self.station_check = {}
        self.station_box = {}                # (code, station norm) → rail_station structure (relation checks)
        self.future_tally = Counter()
        self.relations, self.relation_conflicts = [], []
        self.research_by_known = self._index_research_structures()

    # ---------------------------------------------------------------- v2: research structure facts → known.json items
    def _index_research_structures(self):
        """depths_research.json 'structures' → known.json items: the alias table first, then normalised-name token matching
        (kind-compatible item sharing ≥ 2 name tokens, best score ≥ 0.5). Depot facts are consumed by emit_depots (footprint by
        name), section facts (a line code + two stations) by section_control; anything else is logged as unmatched."""
        toks = lambda s: {t for t in re.findall(r"[a-z0-9]+", (s or "").lower()) if t not in RESEARCH_STOP}
        known_tokens = [(it, toks(it.get("name")) | toks(str(it.get("id", "")).replace("_", " "))) for it in self.known]
        by_known, logm = {}, {"matched": [], "consumed": [], "unmatched": []}
        depot_names = ("Kim Chuan Depot", "Tai Seng Facility Building")
        for r in self.research.get("structures", []):
            name = (r.get("match") or {}).get("name", "")
            ids, how = list(RESEARCH_TO_KNOWN.get(name, [])), "alias table"
            if not ids:
                rt, okk, best = toks(name), RESEARCH_KIND_OK.get(r.get("kind"), set()), None
                for it, kt in known_tokens:
                    if okk and it.get("kind") not in okk:
                        continue
                    common = rt & kt
                    score = len(common) / max(1, len(rt))
                    if len(common) >= 2 and score >= 0.5 and (best is None or (score, len(common)) > best[0]):
                        best = ((score, len(common)), it["id"])
                if best:
                    ids, how = [best[1]], f"name tokens (score {best[0][0]:.2f}, {best[0][1]} shared)"
            if ids:
                for kid in ids:
                    by_known[kid] = r
                logm["matched"].append({"research": name, "kind": r.get("kind"), "known": ids, "how": how})
            elif r.get("kind") == "rail_depot" and any(name.startswith(d) for d in depot_names):
                logm["consumed"].append({"research": name, "kind": r.get("kind"), "by": "emit_depots (OSM building footprint matched by name)"})
            elif r.get("kind") in ("rail_tunnel", "future_rail") and REL_LINE.match(name):
                logm["consumed"].append({"research": name, "kind": r.get("kind"), "by": "section_control (mid-section depth between the two named stations)"})
            else:
                logm["unmatched"].append({"research": name, "kind": r.get("kind"), "reason": "no known.json item of a compatible kind shares ≥ 2 normalised name tokens"})
                log(f"  research structure UNMATCHED: {name!r} ({r.get('kind')})")
        self.research_struct_log = logm
        return by_known

    def _research_overrides(self, sid, item, res, depth, depth_source, conf, diameter, surface, whole=True):
        """research facts for one known.json item → the structure's depth / diameter / size fields (logged once per item in the
        manifest, research.structures.overrides).  Depth policy: a published range that brackets R2's figure corroborates it
        (depth_source published, confidence raised to the research's if higher); a single published depth replaces R2's when its
        confidence is not lower, or R2's figure was a placeholder; a weaker figure is noted only; 'not disclosed' demotes the
        depth to default.  Diameter: filled when R2 has none (max of a range; range kept); length_km/length_m → length_m on
        whole items only; levels, width, height, cavern facts pass through as additive fields."""
        name = (res.get("match") or {}).get("name")
        rconf = res.get("confidence", "medium")
        rr, kr = CONF_RANK.get(rconf, 1), CONF_RANK.get(item.get("confidence"), 2)
        nominal = is_nominal(item, res)
        rnominal = any(w in (res.get("note") or "").lower() for w in NOMINAL_WORDS)      # the research row doubts its own figure
        out = {"depth": depth, "depth_source": depth_source, "confidence": conf, "diameter_m": diameter, "width_m": res.get("width_m"),
               "height_m": res.get("height_m"), "extra": {}, "notes": [], "sources": [res["source"]] if res.get("source") else [], "nominal": nominal, "research_depth": False}
        changed, setf = {}, []
        rng, rd = res.get("depth_range_m"), res.get("depth_m")
        lo, hi = (min(rng), max(rng)) if rng else (None, None)
        if rng:
            out["extra"]["depth_range_m"] = rng
            setf.append("depth_range_m")
        if not surface:
            if rng and lo - 0.5 <= depth <= hi + 0.5:
                if nominal or rr < 2:
                    # a range brackets a figure, it does not state one: a nominal R2 figure inside it stays a default (range on the card)
                    if depth_source != "default":
                        changed["depth_source"] = [depth_source, "default"]
                    out["depth_source"] = "default"
                    out["notes"].append(f"nominal figure: R2's {depth:g} m lies inside the published range {hi:g} to {lo:g} m ({rconf}) but no source states it; badged default, range on the card")
                else:                                         # R2 states the figure and a published range corroborates it: published, at most medium
                    out["depth_source"], out["research_depth"] = "published", True
                    out["notes"].append(f"published depth range {hi:g} to {lo:g} m ({rconf}) brackets R2's stated {depth:g} m")
                    if CONF_RANK["medium"] > CONF_RANK.get(conf, 1):
                        changed["confidence"], out["confidence"] = [conf, "medium"], "medium"
            elif rng and not isinstance(rd, (int, float)):
                new = round((lo + hi) / 2, 1)
                if rr >= kr or nominal:
                    changed["depth_m"], out["depth"], out["depth_source"], out["confidence"] = [depth, new], new, "default", conf_min(rconf, "medium")
                    out["notes"].append(f"nominal figure: drawn at the middle of the published range {hi:g} to {lo:g} m ({rconf}); R2's {depth:g} m replaced; badged default, range on the card")
                else:
                    out["notes"].append(f"published range {hi:g} to {lo:g} m ({rconf}, weaker than R2's {item.get('confidence')}) does not bracket R2's {depth:g} m; drawn at R2's figure")
            elif isinstance(rd, (int, float)) and rd < 0:
                if abs(rd - depth) <= 0.5:
                    out["depth_source"], out["research_depth"] = ("default", False) if rnominal else ("published", True)
                    out["notes"].append(f"research confirms {rd:g} m ({rconf})" + ("; the research row calls its own match nominal, so the figure stays a default" if rnominal else ""))
                    if rr > CONF_RANK.get(conf, 1) and not rnominal:
                        changed["confidence"], out["confidence"] = [conf, rconf], rconf
                elif rr >= kr or nominal:
                    changed["depth_m"], out["depth"], out["confidence"] = [depth, float(rd)], float(rd), conf_min(rconf, "medium") if rnominal else rconf
                    out["depth_source"], out["research_depth"] = ("default", False) if rnominal else ("published", True)
                    out["notes"].append(f"depth {rd:g} m from research ({rconf}); R2's {depth:g} m replaced" + ("; the research row calls its own match nominal (badged default)" if rnominal else ""))
                else:
                    out["notes"].append(f"research figure {rd:g} m ({rconf}) comes from a weaker source than R2's {item.get('confidence')}; drawn at R2's {depth:g} m")
                    if nominal and depth_source != "default":
                        changed["depth_source"], out["depth_source"] = [depth_source, "default"], "default"
            elif rd is None and "not disclosed" in (res.get("note") or "").lower():
                if depth_source != "default":
                    changed["depth_source"] = [depth_source, "default"]
                if conf != "low":
                    changed["confidence"] = [conf, "low"]
                out["depth_source"], out["confidence"] = "default", "low"
                out["notes"].append(f"depth not disclosed ({rconf} source); {depth:g} m is a placeholder")
        dm = res.get("diameter_m")
        if dm:
            if isinstance(dm, list):
                out["extra"]["diameter_range_m"] = dm
                setf.append("diameter_range_m")
                if not diameter:
                    out["diameter_m"] = float(max(dm))
                    setf.append("diameter_m")
            elif not diameter:
                out["diameter_m"] = float(dm)
                setf.append("diameter_m")
            elif abs(float(dm) - float(diameter)) > 0.1:
                out["notes"].append(f"research diameter {dm:g} m vs R2's {diameter:g} m")
        if whole:
            L = res.get("length_m") or (res["length_km"] * 1000.0 if isinstance(res.get("length_km"), (int, float)) else None)
            if L:
                out["extra"]["length_m"] = float(L)
                setf.append("length_m")
        for src_key, dst_key in (("levels", "levels"), ("cavern_length_m", "cavern_length_m"), ("count", "cavern_count")):
            if res.get(src_key):
                out["extra"][dst_key] = res[src_key]
                setf.append(dst_key)
        for k in ("width_m", "height_m"):
            if res.get(k):
                setf.append(k)
        if res.get("note"):
            out["notes"].append(res["note"])
        out["nominal"] = out["depth_source"] == "default" and (nominal or rnominal)
        key = (item.get("id"), name)
        if key not in self._ov_logged:
            self._ov_logged.add(key)
            self.research_overrides.append({"structure": sid, "known": item.get("id"), "research": name, "changed": changed, "set": setf,
                                            "depth_m": out["depth"], "depth_source": out["depth_source"], "confidence": out["confidence"]})
        return out

    def _future_station_list(self):
        """rail/future.json station footprints that are UNDERGROUND and not in the open-station layer → [{name, code, lon, lat, ring, props}]"""
        out = []
        line_by_name = {v: k for k, v in LINE_NAMES.items()}
        for f in self.future.get("features", []):
            p = f.get("properties") or {}
            if p.get("kind") != "station" or not p.get("station") or str(p.get("ground_level", "")).upper() != "UNDERGROUND":
                continue
            if self.station_by_norm.get(norm(p["station"])):
                continue
            code = line_by_name.get(p.get("line")) or CODE_PREFIX.get(re.sub(r"\d.*$", "", p.get("local_code") or ""))
            ring = parts_of(f.get("geometry") or {})
            ring = ring[0] if ring else None
            lon, lat = p.get("lon"), p.get("lat")
            if (lon is None or lat is None) and ring:
                lon, lat = sum(c[0] for c in ring) / len(ring), sum(c[1] for c in ring) / len(ring)
            if lon is None or lat is None:
                continue
            out.append({"name": p["station"], "code": code, "lon": lon, "lat": lat, "ring": ring, "props": p})
        return out

    # ---------------------------------------------------------------- defaults + research lookups
    def _line_defaults(self):
        d = dict(LINE_DEFAULT_TABLE)
        for it in self.known:
            if it.get("kind") == "rail_tunnel" and it.get("line_code") and isinstance(it.get("depth_m"), (int, float)) and it["depth_m"] < 0:
                code = it["line_code"]
                # the main "fully underground" / "underground section" item sets the line default; branch items are local
                if code not in self._known_default_ids():
                    continue
                if self._known_default_ids()[code] == it["id"]:
                    d[code] = float(it["depth_m"])
        return d

    def _known_default_ids(self):
        if hasattr(self, "_kdi"):
            return self._kdi
        best = {}
        for it in self.known:
            if it.get("kind") != "rail_tunnel" or not it.get("line_code"):
                continue
            n = len(it.get("coords") or [])
            if it["line_code"] not in best or n > best[it["line_code"]][0]:
                best[it["line_code"]] = (n, it["id"])
        self._kdi = {k: v[1] for k, v in best.items()}
        return self._kdi

    def local_default(self, code, x, y):
        """line default at a point: the nearest known.json rail_tunnel item of that line within 600 m, else the table"""
        best, bd = None, 600.0
        for it in self.known:
            if it.get("kind") != "rail_tunnel" or it.get("line_code") != code or not it.get("coords") or len(it["coords"]) < 2:
                continue
            P = [xy(*c) for c in it["coords"]]
            for i in range(len(P) - 1):
                d = point_seg(x, y, P[i][0], P[i][1], P[i + 1][0], P[i + 1][1])[0]
                if d < bd:
                    bd, best = d, it
        if best is not None and isinstance(best.get("depth_m"), (int, float)) and best["depth_m"] < 0:
            return float(best["depth_m"])
        return float(self.line_defaults.get(code, -20))

    def _stacked_from_relations(self):
        out = {}
        for r in self.research.get("relations", []):
            if r.get("relation") != "stacked":
                continue
            codes = {m for side in (r.get("a", ""), r.get("b", "")) for m in re.findall(r"\b(NSL|EWL|NEL|CCL|DTL|TEL)\b", side)}
            if not codes:
                continue
            where = r.get("where") or ""
            for s in self.stations:
                if s.get("name") and name_in(s["name"], where):          # whole word: 'Woodlands-bound' names no station
                    for code in codes:
                        out[(code, norm(s["name"]))] = r
        return out

    def published_depth(self, station_name, code, line_only=False):
        """published figure for (station, line) → dict(z = track level, platform, z_lower, conf, measure, sources, note) or None.
        depths_research.json rows (per line) first, then stations_depth.json (station-wide or that line).
        v2 rules: a "track" figure is the track level as is; "platform" (and unspecified / excavation) figures sit 1.5 m above the
        track; "concourse" figures say nothing about the track and are skipped; several figures for one (station, line) within
        SAME_LEVEL_M are one level (the better-confidence row wins, sources pooled), further apart they are stacked levels; a
        shared "TEL/DTL" figure is withheld from the line a published ordering puts above it (multi_line_upper).
        line_only=True (platforms of a line not yet open at an existing station): only rows naming that line count — a station-wide
        figure describes the station that is open today, not the new platforms."""
        key = norm(station_name)
        rows = []
        owner = self.station_wide_owner.get(key)
        for ri, r in enumerate(self.research.get("stations", [])):
            if norm(r.get("name")) != key or not isinstance(r.get("depth_m"), (int, float)):
                continue
            line = r.get("line")
            if line and code not in str(line).split("/"):
                continue
            if line_only and not line:
                continue
            if not line and owner and code != owner[0]:
                continue                                      # a station-wide figure is the owner line's level; this line gets a derived level
            if line and "/" in str(line) and (code, key) in self.multi_line_upper:
                continue
            if (r.get("measure") or "").lower() == "concourse":
                self.research_skipped.add(ri)
                continue
            rows.append((ri, r))
        if rows:
            adj = lambda r: MEASURE_ADJ.get((r.get("measure") or "unspecified").lower(), -TRACK_BELOW_PLATFORM_M)
            rows.sort(key=lambda t: t[1]["depth_m"] + adj(t[1]), reverse=True)       # shallowest track level first
            levels = []
            for ri, r in rows:
                self.research_used.add(ri)
                z = r["depth_m"] + adj(r)
                if levels and abs(levels[-1]["z"] - z) < SAME_LEVEL_M:
                    L = levels[-1]
                    L["rows"].append(r)
                    if CONF_RANK.get(r.get("confidence"), 1) > CONF_RANK.get(L["row"].get("confidence"), 1):
                        L["row"], L["z"] = r, z
                else:
                    levels.append({"z": z, "row": r, "rows": [r]})
            up, lo = levels[0], (levels[-1] if len(levels) > 1 else None)
            r_up = up["row"]
            notes = [r_up.get("note")] + [x["row"].get("note") for x in levels[1:]]
            if len(up["rows"]) > 1:
                notes.append(f"{len(up['rows'])} published figures within {SAME_LEVEL_M:g} m treated as one level")
            return {"z": up["z"], "platform": up["z"] + TRACK_BELOW_PLATFORM_M, "z_lower": lo["z"] if lo else None, "conf": r_up.get("confidence", "medium"),
                    "measure": r_up.get("measure", "unspecified"), "sources": sorted({r["source"] for _, r in rows if r.get("source")}),
                    "note": "; ".join(x for x in notes if x), "line_specific": bool(r_up.get("line")), "multi_line": "/" in str(r_up.get("line") or "")}
        e = self.depths.get(station_name)
        if e is None:
            for k, v in self.depths.items():
                if norm(k) == key:
                    e = v
                    break
        if isinstance(e, dict) and isinstance(e.get("depth_m"), (int, float)) and (e.get("line") == code or (not e.get("line") and not line_only and not (owner and code != owner[0]))):
            return {"z": e["depth_m"] - TRACK_BELOW_PLATFORM_M, "platform": e["depth_m"], "z_lower": None, "conf": e.get("confidence", "medium"),
                    "measure": "unspecified", "sources": [e["source"]] if e.get("source") else [], "note": e.get("note") or "",
                    "line_specific": bool(e.get("line"))}
        return None

    def section_control(self, code, a, b):
        """research rail_tunnel facts naming two stations of a line → mid-section depth control (e.g. TEL Tanjong Rhu–Katong Park −3 m)"""
        for r in self.research.get("structures", []):
            if r.get("kind") != "rail_tunnel" or not isinstance(r.get("depth_m"), (int, float)):
                continue
            name = (r.get("match") or {}).get("name", "")
            if not name.startswith(code):
                continue
            na, nb = norm(a), norm(b)
            txt = norm(name)
            if na in txt and nb in txt:
                for st_name in (a, b):
                    pub = self.published_depth(st_name, code)
                    if pub and abs(pub["platform"] - float(r["depth_m"])) < 1.0:
                        return None                   # the figure is just that station's depth → ordinary interpolation
                return r
        return None

    # ---------------------------------------------------------------- station helpers
    def find_station(self, name):
        return self.station_by_norm.get(norm(name))

    def station_lines(self, s):
        lines = list(s.get("lines") or [])
        for c in s.get("codes") or []:
            p = re.sub(r"\d.*$", "", c)
            if CODE_PREFIX.get(p) and CODE_PREFIX[p] not in lines:
                lines.append(CODE_PREFIX[p])
        return lines

    def station_flag(self, s, code):
        """the official polygon flag for (station, line), corrected by research notes that say '<LINE> here is elevated'"""
        if (code, norm(s.get("name"))) in self.elevated_override:
            return False
        gl = (s.get("ground_levels") or {}).get(code) or s.get("ground_level") or ""
        return str(gl).upper() == "UNDERGROUND" and code in MRT_LINES

    def _elevated_overrides(self):
        out = set()
        rows = [(r.get("name"), r.get("note") or "") for r in self.research.get("stations", [])]
        rows += [(k, (v or {}).get("note") or "") for k, v in self.depths.items() if isinstance(v, dict)]
        for name, note in rows:
            for m in re.finditer(r"\b(NSL|EWL|NEL|CCL|DTL|TEL)\b[^.;]{0,30}\b(?:is |are |platforms )?elevated", note):
                out.add((m.group(1), norm(name)))
        return out

    def station_ug(self, s, code):
        k = (code, norm(s.get("name")))
        if hasattr(self, "ug_by_station") and k in self.ug_by_station:
            return self.ug_by_station[k]
        return self.station_flag(s, code)

    def station_sources(self, s):
        src = []
        if s.get("wikipedia"):
            w = s["wikipedia"]
            src.append(w if str(w).startswith("http") else f"https://en.wikipedia.org/wiki/{str(w).split(':', 1)[-1].replace(' ', '_')}")
        if s.get("wikidata"):
            src.append(f"https://www.wikidata.org/wiki/{s['wikidata']}")
        return src

    # ---------------------------------------------------------------- id + structure helpers
    @staticmethod
    def _nominal_flag(nominal, depth_source):
        """additive hint for the card: nominal: true marks a placeholder depth (always badged default)"""
        return {"nominal": True} if (nominal and depth_source == "default") else {}

    def uid(self, base):
        if base not in self.ids:
            self.ids.add(base)
            return base
        k = 2
        while f"{base}~{k}" in self.ids:
            k += 1
        self.ids.add(f"{base}~{k}")
        return f"{base}~{k}"

    def add(self, **s):
        s.setdefault("operator", None)
        s.setdefault("line", None)
        s.setdefault("bore", None)
        s.setdefault("status", "open")
        s.setdefault("opened", None)
        s.setdefault("diameter_m", None)
        s.setdefault("width_m", None)
        s.setdefault("height_m", None)
        s.setdefault("approx", True)
        s.setdefault("sources", [])
        s.setdefault("notes", None)
        s.setdefault("klass", "major" if s["kind"] in MAJOR_KINDS else "minor")
        s["id"] = self.uid(s["id"])
        s["coords"] = [[r6(c[0]), r6(c[1]), r1(c[2])] for c in s["coords"]]
        self.structures.append(s)
        return s

    # ================================================================ 1. rail routes
    def build_routes(self):
        feats = self.lines_json["features"]
        self.ug_by_station = {}
        for key, code, seq in SERVICES:
            r = self._build_route(key, code, seq, feats)
            if r:
                self.routes[key] = r
                log(f"  route {key:8s} {r['len'] / 1000:6.1f} km  stations {len(r['sti'])}/{len(seq)}  gaps {r['gaps']} {r['gap_pairs']}  missing {r['missing']}")
            else:
                self.notes.append(f"route {key}: not built (no official segments or too few stations)")

    def _build_route(self, key, code, seq, feats):
        if not feats:
            return None
        g = Graph()
        for f in feats:
            p = f["properties"]
            meta = {"ug": str(p.get("ground_level", "")).upper() == "UNDERGROUND", "elev": float(p.get("elev_m") or 0) if p.get("elev_m") else 0.0,
                    "seg": p.get("id"), "codes": sorted(p.get("line_codes") or [code]), "virtual": False}
            for part in parts_of(f["geometry"]):
                g.add_poly([xy(*c[:2]) for c in part], meta)
        st_nodes, missing = [], []

        def snap(st, cand):
            """split the candidate edge at the station's foot point; tie loose ends within 120 m to the new node"""
            if cand[2] in st["nodes"]:
                return st["nodes"][cand[2]]
            e = g.edges[cand[2]]
            if e["dead"]:                       # already split by another station: find the live piece nearest the foot point
                alt = g.nearest(cand[5], cand[6], 60.0, code)
                if not alt:
                    return None
                _, eid, i, t, fx, fy = alt
            else:
                _, _, eid, i, t, fx, fy = cand
            n = g.split(eid, i, t, fx, fy)
            for j, (nx, ny) in enumerate(g.nodes):
                if j != n and math.hypot(nx - st["x"], ny - st["y"]) <= 120 and len([1 for _, e2, _ in g.adj[j] if not g.edges[e2]["dead"]]) <= 1:
                    g.add_edge(n, j, [g.nodes[n], g.nodes[j]], {"virtual": True}, virtual=True)
            st["nodes"][cand[2]] = n
            return n
        for name in seq:
            s = self.find_station(name)
            if not s:
                missing.append(name)
                continue
            sx, sy = xy(s["lon"], s["lat"])
            cands = g.nearest_k(sx, sy, 1200.0, code, k=4)
            if not cands:
                missing.append(name)
                continue
            st = {"name": s["name"], "st": s, "ug": self.station_flag(s, code), "x": sx, "y": sy, "cands": cands, "nodes": {}, "ci": 0}
            st["node"] = snap(st, cands[0])
            st_nodes.append(st)
        if len(st_nodes) < 2:
            return None
        g.connect(500.0, code, anchors=[s["node"] for s in st_nodes])
        X, Y, META, STI = [], [], [], []
        gaps = 0
        gap_pairs = []
        widened = False

        def push(x, y, meta):
            if X and abs(X[-1] - x) < 0.05 and abs(Y[-1] - y) < 0.05:
                return
            X.append(x)
            Y.append(y)
            META.append(meta)
        for k in range(len(st_nodes) - 1):
            A, B = st_nodes[k], st_nodes[k + 1]
            direct = dist(g.nodes[A["node"]], g.nodes[B["node"]])
            detour = lambda r: r is not None and r[1] > max(1.7 * direct, direct + 500)
            fa, fb = self.station_flag(A["st"], code), self.station_flag(B["st"], code)
            prefer = (fa if fa == fb else None) if code in MRT_LINES else False
            ax, ay = g.nodes[A["node"]]
            bx, by = g.nodes[B["node"]]
            corridor = (ax, ay, bx, by, max(1.6 * direct + 200, direct + 500))
            res = g.path(A["node"], B["node"], code, prefer_ug=prefer, corridor=corridor)
            if res is None or detour(res):
                # the official layer mislabels tunnels of other lines (CRL under Bright Hill is "TEL"): try the next candidate edges
                best = None
                for cb in B["cands"][1:] if k > 0 or True else []:
                    nb = snap(B, cb)
                    if nb is None:
                        continue
                    r2 = g.path(A["node"], nb, code, prefer_ug=prefer, corridor=corridor)
                    if r2 is not None and not detour(r2) and (best is None or r2[1] < best[0][1]):
                        best = (r2, nb)
                if best is None and k == 0:
                    for ca in A["cands"][1:]:
                        na = snap(A, ca)
                        if na is None:
                            continue
                        r2 = g.path(na, B["node"], code, prefer_ug=prefer, corridor=corridor)
                        if r2 is not None and not detour(r2) and (best is None or r2[1] < best[0][1]):
                            best = (r2, None, na)
                if best is not None:
                    res = best[0]
                    if best[1] is not None:
                        B["node"] = best[1]
                    elif len(best) > 2:
                        A["node"] = best[2]
                else:
                    if not widened:
                        widened = True
                        g.connect(1500.0, code, anchors=[s["node"] for s in st_nodes])
                        res = g.path(A["node"], B["node"], code, prefer_ug=prefer, corridor=corridor)
                    if res is None or detour(res):
                        res = None
            if not X:
                push(g.nodes[A["node"]][0], g.nodes[A["node"]][1], {"ug": A["ug"], "elev": 0.0, "seg": None, "codes": [code], "virtual": True})
            STI.append((len(X) - 1, A))
            if res is None:
                gaps += 1
                gap_pairs.append(f"{A['name']}–{B['name']} ({direct:.0f} m)")
                push(g.nodes[B["node"]][0], g.nodes[B["node"]][1], {"ug": B["ug"], "elev": 0.0, "seg": None, "codes": [code], "virtual": True})
                continue
            for eid, dr in res[0]:
                e = g.edges[eid]
                if e["virtual"]:
                    n = e["b"] if dr > 0 else e["a"]
                    push(g.nodes[n][0], g.nodes[n][1], dict(META[-1], virtual=True))
                    continue
                pts = e["xy"] if dr > 0 else list(reversed(e["xy"]))
                for q in pts:
                    push(q[0], q[1], e["meta"])
            push(g.nodes[B["node"]][0], g.nodes[B["node"]][1], dict(META[-1]))
        STI.append((len(X) - 1, st_nodes[-1]))
        # virtual vertices inherit the next real vertex's meta when they lead a run
        for i in range(len(META) - 2, -1, -1):
            if META[i].get("virtual") and not META[i + 1].get("virtual"):
                META[i] = dict(META[i + 1], virtual=True)
        # fully underground lines are in tunnel everywhere (the official layer labels their tunnels with LRT codes near
        # Sengkang/Punggol and the routes then run on viaduct geometry); LRT lines are never underground
        if code in FULLY_UNDERGROUND or code not in MRT_LINES:
            force = code in FULLY_UNDERGROUND
            META = [dict(mt, ug=force) for mt in META]
        # station level: the official segments on both sides decide (polygon flags mislabel interchanges and Ang Mo Kio);
        # a terminus follows its one side; a split decision keeps the station flag
        for idx, st in STI:
            prev = next((META[j].get("ug") for j in range(idx - 1, -1, -1) if not META[j].get("virtual")), None)
            nxt = next((META[j].get("ug") for j in range(idx + 1, len(META)) if not META[j].get("virtual")), None)
            if code not in MRT_LINES:
                ug = False
            elif prev is None and nxt is None:
                ug = st["ug"]
            elif prev is None or nxt is None:
                ug = bool(prev if nxt is None else nxt)
            elif prev == nxt:
                ug = bool(prev) and (code, norm(st["name"])) not in self.elevated_override
            else:
                ug = st["ug"]
            st["ug"] = ug
            self.ug_by_station[(code, norm(st["name"]))] = ug
            META[idx] = dict(META[idx], ug=ug, station=True)
        n = len(X)
        S = [0.0] * n
        for i in range(1, n):
            S[i] = S[i - 1] + math.hypot(X[i] - X[i - 1], Y[i] - Y[i - 1])
        return {"key": key, "code": code, "X": X, "Y": Y, "META": META, "S": S, "len": S[-1], "sti": STI, "gaps": gaps, "gap_pairs": gap_pairs, "missing": missing}

    # ================================================================ 2. depths along each route
    @staticmethod
    def _insert_vertex(r, s_at):
        """insert a route vertex at chainage s_at (so a published mid-section depth becomes a real vertex)"""
        X, Y, META, S = r["X"], r["Y"], r["META"], r["S"]
        j = next((k for k in range(1, len(S)) if S[k] > s_at), None)
        if j is None or S[j] - s_at < 1.0 or s_at - S[j - 1] < 1.0:
            return None
        t = (s_at - S[j - 1]) / (S[j] - S[j - 1])
        X.insert(j, X[j - 1] + (X[j] - X[j - 1]) * t)
        Y.insert(j, Y[j - 1] + (Y[j] - Y[j - 1]) * t)
        META.insert(j, dict(META[j - 1], station=False))
        S.insert(j, s_at)
        r["sti"] = [(idx + (1 if idx >= j else 0), st) for idx, st in r["sti"]]
        return j

    def derive_levels_pass2(self):
        """a station of ONE line sitting over/under the OTHER line's running tunnel (e.g. 'DTL over EWL at Telok Ayer'):
        the station's level follows the tunnel depth the routes already carry; returns the number of new derived levels"""
        new = 0
        for ri, r in enumerate(self.research.get("relations", [])):
            if r.get("relation") not in ("over", "under"):
                continue
            a, b = r.get("a", ""), r.get("b", "")
            if a not in MRT_LINES or b not in MRT_LINES:
                continue
            where = r.get("where") or ""
            st = next((s for s in self.stations if s.get("name") and name_in(s["name"], where)), None)
            if not st:
                continue
            lines = self.station_lines(st)
            if (a in lines) == (b in lines):
                continue
            target, other = (a, b) if a in lines else (b, a)
            key = (target, norm(st["name"]))
            if self.published_depth(st["name"], target) or key in self.derived or not self.station_ug(st, target):
                continue
            rid = f"rel{ri + 1:02d}"
            sx, sy = xy(st["lon"], st["lat"])
            zo, bd = None, 300.0
            for rt in self.routes.values():
                if rt["code"] != other or "Z" not in rt:
                    continue
                for i in range(len(rt["X"])):
                    if not rt["UG"][i]:
                        continue
                    d = math.hypot(rt["X"][i] - sx, rt["Y"][i] - sy)
                    if d < bd:
                        bd, zo = d, rt["Z"][i]
            if zo is None:
                continue
            sep = r.get("separation_m") if isinstance(r.get("separation_m"), (int, float)) and r["separation_m"] > 0 else LEVEL_M
            target_over = (r["relation"] == "over") == (target == a)
            z_track = zo + sep if target_over else zo - sep
            self.derived[key] = {"platform": min(-5.0, z_track + TRACK_BELOW_PLATFORM_M), "source": r.get("source"), "rel": rid,
                                 "note": f"level derived from the published ordering {a} {r['relation']} {b} at {st['name']} ({r.get('confidence')}) against the {other} tunnel depth there ({zo:.1f} m, {other} route), not a measured depth"}
            new += 1
        log(f"  derived station levels from tunnel orderings (pass 2): {new}")
        return new

    def derive_levels_pass3(self):
        """v3: a station with neither a published nor a derived level whose footprint another line's running tunnel passes through at
        the same level (CCL6 Keppel beside the NEL tunnels): the station takes one tube + clearance BELOW that tunnel, so its box and
        approach tunnels clear it (the other line's depth is the better-founded one here); returns the number of new levels"""
        new = 0
        for key, r in self.routes.items():
            code = r["code"]
            if "Z" not in r:
                continue
            for idx, st in r["sti"]:
                k = (code, norm(st["name"]))
                if not st["ug"] or st.get("pub") or k in self.derived:
                    continue
                sx, sy, z_here = r["X"][idx], r["Y"][idx], r["Z"][idx]
                lines = self.station_lines(st["st"])
                hit = None
                for rt in self.routes.values():
                    if rt["code"] == code or rt["code"] in lines or "Z" not in rt:
                        continue
                    for i in range(len(rt["X"]) - 1):
                        if not rt["UG"][i] or not rt["UG"][i + 1]:
                            continue
                        d, t, _, _ = point_seg(sx, sy, rt["X"][i], rt["Y"][i], rt["X"][i + 1], rt["Y"][i + 1])
                        if d < 40:
                            zo = rt["Z"][i] + (rt["Z"][i + 1] - rt["Z"][i]) * t
                            if abs(zo - z_here) < BORE_DIAM_M + CONFLICT_MARGIN_M and (hit is None or d < hit[0]):
                                hit = (d, zo, rt["code"])
                if hit:
                    d, zo, other = hit
                    z_track = zo - (BORE_DIAM_M + CLEARANCE_M)
                    self.derived[k] = {"platform": min(-5.0, z_track + TRACK_BELOW_PLATFORM_M), "source": None, "rel": "geometry",
                                       "note": f"level derived from the {other} tunnel running through the station footprint at {zo:.1f} m ({d:.0f} m away, "
                                               f"the same level as the {code} default): one tube + {CLEARANCE_M:g} m clearance below it, not a measured depth"}
                    new += 1
        log(f"  derived station levels from tunnels through the footprint (pass 3): {new}")
        return new

    # ---------------------------------------------------------------- v2: published relations — places, kinds, separations
    def _relation_places(self, *texts):
        """stations (open or future) named in a relation's text → [(name, x, y)], longest names first, no name inside another"""
        w = " ".join(t for t in texts if t)                 # original case: name_in tells 'Woodlands-bound' from 'Fort Canning-Bencoolen'
        cands = [(s["name"], s["lon"], s["lat"]) for s in self.stations if s.get("name") and s.get("lon") is not None]
        cands += [(f["name"], f["lon"], f["lat"]) for f in self.future_stations]
        out = []
        for name, lon, lat in sorted(cands, key=lambda c: -len(c[0])):
            nl = name.lower()
            if name_in(name, w) and not any(nl in o[0].lower() for o in out) and not any(o[0] == name for o in out):
                out.append((name, *xy(lon, lat)))
        return out

    @staticmethod
    def _near_places(x, y, places):
        """distance from (x, y) to the named place(s): to the corridor between two places, else to the nearest place"""
        if not places:
            return 0.0
        if len(places) >= 2:
            return min(point_seg(x, y, places[i][1], places[i][2], places[j][1], places[j][2])[0] for i in range(len(places)) for j in range(i + 1, len(places)))
        return min(math.hypot(x - p[1], y - p[2]) for p in places)

    @staticmethod
    def _relation_kind(r, places):
        """stacked | beside | station_levels (two lines at ONE named interchange, basement wording) | tunnel (running tunnels)"""
        rel = r.get("relation")
        if rel in ("stacked", "beside"):
            return rel
        w = (r.get("where") or "").lower()
        if REL_LINE.match(r.get("a", "")) and REL_LINE.match(r.get("b", "")) and len(places) == 1 and not any(k in w for k in TUNNELISH):
            return "station_levels"
        return "tunnel"

    @staticmethod
    def _rel_sep(r):
        """vertical separation to use for a published ordering: the published metres, else basement-level count × LEVEL_M, else one level"""
        s = r.get("separation_m")
        if isinstance(s, (int, float)) and s > 0:
            return float(s), "published"
        la, lb = re.search(r"\d+", str(r.get("a_level") or "")), re.search(r"\d+", str(r.get("b_level") or ""))
        if la and lb and la.group() != lb.group():
            n = abs(int(la.group()) - int(lb.group()))
            return LEVEL_M * n, f"{n} basement level{'s' if n > 1 else ''} × {LEVEL_M:g} m assumed"
        return LEVEL_M, "one level assumed"

    def derive_levels(self):
        """platform levels implied by published vertical orderings at interchanges (depths_research relations over/under of kind
        station_levels): the unknown line is set sep m above/below the published one (sep = published metres, else basement-level
        count × 6 m, else 6 m); a shared "TEL/DTL" figure is the lower platform and the other line sits one level up; when both
        lines are at defaults that already break the ordering, the lower line is pushed down. Marked derived, confidence low,
        never 'published'. Tunnel-clearance relations never set a station level."""
        if getattr(self, "derived_done", False):
            return
        self.derived_done = True
        self.derived = {}
        self._station_wide_owners()
        rels = []
        for ri, r in enumerate(self.research.get("relations", [])):
            if r.get("relation") not in ("over", "under"):
                continue
            a, b = r.get("a", ""), r.get("b", "")
            if a not in MRT_LINES or b not in MRT_LINES:
                continue
            places = self._relation_places(r.get("where"))
            if self._relation_kind(r, places) != "station_levels":
                continue
            name, px, py = places[0]
            rels.append((a, b, r, norm(name), name, f"rel{ri + 1:02d}", px, py))

        def known(code, key):
            pub = self.published_depth(key, code)
            if pub:
                return pub["platform"], False, bool(pub.get("multi_line"))
            d = self.derived.get((code, key))
            return (d["platform"], True, False) if d else (None, None, False)
        lvl = lambda v: (lambda m: int(m.group()) if m else None)(re.search(r"\d+", str(v or "")))

        def target(known_depth, known_level, unk_level, up, r):
            """platform level of the unknown line from the known line's depth: that station's own metres per basement level when
            both basement numbers are published (clamped to one tube + clearance … 8 m/level), else the published separation /
            level count × LEVEL_M / one level"""
            s = 1.0 if up else -1.0
            if known_level and unk_level and known_level != unk_level and known_depth < 0:
                h = min(8.0, max(STACK_GAP_M, abs(known_depth) / known_level))
                z = -h * unk_level
                if (z - known_depth) * s > 0.5:
                    return min(-5.0, z), f"B{unk_level} at {h:.1f} m per level ({known_level} levels span {abs(known_depth):g} m at this station)"
            sep, how = self._rel_sep(r)
            return min(-5.0, known_depth + s * sep), f"{sep:g} m = {how}"
        for _ in range(4):
            changed = False
            for a, b, r, key, name, rid, px, py in rels:
                da, der_a, multi_a = known(a, key)
                db, der_b, multi_b = known(b, key)
                sign = 1.0 if r["relation"] == "over" else -1.0      # over: a shallower (less negative) than b
                la, lb = lvl(r.get("a_level")), lvl(r.get("b_level"))
                mk = lambda z, how: {"platform": z, "source": r.get("source"), "rel": rid,
                                     "note": f"level derived from the published ordering {a} {r['relation']} {b} at {name} ({r.get('confidence')}; {how}), not a measured depth"}
                if da is not None and db is None:
                    self.derived[(b, key)] = mk(*target(da, la, lb, sign < 0, r))        # b sits above a when a is 'under' b
                    changed = True
                elif db is not None and da is None:
                    self.derived[(a, key)] = mk(*target(db, lb, la, sign > 0, r))
                    changed = True
                elif da is not None and db is not None and (da - db) * sign < 0.5 and (der_a or der_b):
                    if der_a:
                        self.derived[(a, key)] = mk(*target(db, lb, la, sign > 0, r))
                    else:
                        self.derived[(b, key)] = mk(*target(da, la, lb, sign < 0, r))
                    changed = True
                elif da is not None and db is not None and abs(da - db) < 0.5 and multi_a and multi_b:
                    upper = a if sign > 0 else b                       # one figure for both lines: it is the lower platform
                    sep, how = self._rel_sep(r)
                    self.multi_line_upper.add((upper, key))
                    d = mk(min(-5.0, da + sep), f"{sep:g} m = {how}")
                    d["note"] += "; the single published figure for both lines is taken as the lower platform"
                    self.derived[(upper, key)] = d
                    changed = True
            if not changed:
                break
        # both lines at defaults: the published ordering still fixes who sits lower (metres assumed) when the defaults break it or
        # leave less than one level (tube + clearance) between the two lines
        for a, b, r, key, name, rid, px, py in rels:
            if known(a, key)[0] is not None or known(b, key)[0] is not None:
                continue
            sep, sep_how = self._rel_sep(r)
            sign = 1.0 if r["relation"] == "over" else -1.0
            za, zb = self.local_default(a, px, py) + TRACK_BELOW_PLATFORM_M, self.local_default(b, px, py) + TRACK_BELOW_PLATFORM_M
            if (za - zb) * sign >= sep - 0.1:
                continue
            lower, upper_z = (b, za) if sign > 0 else (a, zb)
            self.derived[(lower, key)] = {"platform": min(-5.0, upper_z - sep), "source": r.get("source"), "rel": rid,
                                          "note": f"level derived from the published ordering {a} {r['relation']} {b} at {name} ({r.get('confidence')}; {sep:g} m = {sep_how}) against the other line's default depth, not a measured depth"}
        # a figure published for the whole station (no line named) at a multi-line station: the owner line carries it, the other
        # line(s) sit one level above (owner has stacked platforms) or below (a later line built under the first)
        n_sw = 0
        for key, (owner, others, reason) in self.station_wide_owner.items():
            st = self.station_by_norm.get(key)
            pub = self.published_depth(st["name"], owner) if st else None
            if not pub:
                continue
            above = bool(self.stacked.get((owner, key)))
            for code in others:
                if (code, key) in self.derived or self.published_depth(st["name"], code) or not self.station_ug(st, code):
                    continue
                z = pub["platform"] + (LEVEL_M if above else -LEVEL_M)
                self.derived[(code, key)] = {"platform": min(-5.0, z), "source": (pub.get("sources") or [None])[0], "rel": "station figure",
                                             "note": f"level derived from the station-wide published figure {pub['platform']:g} m at {st['name']}, which is taken as the {owner} level ({reason}); "
                                                     f"{code} drawn one level ({LEVEL_M:g} m) {'above (the ' + owner + ' has stacked platforms there)' if above else 'below (the later line passes under the first)'} — not a measured depth"}
                n_sw += 1
        log(f"  derived station levels from published orderings: {len(self.derived)} (station-wide figures: {n_sw})")

    def _station_wide_owners(self):
        """stations with ≥ 2 underground MRT lines and a figure that names no line: which line the figure describes.  The NSL/EWL
        cross-platform pair (City Hall, Raffles Place: both lines on both levels) shares it; otherwise the one line with stacked
        platforms there, else the line that opened first (the station was built for it; later lines pass under)"""
        rows = [(r.get("name"), r.get("line")) for r in self.research.get("stations", []) if isinstance(r.get("depth_m"), (int, float))]
        rows += [(k, (v or {}).get("line")) for k, v in self.depths.items() if isinstance(v, dict) and isinstance(v.get("depth_m"), (int, float))]
        for name, line in rows:
            if line:
                continue
            key = norm(name)
            st = self.station_by_norm.get(key)
            if not st or key in self.station_wide_owner:
                continue
            ug = [c for c in self.station_lines(st) if c in MRT_LINES and self.station_ug(st, c)]
            if len(ug) < 2:
                continue
            if "NSL" in ug and "EWL" in ug and self.stacked.get(("NSL", key)) and self.stacked.get(("EWL", key)):
                continue                                      # cross-platform pair: one figure describes both lines
            stacked = [c for c in ug if self.stacked.get((c, key))]
            if len(stacked) == 1:
                owner, reason = stacked[0], "the line with stacked platforms at this station"
            else:
                owner = min(ug, key=lambda c: (LINE_OPENED.get(c, 2100), self.local_default(c, *xy(st["lon"], st["lat"]))))
                reason = f"the first line built here ({LINE_OPENED.get(owner, '?')})"
            self.station_wide_owner[key] = (owner, [c for c in ug if c != owner], reason)
        if self.station_wide_owner:
            log("  station-wide figures assigned: " + ", ".join(f"{k} → {v[0]}" for k, v in self.station_wide_owner.items()))

    def assign_depths(self):
        self.derive_levels()
        for key, r in self.routes.items():
            code = r["code"]
            # published mid-section depths need a vertex of their own
            for k in range(len(r["sti"]) - 1):
                if self.section_control(code, r["sti"][k][1]["name"], r["sti"][k + 1][1]["name"]):
                    self._insert_vertex(r, (r["S"][r["sti"][k][0]] + r["S"][r["sti"][k + 1][0]]) / 2)
            X, Y, META, S, STI = r["X"], r["Y"], r["META"], r["S"], r["sti"]
            n = len(X)
            UG = [bool(m.get("ug")) for m in META]
            base = [self.local_default(code, X[i], Y[i]) if UG[i] else (META[i].get("elev") or 0.0) for i in range(n)]
            Z = list(base)
            PUB = []           # per station: published (or derived) dict or None
            for idx, st in STI:
                pub = self.published_depth(st["name"], code) if st["ug"] else None
                if pub is None and st["ug"] and (code, norm(st["name"])) in self.derived:
                    d = self.derived[(code, norm(st["name"]))]
                    pub = {"z": d["platform"] - TRACK_BELOW_PLATFORM_M, "platform": d["platform"], "z_lower": None, "conf": "low", "measure": "derived",
                           "sources": [d["source"]] if d.get("source") else [], "note": d["note"], "line_specific": True, "derived": True}
                PUB.append(pub)
                if pub:
                    Z[idx] = pub["z"]
                    st["pub"] = pub
                else:
                    st["pub"] = None
            # interpolate inside each inter-station section, run by run (a portal inside a section ends the run)
            SRC = ["default" if UG[i] else "surface" for i in range(n)]
            for k in range(len(STI) - 1):
                i0, i1 = STI[k][0], STI[k + 1][0]
                d0, d1 = PUB[k]["z"] if PUB[k] else None, PUB[k + 1]["z"] if PUB[k + 1] else None
                ctrl = self.section_control(code, STI[k][1]["name"], STI[k + 1][1]["name"])
                i = i0
                while i <= i1:
                    if not UG[i]:
                        i += 1
                        continue
                    q0 = i
                    while i + 1 <= i1 and UG[i + 1]:
                        i += 1
                    q1 = i
                    i += 1
                    dA = d0 if q0 == i0 else None
                    dB = d1 if q1 == i1 else None
                    if dA is None and dB is None and ctrl is None:
                        continue
                    L = max(1.0, S[q1] - S[q0])
                    for j in range(q0, q1 + 1):
                        t = (S[j] - S[q0]) / L
                        a = dA if dA is not None else base[j]
                        b = dB if dB is not None else base[j]
                        if ctrl is not None and q0 == i0 and q1 == i1:
                            zc = float(ctrl["depth_m"])
                            z = (a + (zc - a) * (t / 0.5)) if t < 0.5 else (zc + (b - zc) * ((t - 0.5) / 0.5))
                            SRC[j] = "published-section"
                        else:
                            z = a + (b - a) * t
                            SRC[j] = "interpolated" if (dA is not None or dB is not None) else "default"
                        Z[j] = z
            for k, (idx, st) in enumerate(STI):
                if PUB[k]:
                    SRC[idx] = "published"
            # ramps: the 150 m before a portal (above-ground side) ease from the surface level down to the tunnel depth
            for i in range(1, n):
                if UG[i] == UG[i - 1]:
                    continue
                if UG[i]:            # entering the ground at i: ramp over the above-ground vertices before i
                    sp, zt = S[i], Z[i]
                    j = i - 1
                    while j >= 0 and not UG[j] and sp - S[j] <= RAMP_M:
                        Z[j] = zt + (base[j] - zt) * smooth((sp - S[j]) / RAMP_M)
                        SRC[j] = "ramp"
                        j -= 1
                else:                # leaving the ground at i: ramp over the above-ground vertices from i on
                    sp, zt = S[i - 1], Z[i - 1]
                    j = i
                    while j < n and not UG[j] and S[j] - sp <= RAMP_M:
                        Z[j] = zt + (base[j] - zt) * smooth((S[j] - sp) / RAMP_M)
                        SRC[j] = "ramp"
                        j += 1
            r["Z"], r["UG"], r["SRC"], r["PUB"], r["base"] = Z, UG, SRC, PUB, base

    # ================================================================ 3. rail tunnel + station structures, profiles
    def emit_rail(self):
        covered = SegGrid(100.0)          # route segments, to find official underground segments the routes do not use
        for key, r in self.routes.items():
            self._emit_route(r, covered)
        self._emit_stations()
        self.compute_future_levels()
        self._emit_future_stations()
        self._emit_orphans(covered)       # after the stations: off-route segments anchor their depths on the station levels

    def _ramp_points(self, r, s_from, s_to, z_at_portal):
        """points along the route between chainages (exclusive portal end) with eased depth, in increasing chainage order"""
        X, Y, S, base = r["X"], r["Y"], r["S"], r["base"]
        pts = []
        lo, hi = min(s_from, s_to), max(s_from, s_to)
        portal = s_to

        def at(s):
            j = max(1, min(len(S) - 1, next((k for k in range(1, len(S)) if S[k] >= s), len(S) - 1)))
            t = 0 if S[j] == S[j - 1] else (s - S[j - 1]) / (S[j] - S[j - 1])
            return (X[j - 1] + (X[j] - X[j - 1]) * t, Y[j - 1] + (Y[j] - Y[j - 1]) * t)
        ease = lambda s: min(0.0, z_at_portal * (1 - smooth(abs(s - portal) / RAMP_M)))
        x, y = at(s_from)
        pts.append((x, y, ease(s_from)))
        for j in range(len(S)):
            if lo < S[j] < hi:
                pts.append((X[j], Y[j], ease(S[j])))
        if s_from > s_to:
            pts.reverse()
        return pts

    def _emit_route(self, r, covered):
        code, key = r["code"], r["key"]
        X, Y, Z, S, UG, SRC, STI, META = r["X"], r["Y"], r["Z"], r["S"], r["UG"], r["SRC"], r["sti"], r["META"]
        n = len(X)
        for i in range(n - 1):
            covered.add(0, X[i], Y[i], X[i + 1], Y[i + 1], 0, 0)
        tunnels = 0
        for k in range(len(STI) - 1):
            (i0, A), (i1, B) = STI[k], STI[k + 1]
            i = i0
            run = 0
            while i <= i1:
                if not UG[i]:
                    i += 1
                    continue
                q0 = i
                while i + 1 <= i1 and UG[i + 1]:
                    i += 1
                q1 = i
                i += 1
                if S[q1] - S[q0] < 20 and not (q0 == i0 and q1 == i1):
                    continue
                run += 1
                pts = [(X[j], Y[j], Z[j]) for j in range(q0, q1 + 1)]
                ramps = []
                if q0 > i0:                                   # portal at the start → ramp before q0
                    pts = self._ramp_points(r, max(S[i0], S[q0] - RAMP_M), S[q0], Z[q0]) + pts
                    ramps.append("start")
                if q1 < i1:                                   # portal at the end → ramp after q1
                    pts = pts + self._ramp_points(r, min(S[i1], S[q1] + RAMP_M), S[q1], Z[q1])
                    ramps.append("end")
                pubA, pubB = (A.get("pub") if q0 == i0 else None), (B.get("pub") if q1 == i1 else None)
                realA, realB = (pubA and not pubA.get("derived")), (pubB and not pubB.get("derived"))
                srcs = {SRC[j] for j in range(q0, q1 + 1)}
                if "published-section" in srcs:
                    depth_source, conf = "published", "medium"
                elif realA and realB:
                    depth_source, conf = "interpolated", "high" if CONF_RANK.get(pubA["conf"], 1) >= 2 and CONF_RANK.get(pubB["conf"], 1) >= 2 else "medium"
                elif realA or realB:
                    depth_source, conf = "interpolated", "medium"
                elif pubA or pubB:
                    depth_source, conf = "default", "low"            # only a level derived from a published ordering
                else:
                    depth_source, conf = "default", "low"
                ctrl = self.section_control(code, A["name"], B["name"])
                stA, stB = self.stacked.get((code, norm(A["name"]))), self.stacked.get((code, norm(B["name"])))
                fA, fB = (1.0 if (stA and q0 == i0) else 0.0), (1.0 if (stB and q1 == i1) else 0.0)
                gapA = (pubA["z"] - pubA["z_lower"]) if (pubA and pubA.get("z_lower") is not None) else STACK_GAP_M
                gapB = (pubB["z"] - pubB["z_lower"]) if (pubB and pubB.get("z_lower") is not None) else STACK_GAP_M
                shared_codes = Counter(tuple(META[j].get("codes") or [code]) for j in range(q0, q1 + 1) if len(META[j].get("codes") or []) > 1)
                shared_with = sorted({c for cs in shared_codes for c in cs if c != code})
                stacked_pair = shared_with == ["EWL" if code == "NSL" else "NSL"] and code in ("NSL", "EWL")
                opened = max([v for v in (A["st"].get("opened"), B["st"].get("opened")) if isinstance(v, int)], default=None)
                status = "open" if A["st"].get("status") == "open" and B["st"].get("status") == "open" else "construction"
                sources = ["mp2025"] + sorted({u for p in (pubA, pubB) if p for u in p["sources"]})
                if ctrl:
                    sources.append(ctrl["source"])
                name_run = f" ({run})" if run > 1 else ""
                base_id = f"rail:{code}:{slug(A['name'])}-{slug(B['name'])}" + (f":{run}" if run > 1 else "")
                notes = [f"Official MP2025 plan alignment; depth {depth_source}"]
                notes.append(f"{A['name']}: " + (f"{pubA['platform']} m {pubA['measure']} ({pubA['conf']})" if pubA else ("line default" if A["ug"] else "portal / surface")))
                notes.append(f"{B['name']}: " + (f"{pubB['platform']} m {pubB['measure']} ({pubB['conf']})" if pubB else ("line default" if B["ug"] else "portal / surface")))
                if ctrl:
                    notes.append(f"mid-section depth {ctrl['depth_m']} m from research: {(ctrl.get('match') or {}).get('name')} — {ctrl.get('note') or ''}".strip(" —"))
                if ramps:
                    notes.append(f"includes a {int(RAMP_M)} m approach ramp at the {' and '.join(ramps)} (schematic)")
                for p_, nm in ((pubA, A["name"]), (pubB, B["name"])):
                    if p_ and p_.get("derived"):
                        notes.append(f"{nm}: {p_['note']}")
                if shared_with and not stacked_pair:
                    notes.append(f"shares the MP2025 alignment with {', '.join(shared_with)}: drawn {SHARED_SHIFT_M:.0f} m apart (schematic; the real arrangement is not published)")
                if stacked_pair:
                    notes.append("City Hall–Raffles Place: two stacked double-track tunnels, each level carries one NSL and one EWL track (published); drawn with each line's bores stacked")
                if (stA and q0 == i0) or (stB and q1 == i1):
                    notes.append("stacked bores (published): " + " · ".join(f"{x['name']}" for x, f in ((A, fA), (B, fB)) if f > 0))
                for bore_i, bore in enumerate(("up", "down")):
                    sign = 1.0 if bore_i == 0 else -1.0
                    coords = []
                    nP = len(pts)
                    for j in range(nP):
                        x, y, z = pts[j]
                        # direction (bisector of neighbouring segments)
                        xp, yp = pts[max(0, j - 1)][:2]
                        xn, yn = pts[min(nP - 1, j + 1)][:2]
                        dx, dy = xn - xp, yn - yp
                        L = math.hypot(dx, dy) or 1.0
                        nx, ny = -dy / L, dx / L
                        t = 0.0 if nP < 2 else j / (nP - 1)
                        f = fA + (fB - fA) * t
                        gap = gapA + (gapB - gapA) * t
                        shift = 0.0
                        if shared_with:
                            cs = ["EWL", "NSL"] if stacked_pair else sorted(set(shared_with) | {code})
                            idx = cs.index(code)
                            if stacked_pair:
                                f, gap = 1.0, STACK_GAP_M
                                shift = (idx - 0.5) * 6.0
                            else:
                                shift = (idx - (len(cs) - 1) / 2) * SHARED_SHIFT_M
                        lat_off = sign * BORE_OFFSET_M * (1 - f) + shift
                        zz = z if bore == "up" else z - f * gap
                        lon, lat = ll(x + nx * lat_off, y + ny * lat_off)
                        coords.append((lon, lat, min(0.0, zz)))
                    self.add(id=f"{base_id}:{'a' if bore == 'up' else 'b'}", kind="rail_tunnel", name=f"{LINE_NAMES.get(code, code)} tunnel · {A['name']} – {B['name']}{name_run} · bore {bore}",
                             operator=OPERATORS.get(code), line=code, bore=bore, status=status, opened=opened, geometry="line", coords=coords,
                             diameter_m=BORE_DIAM_M, depth_source=depth_source, confidence=conf, approx=True, sources=sources, notes="; ".join(notes),
                             route=r["key"], chainage_m=[r1(S[q0]), r1(S[q1])], stations=[A["name"], B["name"]])
                    tunnels += 1
        log(f"  {key:8s} tunnels {tunnels:3d}")

    def emit_profiles(self):
        """profiles.json: per route, samples every 50 m over the FULL alignment (depth read off the drawn upper bore where a tunnel of
        the route covers the chainage — so clearance adjustments show — else the route depth) + station levels"""
        by_route = defaultdict(list)
        for st in self.structures:
            if st.get("route") and st["kind"] == "rail_tunnel" and st.get("bore") == "up":
                P = [xy(c[0], c[1]) for c in st["coords"]]
                by_route[st["route"]].append((st["chainage_m"][0] - RAMP_M - 1, st["chainage_m"][1] + RAMP_M + 1, P, [c[2] for c in st["coords"]]))
        for key, r in self.routes.items():
            self._emit_profile(r, by_route.get(key, []))

    def _emit_profile(self, r, tubes):
        code, key = r["code"], r["key"]
        X, Y, Z, S, UG, SRC, STI, META = r["X"], r["Y"], r["Z"], r["S"], r["UG"], r["SRC"], r["sti"], r["META"]
        n = len(X)

        def tube_z(s_, x, y):
            best = None
            for (c0, c1, P, zs) in tubes:
                if not (c0 <= s_ <= c1):
                    continue
                for i in range(len(P) - 1):
                    d, t, _, _ = point_seg(x, y, P[i][0], P[i][1], P[i + 1][0], P[i + 1][1])
                    if d < 30 and (best is None or d < best[0]):
                        best = (d, zs[i] + (zs[i + 1] - zs[i]) * t)
            return best[1] if best else None
        samples = []
        s = 0.0
        j = 1
        while s <= S[-1] + 1e-6 and n > 1:
            while j < n - 1 and S[j] < s:
                j += 1
            t = 0 if S[j] == S[j - 1] else (s - S[j - 1]) / (S[j] - S[j - 1])
            t = max(0.0, min(1.0, t))
            x, y, z = X[j - 1] + (X[j] - X[j - 1]) * t, Y[j - 1] + (Y[j] - Y[j - 1]) * t, Z[j - 1] + (Z[j] - Z[j - 1]) * t
            ug = UG[j] if t > 0.5 else UG[j - 1]
            if ug:
                tz = tube_z(s, x, y)
                if tz is not None:
                    z = tz
            gl = "underground" if ug else ("elevated" if (META[j].get("elev") or 0) > 0 else "at_grade")
            lon, lat = ll(x, y)
            samples.append([r1(s), r1(z), r6(lon), r6(lat), gl])
            s += 50.0
        stations = []
        for idx, st in STI:
            pub = st.get("pub")
            if st["ug"]:
                d, src = (pub["platform"], "derived" if pub.get("derived") else "published") if pub else (self.local_default(code, X[idx], Y[idx]) + TRACK_BELOW_PLATFORM_M, "default")
            else:
                d, src = ((META[idx].get("elev") or 0.0), "surface")
            stations.append({"name": st["name"], "chainage_m": r1(S[idx]), "depth_m": r1(d), "depth_source": src,
                             "ground_level": "underground" if st["ug"] else ("elevated" if (META[idx].get("elev") or 0) > 0 else "at_grade"),
                             "confidence": pub["conf"] if pub else None, "stacked": bool(self.stacked.get((code, norm(st["name"]))))})
        # extra stations of this line not in the hand list (shell / future stations on the alignment)
        for s2 in self.stations:
            if code not in self.station_lines(s2) or any(norm(st["name"]) == norm(s2["name"]) for _, st in STI):
                continue
            sx, sy = xy(s2["lon"], s2["lat"])
            best = None
            for i in range(n - 1):
                d, t, fx, fy = point_seg(sx, sy, X[i], Y[i], X[i + 1], Y[i + 1])
                if d < 250 and (best is None or d < best[0]):
                    best = (d, S[i] + (S[i + 1] - S[i]) * t, Z[i] + (Z[i + 1] - Z[i]) * t, i if t < 0.5 else i + 1)
            if best:
                ug2 = UG[best[3]] if code in MRT_LINES else False
                src2 = SRC[best[3]] if ug2 else "surface"
                stations.append({"name": s2["name"], "chainage_m": r1(best[1]), "depth_m": r1(best[2] + TRACK_BELOW_PLATFORM_M) if ug2 else r1(best[2]),
                                 "depth_source": src2 if src2 in ("interpolated", "default", "surface") else "interpolated",
                                 "ground_level": "underground" if ug2 else ("elevated" if (META[best[3]].get("elev") or 0) > 0 else "at_grade"),
                                 "confidence": "low", "stacked": False, "status": s2.get("status"),
                                 "note": "not in the service list: level read off the route at this chainage"})
        stations.sort(key=lambda d: d["chainage_m"])
        self.profiles[key] = {"line": code, "name": LINE_NAMES.get(code, code) + (f" · {key.split('-', 1)[1]}" if "-" in key else ""),
                              "colour": LINE_COLOURS.get(code, "#888"), "length_m": r1(S[-1]), "stations": stations, "samples": samples,
                              "gaps_bridged": r["gaps"], "missing_stations": r["missing"], "depth_z": "negative = metres below local ground; positive = viaduct height",
                              "samples_note": "underground samples read the drawn upper bore (clearance adjustments included); others the plan alignment"}

    # ================================================================ 9a. clearance pass (v3): no two structures through each other
    @staticmethod
    def _radius(s):
        if s.get("diameter_m"):
            return s["diameter_m"] / 2
        if s.get("height_m"):
            return s["height_m"] / 2
        return RADIUS_DEFAULT.get(s["kind"], 2.0)

    @staticmethod
    def _rank(s):
        """who gives way: the weaker-founded depth moves (a station box or a published figure never does)"""
        if s["kind"] == "rail_station":
            return 100
        if s["depth_source"] == "published" or s.get("research_depth"):
            return 50
        if s["depth_source"] == "interpolated":
            return 40 + (5 if s.get("route") else 0)
        if s["depth_source"] == "default" and (s.get("level_basis") == "derived" or s.get("anchors")):
            return 20 + (5 if s.get("route") else 0)
        if s["depth_source"] == "osm_layer":
            return 15
        return 10 + (5 if s.get("route") else 0)

    @staticmethod
    def _age(s):
        """year the structure opened / opens: the younger one was built around the older one, so it gives way on a tie"""
        if isinstance(s.get("opened"), int):
            return s["opened"]
        if s.get("line") in LINE_OPENED:
            return LINE_OPENED[s["line"]]
        return {"open": 2000, "construction": 2028, "planned": 2035}.get(s.get("status"), 2030)

    @staticmethod
    def _poly(s):
        P = [xy(c[0], c[1]) for c in s["coords"]]
        S = [0.0]
        for i in range(1, len(P)):
            S.append(S[-1] + dist(P[i - 1], P[i]))
        return P, S

    @staticmethod
    def _proj(P, S, x, y):
        """(plan distance, chainage, depth-interpolation index+t) of the point nearest (x, y) on the polyline"""
        best = None
        for i in range(len(P) - 1):
            d, t, _, _ = point_seg(x, y, P[i][0], P[i][1], P[i + 1][0], P[i + 1][1])
            if best is None or d < best[0]:
                best = (d, S[i] + t * (S[i + 1] - S[i]), i, t)
        return best

    @staticmethod
    def _z_at(s, S, zs):
        if s <= S[0]:
            return zs[0]
        if s >= S[-1]:
            return zs[-1]
        for i in range(1, len(S)):
            if S[i] >= s:
                t = 0 if S[i] == S[i - 1] else (s - S[i - 1]) / (S[i] - S[i - 1])
                return zs[i - 1] + (zs[i] - zs[i - 1]) * t
        return zs[-1]

    def _reshape(self, st, weight, inserts, offset):
        """offset the depths of structure st by offset × weight(own chainage); add vertices at the own chainages `inserts` so the
        eased shape shows; plan geometry unchanged"""
        C = [list(c) for c in st["coords"]]
        P, S = self._poly(st)
        for s_ins in sorted(set(inserts)):
            if s_ins <= 0.5 or s_ins >= S[-1] - 0.5:
                continue
            j = next(k for k in range(1, len(S)) if S[k] >= s_ins)
            if S[j] - s_ins < 1.0 or s_ins - S[j - 1] < 1.0:
                continue
            t = (s_ins - S[j - 1]) / (S[j] - S[j - 1])
            x, y = P[j - 1][0] + (P[j][0] - P[j - 1][0]) * t, P[j - 1][1] + (P[j][1] - P[j - 1][1]) * t
            lon, lat = ll(x, y)
            C.insert(j, [r6(lon), r6(lat), C[j - 1][2] + (C[j][2] - C[j - 1][2]) * t])
            P.insert(j, (x, y))
            S.insert(j, s_ins)
        for k in range(len(C)):
            w = weight(S[k])
            C[k][2] = r1(min(0.0, C[k][2] + offset * w)) if w > 0 else r1(C[k][2])
        st["coords"] = C

    def _neighbour(self, st, end_pt, exclude):
        """the structure of the same kind and line whose polyline starts or ends within 3 m of end_pt: (structure, 'start'|'end')"""
        for o in self.structures:
            if o is st or o["id"] in exclude or o["kind"] != st["kind"] or o.get("line") != st.get("line") or o["geometry"] != "line" or o.get("route"):
                continue
            a, b = xy(o["coords"][0][0], o["coords"][0][1]), xy(o["coords"][-1][0], o["coords"][-1][1])
            if math.hypot(a[0] - end_pt[0], a[1] - end_pt[1]) < 3:
                return o, "start"
            if math.hypot(b[0] - end_pt[0], b[1] - end_pt[1]) < 3:
                return o, "end"
        return None, None

    def _dip(self, st, s0, s1, offset, blend0, blend1, chain=True):
        """ease st's depth by `offset` over the core chainage [s0, s1], fading out over blend0 / blend1 either side; the fade spills
        into the connected neighbour piece of a cut-up alignment (reserved-site parts) so adjacent pieces stay continuous"""
        P, S = self._poly(st)
        L = S[-1]

        def w_of(s):
            if s0 <= s <= s1:
                return 1.0
            if s < s0:
                return 1 - smooth((s0 - s) / blend0) if blend0 > 0 else 0.0
            return 1 - smooth((s - s1) / blend1) if blend1 > 0 else 0.0
        marks = [s0 - blend0, s0 - blend0 / 2, s0, s1, s1 + blend1 / 2, s1 + blend1]
        self._reshape(st, w_of, [m for m in marks if 0 < m < L], offset)
        if not chain or st.get("route"):
            return
        for side in ("start", "end"):
            spill = (s0 - blend0 < 0) if side == "start" else (s1 + blend1 > L)
            if not spill:
                continue
            end_pt = P[0] if side == "start" else P[-1]
            nb, at = self._neighbour(st, end_pt, {st["id"]})
            if not nb:
                continue
            Pn, Sn = self._poly(nb)
            Ln = Sn[-1]
            # map the neighbour's own chainage onto st's chainage axis
            if side == "start":
                to_own = (lambda sn: -sn) if at == "start" else (lambda sn: -(Ln - sn))
                from_own = (lambda s: -s) if at == "start" else (lambda s: Ln + s)
            else:
                to_own = (lambda sn: L + sn) if at == "start" else (lambda sn: L + (Ln - sn))
                from_own = (lambda s: s - L) if at == "start" else (lambda s: Ln - (s - L))
            ins = [from_own(m) for m in marks if (m < 0 if side == "start" else m > L)]
            self._reshape(nb, lambda sn: w_of(to_own(sn)), [i for i in ins if 0 < i < Ln], offset)
            nb.setdefault("depth_adjustments", []).append({"continues": st["id"], "offset_m": r1(offset), "note": "fade of a neighbour piece's clearance adjustment"})

    def _conflict(self, c, A, B):
        """does the pair's geometry at this crossing put one structure through the other?  → (conflict?, rA, rB)"""
        za, zb = c["depth_a"], c["depth_b"]
        if A["kind"] == "rail_station" or B["kind"] == "rail_station":
            T, zt, zs = (B, zb, za) if A["kind"] == "rail_station" else (A, za, zb)
            r = self._radius(T)
            bottom, top = zs - TRACK_BELOW_PLATFORM_M, zs - TRACK_BELOW_PLATFORM_M + STATION_BOX["height_m"]
            close = zt + r > bottom - CONFLICT_MARGIN_M and zt - r < top + CONFLICT_MARGIN_M
            return close, (None if A["kind"] == "rail_station" else r), (None if B["kind"] == "rail_station" else r)
        rA, rB = self._radius(A), self._radius(B)
        close = abs(za - zb) < rA + rB + CONFLICT_MARGIN_M
        if c["type"] == "parallel":
            close = close and (c.get("min_plan_gap_m") or 0) < rA + rB
        return close, rA, rB

    def clearance_pass(self):
        """F1 / F4: for every computed crossing or parallel run whose envelopes overlap (axis gap < rA + rB + 0.5 m; parallels also
        closer in plan than rA + rB) or whose drawn order contradicts a matched published relation, the weaker-founded member gives
        way locally.  A published figure or a station box never moves; the lower rank moves (default < osm_layer < derived <
        interpolated < published), ties go to the younger structure (built around the older one), then to the deeper one; when the
        preferred member is pinned at a station the other member is tried.  Direction: a matched relation decides (and its
        separation_m, else 1 m clearance); otherwise the smaller move wins (the drawn order is kept), a neighbouring adjustment of
        the same structure is followed (no zig-zags), and a roof is never lifted within 2 m of the ground.  The move is a local dip /
        hump easing back over 100 m either side; within 120 m of a station of the same line only moves ≤ 2 m are allowed and the
        last 15 m never move, so boxes keep meeting their tunnels; twin bores move together; cut-up alignments carry the fade into
        the neighbouring piece.  Everything moved is recorded in depth_adjustments on the structure and in the manifest."""
        S = self.structures
        idx = {s["id"]: i for i, s in enumerate(S)}
        boxes = defaultdict(list)
        for s in S:
            if s["kind"] == "rail_station" and s.get("line"):
                C = s["coords"]
                boxes[s["line"]].append((xy(sum(p[0] for p in C) / len(C), sum(p[1] for p in C) / len(C)), s["name"]))
        st = self.clearance
        st["rounds"] += 1
        st["pairs_checked"], st["unresolved"], conflicts = 0, [], 0           # per round: the last round's figures are the residue
        moved = 0
        for c in self.crossings:
            A, B = S[idx[c["a"]]], S[idx[c["b"]]]
            kinds = {A["kind"], B["kind"]}
            if not kinds <= (MOVABLE_KINDS | {"rail_station"}) or A.get("klass") != "major" or B.get("klass") != "major":
                continue
            if A["kind"] == "rail_station" and B["kind"] == "rail_station":
                continue
            if "rail_station" in kinds:
                box, tube = (A, B) if A["kind"] == "rail_station" else (B, A)
                Cb = box["coords"]
                bx, by = xy(sum(p[0] for p in Cb) / len(Cb), sum(p[1] for p in Cb) / len(Cb))
                if tube["kind"] in ("rail_tunnel", "future_rail") and \
                        any(math.hypot(*(p - q for p, q in zip(xy(e[0], e[1]), (bx, by)))) < TERMINUS_M for e in (tube["coords"][0], tube["coords"][-1])):
                    continue                                  # a rail tunnel ending at this station (terminus, lead): not a conflict
            st["pairs_checked"] += 1
            conflict, rA, rB = self._conflict(c, A, B)
            pub = c.get("published") or {}
            rel = pub.get("relation") if pub.get("relation") in ("a over b", "a under b") else None
            disagree = bool(rel) and pub.get("agrees_with_model") is False
            if not conflict and not disagree:
                continue
            conflicts += 1
            if "rail_station" in kinds:
                cands = [tube] if self._rank(tube) < 50 else []
                blocked = "a published tunnel depth meets a station box: neither can move"
            else:
                order = sorted((A, B), key=lambda s: (self._rank(s), -self._age(s), c["depth_a"] if s is A else c["depth_b"]))
                cands = [s for s in order if self._rank(s) < 50]
                blocked = "both depths published: left as published"
            outcome = None
            for mover in cands:
                outcome = self._resolve(c, A, B, mover, B if mover is A else A, rA, rB, rel, pub, boxes, idx)
                if outcome[0] in ("moved", "already"):
                    break
                blocked = outcome[1]
            if outcome and outcome[0] == "moved":
                moved += 1
            elif outcome and outcome[0] == "already":
                st["already_clear"] += 1
            else:
                st["unresolved"].append({"lon": c["lon"], "lat": c["lat"], "a": A["id"], "b": B["id"], "type": c["type"], "reason": blocked, "separation_m": c["separation_m"]})
        if st["rounds"] == 1:
            st["conflicts_first_round"] = conflicts
        st["conflicts_last_round"] = conflicts
        log(f"  clearance round {st['rounds']}: pairs {st['pairs_checked']} · conflicts {conflicts} · moves so far {len(st['moves'])} · already clear {st['already_clear']} · left as drawn {len(st['unresolved'])}")
        return moved

    def _resolve(self, c, A, B, mover, fixed, rA, rB, rel, pub, boxes, idx):
        """try to move `mover` clear of `fixed` at crossing c → ("moved", record) | ("already", None) | ("blocked", reason)"""
        if mover["geometry"] != "line" or len(mover["coords"]) < 2:
            return "blocked", "mover is not a polyline"
        mover_is_a = mover is A
        r_m = rA if mover_is_a else rB
        r_f = rB if mover_is_a else rA
        clear, reason, forced = CLEARANCE_M, "clearance", None
        if rel:
            forced = (rel == "a over b") == mover_is_a          # True: the mover must end up on top
            sep = pub.get("separation_m")
            if isinstance(sep, (int, float)) and sep > 0:
                clear = float(sep)
            reason = f"{pub['id']}: {rel}"
        box_fixed = fixed["kind"] == "rail_station"

        def target(z_fixed, above):
            if box_fixed:
                bottom = z_fixed - TRACK_BELOW_PLATFORM_M
                return (bottom + STATION_BOX["height_m"] + r_m + clear) if above else (bottom - r_m - clear)
            return z_fixed + (r_f + r_m + clear) * (1 if above else -1)
        Pm, Sm = self._poly(mover)
        zm = [q[2] for q in mover["coords"]]
        pts = c.get("_samples") or [(*xy(c["lon"], c["lat"]), c["depth_a"], c["depth_b"])]
        rows = []                                               # (chainage, current z of the mover, z of the fixed structure)
        for (x, y, za, zb) in pts:
            pr = self._proj(Pm, Sm, x, y)
            if pr is None or pr[0] > 60:
                continue
            rows.append((pr[1], self._z_at(pr[1], Sm, zm), zb if mover_is_a else za))
        if not rows:
            return "blocked", "crossing point not on the mover's polyline"
        if box_fixed:                                           # the core spans the whole footprint, not just the ring crossing point
            zf = rows[0][2]
            ext = [pr[1] for pr in (self._proj(Pm, Sm, *xy(q[0], q[1])) for q in fixed["coords"]) if pr and pr[0] < 100]
            if ext:
                lo, hi = max(0.0, min(ext)), min(Sm[-1], max(ext))
                rows = [(s, self._z_at(s, Sm, zm), zf) for s in (lo, (lo + hi) / 2, hi)] + rows
        need_over = max(target(zf, True) - zc for _, zc, zf in rows)
        need_under = min(target(zf, False) - zc for _, zc, zf in rows)
        if need_over <= 0.05 or need_under >= -0.05:
            return "already", None                              # an earlier move (sibling bore, neighbouring crossing) cleared it
        core_top = max(zc for _, zc, _ in rows)
        over_ok = core_top + need_over + r_m <= -ROOF_MIN_M
        if forced is not None:
            if forced and not over_ok:
                return "blocked", f"{reason}: putting {mover['id']} over {fixed['id']} would bring its roof within {ROOF_MIN_M:g} m of the ground"
            above = forced
        else:
            s_mid = (min(r[0] for r in rows) + max(r[0] for r in rows)) / 2
            near = [a for a in mover.get("depth_adjustments") or () if a.get("s_m") is not None and abs(a["s_m"] - s_mid) < COHERENCE_M]
            coh = near[-1]["direction"] == "over" if near else None
            if coh is not None and (over_ok or not coh) and abs(need_over if coh else need_under) <= abs(need_under if coh else need_over) + 3.0:
                above = coh                                     # follow the neighbouring adjustment unless that costs > 3 m more
                reason += " (same way as the neighbouring adjustment)"
            elif not over_ok:
                above = False
            elif abs(need_over) != abs(need_under):
                above = need_over < abs(need_under)             # the smaller move: the drawn order is kept
            else:
                above = NATURAL_ORDER.get(mover["kind"], 1) > NATURAL_ORDER.get(fixed["kind"], 1)
        offset = need_over if above else need_under
        s0, s1 = min(r[0] for r in rows), max(r[0] for r in rows)
        Lm = Sm[-1]
        pin = None
        for (bx, by), nm in boxes.get(mover.get("line"), ()):
            pr = self._proj(Pm, Sm, bx, by)
            if pr and pr[0] < 200 and (s0 - STATION_PIN_M) <= pr[1] <= (s1 + STATION_PIN_M):
                pin = nm
                break
        if mover.get("route") and (s0 < STATION_PIN_M or Lm - s1 < STATION_PIN_M):
            pin = pin or "the tunnel end"
        if pin and (abs(offset) > 2.0 or s0 < 30 or Lm - s1 < 30):
            return "blocked", f"within {STATION_PIN_M:g} m of {pin} ({mover['line']}): station levels are not adjusted and a {abs(offset):.1f} m move is more than the 2 m allowed there"
        grade = MAX_GRADE.get(mover["kind"], 0.2)
        blend = max(DIP_LEN_M, abs(offset) / grade)             # long enough for the gradient limit
        if pin or mover.get("route"):
            b0, b1 = max(0.0, min(blend, s0 - 15)), max(0.0, min(blend, Lm - s1 - 15))
            if abs(offset) > 2.0 and min(b0, b1) * grade < abs(offset) - 0.05:      # small moves may bend sharper (schematic)
                return "blocked", (f"a {abs(offset):.1f} m move {'up' if above else 'down'} would need a {abs(offset) / max(1.0, min(b0, b1)) * 100:.1f} % gradient before "
                                   f"{pin or 'the tunnel end'} ({mover['line']}): more than the {grade * 100:g} % allowed")
        else:
            b0 = b1 = blend
        if pin:
            reason += " (small move inside the station zone)"
        self._dip(mover, s0, s1, offset, b0, b1)
        rec = {"lon": c["lon"], "lat": c["lat"], "against": fixed["id"], "type": c["type"], "offset_m": r1(offset), "span_m": r1(s1 - s0),
               "s_m": r1((s0 + s1) / 2), "reason": reason, "direction": "over" if above else "under"}
        mover.setdefault("depth_adjustments", []).append(rec)
        if "depth adjusted locally" not in (mover.get("notes") or ""):
            mover["notes"] = (mover.get("notes") or "") + "; depth adjusted locally where the drawn envelope met another structure (see depth_adjustments): schematic clearance, not a survey"
        self.clearance["moves"].append({"mover": mover["id"], **rec})
        if mover.get("route") and mover["id"][-2:] in (":a", ":b"):            # the twin bore of a route tunnel moves with it
            sib_id = mover["id"][:-2] + (":b" if mover["id"].endswith(":a") else ":a")
            sib = self.structures[idx[sib_id]] if sib_id in idx else None
            if sib is not None and sib.get("bore") != mover.get("bore"):
                Ps, Ss = self._poly(sib)
                pr0, pr1 = self._proj(Ps, Ss, *self._pt_at(Pm, Sm, s0)), self._proj(Ps, Ss, *self._pt_at(Pm, Sm, s1))
                if pr0 and pr1:
                    self._dip(sib, min(pr0[1], pr1[1]), max(pr0[1], pr1[1]), offset, b0, b1)
                    sib.setdefault("depth_adjustments", []).append({**rec, "s_m": r1((pr0[1] + pr1[1]) / 2), "with": mover["id"], "note": "twin bore moved with its pair"})
        return "moved", rec

    @staticmethod
    def _pt_at(P, S, s):
        if s <= S[0]:
            return P[0]
        if s >= S[-1]:
            return P[-1]
        for i in range(1, len(S)):
            if S[i] >= s:
                t = 0 if S[i] == S[i - 1] else (s - S[i - 1]) / (S[i] - S[i - 1])
                return (P[i - 1][0] + (P[i][0] - P[i - 1][0]) * t, P[i - 1][1] + (P[i][1] - P[i - 1][1]) * t)
        return P[-1]

    def mark_adjusted(self):
        """crossings whose structures carry a clearance adjustment within 150 m → adjusted: true"""
        S = {s["id"]: s for s in self.structures}
        n = 0
        for c in self.crossings:
            px, py = xy(c["lon"], c["lat"])
            hit = False
            for sid in (c["a"], c["b"]):
                for adj in S[sid].get("depth_adjustments") or ():
                    if "lon" in adj and math.hypot(*(a - b for a, b in zip(xy(adj["lon"], adj["lat"]), (px, py)))) < 150:
                        hit = True
            if hit:
                c["adjusted"] = True
                n += 1
        return n

    def mark_unresolved(self):
        """crossings the clearance pass left as drawn (structures_manifest clearance.unresolved) → clearance_unresolved: true +
        clearance_note (the reason); a pair still closer than CONFLICT_MARGIN_M also loses known_order: its drawn gap is an artefact"""
        n = 0
        for u in self.clearance.get("unresolved", []):
            ux, uy = xy(u["lon"], u["lat"])
            best = None
            for c in self.crossings:
                if {c["a"], c["b"]} != {u["a"], u["b"]}:
                    continue
                d = math.hypot(*(p - q for p, q in zip(xy(c["lon"], c["lat"]), (ux, uy))))
                if d < 5.0 and (best is None or d < best[0]):
                    best = (d, c)
            if best is None:
                continue
            c = best[1]
            c["clearance_unresolved"] = True
            c["clearance_note"] = u["reason"]
            if c["separation_m"] < CONFLICT_MARGIN_M:
                c["known_order"], c["order_basis"] = False, "clearance unresolved: the envelopes overlap and neither structure could move — the drawn gap is not an order"
            n += 1
        return n

    def _emit_orphans(self, covered):
        """official UNDERGROUND segments the routes did not use (depot leads, second alignments) → single-bore default-depth structures"""
        count = 0
        for f in self.lines_json["features"]:
            p = f["properties"]
            if str(p.get("ground_level", "")).upper() != "UNDERGROUND":
                continue
            codes = p.get("line_codes") or [p.get("line_code")]
            for j, part in enumerate(parts_of(f["geometry"])):
                P = [xy(*c[:2]) for c in part]
                # sample every 25 m and test coverage within 40 m of any route
                total, hit = 0, 0
                for i in range(len(P) - 1):
                    L = dist(P[i], P[i + 1])
                    steps = max(1, int(L // 25))
                    for k in range(steps + 1):
                        t = k / steps
                        x, y = P[i][0] + (P[i + 1][0] - P[i][0]) * t, P[i][1] + (P[i + 1][1] - P[i][1]) * t
                        total += 1
                        near = covered.near(x, y, 40)
                        if any(point_seg(x, y, *covered.segs[q][1:5])[0] <= 40 for q in near):
                            hit += 1
                if total == 0 or hit / total >= 0.7:
                    continue
                code = codes[0]
                length = sum(dist(P[i], P[i + 1]) for i in range(len(P) - 1))
                if length < 60:
                    continue
                item = self._nearest_rail_item(P, 500.0, 0.5)
                depot = self._nearest_depot(P, 600.0)
                mid = P[len(P) // 2]
                if depot:
                    code = depot.get("line") or code
                    z = depot["depth"]
                    self.add(id=f"rail:{code}:{p.get('id')}_{j}:single", kind="rail_tunnel", name=f"Depot lead · {depot['name']} ({LINE_NAMES.get(code, code)} label)",
                             operator=OPERATORS.get(code), line=code, bore="single", status="open", geometry="line", coords=[(*ll(x, y), z) for x, y in P], diameter_m=BORE_DIAM_M,
                             depth_source="default", confidence="low", approx=True, sources=["mp2025"] + depot["sources"],
                             notes=f"MP2025 underground segment within 600 m of {depot['name']} and off every listed service: drawn as its access tunnel at the depot's depth ({z} m, research range) — identity inferred, not published",
                             official_layer="rail_line")
                elif item:
                    code = item.get("line_code") or code
                    status = status_of(item.get("status"))
                    z = float(item["depth_m"]) if isinstance(item.get("depth_m"), (int, float)) and item["depth_m"] < 0 else self.local_default(code, *mid)
                    self.inherit_count[item["id"]] += 1
                    res = self.research_by_known.get(item["id"])
                    notes = f"MP2025 rail-line layer segment (labelled {codes[0]} by the rail ETL) matched to R2 item {item['id']}: {item.get('name')} — {(item.get('notes') or '')[:200]}"
                    sources = ["mp2025"] + list(item.get("sources") or [])
                    nominal = is_nominal(item, res)
                    depth_source = "published" if (CONF_RANK.get(item.get("confidence"), 1) >= 2 and not nominal) else "default"
                    if nominal:
                        notes += "; nominal figure: no source states this depth"
                    conf, extra = item.get("confidence", "medium"), {}
                    if res:
                        R = self._research_overrides(f"rail:{code}:{p.get('id')}_{j}:single", item, res, z, depth_source, conf, None, False, whole=False)
                        z, depth_source, conf, extra = R["depth"], R["depth_source"], R["confidence"], R["extra"]
                        notes += f"; research: {(res.get('match') or {}).get('name')}" + ("; " + "; ".join(R["notes"]) if R["notes"] else "")
                        sources += R["sources"]
                        if R["research_depth"]:
                            extra["research_depth"] = True
                    prof = self._item_profile(item, z)
                    coords, hits, src = self._inherit_profile(P, prof, code, z)
                    if coords:
                        depth_source = src
                        notes += "; " + self._anchor_note(hits)
                        extra["anchors"] = [h[3] for h in hits]
                    else:
                        coords = [(*ll(x, y), z) for x, y in P]
                    extra.update(self._nominal_flag(nominal, depth_source))
                    self.add(id=f"{'future' if status != 'open' else 'rail'}:{code}:{p.get('id')}_{j}:single", kind="future_rail" if status != "open" else "rail_tunnel",
                             name=f"{LINE_NAMES.get(code, code)} · {item.get('name')}", operator=item.get("operator"), line=code, bore="single", status=status,
                             opened=item.get("opened") if isinstance(item.get("opened"), int) else None, geometry="line", coords=coords, diameter_m=BORE_DIAM_M,
                             depth_source=depth_source, confidence=conf, approx=True,
                             sources=sources, notes=notes, status_detail=item.get("status"), official_layer="rail_line", inherited_from=item["id"], **extra)
                else:
                    z = self.local_default(code if code in MRT_LINES else "DTL", *mid)
                    self.add(id=f"rail:{code}:{p.get('id')}_{j}:single", kind="rail_tunnel", name=f"Unidentified MP2025 rail tunnel segment ({code} label, {p.get('id')})",
                             operator=None, line=code if code in MRT_LINES else None, bore="single", status="construction", geometry="line", coords=[(*ll(x, y), z) for x, y in P], diameter_m=BORE_DIAM_M,
                             depth_source="default", confidence="low", approx=True, sources=["mp2025"],
                             notes=f"MP2025 rail-line layer segment off every listed service and near no research item (labelled {code} by the rail ETL): a line under construction, a depot lead or a siding — identity unverified; drawn as one bore at the {code} default depth",
                             official_layer="rail_line")
                    self.notes.append(f"unidentified official underground segment {p.get('id')}_{j} ({code} label, {length:.0f} m) near {ll(*mid)}")
                count += 1
        log(f"  orphan official underground segments: {count}")

    def _nearest_rail_item(self, P, maxd, frac):
        """known.json rail_tunnel item (any line) whose polyline runs within maxd of ≥ frac of the points P"""
        best, bestf = None, frac
        for it in self.known:
            if it.get("kind") != "rail_tunnel" or len(it.get("coords") or []) < 2:
                continue
            Q = [xy(*c) for c in it["coords"]]
            hits = sum(1 for (x, y) in P if min(point_seg(x, y, Q[i][0], Q[i][1], Q[i + 1][0], Q[i + 1][1])[0] for i in range(len(Q) - 1)) <= maxd)
            if hits / len(P) >= bestf:
                best, bestf = it, hits / len(P)
        return best

    def _nearest_depot(self, P, maxd):
        mid = P[len(P) // 2]
        for d in getattr(self, "depots", []):
            if math.hypot(d["x"] - mid[0], d["y"] - mid[1]) <= maxd:
                return d
        return None

    def emit_depots(self):
        """underground depots from the OSM building footprints (bld tiles) + research depth facts"""
        self.depots = []
        names = load("bld/names.json") or []
        want = {"Kim Chuan Depot": {"line": "CCL", "serves": "CCL + DTL"}, "Tai Seng Facility Building": {"line": "DTL", "serves": "DTL"}}
        research = {(r.get("match") or {}).get("name"): r for r in self.research.get("structures", []) if r.get("kind") == "rail_depot"}
        for row in names:
            name = row[0] if isinstance(row, list) and row else ""
            key = next((k for k in want if k in name), None)
            if not key or any(d["key"] == key for d in self.depots):
                continue
            tile = load(f"bld/{row[3]}.json")
            if not tile:
                continue
            b = next((b for b in tile.get("b", []) if b.get("i") == row[4]), None)
            if not b or not b.get("p"):
                continue
            o = tile["o"]
            ring = [(o[0] + b["p"][0][k] / 1e6, o[1] + b["p"][0][k + 1] / 1e6) for k in range(0, len(b["p"][0]), 2)]
            res = research.get(key)
            if res and isinstance(res.get("depth_m"), (int, float)):
                depth, stated = float(res["depth_m"]), True
            elif res and res.get("depth_range_m"):
                depth, stated = round(sum(res["depth_range_m"]) / 2, 1), False          # the middle of a range: nominal, range on the card
            else:
                depth, stated = -20.0, False
            sources = ["osm"] + ([res["source"]] if res and res.get("source") else [])
            notes = f"underground depot footprint from OpenStreetMap ({row[4]}); serves {want[key]['serves']}"
            if res:
                notes += f"; research depth {res.get('depth_m')} m" + (f" (range {res['depth_range_m'][0]} to {res['depth_range_m'][1]} m)" if res.get("depth_range_m") else "") + f" ({res.get('confidence')}): {res.get('note') or ''}"
            if not stated:
                notes += "; nominal figure: " + ("drawn at the middle of the published range" if res and res.get("depth_range_m") else "no published depth, −20 m assumed")
            s = self.add(id=f"depot:{slug(key)}", kind="rail_depot", name=name, line=want[key]["line"], status="open", geometry="polygon",
                         coords=[(x, y, depth) for x, y in ring], width_m=(res or {}).get("width_m"), height_m=(res or {}).get("height_m"),
                         depth_source="published" if (stated and CONF_RANK.get(res.get("confidence"), 1) >= 2) else "default", confidence=(res or {}).get("confidence", "low"),
                         approx=True, sources=sources, notes=notes, length_m=(res or {}).get("length_m"), interchange=[want[key]["line"]],
                         **({"levels": res["levels"]} if res and res.get("levels") else {}), **({"depth_range_m": res["depth_range_m"]} if res and res.get("depth_range_m") else {}),
                         **self._nominal_flag(not stated, "default"))
            if res:
                self.research_overrides.append({"structure": s["id"], "known": None, "research": key, "changed": {}, "depth_m": depth, "depth_source": s["depth_source"], "confidence": s["confidence"],
                                                "set": [k for k in ("depth_m", "depth_range_m", "length_m", "width_m", "height_m", "levels") if res.get(k) is not None]})
            cx, cy = xy(row[1], row[2])
            self.depots.append({"key": key, "name": name, "x": cx, "y": cy, "depth": depth, "line": want[key]["line"], "sources": sources, "id": s["id"]})
        log(f"  depots from building footprints: {[d['name'] for d in self.depots]}")

    def _emit_stations(self):
        on_route = {}                     # (code, station norm) → (track z, route key) for every station of the service lists
        for key, r in self.routes.items():
            for idx, st in r["sti"]:
                on_route[(r["code"], norm(st["name"]))] = (r["Z"][idx], key)
        for s in self.stations:
            lines = self.station_lines(s)
            if not lines or not s.get("polygon"):
                continue
            ring = parts_of(s["polygon"])
            ring = ring[0] if ring else None
            for code in lines:
                if not self.station_ug(s, code):
                    continue
                key = (code, norm(s["name"]))
                pub = self.published_depth(s["name"], code)
                derived = None if pub else self.derived.get(key)
                read_off, extra = None, {}
                if pub:
                    depth, src, conf = pub["platform"], "published", pub["conf"]
                elif derived:
                    depth, src, conf = derived["platform"], "default", "low"
                elif key in on_route:
                    depth, src, conf = on_route[key][0] + TRACK_BELOW_PLATFORM_M, "default", "low"       # the route's default at the station
                else:
                    read_off = self._route_depth_at(code, *xy(s["lon"], s["lat"]))
                    if read_off and read_off[5]:
                        # a station not in the service list (not yet open): its level is read off the tunnel passing by, so box and tube agree
                        depth = read_off[1] + TRACK_BELOW_PLATFORM_M
                        src = "interpolated" if read_off[2] in ("interpolated", "published-section") else "default"
                        conf = "low"
                        extra = {"level_basis": "derived", "derived_from": f"route {read_off[3]} at {read_off[4]:.0f} m"}
                    else:
                        read_off = None
                        depth, src, conf = self.local_default(code, *xy(s["lon"], s["lat"])) + TRACK_BELOW_PLATFORM_M, "default", "low"
                if key in on_route:
                    self.station_anchor_z[key] = on_route[key][0]
                elif read_off:
                    self.station_anchor_z[key] = read_off[1]
                self.station_tally["derived" if (derived or read_off) else src] += 1
                stacked = self.stacked.get(key)
                notes = [f"platform level {src}" + (f" ({pub['measure']} figure, {pub['conf']})" if pub else ("" if (derived or read_off) else " (line default; no published figure)"))]
                if pub and pub.get("note"):
                    notes.append(pub["note"])
                if derived:
                    notes.append(derived["note"])
                if read_off:
                    notes.append(f"not in the service list (not yet open): level read off the {code} tunnel passing {read_off[0]:.0f} m away "
                                 f"(track {read_off[1]:.1f} m, {read_off[2]}) + {TRACK_BELOW_PLATFORM_M:g} m, so box and tunnel agree — derived, not published")
                if pub and pub.get("z_lower") is not None:
                    notes.append(f"second published level {r1(pub['z_lower'] + TRACK_BELOW_PLATFORM_M)} m (stacked platforms)")
                if stacked:
                    notes.append("stacked platforms (published)")
                if len(lines) > 1:
                    notes.append("interchange: one box per line, depths per line")
                notes.append(f"box hints {STATION_BOX['width_m']:.0f} × {STATION_BOX['length_m']:.0f} × {STATION_BOX['height_m']:.0f} m (width × length × height, not measured); footprint = MP2025 station polygon")
                coords, geometry = self._ring_coords(ring, depth, s["lon"], s["lat"])
                codes = [c for c in (s.get("codes") or []) if CODE_PREFIX.get(re.sub(r"\d.*$", "", c)) == code]
                st = self.add(id=f"station:{code}:{slug(s['name'])}", kind="rail_station", name=f"{s['name']} station · {LINE_NAMES.get(code, code)}" + (f" ({'/'.join(codes)})" if codes else ""),
                              operator=OPERATORS.get(code), line=code, status="open" if s.get("status") == "open" else "construction", opened=s.get("opened") if isinstance(s.get("opened"), int) else None,
                              geometry=geometry, coords=coords, width_m=STATION_BOX["width_m"], height_m=STATION_BOX["height_m"], depth_source=src, confidence=conf,
                              approx=True, sources=["mp2025"] + (pub["sources"] if pub else ([derived["source"]] if derived and derived.get("source") else [])) + self.station_sources(s),
                              notes="; ".join(notes), length_m=STATION_BOX["length_m"], stacked=bool(stacked), interchange=lines, **extra)
                if derived:
                    st["level_basis"], st["derived_from"] = "derived", derived.get("rel")
                self.station_box[key] = st
        log(f"  stations: {dict(self.station_tally)}")

    def _route_depth_at(self, code, x, y, maxd=ANCHOR_RADIUS_M):
        """(plan distance, track z, depth source, route key, chainage, underground?) of the nearest route of this line within maxd"""
        best = None
        for key, r in self.routes.items():
            if r["code"] != code or "Z" not in r:
                continue
            X, Y, Z, S, SRC, UG = r["X"], r["Y"], r["Z"], r["S"], r["SRC"], r["UG"]
            for i in range(len(X) - 1):
                d, t, _, _ = point_seg(x, y, X[i], Y[i], X[i + 1], Y[i + 1])
                if d < maxd and (best is None or d < best[0]):
                    j = i if t < 0.5 else i + 1
                    best = (d, Z[i] + (Z[i + 1] - Z[i]) * t, SRC[j], key, S[i] + (S[i + 1] - S[i]) * t, bool(UG[j]))
        return best

    # ---------------------------------------------------------------- v3: station levels anchor the tunnels that are not route-built
    def compute_future_levels(self):
        """platform levels of stations not yet open: underground MP2025 reserved-site footprints (rail/future.json: TEL5, DTL3e, CRL) and
        the CRL platforms under existing stations (CR/CP codes in the official layer, or a research CRL depth).  Decided once, before any
        future tunnel is drawn, so tunnel anchors and station boxes share one level: a figure published for THAT line (a station-wide
        figure such as Bright Hill −20 belongs to the open TEL platforms), else a level derived from a published ordering, else the line
        default near that point"""
        research_lines = defaultdict(set)
        for r in self.research.get("stations", []):
            for c in str(r.get("line") or "").split("/"):
                if c in MRT_LINES or c == "CRL":
                    research_lines[norm(r.get("name"))].add(c)
        self.future_levels = []
        for f in self.future_stations:
            codes = ({f["code"]} | research_lines.get(norm(f["name"]), set())) - {None}
            p = f["props"]
            for code in sorted(codes):
                self.future_levels.append(self._future_level(f["name"], code, f["ring"], f["lon"], f["lat"], status_of(p.get("status")),
                                                             [p.get("local_code")] if code == f["code"] and p.get("local_code") else [], sorted(codes),
                                                             stage=p.get("stage"), target=p.get("target_year")))
        for s in self.stations:
            if not s.get("name") or s.get("lon") is None:
                continue
            cr = [c for c in (s.get("codes") or []) if re.match(r"^(CR|CP)\d", c)]
            if not cr and "CRL" not in research_lines.get(norm(s["name"]), ()):
                continue
            ring = parts_of(s["polygon"]) if s.get("polygon") else []
            lines = self.station_lines(s)
            self.future_levels.append(self._future_level(s["name"], "CRL", ring[0] if ring else None, s["lon"], s["lat"], "construction", cr,
                                                         lines + (["CRL"] if "CRL" not in lines else []), existing=True))

    def _future_level(self, name, code, ring, lon, lat, status, codes, interchange, stage=None, target=None, existing=False):
        pub = self.published_depth(name, code, line_only=existing)       # new platforms at an open station: only that line's own figure
        x, y = xy(lon, lat)
        derived = None if pub else self.derived.get((code, norm(name)))
        if pub:
            depth, src, conf, basis = pub["platform"], "published", pub["conf"], "published"
        elif derived:
            depth, src, conf, basis = derived["platform"], "default", "low", "derived"
        else:
            depth, src, conf, basis = self.local_default(code, x, y) + TRACK_BELOW_PLATFORM_M, "default", "low", "default"
        return {"name": name, "code": code, "ring": ring, "lon": lon, "lat": lat, "x": x, "y": y, "platform": depth, "src": src, "conf": conf,
                "basis": basis, "pub": pub, "derived": derived, "status": status, "codes": codes, "interchange": interchange, "stage": stage,
                "target": target, "existing": existing}

    def _line_anchors(self, code):
        """every station level of a line as a tunnel anchor (x, y, track z, basis, name): boxes of open stations plus the levels of
        stations not yet open"""
        out = []
        for (c, key), st in self.station_box.items():
            if c != code or st.get("future"):
                continue
            C = st["coords"]
            cx, cy = xy(sum(p[0] for p in C) / len(C), sum(p[1] for p in C) / len(C))
            basis = "published" if st["depth_source"] == "published" else ("derived" if st.get("level_basis") == "derived" else "default")
            out.append((cx, cy, C[0][2] - TRACK_BELOW_PLATFORM_M, basis, st["name"].split(" station")[0]))
        for L in self.future_levels:
            if L["code"] == code:
                out.append((L["x"], L["y"], L["platform"] - TRACK_BELOW_PLATFORM_M, L["basis"], L["name"]))
        return out

    @staticmethod
    def _anchored_profile(P, z0, anchors, control=None, radius=ANCHOR_RADIUS_M):
        """depth along a polyline from the station anchors within `radius` of it: linear between anchors (track = platform − 1.5 m),
        easing to the item depth z0 over ANCHOR_BLEND_M beyond the first / last anchor; `control` (the published deepest point of the
        stretch) is honoured midway between the outer anchors when it is ≥ 5 m deeper than both.  Returns (chainages, depth-at-chainage
        function, anchors used as (chainage, z, basis, name))"""
        n = len(P)
        S = [0.0] * n
        for i in range(1, n):
            S[i] = S[i - 1] + dist(P[i - 1], P[i])
        rank = {"published": 3, "derived": 2, "default": 1}
        hits = []
        for (ax, ay, az, basis, name) in anchors:
            best = None
            for i in range(n - 1):
                d, t, _, _ = point_seg(ax, ay, P[i][0], P[i][1], P[i + 1][0], P[i + 1][1])
                if d <= radius and (best is None or d < best[0]):
                    best = (d, S[i] + t * (S[i + 1] - S[i]))
            if best is None:                               # a schematic polyline's end stands for the station it is drawn towards
                for s_end, pt in ((0.0, P[0]), (S[-1], P[-1])):
                    d = math.hypot(ax - pt[0], ay - pt[1])
                    if d <= ANCHOR_END_RADIUS_M and (best is None or d < best[0]):
                        best = (d, s_end)
            if best:
                hits.append((best[1], float(az), basis, name))
        hits.sort()
        merged = []
        for h in hits:                                    # two anchors within 60 m along the line: the better-founded one stands
            if merged and abs(merged[-1][0] - h[0]) < 60:
                if rank.get(h[2], 0) > rank.get(merged[-1][2], 0):
                    merged[-1] = h
                continue
            merged.append(h)
        hits = merged
        if hits and control is not None and len(hits) >= 2 and control <= min(hits[0][1], hits[-1][1]) - 5:
            hits.append(((hits[0][0] + hits[-1][0]) / 2, float(control), "published", "deepest point of the stretch (published)"))
            hits.sort()
        if not hits:
            return S, (lambda s: z0), []

        def at(s):
            if s <= hits[0][0]:
                return hits[0][1] + (z0 - hits[0][1]) * smooth((hits[0][0] - s) / ANCHOR_BLEND_M)
            if s >= hits[-1][0]:
                return hits[-1][1] + (z0 - hits[-1][1]) * smooth((s - hits[-1][0]) / ANCHOR_BLEND_M)
            for k in range(len(hits) - 1):
                if hits[k][0] <= s <= hits[k + 1][0]:
                    L = max(1.0, hits[k + 1][0] - hits[k][0])
                    return hits[k][1] + (hits[k + 1][1] - hits[k][1]) * (s - hits[k][0]) / L
            return z0
        return S, at, hits

    def _item_profile(self, it, z0):
        """anchored depth profile of a known rail item along its own polyline (cached): every structure that inherits the item samples
        it, so the schematic line and the official pieces of one alignment share one profile"""
        pid = it["id"]
        if pid in self.item_profiles:
            return self.item_profiles[pid]
        P = [xy(*c) for c in it["coords"]]
        prof = None
        if len(P) >= 2:
            code = it.get("line_code")
            control = z0 if re.search(r"as deep as|deepest|up to \d|reach(?:es|ing)?\s+~?\d", it.get("notes") or "", re.I) else None
            S, at, hits = self._anchored_profile(P, z0, self._line_anchors(code) if code else [], control)
            prof = {"P": P, "S": S, "at": at, "hits": hits, "z0": z0, "id": pid}
        self.item_profiles[pid] = prof
        return prof

    @staticmethod
    def _profile_depth(prof, x, y, maxd=1000.0):
        """profile depth at the point of the item polyline nearest (x, y); the item depth when the polyline is further than maxd"""
        P, S = prof["P"], prof["S"]
        best = None
        for i in range(len(P) - 1):
            d, t, _, _ = point_seg(x, y, P[i][0], P[i][1], P[i + 1][0], P[i + 1][1])
            if best is None or d < best[0]:
                best = (d, S[i] + t * (S[i + 1] - S[i]))
        return prof["at"](best[1]) if best and best[0] <= maxd else prof["z0"]

    def _profile_coords(self, P, zfun, step=50.0, tol=0.25):
        """polyline → [(lon, lat, z)] with z = zfun(x, y, chainage), sampled every `step` m along each segment and keeping (besides every
        original vertex) only the samples where the depth profile bends by more than tol — plan geometry unchanged"""
        out = []
        last = len(P) - 2
        s0 = 0.0
        for i in range(len(P) - 1):
            (x0, y0), (x1, y1) = P[i], P[i + 1]
            L = dist(P[i], P[i + 1])
            n = max(1, int(L // step))
            pts = [(x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n) for k in range(n + 1)]
            zs = [zfun(x, y, s0 + L * k / n) for (x, y), k in zip(pts, range(n + 1))]
            keep = self._dp_keep([L * k / n for k in range(n + 1)], zs, tol)
            for k in (keep if i == last else keep[:-1]):
                out.append((*ll(*pts[k]), zs[k]))
            s0 += L
        return out

    def _inherit_profile(self, P, prof, code, z0):
        """depths for an official piece (reserved-site part or off-route segment) that inherits a known item: the piece's own station
        anchors (within ANCHOR_RADIUS_M of it) rule between themselves; beyond them the depth eases over ANCHOR_BLEND_M into the item's
        anchored profile sampled at the nearest point of the item polyline (so the schematic line and its official pieces agree), or
        into the item figure when there is no profile.  Returns (coords, anchors used, depth_source or None)"""
        S, at_own, own = self._anchored_profile(P, z0, self._line_anchors(code) if code else [])
        proj = (lambda x, y: self._profile_depth(prof, x, y)) if prof else (lambda x, y: z0)

        def z(x, y, s):
            if not own:
                return proj(x, y)
            if own[0][0] <= s <= own[-1][0]:
                return at_own(s)
            edge = own[0] if s < own[0][0] else own[-1]
            w = smooth(abs(s - edge[0]) / ANCHOR_BLEND_M)
            return edge[1] * (1 - w) + proj(x, y) * w
        hits = list(own) + [h for h in (prof["hits"] if prof else []) if h[3] not in {o[3] for o in own}]
        if not hits:
            return None, [], None
        return self._profile_coords(P, z), hits, ("interpolated" if any(h[2] == "published" for h in hits) else "default")

    @staticmethod
    def _dp_keep(s, z, tol):
        keep, stack = {0, len(s) - 1}, [(0, len(s) - 1)]
        while stack:
            a, b = stack.pop()
            if b - a < 2:
                continue
            worst, wd = None, tol
            for k in range(a + 1, b):
                zl = z[a] + (z[b] - z[a]) * (s[k] - s[a]) / max(1e-9, s[b] - s[a])
                if abs(z[k] - zl) > wd:
                    worst, wd = k, abs(z[k] - zl)
            if worst is not None:
                keep.add(worst)
                stack += [(a, worst), (worst, b)]
        return sorted(keep)

    @staticmethod
    def _anchored_source(prof, fallback):
        """a profile through a published anchor (or a published deepest point) is interpolated; through default / derived levels only it
        stays a default; with no anchor the item's own source stands"""
        if not prof or not prof["hits"]:
            return fallback
        return "interpolated" if any(h[2] == "published" for h in prof["hits"]) else "default"

    @staticmethod
    def _anchor_note(hits):
        return "depth profile anchored on station levels: " + ", ".join(f"{h[3]} {h[1]:g} m ({h[2]})" for h in hits) + \
               " — track = platform − 1.5 m, linear between anchors, easing into the line's profile / item figure beyond the last one (schematic, not a survey)"

    @staticmethod
    def _ring_coords(ring, depth, lon, lat):
        """station footprint → ≤ 41 closed polygon vertices at `depth`, else a point"""
        if ring and len(ring) >= 4:
            step = max(1, len(ring) // 40)
            pts = list(ring[::step])
            if pts[0][:2] != pts[-1][:2]:
                pts.append(pts[0])
            return [(c[0], c[1], depth) for c in pts], "polygon"
        return [(lon, lat, depth)], "point"

    def _emit_future_stations(self):
        """stations not yet open (v2) → rail_station boxes with status construction / planned and `future: true`, at the levels of
        compute_future_levels (the same levels anchor the future tunnels, so box and tube agree)"""
        for L in self.future_levels:
            self._future_station_box(L)
        log(f"  future / under-construction station boxes: {dict(self.future_tally)}")

    def _future_station_box(self, L):
        name, code, ring, lon, lat, status, codes, interchange = L["name"], L["code"], L["ring"], L["lon"], L["lat"], L["status"], L["codes"], L["interchange"]
        stage, target, existing, pub, derived, depth, src, conf = L["stage"], L["target"], L["existing"], L["pub"], L["derived"], L["platform"], L["src"], L["conf"]
        self.future_tally["derived" if derived else src] += 1
        label = "under construction" if status == "construction" else status
        notes = [f"{LINE_NAMES.get(code, code)} platforms {label}; platform level {src}" + (f" ({pub['measure']} figure, {pub['conf']})" if pub else ("" if derived else " (line default near this point; no published figure)"))]
        if pub and pub.get("note"):
            notes.append(pub["note"])
        if derived:
            notes.append(derived["note"])
        if existing:
            notes.append("new platforms under an existing station: footprint = the existing MP2025 station polygon, not the new box")
        elif stage or target:
            notes.append(f"MP2025 reserved-site footprint; {LINE_NAMES.get(code, code)} {stage or ''}, target {target or 'not stated'}".replace("  ", " "))
        notes.append(f"box hints {STATION_BOX['width_m']:.0f} × {STATION_BOX['length_m']:.0f} × {STATION_BOX['height_m']:.0f} m (width × length × height, not measured)")
        coords, geometry = self._ring_coords(ring, depth, lon, lat)
        st = self.add(id=f"station:{code}:{slug(name)}", kind="rail_station", name=f"{name} station · {LINE_NAMES.get(code, code)}" + (f" ({'/'.join(codes)})" if codes else ""),
                      operator=OPERATORS.get(code), line=code, status=status, geometry=geometry, coords=coords, width_m=STATION_BOX["width_m"],
                      height_m=STATION_BOX["height_m"], depth_source=src, confidence=conf, approx=True,
                      sources=["mp2025"] + (pub["sources"] if pub else ([derived["source"]] if derived and derived.get("source") else [])),
                      notes="; ".join(notes), length_m=STATION_BOX["length_m"], stacked=False, interchange=interchange, future=True)
        if derived:
            st["level_basis"], st["derived_from"] = "derived", derived.get("rel")
        self.station_box[(code, norm(name))] = st
        return st

    # ================================================================ 4. known.json items (+ research facts)
    def emit_known(self):
        research_by_known = self.research_by_known
        rail_structs = [s for s in self.structures if s["kind"] == "rail_tunnel"]
        for it in self.known:
            kind0 = it.get("kind")
            coords = it.get("coords") or []
            if not coords:
                continue
            if kind0 == "rail_tunnel":
                self._known_rail(it, rail_structs)
                continue
            if kind0 == "road_tunnel":
                continue                                     # handled with the OSM road tunnels (merge or keep)
            depth = float(it.get("depth_m") or 0)
            surface = depth >= 0
            if kind0 in ("substation", "power_plant", "reservoir", "water_plant", "gas_terminal"):
                if surface:
                    kind = "other"
                elif kind0 == "substation" and ("shaft" in (it.get("name", "") + it.get("notes", "")).lower()):
                    kind = "shaft"
                else:
                    kind = "other"
            elif kind0 == "cavern" and ("depot" in it.get("name", "").lower() or it["id"].startswith("rail_")):
                kind = "rail_depot"
            else:
                kind = KNOWN_KIND_MAP.get(kind0, "other")
                if surface and kind in ("sewer_tunnel", "water_tunnel", "gas"):
                    kind = "other"
            res = research_by_known.get(it["id"])
            notes = [it.get("notes") or ""]
            if surface:
                notes.insert(0, f"Surface facility ({kind0.replace('_', ' ')}); drawn at ground level")
            sources = list(it.get("sources") or [])
            diameter, width, height, extra = it.get("diameter_m"), None, None, {}
            conf = it.get("confidence", "medium")
            nominal = is_nominal(it, res)
            depth_source = "published" if (not surface and CONF_RANK.get(conf, 1) >= 2 and not nominal) else "default"
            if nominal and not surface:
                notes.append("nominal figure: no source states this depth (R2 placeholder)")
            if res:
                self.merged["research_facts"].append(f"{it['id']} ← {(res.get('match') or {}).get('name')}")
                R = self._research_overrides(f"known:{it['id']}", it, res, depth, depth_source, conf, diameter, surface)
                depth, depth_source, conf, diameter = R["depth"], R["depth_source"], R["confidence"], R["diameter_m"]
                width, height, extra = R["width_m"], R["height_m"], R["extra"]
                notes += R["notes"]
                sources += R["sources"]
                if R["research_depth"]:
                    extra["research_depth"] = True
            geometry = "point" if len(coords) == 1 else "line"
            self.add(id=f"known:{it['id']}", kind=kind, name=it.get("name"), operator=it.get("operator"), line=it.get("line_code"),
                     status=status_of(it.get("status")), opened=it.get("opened") if isinstance(it.get("opened"), int) else None, geometry=geometry,
                     coords=[(c[0], c[1], depth) for c in coords], diameter_m=diameter, width_m=width, height_m=height, depth_source=depth_source,
                     confidence=conf, approx=bool(it.get("approx", True)), sources=sources, notes="; ".join(x for x in notes if x),
                     status_detail=it.get("status"), surface=surface or None, sub=kind0 if kind in ("other", "shaft", "cavern") else None,
                     klass="minor" if surface else ("major" if kind in MAJOR_KINDS else "minor"), **self._nominal_flag(nominal and not surface, depth_source), **extra)

    def _known_rail(self, it, rail_structs):
        """rail_tunnel items duplicate the official alignment → merge facts into the matching official tunnel structures; else future_rail"""
        code = it.get("line_code")
        P = [xy(*c) for c in it["coords"]]
        same_line = [s for s in rail_structs if s["line"] == code]
        matched = []
        if same_line and len(P) >= 2:
            grid = SegGrid(200.0)
            for si, s in enumerate(same_line):
                C = [xy(c[0], c[1]) for c in s["coords"]]
                for i in range(len(C) - 1):
                    grid.add(si, C[i][0], C[i][1], C[i + 1][0], C[i + 1][1], 0, 0)
            hits = 0
            for (x, y) in P:
                near = grid.near(x, y, 350)
                ok = {grid.segs[q][0] for q in near if point_seg(x, y, *grid.segs[q][1:5])[0] <= 350}
                if ok:
                    hits += 1
                    matched.extend(ok)
            if hits / len(P) >= 0.6:
                for si in set(matched):
                    s = same_line[si]
                    s["sources"] = sorted(set(s["sources"]) | set(it.get("sources") or []))
                    s["notes"] = (s.get("notes") or "") + f"; R2 facts ({it['id']}): {it.get('name')} — {(it.get('notes') or '')[:160]}"
                    if isinstance(it.get("opened"), int) and not s.get("opened"):
                        s["opened"] = it["opened"]
                self.merged["rail_items"].append(f"{it['id']} → {len(set(matched))} official tunnel structures")
                return
        # future / not in the official layer: keep as its own structure (future.json features that lie on it inherit its facts later).
        # A schematic polyline's flat figure is nominal (default) unless research states the depth; the research facts travel with it.
        depth = float(it.get("depth_m") or self.line_defaults.get(code, -30))
        res = self.research_by_known.get(it["id"])
        conf, extra, notes, sources = it.get("confidence", "medium"), {}, [it.get("notes") or "", "schematic polyline through station centroids (R2), not an alignment"], list(it.get("sources") or [])
        depth_source = "default"
        if res:
            R = self._research_overrides(f"known:{it['id']}", it, res, depth, depth_source, conf, None, False, whole=False)
            depth, depth_source, conf, extra = R["depth"], R["depth_source"], R["confidence"], R["extra"]
            notes += [f"research: {(res.get('match') or {}).get('name')}"] + R["notes"]
            sources += R["sources"]
            if R["research_depth"]:
                extra["research_depth"] = True
        prof = self._item_profile(it, depth) if len(P) >= 2 else None
        if prof and prof["hits"]:
            coords = self._profile_coords(P, lambda x, y, s: prof["at"](s))
            depth_source = self._anchored_source(prof, depth_source)
            notes.append(self._anchor_note(prof["hits"]))
            extra["anchors"] = [h[3] for h in prof["hits"]]
        else:
            coords = [(c[0], c[1], depth) for c in it["coords"]]
            if depth_source == "default":
                notes.append("nominal figure: a flat depth along a schematic line, not a published profile")
        self.add(id=f"known:{it['id']}", kind="future_rail" if status_of(it.get("status")) != "open" else "rail_tunnel",
                 name=it.get("name"), operator=it.get("operator"), line=code, bore="single", status=status_of(it.get("status")),
                 opened=it.get("opened") if isinstance(it.get("opened"), int) else None, geometry="point" if len(P) == 1 else "line",
                 coords=coords, depth_source=depth_source, diameter_m=BORE_DIAM_M,
                 confidence=conf, approx=True, sources=sources, notes="; ".join(x for x in notes if x), status_detail=it.get("status"),
                 **self._nominal_flag(depth_source == "default" and not (prof and prof["hits"]), depth_source), **extra)

    # ================================================================ 5. future rail (MP2025 reserved alignments)
    def emit_future(self):
        items = [it for it in self.known if it.get("kind") == "rail_tunnel" and status_of(it.get("status")) != "open"]
        research_by_known = self.research_by_known
        used = self.inherit_count
        official = SegGrid(100.0)                 # rail-line layer structures already carrying future/off-route geometry
        for si, s in enumerate(self.structures):
            if s.get("official_layer") == "rail_line":
                C = s["coords"]
                for i in range(len(C) - 1):
                    a, b = xy(C[i][0], C[i][1]), xy(C[i + 1][0], C[i + 1][1])
                    official.add(si, a[0], a[1], b[0], b[1], 0, 0)
        count = dup = 0
        for f in self.future["features"]:
            p = f["properties"]
            if p.get("kind") != "line" or str(p.get("ground_level", "")).upper() != "UNDERGROUND":
                continue
            for j, part in enumerate(parts_of(f["geometry"])):
                P = [xy(*c[:2]) for c in part]
                if len(P) < 2:
                    continue
                hits = sum(1 for (x, y) in P if any(point_seg(x, y, *official.segs[q][1:5])[0] <= 60 for q in official.near(x, y, 60)))
                if hits / len(P) >= 0.7:
                    dup += 1
                    continue                       # the MP2025 rail-line layer already has this alignment
                mid = P[len(P) // 2]
                best, bd = None, 800.0
                for it in items:
                    Q = [xy(*c) for c in it["coords"]]
                    d = min((point_seg(mid[0], mid[1], Q[i][0], Q[i][1], Q[i + 1][0], Q[i + 1][1])[0] for i in range(len(Q) - 1)), default=dist(mid, Q[0]))
                    if d < bd:
                        bd, best = d, it
                depth_source, extra, coords = "default", {}, None
                if best:
                    used[best["id"]] += 1
                    code = best.get("line_code")
                    depth = float(best.get("depth_m") or -30)
                    res = research_by_known.get(best["id"])
                    name = f"{LINE_NAMES.get(code, code)} · {best.get('name')}"
                    notes = f"MP2025 reserved alignment (APPROX, not as-built); facts from R2 item {best['id']}: {(best.get('notes') or '')[:200]}"
                    sources = ["mp2025"] + list(best.get("sources") or [])
                    status = status_of(best.get("status"))
                    conf = "medium"
                    nominal = is_nominal(best, res)
                    if res:
                        R = self._research_overrides(f"future:{p.get('id')}_{j}", best, res, depth, depth_source, conf, None, False, whole=False)
                        depth, depth_source, conf, extra = R["depth"], R["depth_source"], R["confidence"], R["extra"]
                        notes += f"; research: {(res.get('match') or {}).get('name')}" + ("; " + "; ".join(R["notes"]) if R["notes"] else "")
                        sources += R["sources"]
                        nominal = R["nominal"]
                        if R["research_depth"]:
                            extra["research_depth"] = True
                    prof = self._item_profile(best, depth)
                    coords, hits, src = self._inherit_profile(P, prof, code, depth)
                    if coords:
                        depth_source = src
                        notes += "; " + self._anchor_note(hits)
                        extra["anchors"] = [h[3] for h in hits]
                    elif nominal:
                        notes += "; nominal figure: no source states this depth"
                    extra.update(self._nominal_flag(nominal, depth_source))
                else:
                    code, depth, name, status, conf = None, -30.0, "Future rail alignment (MP2025 reserved, line not identified)", "planned", "low"
                    notes, sources = "MP2025 reserved underground alignment with no matching research item; depth −30 m default (nominal)", ["mp2025"]
                    extra["nominal"] = True
                if coords is None:
                    coords = [(*ll(x, y), depth) for x, y in P]
                self.add(id=f"future:{p.get('id')}_{j}", kind="future_rail", name=name, line=code, bore="single", status=status, geometry="line",
                         coords=coords, diameter_m=BORE_DIAM_M, depth_source=depth_source, confidence=conf, approx=True, sources=sources, notes=notes,
                         inherited_from=best["id"] if best else None, official_layer="reserved_site", **extra)
                count += 1
        # known future items now represented by official geometry (≥ 60 % of their vertices within 800 m of structures that inherited
        # their facts): drop the schematic copies
        inherited = SegGrid(200.0)
        for si, s in enumerate(self.structures):
            if s.get("inherited_from"):
                C = s["coords"]
                for i in range(len(C) - 1):
                    a, b = xy(C[i][0], C[i][1]), xy(C[i + 1][0], C[i + 1][1])
                    inherited.add(s["inherited_from"], a[0], a[1], b[0], b[1], 0, 0)
        keep = []
        for s in self.structures:
            if s["kind"] == "future_rail" and s["id"].startswith("known:") and used.get(s["id"][6:], 0) >= 1:
                kid = s["id"][6:]
                P = [xy(c[0], c[1]) for c in s["coords"]]
                hits = sum(1 for (x, y) in P if any(inherited.segs[q][0] == kid and point_seg(x, y, *inherited.segs[q][1:5])[0] <= 800 for q in inherited.near(x, y, 800)))
                if hits / len(P) >= 0.6:
                    self.merged["future_items"].append(f"{kid} → {used[kid]} official segments (MP2025 rail line / reserved site layers)")
                    continue
            keep.append(s)
        self.structures = keep
        self.ids = {s["id"] for s in keep}
        log(f"  future rail segments: {count} from reserved sites (+{dup} duplicates of the rail-line layer skipped); schematic items replaced: {len(self.merged['future_items'])}")

    # ================================================================ 6. OSM road tunnels (+ known.json road facts)
    def emit_roads(self):
        known_roads = [it for it in self.known if it.get("kind") == "road_tunnel" and len(it.get("coords") or []) >= 2]
        research_by_known = self.research_by_known
        matched_items = Counter()
        count = 0
        for fi, f in enumerate(self.road_tunnels["features"]):
            p = f["properties"]
            depth = float(p.get("depth_m") or -12)
            for j, part in enumerate(parts_of(f["geometry"])):
                P = [xy(*c[:2]) for c in part]
                if len(P) < 2:
                    continue
                # known.json item whose polyline runs within 80 m of ≥ 50 % of this part's vertices (open tunnels only: a tunnel
                # still under construction, e.g. the North-South Corridor, is not in OSM yet and must stay its own structure)
                item = None
                for it in known_roads:
                    if status_of(it.get("status")) != "open":
                        continue
                    Q = [xy(*c) for c in it["coords"]]
                    hits = 0
                    for (x, y) in P:
                        if min(point_seg(x, y, Q[i][0], Q[i][1], Q[i + 1][0], Q[i + 1][1])[0] for i in range(len(Q) - 1)) <= 80:
                            hits += 1
                    if hits / len(P) >= 0.5:
                        item = it
                        break
                name = p.get("name") or (f"{p.get('ref')} tunnel" if p.get("ref") else None) or (item["name"] if item else "Road tunnel (OSM)")
                sources, notes, opened, depth_source, conf = ["osm"], [f"OpenStreetMap tunnel carriageway; depth {p.get('depth_source') or 'default'}" + (f" (layer tag)" if p.get("depth_source") == "osm_layer" else " (−12 m assumed)")], p.get("opened"), p.get("depth_source") or "default", "medium" if p.get("depth_source") == "osm_layer" else "low"
                extra = {}
                if item:
                    matched_items[item["id"]] += 1
                    sources += list(item.get("sources") or [])
                    notes.append(f"R2 facts ({item['id']}): {item.get('name')} — {(item.get('notes') or '')[:200]}")
                    if not opened and isinstance(item.get("opened"), int):
                        opened = item["opened"]
                    res = research_by_known.get(item["id"])
                    if depth_source == "default" and CONF_RANK.get(item.get("confidence"), 1) >= 3 and isinstance(item.get("depth_m"), (int, float)) and item["depth_m"] < 0 \
                            and not is_nominal(item, res):
                        depth, depth_source, conf = float(item["depth_m"]), "published", "medium"
                    if res:
                        notes.append(f"research: {(res.get('match') or {}).get('name')} — {res.get('note') or ''} ({res.get('confidence')})")
                        sources.append(res["source"])
                        if res.get("levels"):
                            extra["levels"] = res["levels"]
                        if isinstance(res.get("length_km"), (int, float)):
                            extra["whole_length_m"] = float(res["length_km"]) * 1000.0      # length of the whole tunnel this OSM part belongs to
                coords = [(*ll(x, y), depth) for x, y in P]
                self.add(id=f"road:{slug(p.get('ref') or p.get('name') or 'tunnel')}:{fi}_{j}", kind="road_tunnel", name=name, line=None, status="open", opened=opened if isinstance(opened, int) else None,
                         geometry="line", coords=coords, width_m=ROAD_W, height_m=ROAD_H, depth_source=depth_source, confidence=conf, approx=True, sources=sorted(set(sources)),
                         notes="; ".join(notes), ref=p.get("ref"), osm_ways=len(p.get("way_ids") or []), **extra)
                count += 1
        for it in known_roads:
            if matched_items.get(it["id"]):
                self.merged["road_items"].append(f"{it['id']} → {matched_items[it['id']]} OSM tunnel parts")
                continue
            depth = float(it.get("depth_m") or -12)
            res = research_by_known.get(it["id"])
            notes = (it.get("notes") or "") + "; alignment digitised by R2 (not in the OSM tunnel set)"
            sources = list(it.get("sources") or [])
            nominal = is_nominal(it, res)
            depth_source = "published" if (CONF_RANK.get(it.get("confidence"), 1) >= 2 and not nominal) else "default"
            if nominal:
                notes += "; nominal figure: no source states this depth"
            conf, extra = it.get("confidence", "medium"), {}
            if res:
                R = self._research_overrides(f"known:{it['id']}", it, res, depth, depth_source, conf, None, False)
                depth, depth_source, conf, extra = R["depth"], R["depth_source"], R["confidence"], R["extra"]
                notes += f"; research: {(res.get('match') or {}).get('name')}" + ("; " + "; ".join(R["notes"]) if R["notes"] else "")
                sources += R["sources"]
                if R["research_depth"]:
                    extra["research_depth"] = True
            self.add(id=f"known:{it['id']}", kind="road_tunnel", name=it.get("name"), operator=it.get("operator"), status=status_of(it.get("status")),
                     opened=it.get("opened") if isinstance(it.get("opened"), int) else None, geometry="line", coords=[(c[0], c[1], depth) for c in it["coords"]],
                     width_m=ROAD_W, height_m=ROAD_H, depth_source=depth_source, confidence=conf, approx=True, sources=sources, notes=notes,
                     status_detail=it.get("status"), ref=it.get("ref"), **self._nominal_flag(nominal, depth_source), **extra)
        log(f"  road tunnels: {count} OSM parts; known road items merged {len(self.merged['road_items'])}, kept {len(known_roads) - len(self.merged['road_items'])}")

    # ================================================================ 7. OSM minor layers: pedestrian links, culverts, pipelines, cables
    def emit_osm_minor(self):
        n_ped = n_cul = n_pipe = n_cab = 0
        for f in self.pedestrian["features"]:
            p = f["properties"]
            for j, part in enumerate(parts_of(f["geometry"])):
                if len(part) < 2:
                    continue
                d = p.get("depth_m")
                depth = float(d) if isinstance(d, (int, float)) and d < 0 else PED_DEFAULT_M
                has_tag = p.get("layer") not in (None, "0", 0) or p.get("level") not in (None, "0", 0)
                self.add(id=f"ped:{p.get('id')}" + (f"_{j}" if j else ""), kind="pedestrian_link", name=p.get("name") or f"Underground {p.get('kind') or 'pedestrian link'} (OSM)",
                         geometry="line", coords=[(c[0], c[1], depth) for c in part], width_m=PED_W, height_m=PED_H,
                         depth_source="osm_layer" if (has_tag and isinstance(d, (int, float))) else "default", confidence="low", approx=True, sources=["osm"],
                         notes=f"OSM highway={p.get('highway')} kind={p.get('kind')} level={p.get('level')} layer={p.get('layer')}; depth from the level/layer tag or −6/−8 m default", sub=p.get("kind"))
                n_ped += 1
        for f in self.water["features"]:
            p = f["properties"]
            g = f.get("geometry") or {}
            if g.get("type") not in ("LineString", "MultiLineString"):
                continue
            tun = p.get("tunnel")
            try:
                layer = int(str(p.get("layer")).split(";")[0]) if p.get("layer") not in (None, "") else None
            except ValueError:
                layer = None
            if not ((tun and tun != "no") or (layer is not None and layer < 0)):
                continue
            depth = OSM_LAYER_DEPTH.get(layer, CULVERT_DEFAULT_M) if layer is not None and layer < 0 else CULVERT_DEFAULT_M
            try:
                width = float(str(p.get("width")).split()[0]) if p.get("width") else None
            except ValueError:
                width = None
            for j, part in enumerate(parts_of(g)):
                if len(part) < 2:
                    continue
                self.add(id=f"water:{p.get('id')}" + (f"_{j}" if j else ""), kind="water_tunnel", name=p.get("name") or f"Covered {p.get('kind') or 'drain'} / culvert (OSM)",
                         geometry="line", coords=[(c[0], c[1], depth) for c in part], width_m=width, depth_source="osm_layer" if (layer is not None and layer < 0) else "default",
                         confidence="low", approx=True, sources=["osm"], notes=f"OSM waterway={p.get('kind')} tunnel={tun} layer={p.get('layer')}; shallow drainage culvert, depth from the layer tag (−1 → −3 m) or −3 m default",
                         sub="culvert", klass="minor")
                n_cul += 1
        for f in self.pipelines["features"]:
            p = f["properties"]
            g = f.get("geometry") or {}
            if g.get("type") not in ("LineString", "MultiLineString"):
                continue
            layer = str(p.get("layer") or "")
            if p.get("location") != "underground" and not layer.startswith("-"):
                continue
            sub = (p.get("substance") or "").lower()
            kind = "water_tunnel" if sub == "water" else ("gas" if sub == "gas" else "utility_tunnel")
            d = p.get("depth_m")
            depth = float(d) if isinstance(d, (int, float)) and d < 0 else PIPE_DEFAULT_M
            for j, part in enumerate(parts_of(g)):
                if len(part) < 2:
                    continue
                self.add(id=f"pipe:{p.get('id')}" + (f"_{j}" if j else ""), kind=kind, name=p.get("name") or f"Buried {sub or 'unknown-substance'} pipeline (OSM)", operator=p.get("operator"),
                         geometry="line", coords=[(c[0], c[1], depth) for c in part], depth_source="default", confidence="low", approx=True, sources=["osm"],
                         notes=f"OSM man_made=pipeline substance={p.get('substance')} location={p.get('location')} layer={p.get('layer')}; burial depth −3 m assumed", sub="pipeline", klass="minor")
                n_pipe += 1
        for f in self.power["features"]:
            p = f["properties"]
            g = f.get("geometry") or {}
            if g.get("type") not in ("LineString", "MultiLineString") or p.get("kind") not in ("cable", "cable_submarine"):
                continue
            sub = "submarine_cable" if p.get("kind") == "cable_submarine" else "buried_cable"
            for j, part in enumerate(parts_of(g)):
                if len(part) < 2:
                    continue
                self.add(id=f"cable:{p.get('id')}" + (f"_{j}" if j else ""), kind="cable_tunnel", name=p.get("name") or (f"{p.get('voltage_kv'):.0f} kV buried cable (OSM)" if p.get("voltage_kv") else f"{'Submarine' if sub == 'submarine_cable' else 'Buried'} power cable (OSM)"),
                         operator=p.get("operator"), geometry="line", coords=[(c[0], c[1], CABLE_DEFAULT_M) for c in part], depth_source="default", confidence="low", approx=True, sources=["osm"],
                         notes=f"OSM power={p.get('kind')} ({sub.replace('_', ' ')}, not a tunnel) location={p.get('location')} layer={p.get('layer')}; depth −2 m below ground/seabed assumed", sub=sub, klass="minor")
                n_cab += 1
        log(f"  OSM minor: pedestrian {n_ped} · culverts {n_cul} · pipelines {n_pipe} · cables {n_cab}")

    # ================================================================ 8. validation
    def validate(self):
        errs = []
        ids = Counter(s["id"] for s in self.structures)
        dup = [k for k, v in ids.items() if v > 1]
        if dup:
            errs.append(f"duplicate ids: {dup[:5]}")
        for s in self.structures:
            for c in s["coords"]:
                if not (BBOX[0] <= c[0] <= BBOX[2] and BBOX[1] <= c[1] <= BBOX[3]):
                    errs.append(f"{s['id']}: coordinate outside Singapore bbox {c[:2]}")
                    break
                if any(v != v for v in c):
                    errs.append(f"{s['id']}: NaN")
                    break
                if c[2] > 0:
                    errs.append(f"{s['id']}: depth above ground {c[2]}")
                    break
            if s["geometry"] == "line" and len(s["coords"]) < 2:
                errs.append(f"{s['id']}: line with < 2 vertices")
            if s["geometry"] == "polygon" and len(s["coords"]) < 4:
                errs.append(f"{s['id']}: polygon with < 4 vertices")
            # honesty: a placeholder depth is never badged published (R2 / research items; route tunnels get 'published' only from a
            # published section control, and their own notes may call the drawn ramps or offsets schematic)
            if s["depth_source"] == "published" and (s.get("inherited_from") or s["id"].split(":")[0] in ("known", "depot", "road")) \
                    and not s.get("research_depth") and (s.get("nominal") or any(w in (s.get("notes") or "").lower() for w in NOMINAL_WORDS)):
                errs.append(f"{s['id']}: nominal depth {s['coords'][0][2]} badged published")
            if s.get("nominal") and s["depth_source"] != "default":
                errs.append(f"{s['id']}: nominal flag with depth_source {s['depth_source']}")
        # station boxes meet their tunnels: platform − 1.5 m = the track depth the same line's tunnel carries at the station (route
        # stations and stations read off the route by construction; boxes of lines not yet open against the nearest anchored tunnel)
        tubes = defaultdict(list)
        for s in self.structures:
            if s["kind"] in ("rail_tunnel", "future_rail") and s.get("line") and s["geometry"] == "line":
                C = s["coords"]
                for i in range(len(C) - 1):
                    tubes[s["line"]].append((*xy(C[i][0], C[i][1]), *xy(C[i + 1][0], C[i + 1][1]), C[i][2], C[i + 1][2]))
        check = {"checked": 0, "no_tunnel": [], "off": []}
        for s in self.structures:
            if s["kind"] != "rail_station":
                continue
            C = s["coords"]
            platform = C[0][2]
            key = (s["line"], norm(s["name"].split(" station")[0]))
            if key in self.station_anchor_z:
                tz, d = self.station_anchor_z[key], 0.0
            else:
                cx, cy = xy(sum(p[0] for p in C) / len(C), sum(p[1] for p in C) / len(C))
                best = None
                for seg in tubes.get(s["line"], ()):
                    d, t, _, _ = point_seg(cx, cy, seg[0], seg[1], seg[2], seg[3])
                    if d < ANCHOR_RADIUS_M and (best is None or d < best[0]):
                        best = (d, seg[4] + (seg[5] - seg[4]) * t)
                if best is None:
                    check["no_tunnel"].append(s["id"])
                    continue
                d, tz = best
            dz = abs(platform - TRACK_BELOW_PLATFORM_M - tz)
            check["checked"] += 1
            if dz > 2.0 + 0.03 * d:                        # 2 m, plus a 3 % gradient over the plan offset between box and tunnel
                check["off"].append({"id": s["id"], "platform_m": platform, "tunnel_m": r1(tz), "dz_m": r1(dz), "plan_m": r1(d)})
                errs.append(f"{s['id']}: station box {platform} m sits {dz:.1f} m off the {s['line']} tunnel there ({tz:.1f} m)")
        self.station_check = check
        self.errors = errs
        for e in errs[:20]:
            log("  VALIDATION:", e)
        return not errs

    # ================================================================ 9. crossings + parallel runs + published relations
    def compute_crossings(self):
        S = self.structures
        meta = [(s["kind"], s["line"], s.get("klass")) for s in S]

        def eligible(i, j):
            if i == j:
                return False
            ki, li, _ = meta[i]
            kj, lj, _ = meta[j]
            if li and li == lj:
                return False
            if ki == kj and not (li and lj):
                return False
            if ki == "rail_station" and kj == "rail_station":
                return False
            if ki == "rail_tunnel" and kj == "rail_station" and li in (S[j].get("interchange") or ()):
                return False
            if kj == "rail_tunnel" and ki == "rail_station" and lj in (S[i].get("interchange") or ()):
                return False
            if S[i].get("surface") or S[j].get("surface"):
                return False
            return True
        grid = SegGrid(100.0)
        for si, s in enumerate(S):
            if s["geometry"] == "point":
                continue
            C = s["coords"]
            for i in range(len(C) - 1):
                a, b = xy(C[i][0], C[i][1]), xy(C[i + 1][0], C[i + 1][1])
                grid.add(si, a[0], a[1], b[0], b[1], C[i][2], C[i + 1][2])
        found = defaultdict(list)          # (si, sj) → [ (x, y, za, zb) ]
        c = grid.cell
        for (cx, cy), idxs in grid.cells.items():
            if len(idxs) < 2:
                continue
            x0, y0 = cx * c, cy * c
            for a in range(len(idxs)):
                A = grid.segs[idxs[a]]
                for b in range(a + 1, len(idxs)):
                    B = grid.segs[idxs[b]]
                    if A[0] == B[0] or not eligible(A[0], B[0]):
                        continue
                    if max(A[1], A[3]) < min(B[1], B[3]) or max(B[1], B[3]) < min(A[1], A[3]) or max(A[2], A[4]) < min(B[2], B[4]) or max(B[2], B[4]) < min(A[2], A[4]):
                        continue
                    hit = seg_intersect((A[1], A[2]), (A[3], A[4]), (B[1], B[2]), (B[3], B[4]))
                    if not hit:
                        continue
                    t, u = hit
                    px, py = A[1] + (A[3] - A[1]) * t, A[2] + (A[4] - A[2]) * t
                    if not (x0 <= px < x0 + c and y0 <= py < y0 + c):
                        continue                         # counted in the cell that holds the point
                    za, zb = A[5] + (A[6] - A[5]) * t, B[5] + (B[6] - B[5]) * u
                    key = (A[0], B[0]) if A[0] < B[0] else (B[0], A[0])
                    if key[0] != A[0]:
                        za, zb = zb, za
                    lst = found[key]
                    for q in lst:
                        if math.hypot(q[0] - px, q[1] - py) < 150:
                            if abs(za - zb) < abs(q[2] - q[3]):
                                q[0], q[1], q[2], q[3] = px, py, za, zb        # the closest pair's point AND depths (one record per 150 m)
                            break
                    else:
                        lst.append([px, py, za, zb])
        relations = self._relation_index()
        out = []
        for (i, j), pts in found.items():
            for (px, py, za, zb) in pts:
                out.append(self._crossing(i, j, px, py, za, zb, "crossing", None, relations))
        # parallel runs between major structures (< 15 m apart in plan for ≥ 200 m)
        major = [si for si, s in enumerate(S) if s.get("klass") == "major" and s["geometry"] == "line" and s["kind"] != "rail_station"]
        mgrid = SegGrid(100.0)
        for si in major:
            C = S[si]["coords"]
            for i in range(len(C) - 1):
                a, b = xy(C[i][0], C[i][1]), xy(C[i + 1][0], C[i + 1][1])
                mgrid.add(si, a[0], a[1], b[0], b[1], C[i][2], C[i + 1][2])
        n_par = 0
        for si in major:
            C = S[si]["coords"]
            P = [xy(c[0], c[1]) for c in C]
            Zs = [c[2] for c in C]
            runs = {}                                   # sj → [start_s, last_s, min_d, mid sample (x,y,za,zb)]
            s = 0.0
            seg = 0
            total = sum(dist(P[k], P[k + 1]) for k in range(len(P) - 1))
            acc = 0.0
            while s <= total and len(P) > 1:
                while seg < len(P) - 2 and acc + dist(P[seg], P[seg + 1]) < s:
                    acc += dist(P[seg], P[seg + 1])
                    seg += 1
                L = dist(P[seg], P[seg + 1]) or 1.0
                t = max(0.0, min(1.0, (s - acc) / L))
                x, y = P[seg][0] + (P[seg + 1][0] - P[seg][0]) * t, P[seg][1] + (P[seg + 1][1] - P[seg][1]) * t
                za = Zs[seg] + (Zs[seg + 1] - Zs[seg]) * t
                best = {}
                for q in mgrid.near(x, y, 15):
                    sj = mgrid.segs[q][0]
                    if sj <= si or not eligible(si, sj):
                        continue
                    d, u, fx, fy = point_seg(x, y, *mgrid.segs[q][1:5])
                    if d < 15 and (sj not in best or d < best[sj][0]):
                        best[sj] = (d, mgrid.segs[q][5] + (mgrid.segs[q][6] - mgrid.segs[q][5]) * u)
                for sj, (d, zb) in best.items():
                    if sj in runs:
                        rr = runs[sj]
                        rr[1] = s
                        rr[2] = min(rr[2], d)
                        rr[3].append((x, y, za, zb))
                    else:
                        runs[sj] = [s, s, d, [(x, y, za, zb)]]
                for sj in list(runs):
                    if sj not in best or s >= total:
                        st, en, dmin, samples = runs.pop(sj)
                        if en - st >= 200:
                            mx, my, mza, mzb = samples[len(samples) // 2]
                            out.append(self._crossing(si, sj, mx, my, mza, mzb, "parallel", {"length_m": r1(en - st), "min_plan_gap_m": r1(dmin), "_samples": samples}, relations))
                            n_par += 1
                s += 20.0
        out.sort(key=lambda c: (c["kinds"][0], c["kinds"][1], c["lon"], c["lat"]))
        for k, c in enumerate(out):
            c["id"] = f"x{k + 1:05d}"
        self.crossings = out
        log(f"  crossings: {len(out) - n_par} intersections + {n_par} parallel runs; published relations matched: {sum(1 for c in out if c.get('published'))}")

    def _relation_index(self):
        return [{"r": r, "id": f"rel{ri + 1:02d}", "places": self._relation_places(r.get("a"), r.get("b"), r.get("where"))}
                for ri, r in enumerate(self.research.get("relations", []))]

    @staticmethod
    def _side_match(side, s):
        side_l = side.lower()
        m = re.match(r"^(NSL|EWL|NEL|CCL|DTL|TEL|CRL)\b", side)
        if m:
            return s["line"] == m.group(1) and s["kind"] in ("rail_tunnel", "rail_station", "future_rail")
        if "kpe" in side_l:
            return s["kind"] == "road_tunnel" and ("kpe" in (s.get("ref") or "").lower() or "kallang" in (s["name"] or "").lower())
        if "nsc" in side_l:
            return s["kind"] == "road_tunnel" and ("nsc" in (s.get("ref") or "").lower() or "north-south corridor" in (s["name"] or "").lower())
        if "cable" in side_l:
            return s["kind"] == "cable_tunnel" and s.get("klass") == "major"
        if "mrt" in side_l:
            return s["kind"] == "rail_tunnel"
        if "water tunnel" in side_l:
            return s["kind"] == "water_tunnel" and s.get("klass") == "major"
        if "gas" in side_l:
            return s["kind"] == "gas"
        return False

    def _crossing(self, i, j, px, py, za, zb, typ, extra, relations):
        A, B = self.structures[i], self.structures[j]
        lon, lat = ll(px, py)
        sep = abs(za - zb)
        above = "a" if za > zb else "b"
        pub = None
        for rel in relations:
            r = rel["r"]
            if r.get("relation") not in ("over", "under", "beside", "stacked"):
                continue
            ab = self._side_match(r["a"], A) and self._side_match(r["b"], B)
            ba = self._side_match(r["a"], B) and self._side_match(r["b"], A)
            if not (ab or ba):
                continue
            if rel["places"] and self._near_places(px, py, rel["places"]) > RELATION_RADIUS_M:
                continue
            relation = r["relation"]
            if ba and relation in ("over", "under"):
                relation = "under" if relation == "over" else "over"            # re-orient to a → b
            agrees = None
            if relation in ("over", "under") and sep >= 0.3:
                agrees = (relation == "over") == (above == "a")
            pub = {"id": rel["id"], "relation": f"a {relation} b", "separation_m": r.get("separation_m"), "where": r.get("where"), "source": r.get("source"),
                   "confidence": r.get("confidence"), "agrees_with_model": agrees, **({"above": "a" if relation == "over" else "b"} if relation in ("over", "under") else {})}
            break
        note = f"depth_a {A['depth_source']} · depth_b {B['depth_source']}; both are metres below local ground at the crossing"
        if sep < 0.3:
            note += "; same level within 0.3 m — order undetermined"
        known, basis = self._order_basis(A, B, sep, pub)
        return {"id": None, "a": A["id"], "b": B["id"], "names": [A["name"], B["name"]], "kinds": [A["kind"], B["kind"]], "lines": [A["line"], B["line"]],
                "lon": r6(lon), "lat": r6(lat), "depth_a": r1(za), "depth_b": r1(zb), "separation_m": r1(sep), "above": above, "type": typ,
                "ground_level_note": note, "known_order": known, "order_basis": basis, "confidence": conf_min(A["confidence"], B["confidence"]),
                **(extra or {}), **({"published": pub} if pub else {})}

    @staticmethod
    def _depth_weak(s):
        """a line/kind default or an OSM-layer guess that no published ordering anchors: it says nothing about the vertical order"""
        return s["depth_source"] in ("default", "osm_layer") and s.get("level_basis") != "derived" and not s.get("anchors")

    def _order_basis(self, A, B, sep, pub):
        """(known_order, order_basis) for a crossing / parallel run, so every consumer shows an unknown order as unknown — never as a
        0 m gap: a published relation orders the pair; two depths within 0.3 m are one level; two defaults (line/kind default or OSM
        layer, e.g. CRL −40 over DTL −30, submarine cable −2 over gas −2) carry no order at all; one founded depth makes the order
        likely and the gap approximate; two founded depths (published/interpolated) make both as good as their sources."""
        if pub and pub.get("relation") in ("a over b", "a under b"):
            return True, f"published relation {pub['id']}" + (" (the drawn order disagrees — the relation is the truth)" if pub.get("agrees_with_model") is False else "")
        wa, wb = self._depth_weak(A), self._depth_weak(B)
        if wa and wb:
            return False, "both depths are defaults (line/kind default or OSM layer): the vertical order is unknown, not a 0 m gap"
        if sep < 0.3:
            return False, "same level within 0.3 m — order undetermined"
        if wa or wb:
            return True, "one depth founded (published/interpolated/derived level), the other a default: order likely, gap approximate"
        return True, "both depths founded (published/interpolated)"

    # ================================================================ 9b. published relations (v2): statements + cross-check
    @staticmethod
    def _statement(r):
        """one plain sentence for a research relation row"""
        a, b, rel = r.get("a", ""), r.get("b", ""), r.get("relation", "")
        sep, rng = r.get("separation_m"), r.get("separation_range_m")
        if rng:
            sep_txt = f"{rng[0]:g}–{rng[1]:g} m "
        elif isinstance(sep, (int, float)) and sep > 0:
            sep_txt = f"{sep:g} m "
        elif sep == 0:
            sep_txt = "directly "
        else:
            sep_txt = ""
        lv = f" ({a} {r['a_level']}, {b} {r['b_level']})" if r.get("a_level") and r.get("b_level") else ""
        where = f" — {r['where']}" if r.get("where") else ""
        if rel == "stacked":
            core = f"{a} is stacked with {b}" if a != b else f"{a} are stacked"
        elif rel == "beside":
            core = f"{a} runs beside {b}" + (f" ({sep_txt.strip()} clearance)" if sep_txt else "")
        else:
            core = f"{a} passes {sep_txt}{rel} {b}{lv}"
        return f"{core}{where} [{r.get('confidence', '?')}]"

    def build_relations(self):
        """every published relation → statement + computed check, written to crossings.json "relations"; disagreements become
        structures_manifest.json "relation_conflicts" (issue order = the model puts the other structure on top; issue separation =
        the computed distance is far from the published one, only when neither depth is a default).
        Check order: computed crossings / parallel runs of the two sides near the named place(s) (orientation vote, independent);
        station boxes of the two lines at a single named interchange (not independent when a box level was derived from this very
        relation); for 'stacked', the drawn bore gap at the named station."""
        by_id = {s["id"]: s for s in self.structures}
        out, conflicts = [], []
        for ri, r in enumerate(self.research.get("relations", [])):
            rid = f"rel{ri + 1:02d}"
            places = self._relation_places(r.get("a"), r.get("b"), r.get("where"))
            kind = self._relation_kind(r, places)
            rel = r.get("relation")
            sep_pub = r.get("separation_m") if isinstance(r.get("separation_m"), (int, float)) else None
            item = {"id": rid, "a": r.get("a"), "b": r.get("b"), "relation": rel, "kind": kind, "separation_m": sep_pub, "separation_range_m": r.get("separation_range_m"),
                    "a_level": r.get("a_level"), "b_level": r.get("b_level"), "where": r.get("where"), "places": [p[0] for p in places], "lon": None, "lat": None,
                    "source": r.get("source"), "confidence": r.get("confidence"), "note": r.get("note"), "statement": self._statement(r),
                    "matched_structures": [], "matched_crossings": [], "computed": None, "agrees": None, "independent": None,
                    "check": "no computed crossing, station box pair or bore pair to compare"}
            if places:
                lon, lat = ll(places[0][1], places[0][2])
                item["lon"], item["lat"] = r6(lon), r6(lat)
            if rel in ("over", "under", "beside"):
                self._check_crossings(item, r, places, by_id)
                if kind == "station_levels" or item["agrees"] is None:
                    self._check_station_boxes(item, r, places)
            elif rel == "stacked":
                self._check_stacked(item, r, places)
            weak = "default" in ((item["computed"] or {}).get("depth_sources") or [])
            if item["agrees"] is False:
                conflicts.append({"id": rid, "issue": "order", "statement": item["statement"], "check": item["check"], "computed": item["computed"],
                                  "independent": item["independent"], "default_depth_involved": weak,
                                  "resolution": "a published depth for the default side would settle it" if weak else "both depths are published/interpolated: one source or the alignment is wrong",
                                  "where": r.get("where"), "source": r.get("source"), "confidence": r.get("confidence")})
            elif (item["agrees"] or (item["agrees"] is None and rel in ("over", "under"))) and sep_pub and item["computed"] \
                    and item["computed"].get("separation_m") is not None and "default" not in (item["computed"].get("depth_sources") or []):
                crossing_basis = item["computed"].get("basis") == "crossings"
                comp = item["computed"].get("separation_min_m") if crossing_basis and item["computed"].get("separation_min_m") is not None else item["computed"]["separation_m"]
                expect = sep_pub + (BORE_DIAM_M if crossing_basis else 0.0)        # a published clearance → axis-to-axis distance
                delta = comp - expect
                if abs(delta) > max(5.0, 0.5 * sep_pub):
                    item["separation_check"] = {"published_m": sep_pub, "expected_m": r1(expect), "computed_m": comp, "delta_m": r1(delta)}
                    conflicts.append({"id": rid, "issue": "separation", "statement": item["statement"],
                                      "check": f"computed separation {comp:g} m vs expected {expect:g} m ({'axis-to-axis = published clearance + bore diameter' if crossing_basis else 'platform-to-platform'})",
                                      "computed": item["computed"], "independent": item["independent"], "where": r.get("where"), "source": r.get("source"), "confidence": r.get("confidence")})
            out.append(item)
        self.relations, self.relation_conflicts = out, conflicts
        log(f"  relations: {len(out)} published · {sum(1 for x in out if x['agrees'] is not None)} checked · {sum(1 for x in out if x['agrees'])} agree · "
            f"{sum(1 for c in conflicts if c['issue'] == 'order')} order conflicts · {sum(1 for c in conflicts if c['issue'] == 'separation')} separation mismatches")

    def _check_crossings(self, item, r, places, by_id):
        a_side, b_side = r.get("a", ""), r.get("b", "")
        votes, seps, ids, srcs, structs = [0, 0], [], [], set(), set()
        for c in self.crossings:
            A, B = by_id.get(c["a"]), by_id.get(c["b"])
            if not A or not B:
                continue
            ab = self._side_match(a_side, A) and self._side_match(b_side, B)
            ba = (not ab) and self._side_match(a_side, B) and self._side_match(b_side, A)
            if not (ab or ba):
                continue
            px, py = xy(c["lon"], c["lat"])
            if places and self._near_places(px, py, places) > RELATION_RADIUS_M:
                continue
            da, db = (c["depth_a"], c["depth_b"]) if ab else (c["depth_b"], c["depth_a"])
            ids.append(c["id"])
            seps.append(abs(da - db))
            srcs.update((A["depth_source"], B["depth_source"]))
            structs.update((A["id"], B["id"]))
            if r.get("relation") in ("over", "under") and abs(da - db) >= 0.3:
                votes[0 if ((da > db) == (r["relation"] == "over")) else 1] += 1
        if not ids:
            return
        seps.sort()
        item["matched_crossings"] = ids[:60]
        item["matched_structures"] = sorted(structs)[:60]
        item["computed"] = {"basis": "crossings", "n": len(ids), "separation_m": r1(seps[len(seps) // 2]), "separation_min_m": r1(seps[0]),
                            "separation_max_m": r1(seps[-1]), "votes": {"agree": votes[0], "disagree": votes[1]}, "depth_sources": sorted(srcs)}
        if sum(votes):
            item["agrees"], item["independent"] = votes[0] > votes[1], True
            item["check"] = f"{votes[0]} of {sum(votes)} computed crossings/parallel runs put {a_side} {r['relation']} {b_side}"
        elif r.get("relation") == "beside":
            item["check"] = f"{len(ids)} computed crossings/parallel runs listed; 'beside' states no vertical order"
        else:
            item["check"] = f"{len(ids)} computed crossings within 0.3 m of one level — order undetermined"

    def _check_station_boxes(self, item, r, places):
        la, lb = REL_LINE.match(r.get("a", "")), REL_LINE.match(r.get("b", ""))
        if not (la and lb) or len(places) != 1:
            return
        key = norm(places[0][0])
        A, B = self.station_box.get((la.group(1), key)), self.station_box.get((lb.group(1), key))
        if not A or not B:
            return
        za, zb = A["coords"][0][2], B["coords"][0][2]
        indep = item["id"] not in (A.get("derived_from"), B.get("derived_from"))
        comp = {"basis": "station boxes", "station": places[0][0], "depth_a": za, "depth_b": zb, "separation_m": r1(abs(za - zb)),
                "depth_sources": [A["depth_source"], B["depth_source"]], "level_basis": [A.get("level_basis") or A["depth_source"], B.get("level_basis") or B["depth_source"]]}
        if item["computed"] is not None:
            comp["crossings"] = item["computed"]
        item["computed"] = comp
        item["matched_structures"] = sorted(set(item["matched_structures"]) | {A["id"], B["id"]})
        if r.get("relation") in ("over", "under") and abs(za - zb) >= 0.3:
            item["agrees"], item["independent"] = (za > zb) == (r["relation"] == "over"), indep
            item["check"] = f"station boxes: {A['line']} platform {za:g} m vs {B['line']} {zb:g} m" + ("" if indep else " — one level was derived from this relation, so this is consistency, not an independent check")
        elif r.get("relation") in ("over", "under"):
            item["agrees"] = None
            item["check"] = f"station boxes at one level ({za:g} m) — order undetermined"
        else:
            item["check"] = f"station boxes {A['line']} {za:g} m / {B['line']} {zb:g} m; 'beside' states no vertical order"

    def _check_stacked(self, item, r, places):
        lines = sorted({m.group(1) for m in (REL_LINE.match(r.get("a", "")), REL_LINE.match(r.get("b", ""))) if m})
        if not places:
            return
        pairs = []
        for pname, px, py in places:
            st = self.find_station(pname)
            codes = lines or [c for c in (self.station_lines(st) if st else []) if c in MRT_LINES]
            for code in codes:
                ends = {}
                for s in self.structures:
                    if s["kind"] != "rail_tunnel" or s["line"] != code or s.get("bore") not in ("up", "down") or pname not in (s.get("stations") or []):
                        continue
                    base = s["id"].rsplit(":", 1)[0]
                    k = 0 if s["stations"][0] == pname else -1
                    ends.setdefault(base, {})[s["bore"]] = s["coords"][k][2]
                for base, d in ends.items():
                    if "up" in d and "down" in d:
                        pairs.append({"tunnel": base, "station": pname, "up_m": d["up"], "down_m": d["down"], "gap_m": r1(abs(d["up"] - d["down"]))})
        if not pairs:
            return
        best = max(pairs, key=lambda g: g["gap_m"])
        item["matched_structures"] = sorted({f"{g['tunnel']}:{x}" for g in pairs for x in ("a", "b")})[:60]
        item["computed"] = {"basis": "bore gap at the named station", "pairs": pairs[:10], "max_gap_m": best["gap_m"]}
        item["agrees"], item["independent"] = best["gap_m"] >= STACKED_MIN_GAP_M, False
        item["check"] = f"bores drawn {best['gap_m']:g} m apart at {best['station']} ({best['tunnel']})" + ("" if item["agrees"] else f" — NOT drawn stacked (< {STACKED_MIN_GAP_M:g} m)")

    # ================================================================ 10. index + manifest + writes
    def build_index(self):
        cells = defaultdict(set)
        w, s0 = BBOX[0], BBOX[1]
        for st in self.structures:
            C = st["coords"]
            if len(C) == 1:
                cells[f"{int((C[0][0] - w) // CELL_DEG)}_{int((C[0][1] - s0) // CELL_DEG)}"].add(st["id"])
                continue
            for i in range(len(C) - 1):
                (x1, y1), (x2, y2) = C[i][:2], C[i + 1][:2]
                steps = max(1, int(max(abs(x2 - x1), abs(y2 - y1)) / (CELL_DEG / 2)) + 1)
                for k in range(steps + 1):
                    t = k / steps
                    cells[f"{int((x1 + (x2 - x1) * t - w) // CELL_DEG)}_{int((y1 + (y2 - y1) * t - s0) // CELL_DEG)}"].add(st["id"])
            if st["geometry"] == "polygon":            # small boxes: fill the bbox cells too
                xs, ys = [c[0] for c in C], [c[1] for c in C]
                for tx in range(int((min(xs) - w) // CELL_DEG), int((max(xs) - w) // CELL_DEG) + 1):
                    for ty in range(int((min(ys) - s0) // CELL_DEG), int((max(ys) - s0) // CELL_DEG) + 1):
                        cells[f"{tx}_{ty}"].add(st["id"])
        return {"v": 1, "cell": CELL_DEG, "o": [BBOX[0], BBOX[1]], "cells": {k: sorted(v) for k, v in sorted(cells.items())}}

    def write_json(self, name, obj):
        self.out.mkdir(parents=True, exist_ok=True)
        tmp = self.out / f"{name}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        os.replace(tmp, self.out / name)
        return (self.out / name).stat().st_size

    def run(self):
        log("routes…")
        self.build_routes()
        self.assign_depths()
        if self.derive_levels_pass2():
            self.assign_depths()
        if self.derive_levels_pass3():
            self.assign_depths()
        log("rail structures…")
        self.emit_depots()
        self.emit_rail()
        log("known items…")
        self.emit_known()
        self.emit_future()
        log("roads…")
        self.emit_roads()
        log("OSM minor layers…")
        self.emit_osm_minor()
        ok = self.validate()
        if not ok:
            log(f"  {len(self.errors)} validation errors — writing nothing")
            return 2
        log("crossings…")
        self.compute_crossings()
        log("clearance…")
        for _ in range(6):                                       # a round can leave new near-misses behind; stop when nothing moves
            if not self.clearance_pass():
                break
            self.compute_crossings()
        if not self.validate():
            log(f"  {len(self.errors)} validation errors after the clearance pass — writing nothing")
            return 2
        self.build_relations()
        self.clearance["crossings_adjusted"] = self.mark_adjusted()
        self.clearance["crossings_unresolved_flagged"] = self.mark_unresolved()
        for c in self.crossings:
            for k in [k for k in c if k.startswith("_")]:
                c.pop(k)
        log("profiles…")
        self.emit_profiles()
        built = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        structures = {"v": 1, "built": built, "sources": SOURCES,
                      "defaults": {"rail_line_depth_m": {k: self.line_defaults.get(k) for k in ("NSL", "EWL", "NEL", "CCL", "DTL", "TEL", "CRL", "RTS")} | {"JRL": None},
                                   "track_below_platform_m": TRACK_BELOW_PLATFORM_M, "bore_offset_m": BORE_OFFSET_M, "bore_diameter_m": BORE_DIAM_M,
                                   "stack_gap_m": STACK_GAP_M, "shared_alignment_shift_m": SHARED_SHIFT_M, "ramp_m": RAMP_M, "road_tunnel_m": -12,
                                   "pedestrian_link_m": PED_DEFAULT_M, "culvert_m": CULVERT_DEFAULT_M, "pipeline_m": PIPE_DEFAULT_M, "cable_m": CABLE_DEFAULT_M,
                                   "station_box": STATION_BOX},
                      "notes": ["depth_m ≤ 0 = metres below LOCAL ground at that vertex; depth_source published|interpolated|default|osm_layer; nothing is a survey",
                                "klass major = tunnels/stations/caverns/shafts, minor = pedestrian links, culverts, OSM pipelines and cables (LOD hint)",
                                "rail bores: a = up, b = down; stacked where a published source says so; City Hall–Raffles Place NSL/EWL drawn as two stacked levels",
                                "rail_station boxes with future: true are not yet open (status construction|planned): MP2025 reserved-site footprints and CRL platforms under existing stations; level_basis derived + derived_from relNN mark a level set by a published ordering, never a measurement",
                                "v2 research merge: see structures_manifest.json research (station rows used/unused, structure matches + overrides) and relation_conflicts; crossings.json relations[] carries every published vertical relation with its check",
                                "Wikipedia facts CC BY-SA 4.0 (article URLs in sources); Wikidata CC0; OpenStreetMap ODbL — attribute on the page",
                                "v3: depth_adjustments[] on a structure = local clearance dips/humps where its drawn envelope met another structure or contradicted a published relation (schematic, weaker-founded member moved; see structures_manifest.json clearance); nominal: true = a default figure no source states; anchors[] = station levels a future tunnel's profile was threaded through; level_basis derived = a station level read off a relation or the passing tunnel"],
                      "structures": self.structures}
        crossings = {"v": 1, "built": built, "note": "plan-view intersections and parallel runs (< 15 m for ≥ 200 m) between structures of different lines/kinds; depths are the two structures' own (published/interpolated/default), so a separation is only as good as its weakest depth_source; known_order true|false + order_basis on every row — false when both depths are defaults (line/kind default or OSM layer) and no published relation orders the pair, when the two sit within 0.3 m, or when a clearance conflict stayed unresolved: show it as an unknown order, never as a 0 m gap; clearance_unresolved true + clearance_note = pairs the clearance pass left as drawn (structures_manifest clearance.unresolved); published.above = the side a published relation puts on top; relations[] = every published vertical relation (depths_research.json) as a statement with its computed check (agrees true|false|null, independent, computed.basis crossings|station boxes|bore gap); published_relations[] = the raw research rows (v1 readers)",
                     "crossings": self.crossings, "relations": self.relations, "published_relations": self.research.get("relations", [])}
        profiles = {"v": 1, "built": built, "lines": self.profiles}
        index = self.build_index()
        sizes = {"structures.json": self.write_json("structures.json", structures), "crossings.json": self.write_json("crossings.json", crossings),
                 "profiles.json": self.write_json("profiles.json", profiles), "index.json": self.write_json("index.json", index)}
        manifest = self.manifest(built, sizes)
        sizes["structures_manifest.json"] = self.write_json("structures_manifest.json", manifest)
        if self.out.resolve() == UG_DIR.resolve():
            self.update_readme(manifest)
        log(f"done in {time.time() - self.t0:.1f} s · " + " · ".join(f"{k} {v / 1e6:.2f} MB" for k, v in sizes.items()))
        print(json.dumps({"structures": manifest["counts"]["structures"], "by_kind": manifest["counts"]["by_kind"], "crossings": manifest["counts"]["crossings"],
                          "parallel_runs": manifest["counts"]["parallel_runs"], "profiles": manifest["counts"]["profiles"], "stations": manifest["counts"]["stations"],
                          "stations_future": manifest["counts"]["stations_future"], "stations_by_name": manifest["counts"]["stations_by_name"],
                          "research": {"station_rows": manifest["research"]["stations"]["rows"], "station_rows_used": manifest["research"]["stations"]["used"],
                                       "station_rows_unused": len(manifest["research"]["stations"]["unused"]),
                                       "structures_matched": len(manifest["research"]["structures"]["matched"]), "structures_consumed": len(manifest["research"]["structures"]["consumed"]),
                                       "structures_unmatched": len(manifest["research"]["structures"]["unmatched"]), "structures_changed": sum(1 for o in manifest["research"]["structures"]["overrides"] if o.get("changed"))},
                          "relations": manifest["relations_summary"], "seconds": manifest["seconds"]}, ensure_ascii=False))
        return 0

    def manifest(self, built, sizes):
        by_kind = Counter(s["kind"] for s in self.structures)
        by_src = defaultdict(Counter)
        for s in self.structures:
            by_src[s["kind"]][s["depth_source"]] += 1
        xs = [c for c in self.crossings if c["type"] == "crossing"]
        majors = [c for c in xs if all(k in MAJOR_KINDS for k in c["kinds"]) and CONF_RANK.get(c["confidence"], 1) >= 2]
        brief = lambda c: {"id": c["id"], "names": c["names"], "kinds": c["kinds"], "lines": c["lines"], "depth_a": c["depth_a"], "depth_b": c["depth_b"],
                           "separation_m": c["separation_m"], "above": c["above"], "known_order": c.get("known_order"), "lon": c["lon"], "lat": c["lat"], "confidence": c["confidence"], **({"published": c["published"]} if c.get("published") else {})}
        # v2: research station rows used / unused, with the reason
        rows = self.research.get("stations", [])
        unused = []
        for ri, r in enumerate(rows):
            if ri in self.research_used or ri in self.research_skipped:
                continue
            nm, key = r.get("name"), norm(r.get("name"))
            st = self.station_by_norm.get(key)
            fut = next((f for f in self.future_stations if norm(f["name"]) == key), None)
            lines = set(str(r.get("line") or "").split("/")) - {""}
            if not st and not fut:
                reason = "station not in rail/stations.json or rail/future.json"
            elif lines and st and not (lines & set(self.station_lines(st))) and not lines & {"CRL"}:
                reason = f"{'/'.join(sorted(lines))} is not a line of {nm} in the official layers"
            else:
                reason = "figure not used: the station is not drawn underground for that line, or another row supersedes it"
            unused.append({"name": nm, "line": r.get("line"), "depth_m": r.get("depth_m"), "measure": r.get("measure"), "confidence": r.get("confidence"), "reason": reason})
        # per station name (open + future boxes): best level basis across its lines
        by_name = {}
        for (code, key), st in self.station_box.items():
            basis = "published" if st["depth_source"] == "published" else ("derived" if st.get("level_basis") == "derived" else "default")
            rank = {"published": 3, "derived": 2, "default": 1}
            if rank[basis] > rank.get(by_name.get(key), 0):
                by_name[key] = basis
        rels = self.relations
        rel_summary = {"total": len(rels), "checked": sum(1 for x in rels if x["agrees"] is not None), "agree": sum(1 for x in rels if x["agrees"] is True),
                       "disagree": sum(1 for x in rels if x["agrees"] is False), "unchecked": sum(1 for x in rels if x["agrees"] is None),
                       "independent_checks": sum(1 for x in rels if x["agrees"] is not None and x["independent"]),
                       "consistency_only": sum(1 for x in rels if x["agrees"] is not None and not x["independent"]),
                       "separation_mismatches": sum(1 for c in self.relation_conflicts if c["issue"] == "separation"),
                       "by_kind": dict(Counter(x["kind"] for x in rels)), "by_basis": dict(Counter((x["computed"] or {}).get("basis") or "none" for x in rels))}
        return {"v": 1, "built": built, "seconds": round(time.time() - self.t0, 1), "files": sizes, "inputs": {k: (DATA / k).stat().st_size for k in (
            "rail/lines.json", "rail/stations.json", "rail/future.json", "underground/known.json", "underground/stations_depth.json", "underground/depths_research.json",
            "underground/road_tunnels.json", "underground/pedestrian.json", "utilities/pipelines.json", "utilities/water.json", "utilities/power.json") if (DATA / k).exists()},
            "counts": {"structures": len(self.structures), "by_kind": dict(by_kind), "by_klass": dict(Counter(s.get("klass") for s in self.structures)),
                       "crossings": len(xs), "parallel_runs": len(self.crossings) - len(xs), "crossings_with_published_relation": sum(1 for c in self.crossings if c.get("published")),
                       "crossings_disagreeing_with_published": sum(1 for c in self.crossings if c.get("published") and c["published"].get("agrees_with_model") is False),
                       "crossings_order_unknown": sum(1 for c in self.crossings if c.get("known_order") is False),
                       "crossings_clearance_unresolved": sum(1 for c in self.crossings if c.get("clearance_unresolved")),
                       "profiles": len(self.profiles), "stations": dict(self.station_tally), "stations_future": dict(self.future_tally),
                       "stations_by_name": dict(Counter(by_name.values())), "derived_levels": len(self.derived), "depots": [d["id"] for d in self.depots],
                       "routes": {k: {"length_km": round(r["len"] / 1000, 2), "stations": len(r["sti"]),
                                      "gaps_bridged": r["gaps"], "gap_pairs": r["gap_pairs"], "missing": r["missing"]} for k, r in self.routes.items()}},
            "depth_source_by_kind": {k: dict(v) for k, v in by_src.items()}, "defaults": {"rail_line_depth_m": self.line_defaults, "level_m": LEVEL_M, "same_level_m": SAME_LEVEL_M,
                                                                                         "relation_radius_m": RELATION_RADIUS_M, "measure_adjust_m": MEASURE_ADJ},
            "merged": self.merged, "notes": self.notes, "sources": SOURCES,
            "research": {"stations": {"rows": len(rows), "used": len(self.research_used), "skipped_concourse": len(self.research_skipped), "unused": unused},
                         "structures": {**self.research_struct_log, "overrides": self.research_overrides}, "relations": rel_summary},
            "relations_summary": rel_summary,
            "relation_conflicts": self.relation_conflicts,
            "clearance": {**self.clearance, "moves_by_reason": dict(Counter(m["reason"].split(":")[0] for m in self.clearance["moves"])),
                          "movers_by_kind": dict(Counter(m["mover"].split(":")[0] for m in self.clearance["moves"])),
                          "structures_adjusted": sum(1 for s in self.structures if s.get("depth_adjustments"))},
            "station_tunnel_check": self.station_check,
            "relation_checks": [{k: x[k] for k in ("id", "statement", "kind", "agrees", "independent", "check", "computed")} for x in rels],
            "largest_separation": [brief(c) for c in sorted(xs, key=lambda c: -c["separation_m"])[:25]],
            "smallest_separation": [brief(c) for c in sorted(xs, key=lambda c: c["separation_m"])[:25]],
            "largest_separation_major": [brief(c) for c in sorted(majors, key=lambda c: -c["separation_m"])[:25]],
            "smallest_separation_major": [brief(c) for c in sorted(majors, key=lambda c: c["separation_m"])[:25]],
            "published_relation_checks": [brief(c) for c in self.crossings if c.get("published")][:60]}


    # ================================================================ 11. README blocks generated from the manifest (never drift)
    def update_readme(self, manifest):
        path = Path(__file__).resolve().parent / "README_underground.md"
        if not path.exists():
            return
        text = path.read_text(encoding="utf-8")
        blocks = {"relations": self._readme_relations(manifest), "clearance": self._readme_clearance(manifest), "counts": self._readme_counts(manifest)}
        changed = False
        for key, body in blocks.items():
            start, end = f"<!-- generated:{key} -->", f"<!-- /generated:{key} -->"
            if start in text and end in text:
                pre, rest = text.split(start, 1)
                _, post = rest.split(end, 1)
                new = pre + start + "\n" + body.strip("\n") + "\n" + end + post
                changed = changed or new != text
                text = new
        if changed:
            path.write_text(text, encoding="utf-8")
            log("  README_underground.md: generated blocks refreshed")

    @staticmethod
    def _readme_relations(m):
        rs = m["relations_summary"]
        conflicts = m["relation_conflicts"]
        checks = {x["id"]: x for x in m["relation_checks"]}
        parts = [f"Current state ({rs['total']} relations, generated by the compiler from structures_manifest.json): {rs['checked']} checked, {rs['agree']} agree, {rs['disagree']} disagree, {rs['unchecked']} unchecked (no crossing, box pair or bore gap to test them against)."]
        if conflicts:
            lines = []
            for c in conflicts:
                lines.append(f"- {c['id']} ({c['issue']}): {checks.get(c['id'], {}).get('statement', '')} — {c.get('detail') or c.get('note') or ''}".rstrip(" —"))
            parts.append("Open conflicts:\n" + "\n".join(lines))
        else:
            parts.append("Open conflicts: none.")
        n_pub = m["counts"]["crossings_with_published_relation"]
        n_dis = m["counts"]["crossings_disagreeing_with_published"]
        parts.append(f"Computed crossings carrying a published relation: {n_pub}; crossings whose drawn order still contradicts their relation: {n_dis}"
                     + (" (these are listed under clearance.unresolved with the reason)." if n_dis else "."))
        parts.append(f"Checks by basis: {', '.join(f'{k} {v}' for k, v in rs['by_basis'].items())}; independent checks {rs['independent_checks']}, consistency-only {rs['consistency_only']}.")
        return "\n\n".join(parts)

    @staticmethod
    def _readme_clearance(m):
        c = m["clearance"]
        parts = [f"Last run: {c['pairs_checked']} crossing / parallel pairs of major structures checked per round, {c['rounds']} round(s); {c['conflicts_first_round']} conflicts "
                 f"at the start (envelopes through each other, or order against a published relation), {c['conflicts_last_round']} in the last round; {len(c['moves'])} local adjustments on {c['structures_adjusted']} structures "
                 f"({', '.join(f'{k} {v}' for k, v in c['movers_by_kind'].items()) or 'none'}); by reason: {', '.join(f'{k} {v}' for k, v in c['moves_by_reason'].items()) or 'none'}; "
                 f"{c['already_clear']} cleared by an earlier move; {len(c['unresolved'])} left as drawn; crossings marked adjusted: {c.get('crossings_adjusted', 0)}."]
        if c["unresolved"]:
            by = Counter(u["reason"].split(" (")[0].split(":")[0] for u in c["unresolved"])
            parts.append("Left as drawn, by reason: " + "; ".join(f"{k} ({v})" for k, v in by.most_common()) + ".")
        return "\n\n".join(parts)

    @staticmethod
    def _readme_counts(m):
        k = m["counts"]
        bk = k["by_kind"]
        ds = m["depth_source_by_kind"]
        tot = Counter()
        for v in ds.values():
            tot.update(v)
        return (f"Last run ({m['built'][:10]}, {m['seconds']} s): {k['structures']:,} structures — " + ", ".join(f"{kind} {n:,}" for kind, n in sorted(bk.items(), key=lambda x: -x[1])) +
                f"; {k['crossings']:,} crossings + {k['parallel_runs']} parallel runs; {k['profiles']} profiles; station boxes {dict(k['stations'])} + not-yet-open {dict(k['stations_future'])}; "
                f"depth_source over all structures: " + ", ".join(f"{s} {n:,}" for s, n in tot.most_common()) + ".")


def main():
    global QUIET
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(UG_DIR), help="output folder (default data/twin/underground)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    QUIET = a.quiet
    return Compiler(a.out).run()


QUIET = False
if __name__ == "__main__":
    sys.exit(main())
