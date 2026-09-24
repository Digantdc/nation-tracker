"""society_households -- resident households by dwelling type, average household size, home
ownership rate, households by tenancy, household expenditure by category (HES). 20y+ annual.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark, raw_data
from society_lib import src, wide_csv_to_long, count_rows, poll_download_retry
import csv, io

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_DS = "https://data.gov.sg/datasets/{}/view"


def _dgs_wide(dataset_id):
    b = poll_download_retry(dataset_id)
    rows = list(csv.DictReader(io.StringIO(b.decode("utf8", "replace"))))
    return wide_csv_to_long(rows, label_field="DataSeries")


def main():
    payload, sources, notes = {}, [], []

    dwell, meta = singstat_series("M810351", searches=["HDB", "Condominium", "Landed", "Total"])
    payload["households_by_dwelling_type"] = dwell
    sources.append(src(meta.get("title"), SS_URL.format("M810351"), "SingStat"))

    ten, meta = singstat_series("M810401", searches=["Owner", "Rented", "HDB", "Total"])
    payload["households_by_tenancy_and_ownership_rate"] = ten
    sources.append(src(meta.get("title"), SS_URL.format("M810401"), "SingStat"))

    payload["household_expenditure_by_category"] = _dgs_wide("d_7a24e1f85969c45ad68a89f7acf4e7a8")
    sources.append(src("Average Monthly Household Expenditure Among Resident Households By Type "
                        "Of Goods And Services, Quinquennial (1993-2023)",
                        DGS_DS.format("d_7a24e1f85969c45ad68a89f7acf4e7a8"),
                        "Singapore Department of Statistics (data.gov.sg)"))

    payload["household_expenditure_distribution_by_category"] = _dgs_wide("d_b019b2a59996e9c7dd926898e16a7412")
    sources.append(src("Distribution Of Monthly Household Expenditure By Type Of Goods And "
                        "Services, Quinquennial (1993-2023)",
                        DGS_DS.format("d_b019b2a59996e9c7dd926898e16a7412"),
                        "Singapore Department of Statistics (data.gov.sg)"))
    notes.append("Household Expenditure Survey is quinquennial (1993/2003/2008/2013/2018/2023 "
                 "roughly every 5y), not annual -- real publisher cadence, not a gap.")

    # Average household size: no dedicated official series found (SingStat search: 0 hits) --
    # derive from two official annual series already fetched by this lane: resident population
    # (society_population/core_indicators) / resident households (households_by_dwelling_type).
    try:
        pop = raw_data("society_population", {}) or {}
        pop_pts = {p["t"]: p["v"] for p in pop.get("core_indicators", {}).get("Resident Population", {}).get("points", [])}
        hh_pts = {p["t"]: p["v"] for p in dwell.get("Resident Households", {}).get("points", [])}
        years = sorted(set(pop_pts) & set(hh_pts))
        payload["avg_household_size_derived"] = [
            {"t": y, "v": round(pop_pts[y] / hh_pts[y], 3)} for y in years if hh_pts[y]
        ]
        notes.append("avg_household_size_derived[t].v = resident_population[t] / "
                     "resident_households[t] -- DERIVED from two official SingStat series "
                     "(M810001 Resident Population, M810351 Resident Households); no dedicated "
                     "'Average Household Size' series is separately published.")
    except Exception as ex:  # noqa: BLE001
        notes.append(f"avg_household_size_derived failed (run society_population.py first?): {ex}")

    save_raw("society_households", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_households", ok=rows > 0, rows=rows)
    print(f"society_households OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
