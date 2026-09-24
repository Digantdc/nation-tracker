"""Balance Sheet tab (China) — what the state owes and what it holds.

The analytic point: China's *explicit* government debt is small by rich-country standards — central
treasury bonds plus the provinces' NPC-authorised general and special debt, each held under a
legislated ceiling that MOF reports against every year. The number people argue about is much larger
because it counts borrowing the budget does not consolidate (local government financing vehicles,
policy-bank and SOE liabilities). So the tab shows the official stack against its own limits, and
puts the IMF's general-government estimate beside it as an explicitly labelled cross-check line —
never merged into the official series.
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import raw_data, yi_to_m, cq_series, cq_quote, sources
from common import write_web, ckpt_mark, WEB
import blocks as B

DEBT = (raw_data("cn_debt", {}) or {}).get("years") or {}
XCHK = (raw_data("cn_debt", {}) or {}).get("cross_check") or {}
MOF = (raw_data("cn_mof", {}) or {}).get("years") or {}
try:
    GDP = json.load(open(os.path.join(WEB, "_basis.json"))).get("gdp") or {}
except Exception:
    GDP = {}

YRS = [str(y) for y in range(2010, max(int(y) for y in DEBT if str(y).isdigit()) + 1)]
OUT = [y for y in YRS if (DEBT.get(y, {}).get("report") or {}).get("central_treasury_balance")]
LAST = OUT[-1]                                    # newest year with a reported outturn balance
HORIZON = YRS[-1]                                 # newest year with an authorised limit


def R(year, key):
    """MOF budget-report figure, CN¥m"""
    v = ((DEBT.get(str(year)) or {}).get("report") or {}).get(key)
    return yi_to_m(v.get("value_100m")) if isinstance(v, dict) else None


def T(year, inst, key):
    """MOF 余额情况表 (balance table) figure, CN¥m"""
    v = (((DEBT.get(str(year)) or {}).get("budget_table") or {}).get(inst) or {}).get(key)
    return yi_to_m(v.get("value_100m")) if isinstance(v, dict) else None


def either(year, rk, inst, tk):
    a = R(year, rk)
    return a if a is not None else T(year, inst, tk)


def MO(year, blk, key):
    v = ((MOF.get(str(year)) or {}).get(blk) or {}).get(key)
    return yi_to_m(v.get("value_100m")) if isinstance(v, dict) else None


# ------------------------------------------------------------------ stacks
cb = [either(y, "central_treasury_balance", "central_treasury", "balance") for y in YRS]
cl = [either(y, "central_treasury_limit", "central_treasury", "limit") for y in YRS]
lg = [R(y, "local_general_balance") if R(y, "local_general_balance") is not None
      else T(y, "local_general", "balance") for y in YRS]
ls = [R(y, "local_special_balance") if R(y, "local_special_balance") is not None
      else T(y, "local_special", "balance") for y in YRS]
lgl = [T(y, "local_general", "limit") for y in YRS]
lsl = [T(y, "local_special", "limit") for y in YRS]
lb = [R(y, "local_balance") for y in YRS]
lbl = [R(y, "local_limit") if R(y, "local_limit") is not None
       else (None if (lgl[i] is None or lsl[i] is None) else lgl[i] + lsl[i])
       for i, y in enumerate(YRS)]
tot = [None if (c is None and l is None) else (c or 0) + (l or 0) for c, l in zip(cb, lb)]
totl = [None if (c is None or l is None) else c + l for c, l in zip(cl, lbl)]
gdp_a = [GDP.get(y) for y in YRS]
pg = lambda arr: [None if (a is None or not g) else a / g * 100 for a, g in zip(arr, gdp_a)]
pg_tot, pg_cb, pg_lb = pg(tot), pg(cb), pg(lb)
imf = (XCHK.get("imf_weo_general_govt_gross_debt_pct_gdp") or {}).get("values") or {}
imf_a = [imf.get(y) for y in YRS]

iL, iH = YRS.index(LAST), YRS.index(HORIZON)
headroom_c = (cl[iL] - cb[iL]) if (cl[iL] and cb[iL]) else None
headroom_l = (lbl[iL] - lb[iL]) if (lbl[iL] and lb[iL]) else None

# -------------------------------------------------------- what it also holds
fx, fx_unit = cq_series("fx_reserves_100m_usd")
FXY = [p["t"] for p in fx]
si_years = [y for y in sorted(MOF) if MO(y, "social_insurance", "cumulative_balance")]
si_bal = [MO(y, "social_insurance", "cumulative_balance") for y in si_years]
si_sur = [MO(y, "social_insurance", "surplus") for y in si_years]

# ----------------------------------------------------------------- issuance
ISS = [y for y in YRS if T(y, "central_treasury", "issuance")]
iss_c = [T(y, "central_treasury", "issuance") for y in ISS]
red_c = [T(y, "central_treasury", "redemption") for y in ISS]
iss_lg = [T(y, "local_general", "issuance") for y in ISS]
iss_ls = [T(y, "local_special", "issuance") for y in ISS]


def CT(x, dp=1):
    return "—" if x is None else f"CN¥{x/1e6:,.{dp}f}tn"


def P(x, dp=1):
    return "—" if x is None else f"{x:,.{dp}f}%"


def V(x, dp=1):
    return None if x is None else f"{x:,.{dp}f}"


GDP_NOTE = ("Every “% of GDP” here is derived on this tab: the end-of-year debt stock divided by the "
            "World Bank's republication of NBS nominal GDP for the same calendar year "
            f"({LAST}: CN¥{GDP.get(LAST, 0)/1e6:,.1f} trillion). MOF publishes the stock and the limit, "
            "never the ratio, so no percentage on this tab is an official Chinese figure. Years beyond "
            f"{LAST} carry an authorised limit but no outturn stock and no GDP, so their ratio is blank.")
IMF_NOTE = ((XCHK.get("imf_weo_general_govt_gross_debt_pct_gdp") or {}).get("note") or "")

verdict = (
    f"At end-{LAST} the Chinese state's <i>explicit</i> debt was <b>{CT(tot[iL])}</b> — "
    f"<b>{P(pg_tot[iL])} of GDP</b>. Central treasury bonds are <b>{CT(cb[iL])}</b> "
    f"(<b>{P(pg_cb[iL])}</b>) and the provinces' NPC-authorised debt <b>{CT(lb[iL])}</b> "
    f"(<b>{P(pg_lb[iL])}</b>), of which <b>{CT(ls[iL])}</b> — <b>{P(ls[iL]/lb[iL]*100)}</b> of it — is "
    f"special-purpose debt, the borrowing that funds infrastructure. Every one of those stocks sits "
    f"inside a ceiling the National People's Congress votes: <b>{CT(headroom_c)}</b> of headroom on the "
    f"treasury limit and <b>{CT(headroom_l)}</b> on the local limit at end-{LAST}, with the {HORIZON} "
    f"ceilings already set at <b>{CT(cl[iH])}</b> and <b>{CT(lbl[iH])}</b>. "
    f"The IMF's general-government measure for the same year is <b>{P(imf.get(LAST))} of GDP</b> — a "
    f"different and much wider perimeter that consolidates borrowing the Chinese budget does not, and an "
    f"IMF estimate, not a Chinese figure. "
    + (f"Against the liabilities, official foreign exchange reserves were <b>US${fx[-1]['v']/1e6:,.2f} trillion</b> "
       f"at end-{fx[-1]['t']}" if fx else "")
    + (f" and the social insurance funds had accumulated <b>{CT(si_bal[-1])}</b> of reserves by {si_years[-1]}."
       if si_bal else ".")
)

bl = [
    B.verdict(f"What the state owes, and what it holds, {LAST}", verdict),
    B.kpis([
        B.kpi("Explicit government debt", V(tot[iL] / 1e6, 1), unit="CN¥tn", asof=LAST,
              delta=pg_tot[iL], delta_unit="% of GDP", delta_note=""),
        B.kpi("Central treasury bonds", V(cb[iL] / 1e6, 1), unit="CN¥tn", asof=LAST,
              delta=pg_cb[iL], delta_unit="% of GDP", delta_note=""),
        B.kpi("Local government debt", V(lb[iL] / 1e6, 1), unit="CN¥tn", asof=LAST,
              delta=pg_lb[iL], delta_unit="% of GDP", delta_note=""),
        B.kpi("… of which special-purpose", V(ls[iL] / 1e6, 1), unit="CN¥tn", asof=LAST),
        B.kpi("Headroom under the NPC limits", V(((headroom_c or 0) + (headroom_l or 0)) / 1e6, 1),
              unit="CN¥tn", asof=LAST),
        B.kpi("IMF general-government estimate", V(imf.get(LAST)), unit="% of GDP", asof=LAST,
              delta_note="", color="var(--amber)"),
        B.kpi("Official FX reserves", V(fx[-1]["v"] / 1e6, 2) if fx else None, unit="US$tn",
              asof=fx[-1]["t"] if fx else ""),
        B.kpi("Social insurance reserves", V(si_bal[-1] / 1e6, 1) if si_bal else None, unit="CN¥tn",
              asof=si_years[-1] if si_years else ""),
    ]),

    B.section("Debt against its ceiling",
              "China's budget law caps each layer of government debt at a limit the National People's "
              "Congress votes; MOF's budget report states the outturn balance against that limit every "
              "year. Limits run one year ahead of the outturn, which is why the ceiling lines extend "
              "further right than the stocks."),
    B.line("Central treasury bonds: balance against the NPC limit", YRS,
           [B.s("Balance outstanding", cb, "#39a0ed"), B.s("NPC limit", cl, "#94a3b8")],
           unit="CN¥m", width="g2", height=290, x_every=1),
    B.line("Local government debt: balance against the limit", YRS,
           [B.s("General debt balance", lg, "#38c793"), B.s("General debt limit", lgl, "#a3e635"),
            B.s("Special debt balance", ls, "#ef3340"), B.s("Special debt limit", lsl, "#fb923c")],
           unit="CN¥m", width="g2", height=290, x_every=1,
           note="General debt is serviced from the general public budget; special debt is serviced from "
                "the government-fund budget and is tied to a revenue-generating project — it is the "
                "instrument that finances local capital spending (see the Capex tab)."),
    B.bar("The whole explicit stack", YRS,
          [B.s("Central treasury bonds", cb, "#39a0ed"), B.s("Local general debt", lg, "#38c793"),
           B.s("Local special debt", ls, "#ef3340")],
          unit="CN¥m", width="g2", height=290, x_every=1,
          foot="Local general and special balances are printed in the budget report only from 2017; "
               "before that the report states the treasury balance alone."),
    B.line("Debt as a share of GDP, official against the IMF's wider measure", YRS,
           [B.s("Explicit government debt (MOF)", pg_tot, "#39a0ed"),
            B.s("Central treasury bonds only", pg_cb, "#22d3ee"),
            B.s("IMF general government, gross (ESTIMATE)", imf_a, "#f0a832")],
           unit="%", width="g2", height=290, x_every=1,
           note="The amber line is an IMF World Economic Outlook estimate on a much wider perimeter, "
                "labelled as such and never merged into the official series. " + IMF_NOTE + " " + GDP_NOTE),
]

if ISS:
    bl += [B.section("Gross issuance and redemption",
                     "The flow behind the stock, from MOF's debt-balance tables."),
           B.bar("Issued in the year", ISS,
                 [B.s("Central treasury bonds", iss_c, "#39a0ed"),
                  B.s("Local general bonds", iss_lg, "#38c793"),
                  B.s("Local special bonds", iss_ls, "#ef3340")],
                 unit="CN¥m", width="g2", height=270, x_every=1),
           B.line("Treasury bonds: issued against redeemed", ISS,
                  [B.s("Issuance", iss_c, "#39a0ed"), B.s("Redemption of principal", red_c, "#94a3b8")],
                  unit="CN¥m", width="g2", height=270, x_every=1,
                  note="The gap between the two lines is net new borrowing: gross issuance is several "
                       "times the deficit because maturing paper is refinanced.")]

if fx or si_bal:
    bl.append(B.section("What the state holds",
                        "Two published stocks sit on the other side of the ledger. Neither is a "
                        "consolidated asset register: China publishes no government balance sheet."))
if fx:
    bl.append(B.line("Official foreign exchange reserves, year-end", FXY,
                     [B.s("FX reserves", [p["v"] for p in fx], "#38c793")],
                     unit=fx_unit or "US$m", width="g2", area=True, height=270, x_every=1,
                     foot="NBS Statistical Communiqué, year-end 国家外汇储备. Quoted: " + (cq_quote("fx_reserves_100m_usd") or "")))
if si_bal:
    bl.append(B.line("Social insurance funds: accumulated reserves and the annual surplus", si_years,
                     [B.s("Accumulated balance, year-end", si_bal, "#39a0ed"),
                      B.s("Surplus in the year", si_sur, "#f0a832")],
                     unit="CN¥m", width="g2", height=270, x_every=1,
                     note="The social insurance budget is one of the four books on the P&L tab. Its "
                          "accumulated balance is a liability to future pensioners as much as an asset; "
                          "MOF publishes the stock, not an actuarial position."))

rows = [[y, cb[i], cl[i], lg[i], ls[i], lb[i], lbl[i], tot[i], totl[i], pg_tot[i], imf.get(y)]
        for i, y in enumerate(YRS)]
bl += [
    B.section("The full position"),
    B.table("Government debt, CN¥ million, end-year",
            ["Year", "Treasury balance", "Treasury limit", "Local general", "Local special",
             "Local total", "Local limit", "Explicit total", "Total limit", "% of GDP", "IMF gen. govt % GDP"],
            rows, fmt=["s", "int", "int", "int", "int", "int", "int", "int", "int", "d1", "d1"], width="g1",
            foot="Balances and limits as printed in MOF's budget report to the NPC and the annual "
                 "债务余额情况表; converted from 亿元 to CN¥ million. The last column is an IMF estimate on a "
                 "wider perimeter, shown for contrast only. " + GDP_NOTE),

    B.section("What is not on this page"),
    B.html('<div class="card"><h3>Named gaps — debt that exists but is not published as government debt</h3>'
           '<div class="note"><p><b>Local government financing vehicles (城投 / LGFVs).</b> The borrowing '
           'that provinces and cities do through corporate vehicles is not part of 地方政府债务余额 and is not '
           'published as a national total by MOF, the NBS or the PBOC. The State Council has run successive '
           '隐性债务 (hidden debt) resolution programmes — MOF\'s own 2024 report records a CN¥6 trillion '
           'increase in the local debt limit specifically to <i>swap</i> existing hidden debt into '
           'recognised local government bonds, which tells you the stock is large without stating it. '
           'No official figure for the outstanding total exists, so none is shown here.</p>'
           '<p><b>State-owned enterprise liabilities.</b> SASAC and MOF publish aggregate SOE assets and '
           'liabilities in separate statistical releases, but they are not government debt and are not '
           'consolidated into any published public-sector balance sheet. Nothing here estimates them.</p>'
           '<p><b>Policy bank and railway debt.</b> China Development Bank, the Export-Import Bank, the '
           'Agricultural Development Bank and China State Railway Group borrow on their own balance sheets '
           'with implicit sovereign backing. Their liabilities are in their own annual reports, not in the '
           'government debt statistics, and are not added together here.</p>'
           '<p><b>An asset register.</b> China publishes no government balance sheet: no consolidated '
           'schedule of land, infrastructure, equity stakes in SOEs or the sovereign wealth holdings of CIC '
           'and Central Huijin. The two stocks shown above are the only officially published ones that '
           'belong on this page.</p>'
           '<p><b>World Bank central-government debt.</b> Indicator GC.DOD.TOTL.GD.ZS returns the full year '
           'range for China with every value null — confirmed empty by the lane, not a fetch failure. '
           'MOF\'s own 国债余额 is used instead.</p></div></div>'),
]

write_web("balance", extra={"blocks": bl}, coverage={"start": YRS[0], "end": HORIZON},
          sources=sources("cn_debt", "cn_mof", "cn_communique"),
          notes=[
              "Explicit government debt on this tab is MOF's own perimeter: central treasury bonds plus the "
              "provinces' NPC-authorised general and special debt. It excludes local government financing "
              "vehicles, policy banks and state-owned enterprises, which China does not classify as "
              "government debt and does not publish a total for.",
              GDP_NOTE,
              "The IMF general-government line is an estimate on a wider perimeter and is labelled as such "
              "wherever it appears; it is never spliced into the official series. " + IMF_NOTE,
              "Limits run a year ahead of outturns: the newest year on this tab carries an authorised "
              "ceiling with no reported balance yet.",
              "The World Bank carries no central-government-debt series for China (GC.DOD.TOTL.GD.ZS is "
              "confirmed empty), so MOF's own figures are the only source used.",
          ])
ckpt_mark("build_balance", rows=len(YRS))
