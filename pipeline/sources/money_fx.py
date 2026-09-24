"""Lane D (money_*) - SGD exchange rates, 20y.

Primary: SingStat Table Builder.
  M700041  Exchange Rates (As At End Of Period), Monthly   -- 1988-2026, most currencies
  M700851  Exchange Rates (Average For Period), Annual     -- 1988/1994/2006-2025, ALL 9 currencies incl CNY/INR

MAS's own eservices datastore (the historical primary source) is down for scheduled
maintenance as of this run (eservices.mas.gov.sg and www.mas.gov.sg both return a
maintenance page) -- confirmed by curl before writing this fetcher. SingStat carries
the same MAS-sourced series with equal or better history, so it is used directly
rather than as a fallback.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, num, ckpt_mark

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor, not truncating to it
MONTHS = {"Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
          "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"}

# canonical currency name (as it appears in SingStat rowText) -> ISO code we want
WANTED = {
    "US Dollar": "USD", "Euro": "EUR", "Sterling Pound": "GBP", "Pound Sterling": "GBP",
    "Japanese Yen": "JPY", "Renminbi": "CNY", "Chinese Renminbi": "CNY",
    "Malaysian Ringgit": "MYR", "Indian Rupee": "INR", "Australian Dollar": "AUD",
    "Indonesian Rupiah": "IDR",
}


def _key_to_t(key: str):
    parts = key.split()
    year = int(parts[0])
    if len(parts) == 1:
        return str(year), year
    return f"{year}-{MONTHS[parts[1]]}", year


def _table_by_ccy(rid: str, start_year: int = FY_START) -> dict:
    js = singstat_table(rid, ttl=86400)
    d = js.get("Data", {})
    out = {}
    for r in d.get("row", []):
        label = (r.get("rowText") or "").strip()
        ccy = WANTED.get(label)
        if not ccy:
            continue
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
            out.setdefault(ccy, {"unit": r.get("uoM"), "points": pts})
    return out


def main():
    monthly = _table_by_ccy("M700041")   # end-of-period, monthly
    annual = _table_by_ccy("M700851")    # average-for-period, annual (covers INR + CNY post-2018)

    missing_monthly = sorted(set(WANTED.values()) - set(monthly))
    payload = {
        "monthly_eop": monthly,
        "annual_avg": annual,
        "currencies_requested": sorted(set(WANTED.values())),
        "currencies_missing_monthly": missing_monthly,
    }
    n_rows = sum(len(v["points"]) for v in monthly.values()) + sum(len(v["points"]) for v in annual.values())
    save_raw("money_fx", payload, sources=[
        {"name": "SGD Exchange Rates (End of Period), Monthly", "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700041", "publisher": "SingStat (source: MAS)"},
        {"name": "SGD Exchange Rates (Average for Period), Annual", "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700851", "publisher": "SingStat (source: MAS)"},
    ], notes=[
        f"Monthly EOP table has no INR series at all, and CNY only 1993 Jun-2018 Jan; "
        f"annual-average table (M700851) covers all 9 requested currencies incl. INR (2006-2025) and CNY (1994-2025) -- use it to fill those gaps.",
        "MAS eservices.mas.gov.sg and www.mas.gov.sg were both returning a maintenance page at fetch time; used SingStat (MAS-sourced) instead per lane brief fallback.",
    ])
    print(f"money_fx: {n_rows} data points across {len(monthly)} monthly + {len(annual)} annual currency series. missing from monthly: {missing_monthly}")
    ckpt_mark("money_fx", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
