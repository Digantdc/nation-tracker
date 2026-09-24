"""Capex tab — the state's capital budget: development expenditure by ministry and sector,
what it buys, and the named project pipeline (rail, port, airport) where officially announced."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

FY0 = 2005
MIN = u.raw_data("fiscal_expenditure", {}).get("by_ministry", [])
ACR = u.raw_data("fiscal_expenditure", {}).get("ministry_acronyms", {}) or {}
ECON = u.raw_data("fiscal_expenditure", {}).get("by_economic_type", [])
EXP = u.all_series("fiscal_expenditure")
G = u.all_series("fiscal_gdp")
POS = u.raw_data("fiscal_position", {}).get("flat", [])

FYS = sorted({r["fy"] for r in MIN if u.yr(r["fy"]) >= FY0}, key=u.yr)
LATEST, PREV = FYS[-1], FYS[-2]

dev, opx = {}, {}
for r in MIN:
    if r["fy"] in FYS:
        (dev if r["type"] == "Development" else opx).setdefault(r["ministry"], {})[r["fy"]] = r["sgd_m"] or 0
MINS = sorted(dev, key=lambda m: -(dev[m].get(LATEST) or 0))
dev_tot = {f: sum(dev[m].get(f, 0) for m in MINS) for f in FYS}
all_tot = {f: dev_tot[f] + sum(opx.get(m, {}).get(f, 0) for m in MINS) for f in FYS}
gdp = {f"FY{u.yr(p['t'])}": p["v"] for p in (G.get("annual / 1 GDP At Current Market Prices") or [])}

# capital injections / capital-type economic classes
cap_classes = {}
for r in ECON:
    if r["fy"] in FYS and r["type"] == "Development":
        cap_classes.setdefault(r["class"], {})[r["fy"]] = r["sgd_m"]

sinca = [r for r in POS if r["item"].startswith("Capitalisation of Nationally Significant")]
depr = [r for r in POS if r["item"].startswith("Depreciation of Nationally Significant")]
cap_map = {r["fy"]: r["sgd_m"] for r in sinca}
dep_map = {r["fy"]: r["sgd_m"] for r in depr}


def sb(x):
    if x is None: return "—"
    return f"S${x:,.0f}m" if abs(x) < 1000 else f"S${x/1000:,.1f}b"

GDPY = max((f for f in FYS if gdp.get(f)), key=u.yr, default=None)   # latest FY with published GDP
dev_gdp = (dev_tot[GDPY] / gdp[GDPY] * 100) if GDPY else None
def pc(x, d=1): return "—" if x is None else f"{x:,.{d}f}%"


d10 = dev_tot[FYS[max(0, len(FYS) - 11)]]
cagr = ((dev_tot[LATEST] / d10) ** (1 / 10) - 1) * 100 if d10 else None
top3 = MINS[:3]

verdict = (
    f"The capital budget for {LATEST} is <b>{sb(dev_tot[LATEST])}</b> — "
    f"<b>{pc(dev_tot[LATEST]/all_tot[LATEST]*100)}</b> of all ministry spending and "
    f"<b>{pc(dev_gdp)}</b> of GDP (on {GDPY} GDP, the latest published), "
    f"growing <b>{pc(cagr)} a year</b> over the past decade. It is concentrated in "
    + ", ".join(f"<b>{ACR.get(m, m)}</b> ({sb(dev[m][LATEST])})" for m in top3) + ". "
    + (f"Separately, under the SINGA Act nationally significant infrastructure is capitalised rather than expensed: "
       f"<b>{sb(cap_map.get(LATEST))}</b> in {LATEST} and <b>{sb(sum(v for v in cap_map.values() if v))}</b> "
       f"cumulatively since FY2021 — against <b>zero</b> depreciation charged in every year so far, because none of "
       f"those assets is yet in service. That whole cost still has to run through future budgets."
       if cap_map.get(LATEST) else "")
)

bl = [
    B.verdict(f"The capital budget, {LATEST}", verdict),
    B.kpis([
        B.kpi("Development expenditure", f"{dev_tot[LATEST]/1000:,.1f}", unit="S$b", asof=LATEST,
              delta=(dev_tot[LATEST]/dev_tot[PREV]-1)*100 if dev_tot[PREV] else None, delta_note="YoY"),
        B.kpi("Share of all spending", f"{dev_tot[LATEST]/all_tot[LATEST]*100:,.1f}", unit="%", asof=LATEST),
        B.kpi("% of GDP", f"{dev_gdp:,.1f}" if dev_gdp else None, unit="%", asof=GDPY),
        B.kpi("10-year growth", f"{cagr:,.1f}" if cagr else None, unit="% p.a.", asof=LATEST),
        B.kpi("Largest capital ministry", ACR.get(MINS[0], MINS[0]), asof=LATEST,
              delta=dev[MINS[0]][LATEST]/dev_tot[LATEST]*100, delta_unit="% of capex", delta_note=""),
        B.kpi("SINGA capitalised", f"{cap_map.get(LATEST, 0)/1000:,.1f}" if cap_map.get(LATEST) else None,
              unit="S$b", asof=LATEST),
    ]),

    B.section("Where the capital goes",
              "Development expenditure is the government's own definition of capital spending: land, infrastructure, "
              "buildings and capital injections into statutory boards, as opposed to operating grants and manpower."),
    B.rank(f"Development expenditure by ministry, {LATEST}",
           [{"name": ACR.get(m, m), "value": dev[m].get(LATEST) or 0} for m in MINS if (dev[m].get(LATEST) or 0) > 0],
           unit="S$m", width="g2"),
    B.bar("Capital budget over time", FYS,
          [B.s(ACR.get(m, m), [dev[m].get(f) for f in FYS]) for m in MINS[:9]],
          unit="S$m", width="g2", height=300),
    B.line("Capital intensity of the state", FYS,
           [B.s("Development as % of total spending", [dev_tot[f]/all_tot[f]*100 for f in FYS], "#38c793"),
            B.s("Development as % of GDP", [dev_tot[f]/gdp[f]*100 if gdp.get(f) else None for f in FYS], "#39a0ed")],
           unit="%", width="g2", area=True, height=280),
]

if cap_classes:
    bl.append(B.bar("Capital spending by economic class", FYS,
                    [B.s(k, [cap_classes[k].get(f) for f in FYS]) for k in
                     sorted(cap_classes, key=lambda k: -(cap_classes[k].get(LATEST) or 0))],
                    unit="S$m", width="g2", height=280,
                    note="What the capital budget is actually bought with — direct government development versus "
                         "capital injections into statutory boards and organisations."))

if cap_map:
    fys_c = [f for f in FYS if cap_map.get(f) is not None]
    bl += [B.section("Nationally significant infrastructure (SINGA)",
                     "Since FY2021 major long-lived infrastructure is capitalised and depreciated over its life rather "
                     "than expensed in the year it is built, and may be debt-funded under the SINGA Act — the one "
                     "constitutionally permitted use of borrowing for spending."),
           B.line("Capitalised, and the depreciation not yet charged", fys_c,
                  [B.s("Capitalised in year", [cap_map.get(f) for f in fys_c], "#38c793"),
                   B.s("Cumulative capitalised", [sum(cap_map.get(g) or 0 for g in fys_c[:k+1]) for k in range(len(fys_c))], "#39a0ed"),
                   B.s("Depreciation charged", [dep_map.get(f) for f in fys_c], "#ef3340")],
                  unit="S$m", width="g2", height=260,
                  note="Depreciation has been nil in every published year: the assets are still under construction. "
                       "The blue line is the deferred charge building up against future budgets.")]

# ---- named project pipeline, only if an official lane supplied it
projects = []
for slug, kind in (("strat_port_projects", "Port"), ("geo_mrt_future", "Rail"), ("strat_aviation", "Aviation")):
    rows = u.rows(slug)
    for r in rows:
        name = r.get("project") or r.get("name") or r.get("line") or r.get("phase")
        if not name:
            continue
        projects.append([kind, name, r.get("agency") or r.get("operator") or "",
                         r.get("capacity") or r.get("target") or "",
                         r.get("cost_sgd_b") or r.get("cost") or None,
                         r.get("year") or r.get("completion") or r.get("target_year") or r.get("opening_year"),
                         r.get("status") or "", r.get("source_url") or r.get("url") or ""])
if projects:
    bl += [B.section("The announced pipeline", "Only projects with an official government or statutory-board announcement."),
           B.table("Major infrastructure projects", ["Domain", "Project", "Agency", "Capacity / target", "Cost S$b", "Year", "Status", ""],
                   projects, fmt=["s", "s", "s", "s", "d1", "s", "tag", "url"], width="g1")]
else:
    bl += [B.section("The announced pipeline"),
           B.html('<div class="card"><h3>Project pipeline</h3><div class="note">Named projects (Tuas Port phases, '
                  'Changi T5, the rail lines under construction) load here once the port, aviation and rail lanes '
                  'have run. Nothing is shown until an official announcement backs it.</div></div>')]

write_web("capex", extra={"blocks": bl}, coverage={"start": FYS[0], "end": FYS[-1]},
          sources=u.sources("fiscal_expenditure", "fiscal_position", "fiscal_gdp", "strat_port_projects", "geo_mrt_future"),
          notes=["Development expenditure is the government's published capital-spending measure; it excludes "
                 "capital spending by statutory boards funded from their own balance sheets (HDB, PSA, LTA borrowings)."])
ckpt_mark("build_capex", rows=len(FYS))
