"""Economy tab — GDP by industry, prices, jobs and trade. The productive base beneath the budget."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

GD = u.all_series("money_gdp")
PR = u.all_series("money_prices")
LB = u.all_series("money_labour")
TR = u.all_series("money_trade")
Y0 = 2005


def pick(store, *needles, exclude=()):
    for n in needles:
        nl = n.lower()
        for k, v in store.items():
            kl = k.lower()
            if nl in kl and not any(x.lower() in kl for x in exclude):
                return v
    return None


# --------------------------------------------------------------- GDP by industry
IND = [("Manufacturing", "#ef3340"), ("Construction", "#f0716f"), ("Utilities", "#fb7185"),
       ("Wholesale & Retail Trade", "#39a0ed"), ("Transportation & Storage", "#22d3ee"),
       ("Accommodation & Food Services", "#818cf8"), ("Information & Communications", "#a78bfa"),
       ("Finance & Insurance", "#38c793"), ("Real Estate", "#4ade80"),
       ("Professional Services", "#f0a832"), ("Administrative & Support Services", "#facc15"),
       ("Other Services Industries", "#94a3b8")]
gdp_q = pick(GD, "industry_current_quarterly / GDP At Current Market Prices")
full = u.complete_years(gdp_q, Y0)
YRS = [str(y) for y in sorted(full)]
ind_series, ind_latest = [], []
for name, col in IND:
    s = pick(GD, f"industry_current_quarterly / {name} /")
    if not s:
        continue
    ann = [p for p in u.to_annual(s, "sum", Y0) if int(p["t"]) in full]
    ind_series.append(B.s(name, u.align(ann, YRS), col))
    ind_latest.append({"name": name, "value": ann[-1]["v"] if ann else 0, "color": col})
gdp_ann = [p for p in u.to_annual(gdp_q, "sum", Y0) if int(p["t"]) in full]
gdp_v = u.align(gdp_ann, YRS)
growth = pick(GD, "gdp_growth_pct_yoy", "growth")
growth_a = u.to_annual(growth, "mean", Y0) if growth else []


def part_year(pts, annual):
    """`to_annual(..., 'mean')` averages whatever quarters exist, so the newest bucket is often a
    part year. Label it for what it is (2026 H1) rather than as a full year."""
    if not annual:
        return ""
    y = u.yr(annual[-1]["t"])
    qs = sorted({str(p["t"]).split("-")[-1] for p in (pts or []) if u.yr(p["t"]) == y})
    if len(qs) >= 4 or not qs:
        return str(y)
    if qs == ["Q1", "Q2"]:
        return f"{y} H1"
    if qs == ["Q3", "Q4"]:
        return f"{y} H2"
    return f"{y} {qs[0]}" if len(qs) == 1 else f"{y} {qs[0]}\u2013{qs[-1]}"


growth_asof = part_year(growth, growth_a)
per_cap = pick(GD, "per capita", "gdp per capita")

# ------------------------------------------------------------------- prices
cpi = pick(PR, "cpi_index / All Items")
cpi_yoy = u.pct_change(cpi, 12)
core = pick(PR, "core_and_additional / MAS Core Inflation", "Core Inflation")
core_yoy = u.pct_change(core, 12) if core and max(p["v"] for p in core) > 20 else core
CPI_GROUPS = ["Food", "Housing & Utilities", "Transport", "Health Care", "Education",
              "Recreation & Culture", "Clothing & Footwear", "Communication"]
grp_series = []
for g in CPI_GROUPS:
    s = pick(PR, f"cpi_index / {g} /")
    if s:
        grp_series.append(B.s(g, [p["v"] for p in u.pct_change(s, 12)]))
grp_t = [str(p["t"]) for p in u.pct_change(pick(PR, "cpi_index / Food /"), 12)] if pick(PR, "cpi_index / Food /") else []

# -------------------------------------------------------------------- labour
un_t = pick(LB, "unemployment_rate_quarterly / Total Unemployment Rate")
un_r = pick(LB, "unemployment_rate_quarterly / Resident Unemployment Rate")
lf = pick(LB, "labour_force_annual / Total Labour Force")
emp = pick(LB, "labour_force_annual / Total Employed Persons")
lfpr = pick(LB, "Total Resident Particip")

# --------------------------------------------------------------------- trade
exp = pick(TR, "merchandise_exports_by_commodity_monthly / Total Merchandise Exp")
imp = pick(TR, "merchandise_imports_by_commodity_monthly / Total Merchandise Imp")
nodx = pick(TR, "nodx", "Non-Oil Domestic Export")
ca = pick(TR, "A Current Account Balance", "Current Account Balance")
exp_a = u.to_annual(exp, "sum", Y0)
imp_a = u.to_annual(imp, "sum", Y0)
tr_full = u.complete_years(exp, Y0)
TYRS = [str(y) for y in sorted(tr_full)]
# monthly trade is published in S$ thousand
SCALE = 1e-3
exp_v = [None if v is None else v * SCALE for v in u.align(exp_a, TYRS)]
imp_v = [None if v is None else v * SCALE for v in u.align(imp_a, TYRS)]
bal_v = [None if (a is None or b is None) else a - b for a, b in zip(exp_v, imp_v)]

PARTNERS = []
for k, v in TR.items():
    if "by_country" in k.lower() or "partner" in k.lower():
        nm = k.split("/")[-2].strip() if "/" in k else k
        PARTNERS.append((nm, v))


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


last_gdp = gdp_v[-1] if gdp_v else None
mix = sorted(ind_latest, key=lambda d: -d["value"])
top = mix[0] if mix else {"name": "—", "value": 0}
verdict = (
    f"Nominal GDP was <b>S${last_gdp/1000:,.0f}b</b> in {YRS[-1]}. "
    f"The largest single industry is <b>{top['name'].lower()}</b> at <b>{top['value']/last_gdp*100:.0f}%</b> of output, "
    f"followed by {mix[1]['name'].lower()} ({mix[1]['value']/last_gdp*100:.0f}%) and "
    f"{mix[2]['name'].lower()} ({mix[2]['value']/last_gdp*100:.0f}%). "
    f"Consumer prices are running at <b>{L(cpi_yoy):.1f}% </b>year-on-year"
    + (f" with MAS core at <b>{L(core_yoy):.1f}%</b>" if core_yoy else "") + f" ({T(cpi_yoy)}). "
    f"Unemployment is <b>{L(un_t):.1f}%</b> overall and <b>{L(un_r):.1f}%</b> among residents ({T(un_t)}). "
    f"Merchandise exports ran <b>S${exp_v[-1]/1000:,.0f}b</b> against imports of <b>S${imp_v[-1]/1000:,.0f}b</b> "
    f"in {TYRS[-1]} — a goods surplus of <b>S${bal_v[-1]/1000:,.0f}b</b>, "
    f"and total two-way trade worth <b>{(exp_v[-1]+imp_v[-1])/last_gdp*100:.0f}%</b> of GDP."
)

bl = [
    B.verdict(f"The economy, {YRS[-1]}", verdict),
    B.kpis([
        B.kpi("Nominal GDP", V(last_gdp/1000, 0), unit="S$b", asof=YRS[-1]),
        B.kpi("Real GDP growth", V(L(growth_a)), unit="%", asof=growth_asof),
        B.kpi("CPI inflation", V(L(cpi_yoy)), unit="%", asof=T(cpi_yoy), invert=True),
        B.kpi("MAS core inflation", V(L(core_yoy)), unit="%", asof=T(core_yoy), invert=True),
        B.kpi("Unemployment", V(L(un_t)), unit="%", asof=T(un_t), invert=True),
        B.kpi("Resident unemployment", V(L(un_r)), unit="%", asof=T(un_r), invert=True),
        B.kpi("Employed persons", V(L(emp)/1000, 2), unit="m", asof=T(emp)),
        B.kpi("Trade / GDP", V((exp_v[-1]+imp_v[-1])/last_gdp*100, 0), unit="%", asof=TYRS[-1]),
    ]),

    B.section("What the economy is made of",
              "Nominal value added by industry, summed from the quarterly national accounts. Only complete years are shown."),
    B.bar("GDP by industry", YRS, ind_series, unit="S$m", width="g1", height=330),
    B.line("Industry shares of GDP", YRS,
           [B.s(s["name"], [None if (v is None or not g) else v/g*100 for v, g in zip(s["values"], gdp_v)], s.get("color"))
            for s in ind_series], unit="%", width="g2", height=290,
           note="Structural change, twenty years of it: what is quietly gaining and losing the economy."),
    B.donut(f"Output mix, {YRS[-1]}", mix, unit="S$m", width="g2",
            center=f"{last_gdp/1000:,.0f}b", center_sub=YRS[-1]),
]

if growth:
    gt = [str(p["t"]) for p in growth if u.yr(p["t"]) >= Y0]
    bl.append(B.bar("Real GDP growth", gt, [B.s("YoY %", [p["v"] for p in growth if u.yr(p["t"]) >= Y0], "#39a0ed")],
                    unit="%", width="g1", height=250, stacked=False,
                    note="Derived from the chained-volume GDP level — SingStat publishes no separate growth-rate table."))

bl += [
    B.section("Prices"),
    B.line("Inflation", [str(p["t"]) for p in cpi_yoy],
           [B.s("CPI all items", [p["v"] for p in cpi_yoy], "#ef3340")]
           + ([B.s("MAS core", u.align(core_yoy, [str(p["t"]) for p in cpi_yoy]), "#f0a832")] if core_yoy else []),
           unit="%", width="g2", height=270,
           note="Core excludes accommodation and private road transport — the two items MAS regards as policy-driven."),
]
if grp_series:
    bl.append(B.line("Inflation by CPI group", grp_t, grp_series, unit="%", width="g2", height=270))

bl += [
    B.section("Jobs"),
    B.line("Unemployment rate", [str(p["t"]) for p in un_t],
           [B.s("Overall", [p["v"] for p in un_t], "#39a0ed"),
            B.s("Residents", u.align(un_r, [str(p["t"]) for p in un_t]), "#ef3340")],
           unit="%", width="g2", height=260),
    B.line("Labour force and employment", [str(p["t"]) for p in lf if u.yr(p["t"]) >= Y0],
           [B.s("Labour force", [p["v"] for p in lf if u.yr(p["t"]) >= Y0], "#39a0ed"),
            B.s("Employed", u.align(emp, [str(p["t"]) for p in lf if u.yr(p["t"]) >= Y0]), "#38c793")],
           unit="thousands", width="g2", height=260),

    B.section("Trade", "Singapore trades several times its own GDP — the entrepôt is the economy."),
    B.line("Merchandise trade", TYRS,
           [B.s("Exports", exp_v, "#38c793"), B.s("Imports", imp_v, "#ef3340"), B.s("Balance", bal_v, "#39a0ed")],
           unit="S$m", width="g2", height=280),
    B.line("Two-way trade as a share of GDP", TYRS,
           [B.s("Exports + imports / GDP", [None if (a is None or b is None or not g) else (a+b)/g*100
                                            for a, b, g in zip(exp_v, imp_v, u.align(gdp_ann, TYRS))], "#a78bfa")],
           unit="%", width="g2", height=280, area=True),
]
if ca:
    bl.append(B.line("Current account balance", [str(p["t"]) for p in ca if u.yr(p["t"]) >= Y0],
                     [B.s("Current account", [p["v"] for p in ca if u.yr(p["t"]) >= Y0], "#38c793")],
                     unit="S$m", width="g2", height=250, area=True))

write_web("economy", extra={"blocks": bl}, coverage={"start": YRS[0], "end": YRS[-1]},
          sources=u.sources("money_gdp", "money_prices", "money_labour", "money_trade"),
          notes=["Industry value added is summed from the quarterly current-price national accounts; only complete "
                 "calendar years are charted, so the current part-year is excluded.",
                 "The real GDP growth tile is the mean of the quarterly year-on-year rates inside that period; "
                 "an incomplete year is labelled H1 / H2 or by its quarters, never as a full year.",
                 "Monthly merchandise trade is published in S$ thousand and is rescaled to S$ million here."])
ckpt_mark("build_economy", rows=len(YRS))
