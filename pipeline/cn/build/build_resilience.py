"""Resilience tab (China) -- the physical inputs the country runs on: energy and its carbon intensity,
the electricity and renewables build, oil and gas dependence on imports, grain, water and air. NBS
communiqué annuals carry the recent years; World Bank republications carry the long history. Trade
concentration by partner is a named gap -- the external file this platform holds is balance-of-payments
and external debt, with no partner breakdown."""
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
M = lambda s: {p["t"]: p["v"] for p in s}

CY = cq_years()
# ------------------------------------------------------------------------- energy
en, _ = cq_series("energy_consumption_10k_tce")
en_i, _ = cq_series("energy_intensity_change_pct")
co2_i, _ = cq_series("co2_intensity_change_pct")
coal, _ = cq_series("coal_share_pct")
clean, _ = cq_series("clean_energy_share_pct")
elec, _ = cq_series("electricity_generation_100m_kwh")
wind, _ = cq_series("wind_capacity_10k_kw")
solar, _ = cq_series("solar_capacity_10k_kw")
oil_o, _ = cq_series("crude_oil_output_10k_t")
oil_m, _ = cq_series("crude_oil_imports_10k_t")
gas, _ = cq_series("natural_gas_output_100m_m3")
grain, _ = cq_series("grain_output_10k_t")
water, _ = cq_series("water_consumption_100m_m3")

OO, OM = M(oil_o), M(oil_m)
oil_dep = [{"t": y, "v": OM[y] / (OM[y] + OO[y]) * 100} for y in CY if OO.get(y) and OM.get(y)]   # derived
ws = [{"t": p["t"], "v": p["v"] + q["v"]} for p in wind for q in solar if p["t"] == q["t"]]        # derived

GRAIN_FLOOR_T = 650e6     # policy target, not a measured series -- labelled everywhere it is used
grain_margin = [{"t": p["t"], "v": (p["v"] / GRAIN_FLOOR_T - 1) * 100} for p in grain]             # derived

renew, imp_en, coal_el = wb2("EG.FEC.RNEW.ZS"), wb2("EG.IMP.CONS.ZS"), wb2("EG.ELC.COAL.ZS")
pm25, arable, fresh_w, fresh_pc = wb2("EN.ATM.PM25.MC.M3"), wb2("AG.LND.ARBL.HA.PC"), wb2("ER.H2O.FWTL.ZS"), wb2("ER.H2O.INTR.PC")
cereal, fuel_imp = wb2("AG.PRD.CREL.MT"), wb2("TM.VAL.FUEL.ZS.UN")
co2_pc = wb("EN.GHG.CO2.PC.CE.AR5")
exp_gdp, imp_gdp = wb("NE.EXP.GNFS.ZS"), wb("NE.IMP.GNFS.ZS")

verdict = (
    (f"China burns <b>{L(en)/1e9:,.2f} billion tonnes of coal equivalent</b> a year ({T(en)}) and still takes "
     f"<b>{L(coal):.1f}%</b> of it from coal — but the coal share is falling about a point and a half a year "
     f"while clean energy has reached <b>{L(clean):.1f}%</b>, and energy intensity "
     f"{'fell' if L(en_i) < 0 else 'rose'} <b>{abs(L(en_i)):.1f}%</b> and carbon intensity "
     f"{'fell' if L(co2_i) < 0 else 'rose'} <b>{abs(L(co2_i)):.1f}%</b> in the latest year alone. "
     if en and coal and clean and en_i and co2_i else "")
    + (f"The build behind that is enormous: <b>{L(solar)/1e9:,.2f} TW</b> of solar and "
       f"<b>{L(wind)/1e9:,.2f} TW</b> of wind capacity, and <b>{L(elec)/1e12:,.1f} trillion kWh</b> generated. "
       if solar and wind and elec else "")
    + (f"The exposure is liquid fuel, not electricity: <b>{L(oil_dep):.0f}%</b> of the crude China uses is "
       f"imported (derived here from output and import tonnage), against domestic output of "
       f"<b>{L(oil_o)/1e6:,.0f} million tonnes</b>. " if oil_dep and oil_o else "")
    + (f"Food is the opposite story — grain output of <b>{L(grain)/1e6:,.0f} million tonnes</b> sits "
       f"<b>{L(grain_margin):+.0f}%</b> above the 650-million-tonne national floor. " if grain else "")
    + (f"Water use is <b>{L(water)/1e9:,.0f} billion m³</b> a year" if water else "")
    + (f" and PM2.5 exposure averages <b>{L(pm25):.0f} µg/m³</b>, still several times the WHO guideline."
       if pm25 else ".")
)

bl = [
    B.verdict("What China runs on", verdict),
    B.kpis([k for k in [
        B.kpi("Energy consumption", V(D(en, 1e9), 2), unit="bn tce", asof=T(en)),
        B.kpi("Energy intensity", V(L(en_i)), unit="% change", asof=T(en_i)),
        B.kpi("CO₂ intensity", V(L(co2_i)), unit="% change", asof=T(co2_i)),
        B.kpi("Coal share of energy", V(L(coal)), unit="%", asof=T(coal), invert=True),
        B.kpi("Clean energy share", V(L(clean)), unit="%", asof=T(clean)),
        B.kpi("Electricity generated", V(D(elec, 1e12), 1), unit="trillion kWh", asof=T(elec)),
        B.kpi("Wind + solar capacity", V(D(ws, 1e9), 2), unit="TW", asof=T(ws)),
        B.kpi("Crude oil imported", V(L(oil_dep), 0), unit="% of crude used", asof=T(oil_dep), invert=True),
        B.kpi("Natural gas output", V(D(gas, 1e9), 0), unit="bn m³", asof=T(gas)),
        B.kpi("Grain output", V(D(grain, 1e6), 0), unit="m tonnes", asof=T(grain),
              delta=L(grain_margin), delta_note="vs 650m t floor"),
        B.kpi("Water consumption", V(D(water, 1e9), 0), unit="bn m³", asof=T(water)),
        B.kpi("PM2.5 exposure", V(L(pm25), 0), unit="µg/m³", asof=T(pm25), invert=True),
        B.kpi("Energy imported", V(L(imp_en), 0), unit="% of energy use", asof=T(imp_en), invert=True),
        B.kpi("Arable land per person", V(L(arable), 3), unit="ha", asof=T(arable)),
    ] if k and k["value"] is not None]),
]

if en:
    bl += [B.section("Energy: how much, and how dirty",
                     "Total consumption in tonnes of coal equivalent, and the two intensity numbers the state "
                     "actually manages to — energy and carbon per unit of GDP, both reported as annual "
                     "percentage changes rather than levels."),
           B.line("Total energy consumption", CY, [B.s("Energy consumed", align(en, CY), "#ef3340")],
                  unit="tce", width="g2", height=260, area=True, x_every=1,
                  note="Tonnes of coal equivalent. Consumption is still rising: the decarbonisation is in the "
                       "mix and the intensity, not in the total."),
           B.bar("Energy and carbon intensity, annual change", CY,
                 [B.s("Energy per unit of GDP", align(en_i, CY), "#39a0ed"),
                  B.s("CO₂ per unit of GDP", align(co2_i, CY), "#5f6b7c")],
                 unit="%", width="g2", height=260, stacked=False, x_every=1,
                 note="Negative is the target. These are the numbers the Five-Year Plan sets binding targets "
                      "against, which is why the communiqué prints them as changes and not as levels."),
           B.line("Coal and clean energy shares of consumption", CY,
                  [B.s("Coal", align(coal, CY), "#5f6b7c"), B.s("Clean energy", align(clean, CY), "#38c793")],
                  unit="%", width="g2", height=260, zero=False, x_every=1,
                  note="'Clean energy' is the communiqué's own category: gas, hydro, nuclear, wind and solar "
                       "together. The two lines do not sum to 100 — oil is the remainder.")]
if elec:
    bl += [B.section("The electricity build"),
           B.line("Electricity generated", CY, [B.s("Generation", align(elec, CY), "#f0a832")], unit="kWh",
                  width="g2", height=260, area=True, x_every=1),
           B.bar("Wind and solar capacity installed", CY,
                 [B.s("Solar", align(solar, CY), "#f0a832"), B.s("Wind", align(wind, CY), "#39a0ed")],
                 unit="kW", width="g2", height=270, x_every=1,
                 note="Installed capacity at year end, stacked. Solar overtook wind in 2021 and has since "
                      "roughly doubled again — this is the fastest-moving series on the tab.")]
if coal_el:
    EY = years(coal_el, renew, start=1990)
    bl.append(B.line("Coal-fired electricity and renewable energy, the longer series", EY,
                     [B.s("Electricity from coal, % of generation", align(coal_el, EY), "#5f6b7c"),
                      B.s("Renewables, % of final energy consumption", align(renew, EY), "#38c793")],
                     unit="%", width="g2", height=260, zero=False,
                     note="World Bank / IEA republication. Two different denominators on one axis: coal's "
                          "share of electricity, and renewables' share of all final energy. The renewables "
                          "series ends in 2021 and the coal series in 2023."))

if oil_o:
    bl += [B.section("Where the fuel comes from",
                     "The one place China is structurally dependent on the outside world. Electricity it "
                     "builds; crude it buys."),
           B.bar("Crude oil: domestic output and imports", CY,
                 [B.s("Domestic output", align(oil_o, CY), "#38c793"),
                  B.s("Imports", align(oil_m, CY), "#ef3340")],
                 unit="tonnes", width="g2", height=270, x_every=1,
                 note="Stacked, so the bar height is apparent crude supply. Domestic output has been roughly "
                      "flat for a decade while imports have grown."),
           B.line("Share of crude oil imported", [p["t"] for p in oil_dep],
                  [B.s("Imported", [p["v"] for p in oil_dep], "#ef3340")], unit="%", width="g2", height=250,
                  zero=False, x_every=1,
                  note="DERIVED here: imports ÷ (imports + domestic output). It is an apparent-consumption "
                       "approximation — it ignores stock changes, refined-product trade and re-exports — and "
                       "is not a published ratio."),
           B.line("Natural gas output", CY, [B.s("Output", align(gas, CY), "#39a0ed")], unit="m³",
                  width="g2", height=250, x_every=1,
                  note="Domestic production only. The communiqué does not print gas imports, so no "
                       "import-dependence figure is derived for gas.")]
if imp_en or fuel_imp:
    FY = years(imp_en, fuel_imp, start=1990)
    bl.append(B.line("Energy dependence, the World Bank measures", FY,
                     [B.s("Net energy imports, % of energy use", align(imp_en, FY), "#a78bfa"),
                      B.s("Fuel imports, % of merchandise imports", align(fuel_imp, FY), "#f0a832")],
                     unit="%", width="g2", height=260, zero=False,
                     note="China was a net energy exporter until the mid-1990s — the first line starts "
                          "negative. It measures all energy, which is why it is far below the crude-only "
                          "share above."))

if grain:
    bl += [B.section("Food",
                     "Grain output against the national floor, and the land it is grown on."),
           B.line("Grain output", CY, [B.s("Grain", align(grain, CY), "#38c793")], unit="tonnes",
                  width="g2", height=260, x_every=1, zero=False,
                  note="Output has set a record in every year of this window. The 650 million tonne "
                       "(1.3 trillion jin) figure quoted alongside it is the national grain-security floor — "
                       "a stated policy target, not a measured series, and not fetched by this platform."),
           B.bar("Margin above the 650 million tonne floor", [p["t"] for p in grain_margin],
                 [B.s("% above the floor", [p["v"] for p in grain_margin], "#38c793")], unit="%",
                 width="g2", height=240, stacked=False, x_every=1,
                 note="DERIVED here: published grain output over the stated 650m-tonne policy floor. The floor "
                      "is a target this platform quotes, not a number it has fetched from a document.")]
if cereal:
    CRY = years(cereal, start=1961)
    bl.append(B.line("Cereal production, sixty years", CRY,
                     [B.s("Cereals", align(cereal, CRY), "#38c793")], unit="tonnes", width="g2", height=250,
                     note="World Bank / FAO. 'Cereals' is a narrower basket than the NBS 'grain' (粮食), which "
                          "also counts soybeans and tubers, so the level sits below the communiqué line."))
if arable:
    AY = years(arable, start=1961)
    bl.append(B.line("Arable land per person", AY, [B.s("Hectares per person", align(arable, AY), "#f0a832")],
                     unit="ha", width="g2", height=250,
                     note="Under 0.08 hectares a head — roughly a third of the world average. The output "
                          "records above are yield and input intensity, not more land."))

if water:
    bl += [B.section("Water"),
           B.line("Total water consumption", CY, [B.s("Water used", align(water, CY), "#39a0ed")], unit="m³",
                  width="g2", height=250, zero=False, x_every=1,
                  note="Essentially flat for a decade while the economy doubled — the clearest case of "
                       "decoupling in the Chinese data.")]
if fresh_w:
    WY = years(fresh_w, fresh_pc, start=1980)
    bl += [B.line("Freshwater withdrawals as a share of internal resources", WY,
                  [B.s("Withdrawals", align(fresh_w, WY), "#39a0ed")], unit="%", width="g2", height=240,
                  note="World Bank / FAO AQUASTAT. A national average over a country whose water is in the "
                       "south and whose people and industry are in the north — the north-China basins run far "
                       "above this figure."),
           B.line("Renewable internal freshwater per person", WY,
                  [B.s("Per person", align(fresh_pc, WY), "#22d3ee")], unit="m³", width="g2", height=240,
                  note="Falling with population growth and then flat; around a quarter of the world average.")]

if pm25:
    bl += [B.section("Air and carbon"),
           B.line("PM2.5 exposure", years(pm25, start=1990),
                  [B.s("Mean annual exposure", align(pm25, years(pm25, start=1990)), "#5f6b7c")],
                  unit="µg/m³", width="g2", height=250,
                  note="Population-weighted mean exposure. Down by about a third from the 2013 peak — the "
                       "'war on pollution' is visible in the series — but still several times the WHO "
                       "guideline of 5 µg/m³.")]
if co2_pc:
    bl.append(B.line("CO₂ emissions per person", years(co2_pc, start=1970),
                     [B.s("Tonnes per person", align(co2_pc, years(co2_pc, start=1970)), "#ef3340")],
                     unit="tonnes", width="g2", height=250,
                     note="Excluding land use. China passed the EU average during the 2010s; the intensity "
                          "figures at the top of the tab are falling, the per-head level is not yet."))

if exp_gdp:
    XY = years(exp_gdp, imp_gdp, start=1960)
    bl += [B.section("Trade exposure",
                     "Partner-by-partner concentration is not available to this platform (see the gaps below), "
                     "so exposure is shown as openness — how much of the economy crosses a border at all."),
           B.line("Exports and imports as a share of GDP", XY,
                  [B.s("Exports", align(exp_gdp, XY), "#38c793"), B.s("Imports", align(imp_gdp, XY), "#ef3340")],
                  unit="% of GDP", width="g2", height=260,
                  note="Both peaked around 2006 and have fallen by more than half since: the economy has grown "
                       "faster than its trade. That is a different kind of resilience from diversifying "
                       "partners, and it is the only one these sources can measure.")]

gaps = ["<b>Trade concentration by partner</b> — the share of exports going to the United States, the EU, "
        "ASEAN and the rest — is not in any file this platform holds. The external dataset here is SAFE's "
        "balance of payments, international investment position and external debt, which have no partner "
        "breakdown; customs (GACC) publishes the partner tables and was not fetched.",
        "<b>The 650 million tonne grain floor</b> is a stated national policy target quoted on this tab, not a "
        "series fetched from a document. Everything drawn against it is labelled as derived.",
        "<b>Coal, oil and gas reserves, and strategic petroleum reserve holdings</b> are not published by "
        "China as a series.",
        "<b>Energy balances by fuel</b> (the full production/import/consumption table) are in the energy "
        "yearbook, which is not reachable from this network; the communiqué prints only the coal and "
        "clean-energy shares.",
        "<b>The World Bank fossil-fuel-share indicator</b> (EG.USE.COMM.FO.ZS) reports 0% for recent years — a "
        "defect in a discontinued series — so it is deliberately not charted.",
        "<b>Water by basin and by use</b> (agriculture, industry, household) is in the Ministry of Water "
        "Resources bulletin; only the national total is in the communiqué."]
bl += [B.section("What this tab cannot show", "Named rather than estimated."),
       B.html('<div class="card"><div class="note">' + "<br>".join(gaps) + "</div></div>")]

write_web("resilience", extra={"blocks": bl},
          coverage={"start": "1960", "end": max([t for t in [T(en), T(grain), T(elec)] if t] or [""])},
          sources=sources("cn_communique", "cn_macro", "cn_macro2"),
          notes=["Energy consumption, the intensity changes, coal and clean-energy shares, electricity "
                 "generation, wind and solar capacity, crude output and imports, gas output, grain output and "
                 "water consumption are from each year's NBS Statistical Communiqué (2018 onward), converted "
                 "from 亿吨标准煤 / 亿千瓦时 / 万千瓦 / 万吨 / 亿立方米; the raw file keeps the published sentence "
                 "behind every figure.",
                 "The crude-oil import share, the combined wind+solar capacity and the margin above the grain "
                 "floor are DERIVED here. The import share is an apparent-consumption approximation that "
                 "ignores stock changes and refined-product trade.",
                 "The 650 million tonne (1.3 trillion jin) grain floor is a stated national policy target "
                 "quoted here, not a figure fetched from a source document.",
                 "Renewable share, energy imports, coal-fired electricity, PM2.5, arable land, freshwater and "
                 "cereal production are World Bank WDI republications of Chinese and FAO/IEA data; several end "
                 "between 2021 and 2023 and are labelled on the charts where they do. The WDI fossil-fuel "
                 "share indicator returns 0% for recent years and is not used.",
                 "Trade concentration by partner is not available: the external file this platform holds is "
                 "SAFE balance-of-payments and external-debt data with no partner breakdown."]
                + (["cn_macro2 had not landed when this tab was built — the renewables, energy-import, PM2.5, "
                    "arable-land, freshwater and cereal blocks are absent."] if not HAVE2 else []))
ckpt_mark("build_resilience", rows=len(CY))
print(f"  resilience: {len(bl)} blocks, cn_macro2={HAVE2}")
