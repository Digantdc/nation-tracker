"""Peers tab (China) — China against ten comparator sovereigns on one common definition.

Why this tab exists: every other tab reports absolutes, and an absolute is not a judgment. "R&D 2.8%
of GDP" or "trade 37% of GDP" only means something next to somebody.

Source rule, and it is the exception on this platform: this is the ONE China tab that is not Chinese
official data. The NBS, India's MoSPI and the US BEA do not define "government expenditure" or
"trade" the same way, so a comparison across eleven national definitions is not a comparison at all.
The World Bank restates every country onto one basis, which is exactly what makes the comparison
possible and exactly why these figures will not tie to the NBS communiqué or to SAFE. That is said
on the tab, not buried, and nothing here may be used to correct a Chinese official figure."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import align, sources, notes, raw_data
from common import write_web, ckpt_mark
import blocks as B

D = raw_data("cn_peers", {}) or {}
SER = D.get("series") or {}
NAME = D.get("indicator_names") or {}
UNIT = D.get("unit") or {}
CNAME = D.get("country_names") or {}
GROUPS_RAW = D.get("groups") or []
GAPS = D.get("peer_gaps") or {}
WIN = D.get("window") or {}
ME = "CHN"
CNAME.setdefault(ME, "China")
Y0 = int(WIN.get("start") or 2006)

# Peers ordered the way a reader thinks about them: China, then the other giants, then the rich
# small-country reference points.
ORDER = [c for c in ["CHN", "IND", "USA", "JPN", "KOR", "DEU", "BRA", "IDN", "VNM", "RUS", "SGP"]
         if any(c in SER[k] for k in SER)]
COL = {ME: "#ef3340"}
# The Singapore tab's five sections, in its order, plus the extra basket this lane carries.
SECTION_ORDER = ["Economy", "The state", "What the state buys", "Openness", "Society"]
SECTION_LABEL = {"Lane G additions": "Also on the common basis"}
GROUPS = ([(n, g["indicators"]) for n in SECTION_ORDER for g in GROUPS_RAW if g["name"] == n] +
          [(SECTION_LABEL.get(g["name"], g["name"]), g["indicators"])
           for g in GROUPS_RAW if g["name"] not in SECTION_ORDER])


def latest(code, c):
    pts = (SER.get(code) or {}).get(c) or []
    return pts[-1] if pts else None


def rank_of(code, c=ME):
    """China's position among the peers that report this indicator, ALWAYS highest-first. One
    direction everywhere: a rank that flips per metric is unreadable, and the table and the KPI
    tiles must not disagree about the same number."""
    vals = [(cc, latest(code, cc)) for cc in ORDER]
    vals = [(cc, p["v"]) for cc, p in vals if p]
    if not any(cc == c for cc, _ in vals):
        return None, len(vals)
    vals.sort(key=lambda kv: -kv[1])
    return next(i + 1 for i, (cc, _) in enumerate(vals) if cc == c), len(vals)


def yrs(code):
    return sorted({p["t"] for cc in ORDER for p in (SER.get(code) or {}).get(cc, []) if int(p["t"]) >= Y0})


def chart(code, *, note=None, zero=True, height=270):
    ys = yrs(code)
    if not ys:
        return None
    out = []
    for c in ORDER:
        pts = (SER.get(code) or {}).get(c)
        if pts:
            out.append(B.s(CNAME.get(c, c), align(pts, ys), COL.get(c)))
    return B.line(NAME.get(code, code), ys, out, unit=UNIT.get(code, ""), width="g2",
                  height=height, note=note, zero=zero)


def fmtv(v, code):
    if v is None:
        return None
    if "%" in (UNIT.get(code, "") or ""):
        return round(v, 1)
    if abs(v) > 1e9:
        return round(v / 1e9, 1)
    return round(v, 1) if abs(v) < 1000 else round(v)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def cv(code):
    p = latest(code, ME)
    return p["v"] if p else None


def phrase(code, label, low=False, dp=1, scale=1.0, prefix="", suffix=""):
    v = cv(code)
    if v is None:
        return None
    r, n = rank_of(code)
    un = UNIT.get(code, "")
    val = prefix + f"{v*scale:,.{dp}f}" + suffix + ("%" if "%" in un and not suffix else "")
    if not r:
        return f"{label} <b>{val}</b>"
    pos = f"<b>{ordinal(n - r + 1)} lowest</b> of {n}" if low else f"<b>{ordinal(r)}</b> of {n}"
    return f"{label} <b>{val}</b> ({pos})"


# ------------------------------------------------------------------ the verdict
gdp_us = (latest("NY.GDP.MKTP.CD", "USA") or {}).get("v")
gdp_cn = cv("NY.GDP.MKTP.CD")
ppp_us = (latest("NY.GDP.MKTP.PP.CD", "USA") or {}).get("v")
ppp_cn = cv("NY.GDP.MKTP.PP.CD")
pc_us = (latest("NY.GDP.PCAP.PP.CD", "USA") or {}).get("v")
pc_cn = cv("NY.GDP.PCAP.PP.CD")
cn_gaps = sorted(c for c, miss in GAPS.items() if ME in miss)

bits = [p for p in [
    phrase("NY.GDP.PCAP.PP.CD", "GDP per head at PPP is", dp=0, prefix="US$"),
    phrase("NE.TRD.GNFS.ZS", "trade is", dp=0),
    phrase("NV.IND.MANF.ZS", "manufacturing value added is"),
    phrase("GB.XPD.RSDV.GD.ZS", "R&D spending is", dp=2),
    phrase("SP.DYN.TFRT.IN", "the fertility rate is", low=True, dp=2),
    phrase("SP.POP.65UP.TO.ZS", "the population aged 65 and over is"),
] if p]

verdict = (
    f"China against ten comparators on the World Bank's common definitions — the other giants "
    f"(India, the United States, Japan, Germany, Brazil, Indonesia, Russia), a fast follower "
    f"(Viet Nam), a completed catch-up (Korea) and a rich city-state (Singapore). "
    + (f"China's economy is <b>US${gdp_cn/1e12:,.1f} trillion</b> at market exchange rates, "
       f"<b>{gdp_cn/gdp_us*100:.0f}%</b> of the United States', but <b>US${ppp_cn/1e12:,.1f} trillion</b> at "
       f"purchasing-power parity — <b>{ppp_cn/ppp_us*100:.0f}%</b> of the United States, and the largest in the "
       f"basket. Per head the gap is the story: <b>US${pc_cn:,.0f}</b> against <b>US${pc_us:,.0f}</b>, "
       f"<b>{pc_cn/pc_us*100:.0f}%</b> of the American level. " if gdp_cn and ppp_cn and pc_cn else "")
    + "On the rest: " + "; ".join(bits) + ". "
    + "<b>These are multilateral estimates, not China's own statistics</b>, and they will not tie to the other "
      "tabs: the World Bank restates every country onto one basis, which is the whole point and also the reason "
      "for the differences. "
    + (f"<b>Four government-finance indicators are simply absent for China</b> — the WDI carries no value for "
       f"{', '.join(NAME.get(c, c) for c in cn_gaps)}. Any comparison of the Chinese state's size against these "
       f"peers therefore rests on revenue and tax alone, which understates it: much of Chinese public finance "
       f"runs through local governments, land sales and state-owned enterprises that the central-government "
       f"series does not capture." if cn_gaps else ""))

# ------------------------------------------------------------------ KPI strip: China's rank
# (code, label, decimals, scale, unit shown on the tile)
KPI = [("NY.GDP.MKTP.PP.CD", "GDP, PPP", 1, 1e-12, "US$tn"),
       ("NY.GDP.PCAP.PP.CD", "GDP per head, PPP", 0, 1, "US$"),
       ("NY.GDP.MKTP.KD.ZG", "GDP growth", 1, 1, "%"),
       ("NE.GDI.FTOT.ZS", "Investment", 1, 1, "% of GDP"),
       ("NV.IND.MANF.ZS", "Manufacturing", 1, 1, "% of GDP"),
       ("NE.TRD.GNFS.ZS", "Trade", 0, 1, "% of GDP"),
       ("GC.REV.XGRT.GD.ZS", "Govt revenue", 1, 1, "% of GDP"),
       ("GB.XPD.RSDV.GD.ZS", "R&D", 2, 1, "% of GDP"),
       ("MS.MIL.XPND.GD.ZS", "Military", 1, 1, "% of GDP"),
       ("SH.XPD.CHEX.GD.ZS", "Health spend", 1, 1, "% of GDP"),
       ("FI.RES.TOTL.CD", "Reserves incl. gold", 2, 1e-12, "US$tn"),
       ("SP.DYN.LE00.IN", "Life expectancy", 1, 1, "years"),
       ("SP.DYN.TFRT.IN", "Fertility rate", 2, 1, "births/woman"),
       ("SP.POP.65UP.TO.ZS", "Aged 65 and over", 1, 1, "%"),
       ("EN.GHG.CO2.PC.CE.AR5", "CO\u2082 per head", 1, 1, "t/person")]
kpis = []
for code, lab, dp, sc, un in KPI:
    p = latest(code, ME)
    if not p:
        continue
    r, n = rank_of(code)
    kpis.append(B.kpi(lab, f"{p['v']*sc:,.{dp}f}", unit=un, asof=str(p["t"]),
                      delta=r, delta_unit=f" of {n} highest", delta_note="", delta_dp=0))

bl = [B.verdict("China among its peers", verdict), B.kpis(kpis)]

# ------------------------------------------------------------------ the scorecard tables
for gname, codes in GROUPS:
    rows = []
    for code in codes:
        if code not in SER:
            continue
        p = latest(code, ME)
        r, n = rank_of(code)
        rows.append([NAME.get(code, code), UNIT.get(code, ""),
                     fmtv(p["v"] if p else None, code), str(p["t"]) if p else None,
                     f"{r} of {n}" if r else None]
                    + [fmtv((latest(code, c) or {}).get("v"), code) for c in ORDER if c != ME])
    if not rows:
        continue
    bl += [B.section(gname),
           B.table(f"{gname} — latest available year",
                   ["Indicator", "Unit", "China", "Year", "China's rank"] + [CNAME.get(c, c) for c in ORDER if c != ME],
                   rows, fmt=["s", "s", "n", "s", "s"] + ["n"] * (len(ORDER) - 1), width="g1",
                   foot="Rank is among the peers that report the indicator, and is highest-first everywhere on "
                        "this tab — descriptive only, since high is not automatically good. A blank cell means "
                        "the World Bank carries no value for that country; a blank in China's own column means "
                        "the WDI does not carry the series for China at all. Values above a billion are shown "
                        "in billions.")]

# ------------------------------------------------------------------ the charts that carry the argument
CHARTS = [
    ("NY.GDP.MKTP.PP.CD", "Output at purchasing-power parity, where China passed the United States in 2016 and "
                          "has stayed ahead. At market exchange rates it has not."),
    ("NY.GDP.PCAP.PP.CD", "Per head, the same measure tells the opposite story: China is a middle-income country "
                          "with a rich country's aggregate, and the convergence with Korea — which ran the same "
                          "playbook a generation earlier — has not finished."),
    ("NY.GDP.MKTP.KD.ZG", "Growth. The step down after 2010 is the point the investment-led model stopped "
                          "compounding at double digits, and it happened at a far lower income level than Japan's "
                          "or Korea's equivalent slowdowns."),
    ("NE.GDI.FTOT.ZS", "Gross fixed capital formation. China invests a share of output no other large economy in "
                       "this basket comes close to — the single most distinctive number on this tab."),
    ("NV.IND.MANF.ZS", "Manufacturing value added. Germany and Korea are the comparators that matter here; the "
                       "United States and Brazil have deindustrialised on this measure."),
    ("NE.TRD.GNFS.ZS", "Trade as a share of GDP. China is far less trade-dependent than the headline 'workshop of "
                       "the world' framing suggests — Viet Nam and Singapore are in a different regime entirely."),
    ("BN.CAB.XOKA.GD.ZS", "The current account. China's surplus narrowed sharply after 2008 and has widened again "
                          "since 2020; Germany is the other persistent surplus in the basket."),
    ("GC.REV.XGRT.GD.ZS", "General government revenue, the one fiscal series the WDI carries for China. It reads "
                          "light against Germany and Brazil — but see the caveat above: the central-government "
                          "definition misses a great deal of Chinese public finance."),
    ("GB.XPD.RSDV.GD.ZS", "R&D spending. China crossed the EU average during the 2010s and is now closing on "
                          "Germany; Korea is the outlier at the top of this basket and of the world."),
    ("SE.XPD.TOTL.GD.ZS", "Public education spending as a share of GDP."),
    ("SH.XPD.CHEX.GD.ZS", "Total health spending, public and private. China spends roughly a third of the "
                          "American share and about half the German."),
    ("MS.MIL.XPND.GD.ZS", "Military spending as a share of GDP — a share, not a level. China's share is well "
                          "below the American and the Russian; its absolute spending is the world's second "
                          "largest, which is what a large denominator does."),
    ("SP.DYN.TFRT.IN", "Fertility. China is at the bottom of this group with Korea and Singapore, which is why "
                       "the ageing arithmetic binds sooner here than the income level would suggest."),
    ("SP.POP.DPND.OL", "Old-age dependency: people 65 and over per 100 of working age. Japan is the finished "
                       "version of the curve China is on."),
    ("SP.DYN.LE00.IN", "Life expectancy. China has converged on the rich-country range at a fraction of their "
                       "income per head."),
    ("SP.URB.TOTL.IN.ZS", "Urbanisation. Still below every high-income peer, which is the argument that some "
                          "convergence growth remains."),
    ("EN.GHG.CO2.PC.CE.AR5", "CO₂ emissions per head, where China has passed the European and Japanese levels and "
                             "is closing on the American — the number that makes its intensity targets binding."),
]
bl.append(B.section("The comparisons that matter",
                    "China in red against the basket. Read the shape, not just the level — and remember that "
                    "every line is a World Bank restatement, not the country's own release."))
for code, note in CHARTS:
    c = chart(code, note=note, zero=code not in ("SP.DYN.LE00.IN", "NY.GDP.PCAP.PP.CD", "SP.DYN.TFRT.IN"))
    if c:
        bl.append(c)

# ------------------------------------------------------------------ where the comparison breaks down
miss = []
for code in sorted(SER):
    absent = [CNAME.get(c, c) for c in ORDER if not SER[code].get(c)]
    if absent:
        miss.append([NAME.get(code, code), UNIT.get(code, ""), ", ".join(absent),
                     "yes" if ME in [c for c in ORDER if not SER[code].get(c)] else ""])
if miss:
    bl += [
        B.section("Where the comparison breaks down",
                  "Peer coverage is not uniform, and a rank computed over fewer countries is a weaker rank. "
                  "These gaps are the World Bank's, not this platform's. The rows flagged in the last column are "
                  "the ones where <b>China itself</b> is the missing country — those indicators cannot rank China "
                  "at all, and the table above leaves its cell blank rather than substituting a Chinese official "
                  "figure on a different definition."),
        B.table("Indicators with missing peers", ["Indicator", "Unit", "Not reported for", "China missing"],
                miss, fmt=["s", "s", "s", "tag"], width="g1"),
    ]

cov_end = max((latest(c, ME) or {"t": ""})["t"] for c in SER if latest(c, ME))
write_web("peers", extra={"blocks": bl},
          coverage={"start": str(Y0), "end": cov_end},
          sources=sources("cn_peers"),
          notes=[
              "<b>This is the one China tab not sourced from Chinese official statistics.</b> Cross-country "
              "comparison requires a common definition, which only the multilateral agencies publish. Every "
              "figure here is a World Bank World Development Indicators estimate and will differ from the NBS "
              "communiqué and from SAFE — the World Bank restates each country onto one basis, which is the "
              "point of the tab and the reason for the differences. Nothing here corrects a Chinese official "
              "number landed by another lane.",
              "The basket is China, India, the United States, Japan, Korea, Germany, Brazil, Indonesia, Viet "
              "Nam, Russia and Singapore, over the latest twenty years. Years with no observation are absent, "
              "never interpolated.",
              "Taiwan is absent because the World Bank does not carry it as a reporting economy.",
              "Indicators the WDI does not carry for China itself: "
              + (", ".join(f"{NAME.get(c, c)} ({c})" for c in cn_gaps) if cn_gaps else "none")
              + ". China's cell is left blank on those rows; no substitute is used.",
              "Every rank on this tab is highest-first and descriptive. High is not automatically good, and a "
              "ratio struck against GDP says as much about the denominator as the numerator.",
          ] + notes("cn_peers")[:2])
ckpt_mark("build_peers", rows=len(SER))
print(f"  peers: {len(SER)} indicators, {len(ORDER)} countries, {len(kpis)} ranked KPIs, "
      f"{len(GROUPS)} sections, {sum(1 for b in bl if b['type'] == 'line')} charts, "
      f"CHN gaps={cn_gaps}")
