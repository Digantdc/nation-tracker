"""Targets tab (China) — the plan versus the outturn. The 14th Five-Year Plan's 20 main indicators
with their published 2020 base and 2025 target, scored against the latest measured value in the NBS
Statistical Communiqué; the 13th plan's reported outcomes; and the annual Government Work Report
targets scored against the same communiqué, year by year.

Targets come from cn_targets (gov.cn plan outlines and Work Reports); outcomes come only from
cn_communique. The two are never stored together, so a target can never quietly acquire an outcome."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import cq_series, cq_raw, cq_quote, cq_years, sources, raw_data, wb, align
from common import write_web, ckpt_mark
import blocks as B

TG = raw_data("cn_targets", {}) or {}
FYP14, FYP13 = TG.get("fyp14") or {}, TG.get("fyp13") or {}
GWR = TG.get("government_work_reports") or {}
BRIDGE = TG.get("outcome_bridge") or []
NA = TG.get("not_available") or []
CQY = cq_years()
PLAN_END, PLAN_BASE = 2025, 2020

# ------------------------------------------------------------------ the pacing rule
PACING = ("<b>How the status is derived.</b> Where the plan sets a number and the NBS communiqué "
          "measures the same thing, the indicator is scored by <b>simple linear pacing</b>: by the latest "
          "measured year it should have covered <i>(year − base year) ÷ (2025 − base year)</i> of the "
          "distance from the published base to the published target. At or past the target is "
          "<b>Met</b>; short of the target but at or past that straight-line pace is <b>Track</b>; "
          "behind the pace is <b>Behind</b>. Nothing in the plan says the path is linear — the rule is "
          "this platform's, not the State Council's, and it is stated here so it can be argued with.")

# Which of the 20 plan indicators the communiqué actually measures. Anything not in this map has no
# machine-readable actual and is scored Unknown — listed explicitly at the foot of the tab.
# kind: "level" (compare the level), "cum_pct" (a five-year cumulative % reduction, compounded from
# the annual % changes), "annual_pct" (the indicator IS an annual rate), "derived" (computed here).
MAP = {
    1:  dict(field="gdp_growth_pct", kind="annual_pct", dirn="up"),
    3:  dict(field="urban_share_pct", kind="level", dirn="up"),
    4:  dict(field=None, kind="derived_rd_growth", dirn="up"),
    7:  dict(field="disp_income_real_growth_pct", kind="annual_pct", dirn="up"),
    8:  dict(field="urban_unemp_pct", kind="level", dirn="down"),
    10: dict(field=None, kind="derived_doctors", dirn="up"),
    14: dict(field="energy_intensity_change_pct", kind="cum_pct", dirn="down"),
    15: dict(field="co2_intensity_change_pct", kind="cum_pct", dirn="down"),
    13: dict(field=None, kind="wb_life", dirn="up"),
    19: dict(field="grain_output_10k_t", kind="level_grain", dirn="up"),
}
# Indicators where the plan deliberately printed a phrase instead of a number. They are scored
# "No number" rather than "Unknown": the actual exists, the target does not.
NO_NUMBER = {1, 2}
NOTE_BY_NO = {
    4:  "Actual is DERIVED: the year-on-year growth of the communiqué's R&D expenditure line.",
    10: "Actual is DERIVED: the communiqué's count of licensed and assistant doctors over its own "
        "year-end population.",
    14: "Actual is DERIVED: the annual intensity falls the communiqué prints, compounded from 2021.",
    15: "Actual is DERIVED: the annual intensity falls the communiqué prints, compounded from 2021.",
    19: "The plan's indicator is grain production CAPACITY; the communiqué measures grain OUTPUT. "
        "Output is shown as the closest published proxy, not as the same thing.",
    13: "Actual is the World Bank's republication of China's life tables, NOT the NBS communiqué, "
        "which prints no life-expectancy figure. Target is the base plus the plan's 〔1〕 year.",
    7:  "The plan sets no number: the target is income growth 'broadly in step with GDP growth'. "
        "Scored here against the communiqué's own GDP growth for the same year (derived).",
    1:  "The plan sets no number — growth is 'kept in a reasonable range, set annually'. The actual "
        "is shown; there is nothing to score it against.",
}


def cqv(field, year):
    r = cq_raw(field, year)
    return None if not r else r.get("value")


def latest_cq(field):
    for y in reversed(CQY):
        v = cqv(field, y)
        if v is not None:
            return v, y
    return None, None


def cumulative(field, start=PLAN_BASE):
    """A five-year cumulative % change, compounded from the annual % changes the communiqué prints."""
    acc, yr = 1.0, None
    for y in CQY:
        if int(y) <= start:
            continue
        v = cqv(field, y)
        if v is None:
            continue
        acc *= (1 + v / 100.0)
        yr = y
    return (None, None) if yr is None else ((acc - 1) * 100, yr)


def rd_growth():
    pts, _ = cq_series("rd_expenditure_100m")
    if len(pts) < 2:
        return None, None
    return (pts[-1]["v"] / pts[-2]["v"] - 1) * 100, pts[-1]["t"]


def doctors_per_1000():
    for y in reversed(CQY):
        d, p = cqv("doctors_10k", y), cqv("pop_yearend_10k", y)
        if d and p:
            return d / p * 1000, y
    return None, None


def status(actual, base, target, dirn, base_year, actual_year):
    """Met / Track / Behind / Unknown on the linear-pacing rule stated above.

    Returns (status, distance covered as % of the base-to-target gap). "Track" means the indicator has
    covered at least the share of that gap a straight line from the base year to 2025 would require by
    the year the actual was measured; "Behind" means it has not."""
    if actual is None or target is None:
        return "Unknown", None
    if (dirn == "up" and actual >= target) or (dirn == "down" and actual <= target):
        return "Met", 100.0
    if base is None or base_year is None or actual_year is None:
        return "Behind", None                       # a target exists, it is not met, and there is no path
    span = PLAN_END - base_year
    if span <= 0 or target == base:
        return "Unknown", None
    done = (actual - base) / (target - base) * 100
    pace = min(100.0, max(0.0, (int(actual_year) - base_year) / span * 100))
    return ("Track" if done >= pace else "Behind"), done


# ------------------------------------------------------------------ the 14th plan scorecard
rows14, prog, unknown14 = [], [], []
scored14 = {"Met": 0, "Track": 0, "Behind": 0, "Unknown": 0, "No number": 0}
for ind in FYP14.get("indicators") or []:
    no = ind["no"]
    base, base_year, tgt = ind.get("base_2020"), ind.get("base_year"), ind.get("target_2025")
    m = MAP.get(no)
    actual = ayear = None
    if m:
        if m["kind"] == "cum_pct":
            actual, ayear = cumulative(m["field"])
        elif m["kind"] == "derived_rd_growth":
            actual, ayear = rd_growth()
        elif m["kind"] == "derived_doctors":
            actual, ayear = doctors_per_1000()
        elif m["kind"] == "level_grain":
            v, ayear = latest_cq(m["field"])
            actual = None if v is None else v / 1e4          # 万吨 -> 亿吨, the plan's own unit
        elif m["kind"] == "wb_life":
            _le = wb("SP.DYN.LE00.IN")
            if _le:
                actual, ayear = _le[-1]["v"], str(_le[-1]["t"])
        else:
            actual, ayear = latest_cq(m["field"])
    # the plan states three of these as text rather than a number
    ftxt = ind.get("five_year_text") or ""
    eff_tgt, eff_base, eff_by, dirn = tgt, base, base_year, (m or {}).get("dirn", "up")
    if no == 8:                    # 城镇调查失业率 <5.5 — a ceiling, not a path
        eff_tgt, eff_base, eff_by = 5.5, base, base_year
    if no == 14:                   # 〔13.5〕 five-year cumulative reduction
        eff_tgt, eff_base, eff_by = -13.5, 0.0, PLAN_BASE
    if no == 15:                   # 〔18〕
        eff_tgt, eff_base, eff_by = -18.0, 0.0, PLAN_BASE
    if no == 4:                    # >7% a year
        eff_tgt, eff_base, eff_by = 7.0, None, None
    if no == 19:                   # >6.5 亿吨
        eff_tgt, eff_base, eff_by = 6.5, None, None
    if no == 13 and base is not None:   # 〔1〕 = plus one year over the plan
        eff_tgt, eff_base, eff_by = base + 1.0, base, base_year
    if no == 7:                    # 与GDP增长基本同步 — scored against the same year's GDP growth
        g = cqv("gdp_growth_pct", ayear) if ayear else None
        eff_tgt, eff_base, eff_by = g, None, None
    st, done = status(actual, eff_base, eff_tgt, dirn, eff_by, ayear)
    if no in NO_NUMBER:
        st, done = ("No number" if actual is not None else "Unknown"), None
    scored14[st] = scored14.get(st, 0) + 1
    if st == "Unknown":
        unknown14.append(ind["indicator"])
    rows14.append([ind["category"], ind["indicator"], ind.get("unit"),
                   "binding" if ind["binding"] else "anticipatory",
                   base, base_year, tgt if tgt is not None else (ftxt or None),
                   actual, ayear, st,
                   (NOTE_BY_NO.get(no) or ind.get("note") or "")])
    if done is not None and 0 <= done <= 200 and st != "Unknown":
        prog.append({"name": f"{ind['indicator'][:52]}", "value": done})

met_pct = scored14["Met"] / max(1, sum(scored14.values())) * 100

# ------------------------------------------------------------------ Government Work Reports
# Each annual target carries the communiqué field to read the outturn from; nothing is copied across.
GWR_DIR = {"gdp_growth_pct": "up", "cpi_change_pct": "down", "urban_new_jobs_10k": "up",
           "urban_unemp_pct": "down", "grain_output_trillion_jin": "up",
           "energy_intensity_change_pct": "down", "co2_intensity_change_pct": "down"}
gwr_rows, hits, scored_g, by_year = [], 0, 0, {}
for y in sorted(GWR):
    g = GWR[y]
    for key, t in (g.get("targets") or {}).items():
        ck = t.get("communique_key")
        tv = t.get("signed_value", t.get("value"))
        if key == "grain_output_trillion_jin":
            tv = t.get("derived_10k_tonnes")
        dirn = GWR_DIR.get(key)
        # A range target ("6%–6.5%") is met at the relevant END of the range, not at the midpoint the
        # raw file records for charting.
        if t.get("qualifier") == "range":
            tv = t.get("value_low") if dirn == "up" else t.get("value_high")
        av = cqv(ck, y) if ck else None
        hit = None
        if av is not None and tv is not None and dirn:
            hit = (av >= tv) if dirn == "up" else (av <= tv)
            scored_g += 1
            hits += 1 if hit else 0
            by_year.setdefault(y, [0, 0])
            by_year[y][0] += 1 if hit else 0
            by_year[y][1] += 1
        gwr_rows.append([y, t.get("label"), t.get("unit"),
                         tv if tv is not None else t.get("value"),
                         (t.get("qualifier") or "").replace("_", " "),
                         av, ("Met" if hit else "Miss") if hit is not None else "Unknown",
                         t.get("printed")])
hit_rate = hits / scored_g * 100 if scored_g else None
gy = sorted(by_year)

# ------------------------------------------------------------------ verdict
u_act, u_year = latest_cq("urban_share_pct")
e_cum, e_year = cumulative("energy_intensity_change_pct")
c_cum, _ = cumulative("co2_intensity_change_pct")
o13 = (FYP13.get("outcomes_2020") or {})

verdict = (
    f"China publishes its targets as a five-year plan plus an annual Government Work Report, and the "
    f"outturn in the NBS Statistical Communiqué — three separate documents, which is what makes them "
    f"scoreable. Of the 14th Five-Year Plan's <b>{len(rows14)}</b> main indicators, "
    f"<b>{sum(1 for i in (FYP14.get('indicators') or []) if i['binding'])}</b> bind the government and the rest "
    f"are anticipatory; <b>{sum(v for k, v in scored14.items() if k != 'Unknown')}</b> have a measured "
    f"actual to score against and <b>{scored14['Unknown']}</b> do not. Of those that can be scored, "
    f"<b>{scored14['Met']} are Met</b>, <b>{scored14['Track']}</b> are on the straight-line pace and "
    f"<b>{scored14['Behind']}</b> are behind it; <b>{scored14['No number']}</b> is measured but carries no "
    f"number to be scored against, because the plan deliberately printed a phrase instead. "
    + (f"Urbanisation has reached <b>{u_act:.2f}%</b> ({u_year}) against a 65% target. " if u_act else "")
    + (f"Energy intensity is <b>{e_cum:.1f}%</b> below 2020 against a 13.5% five-year cut, and carbon intensity "
       f"<b>{c_cum:.1f}%</b> against 18% — both derived by compounding the annual falls the communiqué prints. "
       if e_cum and c_cum else "")
    + (f"On the annual promises, <b>{hits} of {scored_g}</b> Government Work Report targets from "
       f"{gy[0]}–{gy[-1]} were hit on the communiqué's own numbers — a <b>{hit_rate:.0f}%</b> hit rate. "
       if hit_rate is not None else "")
    + (f"The 13th plan's own closing assessment, published by the NDRC, states that all "
       f"<b>{o13.get('indicators_stated')}</b> of its main indicators were achieved, 13 of them early; that claim "
       f"is reproduced below in the NDRC's words rather than re-scored here, because no machine-readable outcome "
       f"table for it exists." if o13 else ""))

bl = [
    B.verdict("Promised versus delivered", verdict),
    B.kpis([k for k in [
        B.kpi("Plan indicators", str(len(rows14)), asof="14th FYP, 2021–2025"),
        B.kpi("Binding", str(sum(1 for i in (FYP14.get('indicators') or []) if i["binding"]))),
        B.kpi("With a measured actual", str(sum(v for k, v in scored14.items() if k != "Unknown"))),
        B.kpi("Met", str(scored14["Met"])),
        B.kpi("On pace", str(scored14["Track"])),
        B.kpi("Behind pace", str(scored14["Behind"]), invert=True),
        B.kpi("Plan set no number", str(scored14["No number"])),
        B.kpi("No machine-readable actual", str(scored14["Unknown"])),
        B.kpi("Work Report targets hit", f"{hits} of {scored_g}" if scored_g else None,
              asof=f"{gy[0]}–{gy[-1]}" if gy else None,
              delta=hit_rate, delta_unit="% hit rate", delta_note="", delta_dp=0),
    ] if k["value"] is not None]),

    B.section("The 14th Five-Year Plan scorecard, 2021–2025",
              "The plan's own 专栏1 table: twenty indicators in five categories, each with the 2020 base and the "
              "2025 target the State Council published, and the 属性 column that says whether the target binds. "
              "The actual column is the latest value the NBS Statistical Communiqué measures for the same thing — "
              "no outcome is stored with the target, so the two can never silently drift into agreement. "
              + PACING),
    B.table("14th Five-Year Plan main indicators",
            ["Category", "Indicator", "Unit", "Type", "2020 base", "Base year", "2025 target",
             "Latest actual", "As of", "Status", "Note"],
            rows14, fmt=["s", "s", "s", "tag", "n", "s", "n", "n", "s", "tag", "s"], width="g1",
            foot="Transcribed from the plan outline's image table on gov.cn (there is no machine-readable "
                 "version) and reconciled against the printed count of 20 indicators in 5 categories. "
                 "〔x〕 in the plan means a five-year cumulative; '>x' a floor; '<x' a ceiling; a phrase such as "
                 "'与GDP增长基本同步' means the plan deliberately set no number."),
]
if prog:
    prog.sort(key=lambda d: -d["value"])
    bl.append(B.rank("Distance covered from the 2020 base to the 2025 target", prog, unit="%", width="g1",
                     note="Derived. 100% is the target reached. For a ceiling or a reduction target the "
                          "direction is already built in, so above 100% still means delivered — read each row "
                          "against its unit in the table above."))

if unknown14:
    bl.append(B.table("Plan indicators with no machine-readable actual",
                      ["Indicator", "Why"],
                      [[n, "The NBS Statistical Communiqué does not publish this measure as a figure; "
                            "the plan's mid-term evaluation to the NPC Standing Committee is a narrative and "
                            "prints no indicator table."] for n in unknown14],
                      fmt=["s", "s"], width="g1",
                      foot=f"{len(unknown14)} of {len(rows14)} indicators. They are left Unknown rather than "
                           f"estimated from a related series."))

# ------------------------------------------------------------------ the annual promises
if gwr_rows:
    bl += [
        B.section("The annual promises: Government Work Report targets versus the outturn",
                  "Every March the Premier reads the year's 主要预期目标 to the National People's Congress. Each "
                  "target below is the sentence as printed, matched to the field in the following February's NBS "
                  "communiqué that measures the same thing. A growth or output target is Met when the outturn is "
                  "at or above it; an inflation, unemployment or intensity target when the outturn is at or below."),
        B.bar("Targets hit and missed, by year", gy,
              [B.s("Hit", [by_year[y][0] for y in gy], "#38c793"),
               B.s("Missed", [by_year[y][1] - by_year[y][0] for y in gy], "#ef3340")],
              unit="targets", width="g2", height=260, x_every=1,
              note="Only targets with a matching communiqué measure are scored. The budget deficit ratio and the "
                   "registered-unemployment target have no communiqué counterpart and are shown in the table "
                   "below without a score."),
        B.table("Government Work Report targets, 2019 onward",
                ["Year", "Target", "Unit", "Value", "Form", "Outturn", "Result", "As printed"],
                list(reversed(gwr_rows)), fmt=["s", "s", "s", "n", "s", "n", "tag", "s"], width="g1",
                foot="The 2020 report set no GDP growth target at all — it says so explicitly, and the row is "
                     "therefore absent rather than blank. The most recent report's targets have no outturn yet."),
    ]

# ------------------------------------------------------------------ the 13th plan
if FYP13.get("indicators"):
    o_by_no = {i["no"]: i.get("text") for i in (o13.get("items") or [])}
    rows13 = [[i["no"], i["category"], i.get("sub_zh") or "", i["indicator"], i.get("unit"),
               "binding" if i["binding"] else "anticipatory", i.get("base_2015"), i.get("target_2020"),
               i.get("five_year_text"), (o_by_no.get(i["no"]) or "")[:420]]
              for i in FYP13["indicators"]]
    bl += [
        B.section("The plan before it: the 13th Five-Year Plan, 2016–2020",
                  "The previous plan's twenty-five main indicators, and the NDRC's own closing assessment of each. "
                  "The assessment is narrative — the NDRC publishes no indicator-by-indicator outcome table — so "
                  "its text is reproduced rather than converted into a score this platform invented."),
        B.kpis([B.kpi("Main indicators", str(o13.get("indicators_stated") or len(rows13))),
                B.kpi("Stated achieved", str(o13.get("indicators_stated") or "—"),
                      asof="NDRC closing assessment"),
                B.kpi("Stated achieved early", "13", asof="NDRC closing assessment")]),
        B.html(f"<blockquote>{o13.get('headline_quote', '')}</blockquote>"
               f"<p class='mut'>— {o13.get('publisher')}, <a href='{o13.get('source_url')}' target='_blank' "
               f"rel='noopener'>{o13.get('title')}</a></p>") if o13.get("headline_quote") else None,
        B.table("13th Five-Year Plan main indicators and the NDRC's assessment",
                ["No.", "Category", "Sub-indicator", "Indicator", "Unit", "Type", "2015 base",
                 "2020 target", "Five-year form", "NDRC's closing assessment"],
                rows13, fmt=["int", "s", "s", "s", "s", "tag", "n", "n", "s", "s"], width="g1",
                foot="Transcribed from the plan outline's image table (专栏2) on gov.cn; 25 numbered indicators "
                     "across 4 categories, several split into named sub-indicators, which is why the table has "
                     f"{len(rows13)} rows. The assessment column is the NDRC's published text, truncated."),
    ]
    bl = [b for b in bl if b is not None]

if BRIDGE:
    bl += [
        B.section("The one hard bridge between the two plans",
                  "Four indicators appear in both plan tables, and the 14th plan's printed 2020 base <i>is</i> an "
                  "official statement of what the 13th plan's 2020 target actually delivered. That comparison is "
                  "the only place where one official document scores another."),
        B.table("13th plan target versus the 14th plan's printed 2020 base",
                ["Indicator", "13th plan 2020 target", "14th plan 2020 base", "Unit", "Result"],
                [[b.get("indicator_zh"), b.get("fyp13_target_2020"), b.get("fyp14_base_2020"),
                  b.get("unit"), "Met" if b.get("met") else "Miss"] for b in BRIDGE],
                fmt=["s", "n", "n", "s", "tag"], width="g2"),
    ]

# ------------------------------------------------------------------ the measured series
SERIES = [("gdp_growth_pct", "GDP growth", "#ef3340", "%"),
          ("disp_income_real_growth_pct", "Per-capita disposable income, real growth", "#38c793", "%"),
          ("cpi_change_pct", "Consumer price inflation", "#f0a832", "%"),
          ("urban_unemp_pct", "Surveyed urban unemployment rate", "#39a0ed", "%")]
lines = []
base_y = [y for y in CQY]
for f, lab, col, un in SERIES:
    pts, u = cq_series(f)
    if pts:
        lines.append(B.s(lab, align(pts, base_y), col))
if lines:
    bl += [B.section("The measured series behind the targets",
                     "Everything here is the NBS Statistical Communiqué's own annual figure — the document the "
                     "targets above are scored against."),
           B.line("The four headline annual targets, as measured", base_y, lines,
                  unit="%", width="g2", height=280, x_every=1)]
for f, lab, col, un in [("urban_share_pct", "Urbanisation rate (permanent residents)", "#a78bfa", "%"),
                        ("rd_pct_gdp", "R&D expenditure as a share of GDP", "#22d3ee", "%")]:
    pts, u = cq_series(f)
    if pts:
        bl.append(B.line(lab, [p["t"] for p in pts], [B.s(lab, [p["v"] for p in pts], col)],
                         unit=u or un, width="g2", height=240, zero=False, x_every=1,
                         note=cq_quote(f)))
jobs, ju = cq_series("urban_new_jobs_10k")
grain, gu = cq_series("grain_output_10k_t")
if jobs:
    bl.append(B.bar("New urban jobs created", [p["t"] for p in jobs],
                    [B.s("New urban jobs", [p["v"] for p in jobs], "#38c793")],
                    unit=ju or "people", width="g2", height=240, stacked=False, x_every=1,
                    note="The Government Work Report's floor has been 11 or 12 million a year; the outturn has "
                         "cleared it every year in this window."))
if grain:
    bl.append(B.line("Grain output", [p["t"] for p in grain],
                     [B.s("Grain output", [p["v"] for p in grain], "#f0a832")],
                     unit=gu or "tonnes", width="g2", height=240, zero=False, x_every=1,
                     note="The plan's indicator is production capacity of over 650 million tonnes; this is "
                          "measured output, the closest published proxy."))
ei, _ = cq_series("energy_intensity_change_pct")
ci, _ = cq_series("co2_intensity_change_pct")
if ei:
    ey = [p["t"] for p in ei]
    cum_e, cum_c, a, b = [], [], 1.0, 1.0
    em = {p["t"]: p["v"] for p in ei}
    cm = {p["t"]: p["v"] for p in ci}
    for y in ey:
        if int(y) <= PLAN_BASE:
            cum_e.append(None); cum_c.append(None); continue
        a *= (1 + em.get(y, 0) / 100.0)
        b *= (1 + cm.get(y, 0) / 100.0)
        cum_e.append((a - 1) * 100); cum_c.append((b - 1) * 100)
    bl.append(B.line("Energy and carbon intensity: annual fall, and the five-year cumulative", ey,
                     [B.s("Energy intensity, annual change", [p["v"] for p in ei], "#ef3340"),
                      B.s("CO₂ intensity, annual change", align(ci, ey), "#f0a832"),
                      B.s("Energy intensity, cumulative from 2020 (derived)", cum_e, "#39a0ed"),
                      B.s("CO₂ intensity, cumulative from 2020 (derived)", cum_c, "#38c793")],
                     unit="%", width="g2", height=280, x_every=1,
                     note="The plan sets these as five-year cumulative cuts of 13.5% and 18%. The communiqué only "
                          "ever prints the annual change, so the cumulative lines are derived here by compounding "
                          "them from 2021 — and the NBS excludes feedstock energy and non-fossil consumption from "
                          "its energy-intensity measure, which the plan's target does not restate."))

CHK = TG.get("checks") or []
write_web("targets", extra={"blocks": bl},
          coverage={"start": "2016", "end": str(max([int(y) for y in list(GWR) + CQY] or [PLAN_END]))},
          sources=sources("cn_targets", "cn_communique"),
          notes=[
              "Targets are the State Council's own published documents: the 14th and 13th Five-Year Plan outlines "
              "and the annual Government Work Reports, all from gov.cn. Outcomes come only from the NBS annual "
              "Statistical Communiqué. The two are landed in separate files and joined here by an explicit field "
              "map, so no target can acquire an outcome by accident.",
              "Both plan indicator tables are published on gov.cn only as images inside the plan outline; they are "
              "transcribed and reconciled against the printed indicator counts (20 in 5 categories, 25 in 4).",
              "Met / Track / Behind is DERIVED by simple linear pacing from the published base to the published "
              "target. The plans set no path, only an endpoint; the straight line is this platform's assumption.",
              f"{len(unknown14)} of {len(rows14)} plan indicators have no machine-readable actual and are scored "
              f"Unknown: " + "; ".join(unknown14) + ". Nothing is estimated for them.",
              "The R&D-growth, doctors-per-1,000 and cumulative-intensity actuals are derived from communiqué "
              "figures and are labelled as such in the table's Note column.",
              "No official mid-plan progress table exists for the 14th plan: the 2023 mid-term evaluation report "
              "to the NPC Standing Committee is a narrative and prints no indicator values.",
          ] + [f"Raw check: {c}" for c in CHK] + [f"Not available: {n}" for n in NA])
ckpt_mark("build_targets", rows=len(rows14) + len(gwr_rows))
print(f"  targets: {len(bl)} blocks | FYP14 {scored14} | GWR {hits}/{scored_g} hits "
      f"({hit_rate:.0f}%) | unknown={len(unknown14)}")
