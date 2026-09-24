"""Lane G (health_) -- health_burden: chronic-disease prevalence (National Population Health
Survey), cancer incidence by site, childhood obesity, notifiable/infectious disease counts, and
dementia.

Sources:
  M870401  SingStat -- Prevalence Of Overweight, Obesity, Daily Smoking, Hypertension, Diabetes
           Mellitus, Hyperlipidaemia, Sufficient Total Physical Activity And Binge Drinking Among
           Residents Aged 18-74 Years (source: National Population Health Survey / National
           Health Survey). Ad-hoc, 2007-2023, Total/Male/Female.
  M870381  SingStat -- Overweight/Severely-Overweight (Obesity) Prevalence Among Primary One
           Children, Annual. 2013-2025.
  M870081  SingStat -- Notifications Of Specific Notifiable Diseases, Annual (Dengue/DHF, Malaria,
           Enteric Fever, Viral Hepatitis, Cholera, Poliomyelitis). 1966-2024.
  d_c8f6e2c1ac21eb0d87c23cd1b4e02715  data.gov.sg/HPB -- Age-standardised incidence rate of the
           top three cancers by gender and 5-year period (colorectal/prostate/breast/etc, Segi
           World Population standardised). 1976-1980 onward.
  d_c375edebfa33e2ac0e29469a4755fc97  data.gov.sg/MOH -- Top 5 Leading Cancers by Gender, rank +
           age-standardised incidence rate by 5-year period. 2011-2015 onward.
  d_5d5508f1c954f5630d7b3aa7875d01f9  data.gov.sg/MOH -- Average Daily Polyclinic Attendances for
           Selected Diseases (Acute URTI, Acute Conjunctivitis, Acute Diarrhoea, Chickenpox, HFMD),
           by epidemiological week. 2012-2026 -- primary-care syndromic surveillance, complements
           M870081's older notifiable-disease list.
  d_a1ab62d65ae87130925c1f52a1d0c79d  data.gov.sg/MOH -- Top 4 Conditions of Polyclinic
           Attendances, % share of diagnoses by year. 2006 onward.

Dementia: no SingStat/data.gov.sg dataset exists (0 hits searching "dementia"). MOH has answered
two Parliamentary Questions in plain text (not images) with real, dated, citable figures --
landed below as a small dated snapshot (not a time series), same treatment as money_cpf.py's
current-interest-rate snapshot.

Cancer *incidence counts* by site (as opposed to the age-standardised *rate* tables above) are
published only in the Singapore Cancer Registry's narrative Annual Report (nrdo.gov.sg, PDF), not
as an open dataset -- not fetched; see docs/SOURCES_HEALTH.md NOT AVAILABLE.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, num, ckpt_mark
from health_lib import src, count_rows, datastore_retry

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_VIEW = "https://data.gov.sg/datasets/{}/view"

CANCER_TOP3 = "d_c8f6e2c1ac21eb0d87c23cd1b4e02715"
CANCER_TOP5 = "d_c375edebfa33e2ac0e29469a4755fc97"
POLYCLINIC_WEEKLY = "d_5d5508f1c954f5630d7b3aa7875d01f9"
POLYCLINIC_TOP4 = "d_a1ab62d65ae87130925c1f52a1d0c79d"


def _clean(records: list[dict], *, drop=("_id",)) -> list[dict]:
    out = []
    for r in records:
        d = {}
        for k, v in r.items():
            if k in drop:
                continue
            key = k.rstrip(".").replace(".", "_")  # e.g. 'no._of_cases' -> 'no_of_cases'
            n = num(v)
            d[key] = n if n is not None else v
        out.append(d)
    return out


def main():
    payload, sources, notes = {}, [], []

    ncd, meta = singstat_series("M870401")
    payload["ncd_risk_factor_prevalence"] = ncd
    sources.append(src(meta.get("title"), SS_URL.format("M870401"), "SingStat (source: National Population Health Survey / National Health Survey, MOH & Health Promotion Board)"))
    notes.append("ncd_risk_factor_prevalence: overweight/obesity/daily-smoking/hypertension/"
                "diabetes-mellitus/hyperlipidaemia/physical-activity/binge-drinking prevalence (%) "
                "and chronic-disease screening uptake (%), Total/Male/Female, from the National "
                "Population Health Survey (ad-hoc survey years only, not annual: 2007-2023 "
                "depending on the specific indicator).")

    p1, meta = singstat_series("M870381")
    payload["primary_one_child_obesity"] = p1
    sources.append(src(meta.get("title"), SS_URL.format("M870381"), "SingStat"))

    notif, meta = singstat_series("M870081")
    payload["notifiable_diseases_annual"] = notif
    sources.append(src(meta.get("title"), SS_URL.format("M870081"), "SingStat"))
    notes.append("notifiable_diseases_annual covers 6 legacy notifiable diseases only (Dengue/DHF, "
                "Malaria, Enteric Fever, Viral Hepatitis, Cholera, Poliomyelitis) -- this is the "
                "complete row set SingStat publishes under this table (not a default-view cap; "
                "confirmed no additional rows via search=), not the full current MOH notifiable "
                "disease list (e.g. COVID-19, HFMD, Tuberculosis, HIV are not on it). "
                "notifiable_diseases_weekly_selected below covers 5 different, more current "
                "conditions via primary-care surveillance instead.")

    top3 = datastore_retry(CANCER_TOP3, limit=10000)
    payload["cancer_incidence_top3_age_standardised"] = _clean(top3)
    sources.append(src("Age-standardised incidence rate of the top three cancers by gender and 5-year period",
                       DGS_VIEW.format(CANCER_TOP3), "Health Promotion Board (National Registry of Diseases Office), via data.gov.sg"))

    top5 = datastore_retry(CANCER_TOP5, limit=10000)
    payload["cancer_leading_top5_by_gender"] = _clean(top5)
    sources.append(src("Top 5 Leading Cancers by Gender",
                       DGS_VIEW.format(CANCER_TOP5), "Ministry of Health (National Registry of Diseases Office), via data.gov.sg"))
    notes.append("cancer_incidence_top3_age_standardised/cancer_leading_top5_by_gender: rates are "
                "per 100,000 residential population, age-standardised to the Segi World Population, "
                "by 5-year diagnosis period (not single years -- this is how the Registry itself "
                "publishes it, to keep case-count-driven rates stable) and by cancer site/gender. "
                "Underlying case COUNTS by site (vs. these standardised RATES) are only published in "
                "the Registry's narrative Annual Report PDF, not as open data -- not fetched.")

    weekly = datastore_retry(POLYCLINIC_WEEKLY, limit=20000)
    payload["polyclinic_weekly_surveillance"] = _clean(weekly)
    sources.append(src("Average Daily Polyclinic Attendances for Selected Diseases",
                       DGS_VIEW.format(POLYCLINIC_WEEKLY), "Ministry of Health, via data.gov.sg"))

    top4 = datastore_retry(POLYCLINIC_TOP4, limit=10000)
    payload["polyclinic_top4_conditions_share"] = _clean(top4)
    sources.append(src("Top 4 Conditions of Polyclinic Attendances",
                       DGS_VIEW.format(POLYCLINIC_TOP4), "Ministry of Health, via data.gov.sg"))

    # Dementia -- two dated, plain-text (not image) figures from an MOH Parliamentary Q&A reply.
    payload["dementia_snapshot"] = [
        {"as_of": "2023", "metric": "persons_living_with_dementia", "value": 74000,
         "basis": "2nd WiSE (Well-being of the Singapore Elderly) Study, Institute of Mental Health"},
        {"as_of": "2030", "metric": "persons_living_with_dementia_projected", "value": 152000,
         "basis": "MOH projection cited in the same Parliamentary reply"},
    ]
    sources.append(src("Number Of Dementia-Afflicted Patients Over Five-Year Period And Future Projections For Singapore",
                       "https://www.moh.gov.sg/newsroom/number-of-dementia-afflicted-patients-over-five-year-period-and-future-projections-for-singapore/",
                       "Ministry of Health (Parliamentary reply)"))
    notes.append("dementia_snapshot is two dated point figures from a Parliamentary reply, not a "
                "time series or open dataset -- no dementia dataset exists on SingStat/data.gov.sg "
                "(searched 'dementia' -- 0 hits) and the underlying WiSE prevalence study (Institute "
                "of Mental Health) is not published as open data either.")

    rows = count_rows(payload)
    save_raw("health_burden", payload, sources=sources, notes=notes)
    ckpt_mark("health_burden", ok=rows > 0, rows=rows)
    print(f"health_burden OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
