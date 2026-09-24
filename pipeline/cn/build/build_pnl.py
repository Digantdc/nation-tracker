"""P&L tab (China) — the general public budget read as an income statement.

MOF publishes the national budget in four separate books (general public budget, government-managed
funds, state capital operations, social insurance funds). This tab leads with the general public
budget, because that is the one with by-tax and by-function detail, and then shows all four side by
side so the reader can see how much of the Chinese state sits outside the headline.

Two deficits are shown deliberately: the raw gap (expenditure minus revenue) and the NPC-approved
headline deficit, which is smaller because carry-over balances and transfers in from the other three
budgets are counted as resources and a replenishment of the stabilisation fund is counted as a use.
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import raw_data, yi_to_m, sources, notes as raw_notes
from common import write_web, ckpt_mark, WEB
import blocks as B

MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
DATA_YEARS = sorted(y for y in MOF if str(y).isdigit())
Y0, Y1 = int(DATA_YEARS[0]), int(DATA_YEARS[-1])
ALL = [str(y) for y in range(Y0, Y1 + 1)]          # continuous axis; 2011 has no reachable report
DET = [str(y) for y in range(2012, Y1 + 1)]        # years with by-tax / by-function detail
LAST, PREV = DATA_YEARS[-1], DATA_YEARS[-2]
MISSING = [y for y in ALL if y not in MOF]

try:
    GDP = json.load(open(os.path.join(WEB, "_basis.json"))).get("gdp") or {}   # calendar year -> CN¥m
except Exception:
    GDP = {}


def m(year, blk, key):
    """the printed 亿元 value for one field-year, or None"""
    v = ((MOF.get(str(year)) or {}).get(blk) or {}).get(key)
    return v.get("value_100m") if isinstance(v, dict) else None


def M(year, blk, key):
    """… converted to CN¥ million"""
    return yi_to_m(m(year, blk, key))


def first(year, blk, keys):
    for k in keys:
        v = M(year, blk, k)
        if v is not None:
            return v
    return None


def growth(year, blk, key):
    v = ((MOF.get(str(year)) or {}).get(blk) or {}).get(key)
    return v.get("growth_pct") if isinstance(v, dict) else None


def check(year, cid):
    for c in (MOF.get(str(year)) or {}).get("checks") or []:
        if c.get("id") == cid:
            return c
    return {}


# ---------------------------------------------------------------- revenue
TAXES = [
    ("Domestic VAT",                 ["国内增值税"],                                   "#ef3340"),
    ("Corporate income tax",         ["企业所得税"],                                   "#39a0ed"),
    ("Domestic consumption tax",     ["国内消费税"],                                   "#38c793"),
    ("VAT and excise on imports",    ["进口货物增值税、消费税"],                        "#f0a832"),
    ("Personal income tax",          ["个人所得税"],                                   "#a78bfa"),
    ("Business tax (abolished 2016)", ["营业税"],                                      "#f472b6"),
    ("Deed tax",                     ["契税"],                                        "#22d3ee"),
    ("Land appreciation tax",        ["土地增值税"],                                   "#4ade80"),
    ("City maintenance & construction", ["城市维护建设税"],                             "#818cf8"),
    ("Property tax",                 ["房产税"],                                      "#fb923c"),
    ("Stamp duty",                   ["印花税"],                                      "#fbbf24"),
    ("Resource tax",                 ["资源税"],                                      "#2dd4bf"),
    ("Vehicle purchase tax",         ["车辆购置税"],                                   "#c084fc"),
    ("Urban land use tax",           ["城镇土地使用税"],                               "#60a5fa"),
    ("Farmland occupation tax",      ["耕地占用税"],                                   "#a3e635"),
    ("Customs duty",                 ["关税"],                                        "#fb7185"),
    ("Environmental protection tax", ["环境保护税"],                                   "#34d399"),
    ("Other taxes (MOF catch-all)",  ["车船税、船舶吨税、烟叶税等其他各项税收收入合计",
                                      "车船税、船舶吨税、烟叶税等税收收入"],            "#64748b"),
]
tax_tot = [M(y, "revenue", "tax") for y in DET]
rebate = [M(y, "revenue", "出口退税") for y in DET]
tax_vals = {lab: [first(y, "revenue", ks) for y in DET] for lab, ks, _ in TAXES}
# MOF's own arithmetic: the itemised taxes are GROSS and 出口退税 is subtracted to reach 税收收入.
gross = [None if tax_tot[i] is None else (tax_tot[i] or 0) + (rebate[i] or 0) for i in range(len(DET))]
resid_tax = [None if gross[i] is None else
             gross[i] - sum((tax_vals[lab][i] or 0) for lab, _, _ in TAXES) for i in range(len(DET))]
nontax = [M(y, "revenue", "non_tax") for y in DET]

rev_series = [B.s(lab, tax_vals[lab], col) for lab, _, col in TAXES]
rev_series += [B.s("Other taxes (residual to the published total)", resid_tax, "#475569"),
               B.s("Non-tax revenue", nontax, "#94a3b8")]

iL = DET.index(LAST)
rank_rev = sorted(([lab, tax_vals[lab][iL], col] for lab, _, col in TAXES if tax_vals[lab][iL]),
                  key=lambda r: -r[1])
rank_rev += [["Other taxes (residual)", resid_tax[iL], "#475569"],
             ["Non-tax revenue", nontax[iL], "#94a3b8"]]

# ------------------------------------------------------------ expenditure
FUNCS = [
    ("Social security and employment", ["社会保障和就业支出"],                          "#ef3340"),
    ("Education",                      ["教育支出"],                                  "#39a0ed"),
    ("Agriculture, forestry and water", ["农林水支出", "农林水事务支出"],                "#38c793"),
    ("Urban and rural community",      ["城乡社区支出", "城乡社区事务支出"],             "#f0a832"),
    ("Health",                         ["卫生健康支出", "医疗卫生与计划生育支出", "医疗卫生支出"], "#22d3ee"),
    ("Debt interest",                  ["债务付息支出"],                               "#a78bfa"),
    ("Transport",                      ["交通运输支出"],                               "#818cf8"),
    ("Science and technology",         ["科学技术支出"],                               "#4ade80"),
    ("Energy saving and environment",  ["节能环保支出"],                               "#f472b6"),
    ("Culture, tourism, sport, media", ["文化旅游体育与传媒支出", "文化体育与传媒支出"],  "#fb923c"),
    ("Housing security (to 2016)",     ["住房保障支出"],                               "#fbbf24"),
]
exp_tot = [M(y, "expenditure", "total") for y in DET]
fn_vals = {lab: [first(y, "expenditure", ks) for y in DET] for lab, ks, _ in FUNCS}
fn_resid = [None if exp_tot[i] is None else
            exp_tot[i] - sum((fn_vals[lab][i] or 0) for lab, _, _ in FUNCS) for i in range(len(DET))]
exp_series = [B.s(lab, fn_vals[lab], col) for lab, _, col in FUNCS]
exp_series.append(B.s("Functions MOF does not itemise", fn_resid, "#475569"))
rank_exp = sorted(([lab, fn_vals[lab][iL], col] for lab, _, col in FUNCS if fn_vals[lab][iL]),
                  key=lambda r: -r[1]) + [["Functions not itemised", fn_resid[iL], "#475569"]]

FAILED = [(y, c["id"], c.get("detail", "")) for y in DATA_YEARS
          for c in ((MOF.get(y) or {}).get("checks") or []) if not c.get("ok")]
FAIL_NOTE = ("MOF's own arithmetic does not close everywhere, and nothing here is adjusted to make it: "
             + "; ".join(f"{y} {cid}" for y, cid, _ in FAILED) + ". "
             "The R1 failures are years before 2016 in which the release itemised only the large taxes "
             "with no catch-all line, so the named taxes fall short of the tax total — that shortfall is "
             "the residual band on the revenue chart, not an error. D1 2010 is a genuine inconsistency in "
             "the 2010 report (its 收入总量 minus 支出总量 is CN¥1.0 trillion wider than the deficit it "
             "states, and the printed deficit is larger than revenue minus expenditure — the only year on "
             "this tab where that is true). D2 2023 leaves CN¥500 billion of the deficit unexplained by "
             "the two adjustments the report prints; the report says a further adjustment exists without "
             "quantifying it.") if FAILED else ""

cov_last = check(LAST, "E1").get("coverage_pct")
cov_all = [check(y, "E1").get("coverage_pct") for y in DET]
cov_all = [c for c in cov_all if c]

# --------------------------------------------------------- fiscal position
rev_a = [M(y, "revenue", "total") for y in ALL]
exp_a = [M(y, "expenditure", "total") for y in ALL]
gap_a = [None if (r is None or e is None) else e - r for r, e in zip(rev_a, exp_a)]
hdef_a = [M(y, "central_local", "deficit") for y in ALL]
tin_a = [M(y, "central_local", "adjust_transfer_in") for y in ALL]
stab_a = [M(y, "central_local", "adjust_replenish_stabilisation_fund") for y in ALL]
gdp_a = [GDP.get(y) for y in ALL]
pg = lambda arr: [None if (a is None or not g) else a / g * 100 for a, g in zip(arr, gdp_a)]
pg_rev, pg_exp, pg_gap, pg_def = pg(rev_a), pg(exp_a), pg(gap_a), pg(hdef_a)

iA = ALL.index(LAST)
iP = ALL.index(PREV)

# ------------------------------------------------------- central vs local
c_rev = [M(y, "central_local", "central_revenue") for y in ALL]
l_rev = [M(y, "central_local", "local_revenue_own") for y in ALL]
c_exp = [M(y, "central_local", "central_expenditure_own") for y in ALL]
l_exp = [M(y, "central_local", "local_expenditure") for y in ALL]
trans = [M(y, "central_local", "transfers_to_local") or M(y, "central_local", "local_transfers_received")
         for y in ALL]
t_gen = [M(y, "central_local", "transfers_general") for y in ALL]
t_spe = [M(y, "central_local", "transfers_special") for y in ALL]

# --------------------------------------------------------- the four budgets
FOUR = [("General public budget", "revenue", "total", "expenditure", "total"),
        ("Government-managed funds", "funds", "fund_revenue", "funds", "fund_expenditure"),
        ("State capital operations", "funds", "soe_capital_revenue", "funds", "soe_capital_expenditure"),
        ("Social insurance funds", "social_insurance", "revenue", "social_insurance", "expenditure")]
four_rows, four_items = [], []
for name, rb, rk, eb, ek in FOUR:
    r, e = M(LAST, rb, rk), M(LAST, eb, ek)
    if r is None and e is None:
        continue
    four_rows.append([name, r, e, (None if (r is None or e is None) else r - e),
                      (r / GDP[LAST] * 100) if (r and GDP.get(LAST)) else None,
                      (e / GDP[LAST] * 100) if (e and GDP.get(LAST)) else None,
                      growth(LAST, rb, rk), growth(LAST, eb, ek)])
    if e:
        four_items.append({"name": name, "value": e})
tot_r4 = sum(r[1] or 0 for r in four_rows)
tot_e4 = sum(r[2] or 0 for r in four_rows)
four_rows.append(["All four budgets (gross, before internal transfers)", tot_r4, tot_e4, tot_r4 - tot_e4,
                  (tot_r4 / GDP[LAST] * 100) if GDP.get(LAST) else None,
                  (tot_e4 / GDP[LAST] * 100) if GDP.get(LAST) else None, None, None])

# ----------------------------------------------------------------- verdict
def T(x, dp=2):   # CN¥ trillion
    return "—" if x is None else f"CN¥{x/1e6:,.{dp}f}tn"


def P(x, dp=1):
    return "—" if x is None else f"{x:,.{dp}f}%"


def V(x, dp=1):
    return None if x is None else f"{x:,.{dp}f}"


tax_share = (M(LAST, "revenue", "tax") / rev_a[iA] * 100) if rev_a[iA] else None
land = M(LAST, "funds", "land_sale_revenue")
si_bal = M(LAST, "social_insurance", "cumulative_balance")

verdict = (
    f"<b>{LAST}</b>: the general public budget took <b>{T(rev_a[iA])}</b> and spent <b>{T(exp_a[iA])}</b>. "
    f"The raw gap is <b>{T(gap_a[iA])}</b> — <b>{P(pg_gap[iA])} of GDP</b> — but the deficit the National "
    f"People's Congress approves is <b>{T(hdef_a[iA])}</b>, <b>{P(pg_def[iA])} of GDP</b>, because "
    f"<b>{T(tin_a[iA])}</b> of carry-over balances and transfers in from the other budgets count as "
    f"resources and <b>{T(stab_a[iA])}</b> put back into the budget stabilisation fund counts as a use. "
    f"Both are MOF's own figures. Either way this is the narrow perimeter — the general public budget "
    f"alone, before the other three books and before anything local-government financing vehicles "
    f"borrow off balance sheet (see the Balance Sheet tab). "
    f"Tax is <b>{P(tax_share)}</b> of revenue and non-tax the rest — non-tax has grown "
    f"{'faster' if (growth(LAST, 'revenue', 'non_tax') or 0) > (growth(LAST, 'revenue', 'tax') or 0) else 'slower'} "
    f"than tax in {LAST} ({P(growth(LAST, 'revenue', 'non_tax'))} against {P(growth(LAST, 'revenue', 'tax'))}). "
    f"The general public budget is only the first of four books: government-managed funds spent "
    f"<b>{T(M(LAST, 'funds', 'fund_expenditure'))}</b> (financed largely by "
    f"<b>{T(land)}</b> of land-use-right sales), state capital operations "
    f"<b>{T(M(LAST, 'funds', 'soe_capital_expenditure'))}</b> and the social insurance funds "
    f"<b>{T(M(LAST, 'social_insurance', 'expenditure'))}</b>, on a stock of "
    f"<b>{T(si_bal)}</b> of accumulated reserves. Together the four spent <b>{T(tot_e4)}</b>, "
    f"<b>{P(tot_e4/GDP[LAST]*100 if GDP.get(LAST) else None)} of GDP</b>, against the general public "
    f"budget's <b>{P(pg_exp[iA])}</b> alone."
)

COV_NOTE = (f"MOF's release itemises only the large functions: the {len(rank_exp)-1} named here cover "
            f"<b>{cov_last:.0f}%</b> of total expenditure in {LAST} "
            f"({min(cov_all):.0f}–{max(cov_all):.0f}% across {DET[0]}–{DET[-1]}), never the full 20-odd "
            f"budget classes. The residual band is the unpublished remainder, not a plug.")
GDP_NOTE = ("Every “% of GDP” on this tab is derived here: the MOF figure for a calendar year divided "
            "by the World Bank's republication of NBS nominal GDP for the same calendar year "
            f"({LAST}: CN¥{GDP.get(LAST, 0)/1e6:,.1f} trillion). MOF does not print a GDP ratio in the "
            "budget report, so none of these percentages is an official Chinese figure.")

bl = [
    B.verdict(f"China Inc., the fiscal accounts, {LAST}", verdict),
    B.kpis([
        B.kpi("Revenue", V(rev_a[iA] / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=growth(LAST, "revenue", "total"), delta_note="YoY"),
        B.kpi("Expenditure", V(exp_a[iA] / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=growth(LAST, "expenditure", "total"), delta_note="YoY", invert=True),
        B.kpi("Raw gap (expenditure − revenue)", V(gap_a[iA] / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=pg_gap[iA], delta_unit="% of GDP", delta_note="", color="var(--red)"),
        B.kpi("Headline deficit (NPC)", V(hdef_a[iA] / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=pg_def[iA], delta_unit="% of GDP", delta_note=""),
        B.kpi("Tax share of revenue", V(tax_share), unit="%", asof=LAST),
        B.kpi("Non-tax revenue", V(nontax[iL] / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=growth(LAST, "revenue", "non_tax"), delta_note="YoY"),
        B.kpi("Government funds spend", V(M(LAST, "funds", "fund_expenditure") / 1e6, 2), unit="CN¥tn", asof=LAST),
        B.kpi("Four budgets, spending", V(tot_e4 / 1e6, 2), unit="CN¥tn", asof=LAST,
              delta=(tot_e4 / GDP[LAST] * 100) if GDP.get(LAST) else None, delta_unit="% of GDP", delta_note=""),
    ]),

    B.section("Revenue", "Where the money comes from. Bars are MOF's own itemised tax lines plus non-tax "
                         "revenue; the residual band closes the stack to the published tax total."),
    B.bar("General public budget revenue by line", DET, rev_series, unit="CN¥m", width="g31", height=320,
          foot="Stacked gross of export tax rebates (出口退税), which MOF subtracts to reach the published "
               f"tax total — CN¥{(rebate[iL] or 0)/1e6:,.2f} trillion in {LAST}. The rebate line is shown "
               "separately in the full statement below. Business tax was folded into VAT in the 2016 "
               "“business tax to VAT” reform and disappears from the stack after that year."),
    B.rank(f"Biggest revenue lines, {LAST}",
           [{"name": n, "value": v, "color": c} for n, v, c in rank_rev], unit="CN¥m", width="g31"),

    B.section("Expenditure", "What the money buys, by budget function.", ),
    B.bar("General public budget expenditure by function", DET, exp_series, unit="CN¥m", width="g31",
          height=320, foot=COV_NOTE),
    B.rank(f"Biggest functions, {LAST}",
           [{"name": n, "value": v, "color": c} for n, v, c in rank_exp], unit="CN¥m", width="g31",
           note=COV_NOTE),

    B.section("The fiscal position",
              "Two deficits, both official. The raw gap is expenditure minus revenue. The headline deficit "
              "is what the NPC approves, after carry-over balances and transfers in from the government-fund, "
              "state-capital and stabilisation-fund books are counted as resources and a replenishment of the "
              "stabilisation fund is counted as a use. The difference is the size of the adjustment."),
    B.line("Revenue and expenditure", ALL,
           [B.s("Revenue", rev_a, "#38c793"), B.s("Expenditure", exp_a, "#ef3340")],
           unit="CN¥m", width="g2", height=290, x_every=1),
    B.line("Both deficits, as a share of GDP", ALL,
           [B.s("Raw gap (expenditure − revenue)", pg_gap, "#ef3340"),
            B.s("Headline deficit approved by the NPC", pg_def, "#39a0ed")],
           unit="%", width="g2", height=290, x_every=1, note=GDP_NOTE),
    B.bar("The adjustments that close the gap", ALL,
          [B.s("Headline deficit", hdef_a, "#39a0ed"),
           B.s("Carry-over and transfers in from other budgets", tin_a, "#38c793"),
           B.s("Replenishment of the stabilisation fund", stab_a, "#f0a832")],
          unit="CN¥m", width="g2", height=290, stacked=False, x_every=1,
          note="Headline deficit + carry-over and transfers in − stabilisation-fund replenishment "
               "reconciles to the raw gap; MOF prints this reconciliation in the budget report each year. "
               + FAIL_NOTE),
]

if four_items:
    bl += [
        B.section("The four budgets",
                  "Chinese public finance is four separate books. Only the general public budget carries the "
                  "by-tax and by-function detail above; the other three are published as totals."),
        B.donut(f"Spending by budget, {LAST}", four_items, unit="CN¥m", width="g2",
                center=f"{tot_e4/1e6:,.1f}tn"),
        B.table(f"The four budgets, {LAST}",
                ["Budget", "Revenue CN¥m", "Expenditure CN¥m", "Balance CN¥m", "Rev % of GDP",
                 "Exp % of GDP", "Rev YoY", "Exp YoY"],
                four_rows, fmt=["s", "int", "int", "int", "d1", "d1", "signpct", "signpct"], width="g2",
                foot="Gross: the four books transfer money between each other (the general public budget "
                     "subsidises social insurance, and funds and state-capital surpluses are transferred in "
                     "to the general public budget), so the total is not a consolidated public sector. "
                     "% of GDP and the balance column are derived here. " + GDP_NOTE),
    ]

bl += [
    B.section("Central versus local",
              "The structural fact of Chinese public finance: the centre collects roughly as much as the "
              "provinces but spends a small fraction of it directly, passing the rest down as transfers."),
    B.bar("Who collects, who spends", ALL,
          [B.s("Central own revenue", c_rev, "#39a0ed"), B.s("Local own revenue", l_rev, "#38c793")],
          unit="CN¥m", width="g2", height=290, stacked=True, x_every=1),
    B.bar("Spending at each level", ALL,
          [B.s("Central level's own spending", c_exp, "#39a0ed"), B.s("Local spending", l_exp, "#38c793")],
          unit="CN¥m", width="g2", height=290, stacked=True, x_every=1),
    B.line("Transfers from the centre to the provinces", ALL,
           [B.s("Total transfers", trans, "#f0a832"), B.s("General transfers", t_gen, "#39a0ed"),
            B.s("Earmarked (special) transfers", t_spe, "#ef3340")],
           unit="CN¥m", width="g2", height=290, area=False, x_every=1,
           note="General transfers are unconditional block grants to provincial budgets; special transfers "
                "are earmarked to a programme. MOF has printed the split only since 2017."),
    B.line("Local dependence on the centre", ALL,
           [B.s("Transfers as % of local spending",
                [None if (t is None or not e) else t / e * 100 for t, e in zip(trans, l_exp)], "#a78bfa"),
            B.s("Central share of own revenue collected",
                [None if (c is None or l is None or not (c + l)) else c / (c + l) * 100
                 for c, l in zip(c_rev, l_rev)], "#22d3ee")],
           unit="%", width="g2", height=290,
           note="Derived here from MOF's own levels. Local governments run about 85% of national spending "
                "while collecting a little over half of national revenue; transfers close the difference."),

    B.section("The full statement"),
    B.table("General public budget, CN¥ million", ["Line"] + DATA_YEARS,
            [["Revenue"] + [M(y, "revenue", "total") for y in DATA_YEARS],
             ["  Tax revenue"] + [M(y, "revenue", "tax") for y in DATA_YEARS],
             ["    Domestic VAT"] + [M(y, "revenue", "国内增值税") for y in DATA_YEARS],
             ["    Corporate income tax"] + [M(y, "revenue", "企业所得税") for y in DATA_YEARS],
             ["    Domestic consumption tax"] + [M(y, "revenue", "国内消费税") for y in DATA_YEARS],
             ["    Personal income tax"] + [M(y, "revenue", "个人所得税") for y in DATA_YEARS],
             ["    VAT and excise on imports"] + [M(y, "revenue", "进口货物增值税、消费税") for y in DATA_YEARS],
             ["    Business tax (to 2016)"] + [M(y, "revenue", "营业税") for y in DATA_YEARS],
             ["    less: export tax rebates"] + [M(y, "revenue", "出口退税") for y in DATA_YEARS],
             ["  Non-tax revenue"] + [M(y, "revenue", "non_tax") for y in DATA_YEARS],
             ["Expenditure"] + [M(y, "expenditure", "total") for y in DATA_YEARS],
             ["  Social security and employment"] + [first(y, "expenditure", ["社会保障和就业支出"]) for y in DATA_YEARS],
             ["  Education"] + [first(y, "expenditure", ["教育支出"]) for y in DATA_YEARS],
             ["  Health"] + [first(y, "expenditure", ["卫生健康支出", "医疗卫生与计划生育支出", "医疗卫生支出"]) for y in DATA_YEARS],
             ["  Debt interest"] + [first(y, "expenditure", ["债务付息支出"]) for y in DATA_YEARS],
             ["Raw gap (expenditure − revenue)"] + [None if (M(y, "revenue", "total") is None or M(y, "expenditure", "total") is None)
                                                    else M(y, "expenditure", "total") - M(y, "revenue", "total") for y in DATA_YEARS],
             ["Carry-over and transfers in"] + [M(y, "central_local", "adjust_transfer_in") for y in DATA_YEARS],
             ["Stabilisation-fund replenishment"] + [M(y, "central_local", "adjust_replenish_stabilisation_fund") for y in DATA_YEARS],
             ["Headline deficit (NPC)"] + [M(y, "central_local", "deficit") for y in DATA_YEARS],
             ["  of which central"] + [M(y, "central_local", "central_deficit") for y in DATA_YEARS],
             ["  of which local"] + [M(y, "central_local", "local_deficit") for y in DATA_YEARS],
             ["Memo: government-fund expenditure"] + [M(y, "funds", "fund_expenditure") for y in DATA_YEARS],
             ["Memo: land-use-right sale revenue"] + [M(y, "funds", "land_sale_revenue") for y in DATA_YEARS],
             ["Memo: social insurance expenditure"] + [M(y, "social_insurance", "expenditure") for y in DATA_YEARS],
             ["Memo: nominal GDP"] + [GDP.get(y) for y in DATA_YEARS],
             ["Memo: headline deficit % of GDP"] + [None if (M(y, "central_local", "deficit") is None or not GDP.get(y))
                                                    else round(M(y, "central_local", "deficit") / GDP[y] * 100, 2) for y in DATA_YEARS]],
            fmt=["s"] + ["int"] * len(DATA_YEARS), width="g1",
            foot=f"Outturn figures as printed in MOF's annual 财政收支情况 release and the budget report to the "
                 f"NPC. {'No report for ' + ', '.join(MISSING) + ' was reachable, so those years are absent. ' if MISSING else ''}"
                 "Converted from 亿元 to CN¥ million (×100). " + GDP_NOTE),
]

NOTES = [
    "The general public budget (一般公共预算) is one of four budgets. Government-managed funds, state capital "
    "operations and social insurance funds are shown as totals; MOF publishes no by-function detail for them.",
    COV_NOTE.replace("<b>", "").replace("</b>", ""),
    GDP_NOTE,
    "Two deficits are shown because MOF publishes two. The headline deficit is smaller than expenditure minus "
    "revenue by the carry-over balances and inter-budget transfers counted as resources; both are the "
    "government's own figures and neither is adjusted here.",
]
_rec = next((n for n in raw_notes("cn_mof") if n.lower().startswith("reconciliation")), None)
if _rec:
    NOTES.append("Raw-lane reconciliation: " + _rec)
if FAIL_NOTE:
    NOTES.append(FAIL_NOTE)
if MISSING:
    NOTES.append(f"No MOF report was reachable for {', '.join(MISSING)}; those years are blank throughout "
                 f"rather than interpolated.")

write_web("pnl", extra={"blocks": bl}, coverage={"start": DATA_YEARS[0], "end": LAST},
          sources=sources("cn_mof"), notes=NOTES)
ckpt_mark("build_pnl", rows=len(DATA_YEARS))
