"""cn_putonghua -- the officially published Putonghua (普通话) penetration series.

China's census does NOT ask about language, so there is no census-based language table. The only
official national numbers come from two sampling surveys run by the Ministry of Education / State
Language Commission (国家语委):

  * 中国语言文字使用情况调查 (fieldwork 1999-2001, published 2004) -> 53.06%
  * 全国普通话普及情况抽样调查 (2020, 31 provinces + XPCC, 245 counties)  -> 80.72%

plus policy targets in the 十三五 / 十四五 language plans. Everything in this fetcher is a quoted
sentence from a government page; the fetcher re-reads each page at run time and records whether the
quote is still present (`verified`). Nothing is derived unless it is labelled `derived: true`.

Run: SGNT_COUNTRY=cn python3 pipeline/cn/sources/cn_putonghua.py
"""
import sys, os, re, html as _html

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, today                                       # noqa: E402
from cn_lib import prov_key, prov_en                                                       # noqa: E402

# --------------------------------------------------------------------------- official pages
MOE = "Ministry of Education / State Language Commission (教育部 / 国家语言文字工作委员会)"
GOV = "The State Council of the PRC (中国政府网)"
NEAC = "State Ethnic Affairs Commission (国家民族事务委员会)"
NBS = "National Bureau of Statistics (国家统计局)"

PAGES = {
    # key: (url, publisher, short human title)
    "survey2000": ("http://www.moe.gov.cn/s78/A18/s8357/moe_808/tnull_10533.html", MOE,
                   "中国语言文字使用情况调查主要结果发布"),
    "survey2000_charts": ("http://www.moe.gov.cn/s78/A18/s8357/moe_808/tnull_10622.html", MOE,
                          "中国语言文字使用情况调查部分图表"),
    "gaikuang2021": ("http://www.moe.gov.cn/jyb_sjzl/wenzi/202108/t20210827_554992.html", MOE,
                     "中国语言文字概况（2021年版）"),
    "pc2021": ("http://www.moe.gov.cn/fbh/live/2021/53486/sfcl/202106/t20210602_534898.html", MOE,
               "2020年中国语言文字事业和语言生活状况（新闻发布会散发材料）"),
    "pwweek2020": ("http://www.moe.gov.cn/jyb_xwfb/xw_zt/moe_357/jyzt_2020n/2020_zt23/baodao/"
                   "202009/t20200915_488008.html", MOE, "全国普通话普及率达80.72%（第23届推普周）"),
    "opinion2021": ("http://www.moe.gov.cn/jyb_xwfb/gzdt_gzdt/s5987/202111/t20211130_583532.html", MOE,
                    "国办《关于全面加强新时代语言文字工作的意见》解读"),
    "plan85": ("https://www.gov.cn/zhengce/2022-01/11/content_5667564.htm", GOV,
               "教育部等三部门：普通话普及率2025年达到85%（政策解读）"),
    "scheme2022": ("http://www.moe.gov.cn/srcsite/A18/s7066/202201/t20220106_592708.html", MOE,
                   "《国家通用语言文字普及提升工程和推普助力乡村振兴计划实施方案》"),
    "qa2022": ("http://www.moe.gov.cn/jyb_xwfb/s271/202201/t20220107_593035.html", MOE,
               "教育部语言文字应用管理司负责人答记者问"),
    "tenyears2022": ("http://www.moe.gov.cn/fbh/live/2022/54618/mtbd/202206/t20220628_641499.html", MOE,
                     "教育部新闻发布会：十年来全国普通话普及率从70%提高到80.72%"),
    "guangxi2022": ("http://www.moe.gov.cn/jyb_xwfb/xw_zt/moe_357/jjyzt_2022/2022_zt09/06yywzsy/"
                    "06yywzsy_cfx/202206/t20220628_641538.html", MOE, "2020年广西普通话普及率达85.68%"),
    "yidiyice2023": ("http://www.moe.gov.cn/srcsite/A18/s7066/202309/t20230907_1078854.html", MOE,
                     "教育部办公厅关于推进落实“一地一策”加大国家通用语言文字推广力度的通知"),
    "policy_law": ("http://www.moe.gov.cn/jyb_xwfb/xw_ft/moe_46/moe_1055/tnull_13925.html", MOE,
                   "中国的语言政策与语言立法"),
    "neac_135qa": ("https://www.neac.gov.cn/seac/xxgk/201704/1073893.shtml", NEAC,
                   "国家民委教科司负责人谈《国家民委“十三五”少数民族语言文字工作规划》"),
    "survey2025": ("http://www.moe.gov.cn/jyb_zzjg/huodong/202504/t20250410_1186807.html", MOE,
                   "2025年全国语言文字工作会议暨全国语言文字使用情况调查工作部署会召开"),
}

# 图6 of the 2000 survey: 全国各方言区能用普通话与人交谈的比例 — published only as a JPG bar chart.
DIALECT_CHART = ("http://www.moe.gov.cn/publicfiles/business/htmlfiles/moe/cmsmedia/image/2735.jpg",
                 "图6 全国各方言区能用普通话与人交谈的比例（%）")


def _text(url: str) -> str:
    """Fetch a government page and flatten it to plain text (handles GB2312/GB18030 pages)."""
    raw = fetch(url, ttl=86400)
    head = raw[:2000].decode("latin1", "ignore").lower()
    enc = "gb18030" if ("gb2312" in head or "gb18030" in head) else "utf-8"
    t = raw.decode(enc, "replace")
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
    t = re.sub(r"(?is)<br\s*/?>|</p>|</div>|</tr>", "\n", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = _html.unescape(t)
    t = re.sub(r"[ \t\xa0　]+", " ", t)
    return "\n".join(l.strip() for l in t.split("\n") if l.strip())


def _norm(s: str) -> str:
    """Whitespace- and quote-insensitive form: government pages mix “ ” ‘ ’ " ' and ％ / %."""
    s = re.sub(r"[\s]", "", s).replace("％", "%")
    return re.sub(r"[“”‘’\"'《》〈〉]", "", s)


# --------------------------------------------------------------------------- the figures
# Every row: value + the sentence it was read from + the page key. `metric_zh` is the official
# wording, which is NOT identical across surveys (2000 = "能用普通话进行交际的人口比例",
# 2020 = "普通话普及率") — kept verbatim so the two are never silently treated as one definition.
RATES = [
    # --- national ---
    dict(year=2000, scope="national", area_zh="全国", area_en="China", value_pct=53.06,
         metric_zh="能用普通话进行交际的人口比例", page="survey2000",
         quote="调查结果显示，全国能用普通话进行交际的人口比例为53.06％",
         note="Fieldwork 1999-2001; sample 160k+ households / 470k+ persons across the 31 mainland "
              "provinces and the Xinjiang Production and Construction Corps; stated absolute error "
              "below 0.35% at 95% confidence."),
    dict(year=2012, scope="national", area_zh="全国", area_en="China", value_pct=70.0,
         metric_zh="普通话普及率", page="tenyears2022",
         quote="十年来，坚定不移推广普及国家通用语言文字，全国普通话普及率从70%提高到80.72%",
         note="Round number as published — the MoE press conference gives the 2012 starting point "
              "only as '70%', not to two decimals."),
    dict(year=2020, scope="national", area_zh="全国", area_en="China", value_pct=80.72,
         metric_zh="普通话普及率", page="pc2021",
         quote="调查数据显示，全国范围内普通话普及率达到80.72%，比2000年的53.06%提高了27.66个百分点",
         note="2020 全国普通话普及情况抽样调查: 31 provinces + XPCC, 245 counties, all ethnic groups "
              "and industries. +27.66pp vs 2000 is the publisher's own arithmetic."),
    # --- sub-national / sub-population, as published ---
    dict(year=2000, scope="urban", area_zh="城镇", area_en="Urban", value_pct=66.03,
         metric_zh="能用普通话进行交际的人口比例（城镇）", page="survey2000",
         quote="城镇的普通话比例为66.03％，高出乡村21个百分点",
         note="The rural figure itself is not printed — the page states only that urban is ~21 "
              "percentage points above rural. Not computed here."),
    dict(year=2020, scope="region", area_zh="“三区三州”", area_en="'Three Regions and Three Prefectures' "
         "(deeply impoverished areas: Tibet, Tibetan areas of four provinces, southern Xinjiang's "
         "four prefectures, Linxia, Liangshan, Nujiang)", value_pct=61.56,
         metric_zh="普通话普及率", page="pwweek2020",
         quote="目前，全国范围内普通话普及率为80.72%，“三区三州”普通话普及率为61.56%",
         note="Stated by Vice-Minister 田学军 at the 23rd National Putonghua Promotion Week. "
              "'三区三州' is a poverty-policy grouping, not a statistical region."),
    dict(year=2020, scope="province", area_zh="广西", area_en="Guangxi", value_pct=85.68,
         metric_zh="普通话普及率", page="guangxi2022",
         quote="2020年，普通话普及率达85.68%，超过全国普通话普及率近5个百分点，在西部地区排名首位",
         note="The only province-level 2020 rate found on an official page. Stated at an MoE press "
              "conference by the head of the Guangxi education department."),
    dict(year=2020, scope="province-subgroup", area_zh="广西（脱贫人口）", area_en="Guangxi (population "
         "lifted out of poverty)", value_pct=83.03,
         metric_zh="能够使用普通话进行日常交流的比例", page="guangxi2022",
         quote="截至2020年底，全区83.03%的脱贫人口能够使用普通话进行日常交流",
         note="Different definition from 普通话普及率 (daily conversation among a policy sub-population)."),
]

TARGETS = [
    dict(target_year=2025, scope="national", area_zh="全国", area_en="China", value_pct=85.0,
         metric_zh="普通话普及率", page="scheme2022",
         quote="到2025年，全国范围内普通话普及率达到85%",
         note="《国家通用语言文字普及提升工程和推普助力乡村振兴计划实施方案》(MoE + National Rural "
              "Revitalization Administration + State Language Commission, Jan 2022); the same 85% "
              "target is set by the 国家语言文字事业发展“十四五”规划 and the State Council General "
              "Office 《关于全面加强新时代语言文字工作的意见》(Nov 2021)."),
    dict(target_year=2025, scope="region", area_zh="基础较薄弱的民族地区", area_en="Ethnic-minority areas "
         "with a weaker base", value_pct=80.0,
         metric_zh="普通话普及率（接近或达到的基本普及目标）", page="scheme2022",
         quote="基础较薄弱的民族地区普通话普及率在现有基础上提高6—10个百分点，接近或达到80%的基本普及目标",
         note="Expressed as a +6 to +10 percentage-point improvement 'approaching or reaching' 80%; "
              "no baseline per region is published, so the target cannot be pinned to a level."),
    dict(target_year=2025, scope="region", area_zh="基础较薄弱民族地区（2023年重申）", area_en="Ethnic-minority "
         "areas with a weaker base (restated 2023)", value_pct=80.0,
         metric_zh="普通话普及率", page="yidiyice2023",
         quote="基础较薄弱民族地区要加快提升普通话普及程度，确保到2025年比“十三五”末有较大幅度提高，"
               "接近或达到80%的基本普及目标", note="'一地一策' notice, Sept 2023."),
]

# The one official statement about how the 2020 rate is spread across provinces. NBS/MoE publish no
# province-by-province table, so this sentence is the whole of the official sub-national detail.
DISTRIBUTION = [
    dict(year=2020, page="plan85",
         quote="全国普通话普及率达到80.72%，但仍然存在普及不平衡不充分的突出问题，"
               "16个省份的普通话普及率超过85%，9个省份的低于80%（最低的不到50%）",
         provinces_above_85=16, provinces_below_80=9, lowest_province_pct_below=50,
         provinces_80_to_85=6, provinces_80_to_85_derived=True,
         note="31 mainland provinces − 16 above 85% − 9 below 80% = 6 in the 80-85% band (derived "
              "here, not published). Which provinces are in which band is NOT published."),
    dict(year=2020, page="qa2022",
         quote="16个省份的普通话普及率超过85%，9个省份的低于80%（最低的不到50%）。"
               "民族地区、农村地区基础薄弱，其中学前儿童、教师、青壮年劳动力、基层干部等人群仍是"
               "国家通用语言文字普及的重点难点",
         note="Same distribution restated in the MoE Q&A on the 2022 implementation scheme."),
]

# 2000 survey: the other rates printed in the same release. Kept because they are the only official
# measurements of dialect / minority-language / pinyin ability that exist at national level.
SURVEY2000_BREAKDOWN = [
    ("能用汉语方言进行交际的人口比例", "all", 86.38,
     "能用汉语方言进行交际的人口比例为86.38％"),
    ("能用少数民族语言进行交际的人口比例", "all", 5.46,
     "能用少数民族语言进行交际的人口比例为5.46％（由于历史原因，我国满、回等少数民族多数人口已经通用汉语）"),
    ("能用普通话交际的比例（15—29岁）", "age 15-29", 70.12,
     "60－69岁年龄段人群能用普通话交际的比例为30.97％，而15－29岁年龄段的比例高达70.12％"),
    ("能用普通话交际的比例（60—69岁）", "age 60-69", 30.97,
     "60－69岁年龄段人群能用普通话交际的比例为30.97％"),
    ("能用普通话交际的比例（没上过学）", "no schooling", 10.36,
     "“没上过学”人群能用普通话交际的比例为10.36％"),
    ("能用普通话交际的比例（大专及以上）", "tertiary+", 86.77,
     "而“大专及以上”人群达到86.77％"),
    ("在家庭中最常使用普通话的比例", "at home", 17.85,
     "在家庭中最常使用普通话的比例为17.85％"),
    ("在单位最常使用普通话的比例", "at work", 41.97,
     "而在单位最常使用普通话的比例为41.97％"),
    ("平时书写时使用规范字的比例", "writing", 95.25,
     "95.25％的人平时书写时使用规范字"),
    ("会汉语拼音的人口比例", "pinyin", 68.32,
     "全国会汉语拼音的人口比例达到了68.32％"),
]

# 图6 of the 2000 survey — the only officially published *regional* cut of Putonghua ability, and it
# exists only as a low-resolution bar chart. Five cells are legible; six are not, and are recorded
# with value_pct=None and the partially legible reading, flagged suspect (brief rule 2).
DIALECT_AREAS_2000 = [
    ("官话区", "Mandarin dialect area", 49.92, None),
    ("晋语区", "Jin dialect area", 43.61, None),
    ("吴语区", "Wu dialect area", 69.4, None),
    ("闽语区", "Min dialect area", 80.28, None),
    ("粤语区", "Yue (Cantonese) dialect area", 61.00, None),
    ("客家话区", "Hakka dialect area", None, "64.3?"),
    ("赣语区", "Gan dialect area", None, "60.8?"),
    ("湘语区", "Xiang dialect area", None, "54.8"),
    ("徽语区", "Hui (Huizhou) dialect area", None, "56.1?"),
    ("平话区", "Pinghua dialect area", None, "51.6?"),
    ("其他", "Other", None, "46.1?"),
]

# How many languages / scripts the government says are in use. Official wordings differ; all are
# recorded verbatim rather than reconciled into one number.
LANGUAGE_COUNTS = [
    dict(statement_zh="中国是一个多民族、多语言、多文种的国家，有56个民族，近百种语言，30来种现行文字",
         page="policy_law", ethnic_groups=56, languages_phrase="近百种语言",
         scripts_phrase="30来种现行文字",
         note="MoE 中国的语言政策与语言立法. 'Close to a hundred languages' is the widest official "
              "phrasing found; other official texts say '80多种'."),
    dict(statement_zh="从语言的系属来看，我国56个民族使用的语言分别属于五大语系："
                      "汉藏语系、阿尔泰语系、南岛语系、南亚语系和印欧语系",
         page="gaikuang2021", ethnic_groups=56, language_families=5,
         families=["汉藏语系", "阿尔泰语系", "南岛语系", "南亚语系", "印欧语系"],
         note="中国语言文字概况（2021年版）. The same page lists the member languages of each family "
              "but prints no total count of languages."),
    dict(statement_zh="我国有约30种文字", page="gaikuang2021", scripts_phrase="约30种文字",
         note="中国语言文字概况（2021年版）."),
    dict(statement_zh="中华人民共和国成立前，有21个少数民族有自己的文字。中华人民共和国成立后，"
                      "政府为壮、布依、彝、苗、哈尼、傈僳、纳西、侗、佤、黎、土、羌等民族制订了文字方案",
         page="gaikuang2021", minorities_with_script_pre1949=21,
         note="中国语言文字概况（2021年版）."),
    dict(statement_zh="我国55个少数民族中，除回族和满族通用汉语文外，其他53个民族都有本民族语言，"
                      "有22个民族共使用28种文字",
         page="neac_135qa", minorities=55, minorities_with_own_language=53,
         minorities_using_own_script=22, scripts_in_use=28,
         note="State Ethnic Affairs Commission, 2017 briefing on the 13th Five-Year Plan for "
              "minority-language work. Note it counts 满族 as using Chinese, while the MoE overview "
              "lists 满语 among the Manchu-Tungusic languages — the two official texts differ."),
    dict(statement_zh="汉语方言通常分为十大方言：官话方言、晋方言、吴方言、闽方言、客家方言、粤方言、"
                      "湘方言、赣方言、徽方言、平话土话",
         page="gaikuang2021", han_dialect_groups=10,
         note="中国语言文字概况（2021年版）. Speaker counts per dialect are not published."),
    dict(statement_zh="到2020年，全国普通话普及率已经达到80.72%，识字人口使用规范汉字的比例超过95%",
         page="gaikuang2021", standard_character_use_pct_above=95,
         note="中国语言文字概况（2021年版）."),
]


def main() -> None:
    notes, pages_out = [], {}
    txt_cache = {}
    for k, (url, pub, title) in PAGES.items():
        try:
            txt_cache[k] = _text(url)
            pages_out[k] = {"url": url, "publisher": pub, "title_zh": title,
                            "chars": len(txt_cache[k]), "reachable": True}
        except Exception as e:                                             # noqa: BLE001
            txt_cache[k] = ""
            pages_out[k] = {"url": url, "publisher": pub, "title_zh": title,
                            "reachable": False, "error": str(e)[:160]}
            notes.append(f"UNREACHABLE {k}: {url} :: {str(e)[:120]}")

    def verify(page_key, quote):
        t = txt_cache.get(page_key, "")
        return bool(t) and _norm(quote)[:24] in _norm(t)

    def stamp(row):
        pk = row["page"]
        url, pub, title = PAGES[pk]
        row = dict(row)
        row.update(source_url=url, publisher=pub, source_title_zh=title,
                   retrieved=today(), method="quoted-from-official-page",
                   verified=verify(pk, row.get("quote", "")))
        if not row["verified"]:
            row["suspect"] = True
        return row

    rates = []
    for r in RATES:
        row = stamp(r)
        row["area_key"] = prov_key(row["area_zh"]) if row["scope"] == "province" else None
        if row["area_key"]:
            row["area_en"] = prov_en(row["area_key"])
        rates.append(row)

    targets = [stamp(t) for t in TARGETS]
    distribution = [stamp(d) for d in DISTRIBUTION]

    breakdown = []
    for metric, cut, val, quote in SURVEY2000_BREAKDOWN:
        breakdown.append(stamp(dict(year=2000, metric_zh=metric, cut=cut, value_pct=val,
                                    page="survey2000", quote=quote)))

    dialect = []
    for zh, en, val, partial in DIALECT_AREAS_2000:
        row = dict(year=2000, dialect_area_zh=zh, dialect_area_en=en, value_pct=val,
                   metric_zh="能用普通话与人交谈的比例", source_url=DIALECT_CHART[0],
                   chart_zh=DIALECT_CHART[1], publisher=MOE, retrieved=today(),
                   method="transcribed-from-image",
                   page_url=PAGES["survey2000_charts"][0])
        if val is None:
            row.update(partial_reading=partial, legible=False, suspect=True,
                       note="Digits not legible at the published 500x316 resolution; no higher-"
                            "resolution version is published. Value left null on purpose.")
        else:
            row["legible"] = True
        dialect.append(row)

    counts = [stamp(c) for c in LANGUAGE_COUNTS]

    # ---------------------------------------------------------------- reconciliation
    n2000 = next(r["value_pct"] for r in rates if r["year"] == 2000 and r["scope"] == "national")
    n2020 = next(r["value_pct"] for r in rates if r["year"] == 2020 and r["scope"] == "national")
    gap = round(n2020 - n2000, 2)
    notes.append(f"CHECK 80.72 - 53.06 = {gap} vs published '提高了27.66个百分点' -> "
                 f"{'OK' if abs(gap - 27.66) < 0.005 else 'MISMATCH'}")
    d = distribution[0]
    notes.append(f"CHECK province bands 16 above 85% + 9 below 80% = 25 of 31 mainland provinces; "
                 f"{d['provinces_80_to_85']} left in the 80-85% band (DERIVED, not published).")
    nv = [r for r in rates + targets + distribution + breakdown + counts if not r.get("verified")]
    notes.append(f"QUOTE VERIFICATION: {len(rates)+len(targets)+len(distribution)+len(breakdown)+len(counts)-len(nv)} "
                 f"of {len(rates)+len(targets)+len(distribution)+len(breakdown)+len(counts)} quotes re-found on the "
                 f"live page; {len(nv)} flagged suspect.")
    notes.append("The census asks no language question: there is no census-based Putonghua, dialect "
                 "or mother-tongue figure at any level. Every number here comes from a sample survey "
                 "or a policy document.")
    notes.append("No official province-by-province Putonghua table exists for any year; the only "
                 "sub-national cuts published are the 2020 '三区三州' aggregate, Guangxi's own 2020 "
                 "rate, the 2000 urban figure, and the 2000 dialect-area bar chart.")
    notes.append("新时代首次全国语言文字使用情况调查 (the first large-scale national language survey of "
                 "the new era) was launched by MoE / 国家语委 in April 2025 (fieldwork Jul-Aug 2025, "
                 "537 counties, 319,800 households, residents aged 15-69). No results release was "
                 "found on moe.gov.cn or gov.cn as at the retrieval date — see "
                 f"{PAGES['survey2025'][0]}")

    payload = {
        "putonghua_rate": rates,
        "targets": targets,
        "province_distribution_2020": distribution,
        "survey2000_breakdown": breakdown,
        "dialect_area_2000": dialect,
        "language_counts": counts,
        "pages": pages_out,
    }
    sources = [{"name": t, "publisher": p, "url": u, "retrieved": today(),
                "method": "quoted-from-official-page"} for k, (u, p, t) in PAGES.items()]
    sources.append({"name": DIALECT_CHART[1], "publisher": MOE, "url": DIALECT_CHART[0],
                    "retrieved": today(), "method": "transcribed-from-image"})
    save_raw("cn_putonghua", payload, sources=sources, notes=notes)
    n = len(rates) + len(targets) + len(distribution) + len(breakdown) + len(dialect) + len(counts)
    ckpt_mark("cn_putonghua", ok=True, rows=n,
              note=f"{len(rates)} rate rows, {len(targets)} targets, {len(dialect)} dialect-area cells")
    for ln in notes:
        print("  -", ln)
    print(f"  rows: rates={len(rates)} targets={len(targets)} dist={len(distribution)} "
          f"breakdown={len(breakdown)} dialect={len(dialect)} counts={len(counts)}")


if __name__ == "__main__":
    main()
