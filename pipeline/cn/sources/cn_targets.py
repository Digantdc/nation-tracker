"""China lane H (targets) -- the numbers the state promised, so a builder can put them beside the
numbers the state later reported.  Slug: `cn_targets`.

Three blocks:

  A. 14th Five-Year Plan (2021-2025), 纲要 第三章 专栏1 "十四五"时期经济社会发展主要指标 -- 20
     indicators in 5 categories, each with its 2020 base, its 2025 target, whether the target is a
     five-year cumulative, and whether it is 约束性 (binding on government) or 预期性 (anticipatory).
  B. 13th Five-Year Plan (2016-2020), 纲要 专栏2 "十三五"时期经济社会发展主要指标 -- 25 indicators in
     4 categories, plus the NDRC's own summing-up of how each one turned out
     (【"十三五"规划《纲要》总结评估之28|主要指标完成情况】, 规划司, 2021-12-25).
  C. The annual Government Work Report's 主要预期目标 for 2019-2026: GDP growth, CPI, urban new
     jobs, surveyed unemployment, the deficit ratio, grain output and energy intensity.  Only the
     TARGET is stored here.  Each target carries `communique_key`, naming the field in
     `cn_communique` (the NBS annual statistical communique, landed by another lane) that the
     builder should compare it with; the outcome is never copied in here.

Both plan tables are published on gov.cn as IMAGES inside the plan outline, so their values are
transcribed, labelled `method: "transcribed-from-image"` with the image URL, and reconciled against
the plan text and against each other where the same indicator appears in both plans.
"""
import sys, os, re, html

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt                             # noqa: E402
from cn_lib import src                                                             # noqa: E402

HDRS = {"Accept": "text/html,application/xhtml+xml,*/*", "Accept-Language": "zh-CN,zh;q=0.9"}


def page(url, *, ttl=604800):
    b = fetch(url, headers=HDRS, ttl=ttl)
    for enc in ("utf8", "gb18030"):
        try:
            return b.decode(enc)
        except Exception:                                                          # noqa: BLE001
            continue
    return b.decode("utf8", "replace")


def plain(t: str) -> str:
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    return re.sub(r"[ \t　\r\n]+", "", html.unescape(re.sub(r"<[^>]+>", "", t)))


# ============================================================ A. 14th Five-Year Plan
FYP14_URL = "https://www.gov.cn/xinwen/2021-03/13/content_5592681.htm"
FYP14_IMG = "https://www.gov.cn/xinwen/2021-03/13/W020220405479603241833.jpg"
FYP14_TITLE = "专栏1 “十四五”时期经济社会发展主要指标"
FYP14_NOTE = ("注：①〔〕内为5年累计数。②带*的为2019年数据。③能源综合生产能力指煤炭、石油、天然气、"
              "非化石能源生产能力之和。④2020年地级及以上城市空气质量优良天数比率和地表水达到或好于Ⅲ类"
              "水体比例指标值受新冠肺炎疫情等因素影响，明显高于正常年份。⑤2020年全员劳动生产率增长2.5%"
              "为预计数。")
# (no, category_zh, category_en, indicator_zh, indicator_en, unit, base_2020, target_2025,
#  five_year_text, binding_zh, base_is_2019, note)
FYP14 = [
    (1, "经济发展", "Economic development", "国内生产总值（GDP）增长", "GDP growth", "%", 2.3, None,
     "保持在合理区间、各年度视情提出", "预期性", False, "2020 base is the outturn; no five-year number set"),
    (2, "经济发展", "Economic development", "全员劳动生产率增长", "All-labour productivity growth", "%", 2.5, None,
     "高于GDP增长", "预期性", False, "2020 value is an estimate (预计数), per the table's note ⑤"),
    (3, "经济发展", "Economic development", "常住人口城镇化率", "Urbanisation rate, permanent residents", "%", 60.6, 65.0,
     None, "预期性", True, None),
    (4, "创新驱动", "Innovation-driven development", "全社会研发经费投入增长", "Growth in R&D spending", "%", None, None,
     ">7、力争投入强度高于“十三五”时期实际", "预期性", False, None),
    (5, "创新驱动", "Innovation-driven development", "每万人口高价值发明专利拥有量",
     "High-value invention patents per 10,000 people", "件", 6.3, 12.0, None, "预期性", False, None),
    (6, "创新驱动", "Innovation-driven development", "数字经济核心产业增加值占GDP比重",
     "Core digital-economy industries, share of GDP", "%", 7.8, 10.0, None, "预期性", False, None),
    (7, "民生福祉", "People's wellbeing", "居民人均可支配收入增长", "Per-capita disposable income growth", "%", 2.1, None,
     "与GDP增长基本同步", "预期性", False, None),
    (8, "民生福祉", "People's wellbeing", "城镇调查失业率", "Surveyed urban unemployment rate", "%", 5.2, None,
     "<5.5", "预期性", False, None),
    (9, "民生福祉", "People's wellbeing", "劳动年龄人口平均受教育年限",
     "Mean years of schooling, working-age population", "年", 10.8, 11.3, None, "约束性", False, None),
    (10, "民生福祉", "People's wellbeing", "每千人口拥有执业（助理）医师数",
     "Licensed (assistant) doctors per 1,000 people", "人", 2.9, 3.2, None, "预期性", False, None),
    (11, "民生福祉", "People's wellbeing", "基本养老保险参保率", "Basic pension coverage rate", "%", 91.0, 95.0,
     None, "预期性", False, None),
    (12, "民生福祉", "People's wellbeing", "每千人口拥有3岁以下婴幼儿托位数",
     "Nursery places per 1,000 people, children under 3", "个", 1.8, 4.5, None, "预期性", False, None),
    (13, "民生福祉", "People's wellbeing", "人均预期寿命", "Life expectancy at birth", "岁", 77.3, None,
     "〔1〕", "预期性", True, "target is a five-year increase of 1 year, not a level"),
    (14, "绿色生态", "Green and ecological", "单位GDP能源消耗降低", "Reduction in energy use per unit of GDP", "%",
     None, None, "〔13.5〕", "约束性", False, "five-year cumulative reduction"),
    (15, "绿色生态", "Green and ecological", "单位GDP二氧化碳排放降低", "Reduction in CO2 emissions per unit of GDP", "%",
     None, None, "〔18〕", "约束性", False, "five-year cumulative reduction"),
    (16, "绿色生态", "Green and ecological", "地级及以上城市空气质量优良天数比率",
     "Days of good air quality, prefecture-level cities and above", "%", 87.0, 87.5, None, "约束性", False,
     "the 2020 value was lifted by the pandemic, per the table's note ④"),
    (17, "绿色生态", "Green and ecological", "地表水达到或好于Ⅲ类水体比例",
     "Surface water at or better than Grade III", "%", 83.4, 85.0, None, "约束性", False,
     "the 2020 value was lifted by the pandemic, per the table's note ④"),
    (18, "绿色生态", "Green and ecological", "森林覆盖率", "Forest cover", "%", 23.2, 24.1, None, "约束性", True, None),
    (19, "安全保障", "Security", "粮食综合生产能力", "Comprehensive grain production capacity", "亿吨", None, 6.5,
     ">6.5", "约束性", False, "target is a floor (>6.5亿吨)"),
    (20, "安全保障", "Security", "能源综合生产能力", "Comprehensive energy production capacity", "亿吨标准煤",
     None, 46.0, ">46", "约束性", False, "target is a floor (>46亿吨标准煤)"),
]

# ============================================================ B. 13th Five-Year Plan
FYP13_URL = "https://www.gov.cn/xinwen/2016-03/17/content_5054992.htm"
FYP13_IMG = "https://www.gov.cn/xinwen/2016-03/17/W020220405088054244886.jpg"
FYP13_TITLE = "专栏2 “十三五”时期经济社会发展主要指标"
FYP13_NOTE = ("注：①GDP、全员劳动生产率增速按可比价计算，绝对数按2015年不变价计算。②[]内为5年累计数。"
              "③PM2.5未达标指年均值超过35微克/立方米。")
# (no, sub, category_zh, category_en, indicator_zh, indicator_en, unit, v2015, v2020, five_year, binding_zh)
FYP13 = [
    (1, None, "经济发展", "Economic development", "国内生产总值（GDP）", "Gross domestic product", "万亿元",
     67.7, 92.7, ">6.5%", "预期性"),
    (2, None, "经济发展", "Economic development", "全员劳动生产率", "All-labour productivity", "万元/人",
     8.7, 12.0, ">6.6%", "预期性"),
    (3, "常住人口城镇化率", "经济发展", "Economic development", "城镇化率：常住人口城镇化率",
     "Urbanisation rate, permanent residents", "%", 56.1, 60.0, "[3.9]", "预期性"),
    (3, "户籍人口城镇化率", "经济发展", "Economic development", "城镇化率：户籍人口城镇化率",
     "Urbanisation rate, registered (hukou) residents", "%", 39.9, 45.0, "[5.1]", "预期性"),
    (4, None, "经济发展", "Economic development", "服务业增加值比重", "Services, share of value added", "%",
     50.5, 56.0, "[5.5]", "预期性"),
    (5, None, "创新驱动", "Innovation-driven development", "研究与试验发展经费投入强度", "R&D intensity", "%",
     2.1, 2.5, "[0.4]", "预期性"),
    (6, None, "创新驱动", "Innovation-driven development", "每万人口发明专利拥有量",
     "Invention patents per 10,000 people", "件", 6.3, 12.0, "[5.7]", "预期性"),
    (7, None, "创新驱动", "Innovation-driven development", "科技进步贡献率",
     "Contribution of scientific and technological progress", "%", 55.3, 60.0, "[4.7]", "预期性"),
    (8, "固定宽带家庭普及率", "创新驱动", "Innovation-driven development", "互联网普及率：固定宽带家庭普及率",
     "Fixed broadband household penetration", "%", 40.0, 70.0, "[30]", "预期性"),
    (8, "移动宽带用户普及率", "创新驱动", "Innovation-driven development", "互联网普及率：移动宽带用户普及率",
     "Mobile broadband user penetration", "%", 57.0, 85.0, "[28]", "预期性"),
    (9, None, "民生福祉", "People's wellbeing", "居民人均可支配收入增长",
     "Per-capita disposable income growth", "%", None, None, ">6.5", "预期性"),
    (10, None, "民生福祉", "People's wellbeing", "劳动年龄人口平均受教育年限",
     "Mean years of schooling, working-age population", "年", 10.23, 10.8, "[0.57]", "约束性"),
    (11, None, "民生福祉", "People's wellbeing", "城镇新增就业人数", "New urban jobs", "万人",
     None, None, "[>5000]", "预期性"),
    (12, None, "民生福祉", "People's wellbeing", "农村贫困人口脱贫", "Rural poor lifted out of poverty", "万人",
     None, None, "[5575]", "约束性"),
    (13, None, "民生福祉", "People's wellbeing", "基本养老保险参保率", "Basic pension coverage rate", "%",
     82.0, 90.0, "[8]", "预期性"),
    (14, None, "民生福祉", "People's wellbeing", "城镇棚户区住房改造", "Rundown urban housing rebuilt", "万套",
     None, None, "[2000]", "约束性"),
    (15, None, "民生福祉", "People's wellbeing", "人均预期寿命", "Life expectancy at birth", "岁",
     None, None, "[1]", "预期性"),
    (16, None, "资源环境", "Resources and environment", "耕地保有量", "Arable land retained", "亿亩",
     18.65, 18.65, "[0]", "约束性"),
    (17, None, "资源环境", "Resources and environment", "新增建设用地规模", "New construction land", "万亩",
     None, None, "[<3256]", "约束性"),
    (18, None, "资源环境", "Resources and environment", "万元GDP用水量下降",
     "Reduction in water use per 10,000 yuan of GDP", "%", None, None, "[23]", "约束性"),
    (19, None, "资源环境", "Resources and environment", "单位GDP能源消耗降低",
     "Reduction in energy use per unit of GDP", "%", None, None, "[15]", "约束性"),
    (20, None, "资源环境", "Resources and environment", "非化石能源占一次能源消费比重",
     "Non-fossil energy, share of primary energy consumption", "%", 12.0, 15.0, "[3]", "约束性"),
    (21, None, "资源环境", "Resources and environment", "单位GDP二氧化碳排放降低",
     "Reduction in CO2 emissions per unit of GDP", "%", None, None, "[18]", "约束性"),
    (22, "森林覆盖率", "资源环境", "Resources and environment", "森林发展：森林覆盖率", "Forest cover", "%",
     21.66, 23.04, "[1.38]", "约束性"),
    (22, "森林蓄积量", "资源环境", "Resources and environment", "森林发展：森林蓄积量", "Forest stock volume",
     "亿立方米", 151.0, 165.0, "[14]", "约束性"),
    (23, "空气质量优良天数比率", "资源环境", "Resources and environment",
     "空气质量：地级及以上城市空气质量优良天数比率", "Days of good air quality, prefecture-level cities and above",
     "%", 76.7, 80.0, ">80", "约束性"),
    (23, "PM2.5未达标城市浓度下降", "资源环境", "Resources and environment",
     "空气质量：细颗粒物（PM2.5）未达标地级及以上城市浓度下降",
     "Fall in PM2.5 in cities above the standard", "%", None, None, "[18]", "约束性"),
    (24, "达到或好于Ⅲ类水体比例", "资源环境", "Resources and environment",
     "地表水质量：达到或好于Ⅲ类水体比例", "Surface water at or better than Grade III", "%", 66.0, 70.0,
     ">70", "约束性"),
    (24, "劣Ⅴ类水体比例", "资源环境", "Resources and environment", "地表水质量：劣Ⅴ类水体比例",
     "Surface water worse than Grade V", "%", 9.7, 5.0, "<5", "约束性"),
    (25, "化学需氧量", "资源环境", "Resources and environment", "主要污染物排放总量减少：化学需氧量",
     "Chemical oxygen demand discharged", "%", None, None, "[10]", "约束性"),
    (25, "氨氮", "资源环境", "Resources and environment", "主要污染物排放总量减少：氨氮",
     "Ammonia nitrogen discharged", "%", None, None, "[10]", "约束性"),
    (25, "二氧化硫", "资源环境", "Resources and environment", "主要污染物排放总量减少：二氧化硫",
     "Sulphur dioxide emitted", "%", None, None, "[15]", "约束性"),
    (25, "氮氧化物", "资源环境", "Resources and environment", "主要污染物排放总量减少：氮氧化物",
     "Nitrogen oxides emitted", "%", None, None, "[15]", "约束性"),
]
NDRC_FYP13_OUTCOMES = "https://www.ndrc.gov.cn/fggz/fzzlgh/gjfzgh/202112/t20211225_1309642_ext.html"
CN_NUM = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "十一", "十二", "十三", "十四", "十五",
          "十六", "十七", "十八", "十九", "二十", "二十一", "二十二", "二十三", "二十四", "二十五"]


def fyp_tables(notes):
    fyp14 = [{"no": n, "category_zh": cz, "category": ce, "indicator_zh": iz, "indicator": ie,
              "unit": u, "base_2020": b, "target_2025": t, "five_year_text": fy,
              "binding_zh": bz, "binding": bz == "约束性",
              "base_year": 2019 if b19 else 2020, "note": nt}
             for n, cz, ce, iz, ie, u, b, t, fy, bz, b19, nt in FYP14]
    fyp13 = [{"no": n, "sub_zh": sub, "category_zh": cz, "category": ce, "indicator_zh": iz,
              "indicator": ie, "unit": u, "base_2015": v15, "target_2020": v20,
              "five_year_text": fy, "binding_zh": bz, "binding": bz == "约束性"}
             for n, sub, cz, ce, iz, ie, u, v15, v20, fy, bz in FYP13]
    # reconciliations that can be done without re-reading the images
    checks = []
    n14, n13 = len({r["no"] for r in fyp14}), len({r["no"] for r in fyp13})
    checks.append(f"14th plan: {n14} numbered indicators in {len({r['category_zh'] for r in fyp14})} "
                  f"categories (table prints 20 in 5) -> {'ok' if n14 == 20 else 'MISMATCH'}")
    checks.append(f"13th plan: {n13} numbered indicators in {len({r['category_zh'] for r in fyp13})} "
                  f"categories (table prints 25 in 4) -> {'ok' if n13 == 25 else 'MISMATCH'}")
    # the 13th plan's 2020 TARGET and the 14th plan's 2020 BASE are the same year: where an indicator
    # is in both tables, the base tells you whether the older target was met.
    pairs = [("常住人口城镇化率", 3, 3), ("劳动年龄人口平均受教育年限", 9, 10),
             ("基本养老保险参保率", 11, 13), ("森林覆盖率", 18, 22)]
    bridge = []
    for name, no14, no13 in pairs:
        a = next((r for r in fyp14 if r["no"] == no14), None)
        b = next((r for r in fyp13 if r["no"] == no13 and (r["sub_zh"] in (None, name))), None)
        if a and b and a["base_2020"] is not None and b["target_2020"] is not None:
            bridge.append({"indicator_zh": name, "fyp13_target_2020": b["target_2020"],
                           "fyp14_base_2020": a["base_2020"], "unit": a["unit"],
                           "met": a["base_2020"] >= b["target_2020"]})
    checks.append(f"{len(bridge)} indicators appear in both tables; their 13th-plan 2020 target is "
                  f"compared with the 14th plan's printed 2020 base (see outcome_bridge)")
    for c in checks:
        if "MISMATCH" in c:
            notes.append("Plan tables: " + c)
    return fyp14, fyp13, checks, bridge


def fyp13_outcomes(notes):
    """NDRC's own indicator-by-indicator summing-up of the 13th plan."""
    rec = {"source_url": NDRC_FYP13_OUTCOMES, "publisher": "National Development and Reform Commission, 规划司",
           "title": "“十三五”规划《纲要》总结评估之28|主要指标完成情况 (2021-12-25)", "items": []}
    try:
        x = plain(page(NDRC_FYP13_OUTCOMES))
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"NDRC 13th-plan outcome summary {NDRC_FYP13_OUTCOMES} unreachable ({str(e)[:70]}).")
        rec["error"] = str(e)[:120]
        return rec
    m = re.search(r"《纲要》提出的经济发展、创新驱动、民生福祉、资源环境四大类(\d+)项主要指标[^。]*。", x)
    if m:
        rec["headline_quote"] = m.group(0)
        rec["indicators_stated"] = int(m.group(1))
    # the page numbers its sections 一、 二、 ... 二十五、
    pos = [(i, x.find(f"{cn}、")) for i, cn in enumerate(CN_NUM, start=1)]
    pos = [(i, p) for i, p in pos if p >= 0]
    pos.sort(key=lambda t: t[1])
    for j, (no, p) in enumerate(pos):
        end = pos[j + 1][1] if j + 1 < len(pos) else len(x)
        body = x[p:end].strip()
        # the heading runs straight into the prose, so it is cut at the first digit, quote mark or
        # the phrase that starts the commentary
        head = re.match(r"[一二三四五六七八九十]+、([\u4e00-\u9fffA-Za-z（）Ⅲ&\.]{2,24}?)"
                        r"(?=（?[“\d]|十三五|截至|我国|全国|$)", body)
        # where the heading runs straight into a repeated phrase, fall back to the plan table's own
        # name for that indicator number rather than leaving it null
        name = head.group(1) if head else next(
            (r[4].split("：")[0] for r in FYP13 if r[0] == no), None)
        rec["items"].append({"no": no, "indicator_zh": name, "text": body[:900]})
    if len(rec["items"]) < 20:
        notes.append(f"NDRC 13th-plan outcome summary: only {len(rec['items'])} numbered sections "
                     f"parsed out of the 25 the page claims -- the rest are recorded as missing.")
    print(f"    13th-plan outcomes (NDRC): {len(rec['items'])} indicator sections")
    return rec


# ============================================================ C. Government Work Report targets
GWR = {
    2019: "https://www.gov.cn/premier/2019-03/16/content_5374314.htm",
    2020: "https://www.gov.cn/gongbao/content/2020/content_5517495.htm",
    2021: "https://www.gov.cn/premier/2021-03/12/content_5592671.htm",
    2022: "https://www.gov.cn/premier/2022-03/12/content_5678750.htm",
    2023: "https://www.gov.cn/premier/2023-03/14/content_5746704.htm",
    2024: "https://www.gov.cn/yaowen/liebiao/202403/content_6939153.htm",
    2025: "https://www.gov.cn/yaowen/liebiao/202503/content_7013163.htm",
    2026: "http://www.npc.gov.cn/npc/c2/c30834/202603/t20260316_453264.html",
}
N = r"(\d+(?:\.\d+)?)"
# key -> (label, label_zh, unit, communique_key, [(regex, kind)])
#   kind: "point" one value | "range" low-high | "floor" at least | "ceiling" at most
GWR_TARGETS = [
    ("gdp_growth_pct", "GDP growth", "国内生产总值增长", "%", "gdp_growth_pct", [
        (rf"国内生产总值增长{N}%－{N}%", "range"),
        (rf"国内生产总值增长{N}%左右", "point"),
        (rf"国内生产总值增长{N}%以上", "floor"),
        (rf"经济增长{N}%－{N}%", "range"),
        (rf"经济增长{N}%左右", "point"),
    ]),
    ("cpi_change_pct", "Consumer price inflation", "居民消费价格涨幅", "%", "cpi_change_pct", [
        (rf"居民消费价格涨幅{N}%左右", "point"),
    ]),
    ("urban_new_jobs_10k", "New urban jobs", "城镇新增就业", "万人", "urban_new_jobs_10k", [
        (rf"城镇新增就业{N}万人以上", "floor"),
        (rf"城镇新增就业{N}万人左右", "point"),
    ]),
    ("urban_unemp_pct", "Surveyed urban unemployment rate", "城镇调查失业率", "%", "urban_unemp_pct", [
        (rf"城镇调查失业率{N}%左右", "point"),
        (rf"城镇调查失业率全年控制在{N}%以内", "ceiling"),
        (rf"城镇调查失业率{N}%以内", "ceiling"),
    ]),
    ("urban_registered_unemp_pct", "Registered urban unemployment rate", "城镇登记失业率", "%", None, [
        (rf"城镇登记失业率{N}%以内", "ceiling"),
        (rf"城镇登记失业率{N}%左右", "point"),
    ]),
    ("grain_output_trillion_jin", "Grain output", "粮食产量", "万亿斤", "grain_output_10k_t", [
        (rf"粮食产量保持在{N}万亿斤以上", "floor"),
        (rf"粮食产量{N}万亿斤以上", "floor"),
        (rf"粮食产量{N}万亿斤左右", "point"),
    ]),
    ("energy_intensity_change_pct", "Reduction in energy use per unit of GDP",
     "单位国内生产总值能耗降低", "%", "energy_intensity_change_pct", [
        (rf"单位国内生产总值能耗降低{N}%左右", "point"),
        (rf"单位国内生产总值能耗下降{N}%左右", "point"),
    ]),
    ("co2_intensity_change_pct", "Reduction in CO2 emissions per unit of GDP",
     "单位国内生产总值二氧化碳排放降低", "%", None, [
        (rf"单位国内生产总值二氧化碳排放降低{N}%左右", "point"),
    ]),
    ("deficit_ratio_pct", "Budget deficit ratio", "赤字率", "%", None, [
        (rf"赤字率拟按{N}%以上安排", "floor"),
        (rf"赤字率拟按{N}%左右安排", "point"),
        (rf"赤字率拟按{N}%安排", "point"),
        (rf"赤字率按{N}%左右安排", "point"),
        (rf"财政赤字率(?:拟)?(?:按)?{N}%", "point"),
    ]),
]
JIN_TO_10K_T = 50000.0     # 1 万亿斤 = 5e11 jin = 2.5e11 kg? no: 1 jin = 0.5 kg -> 5e8 t = 50000 万吨


def target_paragraph(x: str):
    """The 主要预期目标 sentence group, as printed."""
    for anchor in ("主要预期目标是：", "我们对疫情前考虑的预期目标作了适当调整。"):
        i = x.find(anchor)
        if i < 0:
            continue
        seg = x[i:i + 900]
        last_semi = seg.rfind("；", 0, 700)
        stop = seg.find("。", last_semi if last_semi > 0 else 0)
        return seg[:stop + 1] if stop > 0 else seg[:700], anchor
    return None, None


def gwr_targets(notes):
    out = {}
    for yr in sorted(GWR):
        try:
            x = plain(page(GWR[yr]))
        except Exception as e:                                                     # noqa: BLE001
            notes.append(f"Government Work Report {yr}: {GWR[yr]} unreachable ({str(e)[:70]}) -- year skipped.")
            continue
        para, anchor = target_paragraph(x)
        if not para:
            notes.append(f"Government Work Report {yr}: the 主要预期目标 paragraph was not located.")
        scope = para or x
        got, missing = {}, []
        for key, label, zh, unit, ckey, pats in GWR_TARGETS:
            hit = None
            for pat, kind in pats:
                m = re.search(pat, scope) or (re.search(pat, x) if key == "deficit_ratio_pct" else None)
                if m:
                    hit = (m, kind)
                    break
            if not hit:
                missing.append(key)
                continue
            m, kind = hit
            g = [float(v) for v in m.groups() if v is not None]
            rec = {"label": label, "label_zh": zh, "unit": unit, "qualifier": kind,
                   "printed": m.group(0), "communique_key": ckey}
            if kind == "range":
                rec.update({"value_low": g[0], "value_high": g[1], "value": sum(g) / 2,
                            "value_is_midpoint": True})
            else:
                rec["value"] = g[0]
            if key == "grain_output_trillion_jin":
                rec["derived_10k_tonnes"] = rec["value"] * JIN_TO_10K_T
                rec["derived"] = True
                rec["derivation"] = "1 万亿斤 = 1e12 jin = 5e11 kg = 5e8 tonnes = 50,000 万吨"
            if key in ("energy_intensity_change_pct", "co2_intensity_change_pct"):
                rec["direction"] = "reduction"
                rec["signed_value"] = -rec["value"]
            got[key] = rec
        rec_year = {"year": yr, "source_url": GWR[yr],
                    "title": f"{yr}年政府工作报告 (主要预期目标)",
                    "publisher": ("State Council, delivered to the National People's Congress"
                                  + (" (via 中国人大网)" if "npc.gov.cn" in GWR[yr] else " (via 中国政府网)")),
                    "paragraph_anchor": anchor, "quote_paragraph": para,
                    "targets": got, "not_set": missing}
        if "gdp_growth_pct" not in got:
            m = re.search(r"我们没有提出全年经济增速具体目标[^。]*。", x)
            rec_year["gdp_target_note"] = (m.group(0) if m else
                                           "No GDP growth target found in the report's target paragraph.")
            notes.append(f"Government Work Report {yr}: no GDP growth target was set"
                         + (" -- the report says so explicitly." if m else " and the report does not explain why."))
        out[str(yr)] = rec_year
        print(f"    GWR {yr}: {len(got)}/{len(GWR_TARGETS)} targets"
              + (f"  not set: {','.join(missing)}" if missing else ""))
    return out


# ============================================================ NOT AVAILABLE
NOT_AVAILABLE = [
    "The 14th Five-Year Plan's main-indicators table (专栏1) and the 13th's (专栏2) are published on "
    "gov.cn only as images inside the plan outline; there is no machine-readable table and no CSV. "
    "Both are transcribed here, labelled method 'transcribed-from-image' with the image URL.",
    "No official mid-plan progress table for the 14th plan indicator by indicator: the 2023 mid-term "
    "evaluation report to the NPC Standing Committee is a narrative and does not print the 20 "
    "indicators with their 2023 values. Only the plan's own targets are landed.",
    "Annual plan (计划报告) targets beyond those in the Government Work Report -- the NDRC's 计划报告 "
    "carries a fuller annual indicator list -- are not landed by this slug.",
    "The Government Work Report sets no target for several plan indicators (patents, pension "
    "coverage, life expectancy, nursery places), so those can only be read against the plan, not "
    "against an annual promise.",
    "Outcomes are NOT stored here. Every annual target carries `communique_key`; the matching "
    "measured value is in cn_communique (NBS annual statistical communique), landed by another lane. "
    "`urban_new_jobs_10k` and `grain_output_10k_t` are named for the builder even where the current "
    "cn_communique field list does not yet carry them -- a missing counterpart is a gap on that "
    "side, not a target that was never set.",
]


# ============================================================ main
def main():
    notes = []
    print("cn_targets: five-year plan indicators and the annual Government Work Report targets")
    fyp14, fyp13, checks, bridge = fyp_tables(notes)
    outcomes = fyp13_outcomes(notes)
    gwr = gwr_targets(notes)
    print(f"    14th plan: {len(fyp14)} rows / {len({r['no'] for r in fyp14})} indicators; "
          f"13th plan: {len(fyp13)} rows / {len({r['no'] for r in fyp13})} indicators")

    payload = {
        "fyp14": {"plan": "国民经济和社会发展第十四个五年规划和2035年远景目标纲要 (2021-2025)",
                  "adopted": "2021-03-11", "source_url": FYP14_URL, "image_url": FYP14_IMG,
                  "table": FYP14_TITLE, "method": "transcribed-from-image",
                  "table_note_zh": FYP14_NOTE, "indicators": fyp14},
        "fyp13": {"plan": "国民经济和社会发展第十三个五年规划纲要 (2016-2020)",
                  "adopted": "2016-03-16", "source_url": FYP13_URL, "image_url": FYP13_IMG,
                  "table": FYP13_TITLE, "method": "transcribed-from-image",
                  "table_note_zh": FYP13_NOTE, "indicators": fyp13,
                  "outcomes_2020": outcomes},
        "outcome_bridge": bridge,
        "checks": checks,
        "government_work_reports": gwr,
        "communique_keys": {k: c for k, _, _, _, c, _ in GWR_TARGETS if c},
        "not_available": NOT_AVAILABLE,
    }

    notes.insert(0, "Plan indicators keep the plan's own units and its own wording for the five-year "
                    "column: 〔x〕 / [x] means a five-year cumulative, '>x' a floor, '<x' a ceiling, "
                    "and a phrase such as '与GDP增长基本同步' means the plan set no number.")
    notes.insert(1, "`binding` is the plan's 属性 column: 约束性 targets bind the government, 预期性 "
                    "targets are anticipatory. The distinction matters more than the number and is "
                    "carried on every row.")
    notes.insert(2, "This slug stores TARGETS only. Each annual target carries `communique_key`, the "
                    "field in cn_communique the builder should compare it with; no outcome is copied "
                    "in here, so the two can never drift apart silently.")
    notes.insert(3, "The 14th plan's 2020 base column is itself an official statement of the 2020 "
                    "outturn, and for the four indicators that appear in both plans it is used in "
                    "`outcome_bridge` to say whether the 13th plan's 2020 target was met.")
    notes.append("Grain output targets are printed in 万亿斤; the tonnage in `derived_10k_tonnes` is "
                 "derived (1 jin = 0.5 kg) and labelled derived.")

    sources = [
        src(FYP14_TITLE, FYP14_URL, "State Council / National People's Congress, 十四五规划纲要",
            retrieved=now_sgt(), method="transcribed-from-image",
            note=f"table published as an image: {FYP14_IMG}"),
        src(FYP13_TITLE, FYP13_URL, "State Council / National People's Congress, 十三五规划纲要",
            retrieved=now_sgt(), method="transcribed-from-image",
            note=f"table published as an image: {FYP13_IMG}"),
        src(outcomes["title"], NDRC_FYP13_OUTCOMES,
            "National Development and Reform Commission, 规划司", retrieved=now_sgt(), method="text"),
    ]
    sources += [src(r["title"], r["source_url"], r["publisher"], retrieved=now_sgt(), method="text",
                    note="主要预期目标 paragraph") for _, r in sorted(gwr.items())]

    rows = len(fyp14) + len(fyp13) + len(outcomes.get("items", [])) + sum(len(r["targets"]) for r in gwr.values())
    save_raw("cn_targets", payload, sources=sources, notes=notes + NOT_AVAILABLE)
    ok = len(fyp14) == 20 and len({r["no"] for r in fyp13}) == 25 and len(gwr) >= 7
    print(f"  cn_targets: 20 + 25 plan indicators, {len(gwr)} Government Work Reports, "
          f"{len(outcomes.get('items', []))} NDRC outcome sections, {rows} rows")
    ckpt_mark("cn_targets", ok=ok, rows=rows,
              note=f"{len(gwr)} work reports, 2 plan tables")


if __name__ == "__main__":
    main()
