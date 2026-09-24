"""Health tab (China) -- what the system costs (World Bank health-account shares, MOF's budget line),
what it buys (NBS communiqué counts of institutions, beds and staff), what it delivers (life expectancy
and mortality) and the ageing load now arriving. NBS communiqué figures are the official primary release;
the World Bank ratios are labelled republications of the same national statistics."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import wb, years, align, last, sources, notes, raw_data, cq_series, cq_years, cq_raw
from common import write_web, ckpt_mark
import blocks as B


def wb2(ind):
    """Second World Bank batch (cn_macro2) -- same shape as wb(); empty list if the file has not landed."""
    d = raw_data("cn_macro2", {}) or {}
    pts = [p for p in ((d.get(ind) or {}).get("points") or []) if p.get("v") is not None]
    return sorted(pts, key=lambda p: str(p["t"]))


HAVE2 = bool(raw_data("cn_macro2"))
L = lambda p: p[-1]["v"] if p else None
T = lambda p: str(p[-1]["t"]) if p else ""
V = lambda x, d=1: None if x is None else f"{x:,.{d}f}"
D = lambda p, n=1: None if L(p) is None else L(p) / n   # safe last-value ÷ scale

# ------------------------------------------------------------------ what it costs
che = wb("SH.XPD.CHEX.GD.ZS")                 # current health expenditure, % GDP (batch 1)
che_pc = wb2("SH.XPD.CHEX.PC.CD")             # per head, current US$
ghed = wb2("SH.XPD.GHED.GD.ZS")               # government health spend, % GDP
oop = wb2("SH.XPD.OOPC.CH.ZS")                # out-of-pocket, % of current health expenditure

# ------------------------------------------------------------------ what it buys
inst, inst_u = cq_series("health_institutions_10k")
hosp, hosp_u = cq_series("hospitals")
beds, beds_u = cq_series("hospital_beds_10k")
pers, pers_u = cq_series("health_personnel_10k")
docs, docs_u = cq_series("doctors_10k")
nurs, nurs_u = cq_series("nurses_10k")
mins, mins_u = cq_series("medical_insurance_participants_10k")
pop, _ = cq_series("pop_yearend_10k")
POPM = {p["t"]: p["v"] for p in pop}
per1k = lambda s: [{"t": p["t"], "v": p["v"] / POPM[p["t"]] * 1000} for p in s if POPM.get(p["t"])]
beds1k, docs1k, nurs1k = per1k(beds), per1k(docs), per1k(nurs)

wb_beds, wb_phys, wb_nurs = wb2("SH.MED.BEDS.ZS"), wb2("SH.MED.PHYS.ZS"), wb2("SH.MED.NUMW.P3")

# ------------------------------------------------------------------ outcomes
le, le_m, le_f = wb("SP.DYN.LE00.IN"), wb2("SP.DYN.LE00.MA.IN"), wb2("SP.DYN.LE00.FE.IN")
imr, u5, nmr = wb2("SP.DYN.IMRT.IN"), wb2("SH.DYN.MORT"), wb2("SH.DYN.NMRT")

# ------------------------------------------------------------------ ageing
a60, _ = cq_series("pop_60plus_10k")
a65, _ = cq_series("pop_65plus_10k")
a60p, _ = cq_series("pop_60plus_pct")
a65p, _ = cq_series("pop_65plus_pct")

# ------------------------------------------------------------------ MOF health budget line
MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
mof_h = sorted((y, ((MOF[y].get("expenditure") or {}).get("卫生健康支出") or {}).get("value_100m"))
               for y in MOF if str(y).isdigit())
mof_h = [(y, v * 100.0) for y, v in mof_h if v is not None]      # 亿元 -> CN¥m

CY = cq_years()
verdict = (
    (f"China now buys a rich-country lifespan at a middle-income price. Life expectancy is "
     f"<b>{L(le):.1f} years</b> ({T(le)}), {V(L(le_f))} for women and {V(L(le_m))} for men, and infant "
     f"mortality is down to <b>{L(imr):.1f}</b> per 1,000 births. " if le and imr else "")
    + (f"The system runs <b>{L(beds1k):.1f} hospital beds</b> and <b>{L(docs1k):.2f} doctors</b> per 1,000 "
       f"people ({T(beds1k)}) — {L(beds)/1e6:,.2f} million beds, {L(docs)/1e6:,.2f} million licensed doctors "
       f"and {L(nurs)/1e6:,.2f} million nurses across {L(inst)/1e6:,.2f} million health institutions. "
       if beds1k and docs1k else "")
    + (f"It costs <b>{L(che):.1f}% of GDP</b> ({T(che)}) in total health spending" if che else "")
    + (f", of which government funds <b>{L(ghed):.1f}pp</b>" if ghed else "")
    + (f", about <b>US${L(che_pc):,.0f}</b> per person a year" if che_pc else "")
    + (f"; households still pay <b>{L(oop):.0f}%</b> of the bill out of pocket. " if oop else ". ")
    + (f"The load ahead is the age structure: <b>{L(a65)/1e6:,.0f} million</b> people are 65 or older, "
       f"<b>{L(a65p):.1f}%</b> of the population, and <b>{L(a60p):.1f}%</b> are 60 or older ({T(a65p)})."
       if a65 and a65p and a60p else "")
)

bl = [
    B.verdict(f"Health, {T(beds) or T(che)}", verdict),
    B.kpis([k for k in [
        B.kpi("Life expectancy at birth", V(L(le)), unit="years", asof=T(le)),
        B.kpi("Infant mortality", V(L(imr)), unit="per 1,000 births", asof=T(imr), invert=True),
        B.kpi("Under-5 mortality", V(L(u5)), unit="per 1,000", asof=T(u5), invert=True),
        B.kpi("Hospital beds per 1,000", V(L(beds1k), 2), asof=T(beds1k)),
        B.kpi("Doctors per 1,000", V(L(docs1k), 2), asof=T(docs1k)),
        B.kpi("Nurses per 1,000", V(L(nurs1k), 2), asof=T(nurs1k)),
        B.kpi("Health spending", V(L(che)), unit="% of GDP", asof=T(che)),
        B.kpi("Government health spending", V(L(ghed)), unit="% of GDP", asof=T(ghed)),
        B.kpi("Paid out of pocket", V(L(oop), 0), unit="% of health spend", asof=T(oop), invert=True),
        B.kpi("Health spend per head", V(L(che_pc), 0), unit="US$", asof=T(che_pc)),
        B.kpi("Medical insurance participants", V(D(mins, 1e9), 2), unit="bn people", asof=T(mins)),
        B.kpi("Aged 65 and over", V(L(a65p)), unit="%", asof=T(a65p)),
    ] if k and k["value"] is not None]),
    B.section("What it costs",
              "China's health accounts as the World Bank republishes them from the National Health Commission "
              "and NBS. Spending has roughly doubled as a share of GDP since 2000, but the state share has "
              "risen faster than the total — that is the out-of-pocket line falling."),
]
if che:
    CY1 = years(che, ghed, start=2000)
    bl.append(B.line("Health expenditure as a share of GDP", CY1,
                     [B.s("Total (current health expenditure)", align(che, CY1), "#ef3340"),
                      B.s("Government", align(ghed, CY1), "#39a0ed")],
                     unit="% of GDP", width="g2", height=270,
                     note="World Bank Global Health Expenditure Database, sourced from China's own national "
                          "health accounts. Government spending is the domestic general-government share."))
if che_pc:
    PY = years(che_pc, start=2000)
    bl.append(B.line("Health spending per person", PY, [B.s("Per head", align(che_pc, PY), "#f0a832")],
                     unit="US$", width="g2", height=270, area=True,
                     note="Current US$ at market exchange rates, so the line mixes real spending growth with "
                          "the renminbi's path against the dollar."))
if oop:
    OY = years(oop, start=2000)
    bl.append(B.line("Share of health spending paid out of pocket", OY,
                     [B.s("Out of pocket", align(oop, OY), "#a78bfa")], unit="% of health spend",
                     width="g2", height=250, zero=False,
                     note="The single clearest measure of financial protection: it was over half the bill in "
                          "the early 2000s. Lower is better."))
if mof_h:
    bl.append(B.bar("Central and local budget: health and wellness expenditure",
                    [y for y, _ in mof_h], [B.s("卫生健康支出", [v for _, v in mof_h], "#38c793")],
                    unit="CN¥m", width="g2", height=250, stacked=False, x_every=1,
                    note="Ministry of Finance budget-execution reports. The MOF report prints only selected "
                         "function lines each year, so years the report did not itemise are simply absent — "
                         "this is the general public budget line, not total national health expenditure."))

if beds:
    bl += [B.section("What it buys",
                     "Counts from each year's NBS Statistical Communiqué — the official primary release. "
                     "Hospitals are a small part of a system dominated by township and community clinics."),
           B.line("Health institutions and hospitals", CY,
                  [B.s("All health institutions", align(inst, CY), "#39a0ed"),
                   B.s("Hospitals", align(hosp, CY), "#ef3340")],
                  unit="count", width="g2", height=260, x_every=1, zero=False,
                  note="'Health institutions' counts hospitals, township and community health centres, clinics "
                       "and village posts together."),
           B.line("Hospital beds", CY, [B.s("Beds", align(beds, CY), "#ef3340")], unit="beds",
                  width="g2", height=260, area=True, zero=False, x_every=1),
           B.line("Health personnel", CY,
                  [B.s("All health personnel", align(pers, CY), "#5f6b7c"),
                   B.s("Licensed (assistant) doctors", align(docs, CY), "#39a0ed"),
                   B.s("Registered nurses", align(nurs, CY), "#38c793")],
                  unit="people", width="g2", height=270, x_every=1),
           B.line("Capacity per 1,000 people, NBS counts", [p["t"] for p in beds1k],
                  [B.s("Beds", [p["v"] for p in beds1k], "#ef3340"),
                   B.s("Doctors", [p["v"] for p in docs1k], "#39a0ed"),
                   B.s("Nurses", [p["v"] for p in nurs1k], "#38c793")],
                  unit="per 1,000", width="g2", height=270, zero=False, x_every=1,
                  note="Derived here: communiqué counts divided by the same communiqué's year-end population. "
                       "Not published as a ratio.")]
if wb_beds or wb_phys:
    WY = years(wb_beds, wb_phys, wb_nurs, start=1980)
    bl.append(B.line("Capacity per 1,000, the longer World Bank series", WY,
                     [B.s("Hospital beds", align(wb_beds, WY), "#ef3340"),
                      B.s("Physicians", align(wb_phys, WY), "#39a0ed"),
                      B.s("Nurses and midwives", align(wb_nurs, WY), "#38c793")],
                     unit="per 1,000", width="g2", height=270, zero=False,
                     note="World Bank / WHO series back to the 1960s. It runs below the NBS-derived line above "
                          "because the definitions differ (hospital beds only, physicians excluding assistant "
                          "doctors) and it lags by two to three years — both bases are shown rather than "
                          "reconciled."))
if mins:
    bl.append(B.line("Basic medical insurance participants", CY,
                     [B.s("Participants", align(mins, CY), "#a78bfa")], unit="people",
                     width="g2", height=250, zero=False, x_every=1,
                     note="Urban employee and urban-rural resident schemes combined, as the communiqué reports "
                          "them. Coverage peaked in 2021 and has edged down since."))

if le:
    LY = years(le, start=1960)
    bl += [B.section("What it delivers", "Outcomes, not inputs."),
           B.line("Life expectancy at birth", LY,
                  [B.s("Total", align(le, LY), "#ef3340"), B.s("Male", align(le_m, LY), "#39a0ed"),
                   B.s("Female", align(le_f, LY), "#f472b6")],
                  unit="years", width="g2", height=280, zero=False)]
if imr:
    MY = years(imr, u5, nmr, start=1970)
    bl.append(B.line("Child mortality", MY,
                     [B.s("Under-5", align(u5, MY), "#ef3340"),
                      B.s("Infant (under 1)", align(imr, MY), "#f0a832"),
                      B.s("Neonatal (first 28 days)", align(nmr, MY), "#39a0ed")],
                     unit="per 1,000 live births", width="g2", height=280,
                     note="The fall from roughly 120 under-5 deaths per 1,000 in 1970 to single digits is the "
                          "largest single health gain in the series."))

if a65:
    bl += [B.section("The ageing load",
                     "The bill that has not arrived yet. China crossed 14% aged 65+ — the UN's 'aged society' "
                     "line — in 2021, and is adding roughly a percentage point every two years."),
           B.bar("People aged 60 and 65 or over", CY,
                 [B.s("60 and over", align(a60, CY), "#f0a832"), B.s("65 and over", align(a65, CY), "#ef3340")],
                 unit="people", width="g2", height=270, stacked=False, x_every=1,
                 note="The two bars overlap — everyone aged 65+ is also in the 60+ count; they are drawn "
                      "side by side, not summed."),
           B.line("Share of the population", CY,
                  [B.s("60 and over", align(a60p, CY), "#f0a832"), B.s("65 and over", align(a65p, CY), "#ef3340")],
                  unit="%", width="g2", height=250, x_every=1),
           B.table("The ageing load, NBS communiqué", ["Year", "Aged 60+", "% of population", "Aged 65+", "% of population"],
                   [[p["t"], p["v"], next((q["v"] for q in a60p if q["t"] == p["t"]), None),
                     next((q["v"] for q in a65 if q["t"] == p["t"]), None),
                     next((q["v"] for q in a65p if q["t"] == p["t"]), None)] for p in reversed(a60)],
                   fmt=["s", "int", "d1", "int", "d1"], width="g1",
                   foot="Each year's Statistical Communiqué, year-end. The raw file keeps the exact sentence "
                        "behind every figure.")]

gaps = ["<b>Hospital admissions, outpatient visits and bed-occupancy</b> are published in the National Health "
        "Commission's statistical yearbook, which is not reachable from this network (nhc.gov.cn returns 412), "
        "so the load on the system is shown as capacity, not throughput.",
        "<b>Disease burden and risk factors</b> (obesity, hypertension, diabetes prevalence) come from the "
        "national nutrition and chronic-disease surveys, which are not machine-readable from here.",
        "<b>Provincial health capacity</b> is not in the province table this platform holds, so beds and "
        "doctors are national only."]
if not mof_h:
    gaps.append("<b>The MOF health budget line</b> had not landed when this tab was built.")
bl.append(B.section("What this tab cannot show", "Named rather than estimated."))
bl.append(B.html('<div class="card"><div class="note">' + "<br>".join(gaps) + "</div></div>"))

cov_end = max([t for t in [T(beds), T(che), T(le), T(a65)] if t] or [""])
write_web("health", extra={"blocks": bl}, coverage={"start": "2000", "end": cov_end},
          sources=sources("cn_communique", "cn_macro", "cn_macro2", "cn_mof"),
          notes=["Counts of institutions, beds, staff, insurance participants and the 60+/65+ population are "
                 "from each year's NBS Statistical Communiqué (2018-" + (CY[-1] if CY else "") + "), converted "
                 "from 万/亿 units; the raw file keeps the published sentence for every figure.",
                 "Spending shares, per-head spending, out-of-pocket share, capacity per 1,000 and all mortality "
                 "and life-expectancy series are World Bank WDI / Global Health Expenditure Database "
                 "republications of China's own national statistics — data.stats.gov.cn returns 403 from this "
                 "network. They lag the communiqué by one to three years.",
                 "Beds, doctors and nurses per 1,000 on the NBS basis are derived here (communiqué count over "
                 "the same communiqué's year-end population), not published as ratios. They sit above the "
                 "World Bank ratios because the definitions differ.",
                 "The MOF line is general public budget expenditure on health and wellness (卫生健康支出), not "
                 "total national health expenditure; MOF reports itemise only selected functions each year."]
                + (["cn_macro2 (World Bank health, education and energy batch) had not landed when this tab was "
                    "built — spending shares, per-1,000 capacity and mortality blocks are absent."] if not HAVE2 else []))
ckpt_mark("build_health", rows=len(CY))
print(f"  health: {len(bl)} blocks, cn_macro2={HAVE2}")
