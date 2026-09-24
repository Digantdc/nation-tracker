"""society_employment -- where residents work: employed residents by industry, by occupation
(PMET vs non-PMET tag), employment by planning area (region-sliceable, Census years), and foreign
workforce by pass type (Employment Pass / S Pass / Work Permit / FDW).
"""
import sys, os, csv, io
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, singstat_table, save_raw, ckpt_mark
from society_lib import src, singstat_snapshot_flatten, singstat_meta, count_rows, datastore_retry, hierarchical_wide_to_long, wide_csv_to_long

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_DS = "https://data.gov.sg/datasets/{}/view"

# MOM's own published PMET definition (Professionals, Managers, Executives & Technicians) --
# used only to TAG official occupation-group rows (exact labels as published in this dataset,
# after whitespace-stripping), not to invent any number.
PMET_GROUPS = {
    "Managers & Administrators (Including Working Proprietors)", "Professionals",
    "Associate Professionals & Technicians",
}


def main():
    payload, sources, notes = {}, [], []

    # Both MOM datasets are published *wide* with real indentation-encoded hierarchy: occupation
    # is genuinely CROSSED with age group (9 occupation rows repeat under each of 11 age-band
    # parents -- a true cross-tab, not cosmetic indent), and industry nests sub-industries under
    # "Services". hierarchical_wide_to_long() ancestry-paths same-named siblings so they don't
    # collide (e.g. "Employed Residents Aged 20 - 24 Years > Professionals").
    ind_wide = datastore_retry("d_293a874aff064ea9408f31c4da9dd4bb")
    payload["employed_residents_by_industry_age"] = hierarchical_wide_to_long(ind_wide, label_field="DataSeries")
    sources.append(src("Employed Residents Aged 15 Years And Over By Industry And Age Group, "
                        "(June), Annual (2000-2025)", DGS_DS.format("d_293a874aff064ea9408f31c4da9dd4bb"),
                        "Ministry of Manpower (data.gov.sg)"))

    occ_wide = datastore_retry("d_1d7ab908d16d7b9ddf6f2c2985894119")
    occ_long = hierarchical_wide_to_long(occ_wide, label_field="DataSeries")
    for r in occ_long:
        leaf = r["series"].rsplit(" > ", 1)[-1]
        r["pmet"] = leaf in PMET_GROUPS if leaf not in {"All Occupation Groups, (Total Employed Residents)"} \
            and not leaf.startswith("Employed Residents Aged") else None
    payload["employed_residents_by_occupation_age"] = occ_long
    sources.append(src("Employed Residents Aged 15 Years And Over By Occupation And Age Group, "
                        "(June), Annual (2000-2025)", DGS_DS.format("d_1d7ab908d16d7b9ddf6f2c2985894119"),
                        "Ministry of Manpower (data.gov.sg)"))
    notes.append("employed_residents_by_occupation_age.series is an ancestry path (e.g. "
                 "'Employed Residents Aged 20 - 24 Years > Professionals') because occupation is "
                 "genuinely crossed with age group in MOM's source table (indentation-nested, not "
                 "cosmetic) -- the top-level 'All Occupation Groups...' block (no age prefix) is "
                 "the all-ages total by occupation. pmet flag is DERIVED by tagging the leaf label "
                 "against MOM's standard PMET definition (Managers & Administrators, "
                 "Professionals, Associate Professionals & Technicians = PMET; Clerical Support/"
                 "Service & Sales/Craftsmen/Plant & Machine Operators/Cleaners & Labourers/Others "
                 "= non-PMET; null on the age-band parent rows themselves and the grand total) "
                 "-- categorising official rows, not inventing a number.")

    # Employment by planning AREA OF RESIDENCE -- region-sliceable, Census years only. The
    # data.gov.sg 2010/2020 datasets are wide, one row per planning area, labelled "Number" (not
    # "DataSeries") -- reshape via wide_csv_to_long(label_field="Number") then rename to a
    # consistent {area, industry|occupation, value} shape matching the SingStat 2015 rows.
    payload["employed_by_planning_area_industry"] = {}
    payload["employed_by_planning_area_occupation"] = {}

    def _dgs_area_wide(dataset_id, dim_name):
        rows = wide_csv_to_long(datastore_retry(dataset_id), label_field="Number")
        return [{"area": r["series"], dim_name: r["t"], "value": r["v"]} for r in rows]

    for year, ind_id, occ_id in [
        ("2020", "d_a9b684696b39023c4b12f13e57aa2dfd", "d_63449f74c83eb941f87c2172f08d299c"),
        ("2010", "d_daab6e1f628186abf4c02214b99a0eb9", "d_b50749597cb4d0ce3b62574c977f2324"),
    ]:
        payload["employed_by_planning_area_industry"][year] = _dgs_area_wide(ind_id, "industry")
        sources.append(src(f"Employed/Working Residents by Planning Area of Residence and Industry "
                            f"(Census of Population {year})", DGS_DS.format(ind_id), "Singapore Department of Statistics (data.gov.sg)"))
        payload["employed_by_planning_area_occupation"][year] = _dgs_area_wide(occ_id, "occupation")
        sources.append(src(f"Employed/Working Residents by Planning Area of Residence and Occupation "
                            f"(Census of Population {year})", DGS_DS.format(occ_id), "Singapore Department of Statistics (data.gov.sg)"))

    for year, ind_id, occ_id in [("2015", "17569", "17593")]:
        try:
            # "Services" nests a 2nd level (Wholesale & Retail Trade, Transportation & Storage,
            # ...) that Manufacturing/Construction/Others don't -- 2 dim_names entries covers both.
            js = singstat_table(ind_id, limit=2000)
            payload["employed_by_planning_area_industry"][year] = singstat_snapshot_flatten(
                js, row_label="area", dim_names=["industry", "services_subindustry"])
            sources.append(src(f"{singstat_meta(js)['title']} ({singstat_meta(js)['tableType']})", SS_URL.format(ind_id), "SingStat"))
        except Exception as ex:  # noqa: BLE001
            notes.append(f"employed_by_planning_area_industry[{year}] ({ind_id}) failed: {ex}")
        try:
            js = singstat_table(occ_id, limit=2000)
            payload["employed_by_planning_area_occupation"][year] = singstat_snapshot_flatten(
                js, row_label="area", dim_names=["occupation"])
            sources.append(src(f"{singstat_meta(js)['title']} ({singstat_meta(js)['tableType']})", SS_URL.format(occ_id), "SingStat"))
        except Exception as ex:  # noqa: BLE001
            notes.append(f"employed_by_planning_area_occupation[{year}] ({occ_id}) failed: {ex}")

    # Foreign workforce by pass type (MOM stock, data.gov.sg).
    payload["foreign_workforce_by_pass_type"] = {}
    for key, ds in [
        ("total_foreign_workforce", "d_5105c8c24199312306d1dd38bbc560a8"),
        ("stock_by_pass_type", "d_ca90ebca85472a1bf8fb01362b7233fa"),
        ("excl_fdw", "d_f757d4b9db7c8977def084f0a51a46b5"),
        ("fdw_and_construction_marine_process_wph", "d_4fb775d3cc311989261fae4ad22dde09"),
    ]:
        rows = datastore_retry(ds)
        payload["foreign_workforce_by_pass_type"][key] = rows
        sources.append(src(f"{key} (MOM foreign workforce numbers)", DGS_DS.format(ds), "Ministry of Manpower (data.gov.sg)"))
    notes.append("MOM's foreign-workforce-by-pass-type data.gov.sg datasets only run Dec-2017 to "
                 "Dec-2022 (not yet republished with newer years as of this fetch); "
                 "nonresident_by_pass_type_share in society_population.json (SingStat M810791, "
                 "annual, share of non-resident population by pass type) extends this further "
                 "but as a SHARE not an absolute headcount -- cross-check both, and check MOM's "
                 "own site (mom.gov.sg/documents-and-publications/foreign-workforce-numbers) by "
                 "hand for any 2023-2025 update not yet on data.gov.sg.")

    save_raw("society_employment", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_employment", ok=rows > 0, rows=rows)
    print(f"society_employment OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
