"""Transport tab (China) -- the fleet (civil vehicles, private cars, new-energy vehicles), what gets
built each year (the communiqué prints network ADDITIONS, not the stock), and what moves (passenger
trips, freight tonnage, parcels, air passengers). Network stock comes from the World Bank's rail series;
the metro/urban-rail figures the communiqué does not print are named as a gap."""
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
SUM = lambda p: sum(q["v"] for q in p) if p else None

CY = cq_years()
veh, _ = cq_series("civil_vehicles_10k")
cars, _ = cq_series("private_cars_10k")
nev_o, _ = cq_series("nev_output_10k")
nev_s, _ = cq_series("nev_stock_10k")
rail_new, _ = cq_series("railway_new_km")
hsr_new, _ = cq_series("hsr_new_km")
expw_new, _ = cq_series("expressway_new_km")
pax_vol, _ = cq_series("passenger_volume_10k")
frt_vol, _ = cq_series("freight_volume_10k_t")
parcels, _ = cq_series("express_parcels_100m")
air_pax, _ = cq_series("civil_aviation_passengers_10k")
airports, _ = cq_series("airports_new")
rail_km = wb2("IS.RRS.TOTL.KM")
air_pax_wb, air_frt_wb = wb2("IS.AIR.PSGR"), wb2("IS.AIR.GOOD.MT.K1")

pop, _ = cq_series("pop_yearend_10k")
POPM = {p["t"]: p["v"] for p in pop}
cars_1k = [{"t": p["t"], "v": p["v"] / POPM[p["t"]] * 1000} for p in cars if POPM.get(p["t"])]   # derived
nev_share = [{"t": p["t"], "v": p["v"] / q["v"] * 100} for p in nev_s for q in veh if p["t"] == q["t"]]  # derived

MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
mof_t = [(y, ((MOF[y].get("expenditure") or {}).get("交通运输支出") or {}).get("value_100m"))
         for y in sorted(MOF) if str(y).isdigit()]
mof_t = [(y, v * 100.0) for y, v in mof_t if v is not None]      # 亿元 -> CN¥m

verdict = (
    (f"China has <b>{L(veh)/1e6:,.0f} million</b> registered civil vehicles and "
     f"<b>{L(cars)/1e6:,.0f} million</b> private cars ({T(veh)}) — about <b>{L(cars_1k):.0f} cars per 1,000 "
     f"people</b>, still roughly a third of the American rate. " if veh and cars and cars_1k else "")
    + (f"New-energy vehicle output is <b>{L(nev_o)/1e6:,.1f} million</b> a year" if nev_o else "")
    + (f" and the NEV fleet has reached <b>{L(nev_s)/1e6:,.0f} million</b> vehicles, "
       f"<b>{L(nev_share):.0f}%</b> of everything on the road. " if nev_s and nev_share else ". ")
    + (f"The build rate is still extraordinary: <b>{L(rail_new):,.0f} km</b> of railway opened in {T(rail_new)}, "
       f"<b>{L(hsr_new):,.0f} km</b> of it high-speed, plus <b>{L(expw_new):,.0f} km</b> of expressway — and "
       f"<b>{SUM(rail_new):,.0f} km</b> of railway in the {len(rail_new)} years this tab covers, of which "
       f"{SUM(hsr_new):,.0f} km high-speed (added up here from the annual figures). "
       if rail_new and hsr_new and expw_new else "")
    + (f"The system carried <b>{L(pax_vol)/1e9:,.1f} billion</b> passenger trips and "
       f"<b>{L(frt_vol)/1e9:,.1f} billion tonnes</b> of freight" if pax_vol and frt_vol else "")
    + (f", flew <b>{L(air_pax)/1e6:,.0f} million</b> air passengers" if air_pax else "")
    + (f" and delivered <b>{L(parcels)/1e9:,.0f} billion</b> express parcels." if parcels else ".")
)

bl = [
    B.verdict(f"Transport, {T(veh)}", verdict),
    B.kpis([k for k in [
        B.kpi("Civil vehicles", V(D(veh, 1e6), 0), unit="m", asof=T(veh)),
        B.kpi("Private cars", V(D(cars, 1e6), 0), unit="m", asof=T(cars)),
        B.kpi("Cars per 1,000 people", V(L(cars_1k), 0), asof=T(cars_1k)),
        B.kpi("NEV output", V(D(nev_o, 1e6)), unit="m a year", asof=T(nev_o)),
        B.kpi("NEV fleet", V(D(nev_s, 1e6), 0), unit="m", asof=T(nev_s)),
        B.kpi("Railway opened", V(L(rail_new), 0), unit="km in year", asof=T(rail_new)),
        B.kpi("High-speed rail opened", V(L(hsr_new), 0), unit="km in year", asof=T(hsr_new)),
        B.kpi("Expressway opened", V(L(expw_new), 0), unit="km in year", asof=T(expw_new)),
        B.kpi("Rail network", V(D(rail_km, 1000), 0), unit="thousand km", asof=T(rail_km)),
        B.kpi("Passenger trips", V(D(pax_vol, 1e9), 1), unit="bn a year", asof=T(pax_vol)),
        B.kpi("Freight carried", V(D(frt_vol, 1e9), 1), unit="bn tonnes", asof=T(frt_vol)),
        B.kpi("Express parcels", V(D(parcels, 1e9), 0), unit="bn a year", asof=T(parcels)),
    ] if k and k["value"] is not None]),
]

if veh:
    bl += [B.section("The fleet",
                     "Registered vehicles at year end, from each year's NBS Statistical Communiqué."),
           B.line("Civil vehicles and private cars", CY,
                  [B.s("All civil vehicles", align(veh, CY), "#39a0ed"),
                   B.s("Private cars", align(cars, CY), "#ef3340")],
                  unit="vehicles", width="g2", height=270, x_every=1),
           B.line("Private cars per 1,000 people", [p["t"] for p in cars_1k],
                  [B.s("Cars per 1,000", [p["v"] for p in cars_1k], "#f0a832")], unit="per 1,000",
                  width="g2", height=250, x_every=1,
                  note="Derived here: communiqué car count over the same communiqué's year-end population. "
                       "Motorisation is still well below rich-country levels, which is the headroom the "
                       "industry is built on.")]
if nev_o:
    bl.append(B.bar("New-energy vehicle output", CY,
                    [B.s("Output in year", align(nev_o, CY), "#38c793")], unit="vehicles",
                    width="g2", height=260, stacked=False, x_every=1,
                    note="Production, not sales. The communiqué has printed the NEV fleet total only for the "
                         "last two years, so the stock is shown as a KPI rather than a line."))

if rail_new:
    bl += [B.section("What gets built each year",
                     "The communiqué prints network ADDITIONS, not the network. Each bar is that year's new "
                     "line opened — the stock is the running total, not the bar height."),
           B.bar("Railway and expressway opened in the year", CY,
                 [B.s("High-speed rail", align(hsr_new, CY), "#ef3340"),
                  B.s("Other railway", [(a - b) if a is not None and b is not None else None
                                        for a, b in zip(align(rail_new, CY), align(hsr_new, CY))], "#39a0ed"),
                  B.s("Expressway", align(expw_new, CY), "#f0a832")],
                 unit="km", width="g2", height=280, x_every=1,
                 note="'Other railway' is derived here as total railway opened minus the high-speed figure, "
                      "both as printed in the same communiqué sentence."),
           B.table("Network added, year by year",
                   ["Year", "Railway km", "of which high-speed", "Expressway km", "Airports added"],
                   [[y, next((p["v"] for p in rail_new if p["t"] == y), None),
                     next((p["v"] for p in hsr_new if p["t"] == y), None),
                     next((p["v"] for p in expw_new if p["t"] == y), None),
                     next((p["v"] for p in airports if p["t"] == y), None)] for y in reversed(CY)],
                   fmt=["s", "int", "int", "int", "int"], width="g1",
                   foot=f"Additions, not stock. Summed over {CY[0]}-{CY[-1]} this is "
                        f"{SUM(rail_new):,.0f} km of railway ({SUM(hsr_new):,.0f} km high-speed), "
                        f"{SUM(expw_new):,.0f} km of expressway and {SUM(airports):,.0f} new civil airports — "
                        f"totals derived here by adding the published annual figures.")]
if rail_km:
    RY = years(rail_km, start=1995)
    bl.append(B.line("Rail network, total route-km", RY,
                     [B.s("Route-km", align(rail_km, RY), "#a78bfa")], unit="km", width="g2", height=250,
                     zero=False,
                     note="The stock, from the World Bank's republication of Chinese railway returns. It ends "
                          "in 2021 — the World Bank's gap — so the additions above run four years further "
                          "forward than this line."))

if pax_vol:
    bl += [B.section("What moves",
                     "Volumes across all modes, as the communiqué reports them."),
           B.line("Passenger trips, all modes", CY,
                  [B.s("Passenger trips", align(pax_vol, CY), "#39a0ed")], unit="trips",
                  width="g2", height=260, x_every=1,
                  note="All modes. The pandemic collapse and the incomplete recovery are both visible: 2025 "
                       "is still below 2019."),
           B.line("Freight carried", CY, [B.s("Freight", align(frt_vol, CY), "#f0a832")], unit="tonnes",
                  width="g2", height=260, x_every=1, area=True,
                  note="Freight never fell the way passenger travel did — goods kept moving through 2020.")]
if air_pax:
    bl.append(B.line("Civil aviation passengers", CY,
                     [B.s("Passengers carried", align(air_pax, CY), "#ef3340")], unit="trips",
                     width="g2", height=250, x_every=1,
                     note="The same series appears on the Port & Air tab, on the same basis."))
if air_pax_wb:
    AY = years(air_pax_wb, start=1974)
    bl.append(B.line("Air passengers carried, the longer series", AY,
                     [B.s("Passengers", align(air_pax_wb, AY), "#ef3340")], unit="passengers",
                     width="g2", height=250,
                     note="World Bank / ICAO, carriers registered in China, back to 1974. It ends in 2023 and "
                          "counts passengers on Chinese carriers rather than the communiqué's domestic total, "
                          "so the two levels differ."))
if parcels:
    bl.append(B.line("Express parcels delivered", CY,
                     [B.s("Parcels", align(parcels, CY), "#38c793")], unit="count", width="g2", height=250,
                     area=True, x_every=1,
                     note="Roughly 140 parcels per person per year — the clearest single measure of how much "
                          "of Chinese retail has moved online."))
if mof_t:
    bl += [B.section("What it costs"),
           B.bar("Central and local budget: transport expenditure", [y for y, _ in mof_t],
                 [B.s("交通运输支出", [v for _, v in mof_t], "#5f6b7c")], unit="CN¥m", width="g2", height=250,
                 stacked=False, x_every=1,
                 note="Ministry of Finance budget-execution reports, general public budget only. It excludes "
                      "the railway and highway construction funded off-budget through China State Railway "
                      "Group and local government special bonds, which is most of the capital spending.")]

gaps = ["<b>Urban rail / metro</b> — route-km and ridership are published by the Ministry of Transport in a "
        "monthly release, not in the annual NBS communiqué, so the world's largest metro build-out does not "
        "appear on this tab at all.",
        "<b>Road and expressway network stock</b> is in the Ministry of Transport's annual statistical "
        "bulletin; the communiqué prints only the kilometres added each year, so the running totals here are "
        "additions summed, not the published network length.",
        "<b>Vehicle fleet by fuel, age or make</b> is published by the Ministry of Public Security's traffic "
        "bureau and is not machine-readable from this network.",
        "<b>Passenger-km and tonne-km</b> (the volume measures that weight distance) are in the yearbook's "
        "transport tables, which recent editions publish as scanned images."]
bl += [B.section("What this tab cannot show", "Named rather than estimated."),
       B.html('<div class="card"><div class="note">' + "<br>".join(gaps) + "</div></div>")]

write_web("transport", extra={"blocks": bl},
          coverage={"start": CY[0] if CY else "", "end": T(veh)},
          sources=sources("cn_communique", "cn_macro2", "cn_mof"),
          notes=["Vehicles, NEV output and stock, network additions, passenger and freight volumes, parcels, "
                 "air passengers and new airports are from each year's NBS Statistical Communiqué (2018 "
                 "onward), converted from 万辆 / 公里 / 亿人次 / 亿吨 / 亿件; the raw file keeps the published "
                 "sentence behind every figure.",
                 "The communiqué publishes network ADDITIONS, not network length. Cumulative totals quoted on "
                 "this tab are those annual figures added up here and are labelled as such; they are not the "
                 "published network stock.",
                 "Cars per 1,000 people, the NEV share of the fleet and the 'other railway' split are DERIVED "
                 "here from published series.",
                 "Rail route-km and the long air-passenger series are World Bank WDI republications of Chinese "
                 "returns and end in 2021 and 2023 respectively.",
                 "The MOF transport line is general public budget expenditure only and excludes off-budget "
                 "railway and highway capital spending."]
                + (["cn_macro2 had not landed when this tab was built — the rail network stock and long "
                    "air-passenger series are absent."] if not HAVE2 else []))
ckpt_mark("build_transport", rows=len(CY))
print(f"  transport: {len(bl)} blocks, cn_macro2={HAVE2}")
