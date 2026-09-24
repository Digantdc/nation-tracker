"""Lane F (strat_) -- strat_energy_power
Electricity fuel mix, generation/consumption, and solar PV deployment. FY2005 -> latest published.

Four cuts, all EMA-sourced (Energy Market Authority), all but the last two via data.gov.sg:
  * fuel_mix           -- Annual Fuel Mix for Electricity Generation by Energy Products (% by fuel,
                           Output Method). data.gov.sg's copy stops mid-2021 (EMA has not refreshed
                           this particular resource since); real coverage 2005-2021.
  * generation_gwh / consumption_gwh -- SingStat "Electricity Generation And Consumption, Annual"
                           (adapted from EMA), continuously updated through the current year.
  * consumption_by_sector -- the same table's sector breakdown of consumption (Industrial,
                           Commerce & Service, Transport, Households, Others) -- bonus detail,
                           same fetch, no extra cost.
  * solar_capacity_mwp -- Installed Capacity of Grid-Connected Solar PV by User Type (MWp/MWac).
                           data.gov.sg's copy stops at 1Q2021; real coverage 2008-2021.

EMA's own website (ema.gov.sg) publishes more current figures (fuel mix through H1 2025, solar
capacity through Q4 2025) but sits behind Incapsula bot-detection that blocks scripted fetches
(confirmed: common.get_text() returns an Incapsula challenge page, not data) -- per the hard rule
against bypassing bot-detection, this fetcher does not attempt to circumvent it. Instead,
`fuel_mix_recent_points` / `solar_capacity_recent_points` below carry a handful of precise,
individually-cited point figures surfaced through search discovery of those official EMA pages,
clearly separated from the machine-fetched series so a future re-run can tell them apart.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, save_raw, num, ckpt_mark

FLOOR = "2005"
DGS_FUEL_MIX = "d_dec34f3ed7daeb6429c8d8b7c36852d2"       # EMA -- Annual Fuel Mix for Electricity Generation
DGS_ELEC_GEN_CONS = "d_3745e3aa98ff3c4bcfcb8e1f6dffef42"  # SingStat/EMA -- Electricity Generation And Consumption, Annual
DGS_SOLAR_CAP = "d_51adcf3cc50e30e25ad68c951743db69"      # EMA -- Installed Capacity of Grid-Connected Solar PV by User Type


def _wide_row_to_ser(row: dict, floor: str = FLOOR) -> list[dict]:
    """DGS 'wide' row {'1975':'..', ..., '2025':'..', '_id':N, 'DataSeries':'Name'} -> [{t,v}, ...]."""
    pts = []
    for k, v in row.items():
        if k in ("_id", "DataSeries") or k < floor:
            continue
        n = num(v)
        if n is not None:
            pts.append({"t": k, "v": n})
    pts.sort(key=lambda d: d["t"])
    return pts


def run():
    # -- fuel mix (% of electricity generated, by energy product) --
    fm_recs = dgs_datastore(DGS_FUEL_MIX, limit=10000)
    fuel_mix = sorted(
        ({"year": r["year"], "fuel": r["energy_products"], "pct": num(r["percentage"])}
         for r in fm_recs if r.get("year") and r["year"] >= FLOOR),
        key=lambda d: (d["year"], d["fuel"]),
    )
    fm_years = sorted({r["year"] for r in fuel_mix})

    # -- generation / consumption / consumption-by-sector (GWh, annual) --
    eg_recs = dgs_datastore(DGS_ELEC_GEN_CONS, limit=10000)
    eg_by_name = {r["DataSeries"]: r for r in eg_recs}
    generation_gwh = _wide_row_to_ser(eg_by_name["Electricity Generation"])
    consumption_gwh = _wide_row_to_ser(eg_by_name["Electricity Consumption"])
    consumption_by_sector = {
        name: _wide_row_to_ser(row) for name, row in eg_by_name.items()
        if name not in ("Electricity Generation", "Electricity Consumption")
    }

    # -- solar PV installed capacity, by user type (MWp / MWac) --
    sc_recs = dgs_datastore(DGS_SOLAR_CAP, limit=10000)
    solar_capacity = sorted(
        ({"year": r["year"], "user_type": r["user_type"], "mwp": num(r["inst_cap_mwp"]), "mwac": num(r["inst_cap_mwac"])}
         for r in sc_recs if r.get("year") and r["year"] >= FLOOR),
        key=lambda d: (d["year"], d["user_type"]),
    )
    sc_years = sorted({r["year"] for r in solar_capacity})

    # -- recent point observations from EMA's own (bot-gated) statistics pages, hand-captured --
    fuel_mix_recent_points = [
        {"period": "2024", "natural_gas_pct": 94.0, "other_energy_products_pct": 2.7,
         "solar_pv_pct": 2.1, "coal_and_petroleum_pct": 1.2,
         "source": "EMA, Singapore Energy Statistics, Chapter 2: Energy Transformation"},
        {"period": "2025-H1", "natural_gas_pct": 93.1, "other_energy_products_pct": 3.0,
         "solar_pv_pct": 2.5,
         "source": "EMA, Singapore Energy Statistics, Chapter 2: Energy Transformation"},
    ]
    solar_capacity_recent_points = [
        {"asof": "2025-Q4", "installed_mwp": 2093.0, "qoq_change_mwp": 130.4, "qoq_change_pct": 7.0,
         "sector_split": {"private_sector_pct": 65.0, "town_councils_public_housing_pct": 22.8,
                           "public_service_agencies_pct": 6.8, "residential_pct": 5.5},
         "source": "EMA, Installed Capacity of Grid-Connected Solar PV Systems by User Type (statistics page)"},
    ]

    payload = {
        "fuel_mix": fuel_mix,
        "fuel_mix_recent_points": fuel_mix_recent_points,
        "generation_gwh": generation_gwh,
        "consumption_gwh": consumption_gwh,
        "consumption_by_sector_gwh": consumption_by_sector,
        "solar_capacity_mwp": solar_capacity,
        "solar_capacity_recent_points": solar_capacity_recent_points,
    }

    save_raw(
        "strat_energy_power", payload,
        sources=[
            {"name": "Annual Fuel Mix for Electricity Generation by Energy Products",
             "url": "https://data.gov.sg/datasets/d_dec34f3ed7daeb6429c8d8b7c36852d2/view",
             "publisher": "Energy Market Authority (EMA), via data.gov.sg"},
            {"name": "Electricity Generation And Consumption, Annual",
             "url": "https://data.gov.sg/datasets/d_3745e3aa98ff3c4bcfcb8e1f6dffef42/view",
             "publisher": "Singapore Dept of Statistics (SingStat), adapted from EMA, via data.gov.sg"},
            {"name": "Installed Capacity of Grid-Connected Solar Photovoltaic (PV) Systems by User Type",
             "url": "https://data.gov.sg/datasets/d_51adcf3cc50e30e25ad68c951743db69/view",
             "publisher": "Energy Market Authority (EMA), via data.gov.sg"},
            {"name": "EMA Singapore Energy Statistics, Chapter 2 / solar statistics page (point figures only)",
             "url": "https://www.ema.gov.sg/resources/singapore-energy-statistics/chapter2",
             "publisher": "Energy Market Authority (EMA)"},
        ],
        notes=[
            "shape: fuel_mix=[{year,fuel,pct}] (pct of gross electricity generated, Output Method); "
            "generation_gwh/consumption_gwh=[{t,v}] annual GWh; consumption_by_sector_gwh={sector: "
            "[{t,v}]} GWh; solar_capacity_mwp=[{year,user_type,mwp,mwac}].",
            f"fuel_mix real coverage: {fm_years[0]}..{fm_years[-1]} ({len(fm_years)} yrs). EMA's "
            "data.gov.sg resource is stamped 'Data for 2021 is as of June 2021' and has not been "
            "extended since (metadata last-touched 2024-06-06, but coverageEnd stays 2021-06-30).",
            f"solar_capacity_mwp real coverage: {sc_years[0]}..{sc_years[-1]} ({len(sc_years)} yrs); "
            "EMA notes 'Data for 2021 is as at 1Q 2021' and this resource has not been extended since.",
            "generation_gwh/consumption_gwh/consumption_by_sector_gwh run through the current year "
            "(SingStat keeps this table live, unlike EMA's own CSV uploads).",
            "fuel_mix_recent_points / solar_capacity_recent_points: EMA's own website "
            "(ema.gov.sg/resources/singapore-energy-statistics/*) carries fresher figures than the "
            "stale data.gov.sg CSVs above, but ema.gov.sg is behind Incapsula bot-detection -- "
            "common.get_text() against it returns an Incapsula challenge page, not content. Per the "
            "hard rule against bypassing bot-detection, this fetcher does not attempt that site "
            "directly. These two arrays instead hand-record a handful of precise, individually-"
            "sourced figures surfaced via search discovery of those official EMA pages -- point "
            "observations, not a machine-pulled series. Re-verify/extend by hand on future runs.",
        ],
    )
    ckpt_mark("strat_energy_power", rows=len(fuel_mix) + len(solar_capacity),
              note=f"fuel_mix {fm_years[0]}..{fm_years[-1]}; solar {sc_years[0]}..{sc_years[-1]}")
    print(f"strat_energy_power: fuel_mix={len(fuel_mix)} rows ({fm_years[0]}..{fm_years[-1]}), "
          f"generation_gwh={len(generation_gwh)} pts, consumption_gwh={len(consumption_gwh)} pts, "
          f"solar_capacity={len(solar_capacity)} rows ({sc_years[0]}..{sc_years[-1]})")


if __name__ == "__main__":
    run()
