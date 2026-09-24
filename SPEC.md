# Singapore Nation Tracker — SPEC (refined brief)
Created 2026-09-03. Serve: http://localhost:8800

## 1. Refined objective (rewrite of the original brief)
Build a locally-served analytical platform that reads the Republic of Singapore the way an
equity analyst reads a company — **P&L, balance sheet, segment reporting, capex plan, KPIs,
guidance vs delivery** — and joins that to the **political, geographic, military and social
machinery** that produces those numbers. Every figure must come from an official Singapore
government / statutory-board source, be stamped with its source + retrieval date, and carry
**20 years of history (FY2005 → current)** wherever the publisher provides it, sliced by
**region (planning area / town / constituency)** wherever the data is geographic.

The platform answers five questions:
1. **How does Singapore earn and spend?** (revenue → expenditure → surplus → reserves)
2. **Who decides and who is accountable?** (ministers, MPs, constituencies, statutory boards, town councils)
3. **What is being built, where, and by whom?** (development expenditure → MRT, port, land, housing, by region)
4. **What did the state promise, and did it deliver?** (published targets vs measured outcome)
5. **What is the state of the population and the economy underneath it?** (demography, income, debt, housing, jobs, money, trade)

## 2. Non-negotiable rules
- **Official sources only**: data.gov.sg, SingStat Table Builder, MOF/Singapore Budget, MAS,
  Parliament of Singapore, ELD, LTA, URA, HDB, MPA, CAAS/Changi, MINDEF, SPF, MOM, CPF, SLA/OneMap.
  Multilateral official (World Bank / IMF / UN) allowed **only** as a cross-check column, always labelled.
- **No paid or usage-billed feeds.** No scraping behind logins. Respect robots/ToS; cache aggressively.
- **Provenance or it doesn't ship**: every JSON payload carries `meta.sources[]` (name, url, retrieved).
  A number with no source URL is not rendered — it is shown as `—` with a "no official series" note.
- **Estimates are labelled.** Anything derived, interpolated or from a non-official source renders in
  italic with an ℹ️ marker and the derivation in the tooltip.
- **Local-first.** Nothing is published publicly. No personal data. No individual-level records.

## 3. Data-source register (authoritative list lives in SOURCES.md)
| Domain | Publisher | Access |
|---|---|---|
| Budget, revenue, expenditure, ministry allocations | MOF / Singapore Budget, data.gov.sg | CSV + datastore API |
| National accounts, CPI, population, income, households | SingStat Table Builder API | REST, no key |
| Money, FX, SGD NEER, SGS yields, bank lending, household balance sheet | MAS | API + published tables |
| Elections, constituencies, results 2006–2025 | ELD, data.gov.sg | CSV/GeoJSON |
| MPs, ministers, cabinet, parliament sittings | Parliament of SG, PMO | HTML (structured) |
| Planning areas, subzones, land use, building footprints | URA / SLA via data.gov.sg, OneMap | GeoJSON |
| MRT/LRT network, stations, rail expansion, roads, COE, vehicle population | LTA via data.gov.sg | GeoJSON + CSV |
| HDB resale, BTO supply, flat stock, town data | HDB via data.gov.sg | datastore API |
| Port throughput, vessel arrivals, bunkers | MPA | published stats |
| Air traffic, movements, cargo | CAAS / Changi Airport Group | published stats |
| Defence spend, force structure (public), NS | MINDEF, Budget Book, official releases | HTML/PDF |
| Crime, police, enforcement, courts | SPF Annual Crime Brief, SG Courts, MinLaw | HTML/PDF |
| Labour, wages, employment by industry | MOM | tables |
| Retirement, CPF balances and rates | CPF Board | tables |

## 4. Tab map (v1 = ship now, v2 = next wave)
| # | Tab | Content | Ver |
|---|---|---|---|
| 0 | **Home** | Verdict-first national scorecard: fiscal position, growth, jobs, prices, housing, currency; top-5 things that moved; staleness banner | v1 |
| 1 | **P&L** | Revenue by type (GST/CIT/PIT/stamp/motor/betting/NIRC…) → expenditure by ministry → primary balance → overall surplus. 20y. Common-size % of GDP and % of revenue. YoY bridge. | v1 |
| 2 | **Balance Sheet** | Government debt (SGS/SSGS/T-bill/SINGA), reserves proxies, NIRC, land sales to reserves, CPF liabilities, Temasek/GIC published returns | v1 |
| 3 | **Ministries** | Segment reporting: one card per ministry — budget, growth, operating vs development split, headcount, KPIs, targets vs achievement | v1 |
| 4 | **Capex / Development** | Development expenditure by ministry and project; pipeline: Tuas Port, Changi T5, MRT lines, Long Island, HDB BTO. Timeline + cost + status | v1 |
| 5 | **Map (2D/3D)** | 55 planning areas, 300+ subzones, land use, MRT network incl. under-construction, roads, 3D extruded built form; region → authority/town council/GRC/MP overlay; choropleth of any indicator | v1 |
| 6 | **Politics** | Cabinet, all MPs, GRC/SMC, election results 2006–2025 (vote share, margin, turnout), swing map, parliament composition, town councils | v1 |
| 7 | **Population** | By residency, age, sex, ethnicity, region; migration; dependency ratio; births/deaths/TFR; density by planning area | v1 |
| 8 | **Income & Households** | Income deciles, household income by type, Gini pre/post transfers, household balance sheet, household debt/asset, home ownership, employment by industry | v1 |
| 9 | **Housing** | HDB resale price index + by town/flat type/lease, BTO launches and supply, private residential index, rents, vacancy, land sales (GLS) | v1 |
| 10 | **Transport & Cars** | COE quota + premiums by category (20y), vehicle population by type, road length, MRT/bus ridership, rail reliability (MKBF) | v1 |
| 11 | **Port & Aviation** | Container throughput, vessel arrival tonnage, bunker sales, cargo; Changi passengers, movements, airfreight; global rank | v1 |
| 12 | **Defence & Security** | MINDEF budget 20y (% GDP, % budget), force structure from public sources, NS intake, SAF/RSN/RSAF assets, crime rates, SPF/SCDF strength | v1 |
| 13 | **MAS & Money** | SGD NEER policy band, exchange rates, SGS yield curve, MAS bills, money supply, bank lending by sector, NPLs, household debt service, CPF rates | v1 |
| 14 | **Economy** | GDP by sector, productivity, external trade by partner/product, CPI basket, unemployment, business formation | v1 |
| 15 | **Targets vs Achievement** | Every published national target with its measured outcome: Green Plan 2030, Smart Nation, Population White Paper 2030, MRT 360km, waste, solar, EV, healthcare, PMET wages | v1 |
| 16 | **Regions** | Every indicator sliced to planning area / town: population, income, housing price, transport access, MP, town council, crime, amenities | v1 |
| 17 | Sovereign Comparables | Singapore vs peer city-states/AAA sovereigns on the same P&L/BS lines | v2 |
| 18 | Legislation & Courts | Bills passed, acts amended, court statistics, enforcement | v2 |
| 19 | Environment & Utilities | Emissions, energy mix, water, waste, solar deployment | v2 |

## 5. Additions beyond the original brief (assessed as high value)
- **Fiscal bridge chart**: why the surplus changed YoY, decomposed into tax, NIRC, and spend.
- **NIRC dependency gauge** — the share of the budget funded by investment income, the single
  biggest structural fact about SG public finance and absent from most trackers.
- **Guidance-vs-delivery scoring** — the "targets vs achievement" tab scored like earnings: beat / met / missed.
- **Election swing map** joined to housing and income by constituency — political economy, not just results.
- **Land lease register angle** (incl. golf-course leases, an explicit ask): no official price series
  for club memberships exists, so track the *lease expiry / land-return* pipeline, which is official.
- **Statutory board map**: which board owns which function and its budget/asset base.
- **Data staleness engine** copied from the markets platform: every tab aged against the newest data held.

## 6. Architecture (learned from sp500-dashboard / markets.digantdc.com)
- `pipeline/sources/*.py` — one fetcher per publisher → `data/raw/<slug>.json` (raw, cached, dated)
- `pipeline/build/*.py`  — transforms raw → **small** `web/data/<tab>.json` (pre-aggregated; browser does no heavy lifting)
- `web/` — static: `index.html` + `app.js` (tab router) + per-tab modules + `styles.css`; MapLibre GL + deck.gl for 2D/3D
- `run_all.sh` — orchestrated, **per-stage checkpointed**, resumable, `--only <stage>`
- `state/checkpoint.json` — stage → last success + row counts, so any fresh session resumes cheaply
- `serve.sh` — static server on **:8800**; later a launchd job for scheduled refresh
- Cache-buster `?v=` on every asset (a known trap on the markets platform)

## 7. JSON envelope contract (every file in web/data/)
```json
{ "meta": { "tab": "pnl", "generated": "2026-09-03T12:00:00+08:00",
             "coverage": {"start":"FY2005","end":"FY2026"},
             "sources": [{"name":"MOF Budget","url":"https://...","retrieved":"2026-09-03"}],
             "notes": ["..."] },
  "series": { "<key>": [{"t":"2005","v":123.4}, ...] },
  "tables": { "<key>": {"cols":[...], "rows":[[...]]} },
  "kpis":   [{"label":"Overall surplus","value":6.4,"unit":"S$b","asof":"FY2026","delta":1.2,"source_idx":0}] }
```

## 8. Definition of done (v1)
- Home + 16 tabs render with real, sourced data; no placeholder numbers anywhere.
- 20-year history present on every series where the publisher has it; gaps explicitly shown.
- Map renders planning areas in 2D and extruded 3D, with MRT network and a working choropleth join.
- `run_all.sh` completes from cold, resumable, and logs a per-source freshness table.
- `SOURCES.md` lists every endpoint actually used, with licence and cadence.
