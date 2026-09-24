"""society_income -- household income from work: median/mean, deciles, Gini before/after
government transfers and taxes, income by household size, individual income distribution, and
income by dwelling type (closest official proxy to income-by-region). SingStat, 20y+ annual.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, singstat_table, save_raw, ckpt_mark
from society_lib import src, singstat_snapshot_flatten, singstat_meta, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"


def main():
    payload, sources, notes = {}, [], []

    # Headline: median/mean household EMPLOYMENT income, deciles, real change, Gini before/after
    # govt transfers & taxes (employment-income basis, incl. employer CPF).
    empinc, meta = singstat_series("M810361", searches=["Income", "Gini", "Decile", "Percentile"])
    payload["household_employment_income_key_indicators"] = empinc
    sources.append(src(meta.get("title"), SS_URL.format("M810361"), "SingStat"))

    # Broader: household MARKET income (before any govt transfers) vs incl. govt contributions,
    # deciles, Gini before/after -- this is the pair SingStat's "Key Household Income Trends"
    # report leads with for the before/after-transfers comparison.
    mktinc, meta = singstat_series("M810871", searches=["Income", "Gini", "Decile", "Percentile"])
    payload["household_market_income_key_indicators"] = mktinc
    sources.append(src(meta.get("title"), SS_URL.format("M810871"), "SingStat"))

    # Household employment income by decile, EXCLUDING employer CPF (complements M810361, which
    # is Including-CPF only).
    js = singstat_table("17906", limit=100)
    payload["household_income_deciles_excl_cpf"] = singstat_snapshot_flatten(js, row_label="decile", dim_names=["t"])
    sources.append(src(singstat_meta(js)["title"], SS_URL.format("17906"), "SingStat"))

    # Simple headline Gini among ALL resident households (not just employed), 2015-2025.
    js = singstat_table("C030036", limit=100)
    payload["gini_all_resident_households"] = singstat_snapshot_flatten(js, row_label="series", dim_names=["t"])
    sources.append(src(singstat_meta(js)["title"], SS_URL.format("C030036"), "SingStat"))

    # Household income by household size, annual (via Key Indicators tables' household-size cut
    # is not published separately; use the dedicated household-size table instead).
    # "HDB Dwellings" nests a 2nd level (1-2/3/4/5-room & exec flats) -- 2 dim_names entries
    # covers both that depth and the shallower sibling categories (Condos/Landed).
    js = singstat_table("18055", limit=200)  # Average Monthly HH Income Among Resident HHs by HH Size & Type of Dwelling
    payload["household_income_by_size_and_dwelling_type"] = singstat_snapshot_flatten(
        js, row_label="household_size", dim_names=["dwelling_type", "hdb_room_type"])
    sources.append(src(singstat_meta(js)["title"], SS_URL.format("18055"), "SingStat"))

    # Household income BY DWELLING TYPE -- the closest official proxy to income-by-region.
    js = singstat_table("18064", limit=200)  # HES 2017/18
    payload["household_income_by_dwelling_type"] = singstat_snapshot_flatten(
        js, row_label="source", dim_names=["dwelling_type", "hdb_room_type"])
    sources.append(src(f"{singstat_meta(js)['title']} ({singstat_meta(js)['tableType']})", SS_URL.format("18064"), "SingStat"))
    notes.append("household_income_by_dwelling_type is from Household Expenditure Survey 2017/18 "
                 "(resource 18064) -- the most recent HES cycle located via SingStat search; a "
                 "2023 HES cycle is referenced in data.gov.sg's quinquennial expenditure series "
                 "(society_households) but its matching by-dwelling-type INCOME table id was not "
                 "found under this search pass.")

    # Individual (not household) gross monthly income from work, by income band x ethnic x sex --
    # closest official cut to "individual income deciles" (published as income bands, not exact
    # deciles).
    js = singstat_table("17553", limit=500)
    payload["individual_income_bands_by_ethnic_sex"] = singstat_snapshot_flatten(
        js, row_label="income_band", dim_names=["ethnic", "sex"])
    sources.append(src(singstat_meta(js)["title"], SS_URL.format("17553"), "SingStat"))
    notes.append("No official INDIVIDUAL income series is published strictly as deciles; "
                 "individual_income_bands_by_ethnic_sex (resource 17553, Census of Population "
                 "2020 snapshot) gives the income-band distribution instead, which is SingStat's "
                 "closest individual-level cut.")

    save_raw("society_income", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_income", ok=rows > 0, rows=rows)
    print(f"society_income OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
