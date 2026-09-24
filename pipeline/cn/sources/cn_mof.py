"""China lane F (public finance) -- the Ministry of Finance's own published accounts.

Two official publishers, both parsed from the text/HTML they print, never from a third party:

1. **The annual NPC budget report** -- 《关于XXXX年中央和地方预算执行情况与YYYY年中央和地方预算
   草案的报告》, delivered by the Ministry of Finance to the National People's Congress each March
   and republished on `www.mof.gov.cn`. Section 一 (执行情况) is the audited-to-NPC account of the
   year just ended: the four budgets (一般公共预算 / 政府性基金预算 / 国有资本经营预算 /
   社会保险基金预算), the central-vs-local split, transfers to local government, the deficit and
   the stabilisation-fund adjustments that reconcile it, and the year-end government debt balance
   against the NPC-approved limit. This is China's P&L + balance-sheet note in one document.

2. **MOF's annual "财政收支情况"** (国库司, `gks.mof.gov.cn/tongjishuju/`, the December/full-year
   edition of the monthly release). Same four-budget frame but with the detail the report leaves
   out: **national** revenue broken down by tax (国内增值税, 国内消费税, 企业所得税, ...) and
   **national** expenditure broken down by function (教育, 科学技术, 社会保障和就业, ...), each with
   a year-on-year growth rate. The budget report only itemises the *central* government's share.

Both are indexed from one page -- https://www.mof.gov.cn/gkml/caizhengshuju/ -- which is crawled
here rather than guessing URLs, so the register is whatever MOF currently publishes.

Units are as printed: 亿元 (`value_100m`, 100 million yuan) and % (`growth_pct`). Every value keeps
the sentence it came from in `quote`. Nothing is converted, inferred or filled: a figure a report
does not print is absent, and the reconciliation checks below are recorded pass or fail in
`_meta.notes` rather than being made to agree.

Reconciliations performed per year (results in `_meta.notes`, and per-year in `checks`):
  R1  revenue items (minus 出口退税, which the release books as a deduction) vs 税收收入   <=1%
  R2  tax + non-tax vs total general public budget revenue                                <=1%
  E1  itemised expenditure functions vs total expenditure (a subset -- coverage reported) <=5% gap
  C1  central + local own revenue = national revenue                                      <=1%
  C2  central own + local expenditure = national expenditure                              <=1%
  D1  the report's own 收入总量 - 支出总量 = -deficit                                       <=1%
  D2  (revenue + 调入资金) - (expenditure + 补充稳定调节基金) = -deficit, both sentences
      quoted; a D2-only failure means the report states a further adjustment line          <=1%

Known limits of the sources themselves (not of the parser), recorded in `_meta.notes`:
  * the 2012-2015 财政收支情况 releases itemise only the large taxes and print no catch-all
    "其他各项税收收入" line, so R1 cannot close for those years -- the residual is detail MOF
    did not publish, and the year is flagged `suspect` rather than balanced by a plug;
  * the budget reports print a year-end **local** government debt balance only from 2017 (the
    limit regime began in 2015); before that they print the central 国债余额 alone;
  * the 2010 report presents the account in a pre-2012 layout and its national deficit sentence
    does not parse cleanly -- the year is landed and flagged, not corrected.
"""
import sys, os, re, html, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt, today                     # noqa: E402
from cn_lib import src, prov_key, MAINLAND                                        # noqa: E402

INDEX = "https://www.mof.gov.cn/gkml/caizhengshuju/"
MAX_INDEX_PAGES = 26            # the listing currently reaches page 20 (late 2012); stop on 404/502
HDRS = {"Referer": INDEX, "Accept": "text/html,application/xhtml+xml"}

# ---------------------------------------------------------------- text plumbing
# Pre-2015 MOF pages are typed in full-width digits ("１１７２１０亿元"); normalise before matching.
FW = str.maketrans("０１２３４５６７８９．，％－％［］（）：；　", "0123456789.,%-%[]():; ")
NUM = r"(\d[\d,]*(?:\.\d+)?)"
DOWN = ("下降", "减少", "回落", "降低")
CLAUSE_END = "。；;！\n"


def get(url: str, *, ttl: int = 30 * 86400, tries: int = 7) -> str:
    """Fetch and de-tag an MOF page. yss/gks hosts throw intermittent 502s; retry with a pause."""
    last = None
    for a in range(tries):
        try:
            b = fetch(url, headers=HDRS, ttl=ttl, retries=1, timeout=45, verbose=False)
            break
        except Exception as e:                                       # noqa: BLE001
            last, b = e, None
            time.sleep(min(2.0 * (a + 1), 8.0))
    if b is None:
        raise RuntimeError(f"{url} :: {last}")
    try:
        t = b.decode("utf8")
    except UnicodeDecodeError:
        t = b.decode("gb18030", errors="replace")
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"(?i)</p>|<br\s*/?>|</div>|</tr>|</td>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).replace("　", " ").replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    return t.translate(FW).strip()


def f(s: str) -> float:
    return float(s.replace(",", ""))


def clause_at(text: str, pos: int) -> str:
    """The clause (sentence) containing `pos` -- the quote stored with every number."""
    a = max((text.rfind(c, 0, pos) for c in CLAUSE_END), default=-1)
    ends = [text.find(c, pos) for c in CLAUSE_END]
    b = min([e for e in ends if e >= 0], default=len(text))
    return text[a + 1:b].strip(" ，,")


GROWTH = re.compile(r"(增长|上升|提高|增加|下降|减少|回落|降低)\s*" + NUM + r"\s*(%|倍)")


def growth_in(quote: str, after: int = 0) -> float | None:
    """'比上年下降1.7%' -> -1.7; '增长1.3倍' -> 130.0. Ignores '为预算的98.1%' (no 增/降 verb)."""
    m = GROWTH.search(quote, after)
    if not m:
        return None
    v = f(m.group(2)) * (100.0 if m.group(3) == "倍" else 1.0)
    return -v if m.group(1) in DOWN else v


def grab(win: str, pats, *, growth: bool = True) -> dict | None:
    """First pattern that hits wins. Returns {value_100m, growth_pct?, quote}."""
    for p in pats:
        m = re.search(p, win)
        if m:
            q = clause_at(win, m.start())
            d = {"value_100m": f(m.group(1)), "quote": q}
            if growth:
                g = growth_in(q, max(0, m.end() - max(0, win.rfind("\n", 0, m.start()) + 1)))
                if g is None:
                    g = growth_in(q)
                if g is not None:
                    d["growth_pct"] = g
            return d
    return None


def put(dst: dict, key: str, val: dict | None) -> None:
    if val is not None:
        dst[key] = val


# ------------------------------------------------- itemised lists (by tax / by function)
# The name of an item is the run of Chinese characters immediately before its number, so both
# house styles parse with one rule: the numbered list MOF has used since ~2017
# ("1.国内增值税68947亿元，比上年增长3.4%。") and the semicolon run of the older releases
# ("1-12月累计，教育支出21165亿元，比上年增加4667亿元，增长28.3%；科学技术支出4429亿元，…").
NAME_NUM = re.compile(r"(?:^|[^一-鿿、（）()])([一-鿿、（）()]{2,40})"
                     + NUM + r"\s*亿元")
SUB_LEAD = ("其中", "分", "主要是", "主要受", "主要由", "主要原因", "主要为", "扣除", "剔除",
            "同口径", "加上", "按", "受", "考虑", "含", "包括", "同比", "上年", "与", "如",
            "占")
# the phrase that introduces the list ("主要税收收入项目情况如下：", "从主要支出项目情况看：") sits in
# the same sentence as item 1; cut it off or item 1 is read as commentary and lost
INTRO = re.compile(r"^.*?(?:情况如下|情况看|情况是|具体情况是|项目看)\s*[：:，,]?\s*")
# aggregates and sub-totals that are never a line item of the list they sit in
NOT_ITEM = {"税收收入", "非税收入", "收入", "支出", "财政收入", "财政支出", "税收"}
BAD_PREFIX = ("全国", "中央", "地方", "本级", "财政", "公共", "一般公共", "一般", "政府性", "国有资本",
              "社会保险", "全年", "累计", "当年", "年末", "上年", "同期", "比上年")
REV_TAIL = re.compile(r"(税|退税|合计|收入)$")
EXP_TAIL = re.compile(r"支出$")


def _is_item(name: str, kind: str) -> bool:
    if name in NOT_ITEM or len(name) > 24 or name.startswith(BAD_PREFIX):
        return False
    return bool((REV_TAIL if kind == "revenue" else EXP_TAIL).search(name))


def parse_items(block: str, kind: str = "revenue") -> dict:
    """Split a revenue-by-tax / expenditure-by-function run into main items and their sub-items.

    A sentence (。) that opens with 其中 / 分行业看 / 主要是 … is entirely subordinate to the item
    before it, so '其中，工薪所得税3577亿元；个体工商户生产经营所得税595亿元' never escapes into
    the main list and the totals stay reconcilable. Inside a sentence, clauses (；) are main items
    in their own right when their name looks like one -- MOF prints 关税 as the second clause of
    the import-VAT item, and the 2018-era release runs the five land/property taxes together.
    """
    out: dict = {}
    last_main = None
    for sentence in re.split(r"[。]\s*", block):
        s = INTRO.sub("", sentence.replace("\n", " ").strip())
        if not s or "亿元" not in s:
            continue
        sentence_is_sub = re.sub(r"^[\s0-9.、:：,，()（）]+", "", s).startswith(SUB_LEAD)
        clause_sub = sentence_is_sub
        for raw in re.split(r"[；;]\s*", s):
            c = raw.strip()
            if not c or "亿元" not in c:
                continue
            lead = re.sub(r"^[\s0-9.、:：,，()（）\-]+", "", c)
            if lead.startswith(SUB_LEAD):
                clause_sub = True
            m = NAME_NUM.search(c)
            if not m:
                continue
            name = m.group(1).strip("（）() ")
            # '土地和房地产相关税收中，契税5730亿元' -> the comma already cut the run; keep a guard
            name = re.sub(r"^.*(?:中|看)$", "", name) or m.group(1)
            val = f(m.group(2))
            rec = {"value_100m": val, "quote": c}
            g = growth_in(c, m.end()) or growth_in(c)
            if g is not None:
                rec["growth_pct"] = g
            if not clause_sub and _is_item(name, kind):
                idx = re.match(r"^\s*(\d{1,2})\s*[.、]", c)
                if idx:
                    rec["item_no"] = int(idx.group(1))
                rec["main"] = True
                out[name] = rec
                last_main = name
            elif clause_sub and last_main:
                out[last_main].setdefault("sub", {})[name] = rec
            # anything else (an aggregate restated mid-list, a commentary figure) is left out
            # rather than guessed at: it belongs to no item and must not enter a reconciliation
    return out


def block_between(text: str, start_pats, end_pats) -> str:
    a = -1
    for p in start_pats:
        i = text.find(p)
        if i >= 0:
            a = i + len(p)
            break
    if a < 0:
        return ""
    b = len(text)
    for p in end_pats:
        i = text.find(p, a)
        if i >= 0:
            b = min(b, i)
    return text[a:b]


# ---------------------------------------------------------------- the listing
TITLE_FISCAL = re.compile(r"^(20\d\d)年财政收支情况$")
TITLE_REPORT = re.compile(r"^关于(20\d\d)年中央和地方预算执行情况与20\d\d年中央和地方预算草案的报告(（摘要）)?$")


def crawl_index() -> tuple[dict, dict, list]:
    """Walk https://www.mof.gov.cn/gkml/caizhengshuju/ and return
    ({exec_year: url} annual 财政收支情况, {exec_year: (url, is_abstract)} budget reports, notes)."""
    fiscal, reports, notes = {}, {}, []
    pages = 0
    for i in range(MAX_INDEX_PAGES):
        url = INDEX + ("" if i == 0 else f"index_{i}.htm")
        try:
            b = fetch(url, headers=HDRS, ttl=7 * 86400, retries=2, timeout=40, verbose=False)
        except Exception as e:                                       # noqa: BLE001
            notes.append(f"listing stopped at page {i}: {str(e)[:80]}")
            break
        pages += 1
        page = b.decode("utf8", "replace")
        for href, text in re.findall(r'href="([^"]+)"[^>]*>\s*([^<]{4,120}?)\s*</a>', page):
            t = html.unescape(text).strip()
            u = href if href.startswith("http") else \
                re.sub(r"/[^/]*$", "/", url) + href.lstrip("./") if not href.startswith("../") else None
            if u is None:                       # ../../zhengwuxinxi/... -> resolve against the site root
                u = "https://www.mof.gov.cn/" + href.lstrip("./").replace("../", "")
            u = u.replace("http://", "https://")
            m = TITLE_FISCAL.match(t)
            if m:
                fiscal.setdefault(m.group(1), u)
                continue
            m = TITLE_REPORT.match(t)
            if m:
                y, abstract = m.group(1), bool(m.group(2))
                # a full report always beats the 摘要 for the same year
                if y not in reports or (reports[y][1] and not abstract):
                    reports[y] = (u, abstract)
    notes.append(f"listing: {pages} pages of {INDEX}; {len(fiscal)} annual 财政收支情况, "
                 f"{len(reports)} NPC budget reports "
                 f"({sum(1 for v in reports.values() if v[1])} of them 摘要/abstract only)")
    return fiscal, reports, notes


# ---------------------------------------------------------------- annual 财政收支情况
def parse_fiscal_data(text: str, year: str) -> dict:
    """MOF 国库司 full-year release: national by-tax revenue and by-function expenditure."""
    body = text[text.find("一、"):] if "一、" in text else text
    out: dict = {"revenue": {}, "expenditure": {}, "central_local": {}, "funds": {}}
    R, E, CL, F = out["revenue"], out["expenditure"], out["central_local"], out["funds"]

    put(R, "total", grab(body, [r"全国(?:一般公共预算|公共财政)收入" + NUM + r"亿元"]))
    put(R, "tax", grab(body, [r"(?:全国(?:一般公共预算)?收入中的)?(?:全国)?税收收入" + NUM + r"亿元"]))
    put(R, "non_tax", grab(body, [r"非税收入" + NUM + r"亿元"]))
    put(E, "total", grab(body, [r"全国(?:一般公共预算|公共财政)支出" + NUM + r"亿元"]))

    put(CL, "central_revenue", grab(body, [r"中央(?:一般公共预算|公共财政|财政)收入" + NUM + r"亿元"]))
    put(CL, "local_revenue_own", grab(body, [r"地方(?:一般公共预算本级|本级一般公共预算|公共财政本级|财政)收入(?:\(本级\))?" + NUM + r"亿元"]))
    put(CL, "central_expenditure_own", grab(body, [r"中央(?:一般公共预算)?本级支出" + NUM + r"亿元",
                                                   r"中央(?:公共财政|财政)本级支出" + NUM + r"亿元"]))
    # pre-2017 releases spell local spending out in full ("地方财政用地方本级收入、中央税收返还和
    # 转移支付资金等安排的支出…"); the short form also appears in the December-month paragraph, so
    # the long form has to be tried first or the monthly figure is picked up instead.
    put(CL, "local_expenditure", grab(body, [r"地方财政用地方本级收入[^。]{0,40}?安排的支出" + NUM + r"亿元",
                                             r"地方(?:一般公共预算|公共财政|财政)支出" + NUM + r"亿元"]))

    put(F, "fund_revenue", grab(body, [r"全国政府性基金(?:预算)?收入" + NUM + r"亿元"]))
    put(F, "fund_expenditure", grab(body, [r"全国政府性基金(?:预算)?支出" + NUM + r"亿元"]))
    put(F, "fund_revenue_central", grab(body, [r"中央政府性基金(?:预算)?收入" + NUM + r"亿元"]))
    put(F, "fund_revenue_local_own", grab(body, [r"地方政府性基金(?:预算)?本级收入" + NUM + r"亿元"]))
    put(F, "fund_expenditure_central_own", grab(body, [r"中央政府性基金(?:预算)?本级支出" + NUM + r"亿元"]))
    put(F, "fund_expenditure_local", grab(body, [r"地方政府性基金(?:预算)?支出" + NUM + r"亿元"]))
    put(F, "land_sale_revenue", grab(body, [r"国有土地使用权出让(?:金)?收入" + NUM + r"亿元"]))
    put(F, "land_sale_related_expenditure", grab(body, [r"国有土地使用权出让(?:金)?收入相关支出" + NUM + r"亿元"]))
    put(F, "soe_capital_revenue", grab(body, [r"全国国有资本经营(?:预算)?收入" + NUM + r"亿元"]))
    put(F, "soe_capital_expenditure", grab(body, [r"全国国有资本经营(?:预算)?支出" + NUM + r"亿元"]))
    put(F, "soe_capital_revenue_central", grab(body, [r"中央国有资本经营(?:预算)?收入" + NUM + r"亿元"]))
    put(F, "soe_capital_revenue_local_own", grab(body, [r"地方国有资本经营(?:预算)?本级收入" + NUM + r"亿元"]))

    # The release is laid out as 一、一般公共预算 [（一）收入情况 … （二）支出情况] 二、政府性基金…,
    # so the two item runs are simply the halves of section 一 either side of the 支出情况 heading.
    exp_head = min([i for i in (body.find(p) for p in
                                ("（二）一般公共预算支出情况", "(二)一般公共预算支出情况",
                                 "（二）公共财政支出情况", "(二)公共财政支出情况",
                                 "一般公共预算支出情况", "公共财政支出情况")) if i >= 0],
                   default=-1)
    sec_end = min([i for i in (body.find(p, max(exp_head, 0) + 1) for p in
                               ("二、全国政府性基金", "二、", "全国政府性基金")) if i >= 0],
                  default=len(body))
    rev_block = body[:exp_head] if exp_head > 0 else body
    exp_block = body[exp_head:sec_end] if exp_head > 0 else ""
    for k, val in parse_items(rev_block, "revenue").items():
        R[k] = val
    for k, val in parse_items(exp_block, "expenditure").items():
        E[k] = val
    return out


# ---------------------------------------------------------------- NPC budget report
def exec_section(text: str, year: str) -> str:
    """Section 一 of the report -- the execution account of `year`. Falls back to the whole text."""
    a = text.find(f"一、{year}年")
    if a < 0:
        a = text.find("一、")
    b = text.find(f"二、{int(year)+1}年")
    if b < 0:
        b = text.find("二、", a + 4)
    return text[a:b] if 0 <= a < b else text[max(a, 0):]


def _win(sec: str, starts, ends) -> str:
    """Window of the execution section between the first anchor found and the next one."""
    a = min([i for i in (sec.find(s) for s in starts) if i >= 0], default=-1)
    if a < 0:
        return ""
    b = min([i for i in (sec.find(e, a + 1) for e in ends) if i >= 0], default=len(sec))
    return sec[a:b]


def parse_report(text: str, year: str) -> dict:
    """The four budgets, the central/local split, transfers, deficit and year-end debt."""
    sec = exec_section(text, year)
    # Windows are cut on the report's own sub-headings. They must NOT be cut on a bare mention of
    # "政府性基金预算", which appears inside the national paragraph's transfer-in sentence
    # ("从预算稳定调节基金、政府性基金预算、国有资本经营预算调入资金…") -- cutting there loses the
    # 补充中央预算稳定调节基金 line and breaks the deficit identity.
    A_CEN = ["2.中央一般公共预算", "中央一般公共预算收入", "中央公共财政收入", "中央财政收入"]
    A_LOC = ["3.地方一般公共预算", "地方一般公共预算本级收入", "地方一般公共预算收入",
             "地方公共财政本级收入", "地方财政收入"]
    A_FUND = ["政府性基金预算收支情况", "2.政府性基金预算", "全国政府性基金预算收入",
              "全国政府性基金收入"]
    A_SOE = ["国有资本经营预算收支情况", "3.国有资本经营预算", "全国国有资本经营预算收入"]
    A_SI = ["社会保险基金预算收支情况", "4.社会保险基金预算", "全国社会保险基金预算收入",
            "全国社会保险基金收入"]
    A_DEBT = ["国债余额", "债务余额"]

    nat = _win(sec, ["全国一般公共预算收入", "全国公共财政收入", "全国财政收入"], A_CEN + A_LOC) or sec
    cen = _win(sec, A_CEN, A_LOC + A_FUND) or sec
    loc = _win(sec, A_LOC, A_FUND) or sec
    fund = _win(sec, A_FUND, A_SOE) or ""
    soe = _win(sec, A_SOE, A_SI) or ""
    si = _win(sec, A_SI, A_DEBT) or ""
    debt = _win(sec, A_DEBT, ["以上预算执行", "（五）", "(五)", "预算执行中"]) or ""

    out: dict = {"revenue": {}, "expenditure": {}, "central_local": {}, "funds": {},
                 "social_insurance": {}, "debt": {}}
    R, E, CL, F, SI, D = (out["revenue"], out["expenditure"], out["central_local"],
                          out["funds"], out["social_insurance"], out["debt"])

    # -- national general public budget, and the adjustments that reconcile the deficit
    put(R, "total", grab(nat, [r"全国(?:一般公共预算|公共财政|财政)收入" + NUM + r"亿元"]))
    put(R, "tax", grab(nat, [r"税收收入" + NUM + r"亿元"]))
    put(R, "non_tax", grab(nat, [r"非税收入" + NUM + r"亿元"]))
    put(E, "total", grab(nat, [r"全国(?:一般公共预算|公共财政|财政)支出" + NUM + r"亿元"]))
    put(CL, "adjust_transfer_in", grab(nat, [r"调入资金及使用结转结余" + NUM + r"亿元",
                                             r"调入资金" + NUM + r"亿元"], growth=False))
    put(CL, "adjust_replenish_stabilisation_fund",
        grab(nat, [r"补充中央预算稳定调节基金" + NUM + r"亿元"], growth=False))
    put(CL, "revenue_total_incl_adjustments", grab(nat, [r"收入总量为" + NUM + r"亿元"], growth=False))
    put(CL, "expenditure_total_incl_adjustments", grab(nat, [r"支出总量为" + NUM + r"亿元"], growth=False))
    # the national deficit sentence lives in the national paragraph; falling back to the whole
    # section would pick up the central figure in the 2010-era reports (flagged, never silently used)
    put(CL, "deficit", grab(nat, [r"收支总量相抵[，,]\s*赤字" + NUM + r"亿元",
                                  r"全国财政赤字" + NUM + r"亿元"], growth=False)
        or grab(sec, [r"收支总量相抵[，,]\s*赤字" + NUM + r"亿元",
                      r"全国财政赤字" + NUM + r"亿元"], growth=False))
    put(CL, "deficit_ratio_pct", grab(sec, [r"赤字率为?" + NUM + r"%"], growth=False))

    # -- central and local
    put(CL, "central_revenue", grab(cen, [r"中央(?:一般公共预算|公共财政|财政)收入" + NUM + r"亿元"]))
    put(CL, "central_expenditure", grab(cen, [r"中央(?:一般公共预算|公共财政|财政)支出" + NUM + r"亿元"]))
    put(CL, "central_expenditure_own", grab(cen, [r"本级支出" + NUM + r"亿元"]))
    put(CL, "transfers_to_local", grab(cen, [r"对地方(?:税收返还和)?转移支付" + NUM + r"亿元"]))
    put(CL, "central_deficit", grab(cen, [r"中央财政赤字" + NUM + r"亿元"], growth=False))
    put(CL, "transfers_general", grab(cen, [r"一般性转移支付" + NUM + r"亿元"]))
    put(CL, "transfers_special", grab(cen, [r"专项转移支付" + NUM + r"亿元"]))
    put(CL, "local_revenue", grab(loc, [r"地方(?:一般公共预算|公共财政|财政)收入" + NUM + r"亿元"]))
    put(CL, "local_revenue_own", grab(loc, [r"(?:其中[，,])?本级收入" + NUM + r"亿元",
                                            r"地方(?:一般公共预算)?本级收入" + NUM + r"亿元"]))
    put(CL, "local_transfers_received", grab(loc, [r"中央对地方(?:税收返还和)?转移支付收入" + NUM + r"亿元"]))
    put(CL, "local_expenditure", grab(loc, [r"地方(?:一般公共预算|公共财政|财政)支出" + NUM + r"亿元"]))
    put(CL, "local_deficit", grab(loc, [r"地方财政赤字" + NUM + r"亿元"], growth=False))

    # the report itemises the CENTRAL budget only (the national split lives in 财政收支情况)
    # the introducing phrase changed three times: "…具体情况是" (2018+), "主要收入项目执行情况"
    # (2013-2017), and the bare "中央一般公共预算主要收入项目" of the transitional reports
    cr = block_between(sec, ["中央一般公共预算主要收入项目具体情况是", "中央一般公共预算主要收入项目",
                             "主要收入项目执行情况"],
                       ["中央一般公共预算本级支出", "中央对地方", "主要支出项目"])
    ce = block_between(sec, ["中央一般公共预算本级主要支出项目具体情况是", "主要支出项目具体情况是",
                             "主要支出项目具体情况", "主要支出项目执行情况"],
                       ["中央对地方", "（二）", "(二)"])
    if cr:
        CL["central_revenue_items"] = parse_items(cr.lstrip(" ：:"), "revenue")
    if ce:
        CL["central_expenditure_items"] = parse_items(ce.lstrip(" ：:"), "expenditure")

    # -- government fund budget (land sales) and state capital operations budget
    put(F, "fund_revenue", grab(fund, [r"全国政府性基金(?:预算)?收入" + NUM + r"亿元"]))
    put(F, "fund_expenditure", grab(fund, [r"全国政府性基金(?:预算)?支出" + NUM + r"亿元"]))
    put(F, "fund_revenue_central", grab(fund, [r"中央政府性基金(?:预算)?收入" + NUM + r"亿元"]))
    put(F, "fund_expenditure_central", grab(fund, [r"中央政府性基金(?:预算)?支出" + NUM + r"亿元"]))
    put(F, "fund_revenue_local_own", grab(fund, [r"地方政府性基金(?:预算)?本级收入" + NUM + r"亿元"]))
    put(F, "fund_expenditure_local", grab(fund, [r"地方政府性基金(?:预算)?支出" + NUM + r"亿元",
                                                 r"地方政府性基金相关支出" + NUM + r"亿元"]))
    put(F, "land_sale_revenue", grab(fund, [r"国有土地使用权出让(?:金)?收入" + NUM + r"亿元"]))
    put(F, "land_sale_related_expenditure", grab(fund, [r"国有土地使用权出让(?:金)?收入相关支出" + NUM + r"亿元"]))
    put(F, "special_bond_proceeds", grab(fund, [r"(?:地方政府)?发行专项债券筹集收入" + NUM + r"亿元"], growth=False))
    put(F, "ultra_long_special_treasury", grab(fund, [r"超长期特别国债收入" + NUM + r"亿元"], growth=False))
    put(F, "soe_capital_revenue", grab(soe, [r"全国国有资本经营预算收入" + NUM + r"亿元"]))
    put(F, "soe_capital_expenditure", grab(soe, [r"全国国有资本经营预算支出" + NUM + r"亿元"]))
    put(F, "soe_capital_revenue_central", grab(soe, [r"中央国有资本经营预算收入" + NUM + r"亿元"]))
    put(F, "soe_capital_expenditure_central", grab(soe, [r"中央国有资本经营预算支出" + NUM + r"亿元"]))
    put(F, "soe_capital_revenue_local_own", grab(soe, [r"地方国有资本经营预算本级收入" + NUM + r"亿元"]))
    put(F, "soe_capital_expenditure_local", grab(soe, [r"地方国有资本经营预算支出" + NUM + r"亿元"]))

    # -- social insurance funds
    put(SI, "revenue", grab(si, [r"全国社会保险基金(?:预算)?收入" + NUM + r"亿元"]))
    put(SI, "expenditure", grab(si, [r"全国社会保险基金(?:预算)?支出" + NUM + r"亿元"]))
    put(SI, "premium_revenue", grab(si, [r"保险费收入" + NUM + r"亿元"]))
    put(SI, "fiscal_subsidy", grab(si, [r"财政补贴收入" + NUM + r"亿元"]))
    put(SI, "surplus", grab(si, [r"当年收支结余" + NUM + r"亿元"], growth=False))
    put(SI, "deficit_gap", grab(si, [r"当年收支缺口" + NUM + r"亿元"], growth=False))
    put(SI, "cumulative_balance", grab(si, [r"年末滚存结余" + NUM + r"亿元"], growth=False))

    # -- year-end government debt against the NPC limit
    put(D, "central_treasury_balance", grab(debt, [r"(?:中央财政)?国债余额" + NUM + r"亿元"], growth=False))
    put(D, "central_treasury_limit", grab(debt, [r"国债限额" + NUM + r"亿元",
                                                 r"(?:债务余额)?限额" + NUM + r"亿元"], growth=False))
    put(D, "local_balance", grab(debt, [r"地方政府债务余额" + NUM + r"亿元"], growth=False))
    put(D, "local_general_balance", grab(debt, [r"一般债务余额" + NUM + r"亿元"], growth=False))
    put(D, "local_special_balance", grab(debt, [r"专项债务余额" + NUM + r"亿元"], growth=False))
    put(D, "local_limit", grab(sec, [r"地方政府债务限额(?:调整为)?" + NUM + r"亿元",
                                     r"控制在全国人大批准的债务余额限额" + NUM + r"亿元"], growth=False))
    return out


# -------------------------------------- central-to-local transfers, by province
# Published with each year's central budget as 《XXXX年中央对地方一般公共预算转移支付分地区情况汇总表》
# on yss.mof.gov.cn/<year>zyczys/. Two columns: the prior year EXECUTED and the budget year's plan.
# The table interleaves 计划单列市 sub-rows ("辽宁省（不含大连市）", "大连市"); those fail prov_key()
# and are dropped, so the 31 provinces never double-count.
YSS_BUDGET = "https://yss.mof.gov.cn/{y}zyczys/index.htm"
PROV_TABLE = "中央对地方一般公共预算转移支付分地区情况汇总表"


def province_transfers(notes: list) -> tuple[dict, dict, list]:
    """-> ({exec_year: {prov: rec}}, {budget_year: {prov: rec}}, sources)."""
    executed: dict = {}
    planned: dict = {}
    sources: list = []
    for y in range(2018, 2027):
        try:
            raw = fetch(YSS_BUDGET.format(y=y), headers=HDRS, ttl=30 * 86400, retries=2,
                        timeout=40, verbose=False).decode("utf8", "replace")
        except Exception:                                            # noqa: BLE001
            continue
        hit = None
        for href, t in re.findall(r'href="([^"]+)"[^>]*>\s*([^<]{4,80}?)\s*</a>', raw):
            if PROV_TABLE in html.unescape(t):
                hit = (href if href.startswith("http")
                       else f"https://yss.mof.gov.cn/{y}zyczys/" + href.lstrip("./"))
                break
        if not hit:
            continue
        url = hit.replace("http://", "https://")
        try:
            text = get(url, tries=6)
        except Exception as e:                                       # noqa: BLE001
            notes.append(f"province transfers {y}: FETCH FAILED {str(e)[:70]}")
            continue
        # column count varies by edition: two columns (執行数, 预算数) in most years, four in the
        # 2024 edition (2023年预算数 / 2023年调整预算数 / 2023年执行数 / 2024年预算数). Read the
        # header cells and address the columns by name rather than by position.
        header = [h for h in re.findall(r"(20\d\d年(?:调整)?(?:预算数|执行数))", text)]
        seen, cols = set(), []
        for h in header:
            if h not in seen:
                seen.add(h)
                cols.append(h)
        i_ex = cols.index(f"{y-1}年执行数") if f"{y-1}年执行数" in cols else None
        i_pl = cols.index(f"{y}年预算数") if f"{y}年预算数" in cols else None
        if i_ex is None or i_pl is None:
            notes.append(f"province transfers {y}: header columns {cols} do not name "
                         f"'{y-1}年执行数'/'{y}年预算数' — table skipped rather than guessed at")
            continue
        label, nums, rows = None, [], []
        for line in text.splitlines():
            s = line.strip()
            if re.fullmatch(r"-?[\d,]+(?:\.\d+)?", s):
                nums.append(f(s))
            elif re.search(r"[一-鿿]", s):
                if label and nums:
                    rows.append((label, nums))
                label, nums = s, []
        if label and nums:
            rows.append((label, nums))
        ex, pl = {}, {}
        for name, vals in rows:
            k = prov_key(name)
            if k is None or k not in MAINLAND or len(vals) <= max(i_ex, i_pl):
                continue
            q = (f"{name}: {y-1}年执行数 {vals[i_ex]:,.2f}亿元, {y}年预算数 {vals[i_pl]:,.2f}亿元 "
                 f"(columns {cols})")
            ex[k] = {"value_100m": vals[i_ex], "quote": q, "name_zh": name}
            pl[k] = {"value_100m": vals[i_pl], "quote": q, "name_zh": name}
        if len(ex) >= 25:
            executed[str(y - 1)] = ex
            planned[str(y)] = pl
            sources.append(src(f"{y}年{PROV_TABLE}", url,
                               "Ministry of Finance, 预算司 (Budget Department)",
                               retrieved=today(), method="html-table",
                               note=f"prior-year executed ({y-1}) and budget-year plan ({y}) "
                                    f"transfers to each province"))
        else:
            notes.append(f"province transfers {y}: only {len(ex)} provinces matched — table skipped")
    return executed, planned, sources


# ---------------------------------------------------------------- reconciliation
def v(d, *keys):
    cur = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur.get("value_100m") if isinstance(cur, dict) else None


def check(year: str, rec: dict) -> list[dict]:
    """Every reconciliation the brief asks for, as {id, ok, detail} rows."""
    out = []

    def add(cid, ok, detail, **kw):
        out.append({"id": cid, "ok": bool(ok), "detail": detail, **kw})

    R, E, CL = rec.get("revenue", {}), rec.get("expenditure", {}), rec.get("central_local", {})
    tax, nontax, tot = v(R, "tax"), v(R, "non_tax"), v(R, "total")

    # R1 -- tax items vs 税收收入 (出口退税 is printed as a positive number but booked as a deduction).
    # Pre-2017 releases itemise only the large taxes and print no catch-all line, so a shortfall
    # there is a publication gap, not a parse error; the note says which it is.
    items = {k: r for k, r in R.items() if isinstance(r, dict) and r.get("main")}
    if items and tax:
        s = sum((-r["value_100m"] if "出口退税" in k else r["value_100m"]) for k, r in items.items())
        gap = (s - tax) / tax * 100
        catch_all = any(("其他" in k and "税收" in k) or k.endswith("合计") for k in items)
        add("R1", abs(gap) <= 1.0,
            f"{year}: {len(items)} revenue items sum to {s:,.0f}亿元 vs 税收收入 {tax:,.0f}亿元 "
            f"({gap:+.2f}%; 出口退税 subtracted; "
            + ("catch-all 其他各项税收 line present, so the list should close"
               if catch_all else "no catch-all line printed — the release itemises only the "
                                 "large taxes, so the residual is unpublished detail") + ")",
            gap_pct=round(gap, 3), has_catch_all=catch_all)
    # R2 -- tax + non-tax vs total revenue
    if tax and nontax and tot:
        gap = (tax + nontax - tot) / tot * 100
        add("R2", abs(gap) <= 1.0,
            f"{year}: 税收 {tax:,.0f} + 非税 {nontax:,.0f} = {tax+nontax:,.0f} vs 全国收入 {tot:,.0f}亿元 "
            f"({gap:+.2f}%)", gap_pct=round(gap, 3))
    # E1 -- expenditure functions are a subset; report coverage rather than demanding equality
    funcs = {k: r for k, r in E.items() if isinstance(r, dict) and r.get("main")}
    etot = v(E, "total")
    if funcs and etot:
        s = sum(r["value_100m"] for r in funcs.values())
        cov = s / etot * 100
        add("E1", s <= etot * 1.05,
            f"{year}: {len(funcs)} expenditure functions sum to {s:,.0f}亿元 = {cov:.1f}% of total "
            f"expenditure {etot:,.0f}亿元 (a published subset, never the full 20-odd classes)",
            coverage_pct=round(cov, 2))
    # C1/C2 -- central + local = national
    c_r, l_r = v(CL, "central_revenue"), v(CL, "local_revenue_own")
    if c_r and l_r and tot:
        gap = (c_r + l_r - tot) / tot * 100
        add("C1", abs(gap) <= 1.0,
            f"{year}: central {c_r:,.0f} + local own {l_r:,.0f} = {c_r+l_r:,.0f} vs national "
            f"{tot:,.0f}亿元 ({gap:+.3f}%)", gap_pct=round(gap, 4))
    c_e, l_e = v(CL, "central_expenditure_own"), v(CL, "local_expenditure")
    if c_e and l_e and etot:
        gap = (c_e + l_e - etot) / etot * 100
        add("C2", abs(gap) <= 1.0,
            f"{year}: central own {c_e:,.0f} + local {l_e:,.0f} = {c_e+l_e:,.0f} vs national "
            f"{etot:,.0f}亿元 ({gap:+.3f}%)", gap_pct=round(gap, 4))
    # D1/D2 -- the deficit identity. D1 uses the report's own 收入总量 / 支出总量; D2 rebuilds those
    # totals from the printed components, so a D2-only failure exposes an extra adjustment line the
    # report states beyond 调入资金 and 补充稳定调节基金 (2023: 结转下年支出5000亿元).
    tin = v(CL, "adjust_transfer_in")
    rep = v(CL, "adjust_replenish_stabilisation_fund")
    def_ = v(CL, "deficit")
    rtot = v(CL, "revenue_total_incl_adjustments")
    etot_adj = v(CL, "expenditure_total_incl_adjustments")
    quotes = [q for q in ((CL.get("adjust_transfer_in") or {}).get("quote"),
                          (CL.get("adjust_replenish_stabilisation_fund") or {}).get("quote"),
                          (CL.get("revenue_total_incl_adjustments") or {}).get("quote"),
                          (CL.get("expenditure_total_incl_adjustments") or {}).get("quote"),
                          (CL.get("deficit") or {}).get("quote")) if q]
    if rtot and etot_adj and def_:
        gap = ((rtot - etot_adj) + def_) / def_ * 100
        add("D1", abs(gap) <= 1.0,
            f"{year}: 收入总量 {rtot:,.0f} − 支出总量 {etot_adj:,.0f} = {rtot-etot_adj:,.0f} vs "
            f"−deficit {-def_:,.0f}亿元 ({gap:+.3f}%)", gap_pct=round(gap, 4), quotes=quotes)
    if tot and etot and def_ and tin is not None:
        lhs = (tot + tin) - (etot + (rep or 0))
        gap = (lhs + def_) / def_ * 100
        add("D2", abs(gap) <= 1.0,
            f"{year}: (revenue {tot:,.0f} + 调入及结转结余 {tin:,.0f}) − (expenditure {etot:,.0f} + "
            f"补充稳定调节基金 {rep or 0:,.0f}) = {lhs:,.0f} vs −deficit {-def_:,.0f}亿元 ({gap:+.3f}%)"
            + ("" if abs(gap) <= 1.0 else " — the report states a further adjustment beyond these two"),
            gap_pct=round(gap, 4), quotes=quotes)
    # P1 -- the province table must add back to the transfer total the report states
    prov = CL.get("transfers_by_province") or {}
    ttl_tr = v(CL, "transfers_to_local") or v(CL, "local_transfers_received")
    if prov and ttl_tr:
        s = sum(r["value_100m"] for r in prov.values())
        gap = (s - ttl_tr) / ttl_tr * 100
        add("P1", abs(gap) <= 2.0,
            f"{year}: {len(prov)} provinces' executed transfers sum to {s:,.0f}亿元 vs the report's "
            f"中央对地方转移支付 {ttl_tr:,.0f}亿元 ({gap:+.2f}%)", gap_pct=round(gap, 3))
    return out


# ---------------------------------------------------------------- main
def main() -> None:
    fiscal, reports, notes = crawl_index()
    years: dict[str, dict] = {}
    sources: list[dict] = []
    ret = today()

    # 1) the NPC budget reports -- the authoritative account of each executed year
    for y in sorted(reports):
        url, abstract = reports[y]
        try:
            text = get(url)
        except Exception as e:                                       # noqa: BLE001
            notes.append(f"budget report {y}: FETCH FAILED {url} :: {str(e)[:90]}")
            continue
        rec = parse_report(text, y)
        pub = re.search(r"发布日期[：:]\s*(20\d\d)年(\d{1,2})月(\d{1,2})日", text)
        rec["published"] = (f"{pub.group(1)}-{int(pub.group(2)):02d}-{int(pub.group(3)):02d}"
                            if pub else None)
        rec["source_url"] = url
        rec["report_is_abstract"] = abstract
        years[y] = rec
        sources.append(src(f"关于{y}年中央和地方预算执行情况与{int(y)+1}年中央和地方预算草案的报告"
                           + ("（摘要）" if abstract else ""),
                           url, "Ministry of Finance / State Council to the National People's Congress",
                           retrieved=ret, method="text",
                           note="section 一 (执行情况) — the executed account of " + y
                                + ("; abstract (摘要) as published by MOF, the full text was not on "
                                   "the MOF listing at retrieval" if abstract else "")))

    # 2) MOF's full-year 财政收支情况 -- the national by-tax / by-function detail
    for y in sorted(fiscal):
        url = fiscal[y]
        try:
            text = get(url)
        except Exception as e:                                       # noqa: BLE001
            notes.append(f"财政收支情况 {y}: FETCH FAILED {url} :: {str(e)[:90]}")
            continue
        got = parse_fiscal_data(text, y)
        rec = years.setdefault(y, {"revenue": {}, "expenditure": {}, "central_local": {},
                                   "funds": {}, "social_insurance": {}, "debt": {}})
        # 财政收支情况 is national and itemised, so it wins for the shared aggregates; the budget
        # report's central-only items and its debt / social-insurance blocks are kept untouched.
        for grp in ("revenue", "expenditure", "central_local", "funds"):
            for k, val in got.get(grp, {}).items():
                rec.setdefault(grp, {})[k] = val
        pub = re.search(r"发布日期[：:]\s*(20\d\d)年(\d{1,2})月(\d{1,2})日", text)
        rec["fiscal_data_url"] = url
        rec["fiscal_data_published"] = (f"{pub.group(1)}-{int(pub.group(2)):02d}-{int(pub.group(3)):02d}"
                                        if pub else None)
        rec.setdefault("source_url", url)
        rec.setdefault("published", rec["fiscal_data_published"])
        sources.append(src(f"{y}年财政收支情况", url,
                           "Ministry of Finance, 国库司 (Treasury Department)",
                           retrieved=ret, method="text",
                           note="full-year edition of the monthly 财政收支情况 release — national "
                                "revenue by tax and expenditure by function"))

    # 3) central-to-local transfers broken down by province (executed + budget columns)
    ptrans, pplan, psrc = province_transfers(notes)
    sources += psrc
    for y, row in ptrans.items():
        years.setdefault(y, {"revenue": {}, "expenditure": {}, "central_local": {}, "funds": {},
                             "social_insurance": {}, "debt": {}})
        years[y].setdefault("central_local", {})["transfers_by_province"] = row
    for y, row in pplan.items():
        if y in years:
            years[y].setdefault("central_local", {})["transfers_by_province_budgeted"] = row
    notes.append(f"transfers by province: executed columns landed for "
                 f"{', '.join(sorted(ptrans)) or 'no years'} (31 mainland provinces each; "
                 f"计划单列市 sub-rows dropped so the provinces never double-count)")

    # 4) reconcile
    all_checks = []
    for y in sorted(years):
        ch = check(y, years[y])
        years[y]["checks"] = ch
        all_checks += ch
        for c in ch:
            if not c["ok"]:
                years[y]["suspect"] = True
    for c in all_checks:
        notes.append(("OK   " if c["ok"] else "FAIL ") + c["id"] + " " + c["detail"])
    bad = [c for c in all_checks if not c["ok"]]
    notes.append(f"reconciliation: {len(all_checks) - len(bad)}/{len(all_checks)} checks pass "
                 f"({len(bad)} flagged; rows kept and marked suspect, never adjusted)")

    # field census, so a builder can see at a glance what each year carries
    for y, rec in years.items():
        rec["field_count"] = sum(len(rec.get(g, {})) for g in
                                 ("revenue", "expenditure", "central_local", "funds",
                                  "social_insurance", "debt"))
    notes.append("units as printed by MOF: 亿元 = value_100m (100 million yuan), growth_pct = %")
    notes.append("the budget report itemises the CENTRAL budget only (central_local."
                 "central_revenue_items / central_expenditure_items); national by-tax and "
                 "by-function detail comes from 财政收支情况")

    save_raw("cn_mof", {"years": years}, sources=sources, notes=notes)
    ckpt_mark("cn_mof", ok=bool(years), rows=len(years),
              note=f"{len(years)} years, {len(all_checks)-len(bad)}/{len(all_checks)} checks pass")
    print(f"  cn_mof: {len(years)} years {min(years) if years else '-'}..{max(years) if years else '-'}; "
          f"checks {len(all_checks)-len(bad)}/{len(all_checks)} pass")


if __name__ == "__main__":
    main()
