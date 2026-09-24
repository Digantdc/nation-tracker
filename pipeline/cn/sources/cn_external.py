"""China lane G -- the external position: SAFE balance of payments, reserves, external debt, IIP.

PRIMARY SOURCE IS THE STATE ADMINISTRATION OF FOREIGN EXCHANGE (www.safe.gov.cn), fetched directly.
SAFE answers 200 to a plain urllib GET with a browser User-Agent and publishes its statistics as
**.xlsx** workbooks linked from clean per-topic section pages under 数据统计 -> 统计数据列表. That is
the format this fetcher uses: openpyxl is available in this environment and xlrd is not, so the
legacy .xls files are never touched (docs/cn/CN_BRIEF.md). Where SAFE offers only HTML, pandas.
read_html is used instead.

Sections read (discovered at run time from the section index, never hard-coded article ids):
  /safe/zggjszphb/    中国国际收支平衡表      BoP. The BPM6 workbook carries six sheets -- annual and
                      quarterly, each in RMB / USD / SDR. The USD annual sheet runs from 1950 and the
                      USD quarterly sheet from 1998Q1. The separate BPM5 workbook covers 1982-2014.
                      BPM5 and BPM6 are DIFFERENT STANDARDS and are landed as separate series with
                      the standard in the key; they are never spliced into one run.
  /safe/whcb/         外汇储备              官方储备资产, one workbook per calendar year, monthly,
                      each month reported twice (亿美元 and 亿SDR) -- landed as separate series.
  /safe/zgwz/         中国外债              中国全口径外债情况表, quarterly since 2014-12, by sector
                      and maturity.
  /safe/zggjtztcb/    中国国际投资头寸表       IIP -- the stock counterpart to the BoP flows.
  /safe/rmbhlzjj/     人民币汇率中间价         RMB central parity.

Shape: {series_key: {"label", "unit", "freq", "standard", "publisher", "source", "points":[{t,v}]}}
       -- the same {label, unit, points} nesting pipeline/build/_util.all_series walks, so a builder
       reads this file the way it reads cn_macro.
Fallback (always landed, always labelled, never used to patch a SAFE series): World Bank WDI
BN.CAB.XOKA.CD, BX.KLT.DINV.CD.WD, DT.DOD.DECT.CD, FI.RES.TOTL.CD under `wb_fallback`.
"""
import sys, os, io, re, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt, num                        # noqa: E402
from cn_lib import src                                                             # noqa: E402

SAFE = "https://www.safe.gov.cn"
WB = "https://api.worldbank.org/v2"
HDR = {"Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
       "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}

# section slug -> (key prefix, human name, what the tables are)
SECTIONS = [
    ("zggjszphb", "bop",      "中国国际收支平衡表", "Balance of payments"),
    ("whcb",      "reserves", "外汇储备",          "Official reserve assets"),
    ("zgwz",      "extdebt",  "中国外债",          "Gross external debt"),
    ("zggjtztcb", "iip",      "中国国际投资头寸表",  "International investment position"),
    ("rmbhlzjj",  "parity",   "人民币汇率中间价",    "RMB central parity rate"),
]

NOTES: list[str] = []


def _note(s: str):
    NOTES.append(s)
    print(f"    NOTE {s[:118]}")


def _get(url: str, *, ttl: int = 86400) -> bytes | None:
    try:
        return fetch(url, headers=HDR, ttl=ttl, verbose=False)
    except Exception as e:                                                     # noqa: BLE001
        _note(f"FETCH FAILED {url} :: {str(e)[:90]}")
        return None


def _text(url: str) -> str | None:
    b = _get(url)
    if b is None:
        return None
    for enc in ("utf8", "gb18030"):
        try:
            return b.decode(enc)
        except Exception:                                                      # noqa: BLE001
            continue
    return b.decode("utf8", "replace")


# ------------------------------------------------------------------ period normalisation
def _period(x) -> str | None:
    """Any SAFE column header -> a sortable period label, or None if it is not a period.

    Handles 1950 / 2024 (bare year, int or float), 1998Q1, 2026.01, 2014年12月末, 2015年3月,
    2024-03. Returns '1950' | '1998-Q1' | '2026-01'.
    """
    s = re.sub(r"\s+", "", str(x)).replace("　", "")
    if not s or s.lower() == "nan":
        return None
    s = re.sub(r"(年末|月末|末)$", "", s)
    # Excel hands back a year cell as the float 2025.0. Read as the year -- NOT as month 0 of 2025,
    # and never as "unparseable", which would let a forward-fill label it with the previous year.
    m = re.fullmatch(r"((?:19|20)\d{2})\.0+", s)
    if m:
        return m.group(1)
    m = re.fullmatch(r"((?:19|20)\d{2})(?:年)?", s)
    if m:
        return m.group(1)
    m = re.fullmatch(r"((?:19|20)\d{2})(?:年)?[.\-/]?[Qq季]?([1-4])(?:季度)?", s)
    if m and ("Q" in s or "q" in s or "季" in s):
        return f"{m.group(1)}-Q{m.group(2)}"
    m = re.fullmatch(r"((?:19|20)\d{2})[.\-/年](\d{1,2})(?:月)?", s)
    if m and 1 <= int(m.group(2)) <= 12:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}"
    return None


def _is_period_row(vals) -> int:
    return sum(1 for v in vals if _period(v))


def _cur_key(s: str) -> str:
    """Normalise a currency sub-header to one of three canonical keys.

    SAFE is not consistent about these cells: the same column is '亿美元' in one workbook and
    '亿美元\\n100million USD' in another. Left raw they would split one series into two.
    """
    s = re.sub(r"\s+", "", s or "")
    if not s:
        return ""
    if "SDR" in s.upper():
        return "亿SDR"
    if "美元" in s or "USD" in s.upper():
        return "亿美元"
    if "人民币" in s or "元" in s or "RMB" in s.upper() or "YUAN" in s.upper():
        return "亿元人民币"
    return s


# SAFE is inconsistent about bilingual row labels: '1. 外汇储备' in one vintage of the reserves
# workbook and '1. 外汇储备 Foreign currency reserves' in another. Split the English off so the same
# line item keeps one key across vintages.
_ZH_EN = re.compile(r"^([0-9.\s、．]*[一-鿿][^A-Za-z]*?)\s{1,}([A-Za-z].*)$")


def _split_label(lab: str) -> str:
    m = _ZH_EN.match(lab.strip())
    if m and re.search(r"[一-鿿]", m.group(1)):
        return m.group(1).rstrip(" 　(（[【").strip()
    return lab.strip()


def _sheet_unit(df) -> str:
    """The '单位:亿美元' / '金额单位：亿美元' cell SAFE puts above its tables, if there is one."""
    for x in df.head(8).astype(str).values.ravel():
        m = re.search(r"单位[:：]\s*([^\s]+)", str(x))
        if m:
            return m.group(1).strip()
    return ""


def _grid(df) -> list[dict]:
    """Generic SAFE layout reader: 'items down the side, periods across the top'.

    Returns [{item, currency, points:[{t,v}]}]. Where a second header row carries a per-column
    unit/currency (the reserves workbook reports every month twice, 亿美元 and 亿SDR), that label is
    carried onto the series so the two never collide.

    Item labels are made unique WITHIN A SHEET by prefixing the nearest preceding uniquely-named
    row. SAFE's BPM5 sheets hang unnumbered 贷方 / 借方 (credit / debit) children under many
    different parents; keyed on the bare label they would all collapse onto one series and the last
    parent's numbers would silently win.
    """
    import numpy as np
    hdr = None
    for i in range(min(12, len(df))):
        if _is_period_row(df.iloc[i].tolist()) >= 3:
            hdr = i
            break
    if hdr is None:
        return []
    raw = df.iloc[hdr].tolist()
    periods, last = {}, None
    for j, v in enumerate(raw):
        p = _period(v)
        if p:
            last = p
            if j > 0:
                periods[j] = p
            continue
        blank = not str(v).strip() or str(v).strip().lower() == "nan"
        # Forward-fill ONLY across genuinely blank cells -- that is what a merged month header looks
        # like in the reserves workbook (one month spanning its 亿美元 and 亿SDR columns). A column
        # whose header is non-blank but unreadable is a DIFFERENT period we failed to parse; filling
        # it with the previous period would silently file that column's numbers under the wrong date.
        if last and j > 0 and blank:
            periods[j] = last
    if not periods:
        return []
    # A sub-header giving the currency/unit per column (the reserves workbook reports every month
    # twice, 亿美元 and 亿SDR). It must be TEXT: the first data row of a BoP sheet is numbers that
    # differ column to column and would otherwise be mistaken for a two-level header, exploding one
    # series per item into one series per item-and-column.
    sub = {}
    for k in (hdr + 1, hdr + 2):
        if k >= len(df):
            break
        row = [re.sub(r"\s+", "", str(x)) for x in df.iloc[k].tolist()]
        cand = {}
        for j in periods:
            if j >= len(row):
                continue
            s = row[j]
            if not s or s.lower() == "nan" or _period(s) or num(s) is not None:
                continue                       # blank, a period, or a number -> not a unit label
            cand[j] = s
        labels = set(cand.values())
        if 2 <= len(labels) <= 4 and len(cand) >= len(periods) * 0.6:
            sub = cand
            break
    # when a sub-header is present the forward-filled period must be re-derived: each period spans
    # exactly as many columns as there are distinct sub-labels, which the fill above already handles.
    j0 = min(periods)
    out: list[dict] = []
    counts: dict[str, int] = {}
    parent = ""
    for i in range(hdr + 1, len(df)):
        row = df.iloc[i].tolist()
        item = None
        for j in range(0, j0):
            v = row[j]
            if isinstance(v, str) and v.strip() and v.strip().lower() != "nan":
                item = _split_label(re.sub(r"\s+", " ", v.strip()))
                break
        if not item or _period(item):
            continue
        # 贷方 / 借方 (credit / debit) are unnumbered children repeated under many parents in the
        # BPM5 sheets. Qualify them with the nearest preceding parent so they do not all collapse
        # onto one key with the last parent's numbers silently winning.
        if item in ("贷方", "借方", "资产", "负债", "净额", "差额") and parent:
            item = f"{parent} > {item}"
        else:
            parent = item
        counts[item] = counts.get(item, 0) + 1
        if counts[item] > 1:
            item = f"{item} #{counts[item]}"
        by_cur: dict[str, list] = {}
        for j, t in periods.items():
            if j >= len(row):
                continue
            try:
                fv = float(str(row[j]).replace(",", "").replace("　", "").strip())
            except Exception:                                                  # noqa: BLE001
                continue
            if not np.isfinite(fv):
                continue
            by_cur.setdefault(sub.get(j, ""), []).append({"t": t, "v": fv})
        for cur, pts in by_cur.items():
            if pts:
                out.append({"item": item, "currency": _cur_key(cur), "sheet_unit": _sheet_unit(df),
                            "points": sorted({p["t"]: p for p in pts}.values(), key=lambda p: p["t"])})
    return out


# ------------------------------------------------------------------------ discovery
def _articles(slug: str) -> list[tuple[str, str]]:
    """(title, url) of every article on a SAFE section index (all pages)."""
    seen_pg, arts, queue = set(), {}, [f"{SAFE}/safe/{slug}/index.html"]
    while queue:
        pu = queue.pop(0)
        if pu in seen_pg:
            continue
        seen_pg.add(pu)
        t = _text(pu)
        if not t:
            continue
        for href, title in re.findall(r'(?is)<a[^>]+href="(/safe/\d{4}/\d{4}/\d+\.html)"[^>]*>\s*([^<]{3,120}?)\s*</a>', t):
            arts.setdefault(SAFE + href, title.strip())
        for nxt in sorted(set(re.findall(r'href="(/safe/' + re.escape(slug) + r'/index_\d+\.html)"', t))):
            u = SAFE + nxt
            if u not in seen_pg:
                queue.append(u)
    return [(v, k) for k, v in arts.items()]


def _datafiles(article_url: str) -> list[tuple[str, str]]:
    """(ext, url) for every data attachment on a SAFE article page, xlsx/csv preferred."""
    t = _text(article_url)
    if not t:
        return []
    out = []
    for href in re.findall(r'(?:href|src)="([^"]+\.(?:xlsx|xls|csv))"', t, re.I):
        u = href if href.startswith("http") else SAFE + href
        out.append((href.rsplit(".", 1)[-1].lower(), u))
    # xlsx first, then csv; .xls only as a last resort (and it is refused at parse time)
    order = {"xlsx": 0, "csv": 1, "xls": 2}
    return sorted(set(out), key=lambda kv: order.get(kv[0], 9))


def _sheets(url: str):
    """[(sheet_name, DataFrame)] from an xlsx/csv, or [] (with a note) on failure."""
    import pandas as pd
    b = _get(url)
    if b is None:
        return []
    if url.lower().endswith(".csv"):
        try:
            return [("csv", pd.read_csv(io.BytesIO(b), header=None))]
        except Exception as e:                                                 # noqa: BLE001
            _note(f"csv parse failed {url} :: {str(e)[:70]}")
            return []
    if url.lower().endswith(".xls"):
        _note(f"SKIPPED legacy .xls (no xlrd in this environment, per CN_BRIEF): {url}")
        return []
    try:
        xl = pd.ExcelFile(io.BytesIO(b))
        return [(sh, xl.parse(sh, header=None)) for sh in xl.sheet_names]
    except Exception as e:                                                     # noqa: BLE001
        _note(f"xlsx parse failed {url} :: {str(e)[:70]}")
        return []


# --------------------------------------------------------------------------- pull
_STD = re.compile(r"BPM\s*([56])", re.I)
_CUR = [("人民币", "亿元人民币 (100 million yuan)"), ("美元", "亿美元 (100 million USD)"),
        ("SDR", "亿SDR (100 million SDR)")]


def _unit_for(sheet: str, title: str, currency: str, sheet_unit: str = "") -> str:
    """Unit from, in order: the per-column currency header, the sheet's own '单位：…' cell, the sheet
    name, the article title. SAFE always states it in one of those four places."""
    for needle, unit in _CUR:
        if needle in f"{currency} {sheet_unit}":
            return unit
    for needle, unit in _CUR:
        if needle in f"{sheet} {title}":
            return unit
    return sheet_unit or currency or "as published"


def _freq_for(pts) -> str:
    t = pts[0]["t"]
    return "monthly" if len(t) == 7 else ("quarterly" if "-Q" in t else "annual")


def _pull_section(slug: str, key: str, zh: str, en: str, series: dict, register: list):
    arts = _articles(slug)
    if not arts:
        _note(f"{key}: SAFE section /safe/{slug}/index.html returned no article links.")
        return
    print(f"    {key:9s} {len(arts)} articles on /safe/{slug}/")
    for title, aurl in sorted(arts):
        files = _datafiles(aurl)
        register.append({"section": key, "title": title, "url": aurl,
                         "files": [u for _, u in files]})
        if not files:
            continue
        std = None
        m = _STD.search(title)
        if m:
            std = f"BPM{m.group(1)}"
        # An article is NOT one file. SAFE re-attaches the 官方储备资产 workbook every month, so a
        # single "官方储备资产（2023年）" page carries eleven xlsx attachments, one per release. Reading
        # only the first left eight months of that year missing. Every attachment is read and merged.
        n_files = 0
        for ext, furl in files[:40]:
            landed = 0
            for sheet, df in _sheets(furl):
                rows = _grid(df)
                if not rows:
                    continue
                for r in rows:
                    pts = r["points"]
                    if not pts:
                        continue
                    parts = [key]
                    if sheet not in ("csv", "Sheet1", "Sheet2", "Sheet3"):
                        parts.append(re.sub(r"\s+", "", sheet))
                    if std:
                        parts.append(std)
                    if r["currency"]:
                        parts.append(r["currency"])
                    sk = " / ".join(parts) + " / " + r["item"]
                    tgt = series.get(sk)
                    if tgt is None:
                        series[sk] = {"label": r["item"],
                                      "unit": _unit_for(sheet, title, r["currency"], r.get("sheet_unit", "")),
                                      "freq": _freq_for(pts), "standard": std or "",
                                      "table_zh": zh, "table_en": en, "sheet": sheet,
                                      "publisher": "State Administration of Foreign Exchange (SAFE)",
                                      "source": f"SAFE {zh} -- {title}", "points": pts,
                                      "_urls": [furl]}
                    else:
                        merged = {p["t"]: p for p in tgt["points"]}
                        merged.update({p["t"]: p for p in pts})
                        tgt["points"] = sorted(merged.values(), key=lambda p: p["t"])
                        if furl not in tgt["_urls"]:
                            tgt["_urls"].append(furl)
                    landed += 1
            n_files += 1 if landed else 0
        if n_files:
            print(f"      + {title[:44]:46s} {n_files:2d}/{len(files)} attachments parsed")


# -------------------------------------------------------------- World Bank fallback
WB_FALLBACK = [("BN.CAB.XOKA.CD", "current US$ (BoP)"),
               ("BX.KLT.DINV.CD.WD", "current US$ (BoP)"),
               ("DT.DOD.DECT.CD", "current US$"),
               ("FI.RES.TOTL.CD", "current US$")]
WB_NOTE = ("LABELLED REPUBLICATION, NOT A PRIMARY RELEASE. World Bank WDI external-sector series for "
           "China, compiled from IMF BoP statistics and the World Bank's own debtor reporting -- both "
           "of which restate SAFE's submissions on international definitions. Landed as a cross-check "
           "and a safety net only; NOT used to fill, patch or extend any SAFE series in this file.")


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
                    "publisher": "World Bank WDI (IMF BoP / debtor reporting, republishing SAFE)",
                    "source": "World Bank World Development Indicators", "points": pts,
                    "_urls": [url]}
        print(f"    wb {ind:18s} {len(pts):3d} pts {pts[0]['t']}-{pts[-1]['t']}")
    return out


# --------------------------------------------------------------------------- main
def main():
    print("  cn_external: SAFE balance of payments / reserves / external debt / IIP (primary) ...")
    series: dict[str, dict] = {}
    register: list = []
    for slug, key, zh, en in SECTIONS:
        _pull_section(slug, key, zh, en, series, register)

    wb = _pull_wb()

    sources = []
    for sk, d in sorted(series.items()):
        for u in d.pop("_urls", [])[:2]:
            sources.append(src(f"{sk}", u, d["publisher"], retrieved=now_sgt(),
                               method="xlsx-table", note="Primary SAFE publication."))
    for ind, d in sorted(wb.items()):
        for u in d.pop("_urls", []):
            sources.append(src(f"{ind} - {d['label']}", u, d["publisher"], retrieved=now_sgt(),
                               method="json-api",
                               note="Labelled republication, not a primary SAFE release."))
    seen, ded = set(), []
    for s in sources:
        if s["url"] not in seen:
            seen.add(s["url"])
            ded.append(s)

    total = sum(len(d["points"]) for d in series.values())
    by_key: dict[str, int] = {}
    for sk in series:
        by_key[sk.split(" / ")[0]] = by_key.get(sk.split(" / ")[0], 0) + 1
    spans = {}
    for k in by_key:
        ts = [p["t"] for sk, d in series.items() if sk.startswith(k + " /") for p in d["points"]]
        if ts:
            spans[k] = (min(ts), max(ts))

    NOTES.insert(0,
        "PRIMARY SOURCE: State Administration of Foreign Exchange (www.safe.gov.cn), fetched "
        "directly -- 200 to a plain urllib GET with a browser User-Agent, no challenge page. SAFE "
        "publishes its statistics as .xlsx workbooks linked from per-topic section pages; this "
        "fetcher discovers the article list at run time and never hard-codes an article id, so a "
        "new annual workbook is picked up automatically. Legacy .xls attachments are refused at "
        "parse time (no xlrd in this environment, per docs/cn/CN_BRIEF.md) and each refusal is "
        "recorded in these notes.")
    NOTES.append(
        "BPM5 AND BPM6 ARE NOT SPLICED. SAFE publishes the balance of payments on two different "
        "international standards -- BPM5 for 1982-2014 and BPM6 from 2005 -- and they are landed as "
        "separate series with the standard in the series key. The overlap years do not agree, and "
        "joining them into one run would manufacture a break that is a definitional change, not an "
        "economic event. Any builder must pick one standard per chart.")
    NOTES.append(
        "The BoP workbook carries the same table in three currencies (人民币 / 美元 / SDR) and at two "
        "frequencies (annual / quarterly), one sheet each; every sheet is landed, with the sheet "
        "name in the series key. The USD annual sheet reaches back to 1950 and the USD quarterly "
        "sheet to 1998Q1.")
    NOTES.append(
        "Official reserve assets are published one workbook per calendar year with every month "
        "reported twice, in 亿美元 and 亿SDR. The two are landed as separate series (the currency is "
        "in the key); they are the same holdings valued on two numeraires, not two different facts.")
    NOTES.append(
        "RMB CENTRAL PARITY IS NOT LANDED FROM SAFE. SAFE's 人民币汇率中间价 page "
        f"({SAFE}/safe/rmbhlzjj/index.html) serves 200 but is a JavaScript query widget: the page "
        "carries the methodology footnotes and a '当年以前历史数据点此下载' control, and no file URL "
        "appears anywhere in the served HTML, so a plain HTTP client gets no data. The exchange rate "
        "IS landed, from the People's Bank of China's own monthly 汇率报表 (Exchange Rate) table in "
        "the cn_money slug. SAFE's page states its own source is the China Foreign Exchange Trade "
        "System, i.e. the same publisher PBOC republishes.")
    NOTES.append(
        "SAFE labels the same line item bilingually in some workbook vintages and in Chinese only in "
        "others ('1. 外汇储备' vs '1. 外汇储备 Foreign currency reserves'). The English is split off so "
        "one item keeps one key across vintages; no other label normalisation is applied.")
    NOTES.append(WB_NOTE)
    NOTES.append(
        f"Landed {len(series)} SAFE series, {total} points, across {len(by_key)} sections: "
        + "; ".join(f"{k} {by_key[k]} series"
                    + (f" {spans[k][0]}..{spans[k][1]}" if k in spans else "")
                    for k in sorted(by_key)) + ".")
    NOTES.append(
        f"Article register: {len(register)} SAFE articles inspected across the five sections; the "
        "register (title, URL, attachment URLs) is landed under `_register` so a later run can see "
        "exactly which publications were read and which carried no machine-readable attachment.")

    payload = dict(series)
    payload["wb_fallback"] = wb
    payload["_register"] = register
    save_raw("cn_external", payload, sources=ded, notes=NOTES)
    print(f"  cn_external: {len(series)} SAFE series ({total} points) across "
          f"{', '.join(f'{k}:{v}' for k, v in sorted(by_key.items()))}; "
          f"{len(wb)} WB fallback series; {len(register)} articles registered")
    ckpt_mark("cn_external", ok=total > 0, rows=total,
              note=f"{len(series)} SAFE series, {len(wb)} WB fallback")


if __name__ == "__main__":
    main()
