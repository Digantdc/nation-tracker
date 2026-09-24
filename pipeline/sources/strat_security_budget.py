"""Lane F (strat_) -- strat_security_budget
Ministry of Home Affairs (MHA) budget by Singapore Government financial year, FY1997 -> FY2026 (source
publishes back to FY1997, well past the FY2005 floor), read off MOF's own Operating + Development
Expenditure by Sector tables via SingStat Table Builder (the 'Home Affairs' sub-row nested under
'Security And External Relations', alongside 'Defence' and 'Foreign Affairs'). total_sgd_m is a plain
sum of those two officially published series -- not a separately published figure of its own.

Also carries every OFFICIALLY published Home Team (SPF/SCDF/ICA/CNB) manpower figure actually found.
Per the lane brief's calibration note, exact Home Team strength is OPSEC-sensitive and NOT routinely
disclosed as a continuous series (same as SAF) -- what exists are sparse, dated, point-in-time
disclosures on police.gov.sg/scdf.gov.sg or in Parliamentary replies on mha.gov.sg. Every point below was
fetched and quote-checked directly against its mha.gov.sg / police.gov.sg URL; nothing here is estimated
or sourced from Wikipedia/news. Gaps (SCDF/ICA/CNB absolute headcount, any continuous SPF time series)
are recorded under NOT AVAILABLE in docs/.frag_F_security.md, not filled in.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, num, ckpt_mark


def mha_row(resource_id: str) -> tuple[list[dict], dict]:
    """Pull the 'Home Affairs' row (seriesNo 1.2.2) out of a Government Expenditure By Sector table."""
    js = singstat_table(resource_id)
    d = js.get("Data", {})
    row = next(r for r in d.get("row", []) if r.get("seriesNo") == "1.2.2")
    assert row.get("rowText") == "Home Affairs", row.get("rowText")
    pts = []
    for c in row.get("columns", []):
        v = num(c.get("value"))
        if v is None:
            continue
        pts.append({"t": f"FY{c['key'].strip()}", "v": v})
    pts.sort(key=lambda p: p["t"])
    meta = {"title": d.get("title"), "datasource": d.get("datasource"), "footnote": d.get("footnote")}
    return pts, meta


# Sparse, officially-published Home Team manpower disclosures (NOT a continuous series -- see module
# docstring). Each point cites the exact mha.gov.sg/police.gov.sg page it was quote-checked against.
HOME_TEAM_STRENGTH = [
    {"agency": "SPF", "metric": "total_strength_regular_civilian_and_ft_police_nsf", "value": 15000,
     "unit": "count", "as_of": "current (undated 'Today' statement, retrieved 2026-09-03)",
     "source_name": "SPF -- Our Present and History",
     "source_url": "https://www.police.gov.sg/who-we-are/our-present-and-history",
     "quote": "Today, we are a strong Force of 15,000 regular officers, civilian staff and Full-time "
              "Police National Servicemen, augmented by volunteer police officers and Operationally "
              "Ready Police National Servicemen."},
    {"agency": "SPF", "metric": "regular_police_officers", "value": 8000, "unit": "count",
     "as_of": "~2006 (stated as '10 years' before the 2016-02-29 reply)",
     "source_name": "Written reply, Recruitment Efforts of the Singapore Police Force",
     "source_url": "https://www.mha.gov.sg/media-room/newsroom/written-reply-to-parliamentary-question-on-the-recruitment-efforts-of-the-singapore-police-force-by-mr-k-shanmugam-minister-for-home-affairs-and-minister-for-law/",
     "quote": "Over the last 10 years, the number of Police Officers has increased by about 18%, from 8,000 to 9,400."},
    {"agency": "SPF", "metric": "regular_police_officers", "value": 9400, "unit": "count",
     "as_of": "2015-12 (per 2016-01-28 reply; reconfirmed 2016-02-29)",
     "source_name": "Written/oral replies, Number of Police Officers / SPF recruitment",
     "source_url": "https://www.mha.gov.sg/media-room/newsroom/oral-reply-to-parliamentary-question-on-number-of-police-officers-and-crime-rate-by-mr-desmond-lee-senior-minister-of-state-ministry-of-home-affairs-and-ministry-of-national-development/",
     "quote": "There were about 9,400 regular Police Officers [as of Dec 2015], translating to about 170 "
              "Police Officers per 100,000 population."},
    {"agency": "SPF", "metric": "civilian_specialist_officers", "value": 290, "unit": "count",
     "as_of": "2016-02-29 (as stated)",
     "source_name": "Written reply, Recruitment Efforts of the Singapore Police Force",
     "source_url": "https://www.mha.gov.sg/media-room/newsroom/written-reply-to-parliamentary-question-on-the-recruitment-efforts-of-the-singapore-police-force-by-mr-k-shanmugam-minister-for-home-affairs-and-minister-for-law/",
     "quote": "there are currently 290 civilian specialist officers in the Police Force."},
    {"agency": "SPF", "metric": "police_per_100k_population_regular_only", "value": 170, "unit": "per 100k pop",
     "as_of": "2017-04-03 (as stated)",
     "source_name": "Written reply, Police-to-Population Ratio Including and Excluding Auxiliary Police Officers",
     "source_url": "https://www.mha.gov.sg/media-room/newsroom/written-reply-to-parliamentary-question-on-police-to-population-ratio-in-including-and-excluding-auxiliary-police-officers-by-mr-k-shanmugam-minister-for-home-affairs-and-minister-for-law/",
     "quote": "about 170 regular Police Officers in the Singapore Police Force per 100,000 population."},
    {"agency": "SPF", "metric": "police_per_100k_population_incl_auxiliary", "value": 300, "unit": "per 100k pop",
     "as_of": "2017-04-03 (as stated)",
     "source_name": "Written reply, Police-to-Population Ratio Including and Excluding Auxiliary Police Officers",
     "source_url": "https://www.mha.gov.sg/media-room/newsroom/written-reply-to-parliamentary-question-on-police-to-population-ratio-in-including-and-excluding-auxiliary-police-officers-by-mr-k-shanmugam-minister-for-home-affairs-and-minister-for-law/",
     "quote": "about 300 regular Police Officers and APOs per 100,000 population."},
    {"agency": "SCDF", "metric": "nsf_share_of_frontline_firefighting_force", "value": 42, "unit": "pct",
     "as_of": "2025-04-08 (as stated)",
     "source_name": "Written reply, Proportion of Full-Time NSFs to Regular Personnel in SCDF's Frontline Firefighting Force",
     "source_url": "https://www.mha.gov.sg/media-room/newsroom/proportion-of-full-time-national-servicemen-to-regular-personnel-in-the-singapore-civil-defence-force-frontline-firefighting-force/",
     "quote": "Full-time National Servicemen (NSFs) form about 42% of the Singapore Civil Defence Force's "
              "(SCDF) frontline firefighting force."},
    {"agency": "SCDF", "metric": "ornsmen_share_of_firefighters_on_duty", "value": 9, "unit": "pct",
     "as_of": "2025-04-08 (as stated)",
     "source_name": "Written reply, Proportion of Full-Time NSFs to Regular Personnel in SCDF's Frontline Firefighting Force",
     "source_url": "https://www.mha.gov.sg/media-room/newsroom/proportion-of-full-time-national-servicemen-to-regular-personnel-in-the-singapore-civil-defence-force-frontline-firefighting-force/",
     "quote": "supplemented by Operationally Ready National Servicemen (ORNSmen), comprising about 9% of "
              "firefighters on duty."},
]


def run():
    opex, opex_meta = mha_row("M130581")     # Government Operating Expenditure By Sector, Annual
    devex, devex_meta = mha_row("M130591")   # Government Development Expenditure By Sector, Annual

    opex_by_t = {p["t"]: p["v"] for p in opex}
    devex_by_t = {p["t"]: p["v"] for p in devex}
    total = [{"t": t, "v": round(opex_by_t[t] + devex_by_t[t], 1)}
             for t in sorted(opex_by_t) if t in devex_by_t]

    payload = {
        "operating_expenditure_sgd_m": opex,
        "development_expenditure_sgd_m": devex,
        "total_expenditure_sgd_m": total,
        "home_team_strength": HOME_TEAM_STRENGTH,
        "_series_meta": {"operating": opex_meta, "development": devex_meta},
    }

    fys = sorted(opex_by_t)
    save_raw(
        "strat_security_budget", payload,
        sources=[
            {"name": "Government Operating Expenditure By Sector, Annual -- Home Affairs row (M130581)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130581",
             "publisher": "Accountant-General's Department, via SingStat Table Builder"},
            {"name": "Government Development Expenditure By Sector, Annual -- Home Affairs row (M130591)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130591",
             "publisher": "Accountant-General's Department, via SingStat Table Builder"},
            {"name": "SPF -- Our Present and History",
             "url": "https://www.police.gov.sg/who-we-are/our-present-and-history",
             "publisher": "Singapore Police Force (SPF)"},
            {"name": "Written/oral Parliamentary replies on SPF/SCDF manpower (5 replies, 2016-2025, see "
                      "home_team_strength[].source_url for each)",
             "url": "https://www.mha.gov.sg/media-room/newsroom/",
             "publisher": "Ministry of Home Affairs (MHA)"},
        ],
        notes=[
            "shape: operating_expenditure_sgd_m / development_expenditure_sgd_m / total_expenditure_sgd_m = "
            "[{t:'FYyyyy', v}] in S$ million, nominal, as published (not rescaled). total = operating + "
            "development, computed here (MOF does not publish a combined 'MHA total' line item itself).",
            "fy = Singapore Government financial year (1 Apr - 31 Mar); FY2005 label = FY beginning Apr 2005. "
            f"per SingStat's own footnote: figures up to FY2024 are Actual, FY2025 is Revised Estimate, "
            "FY2026 is Budgeted Estimate (as published at time of retrieval -- these labels will roll forward "
            "in future MOF releases).",
            f"coverage: {fys[0]}..{fys[-1]} ({len(fys)} FYs) for both operating and development -- far exceeds "
            "the FY2005 floor.",
            "home_team_strength: NOT a time series -- 8 sparse, dated, officially-sourced disclosures "
            "(quote + source_url on every row) about SPF and SCDF manpower composition. No continuous annual "
            "headcount series is officially published for any Home Team agency (OPSEC-sensitive, same as SAF); "
            "see docs/.frag_F_security.md NOT AVAILABLE for what was checked and came up empty (SCDF/ICA/CNB "
            "absolute headcount; any current combined 'Home Team' total).",
        ],
    )
    ckpt_mark("strat_security_budget", rows=len(total), note=f"{fys[0]}..{fys[-1]}, +{len(HOME_TEAM_STRENGTH)} home_team_strength points")
    print(f"strat_security_budget: operating={len(opex)} FYs, development={len(devex)} FYs, "
          f"total={len(total)} FYs ({fys[0]}-{fys[-1]}), home_team_strength={len(HOME_TEAM_STRENGTH)} points")


if __name__ == "__main__":
    run()
