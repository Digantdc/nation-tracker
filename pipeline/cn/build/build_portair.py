"""Port & Air tab (China) -- the throughput of the world's largest port system and the civil aviation
network beside it. Annual totals from the NBS Statistical Communiqué; the World Bank container-traffic
and air-transport series carry the longer history. Port-by-port and airport-by-airport detail lives in
Ministry of Transport and CAAC monthly releases that are not reachable from this network."""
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
cargo, _ = cq_series("port_cargo_10k_t")                  # -> tonnes
teu, _ = cq_series("port_containers_10k_teu")             # -> TEU
berth, _ = cq_series("port_berth_new_capacity_10k_t_yr")  # -> tonnes/yr, ADDED in the year
air_pax, _ = cq_series("civil_aviation_passengers_10k")   # -> trips
airports, _ = cq_series("airports_new")                   # -> count, ADDED in the year
teu_wb, pax_wb, frt_wb = wb2("IS.SHP.GOOD.TU"), wb2("IS.AIR.PSGR"), wb2("IS.AIR.GOOD.MT.K1")

pre = next((p for p in teu if p["t"] == "2019"), None)
teu_vs19 = (L(teu) / pre["v"] - 1) * 100 if teu and pre else None
apre = next((p for p in air_pax if p["t"] == "2019"), None)
air_vs19 = (L(air_pax) / apre["v"] - 1) * 100 if air_pax and apre else None

verdict = (
    (f"China's ports moved <b>{L(cargo)/1e9:,.1f} billion tonnes</b> of cargo and "
     f"<b>{L(teu)/1e6:,.0f} million TEU</b> of containers in {T(teu)} — the container figure is "
     f"<b>{teu_vs19:+.0f}%</b> against 2019, so the box trade grew straight through the pandemic and the "
     f"property bust. " if cargo and teu and teu_vs19 is not None else "")
    + (f"Capacity keeps being added: berths capable of <b>{L(berth)/1e6:,.0f} million tonnes a year</b> came "
       f"into service in {T(berth)} alone, and <b>{SUM(berth)/1e6:,.0f} million tonnes a year</b> over the "
       f"{len(berth)} years this tab covers (added up here). " if berth else "")
    + (f"On the air side, <b>{L(air_pax)/1e6:,.0f} million</b> passengers flew ({T(air_pax)}), "
       f"<b>{air_vs19:+.0f}%</b> against 2019" if air_pax and air_vs19 is not None else "")
    + (f", and <b>{SUM(airports):,.0f}</b> new civil airports opened over the same window, "
       f"{L(airports):,.0f} of them in {T(airports)}." if airports else ".")
)

bl = [
    B.verdict(f"The ports and the airports, {T(teu)}", verdict),
    B.kpis([k for k in [
        B.kpi("Container throughput", V(D(teu, 1e6), 0), unit="m TEU", asof=T(teu),
              delta=teu_vs19, delta_note="vs 2019"),
        B.kpi("Cargo throughput", V(D(cargo, 1e9), 1), unit="bn tonnes", asof=T(cargo)),
        B.kpi("New berth capacity", V(D(berth, 1e6), 0), unit="m tonnes/yr added", asof=T(berth)),
        B.kpi("Air passengers", V(D(air_pax, 1e6), 0), unit="m", asof=T(air_pax),
              delta=air_vs19, delta_note="vs 2019"),
        B.kpi("Airports added", V(L(airports), 0), unit="in year", asof=T(airports)),
        B.kpi("Container traffic, World Bank", V(D(teu_wb, 1e6), 0), unit="m TEU", asof=T(teu_wb)),
        B.kpi("Air passengers, World Bank", V(D(pax_wb, 1e6), 0), unit="m", asof=T(pax_wb)),
        B.kpi("Air freight", V(L(frt_wb), 0), unit="m tonne-km", asof=T(frt_wb)),
    ] if k and k["value"] is not None]),
]

if cargo:
    bl += [B.section("The port",
                     "Cargo and container throughput across all Chinese ports, sea and river, as each year's "
                     "NBS Statistical Communiqué reports them."),
           B.line("Port cargo throughput", CY, [B.s("Cargo", align(cargo, CY), "#39a0ed")], unit="tonnes",
                  width="g2", height=270, area=True, x_every=1,
                  note="All ports, all cargo — coastal and inland river terminals together."),
           B.line("Container throughput", CY, [B.s("Containers", align(teu, CY), "#ef3340")], unit="TEU",
                  width="g2", height=270, area=True, x_every=1,
                  note="Twenty-foot equivalent units. This is the line that did not break: it kept rising "
                       "through 2020, through the 2022 lockdowns and through the property contraction."),
           B.bar("Berth capacity brought into service", CY,
                 [B.s("Added in the year", align(berth, CY), "#38c793")], unit="tonnes/yr",
                 width="g2", height=250, stacked=False, x_every=1,
                 note="An addition, not a stock: the communiqué prints the annual handling capacity of the "
                      "berths completed that year, and does not print total berth capacity.")]
if teu_wb:
    WY = years(teu_wb, start=2010)
    bl.append(B.line("Container port traffic, the World Bank series", WY,
                     [B.s("TEU", align(teu_wb, WY), "#a78bfa")], unit="TEU", width="g2", height=250,
                     note="World Bank container port traffic for China. It runs below the NBS total because "
                          "the two cover different sets of ports; both are shown, neither is adjusted to the "
                          "other."))

if air_pax:
    bl += [B.section("The airports",
                     "Civil aviation passengers and the airports being added to carry them."),
           B.line("Civil aviation passengers", CY,
                  [B.s("Passengers carried", align(air_pax, CY), "#ef3340")], unit="trips",
                  width="g2", height=260, x_every=1,
                  note="The same series appears on the Transport tab, on the same basis. The 2020-22 collapse "
                       "and the recovery past the 2019 level are both here."),
           B.bar("Civil airports opened", CY, [B.s("New airports", align(airports, CY), "#f0a832")],
                 unit="count", width="g2", height=240, stacked=False, x_every=1,
                 note=f"Additions in the year, not the total number of airports — {SUM(airports):,.0f} over "
                      f"{CY[0]}-{CY[-1]}, summed here from the published annual figures.")]
if pax_wb:
    AY = years(pax_wb, frt_wb, start=1974)
    bl += [B.line("Air passengers carried, fifty years", AY,
                  [B.s("Passengers", align(pax_wb, AY), "#ef3340")], unit="passengers",
                  width="g2", height=260,
                  note="World Bank / ICAO, passengers on carriers registered in China, 1974 onward. It counts "
                       "a different population from the communiqué line above (registered carriers rather "
                       "than the domestic total) and ends in 2023."),
           B.line("Air freight", AY, [B.s("Freight tonne-km", align(frt_wb, AY), "#39a0ed")],
                  unit="m tonne-km", width="g2", height=250,
                  note="Million tonne-kilometres flown — distance-weighted, so it is not comparable with the "
                       "tonnage figures on the Transport tab.")]

gaps = ["<b>Port-by-port throughput</b> — Shanghai, Ningbo-Zhoushan, Shenzhen, Qingdao and the rest — is "
        "published monthly by the Ministry of Transport and in the yearbook's transport tables; neither is "
        "machine-readable from this network, so only the national totals appear.",
        "<b>The transhipment share</b> of container throughput is not published nationally, so 'how much of "
        "the box trade is just passing through' cannot be answered here.",
        "<b>Vessel arrivals, fleet and the Chinese ship registry</b> are Ministry of Transport and China "
        "Classification Society series, not in the annual communiqué.",
        "<b>Airport-by-airport traffic and total airport count</b> come from the CAAC's annual development "
        "bulletin; the communiqué prints only the airports added each year, so the running total here is "
        "additions summed rather than the published stock.",
        "<b>Air cargo tonnage on the NBS basis</b> is not printed in the communiqué; the World Bank "
        "tonne-kilometre series is used instead and is labelled as such."]
bl += [B.section("What this tab cannot show", "Named rather than estimated."),
       B.html('<div class="card"><div class="note">' + "<br>".join(gaps) + "</div></div>")]

write_web("portair", extra={"blocks": bl},
          coverage={"start": (pax_wb[0]["t"] if pax_wb else (CY[0] if CY else "")), "end": T(teu)},
          sources=sources("cn_communique", "cn_macro2"),
          notes=["Cargo throughput, container throughput, new berth capacity, civil aviation passengers and "
                 "new airports are from each year's NBS Statistical Communiqué (2018 onward), converted from "
                 "亿吨 / 万标准箱 / 万吨每年 / 亿人次; the raw file keeps the published sentence behind every "
                 "figure.",
                 "Berth capacity and airports are ADDITIONS in the year, not stocks. Multi-year totals quoted "
                 "here are those annual figures added up and are labelled as derived.",
                 "Container port traffic, air passengers and air freight on the long series are World Bank WDI "
                 "republications; the container series runs below the NBS total on different port coverage and "
                 "the air series ends in 2023. Neither is adjusted to the NBS basis.",
                 "Changes against 2019 are computed here from the published annual figures."]
                + (["cn_macro2 had not landed when this tab was built — the World Bank container and "
                    "air-transport series are absent."] if not HAVE2 else []))
ckpt_mark("build_portair", rows=len(CY))
print(f"  portair: {len(bl)} blocks, cn_macro2={HAVE2}")
