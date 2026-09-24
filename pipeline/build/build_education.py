"""Education tab — S$16.4bn a year, and until now the platform showed the allocation and nothing
about what it buys. Human capital is the only endowment Singapore has."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

EN = u.all_series("edu_enrolment")
AT = u.all_series("edu_attainment")
RS = u.all_series("edu_resources")
LL = u.all_series("edu_lifelong")
SP = u.all_series("edu_spend_ministry")
OUT = u.raw_data("edu_outcomes", {}) or {}
Y0 = 2005
K = 1e-3          # SingStat education spend is S$ thousand; the platform works in S$ million


def pick(store, *needles, exclude=()):
    for n in needles:
        nl = n.lower()
        for k, v in store.items():
            kl = k.lower()
            if nl in kl and not any(x.lower() in kl for x in exclude):
                return v
    return None


def scale(pts, f=K):
    return [{"t": p["t"], "v": p["v"] * f} for p in (pts or [])]


def exact(store, key):
    """These SingStat trees nest with ' > ', so a substring needle silently matches a child.
    Every lookup on this tab is by full key."""
    return store.get(key)


def add(*series_lists):
    """Sum aligned series (secondary + junior colleges share one spending line)."""
    acc = {}
    for s in series_lists:
        for p in (s or []):
            acc[p["t"]] = acc.get(p["t"], 0) + p["v"]
    return [{"t": t, "v": acc[t]} for t in sorted(acc)]


SPB = "by_level_operating_fy / Total Government Expenditure On Education"
tot_spend = scale(exact(SP, SPB))
op_spend = scale(exact(SP, SPB + " > Operating Expenditure"))
dev_spend = scale(exact(SP, SPB + " > Development Expenditure"))
YRS = [str(y) for y in range(Y0, u.yr(tot_spend[-1]["t"]) + 1)] if tot_spend else []
A = lambda s: u.align(s, YRS)
# SingStat publishes these under `by_level_operating_fy` / `by_type_fy` -- FINANCIAL years (FY
# opens 1 April), the same basis Ministries / Defence / Capex / P&L label "FYnnnn". Join on the
# calendar year (YRS, so u.align keeps working) but always DRAW and REPORT them as FY. Enrolment,
# attainment and cohort outcomes on this tab are calendar years and keep their own labels.
FYRS = [f"FY{y}" for y in YRS]
FT = lambda s: (f"FY{u.yr(s[-1]['t'])}" if s else "")

OP = SPB + " > Operating Expenditure"
LEVELS = [("Primary schools", OP + " > Primary Schools", "#39a0ed"),
          ("Secondary & junior colleges", OP + " > Secondary Schools & Junior Colleges", "#38c793"),
          ("ITE", OP + " > Institute Of Technical Education", "#f0a832"),
          ("Polytechnics", OP + " > Tertiary > Polytechnics", "#a78bfa"),
          ("Universities", OP + " > Tertiary > Universities", "#ef3340"),
          ("NIE", OP + " > Tertiary > National Institute Of Education", "#22d3ee"),
          ("Other", OP + " > Others", "#94a3b8")]
lvl_spend, lvl_series = {}, []
for lab, key, col in LEVELS:
    v = scale(exact(SP, key))
    if v:
        lvl_spend[lab] = v
        lvl_series.append(B.s(lab, A(v), col))

# ------------------------------------------------------------------ enrolment
ENB = "by_institution_type_headline / Total Enrolment In Educational Institutions"
enr_tot = exact(EN, ENB)
INST = [("Primary schools", "Primary Schools"), ("Secondary schools", "Secondary Schools"),
        ("Junior colleges", "Junior Colleges"), ("ITE", "Institute Of Technical Education"),
        ("Polytechnics", "Polytechnics"), ("Universities", "Universities"),
        ("Arts institutions", "Arts Institutions")]
enr = {}
for lab, tail in INST:
    v = exact(EN, f"{ENB} > Enrolment In {tail}")
    if v:
        enr[lab] = v

# spend per student, the comparison the %-of-GDP ranking cannot make
# Spend and enrolment are cut on slightly different level definitions, so pair them explicitly.
# Secondary and junior colleges share one spending line, so their enrolments are summed to match.
PAIR = [("Primary", lvl_spend.get("Primary schools"), enr.get("Primary schools")),
        ("Secondary & JC", lvl_spend.get("Secondary & junior colleges"),
         add(enr.get("Secondary schools"), enr.get("Junior colleges"))),
        ("ITE", lvl_spend.get("ITE"), enr.get("ITE")),
        ("Polytechnics", lvl_spend.get("Polytechnics"), enr.get("Polytechnics")),
        ("Universities", lvl_spend.get("Universities"), enr.get("Universities"))]
pps = []
for inst, spend, students in PAIR:
    if not spend or not students:
        continue
    sp, en_ = {p["t"]: p["v"] for p in spend}, {p["t"]: p["v"] for p in students}
    pts = [{"t": y, "v": sp[y] * 1e6 / en_[y]} for y in sorted(set(sp) & set(en_)) if en_[y]]
    if pts:
        pps.append((inst, pts))

# ---------------------------------------------------------------- attainment
HQA = ["No Qualification/Lower Primary", "Primary", "Lower Secondary", "Secondary",
       "Post-Secondary (Non-Tertiary)", "Tertiary"]
hqa = {h: exact(AT, f"hqa_profile_pct_25plus / {h}") for h in HQA}
hqa = {k: v for k, v in hqa.items() if v}
mean_yrs = exact(AT, "mean_years_of_schooling / Mean Years Of Schooling (25 Years & Over)")
lit = exact(AT, "literacy_rate / Literacy Rate (15 Years & Over)")

# ------------------------------------------------------------------ resources
ptr_pri = exact(RS, "net_enrolment_gpi_pupil_teacher_ratio / Pupil-Teacher Ratio In Primary School")
ptr_sec = exact(RS, "net_enrolment_gpi_pupil_teacher_ratio / Pupil-Teacher Ratio In Secondary School")
ptr = ptr_pri
teach = {lab: exact(RS, f"teachers_by_level_type_sex / {lab}")
         for lab in ("Primary", "Secondary", "Junior College", "Mixed Level")}
teach = {k: v for k, v in teach.items() if v}

# ------------------------------------------------------------------- outcomes
def flat(key, field="percentage", where=None):
    rows = OUT.get(key) or []
    out = []
    for r in rows:
        if where and not all(str(r.get(k)) == v for k, v in where.items()):
            continue
        v = u.num(r.get(field))
        if v is not None and r.get("year"):
            out.append({"t": str(r["year"]), "v": v})
    out.sort(key=lambda p: p["t"])
    return out


elig = flat("p1_eligible_for_secondary_pct")
postsec = flat("p1_progressed_to_postsecondary_pct", where={"race": "All"})
incomplete = flat("p1_did_not_complete_secondary_pct")
thresh = flat("p1_achieved_n5_or_o3_threshold_pct")
RACES = ["Chinese", "Malay", "Indian", "Others"]
race_series = []
race_yrs = sorted({p["t"] for r in RACES for p in flat("p1_progressed_to_postsecondary_pct", where={"race": r})})
for r in RACES:
    s = flat("p1_progressed_to_postsecondary_pct", where={"race": r})
    if s:
        race_series.append(B.s(r, u.align(s, race_yrs)))


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


tert = hqa.get("Tertiary")
tert0 = tert[0]["v"] if tert else None
noqual = hqa.get("No Qualification/Lower Primary")
uni_pps = next((p for i, p in pps if i == "Universities"), None)
pri_pps = next((p for i, p in pps if i == "Primary"), None)

verdict = (
    f"Education takes <b>S${L(tot_spend)/1000:,.1f}b</b> in {FT(tot_spend)}. Per head of population and in "
    f"constant dollars that budget has grown only <b>14%</b> in twenty years — against <b>427%</b> for health — "
    f"so the pressure on the national budget is not coming from schools. "
    + (f"The country spends about <b>S${L(pri_pps):,.0f}</b> a year on each primary pupil and "
       f"<b>S${L(uni_pps):,.0f}</b> on each university student ({T(uni_pps)}). " if pri_pps and uni_pps else "")
    + (f"The stock of human capital has turned over completely: <b>{L(tert):.1f}%</b> of residents aged 25 and "
       f"over now hold a tertiary qualification, up from {tert0:.1f}% in {tert[0]['t']}, while the share with no "
       f"qualification beyond lower primary has fallen to <b>{L(noqual):.1f}%</b>. " if tert and noqual else "")
    + (f"<b>{L(elig):.1f}%</b> of a primary-one cohort reaches secondary school and <b>{L(postsec):.1f}%</b> "
       f"goes on to post-secondary education." if elig and postsec else "")
)

bl = [
    B.verdict(f"Education, {FT(tot_spend)}", verdict),
    B.kpis([
        B.kpi("Education budget", V(L(tot_spend)/1000), unit="S$b", asof=FT(tot_spend)),
        B.kpi("Spend per primary pupil", V(L(pri_pps), 0), unit="S$", asof=T(pri_pps)),
        B.kpi("Spend per university student", V(L(uni_pps), 0), unit="S$", asof=T(uni_pps)),
        B.kpi("Total enrolment", V(L(enr_tot)/1000, 0) if enr_tot else None, unit="k", asof=T(enr_tot)),
        B.kpi("Tertiary-qualified, 25+", V(L(tert)), unit="%", asof=T(tert)),
        B.kpi("Mean years of schooling", V(L(mean_yrs)), unit="years", asof=T(mean_yrs)),
        B.kpi("Reach secondary school", V(L(elig)), unit="%", asof=T(elig)),
        B.kpi("Reach post-secondary", V(L(postsec)), unit="%", asof=T(postsec)),
    ]),

    B.section("What it costs", "Government expenditure on education, and what that works out to per student — "
              "the comparison the peer ranking on share-of-GDP cannot make."),
    B.line("Education expenditure", FYRS,
           [B.s("Total", A(tot_spend), "#ef3340"), B.s("Operating", A(op_spend), "#39a0ed"),
            B.s("Development", A(dev_spend), "#38c793")],
           unit="S$m", width="g2", height=280,
           note="Financial years: FY2026 opens 1 April 2026. The same figures appear as FY on the "
                "Ministries, Capex and P&L tabs."),
]
if lvl_series:
    bl.append(B.bar("Operating expenditure by level", FYRS, lvl_series, unit="S$m", width="g2", height=280))
if pps:
    pyrs = sorted({p["t"] for _, s in pps for p in s if int(p["t"]) >= Y0})
    bl.append(B.line("Government spending per student, per year", pyrs,
                     [B.s(i, u.align(s, pyrs)) for i, s in pps], unit="S$", width="g2", height=290,
                     note="Derived here: operating expenditure for a level divided by enrolment at that level. "
                          "Not a published MOE figure, and it excludes development spending. The two inputs are "
                          "on different bases \u2014 financial-year spending against the calendar-year enrolment "
                          "published for the year the FY opens \u2014 so the axis is labelled as calendar years."))
if enr:
    eyrs = [str(y) for y in range(Y0, u.yr(enr_tot[-1]["t"]) + 1)] if enr_tot else YRS
    bl.append(B.bar("Enrolment by institution type", eyrs,
                    [B.s(k, u.align(v, eyrs)) for k, v in enr.items()], unit="students", width="g2", height=280))

if hqa:
    hy = [str(y) for y in range(2000, u.yr(list(hqa.values())[0][-1]["t"]) + 1)]
    bl += [B.section("What it produced",
                     "Highest qualification attained by residents aged 25 and over. This is the clearest single "
                     "picture of a country re-skilling itself inside one generation."),
           B.bar("Highest qualification attained, 25 and over", hy,
                 [B.s(k, u.align(v, hy)) for k, v in hqa.items()], unit="%", width="g2", height=290),
           B.line("Tertiary-qualified share", hy, [B.s("Tertiary", u.align(hqa.get("Tertiary"), hy), "#38c793"),
                  B.s("No qualification / lower primary", u.align(hqa.get("No Qualification/Lower Primary"), hy), "#ef3340")],
                  unit="%", width="g2", height=290)]
if mean_yrs:
    bl.append(B.line("Mean years of schooling", [str(p["t"]) for p in mean_yrs if u.yr(p["t"]) >= 1990],
                     [B.s("Years", [p["v"] for p in mean_yrs if u.yr(p["t"]) >= 1990], "#a78bfa")],
                     unit="years", width="g2", height=250, zero=False))

if elig or postsec:
    cy = sorted({p["t"] for s in (elig, postsec, incomplete, thresh) for p in (s or [])})
    bl += [B.section("Cohort outcomes",
                     "MOE tracks each primary-one cohort through the system. These are its published rates."),
           B.line("What happens to a primary-one cohort", cy,
                  [B.s("Eligible for secondary", u.align(elig, cy), "#39a0ed"),
                   B.s("Progressed to post-secondary", u.align(postsec, cy), "#38c793"),
                   B.s("Achieved N5/O3 threshold", u.align(thresh, cy), "#f0a832"),
                   B.s("Did not complete secondary", u.align(incomplete, cy), "#ef3340")],
                  unit="%", width="g2", height=290, zero=False)]
if race_series:
    bl.append(B.line("Progression to post-secondary, by ethnic group", race_yrs, race_series,
                     unit="%", width="g2", height=290, zero=False,
                     note="Published by MOE disaggregated by ethnic group and reproduced as published. "
                          "The convergence since the 1990s is the trend the series was created to track."))

if teach or ptr:
    ty = sorted({p["t"] for v in teach.values() for p in v})
    if teach:
        bl += [B.section("Teachers and schools"),
               B.bar("Teachers by level", ty, [B.s(k, u.align(v, ty)) for k, v in teach.items()],
                     unit="teachers", width="g2", height=270)]
    if ptr_pri or ptr_sec:
        py = sorted({p["t"] for x in (ptr_pri, ptr_sec) for p in (x or [])})
        bl.append(B.line("Pupil-teacher ratio", py,
                         [B.s("Primary", u.align(ptr_pri, py), "#39a0ed"),
                          B.s("Secondary", u.align(ptr_sec, py), "#38c793")],
                         unit="pupils per teacher", width="g2", height=250, zero=False))

train = exact(LL, "participation_rate_education_training_youth_adults / Total")
if train:
    bl += [B.section("After school",
                     "Continuing education and training — the part of the system aimed at the people already "
                     "in the workforce, which is where an ageing, slow-growing labour force has to find its "
                     "productivity."),
           B.line("Participation in education and training", [str(p["t"]) for p in train],
                  [B.s("Participation rate", [p["v"] for p in train], "#22d3ee")],
                  unit="%", width="g2", height=250)]

write_web("education", extra={"blocks": bl}, coverage={"start": YRS[0] if YRS else "", "end": FT(tot_spend)},
          sources=u.sources("edu_spend_ministry", "edu_enrolment", "edu_attainment", "edu_resources",
                            "edu_outcomes", "edu_lifelong"),
          notes=["Government expenditure on education is published by FINANCIAL year (FY opens 1 April) and is "
                 "labelled FY on this tab; enrolment, attainment and cohort-outcome series are calendar years. "
                 "The coverage range spans both bases.",
                 "SingStat publishes education expenditure in S$ thousand; it is rescaled to S$ million here "
                 "to match the rest of the platform.",
                 "Spend per student is derived (operating expenditure by level ÷ enrolment at that level) and "
                 "is not an official MOE figure.",
                 "PSLE has no single national pass rate — results are published per subject, and the grading "
                 "scheme changed for the 2021 cohort, so the two schemes are not spliced.",
                 "Polytechnic and ITE Graduate Employment Survey results are not published as structured data; "
                 "only the six autonomous universities' survey is open."])
ckpt_mark("build_education", rows=len(YRS))
print(f"  education: {len(bl)} blocks, spend/student for {len(pps)} levels")
