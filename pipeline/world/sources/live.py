"""The part that moves: growth, inflation, rates, debt, budget and the current account, from TradingView's economics series.

All 30 countries are read from TradingView's scanner, several times over, keeping the freshest answer (see `freshest`). The
Trading Cockpit's nightly file (../sp500-dashboard/web/data/country_macro.json) supplies the 10- and 2-year yields of its 22
markets, because its copy has bad prints removed, and stands in for the rest when the scanner is down. Same series, same
sanity bands on both sites. Every value carries the date of the period it describes.
Yearly history (debt, budget, current account, inflation, growth, 10-year yield) comes from the Cockpit's macro store, and
for the other 8 from the Cockpit's TradingView history reader; without them the previous copy is kept.
"""
import datetime as dt, json, os, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
os.environ["SGNT_COUNTRY"] = "world"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), os.path.dirname(HERE)]
import common as C          # noqa: E402
import spec                 # noqa: E402

COCKPIT = os.environ.get("NT_COCKPIT", os.path.join(os.path.dirname(C.ROOT), "sp500-dashboard"))
SCAN = "https://scanner.tradingview.com/global/scan"
MAX_AGE_DAYS = 7
TENORS = {"y10": "10Y", "y2": "02Y"}
HIST = {"debt": "GDG", "budget": "GBP", "ca": "CAG", "cpi": "IRYY", "growth": "GDPYY", "y10": "10Y"}


def sym(c, suffix):
    """ECONOMICS:<ISO2><suffix>; the euro members' policy rate is the ECB's series, sovereign yields live under TVC."""
    if suffix in TENORS.values():
        return f"TVC:{c['iso2']}{suffix}"
    return f"ECONOMICS:{'EU' if suffix == 'INTR' and c['id'] in spec.EURO else c['iso2']}{suffix}"


def scan_once(tickers):
    body = json.dumps({"symbols": {"tickers": tickers}, "columns": ["close", "time"]}).encode()
    req = urllib.request.Request(SCAN, data=body, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30, context=C.SSL_CTX) as r:
        return {x["s"]: x["d"] for x in json.load(r).get("data", [])}


def freshest(answers, today_ts):
    """One answer per symbol from several reads of the scanner. TradingView serves it from more than one machine and some run
    weeks behind (2026-12-23: 7 of 12 reads still had the ECB rate from before its December rise), so a single read is a coin
    toss. The newest-dated print wins; on a tie, the machine that holds the most newest prints wins. A date in the future is
    a label, not news, and never beats a past one."""
    def at(d):
        return d[1] if d[1] and d[1] <= today_ts else 0
    best = {}
    for a in answers:
        for s, d in a.items():
            best[s] = max(best.get(s, 0), at(d))
    ranked = sorted(answers, key=lambda a: sum(1 for s, d in a.items() if at(d) == best[s] and best[s]), reverse=True)
    out = {}
    for a in ranked:
        for s, d in a.items():
            if s not in out and at(d) == best[s]:
                out[s] = d
    return out


def scan(tickers, reads=10):
    """The scanner read `reads` times (4 at a time), freshest answer kept. Needs at least one good read."""
    def one(_):
        try:
            return scan_once(tickers)
        except Exception:                                              # noqa: BLE001 — other reads cover it
            return None
    with ThreadPoolExecutor(4) as ex:
        answers = [a for a in ex.map(one, range(reads)) if a]
    if not answers:
        raise RuntimeError("no answer from the scanner")
    return freshest(answers, dt.datetime.now(dt.timezone.utc).timestamp())


def day(ts):
    """The period a print describes, or None when the feed dates it in the future (shown as 'latest', never as a date)."""
    d = dt.datetime.fromtimestamp(ts, dt.timezone.utc).date() if ts else None
    return d.isoformat() if d and d <= dt.date.today() else None


def from_cockpit():
    """{id: {key: [value, date]}} for the Cockpit's markets, or {} when its file is missing or stale."""
    p = os.path.join(COCKPIT, "web", "data", "country_macro.json")
    try:
        doc = json.load(open(p))
        age = (dt.date.today() - dt.date.fromisoformat(str(doc["as_of"])[:10])).days
    except (OSError, ValueError, KeyError) as e:
        print(f"  Cockpit macro file not usable ({type(e).__name__}); reading every country from TradingView")
        return {}, None
    if age > MAX_AGE_DAYS:
        print(f"  Cockpit macro file is {age} days old; reading every country from TradingView")
        return {}, None
    out = {}
    for c in spec.COUNTRIES:
        m = (doc.get("markets") or {}).get(c["cockpit"] or "")
        if m:
            out[c["id"]] = {k: [m[ck], m.get(ck + "_asof")] for k, ck in spec.COCKPIT_KEY.items()
                            if isinstance(m.get(ck), (int, float)) and not m.get(ck + "_suspect")}
            for v in out[c["id"]].values():
                v[1] = v[1] if v[1] and v[1] <= C.today() else None
    return out, str(doc["as_of"])[:16]


def from_tv(countries):
    want = {(c["id"], k): sym(c, s) for c in countries for k, s in
            [*((k, v[0]) for k, v in spec.LIVE.items()), *TENORS.items()]}
    got = scan(sorted(set(want.values()))) if want else {}
    out = {}
    for (cid, k), s in want.items():
        v, t = (got.get(s) or [None, None])[:2]
        lo, hi = spec.LIVE[k][1:] if k in spec.LIVE else (-3, 60)
        if isinstance(v, (int, float)) and lo <= v <= hi:
            out.setdefault(cid, {})[k] = [v, day(t)]
    return out


def yearly(series, how):
    """[(date, value)] -> {year: value}: the mean of the year for rates that move daily, the last print of the year otherwise."""
    by = {}
    for d, v in sorted(series):
        if v is not None and v == v and str(d)[:4] >= "2004":
            by.setdefault(str(d)[:4], []).append(float(v))
    return {y: round(sum(a) / len(a) if how == "mean" else a[-1], 3) for y, a in by.items()}


def history(prev, pulled_on=None):
    """Yearly series per measure and country, plus the day the slow part (TradingView's history reader, for the countries the
    Cockpit's store lacks) last ran. That part changes once a year, so it is asked again only after six days."""
    out, notes = {k: dict(v) for k, v in (prev or {}).items()}, []
    want = {sym(c, s): (c["id"], k) for c in spec.COUNTRIES for k, s in HIST.items()}
    rows = {}
    try:
        import pandas as pd
        store = pd.read_parquet(os.path.join(COCKPIT, "data", "macro_history.parquet"))
        store = store[store["symbol"].isin(want)]
        for s, g in store.groupby("symbol"):
            rows[s] = list(zip(g["date"].astype(str), g["close"]))
    except Exception as e:                                             # noqa: BLE001
        notes.append(f"history store not read ({type(e).__name__})")
    missing = sorted(set(want) - set(rows))
    have = all(len(out.get(want[m][1], {}).get(want[m][0], {})) >= 2 for m in missing if want[m] != ("ae", "y10"))
    recent = pulled_on and (dt.date.today() - dt.date.fromisoformat(pulled_on)).days < 6
    if missing and not (have and recent):
        try:
            sys.path.append(os.path.join(COCKPIT, "pipeline"))
            import tv_ws_history
            df = tv_ws_history.pull_daily(missing, n_bars=2600, concurrency=4, timeout=20, retries=1, gap=0.15)
            for s, g in (df.groupby("symbol") if len(df) else []):
                rows[s] = list(zip(g["date"].astype(str), g["close"]))
            pulled_on = C.today()
        except Exception as e:                                         # noqa: BLE001
            notes.append(f"TradingView history not read ({type(e).__name__}: {str(e)[:80]})")
    for s, r in rows.items():
        cid, k = want[s]
        y = yearly(r, "mean" if k in ("cpi", "growth", "y10") else "last")
        if len(y) >= 2:
            out.setdefault(k, {})[cid] = y
    return out, notes, pulled_on


def index_pe():
    """The main share index of each Cockpit market: P/E and where it sits in its own ten-year range (0 = cheapest, 100 = dearest)."""
    try:
        v = json.load(open(os.path.join(COCKPIT, "web", "data", "index_valuation.json")))
    except (OSError, ValueError):
        return {}
    out = {}
    for c in spec.COUNTRIES:
        r = next((x for x in v.get("rows", []) if x.get("market") == c["cockpit"] and x.get("group") == "main" and x.get("pe")), None)
        if r:
            out[c["id"]] = {"name": r["name"], "pe": r["pe"], "med": r.get("pe_med"), "pct": r.get("pe_pct"), "t": str(v.get("as_of"))[:10]}
    return out


def bond_pages():
    """Countries with a page on Bonds & Credit > Invest, and the state's rating shown there (S&P, else Fitch, else Moody's)."""
    try:
        m = json.load(open(os.path.join(os.path.dirname(COCKPIT), "bonds-dashboard", "web", "data", "invest", "world.json")))["markets"]
    except (OSError, ValueError, KeyError):
        return {}
    out = {}
    for c in spec.COUNTRIES:
        row = m.get(c["iso2"])
        if row:
            by = next(((n, row["rating"][k]) for k, n in (("snp", "S&P"), ("fitch", "Fitch"), ("moodys", "Moody's")) if (row.get("rating") or {}).get(k)), None)
            out[c["id"]] = {"c": c["iso2"], **({"r": by[1].get("r"), "o": by[1].get("o"), "by": by[0], "d": by[1].get("d")} if by else {})}
    return out


def newest(*cands):
    """The newest-dated of several [value, date] readings; earlier arguments win ties and undated ones lose to dated ones."""
    c = [x for x in cands if x and x[0] is not None]
    return max(c, key=lambda x: x[1] or "", default=None)       # max() keeps the first of equals


def main():
    old = (C.load_raw("live") or {}).get("data") or {}
    ck, stamp = from_cockpit()
    try:
        tv = from_tv(spec.COUNTRIES)
    except Exception as e:                                             # noqa: BLE001
        print(f"  TradingView scanner failed ({type(e).__name__}: {e}); using the Cockpit's file and the previous copy")
        tv = {}
    now = {}
    for c in spec.COUNTRIES:
        cid = c["id"]
        a, b, o = tv.get(cid, {}), ck.get(cid, {}), (old.get("now") or {}).get(cid, {})
        for k in [*spec.LIVE, *TENORS]:                                # yields: the Cockpit's copy has bad prints removed
            v = (b.get(k) or a.get(k) or o.get(k)) if k in TENORS else newest(a.get(k), b.get(k), o.get(k))
            if v:
                now.setdefault(cid, {})[k] = v
    behind = [f"{cid} {k}" for cid in ck for k in spec.LIVE if ck[cid].get(k) and (now[cid][k][1] or "") > (ck[cid][k][1] or "")]
    if behind:
        print(f"  newer than the Cockpit's nightly file: {', '.join(behind)}")
    hist, notes, pulled_on = history(old.get("hist"), old.get("hist_pulled_on"))
    print(f"  now: {len(now)} countries · history: " + ", ".join(f"{k} {len(v)}" for k, v in hist.items()))
    for n in notes:
        print("  note:", n)
    if len(now) < 25:
        sys.exit(f"only {len(now)} of {len(spec.COUNTRIES)} countries have live figures")
    C.save_raw("live", {"now": now, "hist": hist, "pe": index_pe() or old.get("pe") or {}, "bond": bond_pages() or old.get("bond") or {}, "cockpit_asof": stamp, "hist_pulled_on": pulled_on},
               sources=[{"name": "TradingView economics and government-bond series", "url": "https://www.tradingview.com/markets/world-economy/"}], notes=notes)


if __name__ == "__main__":
    main()
