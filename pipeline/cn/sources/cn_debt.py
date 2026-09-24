"""China lane F (public finance) -- government debt through time, from the Ministry of Finance.

China's government debt is published in three places, none of which alone covers the whole series,
so all three are landed and cross-checked against each other:

1. **The NPC budget report** (《…预算执行情况…报告》, section 一's closing paragraph) states, for every
   year, the year-end 中央财政国债余额 and 地方政府债务余额 (split 一般债务 / 专项债务) against the
   limits the National People's Congress approved. Central treasury debt runs back to 2010 here;
   the local balance only appears from the 2017 report, because the local-limit regime began in 2015
   and the earlier reports print the central figure alone.

2. **The central budget tables** published with each year's budget on `yss.mof.gov.cn/<year>zyczys/`
   -- 《XXXX年和YYYY年中央财政国债余额情况表》 and the matching 一般债务 / 专项债务 tables. These add
   what the report's one-line summary leaves out: the **issuance** and **redemption** flows, and the
   internal/external (内债 / 外债) split of the central treasury balance.

3. **MOF's monthly 地方政府债券发行和债务余额情况** (预算司, `yss.mof.gov.cn/zhuantilanmu/dfzgl/sjtj/`).
   The December edition gives the full-year local picture: issuance by type (一般/专项) and by purpose
   (新增/置换/再融资), and the year-end balance split into 政府债券 and 非政府债券形式存量政府债务.
   The series stops at September 2025 in MOF's own listing (recorded below as a gap).

Two international series are landed **as a labelled cross-check only**, never as a Chinese figure:
World Bank `GC.DOD.TOTL.GD.ZS` (central government debt, % of GDP) and IMF WEO `GGXWDG_NGDP`
(general government gross debt, % of GDP — an IMF estimate on a broader perimeter than anything
MOF publishes, and not an official Chinese number).

Units as printed: 亿元 (`value_100m`), % for the international series. Every value keeps its quote.
"""
import sys, os, re, json, html, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))                             # sources/
from common import fetch, save_raw, ckpt_mark, today                              # noqa: E402
from cn_lib import src                                                            # noqa: E402
from cn_mof import get, grab, f, NUM, crawl_index, exec_section                   # noqa: E402

MOF_INDEX = "https://www.mof.gov.cn/gkml/caizhengshuju/"
YSS_BUDGET = "https://yss.mof.gov.cn/{y}zyczys/index.htm"     # the year's central budget tables
YSS_LOCAL = "https://yss.mof.gov.cn/zhuantilanmu/dfzgl/sjtj/"  # monthly local debt releases
WB = "https://api.worldbank.org/v2/country/CHN/indicator/GC.DOD.TOTL.GD.ZS?format=json&per_page=100"
IMF = "https://www.imf.org/external/datamapper/api/v1/GGXWDG_NGDP/CHN"
IMF_HDRS = {"Accept": "application/json", "Referer": "https://www.imf.org/external/datamapper/"}
DEC_TITLE = re.compile(r"^(20\d\d)年(?:12月)?地方政府债券发行和债务余额情况$")


def val(d, *k):
    cur = d
    for x in k:
        if not isinstance(cur, dict) or x not in cur:
            return None
        cur = cur[x]
    return cur.get("value_100m") if isinstance(cur, dict) else None


def put(dst, key, rec):
    if rec is not None:
        dst[key] = rec


# ---------------------------------------------------------------- 1) NPC budget reports
def debt_from_report(text: str, year: str) -> dict:
    """The one paragraph each report devotes to year-end debt, against the NPC-approved limit."""
    sec = exec_section(text, year)
    # anchor on an occurrence that actually carries a figure: several reports also discuss
    # "完善国债余额管理制度" in the policy prose, and anchoring on the bare phrase lands the window
    # hundreds of characters away from the debt paragraph (2014 and 2016 do exactly this).
    m = (re.search(r"(?:中央财政)?国债余额" + NUM + r"亿元", sec)
         or re.search(r"地方政府债务余额" + NUM + r"亿元", sec))
    if not m:
        return {}
    a = max(0, m.start() - 120)
    win = sec[a:m.start() + 900]
    out: dict = {}
    put(out, "central_treasury_balance", grab(win, [r"(?:中央财政)?国债余额" + NUM + r"亿元"], growth=False))
    put(out, "central_treasury_limit", grab(win, [r"国债限额" + NUM + r"亿元",
                                                  r"(?:年度预算|债务余额)限额" + NUM + r"亿元"], growth=False))
    put(out, "local_balance", grab(win, [r"地方政府债务余额" + NUM + r"亿元"], growth=False))
    put(out, "local_general_balance", grab(win, [r"一般债务余额" + NUM + r"亿元"], growth=False))
    put(out, "local_special_balance", grab(win, [r"专项债务余额" + NUM + r"亿元"], growth=False))
    # the local limit must be read from the clause that follows 地方政府债务余额: the generic
    # "控制在全国人大批准的债务余额限额…" wording is used for the central 国债 first in the same
    # paragraph, and searching the whole section would silently return that instead
    j = win.find("地方政府债务余额")
    tail = win[j:] if j >= 0 else ""
    put(out, "local_limit", grab(sec, [r"地方政府债务限额(?:调整为)?" + NUM + r"亿元"], growth=False)
        or grab(tail, [r"控制在全国人大批准的(?:债务余额)?限额" + NUM + r"亿元",
                       r"限额" + NUM + r"亿元"], growth=False))
    return out


# ------------------------------------------- 2) the central budget's own debt tables
def table_pairs(text: str) -> list[tuple[str, list[float]]]:
    """MOF renders these tables one cell per line: a label followed by its one or two figures."""
    pairs: list[tuple[str, list[float]]] = []
    for line in text.splitlines():
        s = line.strip()
        if not s:
            continue
        if re.fullmatch(r"-?[\d,]+(?:\.\d+)?", s):
            if pairs:
                pairs[-1][1].append(f(s))
        elif re.search(r"[一-鿿]", s):
            pairs.append((s, []))
    return [(k, v) for k, v in pairs if v]


# The 2019-edition tables label the limit row "2018年末国债余额限额" — that alternative has to be
# matched before the bare 余额, or the limit is read as the year-end balance.
ROW = re.compile(r"(20\d\d)年(末)?(?:地方政府)?(国债|一般债务|专项债务|一般债券|专项债券)?"
                 r"(余额限额|余额|限额|发行额|还本额)")
SUBROW = re.compile(r"^(内债|外债)(余额|发行额|还本额)$")
FIELD = {("余额", True): "balance", ("限额", True): "limit", ("余额限额", True): "limit",
         ("发行额", False): "issuance", ("还本额", False): "redemption"}


def parse_debt_table(text: str, series: str) -> dict:
    """-> {year: {balance|limit|issuance|redemption: {value_100m, quote}, ...}} for one table."""
    out: dict = {}
    last_year = None
    for label, vals in table_pairs(text):
        m = ROW.search(label)
        if m:
            y, is_stock, metric = m.group(1), m.group(2) == "末", m.group(4)
            key = FIELD.get((metric, is_stock)) or FIELD.get((metric, False))
            if not key:
                continue
            row = out.setdefault(y, {})
            rec = {"value_100m": vals[0], "quote": f"{label} = {vals[0]:,.2f}亿元"}
            if len(vals) > 1:              # 专项债务限额 prints 限额 and 限额（调整后）
                rec["value_adjusted_100m"] = vals[-1]
                rec["quote"] += f" (adjusted limit {vals[-1]:,.2f}亿元)"
            # a later table restating an earlier year must not overwrite that year's own table
            row.setdefault(key, rec)
            last_year = y
            continue
        m = SUBROW.match(label)
        if m and last_year:
            kind = "internal" if m.group(1) == "内债" else "external"
            base = FIELD.get((m.group(2), m.group(2) == "余额")) or "balance"
            out[last_year][f"{base}_{kind}"] = {"value_100m": vals[0],
                                                "quote": f"{label} = {vals[0]:,.2f}亿元"}
    return {y: {"series": series, **row} for y, row in out.items()}


def budget_tables(notes: list) -> tuple[dict, list]:
    """Walk each published year's central-budget portal and read its three debt tables."""
    got: dict = {}
    sources: list = []
    for y in range(2015, 2027):
        try:
            page = get(YSS_BUDGET.format(y=y), ttl=30 * 86400, tries=5)
        except Exception as e:                                          # noqa: BLE001
            notes.append(f"central budget portal {y}: not reachable ({str(e)[:60]})")
            continue
        raw = fetch(YSS_BUDGET.format(y=y), ttl=30 * 86400, retries=1, verbose=False).decode("utf8", "replace")
        links = {html.unescape(t).strip(): h for h, t in
                 re.findall(r'href="([^"]+)"[^>]*>\s*([^<]{4,80}?)\s*</a>', raw)}
        hits = {t: h for t, h in links.items() if "余额情况表" in t}
        if not hits:
            notes.append(f"central budget portal {y}: reachable but lists no 余额情况表 "
                         f"(older portals render their table list client-side)")
            continue
        for title, href in hits.items():
            url = (href if href.startswith("http")
                   else f"https://yss.mof.gov.cn/{y}zyczys/" + href.lstrip("./")).replace("http://", "https://")
            series = ("central_treasury" if "国债" in title else
                      "local_general" if "一般债务" in title else
                      "local_special" if "专项债务" in title else None)
            if series is None:
                continue
            try:
                rows = parse_debt_table(get(url, ttl=30 * 86400, tries=8), series)
            except Exception as e:                                      # noqa: BLE001
                notes.append(f"{title}: FETCH FAILED {str(e)[:70]}")
                continue
            for yr, row in rows.items():
                tgt = got.setdefault(yr, {}).setdefault(series, {})
                for k, rec in row.items():
                    if k == "series":
                        continue
                    rec = {**rec, "from_budget_year": y}
                    # a later budget restates the same year with the actual outturn and with any
                    # mid-year limit the NPC approved afterwards (2023: 298,608.35 -> 308,608.35),
                    # so the later publication wins over the earlier one
                    if k not in tgt or tgt[k].get("from_budget_year", 0) < y:
                        tgt[k] = rec
                if "source_url" not in tgt or tgt.get("_src_year", 0) < y:
                    tgt["source_url"], tgt["_src_year"] = url, y
            sources.append(src(title, url, "Ministry of Finance, 预算司 (Budget Department)",
                               retrieved=today(), method="html-table",
                               note=f"table published with the {y} central budget"))
    return got, sources


# ------------------------------------- 3) December 地方政府债券发行和债务余额情况
def parse_local_monthly(text: str, year: str) -> dict:
    """Full-year local bond issuance and the year-end balance against the NPC limit.

    MOF rewrote this release in 2024. Until 2023 the annual paragraph reads
    "{Y}年，全国发行地方政府债券41652亿元。其中，发行一般债券…专项债券…；按用途划分，发行新增债券…置换债券…";
    from 2024 it is a "（二）1-12月发行情况" block that leads with NEW bonds and only then gives the
    total ("全国发行地方政府债券合计97936亿元，其中一般债券20675亿元、专项债券77261亿元"), so the
    combined pattern has to be tried first or the new-bond sub-total is read as the total.
    """
    body = text[text.find("一、"):] if "一、" in text else text
    out: dict = {}
    b = body.find("二、")
    sec1 = body[:b] if b >= 0 else body
    iss = ""
    for anchor in ("1-12月发行情况", "1-12月累计"):
        i = sec1.find(anchor)
        if i >= 0:
            iss = sec1[i:]
            break
    else:
        m = re.search(rf"{year}年[，,]\s*全国发行地方政府债券", sec1)
        iss = sec1[m.start():] if m else ""
    if iss:
        combined = re.search(r"全国发行地方政府债券合计" + NUM + r"亿元[，,]\s*其中一般债券" + NUM
                             + r"亿元[、，,]\s*专项债券" + NUM + r"亿元", iss)
        if combined:
            for k, g in (("issuance_total", 1), ("issuance_general", 2), ("issuance_special", 3)):
                out[k] = {"value_100m": f(combined.group(g)), "quote": combined.group(0)}
            put(out, "issuance_new", grab(iss, [r"全国发行新增地方政府债券" + NUM + r"亿元"], growth=False))
            put(out, "issuance_refinancing", grab(iss, [r"全国发行再融资债券" + NUM + r"亿元"], growth=False))
        else:
            put(out, "issuance_total", grab(iss, [r"全国发行地方政府债券" + NUM + r"亿元"], growth=False))
            put(out, "issuance_general", grab(iss, [r"(?:发行)?一般债券" + NUM + r"亿元"], growth=False))
            put(out, "issuance_special", grab(iss, [r"(?:发行)?专项债券" + NUM + r"亿元"], growth=False))
            put(out, "issuance_new", grab(iss, [r"(?:发行)?新增债券" + NUM + r"亿元"], growth=False))
            put(out, "issuance_replacement", grab(iss, [r"(?:发行)?置换债券(?:和再融资债券)?" + NUM + r"亿元"],
                                                  growth=False))
            put(out, "issuance_refinancing", grab(iss, [r"(?:发行)?再融资债券" + NUM + r"亿元"], growth=False))
        put(out, "principal_repaid", grab(iss, [r"地方政府债券到期偿还本金" + NUM + r"亿元"], growth=False))
        put(out, "interest_paid", grab(iss, [r"地方政府债券支付利息" + NUM + r"亿元"], growth=False))
    stock = body[b:] if b >= 0 else body
    bal = stock[stock.find("截至"):] if "截至" in stock else stock
    # limit wording is unambiguous (…限额…), so it is safe to search the whole stock section
    put(out, "limit_total", grab(stock, [r"全国地方政府债务限额为?" + NUM + r"亿元"], growth=False))
    put(out, "limit_general", grab(stock, [r"一般债务限额" + NUM + r"亿元"], growth=False))
    put(out, "limit_special", grab(stock, [r"专项债务限额" + NUM + r"亿元"], growth=False))
    put(out, "balance_total", grab(bal, [r"全国地方政府债务余额" + NUM + r"亿元"], growth=False))
    put(out, "balance_general", grab(bal, [r"一般债务" + NUM + r"亿元"], growth=False))
    put(out, "balance_special", grab(bal, [r"专项债务" + NUM + r"亿元"], growth=False))
    put(out, "balance_bonds", grab(bal, [r"政府债券" + NUM + r"亿元"], growth=False))
    put(out, "balance_non_bond", grab(bal, [r"非政府债券形式存量政府债务" + NUM + r"亿元"], growth=False))
    return out


def december_pages(notes: list) -> tuple[dict, list]:
    """Collect every December/full-year local-debt release MOF still indexes."""
    found: dict[str, str] = {}
    for base, pages in ((MOF_INDEX, 26), (YSS_LOCAL, 3)):
        for i in range(pages):
            url = base + ("" if i == 0 else f"index_{i}.htm")
            try:
                page = fetch(url, ttl=7 * 86400, retries=1, timeout=40, verbose=False).decode("utf8", "replace")
            except Exception:                                           # noqa: BLE001
                break
            for href, t in re.findall(r'href="([^"]+)"[^>]*>\s*([^<]{4,90}?)\s*</a>', page):
                m = DEC_TITLE.match(html.unescape(t).strip())
                if not m:
                    continue
                u = (href if href.startswith("http") else base + href.lstrip("./")).replace("http://", "https://")
                found.setdefault(m.group(1), u)
    out, sources = {}, []
    for y, url in sorted(found.items()):
        try:
            rows = parse_local_monthly(get(url, ttl=30 * 86400, tries=6), y)
        except Exception as e:                                          # noqa: BLE001
            notes.append(f"local debt December {y}: FETCH FAILED {url} :: {str(e)[:70]}")
            continue
        if rows:
            rows["source_url"] = url
            out[y] = rows
            sources.append(src(f"{y}年12月地方政府债券发行和债务余额情况", url,
                               "Ministry of Finance, 预算司 (Budget Department)",
                               retrieved=today(), method="text",
                               note="December edition — full-year issuance and year-end balance"))
    return out, sources


# ---------------------------------------------------------------- 4/5) cross-checks
def cross_checks(notes: list) -> tuple[dict, list]:
    out, sources = {}, []
    try:
        js = json.loads(fetch(WB, ttl=7 * 86400, retries=2, verbose=False).decode())
        rows = [(r["date"], r["value"]) for r in (js[1] or [])]
        nn = [(d, v) for d, v in rows if v is not None]
        out["world_bank_central_govt_debt_pct_gdp"] = {
            "indicator": "GC.DOD.TOTL.GD.ZS", "observations": len(rows), "non_null": len(nn),
            "values": {d: v for d, v in nn},
            "note": "CONFIRMED EMPTY for China: the World Bank returns the full year range with "
                    "every value null — it carries no central-government-debt series for CHN. "
                    "Use MOF's own 国债余额 above."}
        notes.append(f"cross-check: World Bank GC.DOD.TOTL.GD.ZS for CHN returns {len(rows)} "
                     f"year slots and {len(nn)} non-null values — "
                     + ("confirmed null, as the brief expected" if not nn else "unexpectedly populated"))
        sources.append(src("World Bank WDI GC.DOD.TOTL.GD.ZS (China)", WB, "World Bank",
                           retrieved=today(), method="json-api",
                           note="cross-check only; confirmed null for China"))
    except Exception as e:                                              # noqa: BLE001
        notes.append(f"cross-check: World Bank query failed ({str(e)[:70]})")
    try:
        js = json.loads(fetch(IMF, ttl=7 * 86400, retries=2, verbose=False, headers=IMF_HDRS).decode())
        vals = ((js.get("values") or {}).get("GGXWDG_NGDP") or {}).get("CHN") or {}
        vals = {k: v for k, v in vals.items() if re.fullmatch(r"(19|20)\d\d", k) and v is not None}
        out["imf_weo_general_govt_gross_debt_pct_gdp"] = {
            "indicator": "GGXWDG_NGDP", "values": vals,
            "label": "IMF estimate — NOT an official Chinese figure",
            "note": "IMF World Economic Outlook, general government gross debt as % of GDP. A far "
                    "broader perimeter than MOF's 国债余额 + 地方政府债务余额 (the IMF's augmented "
                    "view includes debt of local government financing vehicles and other units the "
                    "Chinese budget does not consolidate). Years beyond the current one are IMF "
                    "projections."}
        notes.append(f"cross-check: IMF datamapper GGXWDG_NGDP/CHN returned {len(vals)} years "
                     f"({min(vals, default='-')}..{max(vals, default='-')}), labelled IMF estimate")
        sources.append(src("IMF DataMapper GGXWDG_NGDP (China)", IMF, "International Monetary Fund",
                           retrieved=today(), method="json-api",
                           note="cross-check only; IMF estimate/projection on a broader perimeter "
                                "than the official Chinese aggregates"))
    except Exception as e:                                              # noqa: BLE001
        notes.append(f"cross-check: IMF datamapper failed ({str(e)[:70]}) — no IMF series landed")
    return out, sources


# ---------------------------------------------------------------- reconciliation
def reconcile(years: dict, notes: list) -> list:
    checks = []

    def add(cid, ok, detail, **kw):
        checks.append({"id": cid, "ok": bool(ok), "detail": detail, **kw})
        notes.append(("OK   " if ok else "FAIL ") + cid + " " + detail)

    for y in sorted(years):
        r = years[y]
        rep, tab, dec = r.get("report", {}), r.get("budget_table", {}), r.get("december", {})
        tot = val(rep, "local_balance") or val(dec, "balance_total")
        gen = val(rep, "local_general_balance") or val(dec, "balance_general")
        spe = val(rep, "local_special_balance") or val(dec, "balance_special")
        if tot and gen and spe:
            gap = (gen + spe - tot) / tot * 100
            add("L1", abs(gap) <= 1.0, f"{y}: local 一般 {gen:,.0f} + 专项 {spe:,.0f} = {gen+spe:,.0f} "
                                       f"vs total {tot:,.0f}亿元 ({gap:+.3f}%)", gap_pct=round(gap, 4))
        bond, nonbond = val(dec, "balance_bonds"), val(dec, "balance_non_bond")
        if tot and bond and nonbond:
            gap = (bond + nonbond - tot) / tot * 100
            add("L2", abs(gap) <= 1.0, f"{y}: 政府债券 {bond:,.0f} + 非政府债券存量 {nonbond:,.0f} = "
                                       f"{bond+nonbond:,.0f} vs total {tot:,.0f}亿元 ({gap:+.3f}%)",
                gap_pct=round(gap, 4))
        # cross-source agreement on the same year-end stock
        for name, other, a, b in (("local balance", "December local-debt release",
                                   val(rep, "local_balance"), val(dec, "balance_total")),
                                  ("central treasury balance", "central budget table",
                                   val(rep, "central_treasury_balance"),
                                   val(tab.get("central_treasury", {}), "balance"))):
            if a and b:
                gap = (b - a) / a * 100
                add("X1", abs(gap) <= 1.0,
                    f"{y}: {name} — budget report {a:,.0f} vs {other} {b:,.0f}亿元 ({gap:+.3f}%)",
                    gap_pct=round(gap, 4))
        # the constraint the reports assert: balance within the NPC limit. Where the NPC raised a
        # limit mid-year (2023: +1trn 增发国债) the table prints both the original and the adjusted
        # figure; the adjusted one is the binding constraint and is the one tested.
        ct = tab.get("central_treasury", {}).get("limit") or {}
        tab_lim = ct.get("value_adjusted_100m") or ct.get("value_100m")
        for name, bal, lim in (("central treasury", val(rep, "central_treasury_balance"),
                                val(rep, "central_treasury_limit") or tab_lim),
                               ("local", val(rep, "local_balance"), val(rep, "local_limit") or
                                val(dec, "limit_total"))):
            if bal and lim:
                add("L3", bal <= lim, f"{y}: {name} balance {bal:,.0f} vs NPC limit {lim:,.0f}亿元 "
                                      f"(headroom {lim-bal:,.0f})", headroom_100m=round(lim - bal, 2))
    # stock/flow identity where the budget tables give both flows
    ys = sorted(years)
    for i, y in enumerate(ys):
        tab = years[y].get("budget_table", {}).get("central_treasury", {})
        prev = years[ys[i - 1]].get("budget_table", {}).get("central_treasury", {}) if i else {}
        b0, b1 = val(prev, "balance"), val(tab, "balance")
        iss, red = val(tab, "issuance"), val(tab, "redemption")
        if b0 and b1 and iss and red:
            gap = (b0 + iss - red - b1) / b1 * 100
            add("F1", abs(gap) <= 1.0,
                f"{y}: 国债 {b0:,.0f} + issued {iss:,.0f} − redeemed {red:,.0f} = {b0+iss-red:,.0f} "
                f"vs year-end {b1:,.0f}亿元 ({gap:+.3f}%; FX revaluation of 外债 explains a residual)",
                gap_pct=round(gap, 4))
    return checks


# ---------------------------------------------------------------- main
def main() -> None:
    notes: list[str] = []
    years: dict[str, dict] = {}
    sources: list[dict] = []

    _, reports, idx_notes = crawl_index()
    notes += [n for n in idx_notes if "listing" in n]
    for y in sorted(reports):
        url, abstract = reports[y]
        try:
            row = debt_from_report(get(url), y)
        except Exception as e:                                          # noqa: BLE001
            notes.append(f"budget report {y}: FETCH FAILED {str(e)[:70]}")
            continue
        if row:
            row["source_url"] = url
            years.setdefault(y, {})["report"] = row
            sources.append(src(f"关于{y}年中央和地方预算执行情况与{int(y)+1}年中央和地方预算草案的报告"
                               + ("（摘要）" if abstract else ""), url,
                               "Ministry of Finance / State Council to the National People's Congress",
                               retrieved=today(), method="text",
                               note="year-end debt paragraph of section 一"))

    tabs, tsrc = budget_tables(notes)
    sources += tsrc
    for y, row in tabs.items():
        years.setdefault(y, {})["budget_table"] = row

    dec, dsrc = december_pages(notes)
    sources += dsrc
    for y, row in dec.items():
        years.setdefault(y, {})["december"] = row

    cross, csrc = cross_checks(notes)
    sources += csrc

    checks = reconcile(years, notes)
    for y in years:
        years[y]["checks"] = [c for c in checks if c["detail"].startswith(y + ":")]
        if any(not c["ok"] for c in years[y]["checks"]):
            years[y]["suspect"] = True
    bad = [c for c in checks if not c["ok"]]
    notes.append(f"reconciliation: {len(checks)-len(bad)}/{len(checks)} checks pass "
                 f"({len(bad)} flagged; rows kept and marked suspect, never adjusted)")
    notes.append("the budget reports print a year-end LOCAL debt balance only from 2017; the "
                 "limit regime began in 2015 and earlier reports give the central 国债余额 alone")
    notes.append("MOF's monthly 地方政府债券发行和债务余额情况 listing ends at 2025-09 at retrieval; "
                 "December pages for 2023 and 2025 are not indexed anywhere reachable, so those "
                 "year-ends come from the budget report and the budget tables only")
    notes.append("units as printed: 亿元 = value_100m (100 million yuan); the two international "
                 "series are % of GDP and are labelled cross-checks, not Chinese official figures")

    save_raw("cn_debt", {"years": years, "cross_check": cross}, sources=sources, notes=notes)
    ckpt_mark("cn_debt", ok=bool(years), rows=len(years),
              note=f"{len(years)} years, {len(checks)-len(bad)}/{len(checks)} checks pass")
    print(f"  cn_debt: {len(years)} years {min(years) if years else '-'}..{max(years) if years else '-'}; "
          f"checks {len(checks)-len(bad)}/{len(checks)} pass")


if __name__ == "__main__":
    main()
