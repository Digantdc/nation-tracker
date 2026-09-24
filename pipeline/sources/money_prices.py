"""Lane D (money_*) - CPI all-items + by major group, headline & MAS core inflation. 20y monthly.

Source: SingStat.
  M213751  CPI (2024=100), Monthly                -- 1961-2026, all-items + full group/sub-group tree
  M213781  CPI % chg YoY (2024=100), Monthly       -- 1961-2026, official YoY inflation (not derived)
  M213891  CPI Additional Indicators, Monthly      -- 1990-2026, MAS Core / Services / Retail&Other Goods /
                                                        Electricity&Gas inflation measures (index + both %chg)

IMPORTANT quirk (verified 2026-09-03): a plain tabledata call on M213751/M213781 only returns a
"default view" of ~22 rows (everything nested under Food) even though the real table has 90+
line items across 11 major CPI groups -- the other groups only surface if you pass a `search=`
keyword. singstat_series() (pipeline/common.py) works around this: pass one search term per major
group and it merges + de-dupes the results. See common.singstat_series docstring for detail.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor, not truncating to it
CPI_GROUP_SEARCHES = ["Food", "Clothing", "Housing", "Household Durables", "Health Care",
                      "Transport", "Communication", "Recreation", "Education", "Miscellaneous"]


def main():
    cpi_index, d1 = singstat_series("M213751", start_year=FY_START, searches=CPI_GROUP_SEARCHES)
    cpi_yoy, d2 = singstat_series("M213781", start_year=FY_START, searches=CPI_GROUP_SEARCHES)
    core, d3 = singstat_series("M213891", start_year=FY_START)

    n_rows = sum(len(v["points"]) for v in cpi_index.values()) + sum(len(v["points"]) for v in cpi_yoy.values()) + sum(len(v["points"]) for v in core.values())
    save_raw("money_prices", {
        "cpi_index": cpi_index, "cpi_yoy_pct": cpi_yoy, "core_and_additional": core,
    }, sources=[
        {"name": d1.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M213751", "publisher": "SingStat"},
        {"name": d2.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M213781", "publisher": "SingStat"},
        {"name": d3.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M213891", "publisher": "SingStat"},
    ], notes=["cpi_index/cpi_yoy_pct keys are '>'-joined ancestry paths (e.g. 'Food > Rice & Cereal "
              "Products > Rice') built from SingStat's row tree; assembled from a base call plus one "
              "search= call per major group (see common.singstat_series) to get past SingStat's ~22-row "
              "default-view cap on this table. Still may not be the literal full ~100-item basket -- "
              "the major groups and their main sub-items are all present. core_and_additional holds "
              "MAS Core Inflation Measure plus Services / Retail & Other Goods / Electricity & Gas "
              "inflation measures."])
    print(f"money_prices: {n_rows} points. cpi_index rows={len(cpi_index)} cpi_yoy rows={len(cpi_yoy)} core rows={len(core)}")
    ckpt_mark("money_prices", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
