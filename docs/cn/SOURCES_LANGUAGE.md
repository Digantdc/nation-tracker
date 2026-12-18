# Lane C (languages) — source log

Fetchers: `pipeline/cn/sources/cn_putonghua.py`, `cn_ethnic_languages.py`, `cn_literacy.py`
(run with `SGNT_COUNTRY=cn`). Raw output: `data/cn/raw/cn_putonghua.json`,
`cn_ethnic_languages.json`, `cn_literacy.json`.

**The one thing to know about Chinese language data: the census does not ask a language question.**
There is no census item for mother tongue, home language, dialect, or Putonghua ability — not in
2010, not in 2020. Everything the state publishes about language comes from two places instead:

1. **Sample surveys** run by the Ministry of Education / State Language Commission (国家语委) —
   the 中国语言文字使用情况调查 (fieldwork 1999–2001) and the 全国普通话普及情况抽样调查 (2020).
   Two surveys, twenty years apart, with different question wording.
2. **Prose descriptions** in policy documents and ministry overview pages — "56 ethnic groups, close
   to a hundred languages, some thirty scripts in current use" and the like.

The nearest census-based proxy is literacy (文盲人口 = persons aged 15+ who cannot read), which is
about reading, not about which language anyone speaks. That is what `cn_literacy` lands.

Every figure in this lane is stored next to the sentence it was read from. `cn_putonghua` re-reads
each government page at run time and records whether the quote is still on it (`verified`); the last
run re-found **29 of 29**. Numbers read off images carry `method: "transcribed-from-image"` and are
reconciled before they are kept.

## Register

| slug: payload key | publisher | endpoint | cadence | coverage | rows |
|---|---|---|---|---|---|
| cn_putonghua: putonghua_rate | MoE / 国家语委 | moe.gov.cn (5 pages), gov.cn | Ad-hoc (2 surveys in 20 years) | 2000, 2012, 2020 national; 2000 urban; 2020 三区三州 + Guangxi | 7 |
| cn_putonghua: targets | MoE / 国家语委 / 国务院办公厅 | moe.gov.cn/srcsite/A18/s7066/202201/t20220106_592708.html + 202309/t20230907_1078854.html | Five-year plan | 2025 targets, national + ethnic-minority areas | 3 |
| cn_putonghua: province_distribution_2020 | 中国政府网 / MoE | gov.cn/zhengce/2022-01/11/content_5667564.htm | One-off | 2020, 31 provinces as counts per band (no per-province values published) | 2 |
| cn_putonghua: survey2000_breakdown | MoE / 国家语委 | moe.gov.cn/s78/A18/s8357/moe_808/tnull_10533.html | One-off (2004 release) | 2000 — dialect / minority-language / age / education / setting / pinyin / standard-character rates | 10 |
| cn_putonghua: dialect_area_2000 | MoE / 国家语委 | moe.gov.cn/publicfiles/.../image/2735.jpg (图6) | One-off | 2000, 11 Han dialect areas — **5 legible, 6 not** | 11 |
| cn_putonghua: language_counts | MoE, 国家民委 | moe.gov.cn (概况 2021, 语言政策与语言立法), neac.gov.cn/seac/xxgk/201704/1073893.shtml | Ad-hoc | counts of groups / languages / scripts / dialect groups, as prose | 7 |
| cn_ethnic_languages: ethnic_groups | 国家民族事务委员会 (NEAC) | neac.gov.cn/seac/ztzl/zgmzjs/index.shtml → 56 × `<group>/gk.shtml` (+ `lsyg`/`fsxg`/`fzxz` fallbacks) | Static reference pages | all 56 ethnic groups | 56 |
| cn_ethnic_languages: (family cross-check) | MoE | moe.gov.cn/jyb_xxgk/xxgk/neirong/fenlei/sxml_zwgk/yuyanwenzi/202610/t20261023_1455676.html (page dated 2026-11-20; the 2021 edition at jyb_sjzl/wenzi/202108/t20210827_554992.html is 404 since 2026-10-17) | Static | 58 language→family entries parsed from the 语言的系属 section (one paragraph per family since the 2026 edition); used only where NEAC is silent (filled 1: 达斡尔族) | 1 |
| cn_ethnic_languages: (English names) | NBS | stats.gov.cn/sj/ndsj/2013/html/Z0113E.JPG (yearbook table 1-13, English edition) | Annual yearbook | 55 minority names, transcribed from the JPG; 汉族 = "Han" (pinyin, the table lists minorities only) | 56 |
| cn_literacy: by_region_2010 | NBS, 6th census | stats.gov.cn/sj/pcsj/rkpc/6rp/html/A0109a–d.htm | Decennial | 2010 × 31 provinces × 4 cuts (total / city / town / rural), sex-split + rates | 124 |
| cn_literacy: by_region_2020 | NBS, 7th census | stats.gov.cn/sj/pcsj/rkpc/7rp/zk/html/A0107.jpg | Decennial | 2020 × 31 provinces, total cut only, sex-split + rates | 31 |
| cn_literacy: national_rate_communique | NBS | stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1902006.html | Decennial | 2020 headline 文盲率 2.67% (and the 2010 comparison 4.08%) | 1 |

## The official figures, in one place

**Putonghua penetration (普通话普及率)**

| Year | Scope | Value | Source |
|---|---|---|---|
| 2000 | national | **53.06%** (能用普通话进行交际的人口比例) | [moe.gov.cn/s78/A18/s8357/moe_808/tnull_10533.html](http://www.moe.gov.cn/s78/A18/s8357/moe_808/tnull_10533.html) |
| 2000 | urban (城镇) | **66.03%** — "高出乡村21个百分点" (the rural value itself is never printed) | same page |
| 2012 | national | **70%** — "十年来，全国普通话普及率从70%提高到80.72%" | [moe.gov.cn/fbh/live/2022/54618/mtbd/202206/t20220628_641499.html](http://www.moe.gov.cn/fbh/live/2022/54618/mtbd/202206/t20220628_641499.html) |
| 2020 | national | **80.72%** — "比2000年的53.06%提高了27.66个百分点" | [moe.gov.cn/fbh/live/2021/53486/sfcl/202106/t20210602_534898.html](http://www.moe.gov.cn/fbh/live/2021/53486/sfcl/202106/t20210602_534898.html) |
| 2020 | 三区三州 (deeply impoverished areas) | **61.56%** | [moe.gov.cn/jyb_xwfb/xw_zt/moe_357/jyzt_2020n/2020_zt23/baodao/202009/t20200915_488008.html](http://www.moe.gov.cn/jyb_xwfb/xw_zt/moe_357/jyzt_2020n/2020_zt23/baodao/202009/t20200915_488008.html) |
| 2020 | **Guangxi** (the only province published) | **85.68%** — "超过全国普通话普及率近5个百分点，在西部地区排名首位"; also 83.03% of the 脱贫人口 can hold a daily conversation | [moe.gov.cn/.../06yywzsy_cfx/202206/t20220628_641538.html](http://www.moe.gov.cn/jyb_xwfb/xw_zt/moe_357/jjyzt_2022/2022_zt09/06yywzsy/06yywzsy_cfx/202206/t20220628_641538.html) |
| 2025 | national target | **85%** | [gov.cn/zhengce/2022-01/11/content_5667564.htm](https://www.gov.cn/zhengce/2022-01/11/content_5667564.htm), [moe.gov.cn/srcsite/A18/s7066/202201/t20220106_592708.html](http://www.moe.gov.cn/srcsite/A18/s7066/202201/t20220106_592708.html) |
| 2025 | ethnic-minority areas with a weaker base | **+6–10 pp, "接近或达到80%"** | same 实施方案; restated in the 2023 「一地一策」 notice |

The 2020 spread across provinces is published **only** as counts per band:

> 全国普通话普及率达到80.72%，但仍然存在普及不平衡不充分的突出问题，**16个省份的普通话普及率超过85%，
> 9个省份的低于80%（最低的不到50%）**。 — [gov.cn 政策解读](https://www.gov.cn/zhengce/2022-01/11/content_5667564.htm)

That leaves 6 provinces in the 80–85% band (arithmetic, **derived**, flagged as such in the raw file).
Which provinces sit in which band is not published.

**How many languages and scripts**

> 中国是一个多民族、多语言、多文种的国家，有**56个民族，近百种语言，30来种现行文字**。
> — MoE, [中国的语言政策与语言立法](http://www.moe.gov.cn/jyb_xwfb/xw_ft/moe_46/moe_1055/tnull_13925.html)

> 我国56个民族使用的语言分别属于**五大语系**：汉藏语系、阿尔泰语系、南岛语系、南亚语系和印欧语系 …
> 我国有**约30种文字** … 中华人民共和国成立前，有**21个少数民族**有自己的文字。
> — MoE, [中国语言文字概况（2021年版）](http://www.moe.gov.cn/jyb_sjzl/wenzi/202108/t20210827_554992.html)

> 我国55个少数民族中，除回族和满族通用汉语文外，其他**53个民族都有本民族语言，有22个民族共使用28种文字**。
> — 国家民委, [十三五少数民族语言文字工作规划答记者问](https://www.neac.gov.cn/seac/xxgk/201704/1073893.shtml)

These three official texts do not agree with one another (the MoE overview lists 满语 among the
Manchu-Tungusic languages while NEAC counts the Manchu as using Chinese; "近百种" vs the commonly
quoted "80多种"). All are stored verbatim; none is reconciled away.

**Illiteracy**

> 全国人口中，文盲人口（15岁及以上不识字的人）为 **37 750 200** 人 … **文盲率由 4.08% 下降为 2.67%**，
> 下降 1.41 个百分点。 — NBS, [第七次全国人口普查公报（第六号）](https://www.stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1902006.html)

Mind the denominator. The communiqué's 2.67% is illiterates over the **whole** population; the census
tabulation's own ratio on the same population — illiterates over the **15+** population — is 3.26%.
Both are kept, each with the definition its publisher printed. The communiqué's illiterate count also
exceeds the by-region tabulation by 46,183 (2020) and 465,709 (2010) because it includes servicemen
and persons whose usual residence could not be determined; that gap is recorded, not smoothed.

2020 range by province: 西藏 28.08% → 北京 0.89% (share of the 15+ population who cannot read);
the female rate exceeds the male rate in every single province (national 4.95% vs 1.62%).

## Reconciliation performed

* **2020 table 1-7 (transcribed from a JPG)** — 31 provinces sum **exactly** to the printed national
  totals for both 15+ population (1,156,394,786) and illiterates (37,704,017); male + female = total
  on all 32 rows; all 96 printed percentages reproduce from their own numerator and denominator.
* **2010 tables 1-9 / 1-9a / 1-9b / 1-9c (HTML)** — same four checks, all pass, 31/31 provinces each.
* **Putonghua** — 80.72 − 53.06 = 27.66, matching the publisher's own "提高了27.66个百分点".
* **Quotes** — 29/29 re-found on the live pages at run time.

## NOT AVAILABLE

- **Number of speakers per language or per dialect.** No census question, no official series, at any
  level, for any year. Checked: the 2010 census nav (`6rp/left.htm`, 456 table links) and the 2020
  census nav (`7rp/zk/left.htm`, 470 table links) — neither contains a language, mother-tongue or
  dialect table; the 2020 census tabulation reaches ethnicity (tables 2-1…2-3) and education, and
  stops there. The only officially published quantities are the counts of *languages* and *scripts*
  quoted above, plus the 2000 survey's ability shares. Not filled from Ethnologue/Wikipedia.
- **Han dialect distribution.** The MoE publishes the taxonomy — ten dialect groups (官话、晋、吴、闽、
  客家、粤、湘、赣、徽、平话土话) and the eight Mandarin sub-dialects — with **no speaker numbers, no
  shares and no map**. The 2000 survey's 图6 gives Putonghua ability *within* each dialect area, which
  is not the same thing, and only as a 500×316 JPG.
- **Mother tongue / home language by region.** Nothing published at any level. The 2000 survey's
  "at home / at work" figures (17.85% / 41.97% most often use Putonghua) are national only.
- **Putonghua penetration province by province.** Only the band counts (16 above 85%, 9 below 80%,
  lowest under 50%) and Guangxi's own 85.68%. Pages checked without finding a table: gov.cn 政策解读
  (content_5667564), MoE 答记者问 (t20220107_593035), the 实施方案 itself (t20220106_592708), the 2023
  「一地一策」 notice (t20230907_1078854), MoE 地方语言文字工作 index (`jyb_sjzl/s3165/`), and the MoE
  2022 语言文字事业 topic tree (`.../2022_zt09/06yywzsy/`), whose provincial sub-index carries only the
  five Guangxi pieces. `cq.gov.cn` (a Chongqing 2025-target page surfaced by search) was unreachable
  from this network on both http and https; `scopsr.gov.cn` likewise.
- **Results of the 2025 national language survey.** 新时代首次全国语言文字使用情况调查 was launched in
  April 2025 (fieldwork Jul–Aug 2025; 537 counties, 319,800 households, residents aged 15–69;
  [MoE launch page](http://www.moe.gov.cn/jyb_zzjg/huodong/202504/t20250410_1186807.html), NBS
  [statistical-survey-system approval](https://www.stats.gov.cn/fw/bmdcxmsp/bmzd/202410/t20241018_1957070.html)).
  **No results release was found on moe.gov.cn or gov.cn as at 2026-09-17.** Until it lands, 80.72%
  (2020) remains the newest measured national figure and the 85% 2025 target is unverified.
- **2020 illiteracy by urban / town / rural.** Tables 1-7a/b/c exist as JPGs
  (`7rp/zk/html/A0107a|b|c.jpg`) and are **not transcribed** — the 2010 equivalents are landed, so
  the urban/rural cut is available for 2010 only.
- **Six of the eleven 2000 dialect-area values.** 客家话区, 赣语区, 湘语区, 徽语区, 平话区 and 其他 are
  illegible in the only published image (no higher-resolution version exists). Stored with
  `value_pct: null`, the partially legible reading, and `suspect: true` — never guessed.
- **Language for 回族 (Hui).** NEAC's four Hui pages state 当代回族通用汉语 and describe 经堂语 and
  小儿锦, but assign no 语系/语族 — so `language_family` is null for that one group, by the source.
- **A language name for five groups.** 土家族, 高山族, 东乡族, 俄罗斯族 and 赫哲族 are written up as
  "<group>族的语言属…语系…语族" — a family without a language name. `language_zh` is null and the
  official sentence is kept verbatim; no name is supplied from elsewhere.
- **Script information for 16 of 56 groups.** Their NEAC 概况 page names no script (e.g. 柯尔克孜族,
  高山族, 达斡尔族, 门巴族, 珞巴族). `scripts` is null there. Script terms are matched only inside the
  group's own 概况 page — the history/customs pages name other peoples' scripts in passing and would
  produce false positives.
- **Per-ethnic-group Putonghua ability, bilingualism or script-use statistics.** The NEAC pages are
  prose reference material and carry no statistics; the 2020 Putonghua survey is not published broken
  down by ethnic group.
- **The "80多种语言" phrasing on a live official page.** The gov.cn 在线访谈 page that carried it
  (`gov.cn/zxft/ft181/content_1378322.htm`) now redirects to the site homepage, so it could not be
  quoted. The MoE 语言政策与语言立法 page's "近百种语言" is used instead, and the NEAC 53/28 counts
  alongside it.
- Not used anywhere in this lane: Wikipedia, Ethnologue, Baidu Baike, Xinhua/中新网/新京报 as data
  (news pages were used only to locate the government page that carries the number; where an MoE URL
  reproduces a newspaper report, that MoE page is the one cited).
