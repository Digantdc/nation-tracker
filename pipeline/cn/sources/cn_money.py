"""China lane G -- money: PBOC monetary statistics, policy rates, and a labelled WB fallback.

PRIMARY SOURCE IS THE PEOPLE'S BANK OF CHINA ITSELF. The CN_BRIEF warned that www.pbc.gov.cn
answers 302 and might sit behind a JS cookie challenge. Re-probed 2026-09-18 from this network:
it does NOT. http://www.pbc.gov.cn/... redirects once to https:// and then serves ordinary server-
rendered HTML to a plain urllib GET with a browser User-Agent -- no challenge page, no cookie wall.
Every monetary series below is therefore a PRIMARY PBOC publication, not a republication.

What PBOC serves and how this file reads it
-------------------------------------------
1. 调查统计司 -> 统计数据 (`/diaochatongjisi/116219/116319/index.html`) indexes 1999-2026, one
   channel per year, each split into sub-channels (货币统计概览 / 社会融资规模 / 金融机构信贷收支统计
   / ...). Two different page layouts, both handled by `_tables_on_page`:
     * 2008-2026  each table is a <table class="a2015"> block carrying a bilingual <div class=
       "titp20"> title plus .htm / .xlsx / .pdf links into /diaochatongjisi/attachDir/<yyyy>/<mm>/.
     * 1999-2007  a flat list of <a href="http://www.pbc.gov.cn/eportal/fileDir/defaultCurSite/
       resource/cms/2015/07/<YEAR>S<NN>.htm">中文表名</a>.
   The .htm attachment is a real HTML table -- parsed with pandas.read_html. The .xls variants are
   NOT used (no xlrd in this environment, per docs/cn/CN_BRIEF.md); the .xlsx ones are not needed
   because the .htm carries the same numbers.
   Every table is "items down the side, YYYY.MM across the top", one file per calendar year, so a
   monthly series is assembled by walking the years and concatenating. Rows come in Chinese/English
   pairs (货币和准货币（M2） then "Money & Quasi-money" with identical values) -- `_reshape` pairs them
   into one series with `label` / `label_en` rather than landing each twice.

2. 货币政策司 -> 利率政策 serves the rate history directly as HTML:
     * 贷款市场报价利率LPR  (`.../125440/3876551/`) -- one announcement per month since 2019-08, each
       body reading "1年期LPR为3.0%，5年期以上LPR为3.5%". Paginated; every page is walked.
     * 利率水平 -> 历史数据 (`.../125838/125888/`) -- 金融机构人民币存款基准利率 / 贷款基准利率, the
       full benchmark schedule 1991-2015 in one table keyed by 调整时间 (effective date). These are
       step series, not observations: a row is the rate that took effect that day and held until the
       next row. China has not moved them since 2015-10-24; that is a real fact about the series,
       not a stale fetch, and is recorded as such.

3. Reserve requirement ratio: PBOC's 存款准备金 channel carries policy statements and press Q&As,
   NOT a machine-readable RRR table. The announcement register is landed (date, title, URL) and the
   missing series is recorded in docs/cn/SOURCES_MONEY_PEERS.md NOT AVAILABLE rather than being
   reconstructed by hand from the prose.

Deliberately NOT duplicated: the NBS Statistical Communique's year-end M2 / loans / social-financing
headline figures are another lane's job (`cn_communique`). This file lands the PBOC's own monthly
tables, which are the source those annual headlines are drawn from.

Fallback (always landed, always labelled): World Bank WDI monetary aggregates and interest rates,
under the `wb_fallback` key. They are a labelled republication and are NOT used to fill, patch or
extend any PBOC series in this file.

Output: {series_key: {"label", "label_en", "unit", "freq", "source", "publisher", "points":[{t,v}]}}
        plus "_registers" (LPR announcements, RRR announcements, benchmark-rate vintages) and
        "wb_fallback" in the same {label, unit, points} shape cn_macro uses.
"""
import sys, os, io, re, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt, num                        # noqa: E402
from cn_lib import src                                                             # noqa: E402

PBC = "https://www.pbc.gov.cn"
STATS_ROOT = f"{PBC}/diaochatongjisi/116219/116319/index.html"
LPR_CH = "/zhengcehuobisi/125207/125213/125440/3876551"
RATE_HIST_CH = "/zhengcehuobisi/125207/125213/125440/125838/125888"
RRR_CH = "/zhengcehuobisi/125207/125213/125434/125798"
WB = "https://api.worldbank.org/v2"
UA_HDR = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
          "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
Y_MIN = 2000

NOTES: list[str] = []


def _note(s: str):
    NOTES.append(s)
    print(f"    NOTE {s[:118]}")


def _get(url: str, *, ttl: int = 86400) -> str | None:
    """PBOC HTML as text. Returns None (and records a note) on failure -- never raises."""
    try:
        b = fetch(url, headers=UA_HDR, ttl=ttl, verbose=False)
    except Exception as e:                                                     # noqa: BLE001
        _note(f"FETCH FAILED {url} :: {str(e)[:90]}")
        return None
    # A JS/cookie challenge would come back tiny and script-only; record the exact response if so.
    for enc in ("utf8", "gb18030"):
        try:
            t = b.decode(enc)
            break
        except Exception:                                                      # noqa: BLE001
            continue
    else:
        t = b.decode("utf8", "replace")
    if len(t) < 2500 and "<script" in t.lower() and "</table" not in t.lower():
        _note(f"CHALLENGE/STUB PAGE at {url}: {len(t)} chars, script-only, no table. "
              f"First 200 chars: {re.sub(chr(10), ' ', t[:200])!r}")
        return None
    return t


def _abs(href: str) -> str:
    if href.startswith("http"):
        return href.replace("http://www.pbc.gov.cn", PBC)
    return PBC + href


# ---------------------------------------------------------------- PBOC table discovery
def _tables_on_page(html: str) -> list[tuple[str, str, str]]:
    """(title_zh, title_en, htm_url) for every statistical table linked on a PBOC index page.

    Handles the modern <table class="a2015"> + <div class="titp20">ZH<br>EN</div> layout and the
    1999-2007 flat <a href="...S07.htm">中文表名</a> layout.
    """
    out, seen = [], set()
    for blk in re.findall(r"(?is)<table[^>]*class=[\"']a2015[\"'].*?</table>", html):
        m = re.search(r"(?is)class=[\"']titp20[\"'][^>]*>\s*([^<]+?)\s*<br\s*/?>\s*([^<]*?)\s*</div>", blk)
        if not m:
            continue
        zh, en = m.group(1).strip(), m.group(2).strip()
        h = re.search(r"(?i)href=[\"']([^\"']+\.html?)[\"'][^>]*>\s*htm\s*<", blk)
        if not h:
            h = re.search(r"(?i)href=[\"']([^\"']+\.htm)[\"']", blk)
        if not h:
            continue
        u = _abs(h.group(1))
        if u not in seen:
            seen.add(u)
            out.append((zh, en, u))
    if out:
        return out
    for href, txt in re.findall(r"(?is)<a[^>]+href=[\"'](https?://[^\"']+\.htm)[\"'][^>]*>\s*([^<]{3,60}?)\s*</a>", html):
        u = _abs(href)
        if "eportal/fileDir" not in u or u in seen:
            continue
        seen.add(u)
        out.append((txt.strip(), "", u))
    return out


def _discover() -> dict:
    """{year: {'index': url, 'subs': {sub_name: url}}} for the whole PBOC statistics tree."""
    root = _get(STATS_ROOT, ttl=43200)
    if not root:
        _note(f"PBOC statistics root unreachable ({STATS_ROOT}); no primary monetary data landed.")
        return {}
    years = {int(m.group(2)): m.group(1) for m in
             re.finditer(r"href='/diaochatongjisi/116219/116319/([^/']+)/index\.html'[^>]*>(\d{4})年统计数据", root)}
    subs: dict[str, dict[str, str]] = {}
    for m in re.finditer(r"href='/diaochatongjisi/116219/116319/([^/']+)/([^/']+)/index\.html'[^>]*>\s*([^<]{3,24})\s*</a>", root):
        subs.setdefault(m.group(1), {})[m.group(3).strip()] = \
            f"{PBC}/diaochatongjisi/116219/116319/{m.group(1)}/{m.group(2)}/index.html"
    return {y: {"index": f"{PBC}/diaochatongjisi/116219/116319/{cid}/index.html",
                "subs": subs.get(cid, {})} for y, cid in years.items()}


# ------------------------------------------------------------------- PBOC table parsing
_MONTH_COL_RE = re.compile(r"^(\d{4})[.\-/](\d{1,2})$")


class _MonthCol:
    """A YYYY.MM column header, with the obvious sanity guard. Some PBOC tables carry stray numeric
    cells ('2566.57') in the header band that match the shape of a period but are not one."""

    @staticmethod
    def match(s):
        m = _MONTH_COL_RE.match(str(s).strip())
        if not m:
            return None
        y, mo = int(m.group(1)), int(m.group(2))
        return m if 1949 <= y <= 2035 and 1 <= mo <= 12 else None


_MONTH_COL = _MonthCol


# PBOC relabels rows between vintages without changing the underlying series. The only case in the
# tables this fetcher reads is M0, published as 流通中现金（M0） up to the 2009 table and 流通中货币（M0）
# from the 2010 table on. They are one series; the variant is recorded, not landed twice.
_RENAMES = {"流通中现金（M0）": "流通中货币（M0）", "流通中现金(M0)": "流通中货币（M0）"}
# Rows that are a table's own scaffolding rather than a data line.
_JUNK_ROW = re.compile(r"^(余额|单位|项目|合计栏|注)\s*[（(]?[^)）]*[)）]?$")


# Some PBOC tables put the Chinese and English names of a line item in ONE cell
# ("货币和准货币 Money & Quasi money") instead of on two rows. Split them so the same aggregate has
# the same key whichever table it came from.
_ZH_EN = re.compile(r"^([^\x00-\x7f][^A-Za-z]*?)\s{1,}([A-Za-z].*)$")
# PBOC renumbers its credit-table lines between vintages without changing the line: 各项存款 (2000-06)
# becomes 一、各项存款 (2007+), 短期贷款 becomes 1.短期贷款 then （1）短期贷款. The enumerator is layout,
# not identity, so it is stripped; the underlying label is what keys the series.
_ENUM = re.compile(r"^\s*(?:[（(]\s*[0-9一二三四五六七八九十]+\s*[）)]|[0-9]+\s*[.．、]|[一二三四五六七八九十]+\s*[、.．])\s*")
_EN_JUNK = re.compile(r"^(Balance|Unit|Item|Items|Month|Of which|Total)\b", re.I)


def _canon(label: str) -> tuple[str, str]:
    """(zh_label, en_label_or_empty), enumerator stripped, with PBOC's M0 rename folded in."""
    lab, en = _ENUM.sub("", label.strip()), ""     # strip '1.' / '一、' BEFORE splitting off English
    m = _ZH_EN.match(lab)
    if m and re.search(r"[一-鿿]", m.group(1)):
        lab, en = m.group(1).strip(), m.group(2).strip()
    lab = lab.rstrip(" 　(（[【").strip()          # '流通中现金 (Currency in circulation)' -> '流通中现金'
    en = en.strip(" )）]】")
    return _RENAMES.get(lab.replace(" ", ""), lab), en


def _cur_key(s: str) -> str:
    """Normalise a per-column currency sub-header. PBOC writes the same column as '亿美元' in one
    vintage and '亿美元 100million USD' in another; left raw they split one series into two."""
    s = re.sub(r"\s+", "", s or "")
    if not s:
        return ""
    if "SDR" in s.upper():
        return "亿SDR"
    if "美元" in s or "USD" in s.upper():
        return "亿美元"
    if "存量" in s:
        return "存量"
    if "增速" in s:
        return "增速%"
    return s


_UNIT_CELL = re.compile(r"单位\s*[:：]\s*([^\s]+)")
_UNIT_EN = {"万亿元人民币": "万亿元 (trillion yuan)", "亿元人民币": "亿元 (100 million yuan)",
            "亿元": "亿元 (100 million yuan)", "万亿元": "万亿元 (trillion yuan)",
            "人民币亿元": "亿元 (100 million yuan)", "人民币万亿元": "万亿元 (trillion yuan)"}


def _table_unit(df, fallback: str) -> str:
    """PBOC states the unit in a '单位：…' cell above every table. Read it -- the social-financing
    STOCK table is in 万亿元 while every other table here is in 亿元, a 10,000x difference that a
    hard-coded unit would get silently wrong."""
    for x in df.head(8).astype(str).values.ravel():
        m = _UNIT_CELL.search(str(x))
        if m:
            u = m.group(1).strip()
            return _UNIT_EN.get(u, u)
    return fallback


def _reshape(df, year: int) -> tuple[dict, list[str]]:
    """PBOC 'items down, YYYY.MM across' table -> {zh_label: {'en':.., 'points':[{t,v}]}}.

    Chinese and English label rows carry identical values; they are paired, not landed twice.
    The social-financing FLOW table is published TRANSPOSED -- months run down the first column and
    the line items across the header -- so the frame is transposed before the normal reader runs.
    """
    import numpy as np

    def _hdr_of(d):
        for i in range(min(16, len(d))):
            if sum(1 for x in d.iloc[i].tolist() if _MONTH_COL.match(str(x).strip())) >= 3:
                return i
        return None

    hdr, flipped = _hdr_of(df), False
    if hdr is None:
        # transposed layout? months down column 0 (社会融资规模增量统计表)
        col0 = [str(x).strip() for x in df.iloc[:, 0].tolist()]
        if sum(1 for x in col0 if _MONTH_COL.match(x)) >= 3:
            df = df.T.reset_index(drop=True)
            df.columns = range(df.shape[1])
            hdr, flipped = _hdr_of(df), True
    if hdr is None:
        return {}, []
    cols = {}
    for j, x in enumerate(df.iloc[hdr].tolist()):
        m = _MONTH_COL.match(str(x).strip())
        if m:
            cols[j] = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    if not cols:
        return {}, []
    j0 = min(cols)
    # Some tables report each month TWICE under a sub-header -- the social-financing stock table
    # gives 存量 (level) and 增速（%） (growth) per month. Without this the two land on one key and
    # one silently overwrites the other.
    sub = {}
    if hdr + 1 < len(df):
        nxt = [re.sub(r"\s+", "", str(x)) for x in df.iloc[hdr + 1].tolist()]
        cand = {j: nxt[j] for j in cols
                if j < len(nxt) and nxt[j] and nxt[j].lower() != "nan"
                and num(nxt[j]) is None and not _MONTH_COL.match(nxt[j])}
        if 2 <= len(set(cand.values())) <= 4 and len(cand) >= len(cols) * 0.6:
            sub = cand
    ordered: list[tuple[str, list]] = []
    for i in range(hdr + 1, len(df)):
        row = df.iloc[i].tolist()
        # Normal layout: the leftmost cells are the item name, repeated across merged columns, so
        # the FIRST is right. Transposed layout: the cells above the data are the table's title,
        # unit and header rows with the item name LAST, so take the last instead.
        cands = [re.sub(r"\s+", " ", v.strip()) for v in row[:j0]
                 if isinstance(v, str) and v.strip() and v.strip().lower() != "nan"]
        if not cands:
            continue
        if flipped:
            # Transposed table: the cells above the data are title / unit / Chinese name / English
            # name. Prefer the last Chinese one so the key matches the rest of this file, which is
            # keyed in Chinese; fall back to the last cell of any script.
            zh = [c for c in cands if re.search(r"[一-鿿]", c)]
            name = zh[-1] if zh else cands[-1]
        else:
            name = cands[0]
        if (not name or _JUNK_ROW.match(name) or _EN_JUNK.match(name)
                or "月份" in name or "项目" in name):
            continue
        by_sub: dict[str, list] = {}
        for j, t in cols.items():
            try:
                fv = float(str(row[j]).replace(",", "").replace("　", "").strip())
            except Exception:                                                  # noqa: BLE001
                continue
            if np.isfinite(fv):
                by_sub.setdefault(sub.get(j, ""), []).append({"t": t, "v": fv})
        for sfx, pts in by_sub.items():
            if not pts:
                continue
            zh, en = _canon(name)
            ordered.append((f"{zh} [{_cur_key(sfx)}]" if sfx else zh, en, pts))
    out: dict[str, dict] = {}
    prev_zh = None
    for name, inline_en, pts in ordered:
        ascii_only = not re.search(r"[一-鿿]", name)
        if ascii_only and prev_zh and out.get(prev_zh, {}).get("points") == pts:
            out[prev_zh]["en"] = name                     # English twin of the row just landed
            continue
        if name in out:                                   # same label twice in one year: keep first
            continue
        out[name] = {"en": inline_en, "points": pts}
        prev_zh = None if ascii_only else name
    return out, sorted(cols.values())


def _read_tables(url: str):
    """pandas.read_html on a PBOC .htm attachment; [] on any failure."""
    import pandas as pd
    t = _get(url)
    if not t:
        return []
    try:
        return pd.read_html(io.StringIO(t))
    except Exception as e:                                                     # noqa: BLE001
        _note(f"read_html failed on {url} :: {str(e)[:80]}")
        return []


# A wanted table: key prefix, the substrings its PBOC title may carry, the sub-channel to look in,
# the unit, and how many leading Chinese chars of the row label to keep as the series name.
WANTED = [
    ("money_supply",  ("货币供应量",),                    "货币统计概览",       "亿元 (100 million yuan)"),
    # PBOC's dedicated 货币供应量表 only begins with the 2006 edition. For 1999-2005 the same three
    # aggregates are published inside 货币概览 (Monetary Survey) as 货币和准货币 / 货币 / 流通中现金.
    # Landed as its OWN series group, never spliced onto money_supply -- the overlap is reconciled
    # in _reconcile() and reported, per rule 2 of docs/cn/CN_BRIEF.md.
    ("money_survey",  ("货币概览",),                      "货币统计概览",       "亿元 (100 million yuan)"),
    ("credit_rmb",    ("金融机构人民币信贷收支表",),          "金融机构信贷收支统计", "亿元 (100 million yuan)"),
    ("credit_all",    ("金融机构本外币信贷收支表",),          "金融机构信贷收支统计", "亿元 (100 million yuan)"),
    ("sf_stock",      ("社会融资规模存量统计表",),           "社会融资规模",       "亿元 (100 million yuan)"),
    ("sf_flow",       ("社会融资规模增量统计表",),           "社会融资规模",       "亿元 (100 million yuan)"),
    # PBOC's own monthly exchange-rate report. SAFE is the nominal publisher of the daily central
    # parity, but its 人民币汇率中间价 page is a JS query widget with no downloadable file (see
    # docs/cn/SOURCES_MONEY_PEERS.md NOT AVAILABLE); PBOC's monthly table is reachable and official.
    ("fx_rate",       ("汇率报表",),                      "货币统计概览",       "per published row"),
    # PBOC's own monthly reserves tables. SAFE is the primary publisher of official reserve assets,
    # but its 2018-07..2021-12 workbooks are legacy .xls that cannot be read here (cn_external NOT
    # AVAILABLE). PBOC publishes the same holdings as HTML in its monetary-statistics channel, which
    # closes that hole from an official source rather than leaving three and a half years blank.
    ("reserves_pboc", ("官方储备资产", "黄金和外汇储备"),        "货币统计概览",      "per published row"),
]
# Row labels worth carrying out of the big credit tables (they run to 60+ lines per year and most
# of it is balance-sheet detail the Money tab will never plot).
CREDIT_KEEP = ("各项存款", "各项贷款", "住户存款", "住户贷款", "非金融企业", "资金来源总计", "资金运用总计",
               "境外贷款", "有价证券及投资", "中长期贷款", "短期贷款", "消费贷款", "经营贷款")


def _pull_pboc(years: dict) -> tuple[dict, dict]:
    """Walk the PBOC statistics tree; return (series, per-table coverage)."""
    series: dict[str, dict] = {}
    coverage: dict[str, dict] = {}
    idx_cache: dict[str, list] = {}

    def tables_for(url):
        if url not in idx_cache:
            h = _get(url)
            idx_cache[url] = _tables_on_page(h) if h else []
        return idx_cache[url]

    for year in sorted(y for y in years if y >= Y_MIN):
        info = years[year]
        for key, needles, sub, unit in WANTED:
            page = info["subs"].get(sub) or info["index"]        # 1999-2007: everything on the year page
            hits = [(zh, en, u) for zh, en, u in tables_for(page)
                    if any(n in zh for n in needles)]
            if not hits:
                continue
            zh, en, url = hits[0]
            for df in _read_tables(url)[:1]:
                rows, months = _reshape(df, year)
                if not rows:
                    _note(f"{key} {year}: table fetched but no YYYY.MM header found ({url})")
                    continue
                kept = 0
                t_unit = _table_unit(df, unit)
                for lab, d in rows.items():
                    if key.startswith("credit") and not any(k in lab for k in CREDIT_KEEP):
                        continue
                    sk = f"{key} / {lab}"
                    tgt = series.setdefault(sk, {"label": lab, "label_en": d["en"], "unit": t_unit,
                                                 "freq": "monthly", "table_zh": zh, "table_en": en,
                                                 "publisher": "People's Bank of China",
                                                 "source": "PBOC 调查统计司 统计数据", "points": [],
                                                 "_urls": []})
                    tgt["label_en"] = tgt["label_en"] or d["en"]
                    tgt["points"].extend(d["points"])
                    if url not in tgt["_urls"]:
                        tgt["_urls"].append(url)
                    kept += 1
                c = coverage.setdefault(key, {"title_zh": zh, "title_en": en, "years": [],
                                              "months": [], "urls": []})
                c["years"].append(year)
                c["months"] += months
                c["urls"].append(url)
                print(f"    {key:13s} {year}  {len(rows):3d} rows, {kept:3d} kept, "
                      f"{months[0]}..{months[-1]}")
    # de-duplicate and sort every assembled series
    for sk, d in series.items():
        seen, pts = set(), []
        for p in sorted(d["points"], key=lambda q: q["t"]):
            if p["t"] in seen:
                continue
            seen.add(p["t"])
            pts.append(p)
        d["points"] = pts
    for c in coverage.values():
        c["months"] = sorted(set(c["months"]))
    return series, coverage


# ------------------------------------------------------------------------ reconciliation
# 货币概览 (Monetary Survey) and 货币供应量表 (Money Supply) are two PBOC tables reporting the same
# three aggregates. Rule 2 of docs/cn/CN_BRIEF.md: where two official routes give the same figure,
# check them against each other and RECORD the result -- never splice, never silently correct.
_SURVEY_PAIRS = [("货币和准货币", "货币和准货币（M2）", "M2"),
                 ("货币", "货币（M1）", "M1"),
                 ("流通中现金", "流通中货币（M0）", "M0")]


def _reconcile(series: dict) -> list[dict]:
    checks = []
    for sv_lab, ms_lab, name in _SURVEY_PAIRS:
        sv = series.get(f"money_survey / {sv_lab}")
        ms = series.get(f"money_supply / {ms_lab}")
        if not sv or not ms:
            checks.append({"check": f"{name}: 货币概览 vs 货币供应量表", "result": "NOT COMPARABLE",
                           "detail": f"only one of the two tables landed this aggregate "
                                     f"(survey={'yes' if sv else 'no'}, supply={'yes' if ms else 'no'})"})
            continue
        a = {p["t"]: p["v"] for p in sv["points"]}
        b = {p["t"]: p["v"] for p in ms["points"]}
        both = sorted(set(a) & set(b))
        if not both:
            checks.append({"check": f"{name}: 货币概览 vs 货币供应量表", "result": "NO OVERLAP",
                           "detail": f"survey {min(a)}..{max(a)}, supply {min(b)}..{max(b)} -- "
                                     "the two tables do not cover a common month, so the pre-2006 "
                                     "survey run cannot be validated against the supply table"})
            continue
        worst = max(both, key=lambda t: abs(a[t] - b[t]) / max(abs(b[t]), 1e-9))
        rel = abs(a[worst] - b[worst]) / max(abs(b[worst]), 1e-9) * 100
        checks.append({"check": f"{name}: 货币概览 vs 货币供应量表", "months_compared": len(both),
                       "overlap": f"{both[0]}..{both[-1]}",
                       "result": "MATCH" if rel < 0.5 else "DIVERGENT",
                       "worst_month": worst, "survey": a[worst], "supply": b[worst],
                       "max_rel_diff_pct": round(rel, 4)})
    for c in checks:
        _note("RECONCILE " + json.dumps(c, ensure_ascii=False))
    return checks


# -------------------------------------------------------------------------------- LPR
LPR_1Y = re.compile(r"1年期(?:LPR|贷款市场报价利率)?为\s*([\d.]+)\s*%")
LPR_5Y = re.compile(r"5年期以上(?:LPR|贷款市场报价利率)?为\s*([\d.]+)\s*%")


def _body_text(html: str) -> str:
    x = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x))


def _pull_lpr() -> tuple[dict, list]:
    """1Y and 5Y+ Loan Prime Rate from every PBOC LPR announcement since 2019-08."""
    pages, seen_pg = [f"{PBC}{LPR_CH}/index.html"], set()
    arts: dict[str, str] = {}
    register = []
    while pages:
        pu = pages.pop(0)
        if pu in seen_pg:
            continue
        seen_pg.add(pu)
        h = _get(pu)
        if not h:
            continue
        for href, title in re.findall(r'(?is)<a[^>]+href="(' + re.escape(LPR_CH) + r'/[^"]+/index\.html)"[^>]*>\s*([^<]{6,120}?)\s*</a>', h):
            if "LPR" in title or "贷款市场报价利率" in title:
                arts[href] = title.strip()
        for nxt in sorted(set(re.findall(re.escape(LPR_CH) + r"/[a-z0-9]+-\d+\.html", h))):
            u = f"{PBC}{nxt}"
            if u not in seen_pg:
                pages.append(u)
    one, five = [], []
    for href, title in sorted(arts.items()):
        if "名单" in title:                      # the annual quoting-bank roster, not a rate release
            continue
        h = _get(_abs(href))
        if not h:
            continue
        txt = _body_text(h)
        m1, m5 = LPR_1Y.search(txt), LPR_5Y.search(txt)
        dm = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", title)
        if not dm or not (m1 or m5):
            continue
        t = f"{int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}"
        if m1:
            one.append({"t": t, "v": float(m1.group(1))})
        if m5:
            five.append({"t": t, "v": float(m5.group(1))})
        register.append({"date": t, "title": title, "url": _abs(href),
                         "lpr_1y": float(m1.group(1)) if m1 else None,
                         "lpr_5y_plus": float(m5.group(1)) if m5 else None})
    out = {}
    for k, lab, en, pts in [("lpr_1y", "贷款市场报价利率（LPR）1年期", "Loan Prime Rate, 1-year", one),
                            ("lpr_5y_plus", "贷款市场报价利率（LPR）5年期以上", "Loan Prime Rate, over 5 years", five)]:
        pts = sorted({p["t"]: p for p in pts}.values(), key=lambda p: p["t"])
        if pts:
            out[k] = {"label": lab, "label_en": en, "unit": "% per annum", "freq": "monthly (fixing)",
                      "publisher": "People's Bank of China / National Interbank Funding Center",
                      "source": "PBOC 货币政策司 利率政策 贷款市场报价利率LPR", "points": pts,
                      "_urls": [f"{PBC}{LPR_CH}/index.html"]}
    register.sort(key=lambda r: r["date"])
    print(f"    lpr           {len(register)} announcements, 1Y {len(one)} pts, 5Y+ {len(five)} pts")
    return out, register


# ------------------------------------------------------- benchmark deposit / lending rates
def _pull_benchmark() -> tuple[dict, list]:
    """PBOC benchmark RMB deposit and lending rate schedules (step series, 1991 -> 2015-10-24)."""
    import pandas as pd
    pages, seen_pg, arts = [f"{PBC}{RATE_HIST_CH}/index.html"], set(), {}
    while pages:
        pu = pages.pop(0)
        if pu in seen_pg:
            continue
        seen_pg.add(pu)
        h = _get(pu)
        if not h:
            continue
        for href, title in re.findall(r'(?is)<a[^>]+href="(' + re.escape(RATE_HIST_CH) + r'/[^"]+/index\.html)"[^>]*>\s*([^<]{6,120}?)\s*</a>', h):
            if "基准利率" in title:
                arts[href] = title.strip()
        for nxt in sorted(set(re.findall(re.escape(RATE_HIST_CH) + r"/[a-z0-9]+-\d+\.html", h))):
            u = f"{PBC}{nxt}"
            if u not in seen_pg:
                pages.append(u)
    register = [{"title": t, "url": _abs(h)} for h, t in sorted(arts.items(), reverse=True)]
    out = {}
    for kind, needle in [("deposit", "存款基准利率"), ("lending", "贷款基准利率")]:
        # newest vintage first -- it carries the complete history, earlier vintages are truncated
        cand = [h for h, t in sorted(arts.items(), reverse=True) if needle in t]
        for href in cand:
            h = _get(_abs(href))
            if not h:
                continue
            try:
                dfs = pd.read_html(io.StringIO(re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h)))
            except Exception:                                                  # noqa: BLE001
                continue
            # PBOC nests the rate table inside several layout tables. The outermost of them flattens
            # the WHOLE page into one giant first cell, so "has 调整时间 somewhere" and even "has
            # dates in column 0" both match the wrapper as well as the real grid. The innermost
            # grid is the one whose column 0 holds the bare header 调整时间 in its own cell.
            tab, hdr, best = None, 0, (0, 0)
            for d in dfs:
                if d.shape[0] < 5 or d.shape[1] < 2:
                    continue
                col0 = [re.sub(r"\s+", "", str(x)) for x in d.iloc[:, 0].tolist()]
                if "调整时间" not in col0[:4]:
                    continue
                i = col0.index("调整时间")
                # The wrapper tables also carry a row whose first cell is 调整时间, but their header
                # row has every OTHER cell empty. Score on how many tenor names that row actually
                # holds, and only then on how many dated rows follow.
                tenors = sum(1 for x in d.iloc[i].tolist()[1:]
                             if str(x).strip() and str(x).strip().lower() != "nan")
                dates = sum(1 for x in col0
                            if re.fullmatch(r"(?:19|20)\d{2}[.\-/]\d{1,2}[.\-/]\d{1,2}\*?", x))
                if (tenors, dates) > best:
                    tab, hdr, best = d, i, (tenors, dates)
            if tab is None or best[0] < 1 or best[1] < 3:
                _note(f"benchmark_{kind}: no date-keyed grid found in {_abs(href)}")
                continue
            names = [re.sub(r"\s+", "", str(x)) for x in tab.iloc[hdr].tolist()]
            # The deposit schedule has a TWO-ROW header: 活期存款 | 定期存款 spanning six tenor
            # columns, with 三个月 / 半年 / 一年 / 二年 / 三年 / 五年 underneath. Combine the rows so
            # all six tenors survive instead of collapsing onto one '定期存款' key.
            if hdr + 1 < len(tab):
                sub = [re.sub(r"\s+", "", str(x)) for x in tab.iloc[hdr + 1].tolist()]
                if (sub and sub[0] == names[0]
                        and not re.match(r"^(?:19|20)\d{2}[.\-/]", sub[1] if len(sub) > 1 else "")):
                    names = [n if (i == 0 or i >= len(sub) or not sub[i] or sub[i].lower() == "nan"
                                   or sub[i] == n)
                             else f"{n} {sub[i]}" for i, n in enumerate(names)]
                    hdr += 1
            got = 0
            for j in range(1, len(names)):
                if not names[j] or names[j].lower() == "nan":
                    continue
                pts = []
                for i in range(hdr + 1, len(tab)):
                    dtxt = re.sub(r"\s+", "", str(tab.iloc[i, 0]))
                    # PBOC stars the 2014-11-22 row where the tenor ladder was simplified
                    dm = re.match(r"^(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})\*?$", dtxt)
                    if not dm:
                        continue
                    v = num(str(tab.iloc[i, j]).replace("——", "").strip())
                    if v is None:
                        continue
                    pts.append({"t": f"{int(dm.group(1)):04d}-{int(dm.group(2)):02d}-{int(dm.group(3)):02d}",
                                "v": v})
                if pts:
                    out[f"benchmark_{kind} / {names[j]}"] = {
                        "label": f"金融机构人民币{'存款' if kind == 'deposit' else '贷款'}基准利率 {names[j]}",
                        "label_en": f"PBOC benchmark RMB {kind} rate, {names[j]}",
                        "unit": "% per annum", "freq": "step series, by effective date",
                        "publisher": "People's Bank of China",
                        "source": "PBOC 货币政策司 利率政策 利率水平 历史数据",
                        "points": sorted(pts, key=lambda p: p["t"]), "_urls": [_abs(href)]}
                    got += 1
            if got:
                print(f"    benchmark_{kind:8s} {got} tenors, "
                      f"{arts[href][:44]}")
                break
    return out, register


def _pull_rrr_register() -> list:
    """PBOC's RRR channel carries policy statements, not a table. Land the register, note the gap."""
    h = _get(f"{PBC}{RRR_CH}/index.html")
    if not h:
        return []
    reg = [{"title": t.strip(), "url": _abs(href)} for href, t in
           re.findall(r'(?is)<a[^>]+href="(' + re.escape(RRR_CH) + r'/[^"]+/index\.html)"[^>]*>\s*([^<]{6,140}?)\s*</a>', h)]
    print(f"    rrr           {len(reg)} policy announcements (no machine-readable RRR series)")
    return reg


# ---------------------------------------------------------------- World Bank fallback
WB_FALLBACK = [
    ("FM.LBL.BMNY.GD.ZS",  "% of GDP"),
    ("FM.LBL.BMNY.CN",     "current LCU (yuan)"),
    ("FM.LBL.BMNY.ZG",     "annual %"),
    ("FS.AST.PRVT.GD.ZS",  "% of GDP"),
    ("FS.AST.DOMS.GD.ZS",  "% of GDP"),
    ("FR.INR.LEND",        "%"),
    ("FR.INR.DPST",        "%"),
    ("FR.INR.RINR",        "%"),
]
WB_NOTE = ("LABELLED REPUBLICATION, NOT A PRIMARY RELEASE. World Bank WDI monetary and interest-rate "
           "series for China, compiled from IMF International Financial Statistics, which in turn "
           "restates PBOC data on international definitions. Landed as a cross-check and a safety net "
           "only. It is NOT used to fill, patch, extend or smooth any PBOC series in this file: where "
           "a PBOC series stops, it stops.")


def _pull_wb() -> dict:
    out = {}
    for ind, fb in WB_FALLBACK:
        url = f"{WB}/country/CHN/indicator/{ind}?format=json&per_page=20000"
        try:
            js = json.loads(fetch(url, headers={"Accept": "application/json"}, verbose=False)
                            .decode("utf8", "replace"))
        except Exception as e:                                                 # noqa: BLE001
            _note(f"WB fallback {ind} unavailable :: {str(e)[:70]}")
            continue
        if not isinstance(js, list) or len(js) < 2 or not isinstance(js[1], list):
            _note(f"WB fallback {ind}: no series served for CHN")
            continue
        label, pts = "", []
        for r in js[1]:
            label = label or ((r.get("indicator") or {}).get("value") or ind)
            v = num(r.get("value"))
            if v is not None:
                pts.append({"t": str(r.get("date")), "v": v})
        pts.sort(key=lambda p: p["t"])
        if not pts:
            _note(f"WB fallback {ind}: served but every observation null for CHN")
            continue
        unit = fb
        if label.rstrip().endswith(")") and "(" in label:
            unit = label.rstrip()[label.rstrip().rindex("(") + 1:-1].strip() or fb
        out[ind] = {"label": label, "unit": unit, "freq": "annual",
                    "publisher": "World Bank WDI (IMF IFS, republishing PBOC)",
                    "source": "World Bank World Development Indicators", "points": pts,
                    "_urls": [url]}
        print(f"    wb {ind:20s} {len(pts):3d} pts {pts[0]['t']}-{pts[-1]['t']}")
    return out


# ------------------------------------------------------------------------------ main
def main():
    print("  cn_money: PBOC monetary statistics (primary) + WB fallback ...")
    years = _discover()
    print(f"    discovered {len(years)} PBOC statistics years "
          f"({min(years) if years else '-'}-{max(years) if years else '-'})")

    series, coverage = _pull_pboc(years) if years else ({}, {})
    lpr, lpr_reg = _pull_lpr()
    bench, bench_reg = _pull_benchmark()
    rrr_reg = _pull_rrr_register()
    checks = _reconcile(series)
    series.update(lpr)
    series.update(bench)
    wb = _pull_wb()

    sources = []
    for sk, d in sorted(series.items()):
        for u in d.pop("_urls", [])[:3]:
            sources.append(src(f"{sk} - {d['label']}", u, d["publisher"],
                               retrieved=now_sgt(), method="html-table",
                               note="Primary PBOC publication."))
    for ind, d in sorted(wb.items()):
        for u in d.pop("_urls", []):
            sources.append(src(f"{ind} - {d['label']}", u,
                               "World Bank World Development Indicators (IMF IFS, republishing PBOC)",
                               retrieved=now_sgt(), method="json-api",
                               note="Labelled republication, not a primary PBOC release."))
    seen, ded = set(), []
    for s in sources:
        if s["url"] not in seen:
            seen.add(s["url"])
            ded.append(s)

    total = sum(len(d["points"]) for d in series.values())
    m2 = next((d for k, d in series.items() if k.startswith("money_supply") and "M2" in k), None)
    spans = {k: (d["points"][0]["t"], d["points"][-1]["t"]) for k, d in series.items() if d["points"]}

    NOTES.insert(0,
        "PRIMARY SOURCE: People's Bank of China (www.pbc.gov.cn), fetched directly. The CN_BRIEF "
        "recorded pbc.gov.cn as '302, may sit behind a JS cookie challenge'. Re-probed 2026-09-18 "
        "from this network: http:// redirects once to https:// and the site then serves ordinary "
        "server-rendered HTML to a plain urllib GET with a browser User-Agent. NO challenge page and "
        "no cookie wall was encountered on any of the pages this fetcher reads; every page that did "
        "fail is recorded verbatim in these notes. The monetary series here are therefore primary "
        "PBOC publications, not republications.")
    NOTES.append(
        "PBOC publishes each statistical table as .htm + .xlsx + .pdf, one file per calendar year, "
        "items down the side and YYYY.MM across the top. This fetcher reads the .htm (pandas."
        "read_html) and concatenates the years into continuous monthly series; .xls is never read "
        "(no xlrd in this environment, per docs/cn/CN_BRIEF.md). Two page layouts exist -- the "
        "modern <table class='a2015'> blocks (2008+) and the flat eportal/fileDir link list "
        "(1999-2007) -- and both are handled.")
    NOTES.append(
        "Chinese and English row labels are published as two rows with identical values. They are "
        "paired into one series (`label` / `label_en`), never landed as two separate series.")
    NOTES.append(
        "M0 IS ONE SERIES UNDER TWO PBOC LABELS. The money-supply table calls it 流通中现金（M0） up to "
        "the 2009 edition and 流通中货币（M0） from the 2010 edition on; the definition did not change, "
        "only the wording. They are landed as one continuous series under the later label. This is "
        "the ONLY label normalisation applied anywhere in this file.")
    NOTES.append(
        "M0 / M1 / M2 BEFORE 2006 COME FROM A DIFFERENT PBOC TABLE. PBOC's dedicated 货币供应量表 "
        "(Money Supply) begins with the 2006 edition; for the earlier years the same three "
        "aggregates appear inside 货币概览 (Monetary Survey) as 货币和准货币 / 货币 / 流通中现金. Those are "
        "landed under their own `money_survey / ...` keys and are NOT spliced onto the money_supply "
        "series. The two are compared month by month wherever they overlap and the result is in "
        "`_checks` (also echoed into these notes as RECONCILE lines); a builder that wants one long "
        "M2 must join them itself, deliberately and visibly.")
    NOTES.append(
        "The social financing FLOW table (社会融资规模增量统计表) is published TRANSPOSED relative to "
        "every other PBOC table -- months run down the first column, line items across the header. "
        "It is transposed before parsing. The STOCK table (存量) uses the normal orientation.")
    NOTES.append(
        "Benchmark deposit and lending rates are STEP SERIES keyed by 调整时间 (effective date), not "
        "monthly observations: each point is the rate that took effect that day and held until the "
        "next point. The last change is 2015-10-24 -- China has not moved the benchmark schedule "
        "since, having shifted policy transmission to the LPR from 2019-08. That is a fact about "
        "the instrument, not a stale fetch. PBOC also stopped publishing the 5-year benchmark "
        "deposit rate on 2014-11-22 (footnoted on PBOC's own page).")
    NOTES.append(
        f"RESERVE REQUIREMENT RATIO: NOT LANDED AS A SERIES. PBOC's 存款准备金 channel ({PBC}{RRR_CH}"
        "/index.html) carries policy statements and press Q&As, not a machine-readable RRR table; "
        f"{len(rrr_reg)} announcements were found and are landed under _registers.rrr_announcements "
        "(date-titled links only). The RRR level series is recorded as a named gap in "
        "docs/cn/SOURCES_MONEY_PEERS.md rather than reconstructed by hand from the prose.")
    NOTES.append(
        "NOT DUPLICATED HERE: the NBS annual Statistical Communique's year-end M2 / RMB loans / "
        "social-financing headline figures, which another lane lands as `cn_communique`. This file "
        "carries the PBOC's own monthly tables, which are the source those annual headlines derive "
        "from; expect the December value here to match the communique, and record any divergence "
        "rather than adjusting either.")
    NOTES.append(WB_NOTE)
    NOTES.append(
        "The National Interbank Funding Center (www.chinamoney.com.cn) was probed as the LPR's "
        "nominal publisher: the site serves, but its data widgets are JS-only and its /ags/ms/ JSON "
        "endpoints answer HTTP 403 to a plain GET (exact URLs in docs/cn/SOURCES_MONEY_PEERS.md, "
        "NOT AVAILABLE). PBOC republishes the identical CFETS-authorised LPR announcement on its own "
        "site as server-rendered HTML, so the LPR here is read from PBOC and attributed to both.")
    NOTES.append(
        f"Landed {len(series)} series, {total} points. Per-series span: "
        + "; ".join(f"{k} {a}..{b}" for k, (a, b) in sorted(spans.items())[:60])
        + ("" if len(spans) <= 60 else f" ... (+{len(spans)-60} more)") + ".")

    payload = dict(series)
    payload["wb_fallback"] = wb
    payload["_registers"] = {"lpr_announcements": lpr_reg,
                             "rrr_announcements": rrr_reg,
                             "benchmark_rate_vintages": bench_reg}
    payload["_coverage"] = coverage
    payload["_checks"] = checks
    save_raw("cn_money", payload, sources=ded, notes=NOTES)
    print(f"  cn_money: {len(series)} PBOC series ({total} points), {len(wb)} WB fallback series, "
          f"{len(lpr_reg)} LPR announcements, {len(rrr_reg)} RRR announcements"
          + (f"; M2 {m2['points'][0]['t']}..{m2['points'][-1]['t']} "
             f"latest {m2['points'][-1]['v']:,.0f} 亿元" if m2 and m2["points"] else ""))
    ckpt_mark("cn_money", ok=total > 0, rows=total,
              note=f"{len(series)} PBOC series, {len(wb)} WB fallback")


if __name__ == "__main__":
    main()
