"""Tier 3 — official places → pois/pois.json + pois/categories.json (CONTRACT §3.7 + Additions) and heritage/{sites,conservation_areas}.json.
Official records first; then OSM items (data/twin/osm_pois.json, re-read at merge time) not within 60 m of an official record of the
same category. Official points join to the OSM building footprint that contains them (else nearest within 25 m) → `bld`.
Official records are de-duplicated before the OSM pass (one cat + one normalised name within 60 m → one place, dropped ids in
`props.also`; national monuments → one point per gazetted monument); `remerge()` repeats dedupe + OSM merge from the files on disk."""
from __future__ import annotations
import json, math, re
from collections import Counter, defaultdict

import shapely
from shapely.geometry import shape, Point
from shapely.strtree import STRtree

from . import common as C
from .datasets import BY_SLUG, src

OUT = C.DATA / "pois"
HER = C.DATA / "heritage"
MERGE_M = 60
BLD_M = 25
DEDUPE_M = 60                        # official records of one cat sharing a normalised name within this distance are one place
DEDUPE_BY_NAME_ONLY = {"monument"}   # several gazetted polygons per monument: one point per name whatever the spread
MERGE_PROPS = ("facilities", "programmes", "tel", "hci_code", "centre_code", "hours_hall", "hours_field")   # joined with ' · ' when they differ
DEG = 1 / 111000.0
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")     # contact e-mails are never written (repo hygiene)

CATS = {  # cat: (label, icon, colour)
    "police": ("Police", "shield", "#1f5fbf"), "fire": ("Fire & rescue", "flame", "#d7263d"), "hospital": ("Hospital", "hospital", "#e04f5f"),
    "polyclinic": ("Polyclinic", "stethoscope", "#e8766f"), "clinic": ("Clinic", "cross", "#f2a0a0"), "school": ("School", "school", "#f2b134"),
    "preschool": ("Pre-school", "child", "#f7d08a"), "university": ("University / tertiary", "graduation", "#c98a1a"),
    "government": ("Government", "building", "#5b6b8a"), "embassy": ("Embassy", "flag", "#7a4ea3"), "court": ("Court", "gavel", "#4a4a6a"),
    "worship": ("Place of worship", "pray", "#9b7bd1"), "hawker": ("Hawker centre / market", "utensils", "#ff8c42"), "library": ("Library", "book", "#2a9d8f"),
    "community_club": ("Community club", "users", "#43aa8b"), "sports": ("Sports facility", "dumbbell", "#4cc9f0"), "mall": ("Mall", "bag", "#f72585"),
    "hotel": ("Hotel", "bed", "#b5179e"), "museum": ("Museum", "museum", "#8d6e63"), "monument": ("Monument / heritage", "monument", "#a67c52"),
    "attraction": ("Attraction", "star", "#ffb703"), "checkpoint": ("Checkpoint", "checkpoint", "#6c757d"), "military": ("Military", "military", "#556b2f"),
    "office": ("Office", "briefcase", "#8a8f99"), "transport": ("Transport hub", "bus", "#3a86ff"),
}


def addr(p, blk="ADDRESSBLOCKHOUSENUMBER", street="ADDRESSSTREETNAME", bldg="ADDRESSBUILDINGNAME", postal="ADDRESSPOSTALCODE", unit=None, floor=None):
    parts = []
    if C.clean(p.get(blk)) or C.clean(p.get(street)):
        parts.append(" ".join(x for x in (C.clean(p.get(blk)), C.title(p.get(street))) if x))
    if floor and unit and C.clean(p.get(floor)) and C.clean(p.get(unit)):
        parts.append(f"#{C.clean(p.get(floor))}-{C.clean(p.get(unit))}")
    elif unit and C.clean(p.get(unit)):
        u = C.clean(p.get(unit)); parts.append(u if u.startswith("#") else f"#{u}")
    if bldg and C.clean(p.get(bldg)):
        parts.append(C.title(p.get(bldg)))
    s = ", ".join(parts)
    pc = C.clean(p.get(postal)) if postal else None
    if pc and re.match(r"^\d{6}$", pc):
        s = f"{s}, {pc}" if s else f"Singapore {pc}"
    return s or None


def coords(f, p, x="LANDXADDRESSPOINT", y="LANDYADDRESSPOINT"):
    pt = C.point_of(f.get("geometry"))
    if pt and C.in_bbox(*pt):
        return pt
    if p.get(x) is not None and p.get(y) is not None and C.fnum(p.get(x)) and C.fnum(p.get(y)):
        lon, lat = C.svy21_to_wgs84(C.fnum(p.get(x)), C.fnum(p.get(y)))
        if C.in_bbox(lon, lat):
            return lon, lat
    return None


def strip_html(s):
    if not s:
        return None
    s = re.sub(r"<[^>]+>", " ", str(s))
    s = C.clean(re.sub(r"\s+", " ", s))
    return s


class Builder:
    def __init__(self):
        self.recs, self.counts, self.skipped = [], Counter(), {}
        self.heritage = []

    def feats(self, slug):
        d = BY_SLUG[slug]
        raw = C.cached(d["id"])
        if raw is None:
            C.manifest_update(slug, dataset_id=d["id"], agency=d["agency"], status="skipped", note="not downloaded")
            self.skipped[slug] = "not downloaded"
            return None
        if d["fmt"] == "csv":
            return C.dgs_open.parse_csv(raw)
        return C.load_geojson(raw)

    def add(self, slug, i, n, cat, sub, pt, a, props, **extra):
        if not n or not pt:
            return False
        lon, lat = pt
        if not C.in_bbox(lon, lat):
            self.counts[f"{slug}_outside_bbox"] += 1
            return False
        props = {k: v for k, v in (props or {}).items() if v not in (None, "", "na", "NA", "-") and not (isinstance(v, str) and EMAIL.search(v))}
        self.recs.append({"id": f"{slug}_{i}", "n": n, "cat": cat, "sub": sub, "lon": round(lon, 7), "lat": round(lat, 7), "a": a,
                          "src": src(slug), "bld": None, "official": True, "props": props, **extra})
        self.counts[slug] += 1
        return True

    def done(self, slug, outputs=("data/twin/pois/pois.json", "data/twin/pois/categories.json"), note=None):
        C.manifest_update(slug, rows=self.counts[slug], outputs=list(outputs), built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=note)
        C.log(f"{slug}: {self.counts[slug]} records")

    # ------------------------------------------------------------------ datasets
    def spf(self):
        fs = self.feats("spf")
        if fs is None: return
        for i, f in enumerate(fs):
            p = C.props_of(f); n = C.clean(p.get("DEPARTMENT"))
            low = (n or "").lower()
            sub = ("Neighbourhood Police Centre" if "police centre" in low else "Neighbourhood Police Post" if "police post" in low
                   else "Police Division HQ" if "division" in low else "Police establishment")
            self.add("spf", i, n, "police", sub, coords(f, p), addr(p, "HSE_BLK_NO", "STREET_NAME", "BUILDING_NAME", "POSTAL_CODE", unit="UNIT"),
                     {"division": p.get("TYPE"), "hours": p.get("OPERATING_HOURS"), "tel": p.get("TELEPHONE")})
        self.done("spf")

    def scdf(self):
        for slug, sub in (("fire_stations", "Fire Station"), ("scdf_hq", "SCDF HQ / training establishment")):
            fs = self.feats(slug)
            if fs is None: continue
            for i, f in enumerate(fs):
                p = C.props_of(f)
                a = C.clean(p.get("ADDRESS")); pc = C.clean(p.get("POSTALCODE"))
                if a and pc and pc not in a: a = f"{a}, {pc}"
                self.add(slug, i, C.clean(p.get("NAME")), "fire", sub, coords(f, p), a, {"contact": p.get("DESCRIPTION")})
            self.done(slug)

    def health(self):
        fs = self.feats("polyclinics")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f)
                self.add("polyclinics", i, C.clean(p.get("NAME")), "polyclinic", "Polyclinic", coords(f, p),
                         f"{C.clean(p.get('ADDRESS'))}, {C.clean(p.get('POSTALCODE'))}" if p.get("ADDRESS") else None, {"tel": p.get("CONTACTNUMBER")})
            self.done("polyclinics", note="dataset lists vaccination polyclinics only (8) — OSM fills the rest of the polyclinics")
        fs = self.feats("chas_clinics")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f)
                pt = coords(f, p, "X_COORDINATE", "Y_COORDINATE")
                lic = {"MC": "Medical clinic", "DC": "Dental clinic"}.get(C.clean(p.get("LICENCE_TYPE")) or "", "Clinic")
                self.add("chas_clinics", i, C.title(p.get("HCI_NAME")), "clinic", f"{lic} (CHAS)", pt,
                         addr(p, "BLK_HSE_NO", "STREET_NAME", "BUILDING_NAME", "POSTAL_CD", unit="UNIT_NO", floor="FLOOR_NO"),
                         {"programmes": p.get("CLINIC_PROGRAMME_CODE"), "tel": p.get("HCI_TEL"), "hci_code": p.get("HCI_CODE")})
            self.done("chas_clinics")

    def schools(self, geocoder):
        rows = self.feats("moe_schools")
        if rows is None: return
        unmatched = []
        how = Counter()
        for i, r in enumerate(rows):
            n = C.title(r.get("school_name"))
            pc = C.clean(r.get("postal_code"))
            pt, method = geocoder(pc, n, C.clean(r.get("address")))
            how[method] += 1
            if not pt:
                unmatched.append(f"{n} ({pc})")
                continue
            lvl = C.title(r.get("mainlevel_code")) or "School"
            self.add("moe_schools", i, n, "school", lvl, pt, f"{C.title(r.get('address'))}, {pc}" if pc else C.title(r.get("address")),
                     {"type": C.title(r.get("type_code")), "nature": C.title(r.get("nature_code")), "zone": C.title(r.get("zone_code")),
                      "planning_area": C.title(r.get("dgp_code")), "url": C.clean(r.get("url_address")), "mrt": C.clean(r.get("mrt_desc")),
                      "sap": r.get("sap_ind") == "Yes" or None, "autonomous": r.get("autonomous_ind") == "Yes" or None, "ip": r.get("ip_ind") == "Yes" or None,
                      "gifted": r.get("gifted_ind") == "Yes" or None, "session": C.title(r.get("session_code")), "geocode": method})
        self.done("moe_schools", note=f"geocoded {self.counts['moe_schools']}/{len(rows)}: {dict(how)}; unmatched: {'; '.join(unmatched)[:1500]}")
        self.school_geocode = {"total": len(rows), "methods": dict(how), "unmatched": unmatched}

    def preschools(self):
        fs = self.feats("preschools")
        if fs is None: return
        for i, f in enumerate(fs):
            p = C.props_of(f)
            self.add("preschools", i, C.title(p.get("CENTRE_NAME")), "preschool", "Pre-school (ECDA)", coords(f, p), None, {"centre_code": p.get("CENTRE_CODE")})
        self.done("preschools")

    def libraries(self):
        fs = self.feats("libraries")
        if fs is None: return
        for i, f in enumerate(fs):
            p = C.props_of(f)
            self.add("libraries", i, C.clean(p.get("NAME")), "library", "Public library (NLB)", coords(f, p), addr(p), {"url": p.get("HYPERLINK"), "code": p.get("DESCRIPTION")})
        self.done("libraries")

    def community(self):
        fs = self.feats("community_clubs")
        if fs is None: return
        for i, f in enumerate(fs):
            p = C.props_of(f)
            d = C.clean(p.get("DESCRIPTION")) or ""
            sub = "PAssion WaVe outlet" if "wave" in d.lower() else "Community club (PA)"
            self.add("community_clubs", i, C.clean(p.get("NAME")), "community_club", sub, coords(f, p), addr(p, unit="ADDRESSUNITNUMBER", floor="ADDRESSFLOORNUMBER"), {"url": p.get("HYPERLINK")})
        self.done("community_clubs")

    def hawkers(self):
        fs = self.feats("hawker_centres")
        if fs is None: return
        for i, f in enumerate(fs):
            p = C.props_of(f)
            self.add("hawker_centres", i, C.clean(p.get("NAME")), "hawker", "Hawker centre / market (NEA)", coords(f, p), addr(p),
                     {"status": p.get("STATUS"), "note": p.get("DESCRIPTION"), "photo": p.get("PHOTOURL"), "stalls_food": C.fnum(p.get("NO_OF_FOOD_STALLS")), "stalls_market": C.fnum(p.get("NO_OF_MARKET_STALLS"))})
        self.done("hawker_centres")

    def sports(self):
        fs = self.feats("sportsg")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f)
                self.add("sportsg", i, C.clean(p.get("VENUE")), "sports", "Sport centre (SportSG)", coords(f, p), addr(p, postal="POSTAL_CODE"), {"url": p.get("DETAILS")})
            self.done("sportsg")
        fs = self.feats("dus_sport")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f)
                self.add("dus_sport", i, C.title(p.get("SCHOOL_NAME")), "sports", "School sports facility (Dual-Use Scheme)", coords(f, p),
                         addr(p, "HOUSE_BLOCK_NO", "ROAD_NAME", None, "POSTAL_CODE"),
                         {"facilities": p.get("FACILITIES"), "hours_hall": p.get("SPORTS_HALL_OPERATING_HRS"), "hours_field": p.get("CHARGEABLE_FIELD_OPERATING_HRS")})
            self.done("dus_sport")

    def heritage_layers(self):
        fs = self.feats("historic_sites")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f); pt = coords(f, p)
                if not pt: continue
                self.heritage.append({"id": f"nhb_{i}", "n": C.clean(p.get("NAME")), "lon": round(pt[0], 7), "lat": round(pt[1], 7), "desc": strip_html(p.get("DESCRIPTION")),
                                      "src": src("historic_sites"), "url": C.clean(p.get("HYPERLINK")), "photo": C.clean(p.get("PHOTOURL")), "a": addr(p), "kind": "historic_site"})
            C.manifest_update("historic_sites", rows=len(fs), outputs=["data/twin/heritage/sites.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        fs = self.feats("monuments")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f); g = f.get("geometry"); pt = C.point_of(g)
                if not pt: continue
                n = C.title(p.get("NAME"))
                try:
                    area = round(shape(g).area / (DEG * DEG * 1.0), 0)  # deg² → m² (≈ at the equator)
                except Exception:  # noqa: BLE001
                    area = None
                self.heritage.append({"id": f"monument_{i}", "n": n, "lon": round(pt[0], 7), "lat": round(pt[1], 7), "desc": None, "src": src("monuments"), "url": None,
                                      "kind": "monument", "monument_no": p.get("MONU_NUM"), "area_m2": area, "polygon": g})
                self.add("monuments", i, n, "monument", "National Monument (gazetted)", pt, None, {"monument_no": p.get("MONU_NUM"), "area_m2": area})
            self.done("monuments", outputs=("data/twin/pois/pois.json", "data/twin/heritage/sites.json"))
        fs = self.feats("unesco")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f); g = f.get("geometry"); pt = C.point_of(g)
                if not pt: continue
                self.heritage.append({"id": f"unesco_{i}", "n": C.title(p.get("NAME")) or "Singapore Botanic Gardens", "lon": round(pt[0], 7), "lat": round(pt[1], 7), "desc": None,
                                      "src": src("unesco"), "url": None, "kind": "unesco", "polygon": g})
            C.manifest_update("unesco", rows=len(fs), outputs=["data/twin/heritage/sites.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        fs = self.feats("conservation_areas")
        if fs is not None:
            feats = []
            for i, f in enumerate(fs):
                p = C.props_of(f)
                if not f.get("geometry"): continue
                feats.append({"type": "Feature", "geometry": f["geometry"], "properties": {"id": f"cons_{i}", "n": C.title(p.get("NAME")), "kind": "conservation_area", "src": src("conservation_areas")}})
            nb = C.write_json(HER / "conservation_areas.json", {"type": "FeatureCollection", "src": src("conservation_areas"), "features": feats})
            C.manifest_update("conservation_areas", rows=len(feats), bytes=nb, outputs=["data/twin/heritage/conservation_areas.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
            C.log(f"conservation_areas: {len(feats)} polygons")
        nb = C.write_json(HER / "sites.json", self.heritage)   # CONTRACT Addition: plain array [{id,n,lon,lat,desc,src,url,kind}]
        C.log(f"heritage/sites.json: {len(self.heritage)} sites")

    def tourism(self):
        fs = self.feats("attractions")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f)
                pt = coords(f, p)
                if not pt and C.fnum(p.get("LATITUDE")) and C.fnum(p.get("LONGTITUDE") or p.get("LONGITUDE")):
                    pt = (C.fnum(p.get("LONGTITUDE") or p.get("LONGITUDE")), C.fnum(p.get("LATITUDE")))
                a = C.clean(p.get("ADDRESS")); pc = C.clean(p.get("POSTALCODE"))
                self.add("attractions", i, C.clean(p.get("PAGETITLE")), "attraction", "Attraction (STB, 2018)", pt, f"{a}, {pc}" if a and pc and pc not in a else a,
                         {"overview": strip_html(p.get("OVERVIEW")), "url": p.get("URL_PATH"), "image": p.get("IMAGE_PATH"), "hours": p.get("OPENING_HOURS")})
            self.done("attractions")
        fs = self.feats("hotels")
        if fs is not None:
            for i, f in enumerate(fs):
                p = C.props_of(f)
                self.add("hotels", i, C.title(p.get("NAME")), "hotel", "Licensed hotel", coords(f, p), addr(p, postal="POSTALCODE"),
                         {"rooms": C.fnum(p.get("TOTALROOMS")), "url": p.get("HYPERLINK")})   # KEEPERNAME (licensee, may be a person) deliberately not kept
            self.done("hotels")

    def government(self):
        for slug, sub in (("social_service_offices", "Social Service Office (MSF)"), ("nea_offices", "NEA office"), ("cpf_centres", "CPF Service Centre"), ("hdb_branches", "HDB Branch")):
            fs = self.feats(slug)
            if fs is None: continue
            for i, f in enumerate(fs):
                p = C.props_of(f)
                n = C.clean(p.get("NAME")) or C.clean(p.get("OFFICE_NAME")) or C.clean(p.get("BRANCH_NAME")) or sub
                self.add(slug, i, n, "government", sub, coords(f, p), addr(p, unit="ADDRESSUNITNUMBER", floor="ADDRESSFLOORNUMBER") or C.clean(p.get("ADDRESS")),
                         {"url": p.get("HYPERLINK"), "hours": p.get("OPERATING_HOURS") or p.get("DESCRIPTION")})
            self.done(slug)


# ---------------------------------------------------------------- geocoding + building join from OSM raw
def load_buildings():
    """OSM building polygons (id, geometry) + postcode → centroids; from data/twin/raw/osm/buildings.ndjson (lane E1 extract)."""
    path = C.DATA / "raw/osm/buildings.ndjson"
    geoms, ids, by_postal = [], [], defaultdict(list)
    if not path.exists():
        return None, [], by_postal
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            g = r.get("g")
            if not g or g["type"] not in ("Polygon", "MultiPolygon"):
                continue
            try:
                s = shape(g)
            except Exception:  # noqa: BLE001
                continue
            ids.append(r["id"]); geoms.append(s)
            pc = (r.get("t") or {}).get("addr:postcode")
            if pc:
                pc = re.sub(r"\D", "", pc)
                if len(pc) == 6:
                    by_postal[pc].append((len(ids) - 1, s.area))
    tree = STRtree(geoms) if geoms else None
    return tree, (ids, geoms), by_postal


def norm_name(s, drop_brackets=False):
    s = (s or "").upper().replace("&", " AND ").replace("'", "")
    s = re.sub(r"\bST\.?\s", "SAINT ", s); s = re.sub(r"\bGOVT\.?\b", "GOVERNMENT", s); s = re.sub(r"\bMETHODIST\b", "METHODIST", s)
    s = re.sub(r"\(.*?\)", " ", s) if drop_brackets else s.replace("(", " ").replace(")", " ")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    s = re.sub(r"\b(PRI|SEC|JR|JC|SCH)\b", lambda m: {"SCH": "SCHOOL", "PRI": "PRIMARY", "SEC": "SECONDARY", "JR": "JUNIOR", "JC": "JUNIOR COLLEGE"}[m.group(1)], s)
    s = re.sub(r"\b(THE|SCHOOL|SINGAPORE)\b", " ", s)
    return re.sub(r"\s+", "", s)


# ---------------------------------------------------------------- official dedupe + OSM merge (shared by build() and remerge())
def dedupe_key(n):
    """'PCF Sparkletots Preschool @ Boon Lay Blk 207 (DS)' → 'PCFSPARKLETOTSPRESCHOOLBOONLAYBLK207DS': case, spacing and punctuation
    ignored; bracket words kept ('(DS)' and '(KN)' at one address are different licensed services, not duplicates)."""
    return re.sub(r"[^A-Z0-9]", "", (n or "").upper().replace("&", " AND "))


def dist_m(a, b):
    return math.hypot((a["lon"] - b["lon"]) * 111320.0 * math.cos(math.radians(1.3)), (a["lat"] - b["lat"]) * 110574.0)


def absorb(keeper, other):
    """fold a duplicate official record into its keeper: its id → props.also; a missing address / building / prop is filled from it;
    MERGE_PROPS that differ (two licences' tel + hci_code, two DUS facility lists) are joined with ' · ' — nothing is lost."""
    p, q = keeper["props"], other["props"]
    also = p.setdefault("also", [])
    if other["id"] not in also:
        also.append(other["id"])
    for k in ("a", "bld"):
        if keeper.get(k) is None and other.get(k) is not None:
            keeper[k] = other[k]
    for k, v in q.items():
        if k == "also":
            also.extend(x for x in v if x not in also)
        elif k not in p or p[k] in (None, ""):
            p[k] = v
        elif k in MERGE_PROPS and p[k] != v:
            parts = [x.strip() for x in str(p[k]).split(" · ") if x.strip()]
            parts += [x.strip() for x in str(v).split(" · ") if x.strip() and x.strip() not in parts]
            p[k] = " · ".join(parts)


def dedupe_official(recs):
    """Official records of one cat sharing a normalised name within DEDUPE_M collapse to one place: the first id stays, the others
    are listed in its props.also (see absorb). Cats in DEDUPE_BY_NAME_ONLY (national monuments: the URA layer has one polygon per
    gazetted building/site, 171 rows for 85 monuments) collapse by name whatever the spread, keeping the largest polygon's point
    (props.area_m2). Returns (records, merged count per cat)."""
    groups = defaultdict(list)
    for i, r in enumerate(recs):
        if r.get("official"):
            groups[(r["cat"], dedupe_key(r["n"]))].append(i)
    drop, merged = set(), Counter()
    for (cat, key), pool in groups.items():
        if len(pool) < 2 or not key:
            continue
        while len(pool) > 1:
            if cat in DEDUPE_BY_NAME_ONLY:
                k = max(pool, key=lambda i: ((recs[i]["props"].get("area_m2") or 0), -i))
                members, pool = [i for i in pool if i != k], []
            else:
                k = pool[0]
                members = [i for i in pool[1:] if dist_m(recs[k], recs[i]) <= DEDUPE_M]
                pool = [i for i in pool[1:] if i not in members]
            for i in members:
                absorb(recs[k], recs[i]); drop.add(i); merged[cat] += 1
    return [r for i, r in enumerate(recs) if i not in drop], dict(merged)


def merge_and_write(recs, osm_items, *, merged=None, out_dir=None):
    """Official records (already de-duplicated) first, then OSM items not within MERGE_M of an official record of the same cat (the
    official record keeps the absorbed item's id in props.osm_id and inherits its bld when the footprint join found none) →
    pois.json + categories.json in out_dir (default pois/). Returns stats."""
    out_dir = out_dir or OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    official_by_cat = defaultdict(list)
    for r in recs:
        official_by_cat[r["cat"]].append(r)
    trees = {c: (STRtree([Point(r["lon"], r["lat"]) for r in rs]), rs) for c, rs in official_by_cat.items()}
    out = list(recs)
    osm_added, osm_dropped = Counter(), Counter()
    for it in osm_items:
        cat = it["cat"]
        if cat == "school" and (it.get("sub") or "").lower() in ("kindergarten", "childcare", "preschool"):
            cat = "preschool"
        it = dict(it); it["cat"] = cat; it["official"] = False
        it["props"] = {k: v for k, v in (it.get("props") or {}).items() if not (isinstance(v, str) and EMAIL.search(v))}
        t = trees.get(cat)
        if t:
            near = t[0].query(Point(it["lon"], it["lat"]).buffer(MERGE_M * DEG))
            if len(near):
                osm_dropped[cat] += 1
                j = min(near, key=lambda k: (t[1][k]["lon"] - it["lon"]) ** 2 + (t[1][k]["lat"] - it["lat"]) ** 2)
                off = t[1][j]
                off["props"].setdefault("osm_id", it["id"])
                if off["bld"] is None and it.get("bld"):
                    off["bld"] = it["bld"]
                continue
        it.setdefault("src", "OpenStreetMap")
        out.append(it); osm_added[cat] += 1
    cats = {}
    for r in out:
        c = cats.setdefault(r["cat"], {"label": CATS.get(r["cat"], (r["cat"].replace("_", " ").title(), "pin", "#888888"))[0],
                                      "icon": CATS.get(r["cat"], (None, "pin", None))[1], "colour": CATS.get(r["cat"], (None, None, "#888888"))[2], "n": 0, "official": 0, "osm": 0})
        c["n"] += 1; c["official" if r.get("official") else "osm"] += 1
    merged = merged or {}
    nb = C.write_json(out_dir / "pois.json", out)
    nb2 = C.write_json(out_dir / "categories.json", {"v": 1, "n": len(out), "n_official": sum(1 for r in out if r.get("official")), "n_merged": sum(merged.values()),
                                                      "merge_rule": f"official first; OSM items dropped when within {MERGE_M} m of an official record of the same cat",
                                                      "dedupe_rule": f"official records of one cat sharing a normalised name within {DEDUPE_M} m are one place (dropped ids in props.also); "
                                                                     "national monuments are one point per gazetted monument (largest polygon)",
                                                      "src": ["data.gov.sg (Singapore Open Data Licence)", "OpenStreetMap contributors (ODbL)"], "cats": dict(sorted(cats.items()))})
    return {"official": sum(1 for r in out if r.get("official")), "official_merged": merged, "osm_added": sum(osm_added.values()),
            "osm_dropped_near_official": sum(osm_dropped.values()), "total": len(out), "bytes": nb + nb2}


def merge_note(stats):
    m = stats.get("official_merged") or {}
    return (f"official duplicates merged: {sum(m.values())} {m}; OSM added {stats['osm_added']}, absorbed by an official record "
            f"{stats['osm_dropped_near_official']}; total {stats['total']} ({stats['official']} official)")


def remerge(out_dir=None) -> dict:
    """Repeat the official dedupe + OSM merge from the files on disk, no download: the official rows of pois/pois.json (as the last
    `build pois` left them; props.osm_id is re-derived, props.also kept) + data/twin/osm_pois.json, with heritage/sites.json polygon
    areas for the monument keeper. Repairs pois.json / categories.json when the raw downloads have left the dgs_open cache; a
    full `build pois` does the same from the raw data. out_dir other than pois/ = dry run (no manifest entry)."""
    recs = [r for r in json.loads((OUT / "pois.json").read_text(encoding="utf-8")) if r.get("official")]
    n_in = len(recs)
    for r in recs:
        r.setdefault("props", {}).pop("osm_id", None)
    area = {}
    if (HER / "sites.json").exists():
        sites = json.loads((HER / "sites.json").read_text(encoding="utf-8"))
        sites = sites if isinstance(sites, list) else sites.get("sites") or []
        area = {re.sub(r"^monument_", "monuments_", s["id"]): s.get("area_m2") for s in sites if s.get("kind") == "monument"}
    for r in recs:
        if r["cat"] == "monument" and not r["props"].get("area_m2") and area.get(r["id"]):
            r["props"]["area_m2"] = area[r["id"]]
    osm_items = json.loads((C.DATA / "osm_pois.json").read_text(encoding="utf-8")) if (C.DATA / "osm_pois.json").exists() else []
    recs, merged = dedupe_official(recs)
    C.log(f"official dedupe: {n_in} official rows → {len(recs)}; merged {merged}")
    stats = merge_and_write(recs, osm_items, merged=merged, out_dir=out_dir)
    if out_dir is None:
        C.manifest_update("pois_merge", rows=stats["total"], outputs=["data/twin/pois/pois.json", "data/twin/pois/categories.json"],
                          built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note="remerge from disk (raw downloads not needed): " + merge_note(stats))
    C.log("pois remerge:", json.dumps(stats)[:1200])
    return stats


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True); HER.mkdir(parents=True, exist_ok=True)
    b = Builder()
    tree, (bld_ids, bld_geoms), by_postal = load_buildings()
    C.log(f"buildings loaded: {len(bld_ids)} polygons, {len(by_postal)} postcodes")
    osm_items = json.loads((C.DATA / "osm_pois.json").read_text(encoding="utf-8")) if (C.DATA / "osm_pois.json").exists() else []
    osm_schools, osm_schools_nb, osm_schools_lvl = defaultdict(list), defaultdict(list), defaultdict(list)
    lvl = lambda k: re.sub(r"PRIMARY|SECONDARY|JUNIOR|ROAD|GIRLS|BOYS", "", k)
    for it in osm_items:
        if it["cat"] in ("school", "university"):
            osm_schools[norm_name(it["n"])].append(it)
            osm_schools_nb[norm_name(it["n"], True)].append(it)
            osm_schools_lvl[lvl(norm_name(it["n"]))].append(it)
    # OSM buildings by "<housenumber> <street>" for address geocoding, and by name (schools mapped as named buildings only)
    by_addr, bld_names = {}, defaultdict(list)
    path = C.DATA / "raw/osm/buildings.ndjson"
    if path.exists() and bld_ids:
        with open(path, encoding="utf-8") as fh:
            for j, line in enumerate(fh):
                if ('"addr:street"' not in line or '"addr:housenumber"' not in line) and '"name"' not in line:
                    continue
                try:
                    rec = json.loads(line); t = rec.get("t") or {}
                except ValueError:
                    continue
                k = re.sub(r"[^A-Z0-9]", "", (str(t.get("addr:housenumber", "")) + " " + str(t.get("addr:street", ""))).upper().replace("ROAD", "RD").replace("STREET", "ST").replace("AVENUE", "AVE"))
                if k:
                    by_addr.setdefault(k, (t.get("addr:postcode"), line))
                if t.get("name") and re.search(r"school|college|institut", t["name"], re.I):
                    bld_names[norm_name(t["name"])].append(rec.get("g"))

    def geocoder(pc, name, address=None):
        k = norm_name(name)
        if k in osm_schools:                                   # exact school name in OSM (incl. bracket words)
            it = osm_schools[k][0]
            return (it["lon"], it["lat"]), "osm_name"
        if pc and pc in by_postal:                             # OSM building carrying the postal code
            j = max(by_postal[pc], key=lambda t: t[1])[0]
            c = bld_geoms[j].representative_point()
            return (c.x, c.y), "osm_postcode"
        if k in bld_names:                                     # OSM building polygon named like the school
            pt = C.point_of(bld_names[k][0])
            if pt:
                return pt, "osm_building_name"
        k2 = norm_name(name, True)
        if k2 in osm_schools_nb and len(osm_schools_nb[k2]) == 1:   # name without the bracket qualifier, unambiguous
            it = osm_schools_nb[k2][0]
            return (it["lon"], it["lat"]), "osm_name_loose"
        k3 = lvl(k)
        if k3 in osm_schools_lvl and len({x["id"] for x in osm_schools_lvl[k3]}) == 1:   # same campus, level word differs (CHIJ (Kellock) vs CHIJ (Kellock) Primary School)
            it = osm_schools_lvl[k3][0]
            return (it["lon"], it["lat"]), "osm_name_campus"
        if address:
            ka = re.sub(r"[^A-Z0-9]", "", address.upper().replace("ROAD", "RD").replace("STREET", "ST").replace("AVENUE", "AVE"))
            if ka in by_addr:
                g = json.loads(by_addr[ka][1]).get("g")
                pt = C.point_of(g)
                if pt:
                    return pt, "osm_address"
        return None, "unmatched"

    b.spf(); b.scdf(); b.health(); b.schools(geocoder); b.preschools(); b.libraries(); b.community(); b.hawkers(); b.sports()
    b.heritage_layers(); b.tourism(); b.government()
    recs = b.recs
    # ---- building join (contains, else nearest ≤25 m) ----------------------------------------------------------
    joined = 0
    if tree is not None and recs:
        pts = [Point(r["lon"], r["lat"]) for r in recs]
        hit = tree.query(pts, predicate="within")
        for a, j in zip(hit[0], hit[1]):
            if recs[a]["bld"] is None:
                recs[a]["bld"] = bld_ids[j]; joined += 1
        for a, r in enumerate(recs):
            if r["bld"] is None:
                cand = tree.query(pts[a].buffer(BLD_M * DEG))
                if len(cand):
                    j = min(cand, key=lambda k: bld_geoms[k].distance(pts[a]))
                    r["bld"] = bld_ids[j]; joined += 1
    # ---- official dedupe (same cat + normalised name within 60 m; monuments by name) → OSM merge → pois.json + categories.json
    recs, merged = dedupe_official(recs)
    C.log(f"official dedupe: {sum(merged.values())} duplicate official records merged into their twins {merged}")
    stats = merge_and_write(recs, osm_items, merged=merged)
    stats.update({"bld_joined_official": joined, "per_dataset": {k: v for k, v in b.counts.items()}, "skipped": b.skipped,
                  "school_geocode": getattr(b, "school_geocode", None), "heritage_sites": len(b.heritage)})
    C.manifest_update("pois_merge", rows=stats["total"], outputs=["data/twin/pois/pois.json", "data/twin/pois/categories.json"],
                      built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=merge_note(stats))
    C.log("pois:", json.dumps(stats)[:1500])
    return stats
