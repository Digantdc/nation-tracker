# Lane E (society_*) — source log

All fetchers live at `pipeline/sources/society_*.py`, importing shared helpers from
`pipeline/society_lib.py` (SingStat snapshot-table flattening, indentation-hierarchy wide-CSV
reshaping, data.gov.sg retry wrappers — see "Notes on method" below) on top of `pipeline/common.py`.

Two real data-shape quirks were hit and worked around (documented in `pipeline/society_lib.py`):
1. SingStat "thematic" tables (Census/GHS geography/decile/income-band tables, numeric or
   `C0`-prefixed resource ids) nest dimensions inside `columns.columns` rather than using the
   `seriesNo`-keyed flat shape `common.py`'s `singstat_series()` expects — `society_lib.
   singstat_snapshot_flatten()` walks that nesting generically.
2. Several MOM/URA datasets on data.gov.sg are published *wide* (`DataSeries` label + one column
   per period) even through the JSON datastore API, not just as CSV, and some (MOM's occupation
   and industry breakdowns) encode a REAL cross-tab via label indentation (e.g. 9 occupation rows
   repeat under all 11 age-band parents) rather than cosmetic nesting — flattening on the bare
   label would silently collide same-named rows under different parents. `society_lib.
   hierarchical_wide_to_long()` ancestry-paths every row by its indentation-stack position.

`data.gov.sg`'s `datastore_search` and `initiate-download`/`poll-download` endpoints were under
heavy `429 Too Many Requests` contention for most of this run (shared load from other lane agents
fetching concurrently) — `society_lib.datastore_retry()` / `poll_download_retry()` wrap every
data.gov.sg call with a longer backoff (up to 6 tries) on top of `common.py`'s own retry; the
largest pull (HDB resale, ~986K rows across 5 vintage resources) took about 25 minutes of real
time to clear under that contention, all of it inside the retry wrapper's own backoff sleeps.

| slug: sub-key | publisher | endpoint(s) | cadence | coverage | rows |
|---|---|---|---|---|---|
| society_citizenship: grants_profile (SCs and PRs granted per year, with age / region-of-origin / qualification profile %), children_by_descent | SingStat (NPTD Population in Brief) | tablebuilder.singstat.gov.sg/table/tabledata/M810781, .../M810841 | Annual | 2012 – 2024 | ~270 |
| society_origin: birthplace_by_ethnic (residents by place of birth × ethnic group × sex), birthplace_by_age (age × place of birth × sex) | SingStat Census of Population 2000 / 2010 / 2020 | tablebuilder.singstat.gov.sg/table/tabledata/17402, 8536, 8858, 17401, 8535 | Decennial | 2000, 2010, 2020 | ~7,250 |
| society_population: core_indicators (total/resident/citizen/PR/non-resident pop, growth %, density, sex ratio, median age, old-age support & dependency ratios ×4 age-cuts, natural increase) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M810001 | Annual | 1950 – 2025 (29 series, some series start later) | ~2,300 |
| society_population: births_fertility (TFR incl. by age band & ethnic group, gross/net reproduction rate, crude birth rate, live-births) | SingStat | .../M810091 | Annual | 1960s – 2025 | ~1,200 |
| society_population: resident_deaths_by_age_sex | SingStat | .../M810851 | Annual | 1970s – 2025 | ~600 |
| society_population: residents_by_age_ethnic_sex, citizens_by_age_ethnic_sex | SingStat | .../M810011, .../M810671 | Annual | 1957 – 2025 | ~14,000 |
| society_population: nonresident_by_pass_type_share | SingStat | .../M810791 | Annual | 2000 – 2025 | ~200 |
| society_population: residents_by_planning_region_age_sex (5-region annual cross-check; NOT planning-area level — see society_population_area) | SingStat | .../M810771 | Annual | 1970s – 2025 | ~900 |
| society_population: net_migration_derived — **DERIVED**, not an official series (see NOT AVAILABLE) | computed from M810001 | — | Annual | 1951 – 2025 | 75 |
| society_population_area: age_sex_by_area (2025/2020/2015), age_only_by_area (2010, 2000 as pre-2010 "DGP Zone") — subzone rows are ancestry-qualified "Parent - Total > Subzone" (bare subzone names collide across parents pre-2010); area-level names untouched | SingStat | .../C020123, .../17560, .../8182, .../8621, .../9010 | Census/GHS snapshot (~5y) | 2000, 2010, 2015, 2020, 2025 | 388 area/subzone rows × ~20 age bands, per year |
| society_population_area: ethnic_sex_by_area (same ancestry-qualified subzone naming) | SingStat | .../C020124, .../17561, .../8185, .../8622, .../10141 | Census/GHS snapshot | 2000, 2010, 2015, 2020, 2025 | 388 rows × 5 ethnic × 3 sex, per year |
| society_population_area: dwelling_type_by_area (HDB Dwellings further splits by room type — dwelling_type + hdb_room_type fields) | SingStat | .../C020125, .../17562, .../8186 | Census/GHS snapshot | 2015, 2020, 2025 only (see notes) | ~1,900 rows per year |
| society_income: household_employment_income_key_indicators (median/mean, deciles, real change, Gini before/after govt transfers & taxes — employment-income basis) | SingStat | .../M810361 | Annual | 2000ish – 2025 | 21 series |
| society_income: household_market_income_key_indicators (same, market-income basis, incl./excl. regular govt contributions) | SingStat | .../M810871 | Annual | 2015 – 2025 (most series) | 27 series |
| society_income: household_income_deciles_excl_cpf | SingStat | .../17906 | Annual | 2000 – 2025 | 11 series |
| society_income: gini_all_resident_households (headline, incl. market-income & after-transfers variants) | SingStat | .../C030036 | Annual | 2015 – 2025 | 9 series |
| society_income: household_income_by_size_and_dwelling_type (dwelling_type + hdb_room_type fields — HDB splits further by room type) | SingStat | .../18055 | HES snapshot | 2017/18 | ~50 rows |
| society_income: household_income_by_dwelling_type (closest official proxy to income-by-region; source + dwelling_type + hdb_room_type fields) | SingStat | .../18064 | HES snapshot | 2017/18 | ~70 rows |
| society_income: individual_income_bands_by_ethnic_sex (individual income-band distribution, closest cut to "individual deciles") | SingStat | .../17553 | Census snapshot | 2020 | ~330 rows |
| society_households: households_by_dwelling_type | SingStat | .../M810351 | Annual | 1980 – 2025 | 9 series |
| society_households: households_by_tenancy_and_ownership_rate | SingStat | .../M810401 | Annual | 1980 – 2025 | 13 series |
| society_households: household_expenditure_by_category, household_expenditure_distribution_by_category | Singapore Dept of Statistics (data.gov.sg) | data.gov.sg/datasets/d_7a24e1f85969c45ad68a89f7acf4e7a8, .../d_b019b2a59996e9c7dd926898e16a7412 | Quinquennial (HES) | 1993, 2003, 2008, 2013, 2018, 2023 | ~17 categories × 6 years, ×2 tables |
| society_households: avg_household_size_derived — **DERIVED** (resident population ÷ resident households; no dedicated series published) | computed | — | Annual | 1980 – 2025 | 46 |
| society_employment: employed_residents_by_industry_age, employed_residents_by_occupation_age (occupation rows tagged `pmet` true/false vs MOM's standard PMET definition) | Ministry of Manpower (data.gov.sg) | data.gov.sg/datasets/d_293a874aff064ea9408f31c4da9dd4bb, .../d_1d7ab908d16d7b9ddf6f2c2985894119 | Annual (June) | 2000 – 2025 | ~31,000 combined |
| society_employment: employed_by_planning_area_industry, employed_by_planning_area_occupation — **region-sliceable (planning area of residence)** | Singapore Dept of Statistics (2010/2020: data.gov.sg; 2015: SingStat) | data.gov.sg/datasets/d_a9b684696b39023c4b12f13e57aa2dfd, .../d_63449f74c83eb941f87c2172f08d299c (2020); .../d_daab6e1f628186abf4c02214b99a0eb9, .../d_b50749597cb4d0ce3b62574c977f2324 (2010); SingStat .../17569, .../17593 (2015) | Census snapshot | 2010, 2015, 2020 | 55 planning areas × industry/occupation categories × 3 years |
| society_employment: foreign_workforce_by_pass_type (EP/S Pass/Work Permit/FDW stock) | Ministry of Manpower (data.gov.sg) | data.gov.sg/datasets/d_5105c8c24199312306d1dd38bbc560a8, .../d_ca90ebca85472a1bf8fb01362b7233fa, .../d_f757d4b9db7c8977def084f0a51a46b5, .../d_4fb775d3cc311989261fae4ad22dde09 | Annual (Dec) | 2017 – 2022 only (see NOT AVAILABLE) | ~200 |
| society_hdb_resale (raw transactions, all fields incl. remaining_lease where published) — **region-sliceable (town, 27 towns)** | Housing & Development Board (data.gov.sg) | data.gov.sg/datasets/d_ebc5ab87086db484f88045b47411 (1990-99: 287,196 rows), d_43f493c6c50d54243cc1eab0df142d6a (2000-Feb2012: 369,651), d_2d5ff9ea31397b66239f245f57751537 (Mar2012-2014: 52,203), d_ea9ed51da2787afaf8e51f827c304208 (2015-16: 37,153), d_8b84c4ee58e3cfc0ece0d773c8ca6abc (2017-now: 239,688) | Monthly transactions | 1990-01 – 2026-09 | 985,891 |
| society_hdb_resale_agg — **DERIVED** median price, median $/sqm & txn count BY (month, town, flat_type) | computed from society_hdb_resale | internal:society_hdb_resale | Monthly × town × flat_type | 1990-01 – 2026-09 | 44,902 groups |
| society_hdb_stock: dwelling_units_by_town_flat_type — **region-sliceable (town)** | HDB (data.gov.sg) | data.gov.sg/datasets/d_07b1eeeb22efdf7faf5bd6a13667359d | Annual (FY) | 2008 – 2022 | ~5,700 |
| society_hdb_stock: units_built_national_by_period, cumulative_units_completed | HDB (data.gov.sg) | data.gov.sg/datasets/d_f97971e730d675ae046cc75690468c02, .../d_caa8f8f91cb000f4b2c4a52fd22d516c | Annual / by period | 1960 – 2025 | ~50 |
| society_hdb_stock: bto_sbf_price_range_by_town, bto_sbf_bookings_by_year — **region-sliceable (town)** | HDB (data.gov.sg) | data.gov.sg/datasets/d_2d493bdcc1d9a44828b6e71cb095b88d, .../d_e6079cb5bf0c2450372b1054f37e6e79 | Annual (FY) | 2008 – 2025 | ~9,600 |
| society_hdb_stock: resale_price_index_quarterly | HDB (data.gov.sg) | data.gov.sg/datasets/d_14f63e595975691e7c24a27ae4c07c79 | Quarterly | 1990-Q1 – 2026-Q2 | 146 |
| society_hdb_stock: completion_status_by_town — closest official proxy to "waiting times" (see NOT AVAILABLE), **region-sliceable (town)** | HDB (data.gov.sg) | data.gov.sg/datasets/d_9bbcd0c9b0351c7f41c9bfdcdc746668 | Annual (FY) | 2008 – 2025 | ~27,600 |
| society_private_property: ppi_overall_landed_nonlanded | URA (data.gov.sg) | data.gov.sg/datasets/d_97f8a2e995022d311c6c68cfda6d034c | Quarterly | 1975-Q1 – 2026-Q2 | ~615 |
| society_private_property: ppi_nonlanded_by_region_ccr_rcr_ocr | SingStat (source: URA) | tablebuilder.singstat.gov.sg/table/tabledata/M212271 | Quarterly | 1990s – 2026-Q2 | 4 series |
| society_private_property: rental_index_by_type_and_region — **region-sliceable (CCR/RCR/OCR)** | URA (data.gov.sg) | data.gov.sg/datasets/d_8e4c50283fb7052a391dfb746a05c853 | Quarterly | 2004-Q1 – 2026-Q2 | ~1,300 |
| society_private_property: available_vacant_private_residential, vacancy_rate_pct_derived (**DERIVED** ratio of the two official series in the same table) | URA (data.gov.sg) | data.gov.sg/datasets/d_01e3556fb916ca19a7e29fc39520fa78 | Quarterly | 1988-Q1 – 2026-Q2 | ~24,000 |
| society_private_property: ec_available_vacant_pipeline, supply_pipeline_national | Singapore Dept of Statistics (data.gov.sg) | data.gov.sg/datasets/d_361d4f4313d30951c76beaa343fd7ce1, .../d_055b6549444dedb341c50805d9682a41 | Quarterly | 1993-Q1 – 2026-Q2 (national); 2010-Q3 – 2026-Q2 (EC) | ~16,000 |
| society_private_property: gls_sites, gls_sites_historical_1992_2016 — **region-sliceable (planning_area / PLN_AREA_N)** — Government Land Sales sites, locations, prices | URA (data.gov.sg) | data.gov.sg/datasets/d_0e2b42f98535686282031a42c9c7b05a (GEOJSON, 1995-2025), .../d_e225b635fbe3ecf5b378447e4b517939 (CSV, 1992-2016) | Per tender/award | 1992 – 2025 | 972 + ~1,000 sites |
| society_vehicles: by_type_annual | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M650391 | Annual | 1961 – 2025 | ~9,700 |
| society_vehicles: by_make_annual | LTA (data.gov.sg) | data.gov.sg/datasets/d_20d3fc7f08caa581c5586df51a8993c5 | Annual | 2005 – 2024 | ~390 |
| society_coe: cat_a_b_monthly_2002_2026 (Categories A/B/Goods&Bus/Motorcycle/Open + totals, quota/bids/premium, 1st & 2nd bidding exercise) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M651121 | Monthly | 2002-02 – 2026-08 | 43 series |
| society_coe: bidding_results_all_categories_2010_2026 (Cat A-E, quota/bids_success/bids_received/premium per exercise) | LTA (data.gov.sg) | data.gov.sg/datasets/d_69b3380ad7e51aff3a7dcc84eba52b8a | Per bidding exercise (2×/month) | 2010-01 – 2026-08 | 1,970 |
| society_coe: quota_by_category_quarterly_derived — **DERIVED** sum of official per-exercise quota, rolled up to quarterly | computed | internal:society_coe | Quarterly | 2010-Q1 – 2026-Q3 | ~330 |
| society_lifestyle: recreation_culture_expenditure (subset of society_households' HES category series) | Singapore Dept of Statistics (data.gov.sg) | internal:society_households (data.gov.sg d_7a24e1f85969c45ad68a89f7acf4e7a8) | Quinquennial | 1993, 2003, 2008, 2013, 2018, 2023 | 7 |
| society_lifestyle: car_ownership_rate_per_household_derived — **DERIVED** (private & company cars stock ÷ resident households) | computed from society_vehicles + society_households | — | Annual | 1980 – 2025 | 46 |

## NOT AVAILABLE

- **Citizenship / PR grants by country of origin, by ethnic group, or by month** — NPTD's Population in
  Brief (republished as SingStat M810781) gives annual totals and a profile in three origin buckets only
  (Southeast Asian / Other Asian / Other countries), with age bands and qualification. Also not published:
  citizenship renunciations, applications received vs approved. society_citizenship carries what exists.
- **Citizens (as opposed to residents) by place of birth** — every Census place-of-birth table covers
  residents (citizens + PRs); none crosses place of birth with residential status. **Place of birth by
  planning area or subzone** is likewise unpublished, so origin cannot be joined to electoral divisions.
- **Golf course membership prices** — expected: private commercial pricing, not government data.
- **Official land-lease register / count of golf courses, or specific lease-expiry/non-renewal
  announcements** (e.g. individual clubs' land returning to the state) — checked SingStat keyword
  search ("golf", "country club": 0 hits), the full data.gov.sg dataset catalogue (4,624 datasets
  scanned client-side for "golf": 0 hits), SportSG's own public sport-facilities dataset
  (`d_9b87bab59d036a60fad2a91530e10773`, 45 venues, none golf — private golf/country clubs sit on
  SLA state-land leases outside SportSG's public-facility register), and SLA's "Breakdown by Use
  of SLA Managed Properties" dataset (`d_e89cd21c636e5b7588b73cec0090de00`, only broad GFA-by-usage
  category, no per-site lease data). Individual announcements are typically made via MND/SLA press
  releases or Parliamentary replies (sprs.parl.gov.sg), not structured data — this session's
  WebSearch quota was already exhausted (shared across concurrently-running lane agents) before
  this fetcher could search for them, and WebFetch against the MND newsroom index page returned
  only its JS app shell, not a renderable release list. Not guessed at.
- **Private / country club count** — no official enumerated list found. Checked SingStat and
  data.gov.sg ("club" only surfaces public People's Association Community Clubs, a different
  category). The Registry of Societies (MHA) is the plausible official registrar but does not
  publish an open categorised dataset.
- **HDB "average waiting time" (BTO launch → key collection)** — not published as structured data
  on SingStat (0 hits) or data.gov.sg; HDB states an indicative ~4-year wait in press
  releases/Parliamentary replies only. `society_hdb_stock.completion_status_by_town` (units Under
  Construction vs Completed, by town/year) is landed as the closest official structured proxy.
- **Foreign workforce by pass type, 2023-2025** — MOM's data.gov.sg datasets for this stop at
  Dec-2022 (not yet republished with newer years as of this fetch). `society_population.
  nonresident_by_pass_type_share` (SingStat M810791, annual) extends further as a SHARE of
  non-resident population, not an absolute headcount — cross-check both; MOM's own site
  (mom.gov.sg/documents-and-publications/foreign-workforce-numbers) likely has 2023-2025 figures
  not yet on data.gov.sg, not independently re-verified here (WebSearch budget exhausted).
- **Household income by dwelling type, 2023 HES cycle** — only the 2017/18 cycle's by-dwelling-
  type INCOME table (SingStat 18064) was located; data.gov.sg's quinquennial EXPENDITURE series
  (used in society_households) does extend through 2023, but its by-dwelling-type INCOME
  counterpart for 2023 was not found in this search pass.
- **Government Land Sales — Confirmed List / Reserve List programme status** (as opposed to actual
  awarded sites, which ARE landed in `gls_sites`) — no dataset distinguishing the twice-yearly
  Confirmed/Reserve list mechanism itself was found; only realised tender/award outcomes are
  published as open data.
- **Population/dwelling-type-by-area, 2010 & 2000 vintages** — `dwelling_type_by_area` only has
  2015/2020/2025; no 2010 or 2000 SingStat table matching "Resident POPULATION by Planning
  Area/Subzone and Type of Dwelling" was found (a related but distinct HOUSEHOLDS-by-dwelling-
  type-by-area 2010 table exists on data.gov.sg, `d_96958152e0dd18b503f5c351eac5232e`, not landed
  here as it's a different unit of measure).

## Notes on method
- `pipeline/society_lib.py` (new, this lane) holds `singstat_snapshot_flatten`,
  `hierarchical_wide_to_long`, `wide_csv_to_long`, `auto_long`, `datastore_retry`,
  `poll_download_retry`, `geojson_props`, `count_rows` — kept out of `pipeline/sources/` so it's
  never picked up as if it were one of the fetchers to run, and out of the shared `common.py` to
  avoid editing a file other concurrently-running lane agents were also writing to.
- Every `_derived`/`derived` payload key is a computed ratio, sum, or residual built from two or
  more series already landed by an official publisher in this same lane run — never an invented
  number. Each is called out in its own note above and in the fetcher's `save_raw(..., notes=)`.
- `society_hdb_resale.py` fetches five vintage-stitched resale-transaction resources spanning
  1990-2026 and does NOT truncate them for the raw file (only `society_hdb_resale_agg`, the
  pre-aggregated median-price/count-by-month×town×flat_type table, is meant for any web payload).
  HDB's own `flat_type` values are inconsistent across vintages for one category — both
  `MULTI GENERATION` (space) and `MULTI-GENERATION` (hyphen) appear as distinct raw strings; left
  as published rather than silently normalised, but a builder grouping by flat_type should merge
  them. `_vintage` is tagged on every row for traceability back to its source resource.

## RESOLVED LATER

- **Population density per planning area** — was a gap while this lane had no land-area figure.
  Now derived on the Regions tab ("People per km²"): `society_population_area` residents divided
  by the URA Master Plan planning-area polygon area computed in `pipeline/build/build_regions.py`
  (`feature_area_km2`). Derived, labelled as such on the tab. (Moved out of NOT AVAILABLE 2026-09-16.)

- **Net migration** — no official SingStat/data.gov.sg series (0 hits for "net migration",
  "migration"), so nothing official exists to chart. Resolved as a labelled derivation:
  `society_population.net_migration_derived` = resident population in year *t* minus resident
  population in *t−1* minus resident natural increase in *t*, all three from SingStat M810001.
  Now charted on the Population tab as "Net migration (derived)" (1980–2025), with the derivation
  stated in the card's own note and in the tab's `meta.notes`. DERIVED, not official.
  (Moved out of NOT AVAILABLE 2026-09-16.)
- **Average household size** — no dedicated series (0 hits). Resolved as a labelled derivation:
  `society_households.avg_household_size_derived` = resident population ÷ resident households,
  both official. Now shipped as the Income tab's "Average household size" KPI (2.83, 2025).
  DERIVED, not official. (Moved out of NOT AVAILABLE 2026-09-16.)
- **Car ownership rate per household** — no dedicated series. Resolved as a labelled derivation:
  `society_lifestyle.car_ownership_rate_per_household_derived` = private and company car stock ÷
  resident households, both already-landed official series. Now shipped as the Transport tab's
  "Cars per household" KPI (0.38, 2025). DERIVED, not official.
  (Moved out of NOT AVAILABLE 2026-09-16.)
