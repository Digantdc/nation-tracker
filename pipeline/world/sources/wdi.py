"""World Bank: World Development Indicators (CC BY 4.0) and Worldwide Governance Indicators, for the 30 countries.

Read through the Bank's own Data360 service (one call per indicator, 6 at a time, about 15 seconds in all).
An indicator that fails, or comes back for fewer countries than last time, keeps its previous copy and is listed in
`kept`, so one bad answer never blanks a column. Taiwan is not in WDI (it is in the governance set); its figures come from
pipeline/world/curated_tw.json.
"""
import os, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor
os.environ["SGNT_COUNTRY"] = "world"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(os.path.dirname(HERE)), os.path.dirname(HERE)]
import common as C          # noqa: E402
import spec                 # noqa: E402

API = "https://data360api.worldbank.org/data360/data"
FROM, TO = 2004, int(C.today()[:4])
TTL = int(os.environ.get("SGNT_TTL", 20 * 3600))


def pull(db, code, areas, keep=lambda r: True):
    out, skip = {}, 0
    while True:
        q = urllib.parse.urlencode({"DATABASE_ID": db, "INDICATOR": code, "REF_AREA": ",".join(areas),
                                    "timePeriodFrom": FROM, "timePeriodTo": TO, "skip": skip})
        js = C.get_json(f"{API}?{q}", ttl=TTL, retries=3, timeout=30, verbose=False)
        rows = js.get("value") or []
        for r in rows:
            v = C.num(r.get("OBS_VALUE"))
            if v is not None and r.get("REF_AREA") in spec.ISO3 and keep(r):
                out.setdefault(spec.ISO3[r["REF_AREA"]], {})[str(r["TIME_PERIOD"])[:4]] = v
        skip += len(rows)
        if not rows or skip >= (js.get("count") or 0):
            return out


def total_only(r):
    """Some indicators are also published by sex or age; keep the whole-population row."""
    return r.get("SEX") in (None, "", "_T", "_Z") and r.get("AGE") in (None, "", "_T", "_Z") or r.get("_solo")


def main():
    areas = [c["iso3"] for c in spec.COUNTRIES]
    jobs = [(k, "WB_WDI", "WB_WDI_" + code, lo, hi) for k, (code, lo, hi) in spec.WDI.items()]
    jobs += [(k, "WB_WGI", code, 0, 100) for k, code in spec.WGI.items()]
    old = (C.load_raw("wdi") or {}).get("data") or {}

    def one(j):
        k, db, code, lo, hi = j
        try:
            got = pull(db, code, areas, (lambda r: r.get("COMP_BREAKDOWN_1") == "WGI_SC") if db == "WB_WGI" else (lambda r: True))
        except Exception as e:                                        # noqa: BLE001 — one bad series must not stop the rest
            return k, None, f"{type(e).__name__}: {str(e)[:120]}"
        for cid in got:
            got[cid] = {y: v for y, v in got[cid].items() if lo <= v <= hi}
        return k, {cid: s for cid, s in got.items() if s}, None

    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, jobs))
    data, kept = {}, []
    for k, got, err in res:
        prev = old.get(k) or {}
        if got is None or len(got) < 0.9 * len(prev):
            if prev:
                data[k] = prev
            kept.append(f"{k} ({err or f'{len(got)} countries, had {len(prev)}'})")
        else:
            data[k] = got
    if kept:
        print("  kept the previous copy of:", "; ".join(kept))
    thin = [f"{k} {len(v)}" for k, v in data.items() if len(v) < 26]
    print(f"  {len(data)} series · under 26 countries: {', '.join(thin) or 'none'}")
    C.save_raw("wdi", data, sources=[
        {"name": "World Bank, World Development Indicators (CC BY 4.0)", "url": "https://datacatalog.worldbank.org/search/dataset/0037712"},
        {"name": "World Bank, Worldwide Governance Indicators", "url": "https://www.worldbank.org/en/publication/worldwide-governance-indicators"}],
        notes=[f"kept previous copy: {x}" for x in kept])
    missing = [k for k in list(spec.WDI) + list(spec.WGI) if not data.get(k)]
    if missing:
        sys.exit("no data at all for: " + ", ".join(missing))


if __name__ == "__main__":
    main()
