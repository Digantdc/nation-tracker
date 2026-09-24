"""society_population -- national population: totals by residency, age/sex, ethnic group,
births/deaths/TFR, old-age dependency, median age, net migration. 20y+ annual (SingStat).
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark
from society_lib import src, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"


def main():
    payload, sources, notes = {}, [], []

    core, meta = singstat_series("M810001", searches=["Population", "Ratio", "Age", "Density", "Sex"])
    payload["core_indicators"] = core
    sources.append(src(meta.get("title"), SS_URL.format("M810001"), "SingStat"))

    bf, meta = singstat_series("M810091")
    payload["births_fertility"] = bf
    sources.append(src(meta.get("title"), SS_URL.format("M810091"), "SingStat"))

    dth, meta = singstat_series("M810851")
    payload["resident_deaths_by_age_sex"] = dth
    sources.append(src(meta.get("title"), SS_URL.format("M810851"), "SingStat"))

    eth, meta = singstat_series("M810011", searches=["Chinese", "Malay", "Indian", "Others", "Total"])
    payload["residents_by_age_ethnic_sex"] = eth
    sources.append(src(meta.get("title"), SS_URL.format("M810011"), "SingStat"))

    cit, meta = singstat_series("M810671", searches=["Chinese", "Malay", "Indian", "Others", "Total"])
    payload["citizens_by_age_ethnic_sex"] = cit
    sources.append(src(meta.get("title"), SS_URL.format("M810671"), "SingStat"))

    pas, meta = singstat_series("M810791")
    payload["nonresident_by_pass_type_share"] = pas
    sources.append(src(meta.get("title"), SS_URL.format("M810791"), "SingStat"))

    reg, meta = singstat_series("M810771", searches=["Central", "East", "North", "West", "Total"])
    payload["residents_by_planning_region_age_sex"] = reg
    sources.append(src(meta.get("title"), SS_URL.format("M810771"), "SingStat"))
    notes.append("residents_by_planning_region_age_sex is annual but at the 5-region level, not "
                 "planning-area level -- see society_population_area for the region-sliceable "
                 "(planning area / subzone) census-year snapshots.")

    # Net migration: no official series exists (confirmed via SingStat keyword search: "net
    # migration" / "migration" -> 0 hits). Derive as a clearly-labelled residual from two
    # official series: (resident population level change) - (natural increase). Not invented --
    # both inputs are official; the residual itself is NOT an official published figure.
    try:
        res_pts = {p["t"]: p["v"] for p in core.get("Resident Population", {}).get("points", [])}
        ni_pts = {p["t"]: p["v"] for p in core.get("Resident Natural Increase", {}).get("points", [])}
        years = sorted(res_pts)
        derived = []
        for prev_y, y in zip(years, years[1:]):
            if y in ni_pts:
                derived.append({"t": y, "v": round(res_pts[y] - res_pts[prev_y] - ni_pts[y], 1)})
        payload["net_migration_derived"] = derived
        notes.append("net_migration_derived[t].v = resident_population[t]-resident_population[t-1]"
                     "-natural_increase[t], a DERIVED residual (not an official series). No "
                     "official net-migration series is published by SingStat or data.gov.sg.")
    except Exception as ex:  # noqa: BLE001
        notes.append(f"net_migration_derived computation failed: {ex}")

    save_raw("society_population", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_population", ok=rows > 0, rows=rows)
    print(f"society_population OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
