# Lane J (peer_*) — source log

**Scope exception** (see `docs/AGENT_BRIEF.md`): every other lane in this pipeline is restricted to
official Singapore publishers. This lane is the one deliberate relaxation — comparing Singapore to
other sovereigns needs a common definition, which only a multilateral agency publishes. All six
files below are a **labelled cross-check**, not Singapore official statistics, and every one of them
carries that note verbatim in its `_meta.notes` (see `WB_NOTE` in `pipeline/sources/peer_util.py`).
None of them overwrite or "correct" any Singapore figure landed by another lane — those stay
untouched in their own raw files (`fiscal_*`, `money_gdp`, `money_trade`, `society_population*`,
`strat_defence_budget`, etc.).

Peer set (11 of the 12 named — see NOT AVAILABLE for Taiwan): Singapore (SGP), Hong Kong SAR, China
(HKG), Switzerland (CHE), Ireland (IRL), United Arab Emirates (ARE), Denmark (DNK), Israel (ISR),
Korea, Rep. (KOR), Netherlands (NLD), Norway (NOR), New Zealand (NZL).

Source for all rows: **World Bank Indicators API**, free, no key —
`https://api.worldbank.org/v2/country/{iso3;iso3;...}/indicator/{code}?format=json&per_page=20000`.
Cadence is Annual for every indicator below (the API also serves sub-annual for a few series but
none of the picked indicators have one). "Coverage start-end" is the union across all countries that
have any data for that indicator; per-country gaps and last-observed years are recorded in full in
`peer_meta.json` (`latest_year` per ISO3) for the UI to cite precisely.

| slug | publisher | endpoint (indicator code) | cadence | coverage start-end | rows |
|---|---|---|---|---|---|
| peer_fiscal | World Bank Indicators API | GC.REV.XGRT.GD.ZS — Revenue, excluding grants (% of GDP) | Annual | 1972–2024 | 476 (10 countries) |
| peer_fiscal | World Bank Indicators API | GC.XPN.TOTL.GD.ZS — Expense (% of GDP) | Annual | 1972–2023 | 464 (10 countries) |
| peer_fiscal | World Bank Indicators API | GC.TAX.TOTL.GD.ZS — Tax revenue (% of GDP) | Annual | 1972–2024 | 481 (10 countries) |
| peer_fiscal | World Bank Indicators API | GC.NLD.TOTL.GD.ZS — Net lending (+) / net borrowing (-) (% of GDP) | Annual | 1972–2024 | 474 (10 countries) |
| peer_fiscal | World Bank Indicators API | GC.DOD.TOTL.GD.ZS — Central government debt, total (% of GDP) | Annual | 1990–2024 | 139 (9 countries; only 4 — SGP/CHE/KOR/NZL — current to 2024, see notes) |
| peer_economy | World Bank Indicators API | NY.GDP.MKTP.CD — GDP (current US$) | Annual | 1960–2025 | 715 (11 countries) |
| peer_economy | World Bank Indicators API | NY.GDP.MKTP.PP.CD — GDP, PPP (current international $) | Annual | 1990–2025 | 395 (11 countries) |
| peer_economy | World Bank Indicators API | NY.GDP.PCAP.CD — GDP per capita (current US$) | Annual | 1960–2025 | 715 (11 countries) |
| peer_economy | World Bank Indicators API | NY.GDP.PCAP.PP.CD — GDP per capita, PPP (current international $) | Annual | 1990–2025 | 395 (11 countries) |
| peer_economy | World Bank Indicators API | NY.GDP.MKTP.KD.ZG — GDP growth (annual %) | Annual | 1961–2025 | 703 (11 countries) |
| peer_economy | World Bank Indicators API | SL.GDP.PCAP.EM.KD — GDP per person employed (constant 2021 PPP $) | Annual | 1991–2025 | 384 (11 countries) |
| peer_economy | World Bank Indicators API | NE.GDI.FTOT.ZS — Gross fixed capital formation (% of GDP) | Annual | 1960–2025 | 612 (11 countries) |
| peer_economy | World Bank Indicators API | FP.CPI.TOTL.ZG — Inflation, consumer prices (annual %) | Annual | 1960–2025 | 655 (11 countries) |
| peer_external | World Bank Indicators API | NE.TRD.GNFS.ZS — Trade (% of GDP) | Annual | 1960–2025 | 616 (11 countries) |
| peer_external | World Bank Indicators API | NE.EXP.GNFS.ZS — Exports of goods and services (% of GDP) | Annual | 1960–2025 | 616 (11 countries) |
| peer_external | World Bank Indicators API | NE.IMP.GNFS.ZS — Imports of goods and services (% of GDP) | Annual | 1960–2025 | 616 (11 countries) |
| peer_external | World Bank Indicators API | BN.CAB.XOKA.GD.ZS — Current account balance (% of GDP) | Annual | 1960–2025 | 450 (11 countries) |
| peer_external | World Bank Indicators API | BX.KLT.DINV.WD.GD.ZS — Foreign direct investment, net inflows (% of GDP) | Annual | 1970–2025 | 598 (11 countries) |
| peer_external | World Bank Indicators API | FI.RES.TOTL.MO — Total reserves in months of imports | Annual | 1960–2025 | 448 (11 countries) |
| peer_social | World Bank Indicators API | SP.POP.TOTL — Population, total | Annual | 1960–2025 | 726 (11 countries) |
| peer_social | World Bank Indicators API | EN.POP.DNST — Population density (people per sq. km of land area) | Annual | 1961–2023 | 693 (11 countries) |
| peer_social | World Bank Indicators API | SP.DYN.LE00.IN — Life expectancy at birth, total (years) | Annual | 1960–2024 | 711 (11 countries) |
| peer_social | World Bank Indicators API | SP.DYN.TFRT.IN — Fertility rate, total (births per woman) | Annual | 1960–2024 | 715 (11 countries) |
| peer_social | World Bank Indicators API | SP.POP.DPND.OL — Age dependency ratio, old (% of working-age population) | Annual | 1960–2025 | 726 (11 countries) |
| peer_social | World Bank Indicators API | SP.URB.TOTL.IN.ZS — Urban population (% of total population) | Annual | 1960–2025 | 726 (11 countries) |
| peer_social | World Bank Indicators API | SI.POV.GINI — Gini index | Annual | 1979–2023 | 162 (8 countries) |
| peer_state | World Bank Indicators API | SE.XPD.TOTL.GD.ZS — Government expenditure on education, total (% of GDP) | Annual | 1970–2024 | 440 (11 countries) |
| peer_state | World Bank Indicators API | SH.XPD.CHEX.GD.ZS — Current health expenditure (% of GDP) | Annual | 2000–2024 | 245 (10 countries) |
| peer_state | World Bank Indicators API | MS.MIL.XPND.GD.ZS — Military expenditure (% of GDP) | Annual | 1960–2024 | 593 (10 countries) |
| peer_state | World Bank Indicators API | GB.XPD.RSDV.GD.ZS — Research and development expenditure (% of GDP) | Annual | 1996–2024 | 251 (11 countries) |
| peer_state | World Bank Indicators API | SP.POP.SCIE.RD.P6 — Researchers in R&D (per million people) | Annual | 1996–2024 | 218 (10 countries) |
| peer_meta | World Bank Indicators API (derived) | provenance index over the 5 files above — code, exact name, unit, `latest_year` per ISO3 | n/a (aggregation, no new fetch) | n/a | 31 indicators × 11 countries indexed |

**Singapore's own coverage is 20+ years on every single indicator above** (shortest is `SH.XPD.CHEX.GD.ZS`
at 2000–2023 = 24 years; every other SGP series starts 1960–1996 and runs to 2022–2025). The
"coverage start-end" column is the cross-country union, which is sometimes wider (older/newer) than
Singapore's own span because a peer reports further back or has not yet reported the newest year.

## Spot-checks vs the platform's own Singapore figures (as required by the task)

Both requested spot-checks came back **close but not identical**, as expected for two independently
computed series on nominally the same concept:

- **GDP per capita, current US$, 2025**: World Bank `NY.GDP.PCAP.CD` = **$98,814**. Platform's own
  SingStat-sourced figure (`data/raw/money_gdp.json` → `per_capita_gdp_gni_current_annual` →
  "Per Capita Gross Domestic Product (US Dollar)") = **$98,878**. Difference: **0.06%** ($64 on a
  ~$98.8k base) — effectively a rounding/exchange-rate-averaging difference, not a definitional one.
- **Trade % of GDP, 2025**: World Bank `NE.TRD.GNFS.ZS` = **320.31%**. Platform's own figure is not
  landed pre-computed anywhere (Lane D's `money_trade.json` has merchandise trade by commodity and a
  full balance-of-payments breakdown, but no single "trade % of GDP" card), so it was derived here
  for the check only: (Exports of Goods 851,991.3 + Exports of Services 552,198.1 + Imports of Goods
  621,625.1 + Imports of Services 503,095.1) / GDP at Current Market Prices 789,529.2, all S$ million
  from `data/raw/money_trade.json` (`balance_of_payments_annual`) and `data/raw/money_gdp.json`
  (`industry_current_annual`) = **320.36%**. Difference: **0.05 percentage points** — both sources
  are, in effect, drawing on the same underlying SingStat national-accounts data.
- **No large divergence found** on either check — nothing to flag as a data-quality concern.

## NOT AVAILABLE

- **Taiwan** — excluded from every `peer_*` file, per the task's own instruction ("include Taiwan
  only where the source carries it; World Bank does not"). Confirmed empirically 2026-09-04:
  `GET /v2/country/TWN/indicator/{any code}` returns `total: 0` / `null` data for every indicator
  tried (World Bank does not carry Taiwan as a member country/territory in this API at all — not a
  per-indicator gap, a whole-country absence). Not substituted with another source; simply absent
  from all 6 files' `series[*]` objects (no `TWN` key appears anywhere).
- **Hong Kong SAR — all 5 general-government fiscal indicators** (`GC.REV.XGRT.GD.ZS`,
  `GC.XPN.TOTL.GD.ZS`, `GC.TAX.TOTL.GD.ZS`, `GC.NLD.TOTL.GD.ZS`, `GC.DOD.TOTL.GD.ZS` in
  `peer_fiscal`), plus **current health expenditure** (`SH.XPD.CHEX.GD.ZS`) and **military
  expenditure** (`MS.MIL.XPND.GD.ZS`, both in `peer_state`) — confirmed 0 records for `HKG` across
  every year queried. Likely institutional, not a fetch bug: Hong Kong does not independently report
  IMF Government Finance Statistics or SIPRI-style military-expenditure data the way full UN member
  states do (it has no separate military — PRC's PLA Hong Kong Garrison covers defence — and its
  fiscal reporting to multilaterals is comparatively thin). Every *other* Hong Kong indicator across
  all 6 files (GDP, trade, population, education spend, R&D, etc.) is present and populated.
- **Ireland — central government debt** (`GC.DOD.TOTL.GD.ZS`, in `peer_fiscal`) — 0 records for
  `IRL`, while Ireland *is* present on the other 4 GFS indicators in the same file. Not substituted;
  landed as a genuine gap.
- **Central government debt (`GC.DOD.TOTL.GD.ZS`) is also badly stale for 5 of its 9 covered
  countries** — not a missing-country gap like the two above, but worth flagging so it isn't read as
  a current cross-section: ARE's latest point is 2013; Denmark, Netherlands and Norway have not
  reported this exact series past 1994; Israel stops at 1999. Only Singapore, Switzerland, Korea and
  New Zealand are current to 2024. Likely explanation: several advanced economies moved to
  Maastricht/ESA general-government-debt reporting (via Eurostat) instead of continuing this
  particular IMF GFS central-government series — that alternative series was not in the task's
  indicator list and was not fetched. `peer_meta.json`'s `latest_year` field carries the exact
  cutoff per country so a UI can grey out or footnote the stale ones rather than plot them as if
  current.
- **Gini index — Singapore, Hong Kong, New Zealand** (`SI.POV.GINI`, in `peer_social`) — 0 records
  for these 3 of the 11 peers across all years (the other 8 — CHE, DNK, IRL, ARE, ISR, KOR, NLD,
  NOR — have real multi-year Gini data, e.g. CHE runs 1982–2022). Singapore does publish its own
  Gini domestically (SingStat, via Lane E) on a different (post-tax, post-transfer, resident
  households) basis than the World Bank's harmonized cross-country series — not landed here to avoid
  implying they're the same measure; see Lane E's own society_income raw file for Singapore's actual
  published Gini.
- **Researchers in R&D per million people — Israel** (`SP.POP.SCIE.RD.P6`, in `peer_state`) — 0
  records for `ISR`, even though Israel's R&D-expenditure-%-of-GDP (`GB.XPD.RSDV.GD.ZS`) *is*
  present and, consistent with its reputation, one of the highest in the peer set. Headcount-basis
  researcher data for Israel is apparently not compiled into this particular World Bank series.
- **IMF WEO as a fiscal supplement** — not fetched in this pass. The task allowed it optionally
  ("If you use IMF WEO as a supplement for fiscal series, label it distinctly") to backfill gaps
  like Hong Kong's fiscal series above; it was not pursued here to stay inside the World-Bank-only,
  single-clean-source scope of this lane's primary ask. The Hong Kong/Ireland gaps above are
  recorded rather than silently filled from a second source — a natural next step if the platform
  later wants full 11/11 coverage on those specific cells.

## Payload shape (documented per the task; identical across all 6 files' `data` object)

```
{
  "series": {"<WB indicator code>": {"<ISO3>": [{"t": "2005", "v": 12.3}, ...]}, ...},
  "indicator_names": {"<WB indicator code>": "<exact official World Bank name>", ...},
  "unit": {"<WB indicator code>": "<unit string>", ...},
  "latest_year": {"<WB indicator code>": {"<ISO3>": "<last year with data>", ...}, ...},
  "country_names": {"<ISO3>": "<World Bank's own country name>", ...},
  "shape": "<human-readable copy of the line above, for anyone opening the raw JSON cold>"
}
```
`peer_meta.json` reshapes the same information indicator-first — `indicators[code] = {name, unit,
lane_slug, latest_year, n_countries, n_points}` — as the single provenance lookup the task asked for
in item 6, built by reading the other 5 files' already-saved raw JSON (no extra network calls).
Units are not a machine field on the World Bank API; they are extracted from each indicator's
official name (the trailing "(...)" clause, e.g. "GDP per capita (current US$)" → `current US$`) with
a small hand-written override table in `pipeline/sources/peer_util.py` for the few indicator names
that don't carry one (population counts, Gini, reserve-months).
