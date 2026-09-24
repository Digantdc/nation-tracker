"""Lane H (edu_) -- edu_resources
Teachers by level, pupil-teacher ratio, schools by type, government recurrent expenditure per
student by level, and education spend as % of GDP / % of total government expenditure.

Spend-as-%-of-GDP is MOF's own published pct_gdp (edu_spend_ministry.by_type_fy, official, not
recomputed); %-of-total-government-expenditure is DERIVED there too (see that fetcher's
docstring) -- both are reused here by reference rather than refetched, so this fetcher's own
payload covers the physical-resource side: teachers, schools, pupil-teacher ratio, spend per
student.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark
from edu_lib import src, count_rows, datastore_retry, flat_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_DS = "https://data.gov.sg/datasets/{}/view"


def _land(payload, sources, key, resource_id, title_fallback, **kw):
    series, meta = singstat_series(resource_id, **kw)
    payload[key] = {k: v["points"] for k, v in series.items()}
    sources.append(src(meta.get("title") or title_fallback, SS_URL.format(resource_id), "SingStat"))


def main():
    payload, sources, notes = {}, [], []

    _land(payload, sources, "teachers_by_level_type_sex", "M850641",
          "Number Of Teachers By Level, School Type And Sex")
    _land(payload, sources, "teachers_by_level_region_sex", "M850901",
          "Number Of Teachers By School Level, Planning Region And Sex")
    notes.append("teachers_by_level_region_sex is a SINGLE-YEAR snapshot (2024 only) -- this "
                 "region x level x sex cross-tab was first published in 2024 and has no prior "
                 "years yet; region-sliceable but not yet a time series.")

    _land(payload, sources, "schools_by_level_type", "M850631", "Number Of Schools By Level And Type")
    _land(payload, sources, "schools_by_level_type_region", "M850791",
          "Number Of Schools By Level, Type And Planning Region")
    notes.append("schools_by_level_type_region covers 2023-2025 only (3 years) -- region-sliceable "
                 "but a recent addition to SingStat, unlike the 1999-2025 non-region table.")

    _land(payload, sources, "net_enrolment_gpi_pupil_teacher_ratio", "M850691",
          "Total Net Enrolment Rate, Gender Parity Index, And Pupil-Teacher Ratio For Primary And "
          "Secondary Education")
    _land(payload, sources, "schools_access_to_basic_services", "M850831",
          "Proportion Of Schools With Access To Basic Services By Type Of Services And Level Of Education")
    _land(payload, sources, "teachers_min_organised_training_pct", "M850841",
          "Proportion Of Teachers Who Have Received At Least The Minimum Organised Teacher Training "
          "By Level Of Education")

    _land(payload, sources, "govt_expenditure_on_education_by_level", "M850011",
          "Government Expenditure On Education (Operating, by level)")
    _land(payload, sources, "govt_recurrent_opex_per_student_by_level", "M850291",
          "Government Recurrent Operating Expenditure On Education Per Student")

    # MOE-direct pupil-teacher ratio, data.gov.sg -- longer history (1981-) than SingStat's
    # combined M850691 (2016-), and level-specific rather than a cross-tab.
    for key, ds_id, field, label in [
        ("pupil_teacher_ratio_primary_moe", "d_bc5a1a10afedf7d25128dae1342c9556",
         "pri_students_to_teachers", "Pupils Per Teacher in Primary Schools"),
        ("pupil_teacher_ratio_secondary_moe", "d_90c36efa54bc29bc7c2e946003889f53",
         "sec_students_to_teachers", "Pupils Per Teacher in Secondary Schools"),
    ]:
        recs = datastore_retry(ds_id)
        payload[key] = flat_rows(recs, numeric_fields=[field])
        sources.append(src(f"{label}, Annual", DGS_DS.format(ds_id), "Ministry of Education (data.gov.sg)"))

    notes.append("Spend as % of GDP: use edu_spend_ministry.by_type_fy[*].pct_gdp (MOF's own "
                 "published figure, per FY x Operating/Development) -- not duplicated here. Spend "
                 "as % of total government expenditure: use edu_spend_ministry."
                 "pct_of_total_government_expenditure_derived (DERIVED from two official SingStat "
                 "aggregates; see that fetcher's docstring) -- also not duplicated here.")

    save_raw("edu_resources", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("edu_resources", ok=rows > 0, rows=rows)
    print(f"edu_resources OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
