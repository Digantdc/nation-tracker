"""Lane A (fiscal_) -- fiscal_reserves
MAS Official Foreign Reserves (monthly, SGD & USD) and Net Investment Returns Contribution
(NIRC) history.

GIC and Temasek annualised returns / net portfolio value are requested by the brief's task
text but are NOT fetched here: neither is on the AGENT_BRIEF's approved official-publisher
list (data.gov.sg, SingStat, MOF/Budget, MAS, LTA, URA, HDB, MPA, CAAS, MINDEF, SPF, MOM, CPF,
ELD, Parliament, SLA/OneMap), neither has a dataset on data.gov.sg or SingStat Table Builder
(checked, 0 hits), and their return figures are published only in narrative PDF annual
reports (gic.com.sg, temasek.com.sg), not as structured/open data. Logged under
docs/SOURCES_FISCAL.md ## NOT AVAILABLE rather than scraped.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, dgs_datastore, save_raw, num, ckpt_mark

SINGSTAT_OFR_SGD_ID = "M700031"    # Official Foreign Reserves (End Of Period), Monthly -- S$
SINGSTAT_OFR_USD_ID = "M701211"    # Official Foreign Reserves In USD (End Of Period), Monthly
DGS_FISCAL_POSITION_ID = "d_0f0800a6b2b4b391daffcd88b2cc97fd"   # MOF -- reuse for NIRC row (24h HTTP cache)

MONTHS = {"Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
          "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"}


def _t(key: str) -> str:
    key = key.strip()
    if " " in key:
        a, b = key.split(" ", 1)
        if b in MONTHS:
            return f"{a}-{MONTHS[b]}"        # "1972 Jan" -> "1972-01"
        return f"{a}{b}"
    return key


def singstat_series(js: dict) -> dict:
    out = {}
    for r in js.get("Data", {}).get("row", []):
        label = f"{r['seriesNo']} {r['rowText']}"
        pts = []
        for c in r.get("columns", []):
            v = num(c.get("value"))
            if v is None:
                continue
            pts.append({"t": _t(c["key"]), "v": v})
        pts.sort(key=lambda d: d["t"])
        out[label] = pts
    return out


def run():
    ofr_sgd = singstat_series(singstat_table(SINGSTAT_OFR_SGD_ID))
    ofr_usd = singstat_series(singstat_table(SINGSTAT_OFR_USD_ID))

    fiscal_recs = dgs_datastore(DGS_FISCAL_POSITION_ID, limit=10000)
    nirc = sorted(
        [{"t": f"FY{r['year_of_balance']}", "v": num(r["amount_in_millions"])}
         for r in fiscal_recs
         if r.get("item") == "Net Investment Income/Returns Contribution" and num(r["amount_in_millions"]) is not None],
        key=lambda d: d["t"],
    )

    def span(d):
        allt = sorted({p["t"] for s in d.values() for p in s})
        return (allt[0], allt[-1]) if allt else (None, None)

    m0, m1 = span(ofr_sgd)
    payload = {
        "official_foreign_reserves_sgd_m": ofr_sgd,
        "official_foreign_reserves_usd_m": ofr_usd,
        "nirc_sgd_m": nirc,
    }

    save_raw(
        "fiscal_reserves", payload,
        sources=[
            {"name": "Official Foreign Reserves (End Of Period), Monthly, S$ (M700031)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M700031",
             "publisher": "SingStat Table Builder / Monetary Authority of Singapore (MAS)"},
            {"name": "Official Foreign Reserves In USD (End Of Period), Monthly (M701211)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M701211",
             "publisher": "SingStat Table Builder / Monetary Authority of Singapore (MAS)"},
            {"name": "Government Fiscal Position -- Net Investment Returns Contribution row",
             "url": "https://data.gov.sg/datasets/d_0f0800a6b2b4b391daffcd88b2cc97fd/view",
             "publisher": "Ministry of Finance (MOF), via data.gov.sg"},
        ],
        notes=[
            "shape: official_foreign_reserves_*={'<seriesNo> <rowText>': [{t:'YYYY-MM', v}]} "
            "(SDR / IMF reserve position / gold & FX sub-components under the total). "
            "nirc_sgd_m=[{t:'FYyyyy', v}] flat, duplicated from fiscal_position for convenience.",
            "GIC and Temasek annualised returns / net portfolio value: NOT AVAILABLE from an "
            "approved official source with structured data -- see module docstring. Logged in "
            "docs/SOURCES_FISCAL.md under ## NOT AVAILABLE.",
            f"coverage: official foreign reserves {m0}..{m1} (monthly); NIRC "
            f"{nirc[0]['t'] if nirc else '?'}..{nirc[-1]['t'] if nirc else '?'} (FY, annual).",
        ],
    )
    ckpt_mark("fiscal_reserves", rows=len(ofr_sgd) + len(ofr_usd) + len(nirc), note=f"{m0}..{m1}")
    print(f"fiscal_reserves: {len(ofr_sgd)} SGD series + {len(ofr_usd)} USD series "
          f"({m0}..{m1}), {len(nirc)} NIRC points; GIC/Temasek NOT AVAILABLE (see notes)")


if __name__ == "__main__":
    run()
