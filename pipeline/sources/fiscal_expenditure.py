"""Lane A (fiscal_) -- fiscal_expenditure
Government Expenditure by ministry, split Operating vs Development, per FY (source starts FY1997).

Three official cuts:
  * by_ministry -- MOF's flat table (data.gov.sg): one row per FY x ministry x
    Operating/Development, tagged Actual/Revised/Estimated, with % of GDP. The 17 distinct
    "ministry" values map 1:1 onto the brief's ministry list (see MINISTRY_ACRONYMS below).
  * by_economic_type -- MOF's flat economic classification (data.gov.sg): FY x Operating/
    Development x {Manpower, Grants & Transfers, Other Operating, Development, Capital
    Injections, ...} -- how the money was spent, not just by whom.
  * sector_hierarchy_operating / sector_hierarchy_development -- SingStat nested tables that
    carry the official grand totals (Total Operating/Development Expenditure) and the 4
    top-level sector subtotals (Social Development, Security & External Relations, Economic
    Development, Government Administration) that the flat tables don't total explicitly.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, singstat_table, save_raw, num, ckpt_mark

DGS_MINISTRY_ID = "d_00f95040967791729d51bd7cd6af2355"   # MOF -- Government Total Expenditure (by ministry, flat)
DGS_ECONTYPE_ID = "d_6a804a6860b5c51af08df679a71bc190"    # MOF -- Government Expenditure by Type (economic classification, flat)
SINGSTAT_OPEX_ID = "M130581"    # Government Operating Expenditure By Sector, Annual
SINGSTAT_DEVEX_ID = "M130591"   # Government Development Expenditure By Sector, Annual

# Informational only (does not alter fetched data) -- how MOF's "ministry" labels map onto the
# brief's requested acronym list. PMO/MCI-MDDI/MSE-MEWR/MCCY/Organs of State are all present.
MINISTRY_ACRONYMS = {
    "Education": "MOE", "Health": "MOH", "Defence": "MINDEF", "Home Affairs": "MHA",
    "Transport": "MOT", "National Development": "MND", "Social and Family Development": "MSF",
    "Manpower": "MOM", "Trade and Industry": "MTI", "Foreign Affairs": "MFA", "Finance": "MOF",
    "Prime Minister's Office": "PMO", "Digital Development and Information": "MCI/MDDI",
    "Sustainability and the Environment": "MSE/MEWR", "Culture, Community and Youth": "MCCY",
    "Law": "MLAW", "Organs of State": "Organs of State",
}


def singstat_series_fy(js: dict) -> dict:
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
    ministry_recs = dgs_datastore(DGS_MINISTRY_ID, limit=10000)
    by_ministry = [{
        "fy": f"FY{r['financial_year']}",
        "sector": r.get("sector"),
        "ministry": r.get("ministry"),
        "acronym": MINISTRY_ACRONYMS.get(r.get("ministry"), ""),
        "type": r.get("type"),
        "sgd_m": num(r.get("amount_in_millions")),
        "pct_gdp": num(r.get("percent_of_gdp")),
        "status": r.get("actual_revised_estimated"),
    } for r in ministry_recs]

    econ_recs = dgs_datastore(DGS_ECONTYPE_ID, limit=10000)
    by_economic_type = [{
        "fy": f"FY{r['financial_year']}",
        "type": r.get("type"),
        "category": r.get("category"),
        "class": r.get("class"),
        "sgd_m": num(r.get("amount")),
        "status": r.get("actual_revised_estimated"),
    } for r in econ_recs]

    opex_hierarchy = singstat_series_fy(singstat_table(SINGSTAT_OPEX_ID))
    devex_hierarchy = singstat_series_fy(singstat_table(SINGSTAT_DEVEX_ID))

    years = sorted({r["fy"] for r in by_ministry})
    ministries = sorted({r["ministry"] for r in by_ministry if r["ministry"]})
    payload = {
        "by_ministry": by_ministry,
        "by_economic_type": by_economic_type,
        "sector_hierarchy_operating": opex_hierarchy,
        "sector_hierarchy_development": devex_hierarchy,
        "ministry_acronyms": MINISTRY_ACRONYMS,
    }

    save_raw(
        "fiscal_expenditure", payload,
        sources=[
            {"name": "Government Total Expenditure (by ministry, Operating/Development, flat)",
             "url": "https://data.gov.sg/datasets/d_00f95040967791729d51bd7cd6af2355/view",
             "publisher": "Ministry of Finance (MOF), via data.gov.sg"},
            {"name": "Government Expenditure by Type (economic classification, flat)",
             "url": "https://data.gov.sg/datasets/d_6a804a6860b5c51af08df679a71bc190/view",
             "publisher": "Ministry of Finance (MOF), via data.gov.sg"},
            {"name": "Government Operating Expenditure By Sector, Annual (M130581)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130581",
             "publisher": "SingStat Table Builder / Accountant-General's Department"},
            {"name": "Government Development Expenditure By Sector, Annual (M130591)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130591",
             "publisher": "SingStat Table Builder / Accountant-General's Department"},
        ],
        notes=[
            "shape: by_ministry=[{fy,sector,ministry,acronym,type,sgd_m,pct_gdp,status}] one row "
            "per FY x ministry x Operating/Development (status=Actual/Revised/Estimated; pct_gdp "
            "is a fraction, not rescaled). by_economic_type=[{fy,type,category,class,sgd_m,status}] "
            "same FY x Operating/Development cut but by economic classification (Manpower, Grants & "
            "Transfers, Capital Injections, ...) instead of by ministry. sector_hierarchy_* = "
            "{'<seriesNo> <rowText>': [{t:'FYyyyy', v}]} nested SingStat tables carrying the "
            "official grand total and the 4 sector subtotals the flat tables don't total.",
            "MOF's 'ministry' field is really a sector-equivalent grouping (17 distinct values); it "
            "maps 1:1 onto every ministry the brief asked for -- see ministry_acronyms.",
            f"coverage: {years[0]}..{years[-1]} ({len(years)} FYs); requested floor was FY2005. "
            f"{len(ministries)} ministries covered.",
        ],
    )
    ckpt_mark("fiscal_expenditure", rows=len(by_ministry) + len(by_economic_type),
              note=f"{years[0]}..{years[-1]}")
    print(f"fiscal_expenditure: {len(by_ministry)} by_ministry rows, {len(by_economic_type)} "
          f"by_economic_type rows, {len(ministries)} ministries, {years[0]}..{years[-1]}")


if __name__ == "__main__":
    run()
