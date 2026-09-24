"""Resilience tab — the dependency and concentration picture.

Thesis: Singapore's defining structural feature is engineered vulnerability. It imports over 90%
of its food, generates ~95% of its electricity from imported natural gas, historically imported
much of its water, and trades several times its own GDP into a handful of markets. Every other
tab measures how well the machine runs; this one measures what it runs on.
"""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

FD = u.all_series("resil_food")
EN = u.all_series("resil_energy")
PW = u.all_series("strat_energy_power")
WA = u.all_series("strat_energy_water")
CL = u.all_series("strat_energy_climate")
TR = u.all_series("money_trade")
GD = u.all_series("money_gdp")
PORT = u.all_series("strat_port")
FACTS = (u.raw_data("resil_food", {}).get("facts") or []) + (u.raw_data("resil_energy", {}).get("facts") or [])
Y0 = 2005


def sub(store, needle, exclude=()):
    for k, v in store.items():
        if needle.lower() in k.lower() and not any(x.lower() in k.lower() for x in exclude):
            return v
    return None


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


# ---------------------------------------------------------------- food
loc_seafood = sub(FD, "Local Production Of Seafood")
loc_veg = sub(FD, "Local Production Of Vegetables")
loc_eggs = sub(FD, "Local Production Of Hen Shell Eggs")
val_local = sub(FD, "Total Value Of Local Production / points")

# ---------------------------------------------------------------- energy
gen = sub(PW, "generation_gwh")
cons = sub(PW, "consumption_gwh")
NG_pipe = sub(EN, "Natural Gas (NG) > Pipeline NG")
NG_lng = sub(EN, "Natural Gas (NG) > LNG", ) or sub(EN, "> LNG")
crude = sub(EN, "Crude Oil > Crude Oil")

# ---------------------------------------------------------------- water
new_sold = sub(WA, "newater_sold")
pot = sub(WA, "Sales Of Potable Water")
dom = sub(WA, "Domestic Use")
nondom = sub(WA, "Non-Domestic Use")
new_share = sub(WA, "newater_share_of_sales")

# ------------------------------------------------------- trade concentration
MK = ["Mainland China", "Malaysia", "United States Of America", "Hong Kong", "Indonesia", "EU",
      "Taiwan", "Japan", "Republic Of Korea", "Thailand"]
nodx_tot = sub(TR, "nodx_by_market_monthly / Total / points")
nodx = {}
for m in MK:
    s = sub(TR, f"nodx_by_market_monthly / Total > {m} / points")
    if s:
        nodx[m] = s

def annual(pts):
    full = u.complete_years(pts, Y0)
    return [p for p in u.to_annual(pts, "sum", Y0) if int(p["t"]) in full]

nodx_a = {m: annual(s) for m, s in nodx.items()}
tot_a = annual(nodx_tot) if nodx_tot else []
NY = [p["t"] for p in tot_a]
shares = {m: [None if not tv else (u.align(s, NY)[i] or 0) / tv * 100
              for i, tv in enumerate(p["v"] for p in tot_a)] for m, s in nodx_a.items()}
latest_share = {m: (v[-1] if v else None) for m, v in shares.items()}
top4 = sorted((m for m in latest_share if latest_share[m] is not None), key=lambda m: -latest_share[m])[:4]
conc4 = sum(latest_share[m] for m in top4) if top4 else None
# Herfindahl on the published markets — a concentration number, not a published statistic
hhi = sum((latest_share[m] / 100) ** 2 for m in latest_share if latest_share[m]) if latest_share else None

# trade / GDP already computed on the Economy tab; recompute the headline here
exp = sub(TR, "merchandise_exports_by_commodity_monthly / Total Merchandise Exp")
imp = sub(TR, "merchandise_imports_by_commodity_monthly / Total Merchandise Imp")
gdp_a = {str(u.yr(p["t"])): p["v"] for p in (GD.get("industry_current_quarterly / GDP At Current Market Prices / points") or [])}
gdp_y = {}
for p in (GD.get("industry_current_quarterly / GDP At Current Market Prices / points") or []):
    gdp_y[str(u.yr(p["t"]))] = gdp_y.get(str(u.yr(p["t"])), 0) + p["v"]
ea, ia = annual(exp), annual(imp)
tg = [{"t": p["t"], "v": (p["v"] + (u.align(ia, [p["t"]])[0] or 0)) * 1e-3 / gdp_y[p["t"]] * 100}
      for p in ea if gdp_y.get(p["t"])]

teu = sub(PORT, "container_throughput_teu")
bunker = sub(PORT, "bunker_sales_tonnes")

# ------------------------------------------------------------------- verdict
def fact(topic):
    return next((f for f in FACTS if f.get("topic") == topic), None)


f_food, f_elec = fact("food_import_dependency"), fact("electricity_from_imported_gas")
verdict = (
    (f"<b>{f_food['claim']}</b> " if f_food else "")
    + (f"<b>{f_elec['claim']}</b> " if f_elec else "")
    + (f"Water is the one dependency Singapore has engineered down: NEWater alone now supplies "
       f"<b>{L(new_sold):,.0f} million m³</b> a year, <b>{L(new_sold)/(L(pot)+L(new_sold))*100:.0f}%</b> of "
       f"total water sold. " if new_sold and pot else "")
    + (f"On the export side, <b>{conc4:.0f}%</b> of non-oil domestic exports go to just four markets "
       f"({', '.join(top4)}), and two-way merchandise trade runs at <b>{L(tg):,.0f}% of GDP</b>. "
       if conc4 and tg else "")
    + "None of this is a failure of policy — it is the policy. The point of the tab is that the numbers "
      "that make Singapore rich are the same numbers that make it exposed."
)

kpis = []
if f_food:
    kpis.append(B.kpi("Food imported", ">90", unit="%", asof="MSE"))
if f_elec:
    kpis.append(B.kpi("Electricity from imported gas", "~95", unit="%", asof="MTI"))
kpis += [k for k in [
    B.kpi("NEWater supplied", V(L(new_sold), 0), unit="m m³", asof=T(new_sold)) if new_sold else None,
    B.kpi("Potable water sold", V(L(pot), 0), unit="m m³", asof=T(pot)) if pot else None,
    B.kpi("Two-way trade / GDP", V(L(tg), 0), unit="%", asof=T(tg)) if tg else None,
    B.kpi("Top-4 export markets", V(conc4, 0), unit="% of NODX", asof=NY[-1] if NY else "") if conc4 else None,
    B.kpi("Export concentration (HHI)", V(hhi, 3), asof=NY[-1] if NY else "") if hhi else None,
    B.kpi("Electricity generated", V((L(gen) or 0)/1000, 1), unit="TWh", asof=T(gen)) if gen else None,
    B.kpi("Container throughput", V((L(teu) or 0)/1e6, 1), unit="m TEU", asof=T(teu)) if teu else None,
    B.kpi("Local food production value", V(L(val_local), 0), unit="S$m", asof=T(val_local)) if val_local else None,
] if k]

bl = [B.verdict("What Singapore runs on", verdict), B.kpis(kpis)]

if FACTS:
    bl += [B.section("The dependencies, as the government states them",
                     "Where no time series exists, the official statement does — quoted, dated and linked "
                     "rather than turned into a number this platform cannot support."),
           B.table("Official statements on dependency", ["Topic", "Statement", "Publisher", "As at", ""],
                   [[f.get("topic", "").replace("_", " ").title(), f.get("claim"), f.get("publisher"),
                     f.get("date"), f.get("source_url")] for f in FACTS],
                   fmt=["s", "s", "s", "s", "url"], width="g1")]

if loc_veg or loc_seafood:
    fy = sorted({p["t"] for s in (loc_veg, loc_seafood, loc_eggs) for p in (s or [])})
    bl += [B.section("Food",
                     "The 30-by-30 target — 30% of nutritional needs produced locally by 2030 — is tracked on "
                     "the <a href='#targets'>Targets</a> tab. This is the production behind it."),
           B.line("Local food production", fy,
                  [B.s("Vegetables, tonnes", u.align(loc_veg, fy), "#38c793"),
                   B.s("Seafood, tonnes", u.align(loc_seafood, fy), "#39a0ed"),
                   B.s("Hen shell eggs, millions", u.align(loc_eggs, fy), "#f0a832")],
                  unit="", width="g2", height=280,
                  note="Three different units on one axis — read each line against itself, not the others.")]
    if val_local:
        bl.append(B.line("Value of local food production", [p["t"] for p in val_local],
                         [B.s("Total", [p["v"] for p in val_local], "#ef3340")],
                         unit="S$m", width="g2", height=260, area=True))

if gen or NG_pipe:
    bl.append(B.section("Energy",
                        "Singapore has no hydrocarbons of its own. Everything below is imported."))
    if gen:
        gy = [str(p["t"]) for p in gen if u.yr(p["t"]) >= Y0]
        bl.append(B.line("Electricity generation and consumption", gy,
                         [B.s("Generation, GWh", u.align(gen, gy), "#f0a832"),
                          B.s("Consumption, GWh", u.align(cons, gy), "#39a0ed")],
                         unit="GWh", width="g2", height=270))
    if NG_pipe or crude:
        ey = sorted({p["t"] for s in (NG_pipe, NG_lng, crude) for p in (s or [])})
        bl.append(B.line("Energy imports by type", ey,
                         [B.s("Crude oil, ktoe", u.align(crude, ey), "#ef3340"),
                          B.s("Pipeline natural gas, ktoe", u.align(NG_pipe, ey), "#39a0ed")]
                         + ([B.s("LNG, ktoe", u.align(NG_lng, ey), "#38c793")] if NG_lng else []),
                         unit="ktoe", width="g2", height=270,
                         note="EMA's energy-balance series; the latest published year lags the electricity data."))

if pot or new_sold:
    wy = sorted({p["t"] for s in (pot, new_sold, dom, nondom) for p in (s or []) if u.yr(p["t"]) >= Y0})
    bl += [B.section("Water",
                     "The dependency Singapore has spent fifty years engineering down. The 1962 Johor River "
                     "agreement expires in 2061; NEWater and desalination are the answer to that date."),
           B.line("Water sold by type", wy,
                  [B.s("Potable", u.align(pot, wy), "#39a0ed"), B.s("NEWater", u.align(new_sold, wy), "#22d3ee")],
                  unit="million m³", width="g2", height=270),
           B.line("Water use, domestic vs non-domestic", wy,
                  [B.s("Domestic", u.align(dom, wy), "#38c793"), B.s("Non-domestic", u.align(nondom, wy), "#f0a832")],
                  unit="million m³", width="g2", height=270)]

if shares:
    bl += [B.section("Trade concentration",
                     "Openness is the whole economic model, and it is also the exposure. These are non-oil "
                     "domestic exports — goods actually made here — by destination."),
           B.bar("Non-oil domestic exports by market", NY,
                 [B.s(m, u.align(nodx_a[m], NY)) for m in sorted(nodx_a, key=lambda m: -(latest_share.get(m) or 0))],
                 unit="S$ thousand", width="g2", height=290),
           B.line("Share of non-oil domestic exports", NY,
                  [B.s(m, shares[m]) for m in sorted(shares, key=lambda m: -(latest_share.get(m) or 0))[:8]],
                  unit="%", width="g2", height=290,
                  note="The re-rating of Mainland China against the United States over twenty years is the "
                       "single most consequential line on this tab.")]
    if tg:
        bl.append(B.line("Two-way merchandise trade as a share of GDP", [p["t"] for p in tg],
                         [B.s("Exports + imports / GDP", [p["v"] for p in tg], "#a78bfa")],
                         unit="%", width="g2", height=260, area=True,
                         note="Derived here from monthly trade and quarterly GDP. Above 100% is normal for an "
                              "entrepôt: the same goods are counted entering and leaving."))
    bl.append(B.rank(f"Export market concentration, {NY[-1] if NY else ''}",
                     [{"name": m, "value": latest_share[m]} for m in
                      sorted(latest_share, key=lambda m: -(latest_share[m] or 0)) if latest_share[m]],
                     unit="%", width="g2",
                     note=f"Herfindahl index across the published markets is {hhi:.3f}. "
                          "Computed here, not published — and only over the markets SingStat breaks out."
                          if hhi else None))

bl += [B.section("What this tab still cannot show",
                 "Named rather than estimated, consistent with the rest of the platform."),
       B.html('<div class="card"><div class="note">'
              '<b>Sea level and coastal exposure</b> — the Meteorological Service publishes climate series, but '
              'the fetch for them did not complete; the S$100bn/100-year coastal-protection commitment is a '
              'statement, not a series.<br>'
              '<b>Strategic stockpiles</b> — the rice stockpile scheme is public policy but holding levels are '
              'not published.<br>'
              '<b>Transhipment share of port throughput</b> — MPA publishes total throughput, not the '
              'transhipment split, so the "how much of the port is just passing through" question stays open.<br>'
              '<b>Energy import series stop at 2020</b> in EMA\'s published balance, while electricity data runs '
              'to 2025 — the gap is EMA\'s, not this platform\'s.</div></div>')]

write_web("resilience", extra={"blocks": bl},
          coverage={"start": str(Y0), "end": max([T(gen), T(pot), NY[-1] if NY else "", T(val_local)])},
          sources=u.sources("resil_food", "resil_energy", "strat_energy_power", "strat_energy_water",
                            "money_trade", "money_gdp", "strat_port"),
          notes=["Food and electricity dependency percentages are official government statements, quoted and "
                 "linked, because no annual series is published for either.",
                 "Export concentration and the Herfindahl index are computed here from SingStat's NODX-by-market "
                 "table and cover only the markets SingStat breaks out separately.",
                 "Two-way trade as a share of GDP is derived from monthly merchandise trade and quarterly GDP."])
ckpt_mark("build_resilience", rows=len(NY))
print(f"  resilience: {len(bl)} blocks, {len(nodx)} export markets, {len(FACTS)} official statements")
