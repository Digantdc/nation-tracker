# Lane D (money_*) — sources

MAS's own live sites were unreachable for most of this run: `eservices.mas.gov.sg` (the historical
datastore API) redirects to a "scheduled maintenance" page, and `www.mas.gov.sg` (the whole
corporate site, not just eservices) also served a site-wide "Maintenance" page on every check
2026-09-03 ~20:05-20:30 SGT — `eservices.mas.gov.sg` never came back during this session.
Per the lane brief's fallback instruction, everything below except the last table row was fetched
from SingStat Table Builder instead (which mirrors almost all of these as MAS-sourced tables,
generally with equal or longer history than MAS itself published) or from data.gov.sg/CPF Board
directly. All tables were re-run with no lower-bound year filter, so `coverage` below is each
table's real full history, not truncated to the 20y/2005 floor the brief sets as a minimum.
`www.mas.gov.sg` did come back up before this lane wrapped up, which let `money_neer.py` pull 64
real dated MAS Monetary Policy Statements directly (see the `money_neer_policy` row and the
"in detail" section below) — everything else stayed on SingStat since it was already fetched
and verified working.

| slug (within file) | publisher | endpoint URL | cadence | coverage | rows |
|---|---|---|---|---|---|
| money_fx: monthly_eop (USD,EUR,GBP,JPY,MYR,AUD,IDR + CNY to 2018) | SingStat (source: MAS) | tablebuilder.singstat.gov.sg/table/tabledata/M700041 | Monthly | 1988-01 – 2026-07 | ~2,940 |
| money_fx: annual_avg (all 9: adds INR 2006-2025, CNY full 1994-2025) | SingStat (source: MAS) | tablebuilder.singstat.gov.sg/table/tabledata/M700851 | Annual | 1988 – 2025 | ~577 |
| money_rates: SGS yields (1Y T-bill, 2Y/5Y/10Y/15Y/20Y bonds) + SORA + Compounded SORA 3M | SingStat (source: MAS) | tablebuilder.singstat.gov.sg/table/tabledata/M700071 | Monthly | 1988-01 – 2026-07 (SORA from 2005-07) | 2,764 |
| money_prices: cpi_index (all-items + full group tree) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M213751 | Monthly | 1961-01 – 2026-07 | 81 series |
| money_prices: cpi_yoy_pct (official YoY %, not derived) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M213781 | Monthly | 1962-01 – 2026-07 | 82 series |
| money_prices: core_and_additional (MAS Core / Services / Retail&Other Goods / Electricity&Gas inflation) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M213891 | Monthly | 1990-01 – 2026-07 | 12 series |
| money_household: balance_sheet (assets: property public/private, CPF, deposits, shares, life insurance; liabilities: mortgage FI/HDB, motor/credit-card/other loans; net worth) | SingStat (source: MAS) | tablebuilder.singstat.gov.sg/table/tabledata/M700981 | Quarterly | 1995-Q1 – 2026-Q2 | 22 series |
| money_household: household_debt_pct_gdp (DERIVED: liabilities ÷ nominal quarterly GDP × 100) | SingStat (computed from M700981 + M015651) | — | Quarterly | 1995-Q1 – 2026-Q2 | 126 |
| money_gdp: industry_current_{quarterly,annual}, industry_chained_annual (nominal + real GDP by industry) | SingStat (source: MTI) | .../M015651, .../M015731, .../M015721 | Qtrly/Annual | 1960/1975 – 2026 | 29 series each |
| money_gdp: expenditure_chained_quarterly (real GDP total + expenditure components) | SingStat (source: MTI) | tablebuilder.singstat.gov.sg/table/tabledata/M014811 | Quarterly | 1975-Q1 – 2026-Q2 | 15 series |
| money_gdp: per_capita_gdp_chained_annual, per_capita_gdp_gni_current_annual | SingStat (source: MTI) | .../M015891, .../M015121 | Annual | varies – 2025 | 8 + 4 series |
| money_gdp: gdp_growth_pct_{yoy,qoq} (DERIVED from chained-$ level) | SingStat (computed from M014811) | — | Quarterly | 1976 – 2026 | 202 + 205 |
| money_banking: money_supply_M1M2M3_spliced (M920281 to 2021-06 + M701111 from 2021-07) | SingStat (source: MAS) | .../M920281, .../M701111 | Monthly | 1991-01 – 2026-07 | 3 series |
| money_banking: loans_by_industry_2021on, commercial_banks_assets_liabilities_2021on (incl. total deposits) | SingStat (source: MAS) | .../M701091, .../M701131 | Monthly | **2021-07 – 2026-07 (real start; see note)** | 27 + 35 series |
| money_banking: financial_soundness_indicators_2008_2019 (incl. NPL ratio) | SingStat (source: MAS) | tablebuilder.singstat.gov.sg/table/tabledata/M701221 | Annual | **2008 – 2019 only (discontinued on SingStat)** | 6 series |
| money_trade: merchandise_exports/imports_by_commodity_monthly | SingStat (source: Enterprise Singapore) | .../M451031, .../M451021 | Monthly | 1976-01 – 2026-07 | 9 + 9 series |
| money_trade: merchandise_trade_oil_nonoil_monthly | SingStat (source: Enterprise Singapore) | tablebuilder.singstat.gov.sg/table/tabledata/M451001 | Monthly | 1964-01 – 2026-07 | 7 series |
| money_trade: nodx_by_market_monthly (Indonesia, Malaysia, Thailand, Japan, HK, Korea, Taiwan, China, USA, EU) | SingStat (source: Enterprise Singapore) | tablebuilder.singstat.gov.sg/table/tabledata/M451301 | Monthly | 1978-01 – 2026-07 | 11 series |
| money_trade: balance_of_payments_{annual,quarterly} (current account, goods/services balance, detailed services export/import by category, capital & financial account) | SingStat (source: MAS/DOS) | .../M060181, .../M060171 | Annual/Qtrly | 1980/1986 – 2025/2026 | 91 + 53 series |
| money_labour: unemployment_rate_quarterly (total/resident/citizen) | SingStat (source: MOM) | tablebuilder.singstat.gov.sg/table/tabledata/M182341 | Quarterly | 1992-Q1 – 2026-Q2 | 3 series |
| money_labour: labour_force_annual (levels + unemployment rate) | SingStat (source: MOM) | tablebuilder.singstat.gov.sg/table/tabledata/M182331 | Annual | 1970 – 2026 | 5 series |
| money_labour: labour_force_participation_rate_annual (by age band × sex) | SingStat (source: MOM) | tablebuilder.singstat.gov.sg/table/tabledata/M182201 | Annual | 1990 – 2025 | 51 series |
| money_labour: employed_residents_by_industry_annual (× age group) | SingStat (source: MOM) | tablebuilder.singstat.gov.sg/table/tabledata/M182131 | Annual | 2000 – 2025 | 193 series |
| money_labour: median_income_by_occupation_sex_annual | SingStat (source: MOM) | tablebuilder.singstat.gov.sg/table/tabledata/M920131 | Annual | 2001 – 2024 | 16 series |
| money_labour: mean_income_quarterly | SingStat (source: MOM) | tablebuilder.singstat.gov.sg/table/tabledata/M184101 | Quarterly | **2021-Q2 – 2026-Q2 (real start)** | 1 series |
| money_labour: retrenched_{all,permanent,termcontract}_by_industry_occupation_quarterly | SingStat (source: MOM) | .../M183911, .../M183881, .../M183921 | Quarterly | varies – 2026 | 46 series each |
| money_labour: real_median/mean_income_growth_pct (DERIVED: nominal ÷ CPI, YoY %) | SingStat (computed from M920131/M184101 + M213801) | — | Annual | 2002 – 2024 | varies |
| money_cpf: contributions_withdrawals_interest_monthly, _annual, withdrawals_by_type_annual | SingStat (source: CPF Board) | .../M700301, .../M700291, .../M700991 | Monthly/Annual | 1961 – 2026 | 13 + 4 + 9 series |
| money_cpf: members_by_age_annual, active_members_by_age_annual (member COUNTS) | SingStat (source: CPF Board) | .../M180241, .../M180221 | Annual | 1965 – 2026 | 17 + 17 series |
| money_cpf: household_cpf_balance_proxy_quarterly ($ balance proxy, from household balance sheet) | SingStat (source: MAS) | tablebuilder.singstat.gov.sg/table/tabledata/M700981 | Quarterly | 1995-Q1 – 2026-Q2 | 126 pts |
| money_cpf: current_interest_rates_by_account (OA / SA-MA-RA, point-in-time) | CPF Board | cpf.gov.sg/member/growing-your-savings/earning-higher-returns/earning-attractive-interest | Live snapshot | 2026-Q3 only | 2 rates |
| money_neer_policy: 64 MAS Monetary Policy Statements (dated, verbatim decision paragraph + tightening/easing/neutral + width/centre classification) | MAS | mas.gov.sg/api/v1/search (content type "Monetary Policy Statements") + each statement's own page | Semi-annual→quarterly | 2001-02-22 – 2026-07-27 | 64 statements |

Row counts above are per-series (i.e. number of distinct time series in that table); each raw JSON
file's `_meta` records the true fetch timestamp and full source list. Total data points landed:
money_fx 3,517 · money_rates 2,764 · money_prices 39,677 · money_household 2,898 · money_gdp
11,391 · money_banking 9,771 · money_trade 30,032 · money_labour 16,259 · money_cpf 7,079 ·
money_neer_policy 64 statements.
**Grand total: 123,452 real data points/statements across 10 raw files.**

### money_neer_policy in detail

`eservices.mas.gov.sg` and all of `www.mas.gov.sg` served a site-wide "scheduled maintenance"
page on every check between ~20:05 and ~20:30 SGT on 2026-09-03 (`archive.org`'s availability/CDX
API also returned HTTP 429 rate-limited when tried as a stopgap) — but **mas.gov.sg came back up
before this lane finished**, so `pipeline/sources/money_neer.py` was rewritten to pull the real
thing: it hits MAS's own News search API (`mas.gov.sg/api/v1/search`, filtered to content type
"Monetary Policy Statements") for the full list of 64 statements with exact dates, then fetches
each statement's own page and extracts the real verbatim decision paragraph from its
literal-caps "MONETARY POLICY" section heading (e.g. 2026-07: *"MAS will therefore increase the
rate of appreciation of the policy band very slightly... no change to the width... no change
to... the level at which it is centred"*; 2020-03 (COVID): *"MAS will adopt a zero percent per
annum rate of appreciation of the policy band starting at the prevailing level of the
S$NEER"*), plus a best-effort keyword classification into `stance`
(tightening/easing/neutral-maintain/unclear) and `width_change`/`centre_change`
(no_change/widened-narrowed/re-centred/not_mentioned). All 64/64 pages fetched successfully on
the final run (0 failures) — final breakdown: 28 neutral/maintain, 6 easing, 4 tightening, 23
"unclear" (keyword heuristic didn't confidently match — real `decision_text` is still present
and correct for these, just not auto-classified), 3 "extract_failed" (2001-04, 2001-10, 2005-07 —
these three are titled "MAS Reaffirms Monetary Policy" / "MAS Press Statement [on Monetary
Policy]" rather than the standard "MAS Monetary Policy Statement" template and don't carry the
same literal-caps section heading, so the extractor found nothing; `decision_text` is empty for
just these 3, not wrong).

**Caught and fixed one bug in this parser worth flagging**: the first pass located the
"MONETARY POLICY" heading with a case-*insensitive* search, which actually matches the page
`<title>` tag and site nav ("Monetary Policy" appears as a nav-menu link on every MAS page) far
earlier in the HTML than the real section — so every `decision_text` came back as page-title/nav
boilerplate (or raw Google-Tag-Manager JS in the worst case) and every statement classified as
"unclear". Fixed by matching the literal ALL-CAPS string `"MONETARY POLICY"`, which is unique to
the actual section heading in the article body (verified against 2001/2010/2015/2020/2026
samples spanning the full window) — confirmed the fix by rereading a sample of the corrected
`decision_text` values against the live page text before trusting the full 64-page run.
Also caught (fixed earlier, before any file was saved): a bare `"NEER"` SingStat search-keyword
returned 237 fuzzy-matched, completely unrelated tables (balance of payments, job vacancies,
retrenchment counts, ...) — dropped that keyword rather than save the noise as if it were NEER
data.

## NOT AVAILABLE

- **SGD NEER (Nominal Effective Exchange Rate) numeric index** — MAS does not publish the exact
  S$NEER index level to the public; the policy band's slope/width/centre are deliberately
  undisclosed (this is a long-standing, deliberate MAS policy-communication choice, not a data
  gap). Checked: SingStat searches for "nominal effective exchange rate", "effective exchange
  rate", "S$NEER" all returned 0 table hits (a bare "NEER" keyword returns 237 unrelated fuzzy
  matches -- e.g. balance of payments, retrenchment tables -- and is correctly excluded).
- **3-month SGS Treasury Bill yield** and **30-year SGS bond yield** — SingStat's interest-rate
  table (M700071) has 1Y/2Y/5Y/10Y/15Y/20Y only, no 3M or 30Y tenor.
- **MAS Bills yield** — not found on SingStat (searched "treasury bills", "government securities",
  "yield", "bond yield").
- **Legacy SIBOR / SOR** and **prime / bank lending rate** — not found on SingStat despite
  searching "sibor", "prime rate", "lending rate", "bank rate", "housing loans interest" (all 0
  hits). These lived on the now-down MAS eservices datastore historically.
- **Non-Performing Loan ratio, 2020-present** — SingStat's Financial Soundness Indicators table
  (M701221) is not updated past 2019 (last `dataLastUpdated` stamp: 2025-11-03, but the data
  itself stops at FY2019); no newer NPL series found.
- **CPF interest rates, full 20y history by account** — cpf.gov.sg serves only the *current*
  quarter's OA/SA/MA/RA rates on a static page (captured: OA 2.5%, SA/MA/RA 4.0% floor, both
  effective 2026-07-01 to 2026-09-30, with the rate-setting formula). The historical rate table
  lives behind a JS-rendered Salesforce Experience Cloud page that a plain HTTP fetch cannot read.
- **Total CPF members' balances ($ amount, dedicated series)** — not found on SingStat or MAS
  (searched "cpf balances", "members balances", "total balance cpf"); used the CPF line item
  inside the household sector balance sheet (M700981) as the closest official $ proxy instead.
- **Single "all-occupations" headline median gross monthly income** — SingStat only has median
  income broken out by occupation × sex (M920131); no unweighted all-occupations headline median
  table was found (searched "median income", "median gross monthly income").
- **Bank lending by industry / commercial banks assets & liabilities, pre-2021** — SingStat's
  tables for these (M701091, M701131) only start 2021-07, following an SSIC 2020 industry
  reclassification. Searched for an older-classification vintage of the same tables; none found
  on SingStat. Recorded as the real start per the lane brief's hard rule, not treated as missing.
- **Mean income (quarterly, all residents)** — SingStat's M184101 only starts 2021-Q2; no earlier
  vintage found.

## Notes on method
- `pipeline/common.py` gained two additive helpers while building this lane (used by all money_*
  fetchers, and available to other lanes): `singstat_table(..., search=...)` and
  `singstat_series(resource_id, searches=[...], start_year=...)`. Two real SingStat API quirks
  motivated this: (1) a plain tabledata call only returns a "default view" subset of a table's row
  tree (e.g. CPI's M213751 really has 90+ line items but a no-argument call returns only the 22
  nested under Food) — passing `search=<keyword>` per branch and merging fixes it; (2) SingStat
  reuses identical leaf `rowText` under different parents (e.g. age-band labels repeated under
  every industry, or "Freight" under both Sea and Air transport in the balance-of-payments table)
  — keying by bare rowText silently drops same-named siblings, so `singstat_series` keys by
  seriesNo internally and returns a `">"`-joined ancestry path as the label. This was caught and
  fixed mid-lane (money_prices/money_trade/money_labour were rewritten once found) — confirmed by
  comparing merged-dict counts against the raw API's own row counts.
- `pipeline/common.py` also picked up an unrelated fix from a concurrent session (DGS_V2's
  initiate-download 404s; switched to the `api-open.data.gov.sg` v1 host) — not this lane's work,
  noted here only because it landed in the same shared file.
