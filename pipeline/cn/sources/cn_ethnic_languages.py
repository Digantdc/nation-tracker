"""cn_ethnic_languages -- the language(s) and script(s) of each of China's 56 ethnic groups, taken
only from official pages.

Primary source: the State Ethnic Affairs Commission's own per-ethnic-group pages
(neac.gov.cn/seac/ztzl/<group>/gk.shtml, with 历史沿革 / 风俗习惯 / 发展现状 used as fallbacks when
the 概况 page carries no language paragraph). Each page's language sentence is stored verbatim; the
语系 / 语族 / 语支 fields are parsed out of that sentence and marked `parsed_from_quote`.

Cross-check source: the Ministry of Education's 中国语言文字概况, whose 语言的系属 section assigns
China's languages to five families — used only to fill a family that NEAC leaves silent, and always
labelled with its own URL. MoE re-issued the overview on its disclosure pages (page dated 2026-11-20);
the 2021 edition's URL (MOE_OVERVIEW_2021) was first seen answering 404 on 2026-10-17. The
classification text is the same apart from 满—通古斯 -> 满-通古斯 and 图佤 -> 图瓦, but it is now
printed as one paragraph per family instead of one paragraph.

English names: NBS China Statistical Yearbook (English edition) table 1-13 "Geographic Distribution
and Population of Ethnic Minorities", published as a JPG — transcribed, minorities only.

Nothing is filled from Wikipedia / Ethnologue / Baidu Baike. Where no official page states the
language or script for a group, the field is null and the gap is recorded.

Run: SGNT_COUNTRY=cn python3 pipeline/cn/sources/cn_ethnic_languages.py
"""
import sys, os, re, time, html as _html

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, today                                       # noqa: E402

NEAC = "State Ethnic Affairs Commission (国家民族事务委员会)"
MOE = "Ministry of Education / State Language Commission (教育部 / 国家语言文字工作委员会)"
NBS = "National Bureau of Statistics (国家统计局)"

INDEX_URL = "https://www.neac.gov.cn/seac/ztzl/zgmzjs/index.shtml"
MOE_OVERVIEW = "http://www.moe.gov.cn/jyb_xxgk/xxgk/neirong/fenlei/sxml_zwgk/yuyanwenzi/202610/t20261023_1455676.html"
MOE_OVERVIEW_2021 = "http://www.moe.gov.cn/jyb_sjzl/wenzi/202108/t20210827_554992.html"   # 404 since 2026-10-17
MOE_TITLE = "中国语言文字概况（2026-11-20）"
MOE_MIN_ENTRIES = 40    # both editions parse to 58 language->family entries; far fewer = the section changed shape
NEAC_MIN_GROUPS = 50    # the NEAC index links 56 per-group pages
NBS_EN_TABLE = "https://www.stats.gov.cn/sj/ndsj/2013/html/Z0113E.JPG"
NBS_EN_PAGE = "https://www.stats.gov.cn/sj/ndsj/2013/html/Z0113e.htm"
SUBPAGES = ["gk", "lsyg", "fsxg", "fzxz"]      # 概况 / 历史沿革 / 风俗习惯 / 发展现状

# NBS English-edition table 1-13, transcribed from the published JPG. Minorities only, in the census
# order the NBS and the NEAC index both use; paired here explicitly rather than by runtime position.
EN_NAMES = {
    "汉族": "Han", "蒙古族": "Mongolian", "回族": "Hui", "藏族": "Tibetan", "维吾尔族": "Uygur",
    "苗族": "Miao", "彝族": "Yi", "壮族": "Zhuang", "布依族": "Bouyei", "朝鲜族": "Korean",
    "满族": "Manchu", "侗族": "Dong", "瑶族": "Yao", "白族": "Bai", "土家族": "Tujia",
    "哈尼族": "Hani", "哈萨克族": "Kazak", "傣族": "Dai", "黎族": "Li", "傈僳族": "Lisu",
    "佤族": "Va", "畲族": "She", "高山族": "Gaoshan", "拉祜族": "Lahu", "水族": "Shui",
    "东乡族": "Dongxiang", "纳西族": "Naxi", "景颇族": "Jingpo", "柯尔克孜族": "Kirgiz",
    "土族": "Tu", "达斡尔族": "Daur", "仫佬族": "Mulam", "羌族": "Qiang", "布朗族": "Blang",
    "撒拉族": "Salar", "毛南族": "Maonan", "仡佬族": "Gelao", "锡伯族": "Xibe", "阿昌族": "Achang",
    "普米族": "Pumi", "塔吉克族": "Tajik", "怒族": "Nu", "乌孜别克族": "Ozbek", "俄罗斯族": "Russian",
    "鄂温克族": "Ewenki", "德昂族": "De'ang", "保安族": "Bonan", "裕固族": "Yugur", "京族": "Jing",
    "塔塔尔族": "Tatar", "独龙族": "Drung", "鄂伦春族": "Oroqen", "赫哲族": "Hezhen",
    "门巴族": "Moinba", "珞巴族": "Lhoba", "基诺族": "Jino",
}

FAM = re.compile(r"(汉藏语系|阿尔泰语系|南岛语系|南亚语系|印欧语系)")
BRANCH = re.compile(r"^[^，。；]{0,4}?([一-龥—\-]{1,7}语族)")
SUBBR = re.compile(r"([一-龥]{1,5}语支)")
# (language names are taken as "<group stem>语" presence, not parsed out of a sentence)
OWN_SCRIPT = re.compile(r"有(自己|本民族)的?(语言和?|语言、)?文字|有本民族的(语言和?)?文字")
HAN_SCRIPT = re.compile(r"通用汉文|通用汉语文|使用汉文|以汉文|兼用汉文|通用汉字|使用汉字")
NO_SCRIPT = re.compile(r"(没有|无)(本民族|自己的|自己)?(通用)?文字|过去没有自己的文字")
USES_CHINESE = re.compile(r"通用汉语|转用汉语|使用汉语|兼用汉语|以汉语")
SCRIPT_SENT = re.compile(r"文字|[一-龥]{1,5}文(?![化学献明物艺娱书教])")
SCRIPT_EXTRA = ["汉字", "汉文", "回鹘文", "察合台文", "突厥文", "阿拉伯字母", "拉丁字母", "西里尔字母",
                "斯拉夫字母", "东巴文", "哥巴文", "老彝文", "规范彝文", "方块白文", "托忒蒙古文",
                "满文", "女真文", "契丹文", "谚文", "八思巴文", "傣仂文", "傣那文", "金平傣文",
                "新平傣文", "西双版纳傣文", "德宏傣文", "老傈僳文", "规范苗文", "小儿锦", "拼音文字"]


def _text(url: str) -> str:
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


def _sentences(t: str) -> list[str]:
    out = []
    for s in re.split(r"[。；\n]", t):
        s = s.strip()
        # site chrome that appears on every page
        if not s or "国家语言文字工作委员会" in s or s.startswith("地址：") or "当前位置" in s:
            continue
        out.append(s)
    return out


def _present(term: str, blob: str) -> bool:
    """Substring presence, minus the reduplication trap: '回回文' must not count as '回文'."""
    i = blob.find(term)
    while i != -1:
        if i == 0 or blob[i - 1] != term[0]:
            return True
        i = blob.find(term, i + 1)
    return False


SECTION_HEAD = re.compile(r"^[一二三四五六七八九十]+、")     # the overview's numbered headings ('四、文字')


def moe_classification_text(moe_text: str) -> str:
    """The overview's 语言的系属 text as one string: the line naming the 五大语系 plus the lines right after
    it that still name a family or a 语族 (stopping at a numbered heading). The 2021 edition printed it
    as one paragraph; the 2026 edition prints one paragraph per family, where the first line alone
    holds no family list at all (0 entries)."""
    lines = moe_text.split("\n")
    k = next((i for i, l in enumerate(lines) if "五大语系" in l), None)
    if k is None:
        return ""
    out = [lines[k]]
    for l in lines[k + 1:k + 10]:
        if SECTION_HEAD.match(l) or not (FAM.search(l) or "语族" in l):
            break
        out.append(l)
    return "".join(out)


def moe_family_index(moe_text: str) -> tuple[dict, str]:
    """{language stem -> (family, branch)} parsed out of the MoE overview's classification text, e.g.
    '属于藏缅语族的有藏、嘉戎、...等语言' under '汉藏语系'. The text spans several sentences, so it is
    taken whole, not sentence by sentence. A branch that names its own family ('属于南亚语系孟高棉语族
    的有佤、…') takes that family, not the one named last (which filed 佤/德昂/布朗/克木 under 南岛语系)."""
    para = moe_classification_text(moe_text)
    idx, cur_fam = {}, None
    for m in re.finditer(r"(汉藏语系|阿尔泰语系|南岛语系|南亚语系|印欧语系)"
                         r"|属于([一-龥—\-]{1,8}语族)的有([^。；]*?)等语言", para):
        if m.group(1):
            cur_fam = m.group(1)
            continue
        branch, names = m.group(2), m.group(3)
        own = FAM.match(branch)
        if own:
            cur_fam, branch = own.group(1), branch[own.end():]
        for nm in re.split(r"[、,，]", names):
            nm = nm.strip()
            if nm:
                idx.setdefault(nm, (cur_fam, branch))
    return idx, para


def refuse_thin_index(n_links: int, raw_idx: str) -> None:
    """Stop before anything is saved when the NEAC index links far fewer than 56 group pages. On 2026-12-17 the
    index answered a 2.6 KB bot-detection script page (FingerprintJS BotD: it posts a browser fingerprint, then
    reloads) with no links at all, and the run went on to save a 0-row file over the good one. A bot check is
    never bypassed: fail, keep the previous raw file, say which case it was."""
    if n_links >= NEAC_MIN_GROUPS:
        return
    why = ("it answered a bot-detection script page instead of the index (not bypassed)"
           if "botd" in raw_idx.lower() else "the index layout may have changed")
    raise RuntimeError(f"NEAC index {INDEX_URL} listed {n_links} ethnic-group pages (56 expected): {why}; "
                       f"nothing saved, the previous raw file stays")


def moe_index(moe_text: str) -> tuple[dict, str]:
    """moe_family_index, refusing a parse far below the 58 entries both editions give: the page changed
    shape, so fail loudly (the previous raw file stays) rather than silently drop the cross-check."""
    idx, para = moe_family_index(moe_text)
    if len(idx) < MOE_MIN_ENTRIES:
        raise RuntimeError(f"MoE overview {MOE_OVERVIEW}: the 语言的系属 text parsed into {len(idx)} "
                           f"language->family entries (both editions give 58) — the page changed shape")
    return idx, para


def main() -> None:
    notes = []
    idx_text = _text(INDEX_URL)
    raw_idx = fetch(INDEX_URL, ttl=86400).decode("utf-8", "replace")
    links, seen = [], set()
    for h, nm in re.findall(r'href=["\']([^"\']*ztzl/[a-z]+/gk\.shtml)["\'][^>]*>\s*([^<]{1,20}族)\s*<', raw_idx):
        nm = nm.strip()
        if nm not in seen:
            seen.add(nm)
            links.append((nm, "https://www.neac.gov.cn" + h if h.startswith("/") else h))
    notes.append(f"NEAC index {INDEX_URL} listed {len(links)} ethnic-group pages "
                 f"({'OK — 56 expected' if len(links) == 56 else 'EXPECTED 56 — check the index'}).")
    refuse_thin_index(len(links), raw_idx)

    moe_text = _text(MOE_OVERVIEW)
    moe_idx, moe_para = moe_index(moe_text)
    notes.append(f"MoE {MOE_TITLE} 语言的系属 text ({MOE_OVERVIEW}) parsed into {len(moe_idx)} "
                 f"language->family entries (cross-check only). It replaces the 2021 edition "
                 f"({MOE_OVERVIEW_2021}), first seen answering 404 on 2026-10-17; the classification text "
                 f"is unchanged apart from 满—通古斯 -> 满-通古斯 and 图佤 -> 图瓦.")

    rows, gaps = [], []
    for i, (name_zh, url) in enumerate(links, 1):
        stem = name_zh[:-1]                                   # 蒙古族 -> 蒙古
        base = url.rsplit("/", 1)[0]
        pages_checked, texts = [], []
        for sub in SUBPAGES:
            u = f"{base}/{sub}.shtml"
            try:
                t = _text(u)
            except Exception:                                 # noqa: BLE001
                continue
            pages_checked.append(u)
            texts.append((u, _sentences(t)))
            time.sleep(0.15)
            if sub == "gk" and any(FAM.search(s) for s in _sentences(t)):
                break                                         # 概况 already answers it

        fam = branch = sub_b = fam_quote = fam_url = None
        for u, sents in texts:
            for s in sents:
                m = FAM.search(s)
                if m:
                    fam, fam_quote, fam_url = m.group(1), s, u
                    tail = s[m.end():]
                    b = BRANCH.match(tail)
                    if b:
                        branch = b.group(1)
                        sb = SUBBR.search(tail[len(b.group(0)):])
                        sub_b = sb.group(1) if sb and sb.start() < 6 else None
                    break
            if fam:
                break

        fam_source = "neac" if fam else None
        if not fam and stem in moe_idx:                       # MoE fallback, clearly labelled
            fam, branch = moe_idx[stem]
            fam_quote, fam_url, fam_source = moe_para[:600], MOE_OVERVIEW, "moe-overview-crosscheck"

        all_sents = [s for _, sents in texts for s in sents]
        # The group's own 概况 page is the only page scanned for scripts: the history / customs pages
        # mention other peoples' scripts in passing and would produce false positives.
        gk_sents = texts[0][1] if texts else []
        gk_url = texts[0][0] if texts else url
        script_sents = [s for s in gk_sents if SCRIPT_SENT.search(s)]
        whitelist = sorted(set(SCRIPT_EXTRA + [stem + "文"]), key=len, reverse=True)
        blob = "\n".join(script_sents)
        scripts = [w for w in whitelist if _present(w, blob)]
        lang_zh = (stem + "语") if (stem + "语") in "\n".join(all_sents) else None
        row = {
            "idx": i, "name_zh": name_zh, "stem_zh": stem,
            "name_en": EN_NAMES.get(name_zh),
            "name_en_source": (NBS_EN_TABLE if name_zh != "汉族" else
                               "pinyin of 汉 — the NBS English table 1-13 covers minorities only"),
            "language_zh": lang_zh,
            "language_zh_method": "presence of '<group stem>语' in the official text",
            "uses_chinese_language": True if any(USES_CHINESE.search(s) for s in gk_sents) else None,
            "language_family": fam, "language_branch": branch, "language_subbranch": sub_b,
            "family_quote": fam_quote, "family_source_url": fam_url, "family_source": fam_source,
            "family_parsed_from_quote": bool(fam),
            "scripts": scripts or None,
            "script_terms_are_presence_matches": True,
            "script_scan_url": gk_url,
            "has_own_script": True if any(OWN_SCRIPT.search(s) for s in gk_sents) else None,
            "uses_han_script": True if any(HAN_SCRIPT.search(s) for s in gk_sents) else None,
            "states_no_own_script": True if any(NO_SCRIPT.search(s) for s in gk_sents) else None,
            "script_quotes": [{"url": gk_url, "quote": s[:300]} for s in script_sents[:4]] or None,
            "source_url": url, "publisher": NEAC, "pages_checked": pages_checked,
            "retrieved": today(), "method": "quoted-from-official-page",
        }
        miss = [k for k in ("language_family", "scripts") if not row[k]]
        if not row["language_zh"]:
            miss.append("language_zh")
        if miss:
            row["gaps"] = miss
            gaps.append({"name_zh": name_zh, "missing": miss, "pages_checked": pages_checked})
        rows.append(row)

    # ----------------------------------------------------------------- checks
    n_fam = sum(1 for r in rows if r["language_family"])
    n_neac = sum(1 for r in rows if r["family_source"] == "neac")
    n_scripts = sum(1 for r in rows if r["scripts"])
    n_en = sum(1 for r in rows if r["name_en"])
    notes.append(f"CHECK rows={len(rows)} (56 expected); language_family present {n_fam}/56 "
                 f"({n_neac} from NEAC, {n_fam - n_neac} filled from the MoE overview cross-check).")
    notes.append(f"CHECK script terms matched for {n_scripts}/56 groups; English name present "
                 f"{n_en}/56.")
    notes.append("Script fields are presence matches of official script names inside the group's own 概况 "
                 "page (history/customs pages name other peoples' scripts and would false-positive), "
                 "not a claim that the group uses that script today — read the quote.")
    notes.append("A null `language_zh` with a non-null `language_family` is not a hole in the data: "
                 "several NEAC pages write '<group>族的语言属…语系…语族' and name a family without "
                 "naming the language (土家族, 高山族, 东乡族, 俄罗斯族, 赫哲族). The family_quote "
                 "carries the official sentence verbatim; no language name is invented for them.")
    if gaps:
        notes.append("GAPS (no official statement found on the pages checked): " +
                     "; ".join(f"{g['name_zh']}[{'+'.join(g['missing'])}]" for g in gaps))
    notes.append("NEAC's 十三五 minority-language briefing states 53 of the 55 minorities have their "
                 "own language and 22 groups use 28 scripts, while the MoE overview lists 满语 among "
                 "the Manchu-Tungusic languages — the two official texts differ; both are recorded "
                 "(see cn_putonghua.language_counts) and neither is overridden here.")

    payload = {"ethnic_groups": rows, "gaps": gaps,
               "moe_classification_paragraph": {"url": MOE_OVERVIEW, "publisher": MOE,
                                                "quote": moe_para},
               "index": {"url": INDEX_URL, "publisher": NEAC, "groups_listed": len(links),
                         "chars": len(idx_text)}}
    sources = [
        {"name": "中华民族各民族（56个民族概况页）", "publisher": NEAC, "url": INDEX_URL,
         "retrieved": today(), "method": "quoted-from-official-page"},
        {"name": MOE_TITLE, "publisher": MOE, "url": MOE_OVERVIEW,
         "retrieved": today(), "method": "quoted-from-official-page",
         "note": "used only as a family cross-check where NEAC is silent; replaces the 2021 edition "
                 f"({MOE_OVERVIEW_2021}), 404 since 2026-10-17"},
        {"name": "China Statistical Yearbook (English) 1-13 Geographic Distribution and Population "
                 "of Ethnic Minorities", "publisher": NBS, "url": NBS_EN_TABLE,
         "retrieved": today(), "method": "transcribed-from-image",
         "note": f"English ethnic names only; table page {NBS_EN_PAGE}"},
    ]
    save_raw("cn_ethnic_languages", payload, sources=sources, notes=notes)
    ckpt_mark("cn_ethnic_languages", ok=True, rows=len(rows),
              note=f"{n_fam}/56 with language family, {n_scripts}/56 with script terms")
    for ln in notes:
        print("  -", ln)
    for r in rows[:3]:
        print(f"    {r['name_zh']}/{r['name_en']}: {r['language_zh']} {r['language_family']} "
              f"{r['language_branch']} scripts={r['scripts']}")


if __name__ == "__main__":
    main()
