"""Lane F (strat_) -- strat_targets
Guidance-vs-delivery: every published national target we could verify against an official
.gov.sg / statutory-board publication, paired with the latest official measured actual.

Deliberate exception to the usual {series:[{t,v}]} shape (per AGENT_BRIEF task instructions):
this is a curated FLAT LIST OF DICTS, one dict per target, each independently researched and
sourced. There is no single queryable API for "all Singapore's national targets" -- each row
below was verified individually against the owning ministry/statutory board's own press release,
parliamentary reply, masterplan page, or (for the two purely-statistical actuals -- population
and R&D spend) the SingStat Table Builder API via common.singstat_table().

Coverage: 6 of the 9 requested areas produced a verifiable official numeric target (Green Plan
2030 x7, Transport x4, Housing x1, Population x1, Education x1, R&D x1 = 16 targets). Healthcare
(Healthier SG), Smart Nation/digital, and Wages (PWM coverage / local PMET share) had no
officially PUBLISHED numeric target discoverable -- see docs/.frag_F_targets.md NOT AVAILABLE.

Every number below was checked against an official source during this run; see each dict's
source_url. Where an "actual" required combining two official series (RIE2025 public R&D as %
of GDP), the method is spelled out in target_name rather than hidden.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, num, ckpt_mark


def _population_actual():
    """SingStat M810811 -- Total Population, At End June, Annual. Returns (value_millions, year).
    NB: passing timeFilter to this SingStat endpoint truncates the response to a single column
    (observed empirically) -- fetch the full series (no filter) and pick the max year instead."""
    js = singstat_table("M810811")
    rows = js.get("Data", {}).get("row", [])
    total_row = next((r for r in rows if r.get("rowText") == "Total Population"), None)
    if not total_row:
        return None, None
    cols = sorted(total_row.get("columns", []), key=lambda c: c["key"])
    latest = cols[-1]
    return round(num(latest["value"]) / 1e6, 2), int(latest["key"])


def _rd_public_gdp_actual():
    """RIE2025 target is public-sector GERD as % of GDP. SingStat does not publish that ratio
    directly -- we derive it from two of its own official tables:
      M081331 (R&D expenditure by institutional sector, S$M) -> non-private (IHL + Government
        Sector incl. Public Research Institutes) share of total R&D spend
      M085891 (R&D expenditure as % of GDP, all sectors) -> total GERD/GDP
    public_%GDP = total_%GDP x (non-private_$ / total_$)   for the latest common year.
    This is arithmetic on two official series, not an invented number; the SGD amounts and the
    %GDP figure are each exactly as SingStat published them.
    """
    sect = singstat_table("M081331")   # no timeFilter -- see NB above
    rows = {r.get("rowText"): r for r in sect.get("Data", {}).get("row", [])}
    total_row, priv_row = rows.get("Total"), rows.get("Private Sector")
    if not total_row or not priv_row:
        return None, None
    years = sorted({c["key"] for c in total_row.get("columns", [])})
    year = years[-1]
    tot = num(next(c["value"] for c in total_row["columns"] if c["key"] == year))
    priv = num(next(c["value"] for c in priv_row["columns"] if c["key"] == year))
    non_private = tot - priv

    gdp_pct = singstat_table("M085891")   # no timeFilter -- see NB above
    gdp_rows = gdp_pct.get("Data", {}).get("row", [])
    if not gdp_rows:
        return None, None
    gdp_cols = {c["key"]: num(c["value"]) for c in gdp_rows[0].get("columns", [])}
    total_pct_gdp = gdp_cols.get(year)
    if total_pct_gdp is None:
        return None, None
    public_pct_gdp = round(total_pct_gdp * (non_private / tot), 2)
    return public_pct_gdp, int(year)


def run():
    pop_actual, pop_year = _population_actual()
    rd_actual, rd_year = _rd_public_gdp_actual()

    targets = [
        # ---------------------------------------------------------------- Green Plan 2030
        {"area": "green_plan", "target_name": "GHG emissions -- 2030 NDC (Net Zero by 2050)",
         "agency": "National Climate Change Secretariat (NCCS)",
         "target_value": 60, "unit": "MtCO2e/year", "target_year": 2030,
         "actual_value": 58.59, "actual_year": 2022, "status": "on-track",
         "source_url": "https://www.nccs.gov.sg/singapores-climate-action/singapores-climate-targets/overview/"},

        {"area": "green_plan", "target_name": "Solar energy deployment (original Green Plan target, met early)",
         "agency": "Energy Market Authority (EMA)",
         "target_value": 2, "unit": "GWp", "target_year": 2030,
         "actual_value": 2.0, "actual_year": 2025, "status": "met",
         "source_url": "https://www.ema.gov.sg/news-events/news/media-releases/2026/Singapore-to-Accelerate-Solar-Deployment-to-Meet-3-GWp-Solar-Target-by-2030"},

        {"area": "green_plan", "target_name": "Solar energy deployment (revised target, announced Budget 2026)",
         "agency": "Energy Market Authority (EMA)",
         "target_value": 3, "unit": "GWp", "target_year": 2030,
         "actual_value": 2.0, "actual_year": 2025, "status": "unknown",
         "source_url": "https://www.ema.gov.sg/news-events/news/media-releases/2026/Singapore-to-Accelerate-Solar-Deployment-to-Meet-3-GWp-Solar-Target-by-2030"},

        {"area": "green_plan", "target_name": "EV charging points nationwide",
         "agency": "Land Transport Authority (LTA) / Ministry of Transport (MOT)",
         "target_value": 60000, "unit": "charging points (40k public + 20k private)", "target_year": 2030,
         "actual_value": 30500, "actual_year": 2026, "status": "on-track",
         "source_url": "https://www.mot.gov.sg/news-resources/newsroom/deployment-of-ev-charging-infrastructure-in-new-towns/"},

        {"area": "green_plan", "target_name": "Waste sent to landfill per capita per day (vs 2018 baseline; interim -20% by 2026)",
         "agency": "National Environment Agency (NEA) / Ministry of Sustainability and the Environment (MSE)",
         "target_value": 30, "unit": "% reduction by 2030", "target_year": 2030,
         "actual_value": 0, "actual_year": 2025, "status": "behind",
         "source_url": "https://www.mse.gov.sg/latest-news/oral-reply-to-parliamentary-question-on-progress-on-waste-to-landfill-and-solar-energy-deployment-feb2025/"},

        {"area": "green_plan", "target_name": "Buildings Green Mark-certified (by gross floor area)",
         "agency": "Building and Construction Authority (BCA)",
         "target_value": 80, "unit": "% of GFA", "target_year": 2030,
         "actual_value": 66, "actual_year": 2025, "status": "on-track",
         "source_url": "https://www1.bca.gov.sg/sustainability/sgbmp/"},

        {"area": "green_plan", "target_name": "Food self-sufficiency (30-by-30)",
         "agency": "Singapore Food Agency (SFA) / Ministry of Sustainability and the Environment (MSE)",
         "target_value": 30, "unit": "% of nutritional needs produced locally", "target_year": 2030,
         "actual_value": "<10", "actual_year": 2025, "status": "behind",
         "source_url": "https://www.mse.gov.sg/latest-news/written-reply-to-parliamentary-question-on-30-by-30-food-sustainability-goal-/"},

        {"area": "green_plan", "target_name": "OneMillionTrees planting movement (NParks now expects completion end-2027, 3yr ahead)",
         "agency": "National Parks Board (NParks)",
         "target_value": 1000000, "unit": "trees", "target_year": 2030,
         "actual_value": 500000, "actual_year": 2023, "status": "on-track",
         "source_url": "https://www.nparks.gov.sg/news/news-detail/more-than-half-a-million-trees-planted-with-the-community---nparks-expects-to-hit-target-of-planting-one-million-more-trees-by-2027--three-years-ahead-of-2030-target"},

        # ------------------------------------------------------------------- Transport
        {"area": "transport", "target_name": "Rail network length",
         "agency": "Land Transport Authority (LTA)",
         "target_value": 360, "unit": "km", "target_year": 2030,
         "actual_value": 260, "actual_year": 2024, "status": "on-track",
         "source_url": "https://www.lta.gov.sg/content/ltagov/en/who_we_are/our_work/public_transport_system/rail.html"},

        {"area": "transport", "target_name": "Households within a 10-minute walk of a train station (8-in-10)",
         "agency": "Land Transport Authority (LTA)",
         "target_value": 80, "unit": "% of households", "target_year": 2030,
         "actual_value": None, "actual_year": None, "status": "unknown",
         "source_url": "https://www.lta.gov.sg/content/ltagov/en/newsroom/2026/3/news-releases/next-phase-of-rail-development.html"},

        {"area": "transport", "target_name": "Cycling path network length",
         "agency": "Land Transport Authority (LTA)",
         "target_value": 1300, "unit": "km", "target_year": 2030,
         "actual_value": 730, "actual_year": 2026, "status": "on-track",
         "source_url": "https://www.lta.gov.sg/content/ltagov/en/getting_around/active_mobility/walking_cycling_infrastructure/cycling.html"},

        {"area": "transport", "target_name": "Vehicle population running on cleaner energy",
         "agency": "Land Transport Authority (LTA)",
         "target_value": 100, "unit": "% of vehicle population", "target_year": 2040,
         "actual_value": None, "actual_year": None, "status": "unknown",
         "source_url": "https://www.lta.gov.sg/content/ltagov/en/industry_innovations/technologies/electric_vehicles.html"},

        # --------------------------------------------------------------------- Housing
        {"area": "housing", "target_name": "BTO flats launched (annual supply)",
         "agency": "Housing & Development Board (HDB)",
         "target_value": 19600, "unit": "flats", "target_year": 2026,
         "actual_value": None, "actual_year": None, "status": "unknown",
         "source_url": "https://www.hdb.gov.sg/hdb-pulse/news/2026/hdb-to-launch-19600-bto-flats-in-2026"},

        # ------------------------------------------------------------------- Population
        {"area": "population", "target_name": "Total population (Population White Paper 2013)",
         "agency": "Strategy Group, PMO (National Population and Talent Division)",
         "target_value": "6.5-6.9", "unit": "million people", "target_year": 2030,
         "actual_value": pop_actual, "actual_year": pop_year, "status": "behind",
         "source_url": "https://www.strategygroup.gov.sg/media-centre/population-white-paper-a-sustainable-population-for-a-dynamic-singapore/"},

        # -------------------------------------------------------------------- Education
        {"area": "education", "target_name": "Cohort Participation Rate -- publicly-funded university degrees (lifetime CPR)",
         "agency": "Ministry of Education (MOE)",
         "target_value": 60, "unit": "% of cohort", "target_year": 2025,
         "actual_value": 50, "actual_year": 2023, "status": "unknown",
         "source_url": "https://www.moe.gov.sg/news/press-releases/20230301-learn-for-life-forging-our-collective-future"},

        # -------------------------------------------------------------------------- R&D
        {"area": "rd", "target_name": "Public-sector R&D spending (RIE2025 commitment; actual = SingStat non-private "
                                       "[IHL + Government Sector incl. PRIs] GERD / total GERD x total GERD-to-GDP ratio)",
         "agency": "National Research Foundation (NRF), Prime Minister's Office",
         "target_value": 1, "unit": "% of GDP", "target_year": 2025,
         "actual_value": rd_actual, "actual_year": rd_year, "status": "behind",
         "source_url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M081331"},
    ]

    areas = sorted({t["area"] for t in targets})
    save_raw(
        "strat_targets", targets,
        sources=[
            {"name": "Singapore's Climate Targets (2030 NDC, 2035 NDC, Net Zero 2050)",
             "url": "https://www.nccs.gov.sg/singapores-climate-action/singapores-climate-targets/overview/",
             "publisher": "National Climate Change Secretariat (NCCS)"},
            {"name": "Singapore Green Plan 2030 -- Our Targets (whole-of-government target list, used to cross-verify"
                     " solar/EV/waste/Green-Mark/food/trees/rail/cycling target values)",
             "url": "https://www.greenplan.gov.sg/targets/", "publisher": "Singapore Green Plan 2030 Secretariat"},
            {"name": "Singapore releases new emissions targets for 2035 (2022 actual emissions figure)",
             "url": "https://www.edb.gov.sg/en/business-insights/insights/singapore-releases-new-emissions-targets-for-2035-on-track-to-reaching-net-zero-by-2050.html",
             "publisher": "Singapore Economic Development Board (EDB)"},
            {"name": "Singapore to Accelerate Solar Deployment to Meet 3 GWp Solar Target by 2030",
             "url": "https://www.ema.gov.sg/news-events/news/media-releases/2026/Singapore-to-Accelerate-Solar-Deployment-to-Meet-3-GWp-Solar-Target-by-2030",
             "publisher": "Energy Market Authority (EMA)"},
            {"name": "Deployment of EV Charging Infrastructure in New Towns",
             "url": "https://www.mot.gov.sg/news-resources/newsroom/deployment-of-ev-charging-infrastructure-in-new-towns/",
             "publisher": "Ministry of Transport (MOT)"},
            {"name": "Factsheet: Accelerating Nationwide Deployment of EV Charging Points (60,000-by-2030 target)",
             "url": "https://www.lta.gov.sg/content/ltagov/en/newsroom/2021/3/news-release/Accelerating_nationwide_deployment_of_electric_vehicle_charging_points.html",
             "publisher": "Land Transport Authority (LTA)"},
            {"name": "Oral Reply to PQ on Progress on Waste to Landfill and Solar Energy Deployment (Feb 2025)",
             "url": "https://www.mse.gov.sg/latest-news/oral-reply-to-parliamentary-question-on-progress-on-waste-to-landfill-and-solar-energy-deployment-feb2025/",
             "publisher": "Ministry of Sustainability and the Environment (MSE)"},
            {"name": "Written Reply to PQ on 30-by-30 Food Sustainability Goal",
             "url": "https://www.mse.gov.sg/latest-news/written-reply-to-parliamentary-question-on-30-by-30-food-sustainability-goal-/",
             "publisher": "Ministry of Sustainability and the Environment (MSE)"},
            {"name": "Singapore Green Building Masterplan (SGBMP) -- Green Mark % progress",
             "url": "https://www1.bca.gov.sg/sustainability/sgbmp/", "publisher": "Building and Construction Authority (BCA)"},
            {"name": "More than half a million trees planted -- NParks expects to hit 1M target by end-2027",
             "url": "https://www.nparks.gov.sg/news/news-detail/more-than-half-a-million-trees-planted-with-the-community---nparks-expects-to-hit-target-of-planting-one-million-more-trees-by-2027--three-years-ahead-of-2030-target",
             "publisher": "National Parks Board (NParks)"},
            {"name": "LTA Rail network overview", "url": "https://www.lta.gov.sg/content/ltagov/en/who_we_are/our_work/public_transport_system/rail.html",
             "publisher": "Land Transport Authority (LTA)"},
            {"name": "Factsheet: The Next Phase of Rail Development (Mar 2026)",
             "url": "https://www.lta.gov.sg/content/ltagov/en/newsroom/2026/3/news-releases/next-phase-of-rail-development.html",
             "publisher": "Land Transport Authority (LTA)"},
            {"name": "LTA Cycling Path Network", "url": "https://www.lta.gov.sg/content/ltagov/en/getting_around/active_mobility/walking_cycling_infrastructure/cycling.html",
             "publisher": "Land Transport Authority (LTA)"},
            {"name": "LTA Electric Vehicles / cleaner-energy vehicle population target",
             "url": "https://www.lta.gov.sg/content/ltagov/en/industry_innovations/technologies/electric_vehicles.html",
             "publisher": "Land Transport Authority (LTA)"},
            {"name": "HDB to Launch 19,600 BTO Flats in 2026", "url": "https://www.hdb.gov.sg/hdb-pulse/news/2026/hdb-to-launch-19600-bto-flats-in-2026",
             "publisher": "Housing & Development Board (HDB)"},
            {"name": "Population White Paper: A Sustainable Population for a Dynamic Singapore (2013)",
             "url": "https://www.strategygroup.gov.sg/media-centre/population-white-paper-a-sustainable-population-for-a-dynamic-singapore/",
             "publisher": "Strategy Group, PMO (National Population and Talent Division)"},
            {"name": "Total Population By Broad Age Group And Sex, At End June, Annual (M810811)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M810811", "publisher": "Department of Statistics Singapore (SingStat)"},
            {"name": "Learn for Life: Forging Our Collective Future (CPR 50%->60% by 2025 target)",
             "url": "https://www.moe.gov.sg/news/press-releases/20230301-learn-for-life-forging-our-collective-future",
             "publisher": "Ministry of Education (MOE)"},
            {"name": "R&D Expenditure By Institutional Sector And Area Of Research, Annual (M081331); "
                     "R&D Expenditure as % of GDP, Annual (M085891)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M081331", "publisher": "Department of Statistics Singapore (SingStat)"},
        ],
        notes=[
            "shape: FLAT LIST OF DICTS (deliberate exception to the series shape), one dict per "
            "national target: {area,target_name,agency,target_value,unit,target_year,actual_value,"
            "actual_year,status,source_url}. status in {on-track,behind,met,missed,unknown}; "
            "'unknown' used whenever no official actual was found or the actual/target comparison "
            "was not a clean apples-to-apples read.",
            f"{len(targets)} targets captured across {len(areas)} areas: {', '.join(areas)}.",
            "Healthcare (Healthier SG), Smart Nation/digital, and Wages (Progressive Wage Model "
            "coverage / local PMET share) had no officially published numeric TARGET (as opposed "
            "to a tracked KPI or aspiration) discoverable as of this run -- see NOT AVAILABLE in "
            "docs/.frag_F_targets.md. HDB waiting-time target similarly not found as a precise "
            "published number+year (only informal Minister statements).",
            "R&D public-sector %GDP actual is a computed proxy (non-private GERD / total GERD x "
            "total GERD-to-GDP), not a figure SingStat publishes directly as one series -- flagged "
            "in the target_name itself.",
            "Population White Paper target_value is the published range '6.5-6.9' (million); not "
            "coerced to a single number since the source itself is a range.",
        ],
    )
    ckpt_mark("strat_targets", rows=len(targets), note=f"{len(areas)} areas")
    print(f"strat_targets: {len(targets)} target-dicts across {len(areas)} areas ({', '.join(areas)})")
    print(f"  population actual: {pop_actual}M ({pop_year}); rd public %GDP actual: {rd_actual}% ({rd_year})")


if __name__ == "__main__":
    run()
