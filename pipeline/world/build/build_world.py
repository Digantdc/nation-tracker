"""web/data/world/world.json (30 countries: the latest numbers, their yardsticks and the words built from them) and
web/data/world/hist.json (the same measures by year since 2004, loaded only when a chart needs them)."""
import json, os, re, sys
os.environ["SGNT_COUNTRY"] = "world"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), os.path.dirname(HERE)]
import common as C          # noqa: E402
import rules                # noqa: E402
import spec                 # noqa: E402

FROM = 2004


def latest(series, before=None):
    ys = sorted(y for y in (series or {}) if before is None or y <= before)
    return [series[ys[-1]], ys[-1]] if ys else None


def assemble(wdi, live, tw):
    """{country: {measure: [value, period, source note or None]}} and {measure: {country: {year: value}}}."""
    val, hist = {c["id"]: {} for c in spec.COUNTRIES}, {}
    for k, by in wdi.items():
        for cid, s in by.items():
            val[cid][k] = latest(s)
        hist[k] = {cid: dict(s) for cid, s in by.items()}
    for k, d in tw["data"].items():
        val["tw"][k] = [d["v"], d["t"]]
    for cid, m in live["now"].items():
        for k, v in m.items():
            val[cid][k] = [v[0], (v[1] or "")[:7] or None]
    for k, by in live["hist"].items():
        hist[k] = {cid: dict(s) for cid, s in by.items()}
    # ---- derived
    for cid, m in val.items():
        g = lambda k: (m.get(k) or [None])[0]                          # noqa: E731
        t = lambda k: (m.get(k) or [None, None])[1]                    # noqa: E731
        if g("y10") is not None and g("cpi") is not None:
            m["real10"] = [g("y10") - g("cpi"), t("cpi")]
        if g("growth") is not None and g("cpi") is not None:
            m["nominal"] = [g("growth") + g("cpi"), t("growth")]
            if g("debt") is not None and g("budget") is not None:
                m["drift"] = [rules.drift(g("debt"), g("budget"), g("growth"), g("cpi")), t("debt")]
            if g("y10") is not None:
                m["room"] = [g("growth") + g("cpi") - g("y10"), t("growth")]
        if g("working") and g("age65"):
            m["support"] = [g("working") / g("age65"), t("age65")]
        mg, pp = wdi["migr"].get(cid, {}), wdi["pop"].get(cid, {})
        ys = [y for y in sorted(mg) if pp.get(y)][-10:]
        if len(ys) >= 8:
            m["migr1000"] = [sum(mg[y] / pp[y] * 1000 for y in ys) / len(ys), f"{ys[0]}–{ys[-1]}"]
    pc = wdi.get("growth_pc", {})
    for cid in val:
        # Taiwan has no per-head series: national growth over the same ten years, less the change in head count, is not on
        # file, so it uses whole-economy growth and says so
        s = pc.get(cid) or (live["hist"].get("growth", {}).get(cid) if cid == "tw" else None)
        if s:
            full = {y: v for y, v in s.items() if y < C.today()[:4]}
            v = rules.pct_a_year(full)
            if v is not None:
                val[cid]["catchup"] = [v, f"{sorted(full)[-10:][0]}–{sorted(full)[-1]}"]
    hist["support"] = {c: {y: hist["working"][c][y] / v for y, v in s.items() if hist["working"].get(c, {}).get(y)} for c, s in hist["age65"].items()}
    hist["migr1000"] = {c: {y: v / hist["pop"][c][y] * 1000 for y, v in s.items() if hist["pop"].get(c, {}).get(y)} for c, s in hist["migr"].items()}
    fn = hist["fuelnet"] = {}
    for c in hist["fuel_x"]:
        for y, fx in hist["fuel_x"][c].items():
            try:
                fn.setdefault(c, {})[y] = rules.fuel_net(fx, hist["fuel_m"][c][y], hist["goods_x"][c][y], hist["goods_m"][c][y], hist["gdp_usd"][c][y])
            except KeyError:
                continue
        if (c, "fuelnet") in spec.DROP:
            fn.pop(c, None)
        elif fn.get(c):
            val[c]["fuelnet"] = latest(fn[c])
    hist["real10"] = {c: {y: v - hist["cpi"][c][y] for y, v in s.items() if hist["cpi"].get(c, {}).get(y) is not None} for c, s in hist["y10"].items()}
    return val, hist


def ranks(val, k, up):
    """{country: 1..n}, 1 = best where a direction exists (up 1 / -1), else largest first."""
    have = [(m[k][0], cid) for cid, m in val.items() if m.get(k)]
    have.sort(key=lambda p: p[0], reverse=up >= 0)
    return {cid: i + 1 for i, (_, cid) in enumerate(have)}


def caveats():
    """spec.CAVEATS with the two China shares worked out from this site's own China pages, so the note can never disagree with
    the page it links to. A share that cannot be worked out drops its sentence, not the note."""
    share = {}
    try:
        cn = os.path.join(C.ROOT, "web", "data", "cn")
        gdp = json.load(open(os.path.join(cn, "_basis.json")))["gdp"]                                  # CN¥ million by year
        tile = lambda tab, name: next(k for b in json.load(open(os.path.join(cn, tab + ".json")))["blocks"] if b["type"] == "kpis"   # noqa: E731
                                      for k in b["items"] if k["label"] == name)
        for key, tab, name in (("cn_debt", "balance", "Explicit government debt"), ("cn_deficit", "pnl", "Headline deficit (NPC)")):
            k = tile(tab, name)
            year = re.search(r"20\d\d", str(k.get("asof")))
            if k["unit"] == "CN¥tn" and year and gdp.get(year[0]):
                share[key] = f"{float(k['value']) * 1e6 / gdp[year[0]] * 100:.0f}"
    except (OSError, ValueError, KeyError, StopIteration) as e:
        print(f"  China shares not worked out ({type(e).__name__}: {e})")
    out = {}
    for key, v in spec.CAVEATS.items():
        t = " ".join(s for s in re.split(r"(?<=\.) ", v["t"]) if not re.search(r"\{(\w+)\}", s) or re.search(r"\{(\w+)\}", s)[1] in share)
        out[key] = {**v, "t": t.format(**share) if t else ""}
    return {k: v for k, v in out.items() if v["t"]}


def line_crossings(cid, m, hist):
    """Lines this country crossed since the year before its latest reading. Monthly and quarterly series are compared with the
    previous year's average, which is what the yearly history holds."""
    out = []
    for k in dict.fromkeys(r[0] for r in rules.LINES):
        if not m.get(k) or not m[k][1]:
            continue
        year = str(int(str(m[k][1])[:4]) - 1)
        if k == "room":
            g, p, y = (hist[s].get(cid, {}).get(year) for s in ("growth", "cpi", "y10"))
            was = g + p - y if None not in (g, p, y) else None
        else:
            was = hist[k].get(cid, {}).get(year)
        hit = rules.crossed(k, was, m[k][0])
        if hit:
            line, text, side = hit
            out.append({"id": cid, "k": k, "was": rnd(was), "wasT": year, "to": rnd(m[k][0]), "toT": m[k][1], "line": line, "side": side, "t": text})
    return out


ORD = lambda n: f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"   # noqa: E731


def main():
    wdi, live, tw = C.raw_data("wdi"), C.raw_data("live"), json.load(open(os.path.join(os.path.dirname(HERE), "curated_tw.json")))
    if not wdi or not live:
        sys.exit("run the world fetchers first: ./run_all.sh --country world --fetch-only")
    val, hist = assemble(wdi, live, tw)
    rk = {k: ranks(val, k, m.get("up", 0)) for k, m in spec.METRICS.items()}
    us = {k: val["us"][k][0] for k in ("gdppc", "catchup")}
    rows, moves, notes = [], [], caveats()
    for c in spec.COUNTRIES:
        cid, m = c["id"], val[c["id"]]
        x = {k: v[0] for k, v in m.items() if v}
        x.update({f"rank_{k}": ORD(r[cid]) for k, r in rk.items() if cid in r}, us_catchup=us["catchup"])
        s10 = hist["support"].get(cid, {}).get(str(int(max(hist["support"].get(cid) or {"0": 0})) - 10))
        if s10 and s10 > x["support"]:
            x["support10"] = s10
        n = {k: len(r) for k, r in rk.items()}
        worst = lambda k: rk[k][cid] / n[k] if k in rk and cid in rk[k] else 0.5                          # noqa: E731
        best = lambda k: 1 - (rk[k][cid] - 1) / n[k] if k in rk and cid in rk[k] else 0.5                 # noqa: E731
        muted = {k for i, k in spec.MUTED if i == cid}
        strong = rules.points(rules.STRENGTH, x, best, muted)
        weak = rules.points(rules.PRESSURE, x, worst, muted)
        label = lambda k: spec.METRICS[k]["l"]                                                             # noqa: E731
        strong = rules.fill(strong, "strong", x, best, muted, label, {p["k"] for p in weak})
        weak = rules.fill(weak, "weak", x, worst, muted, label, {p["k"] for p in strong})
        moves += [mv for mv in line_crossings(cid, m, hist) if mv["k"] not in muted]
        kind = rules.kind(lambda k: us["gdppc"] if k == "us_gdppc" else us["catchup"] if k == "us_catchup" else x.get(k))
        rows.append({
            "id": cid, "iso3": c["iso3"], "flag": c["flag"], "name": c["name"], "short": c["short"], "region": c["region"], "ccy": c["ccy"],
            "cockpit": c["cockpit"], "kind": kind, "line": rules.sentence(strong, weak), "strong": strong, "weak": weak,
            "m": {k: [rnd(v[0]), v[1]] for k, v in m.items() if v and k in SHOW},
            "st": {k: s for k in spec.METRICS if k in x and k not in muted and (s := rules.status(k, x[k]))},   # a muted number has a note instead of a verdict
            "rk": {k: r[cid] for k, r in rk.items() if cid in r},
            "note": {k: v for (i, k), v in notes.items() if i == cid}, "pe": live.get("pe", {}).get(cid),
            "bond": live.get("bond", {}).get(cid), "mute": [k for i, k in spec.MUTED if i == cid]})
    counts = {q: {"k": k, "n": sum(1 for m in val.values() if m.get(k) and test(m[k][0], us)), "of": sum(1 for m in val.values() if m.get(k)), "t": t}
              for q, (k, test, t) in rules.COUNTS.items()}
    headline = (f"{counts['people']['n']} of {len(rows)} countries have too few births to hold steady, {counts['state']['n']} run a budget gap over 3% of GDP, "
                f"and {counts['staying']['n']} import over half of their energy.")
    moves.sort(key=lambda r: (r["side"] != "worse", spec.MOVE_ORDER.index(r["k"]), -abs(r["to"] - r["was"])))
    doc = {
        "meta": {"generated": C.now_sgt(), "n": len(rows), "headline": headline, "live_asof": C.load_raw("live")["_meta"]["retrieved"][:16],
                 "cuts": rules.CUTS, "lines": [{"k": r[0], "v": r[1], "worse": r[4]} for r in rules.LINES], "kinds": [{"k": k, "t": t, "why": w} for k, t, w, _ in rules.TYPES],
                 "sources": C.raw_sources("wdi", "live") + [{"name": d["src"], "url": d["url"]} for d in {v["src"]: v for v in tw["data"].values()}.values()]},
        "questions": [{**q, "count": counts[q["k"]]} for q in spec.QUESTIONS], "moves": moves, "metrics": {k: {**v, "n": len(rk[k])} for k, v in spec.METRICS.items()}, "countries": rows}
    write("world.json", doc)
    years = [str(y) for y in range(FROM, int(C.today()[:4]) + 1)]
    h = {k: {c: [rnd(s.get(y)) for y in years] for c, s in hist[k].items()} for k in HIST if k in hist}
    write("hist.json", {"meta": {"generated": C.now_sgt(), "sources": []}, "years": years, "s": h})
    return rows


HIST = ["gdppc", "growth", "cpi", "y10", "real10", "debt", "budget", "ca", "trade", "fuelnet", "tfr", "age65", "support", "migr1000", "energy", "rnd", "law", "stable", "manuf", "hitech"]
SHOW = set(spec.METRICS) | {"agri", "industry", "services", "cons", "gov", "invest", "exports", "imports", "nominal", "gov", "y2", "revenue", "health", "edu", "power", "co2"}


def rnd(v):
    if v is None:
        return None
    a = abs(v)
    return round(v, 3 if a < 1 else 2 if a < 100 else 1 if a < 1000 else 0)


def write(name, doc):
    p = os.path.join(C.WEB, name)
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, p)
    print(f"  web/data/world/{name}  ({os.path.getsize(p) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
