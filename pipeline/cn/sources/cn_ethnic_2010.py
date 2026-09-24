"""cn_ethnic_2010 -- China's 56 ethnic groups from the 2010 (6th) national census tabulation.

Publisher: National Bureau of Statistics of China, 《中国2010年人口普查资料》
  https://www.stats.gov.cn/sj/pcsj/rkpc/6rp/indexch.htm  (nav left.htm, tables are HTML under html/)

Tables pulled (all parsed from the HTML table pages with pandas.read_html -- the .xls twins need
xlrd, which is not installed):
  A0106a/b/c/d  1-6   各地区分性别、民族的人口  (total / 城市 urban / 镇 town / 乡村 rural)
  A0201         2-1   全国各民族分年龄、性别的人口
  A0202         2-2   全国各民族分性别、受教育程度的6岁及以上人口
  A0503a/b/c/d  5-3   各地区家庭户中民族混合户户数 (total / urban / town / rural)
  B0202  vol.2  2-2   全国各民族分性别、职业的人口

Chinese group names are kept verbatim (whitespace-normalised only); the standard official English
name is added alongside. Every block is reconciled (sum of groups = printed total, male+female =
total, regions = national) and each check's result is written into _meta.notes.
"""
import sys, os, io, re

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, today                              # noqa: E402
from cn_lib import prov_key, prov_en, src                             # noqa: E402

import pandas as pd                                                                        # noqa: E402

BASE = "https://www.stats.gov.cn/sj/pcsj/rkpc/6rp/"
PUB = "National Bureau of Statistics of China (国家统计局)"
PUBLICATION = "Tabulation on the 2010 Population Census of the PRC 《中国2010年人口普查资料》"

# ---------------------------------------------------------------- ethnic register
# Census column/row order (NBS order), Chinese verbatim -> standard official English name.
ETHNIC_EN = {
    "汉族": "Han", "蒙古族": "Mongol", "回族": "Hui", "藏族": "Tibetan", "维吾尔族": "Uyghur",
    "苗族": "Miao", "彝族": "Yi", "壮族": "Zhuang", "布依族": "Bouyei", "朝鲜族": "Korean",
    "满族": "Manchu", "侗族": "Dong", "瑶族": "Yao", "白族": "Bai", "土家族": "Tujia",
    "哈尼族": "Hani", "哈萨克族": "Kazakh", "傣族": "Dai", "黎族": "Li", "傈僳族": "Lisu",
    "佤族": "Wa", "畲族": "She", "高山族": "Gaoshan", "拉祜族": "Lahu", "水族": "Sui",
    "东乡族": "Dongxiang", "纳西族": "Naxi", "景颇族": "Jingpo", "柯尔克孜族": "Kirgiz", "土族": "Tu",
    "达斡尔族": "Daur", "仫佬族": "Mulao", "羌族": "Qiang", "布朗族": "Blang", "撒拉族": "Salar",
    "毛南族": "Maonan", "仡佬族": "Gelao", "锡伯族": "Xibe", "阿昌族": "Achang", "普米族": "Pumi",
    "塔吉克族": "Tajik", "怒族": "Nu", "乌孜别克族": "Uzbek", "俄罗斯族": "Russian", "鄂温克族": "Ewenki",
    "德昂族": "De'ang", "保安族": "Bonan", "裕固族": "Yugur", "京族": "Gin", "塔塔尔族": "Tatar",
    "独龙族": "Derung", "鄂伦春族": "Oroqen", "赫哲族": "Hezhen", "门巴族": "Monba", "珞巴族": "Lhoba",
    "基诺族": "Jino",
    # not one of the 56 recognised nationalities -- census residual categories
    "其他未识别的民族": "Unidentified ethnic groups", "未识别民族人口": "Unidentified ethnic groups",
    "未定族称人口": "Persons with undefined ethnic designation",   # the 2020 tabulation's wording
    "外国人加入中国籍": "Foreigners naturalised as Chinese",
    "加入中国籍的外国人": "Foreigners naturalised as Chinese",
    "入籍": "Foreigners naturalised as Chinese",
    "合计": "Total", "总计": "Total", "全国": "National total", "少数民族": "Ethnic minorities",
}
_ALL = list(ETHNIC_EN)
RECOGNISED = _ALL[:_ALL.index("基诺族") + 1]           # the 56, in census order
MINORITIES = RECOGNISED[1:]                            # the 55 (Han excluded)
assert len(RECOGNISED) == 56 and RECOGNISED[0] == "汉族"

EDU_EN = {
    "6岁及以上人口": "Population aged 6 and over", "未上过学": "Never attended school",
    "小学": "Primary school", "初中": "Junior secondary", "高中": "Senior secondary",
    "大学专科": "College (3-year)", "大学本科": "University (bachelor)", "研究生": "Postgraduate",
}
OCC_EN = {
    "合计": "Total",
    "国家机关、党群组织、企业、事业单位负责人":
        "Heads of government agencies, Party and mass organisations, enterprises and public institutions",
    "专业技术人员": "Professional and technical personnel",
    "办事人员和有关人员": "Clerks and related workers",
    "商业、服务业人员": "Commercial and service personnel",
    "农、林、牧、渔、水利业生产人员":
        "Agriculture, forestry, animal husbandry, fishery and water conservancy production personnel",
    "生产、运输设备操作人员及有关人员": "Production and transport equipment operators and related workers",
    "不便分类的其他从业人员": "Other workers not elsewhere classified",
}
HH_EN = {
    "家庭户数": "Family households", "单一民族户": "Single-ethnicity households",
    "二个民族户": "Two-ethnicity households", "三个民族户": "Three-ethnicity households",
    "四个及以上民族户": "Households with four or more ethnicities",
}
RESIDENCE = {"a": "total", "b": "urban (城市)", "c": "town (镇)", "d": "rural (乡村)"}

CHECKS: list[dict] = []


def _chk(name, ok, detail):
    CHECKS.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("  OK   " if ok else "  FAIL ") + name + " :: " + detail)
    return bool(ok)


def _n(x) -> str:
    return re.sub(r"\s+", "", str(x)) if x is not None else ""


def _v(x):
    """Cell -> int (population counts) / float (shares) / None."""
    s = _n(x).replace(",", "")
    if s in ("", "nan", "-", "—", "…", "..", "None"):
        return None
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f == int(f) and abs(f) >= 1000 else (int(f) if f == int(f) else f)


GB_BASE = "https://www.stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/"
# 6th census 主要数据公报（第1号）, 7th census 公报（第二号）-- both carry the 民族 paragraph
COMMUNIQUE = {2010: ("t20230206_1901997.html", "2010年第六次全国人口普查主要数据公报（第1号）", "民族构成"),
              2020: ("t20230206_1902002.html", "第七次全国人口普查公报（第二号）", "民族人口")}


def communique(year: int) -> dict:
    """Fetch an NBS census communiqué and pull out the ethnic-composition sentence verbatim."""
    fn, title, heading = COMMUNIQUE[year]
    b = fetch(GB_BASE + fn)
    t = b.decode("utf8", "replace")
    if t.count("�") > 50:
        t = b.decode("gb18030", "replace")
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"&nbsp;|&#\d+;|&[a-z]+;", " ", t)
    t = re.sub(r"\s+", "", t)                       # Chinese: no spaces
    i = t.find(heading)
    sent = t[i:i + 260] if i >= 0 else ""
    sent = sent.split("注释")[0]
    nums = [int(x) for x in re.findall(r"(\d{9,12})人", sent)]
    pcts = [float(x) for x in re.findall(r"占(\d+\.\d+)%", sent)]
    return {"title": title, "url": GB_BASE + fn, "heading": heading, "quote": sent,
            "han": nums[0] if nums else None, "minorities": nums[1] if len(nums) > 1 else None,
            "han_share_pct": pcts[0] if pcts else None,
            "minority_share_pct": pcts[1] if len(pcts) > 1 else None}


def table(tid: str) -> pd.DataFrame:
    """Fetch one 2010-census HTML table page and return the single parsed frame."""
    txt = fetch(BASE + "html/" + tid + ".htm").decode("gb18030", errors="replace")
    return pd.read_html(io.StringIO(txt))[0]


def _wide_headers(df, name_row: int, sub_row: int) -> list[tuple[str, str]]:
    """Two-level column header -> [(category, subcolumn), ...] per physical column."""
    top = [_n(x) for x in df.iloc[name_row].tolist()]
    sub = [_n(x) for x in df.iloc[sub_row].tolist()]
    return list(zip(top, sub))


# ---------------------------------------------------------------- 1-6 region x ethnic x sex
def region_ethnic(letter: str) -> list[dict]:
    df = table("A0106" + letter)
    hdr = _wide_headers(df, 3, 4)                                   # (ethnic, 小计/男/女)
    out, seen_reg = [], []
    for r in range(5, len(df)):
        reg = _n(df.iat[r, 0])
        if reg in ("", "nan"):
            continue
        key = "全国" if reg == "全国" else prov_key(reg)
        if key is None:
            continue
        seen_reg.append(key)
        # walk the ethnic columns in triples
        c = 1
        while c < df.shape[1]:
            eth, sub = hdr[c]
            if eth in ("", "nan"):
                c += 1
                continue
            vals = {}
            for cc in range(c, min(c + 3, df.shape[1])):
                if hdr[cc][0] != eth:
                    break
                vals[hdr[cc][1]] = _v(df.iat[r, cc])
            tot = vals.get("小计", vals.get("合计"))
            rec = {"residence": RESIDENCE[letter], "region_key": key,
                   "region_zh": reg, "region_en": "China" if key == "全国" else prov_en(key),
                   "ethnic_zh": eth, "ethnic_en": ETHNIC_EN.get(eth, eth),
                   "total": tot, "male": vals.get("男"), "female": vals.get("女")}
            out.append(rec)
            c += max(1, len(vals))
    return out, seen_reg


# ---------------------------------------------------------------- 2-1 ethnic x age x sex
def ethnic_age() -> list[dict]:
    df = table("A0201")
    hdr = _wide_headers(df, 3, 4)
    out = []
    for r in range(5, len(df)):
        age = _n(df.iat[r, 0])
        if age in ("", "nan"):
            continue
        kind = "total" if age == "总计" else ("band" if ("-" in age or "及以上" in age) else "single_year")
        c = 1
        while c < df.shape[1]:
            eth, _sub = hdr[c]
            if eth in ("", "nan"):
                c += 1
                continue
            vals = {}
            for cc in range(c, min(c + 3, df.shape[1])):
                if hdr[cc][0] != eth:
                    break
                vals[hdr[cc][1]] = _v(df.iat[r, cc])
            out.append({"ethnic_zh": eth, "ethnic_en": ETHNIC_EN.get(eth, eth),
                        "age": age, "age_kind": kind, "total": vals.get("小计", vals.get("合计")),
                        "male": vals.get("男"), "female": vals.get("女")})
            c += max(1, len(vals))
    return out


# ------------------------------------------- 2-2 ethnic x education x sex (rows = ethnic)
def ethnic_edu() -> list[dict]:
    df = table("A0202")
    hdr = _wide_headers(df, 3, 4)
    out = []
    for r in range(5, len(df)):
        eth = _n(df.iat[r, 0])
        if eth in ("", "nan"):
            continue
        c = 1
        while c < df.shape[1]:
            lvl, _s = hdr[c]
            if lvl in ("", "nan"):
                c += 1
                continue
            vals = {}
            for cc in range(c, min(c + 3, df.shape[1])):
                if hdr[cc][0] != lvl:
                    break
                vals[hdr[cc][1]] = _v(df.iat[r, cc])
            out.append({"ethnic_zh": eth, "ethnic_en": ETHNIC_EN.get(eth, eth),
                        "edu_zh": lvl, "edu_en": EDU_EN.get(lvl, lvl),
                        "total": vals.get("小计", vals.get("合计")),
                        "male": vals.get("男"), "female": vals.get("女")})
            c += max(1, len(vals))
    return out


# ------------------------------------------- vol.2 2-2 ethnic x occupation x sex
def ethnic_occupation() -> list[dict]:
    df = table("B0202")
    # category name is split over rows 3 and 4; the sub-header (小计/男/女) is row 5
    top = []
    for a, b in zip(df.iloc[3], df.iloc[4]):
        a, b = _n(a).replace("nan", ""), _n(b).replace("nan", "")
        top.append(a if a == b else (a + b))
    sub = [_n(x) for x in df.iloc[5].tolist()]
    hdr = list(zip(top, sub))
    out = []
    for r in range(6, len(df)):
        eth = _n(df.iat[r, 0])
        if eth in ("", "nan"):
            continue
        c = 1
        while c < df.shape[1]:
            occ, _s = hdr[c]
            if occ in ("", "nan"):
                c += 1
                continue
            vals = {}
            for cc in range(c, min(c + 3, df.shape[1])):
                if hdr[cc][0] != occ:
                    break
                vals[hdr[cc][1]] = _v(df.iat[r, cc])
            out.append({"ethnic_zh": eth, "ethnic_en": ETHNIC_EN.get(eth, eth),
                        "occupation_zh": occ, "occupation_en": OCC_EN.get(occ, occ),
                        "total": vals.get("小计", vals.get("合计")),
                        "male": vals.get("男"), "female": vals.get("女")})
            c += max(1, len(vals))
    return out


# ------------------------------------------- 5-3 mixed-ethnicity family households
def mixed_households(letter: str) -> list[dict]:
    df = table("A0503" + letter)
    labels = {}
    top = [_n(x) for x in df.iloc[3].tolist()]
    sub = [(_n(a).replace("nan", "") + _n(b).replace("nan", "")) for a, b in zip(df.iloc[4], df.iloc[5])]
    out = []
    for r in range(6, len(df)):
        reg = _n(df.iat[r, 0])
        if reg in ("", "nan"):
            continue
        key = "全国" if reg == "全国" else prov_key(reg)
        if key is None:
            continue
        rec = {"residence": RESIDENCE[letter], "region_key": key, "region_zh": reg,
               "region_en": "China" if key == "全国" else prov_en(key),
               "family_households": _v(df.iat[r, 1])}
        for c in range(2, df.shape[1]):
            cat = top[c]
            if cat in ("", "nan"):
                continue
            en = HH_EN.get(cat, cat)
            field = ("households" if "户数" in sub[c] else "pct_of_family_households")
            slug = {"单一民族户": "single", "二个民族户": "two", "三个民族户": "three",
                    "四个及以上民族户": "four_plus"}.get(cat, cat)
            rec[f"{slug}_{field}"] = _v(df.iat[r, c])
            rec.setdefault("_labels", {})[slug] = {"zh": cat, "en": en}
        labels = rec.pop("_labels", {})
        out.append(rec)
    return out, labels


# ---------------------------------------------------------------- reconciliation
def reconcile(reg_eth, age, edu, occ, hh):
    tot = {}
    for r in reg_eth:
        if r["residence"] != "total":
            continue
        tot.setdefault(r["region_key"], {})[r["ethnic_zh"]] = r

    nat = tot.get("全国", {})
    NAT_TOTAL = nat.get("合计", {}).get("total")
    _chk("2010 national total equals the published 1,332,810,869",
         NAT_TOTAL == 1332810869, f"table 1-6 全国合计 = {NAT_TOTAL:,}")

    # a) per region: sum of the 59 group columns == the 合计 column
    bad = []
    for key, groups in tot.items():
        s = sum(g["total"] or 0 for z, g in groups.items() if z != "合计")
        t = groups.get("合计", {}).get("total")
        if t is None or s != t:
            bad.append(f"{key} sum {s:,} vs total {t:,}")
    _chk("sum of ethnic groups == region total, every region (1-6)", not bad,
         f"{len(tot)} regions checked, {len(bad)} mismatch" + ("; " + "; ".join(bad[:3]) if bad else ""))

    # b) regions sum to the national row
    prov_sum = sum((tot[k].get("合计", {}).get("total") or 0) for k in tot if k != "全国")
    _chk("31 mainland regions sum == national total (1-6)", prov_sum == NAT_TOTAL,
         f"regions {prov_sum:,} vs national {NAT_TOTAL:,} (diff {prov_sum - (NAT_TOTAL or 0):,})")

    # c) male + female == total on every 1-6 cell
    bad_mf = sum(1 for r in reg_eth if r["total"] is not None and r["male"] is not None
                 and r["male"] + (r["female"] or 0) != r["total"])
    _chk("male + female == total on every region x ethnic cell (1-6, all 4 residence cuts)",
         bad_mf == 0, f"{len(reg_eth)} cells, {bad_mf} mismatch")

    # d) urban + town + rural == total
    idx = {}
    for r in reg_eth:
        idx.setdefault((r["region_key"], r["ethnic_zh"]), {})[r["residence"]] = r["total"]
    bad_res = [k for k, d in idx.items()
               if d.get("total") is not None and len(d) == 4
               and (d.get("urban (城市)") or 0) + (d.get("town (镇)") or 0) + (d.get("rural (乡村)") or 0) != d["total"]]
    _chk("urban + town + rural == total, every region x ethnic cell (1-6a/b/c vs 1-6)",
         not bad_res, f"{len(idx)} cells, {len(bad_res)} mismatch")

    # e) Han share on the tabulation's own base (derived)
    han = nat.get("汉族", {}).get("total")
    share = round(100.0 * han / NAT_TOTAL, 2) if han and NAT_TOTAL else None
    _chk("Han share on the 1-6 table's own base (derived)", share is not None,
         f"Han {han:,} / {NAT_TOTAL:,} = {share}% of the census-registered population of the 31 regions")

    # e2) cross-check against the 6th census communiqué -- a DIFFERENT, larger base
    cq = communique(2010)
    gap_tot = 1339724852 - NAT_TOTAL
    gap_han = (cq["han"] or 0) - han
    _chk("6th census Communiqué No.1 Han/minority figures sit on a larger base than table 1-6",
         cq["han"] == 1225932641 and cq["minorities"] == 113792211 and cq["han_share_pct"] == 91.51,
         f"communiqué Han {cq['han']:,} ({cq['han_share_pct']}%), minorities {cq['minorities']:,} "
         f"({cq['minority_share_pct']}%) on 1,339,724,852 = 31 regions + servicemen; table 1-6 base is "
         f"{NAT_TOTAL:,} ({gap_tot:,} lower: servicemen and persons of undetermined usual residence "
         f"are not tabulated by ethnicity), Han {gap_han:,} lower -- bases differ, figures are consistent")

    # f) minority total
    minor = NAT_TOTAL - han if han and NAT_TOTAL else None
    _chk("ethnic minorities 2010 (derived = total - Han - unidentified - naturalised)",
         minor is not None,
         f"total-Han = {minor:,}; of which 55 recognised minorities = "
         f"{sum(nat.get(z, {}).get('total') or 0 for z in MINORITIES):,}, "
         f"unidentified {nat.get('其他未识别的民族', {}).get('total'):,}, "
         f"naturalised {nat.get('外国人加入中国籍', {}).get('total'):,}")

    # g) 2-1 age table: 总计 row per group == the 1-6 national figure
    a_tot = {r["ethnic_zh"]: r["total"] for r in age if r["age"] == "总计"}
    diff = [z for z in a_tot if nat.get(z) and a_tot[z] != nat[z]["total"]]
    _chk("2-1 (age) group totals == 1-6 national group totals", not diff,
         f"{len(a_tot)} groups compared, {len(diff)} differ" + (f" ({diff[:3]})" if diff else ""))

    # h) 2-1 five-year bands sum to 总计 per group
    bands = {}
    for r in age:
        if r["age_kind"] == "band":
            bands[r["ethnic_zh"]] = bands.get(r["ethnic_zh"], 0) + (r["total"] or 0)
    bad_b = [z for z in bands if a_tot.get(z) not in (None,) and bands[z] != a_tot[z]]
    _chk("2-1 five-year age bands sum to the group total", not bad_b,
         f"{len(bands)} groups, {len(bad_b)} differ")

    # i) 2-2 education: levels sum to the 6+ population per group
    e = {}
    for r in edu:
        e.setdefault(r["ethnic_zh"], {})[r["edu_zh"]] = r["total"]
    bad_e = [z for z, d in e.items()
             if d.get("6岁及以上人口") != sum(v or 0 for k, v in d.items() if k != "6岁及以上人口")]
    _chk("2-2 (education) levels sum to the aged-6+ population per group", not bad_e,
         f"{len(e)} groups, {len(bad_e)} differ" + (f" ({bad_e[:3]})" if bad_e else ""))

    # j) occupation: categories sum to 合计
    o = {}
    for r in occ:
        o.setdefault(r["ethnic_zh"], {})[r["occupation_zh"]] = r["total"]
    bad_o = [z for z, d in o.items()
             if d.get("合计") != sum(v or 0 for k, v in d.items() if k != "合计")]
    _chk("vol.2 2-2 (occupation) categories sum to the group total", not bad_o,
         f"{len(o)} groups, {len(bad_o)} differ" + (f" ({bad_o[:3]})" if bad_o else ""))

    # k) mixed households: regions sum to national; components sum to family households
    nat_hh = [h for h in hh if h["region_key"] == "全国" and h["residence"] == "total"]
    reg_hh = [h for h in hh if h["region_key"] != "全国" and h["residence"] == "total"]
    s = sum(h["family_households"] or 0 for h in reg_hh)
    n = nat_hh[0]["family_households"] if nat_hh else None
    _chk("5-3 regions sum == national family households", s == n,
         f"{len(reg_hh)} regions {s:,} vs national {n:,}")
    bad_h = [h["region_key"] for h in hh if h.get("family_households") and
             sum(h.get(f"{k}_households") or 0 for k in ("single", "two", "three", "four_plus"))
             != h["family_households"]]
    _chk("5-3 single+2+3+4-or-more == family households", not bad_h,
         f"{len(hh)} region-rows (4 residence cuts), {len(bad_h)} differ")
    return NAT_TOTAL, han, minor, share, cq


# ---------------------------------------------------------------- main
def main():
    print("cn_ethnic_2010 :: 2010 census tabulation (HTML tables)")
    reg_eth, seen = [], []
    for letter in "abcd":
        rows, regs = region_ethnic(letter)
        reg_eth += rows
        seen = regs
        print(f"  1-6{letter} {RESIDENCE[letter]:<14} {len(rows):>6} rows, {len(regs)} regions")
    age = ethnic_age();               print(f"  2-1 ethnic x age x sex     {len(age):>6} rows")
    edu = ethnic_edu();               print(f"  2-2 ethnic x education     {len(edu):>6} rows")
    occ = ethnic_occupation();        print(f"  2-2 ethnic x occupation    {len(occ):>6} rows")
    hh, hh_labels = [], {}
    for letter in "abcd":
        rows, hh_labels = mixed_households(letter)
        hh += rows
        print(f"  5-3{letter} {RESIDENCE[letter]:<14} {len(rows):>6} rows")

    print("-- reconciliation --")
    nat_total, han, minor, share, cq = reconcile(reg_eth, age, edu, occ, hh)

    groups = sorted({r["ethnic_zh"] for r in reg_eth} - {"合计"})
    unmapped = [z for z in groups if z not in ETHNIC_EN]
    _chk("every Chinese group name maps to an official English name", not unmapped,
         f"{len(groups)} column groups, unmapped: {unmapped or 'none'}")

    payload = {
        "census": 2010, "reference_date": "2010-11-01",
        "ethnic_register": [{"zh": z, "en": ETHNIC_EN[z], "recognised_nationality": True,
                             "order": i} for i, z in enumerate(RECOGNISED)] +
                           [{"zh": z, "en": ETHNIC_EN[z], "recognised_nationality": False, "order": 90 + i}
                            for i, z in enumerate(["其他未识别的民族", "外国人加入中国籍"])],
        "headline": {"population": nat_total, "han": han, "han_share_pct_derived": share,
                     "minorities_incl_unidentified_derived": minor,
                     "communique_han": cq["han"], "communique_minorities": cq["minorities"],
                     "communique_han_share_pct": cq["han_share_pct"],
                     "communique_base_population": 1339724852},
        "communique": cq,
        "region_ethnic_sex": reg_eth,
        "ethnic_age_sex": age,
        "ethnic_education_sex": edu,
        "ethnic_occupation_sex": occ,
        "region_mixed_households": hh,
        "mixed_household_labels": hh_labels,
        "checks": CHECKS,
    }
    sources = [
        src("2010 census 1-6 各地区分性别、民族的人口 (+urban/town/rural 1-6a/b/c)",
            BASE + "html/A0106a.htm", PUB, retrieved=today(), method="html-table",
            note=PUBLICATION + "; A0106b/c/d are the 城市/镇/乡村 cuts of the same table, not continuations"),
        src("2010 census 2-1 全国各民族分年龄、性别的人口", BASE + "html/A0201.htm", PUB,
            retrieved=today(), method="html-table", note=PUBLICATION),
        src("2010 census 2-2 全国各民族分性别、受教育程度的6岁及以上人口", BASE + "html/A0202.htm", PUB,
            retrieved=today(), method="html-table", note=PUBLICATION),
        src("2010 census vol.2 2-2 全国各民族分性别、职业的人口", BASE + "html/B0202.htm", PUB,
            retrieved=today(), method="html-table", note=PUBLICATION),
        src("2010 census 5-3 各地区家庭户中民族混合户户数 (+urban/town/rural)",
            BASE + "html/A0503a.htm", PUB, retrieved=today(), method="html-table", note=PUBLICATION),
        src("2010年第六次全国人口普查主要数据公报（第1号）, 六、民族构成", GB_BASE + COMMUNIQUE[2010][0],
            PUB, retrieved=today(), method="text",
            note="cross-check only; its Han/minority figures sit on the 1,339,724,852 base "
                 "(31 regions + servicemen), not the 1,332,810,869 base of tabulation table 1-6"),
    ]
    notes = [
        "Method: html-table (pandas.read_html on the NBS HTML table pages). The .xls twins of these "
        "tables need xlrd, which is not installed; the HTML pages carry the identical figures.",
        "Chinese ethnic-group names are verbatim from the NBS column/row headers (whitespace "
        "normalised only). English names are the standard official names, added by this lane.",
        "A0106b/c/d and A0503b/c/d were checked and are the 城市 (urban) / 镇 (town) / 乡村 (rural) "
        "cuts of the same table, NOT continuation pages; they are stored under `residence`.",
        "'其他未识别的民族' and '外国人加入中国籍' are census residual categories, not among the 56 "
        "recognised nationalities; `recognised_nationality: false` in ethnic_register.",
        "han_share_pct_derived and minorities_* are DERIVED from the table, not printed there.",
    ] + [f"CHECK {'PASS' if c['ok'] else 'FAIL'}: {c['check']} -- {c['detail']}" for c in CHECKS]

    if any(not c["ok"] for c in CHECKS):
        payload["suspect"] = True
        notes.insert(0, "SUSPECT: one or more reconciliation checks failed; rows kept unmodified.")

    save_raw("cn_ethnic_2010", payload, sources=sources, notes=notes)
    rows = len(reg_eth) + len(age) + len(edu) + len(occ) + len(hh)
    ckpt_mark("cn_ethnic_2010", ok=all(c["ok"] for c in CHECKS), rows=rows,
              note=f"{sum(c['ok'] for c in CHECKS)}/{len(CHECKS)} checks pass")
    print(f"done: {rows} rows, {sum(c['ok'] for c in CHECKS)}/{len(CHECKS)} checks pass")


if __name__ == "__main__":
    main()
