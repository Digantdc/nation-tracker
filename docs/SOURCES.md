# SOURCES — master index

Every dataset behind the Singapore Nation Tracker, by lane. Each lane file lists the
exact endpoint, cadence, coverage and row count, plus a **NOT AVAILABLE** section naming what
no official Singapore publisher provides.

| Lane | File | Domain |
|---|---|---|
| A | [SOURCES_FISCAL.md](SOURCES_FISCAL.md) | Budget, revenue, expenditure, debt, reserves, GDP |
| B | [SOURCES_POLITICS.md](SOURCES_POLITICS.md) | Elections, MPs, Cabinet, town councils, statutory boards, crime |
| C | [SOURCES_GEO.md](SOURCES_GEO.md) | Planning areas, subzones, rail, roads, electoral boundaries, buildings, land use |
| D | [SOURCES_D.md](SOURCES_D.md) | FX, rates, banking, household balance sheet, GDP, prices, labour, trade |
| E | [SOURCES_E.md](SOURCES_E.md) | Population, income, households, employment, housing, COE, vehicles |
| F | [SOURCES_F.md](SOURCES_F.md) | Port, aviation, defence, security, national targets, energy |
| W | [SOURCES_WORLD.md](SOURCES_WORLD.md) | The 30-country pages: World Bank, TradingView, public yardsticks |

## Named gaps
The Home tab renders every `NOT AVAILABLE` entry from these files as a table. A gap listed there
means an official Singapore publisher does not produce the series — not that it was not looked for.

- **SGD NEER (Nominal Effective Exchange Rate) numeric index** — MAS does not publish the exact
- **MAS monetary policy stance decisions** (dated tightening/neutral/easing + slope/width/centre
- **3-month SGS Treasury Bill yield** and **30-year SGS bond yield** — SingStat's interest-rate
- **MAS Bills yield** — not found on SingStat (searched "treasury bills", "government securities",
- **Legacy SIBOR / SOR** and **prime / bank lending rate** — not found on SingStat despite
- **Non-Performing Loan ratio, 2020-present** — SingStat's Financial Soundness Indicators table
- **CPF interest rates, full 20y history by account** — cpf.gov.sg serves only the *current*
- **Total CPF members' balances ($ amount, dedicated series)** — not found on SingStat or MAS
- **Single "all-occupations" headline median gross monthly income** — SingStat only has median
- **Bank lending by industry / commercial banks assets & liabilities, pre-2021** — SingStat's
- **Mean income (quarterly, all residents)** — SingStat's M184101 only starts 2021-Q2; no earlier
- `pipeline/common.py` gained two additive helpers while building this lane (used by all money_*
- `pipeline/common.py` also picked up an unrelated fix from a concurrent session (DGS_V2's
- **Golf course membership prices** — expected: private commercial pricing, not government data.
- **Official land-lease register / count of golf courses, or specific lease-expiry/non-renewal
- **Private / country club count** — no official enumerated list found. Checked SingStat and
- **HDB "average waiting time" (BTO launch → key collection)** — not published as structured data
- **Net migration** — no official SingStat/data.gov.sg series (0 hits for "net migration",
- **Average household size** — no dedicated series (0 hits). `society_households.
- **Car ownership rate per household** — no dedicated series. `society_lifestyle.
- **Foreign workforce by pass type, 2023-2025** — MOM's data.gov.sg datasets for this stop at
- **Household income by dwelling type, 2023 HES cycle** — only the 2017/18 cycle's by-dwelling-
- **Government Land Sales — Confirmed List / Reserve List programme status** (as opposed to actual
- **Population density per planning area** — needs Lane C's (`geo_*`) Master Plan planning-area
- **Population/dwelling-type-by-area, 2010 & 2000 vintages** — `dwelling_type_by_area` only has
- `pipeline/society_lib.py` (new, this lane) holds `singstat_snapshot_flatten`,
- Every `_derived`/`derived` payload key is a computed ratio, sum, or residual built from two or
- `society_hdb_resale.py` fetches five vintage-stitched resale-transaction resources spanning
- **GIC and Temasek annualised returns / net portfolio value, by year.** Checked: SingStat
- **Government debt as % of GDP**, as a single ready-made published ratio. Checked: SingStat
- **Government expenditure "by ministry" as a literal Head-of-Expenditure table** matching MOF's
- Tuas Port total committed/projected investment amount (SGD): checked MPA media-centre press releases and factsheets (mpa.gov.sg/media-centre, "strengthening-singapore's-competitiveness" and "charting-singapore-forward" factsheets), MPA's "Port of the Future" page, Minister Iswaran's Phase-1-completion speech (2021-11-30, which states only "~$1 billion in cost SAVINGS for Phase 1", not a total project cost), four MOT Committee of Supply transport-debate speeches (2018, 2023, 2025, 2026), and PSA International's own 2019-10-04 press release. None of these official sources states a total SGD investment figure. A "~S$20 billion" figure circulates widely, but only in secondary trade press (Container News, gcaptain, ship-technology.com, dredgewire) which are not admissible under the Lane F hard rules (official MPA/PSA/SG-government sources only, no secondhand news coverage) -- so it is omitted rather than reported as fact.
- Tuas Port Phase 3 and Phase 4 berth counts and TEU capacity targets: checked the same MPA factsheets and "Port of the Future" page -- MPA states Phase 3 planning has "commenced" with reclamation targeted for completion "mid-2030s" but publishes no berth/TEU figures yet; Phase 4 is acknowledged only as part of the stated "four phases" total, with no phase-specific detail published anywhere found.
- Singapore's world ranking for container port and bunkering as an explicit numbered "rank" series: MPA does not publish a numeric rank time series (checked mpa.gov.sg/who-we-are/newsroom-resources/research-and-statistics and the SRS/port-statistics pages). What MPA does publish, and what is recorded in strat_port's world_ranking facts instead, are dated qualitative claims from its own media releases: "world's leading container port" (per DNV-Menon report, cited in MPA's 2026-01-13 release) and "world's largest bunkering port" (MPA's 2025-07-11 release, citing 2024 volume).
| slug | publisher | endpoint URL | cadence | coverage start-end | rows |
| strat_aviation_annual | SingStat Table Builder (M650601), data sourced from CAAS | https://tablebuilder.singstat.gov.sg/table/TS/M650601 | Annual | 1976-2025 for aircraft arrivals/passengers/mail; air cargo tonnage from 1989; aircraft total & departures from 1991 | 581 data points across 13 series |
| strat_aviation_monthly | Civil Aviation Authority of Singapore (CAAS), via data.gov.sg | https://data.gov.sg/datasets/d_744e62bfb1c524508bce0a64a2488243/view | Monthly | 2015-01 to 2026-07 | 139 months x 13 fields |
| strat_aviation_monthly_long | SingStat Table Builder (M650031), data sourced from CAAS | https://tablebuilder.singstat.gov.sg/table/TS/M650031 | Monthly | 1980-01 to 2026-07 for aircraft/passengers/mail; air cargo tonnage from 2000-01 | 5,429 data points across 11 series |
| strat_aviation_network | Changi Airport Group (CAG) — press release | https://www.changiairport.com/en/corporate/our-media-hub/newsroom/press-releases.2024-year-in-review.2025.all.html | Annual (year-in-review press release) | Point-in-time as of Jan 2025, reviewing FY2024 | 1 snapshot record |
| strat_aviation_network | Changi Airport Group (CAG) — press release | https://www.changiairport.com/en/corporate/our-media-hub/newsroom/press-releases.2025-operating-indicators.2026.all.html | Annual (year-in-review press release) | Point-in-time as of Jan 2026, reviewing FY2025 | 1 snapshot record |
| strat_aviation_t5 | Changi Airport Group (CAG) — Terminal 5 project page | https://www.changiairport.com/en/corporate/about-us/future-developments/terminal-5.html | Static project page (live-fetched + regex-extracted) | Current as of fetch, 2026-09-03 | 1 fact record (capacity/site/phasing) |
| strat_aviation_t5 | Ministry of Transport (MOT) — parliamentary written reply | https://www.mot.gov.sg/news-resources/newsroom/update-on-development-plans-for-changi-airport-terminal-5/ | Parliamentary reply, dated 14 Oct 2025 | Point-in-time as of fetch, 2026-09-03 | 1 fact record (timeline/connectivity) |
- Official single "total Terminal 5 project cost" figure: checked CAG's own T5 project page, the MOT parliamentary written reply (14 Oct 2025), and searched caas.gov.sg newsroom for a CADF/T5 cost release (the specific URLs found by search had been restructured and now 404 live). No CAG/CAAS/MOT/MOF source states one figure for "T5 costs $X". The closest official proxy — the Changi Airport Development Fund's cumulative top-ups (S$3b in 2015, +S$1b in 2016, +S$2b in 2023, +S$5b in 2025 = S$11b since 2015) — is recorded in strat_aviation_t5.json, but that fund covers Changi's broader air-hub development, not T5 alone, and is flagged there as sourced from search-indexed text of the FY2025 Budget Statement rather than a live fetch, because that exact page (singaporebudget.gov.sg/.../c-advancing-our-growth-frontier) has since been superseded by the Budget 2026 site and now 404s (confirmed via direct fetch and live browser render). Media estimates of "~S$10 billion" circulate widely but were excluded as non-official.
- Continuous multi-year "number of airlines served" / "number of destinations served" time series: Changi Airport Group does not appear to publish this as a table or downloadable file. changiairport.com's traffic-statistics.html page (the main CSV/table-style stats page) covers only passenger/airfreight/aircraft movement counts and carries no airline or destination counts at all. The only official numbers found are point-in-time mentions inside CAG's annual "year-in-review" press releases (captured for Jan 2025 and Jan 2026 in strat_aviation_network). Older years (pre-2024) likely have equivalent press releases or annual-report PDF mentions (a WebSearch snippet suggested FY2021/22 "~80 airlines/120+ cities" and FY2022/23 "102 airlines/145 cities" from CAG Annual Report PDFs), but these were not independently verified via a live fetch this session and were deliberately left out rather than recorded on secondhand-search-synthesis confidence alone — a genuine gap, not an invented fill.
- SingStat keyword coverage per the task's suggested probes: singstat_search("air transport") returned no aviation tables (only unrelated balance-of-payments/labour series); singstat_search("aircraft movements") returned zero results. The correct tables (M650601 annual, M650031 monthly) were found instead via singstat_search("air cargo"). Recorded here so a re-run doesn't re-waste calls on the first two keywords.
- CAAS annual-report PDFs (e.g. caas.gov.sg "CAAS Annual Report FY23-24") were located via search and likely contain narrative confirmation of the same figures, but were deliberately not scraped — no PDF library is installed in this environment, and SingStat's M650601/M650031 already provide the same underlying CAAS-sourced traffic numbers in clean JSON, satisfying the "avoid PDF-scraping if a CSV/XLSX/JSON alternative exists" guidance.
| slug | publisher | endpoint URL | cadence | coverage start-end | rows |
| strat_defence_budget | Ministry of Finance (MOF), via data.gov.sg | https://data.gov.sg/datasets/d_00f95040967791729d51bd7cd6af2355/view (Government Total Expenditure, by ministry) | annual | FY1997-FY2026 | 1200 (60 Defence rows used) |
| strat_defence_budget | Ministry of Finance (MOF), via data.gov.sg | https://data.gov.sg/datasets/d_6a804a6860b5c51af08df679a71bc190/view (Government Expenditure by Type, whole-of-government) | annual | FY1997-FY2026 | 240 (used as %-of-total-expenditure denominator) |
| strat_defence_budget | MINDEF | https://www.mindef.gov.sg/news-and-events/latest-releases/04mar25_speech3/ (Committee of Supply 2025 speech) | annual (COS) | FY2025 | 1 (direct-quote cross-check: S$23.4b / "within 3% of GDP" decade range) |
| strat_defence_budget | MINDEF | https://www.mindef.gov.sg/news-and-events/latest-releases/27feb26-speech2/ (Committee of Supply 2026 speech) | annual (COS) | FY2026 | 1 (direct-quote cross-check) |
| strat_defence_budget | MINDEF | https://www.mindef.gov.sg/defence-matters/mindef-policies/defence-spending/ (Defence Spending policy statement) | static/policy page | n/a | 1 (qualitative: no fixed %GDP/%budget cap is published) |
| strat_defence_manpower | MINDEF / Parliament of Singapore | https://www.mindef.gov.sg/news-and-events/latest-releases/12feb26-pq/ (Written PQ reply: 10-year NS enlistment breakdown) | ad hoc (Parliamentary reply) | 2016-2025 (5-yr averages) | 6 figures (SAF/SPF/SCDF x 2 periods) + 1 completion-rate stat |
| strat_defence_manpower | MINDEF | https://www.mindef.gov.sg/news-and-events/latest-releases/2011mar14-forum-letter-076/ (Response to ST Forum Letters on NS enlistment) | ad hoc (public statement) | 2011 | 1 figure |
| strat_defence_orbat | MINDEF | https://www.mindef.gov.sg/news-and-events/latest-releases/ (Army fact sheets, news releases, commissioning speeches -- ~10 distinct pages, see source_url/source_urls per row in data/raw/strat_defence_orbat.json) | ad hoc (event-driven) | 2008-2019 (Army platform events) | 8 platform/formation entries |
| strat_defence_orbat | MINDEF | https://www.mindef.gov.sg/news-and-events/latest-releases/ (RSN fact sheets, news releases, PQ replies -- ~15 distinct pages) | ad hoc (event-driven) | 2007-2026 (RSN platform events) | 6 platform entries |
| strat_defence_orbat | MINDEF | https://www.mindef.gov.sg/news-and-events/latest-releases/ (RSAF fact sheets, news releases, PQ replies -- ~20 distinct pages) | ad hoc (event-driven) | 1998-2026 (RSAF platform events) | 12 platform entries |
| strat_defence_orbat | Singapore Army (MINDEF) | https://www.army.gov.sg/our-forces/formations (redirected from mindef.gov.sg/army/our-forces/formations; stamped "A Singapore Government Agency Website") | static, last updated 2025-09-04 | n/a | 16 formations |
- A fixed %GDP or %total-government-expenditure ceiling/cap: not published. MINDEF's Defence Spending policy page states only a 3-4%/year nominal budget-growth trajectory and "MINDEF asks for only what is needed each year" -- the ~2.4-4.4% GDP / ~15-32% of total-expenditure range in the data is an observed historical outcome, not a stated policy target.
- SAF Regular (full-time career) total strength, any year: not available. Only an indirect ratio was found (PQ reply, Min Ng Eng Hen, 9 May 2022: "more than 1,600 uniformed servicewomen... about 8% of our Regulars") -- a ratio, not a headcount; deliberately not back-solved into an implied total.
