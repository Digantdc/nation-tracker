"""Ministries tab — segment reporting. Each ministry is a business segment: what it gets,
how fast it grows, how much of it is capital, and what share of the state it represents."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

FY0 = 2005
MIN = u.raw_data("fiscal_expenditure", {}).get("by_ministry", [])
ACR = u.raw_data("fiscal_expenditure", {}).get("ministry_acronyms", {}) or {}
G = u.all_series("fiscal_gdp")
POS = u.raw_data("fiscal_position", {}).get("flat", [])
CAB = u.raw_data("politics_cabinet")          # may not have landed yet — optional join

FYS = sorted({r["fy"] for r in MIN if u.yr(r["fy"]) >= FY0}, key=u.yr)
LATEST, PREV = FYS[-1], FYS[-2]
i = len(FYS) - 1

tot = {}                # ministry -> fy -> total
op, dev = {}, {}
sector_of = {}
for r in MIN:
    if r["fy"] not in FYS:
        continue
    m = r["ministry"]
    sector_of[m] = r["sector"]
    tot.setdefault(m, {}).setdefault(r["fy"], 0.0)
    tot[m][r["fy"]] += r["sgd_m"] or 0
    (op if r["type"] == "Operating" else dev).setdefault(m, {})[r["fy"]] = r["sgd_m"] or 0

MINS = sorted(tot, key=lambda m: -(tot[m].get(LATEST) or 0))
gdp = {f"FY{u.yr(p['t'])}": p["v"] for p in (G.get("annual / 1 GDP At Current Market Prices") or [])}
grand = {f: sum(tot[m].get(f, 0) for m in MINS) for f in FYS}

# ---- the GDP denominator for an ESTIMATE year.
# SingStat has no calendar-year GDP for the Budget's estimate FY, so every "% of GDP" on this tab
# read "—". The platform's convention (build_pnl.py) is to use MOF's OWN implied GDP: each line of
# the fiscal position carries both the S$m amount and MOF's published ratio to GDP, so sgd_m /
# pct_gdp recovers the GDP figure MOF budgeted against. Taken off the largest line available
# (Total Expenditure here), since MOF rounds the ratio to three decimals.
def _mof_implied_gdp(fy):
    best = None
    for r in POS:
        if r.get("fy") != fy:
            continue
        amt, ratio = u.num(r.get("sgd_m")), u.num(r.get("pct_gdp"))
        if not amt or not ratio or ratio <= 0:
            continue
        if best is None or abs(amt) > abs(best[1]):
            best = (r.get("item"), amt, amt / ratio)
    return best                       # (item, sgd_m, implied gdp in S$m) or None


_implied = {f: _mof_implied_gdp(f) for f in FYS if f not in gdp}
GDP_BASIS = {}                        # fy -> ("SingStat" | "MOF implied", gdp_sgd_m, source item)
for f in FYS:
    if gdp.get(f):
        GDP_BASIS[f] = ("SingStat", gdp[f], None)
    elif _implied.get(f):
        GDP_BASIS[f] = ("MOF implied", _implied[f][2], _implied[f][0])


def gdp_of(fy):
    return GDP_BASIS[fy][1] if fy in GDP_BASIS else None


HAS_GDP = LATEST in GDP_BASIS
if not HAS_GDP:
    GDP_FOOT = (f"The % of GDP column is dropped for {LATEST}: SingStat has published no calendar-year GDP for it "
                f"yet and MOF's fiscal position carries no ratio to back out its own estimate.")
elif GDP_BASIS[LATEST][0] == "MOF implied":
    GDP_FOOT = (f"% of GDP uses MOF's {LATEST} GDP estimate — about S${GDP_BASIS[LATEST][1]/1000:,.0f}b, implied by "
                f"MOF's own published ratio for {GDP_BASIS[LATEST][2]} "
                f"(S${_implied[LATEST][1]/1000:,.1f}b ÷ {_implied[LATEST][1]/GDP_BASIS[LATEST][1]*100:,.1f}%). "
                f"SingStat's outturn GDP for the year does not exist yet, so this is the same denominator the "
                f"<a href='#pnl'>P&amp;L</a> tab uses for the estimate year.")
else:
    GDP_FOOT = f"% of GDP uses SingStat's calendar-year GDP for {LATEST} (S${GDP_BASIS[LATEST][1]/1000:,.0f}b)."

# minister names, if lane B has landed
minister = {}
if CAB:
    rows = CAB if isinstance(CAB, list) else (CAB.get("office_holders") or CAB.get("cabinet") or [])
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        title = str(r.get("title", "")).lower()
        mi = r.get("ministry") or r.get("portfolio") or ""
        if mi and ("minister for" in title or r.get("is_minister") or title.strip() in ("minister",)):
            minister.setdefault(str(mi), r.get("name"))


def cagr(m, n=10):
    a, b = tot[m].get(FYS[max(0, i - n)]), tot[m].get(LATEST)
    if not a or not b or a <= 0:
        return None
    yrs = u.yr(LATEST) - u.yr(FYS[max(0, i - n)])
    return ((b / a) ** (1 / yrs) - 1) * 100 if yrs else None


def yoy(m):
    a, b = tot[m].get(PREV), tot[m].get(LATEST)
    return None if not a else (b / a - 1) * 100


big = MINS[0]
fastest = max((m for m in MINS if (tot[m].get(LATEST) or 0) > 1000), key=lambda m: cagr(m) or -99)
devshare = sum(dev.get(m, {}).get(LATEST, 0) for m in MINS) / (grand[LATEST] or 1) * 100


def sb(x): return "—" if x is None else f"S${x/1000:,.1f}b"
def pc(x, d=1): return "—" if x is None else f"{x:,.{d}f}%"


verdict = (
    f"Seventeen ministries share <b>{sb(grand[LATEST])}</b> in {LATEST}. "
    f"<b>{big}</b> is the largest at <b>{sb(tot[big][LATEST])}</b> "
    f"(<b>{pc(tot[big][LATEST]/grand[LATEST]*100)}</b> of all ministry spending), followed by "
    + ", ".join(f"{m} ({sb(tot[m][LATEST])})" for m in MINS[1:4]) + ". "
    f"The fastest-growing sizeable ministry over ten years is <b>{fastest}</b> at "
    f"<b>{pc(cagr(fastest))} a year</b>. Development — the state's capital budget — is "
    f"<b>{pc(devshare)}</b> of the total, concentrated in "
    + ", ".join(sorted(MINS, key=lambda m: -(dev.get(m, {}).get(LATEST, 0)))[:3]) + "."
)

rows = []
for m in MINS:
    v = tot[m].get(LATEST)
    rows.append([
        (ACR.get(m) + " · " if ACR.get(m) else "") + m,
        sector_of.get(m, ""),
        minister.get(m) or minister.get(ACR.get(m, ""), "") or None,
        round(v) if v is not None else None,
        (v / grand[LATEST] * 100) if v else None,
        (v / gdp_of(LATEST) * 100) if (v and gdp_of(LATEST)) else None,
        yoy(m), cagr(m),
        (dev.get(m, {}).get(LATEST, 0) / v * 100) if v else None,
        [tot[m].get(f) for f in FYS],
    ])

TCOLS_ALL = ["Ministry", "Sector", "Minister", f"{LATEST} S$m", "% of spend", "% of GDP",
             "YoY", "10y CAGR", "Dev share", "FY05→"]
TFMT_ALL = ["s", "s", "s", "int", "d1", "d2", "signpct", "signpct", "d1", "spark"]
TKEEP = [c != "% of GDP" or HAS_GDP for c in TCOLS_ALL]     # drop the column rather than show dashes
TCOLS = [c for c, keep in zip(TCOLS_ALL, TKEEP) if keep]
TFMT = TFMT_ALL

bl = [
    B.verdict(f"Segment reporting, {LATEST}", verdict),
    B.kpis([
        B.kpi("Total ministry spending", f"{grand[LATEST]/1000:,.1f}", unit="S$b", asof=LATEST,
              delta=(grand[LATEST]/grand[PREV]-1)*100, delta_note="YoY"),
        B.kpi("Largest ministry", ACR.get(big, big), asof=LATEST,
              delta=tot[big][LATEST]/grand[LATEST]*100, delta_unit="% of spend", delta_note=""),
        B.kpi("Fastest grower (10y)", ACR.get(fastest, fastest), asof=LATEST,
              delta=cagr(fastest), delta_unit="% p.a.", delta_note=""),
        B.kpi("Development share", f"{devshare:,.1f}", unit="%", asof=LATEST),
        B.kpi("Ministries", str(len(MINS)), asof=LATEST),
    ]),

    B.section("Who gets what", "Ranked by this year's total allocation, operating plus development."),
    B.rank(f"Ministry allocations, {LATEST}",
           [{"name": (ACR.get(m) or m), "value": tot[m].get(LATEST) or 0} for m in MINS],
           unit="S$m", width="g2"),
    B.bar(f"Operating vs development, {LATEST}",
          [ACR.get(m) or m for m in MINS],
          [B.s("Operating", [op.get(m, {}).get(LATEST) for m in MINS], "#39a0ed"),
           B.s("Development", [dev.get(m, {}).get(LATEST) for m in MINS], "#38c793")],
          unit="S$m", width="g2", height=300, x_every=1),

    B.section("Twenty years of allocations"),
    B.bar("Ministry spending over time", FYS,
          [B.s(ACR.get(m) or m, [tot[m].get(f) for f in FYS]) for m in MINS[:12]],
          unit="S$m", width="g1", height=330,
          note="Twelve largest ministries; the remainder are in the table below."),
    B.line("Share of all ministry spending", FYS,
           [B.s(ACR.get(m) or m, [(tot[m].get(f) or 0) / (grand[f] or 1) * 100 for f in FYS]) for m in MINS[:8]],
           unit="%", width="g1", height=300,
           note="Reallocation between ministries is the clearest signal of shifting national priorities."),

    B.section("The segment table"),
    B.table(f"All ministries, {LATEST}",
            TCOLS, [[c for c, keep in zip(r, TKEEP) if keep] for r in rows],
            fmt=[f for f, keep in zip(TFMT, TKEEP) if keep], width="g1",
            foot=("Minister column populates from the Cabinet register once the politics lane has run. "
                  if not minister else "Minister as at the current Cabinet listing. ") + GDP_FOOT),
]

write_web("ministries", extra={"blocks": bl}, coverage={"start": FYS[0], "end": FYS[-1]},
          sources=u.sources("fiscal_expenditure", "fiscal_gdp", "politics_cabinet"),
          notes=["Totals here are ministry expenditure (operating + development) and exclude special transfers "
                 "and top-ups to endowment and trust funds, which are not allocated to a ministry."])
ckpt_mark("build_ministries", rows=len(MINS))
