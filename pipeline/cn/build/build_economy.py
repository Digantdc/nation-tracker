"""Economy tab (China) -- output, growth, per head, sectors, trade, investment, prices, jobs, external."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import wb, years, align, last, yoy, sources, notes, raw_data, yi_to_m
from common import write_web, ckpt_mark
import blocks as B

gdp = [{"t": p["t"], "v": p["v"] / 1e6} for p in wb("NY.GDP.MKTP.CN")]          # yuan -> CN¥ million
gdp_usd = [{"t": p["t"], "v": p["v"] / 1e9} for p in wb("NY.GDP.MKTP.CD")]     # US$ billion
grw, pc, pc_usd, ppp = wb("NY.GDP.MKTP.KD.ZG"), wb("NY.GDP.PCAP.CN"), wb("NY.GDP.PCAP.CD"), wb("NY.GDP.PCAP.PP.CD")
agr, ind, srv = wb("NV.AGR.TOTL.ZS"), wb("NV.IND.TOTL.ZS"), wb("NV.SRV.TOTL.ZS")
exp_, imp_, gcf, sav = wb("NE.EXP.GNFS.ZS"), wb("NE.IMP.GNFS.ZS"), wb("NE.GDI.TOTL.ZS"), wb("NY.GNS.ICTR.ZS")
cpi, une, fdi, res, cab, fx = wb("FP.CPI.TOTL.ZG"), wb("SL.UEM.TOTL.ZS"), wb("BX.KLT.DINV.CD.WD"), wb("FI.RES.TOTL.CD"), wb("BN.CAB.XOKA.GD.ZS"), wb("PA.NUS.FCRF")
Y = years(gdp, start=1980); Y20 = years(gdp, start=2000)
G, gt = last(gdp); GR, _ = last(grw); PC, _ = last(pc); PCU, _ = last(pc_usd); PP, ppt = last(ppp); C, ct = last(cpi); U, _ = last(une); R, rt = last(res); X, _ = last(fx)
verdict = (f"China's economy is <b>CN¥{G/1e6:.1f} trillion</b> ({gt}), about <b>US${last(gdp_usd)[0]/1e3:.1f} trillion</b> at "
           f"the {X:.2f} yuan-per-dollar average rate, and grew <b>{GR:.1f}%</b> in real terms. That is <b>CN¥{PC:,.0f}</b> "
           f"per head — US${PCU:,.0f}, or US${PP:,.0f} at purchasing-power parity ({ppt}). Services are "
           f"<b>{last(srv)[0]:.1f}%</b> of output, industry <b>{last(ind)[0]:.1f}%</b>, agriculture <b>{last(agr)[0]:.1f}%</b>; "
           f"investment absorbs <b>{last(gcf)[0]:.1f}%</b> of GDP and the country saves <b>{last(sav)[0]:.1f}%</b>. Consumer "
           f"prices rose <b>{C:.1f}%</b> ({ct}), unemployment is <b>{U:.1f}%</b>, and reserves stand at "
           f"<b>US${R/1e12:.2f} trillion</b>." if gdp else "GDP series not available — run the macro fetcher.")
bl = [
    B.verdict("China's economy, read as a company", verdict),
    B.kpis([
        B.kpi("GDP", f"{G/1e3:,.0f}", unit="CN¥b", asof=gt, delta=GR, delta_note="real growth"),
        B.kpi("GDP in US$", f"{last(gdp_usd)[0]/1e3:.2f}", unit="US$tn", asof=gt),
        B.kpi("GDP per head", f"{PC:,.0f}", unit="CN¥", asof=gt),
        B.kpi("GDP per head, PPP", f"{PP:,.0f}", unit="int'l $", asof=ppt),
        B.kpi("Inflation (CPI)", f"{C:.1f}", unit="%", asof=ct, invert=True),
        B.kpi("Unemployment", f"{U:.1f}", unit="%", asof=last(une)[1], invert=True),
        B.kpi("Reserves", f"{R/1e12:.2f}", unit="US$tn", asof=rt),
        B.kpi("Yuan per US$", f"{X:.2f}", asof=last(fx)[1]),
    ]),
    B.section("Output and growth"),
    B.line("Nominal GDP", Y, [B.s("GDP", align(gdp, Y), "#ef3340")], unit="CN¥m", width="g2", height=290),
    B.line("Real GDP growth", Y, [B.s("Growth", align(grw, Y), "#39a0ed")], unit="%", width="g2", height=290),
    B.line("GDP per head", Y, [B.s("Current yuan", align(pc, Y), "#f0a832")], unit="CN¥", width="g2", height=260),
    B.line("GDP per head in dollars", Y, [B.s("US$ at market rates", align(pc_usd, Y), "#38c793"), B.s("International $ at PPP", align(ppp, Y), "#a78bfa")],
           unit="US$", width="g2", height=260),
    B.section("Structure, trade, investment"),
    B.bar("Value added by sector", Y20, [B.s("Agriculture", align(agr, Y20), "#38c793"), B.s("Industry", align(ind, Y20), "#39a0ed"), B.s("Services", align(srv, Y20), "#f0a832")],
          unit="%", width="g2", height=280),
    B.line("Trade as a share of GDP", Y, [B.s("Exports", align(exp_, Y), "#ef3340"), B.s("Imports", align(imp_, Y), "#94a3b8")], unit="%", width="g2", height=260),
    B.line("Investment and saving", Y, [B.s("Gross capital formation", align(gcf, Y), "#39a0ed"), B.s("Gross savings", align(sav, Y), "#f0a832")], unit="%", width="g2", height=260, zero=False),
    B.line("Current account balance", Y, [B.s("% of GDP", align(cab, Y), "#a78bfa")], unit="%", width="g2", height=240),
    B.section("Prices, jobs, money"),
    B.line("Consumer price inflation", Y, [B.s("CPI, annual %", align(cpi, Y), "#ef3340")], unit="%", width="g2", height=240),
    B.line("Unemployment (modelled ILO estimate)", Y, [B.s("% of labour force", align(une, Y), "#94a3b8")], unit="%", width="g2", height=240, zero=False,
           note="ILO modelled estimate via the World Bank, not the NBS surveyed urban rate."),
    B.line("Foreign direct investment inflows", Y, [B.s("US$", align([{"t": p["t"], "v": p["v"]} for p in fdi], Y), "#38c793")], unit="US$", width="g2", height=240),
    B.line("Foreign exchange reserves", Y, [B.s("US$", align(res, Y), "#f0a832")], unit="US$", width="g2", height=240),
    B.line("Exchange rate", Y, [B.s("Yuan per US$", align(fx, Y), "#39a0ed")], unit="CN¥ per US$", width="g2", height=240, zero=False),
]
CQ = (raw_data("cn_communique", {}) or {}).get("years") or {}
cqy = sorted(y for y in CQ if str(y).isdigit() and (CQ[y].get("fields") or {}).get("gdp_100m", {}).get("value") is not None)
if cqy:
    F = lambda y, k: ((CQ[y].get("fields") or {}).get(k) or {}).get("value")
    bl += [B.section("As the NBS itself published it",
                     "Headline lines from each year's Statistical Communiqué (初步核算, preliminary), the official primary "
                     "release; the World Bank series above may be later revisions on international definitions."),
           B.table("NBS Statistical Communiqué, headline economy", ["Year", "GDP CN¥m", "Real growth %", "GDP per head CN¥",
                   "CPI %", "Urban surveyed unemployment %", "Disposable income per head CN¥", "Published"],
                   [[y, yi_to_m(F(y, "gdp_100m")), F(y, "gdp_growth_pct"), F(y, "gdp_pc_yuan"), F(y, "cpi_change_pct"),
                     F(y, "urban_unemp_pct"), F(y, "disp_income_pc_yuan"), CQ[y].get("published")] for y in reversed(cqy)],
                   fmt=["s", "int", "d1", "int", "d1", "d1", "int", "s"], width="g1",
                   foot="Each cell is regex-extracted from the communiqué text; the raw file keeps the exact sentence for every value.")]
PV = raw_data("cn_provinces", {}) or {}
pys = sorted(y for y in (PV.get("years") or {}) if str(y).isdigit())
if pys:
    from cn_lib import prov_en, MAINLAND
    yl = pys[-1]; YP = PV["years"]
    gpc = {k: (YP[yl].get(k) or {}).get("grp_pc_yuan") for k in MAINLAND}
    grp = {k: (YP[yl].get(k) or {}).get("grp_100m") for k in MAINLAND}
    if any(gpc.values()):
        bl += [B.section("By province", f"Gross regional product {yl} from the NBS yearbook (transcribed from the published image tables; "
                                        "provinces sum to within 1% of national GDP). More on the Provinces tab."),
               B.rank(f"Output per head by province, {yl}", [{"name": prov_en(k), "value": v} for k, v in sorted(gpc.items(), key=lambda kv: -(kv[1] or 0)) if v],
                      unit="CN¥", width="g2", height=560),
               B.rank(f"Gross regional product, {yl}", [{"name": prov_en(k), "value": yi_to_m(v)} for k, v in sorted(grp.items(), key=lambda kv: -(kv[1] or 0)) if v],
                      unit="CN¥m", width="g2", height=560)]
write_web("economy", extra={"blocks": bl}, coverage={"start": Y[0], "end": Y[-1]},
          sources=sources("cn_macro", "cn_communique", "cn_provinces"),
          notes=["World Bank World Development Indicators republishing NBS national accounts; GDP is converted from yuan "
                 "to CN¥ million so the basis chips (real, per person, % of GDP) apply.",
                 "Unemployment is the ILO modelled estimate, not the NBS surveyed urban unemployment rate, which is not "
                 "in a machine-readable official series reachable from here."])
ckpt_mark("build_economy", rows=len(Y))
