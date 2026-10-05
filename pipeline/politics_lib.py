"""politics_lib -- ecological join of Census / GHS small-area population to electoral divisions.

Official inputs only:
  data/raw/society_population_area.json  SingStat Census/GHS residents by subzone: ethnic group,
                                          age band, dwelling type (2000/2010/2015/2020/2025)
  data/geo/subzones.geojson               URA Master Plan subzone polygons (332)
  data/geo/electoral_boundaries.geojson   ELD electoral divisions, GE2020 and GE2025
  data/geo/hdb_blocks.geojson             HDB block footprints with dwelling-unit counts
  data/raw/politics_elections*.json       ELD results and registers of electors

Method (every number it emits is DERIVED and must be labelled so on screen):
  1. Each subzone's residents are split across the electoral divisions it intersects. A subzone
     wholly inside one division goes there entire. A split subzone is apportioned by the share of
     its HDB dwelling units on each side (the HDB layer carries unit counts per block); where a
     split subzone has no HDB blocks, by land-area share. Slivers under 0.5% of a subzone's area
     are ignored and the remaining shares are re-normalised to one.
  2. Division totals are the sums of those apportioned counts, so a division's ethnic / age /
     dwelling mix is a weighted average of its subzones' published mixes.
  3. Census cells SingStat suppresses ("-") are treated as zero; the residents lost this way are
     reported (they are ~0.2% nationally).
This describes PLACES, not voters: residents include Permanent Residents and children, who do not
vote, and a correlation across 30-odd divisions is an ecological one. The Ethnic Integration
Policy also keeps HDB estates near the national mix, which compresses the spread on purpose.
"""
import json, os, re, math, collections
from shapely.geometry import shape
from shapely.strtree import STRtree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEO = os.path.join(ROOT, "data", "geo")
RAW = os.path.join(ROOT, "data", "raw")
SLIVER = 0.005
ETH = ("Chinese", "Malays", "Indians", "Others")


def _norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def _parent(s):
    return re.sub(r"\s*-\s*Total$", "", s, flags=re.I).strip().upper()


def _band_lo(b):
    m = re.match(r"^\s*(\d+)", str(b))
    return int(m.group(1)) if m else None


def area_tables(year):
    """-> {(PLANNING_AREA, SUBZONE): {"eth":{...}, "age":{lo:count}, "dwell":{...}}} for one Census year."""
    pa = json.load(open(os.path.join(RAW, "society_population_area.json")))["data"]
    out = collections.defaultdict(lambda: {"eth": {}, "age": {}, "dwell": {}})
    suppressed = 0
    for r in pa.get("ethnic_sex_by_area", {}).get(year, []):
        if r.get("sex") != "Total" or " > " not in r["area"]:
            continue
        p, s = r["area"].split(" > ", 1)
        if r["value"] is None:
            suppressed += 1
        out[(_parent(p), s.strip().upper())]["eth"][r["ethnic"]] = r["value"] or 0.0
    for r in pa.get("age_sex_by_area", {}).get(year, []):
        if r.get("sex") != "Total" or " > " not in r["area"]:
            continue
        p, s = r["area"].split(" > ", 1)
        lo = _band_lo(r["age_band"])
        if lo is None:
            continue
        out[(_parent(p), s.strip().upper())]["age"][lo] = r["value"] or 0.0
    for r in pa.get("dwelling_type_by_area", {}).get(year, []):
        if " > " not in r["area"]:
            continue
        if r.get("dwelling_type") == "HDB Dwellings" and r.get("hdb_room_type", "Total") != "Total":
            continue
        p, s = r["area"].split(" > ", 1)
        out[(_parent(p), s.strip().upper())]["dwell"][r["dwelling_type"]] = r["value"] or 0.0
    return dict(out), suppressed


def _load_geo():
    sz = json.load(open(os.path.join(GEO, "subzones.geojson")))["features"]
    eb = json.load(open(os.path.join(GEO, "electoral_boundaries.geojson")))["features"]
    hb = json.load(open(os.path.join(GEO, "hdb_blocks.geojson")))["features"]
    subz = [(shape(f["geometry"]), (f["properties"]["planning_area"].upper(), f["properties"]["name"].upper()))
            for f in sz]
    hdb = [(shape(f["geometry"]).representative_point(), float(f["properties"].get("units") or 0)) for f in hb]
    return subz, eb, hdb


def allocate(year, geo=None):
    """Apportion one Census year's subzone counts into that election year's divisions.
    Returns (divisions: {NAME: {"residents", "eth":{}, "age":{}, "dwell":{}, "split_share"}}, diag)."""
    tables, suppressed = area_tables(str(year))
    subz, eb, hdb = geo or _load_geo()
    divs = [(shape(f["geometry"]), f["properties"]["name"].upper()) for f in eb
            if int(f["properties"].get("election_year") or 0) == int(year)]
    dtree = STRtree([g for g, _ in divs])
    htree = STRtree([p for p, _ in hdb])
    out = {n: {"residents": 0.0, "eth": collections.Counter(), "age": collections.Counter(),
               "dwell": collections.Counter(), "split_res": 0.0} for _, n in divs}
    diag = {"subzones": len(subz), "matched": 0, "unmatched": [], "split_subzones": 0, "hdb_weighted": 0,
            "area_weighted": 0, "residents_total": 0.0, "residents_allocated": 0.0, "suppressed_cells": suppressed,
            "divisions": len(divs)}
    for g, key in subz:
        t = tables.get(key)
        if not t:
            diag["unmatched"].append(key)
            continue
        diag["matched"] += 1
        res = t["eth"].get("Total", 0.0)
        diag["residents_total"] += res
        fr = {}
        for i in dtree.query(g):
            dg, name = divs[i]
            inter = dg.intersection(g)
            if inter.is_empty:
                continue
            a = inter.area / (g.area or 1)
            if a >= SLIVER:
                fr[name] = (a, inter)
        if not fr:
            continue
        if len(fr) == 1:
            shares = {next(iter(fr)): 1.0}
        else:
            diag["split_subzones"] += 1
            pts = [hdb[j] for j in htree.query(g) if g.contains(hdb[j][0])]
            units = sum(u for _, u in pts)
            if units > 0:
                diag["hdb_weighted"] += 1
                shares = {n: sum(u for p, u in pts if inter.contains(p)) / units for n, (a, inter) in fr.items()}
                if sum(shares.values()) <= 0:
                    shares = {n: a for n, (a, _) in fr.items()}
            else:
                diag["area_weighted"] += 1
                shares = {n: a for n, (a, _) in fr.items()}
            tot = sum(shares.values()) or 1
            shares = {n: v / tot for n, v in shares.items()}
        for n, w in shares.items():
            if w <= 0:
                continue
            d = out[n]
            d["residents"] += res * w
            if len(shares) > 1:
                d["split_res"] += res * w
            for k, v in t["eth"].items():
                d["eth"][k] += v * w
            for k, v in t["age"].items():
                d["age"][k] += v * w
            for k, v in t["dwell"].items():
                d["dwell"][k] += v * w
            diag["residents_allocated"] += res * w
    for d in out.values():
        d["split_share"] = d["split_res"] / d["residents"] * 100 if d["residents"] else None
    return out, diag


def mix(d):
    """Percent shares for one division dict. Dwelling labels vary by Census vintage
    ("Condominium" / "Condominiums" / "Condo- Miniums"), so they are matched by substring."""
    T = d["eth"].get("Total") or d["residents"] or 0
    A = sum(v for k, v in d["age"].items()) if d["age"] else 0
    dw = {"total": 0.0, "hdb": 0.0, "condo": 0.0, "landed": 0.0}
    for k, v in d["dwell"].items():
        kl = str(k).lower()
        if kl == "total": dw["total"] += v
        elif "hdb" in kl: dw["hdb"] += v
        elif "condo" in kl or "apartment" in kl: dw["condo"] += v
        elif "landed" in kl: dw["landed"] += v
    pct = lambda v, t: (v / t * 100) if t else None
    m = {e: pct(d["eth"].get(e, 0), T) for e in ETH}
    m["under20"] = pct(sum(v for k, v in d["age"].items() if k < 20), A)
    m["age65"] = pct(sum(v for k, v in d["age"].items() if k >= 65), A)
    m["hdb"] = pct(dw["hdb"], dw["total"])
    m["condo"] = pct(dw["condo"], dw["total"])
    m["landed"] = pct(dw["landed"], dw["total"])
    return m


def franchise(year, EL, TO):
    """Population -> citizens -> electors -> votes for one GE, from SingStat residency and
    citizen-age series and ELD's registers. Electors cover only the constituencies in ELD's
    turnout file (an uncontested GRC has no row), and the function says how many that is."""
    pop = json.load(open(os.path.join(RAW, "society_population.json")))["data"]
    ci, cz = pop.get("core_indicators", {}), pop.get("citizens_by_age_ethnic_sex", {})

    def last(k, src):
        pts = [p for p in ((src.get(k) or {}).get("points") or [])
               if str(p.get("t", "")).isdigit() and int(p["t"]) <= int(year) and p.get("v") not in (None, "")]
        return (float(pts[-1]["v"]), pts[-1]["t"]) if pts else (None, None)

    total, t_pop = last("Total Population", ci)
    cit, _ = last("Singapore Citizen Population", ci)
    pr, _ = last("Permanent Resident Population", ci)
    nr, _ = last("Non-Resident Population", ci)
    # SingStat dropped the "s" in this row label in its 2026 release ("Total Citizen > ..."); values are identical
    tc = "Total Citizens" if "Total Citizens > 0 - 4 Years" in cz else "Total Citizen"
    u20 = [last(f"{tc} > {b}", cz)[0] for b in ("0 - 4 Years", "5 - 9 Years", "10 - 14 Years", "15 - 19 Years")]
    under20 = sum(v for v in u20 if v is not None) if all(v is not None for v in u20) else None
    eth = {e: last(k, cz)[0] for e, k in (("Chinese", "Total Chinese"), ("Malays", "Total Malays"),
                                          ("Indians", "Total Indians"), ("Others", "Other Ethnic Groups (Total)"))}
    tro = [r for r in TO if str(r.get("year")) == str(year)]
    electors = sum(float(r.get("no_of_registered_electors") or 0) for r in tro)
    rejected = sum(float(r.get("no_of_rejected_votes") or 0) for r in tro)
    votes = sum(float(r.get("vote_count") or 0) for r in EL if str(r.get("year")) == str(year))
    return {"year": year, "pop_year": t_pop, "total": total, "citizens": cit, "pr": pr, "nonres": nr,
            "citizens_under20": under20, "citizens_eth": eth, "electors": electors, "rejected": rejected,
            "valid_votes": votes, "constituencies_in_file": len({r["constituency"] for r in tro})}


def results(year, EL, TO):
    """ELD results for one GE, keyed by normalised constituency name."""
    by = collections.defaultdict(list)
    for r in EL:
        if str(r.get("year")) == str(year):
            by[_norm(r["constituency"])].append(r)
    el = {_norm(r["constituency"]): float(r.get("no_of_registered_electors") or 0) for r in TO if str(r.get("year")) == str(year)}
    rej = {_norm(r["constituency"]): float(r.get("no_of_rejected_votes") or 0) for r in TO if str(r.get("year")) == str(year)}
    out = {}
    for k, rs in by.items():
        rs = sorted(rs, key=lambda r: -(float(r.get("vote_count") or 0)))
        votes = sum(float(r.get("vote_count") or 0) for r in rs)
        win = rs[0]
        pap = next((float(r.get("vote_percentage") or 0) * 100 for r in rs if r.get("party") == "PAP"), None)
        contested = len(rs) > 1 and votes > 0
        out[k] = {"name": win["constituency"], "type": str(win.get("constituency_type", "")).upper(),
                  "won_by": win.get("party"), "win_pct": float(win.get("vote_percentage") or 0) * 100 if contested else None,
                  "pap_pct": pap if contested else None,
                  "margin": (float(rs[0].get("vote_percentage") or 0) - float(rs[1].get("vote_percentage") or 0)) * 100 if contested else None,
                  "contested": contested, "electors": el.get(k), "votes": votes,
                  "turnout": ((votes + rej.get(k, 0)) / el[k] * 100) if el.get(k) else None}
    return out


def pearson(xs, ys):
    pts = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    n = len(pts)
    if n < 3:
        return None, n
    mx = sum(p[0] for p in pts) / n
    my = sum(p[1] for p in pts) / n
    sxy = sum((x - mx) * (y - my) for x, y in pts)
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    syy = sum((y - my) ** 2 for _, y in pts)
    return (sxy / math.sqrt(sxx * syy) if sxx > 0 and syy > 0 else None), n


def join(year, EL, TO, geo=None):
    """Rows for one election: division mix + result, plus diagnostics."""
    alloc, diag = allocate(year, geo)
    res = results(year, EL, TO)
    rows = []
    for name, d in alloc.items():
        m = mix(d)
        r = res.get(_norm(name), {})
        rows.append({"division": name.title().replace("-", "-"), **m, "residents": d["residents"],
                     "split_share": d["split_share"], **{k: r.get(k) for k in
                     ("type", "won_by", "pap_pct", "win_pct", "margin", "contested", "electors", "turnout", "votes")}})
    diag["no_result"] = [r["division"] for r in rows if not r.get("won_by")]
    return rows, diag


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(ROOT, "pipeline", "build"))
    import _util as u
    EL, TO = u.rows("politics_elections"), u.rows("politics_elections_turnout")
    geo = _load_geo()
    for y in (2025, 2020):
        rows, diag = join(y, EL, TO, geo)
        print(f"\n== GE{y}: {diag['divisions']} divisions, {diag['matched']}/{diag['subzones']} subzones matched, "
              f"{diag['split_subzones']} split ({diag['hdb_weighted']} HDB-weighted, {diag['area_weighted']} area), "
              f"residents {diag['residents_allocated']:,.0f}/{diag['residents_total']:,.0f}, "
              f"suppressed cells {diag['suppressed_cells']}, no result: {diag['no_result']}, unmatched: {diag['unmatched']}")
        c = [r for r in rows if r["contested"]]
        for v in ("Chinese", "Malays", "Indians", "Others", "under20", "age65", "hdb", "condo", "landed"):
            r1, n = pearson([r[v] for r in c], [r["pap_pct"] for r in c])
            r2, _ = pearson([r[v] for r in c], [r["turnout"] for r in c])
            f = lambda x: "  n/a" if x is None else f"{x:+.2f}"
            print(f"   {v:8} vs PAP%  r={f(r1)}   vs turnout r={f(r2)}   (n={n})")
        for r in sorted(c, key=lambda r: r["pap_pct"])[:4] + sorted(c, key=lambda r: -r["pap_pct"])[:3]:
            print(f"   {r['division'][:30]:30} PAP {r['pap_pct']:5.1f} turnout {r['turnout']:5.1f}  C {r['Chinese']:4.1f} M {r['Malays']:4.1f} I {r['Indians']:4.1f}  HDB {r['hdb']:4.1f} 65+ {r['age65']:4.1f} res {r['residents']:,.0f} el {r['electors'] or 0:,.0f} split {r['split_share'] or 0:.0f}%")
