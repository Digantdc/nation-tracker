"""Lane D (money_*) - SGS benchmark yields, SORA, MAS Bills, prime/lending rate. 20y monthly.

Source: SingStat M700071 "Current Banks Interest Rates (End Of Period), Monthly" (datasource:
MONETARY AUTHORITY OF SINGAPORE), 1988-2026. This is the ONLY SingStat table matching
"interest rate" / "bond yield" / "SORA" / "SIBOR" / "prime rate" / "lending rate" (all searched).

Its actual row set is: SGS 1Y T-bill, 2Y/5Y/10Y/15Y/20Y bond yields, SORA, Compounded SORA 3M.
It does NOT carry: 3-month T-bill, 30Y SGS bond, MAS Bills, legacy SIBOR/SOR, or prime/bank
lending rate -- searched SingStat repeatedly for all of these (see docs/SOURCES_D.md) with 0
hits. MAS's own eservices datastore (which historically published these) is down for
maintenance as of this run.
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


def main():
    js = singstat_table("M700071", ttl=86400)
    d = js.get("Data", {})
    series = {}
    for r in d.get("row", []):
        label = (r.get("rowText") or "").strip()
        pts = []
        for c in r.get("columns", []):
            t, year = _key_to_t(c.get("key", ""))
            if year < FY_START:
                continue
            v = num(c.get("value"))
            if v is not None:
                pts.append({"t": t, "v": v})
        pts.sort(key=lambda x: x["t"])
        if pts:
            series[label] = {"unit": r.get("uoM"), "points": pts}

    n_rows = sum(len(v["points"]) for v in series.values())
    save_raw("money_rates", {"series": series, "table_title": d.get("title"), "table_updated": d.get("dataLastUpdated")},
              sources=[{"name": d.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700071",
                        "publisher": "SingStat (source: Monetary Authority of Singapore)"}],
              notes=["No 3M T-bill, 30Y bond, MAS Bills, SIBOR/SOR, or prime/bank lending rate on SingStat -- "
                     "recorded under NOT AVAILABLE in docs/SOURCES_D.md."])
    print(f"money_rates: {n_rows} points across {len(series)} series: {list(series)}")
    ckpt_mark("money_rates", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
