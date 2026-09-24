"""society_hdb_stock -- HDB dwelling units under management by town and flat type, BTO/SBF
launch supply by year, HDB Resale Price Index (quarterly, 20y+), and construction/completion
status as the closest official proxy to waiting times (HDB). Region-sliceable by town.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark
from society_lib import src, datastore_retry, auto_long, count_rows

DGS_DS = "https://data.gov.sg/datasets/{}/view"


def main():
    payload, sources, notes = {}, [], []

    payload["dwelling_units_by_town_flat_type"] = auto_long(datastore_retry("d_07b1eeeb22efdf7faf5bd6a13667359d"))
    sources.append(src("Dwelling Units under HDB's Management, by Town and Flat Type (2008-2022)",
                        DGS_DS.format("d_07b1eeeb22efdf7faf5bd6a13667359d"), "Housing & Development Board (data.gov.sg)"))

    payload["units_built_national_by_period"] = auto_long(datastore_retry("d_f97971e730d675ae046cc75690468c02"))
    sources.append(src("No of Dwelling Units and Commercial Developments built (1960-2025)",
                        DGS_DS.format("d_f97971e730d675ae046cc75690468c02"), "Housing & Development Board (data.gov.sg)"))

    payload["cumulative_units_completed"] = auto_long(datastore_retry("d_caa8f8f91cb000f4b2c4a52fd22d516c"))
    sources.append(src("Cumulative Dwelling Units Completed Since 1960 (2008-2024)",
                        DGS_DS.format("d_caa8f8f91cb000f4b2c4a52fd22d516c"), "Housing & Development Board (data.gov.sg)"))

    payload["bto_sbf_price_range_by_town"] = auto_long(datastore_retry("d_2d493bdcc1d9a44828b6e71cb095b88d"))
    sources.append(src("Price Range of HDB Flats Offered, by town/room type (2008-2025)",
                        DGS_DS.format("d_2d493bdcc1d9a44828b6e71cb095b88d"), "Housing & Development Board (data.gov.sg)"))

    payload["bto_sbf_bookings_by_year"] = auto_long(datastore_retry("d_e6079cb5bf0c2450372b1054f37e6e79"))
    sources.append(src("Bookings for New Flats, by year -- BTO/SBF launch supply (2008-2025)",
                        DGS_DS.format("d_e6079cb5bf0c2450372b1054f37e6e79"), "Housing & Development Board (data.gov.sg)"))

    payload["resale_price_index_quarterly"] = auto_long(datastore_retry("d_14f63e595975691e7c24a27ae4c07c79"))
    sources.append(src("HDB Resale Price Index (1Q2009=100), Quarterly (1990-2026)",
                        DGS_DS.format("d_14f63e595975691e7c24a27ae4c07c79"), "Housing & Development Board (data.gov.sg)"))

    payload["completion_status_by_town"] = auto_long(datastore_retry("d_9bbcd0c9b0351c7f41c9bfdcdc746668"))
    sources.append(src("Completion Status of HDB Residential Units by Town/Estate (2008-2025)",
                        DGS_DS.format("d_9bbcd0c9b0351c7f41c9bfdcdc746668"), "Housing & Development Board (data.gov.sg)"))
    notes.append("HDB does not publish a structured 'average waiting time' (launch-to-key-"
                 "collection) open dataset -- checked SingStat ('waiting time': 0 hits) and "
                 "data.gov.sg (no matching dataset title). HDB states an indicative ~4-year BTO "
                 "wait in press releases/Parliamentary replies, not as tabulated data. "
                 "completion_status_by_town (units Under Construction vs Completed, by town and "
                 "year) is the closest official STRUCTURED proxy landed here; true launch-to-"
                 "completion duration is recorded under docs/SOURCES_E.md ## NOT AVAILABLE.")

    save_raw("society_hdb_stock", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_hdb_stock", ok=rows > 0, rows=rows)
    print(f"society_hdb_stock OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
