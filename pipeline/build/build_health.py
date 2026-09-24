"""Health tab — S$22.5bn a year, the second largest ministry, and the fastest-compounding line in
the budget: +427% real per head since FY2005 against +14% for education. Until now the platform
showed the allocation and nothing about what it buys or why it is growing."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

O = u.all_series("health_outcomes")
C = u.all_series("health_capacity")
BU = u.all_series("health_burden")
SP = u.all_series("health_spend")
PZ = u.all_series("health_prices")
POP = u.all_series("society_population")
Y0 = 2005
ex = lambda store, k: store.get(k)


def anyof(store, *keys):
    for k in keys:
        if k in store:
            return store[k]
    return None


def sub(store, needle, exclude=()):
    for k, v in store.items():
        if needle.lower() in k.lower() and not any(x.lower() in k.lower() for x in exclude):
            return v
    return None


# ------------------------------------------------------------------- spend
gov = sub(SP, "government_health_expenditure / Government Health Expenditure", exclude=("per capita", "proportion"))
gov_pc = sub(SP, "Per Capita Government Health Expenditure")
op = sub(SP, "Operating Expenditure On Health")
dev = sub(SP, "Development Expenditure On Health")
pct_govt = sub(SP, "Proportion Of Government Expenditure On Health")
YRS = [str(y) for y in range(Y0, u.yr(op[-1]["t"]) + 1)] if op else []
A = lambda s: u.align(s, YRS)
# SingStat's M870391 government-health-expenditure rows are FINANCIAL years (FY opens 1 April) --
# MOH's own data.gov.sg copy of the same numbers carries them as `financial_year`. Join on the
# calendar year (YRS, so u.align keeps working) but always DRAW and REPORT them as FY, which is
# how Ministries / Defence / Capex / P&L label the identical figures. Outcomes, capacity and
# prices on this tab are calendar years and keep their own labels.
FYRS = [f"FY{y}" for y in YRS]
FT = lambda s: (f"FY{u.yr(s[-1]['t'])}" if s else "")

# ----------------------------------------------------------------- outcomes
le = sub(O, "Total Life Expectancy At Birth (Residents) / points")
le_m = sub(O, "Male Life Expectancy At Birth")
le_f = sub(O, "Female Life Expectancy At Birth")
le65 = sub(O, "Total Life Expectancy At Age 65 Years (Residents) / points")
imr = sub(O, "death_rates / Infant Mortality Rate / points")
cdr = sub(O, "Crude Death Rate")

# ----------------------------------------------------------------- capacity
docs = sub(C, "Doctors Per 10,000")
nurses = sub(C, "Nurses Per 10,000")
dent = sub(C, "Dentists Per 10,000")
pharm = sub(C, "Pharmacists Per 10,000")
beds_acute = sub(C, "beds_by_facility_type_sector / Acute Hospitals / points")
beds_comm = sub(C, "beds_by_facility_type_sector / Community Hospitals / points")
beds_psych = sub(C, "beds_by_facility_type_sector / Psychiatric Hospitals / points")
adm = sub(C, "admissions_attendances_annual / Acute Hospitals Admissions / points")
poly = sub(C, "admissions_attendances_annual / Polyclinics / points")
soc = sub(C, "admissions_attendances_annual / Specialist Outpatient Clinics")
ae = sub(C, "admissions_attendances_annual / Accident & Emergency")

pop = {str(p["t"]): p["v"] for p in (POP.get("core_indicators / Total Population / points") or [])}
beds_per_1k = [{"t": p["t"], "v": p["v"] / pop[p["t"]] * 1000} for p in (beds_acute or []) if pop.get(p["t"])]

# -------------------------------------------------------------------- prices
cpi_health = sub(PZ, "yoy / All Items > Health / points")
cpi_all = sub(PZ, "yoy / All Items / points")
HP = [("Outpatient care", "yoy / All Items > Health > Outpatient Care Services / points"),
      ("Health insurance", "yoy / All Items > Health > Health Insurance / points"),
      ("Medicines & products", "yoy / All Items > Health > Medicines & Health Products / points"),
      ("Other health services", "yoy / All Items > Health > Other Health Services / points")]

# --------------------------------------------------------------------- burden
NCD = [("Obese", "Obese - Total"), ("Overweight", "Overweight (Excluding Obese) - Total"),
       ("Diabetes", "Diabetes Mellitus - Total"), ("Hypertension", "Hypertension - Total"),
       ("Hyperlipidaemia", "Hyperlipidaemia - Total"), ("Daily smoking", "Daily Smoking - Total")]
ncd = {lab: sub(BU, f"ncd_risk_factor_prevalence / {k}") for lab, k in NCD}
ncd = {k: v for k, v in ncd.items() if v}


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


le0 = le[0]["v"] if le else None
hyp = ncd.get("Hypertension")
verdict = (
    f"Health is the fastest-compounding line in the Singapore budget: <b>S${(L(op) or 0)/1000:,.1f}b</b> of "
    f"operating and <b>S${(L(dev) or 0)/1000:,.1f}b</b> of development spending in {FT(op)}, and "
    f"<b>+427% in real terms per head</b> since FY2005 against +14% for education. "
    + (f"It buys one of the longest lives on earth — life expectancy at birth is <b>{L(le):.1f}</b> years "
       f"({T(le)}), up from {le0:.1f} in {le[0]['t']}, and a resident reaching 65 can expect a further "
       f"<b>{L(le65):.1f}</b> years. " if le and le65 else "")
    + (f"Infant mortality is <b>{L(imr):.1f}</b> per 1,000 births. " if imr else "")
    + (f"The system runs <b>{L(docs):.0f}</b> doctors and <b>{L(nurses):.0f}</b> nurses per 10,000 people "
       f"and admitted <b>{L(adm):,.0f}</b> people to acute hospitals in {T(adm)}. " if docs and adm else "")
    + (f"The pressure ahead is visible in the risk factors, not the outcomes: <b>{L(hyp):.0f}%</b> of adults "
       f"have hypertension and <b>{L(ncd.get('Obese')):.0f}%</b> are obese." if hyp and ncd.get("Obese") else "")
)

bl = [
    B.verdict(f"Health, {FT(op)}", verdict),
    B.kpis([
        B.kpi("Operating expenditure", V((L(op) or 0)/1000), unit="S$b", asof=FT(op)),
        B.kpi("Development expenditure", V((L(dev) or 0)/1000), unit="S$b", asof=FT(dev)),
        B.kpi("Govt health spend per head", V(L(gov_pc), 0), unit="S$", asof=FT(gov_pc)),
        B.kpi("Life expectancy at birth", V(L(le)), unit="years", asof=T(le)),
        B.kpi("Further years at 65", V(L(le65)), unit="years", asof=T(le65)),
        B.kpi("Infant mortality", V(L(imr)), unit="per 1,000", asof=T(imr), invert=True),
        B.kpi("Doctors per 10,000", V(L(docs), 0), asof=T(docs)),
        B.kpi("Nurses per 10,000", V(L(nurses), 0), asof=T(nurses)),
        B.kpi("Acute beds per 1,000", V(L(beds_per_1k), 2), asof=T(beds_per_1k)),
        B.kpi("Acute admissions", V((L(adm) or 0)/1000, 0), unit="k", asof=T(adm)),
        B.kpi("Adults with hypertension", V(L(hyp), 0), unit="%", asof=T(hyp), invert=True),
        B.kpi("Adults obese", V(L(ncd.get("Obese")), 0), unit="%", asof=T(ncd.get("Obese")), invert=True),
    ]),

    B.section("What it costs",
              "Use the <i>Real, per person</i> basis above on these charts — it is the difference between "
              "a budget that looks like it tripled and one that genuinely did."),
    B.line("Government health expenditure", FYRS,
           [B.s("Operating", A(op), "#39a0ed"), B.s("Development", A(dev), "#38c793")],
           unit="S$m", width="g2", height=280,
           note="Financial years: FY2026 opens 1 April 2026. The same figures appear as FY on the "
                "Ministries, Capex and P&L tabs."),
]
if gov_pc:
    bl.append(B.line("Government health spending per head",
                     [f"FY{u.yr(p['t'])}" for p in gov_pc if u.yr(p["t"]) >= Y0],
                     [B.s("Per capita", [p["v"] for p in gov_pc if u.yr(p["t"]) >= Y0], "#ef3340")],
                     unit="S$ per person", width="g2", height=280, area=True,
                     note="MOH's own per-capita series, published nominal and by financial year."))

if le:
    ly = [str(y) for y in range(1990, u.yr(le[-1]["t"]) + 1)]
    bl += [B.section("What it buys", "Outcomes, not inputs."),
           B.line("Life expectancy", ly,
                  [B.s("At birth", u.align(le, ly), "#ef3340"), B.s("Male", u.align(le_m, ly), "#39a0ed"),
                   B.s("Female", u.align(le_f, ly), "#f472b6")],
                  unit="years", width="g2", height=280, zero=False),
           B.line("Further life expectancy at 65", ly, [B.s("Years remaining at 65", u.align(le65, ly), "#a78bfa")],
                  unit="years", width="g2", height=280, zero=False,
                  note="This is the number that drives the healthcare and pension bill: not how many people "
                       "reach 65, but how long they live after it.")]
if imr:
    iy = [str(y) for y in range(1990, u.yr(imr[-1]["t"]) + 1)]
    bl.append(B.line("Infant and crude death rates", iy,
                     [B.s("Infant mortality per 1,000 births", u.align(imr, iy), "#38c793"),
                      B.s("Crude death rate per 1,000", u.align(cdr, iy), "#f0a832")],
                     unit="rate", width="g2", height=260))

if cpi_health:
    py = [str(p["t"]) for p in cpi_health if u.yr(p["t"]) >= Y0]
    bl += [B.section("Why it is growing",
                     "Volume or price? Healthcare inflation against headline inflation separates the two."),
           B.line("Healthcare inflation vs headline", py,
                  [B.s("Health", u.align(cpi_health, py), "#ef3340"),
                   B.s("All items", u.align(cpi_all, py), "#5f6b7c")],
                  unit="% YoY", width="g2", height=280,
                  note="Consistently running above headline means the same care costs more each year "
                       "regardless of how much of it is delivered.")]
    comp = [B.s(lab, u.align(sub(PZ, k), py)) for lab, k in HP if sub(PZ, k)]
    if comp:
        bl.append(B.line("Health inflation by component", py, comp, unit="% YoY", width="g2", height=280))

if adm or poly:
    ay = sorted({p["t"] for s in (adm, poly, soc, ae) for p in (s or []) if u.yr(p["t"]) >= Y0})
    bl += [B.section("The load on the system"),
           B.line("Attendances and admissions", ay,
                  [B.s("Polyclinic attendances", u.align(poly, ay), "#39a0ed"),
                   B.s("Specialist outpatient", u.align(soc, ay), "#a78bfa"),
                   B.s("A&E attendances", u.align(ae, ay), "#f0a832"),
                   B.s("Acute hospital admissions", u.align(adm, ay), "#ef3340")],
                  unit="attendances", width="g2", height=290)]
if beds_acute:
    by = [str(p["t"]) for p in beds_acute]
    bl.append(B.line("Hospital beds", by,
                     [B.s("Acute", u.align(beds_acute, by), "#ef3340"),
                      B.s("Community", u.align(beds_comm, by), "#38c793"),
                      B.s("Psychiatric", u.align(beds_psych, by), "#a78bfa")],
                     unit="beds", width="g2", height=270))
if beds_per_1k:
    bl.append(B.line("Acute beds per 1,000 population", [p["t"] for p in beds_per_1k],
                     [B.s("Beds per 1,000", [p["v"] for p in beds_per_1k], "#f0a832")],
                     unit="beds", width="g2", height=250, zero=False,
                     note="Derived here from MOH bed counts and SingStat total population. Capacity per head "
                          "is the measure that matters as the population both grows and ages."))
if docs:
    dy = [str(p["t"]) for p in docs]
    bl.append(B.line("Health professionals per 10,000 population", dy,
                     [B.s("Nurses", u.align(nurses, dy), "#38c793"), B.s("Doctors", u.align(docs, dy), "#39a0ed"),
                      B.s("Pharmacists", u.align(pharm, dy), "#a78bfa"), B.s("Dentists", u.align(dent, dy), "#f0a832")],
                     unit="per 10,000", width="g2", height=270))

if ncd:
    ny = sorted({p["t"] for v in ncd.values() for p in v})
    bl += [B.section("The bill coming due",
                     "Chronic-disease risk factors from the National Population Health Survey. These are "
                     "surveyed every few years, not annually, so the lines are sparse — but they are the "
                     "leading indicator for the spending on the first chart."),
           B.line("Chronic disease risk factors, adult prevalence", ny,
                  [B.s(k, u.align(v, ny)) for k, v in ncd.items()], unit="%", width="g1", height=290)]

write_web("health", extra={"blocks": bl}, coverage={"start": YRS[0] if YRS else "", "end": FT(op)},
          sources=u.sources("health_spend", "health_outcomes", "health_capacity", "health_burden", "health_prices"),
          notes=["Government health expenditure is published by FINANCIAL year (FY opens 1 April) and is "
                 "labelled FY on this tab; life expectancy, mortality, capacity and price series are "
                 "calendar years. The coverage range spans both bases.",
                 "Government health expenditure is MOH's and the Budget's; total national health spending "
                 "(public plus private) is not published by Singapore as a long series — the World Bank "
                 "cross-check in the raw data is labelled as such and is not charted here.",
                 "Beds per 1,000 and acute-bed-per-head figures are derived here from MOH bed counts and "
                 "SingStat population, not published as ratios.",
                 "Risk-factor prevalence comes from the National Population Health Survey, which runs "
                 "periodically rather than annually."])
ckpt_mark("build_health", rows=len(YRS))
print(f"  health: {len(bl)} blocks")
