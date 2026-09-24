# China Lane G (`cn_money`, `cn_external`, `cn_peers`, `cn_macro2`) — source log

Four raw slugs, all written by `pipeline/cn/sources/*.py` and run with `SGNT_COUNTRY=cn`:

| slug | what it is | file | landed |
|---|---|---|---|
| `cn_money` | PBOC monetary statistics — money supply, credit, social financing, LPR, benchmark rates, FX, reserves | `data/cn/raw/cn_money.json` | 153 series · 15,873 pts |
| `cn_external` | SAFE external position — balance of payments, reserves, external debt, international investment position | `data/cn/raw/cn_external.json` | 3,383 series · 76,819 pts |
| `cn_peers` | China against ten comparator sovereigns, World Bank WDI, 41 indicators × 11 countries | `data/cn/raw/cn_peers.json` | 41 × 11 · 7,932 pts |
| `cn_macro2` | second World Bank batch for CHN only, 55 social / infrastructure indicators | `data/cn/raw/cn_macro2.json` | 55 series · 2,091 pts |

**Publisher rule.** `cn_money` and `cn_external` are **primary Chinese official publications** — the
People's Bank of China and the State Administration of Foreign Exchange, fetched directly. `cn_peers`
and `cn_macro2` are the relaxation `docs/cn/CN_BRIEF.md` rule 1 allows: World Bank WDI, labelled.
`cn_peers` is additionally labelled an **international comparison**, not Chinese data at all — the
whole point of it is that eleven countries are restated onto one definition, which is also why it
will not tie to the NBS or PBOC figures landed elsewhere. Nothing in the two World Bank slugs may be
used to overwrite or "correct" a Chinese official figure.

**The CN_BRIEF's PBOC warning is out of date — corrected here.** The brief recorded
`www.pbc.gov.cn` as "302 (follow redirects; the site may sit behind a JS cookie challenge)".
Re-probed 2026-09-18 from this network: `http://www.pbc.gov.cn/...` redirects once to `https://`
and the site then serves **ordinary server-rendered HTML** to a plain `urllib` GET with a browser
User-Agent. No challenge page, no cookie wall, on any of the ~450 PBOC pages this lane reads. Every
monetary series below is therefore a primary PBOC release. `cn_money` still carries a
challenge/stub-page detector (`_get`) that records the exact response if that ever changes.

**Units.** Chinese units are kept and named in the field: `亿元` (100 million yuan), `万亿元`
(trillion yuan), `亿美元` (100 million USD), `亿SDR`, `% per annum`. **The social-financing STOCK
table is published in 万亿元 while every other PBOC table in this lane is in 亿元** — a 10,000×
difference. The unit is therefore read out of each table's own `单位：…` cell at parse time, never
hard-coded.

---

## Register

### cn_money — People's Bank of China (primary)

Discovery is dynamic: `https://www.pbc.gov.cn/diaochatongjisi/116219/116319/index.html` indexes
1999–2026, one channel per year; the fetcher walks it and matches table titles, so a new year or a
new monthly release is picked up with no code change.

| slug | publisher | table / series | URL | cadence | coverage | series | points |
|---|---|---|---|---|---|---|---|
| cn_money | PBOC 调查统计司 | 货币供应量表 — M0 / M1 / M2 | `/diaochatongjisi/116219/116319/<year>/<sub>/index.html` → `attachDir/*.htm` | Monthly | 2004-01 – 2026-08 | 3 | 816 |
| cn_money | PBOC 调查统计司 | 货币概览 (Monetary Survey) — incl. 货币和准货币 / 货币 / 流通中现金 | same tree, 1999–2005 editions at `eportal/fileDir/.../<year>S3.htm` | Monthly | 2000-01 – 2005-12 | 22 | 1,275 |
| cn_money | PBOC 调查统计司 | 金融机构人民币信贷收支表 — 各项存款, 各项贷款, 住户/企业 splits | `.../jrjgxdsztj/index.html` → `attachDir/*.htm` | Monthly | 2000-01 – 2026-08 | 15 | 3,108 |
| cn_money | PBOC 调查统计司 | 金融机构本外币信贷收支表 | same | Monthly | 2003-01 – 2026-08 | 14 | 2,748 |
| cn_money | PBOC 调查统计司 | 社会融资规模存量统计表 (stock + growth rate) | `.../shrzgm/index.html` → `attachDir/*.htm` | Monthly | 2016-01 – 2026-08 | 54 | 2,948 |
| cn_money | PBOC 调查统计司 | 社会融资规模增量统计表 (flow) | same | Monthly | 2015-01 – 2026-08 | 12 | 1,480 |
| cn_money | PBOC 调查统计司 | 汇率报表 — USD/CNY period-average and period-end, SDR | `.../hbtjgl/index.html` → `attachDir/*.htm` | Monthly | 2000-01 – 2026-08 | 5 | 998 |
| cn_money | PBOC 调查统计司 | 官方储备资产 / 黄金和外汇储备报表 — FX reserves, IMF position, SDR, gold, in 亿美元 and 亿SDR | `.../hbtjgl/index.html` → `attachDir/*.htm` | Monthly | **2002-01 – 2026-08, no gaps** | 14 | 1,872 |
| cn_money | PBOC 货币政策司 | 贷款市场报价利率 LPR, 1-year and over-5-year | `https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125440/3876551/index.html` (paginated) | Monthly fixing | 2019-08-20 – 2026-08-20 | 2 | 168 |
| cn_money | PBOC 货币政策司 | 金融机构人民币存款基准利率, 7 tenors | `.../125838/125888/2968982/index.html` | Step, by effective date | 1990-04-15 – 2015-10-24 | 7 | 260 |
| cn_money | PBOC 货币政策司 | 金融机构人民币贷款基准利率, 5 tenors | `.../125838/125888/2968985/index.html` | Step, by effective date | 1991-04-21 – 2015-10-24 | 5 | 200 |
| cn_money | World Bank WDI | fallback: `FM.LBL.BMNY.GD.ZS`, `FM.LBL.BMNY.CN`, `FM.LBL.BMNY.ZG`, `FS.AST.PRVT.GD.ZS`, `FR.INR.LEND`, `FR.INR.DPST`, `FR.INR.RINR` | `https://api.worldbank.org/v2/country/CHN/indicator/<ID>` | Annual | 1977 – 2024 | 7 | — |

Total: **153 PBOC series, 15,873 points**, plus 7 labelled World Bank fallback series. Registers
landed alongside, under `_registers`: 84 LPR announcements (date, title, URL, both rates), 20 RRR
policy announcements, 28 benchmark-rate vintages. Reconciliation results are in `_checks`, per-table
year coverage in `_coverage`.

### cn_external — State Administration of Foreign Exchange (primary)

Section indexes are walked at run time; no article id is hard-coded.

| slug | publisher | table | URL | cadence | coverage | series | points |
|---|---|---|---|---|---|---|---|
| cn_external | SAFE 国际收支 | 中国国际收支平衡表, BPM6 — annual and quarterly, in RMB / USD / SDR | `https://www.safe.gov.cn/safe/zggjszphb/index.html` → `/safe/2019/0627/13519.html` → `.xlsx` | Annual + quarterly | annual 1950 – 2025; quarterly 1998-Q1 – 2026-Q1 | — | — |
| cn_external | SAFE 国际收支 | 中国国际收支平衡表 1982–2014, **BPM5** | same section → `/safe/2015/0630/3269.html` → `.xlsx` | Annual + quarterly | 1982 – 2014 | — | — |
| cn_external | SAFE 外汇储备 | 官方储备资产 — FX reserves, IMF reserve position, SDR, gold, other | `https://www.safe.gov.cn/safe/whcb/index.html` → one article per year, **one .xlsx per month** | Monthly | 2016-01 – 2026-08, gap 2018-07 – 2021-12 (closed from PBOC, see NOT AVAILABLE) | 22 | 1,042 |
| cn_external | SAFE 中国外债 | 中国全口径外债情况表 — by sector and maturity | `https://www.safe.gov.cn/safe/zgwz/index.html` → `/safe/2018/0329/8810.html` → `.xlsx` | Quarterly | 2014-12 – 2026-03 | 59 | 2,714 |
| cn_external | SAFE 国际投资头寸 | 中国国际投资头寸表 | `https://www.safe.gov.cn/safe/zggjtztcb/index.html` → `/safe/2019/0627/13520.html` → `.xlsx` | Annual + quarterly | 2004 – 2026-Q1 | 776 | 7,060 |
| cn_external | World Bank WDI | fallback: `BN.CAB.XOKA.CD`, `BX.KLT.DINV.CD.WD`, `DT.DOD.DECT.CD`, `FI.RES.TOTL.CD` | `https://api.worldbank.org/v2/country/CHN/indicator/<ID>` | Annual | 1977 – 2025 | 4 | — |

Total: **3,383 SAFE series, 76,819 points** (bop 2,526 / iip 776 / extdebt 59 / reserves 22), plus a
43-article register under `_register` recording every SAFE page inspected and its attachment URLs.

Headline values, checked against SAFE's own published figures: current account 2024 = 4,622.8 亿美元
and 2025 = 7,350.2 亿美元; goods 2025 = 10,605.5 亿美元; FX reserves 2026-08 = 34,383.2 亿美元;
gross external debt 2026-03 = 24,120.8 亿美元; net IIP 2025 = 40,712.7 亿美元.

### cn_peers — World Bank WDI, labelled international comparison

`https://api.worldbank.org/v2/country/CHN;IND;USA;JPN;KOR;DEU;BRA;IDN;VNM;RUS;SGP/indicator/<ID>?format=json&per_page=20000&date=2006:2026`

**41 indicators × 11 countries, 7,932 points, 2006–2026 (the latest 20 years). All 41 requested
indicators landed; none were skipped.** The indicator set is the Singapore peers tab's own five
groups read verbatim off `pipeline/sources/peer_economy|external|fiscal|social|state.py`, plus a
sixth "Lane G additions" group for the extras the China task asked for. The payload shape mirrors
`peer_util.build_payload` exactly — `series[code][ISO3] = [{t, v}]` plus `indicator_names`, `unit`,
`latest_year`, `country_names` — so `pipeline/build/build_peers.py` logic can be reused against this
one slug. The Singapore lane's five files are collapsed into one, with the groups kept under `groups`.

| group | indicators |
|---|---|
| Economy | `NY.GDP.MKTP.CD` `NY.GDP.MKTP.PP.CD` `NY.GDP.PCAP.CD` `NY.GDP.PCAP.PP.CD` `NY.GDP.MKTP.KD.ZG` `SL.GDP.PCAP.EM.KD` `NE.GDI.FTOT.ZS` `FP.CPI.TOTL.ZG` |
| Openness | `NE.TRD.GNFS.ZS` `NE.EXP.GNFS.ZS` `NE.IMP.GNFS.ZS` `BN.CAB.XOKA.GD.ZS` `BX.KLT.DINV.WD.GD.ZS` `FI.RES.TOTL.MO` |
| The state | `GC.REV.XGRT.GD.ZS` `GC.XPN.TOTL.GD.ZS` `GC.TAX.TOTL.GD.ZS` `GC.NLD.TOTL.GD.ZS` `GC.DOD.TOTL.GD.ZS` |
| Society | `SP.POP.TOTL` `EN.POP.DNST` `SP.DYN.LE00.IN` `SP.DYN.TFRT.IN` `SP.POP.DPND.OL` `SP.URB.TOTL.IN.ZS` `SI.POV.GINI` |
| What the state buys | `SE.XPD.TOTL.GD.ZS` `SH.XPD.CHEX.GD.ZS` `MS.MIL.XPND.GD.ZS` `GB.XPD.RSDV.GD.ZS` `SP.POP.SCIE.RD.P6` |
| Lane G additions | `SL.UEM.TOTL.ZS` `FI.RES.TOTL.CD` `BN.CAB.XOKA.CD` `SH.XPD.GHED.GD.ZS` `SE.XPD.TOTL.GB.ZS` `IT.NET.USER.ZS` `EN.GHG.CO2.PC.CE.AR5` `SP.POP.65UP.TO.ZS` `NV.IND.MANF.ZS` `GC.DOD.TOTL.CN` |

Per-indicator peer gaps are computed at run time and stored under `peer_gaps`; 8 of the 41
indicators are missing at least one peer.

### cn_macro2 — World Bank WDI for CHN, social and infrastructure

`https://api.worldbank.org/v2/country/CHN/indicator/<ID>?format=json&per_page=20000`

**All 55 requested indicators landed, 2,091 points, 1960–2025. None 404'd and none were all-null.**
Same `{indicator: {label, unit, points}}` shape as `cn_macro`, plus a `family` field naming the tab
each series was fetched for: Health 11, Education 9, Income 7, Energy 6, Resilience 6, Economy 4,
Science 4, Port & Air 3, Communications 2, Environment 1, Transport 1, People 1.

Staleness matters more here than on `cn_macro` — the agency-compiled families lag. Land dates are in
`_meta.notes`; the oldest last-observations are flagged there explicitly.

---

## Reconciliation and parsing decisions (all recorded, nothing silently corrected)

- **M2 / M1 / M0, 货币概览 vs 货币供应量表, 24 overlapping months 2004-01 – 2005-12: DIVERGENT, and
  left that way.** PBOC published both tables in those years. At the worst month (2005-06) the
  Monetary Survey gives M2 = 272,990.41 亿元 against the Money Supply table's 275,785.53 亿元, about
  1% apart; M1 and M0 diverge similarly. These are two different institutional coverages, not a
  parse error — the Money Supply table is the headline aggregate. The two are landed under separate
  keys (`money_supply / …` and `money_survey / …`) and **are not spliced**. Full results in
  `cn_money._checks`. A builder wanting one long M2 back to 2000 must join them deliberately.
- **M0 is one series under two PBOC labels** — 流通中现金（M0） up to the 2009 table, 流通中货币（M0）
  from 2010 on. The definition did not change, only the wording; landed as one series under the
  later label. This is the only label rename applied.
- **Credit-table enumerators are stripped.** PBOC renumbers the same line between vintages:
  各项存款 (2000–06) → 一、各项存款 (2007+); 短期贷款 → 1.短期贷款 → （1）短期贷款. The enumerator is
  layout, not identity. Stripping it makes 各项存款 and 各项贷款 continuous 2000-01 – 2026-08 (317
  points each) instead of breaking into four fragments.
- **BPM5 and BPM6 are not spliced.** SAFE publishes the balance of payments on two international
  standards; they are landed as separate series with the standard in the key. The overlap years do
  not agree, and joining them would manufacture a break that is a definitional change, not an
  economic event.
- **The social-financing FLOW table is published transposed** — months down the first column, line
  items across the header — unlike every other PBOC table. It is transposed before parsing.
- **Benchmark rates are step series**, keyed by 调整时间 (effective date): each point is the rate that
  took effect that day and held until the next. The last change is **2015-10-24**; China has not
  moved the schedule since, having shifted transmission to the LPR from 2019-08. That is a fact
  about the instrument, not a stale fetch. PBOC also stopped publishing the 5-year benchmark deposit
  rate on 2014-11-22, which is why that tenor ends at 2012-07-06 with 32 points against 38 for the
  others (footnoted on PBOC's own page).
- **Reserves are reported twice each month**, in 亿美元 and 亿SDR — the same holdings on two
  numeraires, landed as separate series with the currency in the key, not as two different facts.
- **A SAFE article is not one file.** SAFE re-attaches the 官方储备资产 workbook on every monthly
  release, so one "官方储备资产（2023年）" page carries eleven `.xlsx` attachments. Reading only the
  first left eight months of that year missing; every attachment is now read and merged.
- **Merged-header forward-fill is restricted to blank cells** — a caught bug worth recording. SAFE's
  reserves workbook merges one month across its 亿美元 and 亿SDR columns, so the spill columns read
  blank and the period has to be carried rightwards. The BoP annual sheet's final column header,
  however, comes out of Excel as the float `2025.0`, which the period parser first rejected; the
  carry then filed **the whole of 2025 under the label 2024**, overwriting the real 2024 column.
  Two changes: `YYYY.0` is now read as that year, and the carry only crosses genuinely blank cells —
  a non-blank header that cannot be parsed stops it, because that column is a different period, not
  a continuation. Verified after the fix: 2024 current account 4,622.8 and 2025 7,350.2 亿美元, both
  matching SAFE's published values, where before the fix 2024 carried 7,350.2.

---

## NOT AVAILABLE

- **China Foreign Exchange Trade System / National Interbank Funding Center
  (`www.chinamoney.com.cn`) — the LPR's nominal publisher — serves no data to an HTTP client.**
  The page `https://www.chinamoney.com.cn/english/bmklpr/` returns 200, but the LPR table is drawn
  by JavaScript: its two panels are `data-url` includes
  (`https://www.chinamoney.com.cn/r/cms/www/chinamoney/html/currency/lpr.html` and `…/lpr-his.html`)
  which contain only an empty form shell and an empty `<thead>`, and no data URL appears in any of
  the nine scripts the page loads. The site's own `/ags/ms/` JSON API refuses a plain GET. Exact
  URLs tried, 2026-09-18:
  - `https://www.chinamoney.com.cn/ags/ms/cm-u-bk-shibor/LprHisNew?lang=en&startDate=2019-08-01&endDate=2026-09-18&pageNum=1&pageSize=500` → **HTTP 403**
  - `https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/LprHis?lang=en&startDate=2019-08-01&endDate=2026-09-18&pageNum=1&pageSize=500` → **HTTP 403**
  - `https://www.chinamoney.com.cn/ags/ms/cm-u-bk-shibor/LprHis?lang=en&…` → **HTTP 403**
  - `https://www.chinamoney.com.cn/ags/ms/cm-u-bk-currency/LprAndShibor?lang=en` → **HTTP 404**
  - same as POST with form body → **HTTP 404**
  (all with a browser User-Agent, `Referer: https://www.chinamoney.com.cn/english/bmklpr/` and
  `X-Requested-With: XMLHttpRequest`.)
  **Consequence: none for the data.** PBOC republishes the identical CFETS-authorised LPR
  announcement on its own site as server-rendered HTML, and that is what `cn_money` reads — 84
  fixings, 2019-08-20 to 2026-08-20, both tenors, complete. Shibor, the repo fixing rate, the CFETS
  RMB index and the bond-valuation curves have **no PBOC equivalent and are therefore not landed at
  all**; they remain a named gap.
- **Reserve requirement ratio: no machine-readable series exists on the PBOC site.** The 存款准备金
  channel (`https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125434/index.html` and its
  人民币存款准备金 sub-channel `.../125434/125798/index.html`) carries policy statements and press
  Q&As, not a rate table. 20 announcements were found and are landed under
  `cn_money._registers.rrr_announcements` (title + URL only). The RRR *level* series is **not**
  reconstructed by hand from the prose — that would be inventing a number. Named gap.
- **RMB central parity is not obtainable from SAFE.** `https://www.safe.gov.cn/safe/rmbhlzjj/index.html`
  returns 200 but is a JavaScript query widget: the served HTML carries the methodology footnotes
  and a "当年以前历史数据点此下载" control, and **no file URL appears anywhere in it** — the only hrefs
  on the page are the page itself and an ICP registration link. The exchange rate is landed instead
  from PBOC's own monthly 汇率报表 (USD/CNY period-average and period-end, SDR, 2000-01 – 2026-08,
  318 points each). SAFE's page states its own source is CFETS, i.e. the same publisher PBOC
  republishes. What is still missing is the **daily** parity; only the monthly average and month-end
  are landed.
- **SAFE reserves, 2018-07 to 2021-12: 42 months missing *from the SAFE slug*.** Those vintages are
  attached as legacy OLE2 `.xls`, and `xlrd` is not available in this environment
  (`docs/cn/CN_BRIEF.md`). **121 `.xls` attachments were refused at parse time across the whole SAFE
  tree**; every refusal is recorded verbatim in `cn_external._meta.notes` with its URL, e.g.
  `https://www.safe.gov.cn/safe/file/file/20200430/4cd57….xls`. Installing `xlrd` would close the
  SAFE side with no other change.
  **The gap does not reach the data.** PBOC publishes the same 官方储备资产 table as HTML in its own
  monetary-statistics channel, and `cn_money.reserves_pboc` reads it: FX reserves, IMF reserve
  position, SDRs, gold and the total, in both 亿美元 and 亿SDR, **2002-01 – 2026-08 with no missing
  month** (14 series, 1,872 points; latest FX reserves 34,383.25 亿美元). Use `cn_money` for the
  reserves series and `cn_external` for SAFE's own vintage of it.
- **PBOC money supply before 2004 is not published as a money-supply table.** The dedicated
  货币供应量表 begins with the 2006 edition (and the 2006/2007 editions carry 2004–2005 back-data).
  For 1999–2005 the aggregates exist only inside 货币概览, landed separately — see Reconciliation
  above. No monthly M2 earlier than 2000-01 was found on pbc.gov.cn; the 1999 edition
  (`.../116393/index.html`) lists 货币概览 as `…/1999-S3c.htm` but that file 404s.
- **PBOC social financing before 2015 (flow) / 2016 (stock).** The 社会融资规模 channel first appears
  in the 2012 year index, but the 2012–2014 editions link tables that carry no `YYYY.MM` header row
  this parser can read; the failures are recorded per year in `cn_money._meta.notes`. Annual
  social-financing totals for earlier years are in the NBS communiqué, which is `cn_communique`'s
  job — deliberately not duplicated here.
- **NBS data portal `data.stats.gov.cn`: HTTP 403, WAF `UrlACL`** — unchanged from
  `docs/cn/SOURCES_MACRO.md`. Not re-probed by this lane; no monetary or external series was sought
  there, since PBOC and SAFE are the publishers of record for both.
- **Taiwan is absent from `cn_peers`** because the World Bank does not carry it as a reporting
  economy (confirmed for the Singapore lane, `peer_util.PEERS`). Hong Kong and Macao *are* carried
  by the WB but were **deliberately excluded** from the basket: they sit inside China's own province
  register (`cn_lib.PROVINCES`) and would double-count against CHN on any China-vs-peers reading.
- **`GC.DOD.TOTL.CN` (central government debt, LCU) has no value for CHN** — nor for JPN, DEU or
  VNM. The series landed for the other seven peers and is kept, but China cannot be ranked on it.
  `GC.DOD.TOTL.GD.ZS` (the % of GDP version) is the one to use. Not a fetch failure: the World Bank
  serves the indicator and returns no observation for those four countries.
- **Not used as data anywhere in this lane:** Wikipedia, Baidu Baike, Ethnologue, news sites,
  CEIC/Wind/Bloomberg or any other commercial redistributor of Chinese official statistics.
