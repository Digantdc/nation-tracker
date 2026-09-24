"""society_citizenship -- Singapore citizenships and permanent residencies GRANTED per year, with
the published profile of each cohort (age band, region of origin, qualification), plus children
granted citizenship by descent. Source: SingStat Table Builder M810781 / M810841, which republish
the National Population and Talent Division's annual "Population in Brief" figures (calendar years,
2012 onward). Region of origin is published only as Southeast Asian / Other Asian / Other countries
-- no country-level breakdown exists.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark
from society_lib import src, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"


def main():
    payload, sources, notes = {}, [], []
    grants, meta = singstat_series("M810781")
    payload["grants_profile"] = grants
    sources.append(src(meta.get("title"), SS_URL.format("M810781"), "SingStat (NPTD Population in Brief)"))
    desc, meta2 = singstat_series("M810841")
    payload["children_by_descent"] = desc
    sources.append(src(meta2.get("title"), SS_URL.format("M810841"), "SingStat (NPTD Population in Brief)"))
    notes.append("Totals are counts of persons granted in the calendar year; the profile rows under each "
                 "total are percentages of that year's cohort (age band, region of origin, highest "
                 "qualification among those aged 20+). Region of origin has three published buckets only.")
    notes.append("Not available: grants by specific country of origin, by ethnic group, or monthly; "
                 "citizenship renunciations; applications received vs approved.")
    save_raw("society_citizenship", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_citizenship", ok=rows > 0, rows=rows)
    print(f"society_citizenship OK: {list(payload)} ~{rows} data points")


if __name__ == "__main__":
    main()
