"""Lane A (fiscal_) -- fiscal_position
Operating Revenue, Total Expenditure, Primary Surplus/Deficit, NIRC, Top-ups to
Endowment/Trust Funds, Overall Budget Surplus/Deficit, per FY, incl. % of GDP.

Single official flat table (MOF, via data.gov.sg) already carries every line item the brief
asked for, tagged Actual/Revised/Estimated, both in S$m and as % of GDP -- no need to derive
anything.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, save_raw, num, ckpt_mark

DGS_ID = "d_0f0800a6b2b4b391daffcd88b2cc97fd"   # MOF -- Government Fiscal Position (flat)


def run():
    recs = dgs_datastore(DGS_ID, limit=10000)
    flat = [{
        "fy": f"FY{r['year_of_balance']}",
        "category": r.get("category"),
        "item": r.get("item"),
        "sgd_m": num(r.get("amount_in_millions")),
        "pct_gdp": num(r.get("percent_of_GDP")),
        "status": r.get("actual_revised_estimated"),
    } for r in recs]

    years = sorted({r["fy"] for r in flat})
    items = sorted({r["item"] for r in flat if r["item"]})
    payload = {"flat": flat}

    save_raw(
        "fiscal_position", payload,
        sources=[
            {"name": "Government Fiscal Position (Operating Revenue, Total Expenditure, "
                     "Primary/Basic/Overall Balance, NIRC, Top-ups, % of GDP)",
             "url": "https://data.gov.sg/datasets/d_0f0800a6b2b4b391daffcd88b2cc97fd/view",
             "publisher": "Ministry of Finance (MOF), via data.gov.sg"},
        ],
        notes=[
            "shape: flat=[{fy,category,item,sgd_m,pct_gdp,status}] one row per FY x line item "
            "(category is Revenue/Expenditure/Balance; status=Actual/Revised/Estimated; pct_gdp "
            "is a fraction e.g. 0.039 = 3.9%, as published, not rescaled).",
            "items present: " + "; ".join(items),
            f"coverage: {years[0]}..{years[-1]} ({len(years)} FYs); requested floor was FY2005.",
        ],
    )
    ckpt_mark("fiscal_position", rows=len(flat), note=f"{years[0]}..{years[-1]}")
    print(f"fiscal_position: {len(flat)} rows, {len(items)} line items, {years[0]}..{years[-1]}")


if __name__ == "__main__":
    run()
