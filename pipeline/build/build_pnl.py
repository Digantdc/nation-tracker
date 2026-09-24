"""P&L tab — Singapore's income statement: revenue by line, expenditure by sector and
ministry, the primary balance, NIRC, and the overall budget position. FY2005-current."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

FY0 = 2005
REV = u.all_series("fiscal_revenue")
EXP = u.all_series("fiscal_expenditure")
GDP = u.all_series("fiscal_gdp")
POS = u.raw_data("fiscal_position", {}).get("flat", [])
MIN = u.raw_data("fiscal_expenditure", {}).get("by_ministry", [])
ECON = u.raw_data("fiscal_expenditure", {}).get("by_economic_type", [])


def hs(store, needle):
    """series whose label ends with `needle` (hierarchy labels are '<no> <text>')"""
    for k, v in store.items():
        if k.split("/")[-1].strip().lower().endswith(needle.lower()):
            return v
    return None


def pos_item(item, field="sgd_m"):
    out = {}
    for r in POS:
        if r["item"].lower().startswith(item.lower()):
            out[r["fy"]] = r.get(field)
    return out


def pos_status():
    return {r["fy"]: r.get("status") for r in POS if r["item"].startswith("Operating Revenue")}


rev_tot = hs(REV, "Total Government Operating Revenue")
FY = [f"FY{y}" for y in range(FY0, max(u.yr(p["t"]) for p in rev_tot) + 1)]
STATUS = pos_status()
LATEST = FY[-1]
gdp_a = GDP.get("annual / 1 GDP At Current Market Prices") or hs(GDP, "GDP At Current Market Prices")
gdp_by_fy = {f"FY{u.yr(p['t'])}": p["v"] for p in gdp_a}     # FY starts 1 Apr; matched to the calendar year it opens in


def A(series):
    return u.align(series, FY)


# ---------------------------------------------------------------- revenue
REV_LINES = [
    ("Corporate income tax", "Corporate Income Tax",   "#ef3340"),
    ("Personal income tax",  "Personal Income Tax",    "#f0716f"),
    ("GST",                  "Goods And Services Tax", "#39a0ed"),
    ("Assets taxes",         "Asset Taxes",            "#38c793"),
    ("Stamp duty",           "Stamp Duty",             "#22d3ee"),
    ("Motor vehicle taxes",  "Motor Vehicle Taxes",    "#f0a832"),
    ("Customs, excise, carbon", "Customs, Excise And Carbon Taxes", "#a78bfa"),
    ("Betting taxes",        "Betting Taxes",          "#f472b6"),
    ("Withholding tax",      "Withholding Tax",        "#818cf8"),
    ("Fees and charges",     "Fees And Charges",       "#94a3b8"),
]
rev_named, rev_series = [], []
for label, needle, col in REV_LINES:
    v = A(hs(REV, needle))
    rev_named.append(v)
    rev_series.append(B.s(label, v, col))
tot_v = A(rev_tot)
resid = [None if tot_v[i] is None else round(tot_v[i] - sum(x[i] or 0 for x in rev_named), 1) for i in range(len(FY))]
rev_series.append(B.s("Other revenue", resid, "#5f6b7c"))

# ------------------------------------------------------------ expenditure
SECTORS = [("Social development", "#39a0ed"), ("Security and external relations", "#ef3340"),
           ("Economic development", "#38c793"), ("Government administration", "#f0a832")]
sec_tot = {}
for r in MIN:
    if r["fy"] in FY:
        sec_tot.setdefault(r["sector"], {}).setdefault(r["fy"], 0.0)
        sec_tot[r["sector"]][r["fy"]] += r["sgd_m"] or 0
sec_series = [B.s(name, [sec_tot.get(k, {}).get(f) for f in FY], col)
              for name, col in SECTORS
              for k in [next((s for s in sec_tot if s.lower() == name.lower()), name)]]

op_tot = A(hs(EXP, "Total Operating Expenditure"))
dev_tot = A(hs(EXP, "Total Development Expenditure"))

# ------------------------------------------------------- fiscal position
def famt(item):
    m = pos_item(item)
    return [m.get(f) for f in FY]

opr   = famt("Operating Revenue")
texp  = famt("Total Expenditure")
prim  = famt("Primary Balance")
nirc  = famt("Net Investment Income")
tops  = famt("Top-ups to Statutory")
spec  = famt("Special Transfers Excluding")
overall = famt("Overall Budget Balance")
ofp   = famt("Overall Fiscal Position")
gdpv  = [gdp_by_fy.get(f) for f in FY]

def pgp(item):
    """% of GDP as MOF publishes it (covers the estimate year, before GDP is out)."""
    pub = pos_item(item, "pct_gdp")
    return [None if pub.get(f) is None else pub[f] * 100 for f in FY]

def pg(arr):
    return [None if (a is None or not g) else a / g * 100 for a, g in zip(arr, gdpv)]

pg_opr, pg_texp, pg_overall, pg_nirc = (pgp("Operating Revenue"), pgp("Total Expenditure"),
                                        pgp("Overall Budget Balance"), pgp("Net Investment Income"))

i = len(FY) - 1
prev = i - 1
# Every "% of GDP" on this tab is MOF's OWN published ratio (pos_item(..., "pct_gdp")), not a
# recomputation -- that is the only way an estimate year can carry a ratio at all, since SingStat's
# GDP for it does not exist yet. Name the vintage so the three tabs' denominators stay legible.
gdp_vintage = None
if opr[i] and pos_item("Operating Revenue", "pct_gdp").get(FY[i]):
    gdp_vintage = opr[i] / pos_item("Operating Revenue", "pct_gdp")[FY[i]]
GDP_NOTE = ("Ratios to GDP are MOF's own published percentages, not recomputed here: for "
            + FY[i] + " they rest on MOF's GDP estimate for the year"
            + (f", about S${gdp_vintage/1000:,.0f}b implied" if gdp_vintage else "")
            + ". SingStat's outturn GDP (the memo row in the full statement) is a different vintage, "
              "so it will not reproduce these ratios exactly for revised and estimate years.")
nirc_share = [None if (n is None or r is None or not (r + n)) else n / (r + n) * 100 for n, r in zip(nirc, opr)]

# ------------------------------------------------------------- bridge
bridge = []
if overall[prev] is not None and overall[i] is not None:
    d = lambda a: (a[i] or 0) - (a[prev] or 0)
    parts = [("Revenue", d(opr)), ("NIRC", d(nirc)), ("Expenditure", -d(texp)),
             ("Special transfers", -d(spec)), ("Fund top-ups", -d(tops))]
    explained = sum(p[1] for p in parts)
    gap = (overall[i] - overall[prev]) - explained
    bridge = [{"label": FY[prev], "value": overall[prev], "total": True}] + \
             [{"label": k, "value": round(v, 1)} for k, v in parts] + \
             ([{"label": "Other", "value": round(gap, 1)}] if abs(gap) > 1 else []) + \
             [{"label": FY[i], "value": overall[i], "total": True}]

# ------------------------------------------------------------- verdict
def pct(x): return "—" if x is None else f"{x:,.1f}%"
def sb(x):  return "—" if x is None else f"S${x/1000:,.1f}b"
def V(x, dp=1): return None if x is None else f"{x:,.{dp}f}"
def BV(x, dp=1): return None if x is None else f"{x/1000:,.{dp}f}"
def col(x): return None if x is None else ("var(--green)" if x > 0 else "var(--red)")
def dpct(a, b): return None if (a is None or not b) else (a/b - 1) * 100
st = STATUS.get(LATEST, "")
_ranked = sorted(((sr["name"], sr["values"][i] or 0) for sr in rev_series), key=lambda x: -x[1])
_bigger = [n for n, v in _ranked if v > (nirc[i] or 0)]
NIRC_RANK = (f"which would make it the largest single revenue line — bigger than "
             f"{_ranked[0][0].lower()} at {sb(_ranked[0][1])}" if not _bigger else
             f"second only to {_ranked[0][0].lower()} ({sb(_ranked[0][1])}) as a source of funds" if len(_bigger) == 1 else
             f"behind only {', '.join(b.lower() for b in _bigger)} as a source of funds")
verdict = (
    f"<b>{LATEST}</b> ({st.lower()}): operating revenue <b>{sb(opr[i])}</b> "
    f"({pct(pg_opr[i])} of GDP) against total expenditure <b>{sb(texp[i])}</b> "
    f"({pct(pg_texp[i])}), a primary balance of <b>{sb(prim[i])}</b>. "
    f"Investment returns add <b>{sb(nirc[i])}</b> — <b>{pct(nirc_share[i])}</b> of everything the government has to spend, "
    f"{NIRC_RANK}. After {sb((tops[i] or 0)+(spec[i] or 0))} of transfers and fund "
    f"top-ups the overall budget position is <b>{sb(overall[i])}</b> ({pct(pg_overall[i])} of GDP)."
)

# --------------------------------------------------------------- assemble
bl = [
    B.verdict(f"Singapore Inc., {LATEST}", verdict),
    B.kpis([
        B.kpi("Operating revenue", BV(opr[i]), unit="S$b", asof=LATEST,
              delta=dpct(opr[i], opr[prev]), delta_note="YoY"),
        B.kpi("Total expenditure", BV(texp[i]), unit="S$b", asof=LATEST,
              delta=dpct(texp[i], texp[prev]), delta_note="YoY", invert=True),
        B.kpi("Primary balance", BV(prim[i]), unit="S$b", asof=LATEST, color=col(prim[i])),
        B.kpi("NIRC", BV(nirc[i]), unit="S$b", asof=LATEST,
              delta=nirc_share[i], delta_unit="% of resources", delta_note=""),
        B.kpi("Overall budget balance", BV(overall[i]), unit="S$b", asof=LATEST, color=col(overall[i])),
        B.kpi("Revenue / GDP", V(pg_opr[i]), unit="%", asof=LATEST),
        B.kpi("Expenditure / GDP", V(pg_texp[i]), unit="%", asof=LATEST),
        B.kpi("Development spend", BV(dev_tot[i]), unit="S$b", asof=LATEST,
              delta=dpct(dev_tot[i], dev_tot[prev]), delta_note="YoY"),
    ]),

    B.section("Revenue", "Where the money comes from. Bars are the official operating-revenue lines; "
              "<i>Other revenue</i> is the residual to the published total, so the stack always ties out."),
    B.bar("Operating revenue by line", FY, rev_series, unit="S$m", width="g31", height=300,
          foot="Investment returns (NIRC) sit outside operating revenue and are shown separately below."),
    B.donut(f"Revenue mix {LATEST}",
            [{"name": s["name"], "value": s["values"][i] or 0, "color": s.get("color")} for s in rev_series if (s["values"][i] or 0) > 0],
            unit="S$m", width="g31", center=f"{tot_v[i]/1000:,.0f}b"),

    B.section("Expenditure", "Spending by the four official sectors, and the operating / development split — "
              "development expenditure is the state's capital budget."),
    B.bar("Expenditure by sector", FY, sec_series, unit="S$m", width="g2", height=290),
    B.line("Operating vs development expenditure", FY,
           [B.s("Operating", op_tot, "#39a0ed"), B.s("Development (capex)", dev_tot, "#38c793")],
           unit="S$m", width="g2", area=True, height=290),

    B.section("Fiscal position", "The bottom line, and how it got there."),
    B.line("Revenue, expenditure and the balance", FY,
           [B.s("Operating revenue", opr, "#38c793"), B.s("Total expenditure", texp, "#ef3340"),
            B.s("Primary balance", prim, "#f0a832"), B.s("Overall budget balance", overall, "#39a0ed")],
           unit="S$m", width="g2", height=290),
    B.line("As a share of GDP", FY,
           [B.s("Revenue", pg_opr, "#38c793"), B.s("Expenditure", pg_texp, "#ef3340"),
            B.s("Overall balance", pg_overall, "#39a0ed"), B.s("NIRC", pg_nirc, "#a78bfa")],
           unit="%", width="g2", height=290, note=GDP_NOTE),
]
if bridge:
    bl.append(B.waterfall(f"What moved the balance, {FY[prev]} → {FY[i]}", bridge, unit="S$m", width="g2", height=300,
                          note="Change in the overall budget balance decomposed into its statutory components."))
bl.append(B.line("NIRC dependency", FY, [B.s("NIRC as % of operating revenue + NIRC", nirc_share, "#a78bfa")],
                 unit="%", width="g2", area=True, height=300,
                 note="The structural fact behind the budget: the share of spendable resources funded by returns on "
                      "past reserves rather than by this year's taxes."))

bl += [
    B.section("The full statement"),
    B.table("Income statement, S$ million", ["Line"] + FY,
            [["Operating revenue"] + [None if v is None else round(v) for v in opr],
             ["  Corporate income tax"] + [None if v is None else round(v) for v in rev_named[0]],
             ["  Personal income tax"] + [None if v is None else round(v) for v in rev_named[1]],
             ["  GST"] + [None if v is None else round(v) for v in rev_named[2]],
             ["  Assets taxes"] + [None if v is None else round(v) for v in rev_named[3]],
             ["  Stamp duty"] + [None if v is None else round(v) for v in rev_named[4]],
             ["  Motor vehicle taxes"] + [None if v is None else round(v) for v in rev_named[5]],
             ["  Fees and charges"] + [None if v is None else round(v) for v in rev_named[9]],
             ["Total expenditure"] + [None if v is None else round(v) for v in texp],
             ["  Operating expenditure"] + [None if v is None else round(v) for v in op_tot],
             ["  Development expenditure"] + [None if v is None else round(v) for v in dev_tot],
             ["Primary balance"] + [None if v is None else round(v) for v in prim],
             ["Net investment returns (NIRC)"] + [None if v is None else round(v) for v in nirc],
             ["Special transfers"] + [None if v is None else round(v) for v in spec],
             ["Top-ups to funds"] + [None if v is None else round(v) for v in tops],
             ["Overall budget balance"] + [None if v is None else round(v) for v in overall],
             ["Overall fiscal position"] + [None if v is None else round(v) for v in ofp],
             ["Memo: nominal GDP"] + [None if v is None else round(v) for v in gdpv]],
            fmt=["s"] + ["int"] * len(FY), width="g1",
            foot="Status by year: " + ", ".join(f"{f} {STATUS.get(f,'?').lower()}" for f in FY[-4:]) +
                 ". Revised and estimated years are the government's own published figures, not projections of ours."),
]

# economic classification
if ECON:
    cls = {}
    for r in ECON:
        if r["fy"] in FY:
            cls.setdefault(r["class"], {})[r["fy"]] = r["sgd_m"]
    bl += [B.section("What the money is spent on", "Expenditure by economic classification rather than by ministry."),
           B.bar("Expenditure by economic class", FY,
                 [B.s(k, [cls[k].get(f) for f in FY]) for k in sorted(cls, key=lambda k: -(cls[k].get(LATEST) or 0))],
                 unit="S$m", width="g1", height=300)]

write_web("pnl", extra={"blocks": bl},
          coverage={"start": FY[0], "end": FY[-1]},
          sources=u.sources("fiscal_revenue", "fiscal_expenditure", "fiscal_position", "fiscal_gdp"),
          notes=["FY is the Singapore government financial year beginning 1 April. "
                 "GDP for a ratio is the calendar year in which that FY opens.",
                 GDP_NOTE,
                 "All figures are the government's published revenue-and-expenditure estimates: "
                 "Actual for closed years, Revised for the year just ended, Estimated for the budget year."])
ckpt_mark("build_pnl", rows=len(FY))
