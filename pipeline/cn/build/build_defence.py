"""Defence tab (China) — the defence budget, the one force-size figure China publishes, and a long
list of things it does not.

Two defence-expenditure measures exist and they are NEVER spliced here:
  · 2010–2017 — national defence expenditure as reported to the UN, from the 2019 white paper's
    tables (which also carry the personnel / training / equipment split and China's own GDP ratios);
  · 2018 onwards — the 国防支出 line of the CENTRAL general public budget, as printed in MOF's annual
    budget report to the NPC (outturn for the prior year, budget for the coming one).
They overlap in concept, are compiled differently, and are drawn as separate series with a visible
break. SIPRI's ratio (World Bank republication) is a third, labelled, cross-check line.
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import raw_data, yi_to_m, wb, sources
from common import write_web, ckpt_mark, WEB
import blocks as B

D = raw_data("cn_defence", {}) or {}
MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
BR = D.get("budget_reports") or {}
ES = D.get("expenditure_series") or {}
T2 = D.get("white_paper_2019_table2_composition") or {}
T3 = D.get("white_paper_2019_table3_ratios") or {}
WP = D.get("white_paper_2019") or {}
PK = D.get("peacekeeping") or {}
CEN = D.get("census_2020_servicemen") or {}
NA = D.get("not_available") or []
try:
    GDP = json.load(open(os.path.join(WEB, "_basis.json"))).get("gdp") or {}
except Exception:
    GDP = {}

YRS = [str(y) for y in range(min(int(y) for y in ES), max(int(y) for y in ES) + 1)]
WP_YEARS = [y for y in YRS if (ES.get(y) or {}).get("defence_100m_yuan")]           # 2010–2017
CB_YEARS = [y for y in YRS if (ES.get(y) or {}).get("central_budget_actual_100m_yuan")]  # 2018–…
BUD_YEARS = [y for y in YRS if (ES.get(y) or {}).get("central_budget_100m_yuan")]
LAST_OUT = CB_YEARS[-1]
BUDGET_YEAR = BUD_YEARS[-1]

wp_exp = [yi_to_m((ES.get(y) or {}).get("defence_100m_yuan")) for y in YRS]
cb_exp = [yi_to_m((ES.get(y) or {}).get("central_budget_actual_100m_yuan")) for y in YRS]
cb_bud = [yi_to_m((ES.get(y) or {}).get("central_budget_100m_yuan")) for y in YRS]
bud_growth = {y: (ES.get(y) or {}).get("central_budget_growth_pct") for y in YRS}

# official ratios (white paper, China's own) and derived ratios (this tab)
off_gdp = [(T3.get(y) or {}).get("defence_pct_of_gdp") or (ES.get(y) or {}).get("defence_pct_of_gdp")
           for y in YRS]
off_fisc = [(T3.get(y) or {}).get("defence_pct_of_fiscal_expenditure")
            or (ES.get(y) or {}).get("defence_pct_of_fiscal_expenditure") for y in YRS]


def mof_exp(year):
    v = ((MOF.get(str(year)) or {}).get("expenditure") or {}).get("total")
    return yi_to_m(v.get("value_100m")) if isinstance(v, dict) else None


# Derived ratios are computed SEPARATELY for each measure, so no line ever crosses the 2017/2018
# join: the UN-reported series gets its own ratio and the central-budget series gets its own.
def ratio(arr, denom):
    return [None if (v is None or not denom(y)) else v / denom(y) * 100 for v, y in zip(arr, YRS)]


gdp_of = lambda y: GDP.get(y)
der_gdp_wp, der_gdp_cb = ratio(wp_exp, gdp_of), ratio(cb_exp, gdp_of)
der_fisc_wp, der_fisc_cb = ratio(wp_exp, mof_exp), ratio(cb_exp, mof_exp)
# one column per row for the full-statement table: exactly one measure exists in any given year
der_gdp = [a if a is not None else b for a, b in zip(der_gdp_wp, der_gdp_cb)]
der_fisc = [a if a is not None else b for a, b in zip(der_fisc_wp, der_fisc_cb)]
sipri = {str(p["t"]): p["v"] for p in wb("MS.MIL.XPND.GD.ZS")}
sipri_a = [sipri.get(y) for y in YRS]

# personnel / training / equipment split, 2010–2017
T2Y = sorted(T2)
pers = [yi_to_m((T2.get(y) or {}).get("personnel_100m_yuan")) for y in T2Y]
trai = [yi_to_m((T2.get(y) or {}).get("training_sustainment_100m_yuan")) for y in T2Y]
equi = [yi_to_m((T2.get(y) or {}).get("equipment_100m_yuan")) for y in T2Y]
pers_p = [(T2.get(y) or {}).get("personnel_pct") for y in T2Y]
trai_p = [(T2.get(y) or {}).get("training_sustainment_pct") for y in T2Y]
equi_p = [(T2.get(y) or {}).get("equipment_pct") for y in T2Y]
T2_SUSPECT = [y for y in T2Y if (T2.get(y) or {}).get("suspect")]

F = WP.get("fields") or {}
iL = YRS.index(LAST_OUT)
iB = YRS.index(BUDGET_YEAR)
i17 = YRS.index(WP_YEARS[-1])
cagr = ((cb_exp[iL] / cb_exp[YRS.index(CB_YEARS[0])]) ** (1 / (int(LAST_OUT) - int(CB_YEARS[0]))) - 1) * 100 \
    if cb_exp[YRS.index(CB_YEARS[0])] else None


def CT(x, dp=2):
    return "—" if x is None else f"CN¥{x/1e6:,.{dp}f}tn"


def CB(x, dp=0):
    return "—" if x is None else f"CN¥{x/1000:,.{dp}f}bn"


def P(x, dp=2):
    return "—" if x is None else f"{x:,.{dp}f}%"


def V(x, dp=1):
    return None if x is None else f"{x:,.{dp}f}"


def NM(x):
    return "—" if x is None else f"{x:,.0f}"


BASIS_NOTE = (
    f"<b>Two different measures, never joined.</b> {WP_YEARS[0]}–{WP_YEARS[-1]} is China's national "
    f"defence expenditure as reported to the United Nations, transcribed from the tables in the 2019 "
    f"defence white paper. {CB_YEARS[0]} onwards is the 国防支出 line of the <i>central</i> general public "
    f"budget in MOF's annual report to the NPC. They overlap in concept but are compiled differently, "
    f"and the white-paper series stopped after {WP_YEARS[-1]}, so they are drawn as separate lines with "
    f"a break rather than spliced into one.")
GDP_NOTE = (
    f"Two GDP ratios are shown. The white paper's own printed ratio ({T3[min(T3)]['year']}–"
    f"{T3[max(T3)]['year']}) is China's official figure. Everything else is derived on this tab: "
    f"defence expenditure divided by the World Bank's republication of NBS nominal GDP for the same "
    f"calendar year ({LAST_OUT}: CN¥{GDP.get(LAST_OUT, 0)/1e6:,.1f} trillion), and by MOF's national "
    f"general public budget expenditure for the fiscal-share line. SIPRI's ratio is a third measure on "
    f"a wider definition (it adds items China books outside 国防支出) and is labelled wherever it appears.")

verdict = (
    f"The {BUDGET_YEAR} defence budget is <b>{CB(cb_bud[iB])}</b>, up "
    f"<b>{P(bud_growth.get(BUDGET_YEAR), 1)}</b> on the year — the figure MOF puts to the National "
    f"People's Congress as the 国防支出 line of the central budget. The {LAST_OUT} outturn was "
    f"<b>{CB(cb_exp[iL])}</b>, <b>{P(der_gdp_cb[iL])} of GDP</b> and <b>{P(der_fisc_cb[iL])}</b> of all "
    f"general public budget spending on this tab's own arithmetic. China's own last published ratio, in "
    f"the 2019 white paper, was <b>{P(F.get('defence_pct_gdp_2017', {}).get('value'))} of GDP</b> for "
    f"2017 against <b>{P(F.get('defence_pct_fiscal_2017', {}).get('value'))}</b> of fiscal spending — "
    f"down from {P(F.get('defence_pct_gdp_1979_peak', {}).get('value'))} and "
    f"{P(F.get('defence_pct_fiscal_1979', {}).get('value'))} in 1979. SIPRI, on a wider definition, puts "
    f"{LAST_OUT if sipri.get(LAST_OUT) else max(sipri, default='')} at "
    f"<b>{P(sipri.get(LAST_OUT) or sipri.get(max(sipri, default='')))} of GDP</b>. "
    f"Cash spending has compounded at <b>{P(cagr, 1)} a year</b> since {CB_YEARS[0]}. "
    f"Force size is published once and once only: <b>{NM(F.get('active_strength_ceiling', {}).get('value'))}</b> "
    f"active personnel after the {NM(F.get('reduction_300k', {}).get('value'))} cut announced in 2015, and the "
    f"2020 census counted <b>{NM(CEN.get('value'))}</b> serving military personnel — the two agree. "
    f"Beyond that, nothing: no order of battle, no equipment inventory, no conscription intake, no "
    f"warhead count, and no per-service strength. That is stated policy, not a gap in this dataset, and "
    f"nothing here is inferred to fill it."
)

bl = [
    B.verdict(f"Defence, {BUDGET_YEAR}", verdict),
    B.kpis([
        B.kpi(f"{BUDGET_YEAR} defence budget", V(cb_bud[iB] / 1000, 0), unit="CN¥bn", asof=BUDGET_YEAR,
              delta=bud_growth.get(BUDGET_YEAR), delta_note="YoY"),
        B.kpi(f"{LAST_OUT} outturn", V(cb_exp[iL] / 1000, 0), unit="CN¥bn", asof=LAST_OUT),
        B.kpi("% of GDP (derived)", V(der_gdp_cb[iL], 2), unit="%", asof=LAST_OUT),
        B.kpi("% of budget spending (derived)", V(der_fisc_cb[iL], 2), unit="%", asof=LAST_OUT),
        B.kpi("SIPRI % of GDP", V(sipri.get(max(sipri, default="")), 2), unit="%",
              asof=max(sipri, default=""), color="var(--amber)"),
        B.kpi(f"Growth since {CB_YEARS[0]}", V(cagr), unit="% p.a.", asof=LAST_OUT),
        B.kpi("Active personnel", NM(F.get("active_strength_ceiling", {}).get("value")), asof="2019 white paper"),
        B.kpi("Equipment share of spending", V(equi_p[-1] if equi_p else None), unit="%",
              asof=T2Y[-1] if T2Y else ""),
    ]),

    B.section("The defence budget", BASIS_NOTE.replace("<b>", "").replace("</b>", "")),
    B.line("Defence expenditure, the two published measures", YRS,
           [B.s(f"National defence expenditure, UN report ({WP_YEARS[0]}–{WP_YEARS[-1]})", wp_exp, "#39a0ed"),
            B.s(f"Central budget 国防支出, outturn ({CB_YEARS[0]}–{LAST_OUT})", cb_exp, "#ef3340"),
            B.s("Central budget 国防支出, budgeted", cb_bud, "#94a3b8")],
           unit="CN¥m", width="g2", height=300, x_every=1, note=BASIS_NOTE),
    B.line("Defence as a share of GDP", YRS,
           [B.s("China's own published ratio (white paper)", off_gdp, "#39a0ed"),
            B.s("Derived: UN-reported measure ÷ GDP", der_gdp_wp, "#22d3ee"),
            B.s("Derived: central budget 国防支出 ÷ GDP", der_gdp_cb, "#ef3340"),
            B.s("SIPRI, wider definition (World Bank republication)", sipri_a, "#f0a832")],
           unit="%", width="g2", height=300, x_every=1, note=GDP_NOTE),
    B.line("Defence as a share of the general public budget", YRS,
           [B.s("China's own published ratio (white paper)", off_fisc, "#39a0ed"),
            B.s("Derived: UN-reported measure ÷ national budget spending", der_fisc_wp, "#22d3ee"),
            B.s("Derived: central budget 国防支出 ÷ national budget spending", der_fisc_cb, "#ef3340")],
           unit="%", width="g2", height=300, x_every=1,
           note="Each derived line is computed from its own expenditure measure and stops where that "
                "measure stops, so nothing crosses the 2017/2018 break. The white paper's own ratio is "
                "against total state fiscal expenditure while the derived lines use MOF's national general "
                "public budget expenditure, which is why the blue and cyan lines do not coincide. The fall "
                "in the share is arithmetic, not restraint: social spending grew faster."),
    B.bar("Budget against outturn", [y for y in YRS if cb_bud[YRS.index(y)] or cb_exp[YRS.index(y)]],
          [B.s("Budgeted", [cb_bud[YRS.index(y)] for y in YRS if cb_bud[YRS.index(y)] or cb_exp[YRS.index(y)]], "#94a3b8"),
           B.s("Outturn", [cb_exp[YRS.index(y)] for y in YRS if cb_bud[YRS.index(y)] or cb_exp[YRS.index(y)]], "#ef3340")],
          unit="CN¥m", width="g2", height=290, stacked=False, x_every=1,
          foot="MOF reports the defence line as completed at or within 100% of budget in every year "
               "published; the two bars are near-identical by construction."),
]

if T2Y:
    bl += [
        B.section("What the money was spent on, 2010–2017",
                  "The only category breakdown China has ever published. It appeared in the 2019 defence "
                  "white paper as a table of images, was transcribed and reconciled row by row, and has "
                  "not been published for any year since — the post-2017 budget is a single line."),
        B.bar("Defence expenditure by category", T2Y,
              [B.s("Personnel (人员生活费)", pers, "#39a0ed"),
               B.s("Training and sustainment (训练维持费)", trai, "#38c793"),
               B.s("Equipment (装备费)", equi, "#ef3340")],
              unit="CN¥m", width="g2", height=290, x_every=1,
              foot="Transcribed from the white paper's table 2 image; each row reconciled against its "
                   "printed total"
                   + (f". {len(T2_SUSPECT)} row(s) flagged suspect: {', '.join(T2_SUSPECT)}."
                      if T2_SUSPECT else " — all rows tie out.")),
        B.line("The category mix", T2Y,
               [B.s("Personnel", pers_p, "#39a0ed"), B.s("Training and sustainment", trai_p, "#38c793"),
                B.s("Equipment", equi_p, "#ef3340")],
               unit="%", width="g2", height=290, x_every=1,
               note="Shares as printed in the white paper, not recomputed. Equipment overtook personnel "
                    "during this period — the measurable signature of the modernisation programme."),
        B.table("Defence expenditure by category, CN¥ million",
                ["Year", "Personnel", "Training & sustainment", "Equipment", "Total",
                 "Personnel %", "Training %", "Equipment %", "% of GDP (printed)", "% of fiscal (printed)"],
                [[y, pers[i], trai[i], equi[i], yi_to_m((T2.get(y) or {}).get("total_100m_yuan")),
                  pers_p[i], trai_p[i], equi_p[i],
                  (T3.get(y) or {}).get("defence_pct_of_gdp"),
                  (T3.get(y) or {}).get("defence_pct_of_fiscal_expenditure")]
                 for i, y in enumerate(T2Y)],
                fmt=["s", "int", "int", "int", "int", "d1", "d1", "d1", "d2", "d2"], width="g1",
                foot="2019 defence white paper, tables 2 and 3, transcribed from image. The last two "
                     "columns are China's own printed ratios, not derived here."),
    ]

# ------------------------------------------------------------- force and reform
fact_rows = []
for k, f in F.items():
    if not isinstance(f, dict) or f.get("value") is None:
        continue
    unit = f.get("unit") or ""
    val = (f"{f['value']:,.0f}" if unit in ("people", "commands") else
           f"{f['value']:,.2f}%" if unit == "%" else f"{f['value']:,.0f} {unit}")
    fact_rows.append([f.get("label"), f.get("label_zh"), val, (f.get("quote") or "")[:160]])
if CEN.get("value"):
    fact_rows.append([CEN.get("label"), CEN.get("label_zh"), f"{CEN['value']:,.0f}",
                      (CEN.get("quote") or "")[:160]])
if fact_rows:
    bl += [B.section("Force size and the 2016 reform, as officially stated",
                     "Every row is a figure China itself printed, with the sentence it came from. The "
                     "2019 white paper and the 2020 census are the only two official sources for the size "
                     "of the PLA, and they agree at 2 million."),
           B.table("Published force and reform figures",
                   ["What was published", "中文", "Figure", "In the source's own words"],
                   fact_rows, fmt=["s", "s", "s", "s"], width="g1",
                   foot=f"2019 white paper 《新时代的中国国防》 — {WP.get('source_url','')} · "
                        f"2020 census — {CEN.get('publisher','')}, {CEN.get('source_url','')}. "
                        + (CEN.get("note") or ""))]

# ------------------------------------------------------------------ peacekeeping
pk_rows = []
for key, blk in PK.items():
    if not isinstance(blk, dict):
        continue
    for k, f in (blk.get("fields") or {}).items():
        if isinstance(f, dict) and f.get("value") is not None:
            pk_rows.append([f.get("label"), f"{f['value']:,.0f}", f.get("unit"),
                            blk.get("title") or key, (f.get("quote") or "")[:140]])
missions = ((PK.get("missions_2018") or {}).get("missions")) or []
if pk_rows:
    bl += [B.section("Peacekeeping",
                     "The one area of military activity China documents in detail, because it is a "
                     "diplomatic asset. Figures from the 2019 defence white paper and the 2020 "
                     "peacekeeping white paper."),
           B.table("UN peacekeeping, as published",
                   ["What was published", "Figure", "Unit", "Source", "In the source's own words"],
                   pk_rows, fmt=["s", "s", "s", "s", "s"], width="g2" if missions else "g1")]
if missions:
    mrows = sorted(([m.get("mission_en"), m.get("mission_zh"), m.get("since"), m.get("personnel_total"),
                     "; ".join(f"{u.get('unit_zh')} {u.get('personnel')}" for u in (m.get("units") or []))]
                    for m in missions), key=lambda r: -(r[3] or 0))
    bl.append(B.table(f"Deployments as at {(PK.get('missions_2018') or {}).get('as_of', '')}",
                      ["Mission", "中文", "Since", "Personnel", "Units"],
                      mrows, fmt=["s", "s", "s", "int", "s"], width="g2",
                      foot="2019 white paper table 8, transcribed from image — "
                           + ((PK.get("missions_2018") or {}).get("image_url") or "")))

# ------------------------------------------------------------------ the full series
rows = [[y, wp_exp[i], cb_exp[i], cb_bud[i], bud_growth.get(y), off_gdp[i], der_gdp[i], sipri_a[i],
         off_fisc[i], der_fisc[i], mof_exp(y)] for i, y in enumerate(YRS)]
bl += [
    B.section("The full series"),
    B.table("Defence expenditure, CN¥ million",
            ["Year", "UN-reported (white paper)", "Central budget outturn", "Central budget, budgeted",
             "Budget growth %", "% GDP printed", "% GDP derived", "SIPRI % GDP",
             "% fiscal printed", "% fiscal derived", "Memo: national budget expenditure"],
            rows, fmt=["s", "int", "int", "int", "d1", "d2", "d2", "d2", "d2", "d2", "int"], width="g1",
            foot="The derived columns are computed from whichever measure that row carries — the "
                 "UN-reported figure to 2017, the central budget outturn from 2018 — never from a blend. "
                 + BASIS_NOTE.replace("<b>", "").replace("</b>", "").replace("<i>", "").replace("</i>", "")
                 + " " + GDP_NOTE),

    B.section("What China does not publish"),
    B.html('<div class="card"><h3>Not published — stated policy, not a missing fetch</h3><div class="note"><ul>'
           + "".join(f"<li>{n}</li>" for n in NA) +
           '</ul><p>Nothing on this tab is filled from a defence-trade estimate, a think-tank order of '
           'battle or a press report. Where China publishes no number, this page shows none.</p>'
           '</div></div>'),
]

write_web("defence", extra={"blocks": bl}, coverage={"start": YRS[0], "end": BUDGET_YEAR},
          sources=sources("cn_defence", "cn_mof", "cn_macro"),
          notes=[
              BASIS_NOTE.replace("<b>", "").replace("</b>", "").replace("<i>", "").replace("</i>", ""),
              GDP_NOTE,
              "The personnel / training / equipment split and the printed GDP and fiscal ratios are "
              "transcribed from images in the 2019 defence white paper; each row was reconciled against "
              "its printed total by the raw lane and carries its check result."
              + (f" Rows flagged suspect: {', '.join(T2_SUSPECT)}." if T2_SUSPECT else " No row failed."),
              "SIPRI's military-expenditure ratio (World Bank indicator MS.MIL.XPND.GD.ZS) is an external "
              "estimate on a wider definition than 国防支出 and is labelled as such wherever it appears; it "
              "is never merged into the Chinese series.",
              "Force strength: the 2019 white paper's 2 million active personnel and the 2020 census's "
              "2,000,000 serving military personnel are the only two official figures. No per-service, "
              "reserve or paramilitary strength is published.",
          ] + NA)
ckpt_mark("build_defence", rows=len(YRS))
