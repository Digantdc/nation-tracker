"""Lane G (health_) -- health_spend: government health expenditure by FY, MediSave/MediShield
Life/CareShield Life/MediFund balances-claims-payouts-premiums, and a labelled World Bank
cross-check for total (public+private) health spend as % of GDP.

Sources:
  M870391  SingStat -- Government Health Expenditure, Annual. Per-capita $ (1985-2023), total S$M
           (1988-2023), % of GDP (1988-2023), Development/Operating expenditure S$M (1997-2026).
  d_abdadf4fc69bf0c8140a2a593e6aa7c7  data.gov.sg/MOH -- Government Health Expenditure (Operating/
           Development/Total S$M + %GDP), FY2006 onward -- a second, independently-published cut
           of essentially the same government-only expenditure figure as M870391; landed as a
           cross-check, not summed with it.
  d_2ed23324aeac97609c4e16299ab05ffc  data.gov.sg/CPF Board -- Medisave Accounts and Balances,
           Annual: no. of accounts, total balance (S$B), average balance ($), amount withdrawn
           (S$M). 2006 onward.
  d_a9acac29f36a10e43d4b14a793685c77  data.gov.sg/CPF Board -- Number of Policyholders for
           MediShield and Integrated Shield Plans, Annual. 2006 onward.
  d_adb2d5363cb4a213e2ccd2b3032584ad, d_4511072c18746b34019e93821ca89388  data.gov.sg/CPF Board --
           Number / Amount of Claims Made under MediShield Life, Annual. 2006-2022.
  d_2d354cff56f6a04bb55490fc92fa771e, d_33d8eac577784fbd8c01b8164ded809b,
  d_369e8de8c01b978c94ec2dfe6c0c4fa9  data.gov.sg/CPF Board -- CareShield Life: number of active
           claimants, amount of claims, net amount withdrawn for premiums. Annual, 2020-2024
           (CareShield Life only started Oct 2020).
  d_bcde2c5ad440e32bdc116732a26d9c33  data.gov.sg/MOH -- Medifund Applications Approved and Grants
           Disbursed (S$M), Annual, by financial year, FY2006 onward.

Total (public+private) national health expenditure as % of GDP / per capita: NOT AVAILABLE as
open structured Singapore data (see docs/SOURCES_HEALTH.md) -- MOH's own breakdown exists only as
IMAGE tables in a Parliamentary-reply webpage (confirmed via fetch: numbers are not machine-
readable text). Per the brief's explicit allowance ("World Bank/IMF only as a labelled
cross-check"), a World Bank series is landed below for this one figure, clearly and separately
labelled as a World Bank ESTIMATE, not an official Singapore government figure.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, num, get_json, ckpt_mark
from health_lib import src, count_rows, datastore_retry

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"
DGS_VIEW = "https://data.gov.sg/datasets/{}/view"
WB_URL = ("https://api.worldbank.org/v2/country/SGP/indicator/SH.XPD.CHEX.GD.ZS"
         "?format=json&date=2000:2026&per_page=50")


def _clean(records: list[dict], *, drop=("_id",)) -> list[dict]:
    out = []
    for r in records:
        d = {}
        for k, v in r.items():
            if k in drop:
                continue
            n = num(v)
            d[k] = n if n is not None else v
        out.append(d)
    return out


def main():
    payload, sources, notes = {}, [], []

    ghe, meta = singstat_series("M870391")
    payload["government_health_expenditure"] = ghe
    sources.append(src(meta.get("title"), SS_URL.format("M870391"), "SingStat"))

    ghe_dgs = datastore_retry("d_abdadf4fc69bf0c8140a2a593e6aa7c7", limit=10000)
    payload["government_health_expenditure_dgs_crosscheck"] = _clean(ghe_dgs)
    sources.append(src("Government Health Expenditure", DGS_VIEW.format("d_abdadf4fc69bf0c8140a2a593e6aa7c7"), "Ministry of Health, via data.gov.sg"))

    medisave = datastore_retry("d_2ed23324aeac97609c4e16299ab05ffc", limit=10000)
    payload["medisave_accounts_balances"] = _clean(medisave)
    sources.append(src("Medisave Accounts and Balances, Annual", DGS_VIEW.format("d_2ed23324aeac97609c4e16299ab05ffc"), "Central Provident Fund Board, via data.gov.sg"))

    policyholders = datastore_retry("d_a9acac29f36a10e43d4b14a793685c77", limit=10000)
    payload["medishield_policyholders"] = _clean(policyholders)
    sources.append(src("Number of Policyholders for MediShield and Integrated Shield Plans, Annual", DGS_VIEW.format("d_a9acac29f36a10e43d4b14a793685c77"), "Central Provident Fund Board, via data.gov.sg"))

    ms_n = datastore_retry("d_adb2d5363cb4a213e2ccd2b3032584ad", limit=10000)
    ms_a = datastore_retry("d_4511072c18746b34019e93821ca89388", limit=10000)
    payload["medishield_life_claims_number"] = _clean(ms_n)
    payload["medishield_life_claims_amount"] = _clean(ms_a)
    sources.append(src("Number of claims made under MediShield Life, Annual", DGS_VIEW.format("d_adb2d5363cb4a213e2ccd2b3032584ad"), "Central Provident Fund Board, via data.gov.sg"))
    sources.append(src("Amount of claims made under MediShield Life, Annual", DGS_VIEW.format("d_4511072c18746b34019e93821ca89388"), "Central Provident Fund Board, via data.gov.sg"))

    cs_claimants = datastore_retry("d_2d354cff56f6a04bb55490fc92fa771e", limit=10000)
    cs_amount = datastore_retry("d_33d8eac577784fbd8c01b8164ded809b", limit=10000)
    cs_premiums = datastore_retry("d_369e8de8c01b978c94ec2dfe6c0c4fa9", limit=10000)
    payload["careshield_life_active_claimants"] = _clean(cs_claimants)
    payload["careshield_life_claims_amount"] = _clean(cs_amount)
    payload["careshield_life_premiums_withdrawn"] = _clean(cs_premiums)
    sources.append(src("Number of active claimants under CareShield Life, Annual", DGS_VIEW.format("d_2d354cff56f6a04bb55490fc92fa771e"), "Central Provident Fund Board, via data.gov.sg"))
    sources.append(src("Amount of claims made under CareShield Life, Annual", DGS_VIEW.format("d_33d8eac577784fbd8c01b8164ded809b"), "Central Provident Fund Board, via data.gov.sg"))
    sources.append(src("Net amount withdrawn for CareShield Life premiums, Annual", DGS_VIEW.format("d_369e8de8c01b978c94ec2dfe6c0c4fa9"), "Central Provident Fund Board, via data.gov.sg"))
    notes.append("careshield_life_* series start 2020 (scheme launched Oct 2020) -- shorter than "
                "the 20y floor because the scheme itself is that young, not a fetch limitation.")

    medifund = datastore_retry("d_bcde2c5ad440e32bdc116732a26d9c33", limit=10000)
    payload["medifund_applications_grants"] = _clean(medifund)
    sources.append(src("Medifund Applications and Grants Disbursed, Annual", DGS_VIEW.format("d_bcde2c5ad440e32bdc116732a26d9c33"), "Ministry of Health, via data.gov.sg"))
    notes.append("medifund_applications_grants: MOH's own published note (carried on the source "
                "page) says FY2012-onward ILTC application figures split into 3 service types and "
                "are therefore not directly comparable with earlier years -- left as published, not "
                "adjusted.")

    try:
        wb = get_json(WB_URL, ttl=86400)
        wb_series = [{"t": r["date"], "v": r["value"]} for r in wb[1] if r.get("value") is not None]
        wb_series.sort(key=lambda d: d["t"])
        payload["worldbank_current_health_expenditure_pct_gdp_CROSSCHECK"] = wb_series
        sources.append(src("Current health expenditure (% of GDP) -- Singapore, SH.XPD.CHEX.GD.ZS",
                           "https://data.worldbank.org/indicator/SH.XPD.CHEX.GD.ZS?locations=SG",
                           "World Bank (World Health Organization Global Health Expenditure Database) -- CROSS-CHECK ONLY, not an official Singapore publisher"))
        notes.append("worldbank_current_health_expenditure_pct_gdp_CROSSCHECK is the ONLY series in "
                    "this file not from an official Singapore publisher -- landed per AGENT_BRIEF's "
                    "explicit allowance ('World Bank/IMF only as a labelled cross-check') because no "
                    "official SG source publishes TOTAL (public+private) health expenditure as an "
                    "open structured series (see docs/SOURCES_HEALTH.md NOT AVAILABLE). It is WHO "
                    "National Health Accounts data as republished by the World Bank, covers current "
                    "(not capital) health expenditure, and should not be treated as an MOH figure.")
    except Exception as ex:  # noqa: BLE001
        notes.append(f"World Bank cross-check fetch failed: {ex}")

    rows = count_rows(payload)
    save_raw("health_spend", payload, sources=sources, notes=notes)
    ckpt_mark("health_spend", ok=rows > 0, rows=rows)
    print(f"health_spend OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
