"""Ministries tab (China) — segment reporting, with the segment being the budget FUNCTION.

China publishes no ministry-by-ministry expenditure table of the kind Singapore's MOF puts out.
Individual ministries publish their own 部门预算 as separate PDF books; there is no national table
that adds them up, and none is reachable here. What MOF does publish, every year, is national
expenditure by budget function (教育支出, 社会保障和就业支出 …) — so the function is the segment on
this tab, and the State Council's own department register is shown beside it so the reader can see
the institutions even though their individual budgets are not published as one table.
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import raw_data, yi_to_m, sources
from common import write_web, ckpt_mark, WEB
import blocks as B

MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
POL = raw_data("cn_politics", {}) or {}
SC = POL.get("state_council") or {}
try:
    GDP = json.load(open(os.path.join(WEB, "_basis.json"))).get("gdp") or {}
except Exception:
    GDP = {}

DET = [y for y in sorted(MOF) if (MOF[y].get("expenditure") or {}).get("教育支出")]
LAST, PREV = DET[-1], DET[-2]
BASE = DET[max(0, len(DET) - 11)]                 # ten years back where the data reaches


def M(year, blk, key):
    v = ((MOF.get(str(year)) or {}).get(blk) or {}).get(key)
    return yi_to_m(v.get("value_100m")) if isinstance(v, dict) else None


def first(year, keys, blk="expenditure"):
    for k in keys:
        v = M(year, blk, k)
        if v is not None:
            return v
    return None


def check(year, cid):
    for c in (MOF.get(str(year)) or {}).get("checks") or []:
        if c.get("id") == cid:
            return c
    return {}


FUNCS = [
    ("Social security and employment", "社会保障和就业支出", ["社会保障和就业支出"], "#ef3340"),
    ("Education", "教育支出", ["教育支出"], "#39a0ed"),
    ("Agriculture, forestry and water", "农林水支出", ["农林水支出", "农林水事务支出"], "#38c793"),
    ("Urban and rural community", "城乡社区支出", ["城乡社区支出", "城乡社区事务支出"], "#f0a832"),
    ("Health", "卫生健康支出", ["卫生健康支出", "医疗卫生与计划生育支出", "医疗卫生支出"], "#22d3ee"),
    ("Debt interest", "债务付息支出", ["债务付息支出"], "#a78bfa"),
    ("Transport", "交通运输支出", ["交通运输支出"], "#818cf8"),
    ("Science and technology", "科学技术支出", ["科学技术支出"], "#4ade80"),
    ("Energy saving and environmental protection", "节能环保支出", ["节能环保支出"], "#f472b6"),
    ("Culture, tourism, sport and media", "文化旅游体育与传媒支出",
     ["文化旅游体育与传媒支出", "文化体育与传媒支出"], "#fb923c"),
    ("Housing security", "住房保障支出", ["住房保障支出"], "#fbbf24"),
]
val = {lab: {y: first(y, ks) for y in DET} for lab, _, ks, _ in FUNCS}
zh = {lab: z for lab, z, _, _ in FUNCS}
col = {lab: c for lab, _, _, c in FUNCS}
tot = {y: M(y, "expenditure", "total") for y in DET}
resid = {y: (None if tot[y] is None else tot[y] - sum((val[lab][y] or 0) for lab, _, _, _ in FUNCS))
         for y in DET}
NAMED = sorted((lab for lab, _, _, _ in FUNCS if val[lab][LAST]), key=lambda l: -(val[l][LAST] or 0))
ITEMISED = sum(val[l][LAST] for l in NAMED)
cov_last = check(LAST, "E1").get("coverage_pct")
cov_rng = [c for c in (check(y, "E1").get("coverage_pct") for y in DET) if c]


def cagr(lab, n=10):
    a, b = val[lab].get(BASE), val[lab].get(LAST)
    yrs = int(LAST) - int(BASE)
    return ((b / a) ** (1 / yrs) - 1) * 100 if (a and b and yrs) else None


def yoy(lab):
    a, b = val[lab].get(PREV), val[lab].get(LAST)
    return None if not a or b is None else (b / a - 1) * 100


growers = [l for l in NAMED if cagr(l) is not None]
fastest = max(growers, key=lambda l: cagr(l)) if growers else None
slowest = min(growers, key=lambda l: cagr(l)) if growers else None
big = NAMED[0]


def CT(x, dp=2):
    return "—" if x is None else f"CN¥{x/1e6:,.{dp}f}tn"


def P(x, dp=1):
    return "—" if x is None else f"{x:,.{dp}f}%"


def V(x, dp=1):
    return None if x is None else f"{x:,.{dp}f}"


GDP_NOTE = ("“% of GDP” is derived here: the function's expenditure divided by the World Bank's "
            f"republication of NBS nominal GDP for the same calendar year ({LAST}: "
            f"CN¥{GDP.get(LAST, 0)/1e6:,.1f} trillion). MOF prints no GDP ratio by function.")
COV_NOTE = (f"MOF itemises only the large functions: the {len(NAMED)} below are "
            f"{P(ITEMISED/tot[LAST]*100)} of the {CT(tot[LAST])} general public budget in {LAST} "
            f"({min(cov_rng):.0f}–{max(cov_rng):.0f}% across {DET[0]}–{DET[-1]}). The rest is real "
            "spending on classes the release does not break out — defence, public security, general "
            "public services, foreign affairs, grain and materials reserves and about a dozen more — "
            "not a rounding residual.")

verdict = (
    f"China publishes no ministry-level spending table, so the segment here is the budget "
    f"<b>function</b>. In {LAST} the general public budget spent <b>{CT(tot[LAST])}</b>. The largest "
    f"function is <b>{big.lower()}</b> at <b>{CT(val[big][LAST])}</b> "
    f"(<b>{P(val[big][LAST]/tot[LAST]*100)}</b> of all spending, "
    f"<b>{P(val[big][LAST]/GDP[LAST]*100 if GDP.get(LAST) else None)}</b> of GDP), followed by "
    + ", ".join(f"{l.lower()} ({CT(val[l][LAST])})" for l in NAMED[1:4]) + ". "
    + (f"Over the {int(LAST)-int(BASE)} years to {LAST} the fastest-growing function is "
       f"<b>{fastest.lower()}</b> at <b>{P(cagr(fastest))} a year</b> and the slowest "
       f"<b>{slowest.lower()}</b> at <b>{P(cagr(slowest))}</b>. " if fastest else "")
    + f"Debt interest alone is now <b>{CT(val['Debt interest'][LAST])}</b>, "
      f"<b>{P(val['Debt interest'][LAST]/tot[LAST]*100)}</b> of the budget. "
    + f"The {len(NAMED)} named functions cover <b>{P(ITEMISED/tot[LAST]*100)}</b> of total "
      f"expenditure; the remaining <b>{CT(resid[LAST])}</b> is spent on classes MOF's release does not "
      f"itemise, defence and public security among them. The State Council's "
      f"<b>{len(SC.get('bodies') or [])}</b> bodies are listed at the foot of this page — the institutions "
      f"exist and publish their own departmental budgets separately, but no national table adds them up."
)

rows = []
for lab in NAMED + ["Other functions (not itemised)"]:
    if lab.startswith("Other"):
        v, spark = resid[LAST], [resid[y] for y in DET]
        z, c10, y1 = "—", None, None
    else:
        v, spark = val[lab][LAST], [val[lab][y] for y in DET]
        z, c10, y1 = zh[lab], cagr(lab), yoy(lab)
    rows.append([lab, z, v, (v / tot[LAST] * 100) if v else None,
                 (v / GDP[LAST] * 100) if (v and GDP.get(LAST)) else None, y1, c10, spark])
rows.append(["Total general public budget expenditure", "一般公共预算支出", tot[LAST], 100.0,
             (tot[LAST] / GDP[LAST] * 100) if GDP.get(LAST) else None,
             (tot[LAST] / tot[PREV] - 1) * 100 if tot.get(PREV) else None,
             ((tot[LAST] / tot[BASE]) ** (1 / (int(LAST) - int(BASE))) - 1) * 100 if tot.get(BASE) else None,
             [tot[y] for y in DET]])

bl = [
    B.verdict(f"Segment reporting by function, {LAST}", verdict),
    B.kpis([
        B.kpi("Total expenditure", V(tot[LAST] / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=(tot[LAST] / tot[PREV] - 1) * 100 if tot.get(PREV) else None, delta_note="YoY"),
        B.kpi("Largest function", big, asof=LAST,
              delta=val[big][LAST] / tot[LAST] * 100, delta_unit="% of spend", delta_note=""),
        B.kpi("Fastest grower", fastest, asof=LAST, delta=cagr(fastest), delta_unit="% p.a.", delta_note=""),
        B.kpi("Functions itemised", str(len(NAMED)), asof=LAST,
              delta=ITEMISED / tot[LAST] * 100, delta_unit="% of spend", delta_note=""),
        B.kpi("Debt interest", V(val["Debt interest"][LAST] / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=cagr("Debt interest"), delta_unit="% p.a.", delta_note="", invert=True),
        B.kpi("State Council bodies", str(len(SC.get("bodies") or [])),
              asof=str(SC.get("source_url", ""))[:0] or None),
    ]),

    B.section("Who gets what",
              "Ranked by this year's allocation. There is no ministry table to rank — MOF publishes "
              "national expenditure by budget function, and that is the segment."),
    B.rank(f"Expenditure by function, {LAST}",
           [{"name": l, "value": val[l][LAST], "color": col[l]} for l in NAMED]
           + [{"name": "Other functions (not itemised)", "value": resid[LAST], "color": "#475569"}],
           unit="CN¥m", width="g2", note=COV_NOTE),
    B.donut(f"Share of the budget, {LAST}",
            [{"name": l, "value": val[l][LAST], "color": col[l]} for l in NAMED]
            + [{"name": "Not itemised", "value": resid[LAST], "color": "#475569"}],
            unit="CN¥m", width="g2", center=f"{tot[LAST]/1e6:,.1f}tn", center_sub="total spending"),

    B.section(f"{int(LAST)-int(DET[0])+1} years of allocations"),
    B.bar("Expenditure by function over time", DET,
          [B.s(l, [val[l][y] for y in DET], col[l]) for l in NAMED]
          + [B.s("Functions not itemised", [resid[y] for y in DET], "#475569")],
          unit="CN¥m", width="g1", height=340, x_every=1, foot=COV_NOTE),
    B.line("Share of total spending", DET,
           [B.s(l, [None if (val[l][y] is None or not tot[y]) else val[l][y] / tot[y] * 100 for y in DET],
                col[l]) for l in NAMED[:8]],
           unit="%", width="g2", height=300, x_every=1,
           note="Reallocation between functions is the clearest signal of shifting priorities. Derived "
                "here from MOF's own levels."),
    B.bar(f"Fastest and slowest growers, {BASE}–{LAST}",
          [l for l in sorted(growers, key=lambda l: -(cagr(l) or 0))],
          [B.s("Compound annual growth", [cagr(l) for l in sorted(growers, key=lambda l: -(cagr(l) or 0))],
               "#39a0ed")],
          unit="% p.a.", width="g2", height=300, stacked=False, x_every=1,
          note=f"Derived: compound annual growth of the cash allocation from {BASE} to {LAST}. Nominal, "
               "not deflated — use the basis chips on the charts above for real terms."),

    B.section("The segment table"),
    B.table(f"Expenditure by budget function, {LAST}",
            ["Function", "MOF line (中文)", f"{LAST} CN¥m", "% of spend", "% of GDP", "YoY",
             f"{int(LAST)-int(BASE)}y CAGR", f"{DET[0]}→"],
            rows, fmt=["s", "s", "int", "d1", "d2", "signpct", "signpct", "spark"], width="g1",
            foot=COV_NOTE + " " + GDP_NOTE),
]

# --------------------------------------------- what the central level itself spends on
CEN_YEARS = [y for y in sorted(MOF) if (MOF[y].get("central_local") or {}).get("central_expenditure_items")]
if CEN_YEARS:
    cy = CEN_YEARS[-1]
    items = (MOF[cy]["central_local"]["central_expenditure_items"] or {})
    EN = {"外交支出": "Foreign affairs", "国防支出": "National defence", "教育支出": "Education",
          "科学技术支出": "Science and technology", "粮油物资储备支出": "Grain, oil and materials reserves",
          "债务付息支出": "Debt interest", "公共安全支出": "Public security",
          "一般公共服务支出": "General public services", "文化旅游体育与传媒支出": "Culture, tourism, sport and media",
          "社会保障和就业支出": "Social security and employment", "卫生健康支出": "Health",
          "农林水支出": "Agriculture, forestry and water", "交通运输支出": "Transport"}
    crows = sorted(([EN.get(k, k), k, yi_to_m(v.get("value_100m")),
                     (v.get("quote") or "")[:110]] for k, v in items.items()
                    if isinstance(v, dict) and v.get("value_100m")),
                   key=lambda r: -(r[2] or 0))
    cen_own = M(cy, "central_local", "central_expenditure_own")
    for r in crows:
        r.insert(3, (r[2] / cen_own * 100) if cen_own else None)
    bl += [B.section("What the central level itself spends on",
                     "The budget report itemises the CENTRAL government's own spending (中央本级支出) — a "
                     "different and much smaller perimeter than the national functions above, because most "
                     "spending happens at provincial level out of transfers. This is the only place defence "
                     "appears as a line in the fiscal accounts."),
           B.rank(f"Central-level expenditure by item, {cy}",
                  [{"name": r[0], "value": r[2]} for r in crows], unit="CN¥m", width="g2"),
           B.table(f"Central government's own spending, {cy}",
                   ["Item", "MOF line (中文)", "CN¥m", "% of central own spend", "As printed"],
                   crows, fmt=["s", "s", "int", "d1", "s"], width="g2",
                   foot=f"Central own spending was {CT(cen_own)} in {cy}, "
                        f"{P(cen_own/tot.get(cy, 1)*100) if tot.get(cy) else '—'} of national general public "
                        f"budget expenditure; the rest of the central budget goes out as transfers to the "
                        f"provinces. MOF itemises only the items shown.")]

# ------------------------------------------------------- the department register
bodies = SC.get("bodies") or []
if bodies:
    ORDER = ["国务院办公厅", "国务院组成部门", "国务院直属特设机构", "国务院直属机构", "国务院办事机构",
             "国务院直属事业单位", "国务院部委管理的国家局"]
    key = lambda b: (ORDER.index(b.get("type_zh")) if b.get("type_zh") in ORDER else 99, b.get("name_zh") or "")
    brows = [[b.get("name_en"), b.get("name_zh"), b.get("type"), b.get("type_zh")]
             for b in sorted(bodies, key=key)]
    counts = SC.get("counts_by_type") or {}
    bl += [B.section("The institutions, for the record",
                     "The State Council's own organisation register. None of these bodies has a budget line "
                     "in any national table: each publishes its own 部门预算 separately, and MOF's national "
                     "accounts are organised by function, not by department. The register is here so the "
                     "reader can see the machinery of government even though its spending is not "
                     "published department by department."),
           B.table(f"State Council bodies ({len(bodies)})",
                   ["Body", "中文", "Type", "类别"], brows, fmt=["s", "s", "s", "s"], width="g1",
                   foot="Counts by category: "
                        + "; ".join(f"{k} {v}" for k, v in counts.items())
                        + f". Source: {SC.get('publisher','')} — {SC.get('source_url','')}. "
                        + (SC.get("name_en_note") or ""))]

bl.append(B.html('<div class="card"><h3>Named gap — a ministry-by-ministry budget table</h3>'
                 '<div class="note">There is no national table of Chinese government spending by ministry. '
                 'Central departments publish their own 部门预算 and 部门决算 books each year on their own '
                 'websites, one PDF per department, with no common machine-readable release and no national '
                 'total; provincial departments do the same at provincial level. MOF\'s national accounts are '
                 'organised by <i>function</i> (the segment used on this page) and by level of government '
                 '(central / local), never by department. Nothing on this tab estimates a ministry budget, '
                 'and the register above carries no money column for that reason.</div></div>'))

write_web("ministries", extra={"blocks": bl}, coverage={"start": DET[0], "end": LAST},
          sources=sources("cn_mof", "cn_politics"),
          notes=[
              "China publishes no ministry-level expenditure table. The segment on this tab is the budget "
              "FUNCTION, which is what MOF publishes nationally; the State Council department register is "
              "shown separately and carries no spending figures because none are published as one table.",
              COV_NOTE.replace("<b>", "").replace("</b>", ""),
              GDP_NOTE,
              "Function names changed twice in the period: 医疗卫生支出 → 医疗卫生与计划生育支出 → 卫生健康支出 "
              "(health), 文化体育与传媒支出 → 文化旅游体育与传媒支出 (culture), 农林水事务支出 → 农林水支出 and "
              "城乡社区事务支出 → 城乡社区支出. Each is charted as one continuous series under the current name; "
              "the renaming is MOF's, not a reclassification of what is counted.",
              "住房保障支出 (housing security) was itemised only to 2016 and stops being printed after that; "
              "it is left blank rather than carried forward, and falls into the un-itemised residual.",
              "Growth rates are nominal compound annual growth of the cash allocation, derived here.",
          ])
ckpt_mark("build_ministries", rows=len(NAMED))
