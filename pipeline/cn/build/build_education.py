"""Education tab (China) -- enrolment stage by stage from the NBS communiqué, the gross enrolment
ratios and spending shares the World Bank republishes, the research and patent output the system is
built to produce, and the 2010 census cut of schooling by ethnic group. Literacy is summarised here
and mapped province by province on the Languages tab."""
import sys, os, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import wb, years, align, sources, notes, raw_data, cq_series, cq_years
from common import write_web, ckpt_mark
import blocks as B


def wb2(ind):
    """Second World Bank batch (cn_macro2); empty list if that file has not landed."""
    d = raw_data("cn_macro2", {}) or {}
    pts = [p for p in ((d.get(ind) or {}).get("points") or []) if p.get("v") is not None]
    return sorted(pts, key=lambda p: str(p["t"]))


HAVE2 = bool(raw_data("cn_macro2"))
L = lambda p: p[-1]["v"] if p else None
T = lambda p: str(p[-1]["t"]) if p else ""
V = lambda x, d=1: None if x is None else f"{x:,.{d}f}"
D = lambda p, n=1: None if L(p) is None else L(p) / n   # safe last-value ÷ scale

# --------------------------------------------------------------- enrolment, NBS communiqué
STAGES = [("Kindergarten", "kindergarten_enrolment_10k", "#f0a832"),
          ("Primary", "primary_enrolment_10k", "#39a0ed"),
          ("Junior secondary", "junior_secondary_enrolment_10k", "#38c793"),
          ("Senior secondary", "senior_secondary_enrolment_10k", "#a78bfa"),
          ("Undergraduate / junior college", "higher_education_enrolment_10k", "#ef3340"),
          ("Postgraduate", "postgraduate_enrolment_10k", "#f472b6")]
enr = {lab: cq_series(f)[0] for lab, f, _ in STAGES}
COL = {lab: c for lab, _, c in STAGES}
CY = cq_years()
ss_rate, _ = cq_series("senior_secondary_gross_enrolment_pct")
total_enr = [sum((next((p["v"] for p in enr[lab] if p["t"] == y), 0) or 0) for lab, _, _ in STAGES) for y in CY]

# --------------------------------------------------------------- World Bank ratios and spending
pre, prm, sec, ter = wb2("SE.PRE.ENRR"), wb2("SE.PRM.ENRR"), wb2("SE.SEC.ENRR"), wb2("SE.TER.ENRR")
slife, pcmp = wb2("SE.SCH.LIFE"), wb2("SE.PRM.CMPT.ZS")
xgdp, xgov = wb("SE.XPD.TOTL.GD.ZS"), wb2("SE.XPD.TOTL.GB.ZS")

# --------------------------------------------------------------- research output
rd, _ = cq_series("rd_expenditure_100m")
rdp, _ = cq_series("rd_pct_gdp")
pat_inv, _ = cq_series("invention_patents_granted_10k")
pat_all, _ = cq_series("patents_granted_10k")
rd_wb, res_wb, pat_wb = wb2("GB.XPD.RSDV.GD.ZS"), wb2("SP.POP.SCIE.RD.P6"), wb2("IP.PAT.RESD")

# --------------------------------------------------------------- literacy
LIT = raw_data("cn_literacy", {}) or {}
cq_lit = LIT.get("national_rate_communique") or {}
n20 = LIT.get("national_2020") or {}
adlit = wb("SE.ADT.LITR.ZS")

# --------------------------------------------------------------- MOF education line
MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
mof_e = sorted((y, ((MOF[y].get("expenditure") or {}).get("教育支出") or {}).get("value_100m"))
               for y in MOF if str(y).isdigit())
mof_e = [(y, v * 100.0) for y, v in mof_e if v is not None]      # 亿元 -> CN¥m

# --------------------------------------------------------------- schooling by ethnic group (2010)
E10 = raw_data("cn_ethnic_2010", {}) or {}
edu = collections.defaultdict(dict)
enm = {}
for r in E10.get("ethnic_education_sex", []):
    edu[r["ethnic_zh"]][r["edu_en"]] = r["total"]
    enm[r["ethnic_zh"]] = r["ethnic_en"]
UPPER = ["Senior secondary", "College (3-year)", "University (bachelor)", "Postgraduate"]


def eshare(g, *levels):
    base = edu[g].get("Population aged 6 and over")
    return None if not base else sum(edu[g].get(l) or 0 for l in levels) / base * 100


eth = sorted([{"name": enm[g], "value": eshare(g, *UPPER)} for g in edu
              if g != "总计" and eshare(g, *UPPER) is not None], key=lambda r: -r["value"])
eth_nat = eshare("总计", *UPPER)
eth_never = sorted([(enm[g], eshare(g, "Never attended school")) for g in edu
                    if g != "总计" and eshare(g, "Never attended school") is not None], key=lambda r: -r[1])

hi = L(enr["Undergraduate / junior college"])
verdict = (
    (f"China keeps <b>{total_enr[-1] / 1e6:,.0f} million</b> people in the school stages the NBS "
     f"communiqué counts ({CY[-1]}) — <b>{hi/1e6:,.1f} million</b> of them undergraduates and "
     f"junior-college students, up from "
     f"{enr['Undergraduate / junior college'][0]['v']/1e6:,.1f} million in "
     f"{enr['Undergraduate / junior college'][0]['t']}, and "
     f"<b>{L(enr['Postgraduate'])/1e6:,.2f} million</b> postgraduates. " if hi and total_enr else "")
    + (f"<b>{L(ss_rate):.0f}%</b> of the age group now reach senior secondary school" if ss_rate else "")
    + (f" and the tertiary gross enrolment ratio is <b>{L(ter):.0f}%</b> ({T(ter)})" if ter else "")
    + (". " if ss_rate or ter else "")
    + (f"Government spends <b>{L(xgdp):.1f}% of GDP</b> on education ({T(xgdp)})" if xgdp else "")
    + (f", <b>{L(xgov):.1f}%</b> of all government spending" if xgov else "")
    + (". " if xgdp else "")
    + (f"The output side is where the money shows: R&amp;D spending of <b>CN¥{L(rd)/1e6:,.2f} trillion</b>, "
       f"<b>{L(rdp):.1f}% of GDP</b> ({T(rd)}), and <b>{L(pat_inv)/1e3:,.0f} thousand</b> invention patents "
       f"granted in the year. " if rd and rdp and pat_inv else "")
    + (f"Illiteracy among people aged 15 and over is down to <b>{n20.get('illiterate_pct_total')}%</b> "
       f"(2020 census tabulation), from {cq_lit.get('illiterate_rate_pct_2010')}% on the communiqué's "
       f"whole-population basis in 2010." if n20.get("illiterate_pct_total") else "")
)

bl = [
    B.verdict(f"Education, {CY[-1] if CY else ''}", verdict),
    B.kpis([k for k in [
        B.kpi("In the counted stages", V(total_enr[-1] / 1e6, 0) if total_enr else None, unit="m people",
              asof=CY[-1] if CY else ""),
        B.kpi("Undergraduates / junior college", V((hi or 0) / 1e6), unit="m",
              asof=T(enr["Undergraduate / junior college"])),
        B.kpi("Postgraduates", V((L(enr["Postgraduate"]) or 0) / 1e6, 2), unit="m", asof=T(enr["Postgraduate"])),
        B.kpi("Reach senior secondary", V(L(ss_rate), 0), unit="% gross", asof=T(ss_rate)),
        B.kpi("Tertiary enrolment ratio", V(L(ter), 0), unit="% gross", asof=T(ter)),
        B.kpi("Education spending", V(L(xgdp)), unit="% of GDP", asof=T(xgdp)),
        B.kpi("Share of government spending", V(L(xgov)), unit="%", asof=T(xgov)),
        B.kpi("R&D spending", V(L(rdp)), unit="% of GDP", asof=T(rdp)),
        B.kpi("Researchers", V(L(res_wb), 0), unit="per million people", asof=T(res_wb)),
        B.kpi("Invention patents granted", V(D(pat_inv, 1e3), 0), unit="thousand", asof=T(pat_inv)),
        B.kpi("Adult literacy", V(L(adlit)), unit="%", asof=T(adlit)),
        B.kpi("Illiteracy, aged 15+", f"{n20.get('illiterate_pct_total')}" if n20.get("illiterate_pct_total") else None,
              unit="%", asof="2020 census", invert=True),
    ] if k and k["value"] is not None]),
]

if CY and enr["Primary"]:
    bl += [B.section("Who is in school",
                     "Enrolment stage by stage, from each year's NBS Statistical Communiqué. The shape of the "
                     "stack is demography, not policy: the kindergarten and primary blocks are shrinking with "
                     "the birth cohorts while higher education keeps growing."),
           B.bar("Enrolment by stage", CY, [B.s(lab, align(enr[lab], CY), COL[lab]) for lab, _, _ in STAGES],
                 unit="people", width="g2", height=290, x_every=1,
                 note="Stacked, and NOT the whole education system: the communiqué prints regular senior "
                      "high (普通高中) but not secondary vocational enrolment, and no adult or special "
                      "education, so the stack understates the total. Postgraduates and undergraduates are "
                      "separate figures in the communiqué and do not overlap."),
           B.line("Enrolment by stage, each on its own line", CY,
                  [B.s(lab, align(enr[lab], CY), COL[lab]) for lab, _, _ in STAGES],
                  unit="people", width="g2", height=290, x_every=1, zero=False)]
if ss_rate:
    bl.append(B.line("Gross enrolment ratio, senior secondary", CY,
                     [B.s("Senior secondary", align(ss_rate, CY), "#a78bfa")], unit="%",
                     width="g2", height=250, zero=False, x_every=1,
                     note="Gross ratio: enrolment at the stage over the population of the official age group, "
                          "so it can exceed 100% when over-age pupils are enrolled."))
if ter:
    RY = years(pre, prm, sec, ter, start=1970)
    bl += [B.section("How far a cohort goes",
                     "The World Bank's gross enrolment ratios, republishing Ministry of Education returns. "
                     "Primary was effectively universal by the 1990s; the whole gain since is at the top of "
                     "the ladder."),
           B.line("Gross enrolment ratio by stage", RY,
                  [B.s("Pre-primary", align(pre, RY), "#f0a832"), B.s("Primary", align(prm, RY), "#39a0ed"),
                   B.s("Secondary", align(sec, RY), "#38c793"), B.s("Tertiary", align(ter, RY), "#ef3340")],
                  unit="%", width="g2", height=280,
                  note="The secondary series stops in 2012 and the primary-completion series in 2010 — the "
                       "World Bank's gap, not this platform's.")]
if slife:
    SY = years(slife, start=1970)
    bl.append(B.line("Expected years of schooling", SY,
                     [B.s("Primary to tertiary, both sexes", align(slife, SY), "#a78bfa")], unit="years",
                     width="g2", height=250, zero=False,
                     note="School life expectancy: the years of schooling a child entering the system today can "
                          "expect. The series ends in 2010 — UNESCO has not published a newer value for China."))

bl.append(B.section("What it costs",
                    "Public spending on education, as a share of the economy and of the budget."))
if xgdp:
    XY = years(xgdp, xgov, start=1995)
    bl.append(B.line("Government expenditure on education", XY,
                     [B.s("% of GDP", align(xgdp, XY), "#ef3340"),
                      B.s("% of all government spending", align(xgov, XY), "#39a0ed")],
                     unit="%", width="g2", height=270, zero=False,
                     note="Two different denominators on one axis: the red line is the economy, the blue line "
                          "is the budget. China's 4%-of-GDP target for education was first set in 1993 and "
                          "first met in 2012."))
if mof_e:
    bl.append(B.bar("Central and local budget: education expenditure", [y for y, _ in mof_e],
                    [B.s("教育支出", [v for _, v in mof_e], "#38c793")], unit="CN¥m",
                    width="g2", height=250, stacked=False, x_every=1,
                    note="Ministry of Finance budget-execution reports. Only the years whose report itemised "
                         "the education line appear — recent reports print a shorter list of functions, so "
                         "this series stops where MOF stopped itemising it, not where spending stopped."))

if rd:
    bl += [B.section("What the system is built to produce",
                     "Research spending and patents are the output the education build-out is aimed at."),
           B.line("R&D expenditure", CY, [B.s("R&D spending", align(rd, CY), "#ef3340")], unit="CN¥m",
                  width="g2", height=260, area=True, x_every=1),
           B.line("R&D intensity", years(rd_wb, rdp, start=1996),
                  [B.s("NBS communiqué", align(rdp, years(rd_wb, rdp, start=1996)), "#ef3340"),
                   B.s("World Bank series", align(rd_wb, years(rd_wb, rdp, start=1996)), "#39a0ed")],
                  unit="% of GDP", width="g2", height=260, zero=False,
                  note="The same national figure from the primary release and the republication — they track "
                       "each other, which is the point of showing both.")]
if res_wb:
    bl.append(B.line("Researchers in R&D", years(res_wb, start=1996),
                     [B.s("Per million people", align(res_wb, years(res_wb, start=1996)), "#a78bfa")],
                     unit="per million", width="g2", height=250))
if pat_inv:
    bl.append(B.line("Patents granted", CY,
                     [B.s("All patents granted", align(pat_all, CY), "#5f6b7c"),
                      B.s("Invention patents granted", align(pat_inv, CY), "#38c793")],
                     unit="count", width="g2", height=260, x_every=1,
                     note="'Invention' patents are the examined, 20-year kind; the all-patents line also counts "
                          "utility models and designs and stops in 2022, where the communiqué stopped printing "
                          "it."))
if pat_wb:
    bl.append(B.line("Patent applications by residents, the longer series",
                     years(pat_wb, start=1985),
                     [B.s("Applications", align(pat_wb, years(pat_wb, start=1985)), "#39a0ed")],
                     unit="count", width="g2", height=250,
                     note="World Bank / WIPO, applications rather than grants; it ends in 2021."))

if n20.get("illiterate_pct_total"):
    bl += [B.section("Literacy",
                     "Summarised here; the province-by-province map and the male/female split are on the "
                     "Languages tab, which holds the census literacy tables."),
           B.table("Illiteracy, the two published bases",
                   ["Basis", "Rate", "People", "Year", "Source"],
                   [["Illiterates over the 15+ population (census tabulation 1-7)",
                     n20.get("illiterate_pct_total"), n20.get("illiterate_total"), 2020, "2020 census"],
                    ["Illiterates over the whole population (communiqué 文盲率)",
                     cq_lit.get("illiterate_rate_pct"), cq_lit.get("illiterate_population"), 2020, "2020 census communiqué"],
                    ["Illiterates over the whole population (communiqué 文盲率)",
                     cq_lit.get("illiterate_rate_pct_2010"), None, 2010, "2010 census communiqué"]],
                   fmt=["s", "d2", "int", "s", "s"], width="g1",
                   foot="Two denominators, both official and both published for 2020 — they are stated here, "
                        "not reconciled. 'Illiterate' is the census definition: aged 15 or over and unable to "
                        "read.")]
if adlit:
    bl.append(B.line("Adult literacy rate", [str(p["t"]) for p in adlit],
                     [B.s("Aged 15 and over", [p["v"] for p in adlit], "#38c793")], unit="%",
                     width="g2", height=230, zero=False,
                     note="World Bank, census years only — five observations in forty years, so the line is a "
                          "series of census points, not an annual measure."))

if eth:
    bl += [B.section("Schooling by ethnic group, 2010 census",
                     f"Share of the population aged 6 and over who reached senior secondary school or beyond. "
                     f"Nationally {eth_nat:.1f}%; Han {eshare('汉族', *UPPER):.1f}%. The Ethnicity tab reads the "
                     f"same census table from the population side."),
           B.rank("Reached senior secondary or above, by ethnic group (2010)", eth, unit="%", width="g1",
                  height=760,
                  note=f"2010 census table 1-4 (the 2020 equivalent is published only as an image this "
                       f"platform has not transcribed). At the other end of the ladder, the groups with the "
                       f"highest share who never attended school are "
                       f"{', '.join(f'{n} {v:.0f}%' for n, v in eth_never[:3])}, against "
                       f"{eshare('总计', 'Never attended school'):.1f}% nationally.")]

gaps = ["<b>Spending per student</b> is published by the Ministry of Education in its annual education-finance "
        "bulletin, which is not machine-readable from this network, so cost per pupil is not shown.",
        "<b>Teachers, schools and pupil-teacher ratios</b> are in the education statistical yearbook, whose "
        "recent editions are scanned images; they are not transcribed here.",
        "<b>The gaokao</b> — entrants, places and pass rates by province — is not published as a single "
        "national series.",
        "<b>Schooling by ethnic group is 2010</b>, the last census whose education tables are HTML; the 2020 "
        "equivalents are JPGs."]
if not mof_e:
    gaps.append("<b>The MOF education budget line</b> was not available when this tab was built.")
bl += [B.section("What this tab cannot show", "Named rather than estimated."),
       B.html('<div class="card"><div class="note">' + "<br>".join(gaps) + "</div></div>")]

write_web("education", extra={"blocks": bl},
          coverage={"start": "1970", "end": max([t for t in [CY[-1] if CY else "", T(ter), T(xgdp)] if t] or [""])},
          sources=sources("cn_communique", "cn_macro", "cn_macro2", "cn_literacy", "cn_ethnic_2010", "cn_mof"),
          notes=["Enrolment by stage, the senior-secondary gross enrolment rate, R&D spending and patents "
                 "granted are from each year's NBS Statistical Communiqué (2018 onward), converted from "
                 "万/亿 units; the raw file keeps the published sentence behind every figure. The stages the "
                 "communiqué prints do not cover secondary vocational, adult or special education, "
                 "so the stage total on this tab is less than total enrolment in China.",
                 "Gross enrolment ratios, expected years of schooling, education spending shares, researchers "
                 "and patent applications are World Bank WDI republications of Chinese Ministry of Education "
                 "and NBS returns (data.stats.gov.cn returns 403 from this network). Several of them end "
                 "early — secondary enrolment in 2012, school life expectancy in 2010 — and are labelled on "
                 "the charts where they do.",
                 "The MOF education line is general public budget expenditure (教育支出) from budget-execution "
                 "reports, which itemise only selected functions each year; the gaps are MOF's.",
                 "Schooling by ethnic group is the 2010 census (table 1-4), the last edition published as HTML. "
                 "Shares are over the population aged 6 and over, computed here from the published counts."]
                + (["cn_macro2 had not landed when this tab was built — enrolment ratios, spending shares, "
                    "researchers and patent applications are absent."] if not HAVE2 else []))
ckpt_mark("build_education", rows=len(CY))
print(f"  education: {len(bl)} blocks, cn_macro2={HAVE2}, ethnic groups={len(eth)}")
