"""Lane G (health_) -- health_capacity: hospital beds by type/sector/region, health personnel per
10,000 population, hospital admissions (monthly + annual), A&E/specialist-outpatient/polyclinic/
dental attendances, and average length of stay by procedure.

Sources, all SingStat Table Builder unless noted:
  M870301  Beds In Inpatient Facilities, Annual                    2006-2025 (Acute/Psychiatric/
           Community Hospitals + Nursing Homes, each x Public/Not-For-Profit/Private)
  M870461  Hospital Beds By Facility Type And Planning Region, Annual   2020-2025
  M870001  Health Personnel (Per 10,000 Total Population), Annual  Doctors 1960-2024, Dentists
           1960-2024, Nurses 1974-2024, Pharmacists 2010-2024
  M870011  Registered Health Personnel (End Of Period), Annual     Doctors/Specialists/Non-
           Specialists back to 1960/1985/2008; Nurses/Dentists/Pharmacists (hidden behind
           SingStat's default-view cap -- searches=["Nurses","Dentists","Pharmacists"] pulls them)
  M870561  Health Personnel By Sex, Annual                         2016-2024, % male/female
  M870341  Hospital Admissions, Public Sector Outpatient Attendances And Day Surgeries, MONTHLY
           2006-2026 -- only 2 of 8 rows surface without search= (same default-view cap as
           M810481/M810131 in health_outcomes); searches=["Psychiatric","Community","Specialist",
           "Emergency","Polyclinics","Non-Public"] pulls the rest. This is the brief's "public
           sector hospital admissions, monthly" ask.
  M870041  Admissions To Public Sector Hospitals, Monthly          1987-2011 ONLY (confirmed this
           SingStat resource simply stops in Dec 2011 -- not a fetch truncation). Landed as a
           legacy/pre-2006 extension; M870341 is the live series.
  M870311  Hospital Admissions, Public Sector Outpatient Attendances And Day Surgeries, Annual
           2006-2025 (Polyclinics row stops at 2019 in this specific table)
  d_e818f045a9681df2db90a493803a60d2  data.gov.sg/MOH -- Attendances at Accident & Emergency
           Departments, Specialist Outpatient Clinics, Polyclinics and Public Sector Dental
           Clinics, Annual. 2006 onward -- more current than M870311's stalled Polyclinics row.

Average length of stay: no ready-made national annual average is published (checked SingStat --
0 hits for "length of stay"; the two MOH Parliamentary-reply pages found, "Length of Stay" and
"Waiting Times for Admissions at Public Hospitals", give only fragmentary 2005-2006 figures and an
un-dated "6.1 to 7 days" post-COVID claim with no year attached -- too imprecise to land as a
number). What IS available, and landed here instead, is real ALOS (Average Length Of Stay) *per
procedure per hospital* for calendar year 2023, from MOH's own published "Hospital Bill Sizes"
benchmark workbook (see health_lib.fetch_bill_sizes_sheets) -- a finer-grained, more useful, and
100% official substitute for a single national average.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, num, ckpt_mark
from health_lib import src, count_rows, datastore_retry, fetch_bill_sizes_sheets

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_VIEW = "https://data.gov.sg/datasets/{}/view"
ATTENDANCES_CURRENT = "d_e818f045a9681df2db90a493803a60d2"


def _clean(records: list[dict], *, drop=("_id",)) -> list[dict]:
    out = []
    for r in records:
        d = {}
        for k, v in r.items():
            if k in drop:
                continue
            n = num(v)
            d[k] = n if n is not None else v
        out.append(d)
    return out


def main():
    payload, sources, notes = {}, [], []

    beds, meta = singstat_series("M870301")
    payload["beds_by_facility_type_sector"] = beds
    sources.append(src(meta.get("title"), SS_URL.format("M870301"), "SingStat"))

    beds_region, meta = singstat_series("M870461")
    payload["beds_by_facility_type_region"] = beds_region
    sources.append(src(meta.get("title"), SS_URL.format("M870461"), "SingStat"))

    per10k, meta = singstat_series("M870001")
    payload["personnel_per_10000_population"] = per10k
    sources.append(src(meta.get("title"), SS_URL.format("M870001"), "SingStat"))

    counts, meta = singstat_series("M870011", searches=["Nurses", "Dentists", "Pharmacists"])
    payload["personnel_registered_counts"] = counts
    sources.append(src(meta.get("title"), SS_URL.format("M870011"), "SingStat"))

    by_sex, meta = singstat_series("M870561")
    payload["personnel_by_sex"] = by_sex
    sources.append(src(meta.get("title"), SS_URL.format("M870561"), "SingStat"))

    adm_m, meta = singstat_series("M870341", searches=["Psychiatric", "Community", "Specialist",
                                                        "Emergency", "Polyclinics", "Non-Public"])
    payload["admissions_attendances_monthly"] = adm_m
    sources.append(src(meta.get("title"), SS_URL.format("M870341"), "SingStat"))

    adm_legacy, meta = singstat_series("M870041")
    payload["admissions_monthly_legacy_1987_2011"] = adm_legacy
    sources.append(src(meta.get("title"), SS_URL.format("M870041"), "SingStat"))

    adm_a, meta = singstat_series("M870311")
    payload["admissions_attendances_annual"] = adm_a
    sources.append(src(meta.get("title"), SS_URL.format("M870311"), "SingStat"))
    notes.append("admissions_attendances_annual's 'Polyclinics' row stops at 2019 in this SingStat "
                "table; attendances_current (data.gov.sg) carries A&E/Specialist-Outpatient/"
                "Polyclinic/Dental attendances further, see below.")

    att = datastore_retry(ATTENDANCES_CURRENT, limit=10000)
    payload["attendances_current"] = _clean(att)
    sources.append(src("Attendances at Accident & Emergency Departments, Specialist Outpatient Clinics, Polyclinics and Public Sector Dental Clinics",
                       DGS_VIEW.format(ATTENDANCES_CURRENT), "Ministry of Health, via data.gov.sg"))

    bill_sheets = fetch_bill_sizes_sheets()
    payload["length_of_stay_by_tosp_procedure_2023"] = bill_sheets["tosp_alos_by_hospital"]
    payload["length_of_stay_by_medical_drg_2023"] = bill_sheets["drg_alos_by_hospital"]
    sources.append(src("Hospital Bill Sizes 2023 (ALOS by procedure/DRG x hospital x ward)",
                       "https://go.gov.sg/2023hospitalbillsizes", "Ministry of Health"))
    notes.append("length_of_stay_by_tosp_procedure_2023/length_of_stay_by_medical_drg_2023: ALOS "
                "(Average Length of Stay, in days) for calendar year 2023 discharges, by individual "
                "surgical procedure (TOSP code) or medical Diagnosis-Related Group, hospital, "
                "setting and ward type -- from MOH's published bill-size benchmark workbook. This "
                "is a single-year (2023) snapshot, not a 20-year series (MOH publishes this "
                "periodically, not annually) and is the most granular real ALOS data found; see "
                "module docstring for why a single national annual average was not landed.")
    notes.append("Bed and personnel counts here are RAW COUNTS, not per-1,000/per-10,000-population "
                "RATIOS except where the publisher itself already expresses it that way "
                "(personnel_per_10000_population is pre-computed by SingStat; bed counts are not -- "
                "no official 'beds per 1,000 population' series exists, checked via SingStat search. "
                "Following the same precedent as fiscal_debt/fiscal_gdp in this pipeline, no ratio is "
                "computed here; a builder can divide beds_by_facility_type_sector against "
                "society_population's raw population series if a per-1,000 view is wanted).")

    rows = count_rows(payload)
    save_raw("health_capacity", payload, sources=sources, notes=notes)
    ckpt_mark("health_capacity", ok=rows > 0, rows=rows)
    print(f"health_capacity OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
