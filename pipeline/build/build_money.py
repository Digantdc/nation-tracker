"""MAS & Money tab — the currency, the curve, the banks and the household balance sheet."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

FX = u.all_series("money_fx")
RT = u.all_series("money_rates")
BK = u.all_series("money_banking")
HH = u.all_series("money_household")
GD = u.all_series("money_gdp")
CPF = u.all_series("money_cpf")
CPFR = u.raw_data("money_cpf", {}) or {}
NEER = u.rows("money_neer_policy")
Y0 = 2005


def pick(store, *needles, exclude=()):
    for n in needles:
        nl = n.lower()
        for k, v in store.items():
            kl = k.lower()
            if nl in kl and not any(x.lower() in kl for x in exclude):
                return v
    return None


def mlab(pts, every=1):
    return [str(p["t"]) for p in pts]


# ------------------------------------------------------------------ FX
usd = pick(FX, "monthly_eop / USD")
eur = pick(FX, "monthly_eop / EUR")
gbp = pick(FX, "monthly_eop / GBP")
jpy = pick(FX, "monthly_eop / JPY")
myr = pick(FX, "monthly_eop / MYR")
fx_t = [str(p["t"]) for p in usd]
FX_BASE = "2005-01"          # the base the card's title claims
fx_bases = set()             # what each series was actually rebased on


def idx(pts, base_t=FX_BASE):
    """Rebase an FX series to base_t = 100, returned AS POINTS so it can be projected onto the
    chart's own axis with u.align — the series do not share a start month (USD runs from 1988-01,
    EUR only from 1999-01), so a bare value list lands 11 years early on the USD axis."""
    if not pts:
        return None
    base = next((p["v"] for p in pts if str(p["t"]) == base_t), None)
    fx_bases.add(base_t if base is not None else str(pts[0]["t"]))
    if base is None:
        base = pts[0]["v"]
    if not base:
        return None
    return [{"t": str(p["t"]), "v": p["v"] / base * 100} for p in pts]


FX_LINES = [("USD", usd, "#ef3340"), ("EUR", eur, "#39a0ed"), ("GBP", gbp, "#38c793"),
            ("JPY", jpy, "#f0a832"), ("MYR", myr, "#a78bfa")]
fx_series = [B.s(nm, u.align(idx(pts), fx_t), col) for nm, pts, col in FX_LINES if pts]
fx_on_base = (fx_bases == {FX_BASE})
fx_title = ("SGD per unit of foreign currency, indexed to Jan-2005 = 100" if fx_on_base else
            "SGD per unit of foreign currency, indexed to each series' own first month = 100")
fx_note = ("Below 100 means the Singapore dollar has strengthened against that currency since "
           "January 2005. Each currency is rebased on its own January-2005 rate and then projected "
           "onto the USD monthly axis, so a line only starts where MAS first published that rate."
           if fx_on_base else
           "January 2005 is missing from at least one rate, so each line is rebased on its own first "
           "published month (" + ", ".join(sorted(fx_bases)) + ") — the levels are therefore not "
           "comparable across currencies.")


# ------------------------------------------------------------- rates
TEN = [("1Y T-bill", "1-Year Treasury"), ("2Y", "2-Year Bond"), ("5Y", "5-Year Bond"),
       ("10Y", "10-Year Bond"), ("15Y", "15-Year Bond"), ("20Y", "20-Year Bond")]
curve_now, curve_5y, curve_lbl = [], [], []
y10 = pick(RT, "10-Year Bond")
y2 = pick(RT, "2-Year Bond")
sora = pick(RT, "Compounded Singapore Overnight Rate Average (SORA) - 3 Month") or pick(RT, "Singapore Overnight Rate")
sora_on = pick(RT, "Singapore Overnight Rate Average /")
for lbl, needle in TEN:
    s = pick(RT, needle)
    if s:
        curve_lbl.append(lbl)
        curve_now.append(s[-1]["v"])
        curve_5y.append(s[max(0, len(s) - 61)]["v"])
# The two legs do NOT share a start month (2Y runs from 1988-01, 10Y only from 1998-06), so
# zipping them positionally pairs different months and yields nothing. Join on the month key.
_y2_by_t = {str(p["t"]): p["v"] for p in (y2 or [])}
spread = [{"t": str(p["t"]), "v": p["v"] - _y2_by_t[str(p["t"])]}
          for p in (y10 or []) if str(p["t"]) in _y2_by_t]
SPREAD_BLOCK = [B.line("10-year minus 2-year", [str(p["t"]) for p in spread],
                       [B.s("Slope", [p["v"] for p in spread], "#a78bfa")],
                       unit="pp", width="g2", height=240, area=True,
                       note="Negative readings are an inverted curve. Derived here as the 10-year SGS yield "
                            "minus the 2-year, month by month, on the months both are published "
                            f"({spread[0]['t']} onward) — SingStat publishes no spread series.")] if spread else []
SPREAD_NOTE = (None if spread else
               "The 10-year minus 2-year slope chart is not shown: the two SGS yield series share no common "
               "month in this vintage of the raw data, so the spread cannot be computed without interpolating.")

# ------------------------------------------------------------- money supply
m3 = u.stitch(pick(BK, "money_supply_historical_1991_2021 / M3"), pick(BK, "money_supply_current_2021on / M3"))
m1 = u.stitch(pick(BK, "money_supply_historical_1991_2021 / M1"), pick(BK, "money_supply_current_2021on / M1"))
m2 = u.stitch(pick(BK, "money_supply_historical_1991_2021 / M2"), pick(BK, "money_supply_current_2021on / M2"))
m3_yoy = u.pct_change(m3, 12)

# ------------------------------------------------------------- bank lending
LOANS = [("Building & construction", "Building And Construction - Total"),
         ("Financial & insurance", "Financial And Insurance Activit"),
         ("General commerce", "General Commerce - Total"),
         ("Transport & comms", "Transport, Storage And Communic"),
         ("Manufacturing", "Loans To Businesses - Manufacturing"),
         ("Professional & scientific", "Professional, Scientific"),
         ("Other business", "Loans To Businesses - Others - Total"),
         ("Agriculture & mining", "Agriculture, Mining And Quarryi")]
loan_series, loan_t = [], []
for lbl, needle in LOANS:
    s = pick(BK, "loans_by_industry_2021on / Loans To Businesses - " + needle) or pick(BK, needle)
    if s:
        loan_t = loan_t or [str(p["t"]) for p in s]
        loan_series.append(B.s(lbl, [p["v"] for p in s]))
cons_tot = pick(BK, "Consumer Loans - Total")
biz_tot = pick(BK, "Loans To Businesses - Total")
tot_loans = pick(BK, "loans_by_industry_2021on / Total Loans And Advances")
CONS = [("Housing & bridging", "Consumer Loans - Housing And Bridging"), ("Car loans", "Natural Persons - Car Loans"),
        ("Credit cards", "Natural Persons - Credit Cards"), ("Share financing", "Natural Persons - Share Financing"),
        ("Other personal", "Natural Persons - Others")]
cons_mix = [{"name": l, "value": pick(BK, n)[-1]["v"]} for l, n in CONS if pick(BK, n)]
npl = pick(BK, "Non-Performing Loans To Total Gross L")

# ------------------------------------------------------- household balance sheet
hh_assets = pick(HH, "balance_sheet / Assets")
hh_liab = pick(HH, "balance_sheet / Liabilities", "Total Liabilities")
hh_nw = pick(HH, "Household Net Worth")
hh_prop = pick(HH, "Residential Property Assets")
hh_cpf = pick(HH, "Central Provident Fund")
hh_dep = pick(HH, "Currency & Deposits")
hh_sec = pick(HH, "balance_sheet / Shares & Securities")
hh_ins = pick(HH, "Life Insurance")
hh_mort = pick(HH, "Mortgage Loans", "Housing Loans")
hh_pers = pick(HH, "Personal Loans")
# household debt / GDP, recomputed on ANNUALISED GDP. The lane's own ratio divides by a single
# quarter's GDP, which overstates the ratio roughly fourfold.
_gdp_q = pick(GD, "industry_current_quarterly / GDP At Current Market Prices")
_gq = {str(p["t"]).replace("-", ""): p["v"] for p in (_gdp_q or [])}
_qk = sorted(_gq)
_ttm = {_qk[k]: sum(_gq[_qk[j]] for j in range(k - 3, k + 1)) for k in range(3, len(_qk))}
hh_debt_gdp = [{"t": p["t"], "v": p["v"] / _ttm[str(p["t"]).replace("-", "")] * 100}
               for p in (hh_liab or []) if str(p["t"]).replace("-", "") in _ttm] or None
hh_t = [str(p["t"]) for p in (hh_nw or [])]

ASSET_MIX = [("Residential property", hh_prop), ("CPF", hh_cpf), ("Currency & deposits", hh_dep),
             ("Shares & securities", hh_sec), ("Life insurance", hh_ins)]


def L(s):  return None if not s else s[-1]["v"]
def T(s):  return "" if not s else str(s[-1]["t"])
def bn(x, d=1): return None if x is None else f"{x/1000:,.{d}f}"
def V(x, d=2):  return None if x is None else f"{x:,.{d}f}"


verdict = (
    f"It takes <b>S${L(usd):.3f}</b> to buy one US dollar ({T(usd)}) — the Singapore dollar has "
    f"<b>strengthened {abs((L(usd)/usd[0]['v']-1)*100):.0f}%</b> against the dollar since 2005. "
    f"The 10-year SGS yields <b>{L(y10):.2f}%</b> and 3-month compounded SORA <b>{L(sora):.2f}%</b>, "
    f"a curve slope of <b>{(L(y10)-L(y2)):+.2f}pp</b> over 2 years. "
    f"Bank lending totals <b>S${L(tot_loans)/1000:,.0f}b</b>, of which <b>S${L(cons_mix and pick(BK,'Consumer Loans - Housing And Bridging'))/1000:,.0f}b</b> "
    f"is housing. Households hold <b>S${L(hh_assets)/1000:,.0f}b</b> of assets against "
    f"<b>S${L(hh_liab)/1000:,.0f}b</b> of debt — net worth <b>S${L(hh_nw)/1000:,.0f}b</b>, and "
    f"<b>{L(hh_prop)/L(hh_assets)*100:.0f}%</b> of those assets is residential property, and household debt "
    f"runs at <b>{L(hh_debt_gdp):.0f}% of GDP</b>."
)

bl = [
    B.verdict(f"Money and the currency, {T(usd)}", verdict),
    B.kpis([
        B.kpi("SGD per USD", V(L(usd), 3), asof=T(usd),
              delta=(L(usd)/usd[-13]["v"]-1)*100 if len(usd) > 13 else None, delta_note="YoY", invert=True),
        B.kpi("10-year SGS", V(L(y10)), unit="%", asof=T(y10)),
        B.kpi("SORA 3M compounded", V(L(sora)), unit="%", asof=T(sora)),
        B.kpi("10Y − 2Y slope", V(L(y10) - L(y2)), unit="pp", asof=T(y10)),
        B.kpi("M3 money supply", bn(L(m3), 0), unit="S$b", asof=T(m3),
              delta=L(m3_yoy), delta_note="YoY"),
        B.kpi("Bank loans outstanding", bn(L(tot_loans), 0), unit="S$b", asof=T(tot_loans)),
        B.kpi("Household net worth", bn(L(hh_nw), 0), unit="S$b", asof=T(hh_nw)),
        B.kpi("Household debt / GDP", V(L(hh_debt_gdp), 0), unit="%", asof=T(hh_debt_gdp), invert=True),
    ]),

    B.section("The currency",
              "Singapore runs monetary policy through the exchange rate, not an interest rate: MAS manages the "
              "trade-weighted Singapore dollar inside an undisclosed policy band. These are the bilateral rates that "
              "band produces."),
    B.line(fx_title, fx_t, fx_series,
           unit="index", width="g1", height=300, zero=False, note=fx_note),

    B.section("The curve", "Singapore Government Securities yields and the overnight benchmark."),
    B.line(f"SGS yield curve", curve_lbl,
           [B.s("Today", curve_now, "#ef3340"), B.s("Five years ago", curve_5y, "#5f6b7c")],
           unit="%", width="g2", height=260, zero=False),
    B.line("Benchmark yields and SORA", [str(p["t"]) for p in y10],
           [B.s("10-year SGS", [p["v"] for p in y10], "#39a0ed"),
            B.s("2-year SGS", u.align(y2, [str(p["t"]) for p in y10]), "#38c793"),
            B.s("SORA 3M", u.align(sora, [str(p["t"]) for p in y10]), "#f0a832")],
           unit="%", width="g2", height=260, zero=False),
    *SPREAD_BLOCK,
    B.line("Money supply", [str(p["t"]) for p in m3],
           [B.s("M3", [p["v"] for p in m3], "#39a0ed"), B.s("M2", u.align(m2, [str(p['t']) for p in m3]), "#38c793"),
            B.s("M1", u.align(m1, [str(p['t']) for p in m3]), "#f0a832")],
           unit="S$m", width="g2", height=240,
           note="Two vintages spliced at Jul-2021, where MAS changed the reporting basis."),
]

if loan_series:
    bl += [B.section("Bank lending", "Where the banking system's credit actually goes. "
                     "MAS re-based this table in July 2021, so the series starts there — no earlier vintage is published."),
           B.bar("Business loans by industry", loan_t, loan_series, unit="S$m", width="g2", height=280),
           B.donut("Consumer loans mix", cons_mix, unit="S$m", width="g2",
                   center=f"{L(cons_tot)/1000:,.0f}b", center_sub="consumer loans",
                   note="Housing dominates household borrowing — the transmission channel from rates to the property market.")]
if npl:
    bl.append(B.line("Non-performing loan ratio", [str(p["t"]) for p in npl],
                     [B.s("NPL / gross loans", [p["v"] for p in npl], "#ef3340")], unit="%", width="g2",
                     height=230, note="Financial Soundness Indicators, 2008–2019 — SingStat publishes no later vintage."))

bl += [
    B.section("The household balance sheet",
              "Singapore's households read like a leveraged property fund with a large forced-savings account: "
              "most of the asset side is housing and CPF, most of the liability side is the mortgage against it."),
    B.line("Assets, liabilities and net worth", hh_t,
           [B.s("Assets", [p["v"] for p in hh_assets], "#38c793"),
            B.s("Liabilities", u.align(hh_liab, hh_t), "#ef3340"),
            B.s("Net worth", [p["v"] for p in hh_nw], "#39a0ed")],
           unit="S$m", width="g2", height=280),
    B.donut("Household assets", [{"name": n, "value": L(s)} for n, s in ASSET_MIX if L(s)],
            unit="S$m", width="g2", center=f"{L(hh_assets)/1000:,.0f}b", center_sub=T(hh_assets)),
]
if hh_debt_gdp:
    bl.append(B.line("Household debt as % of GDP", [str(p["t"]) for p in hh_debt_gdp],
                     [B.s("Liabilities / GDP", [p["v"] for p in hh_debt_gdp], "#f0a832")],
                     unit="%", width="g2", height=250, area=True,
                     note="Derived here from two official series: household liabilities ÷ trailing four-quarter "
                          "nominal GDP. SingStat publishes no household-debt-to-GDP series directly."))
if hh_mort:
    bl.append(B.line("Household liabilities by type", [str(p["t"]) for p in hh_mort],
                     [B.s("Mortgage loans", [p["v"] for p in hh_mort], "#ef3340"),
                      B.s("Personal loans", u.align(hh_pers, [str(p["t"]) for p in hh_mort]), "#f0a832")],
                     unit="S$m", width="g2", height=250))

# ------------------------------------------------- MAS monetary policy statements
if NEER:
    import collections as _c
    NEER.sort(key=lambda r: str(r.get("date")))
    stances = _c.Counter(r.get("stance") for r in NEER)
    known = {"tightening": "#ef3340", "easing": "#38c793", "neutral/maintain": "#39a0ed"}
    per_year = _c.defaultdict(_c.Counter)
    for r in NEER:
        per_year[str(r.get("date"))[:4]][r.get("stance")] += 1
    yrs = sorted(per_year)
    TAG = {"tightening": "miss", "easing": "met", "neutral/maintain": "track",
           "unclear": "unk", "extract_failed": "unk"}
    def clean(t):
        t = (t or "").replace("&rsquo;", "\u2019").replace("&amp;", "&").replace("&nbsp;", " ")
        t = " ".join(t.split())
        if t.upper().startswith("MONETARY POLICY"):
            t = t[len("MONETARY POLICY"):].lstrip(" .0123456789")
        return t

    rows_n = [[str(r.get("date")), r.get("title", "").replace("MAS Monetary Policy Statement - ", "")[:44],
               (r.get("stance") or "unknown").replace("/", " / "),
               str(r.get("width_change") or "").replace("_", " "),
               str(r.get("centre_change") or "").replace("_", " "),
               clean(r.get("decision_text"))[:340], r.get("url")]
              for r in reversed(NEER)]

    bl += [
        B.section("MAS monetary policy decisions",
                  "MAS sets policy on the exchange rate, and communicates it as changes to the slope, width and "
                  "centre of the S$NEER band. It has never published the band's level or parameters, so the "
                  "statements themselves are the record. All 64 since 2001 are here, each with the verbatim "
                  "decision paragraph from MAS's own release."),
        B.bar("Policy decisions by year", yrs,
              [B.s(k.replace("/", " / ").title(), [per_year[y].get(k) for y in yrs], known.get(k, "#5f6b7c"))
               for k in ["tightening", "neutral/maintain", "easing", "unclear", "extract_failed"]
               if any(per_year[y].get(k) for y in yrs)],
              unit="statements", width="g2", height=260, x_every=2,
              note=f"{stances.get('tightening', 0)} tightening, {stances.get('easing', 0)} easing, "
                   f"{stances.get('neutral/maintain', 0)} maintain. "
                   f"{stances.get('unclear', 0) + stances.get('extract_failed', 0)} statements resisted automatic "
                   f"classification — their verbatim text is in the table below rather than a guessed label."),
        B.table("Every MAS Monetary Policy Statement since 2001",
                ["Date", "Statement", "Stance", "Band width", "Re-centring", "Decision, in MAS's words", ""],
                rows_n, fmt=["s", "s", "tag", "s", "s", "s", "url"], width="g1",
                foot="Stance, band width and re-centring are read out of MAS's own decision paragraph by keyword, "
                     "not taken from an MAS label. The classifier fails conservatively: statements whose wording "
                     "does not resolve cleanly are marked <i>unclear</i> and left for you to read in the verbatim "
                     "column rather than guessed at. October 2022 is one such case — the text plainly describes a "
                     "tightening, but the phrasing did not match."),
    ]

# ------------------------------------------------------------------- CPF
if CPF:
    cpf_bal = pick(CPF, "household_cpf_balance_proxy_quarterly") or pick(HH, "Central Provident Fund")
    cpf_contrib = pick(CPF, "contributions_withdrawals_annual / Contributions",
                       "contributions_withdrawals_interest_monthly / Contributions")
    cpf_with = pick(CPF, "contributions_withdrawals_annual / Withdrawals",
                    "contributions_withdrawals_interest_monthly / Withdrawals (Ne")
    cpf_int = pick(CPF, "Interest Credit")
    rates = CPFR.get("current_interest_rates_by_account")

    bl.append(B.section("Central Provident Fund",
                        "CPF is simultaneously the retirement system, the mortgage-financing system and the largest "
                        "single liability behind Special SGS. It is why the household balance sheet and the "
                        "government's debt stack are the same story viewed from two ends."))
    if cpf_bal:
        bl.append(B.line("CPF balances held by members", [str(p["t"]) for p in cpf_bal if u.yr(p["t"]) >= Y0],
                         [B.s("Members' balances", [p["v"] for p in cpf_bal if u.yr(p["t"]) >= Y0], "#38c793")],
                         unit="S$m", width="g2", height=260, area=True))
    if cpf_int:
        ci = u.to_annual(cpf_int, "sum", Y0)
        full = u.complete_years(cpf_int, Y0)
        ci = [p for p in ci if int(p["t"]) in full]
        blk = [B.s("Interest credited", [p["v"] for p in ci], "#f0a832")]
        if cpf_contrib:
            ca = [p for p in u.to_annual(cpf_contrib, "sum", Y0) if int(p["t"]) in u.complete_years(cpf_contrib, Y0)]
            blk.append(B.s("Contributions", u.align(ca, [p["t"] for p in ci]), "#39a0ed"))
        if cpf_with:
            wa = [p for p in u.to_annual(cpf_with, "sum", Y0) if int(p["t"]) in u.complete_years(cpf_with, Y0)]
            blk.append(B.s("Withdrawals", u.align(wa, [p["t"] for p in ci]), "#ef3340"))
        bl.append(B.line("CPF flows, per calendar year", [p["t"] for p in ci], blk,
                         unit="S$m", width="g2", height=260,
                         note="Interest credited is the return the state pays on those balances — the cost side of "
                              "the Special SGS it issues against them."))
    if isinstance(rates, list) and rates:
        keys = [k for k in rates[0] if k != "_id"][:5]
        bl.append(B.table("CPF interest rates, current", [k.replace("_", " ").title() for k in keys],
                          [[r.get(k) for k in keys] for r in rates], fmt=["s"] * len(keys), width="g2",
                          note="Point-in-time snapshot from CPF Board; CPF publishes no full rate history series."))

write_web("money", extra={"blocks": bl},
          coverage={"start": str(Y0), "end": T(usd)},
          sources=u.sources("money_fx", "money_rates", "money_banking", "money_household", "money_cpf",
                            "money_neer_policy"),
          notes=["MAS does not publish the S$NEER level or the policy band parameters; the exchange-rate charts here "
                 "are the bilateral rates SingStat publishes, not the trade-weighted index MAS actually targets. "
                 "That withholding is deliberate MAS policy, not a gap in this dataset.",
                 "Household debt / GDP is derived here as household liabilities over trailing four-quarter "
                 "nominal GDP; SingStat publishes no such ratio."]
                + ([SPREAD_NOTE] if SPREAD_NOTE else []))
ckpt_mark("build_money", rows=len(fx_t))
