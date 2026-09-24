"""Lane D (money_*) - Bank lending by sector, deposits, money supply M1/M2/M3, NPL ratio.

Source: SingStat (datasource: MAS).
  M920281  Money Supply (End Of Period), Historical Series, Monthly   1991 Jan - 2021 Jun (discontinued;
                                                                        superseded by M701111 on SSIC 2020 rebasing)
  M701111  Money Supply (End Of Period), Monthly                      2021 Jul - 2026 Jul
  M701091  Commercial Banks: Loans And Advances To Residents By Industry, Monthly   2021 Jul - 2026 Jul only --
                                                                        real start. Searched for a pre-2021
                                                                        vintage of this table (old SSIC
                                                                        classification); none found on SingStat.
  M701131  Commercial Banks: Assets And Liabilities, Monthly          2021 Jul - 2026 Jul (deposits of non-bank
                                                                        customers -- total + demand/fixed/savings)
  M701221  Financial Soundness Indicators, Annual                     2008 - 2019 only (series appears
                                                                        discontinued on SingStat after 2019;
                                                                        includes Non-Performing Loans To Total
                                                                        Gross Loans)

money_supply_M1M2M3_spliced below joins the historical + current tables on the M1/M2/M3 labels,
which match exactly across both vintages; sub-components (currency, demand deposits, quasi-money
breakdown) are kept as two separate un-spliced blocks because SingStat renamed those row labels
slightly at the 2021 rebasing and a naive text-splice would risk silently mis-joining them.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, num, ckpt_mark

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor, not truncating to it
MONTHS = {"Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
          "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"}


def _key_to_t(key: str):
    parts = key.split()
    year = int(parts[0])
    if len(parts) == 1:
        return str(year), year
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
    ms_hist, dh = _table("M920281")
    ms_cur, dc = _table("M701111")
    loans, dl = _table("M701091")
    banks_al, db = _table("M701131")
    fsi, df = _table("M701221", start_year=2000)  # keep whatever real history exists, even <2005

    spliced = {}
    for label in ("M1", "M2", "M3"):
        pts = ms_hist.get(label, {}).get("points", []) + ms_cur.get(label, {}).get("points", [])
        pts.sort(key=lambda x: x["t"])
        if pts:
            spliced[label] = {"unit": "S$ Million", "points": pts,
                              "note": "spliced: M920281 (to 2021-06) + M701111 (2021-07 on)"}

    deposits_total = banks_al.get("Deposits And Balances Of Non-Bank Customers - Total", {})

    tables = {
        "money_supply_historical_1991_2021": ms_hist,
        "money_supply_current_2021on": ms_cur,
        "money_supply_M1M2M3_spliced": spliced,
        "loans_by_industry_2021on": loans,
        "commercial_banks_assets_liabilities_2021on": banks_al,
        "financial_soundness_indicators_2008_2019": fsi,
    }
    n_rows = sum(len(v["points"]) for t in tables.values() for v in t.values())
    save_raw("money_banking", {
        **tables,
        "total_deposits_2021on": deposits_total,
    }, sources=[
        {"name": dh.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M920281", "publisher": "SingStat (source: MAS)"},
        {"name": dc.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M701111", "publisher": "SingStat (source: MAS)"},
        {"name": dl.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M701091", "publisher": "SingStat (source: MAS)"},
        {"name": db.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M701131", "publisher": "SingStat (source: MAS)"},
        {"name": df.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M701221", "publisher": "SingStat (source: MAS)"},
    ], notes=[
        "loans_by_industry and commercial_banks_assets_liabilities real coverage starts 2021-07 "
        "(SSIC 2020 reclassification) -- no earlier vintage found on SingStat despite searching "
        "'loans and advances', 'loans by industry'. Recorded as real start per lane brief hard rule.",
        "financial_soundness_indicators (incl. Non-Performing Loans To Total Gross Loans) stops at 2019 "
        "on SingStat -- no 2020+ update found; noted under NOT AVAILABLE (current NPL ratio) in docs/SOURCES_D.md.",
    ])
    print(f"money_banking: {n_rows} points. " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()))
    ckpt_mark("money_banking", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
