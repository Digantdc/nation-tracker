"""Lane D (money_*) - Household sector balance sheet, quarterly, 20y+.

Source: SingStat M700981 "Household Sector Balance Sheet (End Of Period), Quarterly"
(datasource: MAS), 1995 Q1 - 2026 Q2 -- 31 years, exceeds the 20y floor.
Full asset/liability tree: residential property (public/private split), CPF, deposits,
shares/securities (listed/unlisted/unit trusts), life insurance; mortgage loans
(financial institutions / HDB split), personal loans (motor vehicle / credit card / other).

household_debt_pct_gdp is DERIVED here (liabilities / annual nominal GDP * 100) from two
official series -- not an official SingStat line item. Flagged clearly in the payload and notes.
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


def main():
    bal, d = _table("M700981")

    # derive household debt / GDP (%) if both series present -- liabilities are quarterly,
    # GDP at current market prices is quarterly too (money_gdp.py fetches the same table),
    # but to keep this fetcher self-contained we pull the one row we need directly.
    gdp_js = singstat_table("M015651", ttl=86400)  # GDP At Current Market Prices, By Industry, Quarterly
    gdp_by_t = {}
    for r in gdp_js.get("Data", {}).get("row", []):
        if (r.get("rowText") or "").strip() == "GDP At Current Market Prices":
            for c in r.get("columns", []):
                t, year = _key_to_t(c.get("key", ""))
                if year < FY_START:
                    continue
                v = num(c.get("value"))
                if v is not None:
                    gdp_by_t[t] = v
            break

    liabilities = bal.get("Liabilities", {}).get("points", [])
    debt_pct_gdp = []
    for pt in liabilities:
        g = gdp_by_t.get(pt["t"])
        if g:
            debt_pct_gdp.append({"t": pt["t"], "v": round(pt["v"] / g * 100, 2)})

    n_rows = sum(len(v["points"]) for v in bal.values()) + len(debt_pct_gdp)
    save_raw("money_household", {
        "balance_sheet": bal,
        "household_debt_pct_gdp": debt_pct_gdp,
    }, sources=[
        {"name": d.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700981", "publisher": "SingStat (source: MAS)"},
        {"name": "GDP At Current Market Prices, By Industry, Quarterly", "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M015651", "publisher": "SingStat"},
    ], notes=["household_debt_pct_gdp = Liabilities / (quarterly nominal GDP, not annualised) * 100 -- a DERIVED "
              "ratio computed here from two official series, not a published SingStat line item. Divide by 4x GDP "
              "instead if an annualised-GDP denominator is preferred downstream."])
    print(f"money_household: {n_rows} points across {len(bal)} balance-sheet series + {len(debt_pct_gdp)} derived debt/GDP points")
    ckpt_mark("money_household", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
