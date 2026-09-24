"""People tab (China) -- population level and growth, births/deaths, fertility, longevity, age
structure, urbanisation. National series from cn_macro (World Bank republication of NBS); provincial
detail is added when cn_provinces has landed."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import wb, years, align, last, yoy, sources, notes, raw_data, wan_to_people
from common import write_web, ckpt_mark
import blocks as B

pop, grow, urb = wb("SP.POP.TOTL"), wb("SP.POP.GROW"), wb("SP.URB.TOTL.IN.ZS")
cbr, cdr, tfr, le = wb("SP.DYN.CBRT.IN"), wb("SP.DYN.CDRT.IN"), wb("SP.DYN.TFRT.IN"), wb("SP.DYN.LE00.IN")
a014, a1564, a65 = wb("SP.POP.0014.TO.ZS"), wb("SP.POP.1564.TO.ZS"), wb("SP.POP.65UP.TO.ZS")
Y = years(pop, start=1960)
Y20 = years(pop, start=2000)
P, pt = last(pop); g, _ = last(grow); u, ut = last(urb); b, bt = last(cbr); d, _ = last(cdr); f, ft = last(tfr); l, lt = last(le); o, ot = last(a65)
peak = max(pop, key=lambda p: p["v"]) if pop else None
nat = [(x["v"] - y["v"]) if x and y and x["v"] is not None and y["v"] is not None else None
       for x, y in zip(align(cbr, Y20) and [{"v": v} for v in align(cbr, Y20)], [{"v": v} for v in align(cdr, Y20)])]

verdict = (f"China has <b>{P/1e9:.3f} billion</b> people ({pt}) and the number is now <b>falling</b>: growth of "
           f"<b>{g:+.2f}%</b> a year, after peaking at <b>{peak['v']/1e9:.3f} billion</b> in {peak['t']}. "
           f"Births run at <b>{b:.1f}</b> per thousand against deaths of <b>{d:.1f}</b> ({bt}); the fertility rate is "
           f"<b>{f:.2f}</b> children per woman, far below replacement. <b>{u:.1f}%</b> live in cities ({ut}), "
           f"<b>{o:.1f}%</b> are 65 or older, and life expectancy is <b>{l:.1f}</b> years." if pop and cbr else
           "Population series not available — run the macro fetcher.")

bl = [
    B.verdict("China's people, in numbers", verdict),
    B.kpis([
        B.kpi("Population", f"{P/1e9:.3f}", unit="bn", asof=pt, delta=g, delta_note="YoY", delta_dp=2),
        B.kpi("Urban share", f"{u:.1f}", unit="%", asof=ut),
        B.kpi("Births per 1,000", f"{b:.1f}", asof=bt),
        B.kpi("Deaths per 1,000", f"{d:.1f}", asof=bt),
        B.kpi("Fertility rate", f"{f:.2f}", unit="births/woman", asof=ft),
        B.kpi("Life expectancy", f"{l:.1f}", unit="years", asof=lt),
        B.kpi("Aged 65+", f"{o:.1f}", unit="%", asof=ot),
        B.kpi("Peak population", f"{peak['v']/1e9:.3f}", unit="bn", asof=str(peak["t"])) if peak else None,
    ]),
    B.section("Sixty-five years of population",
              "National Bureau of Statistics series as republished by the World Bank (the NBS data portal is not "
              "reachable from this network; see the source notes)."),
    B.line("Population", Y, [B.s("Total population", align(pop, Y), "#ef3340")], unit="people", width="g2", height=280),
    B.line("Births and deaths per 1,000 people", Y, [B.s("Births", align(cbr, Y), "#38c793"), B.s("Deaths", align(cdr, Y), "#94a3b8")],
           unit="per 1,000", width="g2", height=280, zero=False),
    B.line("Fertility rate", Y, [B.s("Births per woman", align(tfr, Y), "#f0a832")], unit="births per woman", width="g2", height=260,
           note="Replacement level is about 2.1."),
    B.line("Life expectancy at birth", Y, [B.s("Years", align(le, Y), "#39a0ed")], unit="years", width="g2", height=260, zero=False),
    B.section("Ageing and urbanisation"),
    B.bar("Age structure", Y20, [B.s("0–14", align(a014, Y20), "#38c793"), B.s("15–64", align(a1564, Y20), "#39a0ed"),
                                 B.s("65 and over", align(a65, Y20), "#ef3340")], unit="%", width="g2", height=280),
    B.line("Urban share of the population", Y, [B.s("Urban", align(urb, Y), "#a78bfa")], unit="%", width="g2", height=260),
]
bl[1]["items"] = [k for k in bl[1]["items"] if k]
CQ = (raw_data("cn_communique", {}) or {}).get("years") or {}
F = lambda y, k: ((CQ.get(y, {}).get("fields") or {}).get(k) or {}).get("value")
cqy = sorted(y for y in CQ if str(y).isdigit() and F(y, "pop_yearend_10k") is not None)
if cqy:
    bl += [B.section("As the NBS itself published it",
                     "Year-end population and vital rates from each year's Statistical Communiqué — the official primary "
                     "release. The World Bank series above are UN-adjusted mid-year estimates, so the two differ slightly."),
           B.bar("Births and deaths, NBS communiqué", cqy, [B.s("Births", [wan_to_people(F(y, "births_10k")) for y in cqy], "#38c793"),
                                                            B.s("Deaths", [wan_to_people(F(y, "deaths_10k")) for y in cqy], "#94a3b8")],
                 unit="people", width="g2", height=260, stacked=False, x_every=1),
           B.line("Natural growth rate, NBS communiqué", cqy, [B.s("per 1,000", [F(y, "nat_growth_permille") for y in cqy], "#ef3340")],
                  unit="per 1,000", width="g2", height=260, x_every=1),
           B.table("NBS Statistical Communiqué, population", ["Year", "Year-end population", "Urban share %", "Births", "Deaths", "Natural growth ‰", "Published"],
                   [[y, wan_to_people(F(y, "pop_yearend_10k")), F(y, "urban_share_pct"), wan_to_people(F(y, "births_10k")),
                     wan_to_people(F(y, "deaths_10k")), F(y, "nat_growth_permille"), CQ[y].get("published")] for y in reversed(cqy)],
                   fmt=["s", "int", "d2", "int", "int", "d2", "s"], width="g1",
                   foot="Extracted from the communiqué text; the raw file keeps the exact sentence for every value. Population excludes "
                        "Hong Kong, Macao, Taiwan and overseas Chinese, as the NBS notes.")]
PV = raw_data("cn_provinces", {}) or {}
pys = sorted(y for y in (PV.get("years") or {}) if str(y).isdigit())
if pys:
    from cn_lib import prov_en, MAINLAND
    yl = pys[-1]; YP = PV["years"]
    popl = {k: (YP[yl].get(k) or {}).get("pop_10k") for k in MAINLAND}
    urb = {k: (YP[yl].get(k) or {}).get("urban_pct") for k in MAINLAND}
    rec = next((y for y in pys if int(y) >= int(yl) - 9 and y != yl), None)
    chg = {k: ((YP[yl].get(k) or {}).get("pop_10k") / (YP[rec].get(k) or {}).get("pop_10k") - 1) * 100
           if rec and (YP[rec].get(k) or {}).get("pop_10k") and (YP[yl].get(k) or {}).get("pop_10k") else None for k in MAINLAND}
    bl += [B.section("By province", f"Year-end population and urban share by province, {yl} (NBS yearbook, transcribed from the "
                                    "published image tables and reconciled to the printed national total). More on the Provinces tab."),
           B.rank(f"Population by province, {yl}", [{"name": prov_en(k), "value": wan_to_people(v)} for k, v in sorted(popl.items(), key=lambda kv: -(kv[1] or 0)) if v],
                  unit="people", width="g2", height=560),
           B.rank(f"Population change {rec}→{yl}", [{"name": prov_en(k), "value": v} for k, v in sorted(chg.items(), key=lambda kv: -(kv[1] or -999)) if v is not None],
                  unit="%", width="g2", height=560, note="Growth concentrates in the coastal south and the big municipalities; the north-east shrinks."),
           B.rank(f"Urban share by province, {yl}", [{"name": prov_en(k), "value": v} for k, v in sorted(urb.items(), key=lambda kv: -(kv[1] or 0)) if v],
                  unit="%", width="g2", height=560)]
write_web("people", extra={"blocks": bl}, coverage={"start": Y[0], "end": Y[-1]},
          sources=sources("cn_macro", "cn_communique", "cn_provinces"),
          notes=["All national series here are World Bank World Development Indicators republishing China's official "
                 "statistics (NBS; population via the UN Population Division). data.stats.gov.cn, the NBS portal, "
                 "returns 403 from this network, so the republication is used and labelled."] + notes("cn_macro")[:1])
ckpt_mark("build_people", rows=len(Y))
