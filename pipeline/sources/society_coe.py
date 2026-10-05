"""society_coe -- COE bidding results: quota, bids received, quota premium by category A-E for
every bidding exercise (LTA, 2010-2026 all 5 categories via data.gov.sg; Categories A/B extend
back to 2002 via SingStat, monthly, 1st & 2nd bidding exercise each month). Plus a derived
quarterly quota-by-category rollup.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark, num, DgsOpenStop
from society_lib import src, datastore_retry, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_DS = "https://data.gov.sg/datasets/{}/view"


def main():
    payload, sources, notes = {}, [], []

    catab, meta = singstat_series("M651121", searches=["Cars", "Goods Vehicle", "Bus", "Motorcycle", "Open", "Total"])
    payload["cat_a_b_monthly_2002_2026"] = catab
    sources.append(src(meta.get("title"), SS_URL.format("M651121"), "SingStat"))
    notes.append("cat_a_b_monthly_2002_2026 (SingStat M651121) covers Categories A (cars <=1600cc "
                 "& 97kW) and B (cars >1600cc or 97kW) plus Goods Vehicles & Buses / Motorcycles / "
                 "Open Category and Totals, monthly back to 2002, each with 1st and 2nd bidding "
                 "exercise -- confirmed complete only after passing explicit `searches=` keywords "
                 "(a bare call surfaces just 17 of 43 series; SingStat's tabledata endpoint "
                 "defaults to a partial 'default view' per common.py's singstat_series() docstring).")

    try:
        bidding = datastore_retry("d_69b3380ad7e51aff3a7dcc84eba52b8a")
        payload["bidding_results_all_categories_2010_2026"] = bidding
        sources.append(src("COE Bidding Results / Prices, all 5 categories A-E (2010-2026)",
                            DGS_DS.format("d_69b3380ad7e51aff3a7dcc84eba52b8a"), "Land Transport Authority (data.gov.sg)"))

        # Derived quarterly quota-by-category rollup (sum of the ~6 monthly bidding-exercise
        # quotas per quarter) -- a computed aggregation of the official per-exercise quota field,
        # not an invented number.
        q_totals: dict[tuple, float] = {}
        for r in bidding:
            month = r.get("month", "")
            if len(month) < 7:
                continue
            y, m = month[:4], int(month[5:7])
            quarter = f"{y}-Q{(m - 1) // 3 + 1}"
            key = (quarter, r.get("vehicle_class"))
            qv = num(r.get("quota"))
            if qv is not None:
                q_totals[key] = q_totals.get(key, 0) + qv
        payload["quota_by_category_quarterly_derived"] = sorted(
            [{"quarter": q, "vehicle_class": c, "quota_sum": v} for (q, c), v in q_totals.items()],
            key=lambda x: (x["quarter"], x["vehicle_class"]))
        notes.append("quota_by_category_quarterly_derived is a DERIVED sum of the official "
                     "per-bidding-exercise 'quota' field (bidding_results_all_categories) rolled "
                     "up from monthly (2 exercises/month) to quarterly -- not a separately "
                     "published LTA series.")
    except DgsOpenStop:          # 429 / bot challenge: fail the fetcher so the previous raw file stays, not a thin one
        raise
    except Exception as ex:  # noqa: BLE001
        notes.append(f"bidding_results_all_categories_2010_2026 fetch failed (data.gov.sg "
                     f"contention?): {ex}. cat_a_b_monthly_2002_2026 (SingStat) still covers "
                     f"quota/bids/premium for Categories A & B.")

    save_raw("society_coe", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_coe", ok=rows > 0, rows=rows)
    print(f"society_coe OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
