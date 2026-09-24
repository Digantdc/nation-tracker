"""Fiscal tab (China) -- what the state raises and what it spends on, from what is machine-readable:
World Bank republication of revenue/tax (% of GDP), international estimates of education, health and
military spending, and the NBS statistical communiqué headline budget figures when landed."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import wb, years, align, last, sources, notes, raw_data, yi_to_m
from common import write_web, ckpt_mark
import blocks as B

rev, tax = wb("GC.REV.XGRT.GD.ZS"), wb("GC.TAX.TOTL.GD.ZS")
edu, hlth, mil = wb("SE.XPD.TOTL.GD.ZS"), wb("SH.XPD.CHEX.GD.ZS"), wb("MS.MIL.XPND.GD.ZS")
gdp_m = {str(p["t"]): p["v"] / 1e6 for p in wb("NY.GDP.MKTP.CN")}
Y = years(rev, edu, mil, start=2000)
CQ = (raw_data("cn_communique", {}) or {}).get("years") or {}
# communiqué headline lines: years -> {fields: {name: {value, unit, quote}}}
cq_years = sorted(y for y in CQ if str(y).isdigit() and (CQ[y].get("fields") or {}).get("budget_rev_100m", {}).get("value") is not None)
def cq(y, *keys):
    row = (CQ.get(y) or {}).get("fields") or {}
    for k in keys:
        v = row.get(k)
        if isinstance(v, dict) and v.get("value") is not None: return v["value"]
    return None
bl = []
R, rt = last(rev); T, _ = last(tax); E, et = last(edu); H, ht = last(hlth); M, mt = last(mil)
verdict = (f"General government revenue is <b>{R:.1f}% of GDP</b> ({rt}), of which tax is <b>{T:.1f}%</b> — a light "
           f"central take by rich-country standards, because much of Chinese public finance runs through local governments, "
           f"land sales and state entities that the international revenue series does not capture. Public education spending is "
           f"<b>{E:.1f}%</b> of GDP ({et}), health spending from all sources <b>{H:.1f}%</b> ({ht}), and military spending "
           f"<b>{M:.1f}%</b> ({mt}, SIPRI estimate)." if rev else "Fiscal series not available — run the macro fetcher.")
kp = [B.kpi("Government revenue", f"{R:.1f}", unit="% of GDP", asof=rt), B.kpi("Tax revenue", f"{T:.1f}", unit="% of GDP", asof=last(tax)[1]),
      B.kpi("Education spending", f"{E:.1f}", unit="% of GDP", asof=et), B.kpi("Health spending (all sources)", f"{H:.1f}", unit="% of GDP", asof=ht),
      B.kpi("Military spending (SIPRI)", f"{M:.1f}", unit="% of GDP", asof=mt)]
if cq_years:
    y = cq_years[-1]
    r_yi, e_yi = cq(y, "budget_rev_100m"), cq(y, "budget_exp_100m")
    if r_yi: kp.append(B.kpi("General public budget revenue", f"{yi_to_m(r_yi)/1e3:,.0f}", unit="CN¥b", asof=y))
    if e_yi: kp.append(B.kpi("General public budget expenditure", f"{yi_to_m(e_yi)/1e3:,.0f}", unit="CN¥b", asof=y))
    if r_yi and e_yi and gdp_m.get(y):
        verdict += (f" The NBS communiqué puts the {y} general public budget at <b>CN¥{yi_to_m(r_yi)/1e6:.1f} trillion</b> of revenue "
                    f"against <b>CN¥{yi_to_m(e_yi)/1e6:.1f} trillion</b> of expenditure — a deficit of "
                    f"<b>{(yi_to_m(e_yi)-yi_to_m(r_yi))/gdp_m[y]*100:.1f}% of GDP</b> on that narrow definition.")
bl += [B.verdict("What the state raises and spends", verdict), B.kpis(kp),
       B.section("Revenue", "International definitions (IMF GFS as republished by the World Bank): central government, "
                            "excluding grants. Chinese local-government and off-budget finance is not in these series."),
       B.line("Government revenue and tax", Y, [B.s("Revenue, excl. grants", align(rev, Y), "#ef3340"), B.s("Tax revenue", align(tax, Y), "#f0a832")],
              unit="% of GDP", width="g2", height=280),
       B.section("What it spends on", "Three international estimates, each labelled: UNESCO (education), WHO (health, all sources), "
                                      "SIPRI (military). None is an NBS or MOF series."),
       B.line("Education, health and military spending", Y, [B.s("Education (UNESCO)", align(edu, Y), "#39a0ed"), B.s("Health, all sources (WHO)", align(hlth, Y), "#38c793"),
                                                            B.s("Military (SIPRI)", align(mil, Y), "#94a3b8")], unit="% of GDP", width="g2", height=280)]
if cq_years:
    bl += [B.section("The general public budget, from the NBS communiqué",
                     "Official headline lines, as printed in each year's Statistical Communiqué; CN¥ million."),
           B.line("General public budget revenue and expenditure", cq_years,
                  [B.s("Revenue", [yi_to_m(cq(y, "budget_rev_100m")) for y in cq_years], "#38c793"),
                   B.s("Expenditure", [yi_to_m(cq(y, "budget_exp_100m")) for y in cq_years], "#ef3340")],
                  unit="CN¥m", width="g2", height=280, x_every=1),
           B.line("Deficit on the general public budget", cq_years,
                  [B.s("% of GDP", [((yi_to_m(cq(y, "budget_exp_100m")) - yi_to_m(cq(y, "budget_rev_100m"))) / (yi_to_m(cq(y, "gdp_100m")) or gdp_m.get(y) or 1) * 100)
                                    if cq(y, "budget_rev_100m") and cq(y, "budget_exp_100m") else None for y in cq_years], "#f0a832")],
                  unit="% of GDP", width="g2", height=280, x_every=1,
                  note="Derived: expenditure minus revenue over the communiqué's own GDP. The general public budget is one of four "
                       "budgets; it excludes government-managed funds (land sales), state capital and social insurance.")]
    rows = []
    for y in cq_years:
        r_yi, e_yi = cq(y, "budget_rev_100m"), cq(y, "budget_exp_100m")
        rows.append([y, yi_to_m(r_yi), yi_to_m(e_yi), (yi_to_m(e_yi) - yi_to_m(r_yi)) if r_yi and e_yi else None,
                     ((yi_to_m(e_yi) - yi_to_m(r_yi)) / gdp_m[y] * 100) if r_yi and e_yi and gdp_m.get(y) else None])
    bl += [B.table("General public budget", ["Year", "Revenue CN¥m", "Expenditure CN¥m", "Deficit CN¥m", "Deficit % of GDP"], rows,
                   fmt=["s", "int", "int", "int", "d1"], width="g1",
                   foot="Headline figures quoted in the NBS annual Statistical Communiqué (general public budget only; "
                        "government funds, state capital and social insurance budgets are separate). Converted from 亿元 to CN¥ million.")]
write_web("fiscal", extra={"blocks": bl}, coverage={"start": Y[0], "end": Y[-1]},
          sources=sources("cn_macro", "cn_communique"),
          notes=["Government expenditure and debt as % of GDP are served empty for China by the World Bank; the only "
                 "machine-readable official budget totals reachable are the communiqué headline lines. Debt (central and "
                 "local government bonds, LGFV liabilities) is a named gap."])
ckpt_mark("build_fiscal", rows=len(Y))
