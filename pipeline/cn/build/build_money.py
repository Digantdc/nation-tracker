"""PBOC & Money tab (China) — the currency, the policy rates, the money stock, the credit machine and
the external position. Primary sources: the People's Bank of China's own monthly statistical tables
(cn_money), the State Administration of Foreign Exchange's balance of payments, international
investment position and external debt (cn_external), and the NBS annual Statistical Communiqué
(cn_communique) for the year-end headline figures the two agencies' monthly tables roll up into."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import (wb, years, last, sources, notes, raw_data, yi_to_m,
                          cq_series, cq_raw, cq_quote)
from common import write_web, ckpt_mark
import blocks as B

def align(pts, labels):
    """Project a series onto a chart axis on the FULL period key. cn_build_lib.align truncates the
    key to four characters, which is right for annual tabs and wrong here: this tab's axes are
    monthly ("2026-08") and, for the rate fixings, daily ("2026-08-20"), and a year-truncated join
    silently returns an all-empty line."""
    m = {str(p["t"]): p["v"] for p in pts}
    return [m.get(l) for l in labels]


MON = raw_data("cn_money", {}) or {}
EXT = raw_data("cn_external", {}) or {}
missing = []                       # every series asked for and not found, reported in meta.notes


def ser(store, key, *, scale=1.0, label=None):
    """A PBOC/SAFE series -> [{t, v}] with the unit scaled. Records a miss rather than inventing one."""
    s = store.get(key)
    if not s or not s.get("points"):
        missing.append(label or key)
        return []
    return [{"t": str(p["t"]), "v": None if p["v"] is None else p["v"] * scale}
            for p in s["points"] if p.get("v") is not None]


YI_M = 100.0        # 亿元 -> CN¥m   /   亿美元 -> US$m
WANYI_M = 1e6       # 万亿元 -> CN¥m
T = lambda s: str(s[-1]["t"]) if s else "—"
L = lambda s: s[-1]["v"] if s else None


def yoy(pts, lag=12):
    m = {p["t"]: p["v"] for p in pts}
    ks = [p["t"] for p in pts]
    out = []
    for i, k in enumerate(ks):
        if i < lag:
            continue
        b = m[ks[i - lag]]
        if b:
            out.append({"t": k, "v": (m[k] / b - 1) * 100})
    return out


def dec(pts):
    """Monthly -> year-end (December) points, keyed by year."""
    return [{"t": p["t"][:4], "v": p["v"]} for p in pts if str(p["t"])[5:7] == "12"]


# ------------------------------------------------------------------ the currency
usd_eop = ser(MON, "fx_rate / 一美元折合人民币（期末数）", label="PBOC USD/CNY end-of-period")
usd_avg = ser(MON, "fx_rate / 一美元折合人民币（平均数）", label="PBOC USD/CNY period average")
sdr_eop = ser(MON, "fx_rate / 一特别提款权单位折合人民币元（期末数）", label="PBOC SDR/CNY end-of-period")
FXT = [p["t"] for p in usd_eop]

# reserves: SAFE's official reserve assets table (monthly, US$), gold inside it
res_tot = ser(EXT, "reserves / 亿美元 / 合计", scale=YI_M, label="SAFE official reserve assets, total")
res_fx = ser(EXT, "reserves / 亿美元 / 1. 外汇储备", scale=YI_M, label="SAFE foreign exchange reserves")
res_gold = ser(EXT, "reserves / 亿美元 / 4. 黄金", scale=YI_M, label="SAFE gold reserves")
cq_res, cq_res_u = cq_series("fx_reserves_100m_usd")

# ------------------------------------------------------------------ policy rates
lpr1 = ser(MON, "lpr_1y", label="Loan Prime Rate, 1-year")
lpr5 = ser(MON, "lpr_5y_plus", label="Loan Prime Rate, over 5 years")
bl_1_3 = ser(MON, "benchmark_lending / 一至三年（含三年）", label="Benchmark lending rate, 1–3 years")
bl_5p = ser(MON, "benchmark_lending / 五年以上", label="Benchmark lending rate, over 5 years")
bd_1y = ser(MON, "benchmark_deposit / 定期存款 一年", label="Benchmark deposit rate, 1-year")
bd_dem = ser(MON, "benchmark_deposit / 活期存款", label="Benchmark deposit rate, demand")

# ------------------------------------------------------------------ money supply
m2 = ser(MON, "money_supply / 货币和准货币（M2）", scale=YI_M, label="M2")
m1 = ser(MON, "money_supply / 货币（M1）", scale=YI_M, label="M1")
m0 = ser(MON, "money_supply / 流通中货币（M0）", scale=YI_M, label="M0")
m2_g, m1_g = yoy(m2), yoy(m1)
MT = [p["t"] for p in m2]

# ------------------------------------------------------------------ credit
loans = ser(MON, "credit_rmb / 各项贷款", scale=YI_M, label="RMB loans outstanding")
deps = ser(MON, "credit_rmb / 各项存款", scale=YI_M, label="RMB deposits outstanding")
hh_loans = ser(MON, "credit_rmb / 住户贷款", scale=YI_M, label="Household RMB loans")
hh_deps = ser(MON, "credit_rmb / 住户存款", scale=YI_M, label="Household RMB deposits")
corp_loans = ser(MON, "credit_rmb / 非金融企业及机关团体贷款", scale=YI_M, label="Corporate RMB loans")
# CAUTION, verified by arithmetic against this vintage of the raw file: PBOC's credit table repeats
# the same row label at several levels of its hierarchy, and the fetcher kept each label at its FIRST
# occurrence. At 2026-08, 短期贷款 (193,498) + 中长期贷款 (628,938) = 822,436 = 住户贷款 exactly, and
# 消费贷款 (86,114) + 经营贷款 (107,384) = 193,498 = 短期贷款 exactly. So the landed 短期/中长期 rows are
# the HOUSEHOLD split, not the system total, and 消费/经营 are the household SHORT-TERM split. They are
# labelled that way here rather than plotted under the system-level names the keys carry.
hh_short = ser(MON, "credit_rmb / 短期贷款", scale=YI_M, label="Household short-term loans")
hh_mlt = ser(MON, "credit_rmb / 中长期贷款", scale=YI_M, label="Household medium and long-term loans")
sf_stock = ser(MON, "sf_stock / 社会融资规模存量 [存量]", scale=WANYI_M, label="Aggregate financing, stock")
sf_flow = ser(MON, "sf_flow / 社会融资规模增量", scale=YI_M, label="Aggregate financing, monthly flow")
SF_PARTS = [("RMB loans", "人民币贷款", "#ef3340"), ("Government bonds", "政府债券", "#39a0ed"),
            ("Corporate bonds", "企业债券", "#38c793"), ("Undiscounted acceptances", "未贴现银行承兑汇票", "#f0a832"),
            ("Trust loans", "信托贷款", "#a78bfa"), ("Entrusted loans", "委托贷款", "#22d3ee"),
            ("Domestic equity issuance", "非金融企业境内股票融资", "#f472b6"),
            ("FX loans (RMB equivalent)", "外币贷款（折合人民币）", "#94a3b8")]

# GDP, for the ratios. NY.GDP.MKTP.CN is current-yuan nominal GDP; the communiqué's own gdp_100m is
# the primary release and is used where it exists, the World Bank republication before that.
gdp_m = {str(p["t"]): p["v"] / 1e6 for p in wb("NY.GDP.MKTP.CN")}          # yuan -> CN¥m
cq_gdp, _ = cq_series("gdp_100m")
for p in cq_gdp:
    gdp_m[p["t"]] = p["v"]


def over_gdp(pts):
    """Year-end stock as a percentage of that calendar year's nominal GDP (derived)."""
    return [{"t": p["t"], "v": p["v"] / gdp_m[p["t"]] * 100} for p in dec(pts) if gdp_m.get(p["t"])]


loans_gdp, sf_gdp, m2_gdp = over_gdp(loans), over_gdp(sf_stock), over_gdp(m2)

# ------------------------------------------------------------------ the external position
BP = "bop / 年度BOP（美元） / BPM6 / "
ca = ser(EXT, BP + "1. 经常账户", scale=YI_M, label="SAFE current account (BPM6, US$)")
goods = ser(EXT, BP + "1.A.a 货物", scale=YI_M, label="SAFE goods balance")
svcs = ser(EXT, BP + "1.A.b 服务", scale=YI_M, label="SAFE services balance")
prim = ser(EXT, BP + "1.B 初次收入", scale=YI_M, label="SAFE primary income balance")
sec = ser(EXT, BP + "1.C 二次收入", scale=YI_M, label="SAFE secondary income balance")
fdi_net = ser(EXT, BP + "2.2.1.1 直接投资", scale=YI_M, label="SAFE direct investment, net")
fdi_in = ser(EXT, BP + "2.2.1.1.2负债", scale=YI_M, label="SAFE inward direct investment")
fdi_out_raw = ser(EXT, BP + "2.2.1.1.1 资产", scale=YI_M, label="SAFE outward direct investment")
# SAFE's BPM6 financial account is published on the net-lending convention: a net ACQUISITION of
# foreign assets carries a minus sign. The sign is reversed here (derived, labelled) so the two
# directions of direct investment read on one axis.
fdi_out = [{"t": p["t"], "v": -p["v"]} for p in fdi_out_raw]
port = ser(EXT, BP + "2.2.1.2证券投资", scale=YI_M, label="SAFE portfolio investment, net")
neo = ser(EXT, BP + "3.净误差与遗漏", scale=YI_M, label="SAFE net errors and omissions")

IP = "iip / 年度IIP(美元) / "
iip_net = ser(EXT, IP + "净头寸", scale=YI_M, label="SAFE IIP net position")
iip_ast = ser(EXT, IP + "净头寸 > 资产", scale=YI_M, label="SAFE IIP assets")
# SAFE publishes the net position and the asset side; the liability side is their difference (derived).
_net = {p["t"]: p["v"] for p in iip_net}
iip_lia = [{"t": p["t"], "v": p["v"] - _net[p["t"]]} for p in iip_ast if p["t"] in _net]
iip_res = ser(EXT, IP + "5 储备资产", scale=YI_M, label="SAFE IIP reserve assets")

xdebt = ser(EXT, "extdebt / 外债总额头寸", scale=YI_M, label="SAFE external debt, total position")

# ------------------------------------------------------------------ verdict
fmt_t = lambda x, d=1: "—" if x is None else f"{x/1e6:,.{d}f}"          # CN¥m / US$m -> trillions
fmt_b = lambda x, d=0: "—" if x is None else f"{x/1e3:,.{d}f}"          # -> billions

verdict = (
    f"One US dollar buys <b>CN¥{L(usd_eop):.4f}</b> ({T(usd_eop)}), and the state holds "
    f"<b>US${fmt_t(L(res_tot), 2)} trillion</b> of official reserve assets ({T(res_tot)}) — the largest "
    f"reserve stock in the world and the visible counterpart of thirty years of current-account surpluses. "
    f"Policy is set through the Loan Prime Rate rather than a deposit benchmark: <b>{L(lpr1):.2f}%</b> at one "
    f"year and <b>{L(lpr5):.2f}%</b> over five, the mortgage reference ({T(lpr1)}). "
    f"M2 is <b>CN¥{fmt_t(L(m2), 1)} trillion</b>, growing <b>{L(m2_g):+.1f}%</b> a year, and RMB bank loans "
    f"<b>CN¥{fmt_t(L(loans), 1)} trillion</b> — <b>{L(loans_gdp):.0f}% of GDP</b>, derived here against nominal "
    f"GDP. Aggregate financing to the real economy, the PBOC's own wider credit measure, stands at "
    f"<b>CN¥{fmt_t(L(sf_stock), 1)} trillion</b> ({L(sf_gdp):.0f}% of GDP, derived). Outside, the current "
    f"account ran a surplus of <b>US${fmt_b(L(ca))} billion</b> in {T(ca)} on a goods surplus of "
    f"<b>US${fmt_b(L(goods))} billion</b> against a services deficit of <b>US${fmt_b(abs(L(svcs)))} billion</b>; "
    f"the net international investment position is <b>US${fmt_t(L(iip_net), 2)} trillion</b> and gross external "
    f"debt <b>US${fmt_t(L(xdebt), 2)} trillion</b> ({T(xdebt)})."
    if usd_eop and m2 and ca else
    "The PBOC and SAFE series are not on disk — run the cn_money and cn_external fetchers.")

bl = [
    B.verdict(f"Money, credit and the external account, {T(m2)}", verdict),
    B.kpis([k for k in [
        B.kpi("Yuan per US dollar", f"{L(usd_eop):.4f}" if usd_eop else None, unit="CN¥", asof=T(usd_eop),
              delta=(L(usd_eop) / usd_eop[-13]["v"] - 1) * 100 if len(usd_eop) > 13 else None,
              delta_note="YoY", invert=True, delta_dp=1),
        B.kpi("Official reserve assets", fmt_t(L(res_tot), 2) if res_tot else None, unit="US$tn", asof=T(res_tot)),
        B.kpi("LPR, 1 year", f"{L(lpr1):.2f}" if lpr1 else None, unit="%", asof=T(lpr1)),
        B.kpi("LPR, over 5 years", f"{L(lpr5):.2f}" if lpr5 else None, unit="%", asof=T(lpr5)),
        B.kpi("M2", fmt_t(L(m2), 1) if m2 else None, unit="CN¥tn", asof=T(m2), delta=L(m2_g), delta_note="YoY"),
        B.kpi("RMB loans outstanding", fmt_t(L(loans), 1) if loans else None, unit="CN¥tn", asof=T(loans)),
        B.kpi("Loans / GDP", f"{L(loans_gdp):.0f}" if loans_gdp else None, unit="%", asof=T(loans_gdp)),
        B.kpi("Aggregate financing, stock", fmt_t(L(sf_stock), 1) if sf_stock else None, unit="CN¥tn", asof=T(sf_stock)),
        B.kpi("Current account", fmt_b(L(ca)) if ca else None, unit="US$b", asof=T(ca)),
        B.kpi("Net international investment position", fmt_t(L(iip_net), 2) if iip_net else None,
              unit="US$tn", asof=T(iip_net)),
        B.kpi("Gross external debt", fmt_t(L(xdebt), 2) if xdebt else None, unit="US$tn", asof=T(xdebt), invert=True),
    ] if k["value"] is not None]),
]

# ------------------------------------------------------------------ the currency
if usd_eop:
    bl += [
        B.section("The currency",
                  "The renminbi is not floated: the PBOC sets a daily central parity and the market may trade a "
                  "band around it. These are the PBOC's own published monthly rates — the central-parity history "
                  "itself is behind a JavaScript query widget on SAFE's site and is not machine-readable from here."),
        B.line("Yuan per US dollar", FXT,
               [B.s("End of period", [p["v"] for p in usd_eop], "#ef3340"),
                B.s("Period average", align(usd_avg, FXT), "#94a3b8")],
               unit="CN¥ per US$", width="g2", height=280, zero=False, x_every=24,
               note="A falling line is a stronger yuan. The step down in 2005 is the end of the hard dollar peg; "
                    "the step in August 2015 is the central-parity reform."),
        B.line("Yuan per SDR", FXT, [B.s("End of period", align(sdr_eop, FXT), "#a78bfa")],
               unit="CN¥ per SDR", width="g2", height=240, zero=False, x_every=24,
               note="The SDR basket has included the renminbi since October 2016."),
    ]
if res_tot:
    RT = [p["t"] for p in res_tot]
    bl.append(B.line("Official reserve assets", RT,
                     [B.s("Total", [p["v"] for p in res_tot], "#ef3340"),
                      B.s("Foreign exchange", align(res_fx, RT), "#39a0ed"),
                      B.s("Gold", align(res_gold, RT), "#f0a832")],
                     unit="US$m", width="g2", height=260, x_every=12,
                     note="SAFE's official reserve assets template. The gold line is the market value of the "
                          "holding, not a tonnage. PBOC's own reserve row in the monthly FX table stops in 2001, "
                          "so this SAFE table is the series used."))
if cq_res:
    bl.append(B.bar("Year-end foreign exchange reserves, as the NBS communiqué published them",
                    [p["t"] for p in cq_res], [B.s("Reserves", [p["v"] for p in cq_res], "#39a0ed")],
                    unit=cq_res_u or "US$m", width="g2", height=240, stacked=False, x_every=1,
                    foot=cq_quote("fx_reserves_100m_usd")))

# ------------------------------------------------------------------ policy rates
if lpr1:
    LT = [p["t"] for p in lpr1]
    chg = [(p, q) for p, q in zip(lpr1, lpr1[1:]) if q["v"] != p["v"]]
    reg = ((MON.get("_registers") or {}).get("lpr_announcements")) or []
    reg_by_date = {str(r.get("date")): r for r in reg}
    rows = []
    prev1 = prev5 = None
    l5 = {p["t"]: p["v"] for p in lpr5}
    for p in lpr1:
        d1 = None if prev1 is None else (p["v"] - prev1) * 100
        v5 = l5.get(p["t"])
        d5 = None if (prev5 is None or v5 is None) else (v5 - prev5) * 100
        if prev1 is not None and not d1 and not d5:
            prev1, prev5 = p["v"], (v5 if v5 is not None else prev5)
            continue
        r = reg_by_date.get(p["t"]) or {}
        rows.append([p["t"], p["v"], d1, v5, d5, r.get("url")])
        prev1, prev5 = p["v"], (v5 if v5 is not None else prev5)
    bl += [
        B.section("Policy rates",
                  "China moved its policy transmission from an administered deposit-and-lending schedule to the "
                  "Loan Prime Rate in August 2019. Banks quote the LPR monthly off the PBOC's medium-term lending "
                  "facility rate; the over-five-year tenor is the reference every mortgage is priced against."),
        B.line("Loan Prime Rate", LT,
               [B.s("1 year", [p["v"] for p in lpr1], "#ef3340"),
                B.s("Over 5 years", align(lpr5, LT), "#39a0ed")],
               unit="%", width="g2", height=260, zero=False, x_every=6,
               note=f"Monthly fixings, {LT[0]} to {LT[-1]}. The rate has been cut in {len(rows)-1} of "
                    f"{len(lpr1)} fixings and never raised."),
        B.table("Every LPR fixing that moved the rate",
                ["Fixing date", "1-year %", "Change bp", "Over 5 years %", "Change bp", ""],
                list(reversed(rows)), fmt=["s", "d2", "d1", "d2", "d1", "url"], width="g2",
                foot="Changes are derived from consecutive published fixings; the link is the PBOC's own "
                     "announcement for that date. Fixings that repeated the previous month are not listed."),
    ]
if bl_1_3 or bd_1y:
    BT = sorted({p["t"] for p in bl_1_3 + bl_5p + bd_1y + bd_dem})
    bl.append(B.line("The old benchmark schedule, by effective date", BT,
                     [B.s("Lending, 1–3 years", align(bl_1_3, BT), "#ef3340"),
                      B.s("Lending, over 5 years", align(bl_5p, BT), "#f0a832"),
                      B.s("Deposit, 1 year", align(bd_1y, BT), "#39a0ed"),
                      B.s("Deposit, demand", align(bd_dem, BT), "#94a3b8")],
                     unit="%", width="g2", height=270, zero=False, x_every=4,
                     note="These are step series keyed to the day each change took effect, not monthly readings. "
                          "The last move was 24 October 2015: the benchmark schedule still exists in law but has "
                          "not been touched since, which is what 'the LPR replaced it' means in practice."))

# ------------------------------------------------------------------ money supply
if m2:
    bl += [
        B.section("The money stock",
                  "PBOC's monthly money-supply table. M0 is cash in circulation, M1 adds corporate demand "
                  "deposits, M2 adds time and household savings deposits — the aggregate the PBOC and the "
                  "communiqué both headline."),
        B.line("Money supply", MT,
               [B.s("M2", [p["v"] for p in m2], "#ef3340"), B.s("M1", align(m1, MT), "#39a0ed"),
                B.s("M0", align(m0, MT), "#f0a832")],
               unit="CN¥m", width="g2", height=280, x_every=24),
        B.line("Money growth", [p["t"] for p in m2_g],
               [B.s("M2, YoY", [p["v"] for p in m2_g], "#ef3340"),
                B.s("M1, YoY", align(m1_g, [p["t"] for p in m2_g]), "#39a0ed")],
               unit="%", width="g2", height=260, zero=True, x_every=24,
               note="Derived here as the twelve-month change in the published stock. M1's definition was widened "
                    "in January 2025 to include personal demand deposits and certain payment balances, which is "
                    "why the M1 line breaks at that point — the PBOC did not restate the earlier months."),
    ]
    if m2_gdp:
        bl.append(B.line("Money and credit as a share of GDP", [p["t"] for p in m2_gdp],
                         [B.s("M2", [p["v"] for p in m2_gdp], "#ef3340"),
                          B.s("RMB loans", align(loans_gdp, [p["t"] for p in m2_gdp]), "#39a0ed"),
                          B.s("Aggregate financing, stock", align(sf_gdp, [p["t"] for p in m2_gdp]), "#38c793")],
                         unit="%", width="g2", height=260, x_every=2,
                         note="Derived: the December stock over that calendar year's nominal GDP. GDP is the NBS "
                              "communiqué figure where one is published and the World Bank's republication of the "
                              "NBS national accounts before that. Neither the PBOC nor the NBS publishes these "
                              "ratios directly."))

# ------------------------------------------------------------------ credit
if loans:
    LTT = [p["t"] for p in loans]
    bl += [
        B.section("Credit",
                  "Bank lending is the transmission channel: China's monetary policy works through the quantity "
                  "of credit the banking system extends far more than through the price of it. The PBOC's own "
                  "wider measure, 社会融资规模 (aggregate financing to the real economy), adds the bond market, "
                  "shadow-bank channels and equity issuance to bank loans."),
        B.line("RMB loans and deposits outstanding", LTT,
               [B.s("Loans", [p["v"] for p in loans], "#ef3340"),
                B.s("Deposits", align(deps, LTT), "#39a0ed")],
               unit="CN¥m", width="g2", height=270, x_every=24),
    ]
    if hh_loans:
        HT = [p["t"] for p in hh_loans]
        bl.append(B.line("Who is borrowing", HT,
                         [B.s("Households, total", [p["v"] for p in hh_loans], "#ef3340"),
                          B.s("Households: medium and long-term (mostly mortgages)", align(hh_mlt, HT), "#f0a832"),
                          B.s("Households: short-term", align(hh_short, HT), "#a78bfa"),
                          B.s("Non-financial corporates and public bodies", align(corp_loans, HT), "#39a0ed")],
                         unit="CN¥m", width="g2", height=270, x_every=12,
                         note="The household split is labelled from the table's arithmetic, not from its row "
                              "names: PBOC repeats the same label at several levels and the raw file keeps each "
                              "at its first occurrence, so 短期贷款 and 中长期贷款 as landed are the household rows "
                              "(they sum exactly to household loans in every month), not the system totals. The "
                              "corporate line stops at December 2019, where PBOC's table stopped printing that "
                              f"row; it is left to end rather than extrapolated. Household loans run to {T(hh_loans)}."))
if sf_stock:
    ST = [p["t"] for p in sf_stock]
    sf_rmb = ser(MON, "sf_stock / 其中:人民币贷款 [存量]", scale=WANYI_M, label="AFRE stock: RMB loans")
    bl.append(B.line("Aggregate financing to the real economy, stock", ST,
                     [B.s("Total", [p["v"] for p in sf_stock], "#ef3340"),
                      B.s("of which RMB loans", align(sf_rmb, ST), "#39a0ed")],
                     unit="CN¥m", width="g2", height=260, x_every=12,
                     note="PBOC's own wider credit aggregate: bank loans plus bonds, trust and entrusted loans, "
                          "bankers' acceptances and equity issuance."))
if sf_flow:
    yrs = sorted({p["t"][:4] for p in sf_flow})
    yrs = [y for y in yrs if sum(1 for p in sf_flow if p["t"][:4] == y) == 12]
    parts = []
    for lab, zh, col in SF_PARTS:
        s = (MON.get(f"sf_flow / {zh}") or {}).get("points") or []
        if not s:
            continue
        by = {}
        for p in s:
            if p.get("v") is not None:
                by[str(p["t"])[:4]] = by.get(str(p["t"])[:4], 0.0) + p["v"] * YI_M
        parts.append(B.s(lab, [by.get(y) for y in yrs], col))
    if parts and yrs:
        bl.append(B.bar("Aggregate financing, new flow by instrument", yrs, parts,
                        unit="CN¥m", width="g2", height=290, x_every=1,
                        note="Calendar-year sums of the PBOC's monthly flow table (derived by adding the twelve "
                             "published months; incomplete years are dropped). Negative bars are net repayment — "
                             "the shadow-credit channels have been shrinking while government bonds grew."))

# ------------------------------------------------------------------ external
if ca:
    CT = [p["t"] for p in ca if int(p["t"]) >= 1997]
    bl += [
        B.section("The external position",
                  "SAFE's balance of payments on the IMF's sixth-edition standard (BPM6). SAFE also publishes a "
                  "BPM5 series for 1982–2014; the two are not spliced here because they are not the same "
                  "measurement, and the overlap years do not agree."),
        B.line("Current account and its parts", CT,
               [B.s("Current account", align(ca, CT), "#ef3340"), B.s("Goods", align(goods, CT), "#38c793"),
                B.s("Services", align(svcs, CT), "#f0a832"), B.s("Primary income", align(prim, CT), "#39a0ed"),
                B.s("Secondary income", align(sec, CT), "#94a3b8")],
               unit="US$m", width="g2", height=290, x_every=2,
               note="A goods surplus large enough to carry a persistent services deficit — outbound tourism and "
                    "travel are the bulk of it — and an investment-income deficit."),
    ]
if fdi_in:
    FT = [p["t"] for p in fdi_in if int(p["t"]) >= 1997]
    bl.append(B.line("Direct investment", FT,
                     [B.s("Inward (net incurrence of liabilities)", align(fdi_in, FT), "#38c793"),
                      B.s("Outward (net acquisition of assets, derived sign)", align(fdi_out, FT), "#ef3340"),
                      B.s("Net, as published", align(fdi_net, FT), "#94a3b8")],
                     unit="US$m", width="g2", height=270, x_every=2,
                     note="SAFE publishes the financial account on the net-lending convention, where a net "
                          "acquisition of foreign assets carries a minus sign; the outward line's sign is reversed "
                          "here (derived) so both directions read on one axis. Inward direct investment collapsed "
                          "after 2021 while outward held up — the net line crossed below zero in 2022."))
if iip_net:
    IT = [p["t"] for p in iip_net]
    bl.append(B.line("International investment position", IT,
                     [B.s("Assets", align(iip_ast, IT), "#38c793"),
                      B.s("Liabilities (derived)", align(iip_lia, IT), "#ef3340"),
                      B.s("Net position", [p["v"] for p in iip_net], "#39a0ed"),
                      B.s("of which reserve assets", align(iip_res, IT), "#f0a832")],
                     unit="US$m", width="g2", height=280, x_every=2,
                     note="SAFE publishes the net position and the asset side; the liability side is their "
                          "difference, derived here. Reserves are a large share of the asset side — China is a "
                          "net creditor mainly through the central bank, not through private portfolios."))
if xdebt:
    XT = [p["t"] for p in xdebt]
    bl.append(B.line("Gross external debt", XT,
                     [B.s("Total position", [p["v"] for p in xdebt], "#ef3340")],
                     unit="US$m", width="g2", height=250, x_every=4,
                     note="SAFE's external-debt position, quarterly since December 2014, on the IMF's external "
                          "debt statistics template. Against reserves of roughly "
                          f"US${fmt_t(L(res_tot), 1)} trillion it is a small exposure."))

# ------------------------------------------------------------------ what PBOC published as policy
REG = MON.get("_registers") or {}
rrr = REG.get("rrr_announcements") or []
vint = REG.get("benchmark_rate_vintages") or []
if rrr or vint:
    bl.append(B.section("Monetary policy, as the PBOC published it",
                        "The reserve requirement ratio is the third policy lever and the PBOC does not publish it "
                        "as a series: its 存款准备金 channel carries announcements and press Q&As, not a table. The "
                        "register below is what that channel actually contains, so the gap is visible rather than "
                        "filled with a guess."))
if rrr:
    bl.append(B.table("Reserve requirement announcements on the PBOC's policy channel",
                      ["Announcement", ""], [[r.get("title"), r.get("url")] for r in rrr],
                      fmt=["s", "url"], width="g1",
                      foot=f"{len(rrr)} announcements found. No machine-readable RRR level series is published; "
                           f"none is estimated here."))
if vint:
    bl.append(B.table("Benchmark rate vintages published by the PBOC",
                      ["Vintage", ""], [[r.get("title"), r.get("url")] for r in vint],
                      fmt=["s", "url"], width="g1",
                      foot="Each vintage is one revision of the administered deposit or lending schedule; the "
                           "series plotted above is built from them."))

CHK = MON.get("_checks") or []
cov_end = max([T(m2), T(usd_eop), T(loans)], default=T(m2))
write_web("money", extra={"blocks": bl},
          coverage={"start": "2000", "end": cov_end},
          sources=sources("cn_money", "cn_external", "cn_communique", "cn_macro"),
          notes=[
              "Primary sources: the People's Bank of China's monthly statistical tables and the State "
              "Administration of Foreign Exchange's balance of payments, international investment position, "
              "external debt and reserve-asset templates, both fetched from the publishers themselves.",
              "Every money figure on this tab is converted to CN¥ million (or US$ million) from the unit the "
              "publisher printed — PBOC tables are in 亿元 (100 million yuan), the social-financing stock table "
              "in 万亿元 (trillion yuan), SAFE's tables in 亿美元 (100 million US dollars).",
              "Loans, M2 and aggregate financing as a share of GDP are DERIVED here: the December stock over that "
              "calendar year's nominal GDP. Neither the PBOC nor the NBS publishes those ratios.",
              "The IIP liability line and the outward direct-investment sign are derived and labelled on the "
              "charts; nothing else on this tab is recomputed from a published figure.",
              "<b>Raw-data caution, found here and verified by arithmetic:</b> PBOC's RMB credit table repeats "
              "the same row label at several levels of its hierarchy and the landed file keeps each label at its "
              "first occurrence. At 2026-08, 短期贷款 (CN¥19.35tn) + 中长期贷款 (CN¥62.89tn) = CN¥82.24tn = 住户贷款 "
              "exactly, and 消费贷款 (CN¥8.61tn) + 经营贷款 (CN¥10.74tn) = CN¥19.35tn = 短期贷款 exactly. Those four "
              "rows are therefore the HOUSEHOLD split, not the system-wide one their keys suggest, and the "
              "'Who is borrowing' chart labels them accordingly. Any later use of those keys should do the same.",
              "The renminbi central-parity history is NOT on this tab: SAFE's 人民币汇率中间价 page is a JavaScript "
              "query widget with no fetchable file, so the PBOC's published monthly end-of-period and average "
              "rates are used instead.",
              "The reserve requirement ratio is not plotted: the PBOC publishes announcements, not a series. The "
              "announcement register is shown instead.",
          ] + [f"PBOC internal reconciliation: {c.get('check')} — {c.get('result')} "
               f"(worst month {c.get('worst_month')}, {c.get('max_rel_diff_pct')}% apart)" for c in CHK]
            + ([f"Series asked for and not found in this vintage of the raw data: {', '.join(sorted(set(missing)))}."]
               if missing else []))
ckpt_mark("build_money", rows=len(MT))
print(f"  money: {len(bl)} blocks, {len(MT)} money-supply months, "
      f"{sum(1 for b in bl if b['type'] in ('line', 'bar'))} charts, missing={len(set(missing))}")
