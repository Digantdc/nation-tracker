"""Defence & Security tab — the defence budget, what MINDEF has publicly said it fields,
and the home-front statistics. Force strength is deliberately undisclosed by MINDEF; this tab
says so rather than guessing."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

DB = u.rows("strat_defence_budget")
OB = u.rows("strat_defence_orbat")
MP = u.rows("strat_defence_manpower")
SB = u.all_series("strat_security_budget")
SC = u.all_series("strat_security_scdf")
HT = u.raw_data("strat_security_budget", {}).get("home_team_strength") or []
MIN = u.raw_data("fiscal_expenditure", {}).get("by_ministry", [])
Y0 = 2005

DB = [r for r in DB if u.yr(r["fy"]) >= Y0]
FY = [r["fy"] for r in DB]
i = len(FY) - 1
tot = [r["total_sgd_m"] for r in DB]
opx = [r["operating_sgd_m"] for r in DB]
dev = [r["development_sgd_m"] for r in DB]
pgdp = [r.get("pct_gdp") for r in DB]
pgov = [r.get("pct_of_govt_total_expenditure") for r in DB]

mha_t = u.align(SB.get("total_expenditure_sgd_m"), FY)
mha_o = u.align(SB.get("operating_expenditure_sgd_m"), FY)
mha_d = u.align(SB.get("development_expenditure_sgd_m"), FY)

# peer ministries for scale
peers = {}
for r in MIN:
    if r["fy"] in FY:
        peers.setdefault(r["ministry"], {}).setdefault(r["fy"], 0.0)
        peers[r["ministry"]][r["fy"]] += r["sgd_m"] or 0

fires = SC.get("fire_occurrences / 1 Total Number Of Fire Occurrences")
fatal = SC.get("fire_casualties / 2 Fire Fatalities")
ems = SC.get("ems_calls / 1 Total Calls To Emergency Medical Services")

cagr10 = ((tot[i] / tot[max(0, i - 10)]) ** (1 / 10) - 1) * 100 if tot[max(0, i - 10)] else None

# ---- NS intake: MINDEF publishes one multi-year average PER AGENCY (SAF / SPF / SCDF). Flattened
# on `period` alone the three cohorts collide and every label repeats, so pivot on `agency`.
NS = [r for r in MP if r.get("category") == "ns_intake_annual_avg" and r.get("avg_annual_enlistment")]
NS_PERIODS = sorted({r["period"] for r in NS})
NS_AGENCIES = sorted({r.get("agency") or "Unspecified" for r in NS},
                     key=lambda a: -max(r["avg_annual_enlistment"] for r in NS
                                        if (r.get("agency") or "Unspecified") == a))
NS_COL = ["#39a0ed", "#f0a832", "#38c793", "#a78bfa", "#ef3340"]


def ns_cell(agency, period):
    return next((r["avg_annual_enlistment"] for r in NS
                 if (r.get("agency") or "Unspecified") == agency and r["period"] == period), None)


saf_last = next((ns_cell("SAF", p) for p in reversed(NS_PERIODS) if ns_cell("SAF", p)), None)
saf_last_p = next((p for p in reversed(NS_PERIODS) if ns_cell("SAF", p)), "")


def V(x, d=1): return None if x is None else f"{x:,.{d}f}"
def sb(x): return "—" if x is None else f"S${x/1000:,.1f}b"


# "% of GDP" here is MINDEF's OWN published ratio, carried on the raw budget rows -- not
# recomputed against SingStat GDP, which does not yet exist for an estimate year. Name the vintage:
# the P&L and Balance Sheet tabs divide by different GDP figures for the same year.
_dgdp = (tot[i] / pgdp[i] * 100) if (pgdp[i] and tot[i]) else None
GDP_NOTE = ("The % of GDP line is MINDEF's own published ratio, not a recomputation: for " + FY[i] +
            " it rests on the GDP figure MINDEF used" +
            (f", about S${_dgdp/1000:,.0f}b implied" if _dgdp else "") +
            ". The P&L tab uses MOF's GDP estimate and the Balance Sheet tab SingStat's outturn "
            "nominal GDP, so the three tabs' GDP denominators differ for the same year.")


verdict = (
    f"Defence is the largest single line in the Singapore budget: <b>{sb(tot[i])}</b> in {FY[i]}, "
    f"<b>{pgdp[i]:.1f}% of GDP</b> and <b>{pgov[i]:.1f}%</b> of all government spending — down from "
    f"<b>{pgov[0]:.1f}%</b> in {FY[0]} as health and transport grew faster, though still rising "
    f"<b>{cagr10:.1f}% a year</b> in cash terms over the past decade. Home Affairs adds "
    f"<b>{sb(mha_t[i])}</b>, so external and internal security together take "
    f"<b>S${(tot[i] + (mha_t[i] or 0))/1000:,.1f}b</b> — one dollar in every four the government spends. "
    f"MINDEF does not publish SAF force strength in any year, and does not publish fleet quantities for most "
    f"platforms — that is a stated policy, not a gap in this dataset, and nothing here is inferred to fill it."
)

bl = [
    B.verdict(f"Defence and security, {FY[i]}", verdict),
    B.kpis([
        B.kpi("Defence budget", V(tot[i] / 1000), unit="S$b", asof=FY[i],
              delta=(tot[i] / tot[i - 1] - 1) * 100 if tot[i - 1] else None, delta_note="YoY"),
        B.kpi("% of GDP", V(pgdp[i]), unit="%", asof=FY[i]),
        B.kpi("% of government spending", V(pgov[i]), unit="%", asof=FY[i]),
        B.kpi("10-year growth", V(cagr10), unit="% p.a.", asof=FY[i]),
        B.kpi("Development (capital) share", V(dev[i] / tot[i] * 100), unit="%", asof=FY[i]),
        B.kpi("Home Affairs budget", V((mha_t[i] or 0) / 1000), unit="S$b", asof=FY[i]),
        B.kpi("SAF NS enlistment, annual avg", f"{saf_last:,}" if saf_last else None, asof=saf_last_p),
        B.kpi("Fire fatalities", V(fatal[-1]["v"], 0) if fatal else None,
              asof=str(fatal[-1]["t"]) if fatal else "", invert=True),
    ]),

    B.section("The defence budget", "MINDEF's allocation, the operating/development split, and its weight in the state."),
    B.bar("Defence expenditure", FY,
          [B.s("Operating", opx, "#39a0ed"), B.s("Development (capital)", dev, "#ef3340")],
          unit="S$m", width="g2", height=280),
    B.line("Defence as a share", FY,
           [B.s("% of GDP", pgdp, "#f0a832"), B.s("% of government expenditure", pgov, "#39a0ed")],
           unit="%", width="g2", height=280,
           note="Singapore's long-standing guideline has been to keep defence spending at around 3% of GDP; the "
                "share of the budget has fallen as social spending grew. " + GDP_NOTE),
    B.line("Defence against the other big ministries", FY,
           [B.s("Defence", tot, "#ef3340")] +
           [B.s(m, [peers[m].get(f) for f in FY]) for m in ["Health", "Education", "Transport", "Home Affairs"] if m in peers],
           unit="S$m", width="g2", height=280),
    B.line("Home Affairs expenditure", FY,
           [B.s("Operating", mha_o, "#39a0ed"), B.s("Development", mha_d, "#38c793"), B.s("Total", mha_t, "#ef3340")],
           unit="S$m", width="g2", height=280),
]

# ---- order of battle, exactly as officially stated
if OB:
    rows = []
    for r in sorted(OB, key=lambda r: (r.get("service", ""), r.get("category", ""), r.get("platform", ""))):
        rows.append([r.get("service"), r.get("platform"), r.get("category"),
                     r.get("quantity"), r.get("in_service_year"),
                     ("official quantity" if r.get("quantity") is not None else "not disclosed"),
                     r.get("source_url")])
    ndis = sum(1 for r in OB if r.get("quantity") is None)
    bl += [B.section("Order of battle, as officially stated",
                     "Every row traces to a MINDEF release, fact sheet, Committee of Supply speech or Parliamentary "
                     "reply. Where MINDEF has never published a fleet quantity it is shown as <i>not disclosed</i> — "
                     f"{ndis} of {len(OB)} entries. No number here comes from a defence-trade estimate."),
           B.table("Publicly announced platforms and formations",
                   ["Service", "Platform", "Type", "Qty", "In service", "Quantity status", ""],
                   rows, fmt=["s", "s", "s", "int", "s", "tag", "url"], width="g1")]

if NS:
    bl += [B.section("National Service"),
           B.bar("Average annual NS enlistment, by uniformed service", NS_PERIODS,
                 [B.s(a, [ns_cell(a, p) for p in NS_PERIODS], NS_COL[k % len(NS_COL)])
                  for k, a in enumerate(NS_AGENCIES)],
                 unit="persons", width="g2", height=240, stacked=False,
                 note="MINDEF publishes NS intake only as multi-year averages per service (SAF, Police, "
                      "Civil Defence), rounded to the nearest 100 — not as annual figures.")]

if fires or ems:
    sc_t = [str(p["t"]) for p in (fires or ems) if u.yr(p["t"]) >= 1990]
    bl += [B.section("The home front", "SCDF operational statistics — the civil-defence side of national security."),
           B.line("Fire occurrences", sc_t,
                  [B.s("Total fires", u.align(fires, sc_t), "#ef3340"),
                   B.s("Fire fatalities", u.align(fatal, sc_t), "#f0a832")],
                  unit="count", width="g2", height=260),
           B.line("Emergency medical service calls", [str(p["t"]) for p in ems],
                  [B.s("EMS calls", [p["v"] for p in ems], "#39a0ed")], unit="calls", width="g2", height=260,
                  area=True, note="An ageing-population indicator as much as an emergency-services one.")]

if HT:
    # The lane stores each disclosure as metric / value / unit, not a `strength` field — reading
    # h["strength"] left the Figure column blank on all eight rows. Render value+unit, and say
    # "not disclosed" only where the row genuinely carries no number.
    def ht_fig(h):
        v = u.num(h.get("value"), h.get("strength", h.get("figure")))
        if v is None:
            return "not disclosed"
        unit = str(h.get("unit") or "").strip().lower()
        if unit in ("pct", "percent", "%"):
            return f"{v:,.0f}%"
        if unit in ("", "count", "persons", "people"):
            return f"{v:,.0f}"
        if "100k" in unit:
            return f"{v:,.0f} per 100,000 residents"
        return f"{v:,.0f} {h.get('unit')}"

    HT_CAPS = {"nsf": "NSF", "nsfs": "NSFs", "ornsmen": "ORNSmen", "spf": "SPF", "scdf": "SCDF",
               "saf": "SAF", "ica": "ICA", "cnb": "CNB", "apo": "APO", "100k": "100k"}

    def ht_metric(h):
        raw = str(h.get("metric") or "").replace("_", " ").replace("ft ", "full-time ")
        s = " ".join(HT_CAPS.get(w.lower(), w) for w in raw.split())
        return s[:1].upper() + s[1:]

    ht_rows = [[h.get("agency"), ht_metric(h), ht_fig(h), h.get("as_of") or h.get("date"),
                (h.get("quote") or "").strip(), h.get("source_url")] for h in HT]
    ht_agencies = sorted({str(h.get("agency")) for h in HT if h.get("agency")})
    ht_missing = sum(1 for r in ht_rows if r[2] == "not disclosed")
    bl.append(B.table("Home Team strength, as disclosed",
                      ["Agency", "What was disclosed", "Figure", "As at", "In the source's own words", "Source"],
                      ht_rows, fmt=["s", "s", "s", "s", "s", "url"], width="g1",
                      note="Point-in-time Parliamentary and police disclosures, not a continuous series — "
                           "no Singapore agency publishes a headcount time series.",
                      foot=f"These {len(ht_rows)} statements are the whole public record for "
                           f"{' and '.join(ht_agencies)}: like the SAF, neither the Police nor the Civil Defence "
                           f"Force publishes an annual force-strength figure, and no combined Home Team headcount "
                           f"(nor any for ICA or CNB) is published at all. Several rows are ratios or composition "
                           f"shares rather than headcounts, which is how the source itself put it."
                           + (f" {ht_missing} row(s) carry no number at all and read 'not disclosed'."
                              if ht_missing else "")))

write_web("defence", extra={"blocks": bl}, coverage={"start": FY[0], "end": FY[-1]},
          sources=u.sources("strat_defence_budget", "strat_defence_orbat", "strat_defence_manpower",
                            "strat_security_budget", "strat_security_scdf"),
          notes=[GDP_NOTE,
                 "SAF Regular, full-time NSF and NSmen strengths are not disclosed by MINDEF in any year, as a matter "
                 "of stated policy. This tab shows no estimate for them. The same applies to the Home Team: the "
                 "Police and Civil Defence Force figures below are individual dated statements, not a published "
                 "headcount series, and no total is published for ICA or CNB.",
                 "Fleet quantities appear only where MINDEF itself has published a number."])
ckpt_mark("build_defence", rows=len(FY))
