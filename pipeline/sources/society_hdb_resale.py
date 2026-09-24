"""society_hdb_resale -- HDB resale transactions, full history (data.gov.sg, HDB), 1990-now.
Lands ALL raw transaction rows (data/raw, not the web payload -- fine to be large on disk) plus a
pre-aggregated society_hdb_resale_agg: median price & transaction count BY (month, town,
flat_type), plus median price per sqm. Region-sliceable by `town`.
"""
import sys, os, statistics
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark, num
from society_lib import src, datastore_retry, count_rows

DGS_DS = "https://data.gov.sg/datasets/{}/view"

VINTAGES = [
    ("1990-1999", "d_ebc5ab87086db484f88045b47411ebc5"),
    ("2000-2012Feb", "d_43f493c6c50d54243cc1eab0df142d6a"),
    ("2012Mar-2014", "d_2d5ff9ea31397b66239f245f57751537"),
    ("2015-2016", "d_ea9ed51da2787afaf8e51f827c304208"),
    ("2017-now", "d_8b84c4ee58e3cfc0ece0d773c8ca6abc"),
]


def main():
    all_rows, sources, notes = [], [], []

    for label, rid in VINTAGES:
        rows = datastore_retry(rid, max_rows=400000)
        for r in rows:
            r.pop("_id", None)
            r["_vintage"] = label
        all_rows.extend(rows)
        sources.append(src(f"Resale Flat Prices, {label}", DGS_DS.format(rid), "Housing & Development Board (data.gov.sg)"))
        print(f"  {label}: {len(rows)} rows")

    notes.append(f"{len(all_rows)} raw resale transactions across 5 stitched vintage resources "
                 "(field names/units are consistent -- town/flat_type/block/street_name/"
                 "storey_range/floor_area_sqm/flat_model/lease_commence_date/resale_price in all "
                 "5; remaining_lease only present from 2015 onward, in years-only int form for "
                 "2015-2016 and 'X years Y months' string form from 2017). Full raw rows are "
                 "landed here per the lane brief; do not push this file into a web payload "
                 "unfiltered -- use society_hdb_resale_agg for anything the web tier renders.")
    save_raw("society_hdb_resale", all_rows, sources=sources, notes=notes)

    # -------- pre-aggregate: median price & count, median $/sqm, by (month, town, flat_type)
    groups: dict[tuple, list] = {}
    for r in all_rows:
        key = (r.get("month"), r.get("town"), r.get("flat_type"))
        price = num(r.get("resale_price"))
        area = num(r.get("floor_area_sqm"))
        if price is None:
            continue
        groups.setdefault(key, []).append((price, (price / area) if area else None))

    agg = []
    for (month, town, flat_type), vals in groups.items():
        prices = [p for p, _ in vals]
        psms = [s for _, s in vals if s is not None]
        agg.append({
            "month": month, "town": town, "flat_type": flat_type,
            "n": len(prices),
            "median_resale_price": round(statistics.median(prices), 2),
            "median_price_psm": round(statistics.median(psms), 2) if psms else None,
        })
    agg.sort(key=lambda x: (x["month"] or "", x["town"] or "", x["flat_type"] or ""))

    save_raw("society_hdb_resale_agg", agg,
             sources=[src("Derived aggregate of society_hdb_resale (median price/psm & count "
                          "by month x town x flat_type)", "internal:society_hdb_resale", "Derived from HDB (data.gov.sg)")],
             notes=["median_resale_price and median_price_psm are computed (median()) from the "
                    "raw transactions in society_hdb_resale, grouped by (month, town, flat_type) "
                    "-- not an official published index (see society_hdb_stock's HDB Resale Price "
                    "Index for the official quarterly index)."])

    rows = count_rows(all_rows) + count_rows(agg)
    ckpt_mark("society_hdb_resale", ok=len(all_rows) > 0, rows=len(all_rows))
    ckpt_mark("society_hdb_resale_agg", ok=len(agg) > 0, rows=len(agg))
    print(f"society_hdb_resale OK: {len(all_rows)} raw rows -> society_hdb_resale_agg: {len(agg)} groups")


if __name__ == "__main__":
    main()
