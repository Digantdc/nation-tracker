"""Sovereign comparables — Singapore against eleven peers on a common basis.

Why this tab exists: every other tab reports absolutes, and an absolute is not a judgment.
"Defence 3.0% of GDP" or "trade 320% of GDP" only means something next to somebody.

Source rule: this is the ONE tab that is not Singapore-official. The World Bank restates every
country onto one definition, which is exactly what makes comparison possible and exactly why the
numbers differ slightly from Singapore's own. That is stated on the tab, not buried.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

SLUGS = ["peer_fiscal", "peer_economy", "peer_external", "peer_social", "peer_state"]
SER, NAME, UNIT, CNAME = {}, {}, {}, {}
for s in SLUGS:
    d = u.raw_data(s, {}) or {}
    SER.update(d.get("series") or {})
    NAME.update(d.get("indicator_names") or {})
    UNIT.update(d.get("unit") or {})
    CNAME.update(d.get("country_names") or {})
SG = "SGP"
CNAME.setdefault(SG, "Singapore")
Y0 = 2005

# peers ordered the way a reader thinks about them: the city-states and small open economies first
ORDER = ["SGP", "HKG", "CHE", "IRL", "ARE", "DNK", "NLD", "NOR", "ISR", "KOR", "NZL"]
ORDER = [c for c in ORDER if any(c in SER[k] for k in SER)]
COL = {"SGP": "#ef3340"}


def latest(code, c):
    pts = (SER.get(code) or {}).get(c) or []
    return pts[-1] if pts else None


def rank_of(code, c=SG):
    """Singapore's position among the peers that report this indicator, ALWAYS highest-first.
    One direction everywhere: a rank that flips direction per metric is unreadable, and the table
    and the KPI tiles must not disagree about the same number."""
    vals = [(cc, latest(code, cc)) for cc in ORDER]
    vals = [(cc, p["v"]) for cc, p in vals if p]
    if not any(cc == c for cc, _ in vals):
        return None, len(vals)
    vals.sort(key=lambda kv: -kv[1])
    return next(i + 1 for i, (cc, _) in enumerate(vals) if cc == c), len(vals)


def years(code):
    ys = sorted({p["t"] for cc in ORDER for p in (SER.get(code) or {}).get(cc, []) if int(p["t"]) >= Y0})
    return ys


def series_for(code, labels):
    out = []
    for c in ORDER:
        pts = (SER.get(code) or {}).get(c)
        if not pts:
            continue
        out.append(B.s(CNAME.get(c, c), u.align(pts, labels), COL.get(c)))
    return out


def chart(code, *, width="g2", height=270, note=None, zero=True):
    ys = years(code)
    if not ys:
        return None
    return B.line(NAME.get(code, code), ys, series_for(code, ys),
                  unit=UNIT.get(code, ""), width=width, height=height, note=note, zero=zero)


def fmtv(v, code):
    if v is None:
        return None
    un = UNIT.get(code, "")
    if "%" in un:
        return round(v, 1)
    if v > 1e9:
        return round(v / 1e9, 1)
    return round(v, 1) if abs(v) < 1000 else round(v)


# ------------------------------------------------------------------ verdict
def sgv(code): 
    p = latest(code, SG)
    return p["v"] if p else None


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1:'st',2:'nd',3:'rd'}.get(n % 10, 'th')}"


def phrase(code, label, low=False, dp=1):
    """`low=True` reads the same rank from the bottom, because "3rd lowest fertility of 11" is the
    sentence a reader wants, while the underlying rank stays highest-first."""
    v = sgv(code)
    if v is None:
        return None
    r, n = rank_of(code)
    un = UNIT.get(code, "")
    val = f"{v:,.{dp}f}" + ("%" if "%" in un else "")
    if not r:
        return f"{label} <b>{val}</b>"
    pos = f"<b>{ordinal(n - r + 1)} lowest</b> of {n}" if low else f"<b>{ordinal(r)}</b> of {n}"
    return f"{label} <b>{val}</b> ({pos})"


RANK_CAVEAT = ("Two ranks on this tab deserve a health warning: Singapore comes last of eleven on "
               "education spending and last of ten on health spending <i>as a share of GDP</i>. That is "
               "mostly the denominator. Entrepôt trade and multinational profit booking make Singapore's "
               "GDP large relative to the population it actually serves, so every ratio struck against GDP "
               "reads low here. Per head, the picture differs — which is exactly why the other tabs now "
               "carry a per-person basis.")

bits = [p for p in [
    phrase("NY.GDP.PCAP.PP.CD", "GDP per head at PPP is", dp=0),
    phrase("NE.TRD.GNFS.ZS", "trade is", dp=0),
    phrase("GC.XPN.TOTL.GD.ZS", "government spending is", low=True),
    phrase("SP.DYN.LE00.IN", "life expectancy is"),
    phrase("SP.DYN.TFRT.IN", "the fertility rate is", low=True, dp=2),
] if p]

verdict = ("Singapore against ten small, rich, open peers on the World Bank's common definitions: "
           + "; ".join(bits) + ". "
           "Where Singapore is an outlier it is usually an extreme one — the trade and government-size "
           "figures are not near the middle of this group, they are at its edge. "
           "<b>These are multilateral estimates, not Singapore's own statistics</b>, and they will not "
           "tie exactly to the other tabs: the World Bank restates every country onto one basis, which "
           "is the whole point and also the reason for the small differences.<br><br>" + RANK_CAVEAT)

# --------------------------------------------------------------------- KPIs
KPI = [("NY.GDP.PCAP.PP.CD", "GDP per head, PPP", 0),
       ("NE.TRD.GNFS.ZS", "Trade, % of GDP", 0),
       ("GC.XPN.TOTL.GD.ZS", "Govt spending, % of GDP", 1),
       ("GC.TAX.TOTL.GD.ZS", "Tax revenue, % of GDP", 1),
       ("SP.DYN.LE00.IN", "Life expectancy", 1),
       ("SP.DYN.TFRT.IN", "Fertility rate", 2),
       ("MS.MIL.XPND.GD.ZS", "Military, % of GDP", 1),
       ("SH.XPD.CHEX.GD.ZS", "Health spend, % of GDP", 1),
       ("SE.XPD.TOTL.GD.ZS", "Education, % of GDP", 1),
       ("GB.XPD.RSDV.GD.ZS", "R&D, % of GDP", 2),
       ("SP.POP.DPND.OL", "Old-age dependency", 1),
       ("EN.POP.DNST", "Density, per km²", 0)]
kpis = []
for code, lab, dp in KPI:
    p = latest(code, SG)
    if not p:
        continue
    r, n = rank_of(code)
    kpis.append(B.kpi(lab, f"{p['v']:,.{dp}f}", asof=str(p["t"]),
                      delta=r, delta_unit=f" of {n} highest", delta_note="", delta_dp=0))

# ------------------------------------------------------------------ scorecard
GROUPS = [("Economy", ["NY.GDP.PCAP.CD", "NY.GDP.PCAP.PP.CD", "NY.GDP.MKTP.KD.ZG", "SL.GDP.PCAP.EM.KD",
                       "NE.GDI.FTOT.ZS", "FP.CPI.TOTL.ZG"]),
          ("The state", ["GC.REV.XGRT.GD.ZS", "GC.XPN.TOTL.GD.ZS", "GC.TAX.TOTL.GD.ZS",
                         "GC.NLD.TOTL.GD.ZS", "GC.DOD.TOTL.GD.ZS"]),
          ("What the state buys", ["SE.XPD.TOTL.GD.ZS", "SH.XPD.CHEX.GD.ZS", "MS.MIL.XPND.GD.ZS",
                                   "GB.XPD.RSDV.GD.ZS", "SP.POP.SCIE.RD.P6"]),
          ("Openness", ["NE.TRD.GNFS.ZS", "NE.EXP.GNFS.ZS", "NE.IMP.GNFS.ZS", "BN.CAB.XOKA.GD.ZS",
                        "BX.KLT.DINV.WD.GD.ZS", "FI.RES.TOTL.MO"]),
          ("Society", ["SP.POP.TOTL", "EN.POP.DNST", "SP.DYN.LE00.IN", "SP.DYN.TFRT.IN",
                       "SP.POP.DPND.OL", "SP.URB.TOTL.IN.ZS", "SI.POV.GINI"])]

bl = [B.verdict("Singapore among its peers", verdict), B.kpis(kpis)]

for gname, codes in GROUPS:
    rows = []
    for code in codes:
        if code not in SER:
            continue
        p = latest(code, SG)
        r, n = rank_of(code)
        rows.append([NAME.get(code, code), UNIT.get(code, ""),
                     fmtv(p["v"] if p else None, code), str(p["t"]) if p else None,
                     f"{r} of {n}" if r else None]
                    + [fmtv((latest(code, c) or {}).get("v"), code) for c in ORDER if c != SG])
    if not rows:
        continue
    bl += [B.section(gname),
           B.table(f"{gname} — latest available year",
                   ["Indicator", "Unit", "Singapore", "Year", "SG rank"] + [CNAME.get(c, c) for c in ORDER if c != SG],
                   rows, fmt=["s", "s", "n", "s", "s"] + ["n"] * (len(ORDER) - 1), width="g1",
                   foot="Rank is among the peers that report the indicator; a blank cell means the World Bank "
                        "carries no value for that country. Every rank on this tab is highest-first and "
                        "descriptive only — high is not automatically good.")]

# the charts that carry the argument
CHARTS = [("NY.GDP.PCAP.PP.CD", "Singapore overtook every peer here in the 2000s and has stayed ahead."),
          ("NE.TRD.GNFS.ZS", "Trade as a share of GDP. Singapore is not at the top of this group so much as "
                             "in a different regime from it — entrepôt flows count in both directions."),
          ("GC.XPN.TOTL.GD.ZS", "Government spending. The Nordic peers run a fundamentally different social "
                                "contract, and the gap is the clearest single number for it."),
          ("SP.DYN.TFRT.IN", "Fertility. Every peer is below replacement; Singapore is at the bottom of a "
                             "low group, which is what makes the ageing arithmetic bind sooner here."),
          ("SP.DYN.LE00.IN", None),
          ("SE.XPD.TOTL.GD.ZS", "Education spending as a share of GDP, where Singapore ranks last of eleven — "
                                "and where the denominator does most of the work. Singapore's GDP is inflated "
                                "relative to its population by entrepôt trade and multinational profit booking, "
                                "so any ratio with GDP underneath understates it against a peer whose GDP is "
                                "closer to its domestic economy. Per student and per capita, on the Education "
                                "tab, is the fairer read."),
          ("SH.XPD.CHEX.GD.ZS", "Health spending, subject to the same denominator caveat — and note this is "
                                "total health spending, public plus private, on a definition that treats "
                                "Singapore's MediSave-funded private payments differently from a tax-funded "
                                "Nordic system."),
          ("MS.MIL.XPND.GD.ZS", "Military spending. Only Israel among these peers spends more."),
          ("GB.XPD.RSDV.GD.ZS", None),
          ("SP.POP.DPND.OL", "Old-age dependency: retirees per 100 people of working age."),
          ("BN.CAB.XOKA.GD.ZS", None)]
bl.append(B.section("The comparisons that matter",
                    "Singapore in red against the peer set. Read the shape, not just the level."))
for code, note in CHARTS:
    c = chart(code, note=note, zero=code not in ("SP.DYN.LE00.IN", "NY.GDP.PCAP.PP.CD"))
    if c:
        bl.append(c)

miss = []
for code in sorted(SER):
    absent = [CNAME.get(c, c) for c in ORDER if not (SER[code].get(c))]
    if absent:
        miss.append([NAME.get(code, code), ", ".join(absent)])
if miss:
    bl += [B.section("Where the comparison breaks down",
                     "Peer coverage is not uniform. These gaps are the World Bank's, not this platform's, "
                     "and a rank computed over fewer countries is a weaker rank."),
           B.table("Indicators with missing peers", ["Indicator", "Not reported for"], miss,
                   fmt=["s", "s"], width="g1")]

write_web("peers", extra={"blocks": bl},
          coverage={"start": str(Y0), "end": str(max((latest(c, SG) or {"t": ""})["t"] for c in SER if latest(c, SG)))},
          sources=u.sources(*SLUGS),
          notes=["<b>This is the one tab not sourced from Singapore official statistics.</b> Cross-country "
                 "comparison requires a common definition, which only the multilateral agencies publish. "
                 "Figures here are World Bank estimates and will differ slightly from Singapore's own — "
                 "GDP per capita 2025 reads US$98,814 here against SingStat's US$98,878, a 0.06% difference.",
                 "Taiwan is absent because the World Bank does not carry it. Hong Kong is absent from every "
                 "government-finance series for the same reason."])
ckpt_mark("build_peers", rows=len(SER))
print(f"  peers: {len(SER)} indicators, {len(ORDER)} countries, {len(kpis)} ranked KPIs")
