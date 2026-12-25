# PROJECT_STATE — Nation Tracker
Updated 2026-12-25. Read this first on any resume; it is designed to cost <2k tokens.

**Goal**: a localhost platform reading Singapore as a company (P&L / balance sheet / segments /
capex / KPIs) joined to politics, geography, military and society. Official Singapore sources only,
20 years of history, region-sliced. **Refined brief**: SPEC.md. **Lane contract**: docs/AGENT_BRIEF.md.

## The 30-country front (2026-12-25, owner: "too heavy … more actionable to understand different countries")
`state/CONSOLIDATION_STATE.md` has the short history. What to know:
- **Front:** `web/world.js` (routes, pages), `web/world_charts.js` (own SVG charts), `web/world.css`. The old shell `app.js` still draws
  the deep pages; `map.js` and the map engine load only on the map pages. Bump `?v=` in `index.html` and in the import lines.
- **Data:** `pipeline/world/spec.py` lists countries, measures, public lines and the measures muted for a country; `build_world.py` writes
  the verdict lines from the numbers; `zz_build_chapters.py` cuts the topic cards from the Singapore and China pages.
- **Refresh:** yearly figures on the Saturday job (`run_refresh.sh`, lane `world`); the moving ones each morning in the Cockpit's close run
  (`live.py` + `build_world.py`, about 2 s). The Cockpit's guardrail flags the page when its date falls more than three sessions behind.
- **Tests:** `tests/test_world.py`, `tests/test_wb360.py`, `tests/test_run_all_order.py`; the Cockpit repo has contract tests on `index.html`.

## Run it
```
# the site is served by launchd: ~/Library/LaunchAgents/com.digant.sgnationtracker.web.plist
# (KeepAlive, pipeline/serve.py on :8800, log logs/serve.log). It survives reboots; if the port is
# dead: launchctl kickstart -k gui/$(id -u)/com.digant.sgnationtracker.web
./serve.sh 8800          # manual fallback only — http://localhost:8800
./run_all.sh             # fetch everything, then rebuild every tab
./run_all.sh --build-only        # rebuild web/data from data/raw (seconds)
./run_all.sh --only pnl          # one builder (or one source file) by name
./run_all.sh --fresh             # ignore the 24h HTTP cache
```

## Status — v1 COMPLETE
| Item | State |
|---|---|
| Scaffold, common.py, blocks.py, _util.py, SPEC | DONE |
| Web shell: generic block renderer, own SVG chart lib, MapLibre 2D/3D map | DONE |
| run_all.sh (checkpointed, resumable) + threaded serve.py on :8800 | DONE |
| Lane A fiscal · B politics · C geo · D money · E society · F strategic | ALL DONE |
| Raw slugs landed | 71 in data/raw, 11 GeoJSON in data/geo (26 MB) |
| Tabs built | 16 data tabs + map = 17, from 192 distinct official endpoints |
| Named gaps recorded | 36, rendered on Home |
| MAS policy | all 64 Monetary Policy Statements 2001-2026, verbatim decision text on the Money tab |
| HDB resale | 985,891 transactions → 44,902 median groups → rolling-12m town figures, joined to the map |

## Tabs and their builders
home(zz_build_home) · pnl · balance · ministries · capex · map(web/map.js) · politics · population ·
income · housing · transport · portair · defence · money · economy · targets · regions

## Conventions that matter
- Each tab JSON is `{meta, blocks[]}`; `web/app.js` renders blocks generically. **Adding a tab = one
  builder in pipeline/build/, no front-end change.** Block helpers live in pipeline/blocks.py.
- `_util.find_series/all_series/rows` tolerate whatever nesting a lane chose. SingStat row labels can
  contain "/" — never split a series key on "/" to get the code; strip the block prefix instead.
- SingStat wide tables come as `{seriesNo,rowText,columns:[{key,value}]}` — see `wide()` in build_politics.
- FY = 1 Apr–31 Mar. % of GDP for the estimate year must use MOF's published `pct_gdp`, not a computed
  ratio (GDP for that year is not out yet).
- Builders must never invent a number: if a series is absent, drop the card and say so.
- Bump `?v=` in web/index.html AND web/app.js on every JS/CSS edit; a hash-only navigation does not
  reload the page, so force a query change when testing.
- MapLibre needs a `glyphs` URL in the style or every text label silently fails. `isStyleLoaded()` is
  NOT a usable readiness gate (it waits on tiles, which never load in a hidden pane) — attempt the
  addSource/addLayer and retry on "style is not done loading". `destroyMap()` must run on every exit
  or repeated visits exhaust the browser's WebGL contexts and the map goes silently blank. A
  ResizeObserver on #map is required or the canvas draws into a sliver.
- Heavy geo (hdb_blocks 11 MB, landuse 10 MB) is lazy-loaded on first chip toggle.

## Map accuracy pass (2026-09-03, owner: "map isn't accurate")
- Rail: `pipeline/build/geo_rail_lines.py` rebuilds mrt_lines.geojson with official line codes/colours
  (from the station layer), drops reserved corridors, collapses parallel tracks. Validation vs LTA
  lengths in data/geo/mrt_lines_validation.json — total 1.12×, EWL/DTL/NEL/SKLRT within 5%, TEL 1.49×
  and CCL 1.22× residual (twin tunnels spaced >75 m; not future corridor). Raw kept as
  mrt_lines_mp2025_raw.geojson. Run this script after any geo refetch.
- Roads: km-marker expressway polylines were truncated (AYE 13 of 26 km). Map now draws URA's ROAD
  land-use reserve polygons (road_reserve.geojson, lazy) and uses the polylines only to place names.
  No official expressway centreline exists without an LTA DataMall key (needs an account — owner's call).
- Electoral: file holds GE2025 + GE2020; map now filters to the latest year (chip shows the year).
- Camera: bearing 0 (north up); fitBounds on attach so any pane width frames the island.

## UI pass (2026-09-04, owner: theme + wasted side space)
- **Themes**: light / dark / auto, cycled by the header button, persisted in localStorage
  (`sgnt-theme`), applied pre-paint by an inline script in index.html so there is no flash.
  Light is the bare `:root` palette; dark applies under `prefers-color-scheme` (guarded by
  `:not([data-theme="light"])`) and under `[data-theme="dark"]`. Never define a colour only inside
  a media block. Auto follows the OS live via a matchMedia listener.
- **Chart colours**: builders still pass one hex; `charts.js tint()` darkens every series colour by
  26% when `--is-light` is 1, so the same palette reads on white. Call `themeChanged()` to drop its
  cache, then re-render the tab.
- **Map**: basemap switches OneMap Night_HD -> Grey, and label/halo/outline colours come from
  `palette()` in map.js. Re-inits on theme change because show() re-runs initMap.
- **Width**: `main` was capped at 1680px, wasting ~40% of a wide display. Now `--shell:3200px` with
  `clamp()` padding, and grids use `minmax(max(<floor>px,(100% - gaps)/N),1fr)` so the column count
  caps at N and steps down on narrow screens. At 2880px: 100% width used, g2 renders 3 charts a row.
- **Tables**: a column containing prose >90 chars now gets `td.wrap` instead of forcing a sideways
  scroll (this was cutting off the named-gaps and MAS-decision text).
- Backup of the pre-theme stylesheet: web/styles.css.bak_2026-09-04_pretheme.

## Wave 2 (2026-09-04, from the "assess how it can be improved" review)
Assessment findings that drove it: only 289 of 2,248 fetched named series were on screen (13%);
S$51.2bn a year (37% of the budget: MOH 22.5, MOE 16.4, MSF 6.1, MDDI 3.1, MCCY 3.1) had a budget
line and no outcome data anywhere; and every series was nominal, which hides that Health grew
+427% real per head since FY2005 (8.7% p.a.) while Education grew +14% and Defence +16%.

- **DONE — basis engine.** `pipeline/build/build_basis.py` emits `web/data/_basis.json`
  (CPI annual average, population, nominal GDP, `base_year`, `latest_common_year`). `web/app.js`
  restates any block whose `unit` contains "S$" into Nominal / Real / Per person / Real per person /
  % of GDP, chosen from a chip bar that appears only on tabs with money series and persists in
  localStorage (`sgnt-basis`). Verified: MINDEF FY2026 = S$4,074 per person = 3.2% of GDP.
  Rules that matter: a year missing CPI, population or GDP renders as a gap, never interpolated;
  cross-sections (x-axis = ministries/towns) carry no year, so they fall back to
  `latest_common_year` and the card says so; **every renderer in the switch must read the restated
  block `d`, not `b`** — rank silently drew nominal numbers until that was fixed.
- **DONE — four new tabs**: Health, Education, Resilience, Peers. 20 data tabs + map = 21.
  Lanes G/H/I died mid-run on a session rate limit; recovery was to run their already-written
  fetchers directly with Bash rather than respawning agents (cheaper, and the scripts were on disk).
  Education landed complete, Health 4/6 (health_spend.py was written but never run — ran it),
  Resilience 2/6. `pipeline/sources/health_prices.py` was written here to recover the CPI health
  branch, which Lane D's `search=` filter had excluded.
- Gotcha that cost a build: the edu_* / health_* lanes produce series keys with **no `/ points`
  suffix** and nest with ` > `, so substring needles silently match a child. Those builders use an
  `exact()` lookup on the full key. Check key shape before writing a builder.
- **TODO — ageing projection model.** Blocked on a real input gap, see below.

## Ageing model — the constraint to resolve first
A cohort projection of the population to 2040 is fully supported by official data (resident
population by age/sex, TFR, life expectancy). Turning that into a **health-spending** projection is
not: Singapore publishes no age-specific per-capita health cost curve, which is the load-bearing
input. Options are (a) demographic projection only, (b) demographic projection plus an explicitly
labelled spending scenario under stated assumptions, (c) use an OECD/WHO age-cost curve as a
labelled non-Singapore input. Owner's call — do not silently pick one.

## Known follow-ups
- Rail-station rosters for JRL/CRL/TEL5/DTL3e lean on non-official references (LTA published stages and
  years but not full station lists) — flagged on the Transport tab and in docs/SOURCES_GEO.md.
- Not yet built: Sovereign Comparables, Legislation & Courts, Environment & Utilities (SPEC §4 v2).

## Review pass (2026-09-16, owner: "unable to reach it — assess, gaps, inconsistencies, UI, voting by nationality")
- **Outage cause**: the server had only ever been started by hand and died with that session. Now a
  launchd KeepAlive job (see Run it). Nothing else was wrong.
- **Voting by nationality** (Politics tab, two new sections; method in `pipeline/politics_lib.py`):
  no official source records how any nationality, ethnic group, age or sex votes (secret ballot,
  constituency totals only) — recorded as a named gap in docs/SOURCES_POLITICS.md. What official data
  *does* say: (1) the franchise — 6.11m people, 3.66m citizens (60%), PRs + non-residents (40%) cast no
  ballot, 2.63m electors in the 32 contested 2025 constituencies, 2.40m valid votes (waterfall + donuts);
  (2) an **ecological** join of Census/GHS subzone ethnic/age/dwelling counts into ELD's 2025 and 2020
  boundaries (area-weighted, split subzones apportioned by HDB dwelling units), against each division's
  result: ethnic mix does not predict PAP share (Malay r −0.21 in 2025 vs +0.02 in 2020; Indian +0.04 vs
  +0.33), but it tracks turnout (HDB share +0.78, Malay share +0.70, 'Others' −0.76), and age tracked the
  2025 result more than ethnicity (65+ +0.40, under-20 −0.42). New `scatter` block type
  (blocks.scatter/sc, charts.scatterChart) with OLS fit and r/n in the legend.
- **Turnout was wrong**: the by-candidate file has no walkover rows, but the electors file has —
  2006 showed 53%. Denominator is now contested constituencies only, numerator is votes cast incl.
  rejected (ELD's definition): 94.0 / 93.2 / 93.7 / 95.8 / 92.8.
- **Refetch lesson**: `--fresh` on all 78 fetchers hits data.gov.sg's rate limit (60 × HTTP 429); three
  stages failed outright (strat_aviation, strat_energy_power, strat_security_scdf) and kept their last
  raw. Refetch lanes serially, or with `--only`, and check `logs/fetch_*.out` for FAIL lines. A refetch
  also overwrites data/geo/mrt_lines.geojson with the raw download; `geo_rail_lines.py` now re-seeds its
  RAW copy from a raw-looking SRC, so a fetch→build cycle heals itself.
- **Audit fixes** (scratchpad audit is gone; the fixes are in the builders): EUR FX index aligned and
  rebased to 2005-01; Health/Education spend labelled FY; targets coverage int; Home gap parser no
  longer eats "3-" from "3-month"; regions level-as-delta tiles; net migration charted; GDP vintage
  footnotes on P&L/Defence/Balance; `write_web` raises coverage.end to the newest plotted label;
  three "gaps" that were already filled retired to a RESOLVED section (gap list 48 → 45).
- **UI fixes** (web/, ?v=35): money axes now carry magnitude (S$m → "S$134.8B", was "S$134.8k");
  duplicate tick labels get more decimals; basis chips restate KPI tiles too (with a fallback-year
  caption) and only deflate S$ levels that are not aggregates; zero deltas show "→"; tables >40 rows
  collapse to 25 with "Show all"; header wraps and nav fades at tablet width.
- **UI-review content fixes** (second lane): Port & Air T5 funding dict rendered as prose and the
  120/220-char caps removed; Money "10-year minus 2-year" was empty because the two yield legs start
  in different months (`zip` never matched) — now a month-keyed join, 339 points; Regions
  "Population change" excludes areas with a 2015 base under 5,000 (Tengah: 10 → 22,960) and lists
  them in the foot; Ministries "% of GDP" column uses MOF's FY2026 implied GDP (S$842b, same as P&L);
  Defence Home Team table reads the lane's `metric/value/unit` fields (was blank); crude birth rate on
  its own axis; GLS table is a 36-month window with the omitted count in the foot.
- The throttled `--fresh` refetch dropped no block or source on any tab (block and source counts per
  tab match the 09-04 build); the three failed stages were re-run serially and succeeded.
- **Origin and citizenship (2026-09-17, owner: "voting across sg-chinese / malay-chinese / mainland-china /
  malay / india; add citizenship + PR grants")**: two new fetchers. `society_origin` = Census 2000/2010/2020
  residents by place of birth × ethnic group (+ age × birthplace, 2020/2010; SingStat 17402/8536/8858/
  17401/8535 — labels drift by vintage, harmonised in the builder only). `society_citizenship` = NPTD
  Population in Brief via SingStat M810781/M810841: SCs and PRs granted 2012–2024 with age /
  region-of-origin (3 buckets only) / qualification profile, children by descent. Politics got "Where the
  electorate was born" (Chinese residents 77% SG-born / 14% Malaysia / 6% China; Indians 31% India-born;
  Malays 94% SG-born; adults 20+ by birthplace; 87,005 citizenships granted 2021–24 = 3.3% of 2025 electors);
  Population got "Citizenship and permanent residence granted" (22,766 SCs / 35,264 PRs in 2024; 266,648
  SCs since 2012 = 7.3% of citizens; 64% from SE Asia, 33% other Asia). Voting by birthplace is a named gap
  and — unlike ethnicity — cannot even be read ecologically: no area-level birthplace table exists.
- **Map voting overlays (2026-09-17)**: `build_politics.py` now also writes `web/data/_electoral.json`
  (per-division results + apportioned census mix for GE2025 and GE2020, party colours, metric list;
  underscore keeps it off the tab register). `web/map.js` gained a "Constituencies" select (winning
  party, PAP share, margin, turnout, electors, Chinese/Malay/Indian/HDB/65+/under-20 shares), a GE-year
  select that re-filters the boundary file and re-joins, a fill+label layer under `electoral-fill` /
  `electoral-lbl`, its own legend card, a click popup, and it eases the camera flat while a
  constituency measure is shown. Planning-area clicks defer to a coloured constituency under the cursor.
- Still open from the UI review: MAS policy-decision chart as a categorical timeline; merging the two
  Ministries rank blocks; per-tab default basis.

## China (2026-09-17, owner: "build similar thing for China — ethnicity, languages, other things; same host; country switch")
**Architecture — one pipeline, one shell, a country switch.** `pipeline/common.py` reads `SGNT_COUNTRY`
(default sg) and points RAW/GEO/WEB/STATE at `data/cn/raw`, `data/cn/geo`, `web/data/cn`, `state/cn`;
`./run_all.sh --country cn` runs `pipeline/cn/sources/*.py` then `pipeline/cn/build/*.py`. Shared code:
`pipeline/cn/cn_lib.py` (province register + `prov_key()`), `pipeline/cn/cn_build_lib.py` (World Bank
series access, NBS unit conversion 万人/亿元). Lane conventions in `docs/cn/CN_BRIEF.md` (read it before
touching China). Web: `app.js` has a `COUNTRIES` registry (data base path, currency symbol, map module,
tagline); tab lists for non-SG countries come from `data/<cc>/_tabs.json` written by that country's
`zz_build_home.py`; routes are `#cn/<tab>` (SG keeps `#<tab>`); the map module is imported dynamically per
country (`map.js` SG, `map_cn.js` CN); money is recognised by a currency token in the unit (S$, CN¥, US$,
¥, RMB, €, £ — never a bare $) and formatted with that token, so one renderer serves both currencies.
China money units in builders: `CN¥m` (亿元 × 100) so the basis engine's per-person / % of GDP maths holds.

**Sources — what is reachable from this network (probed 2026-09-17):** `data.stats.gov.cn` (NBS portal + API)
is a hard 403 (WAF UrlACL), browser or curl — do not retry. China Statistical Yearbook: HTML tables through
the 2014 edition, JPG images from 2015. Census 2020 tabulation: JPG only (legible; e.g. vol.1 table 2-1
national population by ethnic group). Census 2010: HTML tables (`html/A0106a.htm`, parse with pandas).
World Bank WDI works and republishes NBS series (labelled as republication). Province polygons: Alibaba
DataV GeoAtlas (not official — labelled on the map). Rule of thumb: official machine-readable first;
official images transcribed with the Read tool and reconciled (sums, shares) and flagged
`transcribed-from-image`; World Bank for macro time series; gaps named, never filled.

**Built (2026-09-17 evening):** `_basis.json` (CPI chained from WB inflation, pop, GDP → CN¥m; base 2025);
People (WB series + NBS communiqué 2018–2025 + provincial population/urban panels); Economy (WB + communiqué
table + GRP by province); Fiscal (WB revenue/tax %GDP, UNESCO/WHO/SIPRI spend estimates, communiqué general
public budget 2018–2025: 2025 deficit 5.1% of GDP on that definition; debt = gap); Ethnicity (2010 HTML
tables + 2020 transcribed grid 32×59, double-entry checked; 55 minorities, growth 2010→20, by province,
mixed households, 155 autonomous areas); Provinces (31 units × 22 years: 2000–2011 HTML, 2014–2023
transcribed; 16 map metrics); Map (`web/map_cn.js`, DataV polygons, choropleth + popup); Home + `_tabs.json`.
Languages (Putonghua 53.06% 2000 → 80.72% 2020, target 85% 2025; 2000 survey cuts; dialect areas; 56 groups'
languages/families/scripts from NEAC pages joined to 2020 populations as a labelled proxy for speakers).
Raw lanes: `cn_macro` (36 WDI series), `cn_communique` (8 years × 13 fields with quotes), `cn_provinces`,
`cn_ethnic_2010`, `cn_ethnic_2020`, `cn_autonomous_areas`, `cn_geo`, `cn_putonghua`, `cn_ethnic_languages`
`cn_literacy` (2010 tables 1-9 HTML + 2020 table 1-7 transcribed; communiqué rate 4.08% → 2.67% is on the whole-population
base, the tabulation's 15+ base gives 3.26% — both shown, never reconciled). Final state 2026-09-17: 8 China tabs, 87
sources, 41 named gaps, 18 map metrics; `./run_all.sh --country cn` rebuilds everything (fetchers are cache-idempotent;
the image transcriptions are stored in the raw files and are NOT re-read on refetch — re-running a transcription lane is
a deliberate act).
Gotchas: 2020 ethnic payload carries a derived "55 minorities" aggregate row — filter groups by the census's
`recognised_nationality` flag, never by name; yearbook 2013/2014 "HTML" pages are stubs around JPG/XLS, so the
last machine-readable edition is 2012; KPI captions longer than the tile width now drop below the value.

## Public deploy (2026-09-17)
Published as a section of the Trading Cockpit's public site: https://markets.digantdc.com/nation/ (China at
`#cn/<tab>`). Mechanism: `sp500-dashboard/build_public.sh` step 4 copies this project's `web/` (symlinks
dereferenced, backups and `_maptest*` dropped) into `web_public/nation/`, injects the no-index meta and adds a
🌏 nav link on the cockpit; `pipeline/public_assets/_headers` revalidates `/nation/*` at the edge. The first
publish was done by hand on the live snapshot because the cockpit was under a deploy hold (55 files uploaded,
103 already live — nothing held shipped); from now on any cockpit publish carries the current `web/` here, so
rebuild locally and the next cockpit deploy ships it. `web_public/` in this folder is a throwaway staging copy.

## China parity (2026-09-18, owner: "update China with the same metrics as Singapore")
China now carries the full Singapore tab family (23 entries): P&L, Balance Sheet, Ministries (spending by
function — no ministry table exists), Capex (investment + physical pipeline — no capital budget exists), Map 3D,
Politics (no elections: NPC/CPPCC composition, Party membership 2013–2025, State Council register), People,
Ethnicity, Languages, Health, Education, Income, Housing, Transport, Port & Air, Defence, PBOC & Money,
Economy, Resilience, Targets (14th/13th FYP + Government Work Reports vs communiqué outturns), Provinces, Peers.
Raw lanes added: `cn_communique` extended to 118 fields × 2018–2025 (every value with its quoted sentence;
`cn_build_lib.cq_series()` converts printed units), `cn_mof` (NPC budget reports + MOF year-end: 18 taxes,
10 functions, four budgets, central/local, 2010+2012–2025), `cn_debt` (limits/balances 2010–2026 + IMF
cross-check), `cn_money` (PBOC primary: M0–M2 2004+, loans/deposits 2000+, LPR fixings, benchmark rates,
reserves 2002+), `cn_external` (SAFE BoP 1950+, IIP, external debt), `cn_peers` (WB basket, SG peer_* shape),
`cn_macro2` (55 WDI social series), `cn_politics`, `cn_defence`, `cn_targets`. Builders live in
`pipeline/cn/build/`; `build_fiscal.py` is superseded and dropped from the manifest once pnl.json exists.
Shell: `?c=cn#tab` now routes like `#cn/tab`. Lessons: hash navigation reuses the page's JSON cache, so a tab
rebuilt while the page is open needs a reload before judging it; the PBOC and SAFE are primary reachable
sources (the brief's warning was wrong); MOF final-accounts and budget portals answer intermittently.
Gotcha fixed 2026-09-18: `cn_build_lib.align()` matched on the year only, blanking any monthly/daily axis — it now
matches the full period key when the label is longer than a year. `cn_money`'s 短期/中长期/消费/经营贷款 keys are the
HOUSEHOLD split (they sum exactly to 住户贷款), not system totals — any consumer must label them so.

## Refresh job and upstream blocks (2026-10-06)
- Refresh is now scheduled: a weekly launchd job (Saturday 10:30 local) runs `./run_refresh.sh` — SG, then CN, never
  `--fresh`, one retry pass for failed fetchers, a thin raw file (`pipeline/raw_guard.py`) is put back to its previous
  copy (any smaller shrink only earns a retry; cn_money lost three years of PBoC pages on 2026-10-06 and a 7-second retry
  healed it), status in `logs/refresh_last.json`, non-zero exit on any failure, skip or restore. Tests:
  `python3 -m pytest -q tests/test_run_refresh.py`. Until this date refresh was manual only (SPEC said "later a launchd
  job"; none was ever installed or retired).
- `--fresh` is a no-op: run_all.sh exports SGNT_TTL but no code reads it. The 24 h HTTP cache is the only throttle, so any
  run after a day re-fetches every endpoint.
- data.gov.sg (web + `api-production` hosts) now answers non-browser clients with a Cloudflare bot challenge (HTTP 403,
  `cf-mitigated: challenge`). 24 SG fetchers call that datastore API (`grep -lE 'dgs_datastore|datastore_retry|
  datastore_search' pipeline/sources/*.py`) and cannot refresh: P&L, balance, capex, ministries, defence, education,
  health, housing, income, transport, regions, resilience, targets and port/air tabs keep the 2026-09-16 raw pull for those
  series. The wrapper skips them and says so; nothing here gets past the challenge. The `api-open` download flow
  (initiate/poll-download, signed CSV) still answered on 2026-10-06; moving those fetchers onto it is the open fix.
- www.mnd.gov.sg and www.parliament.gov.sg sometimes answer with a firewall bot challenge (HTTP 202, empty body, a
  `...-waf-action: challenge` header). Until 2026-10-16 `common.fetch` took that 202 as success and cached the empty body, so
  politics_mps / politics_towncouncils reported "could not locate ..." (looked like a layout change; it was not) and the wrapper's
  retry pass read the same empty cache entry instead of asking again (REFRESH PARTIAL on 2026-10-10). Now `fetch` raises
  `BotChallenge` at once (no retry, nothing cached, the previous raw file stays), never caches an empty body and treats an empty
  cache file as a miss. Both pages answered normally on 2026-10-16 and the unchanged parsers read them: 107 MPs (5 designations
  renamed for the Ministry of Energy, Trade and Industry), 19 Town Councils (identical), 18 annual series (identical); fields and
  non-null counts match the 2026-09-16 raw. Tests: `python3 -m pytest -q tests/test_fetch_challenge.py`.
- World Bank indicator API gave 502s in bursts (some indicators failing for minutes, then answering): SG peer_* fail loudly,
  while CN cn_macro, cn_macro2 and cn_peers saved thin payloads and still reported ok (cn_macro 8 of 38 indicators). The IMF
  DataMapper answers 403 (Access Denied from its CDN) and bgt.mof.gov.cn answers 502 on some budget pages, so cn_debt
  silently lost its IMF and World Bank cross-check blocks and a few 2010 items. The wrapper's raw guard retries such
  fetchers and puts the previous raw copy back when they stay thin; cn_debt will keep being restored (and flagged) until
  its IMF block is carried forward or dropped.
- SingStat renamed row labels "Total Citizens > ..." to "Total Citizen > ..." in its 2026 release (identical values);
  `politics_lib.py` accepts both. After any refresh, a chart that silently loses a series or step is the symptom of
  label drift: compare block structure before and after.

## data.gov.sg through the download flow (2026-10-06, later the same day)
- The 24 SG fetchers that read data.gov.sg now take their datasets from the official download flow on the api-open host
  (initiate-download -> signed CSV; poll-download when no file URL comes back) through `pipeline/dgs_open.py`.
  `common.dgs_datastore()` and `dgs_poll_download()` delegate to it, so fetchers, the `datastore_retry` wrappers and the builders
  are unchanged; same dataset ids; rows come back in the datastore's shape (`_id` = row number, text values, None for an empty cell,
  SingStat-style wide tables in the datastore's alphabetical column order). Polite by construction: at most 3 requests a minute across
  all processes (state file in data/raw/_http), one 24 h cache per dataset (data/raw/_http/dgs_open), one back-off on the first HTTP 429,
  and a stop on a second 429 within 15 minutes (2 h cool-down) or on any bot challenge (12 h): never retried, never bypassed
  (`python3 pipeline/dgs_open.py status|blocked|reset`). The `datastore_retry` wrappers and the fetchers that used to swallow errors
  (society_coe, society_vehicles) re-raise that stop, so a stopped run leaves the previous raw file in place.
- `run_refresh.sh` no longer skips the 24: it skips them only while that client is in a cool-down (state file, no network); a stop in the
  middle of a pass is reported as skipped, not retried. Tests: `python3 -m pytest -q tests/test_dgs_open.py tests/test_run_refresh.py`.
- Equivalence (101 datasets; the 2026-09-16 datastore pages kept in the HTTP cache vs the files of 2026-10-06): 98 identical row for row, 3
  with newer data (COE bidding +5 rows; HDB resale 2017-now +1,569 rows and 5 recent-month rows gone; CAAS air traffic +1 month). On 6 tidy
  datasets the datastore's row order differed from the file's (tab values are equal on every overlapping period, so nothing reads order).
- Re-run 2026-10-06 05:10 (24 fetchers, 15 builders, all rc 0, no raw file thin): Housing now runs to 2026-10, Transport to 2026-09; every other
  tab is unchanged because upstream had nothing newer. A SingStat quirk found on the way (not data.gov.sg): in society_coe the row "Cars Above
  1600cc Or 97kW, Quota Premium, 2nd Bidding" is cut by SingStat's 5,000-cell response cap and loses 16 trailing points per new month; the
  Transport chart takes the longest of three premium series, so it is unaffected.
