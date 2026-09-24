"""Lane F (strat_) -- strat_energy_transport
Electric-vehicle car population and new registrations by fuel type, and EV charging-point counts.

Three cuts, all LTA-sourced:
  * car_population_by_fueltype  -- "Annual Car Population by Make" (data.gov.sg): summed across all
                                    makes, by year x fuel_type. LTA only started publishing the fuel-
                                    type split in this resource from 2022; total car population (all
                                    fuel types combined) is reported back to 2005 for context.
  * new_registrations_by_fueltype -- "New Registration of Cars by Make" (data.gov.sg, monthly):
                                    summed to annual, by year x fuel_type. 2016-2025 (2025 partial,
                                    Jan-May only as published).
  * ev_charging_points          -- LTA does not publish a continuous annual series for this (checked
                                    data.gov.sg and LTA DataMall listings; nothing found). Hand-
                                    recorded point observations, each individually cited to a dated
                                    official LTA factsheet -- not a fabricated series.

Both fuel-type datasets were cross-checked against each other during research: e.g. the population
dataset's "Electric" stock rises 6,569 (2022) -> 12,018 (2023) -> 26,339 (2024), a net change of
+5,449 / +14,321, closely matching the registrations dataset's new-Electric-registrations flow of
5,468 (2023) / 14,448 (2024) -- consistent, as expected (small gap = deregistrations/exports).

Per the task brief, the Green Plan's "60,000 charging points by 2030" TARGET is intentionally not
recorded here -- that belongs to the sibling Targets-vs-Achievement lane. Only actual deployed
counts are captured below.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, save_raw, num, ckpt_mark
from collections import defaultdict

FLOOR = "2005"
DGS_CAR_POPULATION = "d_20d3fc7f08caa581c5586df51a8993c5"   # LTA -- Annual Car Population by Make
DGS_NEW_REGISTRATIONS = "d_d3f4d708e1d0a37b4365414e2fad3a07"  # LTA -- New Registration of Cars by Make (monthly)

EV_CHARGING_POINTS_POINTS = [
    {"asof": "2020-11-30", "charging_points": 600, "approx": True,
     "detail": "first URA/LTA pilot tender, 'more than 600' charging points at over 200 public "
               "carparks (exact count not published)",
     "source": "LTA factsheet, 'Accelerating Nationwide Deployment of Electric Vehicle Charging "
               "Points', Mar 2021"},
    {"asof": "2024-08-31", "charging_points": 13800, "approx": True,
     "detail": "'around 13,800' registered EV charging points islandwide; EV charging points "
               "installed in about half of all HDB carparks (~1,000 carparks); LTA co-funded "
               "'more than 1,200' chargers in non-landed private residences via the EV Common "
               "Charger Grant",
     "source": "LTA factsheet, 'Expanding Singapore's Electric Vehicle Charging Infrastructure', "
               "Aug 2024"},
]


def _annual_by_fueltype(records: list[dict], year_key: str, year_from_month: bool = False) -> dict:
    """[{year|month, fuel_type, number}, ...] -> {fuel_type: [{t:'YYYY', v: summed number}]}."""
    tot = defaultdict(lambda: defaultdict(float))
    for r in records:
        ft = r.get("fuel_type")
        if not ft:
            continue
        yr = r[year_key][:4] if year_from_month else r[year_key]
        if yr < FLOOR:
            continue
        n = num(r.get("number"))
        if n is not None:
            tot[ft][yr] += n
    out = {}
    for ft, byyear in tot.items():
        out[ft] = sorted(({"t": y, "v": v} for y, v in byyear.items()), key=lambda d: d["t"])
    return out


def run():
    # -- car population by fuel type (stock), + total population regardless of fuel type --
    pop_recs = dgs_datastore(DGS_CAR_POPULATION, limit=10000)
    pop_by_fueltype = _annual_by_fueltype(pop_recs, "year")
    total_pop = defaultdict(float)
    for r in pop_recs:
        if r.get("year") and r["year"] >= FLOOR:
            n = num(r.get("number"))
            if n is not None:
                total_pop[r["year"]] += n
    total_car_population = sorted(({"t": y, "v": v} for y, v in total_pop.items()), key=lambda d: d["t"])
    ev_pop_series = pop_by_fueltype.get("Electric", [])
    pop_fueltype_years = sorted({p["t"] for series in pop_by_fueltype.values() for p in series})

    # -- new registrations by fuel type (flow), monthly source summed to annual --
    reg_recs = dgs_datastore(DGS_NEW_REGISTRATIONS, limit=10000)
    reg_by_fueltype = _annual_by_fueltype(reg_recs, "month", year_from_month=True)
    ev_reg_series = reg_by_fueltype.get("Electric", [])
    reg_years = sorted({p["t"] for series in reg_by_fueltype.values() for p in series})

    payload = {
        "car_population_by_fueltype": pop_by_fueltype,          # {"Electric":[{t,v}], "Petrol-Electric":[...], ...} -- vehicle count (stock) at year-end
        "total_car_population": total_car_population,           # [{t,v}] -- all fuel types combined, denominator for share calcs
        "new_registrations_by_fueltype": reg_by_fueltype,        # {"Electric":[{t,v}], ...} -- new registrations (flow) per calendar year
        "ev_charging_points": EV_CHARGING_POINTS_POINTS,         # hand-curated dated point observations, see notes
    }

    save_raw(
        "strat_energy_transport", payload,
        sources=[
            {"name": "Annual Car Population by Make",
             "url": "https://data.gov.sg/datasets/d_20d3fc7f08caa581c5586df51a8993c5/view",
             "publisher": "Land Transport Authority (LTA), via data.gov.sg"},
            {"name": "New Registration of Cars by Make",
             "url": "https://data.gov.sg/datasets/d_d3f4d708e1d0a37b4365414e2fad3a07/view",
             "publisher": "Land Transport Authority (LTA), via data.gov.sg"},
            {"name": "Factsheet: Accelerating Nationwide Deployment of Electric Vehicle Charging Points",
             "url": "https://www.lta.gov.sg/content/ltagov/en/newsroom/2021/3/news-release/Accelerating_nationwide_deployment_of_electric_vehicle_charging_points.html",
             "publisher": "Land Transport Authority (LTA)"},
            {"name": "Factsheet: Expanding Singapore's Electric Vehicle Charging Infrastructure",
             "url": "https://www.lta.gov.sg/content/ltagov/en/newsroom/2024/8/news-releases/expanding_Singapore_ev_charging_infra.html",
             "publisher": "Land Transport Authority (LTA)"},
        ],
        notes=[
            "shape: car_population_by_fueltype / new_registrations_by_fueltype = {fuel_type: "
            "[{t:'YYYY', v: count}]}, summed across all makes/models/importer types/vehicle types. "
            "total_car_population = [{t,v}], all fuel types combined. ev_charging_points = hand-"
            "curated list of dated point observations (see 'detail'/'source' per item), not a "
            "continuous machine-pulled series.",
            f"car_population_by_fueltype real coverage: {pop_fueltype_years[0]}..{pop_fueltype_years[-1]} "
            f"({len(pop_fueltype_years)} yrs) -- LTA only began publishing the fuel-type split in this "
            "resource from 2022 even though the underlying dataset runs 2005-2024; total_car_population "
            "(no fuel split) is reported for the full 2005-2024 range instead.",
            f"new_registrations_by_fueltype real coverage: {reg_years[0]}..{reg_years[-1]} "
            f"({len(reg_years)} yrs); {reg_years[-1]} is a PARTIAL year (source dataset runs "
            "Jan2016-May2025 as published) -- do not compare it to full-year totals without prorating.",
            "cross-check performed during research: population-series 'Electric' stock deltas "
            "(+5,449 in 2023, +14,321 in 2024) closely track registrations-series 'Electric' new-"
            "registration flow (5,468 in 2023, 14,448 in 2024) -- the two independently-fetched LTA "
            "series are mutually consistent.",
            "ev_charging_points: no continuous annual series is published by LTA/EMA (checked "
            "data.gov.sg dataset listings and LTA DataMall) -- only dated snapshot figures in LTA "
            "factsheets/press releases exist. The Green Plan's 60,000-by-2030 charging-point TARGET "
            "is deliberately excluded here per the task brief; it belongs to the sibling "
            "Targets-vs-Achievement lane. Only actual deployed counts are recorded.",
        ],
    )
    ckpt_mark("strat_energy_transport", rows=len(ev_pop_series) + len(ev_reg_series),
              note=f"pop {pop_fueltype_years[0]}..{pop_fueltype_years[-1]}; reg {reg_years[0]}..{reg_years[-1]}")
    print(f"strat_energy_transport: car_population_by_fueltype={sum(len(v) for v in pop_by_fueltype.values())} pts "
          f"({pop_fueltype_years[0]}..{pop_fueltype_years[-1]}), total_car_population={len(total_car_population)} pts, "
          f"new_registrations_by_fueltype={sum(len(v) for v in reg_by_fueltype.values())} pts "
          f"({reg_years[0]}..{reg_years[-1]}), ev_charging_points={len(EV_CHARGING_POINTS_POINTS)} point obs")


if __name__ == "__main__":
    run()
