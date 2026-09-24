# Lane A (fiscal_) — source log

| slug | publisher | endpoint URL | cadence | coverage start-end | rows |
|---|---|---|---|---|---|
| fiscal_revenue | Ministry of Finance (MOF), via data.gov.sg | https://data.gov.sg/datasets/d_d6cd701a67607ac9d4f3d469d8c815e5/view | Annual | FY1997–FY2026 | 434 (flat, 16 components) |
| fiscal_revenue | SingStat Table Builder / Accountant-General's Dept | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130571 | Annual | FY1997–FY2026 | 29 series (nested hierarchy) |
| fiscal_expenditure | Ministry of Finance (MOF), via data.gov.sg | https://data.gov.sg/datasets/d_00f95040967791729d51bd7cd6af2355/view | Annual | FY1997–FY2026 | 1200 (flat, 17 ministries × Operating/Development) |
| fiscal_expenditure | Ministry of Finance (MOF), via data.gov.sg | https://data.gov.sg/datasets/d_6a804a6860b5c51af08df679a71bc190/view | Annual | FY1997–FY2026 | 240 (flat, economic classification) |
| fiscal_expenditure | SingStat Table Builder / Accountant-General's Dept | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130581 | Annual | FY1997–FY2026 | 25 series (Operating, nested hierarchy) |
| fiscal_expenditure | SingStat Table Builder / Accountant-General's Dept | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130591 | Annual | FY1997–FY2026 | 25 series (Development, nested hierarchy) |
| fiscal_position | Ministry of Finance (MOF), via data.gov.sg | https://data.gov.sg/datasets/d_0f0800a6b2b4b391daffcd88b2cc97fd/view | Annual | FY1997–FY2026 | 360 (flat, 12 line items incl. % of GDP) |
| fiscal_debt | SingStat Table Builder / Accountant-General's Dept & MAS | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130071 | Annual (end of calendar year) | 1990–2025 | 20 series (by instrument) |
| fiscal_debt | SingStat Table Builder / MAS | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130191 | Annual (end of calendar year) | 1990–2025 | 6 series (by maturity) |
| fiscal_debt | SingStat Table Builder / Accountant-General's Dept & MAS | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130181 | Quarterly | 1990Q1–2026Q2 | 26 series |
| fiscal_reserves | SingStat Table Builder / Monetary Authority of Singapore | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M700031 | Monthly | 1972-01–2026-07 | 4 series (S$) |
| fiscal_reserves | SingStat Table Builder / Monetary Authority of Singapore | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M701211 | Monthly | 1972-01–2026-07 | 6 series (US$) |
| fiscal_reserves | Ministry of Finance (MOF), via data.gov.sg (NIRC row, reused from fiscal_position) | https://data.gov.sg/datasets/d_0f0800a6b2b4b391daffcd88b2cc97fd/view | Annual | FY1997–FY2026 | 30 points |
| fiscal_gdp | SingStat Table Builder / Singapore Dept of Statistics | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M015021 | Annual | 1960–2025 | 15 series (nominal GDP + expenditure components) |
| fiscal_gdp | SingStat Table Builder / Singapore Dept of Statistics | https://tablebuilder.singstat.gov.sg/api/table/tabledata/M014871 | Quarterly | 1975Q1–2026Q2 | 15 series |

Notes:
- All six raw files exceed the FY2005 floor the brief set — SingStat's Table Builder API returns
  full history when no `timeFilter` is passed (confirmed empirically: `timeFilter=2005,2026` only
  returns the two boundary years, not a range; omitting it returns every year on file), so each
  fetcher takes everything available and each `save_raw` payload documents its real coverage in
  `_meta.notes`.
- Revenue/expenditure/position/NIRC are Singapore Government **financial years** (1 Apr–31 Mar),
  labelled `FYyyyy`. Debt/reserves/GDP are **calendar** year/quarter/month, labelled plain
  (`yyyy`, `yyyyQn`, `yyyy-mm`) — this distinction is preserved exactly as each publisher states
  it, not normalised, to avoid mislabelling.
- `pct_gdp` / `percent_of_gdp` / `percent_of_GDP` fields are carried through as the fraction MOF
  publishes (e.g. `0.045` = 4.5%), not rescaled.
- Recent FYs (currently FY2025 = Revised, FY2026 = Estimated/Budgeted) are tagged via the
  `status`/`actual_revised_estimated` field on every flat row — a builder can filter to Actual-only
  if it wants finalised figures only.

## NOT AVAILABLE

- **GIC and Temasek annualised returns / net portfolio value, by year.** Checked: SingStat
  Table Builder search (`GIC`, `Temasek`, `reserves management`) — 0 relevant hits; data.gov.sg
  dataset listing / web search for a GIC or Temasek dataset — none exists (only unrelated
  "Temasek Polytechnic" course datasets). Neither GIC nor Temasek is on the AGENT_BRIEF's
  approved official-publisher list (data.gov.sg, SingStat, MOF/Budget, MAS, LTA, URA, HDB, MPA,
  CAAS, MINDEF, SPF, MOM, CPF, ELD, Parliament, SLA/OneMap); both publish their return figures
  only as narrative PDF annual reports (gic.com.sg, temasek.com.sg / Temasek Review), not as
  structured/open data. Not fetched. (MAS Official Foreign Reserves and NIRC — the two reserve
  metrics that *are* on official record — are landed in `fiscal_reserves`.)
- **Government debt as % of GDP**, as a single ready-made published ratio. Checked: SingStat
  search (`debt gdp`, `public debt`) — 0 hits; `fiscal_position`'s % of GDP fields cover
  revenue/expenditure/balance only, not debt; `fiscal_debt`'s tables (M130071/M130191/M130181)
  have no %-of-GDP column. MOF does not headline this ratio, likely because Singapore's gross
  explicit debt (SGS/SSGS/T-bills/SINGA) funds CPF backing, market development and
  infrastructure rather than budget deficits (balanced-budget rule per the Constitution). Raw
  debt levels (`fiscal_debt`, S$m) and raw nominal GDP (`fiscal_gdp`, S$m) are both landed
  separately so a builder can divide the two if a ratio view is wanted — nothing computed here.
- **Government expenditure "by ministry" as a literal Head-of-Expenditure table** matching MOF's
  Budget Book Heads one-for-one (e.g. individual Statutory Board programme lines within a
  ministry). What's landed instead (`fiscal_expenditure.by_ministry`) is MOF's own
  `ministry`-labelled flat table on data.gov.sg, which already has exactly the 17 ministries the
  brief listed (MOE, MOH, MINDEF, MHA, MOT, MND, MSF, MOM, MTI, MFA, MOF, PMO, MCI/MDDI,
  MSE/MEWR, MCCY, MLAW, Organs of State) split Operating/Development per FY — this satisfies the
  brief's ask; deeper programme-level detail below the ministry level was not pursued (would
  require parsing individual years' Budget Book PDFs, one per FY, which is out of scope for a
  raw-landing fetcher).
