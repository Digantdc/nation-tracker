"""society_vehicles -- LTA vehicle population by type (1961-2025) and by make (2005-2024).
Annual, 20y+.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark, DgsOpenStop
from society_lib import src, datastore_retry, auto_long, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_DS = "https://data.gov.sg/datasets/{}/view"


def main():
    payload, sources, notes = {}, [], []

    by_type, meta = singstat_series("M650391", searches=["Car", "Bus", "Goods", "Motorcycle", "Taxi", "Total"])
    payload["by_type_annual"] = by_type
    sources.append(src(meta.get("title"), SS_URL.format("M650391"), "SingStat"))

    try:
        payload["by_make_annual"] = auto_long(datastore_retry("d_20d3fc7f08caa581c5586df51a8993c5"))
        sources.append(src("Annual Car Population by Make (2005-2024)",
                            DGS_DS.format("d_20d3fc7f08caa581c5586df51a8993c5"), "Land Transport Authority (data.gov.sg)"))
    except DgsOpenStop:          # 429 / bot challenge: fail the fetcher so the previous raw file stays, not a thin one
        raise
    except Exception as ex:  # noqa: BLE001
        notes.append(f"by_make_annual fetch failed (data.gov.sg contention?): {ex}")

    save_raw("society_vehicles", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_vehicles", ok=rows > 0, rows=rows)
    print(f"society_vehicles OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
