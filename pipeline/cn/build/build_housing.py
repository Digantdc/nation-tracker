"""Housing tab (China) -- the property contraction in the three series the NBS communiqué prints every
year (real-estate investment, floor space sold, floor space started) and the urbanisation that drove the
build-out in the first place. The 70-city price index, the number this tab most wants, is not machine-
readable from this network and is named as a gap rather than estimated."""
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

CY = cq_years()
inv, inv_u = cq_series("real_estate_investment_100m")      # -> CN¥m
sold, sold_u = cq_series("housing_sales_area_10k_sqm")     # -> m²
start, start_u = cq_series("housing_starts_area_10k_sqm")  # -> m²
fai, _ = cq_series("fai_100m")
urb_cq, _ = cq_series("urban_share_pct")
urb_wb, urb_gr = wb("SP.URB.TOTL.IN.ZS"), wb2("SP.URB.GROW")

M = lambda s: {p["t"]: p["v"] for p in s}


def peak(s):
    """(peak year, peak value, latest value, % change from peak) for a communiqué series."""
    if not s:
        return None
    p = max(s, key=lambda q: q["v"])
    return p["t"], p["v"], s[-1]["v"], (s[-1]["v"] / p["v"] - 1) * 100


PK = {lab: peak(s) for lab, s in [("Real-estate investment", inv), ("Floor space sold", sold),
                                  ("Floor space started", start)]}
idx = lambda s: [{"t": p["t"], "v": p["v"] / s[0]["v"] * 100} for p in s] if s else []
re_share = [{"t": p["t"], "v": p["v"] / M(fai)[p["t"]] * 100} for p in inv if M(fai).get(p["t"])]  # derived

verdict = (
    (f"China's property sector is in the fourth year of the largest contraction in its history. "
     f"Real-estate investment ran at <b>CN¥{L(inv)/1e6:,.2f} trillion</b> in {T(inv)}, "
     f"<b>{PK['Real-estate investment'][3]:+.0f}%</b> against the {PK['Real-estate investment'][0]} peak of "
     f"CN¥{PK['Real-estate investment'][1]/1e6:,.2f} trillion. " if inv else "")
    + (f"Floor space sold is <b>{L(sold)/1e6:,.0f} million m²</b>, <b>{PK['Floor space sold'][3]:+.0f}%</b> "
       f"from its {PK['Floor space sold'][0]} peak" if sold else "")
    + (f"; floor space started is <b>{L(start)/1e6:,.0f} million m²</b>, "
       f"<b>{PK['Floor space started'][3]:+.0f}%</b> from {PK['Floor space started'][0]} — the starts line is "
       f"the leading indicator, and it has fallen furthest. " if start else ". ")
    + (f"Property still absorbs <b>{L(re_share):.0f}%</b> of all fixed-asset investment. " if re_share else "")
    + (f"Behind the build-out was the largest urbanisation in history: <b>{L(urb_cq):.1f}%</b> of the "
       f"population now lives in cities ({T(urb_cq)}), against {urb_wb[0]['v']:.0f}% in {urb_wb[0]['t']} — "
       f"but urban population growth has slowed to <b>{L(urb_gr):.1f}%</b> a year, and the population itself "
       f"is now shrinking. " if urb_cq and urb_wb and urb_gr else "")
    + "No price series appears on this tab: the NBS 70-city index is published as a press release and a "
      "scanned table, and is not machine-readable from this network."
)

bl = [
    B.verdict(f"Housing, {T(inv)}", verdict),
    B.kpis([k for k in [
        B.kpi("Real-estate investment", V(D(inv, 1e6), 2), unit="CN¥ trillion", asof=T(inv),
              delta=PK["Real-estate investment"][3] if inv else None, delta_note="vs peak", invert=True),
        B.kpi("Floor space sold", V(D(sold, 1e6), 0), unit="m m²", asof=T(sold),
              delta=PK["Floor space sold"][3] if sold else None, delta_note="vs peak", invert=True),
        B.kpi("Floor space started", V(D(start, 1e6), 0), unit="m m²", asof=T(start),
              delta=PK["Floor space started"][3] if start else None, delta_note="vs peak", invert=True),
        B.kpi("Property share of investment", V(L(re_share), 0), unit="% of FAI", asof=T(re_share)),
        B.kpi("Urban share of population", V(L(urb_cq)), unit="%", asof=T(urb_cq)),
        B.kpi("Urban population growth", V(L(urb_gr)), unit="% a year", asof=T(urb_gr)),
        B.kpi("Peak investment year", PK["Real-estate investment"][0] if inv else None, asof="CN¥%.2ftn" %
              (PK["Real-estate investment"][1] / 1e6) if inv else None),
        B.kpi("Peak starts year", PK["Floor space started"][0] if start else None, asof="%.0fm m²" %
              (PK["Floor space started"][1] / 1e6) if start else None),
    ] if k and k["value"] is not None]),
]

if inv:
    bl += [B.section("The contraction",
                     "Three series, one story. Each is printed in that year's NBS Statistical Communiqué; "
                     "none of them is a price."),
           B.line("Real-estate development investment", CY,
                  [B.s("Investment", align(inv, CY), "#ef3340")], unit="CN¥m", width="g2", height=270,
                  area=True, x_every=1),
           B.line("Floor space sold and started", CY,
                  [B.s("Sold (commercial housing)", align(sold, CY), "#39a0ed"),
                   B.s("Newly started", align(start, CY), "#f0a832")],
                  unit="m²", width="g2", height=270, x_every=1,
                  note="Starts lead sales: developers stopped breaking ground before buyers stopped buying, "
                       "and the starts line has fallen roughly half as far again as the sales line."),
           B.line(f"Indexed to {CY[0]} = 100", CY,
                  [B.s("Real-estate investment", align(idx(inv), CY), "#ef3340"),
                   B.s("Floor space sold", align(idx(sold), CY), "#39a0ed"),
                   B.s("Floor space started", align(idx(start), CY), "#f0a832")],
                  unit="index", width="g2", height=270, x_every=1,
                  note="Derived here: each series rebased to its first communiqué year so the three can be "
                       "compared on one axis."),
           B.table("Peak to latest", ["Series", "Peak year", "At peak", "Latest", "Change from peak %"],
                   [[lab, p[0], p[1], p[2], p[3]] for lab, p in PK.items() if p],
                   fmt=["s", "s", "int", "int", "signpct"], width="g1",
                   foot="Peaks are the highest value inside the communiqué window this platform holds "
                        "(2018 onward), which is also where the national peaks fall. Investment is CN¥m, the "
                        "two floor-space rows are m². Change from peak is derived here.")]
if re_share:
    bl.append(B.line("Property as a share of all fixed-asset investment", [p["t"] for p in re_share],
                     [B.s("Real estate ÷ fixed-asset investment", [p["v"] for p in re_share], "#a78bfa")],
                     unit="%", width="g2", height=250, zero=False, x_every=1,
                     note="Derived here from the two communiqué series. Even after the contraction, roughly a "
                          "sixth of all investment in China is property development — which is why the fall "
                          "shows up in GDP, steel, cement and local-government revenue at the same time."))

if urb_wb:
    UY = years(urb_wb, start=1960)
    bl += [B.section("The demand behind the build-out",
                     "Sixty-five years of urbanisation. Roughly 700 million people moved from countryside to "
                     "city over this period — that migration, not speculation alone, is what the construction "
                     "was meeting."),
           B.line("Urban share of the population", UY,
                  [B.s("World Bank series", align(urb_wb, UY), "#39a0ed"),
                   B.s("NBS communiqué", align(urb_cq, UY), "#ef3340")],
                  unit="%", width="g2", height=280,
                  note="The two bases differ by about one and a half points: the communiqué counts the "
                       "resident (常住) urban population at year end, the World Bank uses the UN's mid-year "
                       "estimate. Both are shown rather than reconciled."),
           B.line("Urban population growth", years(urb_gr, start=1961),
                  [B.s("Annual %", align(urb_gr, years(urb_gr, start=1961)), "#f0a832")], unit="%",
                  width="g2", height=250,
                  note="The engine slowing down: urban population growth has more than halved since the "
                       "2000s and the total population is now falling.")]

PV = raw_data("cn_provinces", {}) or {}
pys = sorted(y for y in (PV.get("years") or {}) if str(y).isdigit())
if pys:
    from cn_lib import prov_en, MAINLAND
    yl = pys[-1]
    rows = [(k, (PV["years"][yl].get(k) or {}).get("urban_pct")) for k in MAINLAND]
    rows = sorted([(k, v) for k, v in rows if v], key=lambda kv: -kv[1])
    bl += [B.section("Where the urban population is",
                     f"Urban share by province, {yl}. The national average hides a spread from near-total "
                     f"urbanisation in the municipalities to barely a third in the south-west — the remaining "
                     f"runway for housing demand is not where the empty towers are."),
           B.rank(f"Urban share of population by province, {yl}",
                  [{"name": prov_en(k), "value": v} for k, v in rows], unit="%", width="g2", height=560,
                  note="NBS yearbook, transcribed from the published tables and reconciled to the printed "
                       "national total. More on the Provinces tab.")]

gaps = ["<b>The 70-city new and second-hand housing price index</b> — the number this tab exists to show — is "
        "released by the NBS as a monthly press item and a scanned table; data.stats.gov.cn returns 403 from "
        "this network, so no price series is shown at all rather than a substitute being invented.",
        "<b>Housing completions, floor space under construction and unsold inventory</b> are in the same "
        "monthly release and are equally unreachable; the communiqué prints only investment, sales area and "
        "starts.",
        "<b>Developer finance</b> (funds raised by developers, land purchases) is published monthly by the NBS "
        "and is not in the annual communiqué.",
        "<b>Rents, mortgage rates and household mortgage debt</b> are PBOC series; household loans in "
        "aggregate appear on the PBOC & Money tab, not split to housing here."]
bl += [B.section("What this tab cannot show", "Named rather than estimated."),
       B.html('<div class="card"><div class="note">' + "<br>".join(gaps) + "</div></div>")]

write_web("housing", extra={"blocks": bl},
          coverage={"start": urb_wb[0]["t"] if urb_wb else (CY[0] if CY else ""), "end": T(inv)},
          sources=sources("cn_communique", "cn_macro", "cn_macro2", "cn_provinces"),
          notes=["Real-estate investment, floor space sold, floor space started, fixed-asset investment and "
                 "the urban share are from each year's NBS Statistical Communiqué (2018 onward), converted "
                 "from 亿元 and 万平方米; the raw file keeps the published sentence behind every figure.",
                 "Change from peak, the rebased index and property's share of fixed-asset investment are "
                 "DERIVED here from those published series.",
                 "The long urbanisation series is World Bank WDI, republishing NBS and UN Population Division "
                 "estimates; it differs from the communiqué's year-end resident basis by about 1.5 points and "
                 "both are plotted rather than reconciled.",
                 "No house-price series appears anywhere on this tab. The NBS 70-city index is not machine-"
                 "readable from this network and nothing has been substituted for it."]
                + (["cn_macro2 had not landed when this tab was built — the urban population growth line is "
                    "absent."] if not HAVE2 else []))
ckpt_mark("build_housing", rows=len(CY))
print(f"  housing: {len(bl)} blocks, cn_macro2={HAVE2}")
