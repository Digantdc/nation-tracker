# Lane B (ethnicity) — source log

Three fetchers under `pipeline/cn/sources/`, run with `SGNT_COUNTRY=cn`:
`cn_ethnic_2010.py` · `cn_ethnic_2020.py` · `cn_autonomous_areas.py`.
The shared ethnic register (56 recognised nationalities in census order, verbatim Chinese ↔ standard
official English, plus the census residual categories) lives in `cn_ethnic_2010.ETHNIC_EN` and is
imported by the other two, so one spelling of every group name is used across the lane.

**The two censuses are published very differently.** 2010 is HTML tables (`pandas.read_html`, clean).
2020 is JPG images only — every 2020 figure was read off the image by eye, carries
`method: "transcribed-from-image"` with the image URL, and was then reconciled against arithmetic the
source itself prints. **No figure was adjusted to make a check pass**; a failure would be kept and the
payload flagged `suspect`. All 37 checks across the three slugs pass, so nothing is flagged.

**Bases differ between a census tabulation and its communiqué** and neither lane silently reconciles
them. The tabulations count the census-registered population of the 31 mainland regions; the
communiqués add servicemen (and, in 2010, persons of undetermined usual residence). Both bases are
stored in `headline`, with the difference explained in `_meta.notes`.

| slug: payload key | publisher | endpoint | cadence | coverage | rows |
|---|---|---|---|---|---|
| `cn_ethnic_2010`: `region_ethnic_sex` — 1-6 各地区分性别、民族的人口, **4 residence cuts** | NBS 《中国2010年人口普查资料》 | stats.gov.cn/sj/pcsj/rkpc/6rp/html/A0106a.htm (+ b/c/d) | Decennial census | 2010; 全国 + 31 regions × 59 groups × total/male/female × total/urban/town/rural | 7,552 |
| `cn_ethnic_2010`: `ethnic_age_sex` — 2-1 全国各民族分年龄、性别的人口 | NBS | …/html/A0201.htm | Decennial | 2010; 59 groups × 122 age rows (总计 + 21 five-year bands + single years 0–99) | 7,198 |
| `cn_ethnic_2010`: `ethnic_education_sex` — 2-2 …受教育程度的6岁及以上人口 | NBS | …/html/A0202.htm | Decennial | 2010; 59 groups × 8 attainment levels | 472 |
| `cn_ethnic_2010`: `ethnic_occupation_sex` — vol.2 2-2 全国各民族分性别、职业的人口 | NBS | …/html/B0202.htm | Decennial | 2010; 59 groups × 8 occupation categories | 472 |
| `cn_ethnic_2010`: `region_mixed_households` — 5-3 各地区家庭户中民族混合户户数, **4 residence cuts** | NBS | …/html/A0503a.htm (+ b/c/d) | Decennial | 2010; 全国 + 31 regions × single/2/3/4+-ethnicity households | 128 |
| `cn_ethnic_2010`: `ethnic_register` | this lane | — | — | 56 recognised nationalities + 2 residual categories, zh ↔ en | 58 |
| `cn_ethnic_2010`: `communique` | NBS 六普主要数据公报（第1号） | stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1901997.html | Decennial | 2010 Han / minority sentence, verbatim (cross-check only) | 1 |
| `cn_ethnic_2020`: `national_ethnic` (also aliased `national_by_ethnic`, the name `build_ethnicity.py` looks for) — 2-1 全国各民族人口及比重 | NBS 《中国人口普查年鉴-2020》 | stats.gov.cn/sj/pcsj/rkpc/7rp/zk/html/A0201.jpg | Decennial census | 2020; 59 rows × total/male/female/share % | 59 |
| `cn_ethnic_2020`: `region_ethnic` — 1-4 各地区分性别、民族的人口 | NBS | …/html/A0104.jpg | Decennial | 2020; 全国 + 31 regions × 59 groups (**complete grid**); male/female for 合计/汉族/蒙古族/回族 only; + a derived 少数民族 row per region | 1,920 |
| `cn_ethnic_2020`: `region_mixed_households` — 5-3 各地区家庭户中民族混合户户数 | NBS | …/html/A0503.jpg | Decennial | 2020; 全国 + 31 regions × single/2/3/4+-ethnicity households + shares | 32 |
| `cn_ethnic_2020`: `change_vs_2010_derived` | this lane (derived) | — | — | 2010 → 2020 level and % change per group, joined on the Chinese name | 59 |
| `cn_ethnic_2020`: `communique` | NBS 第七次全国人口普查公报（第二号）四、民族人口 | stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1902002.html | Decennial | 2020 Han 1,286,311,334 / minorities 125,467,390, verbatim | 1 |
| `cn_autonomous_areas`: `areas` — 民族自治地方 | State Ethnic Affairs Commission (NEAC) | neac.gov.cn/seac/ztzl/mzzzdf/index.shtml | Standing list, undated | 5 autonomous regions + 30 autonomous prefectures + 120 autonomous counties/banners across 20 of the 31 mainland regions, each with province key and titular groups | 155 |

## How the 2020 images were read

`A0201.jpg` (476 × 2127 px) was read in three vertical strips at 2× scale.
`A0503.jpg` (847 × 1478 px) in two strips at 1.8×.

`A0104.jpg` is 15,295 × 1,455 px and needed a method. Its column grid was measured
programmatically: a 72 px region-name column, then **59 blocks of exactly 258 px**, each holding
小计 / 男 / 女 right-aligned at offsets 83 / 169 / 255. Four composite tiles were built with PIL by
pasting the region-name column beside the 小计 sub-columns of 15 groups at a time, so each tile stayed
≤ 1,422 px wide and fully legible. **Column identity was pinned by the 全国 row**, which must equal the
A0201 national figure group by group — it did, on all 59, so no column can be misattributed.

The result is a **double-entry-checked 32 × 59 grid**: every region row sums to its printed 合计 *and*
every ethnic column sums to the printed national total. A single mis-read digit would break both that
cell's row and its column. None did — 1,888 cells, 0 discrepancies. Transcription confidence is
accordingly very high, and is evidence-backed rather than asserted.

## Reconciliation results (all pass)

**2010 — 15/15.** 1-6 全国合计 = 1,332,810,869 as printed · sum of the 58 ethnic columns = the region
total in all 32 regions · the 31 regions sum to the national row exactly · male + female = total on all
7,552 cells · urban + town + rural = total on all 1,888 cells · 2-1 group totals match 1-6 for all 59
groups · five-year age bands sum to each group total · education levels sum to each group's aged-6+
population · occupation categories sum to each group total · 5-3 components sum to family households in
all 128 region-rows and the regions sum to 401,934,196.

**2020 — 16/16.** A0201's 58 group rows sum to the printed 总计 on **all three** of total
(1,409,778,724), male (721,416,394) and female (688,362,330) · male + female = total on all 59 rows ·
all 39 printed shares match the share derived from the printed counts, and all 20 blank shares are
genuinely below 0.005 % · Han prints and derives 91.11 % · A0104 rows and columns both reconcile (above)
· male + female = total on all 128 sex-split cells · A0503 components sum to family households in all 32
regions, regions sum to 494,157,423, and all 128 printed shares match.

**Autonomous areas — 6/6.** Counts are exactly 5 / 30 / 120; every area resolves to a province in
`cn_lib.PROVINCES`; the three 自治旗 are present and all in Inner Mongolia; every area names a titular
group except 隆林各族自治县 and 龙胜各族自治县, which are 各族 (multi-ethnic) by name.

## Base differences (recorded, not reconciled away)

| | tabulation base | communiqué base | why |
|---|---|---|---|
| 2010 | 1,332,810,869 (Han 1,220,844,520 = 91.60 % derived) | 1,339,724,852 (Han 1,225,932,641 = 91.51 % printed) | communiqué adds servicemen and persons of undetermined usual residence — 6,913,983 people, of whom 5,088,121 Han |
| 2020 | 1,409,778,724 (Han 1,284,446,389 = 91.11 %) | 1,411,778,724 (Han 1,286,311,334 = 91.11 %) | communiqué adds the 2,000,000 servicemen, tabulated separately in 附录 1-2 中国人民解放军现役军人的民族构成; the Han share is 91.11 % on both |

So the headline the lane can state without qualification: **Han 91.11 %, minorities 8.89 %
(125,467,390) in 2020**; minorities grew 10.26 % over the decade against 4.93 % for the Han
(communiqué basis, both figures printed). On the tabulation basis the fastest-growing groups above a
million are Bouyei +24.6 %, Dong +21.4 %, Yao +18.4 % and Miao +17.4 %, and the only large group to
shrink is the Korean minority at −7.0 % — all `change_vs_2010_derived`, i.e. derived here, not printed.

## NOT AVAILABLE

- **2020 region × ethnic × sex beyond four groups.** `A0104.jpg` does print 男/女 for all 59 groups, but
  only 合计 / 汉族 / 蒙古族 / 回族 were transcribed (the four leftmost blocks). The other 55 columns carry
  the 小计 total only. Recoverable by the same tiling method if wanted; not done here.
- **2020 ethnic × age × sex (`A0202.jpg`, 15,740 × 958 px) — not transcribed.** It is not a single
  legible image, so per the lane brief it was skipped. Its 2010 twin *is* in the data
  (`ethnic_age_sex`, 7,198 rows), so age structure by ethnic group exists for 2010 but not 2020. The
  tiling method above is proven and would recover it in about four more tile reads.
- **2020 ethnic × education (`A0203.jpg`), ethnic × migration (`A0204.jpg`), and the whole of volume 2
  by ethnic group — industry `B0201`, occupation `B0202`, main source of livelihood `B0203`, marital
  status `B0204`, age at first marriage `B0205`, births by parity `B0206`, children ever born/surviving
  `B0207` — not transcribed.** All are images. The 2010 equivalents of education and occupation are in
  the data; industry, livelihood, marriage and fertility by ethnic group are absent for both years.
- **2020 urban / town / rural cuts not transcribed** (`A0104a/b/c.jpg`, `A0201a/b/c.jpg`,
  `A0503a/b/c.jpg`). The 2010 equivalents are in the data for both 1-6 and 5-3.
- **Ethnic composition of PLA servicemen** (2020 附录 1-2 `fu0102.jpg`) not transcribed. This is the
  2,000,000-person gap between the tabulation base and the communiqué base.
- **No ethnicity between censuses.** The annual NBS releases (Statistical Communiqué, Statistical
  Yearbook, the 1 % population sample surveys) publish no breakdown by ethnic group, so this lane has
  exactly two observations — 2010 and 2020 — and cannot produce an annual series. Nothing was
  interpolated.
- **Hong Kong, Macao and Taiwan are outside every table here.** NBS tabulates the 31 mainland regions;
  the SARs run their own censuses (different ethnicity concepts entirely) and Taiwan is not covered by
  NBS statistics. `cn_lib.PROVINCES` carries them, but no ethnic row does.
- **No sub-provincial ethnic detail.** The census tabulations published on stats.gov.cn stop at the
  province; prefecture- and county-level ethnic counts appear only in the printed volumes and in
  provincial yearbooks, neither of which is fetchable here.
- **`data.stats.gov.cn` (the NBS data portal and its API) returns 403 WAF `UrlACL` from this network**
  in both browser and curl, so the machine-readable route to any of the above is closed; everything in
  this lane came off the static publication pages instead.
- **The 2010 tabulation's `.xls` twins were not used** — reading them needs `xlrd`, which is not
  installed. The HTML table pages carry identical figures and were parsed instead.
- **The NEAC autonomous-areas page carries no date, no division codes, no population and no
  establishment date** — names only. The province and titular-group columns in `cn_autonomous_areas`
  are derived by splitting the printed name, not published as separate fields. Treat the list as the
  standing register, not a dated snapshot.
- **Not used as data anywhere in this lane:** Wikipedia, Baidu Baike, Ethnologue, news sites, and the
  Alibaba DataV boundary file (which is not an official publication).
