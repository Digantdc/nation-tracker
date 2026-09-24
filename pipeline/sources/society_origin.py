"""society_origin -- residents by PLACE OF BIRTH crossed with ethnic group (and, for 2020, with age
group), from the Census of Population 2000 / 2010 / 2020 (SingStat Table Builder thematic tables).
This is the only official measure of "Singapore-born vs Malaysia-born vs China-born vs India-born"
within each ethnic group. It covers RESIDENTS (citizens + PRs); no table crosses place of birth with
residential status, and no table gives place of birth by planning area or subzone -- so it cannot be
joined to electoral divisions the way the ethnic tables are.

Label drift across vintages, preserved verbatim in the raw and harmonised only in the builder:
  2020  "Mainland China" | "India"
  2010  "Mainland China, Hong Kong And Macao" | "India, Pakistan, Bangladesh And Sri Lanka"
  2000  "Mainland China, Hong Kong And Taiwan" | "South Asia*"
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, ckpt_mark
from society_lib import src, singstat_snapshot_flatten, singstat_meta, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
BY_ETHNIC = [("2020", "17402"), ("2010", "8536"), ("2000", "8858")]   # rows = birthplace; cols = ethnic > sex
BY_AGE = [("2020", "17401"), ("2010", "8535")]                          # rows = age group; cols = birthplace > sex


def main():
    payload, sources, notes = {"birthplace_by_ethnic": {}, "birthplace_by_age": {}, "vintage": {}}, [], []
    for yr, rid in BY_ETHNIC:
        js = singstat_table(rid, limit=3000)
        payload["birthplace_by_ethnic"][yr] = singstat_snapshot_flatten(js, row_label="birthplace", dim_names=["ethnic", "sex"])
        m = singstat_meta(js); payload["vintage"][rid] = m.get("tableType")
        sources.append(src(f"{m.get('title')} ({m.get('tableType')})", SS_URL.format(rid), "SingStat"))
    for yr, rid in BY_AGE:
        try:
            js = singstat_table(rid, limit=3000)
        except Exception as e:                       # 2010 age table is optional
            notes.append(f"age x birthplace table {rid} ({yr}) not fetched: {e}"); continue
        payload["birthplace_by_age"][yr] = singstat_snapshot_flatten(js, row_label="age_band", dim_names=["birthplace", "sex"])
        m = singstat_meta(js); payload["vintage"][rid] = m.get("tableType")
        sources.append(src(f"{m.get('title')} ({m.get('tableType')})", SS_URL.format(rid), "SingStat"))
    notes.append("Residents = citizens + permanent residents. Place of birth is not crossed with residential "
                 "status in any published table, and is not published by planning area or subzone.")
    notes.append("Birthplace labels differ by census: 2020 'Mainland China' / 'India'; 2010 'Mainland China, Hong "
                 "Kong And Macao' / 'India, Pakistan, Bangladesh And Sri Lanka'; 2000 'Mainland China, Hong Kong "
                 "And Taiwan' / 'South Asia*'. Raw keeps them verbatim.")
    save_raw("society_origin", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_origin", ok=rows > 0, rows=rows)
    print(f"society_origin OK: ethnic vintages {list(payload['birthplace_by_ethnic'])}, age vintages "
          f"{list(payload['birthplace_by_age'])}, ~{rows} data points")


if __name__ == "__main__":
    main()
