# China Lane H (`cn_politics`, `cn_defence`, `cn_targets`) — source log

Three raw slugs, written by `pipeline/cn/sources/*.py` and run with `SGNT_COUNTRY=cn`:

| slug | what it is | file |
|---|---|---|
| `cn_politics` | NPC deputy composition for three convocations, the CPC's annual party-statistics communiqué 2013→2025, the CPPCC's 14th committee, the State Council register, and the constitutional count of provinces | `data/cn/raw/cn_politics.json` |
| `cn_defence` | the 国防支出 line of the central budget 2018→2026, defence expenditure 2010→2017 as reported to the UN, the 2019 white paper's force-size statements, and UN peacekeeping | `data/cn/raw/cn_defence.json` |
| `cn_targets` | the 14th and 13th Five-Year Plan main-indicator tables, the NDRC's own 13th-plan outcome report, and the annual Government Work Report targets 2019→2026 | `data/cn/raw/cn_targets.json` |

**Publisher rule.** Everything here is a primary government or Party publication: gov.cn (State
Council), npc.gov.cn (National People's Congress), 12371.cn / news.12371.cn (共产党员网, the
Organisation Department of the CPC Central Committee's own outlet), ndrc.gov.cn, stats.gov.cn,
cppcc.gov.cn. `www.scio.gov.cn` (the State Council Information Office, publisher of the defence
white papers) answers 521 from this network, so the **gov.cn copies of the same white-paper texts**
are used and labelled as such. No news site, encyclopaedia or foreign database is used as data.

**Reachability notes (probed 2026-09-18).** `www.npc.gov.cn` serves over **http** only — an https
request fails at the TLS handshake, so every npc.gov.cn URL in these fetchers is `http://`.
`www.gov.cn/guowuyuan/*` returns 403 to this network, but `www.gov.cn/gwyzzjg/` (the same State
Council organisation register) returns 200 and is what `cn_politics` parses. `bgt.mof.gov.cn` (the
Ministry of Finance's NPC-service portal, which keeps the full budget-report texts) answers **502
intermittently**; `cn_defence` lists gov.cn / npc.gov.cn copies as fallbacks for the years that have
one, retries, and records any year it could not land in `_meta.notes`.

**Quotes.** Every extracted figure carries `quote`, the printed Chinese sentence it came from. The
CMS pads tokens with whitespace; the fetchers strip that, which restores the sentence as printed.

**Units.** Kept as published — 万名 (10,000 people), 万个 (10,000 organisations), 亿元 (100 million
yuan), 万亿斤, 亿吨标准煤, %, ‰. The single derived number in the lane is the tonnage equivalent of a
grain target, which is labelled `derived: true` with its derivation.

---

## Register

### `cn_politics`

| block | publisher | URL | cadence | coverage | rows |
|---|---|---|---|---|---|
| NPC deputies, 14th | NPC Credentials Committee, 中国人大网 | `http://www.npc.gov.cn/npc/c2/c30834/202302/t20230224_423657.html` | per convocation | elected 2023 | 10 fields |
| NPC deputies, 13th | NPC Credentials Committee, 中国人大网 | `http://www.npc.gov.cn/npc/c2/c30834/201905/t20190521_279515.html` | per convocation | elected 2018 | 10 fields |
| NPC deputies, 12th | NPC Credentials Committee report as released, 中国人大网 (gov.cn copy as fallback) | `http://www.npc.gov.cn/zgrdw/huiyi/cwh/1131/2013-02/27/content_1758883.htm` | per convocation | elected 2013 | 10 fields |
| NPC Standing Committee leadership | 中国人大网 front page block | `http://www.npc.gov.cn/` | standing page | 14th NPCSC | 16 named |
| CPPCC National Committee | 中国政协网 | `http://www.cppcc.gov.cn/zxww/2023/01/18/ARTI1674006413630230.shtml` | per committee | 14th, 2023 | 6 fields |
| CPC party statistics | Organisation Department of the CPC Central Committee, 共产党员网 | `https://news.12371.cn/dzybmbdj/zzb/dntjgb/` (column index; each edition fetched from it) | annual, published 30 June | 2013→2025 year-ends + the 2021-06-05 centenary snapshot (**no 2020 year-end edition exists**) | 13 editions, up to 34 fields each |
| State Council register | State Council, 国务院组织机构 | `https://www.gov.cn/gwyzzjg/` | standing page | current | 67 bodies |
| Provincial-level divisions | State Council, 国情 / 中华人民共和国行政区划 | `https://www.gov.cn/guoqing/2005-09/13/content_5043917.htm` | standing page | current | 1 counting sentence |

**Deputy composition landed** (each with its printed sentence):

| | 12th (2013) | 13th (2018) | 14th (2023) |
|---|---|---|---|
| Deputies | 2,987 | 2,980 | 2,977 |
| Women | 699 (23.40%) | 742 (24.90%) | 790 (26.54%) |
| Ethnic minority | 409 (13.69%) | 438 (14.70%) | 442 (14.85%) |
| Front-line workers and farmers | 401 (13.42%) | 468 (15.70%) | 497 (16.69%) |
| Professional/technical | 610 (20.42%) | 613 (20.57%) | 634 (21.30%) |
| Party/government cadres | 1,042 (34.88%) | 1,011 (33.93%) | 969 (32.55%) |
| Re-elected | 1,027 (34.38%) | 769 (25.81%) | 797 (26.77%) |
| Returned overseas Chinese | 35 | 39 | 42 |
| Electoral units | 35 | 35 | 35 |

Every printed share is re-computed from the printed level and the total; all pass, and the result of
each check is stored on the convocation as `checks`.

**CPC membership** — 13 editions, 2013→2025 (2018: 90.594m members, 24.665m women 27.2%, 4.610m
grassroots organisations; 2024: 100.271m members, 30.995m women 30.9%, 7.734m ethnic-minority 7.7%,
5.250m grassroots organisations, 2.131m admitted; 2025: 101.286m, 31.914m women 31.5%). Each edition
lands the sex/ethnicity/education split, eight age bands, eight occupational groups, the intake and
its composition, applicants and activists, and the local-committee counts. Three reconciliations run
per edition and are stored on it: age bands sum to the total, occupations sum to the total, and
基层党委 + 总支部 + 支部 sums to 基层组织. All pass for every edition where the release prints the
full set.

**State Council register** — 26 constituent departments, 1 special organisation (SASAC), 14
organisations directly under, 1 administrative office, 7 public institutions, 17 state
administrations under a ministry, plus the General Office: 67 bodies. `name_zh` is scraped;
`name_en` comes from a fixed translation table inside `cn_politics.py` (each body's own official
English name) and is never scraped — the file says so in `state_council.name_en_note`.

### `cn_defence`

| block | publisher | URL | cadence | coverage | rows |
|---|---|---|---|---|---|
| Budget report, 2019–2023 | Ministry of Finance, 财政部服务全国人大代表网络平台 | `http://bgt.mof.gov.cn/zhuantilanmu/rdwyh/ysjs/zyzfyjs/…` | annual (March) | outturn N−1 + budget N | 5 reports |
| Budget report, 2024 & 2026 | report to the NPC, 中国人大网 | `http://www.npc.gov.cn/npc/c2/kgfb/202403/t20240313_436009.html`, `…/202603/t20260316_453265.html` | annual | outturn N−1 + budget N | 2 reports |
| Budget report, 2025 | report to the NPC, 中国政府网 | `https://www.gov.cn/yaowen/liebiao/202503/content_7013431.htm` | annual | outturn 2024 + budget 2025 | 1 report |
| Defence expenditure by category 2010–2017 | 2019 white paper 表2, image | `https://www.gov.cn/zhengce/2019-07/24/W020220426683998588928.jpg` | one-off | 2010–2017 | 8 years |
| Defence expenditure vs GDP and fiscal spending 2012–2017 | 2019 white paper 表3, image | `…/W020220426683998940890.jpg` | one-off | 2012–2017 | 6 years |
| Force size, structure, spending principles | 《新时代的中国国防》(2019), gov.cn copy | `https://www.gov.cn/zhengce/2019-07/24/content_5414325.htm` | one-off | 2019 | 9 figures + 4 statements |
| UN peacekeeping missions 表8 | 2019 white paper, image | `…/W020220426684003441930.jpg` | one-off | to Dec 2018 | 5 missions |
| UN peacekeeping, 30 years | 《中国军队参加联合国维和行动30年》(2020), gov.cn copy | `https://www.gov.cn/zhengce/2020-09/18/content_5544398.htm` | one-off | to Aug 2020 | 7 figures |
| Serving military personnel | NBS, 第七次全国人口普查公报（第三号）地区人口表 | `https://www.stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1902003.html` | decennial | 2020-11-01 | 2,000,000 |

**The defence-expenditure series is two measures, not one**, and `_meta.notes` says so: 2010–2017 is
China's national defence expenditure as reported to the UN (5,333.37 → 10,432.37 亿元), while 2018
onwards is the 国防支出 line of the **central** general public budget as printed in the annual budget
report (2018 outturn 11,069.70 亿元 → 2026 budget 19,095.61 亿元, +7.0%). They overlap in concept but
are compiled differently and the white-paper table stopped after 2017. `expenditure_series` keeps
them in separate fields with the source URL on each point.

Image transcriptions are reconciled: in 表2 the three components sum to the printed total for all
eight years; in 表3 the printed GDP share reproduces from the printed levels for all six years, and
the 表3 total matches 表2 for every overlapping year. Each result is stored on the row.

Officially stated force figures: 2,000,000 active service personnel after the reform, a 300,000
reduction, 4,000,000+ cut cumulatively since 1978, 7 military area commands replaced by 5 theater
commands; defence spending 1.26% of GDP and 5.14% of state fiscal expenditure in 2017 (5.43% and
17.37% in 1979). Peacekeeping: 24 operations / 39,000+ person-deployments / 13 dead (to Dec 2018);
25 operations / 40,000+ person-deployments / 16 dead / 2,521 deployed in Aug 2020 / an 8,000-strong
standby force.

### `cn_targets`

| block | publisher | URL | cadence | coverage | rows |
|---|---|---|---|---|---|
| 14th Five-Year Plan main indicators | 十四五规划纲要 专栏1, image inside the outline | `https://www.gov.cn/xinwen/2021-03/13/content_5592681.htm` (image `…/W020220405479603241833.jpg`) | per plan | 2020 base → 2025 target | 20 indicators |
| 13th Five-Year Plan main indicators | 十三五规划纲要 专栏2, image inside the outline | `https://www.gov.cn/xinwen/2016-03/17/content_5054992.htm` (image `…/W020220405088054244886.jpg`) | per plan | 2015 base → 2020 target | 25 indicators / 33 rows |
| 13th plan outcomes | NDRC 规划司, 总结评估之28 主要指标完成情况 | `https://www.ndrc.gov.cn/fggz/fzzlgh/gjfzgh/202112/t20211225_1309642_ext.html` | one-off (2021-12-25) | all 25 indicators | 25 sections |
| Government Work Report targets | State Council, to the NPC | 2019 `gov.cn/premier/2019-03/16/content_5374314.htm` · 2020 `gov.cn/gongbao/content/2020/content_5517495.htm` · 2021 `…/2021-03/12/content_5592671.htm` · 2022 `…/2022-03/12/content_5678750.htm` · 2023 `…/2023-03/14/content_5746704.htm` · 2024 `gov.cn/yaowen/liebiao/202403/content_6939153.htm` · 2025 `…/202503/content_7013163.htm` · 2026 `npc.gov.cn/npc/c2/c30834/202603/t20260316_453264.html` | annual | 2019–2026 | 5–7 targets/year |

Every row of both plan tables carries the plan's own 属性 column as `binding` (约束性 = binding on
government, 预期性 = anticipatory) and the plan's own wording for the five-year column — 〔x〕/[x] a
five-year cumulative, `>x` a floor, `<x` a ceiling, and a phrase such as 与GDP增长基本同步 meaning no
number was set. The 14th plan's 2020 base is itself an official statement of the 2020 outturn, and
for the four indicators in both tables `outcome_bridge` puts the 13th plan's 2020 target beside it
(urbanisation 60.0 target vs 60.6; mean schooling 10.8 vs 10.8; pension coverage 90 vs 91; forest
cover 23.04 vs 23.2 — all met).

**Outcomes are not stored in this slug.** Each annual target carries `communique_key`, naming the
field in `cn_communique` (the NBS annual statistical communiqué, landed by the macro lane) that the
builder should compare it with:

| target | `communique_key` |
|---|---|
| `gdp_growth_pct` | `gdp_growth_pct` |
| `cpi_change_pct` | `cpi_change_pct` |
| `urban_unemp_pct` | `urban_unemp_pct` |
| `urban_new_jobs_10k` | `urban_new_jobs_10k` |
| `grain_output_trillion_jin` | `grain_output_10k_t` |
| `energy_intensity_change_pct` | `energy_intensity_change_pct` |
| `urban_registered_unemp_pct`, `co2_intensity_change_pct`, `deficit_ratio_pct` | *none* — no communiqué counterpart |

---

## NOT AVAILABLE

**Politics**

- **No competitive national elections and no vote-share data.** China holds no direct national
  election. NPC deputies are elected **indirectly**, by the people's congresses of the 31 provinces,
  autonomous regions and municipalities, by election committees in Hong Kong and Macao, by a
  consultative electoral conference for Taiwan-province deputies, and by the armed forces' own
  deputy congresses — 35 electoral units in all, as each credentials report states. There is no
  votes-cast, vote-share, turnout, margin or contested-seat statistic to land, and none is estimated.
- **No published opinion polling.** No government or Party body publishes a national opinion,
  approval or voting-intention series.
- **Village and township election statistics — checked, not found as a series.** Pages actually
  checked on 2026-09-18: the State Council 国情 index `https://www.gov.cn/guoqing/` and its
  行政区划 page `https://www.gov.cn/guoqing/2005-09/13/content_5043917.htm` (constitutional tiers,
  CPPCC and 民主党派 pages — no grassroots-election statistics); the NPC's Credentials Committee
  column `http://www.npc.gov.cn/npc/c2597/c5888/` and its `index_1/2/3` pages (qualification reports
  for **national** deputies only); the China Statistical Yearbook 2024 index
  `https://www.stats.gov.cn/sj/ndsj/2024/indexch.htm` (no 选举 / 基层群众自治 chapter). The
  department responsible for village-committee elections under the 中华人民共和国村民委员会组织法 is
  the Ministry of Civil Affairs, but **`www.mca.gov.cn` does not resolve from this network** (DNS
  failure), so what it publishes could not be established — an unchecked source, not a confirmed
  absence.
- **NPC Standing Committee total size.** The roll of 委员 is published as a name list in the
  全国人民代表大会公报, not as a count on any reachable npc.gov.cn page. Only the leadership block is
  landed (1 chairman + 14 vice-chairpersons + 1 secretary-general = 16 named); `members_total` is
  null, not estimated.
- **CPPCC composition beyond the formation article.** The 34 sectoral groups (界别) are listed by
  name in the 委员名单 but the number is not printed as a figure in any reachable cppcc.gov.cn page,
  and there is no official table of members by group, sex or ethnicity. Landed: 2,172 members, 852
  CPC / 1,320 non-CPC, mean age 56.6, 2,037 university-educated, 125 academicians.
- **No 2020 year-end CPC party-statistics communiqué exists.** The Organisation Department's 2021
  release is dated 截至2021年6月5日 (the centenary snapshot) and covers 2020-01-01 → 2021-06-05 for
  members admitted. The 2020 year-end membership total was never published: it is a hole in the
  series, not a fetch failure. Both the centenary snapshot and the 2021 year-end edition are landed,
  keyed `2021-06-05` and `2021`.
- Editions before 2016 print a shorter communiqué; the fields they omit (ethnic-minority and
  education splits, age bands, some occupational groups) are listed per edition in `not_found`.

**Defence**

- **Order of battle** — no unit list, formation inventory or garrison map is published.
- **Equipment counts** — no official inventory of aircraft, ships, tanks, missiles or satellites;
  the white papers name types, never quantities.
- **Conscription intake** — the annual number conscripted is not published by the Ministry of
  National Defence, the State Council or the NBS.
- **Nuclear arsenal** — no warhead count, delivery-system count or fissile-material inventory.
- **Per-service personnel** — the 2019 white paper says army strength was cut sharply, air-force
  strength held steady and navy and rocket-force strength increased, with no figure for any service.
  Only the 2 million total is published.
- **Defence expenditure by category after 2017** — the 人员生活费 / 训练维持费 / 装备费 split was last
  published for 2010–2017; later years have only the single budget line.
- **Military expenditure on the SIPRI definition** is not re-fetched here: it is in `cn_macro` as
  World Bank indicator `MS.MIL.XPND.GD.ZS`. China's own GDP-share figures (1.26% for 2017) come from
  the white paper and are **not the same measure**.
- `www.scio.gov.cn`, the white papers' own publisher, answers 521 from this network; the gov.cn
  copies of the same texts are used and labelled.

**Targets**

- Both plan main-indicator tables exist on gov.cn **only as images** inside the plan outlines; there
  is no machine-readable table and no CSV. Both are transcribed, labelled
  `method: "transcribed-from-image"` with the image URL, and reconciled.
- **No official mid-plan indicator table for the 14th plan.** The 2023 mid-term evaluation report to
  the NPC Standing Committee is a narrative and does not print the 20 indicators with their 2023
  values, so only the plan's own targets are landed.
- The NDRC's annual 计划报告 carries a fuller annual indicator list than the Government Work Report;
  it is not landed by this slug.
- **2020 set no GDP growth target.** The report says so explicitly
  (我们没有提出全年经济增速具体目标…), and the sentence is stored as `gdp_target_note` rather than a
  null value with no explanation.
- Several plan indicators (patents, pension coverage, life expectancy, nursery places) never appear
  in a Government Work Report, so they can be read against the plan but not against an annual promise.
- `urban_new_jobs_10k` and `grain_output_10k_t` are named as `communique_key`s even though the
  current `cn_communique` field list does not yet carry them. A missing counterpart is a gap on the
  communiqué side, not a target that was never set.
