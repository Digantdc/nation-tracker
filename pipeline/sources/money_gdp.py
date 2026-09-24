"""Lane D (money_*) - GDP by industry (nominal + real), quarterly + annual, per-capita, growth. 20y+.

Source: SingStat, all datasource "Ministry of Trade and Industry" via SingStat.
  M015651  GDP At Current Prices, By Industry, Quarterly        1975-2026
  M015731  GDP At Current Prices, By Industry, Annual           1960-2025
  M015721  GDP In Chained (2015) Dollars, By Industry, Annual   1960-2025   (real, by industry -- annual only;
                                                                              no quarterly chained-by-industry
                                                                              table exists on SingStat -- searched)
  M014811  GDP In Chained (2015) Dollars, expenditure view, Quarterly  1975-2026  (real GDP TOTAL + expenditure
                                                                                     components; used here only
                                                                                     for the aggregate GDP level
                                                                                     to derive quarterly growth)
  M015891  Per Capita GDP In Chained (2015) Dollars, Annual
  M015121  Per Capita GNI And Per Capita GDP At Current Prices, Annual

gdp_growth_pct (YoY and QoQ, from the real/chained aggregate) is DERIVED here from published
levels -- SingStat has no separate "GDP % change" table (unlike CPI, which does). Flagged in notes.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, num, ckpt_mark

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor, not truncating to it


def _key_to_t(key: str):
    parts = key.split()
    year = int(parts[0])
    if len(parts) == 1:
        return str(year), year
    if parts[1].endswith("Q"):
        return f"{year}-Q{parts[1][0]}", year
    MONTHS = {"Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
              "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"}
    return f"{year}-{MONTHS[parts[1]]}", year


def _table(rid: str, start_year: int = FY_START):
    js = singstat_table(rid, ttl=86400)
    d = js.get("Data", {})
    out = {}
    for r in d.get("row", []):
        label = (r.get("rowText") or "").strip()
        pts = []
        for c in r.get("columns", []):
            t, year = _key_to_t(c.get("key", ""))
            if year < start_year:
                continue
            v = num(c.get("value"))
            if v is not None:
                pts.append({"t": t, "v": v})
        pts.sort(key=lambda x: x["t"])
        if pts:
            out[label] = {"seriesNo": r.get("seriesNo"), "unit": r.get("uoM"), "points": pts}
    return out, d


def _pct_change(points: list, lag: int) -> list:
    """points already sorted by t; lag=4 for YoY on quarterly data, lag=1 for QoQ."""
    out = []
    for i in range(lag, len(points)):
        prev, cur = points[i - lag]["v"], points[i]["v"]
        if prev:
            out.append({"t": points[i]["t"], "v": round((cur / prev - 1) * 100, 3)})
    return out


def main():
    industry_current_q, dq = _table("M015651")
    industry_current_a, da = _table("M015731")
    industry_chained_a, dc = _table("M015721")
    expenditure_chained_q, de = _table("M014811")
    per_capita_real, dpr = _table("M015891")
    per_capita_current, dpc = _table("M015121")

    gdp_level_q = expenditure_chained_q.get("GDP In Chained (2015) Dollars", {}).get("points", [])
    growth_yoy = _pct_change(gdp_level_q, 4)
    growth_qoq = _pct_change(gdp_level_q, 1)

    tables = {
        "industry_current_quarterly": industry_current_q,
        "industry_current_annual": industry_current_a,
        "industry_chained_annual": industry_chained_a,
        "expenditure_chained_quarterly": expenditure_chained_q,
        "per_capita_gdp_chained_annual": per_capita_real,
        "per_capita_gdp_gni_current_annual": per_capita_current,
    }
    n_rows = sum(len(v["points"]) for t in tables.values() for v in t.values()) + len(growth_yoy) + len(growth_qoq)
    save_raw("money_gdp", {
        **tables,
        "gdp_growth_pct_yoy": growth_yoy,
        "gdp_growth_pct_qoq": growth_qoq,
    }, sources=[
        {"name": dq.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M015651", "publisher": "SingStat (source: MTI)"},
        {"name": da.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M015731", "publisher": "SingStat (source: MTI)"},
        {"name": dc.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M015721", "publisher": "SingStat (source: MTI)"},
        {"name": de.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M014811", "publisher": "SingStat (source: MTI)"},
        {"name": dpr.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M015891", "publisher": "SingStat (source: MTI)"},
        {"name": dpc.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M015121", "publisher": "SingStat (source: MTI)"},
    ], notes=["gdp_growth_pct_yoy/qoq are DERIVED (% change on the chained-dollar aggregate GDP level from "
              "M014811) -- SingStat has no separate GDP growth-rate table. industry_chained_annual is annual-only; "
              "no quarterly real-GDP-by-industry table exists on SingStat (searched)."])
    print(f"money_gdp: {n_rows} points. tables: " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()) +
          f", growth_yoy={len(growth_yoy)}, growth_qoq={len(growth_qoq)}")
    ckpt_mark("money_gdp", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
