"""Lane H (edu_) -- edu_attainment
Highest qualification attained by resident population (25+, with an age-group breakdown that
includes 25-34), mean years of schooling, literacy rate, completion rate by level, and graduate
numbers by field of study (university / polytechnic diploma / polytechnic advanced diploma).
All SingStat, 20y+ where the table's own history allows.

"Cohort participation rate in publicly-funded degree programmes" (the brief's other attainment
ask) is recorded under NOT AVAILABLE in docs/SOURCES_EDU.md -- not found on SingStat or
data.gov.sg (checked "cohort participation", "publicly-funded", "COPE", "degree cohort" -- 0 hits
each); it appears to be published only as a policy figure in Budget speeches / MOE press
releases, never as a structured open dataset or time series.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark
from edu_lib import src, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"


def _land(payload, sources, key, resource_id, title_fallback, **kw):
    series, meta = singstat_series(resource_id, **kw)
    payload[key] = {k: v["points"] for k, v in series.items()}
    sources.append(src(meta.get("title") or title_fallback, SS_URL.format(resource_id), "SingStat"))
    return series


def main():
    payload, sources, notes = {}, [], []

    _land(payload, sources, "hqa_profile_pct_25plus", "M850701",
          "Education Profile Of Singapore Residents Aged 25 Years & Over By Selected HQA (%)")

    # Default view only returns 2 of ~6 top-level qualification bands (Total, Below Secondary) --
    # same SingStat "default view" truncation common.py's singstat_series() docstring warns about.
    # Pass searches= for the other bands so 25-34 (and every other age group) x every HQA band lands.
    _land(payload, sources, "hqa_by_sex_age_group", "M850581",
          "Singapore Residents Aged 25 Years & Over By Highest Qualification Attained, Sex And Age Group",
          searches=["Secondary", "Post-Secondary", "Tertiary", "Diploma", "Degree"])
    notes.append("hqa_by_sex_age_group age bands are 5-year (25-29, 30-34, ...); the brief's "
                 "'25-34' cut = sum of the '25 - 29 Years' and '30 - 34 Years' series (not "
                 "pre-summed here -- both official 5-year bands are landed as published).")

    _land(payload, sources, "mean_years_of_schooling", "M850591", "Mean Years Of Schooling")
    _land(payload, sources, "literacy_rate", "M850001", "Indicators On Education And Literacy")
    _land(payload, sources, "completion_rate_by_level_sex", "M850861", "Completion Rate By Level Of Education And Sex")

    _land(payload, sources, "university_graduates_by_field_sex", "M850511",
          "Graduates From University First Degree Courses By Type Of Course And Sex")
    _land(payload, sources, "polytechnic_diploma_graduates_by_field_sex", "M850501",
          "Graduates From Polytechnic Diploma Courses By Type Of Course And Sex")
    _land(payload, sources, "polytechnic_adv_diploma_graduates_by_field", "M850541",
          "Graduates From Polytechnic Advanced Diploma Courses By Type Of Course")

    notes.append("NOT AVAILABLE (see docs/SOURCES_EDU.md): cohort participation rate in "
                 "publicly-funded degree programmes -- no SingStat or data.gov.sg dataset found.")

    save_raw("edu_attainment", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("edu_attainment", ok=rows > 0, rows=rows)
    print(f"edu_attainment OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
