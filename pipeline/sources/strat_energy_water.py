"""Lane F (strat_) -- strat_energy_water
NEWater volume and desalination capacity, as a share of Singapore's water supply.

  * newater_sold_mil_m3   -- "Volume of NEWater sold, Annual" (PUB via data.gov.sg). 2007-2025.
  * water_sales_by_type   -- "Water Sales, Annual" (SingStat/PUB via data.gov.sg): potable water
                              (split domestic/non-domestic), NEWater, and industrial water sold.
                              2015-2025 -- this specific resource's real digital coverage is well
                              short of 20y; reported as-is.
  * newater_share_of_sales (derived) -- NEWater sold / (potable + NEWater + industrial water sold),
                              computed from the two real PUB series above. This is NOT PUB's own
                              published "% of demand met" figure (PUB does not publish that as a
                              time series -- see notes and NOT AVAILABLE in the fragment file); it is
                              a share of metered SALES, clearly labelled as derived, not invented.
  * desalination_plants   -- PUB does not publish an annual desalination volume/share series either.
                              Hand-curated from PUB's own official plant list (commissioning years
                              confirmed against pub.gov.sg directly); per-plant capacity is included
                              ONLY where a PUB press release explicitly states the figure (SingSpring)
                              -- other plants' commonly-quoted capacities could not be pinned to an
                              official PUB source in this pass and are left null rather than guessed.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_datastore, save_raw, num, ckpt_mark

FLOOR = "2005"
DGS_NEWATER_SOLD = "d_2eceeb792a0fca1caa74304d47b46060"   # PUB -- Volume of NEWater sold, Annual
DGS_WATER_SALES = "d_9db4902c7a47357441dac7d2806032a5"    # SingStat/PUB -- Water Sales, Annual

# Hand-curated from PUB's official plant list: https://www.pub.gov.sg/Public/WaterLoop/OurWaterStory/DesalinatedWater
# (fetched 2026-09-03; page gives commissioning years only, no capacities). Capacity for SingSpring
# is separately confirmed verbatim from an official PUB press release (see 'capacity_source' below);
# other plants' capacities are left null -- see module docstring and the fragment file's NOT AVAILABLE.
DESALINATION_PLANTS = [
    {"plant": "SingSpring Desalination Plant", "commissioned": "2005-09",
     "capacity_mgd": 30.0, "capacity_m3_per_day": 136380.0,
     "capacity_source": "PUB press release, 'PUB awards concession extension for SingSpring "
                         "Desalination Plant to Keppel Infrastructure Trust' (Dec 2025): "
                         "'up to 30 million gallons per day (136,380 cubic metres per day)'"},
    {"plant": "Tuas South Desalination Plant (Tuaspring)", "commissioned": "2013",
     "capacity_mgd": None, "capacity_m3_per_day": None, "capacity_source": None},
    {"plant": "Tuas Desalination Plant", "commissioned": "2018",
     "capacity_mgd": None, "capacity_m3_per_day": None, "capacity_source": None},
    {"plant": "Keppel Marina East Desalination Plant", "commissioned": "2020",
     "capacity_mgd": None, "capacity_m3_per_day": None, "capacity_source": None},
    {"plant": "Jurong Island Desalination Plant", "commissioned": "2022-04",
     "capacity_mgd": None, "capacity_m3_per_day": None, "capacity_source": None},
]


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


def run():
    # -- NEWater sold, annual (PUB's own dedicated series) --
    nw_recs = dgs_datastore(DGS_NEWATER_SOLD, limit=10000)
    newater_sold = sorted(
        ({"t": r["year"], "v": num(r["sale_of_newater"])} for r in nw_recs
         if r.get("year") and r["year"] >= FLOOR and num(r.get("sale_of_newater")) is not None),
        key=lambda d: d["t"],
    )
    nw_years = sorted({p["t"] for p in newater_sold})

    # -- water sales by type (potable/domestic/non-domestic/NEWater/industrial) --
    ws_recs = dgs_datastore(DGS_WATER_SALES, limit=10000)
    water_sales_by_type = {r["DataSeries"]: _wide_row_to_ser(r) for r in ws_recs}
    ws_years = sorted({p["t"] for series in water_sales_by_type.values() for p in series})

    # -- derived: NEWater's share of total metered water sales (potable + NEWater + industrial) --
    potable = {p["t"]: p["v"] for p in water_sales_by_type.get("Sales Of Potable Water", [])}
    nwater = {p["t"]: p["v"] for p in water_sales_by_type.get("Sales Of Newater", [])}
    indus = {p["t"]: p["v"] for p in water_sales_by_type.get("Sales Of Industrial Water", [])}
    newater_share_of_sales = []
    for y in sorted(set(potable) & set(nwater) & set(indus)):
        denom = potable[y] + nwater[y] + indus[y]
        if denom:
            newater_share_of_sales.append({"t": y, "v": round(nwater[y] / denom, 4)})

    payload = {
        "newater_sold_mil_m3": newater_sold,                 # PUB's own series; unit confirmed via data.gov.sg column metadata: Million Cubic Metre, annual total
        "water_sales_by_type": water_sales_by_type,          # {"Sales Of Potable Water":[...], "Sales Of Newater":[...], "Sales Of Industrial Water":[...], "Domestic Use":[...], "Non-Domestic Use":[...]}
        "newater_share_of_sales": newater_share_of_sales,    # derived, see module docstring -- NOT PUB's own "% of demand" figure
        "desalination_plants": DESALINATION_PLANTS,
    }

    save_raw(
        "strat_energy_water", payload,
        sources=[
            {"name": "Volume of NEWater sold, Annual",
             "url": "https://data.gov.sg/datasets/d_2eceeb792a0fca1caa74304d47b46060/view",
             "publisher": "PUB, Singapore's National Water Agency, via data.gov.sg"},
            {"name": "Water Sales, Annual",
             "url": "https://data.gov.sg/datasets/d_9db4902c7a47357441dac7d2806032a5/view",
             "publisher": "PUB, Singapore's National Water Agency / SingStat, via data.gov.sg"},
            {"name": "Desalinated Water (Our Water Story)",
             "url": "https://www.pub.gov.sg/Public/WaterLoop/OurWaterStory/DesalinatedWater",
             "publisher": "PUB, Singapore's National Water Agency"},
            {"name": "PUB awards concession extension for SingSpring Desalination Plant to Keppel Infrastructure Trust",
             "url": "https://www.pub.gov.sg/Resources/News-Room/PressReleases/2025/12/PUB-awards-concession-extension-for-SingSpring-Desalination-Plant-to-Keppel-Infrastructure-Trust",
             "publisher": "PUB, Singapore's National Water Agency"},
        ],
        notes=[
            "shape: newater_sold_mil_m3=[{t:'YYYY',v}] (units: Million Cubic Metre per year, per "
            "data.gov.sg column metadata); water_sales_by_type={series name: [{t,v}]} (units: "
            "Million Cubic Metres Per Year, per data.gov.sg column metadata -- same unit as "
            "newater_sold_mil_m3, so the two are directly comparable/divisible); "
            "newater_share_of_sales=[{t,v}] fraction e.g. 0.30=30% (derived, see below); "
            "desalination_plants=[{plant,commissioned,capacity_mgd,capacity_m3_per_day,"
            "capacity_source}].",
            f"newater_sold_mil_m3 real coverage: {nw_years[0]}..{nw_years[-1]} ({len(nw_years)} yrs).",
            f"water_sales_by_type real coverage: {ws_years[0]}..{ws_years[-1]} ({len(ws_years)} yrs) "
            "-- this specific PUB/SingStat resource does not go back further digitally; reported as-"
            "is per the 'record the real start year' rule, not padded to 20y.",
            "newater_share_of_sales is DERIVED by this fetcher (NEWater sold / (potable + NEWater + "
            "industrial water sold), both real PUB-published series) -- it is a share of metered "
            "SALES by type, not PUB's own 'Four National Taps' demand-mix narrative (PUB states "
            "narratively that NEWater meets 'up to 40%' and desalination 'up to 30%' of current "
            "demand, but does not publish that as a dated, precise annual series -- see NOT "
            "AVAILABLE in the fragment file).",
            "desalination_plants: commissioning years are confirmed directly against PUB's own "
            "'Desalinated Water' page (5 plants). Capacity is populated ONLY for SingSpring, where "
            "an official PUB press release states the figure verbatim ('up to 30 million gallons per "
            "day (136,380 cubic metres per day)'). The other 4 plants' capacities (commonly quoted "
            "elsewhere as ~30 MGD each, ~70 MGD for Tuaspring) could not be pinned to an official "
            ".gov.sg quote in this pass (PUB's own plant-list page states no capacity figures at "
            "all) and are left null rather than sourced from non-government coverage -- see NOT "
            "AVAILABLE in the fragment file.",
        ],
    )
    ckpt_mark("strat_energy_water", rows=len(newater_sold), note=f"{nw_years[0]}..{nw_years[-1]}")
    print(f"strat_energy_water: newater_sold_mil_m3={len(newater_sold)} pts ({nw_years[0]}..{nw_years[-1]}), "
          f"water_sales_by_type={len(water_sales_by_type)} series ({ws_years[0]}..{ws_years[-1]}), "
          f"newater_share_of_sales={len(newater_share_of_sales)} pts, "
          f"desalination_plants={len(DESALINATION_PLANTS)} rows")


if __name__ == "__main__":
    run()
