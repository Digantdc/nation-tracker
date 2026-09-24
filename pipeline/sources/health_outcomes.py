"""Lane G (health_) -- health_outcomes: life expectancy at birth/65 by sex, infant/neonatal/
maternal mortality, age-standardised death rate, principal causes of death, NCD/suicide premature
mortality, and healthy life expectancy (HALE).

Sources, all SingStat Table Builder unless noted:
  M810501  Life Expectancy By Sex, Annual                         1957-2025
  M810481  Death And Death Rates, Annual                          1960-2025 (Crude/Infant by default
           view; Maternal Mortality Ratio, Neonatal Mortality Rate and Age-Standardised Death Rate
           are hidden behind SingStat's ~4-row default-view cap -- confirmed via probe: a plain
           tabledata call only surfaces 4 of the table's 7+ rows, same quirk documented in
           common.singstat_series' docstring for CPI. searches=["Maternal","Neonatal",
           "Standardised"] pulls the missing rows.)
  M810131  Deaths By Broad Groups Of Causes, Annual                1969-2025 (same default-view
           quirk -- default call surfaces only 4 of ~20 ICD-chapter rows; a broad searches= list
           pulls the rest: circulatory/respiratory/digestive/endocrine/nervous/congenital/
           perinatal/accidents/suicide etc.)
  M870481  Mortality Rates Attributed To Suicide, Cardiovascular Disease, Cancer, Diabetes Or
           Chronic Respiratory Disease, Annual                     2015/2016-2024 (default view
           already complete -- WHO SDG 3.4-style premature-NCD-mortality probability, plus
           suicide mortality rate by sex/age band)

Healthy life expectancy (HALE) is NOT on SingStat/data.gov.sg (confirmed 0 hits for "healthy life
expectancy", "HALE", "DALY" via singstat_search). It IS officially published, just as a one-off
study rather than an annual series: "The Burden of Disease in Singapore, 1990-2017" (Ministry of
Health Singapore + Institute for Health Metrics and Evaluation, published 2 Apr 2019), hosted on
Singapore government infrastructure (isomer-user-content.by.gov.sg) and linked from moh.gov.sg.
The two data points below (1990, 2017 -- the only two years the study models) were read directly
off Table 2 (p.20) and the Figure 1 text (p.19) of that PDF, not estimated. NOTE: this LE series
uses IHME/GBD modelled estimates, which sit a little above SingStat's own civil-registration-based
LE (M810501) for the same years -- the two are NOT the same measurement and are kept in separate
payload keys so they are never silently mixed.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark
from health_lib import src, count_rows

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor

CAUSES_OF_DEATH_SEARCHES = [
    "Infective", "Tuberculosis", "Neoplasms", "Endocrine", "Nervous", "Circulatory",
    "Respiratory", "Digestive", "Genitourinary", "Skin", "Musculoskeletal", "Congenital",
    "Perinatal", "Accidents", "Suicides", "Transport", "Blood", "Mental", "Symptoms",
    "Ill-Defined", "Pregnancy",
]

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"


def main():
    payload, sources, notes = {}, [], []

    le, meta = singstat_series("M810501", start_year=FY_START)
    payload["life_expectancy"] = le
    sources.append(src(meta.get("title"), SS_URL.format("M810501"), "SingStat"))

    dr, meta = singstat_series("M810481", start_year=FY_START,
                               searches=["Maternal", "Neonatal", "Standardised"])
    payload["death_rates"] = dr
    sources.append(src(meta.get("title"), SS_URL.format("M810481"), "SingStat"))
    notes.append("death_rates includes Crude Death Rate, Infant Mortality Rate (total/male/female), "
                "Neonatal Mortality Rate, Maternal Mortality Ratio and Age-Standardised Death Rate -- "
                "the last three only surface with an explicit search= term (SingStat's default-view "
                "row cap), see module docstring.")

    cod, meta = singstat_series("M810131", start_year=FY_START, searches=CAUSES_OF_DEATH_SEARCHES)
    payload["causes_of_death"] = cod
    sources.append(src(meta.get("title"), SS_URL.format("M810131"), "SingStat"))
    notes.append("causes_of_death keys are '>'-joined ancestry paths through SingStat's ICD-chapter "
                "row tree (e.g. 'Total Deaths By Causes > Diseases Of The Circulatory System'); "
                "assembled from a broad searches= list (module CAUSES_OF_DEATH_SEARCHES) to get past "
                "the same default-view cap noted for death_rates -- this is MOH's official broad-cause "
                "classification, i.e. 'principal causes of death by year', not a single named-disease "
                "ranking table (no such ready-made ranked table exists on SingStat; searched 'principal "
                "causes'/'leading cause' -- 0 hits).")

    ncd, meta = singstat_series("M870481", start_year=FY_START)
    payload["premature_ncd_and_suicide_mortality"] = ncd
    sources.append(src(meta.get("title"), SS_URL.format("M870481"), "SingStat"))
    notes.append("premature_ncd_and_suicide_mortality: 'Mortality Rate Attributed To ...' rows are "
                "the WHO SDG-3.4-style probability (%) of dying age 30-70 from the four main NCDs; "
                "Suicide Mortality Rate rows are per 100,000 resident population, by sex and age band.")

    # Healthy life expectancy -- manually transcribed from the primary PDF (see module docstring),
    # NOT an API endpoint. Verified 2026-09-04 directly against Table 2 (p.20) and Figure 1 (p.19)
    # of the source PDF (not taken from any secondary/summary source).
    payload["healthy_life_expectancy_gbd"] = {
        "both_sexes": {
            "life_expectancy_at_birth": [{"t": "1990", "v": 76.1}, {"t": "2017", "v": 84.8}],
            "healthy_life_expectancy_at_birth": [{"t": "1990", "v": 67.1}, {"t": "2017", "v": 74.2}],
        },
        "male": {
            "life_expectancy_at_birth": [{"t": "1990", "v": 73.5}, {"t": "2017", "v": 81.9}],
            "healthy_life_expectancy_at_birth": [{"t": "1990", "v": 65.6}, {"t": "2017", "v": 72.6}],
        },
        "female": {
            "life_expectancy_at_birth": [{"t": "1990", "v": 78.8}, {"t": "2017", "v": 87.6}],
            "healthy_life_expectancy_at_birth": [{"t": "1990", "v": 68.5}, {"t": "2017", "v": 75.8}],
        },
    }
    sources.append(src("The Burden of Disease in Singapore, 1990-2017 (Table 2 / Figure 1)",
                       "https://www.moh.gov.sg/newsroom/global-burden-of-disease-2019-study-findings/",
                       "Ministry of Health Singapore, with Institute for Health Metrics and Evaluation (IHME)"))
    notes.append("healthy_life_expectancy_gbd covers only the two years (1990, 2017) the GBD 2017 "
                "study modelled for Singapore -- it is a one-off periodic study, not an annual "
                "series (no more recent official Singapore HALE study/update was found; searched "
                "'healthy life expectancy'/'HALE'/'DALY' on SingStat -- 0 hits). Uses IHME/GBD "
                "modelled LE, which differs methodologically from SingStat's civil-registration-based "
                "life_expectancy above (e.g. both-sexes 2017 LE here is 84.8y vs SingStat's own "
                "life-table LE elsewhere in this payload for nearby years) -- do not average or "
                "otherwise mix the two LE figures.")

    rows = count_rows(payload)
    save_raw("health_outcomes", payload, sources=sources, notes=notes)
    ckpt_mark("health_outcomes", ok=rows > 0, rows=rows)
    print(f"health_outcomes OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
