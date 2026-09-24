# China Lane A (`cn_macro`, `cn_communique`, `cn_provinces`) — source log

Three raw slugs, all written by `pipeline/cn/sources/*.py` and run with `SGNT_COUNTRY=cn`:

| slug | what it is | file |
|---|---|---|
| `cn_macro` | national macro time series 1960→latest, 36 WDI indicators | `data/cn/raw/cn_macro.json` |
| `cn_communique` | NBS annual Statistical Communiqué, 13 headline figures × 8 years, each with the sentence it came from | `data/cn/raw/cn_communique.json` |
| `cn_provinces` | 31 provinces × 22 years × 6 measures, from HTML yearbook tables and from transcribed yearbook images | `data/cn/raw/cn_provinces.json` |

**Publisher rule.** `cn_communique` and `cn_provinces` are primary NBS publications. `cn_macro` is the
one relaxation allowed by `docs/cn/CN_BRIEF.md` rule 1: the World Bank World Development Indicators
**republish China's official statistics** (NBS, routed via UNSD / IMF / UN Population Division and
restated on international definitions). It is used because the NBS's own machine-readable portal is
unreachable from this network (see NOT AVAILABLE). Every row of `cn_macro` carries that label in
`_meta.notes`, and nothing in it overwrites an NBS figure landed by the other two slugs.

**Units.** NBS units are kept and named in the field: `万人` (10,000 persons), `亿元` (100 million
yuan), `元` (yuan), `%`, `‰`. No conversions, no rescaling.

## Register

### cn_macro — World Bank WDI for CHN (republished NBS), `https://api.worldbank.org/v2/country/CHN/indicator/<ID>?format=json&per_page=20000`

| slug | publisher | indicator | cadence | coverage | points |
|---|---|---|---|---|---|
| cn_macro | World Bank WDI (republished NBS) | `SP.POP.TOTL` — Population, total | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `SP.POP.GROW` — Population growth (annual %) | Annual | 1961–2025 | 65 |
| cn_macro | World Bank WDI (republished NBS) | `SP.URB.TOTL.IN.ZS` — Urban population (% of total population) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `SP.DYN.CBRT.IN` — Birth rate, crude (per 1,000 people) | Annual | 1960–2024 | 65 |
| cn_macro | World Bank WDI (republished NBS) | `SP.DYN.CDRT.IN` — Death rate, crude (per 1,000 people) | Annual | 1960–2024 | 65 |
| cn_macro | World Bank WDI (republished NBS) | `SP.DYN.TFRT.IN` — Fertility rate, total (births per woman) | Annual | 1960–2024 | 65 |
| cn_macro | World Bank WDI (republished NBS) | `SP.DYN.LE00.IN` — Life expectancy at birth, total (years) | Annual | 1960–2024 | 65 |
| cn_macro | World Bank WDI (republished NBS) | `SP.POP.65UP.TO.ZS` — Population ages 65 and above (% of total population) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `SP.POP.0014.TO.ZS` — Population ages 0-14 (% of total population) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `SP.POP.1564.TO.ZS` — Population ages 15-64 (% of total population) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NY.GDP.MKTP.CN` — GDP (current LCU) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NY.GDP.MKTP.CD` — GDP (current US$) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NY.GDP.MKTP.KD.ZG` — GDP growth (annual %) | Annual | 1961–2025 | 65 |
| cn_macro | World Bank WDI (republished NBS) | `NY.GDP.PCAP.CN` — GDP per capita (current LCU) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NY.GDP.PCAP.CD` — GDP per capita (current US$) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NY.GDP.PCAP.PP.CD` — GDP per capita, PPP (current international $) | Annual | 1990–2025 | 36 |
| cn_macro | World Bank WDI (republished NBS) | `NV.AGR.TOTL.ZS` — Agriculture, forestry, and fishing, value added (% of GDP) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NV.IND.TOTL.ZS` — Industry (including construction), value added (% of GDP) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NV.SRV.TOTL.ZS` — Services, value added (% of GDP) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NE.EXP.GNFS.ZS` — Exports of goods and services (% of GDP) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NE.IMP.GNFS.ZS` — Imports of goods and services (% of GDP) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `NE.GDI.TOTL.ZS` — Gross capital formation (% of GDP) | Annual | 1960–2024 | 65 |
| cn_macro | World Bank WDI (republished NBS) | `NY.GNS.ICTR.ZS` — Gross savings (% of GDP) | Annual | 1982–2024 | 43 |
| cn_macro | World Bank WDI (republished NBS) | `FP.CPI.TOTL.ZG` — Inflation, consumer prices (annual %) | Annual | 1987–2025 | 39 |
| cn_macro | World Bank WDI (republished NBS) | `GC.REV.XGRT.GD.ZS` — Revenue, excluding grants (% of GDP) | Annual | 2005–2024 | 20 |
| cn_macro | World Bank WDI (republished NBS) | `GC.TAX.TOTL.GD.ZS` — Tax revenue (% of GDP) | Annual | 2005–2024 | 20 |
| cn_macro | World Bank WDI (republished NBS) | `SL.UEM.TOTL.ZS` — Unemployment, total (% of total labor force) (modeled ILO estimate) | Annual | 1991–2025 | 35 |
| cn_macro | World Bank WDI (republished NBS) | `SE.ADT.LITR.ZS` — Literacy rate, adult total (% of people ages 15 and above) | Annual | 1982–2020 | 5 |
| cn_macro | World Bank WDI (republished NBS) | `SE.XPD.TOTL.GD.ZS` — Government expenditure on education, total (% of GDP) | Annual | 1971–2023 | 26 |
| cn_macro | World Bank WDI (republished NBS) | `SH.XPD.CHEX.GD.ZS` — Current health expenditure (% of GDP) | Annual | 2000–2023 | 24 |
| cn_macro | World Bank WDI (republished NBS) | `MS.MIL.XPND.GD.ZS` — Military expenditure (% of GDP) | Annual | 1989–2024 | 36 |
| cn_macro | World Bank WDI (republished NBS) | `BX.KLT.DINV.CD.WD` — Foreign direct investment, net inflows (BoP, current US$) | Annual | 1979–2025 | 47 |
| cn_macro | World Bank WDI (republished NBS) | `FI.RES.TOTL.CD` — Total reserves (includes gold, current US$) | Annual | 1977–2025 | 49 |
| cn_macro | World Bank WDI (republished NBS) | `BN.CAB.XOKA.GD.ZS` — Current account balance (% of GDP) | Annual | 1982–2025 | 44 |
| cn_macro | World Bank WDI (republished NBS) | `PA.NUS.FCRF` — Official exchange rate (LCU per US$, period average) | Annual | 1960–2025 | 66 |
| cn_macro | World Bank WDI (republished NBS) | `EN.GHG.CO2.PC.CE.AR5` — Carbon dioxide (CO2) emissions excluding LULUCF per capita (t CO2e/capita) | Annual | 1970–2024 | 55 |

36 of the 38 requested indicators landed (1,924 points, 1960–2025); null observations are dropped, so
the coverage column is the first and last **observed** year. The two that did not land are in
NOT AVAILABLE.

### cn_communique — NBS 国民经济和社会发展统计公报, index `https://www.stats.gov.cn/sj/tjgb/ndtjgb/`

Fields per year: `pop_yearend_10k`, `urban_share_pct`, `births_10k`, `deaths_10k`,
`nat_growth_permille`, `gdp_100m`, `gdp_growth_pct`, `gdp_pc_yuan`, `budget_rev_100m`,
`budget_exp_100m`, `cpi_change_pct`, `urban_unemp_pct`, `disp_income_pc_yuan`. Every value carries
`quote` — the exact published sentence it was regexed out of — plus `label`, `label_zh`, `unit`, and
a `note` when a variant wording was matched (e.g. year-end instead of annual-average unemployment).

| slug | publisher | document | cadence | coverage | landed |
|---|---|---|---|---|---|
| cn_communique | NBS 国家统计局 | [2025 统计公报](https://www.stats.gov.cn/sj/zxfb/202602/t20260228_1962662.html) | Annual (published late Feb) | data year 2025, published 2026-02-28 | 13/13 fields |
| cn_communique | NBS 国家统计局 | [2024 统计公报](https://www.stats.gov.cn/sj/zxfb/202502/t20250228_1958817.html) | Annual (published late Feb) | data year 2024, published 2025-02-28 | 13/13 fields |
| cn_communique | NBS 国家统计局 | [2023 统计公报](https://www.stats.gov.cn/sj/zxfb/202402/t20240228_1947915.html) | Annual (published late Feb) | data year 2023, published 2024-02-28 | 13/13 fields |
| cn_communique | NBS 国家统计局 | [2022 统计公报](https://www.stats.gov.cn/sj/zxfb/202302/t20230228_1919011.html) | Annual (published late Feb) | data year 2022, published 2023-02-28 | 13/13 fields |
| cn_communique | NBS 国家统计局 | [2021 统计公报](https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1901393.html) | Annual (published late Feb) | data year 2021, published 2023-02-03 | 13/13 fields |
| cn_communique | NBS 国家统计局 | [2020 统计公报](https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1901004.html) | Annual (published late Feb) | data year 2020, published 2023-02-03 | 9/13 fields; not printed: pop_yearend_10k, births_10k, deaths_10k, nat_growth_permille |
| cn_communique | NBS 国家统计局 | [2019 统计公报](https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1900640.html) | Annual (published late Feb) | data year 2019, published 2023-02-03 | 13/13 fields |
| cn_communique | NBS 国家统计局 | [2018 统计公报](https://www.stats.gov.cn/sj/zxfb/202302/t20230203_1900241.html) | Annual (published late Feb) | data year 2018, published 2023-02-03 | 12/13 fields; not printed: budget_exp_100m |

The brief asked for 2024, 2023 and (if the listing reached) 2020: the index reaches 2018, the same
regexes work on every edition, so all eight listed years were extracted. 99 field-values landed.

### cn_provinces — NBS China Statistical Yearbook, two publication technologies

Keys are `cn_lib.prov_key` (short Chinese name); each province record carries `name_zh` / `name_en`
alongside its values. Rows below are `31 provinces × years`.

| slug | publisher (edition) | table | cadence | fields & years | province-values |
|---|---|---|---|---|---|
| cn_provinces | NBS China Statistical Yearbook 2011 | [2-14 Gross Regional Product and Indices](https://www.stats.gov.cn/sj/ndsj/2011/html/C0214e.htm) | Annual | `grp_100m` 2006 | 31 |
| cn_provinces | NBS China Statistical Yearbook 2011 | [8-7 Government Revenue by Region (2010)](https://www.stats.gov.cn/sj/ndsj/2011/html/H0807e.htm) | Annual | `fiscal_rev_100m` 2010 | 31 |
| cn_provinces | NBS China Statistical Yearbook 2011 | [8-8 Government Expenditure by Region (2010)](https://www.stats.gov.cn/sj/ndsj/2011/html/H0808e.htm) | Annual | `fiscal_exp_100m` 2010 | 31 |
| cn_provinces | NBS China Statistical Yearbook 2012 | [2-14 Gross Regional Product and Indices](https://www.stats.gov.cn/sj/ndsj/2012/html/C0214e.htm) | Annual | `grp_100m` 2007–2011 (5 yrs) | 155 |
| cn_provinces | NBS China Statistical Yearbook 2012 | [3-4 Population at Year-end by Region](https://www.stats.gov.cn/sj/ndsj/2012/html/D0304e.htm) | Annual | `pop_10k` 2000–2011 (12 yrs) | 372 |
| cn_provinces | NBS China Statistical Yearbook 2012 | [8-7 Government Revenue by Region (2011)](https://www.stats.gov.cn/sj/ndsj/2012/html/H0807e.htm) | Annual | `fiscal_rev_100m` 2011 | 31 |
| cn_provinces | NBS China Statistical Yearbook 2012 | [8-8 Government Expenditure by Region (2011)](https://www.stats.gov.cn/sj/ndsj/2012/html/H0808e.htm) | Annual | `fiscal_exp_100m` 2011 | 31 |
| cn_provinces | NBS China Statistical Yearbook 2024 | [2-5 Population at Year-end by Region](https://www.stats.gov.cn/sj/ndsj/2024/html/E02-05.jpg) | Annual | `pop_10k` 2014–2023 (10 yrs) | 310 |
| cn_provinces | NBS China Statistical Yearbook 2024 | [2-6 Proportion of Urban Population at Year-end by Region](https://www.stats.gov.cn/sj/ndsj/2024/html/E02-06.jpg) | Annual | `urban_pct` 2014–2023 (10 yrs) | 310 |
| cn_provinces | NBS China Statistical Yearbook 2024 | [3-9 Gross Regional Product (2023)](https://www.stats.gov.cn/sj/ndsj/2024/html/E03-09.jpg) | Annual | `grp_100m` 2023; `grp_pc_yuan` 2023 | 62 |
| cn_provinces | NBS China Statistical Yearbook 2024 | [7-5 General Public Budget Revenue by Region (2023)](https://www.stats.gov.cn/sj/ndsj/2024/html/E07-05.jpg) | Annual | `fiscal_rev_100m` 2023 | 31 |
| cn_provinces | NBS China Statistical Yearbook 2024 | [7-6 General Public Budget Expenditure by Region (2023)](https://www.stats.gov.cn/sj/ndsj/2024/html/E07-06.jpg) | Annual | `fiscal_exp_100m` 2023 | 31 |

**Image transcription method.** Each 2024-edition table is a JPG. Every one was downloaded through
the normal cache, measured with PIL (E02-05 928×1438, E02-06 923×1438, E03-09 2156×1514,
E07-05 2166×1563, E07-06 2279×1568), cropped into tiles no wider than ~1400 px and no taller than
~1800 px with the header band inside every tile (the two wide tables were cut into column strips
with the region-name column pasted back on), and read. Every transcribed value carries
`method: "transcribed-from-image"` and the JPG URL in `data.provenance[year][field]`.

**Edition precedence.** The 2011 and 2012 editions overlap. `cn_provinces` writes newest-edition-first
and never overwrites, so an overlapping year is always the later edition's (revised) figure, and
`provenance` names the edition the stored value actually came from. Footnotes printed on each HTML
table are captured verbatim into `provenance[year][field].footnotes`.

## Reconciliation results (all in `data.checks`; nothing was silently corrected)

| check | result |
|---|---|
| Provinces sum vs printed national total, `pop_10k` **2014–2023** (transcribed) | **pass** — gap −0.14% to −0.17% every year (2023: 140,767 vs printed 140,967 万人) |
| Provinces sum vs printed total, `fiscal_rev_100m` 2023 (transcribed) | **pass** — 117,228.76 vs printed 117,228.73 亿元 (+0.00003%) |
| Provinces sum vs printed total, `fiscal_exp_100m` 2023 (transcribed) | **pass** — 236,403.48 vs printed 236,403.46 亿元 (+0.00001%) |
| `urban_pct` 2014–2023: population-weighted mean vs printed national | **pass** — −0.07% to −0.13% (2023: 66.115% vs printed 66.16%) |
| `grp_100m` / `grp_pc_yuan` 2023 cross-column: GRP ÷ per-capita GRP must reproduce population | **pass** — worst 海南 −0.77%, none outside ±2% (NBS divides by year-**average** population, table 2-5 is year-**end**) |
| Provinces sum vs printed total, `pop_10k` **2000–2011** (HTML) | **FAIL ×12** — −0.51% (2011) to −1.65% (2005). Publisher's own construction, not a parse error: the table footnote reads "Data of 2000 and 2010 are the census year estimates; the rest are the estimates from the annual national sample survey on population changes" / "Since 2005, data by region are of usual residents", and the national total additionally carries persons not allocated to a region. Kept, flagged, not adjusted. |
| Provincial GRP sum vs national GDP (no national row is printed in either GRP table) | reported, not corrected: **2023 −0.77%** (1,250,932 vs the Communiqué's preliminary 1,260,582 亿元); 2006 +4.60%, 2007 +2.03%, 2008 +2.77%, 2009 +3.04%, 2010 +4.24%, **2011 +5.19%** (vs WDI's revised national GDP) — NBS's own provincial/national accounting gap, which the unified accounting reform closed |
| 2023 vs 2011 plausibility band 0.5×–4.0× (124 province-field pairs) | 1 flagged: **西藏 `fiscal_rev_100m` ×4.32** (54.76 → 236.62 亿元). Kept with `"suspect": ["fiscal_rev_100m"]`; Tibet's local revenue really did grow that fast from a tiny base, and the value reconciles inside the all-region total. |
| Communiqué vs WDI cross-read (informational) | 2024 GDP: Communiqué 1,349,084 亿元 (preliminary) vs WDI 1,348,066 亿元 (revised), −0.08%; 2024 population: NBS year-end 140,828 万人 vs WDI 140,898 万人 (mid-year, UN-adjusted), +0.05% |

## NOT AVAILABLE

- **NBS data portal `data.stats.gov.cn` (and its API) is unreachable from this network** — HTTP 403,
  WAF `UrlACL`, browser and curl alike (probed 2026-09-17, per `docs/cn/CN_BRIEF.md`). Consequence:
  **no annual provincial time series for 2012–2013 and 2014–2022 beyond what the yearbook tables
  here give**, and no NBS monthly or quarterly series at all. Everything provincial in this lane comes
  from yearbook editions.
- **The 2014 and 2013 yearbook editions do not publish HTML tables** (the brief assumed the 2014
  edition did). Every table page in those editions is a stub embedding a JPG plus a BIFF-format
  `.xls`; e.g. `.../2014/zk/html/Z0205e.htm` is 306 bytes wrapping `Z0205E.jpg`. The newest edition
  that still ships real `<table>` markup is the **2012 edition (data year 2011)**, which is what
  `cn_provinces` parses, together with the 2011 edition (data year 2010, the 6th census year). So the
  machine-readable vintage is **2000–2011, not 2013**, and the 2023 reconciliation baseline is 2011.
- **Yearbook `.xls` downloads are OLE2/BIFF**, not HTML-in-disguise (`Z0205E.xls` starts `D0 CF 11 E0`).
  `xlrd` is not available in this environment and was not installed, so they were not parsed. This is
  the only route that would give data years 2012–2022 provincially without transcribing ~90 images.
- **Editions 2015–2023 were not transcribed.** They are images like the 2024 edition; only the 2024
  edition (data year 2023) was transcribed here. Its tables 2-5 and 2-6 happen to be 2014–2023 panels,
  which is why population and urbanisation are complete for those ten years while GRP, per-capita GRP
  and the two fiscal measures exist for 2023 only.
- **Provincial gaps that follow from the above**: `urban_pct` has no values before 2014 (the 2011/2012
  editions publish no urban-share-by-region table at all; the 2014 edition's table 2-6 is an image);
  `grp_pc_yuan` has 2023 only (no per-capita GRP table in the 2011/2012 editions — it was **not**
  derived from GRP ÷ population, which would be a different NBS definition); `grp_100m`,
  `fiscal_rev_100m` and `fiscal_exp_100m` have nothing for 2012–2022.
- **Two requested WDI indicators carry no data for China**: `GC.XPN.TOTL.GD.ZS` (Expense, % of GDP)
  and `GC.DOD.TOTL.GD.ZS` (Central government debt, total, % of GDP). The API serves the indicator
  for CHN but every one of the 66 observations is null. Central-government expense and debt ratios are
  therefore absent from `cn_macro`; the Communiqué's `budget_exp_100m` (亿元) is the substitute for
  expenditure, and there is **no general-government debt series in this lane**.
- **Communiqué figures the publisher did not print**: 2020 has no year-end population, births, deaths
  or natural growth rate (deferred to the 7th National Population Census, taken 1 Nov 2020) and gives
  urbanisation only as "年末常住人口城镇化率超过60%" — stored as a quote with a **null value**, not read
  as 60.0%; 2018 prints no general public budget expenditure. Communiqués before 2018 are not on the
  `ndtjgb` index page and were not chased.
- **National GDP for a transcribed year is only held at Communiqué (preliminary) and WDI (revised)
  precision.** The 2024 yearbook's own national GDP table (3-1) is an image and was not transcribed,
  so the provincial-GRP-vs-national-GDP check above is against those two yardsticks, which themselves
  differ (2024: 1,349,084 vs 1,348,066 亿元).
- **Peer-country macro is deliberately not fetched yet.** `cn_macro` is CHN-only; the Home tab's peer
  basket (IND, USA, JPN, KOR, VNM, IDN, BRA, DEU, RUS, MEX is the planned set, see `PEERS_DEFERRED`)
  should be landed as its own slug so this one keeps its shape.
- **Hong Kong, Macao and Taiwan carry no provincial values.** NBS's by-region tables cover the 31
  mainland units only; `cn_lib` knows the other three but this lane never fills them.
- **Not used as data anywhere in this lane**: Wikipedia, Baidu Baike, news sites, and any
  non-official aggregator — per `docs/cn/CN_BRIEF.md` rule 1. The Alibaba DataV boundary file is a
  geo lane concern, not this one.
