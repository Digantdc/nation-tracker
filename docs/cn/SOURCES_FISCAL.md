# China Lane F (`cn_mof`, `cn_debt`) — public finance source log

Two raw slugs, both written by `pipeline/cn/sources/*.py` and run with `SGNT_COUNTRY=cn`:

| slug | what it is | file |
|---|---|---|
| `cn_mof` | China's public accounts, 2010–2025: the four budgets, revenue by tax, expenditure by function, central vs local, transfers (national and by province), deficit, year-end debt — every figure with the sentence it came from | `data/cn/raw/cn_mof.json` |
| `cn_debt` | government debt 2010–2026: central treasury and local balances, limits, issuance and redemption, from three MOF publications, plus two labelled international cross-checks | `data/cn/raw/cn_debt.json` |

**Publisher rule.** Everything substantive is a Ministry of Finance or State Council primary
publication (the NPC budget report, MOF's 国库司 fiscal releases, MOF's 预算司 budget tables and
local-debt releases). The only non-Chinese figures are the two cross-checks at the bottom of
`cn_debt`, each carrying an explicit "not an official Chinese figure" label.

**Units.** As printed by MOF: `亿元` → `value_100m` (100 million yuan), `%` → `growth_pct`. No
conversion, no rescaling, no derivation. A figure a report does not print is absent, not inferred.

**Quotes.** Every leaf is `{value_100m, growth_pct?, quote}`, where `quote` is the clause the number
was read from, so any figure can be audited without re-fetching.

## Register

### cn_mof — NPC budget report, section 一 (执行情况), one per executed year

《关于XXXX年中央和地方预算执行情况与YYYY年中央和地方预算草案的报告》, MOF to the National People's
Congress each March. Indexed (not guessed) from `https://www.mof.gov.cn/gkml/caizhengshuju/`,
21 listing pages crawled.

| executed year | published | URL (on `www.mof.gov.cn`) | form |
|---|---|---|---|
| 2010 | 2011-03-17 | `/zhengwuxinxi/caizhengxinwen/201103/t20110317_505087.htm` | full |
| 2012 | 2013-03-19 | `/zhengwuxinxi/caizhengxinwen/201303/t20130319_782332.htm` | full |
| 2013 | 2014-03-15 | `/zhuantihuigu/2014ysbg/ysbg2014/201403/t20140315_1055691.htm` | full |
| 2014 | 2015-03-17 | `/zhengwuxinxi/caizhengxinwen/201503/t20150317_1203481.htm` | full |
| 2015 | 2016-03-18 | `/zhengwuxinxi/caizhengxinwen/201603/t20160318_1915291.htm` | full |
| 2016 | 2017-03-17 | `/gkml/caizhengshuju/201703/t20170317_2559812.htm` | full |
| 2017 | 2018-03-23 | `/gkml/caizhengshuju/201803/t20180323_2847996.htm` | full |
| 2018 | 2019-03-18 | `/zhengwuxinxi/caizhengxinwen/201903/t20190318_3194653.htm` | full |
| 2019 | 2020-05-30 | `/gkml/caizhengshuju/202005/t20200530_3523307.htm` | full |
| 2020 | 2021-03-14 | `/zhengwuxinxi/caizhengxinwen/202103/t20210314_3670203.htm` | full |
| 2021 | 2022-03-14 | `/zhengwuxinxi/caizhengxinwen/202203/t20220314_3794760.htm` | full |
| 2022 | 2023-03-16 | `/gkml/caizhengshuju/202303/t20230316_3872867.htm` | full |
| 2023 | 2024-03-14 | `/zhengwuxinxi/caizhengxinwen/202403/t20240314_3930581.htm` | full |
| 2024 | 2025-03-14 | `/zhengwuxinxi/caizhengxinwen/202503/t20250314_3959885.htm` | full |
| 2025 | 2026-03-06 | `/zhengwuxinxi/caizhengxinwen/202603/t20260306_3984742.htm` | **摘要 (abstract)** |

Fields read from each report: general public budget revenue / tax / non-tax / expenditure; the
stabilisation-fund adjustments (`调入资金及使用结转结余`, `补充中央预算稳定调节基金`) and the
`收入总量` / `支出总量` they produce; the national, central and local deficits; central revenue and
central 本级 expenditure by item; `一般性转移支付` and `专项转移支付`; the government fund budget
(including `国有土地使用权出让收入`, `专项债券筹集收入`, `超长期特别国债`); the state capital
operations budget; the social insurance fund budget (revenue, premium income, fiscal subsidy,
expenditure, surplus, `年末滚存结余`); and the year-end debt paragraph.

### cn_mof — MOF 财政收支情况, full-year edition (国库司)

`https://gks.mof.gov.cn/tongjishuju/…` — the December/full-year edition of the monthly release.
This is the only official source for **national** revenue by tax and **national** expenditure by
function (the budget report itemises the central government's share only).

| year | published | URL (on `gks.mof.gov.cn`) | tax items | functions | function coverage |
|---|---|---|---|---|---|
| 2012 | 2013-01-22 | `/tongjishuju/201301/t20130122_729462.htm` | 15 | 10 | 67% |
| 2013 | 2014-01-23 | `/tongjishuju/201401/t20140123_1038541.htm` | 13 | 10 | 67% |
| 2014 | 2015-01-30 | `/tongjishuju/201501/t20150130_1186487.htm` | 13 | 9 | 65% |
| 2015 | 2016-01-29 | `/tongjishuju/201601/t20160129_1661457.htm` | 14 | 8 | 63% |
| 2016 | 2017-01-23 | `/tongjishuju/201701/t20170123_2526014.htm` | 18 | 9 | 65% |
| 2017 | 2018-01-25 | `/tongjishuju/201801/t20180125_2800116.htm` | 17 | 8 | 56% |
| 2018 | 2019-01-23 | `/tongjishuju/201901/t20190123_3131221.htm` | 18 | 10 | 70% |
| 2019 | 2020-02-10 | `/tongjishuju/202002/t20200210_3467695.htm` | 18 | 10 | 71% |
| 2020 | 2021-01-28 | `/tongjishuju/202101/t20210128_3650522.htm` | 18 | 10 | 71% |
| 2021 | 2022-01-29 | `/tongjishuju/202201/t20220128_3785692.htm` | 18 | 10 | 70% |
| 2022 | 2023-01-30 | `/tongjishuju/202301/t20230130_3864368.htm` | 18 | 10 | 70% |
| 2023 | 2024-02-01 | `/tongjishuju/202402/t20240201_3928009.htm` | 18 | 10 | 70% |
| 2024 | 2025-01-24 | `/tongjishuju/202501/t20250124_3955083.htm` | 18 | 10 | 70% |
| 2025 | 2026-01-30 | `/tongjishuju/202601/t20260130_3982923.htm` | 18 | 10 | 70% |

Taxes carried (2025 list): 国内增值税, 国内消费税, 企业所得税, 个人所得税, 进口货物增值税和消费税,
关税, 出口退税 (a deduction), 城市维护建设税, 车辆购置税, 印花税 (with 证券交易印花税 as a sub-item),
资源税, 契税, 房产税, 城镇土地使用税, 土地增值税, 耕地占用税, 环境保护税, and a catch-all
车船税、船舶吨税、烟叶税等其他各项税收收入合计. Pre-2016 lists also carry 营业税 (abolished 2016).
Functions carried: 教育, 科学技术, 文化旅游体育与传媒, 社会保障和就业, 卫生健康, 节能环保, 城乡社区,
农林水, 交通运输, 债务付息 (plus 住房保障 and 公共安全 in the years MOF printed them).

### cn_mof — central-to-local transfers by province

《XXXX年中央对地方一般公共预算转移支付分地区情况汇总表》, published with each year's central budget on
`https://yss.mof.gov.cn/<year>zyczys/`. Two useful columns: the **executed** prior year and the
budget year's plan. Landed for executed years **2018, 2021, 2022, 2023, 2024, 2025** — 31 mainland
provinces each, joined on `cn_lib.prov_key()`. The 计划单列市 sub-rows (大连/宁波/厦门/青岛/深圳 and
their "（不含…）" parents) fail `prov_key()` and are dropped, so the provinces never double-count.
Column layout varies by edition (the 2024 edition prints four columns), so columns are addressed by
their header name, never by position.

### cn_debt — three MOF publications plus two labelled cross-checks

| source | what it gives | years landed |
|---|---|---|
| NPC budget report, year-end debt paragraph | 中央财政国债余额 and its limit; 地方政府债务余额 split 一般/专项 and its limit | central 2010, 2012–2025; local 2017–2025 |
| 《XXXX年和YYYY年中央财政国债余额情况表》 + the 地方政府一般/专项债务余额情况表, on `yss.mof.gov.cn/<year>zyczys/` | issuance, redemption, the 内债/外债 split, and the limit including any mid-year NPC adjustment | 2017–2026 (tables from the 2019, 2022, 2023, 2024, 2025 and 2026 budgets) |
| 《XXXX年12月地方政府债券发行和债务余额情况》, `yss.mof.gov.cn/zhuantilanmu/dfzgl/sjtj/` | full-year local issuance by type (一般/专项) and purpose (新增/置换/再融资), year-end balance split 政府债券 / 非政府债券形式存量政府债务, principal repaid and interest paid (2024+) | 2017–2022, 2024 |
| World Bank `GC.DOD.TOTL.GD.ZS` | **cross-check only** | 66 year slots, **0 non-null** — confirmed empty for China |
| IMF DataMapper `GGXWDG_NGDP/CHN` | **cross-check only, labelled "IMF estimate — NOT an official Chinese figure"** | 1995–2031 (37 points; 2031 and other forward years are IMF projections). 2025 = 99.2% of GDP, far above anything MOF publishes because the IMF perimeter includes units the Chinese budget does not consolidate |

Resulting combined series (亿元): central treasury balance 2010, 2012–2025 (67,527 → 412,318);
central limit every one of those years; central issuance/redemption 2018, 2021–2025; local balance
2017–2025 (164,707 → 548,231) with the 一般/专项 split throughout; local limit 2017–2024; local
issuance 2017–2019, 2021, 2022, 2024; 2026 carries the approved limits only.

## Reconciliation

`cn_mof`: **95 of 101 checks pass.** `cn_debt`: **60 of 60 pass.** Every result, pass or fail, is in
the slug's `_meta.notes` and on the year in `checks`. Nothing was adjusted to make a check pass; a
year with a failed check is marked `"suspect": true`.

| id | test | tolerance | result |
|---|---|---|---|
| R1 | revenue items (出口退税 subtracted) vs 税收收入 | 1% | pass 2016–2025 (2025: items sum to 176,363 vs 税收收入 176,363, +0.00%). **Fails 2012 (−3.51%), 2013 (−7.17%), 2014 (−9.30%), 2015 (−6.94%)** — those releases itemise only the large taxes and print no catch-all 其他各项税收 line, so the residual is detail MOF never published |
| R2 | 税收 + 非税 vs total revenue | 1% | pass, every year |
| E1 | expenditure functions vs total expenditure | subset — coverage reported | pass, every year; coverage 56–71% (2025: 10 functions = 200,730 of 287,395亿元 = 69.8%). The releases print 8–10 of the ~20 budget classes |
| C1 | central + local own revenue = national revenue | 1% | pass, every year (2024: 100,436 + 119,266 = 219,702 vs 219,702) |
| C2 | central own + local expenditure = national expenditure | 1% | pass, every year (2025: 43,034 + 244,361 = 287,395 vs 287,395) |
| D1 | report's own 收入总量 − 支出总量 = −deficit | 1% | pass 2012–2025. **Fails 2010 (−25%)** — the pre-2012 layout does not carry a national deficit sentence the parser can isolate, so the year is flagged rather than patched |
| D2 | (revenue + 调入资金) − (expenditure + 补充稳定调节基金) = −deficit | 1% | pass, except **2023 (+10.2%)**: that report states a third adjustment (5,000亿元 of 增发国债 carried into 2024) beyond the two named, which D1 confirms by closing exactly. Both adjustment sentences are quoted on the check |
| P1 | 31 provinces' executed transfers vs the report's 中央对地方转移支付 | 2% | pass all six years: 2018 −0.00%, 2021 −0.00%, 2022 −1.13%, 2023 −1.16%, 2024 −1.11%, 2025 −1.24% (the small residual is transfers the table does not allocate by region) |
| L1 | local 一般 + 专项 = local total | 1% | pass, 9 years |
| L2 | 政府债券 + 非政府债券存量 = local total | 1% | pass, 7 years |
| L3 | debt balance within the NPC limit | must hold | pass, 23 tests. 2023 central debt (300,326) is inside the **adjusted** limit 308,608, not the original 298,608 — the adjusted figure is the one tested and both are stored |
| X1 | same stock from two independent MOF publications | 1% | pass, 15 tests (e.g. 2024 local balance: report 475,371 vs December release 475,371) |
| F1 | balance(Y−1) + issuance − redemption = balance(Y), central treasury | 1% | pass, 6 tests (2024: 300,326 + 125,674 − 80,252 = 345,747 vs 345,724, +0.007%; the residual is FX revaluation of 外债) |

## NOT AVAILABLE

- **Ministry-level budgets (中央部门预算) are not machine-readable as a set, and `cn_departments` was
  not landed.** China does publish them — every central department posts its own 部门预算 each spring
  — but as **one PDF per department on that department's own site** (MOF's own is
  `bgt.mof.gov.cn/gongzuodongtai/202603/P020260326304311439963.pdf`), with no consolidated table of
  all departments' totals anywhere on `mof.gov.cn`. The nearest official consolidated artefacts are
  《XXXX年中央本级支出预算表》 and 《XXXX年中央本级基本支出预算表》, which are organised **by function,
  not by department**. A top-20 departments table would therefore have to be assembled by opening
  100-plus separate PDFs; it is not a compact official summary, so nothing was landed. What *is*
  landed instead: the budget report's 中央本级 expenditure items (外交, 国防, 公共安全, 教育, 科学技术,
  粮油物资储备, 债务付息 …) as `central_local.central_expenditure_items`, for 2012–2024.
- **No 2011 execution report.** MOF's 财政数据 listing jumps from the 2010 report to the 2012 one;
  《关于2011年中央和地方预算执行情况与2012年中央和地方预算草案的报告》 is not indexed anywhere reachable.
  2011 is therefore absent from `cn_mof` entirely, and `cn_debt` has no 2011 point.
- **The 2025 execution report is available only as the 摘要 (abstract).** MOF had not posted the full
  text at retrieval (2026-09-18); gov.cn's search API returns zero results for the title from this
  network. The abstract carries every aggregate, the central/local split, all four budgets and the
  debt paragraph, but **not** the central revenue-by-tax and central expenditure-by-function lists —
  hence `cenrev`/`cenexp` are empty for 2025. It is labelled `report_is_abstract: true`.
- **No national revenue/expenditure detail before 2012.** MOF's 财政收支情况 listing reaches
  2012-01-22 and no further, so 2010 has aggregates only (20 fields against 73–82 for recent years).
- **The 2012–2015 tax lists are incomplete by publication** (R1 above). The missing 3.5–9.3% is
  taxes MOF chose not to itemise (资源税, 房产税, 印花税 in some years, 烟叶税, 车船税 …); it is
  recorded as a shortfall, never plugged.
- **Expenditure by function is always a subset** — 8 to 10 of the roughly 20 budget classes, 56–71%
  of total expenditure. The classes MOF omits vary by year (公共安全 and 一般公共服务 disappear from
  the release after 2017; 住房保障 after 2018). The full 政府收支分类科目 breakdown exists only in the
  printed 《中华人民共和国XXXX年全国预算执行情况》 volume, which is not online in a parseable form.
- **Local government debt before 2017** is not in the budget reports: the local-limit regime began in
  2015 and the 2015/2016 reports print the central 国债余额 alone. The first year-end local balance
  MOF states is 2017 (164,706.59亿元).
- **December local-debt releases for 2023 and 2025 are not indexed.** MOF's monthly
  地方政府债券发行和债务余额情况 series is listed on `www.mof.gov.cn/gkml/caizhengshuju/` only for
  2017-11 → 2023-02, and on `yss.mof.gov.cn/zhuantilanmu/dfzgl/` only for the ten most recent months,
  which at retrieval ends at **2025-09**. So 2023 and 2025 have no December page, and the local
  issuance/bond-split detail is missing for those two years; their year-end stocks still come from
  the budget report and the budget tables, which agree (X1).
- **The 2015–2018, 2020 and 2021 central-budget portals list no tables.** `yss.mof.gov.cn/<y>zyczys/`
  answers 200 for those years but renders its table list client-side, so the 国债余额情况表 for those
  budgets could not be read; the 2019, 2022, 2023, 2024, 2025 and 2026 portals do list them.
  Consequence: central issuance and redemption exist for 2018, 2021, 2022, 2023, 2024, 2025 only.
- **`yss.mof.gov.cn` and `gks.mof.gov.cn` return intermittent HTTP 502s** (the same URL succeeds on a
  later attempt). Both fetchers retry with backoff — up to 8 attempts — and record any page that
  still fails in `_meta.notes` rather than silently dropping it.
- **World Bank `GC.DOD.TOTL.GD.ZS` carries nothing for China** — 66 year slots, every value null,
  confirmed at run time. There is no World Bank central-government-debt series for CHN to compare
  against; MOF's own 国债余额 is the only figure.
- **LGFV debt (城投/融资平台) is not published.** No official aggregate of local government financing
  vehicle debt exists, and nothing in this lane stands in for one. The only related official
  disclosure is the **hidden debt** (隐性债务) under resolution, which the budget reports give as
  policy prose rather than as a budget line — the 2024 report says the total local governments must
  clear by end-2028 fell from 14.3万亿元 to 2.3万亿元 after the 6万亿元 limit increase. Prose figures
  in 万亿元 are not extracted into `cn_debt`; they stay in the report text, which the fetcher does
  not parse beyond the accounting paragraphs.
- **State-owned enterprise debt is not in this lane.** MOF publishes 全国国有及国有控股企业经济运行情况
  monthly (`zcgls.mof.gov.cn`) with SOE liabilities and gearing; it is a different perimeter from
  government debt and was deliberately not merged into `cn_debt`. It is a candidate for a later lane.
- **Sub-national fiscal detail is limited to central transfers by province.** Provincial own revenue
  and expenditure are published by each province's own finance bureau, not by MOF, and there is no
  national machine-readable compilation; the NBS yearbook route is covered (and its limits recorded)
  in `docs/cn/SOURCES_MACRO.md`. The by-province transfer table landed here is the only sub-national
  fiscal series in this lane.
- **Final accounts (决算) were not landed.** 《国务院关于XXXX年中央决算的报告》 is published each June
  and is reachable (the 2025 edition is at
  `/zhengwuxinxi/caizhengxinwen/202606/t20260629_3992419.htm`); it restates the executed year on a
  final basis, a few tenths of a percent from the March report. The March reports are used throughout
  for one consistent vintage; mixing the two would break the year-on-year growth rates MOF prints.
- **Deficit ratio (赤字率) is not extracted for the executed year.** The reports state it for the
  *plan* year, not the year just ended. The executed-year ratio is a division by GDP and is left to
  the builder, which has the NBS GDP from `cn_communique` / `cn_macro`; it is not invented here.
