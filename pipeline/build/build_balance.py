"""Balance Sheet tab — what the Republic owes and what it holds.

The analytic point this tab exists to make: Singapore's gross debt looks enormous
(>150% of GDP) yet almost none of it funds spending. The Constitution bars borrowing to
fund the budget; debt exists to build a bond market and to absorb CPF monies, and only
SINGA infrastructure bonds are spending-related. So the tab always shows the two stacks
side by side rather than a single headline debt number."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

D = u.all_series("fiscal_debt")
G = u.all_series("fiscal_gdp")
R = u.all_series("fiscal_reserves")
Y0 = 2005


def d(code, block="by_instrument_annual"):
    """Series numbers are the stable key in these SingStat tables; row text drifts."""
    pre = code + " "
    for k, v in D.items():
        if k.startswith(block) and k[len(block):].lstrip(" /").startswith(pre):
            return v
    return None


tot = d("1")
YRS = [str(y) for y in range(Y0, max(u.yr(p["t"]) for p in tot) + 1)]
A = lambda s: u.align(s, YRS)
gdp = A(G.get("annual / 1 GDP At Current Market Prices"))

nonspend = A(d("1.1.5"))
spend    = A(d("1.1.6"))
sgs_pub  = A(d("1.1.5.1.1"))
tbill    = A(d("1.1.5.1.2"))
ssb      = A(d("1.1.5.1.3"))
ssgs     = A(d("1.1.5.2.1"))
rmgs     = A(d("1.1.5.2.2"))
singa    = A(d("1.1.6.1.1"))
green    = A(d("1.1.6.1.2"))
extern   = A(d("1.2"))
tot_a    = A(tot)
short    = A(d("1.1", "by_maturity_annual"))
long_    = A(d("1.2", "by_maturity_annual"))

ofr_sgd = R.get("official_foreign_reserves_sgd_m / 1 Official Foreign Reserves")
ofr_usd = R.get("official_foreign_reserves_usd_m / 1 Official Foreign Reserves")
nirc    = R.get("nirc_sgd_m")

pgdp = lambda arr: [None if (a is None or not g) else a / g * 100 for a, g in zip(arr, gdp)]
i = len(YRS) - 1
LAST = YRS[i]
# Unlike the P&L (MOF's own published ratio) and Defence (MINDEF's), every "% of GDP" here is
# computed on this tab, dividing a calendar-year debt stock by SingStat's actual nominal GDP for
# the SAME calendar year. Both series stop at the same year, so no later stock is ever divided by
# an earlier year's GDP; where GDP is missing the cell stays null rather than borrowing a vintage.
GDP_NOTE = ("Ratios here are computed on this tab: end-of-calendar-year debt divided by SingStat's "
            "nominal GDP for that same calendar year"
            + (f" (" + LAST + ": S$" + f"{gdp[i]/1000:,.0f}" + "b)" if gdp[i] else "") +
            ". Years with no published GDP are left blank rather than divided by another year's "
            "figure, so nothing on this tab mixes vintages. The P&L tab's ratios are MOF's own "
            "published percentages against MOF's GDP estimate and the Defence tab's are MINDEF's, "
            "so the same year's \u201c% of GDP\u201d is not identical across the three tabs.")


def BV(x, dp=1): return None if x is None else f"{x/1000:,.{dp}f}"
def V(x, dp=1):  return None if x is None else f"{x:,.{dp}f}"
def sb(x):       return "—" if x is None else f"S${x/1000:,.0f}b"
def pc(x):       return "—" if x is None else f"{x:,.0f}%"


# monthly reserves — thin to year-ends plus the latest point so the chart stays light
def monthly_annual(pts):
    if not pts: return [], []
    by = {}
    for p in pts:
        by[str(p["t"])[:4]] = p["v"]
    ys = [y for y in sorted(by) if int(y) >= Y0]
    return ys, [by[y] for y in ys]


rys, rvals = monthly_annual(ofr_sgd)
_, rusd = monthly_annual(ofr_usd)
ofr_last = ofr_sgd[-1] if ofr_sgd else None
ofr_t = str(ofr_sgd[-1]["t"]) if ofr_sgd else ""

verdict = (
    f"Gross government debt is <b>{sb(tot_a[i])}</b> at end-{LAST}, <b>{pc(pgdp(tot_a)[i])} of GDP</b> — a number that, "
    f"read as a company would read it, is meaningless without the split beneath it. Only <b>{sb(spend[i])}</b> "
    f"(<b>{pc(pgdp(spend)[i])}</b> of GDP) was issued to fund anything: SINGA and green infrastructure bonds. "
    f"The other <b>{sb(nonspend[i])}</b> was issued for non-spending purposes — Special SGS absorbing CPF monies, "
    f"market-development SGS and T-bills, and Reserves Management Government Securities — and is matched by assets. "
    f"Against that, official foreign reserves alone stood at <b>{sb(ofr_last['v'] if ofr_last else None)}</b> "
    f"(US${(ofr_usd[-1]['v']/1000):,.0f}b) in {ofr_t}, and investment returns on the wider reserves contributed "
    f"<b>{sb(nirc[-1]['v'] if nirc else None)}</b> to the {nirc[-1]['t'] if nirc else ''} budget."
)

bl = [
    B.verdict("The balance sheet, decoded", verdict),
    B.kpis([
        B.kpi("Gross government debt", BV(tot_a[i]), unit="S$b", asof=LAST),
        B.kpi("… as % of GDP", V(pgdp(tot_a)[i], 0), unit="%", asof=LAST),
        B.kpi("Issued for spending", BV(spend[i]), unit="S$b", asof=LAST,
              delta=pgdp(spend)[i], delta_unit="% of GDP", delta_note=""),
        B.kpi("Issued for non-spending", BV(nonspend[i]), unit="S$b", asof=LAST),
        B.kpi("Special SGS (CPF)", BV(ssgs[i]), unit="S$b", asof=LAST),
        B.kpi("Official foreign reserves", BV(ofr_last["v"] if ofr_last else None), unit="S$b", asof=ofr_t),
        B.kpi("NIRC to the budget", BV(nirc[-1]["v"] if nirc else None), unit="S$b",
              asof=str(nirc[-1]["t"]) if nirc else ""),
        B.kpi("External debt", BV(extern[i]), unit="S$b", asof=LAST),
    ]),

    B.section("Debt: what it is actually for",
              "The Constitution bars the Government from borrowing to fund expenditure. Debt is issued to absorb CPF "
              "monies (Special SGS), to build a benchmark yield curve (SGS, T-bills, Savings Bonds), to invest "
              "(Reserves Management Government Securities) — and, since 2021, to fund long-lived infrastructure under "
              "the SINGA Act. Only the last of those is spending."),
    B.bar("Debt by purpose", YRS,
          [B.s("Non-spending purposes", nonspend, "#39a0ed"), B.s("Spending purposes (SINGA)", spend, "#ef3340")],
          unit="S$m", width="g2", height=290),
    B.bar("Debt by instrument", YRS,
          [B.s("Special SGS (CPF)", ssgs, "#39a0ed"), B.s("Reserves Mgmt GS", rmgs, "#22d3ee"),
           B.s("SGS market development", sgs_pub, "#a78bfa"), B.s("T-bills & cash mgmt", tbill, "#818cf8"),
           B.s("Savings Bonds", ssb, "#38c793"), B.s("SINGA SGS", singa, "#f0a832"),
           B.s("Green SGS", green, "#4ade80")],
          unit="S$m", width="g2", height=290),
    B.line("Debt as a share of GDP", YRS,
           [B.s("Total debt", pgdp(tot_a), "#39a0ed"), B.s("Issued for spending only", pgdp(spend), "#ef3340")],
           unit="%", width="g2", area=True, height=280,
           note="The gap between these two lines is the whole story of Singapore's public debt. " + GDP_NOTE),
    B.line("Maturity profile", YRS,
           [B.s("1 year or less", short, "#f0a832"), B.s("More than 1 year", long_, "#39a0ed")],
           unit="S$m", width="g2", height=280),

    B.section("Reserves and the return on them",
              "Official foreign reserves are the only part of the national reserves published as a series — GIC's and "
              "Temasek's portfolios are not disclosed as an official statistical series, so no figure for them is shown here."),
    B.line("Official foreign reserves, year-end", rys,
           [B.s("S$ million", rvals, "#38c793")], unit="S$m", width="g2", area=True, height=280),
    B.line("Net Investment Returns Contribution to the budget",
           [str(p["t"]) for p in nirc if u.yr(p["t"]) >= Y0],
           [B.s("NIRC", [p["v"] for p in nirc if u.yr(p["t"]) >= Y0], "#a78bfa")],
           unit="S$m", width="g2", area=True, height=280,
           note="Up to 50% of the expected long-term real return on the net assets managed by GIC, MAS and Temasek."),

    B.section("The full position"),
    B.table("Government debt outstanding, S$ million, end-year", ["Instrument"] + YRS,
            [["Total government debt"] + [None if v is None else round(v) for v in tot_a],
             ["  Issued for non-spending purposes"] + [None if v is None else round(v) for v in nonspend],
             ["    Special SGS (CPF)"] + [None if v is None else round(v) for v in ssgs],
             ["    Reserves Management GS"] + [None if v is None else round(v) for v in rmgs],
             ["    SGS (market development)"] + [None if v is None else round(v) for v in sgs_pub],
             ["    T-bills and cash management bills"] + [None if v is None else round(v) for v in tbill],
             ["    Singapore Savings Bonds"] + [None if v is None else round(v) for v in ssb],
             ["  Issued for spending purposes"] + [None if v is None else round(v) for v in spend],
             ["    SINGA SGS (infrastructure)"] + [None if v is None else round(v) for v in singa],
             ["    Green SGS (infrastructure)"] + [None if v is None else round(v) for v in green],
             ["Memo: total debt % of GDP"] + [None if v is None else round(v, 1) for v in pgdp(tot_a)],
             ["Memo: nominal GDP"] + [None if v is None else round(v) for v in gdp]],
            fmt=["s"] + ["int"] * len(YRS), width="g1"),
]

write_web("balance", extra={"blocks": bl}, coverage={"start": YRS[0], "end": YRS[-1]},
          sources=u.sources("fiscal_debt", "fiscal_reserves", "fiscal_gdp"),
          notes=["Debt figures are as at end of calendar year, not financial year — that is how MOF publishes them.",
                 GDP_NOTE,
                 "GIC and Temasek portfolio values are not published as an official statistical series and are "
                 "therefore not shown; the NIRC line is the only officially published measure of what the reserves earn."])
ckpt_mark("build_balance", rows=len(YRS))
