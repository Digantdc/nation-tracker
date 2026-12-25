# Data manifest — Singapore Nation Tracker

Generated 2026-09-24 by walking `data/` and `web/data/` after `./run_all.sh --build-only`
(no fetch). Re-generate the same way after any pipeline change — this is a point-in-time
snapshot, not a live file.

All data is pulled from official publishers only — Singapore: data.gov.sg, SingStat, MOF, MAS,
LTA, URA, HDB, MPA, CAAS, MINDEF, SPF/SCDF, MOM, CPF, ELD, Parliament, SLA/OneMap; China: NBS,
State Council/gov.cn, PBoC, MoF (see `docs/SOURCES_*.md` / `docs/cn/SOURCES_*.md` for the
per-endpoint register). World Bank is used only as a labelled cross-check in the peers tab.
Each served JSON file carries its own `meta.sources` (name, URL, retrieval date) — this manifest
counts them rather than reproducing every URL. Official statistics are public data; this project
does not relicense or resell them, it re-presents them with attribution.

## Served tab data (`web/data/`, all tracked in git — 2.0MB total)

| Path | What | Size | As-of | Coverage | Producer | Source |
|---|---|---|---|---|---|---|
| `web/data/_basis.json` | Internal cross-tab consistency/QA figures (not user-facing) | 4.5KB | - |  | `pipeline/build/build_basis.py` | - |
| `web/data/_electoral.json` | Electoral boundary / GRC-SMC detail behind the politics tab | 25.8KB | 2026-09-24 |  | `pipeline/build/build_politics.py` | official sources, see meta.sources in file (n=15) |
| `web/data/balance.json` | Statutory boards' & govt balance sheet / reserves | 12.4KB | 2026-09-24 | 2005–FY2026 | `pipeline/build/build_balance.py` | official sources, see meta.sources in file (n=8) |
| `web/data/capex.json` | Capital expenditure plan by ministry/agency | 11.1KB | 2026-09-24 | FY2005–FY2026 | `pipeline/build/build_capex.py` | official sources, see meta.sources in file (n=15) |
| `web/data/defence.json` | Defence spending, force structure, procurement | 20.5KB | 2026-09-24 | FY2005–FY2026 | `pipeline/build/build_defence.py` | official sources, see meta.sources in file (n=18) |
| `web/data/economy.json` | GDP, trade, labour force, CPI | 38.6KB | 2026-09-24 | 2005–2026-07 | `pipeline/build/build_economy.py` | official sources, see meta.sources in file (n=25) |
| `web/data/education.json` | Enrolment, spending, outcomes by level | 31.5KB | 2026-09-24 | 2005–FY2026 | `pipeline/build/build_education.py` | official sources, see meta.sources in file (n=76) |
| `web/data/health.json` | Health spending, outcomes, system capacity | 31.6KB | 2026-09-24 | 2005–2026-07 | `pipeline/build/build_health.py` | official sources, see meta.sources in file (n=36) |
| `web/data/home.json` | Home-tab summary drawing on every other tab | 31.6KB | 2026-09-24 | FY1997 / 1960 (earliest series)–2026-09-24 | `pipeline/build/zz_build_home.py` | official sources, see meta.sources in file (n=40) |
| `web/data/housing.json` | HDB/private housing supply, prices, resale | 56.8KB | 2026-09-24 | 2005-Q1–2026-09 | `pipeline/build/build_housing.py` | official sources, see meta.sources in file (n=19) |
| `web/data/income.json` | Household/individual income distribution | 21.2KB | 2026-09-24 | 2005–2026-Q2 | `pipeline/build/build_income.py` | official sources, see meta.sources in file (n=25) |
| `web/data/ministries.json` | Government org chart / ministry structure | 14.3KB | 2026-09-24 | FY2005–FY2026 | `pipeline/build/build_ministries.py` | official sources, see meta.sources in file (n=7) |
| `web/data/money.json` | Monetary aggregates, banking system, FX reserves | 112.9KB | 2026-09-24 | 2005–2026-08 | `pipeline/build/build_money.py` | official sources, see meta.sources in file (n=17) |
| `web/data/peers.json` | Cross-country peer comparison (World Bank cross-checks) | 44.2KB | 2026-09-24 | 2005–2025 | `pipeline/build/build_peers.py` | official sources, see meta.sources in file (n=31) |
| `web/data/pnl.json` | Government revenue/expense framed as a P&L | 18.9KB | 2026-09-24 | FY2005–FY2026 | `pipeline/build/build_pnl.py` | official sources, see meta.sources in file (n=9) |
| `web/data/politics.json` | Cabinet, Parliament seats/elections, party register | 82.1KB | 2026-09-24 | 2006–2025 | `pipeline/build/build_politics.py` | official sources, see meta.sources in file (n=39) |
| `web/data/population.json` | Population, households, vital statistics | 20.1KB | 2026-09-24 | 2005–2025 | `pipeline/build/build_population.py` | official sources, see meta.sources in file (n=22) |
| `web/data/portair.json` | Port and airport cargo/passenger throughput | 17.8KB | 2026-09-24 | 2005–2025 | `pipeline/build/build_portair.py` | official sources, see meta.sources in file (n=21) |
| `web/data/regions.json` | Planning-area / regional breakdown (SG only) | 28.5KB | 2026-09-24 | 2015–2025 | `pipeline/build/build_regions.py` | official sources, see meta.sources in file (n=21) |
| `web/data/resilience.json` | Reserves, food/water security indicators | 26.3KB | 2026-09-24 | 2005–2025 | `pipeline/build/build_resilience.py` | official sources, see meta.sources in file (n=36) |
| `web/data/targets.json` | Published government KPI targets vs delivered | 15.7KB | 2026-09-24 | 2022–2040 | `pipeline/build/build_targets.py` | official sources, see meta.sources in file (n=33) |
| `web/data/transport.json` | Rail/road network, ridership, vehicle population | 32.5KB | 2026-09-24 | 2005-01–2026-08 | `pipeline/build/build_transport.py` | official sources, see meta.sources in file (n=8) |
| `web/data/cn/_basis.json` | Internal cross-tab consistency/QA figures (not user-facing) [CN] | 5.0KB | 2026-09-18 |  | `pipeline/cn/build/build_basis.py` | - |
| `web/data/cn/_tabs.json` | China-lane tab/nav configuration (internal) [CN] | 980B | - |  | `pipeline/cn/build/zz_build_home.py` | - |
| `web/data/cn/balance.json` | Statutory boards' & govt balance sheet / reserves [CN] | 43.8KB | 2026-09-18 | 2010–2026 | `pipeline/cn/build/build_balance.py` | official sources, see meta.sources in file (n=71) |
| `web/data/cn/capex.json` | Capital expenditure plan by ministry/agency [CN] | 47.0KB | 2026-09-18 | 2010–2026 | `pipeline/cn/build/build_capex.py` | official sources, see meta.sources in file (n=71) |
| `web/data/cn/defence.json` | Defence spending, force structure, procurement [CN] | 65.5KB | 2026-09-18 | 2010–2026 | `pipeline/cn/build/build_defence.py` | official sources, see meta.sources in file (n=85) |
| `web/data/cn/economy.json` | GDP, trade, labour force, CPI [CN] | 37.8KB | 2026-09-18 | 1980–2025 | `pipeline/cn/build/build_economy.py` | official sources, see meta.sources in file (n=52) |
| `web/data/cn/education.json` | Enrolment, spending, outcomes by level [CN] | 78.0KB | 2026-09-18 | 1970–2025 | `pipeline/cn/build/build_education.py` | official sources, see meta.sources in file (n=147) |
| `web/data/cn/ethnicity.json` | Population by ethnic group (CN only) [CN] | 46.2KB | 2026-09-18 | 2010–2020 | `pipeline/cn/build/build_ethnicity.py` | official sources, see meta.sources in file (n=11) |
| `web/data/cn/fiscal.json` | Central/provincial government fiscal accounts (CN only) [CN] | 22.5KB | 2026-09-18 | 2000–2025 | `pipeline/cn/build/build_fiscal.py` | official sources, see meta.sources in file (n=45) |
| `web/data/cn/health.json` | Health spending, outcomes, system capacity [CN] | 69.5KB | 2026-09-18 | 2000–2025 | `pipeline/cn/build/build_health.py` | official sources, see meta.sources in file (n=135) |
| `web/data/cn/home.json` | Home-tab summary drawing on every other tab [CN] | 55.6KB | 2026-09-18 | 2026-09-18–2026-09-18 | `pipeline/cn/build/zz_build_home.py` | official sources, see meta.sources in file (n=40) |
| `web/data/cn/housing.json` | HDB/private housing supply, prices, resale [CN] | 51.3KB | 2026-09-18 | 1960–2025 | `pipeline/cn/build/build_housing.py` | official sources, see meta.sources in file (n=107) |
| `web/data/cn/income.json` | Household/individual income distribution [CN] | 51.6KB | 2026-09-18 | 2018–2025 | `pipeline/cn/build/build_income.py` | official sources, see meta.sources in file (n=100) |
| `web/data/cn/languages.json` | Population by language spoken at home (CN only) [CN] | 30.7KB | 2026-09-18 | 2000–2025 | `pipeline/cn/build/build_languages.py` | official sources, see meta.sources in file (n=28) |
| `web/data/cn/ministries.json` | Government org chart / ministry structure [CN] | 55.4KB | 2026-09-18 | 2012–2025 | `pipeline/cn/build/build_ministries.py` | official sources, see meta.sources in file (n=56) |
| `web/data/cn/money.json` | Monetary aggregates, banking system, FX reserves [CN] | 132.5KB | 2026-09-18 | 2000–2026-08 | `pipeline/cn/build/build_money.py` | official sources, see meta.sources in file (n=113) |
| `web/data/cn/peers.json` | Cross-country peer comparison (World Bank cross-checks) [CN] | 77.8KB | 2026-09-18 | 2006–2025 | `pipeline/cn/build/build_peers.py` | official sources, see meta.sources in file (n=41) |
| `web/data/cn/people.json` | Demographics: age structure, migration (CN only) [CN] | 34.1KB | 2026-09-18 | 1960–2025 | `pipeline/cn/build/build_people.py` | official sources, see meta.sources in file (n=52) |
| `web/data/cn/pnl.json` | Government revenue/expense framed as a P&L [CN] | 43.9KB | 2026-09-18 | 2010–2025 | `pipeline/cn/build/build_pnl.py` | official sources, see meta.sources in file (n=35) |
| `web/data/cn/politics.json` | Cabinet/Politburo, congress seats, party register [CN] | 54.1KB | 2026-09-18 | 2013–2025 | `pipeline/cn/build/build_politics.py` | official sources, see meta.sources in file (n=26) |
| `web/data/cn/portair.json` | Port and airport cargo/passenger throughput [CN] | 33.2KB | 2026-09-18 | 1974–2025 | `pipeline/cn/build/build_portair.py` | official sources, see meta.sources in file (n=64) |
| `web/data/cn/provinces.json` | Province register: codes, names, adjacency (CN only) [CN] | 41.1KB | 2026-09-18 | 2000–2023 | `pipeline/cn/build/build_provinces.py` | official sources, see meta.sources in file (n=24) |
| `web/data/cn/resilience.json` | Reserves, food/water security indicators [CN] | 60.4KB | 2026-09-18 | 1960–2025 | `pipeline/cn/build/build_resilience.py` | official sources, see meta.sources in file (n=100) |
| `web/data/cn/targets.json` | Published government KPI targets vs delivered [CN] | 56.5KB | 2026-09-18 | 2016–2026 | `pipeline/cn/build/build_targets.py` | official sources, see meta.sources in file (n=20) |
| `web/data/cn/transport.json` | Rail/road network, ridership, vehicle population [CN] | 51.0KB | 2026-09-18 | 2018–2025 | `pipeline/cn/build/build_transport.py` | official sources, see meta.sources in file (n=99) |

## Geo boundary layers (`data/geo`, `data/cn/geo`)

| Path | What | Files | Size | Producer | Tracked? |
|---|---|---|---|---|---|
| `data/geo/*` (gitignored) | OneMap-derived SG map layers: planning areas, subzones, MRT lines/stations, roads, buildings, HDB blocks, land use, electoral boundaries | 15 | 27.8MB | `pipeline/build/geo_*.py`, `pipeline/sources/*geo*.py` (SLA/OneMap + URA/HDB pulls, reprojected via `geo_util.py`) | No — over the repo's 25MB cap; regenerate via `./run_all.sh` |
| `data/cn/geo/*.geojson` | China province/boundary-line geometry for the CN map (`boundary_lines`, `provinces`) | 2 | 413.5KB | `pipeline/cn/sources/cn_geo.py`, `pipeline/cn/build/build_provinces.py` | Yes — small enough to track |
| `web/geo` | Symlink to `../data/geo` (the site reads geo layers through this path) | 1 | - | created once by hand | Symlink tracked; **target is not** — dangling until `data/geo` is rebuilt locally |
| `web/data/cn/geo` | Symlink to `../../../data/cn/geo` | 1 | - | n/a | Symlink tracked; target **is** tracked too, so this one resolves out of the box |

## Raw official-statistics pulls (`data/raw`, `data/cn/raw` — all gitignored, re-derivable; never re-fetched with `--fresh`)

| Group (path prefix) | Files | Size | What | Producer (fetcher lane) |
|---|---|---|---|---|
| `data/raw/society_*.json` | 14 | 270.6MB | Population, housing, resale-flat, social-indicator pulls | `pipeline/sources/society_*.py` (13 fetchers) |
| `data/raw/geo_*.json` | 2 | 6.5MB | Raw geo dataset pulls prior to reprojection | `pipeline/sources/geo_*.py` |
| `data/raw/money_*.json` | 10 | 3.3MB | Monetary/banking/FX raw series | `pipeline/sources/money_*.py` (10 fetchers) |
| `data/raw/health_*.json` | 5 | 2.6MB | Health raw series | `pipeline/sources/health_*.py` (5 fetchers) |
| `data/raw/edu_*.json` | 6 | 1.7MB | Education raw series | `pipeline/sources/edu_*.py` (6 fetchers) |
| `data/raw/politics_*.json` | 33 | 1.0MB | Parliament/elections/party official pulls | `pipeline/sources/politics_*.py` (8 fetchers) |
| `data/raw/fiscal_*.json` | 6 | 702.0KB | Budget/fiscal-account pulls | `pipeline/sources/fiscal_*.py` (6 fetchers) |
| `data/raw/peer_*.json` | 6 | 550.9KB | World-Bank cross-check pulls for peer comparison | `pipeline/sources/peer_*.py` (6 fetchers) |
| `data/raw/strat_*.json` | 17 | 363.2KB | Sector strategy / masterplan document pulls | `pipeline/sources/strat_*.py` (14 fetchers) |
| `data/raw/resil_*.json` | 2 | 165.7KB | Reserves/resilience raw series | `pipeline/sources/resil_*.py` (2 fetchers) |
| `data/raw/_geo_manifest_parts.json`, `_resale_by_town.json` | 2 | 10.0KB | Small intermediate lane outputs | see `docs/SOURCES_*.md` |
| `data/raw/_http/*.cache` | 2122 | 669.8MB | 24h on-disk HTTP response cache | `pipeline/common.py` (`fetch()`) — safe to delete, repopulates on next run |
| `data/raw/_geo_cache/*.bin` | 16 | 350.8MB | Cached geometry reprojection/simplification results | `pipeline/geo_util.py` |
| `data/cn/raw/cn_*.json` | 19 | 10.0MB | China-lane raw pulls (NBS/State Council/PBoC/MoF) | `pipeline/cn/sources/*.py` (see `docs/cn/SOURCES_*.md`) |
| `data/cn/raw/_http/*.cache` | 997 | 61.6MB | 24h HTTP cache, China lane | `pipeline/common.py` |

To reproduce `data/raw`/`data/cn/raw`/`data/geo` locally: `./run_all.sh` (SG) and
`./run_all.sh --country cn` (China) — each fetcher writes its own slug(s), the 24h cache means a
second run within a day mostly hits cache, and **`--fresh` should not be used** casually (it
forces every official endpoint to be re-hit).

## Size discipline

Everything actually committed (`web/data/**`, `data/cn/geo/*.geojson`, code, docs) totals under
5MB and no single tracked file exceeds 1MB (`data/cn/geo/provinces.geojson` at 413.5KB is the
largest). `data/raw` (1.3GB incl. caches), `data/cn/raw` (74MB) and `data/geo` (27.8MB) are
excluded per the owner's no-raw-panels-in-git rule and are rebuilt by `./run_all.sh`.

## The 30-country lane (`pipeline/world`)

| Path | What | Size | As-of | Coverage | Producer | Source |
|---|---|---|---|---|---|---|
| `web/data/world/world.json` | 30 countries × 35 measures, ranks, verdict lines, shock test | 118KB | 2026-12-25 | latest | `pipeline/world/build/build_world.py` | `docs/SOURCES_WORLD.md` |
| `web/data/world/hist.json` | Yearly history behind the country charts | 78KB | 2026-12-25 | 2004–now | `pipeline/world/build/build_world.py` | `docs/SOURCES_WORLD.md` |
| `web/data/world/chapters.json` | Topic cards for Singapore and China, cut from their full pages | 99KB | 2026-12-25 | as each page | `pipeline/world/build/zz_build_chapters.py` | the pages' own `meta.sources` |
| `data/world/raw/` | Pulls (git-ignored; `./run_all.sh --country world` fetches them again) | – | – | 2004–now | `pipeline/world/sources/*.py` | World Bank Data360, TradingView |
| `pipeline/world/curated_tw.json` | Taiwan's own official figures, read by hand | 4KB | 2026-12-23 | latest | by hand | named per figure in the file |
