"""Lane I fetcher -- resil_food: Singapore's food-security / import-dependency numbers.

Thesis: Singapore imports the overwhelming majority of its food. This fetcher lands the
"30 by 30" (now revised) local-production statistics and the food-import value series that
support that dependency claim, all from official Singapore sources.

Sources:
  SingStat M890721  "Local Production, Annual" (adapted from SFA/former AVA/NParks returns,
                     confirmed via data.gov.sg dataset d_c02f75e7dd48f2e24f61e007033c28ca metadata) --
                     value (S$M) and physical volume (tonnes / million pieces) of local production
                     for the three "30 by 30" categories (seafood, vegetables, hen shell eggs) plus
                     aquarium fish and aquatic plants. 1976-2025 for the vegetables tonnage row (the
                     longest); other rows start later -- see notes.
  SingStat M451021  "Merchandise Imports By Commodity Division, Monthly" -- filtered (via search=)
                     to the food/beverage-related commodity divisions Singapore publishes separately:
                     Meat, Fish/Seafood, Vegetables & Fruit, Coffee/Tea/Cocoa/Spices, Beverages,
                     Tobacco. 1976-2026, SGD value.
  SFA / MSE web pages (point facts, dated quotes, verbatim -- no downloadable dataset exists for
                     these): source-country diversification count, the original 30-by-30 goal, and
                     the November 2025 revised fibre/protein-by-2035 targets.

Row-enumeration note (M451021): search probes for the other SITC "Food" divisions Singapore does NOT
publish as separate commodity-division rows here -- "Dairy Products", "Cereal", "Honey", "Animals"
(feeding stuff) and "Edible" (misc.) all returned zero matching rows against this table (tested
2026-09-04; "Machinery"/"Products" searches by contrast DID surface new non-food rows, confirming the
search mechanism works and these food divisions are genuinely not broken out, not a search miss).
Dairy & eggs (except hen shell eggs, which SFA tracks separately as a local-production item), cereals,
sugar and animal feed import values are therefore not available as separate SingStat rows -- recorded
in docs/SOURCES_RESIL.md under NOT AVAILABLE rather than omitted silently.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark

FOOD_IMPORT_SEARCHES = ["Meat", "Fish", "Vegetables", "Coffee", "Beverages", "Tobacco"]


def main():
    local_prod, meta_lp = singstat_series("M890721", start_year=1900)
    food_imports, meta_fi = singstat_series("M451021", start_year=1900, searches=FOOD_IMPORT_SEARCHES)

    # keep only the food/beverage-relevant branches of the imports table (drop any stray
    # non-food row a broad search term might have pulled in, e.g. a division that happens to
    # contain "Coffee" only incidentally -- inspected manually, none did, but guard anyway)
    KEEP = ("Meat", "Fish", "Vegetables & Fruit", "Coffee, Tea, Cocoa", "Beverages", "Tobacco",
            "Total Merchandise Imports")
    food_imports = {k: v for k, v in food_imports.items() if any(s in k for s in KEEP)}

    facts = [
        {"topic": "food_import_dependency",
         "claim": "Singapore imports more than 90% of its food.",
         "publisher": "Ministry of Sustainability and the Environment (MSE)", "date": "2026 (page as fetched)",
         "source_url": "https://www.mse.gov.sg/policies/food/"},
        {"topic": "source_diversification",
         "claim": "Singapore sources food from over 180 countries and regions, up from about 140 "
                  "around two decades back.",
         "publisher": "Singapore Food Agency (SFA)", "date": "2025 (Singapore Food Statistics 2025)",
         "source_url": "https://www.sfa.gov.sg/news-publications/newsroom/singapore-food-statistics-2025"},
        {"topic": "source_diversification_alt",
         "claim": "Singapore imports food from about 170 countries and regions (a separately dated "
                  "SFA article; included to show the published count is not static -- see the 2025 "
                  "Singapore Food Statistics figure above for the more recent count).",
         "publisher": "Singapore Food Agency (SFA)", "date": "undated 'Food for Thought' article",
         "source_url": "https://www.sfa.gov.sg/food-for-thought/article/detail/levelling-up-singapore-s-food-supply-resilience"},
        {"topic": "30_by_30_original_goal",
         "claim": "The original '30 by 30' vision: build capability and capacity to sustainably "
                  "produce 30% of Singapore's nutritional needs locally by 2030.",
         "publisher": "Singapore Food Agency (SFA)", "date": "goal set 2019, superseded Nov 2025 (see below)",
         "source_url": "https://www.sfa.gov.sg/food-for-thought/article/detail/levelling-up-singapore-s-food-supply-resilience"},
        {"topic": "2035_revised_targets",
         "claim": "Revised target (announced 4 Nov 2025 by Minister Grace Fu, replacing 30-by-30): "
                  "local farms to supply 20% of local consumption of fibre (fresh leafy and fruited "
                  "vegetables, beansprouts and mushrooms) and 30% of local consumption of protein "
                  "(eggs and seafood) by 2035.",
         "publisher": "Ministry of Sustainability and the Environment (MSE)", "date": "2025-11-04",
         "source_url": "https://www.mse.gov.sg/policies/food/"},
        {"topic": "2024_baseline_vs_2035_targets",
         "claim": "As of the Singapore Food Statistics 2025 report, local farms supplied about 8% of "
                  "local fibre consumption and 25% of local protein consumption -- the baseline the "
                  "20%/30%-by-2035 targets are measured against.",
         "publisher": "Singapore Food Agency (SFA)", "date": "2025 (Singapore Food Statistics 2025)",
         "source_url": "https://www.sfa.gov.sg/news-publications/newsroom/singapore-food-statistics-2025"},
        {"topic": "diversification_strategy",
         "claim": "Diversification is SFA's core food-security strategy: reducing reliance on any "
                  "single source so the industry can switch to other options during supply "
                  "disruptions (proved crucial during COVID-19).",
         "publisher": "Singapore Food Agency (SFA)", "date": "undated 'Food for Thought' article",
         "source_url": "https://www.sfa.gov.sg/food-for-thought/article/detail/levelling-up-singapore-s-food-supply-resilience"},
    ]

    payload = {
        "local_production": local_prod,
        "food_import_value_by_category_monthly": food_imports,
        "facts": facts,
    }

    sources = [
        {"name": meta_lp.get("title"), "publisher": "SingStat (source: SFA / former AVA / NParks)",
         "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M890721"},
        {"name": meta_fi.get("title") + " (food/beverage divisions)", "publisher": "SingStat (source: Enterprise Singapore)",
         "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M451021"},
        {"name": "Food | Ministry of Sustainability and the Environment", "publisher": "MSE",
         "url": "https://www.mse.gov.sg/policies/food/"},
        {"name": "Singapore Food Statistics 2025", "publisher": "SFA",
         "url": "https://www.sfa.gov.sg/news-publications/newsroom/singapore-food-statistics-2025"},
        {"name": "Levelling up Singapore's food supply resilience", "publisher": "SFA",
         "url": "https://www.sfa.gov.sg/food-for-thought/article/detail/levelling-up-singapore-s-food-supply-resilience"},
    ]
    notes = [
        "shape: local_production = {row label: {seriesNo, unit, points:[{t:'YYYY',v}]}} from SingStat "
        "M890721 -- 'Total Value Of Local Production' + 'Seafood'/'Vegetables'/'Hen Shell Eggs' value "
        "sub-rows (S$M, 2019-2025 only -- SFA only started publishing the value cut in 2019), and "
        "physical-volume rows 'Local Production Of Seafood' (tonnes, 2015-2025), 'Local Production Of "
        "Vegetables' (tonnes, 1976-2025 -- the longest series in this file), 'Local Production Of Hen "
        "Shell Eggs' (million pieces, 2015-2025), plus bonus (non-30-by-30) rows 'Local Production Of "
        "Aquarium Fish' (million pieces) and '...Aquatic Plants And Tissue Culture Plantlets' (million "
        "plants), both 2015/2019-2025.",
        "food_import_value_by_category_monthly = {'Total Merchandise Imports > <division>': {seriesNo, "
        "unit:'Thousand Dollars', points}} for the food/beverage commodity divisions SingStat publishes "
        "as distinct rows for Singapore: Meat & Meat Preparations, Fish/Seafood & Preparations, "
        "Vegetables & Fruit, Coffee/Tea/Cocoa/Spices & Manufactures, Beverages, Tobacco & Manufactures. "
        "1976-01 to 2026-07 (607 months) for all six. This is a value (SGD), not volume, series -- see "
        "NOT AVAILABLE in docs/SOURCES_RESIL.md for why a physical import-volume series is not included.",
        "Dairy & eggs (other than hen shell eggs), cereals, sugar, and animal-feed import divisions are "
        "NOT separate rows in SingStat's M451021 for Singapore (search probes 'Dairy Products', "
        "'Cereal', 'Honey', 'Animals' all returned zero rows against this specific table, 2026-09-04 -- "
        "'Machinery'/'Products' searches on the same table DID surface new non-food rows in the same "
        "test, confirming the search mechanism itself works and these food divisions are genuinely not "
        "broken out for Singapore, not a keyword miss).",
        "No official Singapore source publishes a single 'local production as % of total consumption' "
        "self-sufficiency ratio with a matching, dated 'total consumption' denominator in a fetchable "
        "series -- SFA states the fibre/protein % figures (see facts[]) as its own headline metric "
        "instead, and this fetcher reports those verbatim rather than computing an equivalent ratio "
        "from production + import figures that use different units (tonnes vs SGD) and category "
        "boundaries (e.g. 'protein' spans eggs + seafood; the import table has no matching combined row).",
    ]

    p = save_raw("resil_food", payload, sources=sources, notes=notes)
    n_rows = sum(len(v["points"]) for v in local_prod.values()) + \
             sum(len(v["points"]) for v in food_imports.values()) + len(facts)
    ckpt_mark("resil_food", ok=n_rows > 0, rows=n_rows)
    print(f"resil_food: {n_rows} total rows. local_production={sum(len(v['points']) for v in local_prod.values())} "
          f"food_import_value={sum(len(v['points']) for v in food_imports.values())} facts={len(facts)}  -> {p}")


if __name__ == "__main__":
    main()
