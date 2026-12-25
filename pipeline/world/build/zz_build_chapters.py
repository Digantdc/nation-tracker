"""web/data/world/chapters.json: the 42 detailed Singapore and China pages, folded into five topics each.

One card per old page: its question, three or four of its own headline numbers, and its most telling chart, cut down from the
page's JSON (built by the other lanes, never re-fetched here). The full page stays one tap away. A pick that no longer
matches its page falls back to the page's first numbers / first chart and is reported, so a renamed tile never blanks a card.
Also draws the two outline maps (planning areas, provinces) as plain SVG paths, simplified to a few KB.
"""
import json, os, re, sys
os.environ["SGNT_COUNTRY"] = "world"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), os.path.dirname(HERE), HERE]
import common as C          # noqa: E402
from build_world import write, rnd   # noqa: E402

WEB = os.path.join(C.ROOT, "web", "data")
TOPICS = [("money", "Money", "How the state earns, spends, owes and builds"), ("economy", "Economy", "What the country makes, moves and charges"),
          ("people", "People", "Who lives there and how well"), ("power", "Power", "Who decides, who defends, what it depends on"),
          ("places", "Places", "One country, many regions")]
# page id: (topic, name, question, [number labels], chart title, how to draw it, {options})
#   line = up to `n` series over time · cols = stacked columns · rank = top `n` bars · map = outline map
SG = [
    ("pnl", "money", "Budget", "Does the state take in more than it spends?", ["Operating revenue", "Total expenditure", "NIRC", "Overall budget balance"], "Revenue, expenditure and the balance", "line", {}),
    ("balance", "money", "Debt and reserves", "What does it owe, and what does it own?", ["Gross government debt", "Issued for spending", "Official foreign reserves", "NIRC to the budget"], "Debt by purpose", "cols", {}),
    ("ministries", "money", "Ministries", "Who gets the money?", ["Total ministry spending", "Largest ministry", "Fastest grower (10y)", "Development share"], "Ministry allocations", "rank", {"n": 8}),
    ("capex", "money", "Building", "What is it building?", ["Development expenditure", "Share of all spending", "% of GDP", "Largest capital ministry"], "Development expenditure by ministry", "rank", {"n": 8}),
    ("targets", "money", "Promises", "Does it deliver what it promises?", ["Targets tracked", "Met", "On Track", "Behind"], "Latest actual as a share of the target", "rank", {"n": 8}),
    ("economy", "economy", "Output and jobs", "How fast is it growing?", ["Nominal GDP", "Real GDP growth", "CPI inflation", "Unemployment"], "Real GDP growth", "cols", {}),
    ("money", "economy", "Currency and rates", "What does money cost?", ["SGD per USD", "10-year SGS", "SORA 3M compounded", "Household debt / GDP"], "Benchmark yields and SORA", "line", {"n": 3}),
    ("portair", "economy", "Port and airport", "How much passes through?", ["Container throughput", "Cargo throughput", "Changi passengers", "Airfreight"], "Container throughput", "line", {}),
    ("transport", "economy", "Cars and COEs", "What does it cost to drive?", ["COE Cat A", "COE Cat B", "Cars per household", "Electric vehicles"], "COE quota premium by category", "line", {"n": 3}),
    ("peers", "economy", "Older peer tables", "How did it look beside nine peers?", ["GDP per head, PPP", "Trade, % of GDP", "Govt spending, % of GDP", "Life expectancy"], "GDP per capita, PPP", "line", {"n": 4}),
    ("population", "people", "Population", "Who lives here?", ["Total population", "Citizens", "Median age", "Total fertility rate"], "Population by residency status", "cols", {}),
    ("income", "people", "Income", "How much do households earn?", ["Median household income", "Per household member", "Gini, after transfers", "Home ownership"], "Median monthly household income", "line", {}),
    ("housing", "people", "Housing", "What does a home cost?", ["HDB Resale Price Index", "Private residential PPI", "Private vacancy rate", "Households in HDB"], "HDB Resale Price Index", "line", {}),
    ("health", "people", "Health", "How long and how well do people live?", ["Life expectancy at birth", "Govt health spend per head", "Doctors per 10,000", "Acute beds per 1,000"], "Life expectancy", "line", {}),
    ("education", "people", "Education", "What does schooling deliver?", ["Education budget", "Spend per primary pupil", "Tertiary-qualified, 25+", "Mean years of schooling"], "Tertiary-qualified share", "line", {}),
    ("politics", "power", "Parliament", "Who holds the vote?", ["PAP vote share", "Elected seats", "Opposition seats", "Turnout"], "National vote share", "line", {"n": 3}),
    ("defence", "power", "Defence", "What does safety cost?", ["Defence budget", "% of GDP", "% of government spending", "10-year growth"], "Defence as a share", "line", {}),
    ("resilience", "power", "Lifelines", "What can it not do without?", ["Food imported", "Electricity from imported gas", "NEWater supplied", "Top-4 export markets"], "Share of non-oil domestic exports", "line", {"n": 3}),
    ("regions", "places", "Planning areas", "Where do people live?", ["Planning areas", "Most populous", "Densest", "Residents mapped"], None, "map", {}),
    ("map", "places", "Map in 3D", "What does the island look like up close?", [], None, "link", {"note": "Every block, train line and constituency, in three dimensions. Loads its own map engine."}),
]
CN = [
    ("pnl", "money", "Budget", "Does the state take in more than it spends?", ["Revenue", "Expenditure", "Headline deficit (NPC)", "Tax share of revenue"], "Revenue and expenditure", "line", {}),
    ("balance", "money", "Debt and reserves", "What does it owe, and what does it hold?", ["Explicit government debt", "Central treasury bonds", "Local government debt", "Official FX reserves"], "The whole explicit stack", "cols", {}),
    ("ministries", "money", "Spending by function", "Where does the money go?", ["Total expenditure", "Largest function", "Fastest grower", "Debt interest"], "Expenditure by function, ", "rank", {"n": 8}),
    ("capex", "money", "Investment", "Is it still building?", ["Fixed-asset investment", "… as % of GDP", "Infrastructure investment", "Land-use-right sales"], "Land sales and the spending they fund", "line", {}),
    ("targets", "money", "Promises", "Does it deliver what it plans?", ["Plan indicators", "Met", "Behind pace", "Work Report targets hit"], "Distance covered from the 2020 base", "rank", {"n": 9}),
    ("economy", "economy", "Output and jobs", "How fast is it growing?", ["GDP", "GDP per head", "Inflation (CPI)", "Unemployment"], "Real GDP growth", "cols", {}),
    ("money", "economy", "Currency and credit", "How much credit is in the system?", ["Yuan per US dollar", "LPR, 1 year", "Loans / GDP", "M2"], "Money and credit as a share of GDP", "line", {"n": 3}),
    ("portair", "economy", "Ports and airports", "How much passes through?", ["Container throughput", "Cargo throughput", "Air passengers", "Airports added"], "Container throughput", "line", {}),
    ("transport", "economy", "Cars and rail", "How do people move?", ["Private cars", "NEV fleet", "Cars per 1,000 people", "Rail network"], "New-energy vehicle output", "cols", {}),
    ("peers", "economy", "Older peer tables", "How did it look beside its peers?", ["GDP, PPP", "Investment", "Manufacturing", "R&D"], "GDP per capita, PPP", "line", {"n": 4}),
    ("people", "people", "Population", "Is the country shrinking?", ["Population", "Fertility rate", "Aged 65+", "Urban share"], "Births and deaths per 1,000 people", "line", {}),
    ("income", "people", "Income", "How much do people earn?", ["Disposable income per head", "Urban ÷ rural", "Engel coefficient", "Gini index"], "Disposable income per person", "line", {"n": 3}),
    ("housing", "people", "Housing", "How deep is the property slump?", ["Real-estate investment", "Floor space sold", "Floor space started", "Property share of investment"], "Floor space sold and started", "line", {}),
    ("health", "people", "Health", "How long and how well do people live?", ["Life expectancy at birth", "Doctors per 1,000", "Health spending", "Paid out of pocket"], "Share of health spending paid out of pocket", "line", {}),
    ("education", "people", "Education and research", "What does schooling deliver?", ["Reach senior secondary", "Tertiary enrolment ratio", "Education spending", "R&D spending"], "R&D intensity", "line", {}),
    ("ethnicity", "people", "Peoples", "Who are the 56 peoples?", ["Han", "Ethnic minorities", "Largest minority", "Most-minority province"], "Minority share of the population by province", "rank", {"n": 8}),
    ("languages", "people", "Languages", "Does everyone share a language?", ["Speak Putonghua", "Target", "Speak a Han dialect", "Illiteracy rate"], "Putonghua penetration rate", "line", {}),
    ("politics", "power", "Party and state", "Who holds power?", ["CPC members", "NPC deputies", "Women deputies", "Minority deputies"], "Party membership", "line", {}),
    ("defence", "power", "Defence", "What does it spend on its forces?", ["2026 defence budget", "% of GDP (derived)", "SIPRI % of GDP", "Active personnel"], "Defence expenditure, the two published", "line", {}),
    ("resilience", "power", "Lifelines", "What can it not do without?", ["Crude oil imported", "Coal share of energy", "Clean energy share", "Wind + solar capacity"], "Coal and clean energy shares", "line", {}),
    ("provinces", "places", "Provinces", "Where is the money made?", ["Province-level units", "Richest per head", "Most populous", "Municipalities"], None, "map", {}),
    ("map", "places", "Map in 3D", "What does the country look like up close?", [], None, "link", {"note": "Provinces, cities and railways in three dimensions. Loads its own map engine."}),
]


def thin(labels, series, most=66):
    """A few dozen points are all a card can show: keep every k-th label and always the newest one."""
    n = len(labels)
    if n <= most:
        return labels, series
    k = -(-n // most)
    idx = sorted({*range(n - 1, -1, -k)})
    return [labels[i] for i in idx], [{**s, "v": [s["v"][i] for i in idx]} for s in series]


def whole(name, blocks):
    """A page's own chart may cut a long name short ("publicly-funded univers (2025)"); its table has the full one."""
    cut = re.match(r"(.{40,}?)( \(\d{4}\))$", name)
    if cut:
        cells = (str(c) for b in blocks if b["type"] == "table" for r in b["rows"] for c in r[:2])
        name = next((c for c in cells if c.startswith(cut[1]) and len(c) > len(cut[1])), cut[1]) + cut[2]
    return name.replace(" -- ", ": ")


def chart_of(blocks, title, how, opt):
    b = next((b for b in blocks if title and str(b.get("title", "")).startswith(title) and b["type"] in ("line", "bar", "rank")), None)
    missed = b is None
    b = b or next((b for b in blocks if b["type"] in ("line", "bar", "rank")), None)
    if b is None:
        return None, True
    if b["type"] == "rank":
        items = [{"n": whole(it["name"], blocks), "v": rnd(it["value"])} for it in b["items"] if it.get("value") is not None]
        return {"how": "rank", "t": b["title"], "u": b.get("unit") or "", "rows": items[: opt.get("n", 8)], "of": len(items)}, missed
    series = [{"n": s.get("name") or b["title"], "v": [rnd(v) if isinstance(v, (int, float)) else None for v in s["values"]]} for s in b["series"]]
    series = [s for s in series if any(v is not None for v in s["v"])]
    if how == "cols" and len(series) > 4:                              # biggest three by latest value, the rest added up
        last = lambda s: next((v for v in reversed(s["v"]) if v is not None), 0) or 0      # noqa: E731
        series.sort(key=lambda s: -abs(last(s)))
        rest = series[3:]
        series = series[:3] + [{"n": f"{len(rest)} others", "v": [rnd(sum(s["v"][i] or 0 for s in rest)) for i in range(len(b["labels"]))]}]
    elif how == "line":
        series = series[: opt.get("n", 3)]
    labels, series = thin([str(x) for x in b["labels"]], series)
    return {"how": "cols" if how == "cols" else "line", "t": b["title"], "u": b.get("unit") or "", "x": labels, "s": series}, missed


def card(cc, base, spec, notes):
    pid, topic, name, q, want, title, how, opt = spec
    out = {"id": pid, "topic": topic, "name": name, "q": q, "href": f"#{pid}" if cc == "sg" else f"#{cc}/{pid}"}
    if how == "link":
        return {**out, "note": opt["note"]}
    try:
        doc = json.load(open(os.path.join(base, f"{pid}.json")))
    except (OSError, ValueError):
        notes.append(f"{cc}/{pid}: page data missing")
        return out
    tiles = {str(k.get("label", "")).strip(): k for b in doc["blocks"] if b["type"] == "kpis" for k in b["items"]}
    got = []
    for lab in want:
        k = tiles.get(lab) or next((t for n, t in tiles.items() if n.startswith(lab)), None)
        if k is None:
            notes.append(f"{cc}/{pid}: no tile '{lab}'")
        elif k.get("value") not in (None, ""):
            got.append(k)
    for k in tiles.values():                                           # an empty or renamed tile is replaced by the page's next one
        if len(got) >= min(4, len(want)):
            break
        if k not in got and k.get("value") not in (None, ""):
            got.append(k)
    out["k"] = [{"l": k["label"], "v": str(k["value"]), "u": k.get("unit") or "", "t": str(k.get("asof") or "")} for k in got[:4]]
    v = next((b for b in doc["blocks"] if b["type"] == "verdict"), None)
    out["say"] = v["title"] if v else name
    if how != "map":
        ch, missed = chart_of(doc["blocks"], title, how, opt)
        if missed:
            notes.append(f"{cc}/{pid}: chart '{title}' not found" + (", using the page's first" if ch else ""))
        if ch:
            out["c"] = ch
    out["asof"] = str((doc.get("meta", {}).get("coverage") or {}).get("end") or "")
    return out


# ---------------------------------------------------------------- outline maps
def simplify(pts, tol):
    """Douglas-Peucker without recursion."""
    keep, stack = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = pts[a], pts[b]
        dx, dy = x2 - x1, y2 - y1
        L = (dx * dx + dy * dy) ** 0.5 or 1e-12
        far, at = 0, None
        for i in range(a + 1, b):
            d = abs(dy * (pts[i][0] - x1) - dx * (pts[i][1] - y1)) / L
            if d > far:
                far, at = d, i
        if at is not None and far > tol:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return [pts[i] for i in sorted(keep)]


def outline(path, name_of, width=640, tol=0.55, small=5.0):
    """[{n, d}] with SVG path data in a `width`-wide box, equirectangular at the map's own middle latitude."""
    import math
    feats = [(name_of(f["properties"]), f["geometry"]) for f in json.load(open(path))["features"]]
    feats = [(n, g) for n, g in feats if n]
    polys = lambda g: g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]     # noqa: E731
    pts = [p for _, g in feats for poly in polys(g) for p in poly[0]]
    x0, x1, y0, y1 = min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)
    kx = math.cos(math.radians((y0 + y1) / 2))
    s = width / ((x1 - x0) * kx)
    to = lambda p: ((p[0] - x0) * kx * s, (y1 - p[1]) * s)              # noqa: E731
    out = []
    for n, g in feats:
        parts = []
        rings = [[to(p) for p in poly[0]] for poly in polys(g)]
        area = lambda r: abs(sum(r[i][0] * r[i + 1][1] - r[i + 1][0] * r[i][1] for i in range(len(r) - 1)) / 2)     # noqa: E731
        biggest = max(area(r) for r in rings)
        for r in rings:
            if area(r) < small and area(r) < biggest:                  # specks under a few pixels are dropped, never a whole region
                continue
            half = len(r) // 2                                         # a closed ring has no end points to hold on to: split it
            q = simplify(r[: half + 1], tol)[:-1] + simplify(r[half:], tol)
            if len(q) >= 4:
                parts.append("M" + "L".join(f"{x:.0f} {y:.0f}" for x, y in q[:-1]) + "Z")
        if parts:
            out.append({"n": n, "d": "".join(parts)})
    return {"w": width, "h": round((y1 - y0) * s), "shapes": out}


def table_of(doc, title):
    b = next(b for b in doc["blocks"] if b["type"] == "table" and str(b.get("title", "")).startswith(title))
    return b["cols"], b["rows"]


def number(v):
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?[\d,]+(?:\.\d+)?", str(v or ""))
    return float(m.group(0).replace(",", "")) if m else None


def maps(notes):
    out = {}
    try:
        cols, rows = table_of(json.load(open(os.path.join(WEB, "regions.json"))), "Planning areas")
        by = {str(r[0]).upper(): r for r in rows}
        m = outline(os.path.join(C.ROOT, "data", "geo", "planning_areas.geojson"), lambda p: p.get("name"))
        pick = [("Density", "People per km²"), ("65+ %", "Aged 65+, %"), ("Δ2015-2025", "Change since 2015, %"), ("Resale S$", "HDB resale price, S$")]
        for sh in m["shapes"]:
            r = by.get(sh["n"].upper())
            sh["n"] = r[0] if r else sh["n"].title()
            sh["v"] = [rnd(number(r[cols.index(c)])) if r and c in cols else None for c, _ in pick]
        out["sg"] = {**m, "m": [t for _, t in pick]}
    except Exception as e:                                             # noqa: BLE001 — a map is an extra, never a blocker
        notes.append(f"sg map skipped ({type(e).__name__}: {e})")
    try:
        cols, rows = table_of(json.load(open(os.path.join(WEB, "cn", "provinces.json"))), "Provinces")
        by = {str(r[0]).strip().lower(): r for r in rows}
        names = {}
        m = outline(os.path.join(C.ROOT, "data", "cn", "geo", "provinces.geojson"), lambda p: p.get("name_en") if str(p.get("name_en", "")).lower() in by else None)
        pick = [("GRP per head 2023", "Output per head, CN¥"), ("Urban share 2023", "Urban share, %"), ("Population change 2014→2023", "Population change since 2014, %"), ("Ethnic minority share, Census 2010", "Ethnic minorities, %")]
        for sh in m["shapes"]:
            r = by[sh["n"].lower()]
            sh["v"] = [rnd(number(r[cols.index(c)])) for c, _ in pick]
            names[sh["n"]] = 1
        if len(names) != len(rows):
            notes.append(f"cn map: {len(names)} of {len(rows)} provinces drawn")
        out["cn"] = {**m, "m": [t for _, t in pick]}
    except Exception as e:                                             # noqa: BLE001
        notes.append(f"cn map skipped ({type(e).__name__}: {e})")
    return out


def main():
    notes = []
    doc = {"meta": {"generated": C.now_sgt(), "sources": []}, "topics": [{"k": k, "t": t, "q": q} for k, t, q in TOPICS],
           "cards": {"sg": [card("sg", WEB, s, notes) for s in SG], "cn": [card("cn", os.path.join(WEB, "cn"), s, notes) for s in CN]}, "maps": maps(notes)}
    for n in notes:
        print("  note:", n)
    write("chapters.json", doc)
    return doc, notes


if __name__ == "__main__":
    main()
