"""Lane A (fiscal_) -- fiscal_revenue
Government Operating Revenue by component, FY2005 -> latest (source actually starts FY1997).

Two cuts, both official:
  * flat_by_component -- MOF's own flat table (data.gov.sg), one row per FY x component,
    tagged Actual/Revised/Estimated and already expressed as % of GDP.
  * hierarchy -- SingStat Table Builder's nested breakdown of the same underlying series,
    which additionally carries the official subtotals (Total Revenue, Tax Revenue, Income Tax)
    and finer sub-splits (Customs & Excise by Liquors/Tobacco/Petroleum/Motor Vehicles/CNG/
    Carbon Tax, Asset Taxes by Property Tax/Estate Duty) that the flat table omits.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, singstat_table, save_raw, num, ckpt_mark

DGS_ID = "d_d6cd701a67607ac9d4f3d469d8c815e5"   # MOF -- Government Operating Revenue (flat)
SINGSTAT_ID = "M130571"                          # SingStat -- Government Operating Revenue, Annual


def singstat_series_fy(js: dict) -> dict:
    """Nested SingStat rows -> {'<seriesNo> <rowText>': [{'t':'FY2005','v':...}, ...]}."""
    out = {}
    for r in js.get("Data", {}).get("row", []):
        label = f"{r['seriesNo']} {r['rowText']}"
        pts = []
        for c in r.get("columns", []):
            v = num(c.get("value"))
            if v is None:
                continue
            pts.append({"t": f"FY{c['key'].strip()}", "v": v})
        pts.sort(key=lambda d: d["t"])
        out[label] = pts
    return out


def run():
    flat_recs = dgs_datastore(DGS_ID, limit=10000)
    flat = [{
        "fy": f"FY{r['financial_year']}",
        "class": r.get("class"),
        "component": r.get("type"),
        "sgd_m": num(r.get("amount_in_millions")),
        "pct_gdp": num(r.get("percent_of_gdp")),
        "status": r.get("actual_revised_estimated"),
    } for r in flat_recs]

    js = singstat_table(SINGSTAT_ID)
    hierarchy = singstat_series_fy(js)

    years = sorted({r["fy"] for r in flat})
    payload = {"flat_by_component": flat, "hierarchy": hierarchy}

    save_raw(
        "fiscal_revenue", payload,
        sources=[
            {"name": "Government Operating Revenue (by component, flat)",
             "url": "https://data.gov.sg/datasets/d_d6cd701a67607ac9d4f3d469d8c815e5/view",
             "publisher": "Ministry of Finance (MOF), via data.gov.sg"},
            {"name": "Government Operating Revenue, Annual (M130571)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130571",
             "publisher": "SingStat Table Builder / Accountant-General's Department"},
        ],
        notes=[
            "shape: flat_by_component=[{fy,class,component,sgd_m,pct_gdp,status}] one row per "
            "FY x revenue component (status=Actual/Revised/Estimated per MOF; pct_gdp is a "
            "fraction e.g. 0.045 = 4.5%, as published, not rescaled). hierarchy="
            "{'<seriesNo> <rowText>': [{t:'FYyyyy', v}]} nested SingStat breakdown with official "
            "subtotals and finer sub-splits not present in the flat table.",
            "fy = Singapore Government financial year (1 Apr - 31 Mar); FY2005 label = FY beginning "
            "Apr 2005.",
            f"coverage: {years[0]}..{years[-1]} ({len(years)} FYs); requested floor was FY2005.",
        ],
    )
    ckpt_mark("fiscal_revenue", rows=len(flat), note=f"{years[0]}..{years[-1]}")
    print(f"fiscal_revenue: {len(flat)} flat rows, {len(hierarchy)} hierarchy series, {years[0]}..{years[-1]}")


if __name__ == "__main__":
    run()
