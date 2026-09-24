"""Lane H (edu_) -- edu_enrolment
Enrolment by level: MOE Kindergarten, primary, secondary, junior college/Millennia Institute, ITE,
polytechnic, university (+ postgraduate/higher-degree and the two arts institutions NAFA/LASALLE).
SingStat headline + level-specific tables, plus MOE-direct data.gov.sg course-level detail for
ITE/Polytechnic/Pre-University.

Local/international split: NOT AVAILABLE -- checked M850251 (Enrolment In Educational
Institutions), M850741/M850771 (FT Polytechnic/University enrolment by sex) and the MOE-direct
intake/enrolment/graduates-by-course datasets; none carry a citizenship/residency dimension. MOE
does not publish a by-institution local-vs-international student split as open data (recorded in
docs/SOURCES_EDU.md under NOT AVAILABLE).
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

    _land(payload, sources, "by_institution_type_headline", "M850251",
          "Enrolment In Educational Institutions (Total > Primary/Secondary/JC/ITE/Arts/"
          "Polytechnics/NIE/Universities)")
    _land(payload, sources, "primary_by_level_sex_age", "M850411",
          "Enrolment In Government And Government-Aided Primary Schools By Level, Sex And Age")
    _land(payload, sources, "secondary_jc_by_level_sex_age", "M850241",
          "Enrolment In Government, Government-Aided, Independent, Specialised Independent And "
          "Specialised Secondary Schools And Junior Colleges By Level, Sex And Age")
    _land(payload, sources, "polytechnic_ft_by_sex", "M850741", "Number Of Full-Time Polytechnic Students Enrolment By Sex")
    _land(payload, sources, "university_ft_by_field_sex", "M850771", "Number Of Full-Time University Students Enrolment By Sex")
    _land(payload, sources, "higher_degree_by_field", "M850531", "Enrolment In Higher Degree Courses By Type Of Course")
    _land(payload, sources, "arts_institution_by_course_level", "M850611", "Enrolment In Arts Institution By Course And Level")
    _land(payload, sources, "students_by_school_level_region_sex", "M850801",
          "Number Of Students By School Level, Planning Region And Sex")
    _land(payload, sources, "gross_enrolment_ratio_by_level", "M850681",
          "Combined And Gross Enrolment Ratio For Primary, Secondary & Tertiary Education")
    _land(payload, sources, "gender_parity_index_enrolment", "M850821",
          "Gender Parity Index For Gross Enrolment Ratio, For Primary, Secondary & Tertiary Education")
    notes.append("students_by_school_level_region_sex covers 2023-2025 only (region-sliceable, "
                 "recent SingStat addition); all other series here run to their table's full history.")

    # MOE-direct, data.gov.sg -- course-level detail SingStat's aggregate tables don't carry.
    for key, ds_id, numeric_fields, label in [
        ("ite_intake_enrolment_graduates_by_course", "d_24b8751abfc87a4f054f61186c2fe1ba",
         ["intake", "enrolment", "graduates"], "Intake, Enrolment and Graduates of ITE by Course"),
        ("polytechnic_intake_enrolment_graduates_by_course", "d_78a8224856234eafbbc44d3d3edacd19",
         ["intake", "enrolment", "graduates"], "Intake, Enrolment and Graduates of Polytechnics by Course"),
        ("preu_enrolment_by_course_level", "d_a27483941350c79947ebac7803df48d7",
         ["enrolment_preu"], "Pre-University Enrolment by Course and Level"),
        ("private_schools_enrolment_teaching_staff", "d_af80eed3517888b8e4140400d4bb01d1",
         ["enrolment", "teaching_staff"], "Private Schools: Student Enrolment and Teaching Staff"),
        ("moe_kindergarten_enrolment", "d_4eb4afea3120e24369bcd20669a1a1cd",
         ["enrolment"], "Enrolment - MOE Kindergartens"),
    ]:
        recs = datastore_retry(ds_id)
        payload[key] = flat_rows(recs, numeric_fields=numeric_fields)
        sources.append(src(f"{label}, Annual", DGS_DS.format(ds_id), "Ministry of Education (data.gov.sg)"))

    notes.append("NOT AVAILABLE (see docs/SOURCES_EDU.md): local vs. international student split "
                 "by institution -- no SingStat or data.gov.sg dataset carries a citizenship/"
                 "residency dimension on any enrolment table checked.")
    notes.append("preu_enrolment_by_course_level.level gives the JC/MI split the brief asks for: "
                 "'Junior College 1'/'Junior College 2' = the 2-year JC track, 'Pre-University "
                 "1'/'2'/'3' = Millennia Institute's 3-year track (confirmed against the live data, "
                 "2026-09-04). MOE's raw 'level' strings are used as published, not renamed.")

    save_raw("edu_enrolment", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("edu_enrolment", ok=rows > 0, rows=rows)
    print(f"edu_enrolment OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
