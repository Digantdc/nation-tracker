"""Income tab (China) -- what a person actually takes home, the urban/rural gap that defines Chinese
inequality, what households spend it on, how much of the economy reaches them at all, and the social
insurance and minimum-living-allowance systems underneath. Levels from the NBS communiqué; the
distribution measures are World Bank estimates built on NBS household surveys."""
import sys, os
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

CY = cq_years()
inc, _ = cq_series("disp_income_pc_yuan")
inc_u, _ = cq_series("disp_income_urban_yuan")
inc_r, _ = cq_series("disp_income_rural_yuan")
inc_med, _ = cq_series("disp_income_median_yuan")
inc_g, _ = cq_series("disp_income_real_growth_pct")
cons, _ = cq_series("consumption_pc_yuan")
engel, _ = cq_series("engel_pct")

M = lambda s: {p["t"]: p["v"] for p in s}
UR, RR, ME, IN = M(inc_u), M(inc_r), M(inc_med), M(inc)
ratio = [{"t": y, "v": UR[y] / RR[y]} for y in CY if UR.get(y) and RR.get(y)]              # derived
medmean = [{"t": y, "v": ME[y] / IN[y] * 100} for y in CY if ME.get(y) and IN.get(y)]      # derived

# ------------------------------------------------------------------ the safety net
pen_u, _ = cq_series("pension_urban_employee_10k")
pen_r, _ = cq_series("pension_rural_resident_10k")
pen_t, _ = cq_series("pension_participants_10k")
med_i, _ = cq_series("medical_insurance_participants_10k")
unemp_i, _ = cq_series("unemployment_insurance_participants_10k")
mla_u, _ = cq_series("minimum_living_allowance_urban_10k")
mla_r, _ = cq_series("minimum_living_allowance_rural_10k")

# ------------------------------------------------------------------ distribution and context
gini, top10, bot10 = wb2("SI.POV.GINI"), wb2("SI.DST.10TH.10"), wb2("SI.DST.FRST.10")
D10 = M(top10)
decile_ratio = [{"t": p["t"], "v": D10[p["t"]] / p["v"]} for p in bot10 if D10.get(p["t"]) and p["v"]]
gdp_pc, gdp_pc_usd = wb("NY.GDP.PCAP.CN"), wb("NY.GDP.PCAP.CD")
GP = M(gdp_pc)
reach = [{"t": y, "v": IN[y] / GP[y] * 100} for y in CY if IN.get(y) and GP.get(y)]        # derived

verdict = (
    (f"The average Chinese person had <b>CN¥{L(inc):,.0f}</b> of disposable income in {T(inc)} — about "
     f"CN¥{L(inc)/12:,.0f} a month — growing <b>{L(inc_g):.1f}%</b> in real terms. " if inc and inc_g else "")
    + (f"The median is <b>CN¥{L(inc_med):,.0f}</b>, <b>{L(medmean):.0f}%</b> of the mean, so the average is "
       f"pulled up by the top of the distribution. " if inc_med and medmean else "")
    + (f"The defining gap is not rich and poor but city and countryside: <b>CN¥{L(inc_u):,.0f}</b> urban "
       f"against <b>CN¥{L(inc_r):,.0f}</b> rural, a ratio of <b>{L(ratio):.2f}×</b> — down from "
       f"{ratio[0]['v']:.2f}× in {ratio[0]['t']}. " if ratio else "")
    + (f"Households spend <b>CN¥{L(cons):,.0f}</b> a head and put <b>{L(engel):.1f}%</b> of it on food "
       f"(the Engel coefficient). " if cons and engel else "")
    + (f"Disposable income is <b>{L(reach):.0f}%</b> of GDP per head ({T(reach)}), which is the household "
       f"share of the economy in one number. " if reach else "")
    + (f"On the World Bank's estimates from the NBS household survey the Gini index is <b>{L(gini):.0f}</b> "
       f"and the top tenth takes <b>{L(top10):.1f}%</b> of income against <b>{L(bot10):.1f}%</b> for the "
       f"bottom tenth ({T(gini)})." if gini and top10 and bot10 else "")
)

bl = [
    B.verdict(f"Income, {T(inc)}", verdict),
    B.kpis([k for k in [
        B.kpi("Disposable income per head", V(L(inc), 0), unit="CN¥/yr", asof=T(inc),
              delta=L(inc_g), delta_note="real YoY"),
        B.kpi("Median disposable income", V(L(inc_med), 0), unit="CN¥/yr", asof=T(inc_med)),
        B.kpi("Urban", V(L(inc_u), 0), unit="CN¥/yr", asof=T(inc_u)),
        B.kpi("Rural", V(L(inc_r), 0), unit="CN¥/yr", asof=T(inc_r)),
        B.kpi("Urban ÷ rural", V(L(ratio), 2), unit="×", asof=T(ratio), invert=True),
        B.kpi("Consumption per head", V(L(cons), 0), unit="CN¥/yr", asof=T(cons)),
        B.kpi("Engel coefficient", V(L(engel)), unit="% on food", asof=T(engel), invert=True),
        B.kpi("Income ÷ GDP per head", V(L(reach), 0), unit="%", asof=T(reach)),
        B.kpi("Gini index", V(L(gini), 0), asof=T(gini), invert=True),
        B.kpi("Top 10% income share", V(L(top10)), unit="%", asof=T(top10), invert=True),
        B.kpi("Bottom 10% income share", V(L(bot10)), unit="%", asof=T(bot10)),
        B.kpi("Pension participants", V(D(pen_t, 1e9), 2), unit="bn people", asof=T(pen_t)),
    ] if k and k["value"] is not None]),
]

if inc:
    bl += [B.section("What a person takes home",
                     "Per-head disposable income as the NBS publishes it — national, urban, rural and the "
                     "national median — from each year's Statistical Communiqué."),
           B.line("Disposable income per person", CY,
                  [B.s("Urban residents", align(inc_u, CY), "#39a0ed"),
                   B.s("National", align(inc, CY), "#ef3340"),
                   B.s("National median", align(inc_med, CY), "#f0a832"),
                   B.s("Rural residents", align(inc_r, CY), "#38c793")],
                  unit="CN¥", width="g2", height=290, x_every=1,
                  note="Per person per year, current prices. The median sits below the national mean every "
                       "year — the gap between those two lines is the skew in the distribution."),
           B.line("The urban / rural income ratio", [p["t"] for p in ratio],
                  [B.s("Urban ÷ rural", [p["v"] for p in ratio], "#a78bfa")], unit="×",
                  width="g2", height=250, zero=False, x_every=1,
                  note="Derived here from the two published per-head series, not published as a ratio. It has "
                       "narrowed every year in this window, which is the single most consistent distributional "
                       "trend in the Chinese data."),
           B.bar("Real growth in disposable income per head", CY,
                 [B.s("Real % change", align(inc_g, CY), "#38c793")], unit="%", width="g2", height=250,
                 stacked=False, x_every=1,
                 note="Deflated by the NBS, as published — real, not nominal.")]
if medmean:
    bl.append(B.line("Median as a share of the mean", [p["t"] for p in medmean],
                     [B.s("Median ÷ mean", [p["v"] for p in medmean], "#f472b6")], unit="%",
                     width="g2", height=230, zero=False, x_every=1,
                     note="Derived here. A falling line means the mean is being pulled away by the top of the "
                          "distribution faster than the middle is rising."))

if cons:
    bl += [B.section("What they spend it on",
                     "Consumption per head and the Engel coefficient — the share of household spending that "
                     "goes on food, the oldest measure of how poor a population is."),
           B.line("Consumption expenditure per person", CY,
                  [B.s("Consumption per head", align(cons, CY), "#39a0ed"),
                   B.s("Disposable income per head", align(inc, CY), "#ef3340")],
                  unit="CN¥", width="g2", height=270, x_every=1,
                  note="The gap between the two lines is household saving — persistently around a quarter of "
                       "income, which is the other side of China's investment rate."),
           B.line("Engel coefficient", CY, [B.s("Share of spending on food", align(engel, CY), "#f0a832")],
                  unit="%", width="g2", height=240, zero=False, x_every=1,
                  note="Lower means richer. It ticked up in the pandemic years and has drifted since.")]
if reach:
    bl.append(B.line("How much of the economy reaches households", [p["t"] for p in reach],
                     [B.s("Disposable income ÷ GDP per head", [p["v"] for p in reach], "#a78bfa")],
                     unit="%", width="g2", height=250, zero=False, x_every=1,
                     note="Derived here: communiqué disposable income per head over World Bank GDP per head in "
                          "yuan. Around 43-45%, against roughly 60-70% in most rich economies — the structural "
                          "reason Chinese consumption is a small share of GDP."))

if gini:
    GY = years(gini, top10, bot10, start=1980)
    bl += [B.section("The distribution",
                     "China's own Gini coefficient is published by the NBS only intermittently and is not "
                     "reachable from this network; these are the World Bank's estimates built on the same "
                     "NBS household surveys, and they are survey years, not an annual series."),
           B.line("Gini index", GY, [B.s("Gini", align(gini, GY), "#ef3340")], unit="",
                  width="g2", height=260, zero=False,
                  note="World Bank estimate from the NBS household survey. 0 = perfect equality, 100 = one "
                       "person holds everything. China's rose through the reform era and has edged down since "
                       "the 2008 peak."),
           B.line("Income share of the top and bottom tenth", GY,
                  [B.s("Top 10%", align(top10, GY), "#ef3340"), B.s("Bottom 10%", align(bot10, GY), "#38c793")],
                  unit="%", width="g2", height=260)]
    if decile_ratio:
        bl.append(B.line("Top decile ÷ bottom decile", [p["t"] for p in decile_ratio],
                         [B.s("Ratio", [p["v"] for p in decile_ratio], "#f0a832")], unit="×",
                         width="g2", height=240, zero=False,
                         note="Derived here from the two published shares."))

if pen_u:
    bl += [B.section("The safety net",
                     "Participation in the social insurance systems, and the number of people on the minimum "
                     "living allowance (低保) — China's means-tested income floor."),
           B.bar("Pension participants", CY,
                 [B.s("Urban employee scheme", align(pen_u, CY), "#39a0ed"),
                  B.s("Urban-rural resident scheme", align(pen_r, CY), "#38c793")],
                 unit="people", width="g2", height=270, x_every=1,
                 note="Two separate systems with very different benefit levels: the employee scheme pays a "
                      "wage-linked pension, the resident scheme a flat amount that is a fraction of it. The "
                      "communiqué reports the headcounts, not the payouts."),
           B.line("Insurance participation", CY,
                  [B.s("Basic medical insurance", align(med_i, CY), "#ef3340"),
                   B.s("Pension, urban employees", align(pen_u, CY), "#39a0ed"),
                   B.s("Pension, urban-rural residents", align(pen_r, CY), "#38c793"),
                   B.s("Unemployment insurance", align(unemp_i, CY), "#f0a832")],
                  unit="people", width="g2", height=280, x_every=1,
                  note="Medical insurance is near-universal; unemployment insurance covers roughly a third of "
                       "the employed population, which is why it is a weak automatic stabiliser.")]
if mla_u:
    bl.append(B.bar("People on the minimum living allowance (低保)", CY,
                    [B.s("Rural recipients", align(mla_r, CY), "#f0a832"),
                     B.s("Urban recipients", align(mla_u, CY), "#a78bfa")],
                    unit="people", width="g2", height=260, x_every=1,
                    note="The means-tested floor, administered locally with province-level thresholds. Rural "
                         "recipients outnumber urban by roughly five to one."))
if inc:
    bl.append(B.table("Income and consumption per head, NBS communiqué",
                      ["Year", "National", "Urban", "Rural", "Urban ÷ rural", "Median", "Consumption", "Engel %", "Real growth %"],
                      [[y, IN.get(y), UR.get(y), RR.get(y),
                        (UR[y] / RR[y]) if UR.get(y) and RR.get(y) else None, ME.get(y),
                        M(cons).get(y), M(engel).get(y), M(inc_g).get(y)] for y in reversed(CY)],
                      fmt=["s", "int", "int", "int", "d2", "int", "int", "d1", "d1"], width="g1",
                      foot="CN¥ per person per year, current prices. Urban ÷ rural is derived here. Every other "
                           "figure is as printed in that year's communiqué, with the sentence kept in the raw file."))

gaps = ["<b>Income by decile</b> is published by the NBS only as a five-group (quintile) table in the yearbook, "
        "which is a scanned image in recent editions — the decile shares here are the World Bank's survey "
        "estimates instead.",
        "<b>China's own Gini</b> is released by the NBS in a press conference rather than in a machine-readable "
        "series, and data.stats.gov.cn returns 403 from this network.",
        "<b>Wages by industry and by province</b> are in the yearbook's employment tables, not transcribed here.",
        "<b>Household wealth and debt</b> are surveyed by the PBOC every few years and are not a published "
        "series; household loans appear on the PBOC & Money tab instead."]
bl += [B.section("What this tab cannot show", "Named rather than estimated."),
       B.html('<div class="card"><div class="note">' + "<br>".join(gaps) + "</div></div>")]

write_web("income", extra={"blocks": bl},
          coverage={"start": CY[0] if CY else "", "end": T(inc)},
          sources=sources("cn_communique", "cn_macro", "cn_macro2"),
          notes=["Disposable income, consumption, the Engel coefficient, social insurance participation and "
                 "minimum-living-allowance recipients are from each year's NBS Statistical Communiqué "
                 "(2018 onward); the raw file keeps the published sentence behind every figure.",
                 "The urban/rural ratio, median-to-mean ratio, the top/bottom decile ratio and disposable "
                 "income as a share of GDP per head are DERIVED here from published series, not published as "
                 "such.",
                 "Gini and the decile income shares are World Bank estimates built on the NBS household "
                 "survey. They are survey years rather than an annual series, and the NBS's own Gini (which "
                 "differs) is not machine-readable from this network.",
                 "Income levels are current prices; only the growth series is real, as the NBS deflates it."]
                + (["cn_macro2 had not landed when this tab was built — the Gini and decile-share blocks are "
                    "absent."] if not HAVE2 else []))
ckpt_mark("build_income", rows=len(CY))
print(f"  income: {len(bl)} blocks, cn_macro2={HAVE2}")
