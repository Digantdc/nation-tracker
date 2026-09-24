"""Lane H (edu_) -- edu_lifelong
SkillsFuture / continuing education and training: training places taken up and completed under
ITE's Skills/CET and Continuing Academic Education programmes, Singapore Workforce Skills
Qualifications (WSQ) trainee counts, full-time institutional traineeship intake/completion, and
the one official participation-rate survey (formal + non-formal education/training, youth and
adults) SingStat publishes.

Two items the brief names are NOT AVAILABLE as structured data -- checked and recorded in
docs/SOURCES_EDU.md:
  * SkillsFuture Credit claims/utilisation -- no SingStat or data.gov.sg dataset (checked
    "skillsfuture", "credit", searched data.gov.sg's SkillsFuture Singapore agency listing: only
    course-catalogue datasets, not usage statistics). The only official figure found via WebSearch
    is a single point from a 2021 MOE Parliamentary Reply (23.5% of eligible Singaporeans had used
    their SkillsFuture Credit as of end-Aug 2020) -- a one-off press figure, not a time series;
    not landed as fake structured data.
  * "Training participation rate of the resident workforce" in MOM's specific sense (resident
    labour force aged 15-64, job-related structured training, from MOM's Comprehensive Labour
    Force Survey) -- published only inside MOM's PDF reports (Labour Force in Singapore, annual)
    and stats.mom.gov.sg summary pages, not as a downloadable dataset (checked SingStat and
    data.gov.sg: 0 hits for "training participation", "CET participation", "lifelong learning";
    confirmed via WebFetch that stats.mom.gov.sg's Labour Force summary-table page links only to
    PDF reports, no CSV/XLS). participation_rate_education_training_youth_adults below (SingStat
    M850871) is the closest official STRUCTURED cross-check landed instead -- a different survey
    (formal + non-formal education/training, ages 16+, not MOM's resident-labour-force-specific
    definition).
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark
from edu_lib import src, count_rows, datastore_retry, flat_rows, wide_indent_to_long

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_DS = "https://data.gov.sg/datasets/{}/view"


def _land(payload, sources, key, resource_id, title_fallback, **kw):
    series, meta = singstat_series(resource_id, **kw)
    payload[key] = {k: v["points"] for k, v in series.items()}
    sources.append(src(meta.get("title") or title_fallback, SS_URL.format(resource_id), "SingStat"))


def main():
    payload, sources, notes = {}, [], []

    _land(payload, sources, "training_places_skills_cae_programmes", "M850571",
          "Training Places Taken Up Under The Skills Training And Continuing Academic Education "
          "Programmes And Persons Who Completed The Programmes")
    _land(payload, sources, "participation_rate_education_training_youth_adults", "M850871",
          "Participation Rate Of Youth And Adults In Formal And Non-Formal Education And Training "
          "In The Previous 12 Months By Sex And Age Group")
    _land(payload, sources, "wsq_trainees_by_age_hqa_sex", "M183091",
          "Singapore Workforce Skills Qualifications (WSQ) Trainees By Age, Highest Qualification "
          "Attained (HQA), And Sex")
    _land(payload, sources, "wsq_trainees_by_wsq_level", "M183101",
          "Singapore Workforce Skills Qualifications (WSQ) Trainees By Level Of WSQ Statement Of Attainment")
    notes.append("participation_rate_education_training_youth_adults is Ad-Hoc frequency (only "
                 "2015 and 2023 published, not annual) -- landed as-is, no interpolation.")

    for key, ds_id, field, label in [
        ("ite_cet_training_places_by_course", "d_d1fbb24161f78e72bed494bd2ba9d091",
         "training_places", "Training Places of CET Skills And Continuing Academic Education Programmes at ITE"),
        ("ite_cet_completion_by_course", "d_12f286e0ae3a84389b545888de250e4b",
         "completion_count", "Completion Count of CET Skills And Continuing Academic Education Programmes at ITE"),
    ]:
        recs = datastore_retry(ds_id)
        payload[key] = flat_rows(recs, numeric_fields=[field])
        sources.append(src(f"{label}, Annual", DGS_DS.format(ds_id), "Institute of Technical Education (data.gov.sg)"))

    # Full-time institutional training/traineeship intake+completion -- wide, one-level indented
    # DataSeries CSV-shaped table (distinct from the ITE-specific CET tables above: this one is
    # SkillsFuture's cross-institution full-time WSQ traineeship programme).
    recs = datastore_retry("d_136b811b75d82bcdc54f2e4cbe56d83a")
    payload["ft_institutional_training_traineeship_intake"] = wide_indent_to_long(recs)
    sources.append(src("Intake Of Students/Trainees Under The Full-Time Institutional Training And "
                        "Traineeship Programmes And Students/Trainees Who Completed The Programmes, Annual",
                        DGS_DS.format("d_136b811b75d82bcdc54f2e4cbe56d83a"),
                        "Singapore Department of Statistics (data.gov.sg)"))

    notes.append("NOT AVAILABLE (see docs/SOURCES_EDU.md and this module's docstring): SkillsFuture "
                 "Credit claims/utilisation (no structured dataset, only a single 2021 Parliamentary-"
                 "reply figure); MOM's resident-workforce training participation rate in its specific "
                 "definition (PDF-only, no dataset -- participation_rate_education_training_youth_"
                 "adults above is the closest official structured cross-check, a different survey).")

    save_raw("edu_lifelong", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("edu_lifelong", ok=rows > 0, rows=rows)
    print(f"edu_lifelong OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
