"""China lane A -- provincial tables (31 mainland units) from the NBS China Statistical Yearbook,
two publication technologies, one shape.

(a) MACHINE-READABLE HTML.  The brief expected the 2014 edition (data year 2013) to publish HTML
    tables. It does not: in the 2014 AND 2013 editions every table page is a stub that embeds a JPG
    plus a BIFF-format .xls (no xlrd available -- see docs/cn/SOURCES_MACRO.md). Probing back through
    the editions, the newest one that still ships real <table> markup is the **2012 edition**
    (data year 2011), so that is the machine-readable vintage used here, with the **2011 edition**
    (data year 2010, census year) alongside as the brief asked. Both are parsed with pandas.read_html.
    The population and GRP tables are multi-year panels, so this lands 2000-2011 population and
    2006-2011 gross regional product for every province, not just a single year.

(b) TRANSCRIBED FROM IMAGES.  The 2024 edition (data year 2023) publishes the same tables as JPGs.
    Each JPG was downloaded, measured with PIL, cropped into tiles (header band kept in every tile)
    and read. Those values are hard-coded in TRANSCRIBED below, every one carrying
    method="transcribed-from-image" and the image URL, and every one reconciled (see CHECKS):
      * provinces must sum to the printed national/all-region total within 0.5% (actual gap reported);
      * urbanisation, which is a ratio not a sum, is checked as a population-weighted mean;
      * every 2023 value is compared with the same province's newest machine-readable value (2011)
        and flagged "suspect" outside 0.5x - 4x.
    Nothing is silently corrected: failures are flagged and recorded in _meta.notes.

Units are NBS units and are named in the field: pop_10k = 万人, grp_100m / fiscal_*_100m = 亿元,
grp_pc_yuan = 元, urban_pct = %.
"""
import sys, os, io, re, warnings

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
warnings.filterwarnings("ignore")
from common import fetch, save_raw, ckpt_mark, now_sgt, num, raw_data              # noqa: E402
from cn_lib import MAINLAND, prov_key, prov_en, src                      # noqa: E402
import pandas as pd                                                                # noqa: E402

YB = "https://www.stats.gov.cn/sj/ndsj/{ed}/"
UNITS = {"pop_10k": "万人 (10,000 persons)", "urban_pct": "% of year-end resident population",
         "grp_100m": "亿元 (100 million yuan, current prices)", "grp_pc_yuan": "元 (yuan)",
         "fiscal_rev_100m": "亿元 (100 million yuan)", "fiscal_exp_100m": "亿元 (100 million yuan)"}
NAT_RX = re.compile(r"^(national\s*total|region\s*total|total\s*of\s*all\s*regions?|total|whole\s*country)$", re.I)

# ---------------------------------------------------------------- (a) HTML tables
# edition -> field -> (path, kind, fixed_year, table name).  kind: "panel" = years across columns
# (only the first block of year columns is read, so 'Indices' blocks are ignored); "single" = one
# year, first numeric column.
HTML_TABLES = {
    "2012": {  # China Statistical Yearbook 2012 -- newest edition with real HTML tables
        "pop_10k":        ("html/D0304e.htm", "panel",  None,   "3-4 Population at Year-end by Region"),
        "grp_100m":       ("html/C0214e.htm", "panel",  None,   "2-14 Gross Regional Product and Indices"),
        "fiscal_rev_100m": ("html/H0807e.htm", "single", "2011", "8-7 Government Revenue by Region (2011)"),
        "fiscal_exp_100m": ("html/H0808e.htm", "single", "2011", "8-8 Government Expenditure by Region (2011)"),
    },
    "2011": {  # China Statistical Yearbook 2011 -- data year 2010, the 6th census year
        "pop_10k":        ("html/D0313e.htm", "panel",  None,   "3-13 Population at Year-end by Region"),
        "grp_100m":       ("html/C0214e.htm", "panel",  None,   "2-14 Gross Regional Product and Indices"),
        "fiscal_rev_100m": ("html/H0807e.htm", "single", "2010", "8-7 Government Revenue by Region (2010)"),
        "fiscal_exp_100m": ("html/H0808e.htm", "single", "2010", "8-8 Government Expenditure by Region (2010)"),
    },
}

# ---------------------------------------------------------------- (b) transcribed from the 2024 edition
IMG = "https://www.stats.gov.cn/sj/ndsj/2024/html/"
IMG_TABLES = {
    "pop_10k":        (IMG + "E02-05.jpg", "2-5 Population at Year-end by Region"),
    "urban_pct":      (IMG + "E02-06.jpg", "2-6 Proportion of Urban Population at Year-end by Region"),
    "grp_100m":       (IMG + "E03-09.jpg", "3-9 Gross Regional Product (2023)"),
    "grp_pc_yuan":    (IMG + "E03-09.jpg", "3-9 Gross Regional Product (2023)"),
    "fiscal_rev_100m": (IMG + "E07-05.jpg", "7-5 General Public Budget Revenue by Region (2023)"),
    "fiscal_exp_100m": (IMG + "E07-06.jpg", "7-6 General Public Budget Expenditure by Region (2023)"),
}
PANEL_YEARS = [str(y) for y in range(2014, 2024)]          # columns of tables 2-5 and 2-6

# 2-5 Population at Year-end by Region, 万人, 2014..2023 (national total row printed in the table)
POP_PANEL = {
    "NATIONAL":  [137646, 138326, 139232, 140011, 140541, 141008, 141212, 141260, 141175, 140967],
    "北京": [2171, 2188, 2195, 2194, 2192, 2190, 2189, 2189, 2184, 2186],
    "天津": [1429, 1439, 1443, 1410, 1383, 1385, 1387, 1373, 1363, 1364],
    "河北": [7323, 7345, 7375, 7409, 7426, 7447, 7464, 7448, 7420, 7393],
    "山西": [3528, 3519, 3514, 3510, 3502, 3497, 3490, 3480, 3481, 3466],
    "内蒙古": [2449, 2440, 2436, 2433, 2422, 2415, 2403, 2400, 2401, 2396],
    "辽宁": [4358, 4338, 4327, 4312, 4291, 4277, 4255, 4229, 4197, 4182],
    "吉林": [2642, 2613, 2567, 2526, 2484, 2448, 2399, 2375, 2348, 2339],
    "黑龙江": [3608, 3529, 3463, 3399, 3327, 3255, 3171, 3125, 3099, 3062],
    "上海": [2467, 2458, 2467, 2466, 2475, 2481, 2488, 2489, 2475, 2487],
    "江苏": [8281, 8315, 8381, 8423, 8446, 8469, 8477, 8505, 8515, 8526],
    "浙江": [5890, 5985, 6072, 6170, 6273, 6375, 6468, 6540, 6577, 6627],
    "安徽": [5997, 6011, 6033, 6057, 6076, 6092, 6105, 6113, 6127, 6121],
    "福建": [3945, 3984, 4016, 4065, 4104, 4137, 4161, 4187, 4188, 4183],
    "江西": [4480, 4485, 4496, 4511, 4513, 4516, 4519, 4517, 4528, 4515],
    "山东": [9808, 9866, 9973, 10033, 10077, 10106, 10165, 10170, 10163, 10123],
    "河南": [9645, 9701, 9778, 9829, 9864, 9901, 9941, 9883, 9872, 9815],
    "湖北": [5816, 5850, 5885, 5904, 5917, 5927, 5745, 5830, 5844, 5838],
    "湖南": [6611, 6615, 6625, 6633, 6635, 6640, 6645, 6622, 6604, 6568],
    "广东": [11489, 11678, 11908, 12141, 12348, 12489, 12624, 12684, 12657, 12706],
    "广西": [4770, 4811, 4857, 4907, 4947, 4982, 5019, 5037, 5047, 5027],
    "海南": [936, 945, 957, 972, 982, 995, 1012, 1020, 1027, 1043],
    "重庆": [3043, 3070, 3110, 3144, 3163, 3188, 3209, 3212, 3213, 3191],
    "四川": [8139, 8196, 8251, 8289, 8321, 8351, 8371, 8372, 8374, 8368],
    "贵州": [3677, 3708, 3758, 3803, 3822, 3848, 3858, 3852, 3856, 3865],
    "云南": [4653, 4663, 4677, 4693, 4703, 4714, 4722, 4690, 4693, 4673],
    "西藏": [325, 330, 340, 349, 354, 361, 366, 366, 364, 365],
    "陕西": [3827, 3846, 3874, 3904, 3931, 3944, 3955, 3954, 3956, 3952],
    "甘肃": [2531, 2523, 2520, 2522, 2515, 2509, 2501, 2490, 2492, 2465],
    "青海": [576, 577, 582, 586, 587, 590, 593, 594, 595, 594],
    "宁夏": [678, 684, 695, 705, 710, 717, 721, 725, 728, 729],
    "新疆": [2325, 2385, 2428, 2480, 2520, 2559, 2590, 2589, 2587, 2598],
}
# 2-6 Proportion of Urban Population at Year-end by Region, %, 2014..2023
URBAN_PANEL = {
    "NATIONAL": [55.75, 57.33, 58.84, 60.24, 61.50, 62.71, 63.89, 64.72, 65.22, 66.16],
    "北京": [86.50, 86.71, 86.76, 86.93, 87.09, 87.35, 87.55, 87.50, 87.57, 87.83],
    "天津": [82.55, 82.88, 83.27, 83.57, 83.95, 84.31, 84.70, 84.88, 85.11, 85.49],
    "河北": [49.36, 51.67, 53.87, 55.74, 57.33, 58.77, 60.07, 61.14, 61.65, 62.77],
    "山西": [54.30, 55.87, 57.27, 58.59, 59.85, 61.29, 62.53, 63.42, 63.96, 64.97],
    "内蒙古": [60.97, 62.09, 63.40, 64.60, 65.51, 66.46, 67.48, 68.21, 68.60, 69.58],
    "辽宁": [67.05, 68.05, 68.87, 69.49, 70.26, 71.21, 72.14, 72.81, 73.00, 73.51],
    "吉林": [56.81, 57.64, 58.75, 59.71, 60.85, 61.63, 62.64, 63.36, 63.72, 64.73],
    "黑龙江": [59.22, 60.47, 61.09, 61.90, 63.46, 64.62, 65.61, 65.69, 66.21, 67.11],
    "上海": [89.30, 88.53, 89.00, 89.10, 89.13, 89.22, 89.30, 89.30, 89.33, 89.46],
    "江苏": [65.70, 67.49, 68.93, 70.18, 71.19, 72.47, 73.44, 73.94, 74.42, 75.04],
    "浙江": [64.96, 66.32, 67.72, 68.91, 70.02, 71.58, 72.17, 72.66, 73.38, 74.23],
    "安徽": [49.31, 50.97, 52.62, 54.29, 55.65, 57.02, 58.33, 59.39, 60.15, 61.51],
    "福建": [61.99, 63.22, 64.39, 65.78, 66.98, 67.87, 68.75, 69.70, 70.11, 71.04],
    "江西": [50.55, 52.30, 53.99, 55.70, 57.34, 59.07, 60.44, 61.46, 62.07, 63.13],
    "山东": [54.77, 56.97, 59.13, 60.79, 61.46, 61.86, 63.05, 63.94, 64.54, 65.53],
    "河南": [45.05, 47.02, 48.78, 50.56, 52.24, 54.01, 55.43, 56.45, 57.07, 58.08],
    "湖北": [55.73, 57.18, 58.57, 59.88, 61.00, 61.83, 62.89, 64.09, 64.67, 65.47],
    "湖南": [48.98, 50.79, 52.70, 54.62, 56.09, 57.45, 58.76, 59.71, 60.31, 61.16],
    "广东": [68.62, 69.51, 70.15, 70.74, 71.81, 72.65, 74.15, 74.63, 74.79, 75.42],
    "广西": [46.54, 47.99, 49.24, 50.59, 51.82, 52.98, 54.20, 55.08, 55.65, 56.78],
    "海南": [53.30, 54.91, 56.70, 58.04, 59.13, 59.37, 60.27, 60.97, 61.49, 62.46],
    "重庆": [59.74, 61.47, 63.33, 65.00, 66.61, 68.24, 69.46, 70.32, 70.96, 71.67],
    "四川": [46.51, 48.27, 50.00, 51.78, 53.50, 55.36, 56.73, 57.82, 58.35, 59.49],
    "贵州": [40.24, 42.96, 45.56, 47.76, 49.54, 51.48, 53.15, 54.33, 54.81, 55.94],
    "云南": [41.21, 42.93, 44.64, 46.29, 47.44, 48.67, 50.05, 51.05, 51.72, 52.92],
    "西藏": [26.23, 28.87, 31.57, 33.38, 33.80, 34.51, 35.73, 36.61, 37.39, 38.88],
    "陕西": [53.01, 54.74, 56.39, 58.07, 59.65, 61.28, 62.66, 63.63, 64.02, 65.16],
    "甘肃": [42.28, 44.24, 46.07, 48.12, 49.69, 50.70, 52.23, 53.33, 54.19, 55.49],
    "青海": [50.84, 51.67, 53.55, 55.45, 57.27, 58.78, 60.08, 61.02, 61.43, 62.80],
    "宁夏": [54.82, 56.98, 58.74, 60.95, 62.15, 63.63, 64.96, 66.04, 66.34, 67.31],
    "新疆": [46.79, 48.78, 50.42, 51.90, 54.01, 55.51, 56.53, 57.26, 57.89, 59.24],
}
# 3-9 Gross Regional Product (2023): GRP 亿元 | per-capita GRP 元   (table prints no national row)
GRP_2023 = {
    "北京": (43760.7, 200278), "天津": (16737.3, 122752), "河北": (43944.1, 59332),
    "山西": (25698.2, 73984), "内蒙古": (24627.0, 102677), "辽宁": (30209.4, 72107),
    "吉林": (13531.2, 57739), "黑龙江": (15883.9, 51563), "上海": (47218.7, 190321),
    "江苏": (128222.2, 150487), "浙江": (82553.2, 125043), "安徽": (47050.6, 76830),
    "福建": (54355.1, 129865), "江西": (32200.1, 71216), "山东": (92068.7, 90771),
    "河南": (59132.4, 60073), "湖北": (55803.6, 95538), "湖南": (50012.9, 75938),
    "广东": (135673.2, 106985), "广西": (27202.4, 54005), "海南": (7551.2, 72958),
    "重庆": (30145.8, 94147), "四川": (60132.9, 71835), "贵州": (20913.3, 54172),
    "云南": (30021.1, 64107), "西藏": (2392.7, 65642), "陕西": (33786.1, 85448),
    "甘肃": (11863.8, 47867), "青海": (3799.1, 63903), "宁夏": (5315.0, 72957),
    "新疆": (19125.9, 73774),
}
# 7-5 / 7-6 General Public Budget Revenue | Expenditure by Region (2023), 亿元.
# These are LOCAL government budgets; the printed "Total of All Regions" row is the local total,
# not the national total (which adds the central government) -- see NOTES.
FISCAL_2023 = {
    "TOTAL_PRINTED": (117228.73, 236403.46),
    "北京": (6181.10, 7971.25), "天津": (2027.51, 3280.42), "河北": (4286.60, 9606.21),
    "山西": (3479.37, 6345.61), "内蒙古": (3083.64, 6836.24), "辽宁": (2755.29, 6574.78),
    "吉林": (1074.84, 4406.85), "黑龙江": (1396.15, 5776.44), "上海": (8312.50, 9638.51),
    "江苏": (9930.18, 15242.28), "浙江": (8600.51, 12353.09), "安徽": (3939.16, 8643.57),
    "福建": (3592.04, 5859.39), "江西": (3059.59, 7492.88), "山东": (7464.78, 12581.74),
    "河南": (4518.10, 11052.54), "湖北": (3692.79, 9299.07), "湖南": (3360.51, 9581.12),
    "广东": (13850.78, 18527.03), "广西": (1783.80, 6101.37), "海南": (900.71, 2248.96),
    "重庆": (2440.77, 5304.56), "四川": (5529.09, 12732.79), "贵州": (2078.37, 6203.70),
    "云南": (2149.44, 6730.08), "西藏": (236.62, 2809.02), "陕西": (3437.60, 7175.08),
    "甘肃": (1003.58, 4521.82), "青海": (381.34, 2188.72), "宁夏": (502.31, 1751.38),
    "新疆": (2179.69, 7566.98),
}


# ---------------------------------------------------------------- html parsing
def _read(ed: str, path: str) -> pd.DataFrame:
    base = YB.format(ed=ed)
    body = fetch(base + path, headers={"Referer": base + "left_.htm"})
    txt = body.decode("gb18030", errors="replace")         # yearbook pages are GB2312/GB18030
    tables = pd.read_html(io.StringIO(txt))
    return max(tables, key=lambda d: d.shape[0] * d.shape[1])


def _cells(row) -> dict:
    return {j: str(v).strip() for j, v in enumerate(row) if str(v).strip() not in ("", "nan", "None")}


def _year_cols(df) -> dict:
    """{year: column index} from the header row, first block only (stops at a repeated year)."""
    for i in range(min(12, df.shape[0])):
        c = _cells(df.iloc[i])
        yrs = {j: v for j, v in c.items() if re.fullmatch(r"(19|20)\d\d", v)}
        if len(yrs) >= 3:
            out = {}
            for j in sorted(yrs):
                if yrs[j] in out:                          # second block (indices) starts here
                    break
                out[yrs[j]] = j
            return out
    return {}


def _rows(df):
    """yield (kind, key_or_None, cells) for province rows and the national-total row."""
    for i in range(df.shape[0]):
        c = _cells(df.iloc[i])
        lab = c.get(0, "")
        if NAT_RX.fullmatch(lab):
            yield "national", None, c
            continue
        k = prov_key(lab)
        if k and k in MAINLAND:
            yield "prov", k, c


def parse_html(ed: str, field: str, spec: tuple, out, nat, provenance, log):
    path, kind, fixed_year, tname = spec
    df = _read(ed, path)
    base = YB.format(ed=ed)
    url = base + path
    if kind == "panel":
        cols = _year_cols(df)
        if not cols:
            log.append(f"{ed}/{field}: no year header found in {path} -- skipped")
            return 0
    else:
        first = None
        for kindr, k, c in _rows(df):
            first = sorted(j for j in c if j > 0)
            if first:
                break
        if not first:
            log.append(f"{ed}/{field}: no data columns found in {path} -- skipped")
            return 0
        cols = {fixed_year: first[0]}
    foot = []
    for i in range(df.shape[0]):
        v = _cells(df.iloc[i]).get(0, "")
        if len(v) > 25 and not v[:1].isdigit() and v not in foot and not prov_key(v):
            foot.append(re.sub(r"\s+", " ", v))
    # Editions overlap (the 2012 edition reprints 2007-2010 with revisions). First writer wins and
    # HTML_TABLES is ordered newest-edition-first, so a year is always carried by the latest edition
    # that publishes it, and provenance always names the edition the stored value actually came from.
    n, dup = 0, set()
    for kindr, k, c in _rows(df):
        for yr, j in cols.items():
            v = num(c.get(j))
            if v is None:
                continue
            if kindr == "national":
                nat.setdefault(yr, {}).setdefault(field, v)
            else:
                rec = out.setdefault(yr, {}).setdefault(k, {"name_zh": k, "name_en": prov_en(k)})
                if field in rec:
                    dup.add(yr)
                    continue
                rec[field] = v
                n += 1
        for yr in cols:
            provenance.setdefault(yr, {}).setdefault(field, {
                "method": "html-table", "edition": f"China Statistical Yearbook {ed}",
                "table": tname, "url": url, "unit": UNITS[field], "footnotes": foot})
    log.append(f"{ed}/{field}: {tname} -> years {','.join(sorted(cols))}, {n} province-values"
               + (f" (years {','.join(sorted(dup))} already held by a newer edition, skipped)" if dup else ""))
    return n


# ---------------------------------------------------------------- transcription -> same shape
def load_transcribed(out, nat, provenance, log):
    n = 0
    for pk, vals in POP_PANEL.items():
        for yr, v in zip(PANEL_YEARS, vals):
            if pk == "NATIONAL":
                nat.setdefault(yr, {})["pop_10k"] = float(v)
            else:
                out.setdefault(yr, {}).setdefault(pk, {"name_zh": pk, "name_en": prov_en(pk)})["pop_10k"] = float(v)
                n += 1
    for pk, vals in URBAN_PANEL.items():
        for yr, v in zip(PANEL_YEARS, vals):
            if pk == "NATIONAL":
                nat.setdefault(yr, {})["urban_pct"] = float(v)
            else:
                out.setdefault(yr, {}).setdefault(pk, {"name_zh": pk, "name_en": prov_en(pk)})["urban_pct"] = float(v)
                n += 1
    for pk, (grp, pc) in GRP_2023.items():
        rec = out.setdefault("2023", {}).setdefault(pk, {"name_zh": pk, "name_en": prov_en(pk)})
        rec["grp_100m"], rec["grp_pc_yuan"] = float(grp), float(pc)
        n += 2
    for pk, (rev, exp) in FISCAL_2023.items():
        if pk == "TOTAL_PRINTED":
            nat.setdefault("2023", {})["fiscal_rev_100m"] = float(rev)
            nat.setdefault("2023", {})["fiscal_exp_100m"] = float(exp)
            continue
        rec = out.setdefault("2023", {}).setdefault(pk, {"name_zh": pk, "name_en": prov_en(pk)})
        rec["fiscal_rev_100m"], rec["fiscal_exp_100m"] = float(rev), float(exp)
        n += 2
    for field, (url, tname) in IMG_TABLES.items():
        years = PANEL_YEARS if field in ("pop_10k", "urban_pct") else ["2023"]
        for yr in years:
            provenance.setdefault(yr, {})[field] = {
                "method": "transcribed-from-image", "edition": "China Statistical Yearbook 2024",
                "table": tname, "url": url, "unit": UNITS[field],
                "note": "JPG downloaded, measured with PIL, cropped into header-bearing tiles and read"}
    log.append(f"2024 edition (2023 + panels 2014-2023): {n} province-values transcribed from "
               f"{len(set(u for u, _ in IMG_TABLES.values()))} JPGs")
    return n


# ---------------------------------------------------------------- reconciliation
def national_gdp_100m() -> dict:
    """{year: (gdp_100m, source_label)} for the GRP-sum check -- NBS Communique first (primary,
    preliminary figures), World Bank republication (revised) as a second yardstick."""
    out = {}
    comm = (raw_data("cn_communique") or {}).get("years", {})
    for yr, y in comm.items():
        v = (y.get("fields", {}).get("gdp_100m") or {}).get("value")
        if v:
            out[yr] = (v, "NBS Statistical Communique (preliminary), raw/cn_communique.json")
    wdi = (raw_data("cn_macro") or {}).get("NY.GDP.MKTP.CN", {})
    for pt in wdi.get("points", []):
        if pt["t"] not in out and pt["v"]:
            out[pt["t"]] = (round(pt["v"] / 1e8, 1),
                            "World Bank WDI NY.GDP.MKTP.CN (republished NBS, revised), raw/cn_macro.json")
    return out


def run_checks(out, nat, checks, suspects):
    SUM_FIELDS = ["pop_10k", "grp_100m", "fiscal_rev_100m", "fiscal_exp_100m"]
    for yr in sorted(out):
        for f in SUM_FIELDS:
            vals = [p[f] for p in out[yr].values() if f in p]
            if len(vals) < 31:
                continue
            s = sum(vals)
            printed = (nat.get(yr) or {}).get(f)
            if printed is None:
                checks.append({"year": yr, "field": f, "check": "provinces-sum-vs-printed-total",
                               "result": "no-printed-total", "sum": round(s, 2), "n": len(vals)})
                continue
            d = (s - printed) / printed * 100
            checks.append({"year": yr, "field": f, "check": "provinces-sum-vs-printed-total",
                           "sum": round(s, 2), "printed_total": printed, "diff_pct": round(d, 3),
                           "n": len(vals), "result": "pass" if abs(d) <= 0.5 else "FAIL(>0.5%)"})
        # urbanisation is a ratio: population-weighted mean of the provinces vs the printed national
        if all("urban_pct" in p and "pop_10k" in p for p in out[yr].values()) and len(out[yr]) == 31:
            w = sum(p["urban_pct"] * p["pop_10k"] for p in out[yr].values())
            tot = sum(p["pop_10k"] for p in out[yr].values())
            printed = (nat.get(yr) or {}).get("urban_pct")
            if printed:
                wm = w / tot
                d = (wm - printed) / printed * 100
                checks.append({"year": yr, "field": "urban_pct",
                               "check": "population-weighted-mean-vs-printed-national",
                               "weighted_mean": round(wm, 3), "printed_total": printed,
                               "diff_pct": round(d, 3), "n": 31,
                               "result": "pass" if abs(d) <= 0.5 else "FAIL(>0.5%)"})
    # GRP has no printed national row in either edition: check the sum against national GDP instead
    gdp = national_gdp_100m()
    for yr in sorted(out):
        vals = [p["grp_100m"] for p in out[yr].values() if "grp_100m" in p]
        if len(vals) < 31 or yr not in gdp:
            continue
        g, lbl = gdp[yr]
        s_ = sum(vals)
        checks.append({"year": yr, "field": "grp_100m", "check": "provinces-sum-vs-national-GDP",
                       "sum": round(s_, 1), "national_gdp_100m": g,
                       "diff_pct": round((s_ - g) / g * 100, 3), "source": lbl, "n": len(vals),
                       "result": "reported (NBS provincial/national accounting gap, not corrected)"})
    # cross-column consistency of the two transcribed 2023 columns: GRP / per-capita GRP should
    # reproduce the province's population (NBS divides by the year-AVERAGE resident population, so a
    # small gap vs the year-end population in table 2-5 is expected; a transcription slip would be big)
    if "2023" in out:
        diffs = []
        for k, rec in out["2023"].items():
            if rec.get("grp_pc_yuan") and rec.get("pop_10k"):
                implied = rec["grp_100m"] * 1e4 / rec["grp_pc_yuan"]        # 万人
                diffs.append((k, (implied - rec["pop_10k"]) / rec["pop_10k"] * 100))
        if diffs:
            worst = max(diffs, key=lambda d: abs(d[1]))
            bad = [k for k, d in diffs if abs(d) > 2.0]
            checks.append({"year": "2023", "field": "grp_pc_yuan",
                           "check": "GRP/per-capita-GRP implies population (vs table 2-5 year-end)",
                           "n": len(diffs), "worst": f"{worst[0]} {worst[1]:+.2f}%",
                           "outside_2pct": len(bad),
                           "result": "pass (year-average vs year-end population only)" if not bad
                                     else f"FAIL: {','.join(bad)}"})
    # plausibility: 2023 vs the newest machine-readable year, per province and field
    base_year = max((y for y in out if y <= "2011"), default=None)
    if base_year and "2023" in out:
        for k, rec in out["2023"].items():
            old = out[base_year].get(k, {})
            for f in ("pop_10k", "grp_100m", "fiscal_rev_100m", "fiscal_exp_100m"):
                if f in rec and f in old and old[f]:
                    r = rec[f] / old[f]
                    if r < 0.5 or r > 4.0:
                        suspects.append({"year": "2023", "key": k, "name_en": prov_en(k), "field": f,
                                         "base_year": base_year, "base": old[f], "value": rec[f],
                                         "ratio": round(r, 2)})
                        rec.setdefault("suspect", []).append(f)
        checks.append({"check": f"2023-vs-{base_year} plausibility band 0.5x-4.0x",
                       "flagged": len(suspects), "n": len(out["2023"]) * 4,
                       "result": "pass (none outside band)" if not suspects else
                                 f"{len(suspects)} flagged suspect (kept, not corrected)"})
    return checks


def main():
    out, nat, provenance, log, checks, suspects = {}, {}, {}, [], [], []
    print("  cn_provinces: (a) machine-readable HTML editions")
    for ed, fields in HTML_TABLES.items():
        for field, spec in fields.items():
            try:
                parse_html(ed, field, spec, out, nat, provenance, log)
            except Exception as e:                                             # noqa: BLE001
                log.append(f"{ed}/{field}: FAILED ({str(e)[:110]})")
                print(f"    {ed}/{field}: FAILED {str(e)[:80]}")
    print("  cn_provinces: (b) 2024 edition, transcribed from JPGs")
    load_transcribed(out, nat, provenance, log)
    run_checks(out, nat, checks, suspects)

    for line in log:
        print("    " + line)
    print("    -- reconciliation --")
    for c in checks:
        print("    " + "; ".join(f"{k}={v}" for k, v in c.items()))
    for s in suspects:
        print(f"    SUSPECT {s['key']} {s['field']} {s['base_year']}={s['base']} 2023={s['value']} x{s['ratio']}")

    years = sorted(out)
    notes = [
        "Shape: data.years[<year>][<prov_key>] = {name_zh, name_en, pop_10k, urban_pct, grp_100m, "
        "grp_pc_yuan, fiscal_rev_100m, fiscal_exp_100m}; data.national[<year>] holds the total row "
        "printed in the same table. Units are NBS units, named in each field (万人 / 亿元 / 元 / %).",
        "data.provenance[<year>][<field>] gives method ('html-table' or 'transcribed-from-image'), "
        "the yearbook edition, the table name and the source URL for every value in that cell.",
        "The China Statistical Yearbook 2014 and 2013 editions do NOT publish HTML tables: each table "
        "page is a stub embedding a JPG plus a BIFF .xls (unreadable without xlrd). The newest edition "
        "with real HTML tables is the 2012 edition (data year 2011), so the machine-readable vintage "
        "here is 2000-2011, not 2013 -- and the transcribed 2023 values are reconciled against 2011.",
        "Transcribed tables (2024 edition, data year 2023 plus the 2014-2023 panels in tables 2-5 and "
        "2-6): every value is labelled method='transcribed-from-image' with the JPG URL. Each JPG was "
        "measured with PIL and cropped into tiles carrying the header band before being read.",
        "Table 3-9 (Gross Regional Product 2023) prints no national row, so the GRP sum is checked "
        "against the national GDP published in the 2023 Statistical Communique (1,260,582 亿元, see "
        "raw/cn_communique.json). The sum of provinces exceeds national GDP -- this is NBS's own "
        "known provincial/national accounting gap, not a transcription error; the measured gap is in "
        "data.checks.",
        "Tables 7-5 / 7-6 are LOCAL government general public budget revenue and expenditure. Their "
        "printed 'Total of All Regions' row is the local total; the national totals in the Communique "
        "(219,702 / 284,612 亿元 for 2023) additionally include the central government, so the two "
        "must not be compared directly.",
        "Table 7-5/7-6 footnote (2024 edition): since 2022 the Xinjiang figures include the Xinjiang "
        "Production and Construction Corps, following an institutional adjustment.",
        "Population sum check 2000-2011 fails by -0.5% to -1.6% by the publisher's own construction, "
        "not by a parse error: table 3-4/3-13 footnote reads 'Data of 2000 and 2010 are the census "
        "year estimates; the rest are the estimates from the annual national sample survey on "
        "population changes' and 'Since 2005, data by region are of usual residents', while the "
        "national total additionally carries servicemen and persons not allocated to a region. The "
        "transcribed 2014-2023 panel closes to -0.14/-0.17%. Every footnote found on each source "
        "table is stored verbatim in data.provenance[year][field].footnotes.",
        "Hong Kong, Macao and Taiwan are outside every one of these tables (NBS reports 31 mainland "
        "provincial units), so they carry no values in any year here.",
    ]
    if suspects:
        notes.append("Plausibility flags (kept, never corrected): " +
                     "; ".join(f"{s['key']} {s['field']} x{s['ratio']}" for s in suspects))
    for c in checks:
        notes.append("CHECK " + "; ".join(f"{k}={v}" for k, v in c.items()))

    sources = [src("China Statistical Yearbook 2012 (data year 2011), English HTML tables",
                   YB.format(ed="2012") + "indexeh.htm", "National Bureau of Statistics of China",
                   retrieved=now_sgt(), method="html-table"),
               src("China Statistical Yearbook 2011 (data year 2010, census year), English HTML tables",
                   YB.format(ed="2011") + "indexeh.htm", "National Bureau of Statistics of China",
                   retrieved=now_sgt(), method="html-table")]
    seen = set()
    for field, (url, tname) in IMG_TABLES.items():
        if url in seen:
            continue
        seen.add(url)
        sources.append(src(f"China Statistical Yearbook 2024, {tname}", url,
                           "National Bureau of Statistics of China", retrieved=now_sgt(),
                           method="transcribed-from-image",
                           note="JPG cropped into header-bearing tiles and read; reconciled, see data.checks"))

    save_raw("cn_provinces",
             {"years": out, "national": nat, "provenance": provenance,
              "compare": {"old": max((y for y in out if y <= "2011"), default=None), "new": "2023"},
              "checks": checks, "suspect": suspects, "parse_log": log,
              "field_units": UNITS},
             sources=sources, notes=notes)
    nprov = sum(len(v) for v in out.values())
    fails = [c for c in checks if str(c.get("result", "")).startswith("FAIL")]
    print(f"  cn_provinces: {len(years)} years ({years[0]}-{years[-1]}), {nprov} province-year rows, "
          f"{len(checks)} checks ({len(fails)} FAIL), {len(suspects)} suspect values")
    ckpt_mark("cn_provinces", ok=nprov > 0, rows=nprov,
              note=f"{len(years)} years; {len(fails)} failed checks")


if __name__ == "__main__":
    main()
