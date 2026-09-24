"""Lane B (politics_*) — Singapore Police Force crime statistics, via SingStat Table
Builder (all SPF/SDP-sourced; SingStat just republishes the official series with a
uniform API, so these are still primary-source official numbers, not a secondary
compilation).

Core:
  politics_crime                 Crime Cases Recorded, Annual (national total + Physical
                                  Crimes / Scams & Cybercrimes categories) -- 2020-2025.
  politics_crime_major_offences  Cases Recorded For Selected Major Offences, Annual
                                  (national: murder, rape, robbery, housebreaking, theft,
                                  etc.) -- 2011-2025.
  politics_crime_rate_per_100k   Victims Of Selected Major Offences Per 100,000
                                  Population, Annual -- 2005-2023 (~20y); this is the
                                  closest officially-published "crime rate" series (by
                                  offence type; SingStat/SPF do not publish a single
                                  blended all-crime rate per 100k).

Supplementary (politics_crime_*): NPC-division breakdown, arrests, victims by sex/age,
unlicensed moneylending, and Singapore Prison Service penal/remand population -- all
kept as separate slugs mirroring their separate official series.

Never invent a number: no all-crime rate-per-100,000 is computed here from case counts
and a population figure -- only the rate SPF/SingStat itself publishes is used.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, ckpt_mark

SPF = "Singapore Police Force"
SPS = "Singapore Prison Service"

JOBS = [
    # slug, M-code, human name, publisher
    ("politics_crime", "M891481", "Crime Cases Recorded, Annual", SPF),
    ("politics_crime_major_offences", "M890891", "Cases Recorded For Selected Major Offences, Annual", SPF),
    ("politics_crime_rate_per_100k", "M891771",
     "Victims Of Selected Major Offences Per 100,000 Population By Sex And Broad Age Group, Annual", SPF),
    ("politics_crime_by_npc", "M890931", "Selected Major Offences Recorded By Neighbourhood Police Centre (NPC), Annual", SPF),
    ("politics_crime_arrests", "M890901", "Persons Arrested For Selected Major Offences By Sex And Broad Age Group, Annual", SPF),
    ("politics_crime_arrests_all", "M890881", "Persons Arrested By Sex, According To Residential Status And Broad Age Group, Annual", SPF),
    ("politics_crime_victims", "M890911", "Victims Of Selected Major Offences By Sex And Broad Age Group, Annual", SPF),
    ("politics_crime_moneylending", "M890921", "Unlicensed Moneylending And Harassment, Annual", SPF),
    ("politics_crime_penal_population_age", "M891091", "Convicted Penal Population By Age And Offence Group, Annual", SPS),
    ("politics_crime_penal_population_education", "M891101", "Convicted Penal Population By Education Level And Offence Group, Annual", SPS),
    ("politics_crime_penal_population_gender", "M891081", "Convicted Penal Population By Gender And Offence Group, Annual", SPS),
    ("politics_crime_remandees", "M891761", "Remandees As Proportion Of Overall Prison Population, Annual", SPS),
]


def main():
    results = []
    for slug, code, human, publisher in JOBS:
        js = singstat_table(code, ttl=86400)
        d = js.get("Data", {}) or {}
        rows = d.get("row", [])
        years = sorted({c["key"] for r in rows for c in r.get("columns", [])})
        save_raw(slug, rows, sources=[{
            "name": human, "publisher": f"{publisher} (via SingStat Table Builder)",
            "url": f"https://tablebuilder.singstat.gov.sg/table/TS/{code}", "resource_id": code,
            "format": "JSON",
            "coverage": f"{years[0]}-{years[-1]}" if years else None,
        }])
        ckpt_mark(slug, ok=True, rows=len(rows))
        results.append((slug, len(rows), f"{years[0]}-{years[-1]}" if years else "n/a"))

    print("\n--- politics_crime* summary ---")
    for slug, n, cov in results:
        print(f"  {slug}: {n} series, {cov}")


if __name__ == "__main__":
    main()
