"""society_private_property -- URA Private Residential PPI (overall, landed/non-landed, and
non-landed by Core Central/Rest of Central/Outside Central Region), rental index, vacancy,
supply pipeline, and the Government Land Sales programme (sites/locations/prices, region-
sliceable by planning_area). Quarterly, 20y+.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark, num
from society_lib import src, datastore_retry, auto_long, count_rows, poll_download_retry, geojson_props

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_DS = "https://data.gov.sg/datasets/{}/view"


def main():
    payload, sources, notes = {}, [], []

    payload["ppi_overall_landed_nonlanded"] = datastore_retry("d_97f8a2e995022d311c6c68cfda6d034c")
    sources.append(src("Private Residential Property Price Index (1Q2009=100), by type, Quarterly (1975-2026)",
                        DGS_DS.format("d_97f8a2e995022d311c6c68cfda6d034c"), "Urban Redevelopment Authority (data.gov.sg)"))

    ppi_loc, meta = singstat_series("M212271", searches=["Core Central", "Rest Of Central", "Outside Central", "Total"])
    payload["ppi_nonlanded_by_region_ccr_rcr_ocr"] = ppi_loc
    sources.append(src(meta.get("title"), SS_URL.format("M212271"), "SingStat"))

    payload["rental_index_by_type_and_region"] = datastore_retry("d_8e4c50283fb7052a391dfb746a05c853")
    sources.append(src("Private Residential Property Rental Index (1Q2009=100), by type & CCR/RCR/OCR locality, Quarterly (2004-2026)",
                        DGS_DS.format("d_8e4c50283fb7052a391dfb746a05c853"), "Urban Redevelopment Authority (data.gov.sg)"))

    avail = auto_long(datastore_retry("d_01e3556fb916ca19a7e29fc39520fa78"))
    payload["available_vacant_private_residential"] = avail
    sources.append(src("Available And Vacant Private Residential Properties (End Of Period), Quarterly (1988-2026)",
                        DGS_DS.format("d_01e3556fb916ca19a7e29fc39520fa78"), "Urban Redevelopment Authority (data.gov.sg)"))
    try:
        by_t = {}
        for r in avail:
            by_t.setdefault(r["t"], {})[r["series"]] = r["v"]
        vac_rate = []
        for t, d in by_t.items():
            a = d.get("All Types Private Residential Properties Available")
            v = d.get("All Types Private Residential Properties Vacant") or d.get("    All Types Private Residential Properties Vacant")
            if a:
                vv = next((val for key, val in d.items() if "Vacant" in key and "All Types" in key), None)
                if vv is not None:
                    vac_rate.append({"t": t, "v": round(100 * vv / a, 2)})
        payload["vacancy_rate_pct_derived"] = sorted(vac_rate, key=lambda x: x["t"])
        notes.append("vacancy_rate_pct_derived[t].v = 100 * vacant/available, both read off the "
                     "SAME official table (available_vacant_private_residential) -- a computed "
                     "ratio of two official figures, not an invented number.")
    except Exception as ex:  # noqa: BLE001
        notes.append(f"vacancy_rate_pct_derived failed: {ex}")

    payload["ec_available_vacant_pipeline"] = auto_long(datastore_retry("d_361d4f4313d30951c76beaa343fd7ce1"))
    sources.append(src("Available And Vacant Executive Condominiums And Supply In The Pipeline, Quarterly (2010-2026)",
                        DGS_DS.format("d_361d4f4313d30951c76beaa343fd7ce1"), "Singapore Department of Statistics (data.gov.sg)"))

    payload["supply_pipeline_national"] = auto_long(datastore_retry("d_055b6549444dedb341c50805d9682a41"))
    sources.append(src("Supply Of Private Residential Properties In The Pipeline By Development Status, Quarterly (1993-2026)",
                        DGS_DS.format("d_055b6549444dedb341c50805d9682a41"), "Singapore Department of Statistics (data.gov.sg)"))

    # Government Land Sales programme -- sites, locations, prices; PLANNING-AREA sliceable.
    b = poll_download_retry("d_0e2b42f98535686282031a42c9c7b05a")
    payload["gls_sites"] = geojson_props(b)
    sources.append(src("URA Sale Sites (Government Land Sales programme, sites/prices/planning area, 1995-2025)",
                        DGS_DS.format("d_0e2b42f98535686282031a42c9c7b05a"), "Urban Redevelopment Authority (data.gov.sg)"))

    hist = datastore_retry("d_e225b635fbe3ecf5b378447e4b517939")
    payload["gls_sites_historical_1992_2016"] = hist
    sources.append(src("Vacant Sites Sold By URA (GLS historical CSV, 1992-2016)",
                        DGS_DS.format("d_e225b635fbe3ecf5b378447e4b517939"), "Urban Redevelopment Authority (data.gov.sg)"))
    notes.append("gls_sites (GEOJSON properties, PLN_AREA_N field) and "
                 "gls_sites_historical_1992_2016 (CSV, planning_area field) both cover the "
                 "Government Land Sales programme and overlap in years -- kept both since field "
                 "names/casing differ and neither is a strict superset; both are planning-area "
                 "sliceable (matches config.py's PLANNING_AREA_KEY convention on gls_sites).")

    save_raw("society_private_property", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_private_property", ok=rows > 0, rows=rows)
    print(f"society_private_property OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
