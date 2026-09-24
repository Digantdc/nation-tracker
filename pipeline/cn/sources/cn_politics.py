"""China lane H (politics) -- who sits in the state's representative bodies, who is in the Party,
and how the executive is organised.  Slug: `cn_politics`.

Five blocks, each from a primary government or Party publication:

  A. NPC deputies         -- the Credentials Committee's 代表资格审查报告 for the 12th (2013),
                             13th (2018) and 14th (2023) National People's Congress.  These reports
                             are the ONLY official statement of the composition of a convocation
                             (总数 / 少数民族 / 妇女 / 一线工人农民 / 专业技术人员 / 党政领导干部 /
                             连任 / 归侨), and each figure here keeps the sentence it came from.
  B. NPC Standing Committee -- the leadership block published on npc.gov.cn's front page
                             (委员长 / 副委员长 / 秘书长).  The full 委员 roll, and therefore the
                             Standing Committee's total size, is NOT published as a figure on any
                             page reachable from here -- recorded as a gap, not guessed.
  C. CPPCC National Committee -- the National Committee's own account of how the 14th committee's
                             membership was formed (2172 members, 34 界别).
  D. CPC membership       -- the annual 中国共产党党内统计公报 (Organisation Department of the CPC
                             Central Committee, published每年6月30日).  The whole archive on
                             共产党员网 is walked, so every year the column lists is landed; the
                             brief's 2018-2024 window is the subset that must not be missing.
  E. The executive        -- 国务院组织机构 (the State Council's own register of its constituent
                             departments and the other bodies under it) and the constitutional
                             count of provincial-level administrative divisions.

There are no competitive national elections in China and no vote-share, turnout or opinion-poll
series to land; see the NOT AVAILABLE notes at the bottom of this file and in
docs/cn/SOURCES_POLITICS.md.  Nothing in this module is derived except where `derived: true` says so.
"""
import sys, os, re, html, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt                             # noqa: E402
from cn_lib import src                                                             # noqa: E402

HDRS = {"Accept": "text/html,application/xhtml+xml,*/*", "Accept-Language": "zh-CN,zh;q=0.9"}
NUM = r"(\d[\d,]*(?:\.\d+)?)"


# ------------------------------------------------------------------ helpers
def page(url, *, ttl=86400, referer=None):
    h = dict(HDRS)
    if referer:
        h["Referer"] = referer
    b = fetch(url, headers=h, ttl=ttl)
    txt = None
    for enc in ("utf8", "gb18030"):
        try:
            txt = b.decode(enc)
            break
        except Exception:                                                          # noqa: BLE001
            continue
    return txt or b.decode("utf8", "replace")


def plain(t: str) -> str:
    """De-tag a CMS page and restore the printed Chinese sentence (the CMS pads tokens with
    whitespace, which would otherwise break every anchored regex)."""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", t, flags=re.S)
    return re.sub(r"[ \t　\r\n]+", "", html.unescape(re.sub(r"<[^>]+>", "", t)))


def sentence(text: str, pos: int, *, back: int = 260) -> str:
    """The printed sentence containing offset `pos` (Chinese full stop / semicolon delimited).

    The backward search is capped at `back` characters so that a figure in the FIRST sentence of an
    article never drags the site's navigation chrome into the quote."""
    lo = max(0, pos - back)
    arrow = text.rfind("-->", lo, pos)
    a = max(text.rfind("。", lo, pos), text.rfind("；", lo, pos), arrow + 2 if arrow >= 0 else -1)
    if a < lo:
        a = lo - 1
    b = min([p for p in (text.find("。", pos), text.find("；", pos)) if p != -1] or [pos + 120])
    return text[a + 1:b + 1].strip()


def grab(text, key, label, unit, patterns, out, missing, *, note=None):
    """Try each (regex, group-count) in turn; store value + the sentence it came from."""
    for pat in patterns:
        m = re.search(pat, text)
        if not m:
            continue
        g = [x for x in m.groups() if x is not None]
        rec = {"label": label, "unit": unit, "quote": sentence(text, m.start())}
        rec["value"] = float(g[0].replace(",", ""))
        if len(g) > 1:
            rec["share_pct"] = float(g[1].replace(",", ""))
        if note:
            rec["note"] = note
        out[key] = rec
        return True
    missing.append(key)
    return False


# ------------------------------------------------- A. NPC deputies by convocation
# Each entry: the Credentials Committee report that confirmed that convocation's deputies.
NPC_REPORTS = [
    ("14", 2023, "第十三届全国人民代表大会常务委员会代表资格审查委员会关于第十四届全国人民代表大会代表的代表资格的审查报告",
     "http://www.npc.gov.cn/npc/c2/c30834/202302/t20230224_423657.html", "National People's Congress (中国人大网)"),
    ("13", 2018, "第十二届全国人民代表大会常务委员会代表资格审查委员会关于第十三届全国人民代表大会代表的代表资格的审查报告",
     "http://www.npc.gov.cn/npc/c2/c30834/201905/t20190521_279515.html", "National People's Congress (中国人大网)"),
    ("12", 2013, "2987名十二届全国人大代表的代表资格确认全部有效 代表结构进一步优化 (十一届全国人大常委会代表资格审查委员会报告的发布稿)",
     "http://www.npc.gov.cn/zgrdw/huiyi/cwh/1131/2013-02/27/content_1758883.htm",
     "National People's Congress (中国人大网), Xinhua release"),
]
# The 12th NPC's own credentials report predates the npc.gov.cn CMS migration and is not served as a
# standalone page; the release quoting it in full is used, with the gov.cn copy as a fallback.
NPC_FALLBACK = {"12": "https://www.gov.cn/ldhd/2013-02/27/content_2341050.htm"}

NPC_FIELDS = [
    ("deputies_total", "Deputies whose credentials were confirmed", "总数", "people", [
        rf"(\d[\d,]*)名第?十[二三四]届全国人民代表大会代表的代表资格有效",
        rf"(\d[\d,]*)名代表的代表资格全部有效",
        rf"确认(\d[\d,]*)名十[二三四]届全国人大代表的代表资格全部有效",
        rf"共选举产生(?:了)?(\d[\d,]*)名十[二三四]届全国人大代表",
        rf"共选举产生中华人民共和国第十[二三四]届全国人民代表大会代表(\d[\d,]*)名",
    ]),
    ("women", "Women deputies", "妇女代表", "people", [
        rf"妇女代表{NUM}名，占代表总数的?{NUM}%",
    ]),
    ("ethnic_minority", "Ethnic-minority deputies", "少数民族代表", "people", [
        rf"少数民族代表{NUM}名，占代表总数的?{NUM}%",
    ]),
    ("workers_farmers", "Front-line worker and farmer deputies", "一线工人、农民代表", "people", [
        rf"一线工人、农民代表{NUM}名(?:（其中有\d[\d,]*名农民工代表）)?，占代表总数的?{NUM}%",
        rf"来自一线的工人、农民代表{NUM}名，占代表总数的?{NUM}%",
    ]),
    ("professionals", "Professional and technical deputies", "专业技术人员代表", "people", [
        rf"专业技术人员代表{NUM}名，占代表总数的?{NUM}%",
    ]),
    ("party_gov_cadres", "Party and government leading-cadre deputies", "党政领导干部代表", "people", [
        rf"党政领导干部代表{NUM}名，占代表总数的?{NUM}%",
    ]),
    ("re_elected", "Deputies serving a further term", "连任代表", "people", [
        rf"连任代表{NUM}名，占代表总数的?{NUM}%",
    ]),
    ("returned_overseas_chinese", "Returned-overseas-Chinese deputies", "归侨代表", "people", [
        rf"归侨代表{NUM}名",
    ]),
    ("migrant_worker_deputies", "of whom migrant-worker deputies", "农民工代表", "people", [
        rf"其中有{NUM}名农民工代表",
    ]),
    ("electoral_units", "Electoral units returning deputies", "选举单位", "units", [
        rf"(\d+)个选举单位的第十[二三四]届全国人民代表大会代表的选举符合法律规定",
        rf"全国(\d+)个选举单位共选举产生",
        rf"(\d+)个选举单位",
    ]),
    ("college_educated_pct", "Deputies educated to junior-college level or above",
     "具有大专以上文化程度", "%", [
        rf"具有大专以上文化程度的占{NUM}%",
    ]),
]


def npc_deputies(notes):
    out = {}
    for conv, year, title, url, publisher in NPC_REPORTS:
        urls = [url] + ([NPC_FALLBACK[conv]] if conv in NPC_FALLBACK else [])
        txt = None
        for u in urls:
            try:
                txt = plain(page(u))
                url = u
                break
            except Exception as e:                                                 # noqa: BLE001
                notes.append(f"NPC {conv}th: {u} unreachable ({str(e)[:70]}).")
        if not txt:
            notes.append(f"NPC {conv}th convocation: no reachable copy of the credentials report -- convocation skipped.")
            continue
        got, missing = {}, []
        for key, label, zh, unit, pats in NPC_FIELDS:
            grab(txt, key, label, unit, pats, got, missing)
            if key in got:
                got[key]["label_zh"] = zh
        # reconciliation: every share that is printed must match value / total
        tot = (got.get("deputies_total") or {}).get("value")
        checks = []
        for k, v in got.items():
            if k == "deputies_total" or "share_pct" not in v or not tot:
                continue
            calc = v["value"] / tot * 100
            ok = abs(calc - v["share_pct"]) < 0.02
            checks.append(f"{k}: printed {v['share_pct']}% vs {calc:.2f}% computed -> {'ok' if ok else 'MISMATCH'}")
            if not ok:
                v["suspect"] = True
        out[conv] = {"convocation": int(conv), "elected": year, "title": title,
                     "source_url": url, "publisher": publisher,
                     "fields": got, "not_found": missing, "checks": checks}
        notes.extend(f"NPC {conv}th {c}" for c in checks if "MISMATCH" in c)
        print(f"    NPC {conv}th ({year}): {len(got)}/{len(NPC_FIELDS)} fields"
              + (f"  missing: {','.join(missing)}" if missing else ""))
    return out


# ------------------------------------------------- B. NPC Standing Committee
NPC_HOME = "http://www.npc.gov.cn/"


def npc_standing_committee(notes):
    """The front page carries the Standing Committee's leadership block. The full 委员 roll (and so
    the Committee's total size) is not published as a figure on any page reachable from here."""
    rec = {"source_url": NPC_HOME, "publisher": "National People's Congress (中国人大网)",
           "convocation": 14, "method": "nav-block"}
    try:
        t = page(NPC_HOME, ttl=43200)
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"NPC Standing Committee: {NPC_HOME} unreachable ({str(e)[:70]}).")
        return {"error": str(e)[:120], **rec}
    # The leadership sits in a structured <div class="nameBox"> block: one <font> per office,
    # one <a> per person. Parsing the markup (not the de-tagged text) keeps two-character names
    # from being run together.
    nb = re.search(r'<div class="nameBox">(.*?)</div>', t, flags=re.S)
    if not nb:
        notes.append("NPC Standing Committee: the nameBox leadership block was not found on npc.gov.cn.")
        return {"error": "leadership block not matched", **rec}
    offices, cur = {}, None
    for kind, body in re.findall(r"<font>(.*?)</font>|<a [^>]*>(.*?)</a>", nb.group(1), flags=re.S):
        if kind:
            cur = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", kind)))
            offices.setdefault(cur, [])
        elif cur:
            nm = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", body)))
            if nm:
                offices[cur].append(nm)
    vice = offices.get("副委员长", [])
    chair = offices.get("委员长", [])
    sg = offices.get("秘书长", [])
    if not (chair and vice and sg):
        notes.append(f"NPC Standing Committee: nameBox parsed but offices incomplete ({list(offices)}).")
    rec.update({
        "chairman": {"names": chair, "count": len(chair), "label_zh": "委员长"},
        "vice_chairpersons": {"names": vice, "count": len(vice), "label_zh": "副委员长"},
        "secretary_general": {"names": sg, "count": len(sg), "label_zh": "秘书长"},
        "leadership_total": len(chair) + len(vice) + len(sg),
        "members_total": None,
        "members_total_note": ("The number of 委员 (ordinary members), and therefore the Standing "
                               "Committee's total size, is not stated as a figure on any npc.gov.cn "
                               "page reachable from this network; only the roll of names is published, "
                               "in the 全国人民代表大会公报. Not estimated here."),
    })
    print(f"    NPCSC: 委员长 {len(chair)} + 副委员长 {len(vice)} + 秘书长 {len(sg)} "
          f"= {rec['leadership_total']} named; 委员 count not published")
    return rec


# ------------------------------------------------- C. CPPCC National Committee
CPPCC_URL = "http://www.cppcc.gov.cn/zxww/2023/01/18/ARTI1674006413630230.shtml"
CPPCC_LIST = "http://www.cppcc.gov.cn/zxww/2023/01/18/ARTI1674005617470226.shtml"
CPPCC_FIELDS = [
    ("members_total", "Members of the 14th CPPCC National Committee", "委员总数", "people",
     [rf"协商决定第十四届全国政协委员{NUM}名"]),
    ("cpc_members", "Of whom Communist Party members", "中共委员", "people",
     [rf"中共委员{NUM}名，占{NUM}%"]),
    ("non_cpc_members", "Of whom non-Party members", "非中共委员", "people",
     [rf"非中共委员{NUM}名，占{NUM}%"]),
    ("mean_age", "Mean age of members", "平均年龄", "years",
     [rf"平均年龄{NUM}岁"]),
    ("university_educated", "Members with university education or above", "大学以上学历", "people",
     [rf"大学以上学历{NUM}名"]),
    ("academicians", "Members who are CAS or CAE academicians", "两院院士", "people",
     [rf"中国科学院院士、中国工程院院士共{NUM}名"]),
]


def cppcc(notes):
    rec = {"source_url": CPPCC_URL, "name_list_url": CPPCC_LIST,
           "publisher": "National Committee of the CPPCC (中国政协网)", "convocation": 14}
    try:
        x = plain(page(CPPCC_URL))
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"CPPCC: {CPPCC_URL} unreachable ({str(e)[:70]}).")
        return {"error": str(e)[:120], **rec}
    got, missing = {}, []
    for key, label, zh, unit, pats in CPPCC_FIELDS:
        grab(x, key, label, unit, pats, got, missing)
        if key in got:
            got[key]["label_zh"] = zh
    m = re.search(r"(?:设|共设|设有)(\d{2})个界别", x)
    if m:
        got["sectors"] = {"label": "Sectoral groups (界别)", "label_zh": "界别", "unit": "groups",
                          "value": float(m.group(1)), "quote": sentence(x, m.start())}
    else:
        missing.append("sectors")
        notes.append("CPPCC: the count of 界别 (sectoral groups) is not printed as a figure in the "
                     "formation article; the groups are listed by name in the 委员名单 "
                     f"({CPPCC_LIST}) but are not counted there, and no other reachable "
                     "cppcc.gov.cn page states the number. Left as a gap rather than counted by hand.")
    m2 = re.search(r"新设(?:立)?(?:了)?[“\"]?环境资源界[”\"]?", x)
    if m2:
        rec["new_sector_2023"] = {"label": "Sectoral group added for the 14th committee",
                                  "label_zh": "环境资源界", "quote": sentence(x, m2.start())}
    rec.update({"fields": got, "not_found": missing})
    print(f"    CPPCC 14th: {len(got)}/{len(CPPCC_FIELDS)+1} fields"
          + (f"  missing: {','.join(missing)}" if missing else ""))
    return rec


# ------------------------------------------------- D. CPC membership communiques
CPC_INDEX = "https://news.12371.cn/dzybmbdj/zzb/dntjgb/"
CPC_YEARS_REQUIRED = [str(y) for y in range(2018, 2025)]     # brief: 2018-2024 must land

CPC_FIELDS = [
    ("members_total_10k", "Party members, total", "党员总数", "万名", [
        rf"中国共产党党员总数为{NUM}万名",
    ]),
    ("members_net_increase_10k", "Net increase in members over the previous count", "净增", "万名", [
        rf"比\d{{4}}年底净增{NUM}万名", rf"比上年净增{NUM}万名",
    ]),
    ("members_growth_pct", "Growth in members over the previous count", "增幅", "%", [
        rf"净增\d[\d,]*(?:\.\d+)?万名，增幅为{NUM}%",
    ]),
    ("grassroots_orgs_10k", "Grassroots Party organisations", "基层组织", "万个", [
        rf"中国共产党现有基层组织{NUM}万个",
    ]),
    ("grassroots_committees_10k", "of which grassroots Party committees", "基层党委", "万个", [
        rf"基层党委{NUM}万个",
    ]),
    ("general_branches_10k", "of which general branches", "总支部", "万个", [
        rf"总支部{NUM}万个",
    ]),
    ("branches_10k", "of which branches", "支部", "万个", [
        rf"[，、]支部{NUM}万个",
    ]),
    ("female_10k", "Women members", "女党员", "万名", [
        rf"女党员{NUM}万名，占党员总数的{NUM}%",
    ]),
    ("minority_10k", "Ethnic-minority members", "少数民族党员", "万名", [
        rf"少数民族党员{NUM}万名，占{NUM}%",
    ]),
    ("college_10k", "Members with college education or above", "大专及以上学历党员", "万名", [
        rf"大专及以上学历党员{NUM}万名，占{NUM}%",
    ]),
    ("new_members_10k", "Members admitted during the period", "发展党员", "万名", [
        rf"\d{{4}}年共发展党员{NUM}万名",
        rf"共发展党员{NUM}万名",
    ]),
    ("new_female_10k", "Women among members admitted", "发展女党员", "万名", [
        rf"发展女党员{NUM}万名，占{NUM}%",
    ]),
    ("new_minority_10k", "Ethnic minorities among members admitted", "发展少数民族党员", "万名", [
        rf"发展少数民族党员{NUM}万名，占{NUM}%",
    ]),
    ("new_under35_10k", "Members admitted aged 35 or under", "发展35岁及以下党员", "万名", [
        rf"发展35岁及以下党员{NUM}万名，占{NUM}%",
    ]),
    ("new_college_10k", "Members admitted with college education or above", "发展大专及以上学历党员", "万名", [
        rf"发展具有大专及以上学历的党员{NUM}万名，占{NUM}%",
    ]),
    ("applicants_10k", "People who had applied to join", "入党申请人", "万名", [
        rf"全国入党申请人{NUM}万名",
    ]),
    ("activists_10k", "Party activists", "入党积极分子", "万名", [
        rf"入党积极分子{NUM}万名",
    ]),
    ("local_committees", "Local Party committees at all levels", "地方委员会", "个", [
        rf"全国共有党的各级地方委员会(\d[\d,]*)个",
    ]),
]
CPC_AGE_BANDS = [("age_le30_10k", "30岁及以下", r"30岁及以下党员{n}万名"),
                 ("age_31_35_10k", "31至35岁", r"31至35岁党员{n}万名"),
                 ("age_36_40_10k", "36至40岁", r"36至40岁党员{n}万名"),
                 ("age_41_45_10k", "41至45岁", r"41至45岁党员{n}万名"),
                 ("age_46_50_10k", "46至50岁", r"46至50岁党员{n}万名"),
                 ("age_51_55_10k", "51至55岁", r"51至55岁党员{n}万名"),
                 ("age_56_60_10k", "56至60岁", r"56至60岁党员{n}万名"),
                 ("age_ge61_10k", "61岁及以上", r"61岁及以上党员{n}万名")]
CPC_OCCUPATIONS = [("occ_workers_10k", "工人（工勤技能人员）", r"工人（工勤技能人员）{n}万名"),
                   ("occ_farmers_herders_fishers_10k", "农牧渔民", r"农牧渔民{n}万名"),
                   ("occ_professionals_10k", "企事业单位、社会组织专业技术人员", r"企事业单位、社会组织专业技术人员{n}万名"),
                   ("occ_managers_10k", "企事业单位、社会组织管理人员", r"企事业单位、社会组织管理人员{n}万名"),
                   ("occ_party_gov_staff_10k", "党政机关工作人员", r"党政机关工作人员{n}万名"),
                   ("occ_students_10k", "学生", r"[，、]学生{n}万名"),
                   ("occ_other_10k", "其他职业人员", r"其他职业人员{n}万名"),
                   ("occ_retired_10k", "离退休人员", r"离退休人员{n}万名")]


def cpc_membership(notes):
    """Walk the Organisation Department's 党内统计公报 column and extract every edition it lists."""
    years, listing = {}, {}
    try:
        idx = page(CPC_INDEX, ttl=43200)
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"CPC statistics communique index {CPC_INDEX} unreachable ({str(e)[:70]}) -- block skipped.")
        return {"index_url": CPC_INDEX, "years": {}, "error": str(e)[:120]}
    for href, anchor in re.findall(r'href="(https?://[^"]*12371[^"]+\.shtml)"[^>]*>\s*([^<]{4,80}?)\s*</a>', idx):
        a = html.unescape(anchor).strip()
        if "统计公报" not in a or a.startswith(("图解", "一图")):
            continue
        # Two editions carry the year 2021: the centenary snapshot (截至2021年6月5日) and the
        # ordinary year-end one (截至2021年12月31日). Key a year-end edition by its year and any
        # other edition by its full as-of date, so neither displaces the other.
        m = re.search(r"截至(\d{4})年(?:(\d{1,2})月(\d{1,2})日)?", a) or re.search(r"^(\d{4})年中国共产党", a)
        if not m:
            continue
        key = m.group(1)
        if m.lastindex and m.lastindex >= 3 and m.group(2) and not (m.group(2) == "12" and m.group(3) == "31"):
            key = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
        listing.setdefault(key, {"url": href, "anchor": a})
    print(f"  cn_politics: CPC communique column lists {len(listing)} editions: "
          f"{', '.join(sorted(listing, reverse=True))}")

    for yr in sorted(listing, reverse=True):
        url = listing[yr]["url"]
        try:
            x = plain(page(url))
        except Exception as e:                                                     # noqa: BLE001
            notes.append(f"CPC communique {yr}: {url} unreachable ({str(e)[:70]}) -- year skipped.")
            continue
        # trim the 共产党员网 page chrome so every quote is a sentence of the communique itself
        head = re.search(r"截至\d{4}年(?:\d{1,2}月\d{1,2}日|底)?，?中国共产党党员总数", x) or \
               re.search(r"截至\d{4}年", x)
        if head:
            x = x[head.start():]
        tail = re.search(r"（注：本公报|延伸阅读|发布时间：", x)
        if tail:
            x = x[:tail.end()]
        got, missing = {}, []
        for key, label, zh, unit, pats in CPC_FIELDS:
            grab(x, key, label, unit, pats, got, missing)
            if key in got:
                got[key]["label_zh"] = zh
        for key, zh, pat in CPC_AGE_BANDS + CPC_OCCUPATIONS:
            grab(x, key, zh, "万名", [pat.replace("{n}", NUM)], got, missing)
            if key in got:
                got[key]["label_zh"] = zh
        m_as = re.search(r"截至(\d{4})年(\d{1,2})月(\d{1,2})日", x)
        if m_as:
            as_of = f"{m_as.group(1)}-{int(m_as.group(2)):02d}-{int(m_as.group(3)):02d}"
        else:
            # older editions print only "截至<year>年底" (or carry the year in the headline)
            y0 = re.search(r"截至(\d{4})年底", x) or re.match(r"(\d{4})年中国共产党", listing[yr]["anchor"])
            as_of = f"{y0.group(1)}-12-31" if y0 else None
        # reconciliation: age bands and occupations must each sum to the member total
        tot = (got.get("members_total_10k") or {}).get("value")
        checks = []
        for name, keys in (("age bands", [k for k, *_ in CPC_AGE_BANDS]),
                           ("occupations", [k for k, *_ in CPC_OCCUPATIONS])):
            vals = [got[k]["value"] for k in keys if k in got]
            if tot and len(vals) == len(keys):
                s = sum(vals)
                ok = abs(s - tot) / tot < 0.005
                checks.append(f"{name} sum {s:.1f} vs total {tot:.1f} 万名 -> {'ok' if ok else 'MISMATCH'}")
                if not ok:
                    for k in keys:
                        got[k]["suspect"] = True
            else:
                checks.append(f"{name}: only {len(vals)}/{len(keys)} bands found -- sum not checked")
        sub = [got[k]["value"] for k in ("grassroots_committees_10k", "general_branches_10k", "branches_10k") if k in got]
        go = (got.get("grassroots_orgs_10k") or {}).get("value")
        if go and len(sub) == 3:
            ok = abs(sum(sub) - go) / go < 0.01
            checks.append(f"党委+总支部+支部 {sum(sub):.1f} vs 基层组织 {go:.1f} 万个 -> {'ok' if ok else 'MISMATCH'}")
        years[yr] = {"source_url": url, "title": listing[yr]["anchor"], "as_of": as_of,
                     "fields": got, "not_found": missing, "checks": checks}
        bad = [c for c in checks if "MISMATCH" in c]
        notes.extend(f"CPC communique {yr}: {c}" for c in bad)
        print(f"    CPC {yr}: {len(got)} fields, as of {years[yr]['as_of']}"
              + (f"  missing: {','.join(missing)}" if missing else "")
              + ("  " + "; ".join(bad) if bad else ""))
    for yr in CPC_YEARS_REQUIRED:
        if yr not in years:
            notes.append(f"REQUIRED CPC communique year MISSING: {yr}.")
    if "2020" not in years:
        notes.append("There is no 截至2020年12月31日 party-statistics communique: the Organisation "
                     "Department's 2021 release is dated 截至2021年6月5日 (the CPC centenary snapshot) "
                     "and covers 2020-01-01 to 2021-06-05 for members admitted. The 2020 year-end "
                     "membership total was therefore never published; it is a hole in the series, "
                     "not a fetch failure.")
    return {"index_url": CPC_INDEX, "editions_listed": {k: v["url"] for k, v in listing.items()}, "years": years}


# ------------------------------------------------- E. State Council register
SC_URL = "https://www.gov.cn/gwyzzjg/"
SC_SECTIONS = [("国务院组成部门", "constituent department"),
               ("国务院直属特设机构", "special organisation directly under the State Council"),
               ("国务院直属机构", "organisation directly under the State Council"),
               ("国务院办事机构", "administrative office of the State Council"),
               ("国务院直属事业单位", "public institution directly under the State Council"),
               ("国务院部委管理的国家局", "state administration under a ministry or commission")]
# Official English names as used by each body's own English-language presence. This is a fixed
# translation table maintained in this file -- it is NOT scraped, and `name_zh` is always the
# authoritative field. Anything absent from the table lands with name_en = null.
SC_EN = {
    "中华人民共和国国务院办公厅": "General Office of the State Council",
    "中华人民共和国外交部": "Ministry of Foreign Affairs",
    "中华人民共和国国防部": "Ministry of National Defence",
    "中华人民共和国国家发展和改革委员会": "National Development and Reform Commission",
    "中华人民共和国教育部": "Ministry of Education",
    "中华人民共和国科学技术部": "Ministry of Science and Technology",
    "中华人民共和国工业和信息化部": "Ministry of Industry and Information Technology",
    "中华人民共和国国家民族事务委员会": "State Ethnic Affairs Commission",
    "中华人民共和国公安部": "Ministry of Public Security",
    "中华人民共和国国家安全部": "Ministry of State Security",
    "中华人民共和国民政部": "Ministry of Civil Affairs",
    "中华人民共和国司法部": "Ministry of Justice",
    "中华人民共和国财政部": "Ministry of Finance",
    "中华人民共和国人力资源和社会保障部": "Ministry of Human Resources and Social Security",
    "中华人民共和国自然资源部": "Ministry of Natural Resources",
    "中华人民共和国生态环境部": "Ministry of Ecology and Environment",
    "中华人民共和国住房和城乡建设部": "Ministry of Housing and Urban-Rural Development",
    "中华人民共和国交通运输部": "Ministry of Transport",
    "中华人民共和国水利部": "Ministry of Water Resources",
    "中华人民共和国农业农村部": "Ministry of Agriculture and Rural Affairs",
    "中华人民共和国商务部": "Ministry of Commerce",
    "中华人民共和国文化和旅游部": "Ministry of Culture and Tourism",
    "中华人民共和国国家卫生健康委员会": "National Health Commission",
    "中华人民共和国退役军人事务部": "Ministry of Veterans Affairs",
    "中华人民共和国应急管理部": "Ministry of Emergency Management",
    "中国人民银行": "People's Bank of China",
    "中华人民共和国审计署": "National Audit Office",
    "国务院国有资产监督管理委员会": "State-owned Assets Supervision and Administration Commission",
    "中华人民共和国海关总署": "General Administration of Customs",
    "国家税务总局": "State Taxation Administration",
    "国家市场监督管理总局": "State Administration for Market Regulation",
    "国家金融监督管理总局": "National Financial Regulatory Administration",
    "中国证券监督管理委员会": "China Securities Regulatory Commission",
    "国家广播电视总局": "National Radio and Television Administration",
    "国家体育总局": "General Administration of Sport",
    "国家国际发展合作署": "China International Development Cooperation Agency",
    "国家医疗保障局": "National Healthcare Security Administration",
    "国务院参事室": "Counsellors' Office of the State Council",
    "国家机关事务管理局": "Government Offices Administration",
    "国家统计局": "National Bureau of Statistics",
    "中国气象局": "China Meteorological Administration",
    "国家数据局": "National Data Administration",
    "国家信访局": "National Public Complaints and Proposals Administration",
    "国家知识产权局": "China National Intellectual Property Administration",
    "国务院研究室": "Research Office of the State Council",
    "新华通讯社": "Xinhua News Agency",
    "中国社会科学院": "Chinese Academy of Social Sciences",
    "国务院发展研究中心": "Development Research Center of the State Council",
    "中国科学院": "Chinese Academy of Sciences",
    "中国工程院": "Chinese Academy of Engineering",
    "中央广播电视总台": "China Media Group",
    "国家粮食和物资储备局": "National Food and Strategic Reserves Administration",
    "国家烟草专卖局": "State Tobacco Monopoly Administration",
    "国家林业和草原局": "National Forestry and Grassland Administration",
    "中国民用航空局": "Civil Aviation Administration of China",
    "国家文物局": "National Cultural Heritage Administration",
    "国家疾病预防控制局": "National Disease Control and Prevention Administration",
    "国家消防救援局": "National Fire and Rescue Administration",
    "国家药品监督管理局": "National Medical Products Administration",
    "国家能源局": "National Energy Administration",
    "国家国防科技工业局": "State Administration of Science, Technology and Industry for National Defence",
    "国家移民管理局": "National Immigration Administration",
    "国家铁路局": "National Railway Administration",
    "国家邮政局": "State Post Bureau",
    "国家中医药管理局": "National Administration of Traditional Chinese Medicine",
    "国家矿山安全监察局": "National Mine Safety Administration",
    "国家外汇管理局": "State Administration of Foreign Exchange",
    "国家公务员局": "State Administration of Civil Service",
    "国家档案局": "State Archives Administration",
    "国家保密局": "National Administration of State Secrets Protection",
    "国家密码管理局": "State Cryptography Administration",
    "国家宗教事务局": "National Religious Affairs Administration",
    "国家乡村振兴局": "National Administration for Rural Revitalisation",
    "国务院港澳事务办公室": "Hong Kong and Macao Affairs Office of the State Council",
    "国务院侨务办公室": "Overseas Chinese Affairs Office of the State Council",
    "国务院台湾事务办公室": "Taiwan Affairs Office of the State Council",
    "国务院新闻办公室": "State Council Information Office",
    "国家铁路集团": "China State Railway Group",
    "国家煤矿安全监察局": "State Administration of Coal Mine Safety",
    "国家粮食局": "State Administration of Grain",
    "国家公园管理局": "National Forestry and Grassland Administration (National Park Administration)",
    "国家国家安全部": None,
}


def state_council(notes):
    try:
        t = page(SC_URL, ttl=43200)
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"State Council register {SC_URL} unreachable ({str(e)[:70]}) -- block skipped.")
        return {"source_url": SC_URL, "bodies": [], "error": str(e)[:120]}
    marks = [(t.find(f"<!--{zh}-->"), zh, en) for zh, en in SC_SECTIONS]
    marks = sorted([m for m in marks if m[0] >= 0])
    bodies, counts, sec_notes = [], {}, {}
    for i, (pos, zh, en) in enumerate(marks):
        # Each section's list block is closed by the CMS with an <!--end ...--> marker; the page
        # repeats the whole register further down, so running to the next section marker (or to the
        # end of the document, for the last section) would double-count.
        stop = t.find("<!--end", pos)
        nxt = marks[i + 1][0] if i + 1 < len(marks) else len(t)
        end = min(x for x in (stop if stop > pos else nxt, nxt) if x > pos)
        seg = t[pos:end]
        names = [re.sub(r"\s+", "", html.unescape(n)) for n in re.findall(r"<li>(.*?)</li>", seg, flags=re.S)]
        names = [n for n in names if 2 <= len(n) <= 40 and "<" not in n]
        counts[zh] = len(names)
        # the explanatory paragraph that follows a section (加挂牌子 etc.) is kept verbatim
        note = re.search(r'<p class="[^"]*gwyzzjgtext"[^>]*>(.*?)</p>', t[end:nxt + 2000], flags=re.S)
        if note:
            sec_notes[zh] = re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]+>", "", note.group(1))))
        for n in names:
            managed = re.search(r"（由(.+?)管理）$", n)
            bodies.append({"name_zh": re.sub(r"（由.+?管理）$", "", n), "name_en": SC_EN.get(re.sub(r"（由.+?管理）$", "", n)),
                           "type_zh": zh, "type": en,
                           **({"managed_by_zh": managed.group(1)} if managed else {})})
    # The State Council General Office sits above the section markers on the page.
    if not any(b["name_zh"] == "中华人民共和国国务院办公厅" for b in bodies) and "国务院办公厅" in t:
        bodies.insert(0, {"name_zh": "中华人民共和国国务院办公厅", "name_en": SC_EN["中华人民共和国国务院办公厅"],
                          "type_zh": "国务院办公厅", "type": "General Office of the State Council"})
        counts["国务院办公厅"] = 1
    miss = [b["name_zh"] for b in bodies if not b["name_en"]]
    if miss:
        notes.append(f"State Council register: {len(miss)} bodies have no entry in this file's English "
                     f"name table and land with name_en = null ({', '.join(miss[:6])}"
                     f"{' …' if len(miss) > 6 else ''}).")
    print(f"    State Council: {len(bodies)} bodies -- " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    return {"source_url": SC_URL, "publisher": "State Council (中国政府网), 国务院组织机构",
            "counts_by_type": counts, "bodies": bodies, "section_notes_zh": sec_notes,
            "name_en_note": "name_en comes from a fixed translation table inside cn_politics.py "
                            "(each body's own official English name); it is not scraped. name_zh is "
                            "the authoritative field."}


# ------------------------------------------------- F. administrative divisions
ADMIN_URL = "https://www.gov.cn/guoqing/2005-09/13/content_5043917.htm"


def admin_divisions(notes):
    try:
        x = plain(page(ADMIN_URL, ttl=604800))
    except Exception as e:                                                         # noqa: BLE001
        notes.append(f"Administrative divisions page {ADMIN_URL} unreachable ({str(e)[:70]}).")
        return {"source_url": ADMIN_URL, "error": str(e)[:120]}
    m = re.search(r"目前中国有(\d+)个省级行政区，包括(\d+)个省、(\d+)个自治区、(\d+)个直辖市、(\d+)个特别行政区", x)
    if not m:
        notes.append("Administrative divisions: the counting sentence was not found on the 国情 page.")
        return {"source_url": ADMIN_URL, "error": "sentence not matched"}
    a, b, c, d, e = (int(g) for g in m.groups())
    ok = (b + c + d + e) == a
    if not ok:
        notes.append(f"Administrative divisions: {b}+{c}+{d}+{e} != {a} -- flagged suspect.")
    return {
        "source_url": ADMIN_URL, "publisher": "State Council (中国政府网), 国情 / 中华人民共和国行政区划",
        "quote": sentence(x, m.start()),
        "provincial_level_total": a, "provinces": b, "autonomous_regions": c,
        "municipalities": d, "special_administrative_regions": e,
        "check": f"{b}+{c}+{d}+{e} = {b+c+d+e} vs printed {a} -> {'ok' if ok else 'MISMATCH'}",
        "suspect": not ok,
        "note": ("The 34 provincial-level units include Taiwan Province, over which the NBS publishes "
                 "no statistics, and the two SARs, which are outside the mainland statistical system; "
                 "cn_lib.MAINLAND is the 31 units NBS reports on."),
        "constitutional_tiers_quote": sentence(x, x.find("中国宪法规定，中华人民共和国的行政区域划分如下")),
    }


# ------------------------------------------------- NOT AVAILABLE
NOT_AVAILABLE = [
    "No competitive national elections and no vote-share data. China holds no direct national "
    "election; deputies to the National People's Congress are elected INDIRECTLY, by the people's "
    "congresses of the 31 provinces, autonomous regions and municipalities, by election committees "
    "in Hong Kong and Macao, by a consultative electoral conference for Taiwan-province deputies, "
    "and by the armed forces' own deputy congresses (35 electoral units in total, as the credentials "
    "reports state). No votes-cast, vote-share, turnout, margin or contested-seat statistic exists "
    "to land, and none is estimated here.",
    "No published opinion polling. No government or Party body publishes a national opinion, "
    "approval or voting-intention series; nothing of that kind is used.",
    "Village and township election statistics: checked and not found as a published series. Pages "
    "checked (2026-09-18) -- (1) the State Council 国情 index https://www.gov.cn/guoqing/ and its "
    "行政区划 page https://www.gov.cn/guoqing/2005-09/13/content_5043917.htm, which carry the "
    "constitutional tiers and the CPPCC/民主党派 pages but no grassroots-election statistics; "
    "(2) the NPC's Credentials Committee column http://www.npc.gov.cn/npc/c2597/c5888/ and its "
    "index_1/2/3 pages, which publish qualification reports for NATIONAL deputies only; (3) the "
    "China Statistical Yearbook 2024 index https://www.stats.gov.cn/sj/ndsj/2024/indexch.htm, which "
    "lists no 选举 / 基层群众自治 chapter. The department responsible for village-committee elections "
    "under the 中华人民共和国村民委员会组织法 is the Ministry of Civil Affairs, but www.mca.gov.cn "
    "DOES NOT RESOLVE from this network (DNS failure), so what it does or does not publish could "
    "not be established -- that is an unchecked source, not a confirmed absence.",
    "NPC Standing Committee total size: the roll of 委员 is published as a name list in the "
    "全国人民代表大会公报, not as a count on any reachable npc.gov.cn page. Only the leadership "
    "block (委员长, 副委员长, 秘书长) is landed; the total is left null.",
    "CPPCC composition beyond the formation article: the 34 界别 are named in the 委员名单 but no "
    "official breakdown of members by 界别, sex or ethnicity is published as a table.",
    "No 截至2020年12月31日 CPC party-statistics communique exists (the 2021 edition is a "
    "截至2021年6月5日 centenary snapshot), so the CPC membership series has no 2020 year-end point.",
]


# ------------------------------------------------- main
def main():
    notes = []
    print("cn_politics: NPC deputies, CPC membership, the State Council and the map of the state")
    deputies = npc_deputies(notes)
    npcsc = npc_standing_committee(notes)
    cp = cppcc(notes)
    cpc = cpc_membership(notes)
    sc = state_council(notes)
    adm = admin_divisions(notes)

    payload = {"npc_deputies": deputies, "npc_standing_committee": npcsc,
               "cppcc_national_committee": cp, "cpc_membership": cpc,
               "state_council": sc, "administrative_divisions": adm,
               "not_available": NOT_AVAILABLE}

    notes.insert(0, "Every figure is regex-extracted from the published Chinese text and carries "
                    "`quote`, the exact printed sentence it came from (the CMS's per-token padding "
                    "is stripped, which restores the sentence as printed).")
    notes.insert(1, "Units are kept as published: 万名 = 10,000 people, 万个 = 10,000 organisations, "
                    "名/人 = people, % as printed. No conversions.")
    notes.insert(2, "China holds no competitive national elections; there is no vote-share, turnout "
                    "or polling series in this slug by design, not by fetch failure. See "
                    "`not_available` and docs/cn/SOURCES_POLITICS.md.")

    sources = [
        src("国务院组织机构 (State Council organisation)", SC_URL, "State Council of the PRC",
            retrieved=now_sgt(), method="html-list"),
        src("中华人民共和国行政区划 (国情)", ADMIN_URL, "State Council of the PRC",
            retrieved=now_sgt(), method="text"),
        src("中国共产党党内统计公报 (column index)", CPC_INDEX,
            "Organisation Department of the CPC Central Committee, via 共产党员网 (12371.cn)",
            retrieved=now_sgt(), method="html-index"),
        src("第十四届全国政协委员名单形成", CPPCC_URL,
            "National Committee of the CPPCC (中国政协网)", retrieved=now_sgt(), method="text"),
        src("全国人大常委会领导 (front-page block)", NPC_HOME,
            "National People's Congress (中国人大网)", retrieved=now_sgt(), method="text"),
    ]
    sources += [src(d["title"][:70], d["source_url"], d["publisher"], retrieved=now_sgt(),
                    method="text", note=f"{d['convocation']}th NPC deputy composition")
                for d in deputies.values()]
    sources += [src(y["title"][:70], y["source_url"],
                    "Organisation Department of the CPC Central Committee, via 共产党员网 (12371.cn)",
                    retrieved=now_sgt(), method="text", note=f"party statistics as of {y['as_of']}")
                for _, y in sorted(cpc.get("years", {}).items(), reverse=True)]

    rows = (sum(len(d["fields"]) for d in deputies.values())
            + sum(len(y["fields"]) for y in cpc.get("years", {}).values())
            + len(cp.get("fields", {})) + len(sc.get("bodies", [])) + 5)
    save_raw("cn_politics", payload, sources=sources, notes=notes + NOT_AVAILABLE)
    ok = bool(deputies) and len(cpc.get("years", {})) >= 5 and bool(sc.get("bodies"))
    print(f"  cn_politics: {len(deputies)} NPC convocations, {len(cpc.get('years', {}))} CPC communiques, "
          f"{len(sc.get('bodies', []))} State Council bodies, {rows} field-values")
    ckpt_mark("cn_politics", ok=ok, rows=rows,
              note=f"{len(deputies)} NPC convocations, {len(cpc.get('years', {}))} CPC editions")


if __name__ == "__main__":
    main()
