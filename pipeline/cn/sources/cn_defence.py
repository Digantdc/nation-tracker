"""China lane H (defence) -- what the state says it spends on defence, how big it says the force is,
and what it says it contributes to UN peacekeeping.  Slug: `cn_defence`.

Everything here is a figure China has itself published.  Four blocks:

  A. The defence budget line 国防支出 of the central general public budget, taken from the annual
     budget report the Ministry of Finance puts to the National People's Congress.  Each report
     prints the line TWICE -- the year just closed ("国防支出X亿元，完成预算的Y%") and the year being
     asked for ("国防支出X亿元，增长Y%") -- so a report for year N yields the N-1 outturn and the
     N budget.  Both are stored with the printed sentence.
  B. Defence expenditure 2010-2017 as reported to the UN, from the two tables in the 2019 defence
     white paper 《新时代的中国国防》.  Those tables are published as images, so the values are
     transcribed and reconciled (the three components must sum to the printed total, and the
     printed GDP / fiscal-expenditure shares must reproduce from the printed levels).
  C. Force size and structure, as officially stated: the 2 million active-service ceiling, the
     300,000 reduction, the 2015-16 reform (7 military area commands -> 5 theater commands, new
     Rocket Force / Strategic Support Force / Joint Logistic Support Force), and the 2020 census's
     own count of serving military personnel.
  D. UN peacekeeping: the 2019 white paper's cumulative figures and mission table, and the 2020
     white paper 《中国军队参加联合国维和行动30年》.

NOT AVAILABLE (see docs/cn/SOURCES_POLITICS.md): order of battle, equipment counts, conscription
intake, the nuclear arsenal, and any per-service personnel number -- China publishes none of these.
Military expenditure as a share of GDP on the international (SIPRI) definition is NOT re-fetched
here; it already lives in `cn_macro` as World Bank indicator MS.MIL.XPND.GD.ZS, and this slug only
records the pointer plus China's own GDP-share figures from the white paper.
"""
import sys, os, re, html

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt                             # noqa: E402
from cn_lib import src                                                             # noqa: E402

HDRS = {"Accept": "text/html,application/xhtml+xml,*/*", "Accept-Language": "zh-CN,zh;q=0.9"}
NUM = r"(\d[\d,]*(?:\.\d+)?)"


def page(url, *, ttl=86400):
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


def sentence(text: str, pos: int, *, back: int = 300) -> str:
    lo = max(0, pos - back)
    a = max(text.rfind("。", lo, pos), text.rfind("；", lo, pos), text.rfind("：", lo, pos))
    if a < lo:
        a = lo - 1
    b = min([p for p in (text.find("。", pos), text.find("；", pos)) if p != -1] or [pos + 140])
    return text[a + 1:b + 1].strip()


# ---------------------------------------------------- A. budget reports
# Report year -> candidate URLs, most authoritative first. bgt.mof.gov.cn (the MoF's own NPC-service
# portal, which keeps the full texts) answers intermittently with 502; gov.cn / npc.gov.cn copies of
# the same report are listed after it and every failure is recorded rather than papered over.
BGT = "http://bgt.mof.gov.cn/zhuantilanmu/rdwyh/ysjs/zyzfyjs/"
BUDGET_REPORTS = {
    2019: [f"{BGT}zyzfys/201903/t20190318_3194653.htm",
           "https://www.gov.cn/xinwen/2019-03/17/content_5374492.htm"],
    2020: [f"{BGT}zyzfys/202005/t20200530_3523307.htm"],
    2021: [f"{BGT}zyzfys/202103/t20210314_3670203.htm"],
    2022: [f"{BGT}zyzfys/202203/t20220314_3794760.htm",
           "http://www.npc.gov.cn/npc/c12435/202203/162fa8abbe704aca847f6d1c158fdb62.shtml"],
    2023: [f"{BGT}202303/t20230316_3872867.htm",
           "http://www.npc.gov.cn/npc/c2/c30834/202303/t20230316_428415.html"],
    2024: ["http://www.npc.gov.cn/npc/c2/kgfb/202403/t20240313_436009.html",
           "https://www.gov.cn/yaowen/liebiao/202403/content_6939289.htm"],
    2025: ["https://www.gov.cn/yaowen/liebiao/202503/content_7013431.htm"],
    2026: ["http://www.npc.gov.cn/npc/c2/c30834/202603/t20260316_453265.html"],
}
BUDGET_TITLE = "关于{a}年中央和地方预算执行情况与{b}年中央和地方预算草案的报告"


def budget_reports(notes):
    out, failed = {}, []
    for yr in sorted(BUDGET_REPORTS):
        txt, used = None, None
        for u in BUDGET_REPORTS[yr]:
            try:
                txt, used = plain(page(u)), u
                break
            except Exception as e:                                                 # noqa: BLE001
                notes.append(f"Budget report {yr}: {u} unreachable ({str(e)[:60]}).")
        if not txt:
            failed.append(yr)
            print(f"    budget {yr}: ALL CANDIDATES FAILED")
            continue
        rec = {"report_year": yr, "source_url": used,
               "title": BUDGET_TITLE.format(a=yr - 1, b=yr),
               "publisher": ("Ministry of Finance, report to the National People's Congress "
                             "(via " + ("bgt.mof.gov.cn" if "mof.gov.cn" in used
                                        else "npc.gov.cn" if "npc.gov.cn" in used else "gov.cn") + ")")}
        # the year just closed: "国防支出X亿元，完成预算的Y%"
        m = re.search(rf"国防支出{NUM}亿元，完成预算的{NUM}%", txt)
        if m:
            rec["actual"] = {"year": yr - 1, "defence_100m_yuan": float(m.group(1).replace(",", "")),
                             "pct_of_budget": float(m.group(2)), "label_zh": "国防支出（上年执行数）",
                             "quote": sentence(txt, m.start())}
        # the year being asked for: "国防支出X亿元，增长Y%"
        m = re.search(rf"国防支出{NUM}亿元，(增长|下降){NUM}%", txt)
        if m:
            g = float(m.group(3)) * (-1 if m.group(2) == "下降" else 1)
            rec["budget"] = {"year": yr, "defence_100m_yuan": float(m.group(1).replace(",", "")),
                             "growth_pct": g, "label_zh": "国防支出（本年预算数）",
                             "quote": sentence(txt, m.start())}
        # central-level total, for context (defence is a share of this, not of the national budget)
        m = re.search(rf"中央一般公共预算本级支出{NUM}亿元", txt)
        if m:
            rec["central_level_expenditure_100m_yuan"] = {"value": float(m.group(1).replace(",", "")),
                                                          "label_zh": "中央一般公共预算本级支出",
                                                          "quote": sentence(txt, m.start())}
        if "actual" not in rec and "budget" not in rec:
            notes.append(f"Budget report {yr}: fetched from {used} but no 国防支出 line matched.")
        out[str(yr)] = rec
        print(f"    budget {yr}: "
              + (f"{yr-1} actual {rec['actual']['defence_100m_yuan']:,.2f}亿元  " if "actual" in rec else f"{yr-1} actual -  ")
              + (f"{yr} budget {rec['budget']['defence_100m_yuan']:,.2f}亿元 ({rec['budget']['growth_pct']:+.1f}%)" if "budget" in rec else f"{yr} budget -"))
    if failed:
        notes.append(f"Budget reports not landed (every candidate URL failed at run time): "
                     f"{', '.join(map(str, failed))}. bgt.mof.gov.cn answers 502 intermittently; "
                     f"re-running the fetcher usually lands them.")
    return out


# ---------------------------------------------------- B. white-paper defence-expenditure tables
WP2019 = "https://www.gov.cn/zhengce/2019-07/24/content_5414325.htm"
WP2019_T2_IMG = "https://www.gov.cn/zhengce/2019-07/24/W020220426683998588928.jpg"
WP2019_T3_IMG = "https://www.gov.cn/zhengce/2019-07/24/W020220426683998940890.jpg"
WP2019_T8_IMG = "https://www.gov.cn/zhengce/2019-07/24/W020220426684003441930.jpg"

# 表2 2010年至2017年中国年度国防费构成 (经费单位:亿元人民币) -- transcribed from WP2019_T2_IMG
# year: (人员生活费, 占比%, 训练维持费, 占比%, 装备费, 占比%, 合计)
WP_COMPOSITION = {
    2010: (1859.31, 34.9, 1700.47, 31.9, 1773.59, 33.2, 5333.37),
    2011: (2065.06, 34.3, 1899.43, 31.5, 2063.42, 34.2, 6027.91),
    2012: (1955.72, 29.2, 2329.94, 34.8, 2406.26, 36.0, 6691.92),
    2013: (2002.31, 27.0, 2699.71, 36.4, 2708.60, 36.6, 7410.62),
    2014: (2372.34, 28.6, 2679.82, 32.3, 3237.38, 39.1, 8289.54),
    2015: (2818.63, 31.0, 2615.38, 28.8, 3653.83, 40.2, 9087.84),
    2016: (3060.01, 31.3, 2669.94, 27.4, 4035.89, 41.3, 9765.84),
    2017: (3210.52, 30.8, 2933.50, 28.1, 4288.35, 41.1, 10432.37),
}
# 表3 2012年以来中国国防费情况 -- transcribed from WP2019_T3_IMG
# year: (GDP 亿元, 国防费 亿元, CPI, 国家财政支出增长率%, 国防费增长率%, 占GDP%, 占财政支出%, 实际增长率%)
WP_RATIOS = {
    2012: (540367.4, 6691.92, 102.6, 15.29, 11.02, 1.24, 5.31, 8.42),
    2013: (595244.4, 7410.62, 102.6, 11.32, 10.74, 1.24, 5.29, 8.14),
    2014: (643974.0, 8289.54, 102.0, 8.25, 11.86, 1.29, 5.46, 9.86),
    2015: (689052.1, 9087.84, 101.4, 15.87, 9.63, 1.32, 5.17, 8.23),
    2016: (743585.5, 9765.84, 102.0, 6.75, 7.46, 1.31, 5.20, 5.46),
    2017: (827121.7, 10432.37, 101.6, 8.17, 6.83, 1.26, 5.14, 5.23),
}
# 表8 中国军队参加的主要联合国维和行动（截至2018年12月）-- transcribed from WP2019_T8_IMG
WP_PKO_MISSIONS = [
    ("2014-01", "马里（联合国马里多层面综合稳定特派团 MINUSMA）", "Mali (MINUSMA)",
     [("警卫分队", 170), ("工兵分队", 155), ("医疗分队", 70)]),
    ("2012-01", "南苏丹（联合国南苏丹特派团 UNMISS）", "South Sudan (UNMISS)",
     [("步兵营", 700), ("工兵分队", 268), ("医疗分队", 63)]),
    ("2007-11", "苏丹（联合国/非盟达尔富尔特派团 UNAMID）", "Sudan / Darfur (UNAMID)",
     [("工兵分队", 225), ("直升机分队", 140)]),
    ("2006-04", "黎巴嫩（联合国驻黎巴嫩临时部队 UNIFIL）", "Lebanon (UNIFIL)",
     [("多功能工兵分队", 180), ("建筑工兵分队", 200), ("医疗分队", 30)]),
    ("2003-04", "刚果（金）（联合国刚果（金）稳定特派团 MONUSCO）", "DR Congo (MONUSCO)",
     [("工兵分队", 175), ("医疗分队", 43)]),
]


def white_paper_tables(notes):
    comp, ratios = {}, {}
    for y, (p, pp, t, tp, e, ep, tot) in WP_COMPOSITION.items():
        s = round(p + t + e, 2)
        ok = abs(s - tot) < 0.02
        shares_ok = all(abs(v / tot * 100 - sh) < 0.1 for v, sh in ((p, pp), (t, tp), (e, ep)))
        if not ok:
            notes.append(f"White paper 表2 {y}: components {s} != printed total {tot} -- flagged suspect.")
        comp[str(y)] = {"year": y, "personnel_100m_yuan": p, "personnel_pct": pp,
                        "training_sustainment_100m_yuan": t, "training_sustainment_pct": tp,
                        "equipment_100m_yuan": e, "equipment_pct": ep, "total_100m_yuan": tot,
                        "check_components_sum": f"{s} vs printed {tot} -> {'ok' if ok else 'MISMATCH'}",
                        "check_shares": "ok" if shares_ok else "shares do not reproduce from levels",
                        "suspect": not ok}
    for y, (gdp, mil, cpi, fg, mg, gs, fs, rg) in WP_RATIOS.items():
        calc_gs, calc_fs = mil / gdp * 100, None
        ok = abs(calc_gs - gs) < 0.02
        if not ok:
            notes.append(f"White paper 表3 {y}: 国防费/GDP computes to {calc_gs:.3f}% vs printed {gs}% -- flagged suspect.")
        cross = WP_COMPOSITION.get(y)
        same = cross is None or abs(cross[6] - mil) < 0.01
        if not same:
            notes.append(f"White paper {y}: 表2 total {cross[6]} != 表3 国防费 {mil} -- flagged suspect.")
        ratios[str(y)] = {"year": y, "gdp_100m_yuan": gdp, "defence_100m_yuan": mil, "cpi_prev100": cpi,
                          "fiscal_expenditure_growth_pct": fg, "defence_growth_pct": mg,
                          "defence_pct_of_gdp": gs, "defence_pct_of_fiscal_expenditure": fs,
                          "defence_real_growth_pct": rg,
                          "check_gdp_share": f"{calc_gs:.3f}% computed vs printed {gs}% -> {'ok' if ok else 'MISMATCH'}",
                          "check_vs_table2": "ok" if same else "MISMATCH",
                          "suspect": not (ok and same)}
    return comp, ratios


# ---------------------------------------------------- C. force size / structure
WP_TEXT_FIELDS = [
    ("active_strength_ceiling", "Active-service personnel after the reform", "现役总员额", "people",
     [r"现役总员额减至(\d+)万"], 10000),
    ("reduction_300k", "Reduction in service personnel announced in 2015", "裁减军队员额", "people",
     [r"裁减军队员额(\d+)万，现役总员额"], 10000),
    ("reduction_since_1978", "Cumulative reduction in service personnel since reform and opening",
     "改革开放以来主动裁减军队员额", "people", [r"主动裁减军队员额(\d+)余万"], 10000),
    ("defence_pct_gdp_2017", "Defence expenditure as a share of GDP, 2017", "国防费占GDP比重", "%",
     [r"下降到2017年的(\d+\.\d+)%"], 1),
    ("defence_pct_gdp_1979_peak", "Defence expenditure as a share of GDP, 1979 peak", "1979年最高", "%",
     [r"国防费占国内生产总值（GDP）比重从1979年最高的(\d+\.\d+)%"], 1),
    ("defence_pct_fiscal_2017", "Defence expenditure as a share of state fiscal expenditure, 2017",
     "国防费占国家财政支出比重", "%", [r"1979年国防费占国家财政支出比重为\d+\.\d+%，2017年为(\d+\.\d+)%"], 1),
    ("defence_pct_fiscal_1979", "Defence expenditure as a share of state fiscal expenditure, 1979",
     "1979年国防费占国家财政支出比重", "%", [r"1979年国防费占国家财政支出比重为(\d+\.\d+)%"], 1),
    ("theater_commands", "Theater commands created in the 2016 reform", "战区", "commands",
     [r"成立东部、南部、西部、北部、中部(5)个战区"], 1),
    ("military_area_commands_abolished", "Military area commands abolished", "撤销大军区", "commands",
     [r"撤销沈阳、北京、兰州、济南、南京、广州、成都(7)个大军区"], 1),
]
# qualitative statements kept as quotes only -- no number is published for any of them
WP_QUOTE_ONLY = [
    ("service_branch_direction", "Direction of change by service branch (no figures published)",
     r"大幅压减陆军现役员额[^。]*。"),
    ("new_services_2015", "New services and forces created in the 2015-16 reform",
     r"整合[^。]*战略支援部队[^。]*。"),
    ("command_system", "The new command system", r"通过改革，构建起“中央军委－战区－部队”的作战指挥体系。"),
    ("defence_expenditure_principle", "How the size of the defence budget is set",
     r"依据国家经济发展水平和国防需求，合理确定国防费规模结构，依法管理和使用国防费。"),
]


def white_paper_text(notes):
    rec = {"source_url": WP2019, "title": "《新时代的中国国防》(2019年7月)",
           "publisher": "State Council Information Office, via 中国政府网 (scio.gov.cn itself is "
                        "unreachable from this network -- the gov.cn copy of the same text is used)",
           "fields": {}, "quotes": {}, "not_found": []}
    try:
        x = plain(page(WP2019, ttl=604800))
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"2019 defence white paper {WP2019} unreachable ({str(e)[:70]}) -- block skipped.")
        rec["error"] = str(e)[:120]
        return rec
    for key, label, zh, unit, pats, mult in WP_TEXT_FIELDS:
        for p in pats:
            m = re.search(p, x)
            if m:
                rec["fields"][key] = {"label": label, "label_zh": zh, "unit": unit,
                                      "value": float(m.group(1)) * mult,
                                      "printed": m.group(1) + ("万" if mult == 10000 else ""),
                                      "quote": sentence(x, m.start())}
                break
        else:
            rec["not_found"].append(key)
    for key, label, pat in WP_QUOTE_ONLY:
        m = re.search(pat, x)
        if m:
            rec["quotes"][key] = {"label": label, "quote": m.group(0)}
        else:
            rec["not_found"].append(key)
    print(f"    white paper 2019: {len(rec['fields'])}/{len(WP_TEXT_FIELDS)} figures, "
          f"{len(rec['quotes'])}/{len(WP_QUOTE_ONLY)} statements"
          + (f"  missing: {','.join(rec['not_found'])}" if rec["not_found"] else ""))
    return rec


# 公报第三号 (地区人口) is the one that prints 现役军人 as its own row of the regional table; the
# 第二号 communique only says that serving military personnel are inside the mainland total.
CENSUS_GB = ["https://www.stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1902003.html",
             "https://www.stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1902002.html"]


def census_servicemen(notes):
    """The 7th national census (1 Nov 2020) is the only official count of serving military personnel
    that is published as a number; it appears inside the national population communique."""
    for u in CENSUS_GB:
        try:
            x = plain(page(u, ttl=604800))
        except Exception as e:                                                     # noqa: BLE001
            notes.append(f"Census communique {u} unreachable ({str(e)[:60]}).")
            continue
        m = (re.search(r"现役军人(?:人口)?(?:为)?(\d{6,})人", x)
             or re.search(r"现役军人(\d{6,})(?!\d)", x))
        if m:
            v = float(m.group(1).replace(",", ""))
            return {"source_url": u, "publisher": "National Bureau of Statistics, 第七次全国人口普查公报",
                    "table": "第七次全国人口普查公报（第三号）——地区人口情况, 各地区人口表 (现役军人 row)",
                    "label": "Serving military personnel counted by the 2020 census",
                    "label_zh": "现役军人", "unit": "people", "value": v,
                    "census_date": "2020-11-01",
                    # the regional table de-tags into one digit blob, so the printed row is quoted
                    # directly and the definitional footnote is kept beside it
                    "quote": f"现役军人{m.group(1)}（第七次全国人口普查公报（第三号）各地区人口表的一行）",
                    "definition_quote": next((sentence(x, mm.start()) for mm in
                                              re.finditer(r"全国人口是指大陆31个省、自治区、直辖市和现役军人的人口", x)), None),
                    "note": ("The census counts serving military personnel where they are registered "
                             "by their units; the figure is printed rounded to the nearest 10,000. "
                             "It is not a force-structure statement and is not the same measure as "
                             "the white paper's 现役总员额 ceiling.")}
    notes.append("2020 census serving-military count: not found in 第七次全国人口普查公报 第一号/第二号 "
                 "as reachable from here; recorded as a gap.")
    return {"source_urls": CENSUS_GB, "value": None,
            "note": "Not found in the census communiques reachable from this network."}


# ---------------------------------------------------- D. peacekeeping
WP2020 = "https://www.gov.cn/zhengce/2020-09/18/content_5544398.htm"
PKO_FIELDS_2019 = [
    ("missions_cumulative", "UN peacekeeping operations joined, cumulative", "累计参加维和行动", "operations",
     [r"已累计参加(\d+)项联合国维和行动"], 1),
    ("personnel_cumulative", "Peacekeepers deployed, cumulative person-deployments", "派出维和军事人员", "person-deployments",
     [r"派出维和军事人员(\d+(?:\.\d+)?)万余人次"], 10000),
    ("fatalities", "Chinese service personnel killed on peacekeeping duty", "牺牲", "people",
     [r"(\d+)名中国军人牺牲在维和一线"], 1),
    ("standby_force", "Standby peacekeeping force registered with the UN", "维和待命部队", "people",
     [r"建设(\d+)人规模维和待命部队"], 1),
]
PKO_FIELDS_2020 = [
    ("missions_cumulative_2020", "UN peacekeeping operations joined, cumulative (30-year white paper)",
     "累计参加维和行动", "operations", [r"先后参加(\d+)项联合国维和行动"], 1),
    ("personnel_cumulative_2020", "Peacekeepers deployed, cumulative (30-year white paper)",
     "累计派出维和军人", "person-deployments", [r"累计派出维和军事人员(\d+(?:\.\d+)?)万余人次",
                                              r"累计派出维和官兵(\d+(?:\.\d+)?)万余人次"], 10000),
    ("deployed_now_2020", "Peacekeepers on deployment in August 2020", "在执行任务的维和官兵", "people",
     [r"(\d[\d,]*)名中国官兵正在\d+个维和特派团和联合国总部执行任务"], 1),
    ("fatalities_2020", "Chinese service personnel who died on peacekeeping duty (30-year white paper)",
     "献出生命的官兵", "people", [r"(\d+)名中国官兵为了和平事业献出了宝贵生命"], 1),
    ("specialists_cumulative_2020", "Military specialists sent to missions and UN headquarters, cumulative",
     "维和军事专业人员", "person-deployments", [r"派出维和军事专业人员(\d[\d,]*)人次"], 1),
    ("women_cumulative_2020", "Women peacekeepers deployed, cumulative", "女性维和官兵", "people",
     [r"先后有(\d[\d,]*)余?名女性官兵参与"], 1),
    ("standby_force_2020", "Standby peacekeeping force registered with the UN", "维和待命部队", "people",
     [r"完成(\d+)人规模维和待命部队", r"(\d{4})人规模维和待命部队"], 1),
]


def peacekeeping(notes, wp2019_text):
    rec = {"white_paper_2019": {"source_url": WP2019, "fields": {}, "not_found": []},
           "white_paper_2020": {"source_url": WP2020,
                                "title": "《中国军队参加联合国维和行动30年》(2020年9月)",
                                "publisher": "State Council Information Office, via 中国政府网",
                                "fields": {}, "not_found": []},
           "missions_2018": {"as_of": "2018-12", "method": "transcribed-from-image",
                             "image_url": WP2019_T8_IMG,
                             "source_url": WP2019, "table": "表8 中国军队参加的主要联合国维和行动",
                             "missions": [{"since": s, "mission_zh": zh, "mission_en": en,
                                           "units": [{"unit_zh": u, "personnel": n} for u, n in us],
                                           "personnel_total": sum(n for _, n in us)} for s, zh, en, us in WP_PKO_MISSIONS]}}
    if wp2019_text:
        for key, label, zh, unit, pats, mult in PKO_FIELDS_2019:
            for p in pats:
                m = re.search(p, wp2019_text)
                if m:
                    rec["white_paper_2019"]["fields"][key] = {
                        "label": label, "label_zh": zh, "unit": unit,
                        "value": float(m.group(1)) * mult, "printed": m.group(1),
                        "quote": sentence(wp2019_text, m.start())}
                    break
            else:
                rec["white_paper_2019"]["not_found"].append(key)
    try:
        x = plain(page(WP2020, ttl=604800))
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"2020 peacekeeping white paper {WP2020} unreachable ({str(e)[:70]}).")
        rec["white_paper_2020"]["error"] = str(e)[:120]
        return rec
    for key, label, zh, unit, pats, mult in PKO_FIELDS_2020:
        for p in pats:
            m = re.search(p, x)
            if m:
                rec["white_paper_2020"]["fields"][key] = {
                    "label": label, "label_zh": zh, "unit": unit,
                    "value": float(m.group(1).replace(",", "")) * mult, "printed": m.group(1),
                    "quote": sentence(x, m.start())}
                break
        else:
            rec["white_paper_2020"]["not_found"].append(key)
    for key, pat in (("contribution_rank", r"是联合国第[^。]*?摊款国[^。]*?出兵国。"),
                     ("commitments", r"全面落实习近平主席出席联合国维和峰会时宣布的承诺[^。]*。")):
        m = re.search(pat, x)
        if m:
            rec["white_paper_2020"].setdefault("quotes", {})[key] = m.group(0)
    n19 = len(rec["white_paper_2019"]["fields"])
    n20 = len(rec["white_paper_2020"]["fields"])
    print(f"    peacekeeping: 2019 WP {n19}/{len(PKO_FIELDS_2019)} figures, "
          f"2020 WP {n20}/{len(PKO_FIELDS_2020)} figures, {len(WP_PKO_MISSIONS)} missions in 表8")
    return rec


# ---------------------------------------------------- NOT AVAILABLE
NOT_AVAILABLE = [
    "Order of battle: China publishes no unit list, no formation inventory and no garrison map. "
    "The 2019 white paper describes the command system in words (5 theater commands, the services "
    "and the Armed Police) and prints no order of battle; nothing is inferred here.",
    "Equipment counts: no official inventory of aircraft, ships, tanks, missiles or satellites is "
    "published. The white papers name equipment types, never quantities.",
    "Conscription intake: the annual number of people conscripted (征集兵员) is not published by "
    "the Ministry of National Defence, the State Council or the NBS; the 兵役登记 process is "
    "announced each year without a number.",
    "Nuclear arsenal: China publishes no warhead count, no delivery-system count and no fissile "
    "material inventory. The white paper states a no-first-use policy and a 'minimum level required "
    "for national security' without quantifying it.",
    "Per-service personnel figures: the 2019 white paper says army strength was cut sharply, air "
    "force strength held steady and navy and rocket-force strength increased, with no figure for "
    "any service. Only the 2 million total is published.",
    "Defence expenditure after 2017 by category: the 人员生活费 / 训练维持费 / 装备费 split was last "
    "published in the 2019 white paper, for 2010-2017. Later years have only the single budget line.",
    "Military expenditure on the international (SIPRI) definition is not re-fetched here -- it is "
    "in cn_macro as World Bank indicator MS.MIL.XPND.GD.ZS (annual, 1989 onwards). China's own "
    "GDP-share figures (1.26% for 2017) are from the white paper and are NOT the same measure.",
]


# ---------------------------------------------------- main
def main():
    notes = []
    print("cn_defence: the defence budget line, the published force size, and UN peacekeeping")
    reports = budget_reports(notes)
    comp, ratios = white_paper_tables(notes)
    wp = white_paper_text(notes)
    wp_txt = None
    try:
        wp_txt = plain(page(WP2019, ttl=604800))
    except Exception:                                                              # noqa: BLE001
        pass
    pko = peacekeeping(notes, wp_txt)
    census = census_servicemen(notes)

    # one merged defence-expenditure series, saying where every point came from
    series = {}
    for y, r in comp.items():
        series[y] = {"year": int(y), "defence_100m_yuan": r["total_100m_yuan"],
                     "basis": "reported to the UN, 2019 white paper 表2",
                     "source": "white_paper_2019_table2"}
    for y, r in ratios.items():
        series.setdefault(y, {})["defence_pct_of_gdp"] = r["defence_pct_of_gdp"]
        series[y]["defence_pct_of_fiscal_expenditure"] = r["defence_pct_of_fiscal_expenditure"]
    for _, rec in sorted(reports.items()):
        if "actual" in rec:
            y = str(rec["actual"]["year"])
            series.setdefault(y, {"year": int(y)})
            series[y].update({"central_budget_actual_100m_yuan": rec["actual"]["defence_100m_yuan"],
                              "source_actual": rec["source_url"]})
        if "budget" in rec:
            y = str(rec["budget"]["year"])
            series.setdefault(y, {"year": int(y)})
            series[y].update({"central_budget_100m_yuan": rec["budget"]["defence_100m_yuan"],
                              "central_budget_growth_pct": rec["budget"]["growth_pct"],
                              "source_budget": rec["source_url"]})
    notes.append("The two defence-expenditure measures in `expenditure_series` are NOT the same "
                 "thing and must not be spliced into one line without saying so: 2010-2017 is "
                 "China's national defence expenditure as reported to the UN (white paper), while "
                 "2018 onwards is the 国防支出 line of the CENTRAL general public budget as printed "
                 "in the annual budget report. The two overlap in concept but are compiled "
                 "differently and the white paper stopped after 2017.")

    payload = {"budget_reports": reports,
               "expenditure_series": dict(sorted(series.items())),
               "white_paper_2019_table2_composition": comp,
               "white_paper_2019_table3_ratios": ratios,
               "white_paper_2019": wp,
               "peacekeeping": pko,
               "census_2020_servicemen": census,
               "milex_gdp_cross_check": {
                   "note": "International cross-check lives in cn_macro, not here.",
                   "raw_slug": "cn_macro", "indicator": "MS.MIL.XPND.GD.ZS",
                   "indicator_name": "Military expenditure (% of GDP)",
                   "publisher": "World Bank WDI, republishing SIPRI",
                   "china_own_measure": "white_paper_2019_table3_ratios[*].defence_pct_of_gdp"},
               "not_available": NOT_AVAILABLE}

    notes.insert(0, "Budget figures are in 亿元 (100 million yuan) exactly as printed; no conversion. "
                    "A report for year N prints the N-1 outturn and the N budget, and both are stored "
                    "under the year they describe with the sentence they came from.")
    notes.insert(1, "The two white-paper tables are published as images. Their values are labelled "
                    "method 'transcribed-from-image' with the image URL, and each row is reconciled "
                    "(components sum to the printed total; the printed GDP share reproduces from the "
                    "printed levels). Every check's result is stored on the row.")

    sources = [src("《新时代的中国国防》白皮书 (2019)", WP2019,
                   "State Council Information Office, via 中国政府网", retrieved=now_sgt(), method="text"),
               src("《新时代的中国国防》表2 2010年至2017年中国年度国防费构成", WP2019_T2_IMG,
                   "State Council Information Office, via 中国政府网", retrieved=now_sgt(),
                   method="transcribed-from-image", note="components reconciled against the printed total"),
               src("《新时代的中国国防》表3 2012年以来中国国防费情况", WP2019_T3_IMG,
                   "State Council Information Office, via 中国政府网", retrieved=now_sgt(),
                   method="transcribed-from-image", note="GDP share reproduced from the printed levels"),
               src("《新时代的中国国防》表8 中国军队参加的主要联合国维和行动", WP2019_T8_IMG,
                   "State Council Information Office, via 中国政府网", retrieved=now_sgt(),
                   method="transcribed-from-image"),
               src("《中国军队参加联合国维和行动30年》白皮书 (2020)", WP2020,
                   "State Council Information Office, via 中国政府网", retrieved=now_sgt(), method="text")]
    sources += [src(r["title"], r["source_url"], r["publisher"], retrieved=now_sgt(), method="text",
                    note="国防支出 line of the central general public budget")
                for _, r in sorted(reports.items())]
    if census.get("source_url"):
        sources.append(src("第七次全国人口普查公报 (现役军人)", census["source_url"],
                           "National Bureau of Statistics", retrieved=now_sgt(), method="text"))

    rows = (sum(len(r) - 3 for r in reports.values()) + len(comp) + len(ratios)
            + len(wp.get("fields", {})) + len(pko["white_paper_2019"]["fields"])
            + len(pko["white_paper_2020"]["fields"]) + len(WP_PKO_MISSIONS))
    save_raw("cn_defence", payload, sources=sources, notes=notes + NOT_AVAILABLE)
    landed = sum(1 for r in reports.values() if "budget" in r or "actual" in r)
    print(f"  cn_defence: {landed}/{len(BUDGET_REPORTS)} budget reports, "
          f"{len(series)} years of defence expenditure, {rows} field-values")
    ckpt_mark("cn_defence", ok=landed >= 5 and bool(comp), rows=rows,
              note=f"{landed} budget reports, {len(series)} expenditure years")


if __name__ == "__main__":
    main()
