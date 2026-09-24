"""Capex tab (China) — investment, built from what China actually publishes.

China does not publish a government capital budget the way Singapore does: there is no
"development expenditure" line in the general public budget, and MOF's functional classification is
by purpose (education, transport) not by economic type (current vs capital). So this tab is built
from the four official things that do exist:

  1. fixed-asset investment (NBS) — the whole economy's capital formation, state and private together;
  2. the government-managed fund budget (MOF) — the book that actually pays for infrastructure and
     land development, financed by land sales and special bonds;
  3. local special-purpose bonds (MOF) — the instrument that finances local capital projects, and the
     only capital-spending envelope the NPC votes explicitly;
  4. the physical pipeline delivered each year (NBS communiqué) — km of railway, expressway, airports,
     berth capacity, wind and solar capacity.

The verdict says plainly that none of these is a government capex number in the Singapore sense.
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import raw_data, yi_to_m, cq_series, cq_raw, cq_quote, cq_years, sources
from common import write_web, ckpt_mark, WEB
import blocks as B

MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
DEBT = (raw_data("cn_debt", {}) or {}).get("years") or {}
try:
    GDP = json.load(open(os.path.join(WEB, "_basis.json"))).get("gdp") or {}
except Exception:
    GDP = {}

CQ = cq_years()
CL, CF = CQ[-1], CQ[0]


def M(year, blk, key):
    v = ((MOF.get(str(year)) or {}).get(blk) or {}).get(key)
    return yi_to_m(v.get("value_100m")) if isinstance(v, dict) else None


def DT(year, inst, key):
    v = (((DEBT.get(str(year)) or {}).get("budget_table") or {}).get(inst) or {}).get(key)
    return yi_to_m(v.get("value_100m")) if isinstance(v, dict) else None


def series(field):
    pts, unit = cq_series(field)
    m = {p["t"]: p["v"] for p in pts}
    return [m.get(y) for y in CQ], unit


# ------------------------------------------------------------ investment (NBS)
fai, fai_u = series("fai_100m")
fai_g, _ = series("fai_growth_pct")
infra_g, _ = series("infrastructure_investment_growth_pct")
reit, _ = series("real_estate_investment_100m")
fai_gdp = [None if (v is None or not GDP.get(y)) else v / GDP[y] * 100 for v, y in zip(fai, CQ)]
reit_share = [None if (r is None or not f) else r / f * 100 for r, f in zip(reit, fai)]

# ------------------------------------------------- the budget that pays for it (MOF)
MY = [y for y in sorted(MOF) if M(y, "funds", "fund_expenditure")]
fund_e = [M(y, "funds", "fund_expenditure") for y in MY]
fund_r = [M(y, "funds", "fund_revenue") for y in MY]
land_r = [M(y, "funds", "land_sale_revenue") for y in MY]
land_e = [M(y, "funds", "land_sale_related_expenditure") for y in MY]
sb_proceeds = [M(y, "funds", "special_bond_proceeds") for y in MY]
ultra = [M(y, "funds", "ultra_long_special_treasury") for y in MY]
fund_gdp = [None if (v is None or not GDP.get(y)) else v / GDP[y] * 100 for v, y in zip(fund_e, MY)]

DY = [str(y) for y in range(2017, max(int(y) for y in DEBT if str(y).isdigit()) + 1)]
sb_limit = [DT(y, "local_special", "limit") for y in DY]
sb_iss = [DT(y, "local_special", "issuance") for y in DY]
sb_bal = [DT(y, "local_special", "balance") for y in DY]

iM = len(MY) - 1
iC = len(CQ) - 1

# -------------------------------------------------- the physical pipeline (NBS)
rail, _ = series("railway_new_km")
hsr, _ = series("hsr_new_km")
expw, _ = series("expressway_new_km")
airp, _ = series("airports_new")
berth, berth_u = series("port_berth_new_capacity_10k_t_yr")
wind_stock, _ = series("wind_capacity_10k_kw")
solar_stock, _ = series("solar_capacity_10k_kw")


def added(stock):
    """year-on-year change in an installed-capacity STOCK — derived, never printed as such."""
    return [None if (i == 0 or stock[i] is None or stock[i - 1] is None) else stock[i] - stock[i - 1]
            for i in range(len(stock))]


wind_add, solar_add = added(wind_stock), added(solar_stock)
GW = lambda arr: [None if v is None else v / 1e6 for v in arr]     # kW -> GW


def CT(x, dp=2):
    return "—" if x is None else f"CN¥{x/1e6:,.{dp}f}tn"


def P(x, dp=1):
    return "—" if x is None else f"{x:,.{dp}f}%"


def V(x, dp=1):
    return None if x is None else f"{x:,.{dp}f}"


def N(x, dp=0):
    return "—" if x is None else f"{x:,.{dp}f}"


GDP_NOTE = ("“% of GDP” is derived here: the NBS or MOF level divided by the World Bank's "
            f"republication of NBS nominal GDP for the same calendar year ({CL}: "
            f"CN¥{GDP.get(CL, 0)/1e6:,.1f} trillion).")

verdict = (
    f"<b>China does not publish a government capital budget.</b> There is no development-expenditure "
    f"line in the general public budget and MOF classifies spending by purpose, not by current-versus-"
    f"capital, so the Singapore-style “capex” number does not exist and is not constructed here. What "
    f"is published are four different things. First, whole-economy fixed-asset investment: "
    f"<b>{CT(fai[iC])}</b> in {CL}, <b>{P(fai_gdp[iC])} of GDP</b>, "
    f"<b>{P(fai_g[iC])}</b> on the year — state and private together, not a government figure. "
    f"Second, the government-managed fund budget, the book that does pay for infrastructure and land "
    f"development: <b>{CT(fund_e[iM])}</b> of spending in {MY[iM]} "
    f"(<b>{P(fund_gdp[iM])}</b> of GDP), financed largely by <b>{CT(land_r[iM])}</b> of land-use-right "
    f"sales. Third, local special-purpose bonds — the one capital envelope the National People's "
    f"Congress votes explicitly — with a {DY[-1]} limit of <b>{CT(sb_limit[-1])}</b>. "
    f"Fourth, the physical output: in {CL} China opened <b>{N(rail[iC])} km</b> of new railway "
    f"(<b>{N(hsr[iC])} km</b> of it high-speed), <b>{N(expw[iC])} km</b> of expressway and "
    f"<b>{N(airp[iC])}</b> civil airports, and added roughly <b>{N(GW(wind_add)[iC])} GW</b> of wind and "
    f"<b>{N(GW(solar_add)[iC])} GW</b> of solar capacity. Real-estate development investment, the part "
    f"of fixed investment that drove the previous decade, is <b>{CT(reit[iC])}</b> and falling; "
    f"infrastructure investment grew <b>{P(infra_g[iC])}</b>."
)

bl = [
    B.verdict(f"Investment, {CL} — and why there is no “capex” line", verdict),
    B.kpis([
        B.kpi("Fixed-asset investment", V(fai[iC] / 1e6, 1), unit="CN¥tn", asof=CL,
              delta=fai_g[iC], delta_note="YoY"),
        B.kpi("… as % of GDP", V(fai_gdp[iC]), unit="%", asof=CL),
        B.kpi("Infrastructure investment", V(infra_g[iC]), unit="% YoY", asof=CL,
              delta_note=""),
        B.kpi("Government-fund spending", V(fund_e[iM] / 1e6, 2), unit="CN¥tn", asof=MY[iM],
              delta=fund_gdp[iM], delta_unit="% of GDP", delta_note=""),
        B.kpi("Land-use-right sales", V(land_r[iM] / 1e6, 2), unit="CN¥tn", asof=MY[iM]),
        B.kpi("Local special-bond limit", V(sb_limit[-1] / 1e6, 1), unit="CN¥tn", asof=DY[-1]),
        B.kpi("New railway opened", N(rail[iC]), unit="km", asof=CL,
              delta=hsr[iC], delta_unit=" km high-speed", delta_note="", delta_dp=0),
        B.kpi("Solar capacity added", N(GW(solar_add)[iC]), unit="GW", asof=CL),
    ]),

    B.section("Fixed-asset investment — the whole economy, not the state",
              "NBS's 固定资产投资（不含农户）: all capital formation by enterprises, government and "
              "households above a size threshold, excluding rural households. It is the headline "
              "investment number in China and it is <i>not</i> a government spending measure — most of "
              "it is corporate. Shown because no narrower official series exists."),
    B.line("Fixed-asset investment", CQ,
           [B.s("Fixed-asset investment", fai, "#39a0ed"),
            B.s("of which real-estate development", reit, "#ef3340")],
           unit="CN¥m", width="g2", height=290, x_every=1,
           foot=f"NBS Statistical Communiqué. Quoted for {CL}: " + (cq_quote("fai_100m") or "")),
    B.line("Growth rates, as NBS prints them", CQ,
           [B.s("Fixed-asset investment", fai_g, "#39a0ed"),
            B.s("Infrastructure investment", infra_g, "#f0a832")],
           unit="%", width="g2", height=290, x_every=1, zero=True,
           note="NBS publishes infrastructure investment as a growth rate only — no level is printed in "
                "the communiqué, so none is shown. The two rates are the communiqué's own comparable-basis "
                "figures, not year-on-year ratios of the levels above (NBS revises the base each year)."),
    B.line("Investment intensity", CQ,
           [B.s("Fixed-asset investment as % of GDP", fai_gdp, "#39a0ed"),
            B.s("Real estate as % of fixed-asset investment", reit_share, "#ef3340")],
           unit="%", width="g2", height=290, x_every=1,
           note="Derived here from the communiqué's own levels. " + GDP_NOTE),

    B.section("The budget that actually pays for infrastructure",
              "The government-managed fund budget (政府性基金预算) is the second of China's four budget "
              "books. It is where land-use-right sales come in and where most land development, urban "
              "infrastructure and special-bond-financed project spending goes out. It is the closest "
              "thing in the Chinese accounts to a public capital budget — but MOF publishes no "
              "project-level or functional breakdown of it, so it can only be shown as a total."),
    B.bar("Government-managed fund budget", MY,
          [B.s("Revenue", fund_r, "#38c793"), B.s("Expenditure", fund_e, "#ef3340")],
          unit="CN¥m", width="g2", height=290, stacked=False, x_every=1),
    B.line("Land sales and the spending they fund", MY,
           [B.s("Land-use-right sale revenue", land_r, "#f0a832"),
            B.s("Land-related expenditure", land_e, "#a78bfa"),
            B.s("Total fund-budget expenditure", fund_e, "#ef3340")],
           unit="CN¥m", width="g2", height=290, x_every=1,
           note="Land-use-right sales are the single largest non-tax resource of Chinese local "
                "government. Their fall since 2021 is the fiscal story of the property downturn."),
    B.line("Special-bond and ultra-long-bond proceeds paid into the fund budget", MY,
           [B.s("Local special-bond proceeds", sb_proceeds, "#39a0ed"),
            B.s("Ultra-long special treasury bonds", ultra, "#22d3ee")],
           unit="CN¥m", width="g2", height=290, x_every=1,
           note="MOF began printing the ultra-long special treasury bond line in 2024. Both are "
                "borrowing, not revenue: they are the debt-financed part of the capital programme "
                "(see the Balance Sheet tab for the stocks)."),
    B.line("Fund-budget spending as a share of GDP", MY,
           [B.s("Government-fund expenditure", fund_gdp, "#ef3340")],
           unit="%", width="g2", area=True, height=270, x_every=1, note=GDP_NOTE),

    B.section("The capital-financing instrument: local special bonds",
              "Special-purpose debt (专项债) is the only capital envelope the NPC votes explicitly. Each "
              "bond must be tied to a project with its own revenue stream and is serviced from the "
              "government-fund budget, not from taxes. The limit is the annual decision; the issuance "
              "is what got done."),
    B.bar("Special-purpose bonds issued in the year", DY,
          [B.s("Issued in the year", sb_iss, "#39a0ed")],
          unit="CN¥m", width="g2", height=280, stacked=False, x_every=1),
    B.line("The special-debt ceiling and what sits under it", DY,
           [B.s("NPC limit", sb_limit, "#94a3b8"), B.s("Balance outstanding", sb_bal, "#ef3340")],
           unit="CN¥m", width="g2", height=280, x_every=1,
           foot="From MOF's 地方政府专项债务余额情况表. Limits run one year ahead of outturn balances."),
]

# ------------------------------------------------------------- the physical pipeline
bl += [
    B.section("What got built",
              "The one place the Chinese accounts become concrete: the NBS communiqué's own table of "
              "physical capacity delivered each year. These are outputs, not spending — no cost is "
              "attached to them in any official release, and none is imputed here."),
    B.bar("New transport capacity opened in the year", CQ,
          [B.s("Railway, of which conventional", [None if (r is None or h is None) else r - h
                                                  for r, h in zip(rail, hsr)], "#39a0ed"),
           B.s("Railway, high-speed", hsr, "#22d3ee")],
          unit="km", width="g2", height=280, x_every=1,
          foot="NBS prints total new railway km and the high-speed component; the conventional band is "
               "the derived difference."),
    B.line("Expressway opened and airports added", CQ,
           [B.s("Expressway built or rebuilt (km)", expw, "#38c793"),
            B.s("New civil transport airports (count)", airp, "#f0a832")],
           unit="", width="g2", height=280, x_every=1,
           note="Two different units on one chart: expressway kilometres run in the thousands, airports "
                "in single digits. Read each line against its own scale."),
    B.line("New port berth capacity (10,000-tonne berths and above)", CQ,
           [B.s("Throughput capacity added", berth, "#a78bfa")],
           unit=berth_u or "tonnes/yr", width="g2", area=True, height=280, x_every=1,
           foot="NBS 港口万吨级及以上码头泊位新增通过能力, converted from 万吨/年 to tonnes a year."),
    B.bar("Generating capacity added: wind and solar", CQ,
          [B.s("Wind", GW(wind_add), "#22d3ee"), B.s("Solar", GW(solar_add), "#f0a832")],
          unit="GW", width="g2", height=280, stacked=True, x_every=1,
          note="<b>Derived.</b> The communiqué prints year-end installed capacity (装机容量), not additions; "
               "these bars are the difference between consecutive years' stocks and are therefore blank "
               f"for {CQ[0]}, the first year of the series. Any capacity retired in the year nets off "
               "inside the difference, so an addition here is net, not gross."),
    B.line("Installed capacity, as printed", CQ,
           [B.s("Wind", GW(wind_stock), "#22d3ee"), B.s("Solar", GW(solar_stock), "#f0a832")],
           unit="GW", width="g2", height=280, x_every=1,
           foot="Year-end stocks exactly as the communiqué prints them, converted from 万千瓦 to GW. "
                "Quoted: " + (cq_quote("solar_capacity_10k_kw") or "")),
]

prows = []
for i, y in enumerate(CQ):
    prows.append([y, rail[i], hsr[i], expw[i], airp[i], berth[i],
                  GW(wind_add)[i], GW(solar_add)[i], GW(wind_stock)[i], GW(solar_stock)[i]])
bl += [
    B.table("Physical delivery by year",
            ["Year", "New railway km", "of which HSR km", "Expressway km", "New airports",
             "Berth capacity added, t/yr", "Wind added GW*", "Solar added GW*",
             "Wind installed GW", "Solar installed GW"],
            prows, fmt=["s", "int", "int", "int", "int", "int", "d1", "d1", "int", "int"], width="g1",
            foot="* Derived as the difference between consecutive year-end installed-capacity stocks; "
                 "every other column is printed directly in the NBS Statistical Communiqué for the year."),

    B.section("The full investment statement"),
    B.table("Investment and the budget that funds it, CN¥ million",
            ["Line"] + CQ,
            [["Fixed-asset investment (whole economy)"] + fai,
             ["  of which real-estate development"] + reit,
             ["Fixed-asset investment growth, %"] + fai_g,
             ["Infrastructure investment growth, %"] + infra_g,
             ["Government-fund budget revenue"] + [M(y, "funds", "fund_revenue") for y in CQ],
             ["  of which land-use-right sales"] + [M(y, "funds", "land_sale_revenue") for y in CQ],
             ["Government-fund budget expenditure"] + [M(y, "funds", "fund_expenditure") for y in CQ],
             ["  of which land-related"] + [M(y, "funds", "land_sale_related_expenditure") for y in CQ],
             ["Local special-bond proceeds"] + [M(y, "funds", "special_bond_proceeds") for y in CQ],
             ["Local special-debt limit"] + [DT(y, "local_special", "limit") for y in CQ],
             ["Local special-debt issuance"] + [DT(y, "local_special", "issuance") for y in CQ],
             ["Memo: nominal GDP"] + [GDP.get(y) for y in CQ],
             ["Memo: FAI as % of GDP"] + [None if v is None else round(v, 1) for v in fai_gdp]],
            fmt=["s"] + ["int"] * len(CQ), width="g1",
            foot="NBS Statistical Communiqué for the investment lines, MOF for the budget lines, MOF's "
                 "debt-balance tables for the special-bond lines. Converted from 亿元 to CN¥ million. "
                 + GDP_NOTE),

    B.html('<div class="card"><h3>Named gaps — what a capex tab would want and China does not publish</h3>'
           '<div class="note">'
           '<p><b>Government capital spending as such.</b> The general public budget has no capital/current '
           'split: MOF classifies by function (教育支出, 交通运输支出) and by level of government, never by '
           'economic type. There is no Chinese equivalent of Singapore\'s development expenditure, so this '
           'tab constructs none.</p>'
           '<p><b>A breakdown of the government-fund budget.</b> The fund budget total is published; what it '
           'was spent on, project by project or even function by function, is not.</p>'
           '<p><b>State-owned enterprise capital spending.</b> The railway, grid, oil and telecom operators '
           'build most of China\'s network infrastructure off the government\'s books. Their capex appears '
           'in company reports, not in any fiscal release, and is not added in here.</p>'
           '<p><b>Cost per project.</b> The physical pipeline above carries no money column because NBS '
           'publishes none. Nothing is imputed from investment totals to kilometres.</p>'
           '<p><b>Urban rail.</b> The communiqué field for urban rail kilometres is not present in the '
           'landed data, so no urban-rail line is shown.</p>'
           '</div></div>'),
]

write_web("capex", extra={"blocks": bl}, coverage={"start": min(CF, MY[0]), "end": max(CL, DY[-1])},
          sources=sources("cn_communique", "cn_mof", "cn_debt"),
          notes=[
              "China publishes no government capital budget. This tab is built from fixed-asset investment "
              "(NBS, whole economy), the government-managed fund budget (MOF), local special-purpose bond "
              "limits and issuance (MOF) and the physical capacity delivered each year (NBS). None of these "
              "is a government capex figure in the Singapore sense and none is combined into one.",
              "Wind and solar additions are DERIVED as the difference between consecutive year-end "
              "installed-capacity stocks, which is all the communiqué prints; they are net of retirements "
              "and blank for the first year of the series.",
              "The conventional-railway band on the transport chart is derived as total new railway km "
              "minus the printed high-speed component.",
              "Infrastructure investment is published by NBS as a growth rate only; no level exists in the "
              "communiqué and none is reconstructed.",
              GDP_NOTE,
              "Urban rail kilometres are not present in the landed communiqué fields, so that block is "
              "dropped rather than filled from another source.",
          ])
ckpt_mark("build_capex", rows=len(CQ))
