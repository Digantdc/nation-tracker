"""Lane F (strat_) -- strat_energy_climate
National GHG inventory and the legislated carbon tax rate schedule.

Two official data cuts plus one hand-curated legislative schedule:
  * ghg_emissions   -- "Greenhouse Gas Emissions By Gas Type, Annual" (NEA via data.gov.sg): total
                        national GHG emissions plus the CO2/CH4/N2O/HFCs/PFCs/SF6/NF3 breakdown and
                        each gas's % of total. 2000-2023 -- the longest official emissions series
                        found (24 yrs, exceeds the 20y floor).
  * ghg_by_sector   -- "Greenhouse Gas Emissions By Sector, Annual" (NCCS via data.gov.sg): Primary
                        (direct) and Secondary (allocated) emissions by Power/Industry/Transport/
                        Buildings/Household/Waste&Water/Others. Only 2020-2023 published digitally --
                        real coverage reported as-is, not padded.
  * carbon_tax_schedule -- NCCS does not expose the carbon tax rate schedule as a dataset/API (it is
                        a legislated schedule under the Carbon Pricing Act, not a statistical series).
                        Hand-entered from NCCS's own official schedule page (fetched and quoted
                        directly, not inferred), one row per rate band, expanded to one row per year
                        for direct joins. Every rate matches the text on the cited NCCS URL verbatim.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, save_raw, num, ckpt_mark

FLOOR = "2005"
DGS_GHG_BY_GAS = "d_3be7aef7d4ea78f597bf9f5e90b58dd4"      # NEA -- Greenhouse Gas Emissions By Gas Type, Annual
DGS_GHG_BY_SECTOR = "d_1b8dcef6bf32ece26deca60e59d99f71"   # NCCS -- Greenhouse Gas Emissions By Sector, Annual

# Carbon tax rate schedule, as published on NCCS's official page (fetched 2026-09-03):
# https://www.nccs.gov.sg/singapores-climate-action/mitigation-efforts/carbontax/
# "Facilities that directly emit at least 25,000 tCO2e of GHG emissions annually" are liable.
CARBON_TAX_BANDS = [
    {"year_from": 2019, "year_to": 2023, "rate_sgd_per_tco2e": 5.0, "rate_is_range": False,
     "status": "legislated -- Carbon Pricing Act, first 5 years from 2019"},
    {"year_from": 2024, "year_to": 2025, "rate_sgd_per_tco2e": 25.0, "rate_is_range": False,
     "status": "legislated -- raised with effect from 2024 (announced Budget 2022)"},
    {"year_from": 2026, "year_to": 2027, "rate_sgd_per_tco2e": 45.0, "rate_is_range": False,
     "status": "legislated -- raised to S$45/tCO2e with effect from 1 Jan 2026"},
    {"year_from": 2028, "year_to": 2030, "rate_sgd_per_tco2e": None, "rate_is_range": True,
     "rate_range_sgd_per_tco2e": [50.0, 80.0],
     "status": "government-stated planning range for 2030, not a fixed gazetted rate as of this run"},
]
CARBON_TAX_THRESHOLD_TCO2E = 25000


def _wide_row_to_ser(row: dict, floor: str = FLOOR) -> list[dict]:
    pts = []
    for k, v in row.items():
        if k in ("_id", "DataSeries") or k < floor:
            continue
        n = num(v)
        if n is not None:
            pts.append({"t": k, "v": n})
    pts.sort(key=lambda d: d["t"])
    return pts


def _expand_bands_to_years(bands: list[dict]) -> list[dict]:
    out = []
    for b in bands:
        for y in range(b["year_from"], b["year_to"] + 1):
            row = {"year": y, "rate_sgd_per_tco2e": b["rate_sgd_per_tco2e"]}
            if b.get("rate_is_range"):
                row["rate_range_sgd_per_tco2e"] = b["rate_range_sgd_per_tco2e"]
            out.append(row)
    return out


def run():
    gg_recs = dgs_datastore(DGS_GHG_BY_GAS, limit=10000)
    ghg_by_gas = {r["DataSeries"]: _wide_row_to_ser(r) for r in gg_recs}
    total_ghg = ghg_by_gas.get("Total Greenhouse Gas Emissions", [])
    ghg_years = sorted({p["t"] for p in total_ghg})

    gs_recs = dgs_datastore(DGS_GHG_BY_SECTOR, limit=10000)
    ghg_by_sector = {r["DataSeries"]: _wide_row_to_ser(r) for r in gs_recs}
    sector_years = sorted({p["t"] for series in ghg_by_sector.values() for p in series})

    carbon_tax_schedule = CARBON_TAX_BANDS
    carbon_tax_by_year = _expand_bands_to_years(CARBON_TAX_BANDS)

    payload = {
        "ghg_emissions_by_gas": ghg_by_gas,          # {"Total Greenhouse Gas Emissions": [{t,v}], "Carbon Dioxide (CO2)": [...], ...} units: million tonnes CO2e
        "ghg_emissions_by_sector": ghg_by_sector,    # {"Primary Emissions - Power": [{t,v}], ...} units: million tonnes CO2e
        "carbon_tax_schedule": carbon_tax_schedule,  # one row per legislated/announced band
        "carbon_tax_by_year": carbon_tax_by_year,    # same schedule, expanded to one row per year
        "carbon_tax_threshold_tco2e": CARBON_TAX_THRESHOLD_TCO2E,
    }

    save_raw(
        "strat_energy_climate", payload,
        sources=[
            {"name": "Greenhouse Gas Emissions By Gas Type, Annual",
             "url": "https://data.gov.sg/datasets/d_3be7aef7d4ea78f597bf9f5e90b58dd4/view",
             "publisher": "National Environment Agency (NEA), via data.gov.sg"},
            {"name": "Greenhouse Gas Emissions By Sector, Annual",
             "url": "https://data.gov.sg/datasets/d_1b8dcef6bf32ece26deca60e59d99f71/view",
             "publisher": "National Climate Change Secretariat (NCCS), via data.gov.sg"},
            {"name": "Carbon Tax (rate schedule under the Carbon Pricing Act)",
             "url": "https://www.nccs.gov.sg/singapores-climate-action/mitigation-efforts/carbontax/",
             "publisher": "National Climate Change Secretariat (NCCS)"},
        ],
        notes=[
            "shape: ghg_emissions_by_gas / ghg_emissions_by_sector = {series name: [{t:'YYYY',v}]}, "
            "units million tonnes CO2-equivalent (2006 IPCC Guidelines, AR5 GWP values), per NEA "
            "footnotes. carbon_tax_schedule = one row per legislated/announced rate band; "
            "carbon_tax_by_year = the same schedule expanded to one row per calendar year for "
            "direct joins against other annual series.",
            f"ghg_emissions_by_gas ('Total Greenhouse Gas Emissions' and per-gas breakdown) real "
            f"coverage: {ghg_years[0]}..{ghg_years[-1]} ({len(ghg_years)} yrs).",
            f"ghg_emissions_by_sector real coverage: {sector_years[0]}..{sector_years[-1]} "
            f"({len(sector_years)} yrs) -- NCCS's digital sector-split resource only goes back this "
            "far even though the gas-type total above runs from 2000; reported as-is, not padded. "
            "NCCS footnote: prior to 2022 the Industry sector figures excluded HFC/RAC emissions, "
            "which were folded in from 2022.",
            "carbon_tax_schedule / carbon_tax_by_year: hand-entered from NCCS's own schedule page "
            "(no dataset/API exists for a legislated rate schedule) -- every figure quoted verbatim "
            "from the cited URL, fetched 2026-09-03. The 2028-2030 band is NCCS's own stated planning "
            "range (S$50-80/tCO2e), not yet a fixed gazetted rate; rate_sgd_per_tco2e is null and "
            "rate_range_sgd_per_tco2e carries [50,80] for those years instead. Threshold: facilities "
            "directly emitting >=25,000 tCO2e/yr are liable (unchanged across the whole schedule).",
        ],
    )
    ckpt_mark("strat_energy_climate", rows=len(total_ghg), note=f"{ghg_years[0]}..{ghg_years[-1]}")
    print(f"strat_energy_climate: ghg_by_gas={len(ghg_by_gas)} series ({ghg_years[0]}..{ghg_years[-1]}), "
          f"ghg_by_sector={len(ghg_by_sector)} series ({sector_years[0]}..{sector_years[-1]}), "
          f"carbon_tax_schedule={len(carbon_tax_schedule)} bands / {len(carbon_tax_by_year)} yrs")


if __name__ == "__main__":
    run()
