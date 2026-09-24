"""Lane D (money_*) - External trade: merchandise exports/imports, NODX, services trade, current account.

Source: SingStat, all monthly/annual, datasource SingStat/Enterprise Singapore/MAS as noted.
  M451031  Merchandise Exports By Commodity Division, Monthly    1976-2026 (Total + SITC-style divisions)
  M451021  Merchandise Imports By Commodity Division, Monthly    1976-2026 (Total + SITC-style divisions)
  M451001  Merchandise Trade By Commodity Section (current prices), Monthly  1964-2026 (Oil/Non-Oil split of
                                                                    gross trade turnover, i.e. exports+imports)
  M451301  Non-Oil Domestic Exports (NODX) By Selected Market, Monthly   1978-2026 (top trading partners)
  M060181  Singapore's Balance Of Payments, Annual    1980-2025 (current account balance, goods/services
                                                                    balance + detailed services export/import
                                                                    breakdown by category)
  M060171  Singapore's Balance Of Payments, Quarterly  1986-2026

BoP tables are deep (91 / 42 rows total) and reuse leaf labels (e.g. "Freight" under both Sea and
Air transport) across branches -- singstat_series's path-keying + search= list (see common.py)
handles both the row-collision and the default-view row cap in one call.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor, not truncating to it
BOP_SEARCHES = ["Imports Of Services", "Primary Income", "Secondary Income", "Capital Account",
                "Financial Account", "Direct Investment", "Portfolio Investment", "Reserve Assets"]


def main():
    exports, dex = singstat_series("M451031", start_year=FY_START)
    imports, dim = singstat_series("M451021", start_year=FY_START)
    trade_oil, dt = singstat_series("M451001", start_year=FY_START)
    nodx, dn = singstat_series("M451301", start_year=FY_START)
    bop_a, dba = singstat_series("M060181", start_year=FY_START, searches=BOP_SEARCHES)
    bop_q, dbq = singstat_series("M060171", start_year=FY_START, searches=BOP_SEARCHES)

    tables = {
        "merchandise_exports_by_commodity_monthly": exports,
        "merchandise_imports_by_commodity_monthly": imports,
        "merchandise_trade_oil_nonoil_monthly": trade_oil,
        "nodx_by_market_monthly": nodx,
        "balance_of_payments_annual": bop_a,
        "balance_of_payments_quarterly": bop_q,
    }
    n_rows = sum(len(v["points"]) for t in tables.values() for v in t.values())
    save_raw("money_trade", tables, sources=[
        {"name": dex.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M451031", "publisher": "SingStat (source: Enterprise Singapore)"},
        {"name": dim.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M451021", "publisher": "SingStat (source: Enterprise Singapore)"},
        {"name": dt.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M451001", "publisher": "SingStat (source: Enterprise Singapore)"},
        {"name": dn.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M451301", "publisher": "SingStat (source: Enterprise Singapore)"},
        {"name": dba.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M060181", "publisher": "SingStat (source: MAS/DOS)"},
        {"name": dbq.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M060171", "publisher": "SingStat (source: MAS/DOS)"},
    ], notes=["balance_of_payments_* keys are '>'-joined ancestry paths (e.g. 'A Current Account "
              "Balance > Services Balance > Exports Of Services > Transport > Freight'); includes "
              "current account, capital account, financial account (direct/portfolio/other investment, "
              "reserve assets) and the detailed services export/import breakdown by category.",
              "nodx_by_market covers Indonesia, Malaysia, Thailand, Japan, Hong Kong, Korea, Taiwan, "
              "Mainland China, USA, EU -- the standard SingStat top-partner cut; India/ASEAN-other not "
              "broken out separately in this table."])
    print(f"money_trade: {n_rows} points. " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()))
    ckpt_mark("money_trade", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
