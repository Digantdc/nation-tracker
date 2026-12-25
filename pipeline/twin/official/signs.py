"""Tier 1 — LTA signage & street furniture → signs/{traffic_signs,signal_aspects,lampposts,markings}/{tx_ty}.json + signs/sign_codes.json
(CONTRACT Additions 2026-12-24). Every point is clipped to the Singapore grid bbox; raw files are deleted by `etl_official.py purge`."""
from __future__ import annotations
import json, re
from collections import Counter, defaultdict

from . import common as C
from .datasets import BY_SLUG, src

OUT = C.DATA / "signs"
SIGN_SRC = src("traffic_signs")


class PooledTiles:
    """Per-tile rows + per-tile string pools (e.g. `codes`, `types`, `texts`), CONTRACT §2 grid."""

    def __init__(self, folder, row_key, pool_keys):
        self.folder, self.row_key, self.pool_keys = folder, row_key, pool_keys
        self.rows = defaultdict(list)
        self.pools = defaultdict(lambda: {k: {} for k in pool_keys})
        self.dropped = 0
        self.seen = set()

    def add(self, lon, lat, pooled: dict, tail: list):
        if not C.in_bbox(lon, lat):
            self.dropped += 1
            return
        key = C.tile_of(lon, lat)
        dx, dy = C.enc(lon, lat, C.origin(*key))
        idxs = []
        for k in self.pool_keys:
            pool = self.pools[key][k]
            v = pooled[k]
            if v not in pool:
                pool[v] = len(pool)
            idxs.append(pool[v])
        row = [dx, dy, *idxs, *tail]
        sig = (key, tuple(row))
        if sig in self.seen:
            return
        self.seen.add(sig)
        self.rows[key].append(row)

    def write(self, extra=None, tile_extra=None):
        if self.folder.exists():
            for p in self.folder.glob("*.json"):
                p.unlink()
        idx, total = {}, 0
        for (tx, ty), rows in sorted(self.rows.items()):
            obj = {"v": 1, "tx": tx, "ty": ty, "o": C.origin(tx, ty), self.row_key: rows, **(tile_extra or {})}
            for k in self.pool_keys:
                obj[k] = list(self.pools[(tx, ty)][k].keys())
            nb = C.write_json(self.folder / f"{tx}_{ty}.json", obj)
            idx[f"{tx}_{ty}"] = {"n": len(rows), "bytes": nb}
            total += len(rows)
        C.write_json(self.folder / "index.json", {"v": 1, "cell": C.CELL, "o": [C.LON0, C.LAT0], "n": total, "tiles": idx, **(extra or {})})
        return {"tiles": len(idx), "rows": total, "dropped_outside_bbox": self.dropped}


def _bearing(v):
    x = C.fnum(v)
    if x is None:
        return None
    x = x % 360
    return int(round(x))


# ---------------------------------------------------------------- sign catalogue (name from LTA TYP_CD; kind/shape/colour inferred by rule)
RULES = [
    (r"^stop\b", "regulatory", "octagon", "#c8102e", "STOP"),
    (r"give way", "regulatory", "triangle", "#c8102e", "GIVE WAY"),
    (r"^no\b|prohibit|not allowed|speed limit|\bkm/h\b|restrict|height limit|weight limit|width limit|limit\b|^end of|except|only$|^do not", "regulatory", "circle", "#c8102e", None),
    (r"turn left|turn right|keep left|keep right|pass either side|ahead only|compulsory|straight|mini[- ]roundabout|proceed|^left\b|^right\b", "regulatory", "circle", "#1c4fa0", None),
    (r"one[- ]way|dead end|no through|parking|car ?park|bus stop|bus lane|taxi|hospital|zebra|toilet|information|school zone|silver zone|camera|cctv|u-turn|lay-?by|rest area|petrol|hotel|police|fire station", "info", "rect", "#1c4fa0", None),
    (r"ahead|cross ?road|junction|bend|hump|slippery|narrow|steep|children|slow|merg|dual carriageway|road works|works|animal|cyclist|pedestrian|roundabout|signal|danger|caution|curve|dip|uneven|falling|two[- ]way|chevron|hazard|low|bridge|flood|crossing|school|elderly|accident|warning|lane ends|lane closed|road closed|diversion|detour|stop ahead|give way ahead|loose|queue|wind|tunnel", "warning", "triangle", "#c8102e", None),
    (r"expressway|exit|direction|route|destination|\bto\b|distance|town|centre|city|airport|interchange|\bpie\b|\baye\b|\bcte\b|\bkpe\b|\bece\b|\bsle\b|\bbke\b|\btpe\b|\bmce\b|\bkje\b", "directional", "rect", "#0b7a3b", None),
]


# LTA sign-code families (first digit of the code as used in the LTA Traffic Sign dataset; confirmed against the dataset's own
# names: 1xxx = prohibitory, 2xxx = warning, 3xxx = information / confirmation, 4xxx = supplementary plates + directional,
# 5xxx = mandatory, 6xxx = street-name signs). kind/shape/colour per family, refined by the name rules above.
FAMILY = {"1": ("regulatory", "circle", "#c8102e", "prohibitory"), "2": ("warning", "triangle", "#c8102e", "warning"),
          "3": ("info", "rect", "#1c4fa0", "information"), "4": ("info", "rect", "#f4f4f4", "plate"),
          "5": ("regulatory", "circle", "#1c4fa0", "mandatory"), "6": ("info", "rect", "#1b5e20", "street_name")}


def classify(name: str, code: str = ""):
    n = name.lower()
    fam = FAMILY.get((code or "")[:1]) if code and code[:1].isdigit() else None
    for rx, kind, shape, colour, text in RULES:
        if re.search(rx, n):
            if text is None:
                m = re.search(r"\b(\d{2,3})\s*(?:km/?h)?\b", n) if kind == "regulatory" and "speed" in n else None
                text = m.group(1) if m else None
            if fam and fam[3] in ("street_name", "plate") and kind != "directional":
                return fam[0], fam[1], fam[2], text, fam[3]
            if fam and fam[3] == "warning" and kind in ("info", "regulatory"):
                return "warning", "triangle", "#c8102e", text, "warning"
            if fam and fam[3] == "prohibitory" and kind != "regulatory":
                return "regulatory", "circle", "#c8102e", text, "prohibitory"
            if fam and fam[3] == "mandatory":
                return "regulatory", "circle", "#1c4fa0", text, "mandatory"
            return kind, shape, colour, text, (fam[3] if fam else None)
    if fam:
        if fam[3] == "information" and re.search(r"confirmation|place of interest|park & ride", n):
            return "directional", "rect", "#0b7a3b", None, "confirmation"
        return fam[0], fam[1], fam[2], None, fam[3]
    return "other", "rect", "#666666", None, None


_CODE = re.compile(r"^(.*?)\s*\[\s*([A-Za-z0-9./ -]+?)\s*\]\s*$")


def split_code(typ_cd, typ_nam):
    """'Pass Either Side [5011]' → ('Pass Either Side', '5011'); falls back to TYP_NAM as the code."""
    m = _CODE.match(typ_cd or "")
    if m:
        return C.clean(m.group(1)) or (typ_nam or m.group(2)), m.group(2).strip()
    code = C.clean(typ_nam) or C.clean(typ_cd) or "?"
    return C.clean(typ_cd) or code, code


def build() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    stats = {}
    # ---- traffic signs ------------------------------------------------------------------------------------------
    d = BY_SLUG["traffic_signs"]
    raw = C.cached(d["id"])
    if raw:
        feats = C.load_geojson(raw); del raw
        tiles = PooledTiles(OUT / "traffic_signs", "s", ["codes"])
        catalogue, counts = {}, Counter()
        for f in feats:
            g = f.get("geometry")
            if not g or g["type"] != "Point":
                continue
            p = f["properties"]
            name, code = split_code(p.get("TYP_CD"), p.get("TYP_NAM"))
            if code not in catalogue:
                kind, shape, colour, text, fam = classify(name, code)
                catalogue[code] = {"name": name, "kind": kind, "shape": shape, "colour": colour, "text": text, "family": fam}
            counts[code] += 1
            lon, lat = g["coordinates"][:2]
            tiles.add(lon, lat, {"codes": code}, [_bearing(p.get("BEARG_NUM"))])
        del feats
        r = tiles.write({"src": SIGN_SRC, "row": "[dx,dy,codeIdx,bearingDeg|null]"})
        for code, c in catalogue.items():
            c["n"] = counts[code]
        kinds = Counter(c["kind"] for c in catalogue.values())
        nb = C.write_json(OUT / "sign_codes.json", {"v": 1, "src": SIGN_SRC, "note": "name = LTA TYP_CD text; kind/shape/colour/text inferred (inferred: true) from the LTA code family (1xxx prohibitory, 2xxx warning, 3xxx information, 4xxx plates/directional, 5xxx mandatory, 6xxx street-name) refined by name rules; family = that family; codes outside the families → kind other",
                                                   "inferred": True, "n_codes": len(catalogue), "kinds": dict(kinds), "codes": dict(sorted(catalogue.items()))})
        stats["traffic_signs"] = {**r, "codes": len(catalogue), "kinds": dict(kinds), "other_share": round(sum(c["n"] for c in catalogue.values() if c["kind"] == "other") / max(1, sum(counts.values())), 3)}
        C.manifest_update("traffic_signs", rows=r["rows"], outputs=["data/twin/signs/traffic_signs/", "data/twin/signs/sign_codes.json"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                          note=f"{r['tiles']} tiles; {len(catalogue)} sign codes ({dict(kinds)}); sign_codes.json kinds inferred by rule")
        C.log("traffic_signs", json.dumps(stats["traffic_signs"]))
    else:
        C.manifest_update("traffic_signs", status="skipped", note="not downloaded")
    # ---- signal aspects -----------------------------------------------------------------------------------------
    d = BY_SLUG["signal_aspects"]
    raw = C.cached(d["id"])
    if raw:
        feats = C.load_geojson(raw); del raw
        tiles = PooledTiles(OUT / "signal_aspects", "a", ["types"])
        types = Counter()
        for f in feats:
            g = f.get("geometry")
            if not g or g["type"] != "Point":
                continue
            p = f["properties"]
            t = C.clean(p.get("TYP_NAM")) or "Signal"
            types[t] += 1
            lon, lat = g["coordinates"][:2]
            # contract row: [dx,dy,bearingDeg|null,typeIdx] → pooled index goes LAST here
            if not C.in_bbox(lon, lat):
                tiles.dropped += 1; continue
            key = C.tile_of(lon, lat); dx, dy = C.enc(lon, lat, C.origin(*key))
            pool = tiles.pools[key]["types"]
            if t not in pool:
                pool[t] = len(pool)
            row = [dx, dy, _bearing(p.get("BEARG_NUM")), pool[t]]
            sig = (key, tuple(row))
            if sig not in tiles.seen:
                tiles.seen.add(sig); tiles.rows[key].append(row)
        del feats
        r = tiles.write({"src": src("signal_aspects"), "row": "[dx,dy,bearingDeg|null,typeIdx]", "type_counts": dict(types)})
        stats["signal_aspects"] = {**r, "types": dict(types)}
        C.manifest_update("signal_aspects", rows=r["rows"], outputs=["data/twin/signs/signal_aspects/"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=f"{r['tiles']} tiles; types {dict(types)}"[:400])
        C.log("signal_aspects", json.dumps(stats["signal_aspects"])[:400])
    else:
        C.manifest_update("signal_aspects", status="skipped", note="not downloaded")
    # ---- lamp posts ---------------------------------------------------------------------------------------------
    d = BY_SLUG["lampposts"]
    raw = C.cached(d["id"])
    if raw:
        feats = C.load_geojson(raw); del raw
        tiles = PooledTiles(OUT / "lampposts", "l", [])
        for f in feats:
            g = f.get("geometry")
            if not g or g["type"] != "Point":
                continue
            lon, lat = g["coordinates"][:2]
            num = C.clean(f["properties"].get("LAMPPOST_NUM"))
            tiles.add(lon, lat, {}, [num] if num else [])
        del feats
        r = tiles.write({"src": src("lampposts"), "row": "[dx,dy,lamppostNum?]"})
        stats["lampposts"] = r
        C.manifest_update("lampposts", rows=r["rows"], outputs=["data/twin/signs/lampposts/"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"), note=f"{r['tiles']} tiles; 3rd element = LTA lamp post number (string) when present")
        C.log("lampposts", json.dumps(r))
    else:
        C.manifest_update("lampposts", status="skipped", note="not downloaded")
    return stats


def build_markings() -> dict:
    """Word + Arrow markings → signs/markings/{tx_ty}.json {"m":[[dx,dy,textIdx,bearingDeg|null,kindIdx]],"texts":[...],"kinds":["word","arrow"]}."""
    OUT.mkdir(parents=True, exist_ok=True)
    tiles = PooledTiles(OUT / "markings", "m", ["texts"])
    stats, any_ok = {}, False
    for slug, kind_idx in (("word_markings", 0), ("arrow_markings", 1)):
        d = BY_SLUG[slug]
        raw = C.cached(d["id"])
        if not raw:
            C.manifest_update(slug, status="skipped", note="not downloaded")
            continue
        any_ok = True
        feats = C.load_geojson(raw); del raw
        n = 0
        for f in feats:
            g = f.get("geometry")
            if not g:
                continue
            pt = C.point_of(g)
            if not pt:
                continue
            p = f["properties"]
            text = C.clean(p.get("DESC_TXT")) or split_code(p.get("TYP_CD"), p.get("TYP_NAM"))[0] or "?"
            tiles.add(pt[0], pt[1], {"texts": text}, [_bearing(p.get("BEARG_NUM")), kind_idx])
            n += 1
        del feats
        stats[slug] = n
        C.manifest_update(slug, rows=n, outputs=["data/twin/signs/markings/"], built=C.time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    if any_ok:
        r = tiles.write({"src": f"{src('word_markings')} + {src('arrow_markings')}", "row": "[dx,dy,textIdx,bearingDeg|null,kindIdx]", "kinds": ["word", "arrow"]}, tile_extra={"kinds": ["word", "arrow"]})
        stats.update(r)
        C.log("markings", json.dumps(stats))
    return stats
