"""Languages tab (China) -- what official sources say: Putonghua penetration (MoE / State Language
Commission), the 2000 national language survey, dialect areas, the languages and scripts of the 56
groups (NEAC pages), language families, and -- because the census asks no language question -- the
ethnic-group populations as the only official proxy for speakers. Literacy from cn_literacy when landed."""
import sys, os, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import sources, notes, raw_data
from cn_lib import prov_en, MAINLAND
from common import write_web, ckpt_mark
import blocks as B

P = raw_data("cn_putonghua", {}) or {}
L = raw_data("cn_ethnic_languages", {}) or {}
E20 = raw_data("cn_ethnic_2020", {}) or {}
LIT = raw_data("cn_literacy", {}) or {}
if not P and not L:
    raise SystemExit("  languages: no language raw yet — run the language fetchers")
FAM_EN = {"汉藏语系": "Sino-Tibetan", "阿尔泰语系": "Altaic (Mongolic, Turkic, Tungusic)", "南亚语系": "Austroasiatic",
          "南岛语系": "Austronesian", "印欧语系": "Indo-European", None: "not stated on the official page"}
rate = sorted([r for r in P.get("putonghua_rate", []) if r.get("scope") == "national"], key=lambda r: r["year"])
tgt = next((r for r in P.get("targets", []) if r.get("scope") == "national"), None)
dist = next((r for r in P.get("province_distribution_2020", []) if r.get("provinces_above_85") is not None), {})
s2000 = {r.get("cut"): r for r in P.get("survey2000_breakdown", []) if r.get("cut") != "all"}
s2000["all"] = next((r for r in P.get("survey2000_breakdown", []) if "汉语方言" in (r.get("metric_zh") or "")), None)   # Han-dialect ability
urban2000 = next((r for r in P.get("putonghua_rate", []) if r.get("scope") == "urban"), None)
poor2020 = next((r for r in P.get("putonghua_rate", []) if r.get("scope") == "region"), None)
dial = [r for r in P.get("dialect_area_2000", [])]
counts = next((r for r in P.get("language_counts", []) if r.get("languages_phrase")), {})
groups = L.get("ethnic_groups", [])
pop20 = {r["ethnic_zh"]: r for r in E20.get("national_ethnic", [])}
by_fam = collections.Counter(); by_fam_pop = collections.Counter()
for g in groups:
    by_fam[g.get("language_family")] += 1
    if g["name_zh"] != "汉族": by_fam_pop[g.get("language_family")] += (pop20.get(g["name_zh"], {}).get("total") or 0)
r20 = next((r for r in rate if r["year"] == 2020), None); r00 = next((r for r in rate if r["year"] == 2000), None)
gaps = L.get("gaps", [])

verdict = (
    (f"Putonghua — standard Mandarin — is spoken by <b>{r20['value_pct']:.2f}%</b> of the population ({r20['year']}), up from "
     f"<b>{r00['value_pct']:.2f}%</b> in the {r00['year']} national language survey" if r20 and r00 else "")
    + (f"; the state's target is <b>{tgt['value_pct']:.0f}%</b> by {tgt['target_year']}." if tgt else ".")
    + (f" Penetration is uneven: <b>{dist['provinces_above_85']}</b> provinces are above 85%, <b>{dist['provinces_below_80']}</b> below 80%, "
       f"the lowest under {dist['lowest_province_pct_below']}%" if dist else "")
    + (f", and in the deeply impoverished western areas it was <b>{poor2020['value_pct']:.2f}%</b> in 2020." if poor2020 else ".")
    + (f" In the only national language survey ({r00['year']}), <b>{s2000['all']['value_pct']:.2f}%</b> could communicate in a Han dialect and "
       f"<b>{next((x['value_pct'] for x in P['survey2000_breakdown'] if '少数民族' in x['metric_zh']), 0):.2f}%</b> in a minority language, "
       f"but only <b>{s2000['at home']['value_pct']:.2f}%</b> used Putonghua most at home." if s2000.get("all") and s2000.get("at home") else "")
    + (f" Officially, the 56 ethnic groups use \"{counts.get('languages_phrase')}\" (nearly a hundred languages) in "
       f"<b>five families</b> with \"{counts.get('scripts_phrase')}\" (about thirty scripts) in use." if counts else "")
    + " The census asks no language question, so no official count of speakers per language exists: the size of each ethnic "
      "group is the only official proxy, and it is shown here as such.")

kp = []
if r20: kp.append(B.kpi("Speak Putonghua", f"{r20['value_pct']:.2f}", unit="%", asof=str(r20["year"])))
if r00: kp.append(B.kpi("Spoke Putonghua", f"{r00['value_pct']:.2f}", unit="%", asof=f"{r00['year']} survey"))
if tgt: kp.append(B.kpi("Target", f"{tgt['value_pct']:.0f}", unit="%", asof=f"by {tgt['target_year']}"))
if dist: kp += [B.kpi("Provinces above 85%", str(dist["provinces_above_85"]), asof="2020"), B.kpi("Provinces below 80%", str(dist["provinces_below_80"]), asof=f"lowest under {dist['lowest_province_pct_below']}%")]
if s2000.get("all"): kp.append(B.kpi("Speak a Han dialect", f"{s2000['all']['value_pct']:.1f}", unit="%", asof="2000 survey"))
mlang = next((x for x in P.get("survey2000_breakdown", []) if "少数民族" in x.get("metric_zh", "")), None)
if mlang: kp.append(B.kpi("Speak a minority language", f"{mlang['value_pct']:.2f}", unit="%", asof="2000 survey"))
if groups: kp.append(B.kpi("Language families", str(len([f for f in by_fam if f])), asof=f"{len(groups)} groups; {len(gaps)} pages silent on language"))

bl = [B.verdict("Nearly a hundred languages, one standard", verdict), B.kpis(kp),
      B.section("Putonghua", "The State Language Commission's penetration rate (share of people able to communicate in Putonghua), "
                             "as published by the Ministry of Education and the State Council; each value carries its quoted sentence in the raw file.")]
if rate:
    yrs = [str(r["year"]) for r in rate] + ([str(tgt["target_year"])] if tgt else [])
    bl.append(B.line("Putonghua penetration rate", yrs,
                     [B.s("Published rate", [r["value_pct"] for r in rate] + ([None] if tgt else []), "#ef3340"),
                      B.s("Target", [None] * (len(rate) - 1) + [rate[-1]["value_pct"]] + ([tgt["value_pct"]] if tgt else []), "#94a3b8")],
                     unit="%", width="g2", height=280, zero=False, x_every=1,
                     note="Three published national observations (2000 survey; 2012; 2020) and the 2025 target — there is no annual series."))
brk = []
if urban2000 and r00: brk += [("Urban residents", urban2000["value_pct"]), ("All residents", r00["value_pct"])]
for cut, lab in (("age 15-29", "Aged 15–29"), ("age 60-69", "Aged 60–69"), ("tertiary+", "Tertiary educated"), ("no schooling", "No schooling"), ("at work", "Use it most at work"), ("at home", "Use it most at home")):
    if s2000.get(cut): brk.append((lab, s2000[cut]["value_pct"]))
if brk:
    bl.append(B.rank("Who could speak Putonghua, 2000 survey", [{"name": n, "value": v} for n, v in brk], unit="%", width="g2",
                     note="The 1999–2001 survey of 470,000 people is the only national language survey ever published."))
dv = [r for r in dial if r.get("value_pct") is not None]
if dv:
    bl.append(B.rank("Putonghua ability by Han dialect area, 2000", [{"name": r["dialect_area_en"], "value": r["value_pct"]} for r in sorted(dv, key=lambda r: -r["value_pct"])],
                     unit="%", width="g2", note=("Areas without a published figure: " + ", ".join(r["dialect_area_en"] for r in dial if r.get("value_pct") is None) + ".") if len(dv) < len(dial) else None))
if poor2020 or [r for r in P.get("putonghua_rate", []) if r.get("scope", "").startswith("province")]:
    rows = [[r.get("area_en"), r.get("year"), r.get("value_pct"), r.get("metric_zh")] for r in P.get("putonghua_rate", []) if r.get("scope") not in ("national",)]
    bl.append(B.table("Every sub-national Putonghua figure found in official releases", ["Area", "Year", "%", "Metric (as published)"], rows,
                      fmt=["s", "int", "d2", "s"], width="g1",
                      foot="Provincial penetration rates are not published as a table; these are the only official sub-national figures located."))
if groups:
    fam_items = [{"name": FAM_EN.get(f, f), "value": v} for f, v in by_fam_pop.most_common() if v]
    bl += [B.section("The languages of the 56 groups",
                     "Language, family and scripts as stated on the State Ethnic Affairs Commission's official page for each group, "
                     "with the 2020 census population of the group. Population is a proxy for potential speakers — many members of a "
                     "group speak Chinese, and the census does not ask."),
           B.donut("Minority population by language family (proxy), 2020", fam_items, center=f"{sum(by_fam_pop.values())/1e6:.0f}m", center_sub="55 minorities", width="g2",
                   note="Population of the groups whose official language belongs to each family; not a count of speakers."),
           B.rank("Largest groups, with their language (proxy for speakers), 2020",
                  [{"name": f"{g['name_en']} · {g.get('language_zh') or '—'}", "value": pop20.get(g["name_zh"], {}).get("total")}
                   for g in sorted([g for g in groups if g["name_zh"] != "汉族"], key=lambda g: -(pop20.get(g["name_zh"], {}).get("total") or 0))[:15]],
                  unit="people", width="g2"),
           B.table("All 56 groups", ["Group", "中文", "Language", "Family", "Branch", "Scripts named on the page", "Population 2020"],
                   [[g["name_en"], g["name_zh"], g.get("language_zh"), FAM_EN.get(g.get("language_family"), g.get("language_family")), g.get("language_branch"),
                     ", ".join(g.get("scripts") or []) or None, pop20.get(g["name_zh"], {}).get("total")]
                    for g in sorted(groups, key=lambda g: -(pop20.get(g["name_zh"], {}).get("total") or 0))],
                   fmt=["s", "s", "s", "s", "s", "s", "int"], width="g1",
                   foot=f"Fields are parsed from the NEAC page text (family sentences such as '壮语属汉藏语系壮侗语族壮傣语支'); scripts are terms present on the page, "
                        f"not a curated list. {len(gaps)} group pages do not state a language or family and are left blank rather than filled from elsewhere.")]
# ---- literacy (census tables 1-9 of 2010, HTML; 1-7 of 2020, transcribed), plus the communiqué rate
from cn_lib import prov_key
def _key(r): return r.get("region_key") or r.get("key") or prov_key(r.get("region_zh") or r.get("name_zh") or r.get("region_en") or r.get("name_en"))
lit20 = [r for r in (LIT.get("by_region_2020") or []) if _key(r) in MAINLAND]
lit10 = [r for r in ((LIT.get("by_region_2010") or {}).get("total") or []) if _key(r) in MAINLAND]
cq = LIT.get("national_rate_communique") or {}
n20 = LIT.get("national_2020") or {}
if lit20 or lit10:
    rows = lit20 or lit10; yr = "2020" if lit20 else "2010"
    m10 = {_key(r): r.get("illiterate_pct_total") for r in lit10}
    worst = sorted(rows, key=lambda r: -(r.get("illiterate_pct_total") or 0))[:10]
    bl += [B.section("Literacy", (f"The census counts people aged 15 and over who cannot read. Nationally the illiteracy rate fell from "
                                  f"<b>{cq.get('illiterate_rate_pct_2010')}%</b> (2010) to <b>{cq.get('illiterate_rate_pct')}%</b> (2020) on the "
                                  f"communiqué's whole-population base; on the tabulation's own 15-and-over base it is "
                                  f"<b>{n20.get('illiterate_pct_total')}%</b> — the two denominators are stated, not reconciled." if cq else
                                  "Illiterate population aged 15 and over as a share of that age group, by province.")),
           B.kpis([k for k in [
               B.kpi("Illiteracy rate", f"{cq.get('illiterate_rate_pct')}", unit="%", asof="2020, whole population (communiqué)") if cq else None,
               B.kpi("Illiteracy rate, aged 15+", f"{n20.get('illiterate_pct_total')}", unit="%", asof="2020, tabulation base") if n20 else None,
               B.kpi("Illiteracy rate", f"{cq.get('illiterate_rate_pct_2010')}", unit="%", asof="2010, whole population") if cq else None,
               B.kpi("Illiterate people", f"{(n20.get('illiterate_total') or 0)/1e6:.1f}", unit="m", asof="aged 15+, 2020") if n20 else None,
               B.kpi("Highest province", prov_en(_key(worst[0])), asof=f"{worst[0].get('illiterate_pct_total')}% of 15+, {yr}") if worst else None,
           ] if k]),
           B.rank(f"Illiteracy rate by province, {yr}", [{"name": prov_en(_key(r)), "value": r.get("illiterate_pct_total")} for r in sorted(rows, key=lambda r: -(r.get("illiterate_pct_total") or 0))],
                  unit="%", width="g2", height=560),
           B.bar(f"Women and men who cannot read, ten highest provinces, {yr}", [prov_en(_key(r)) for r in worst],
                 [B.s("Women", [r.get("illiterate_pct_female") for r in worst], "#ef3340"), B.s("Men", [r.get("illiterate_pct_male") for r in worst], "#39a0ed")],
                 unit="%", width="g2", height=320, stacked=False, note="Female illiteracy exceeds male in every province.")]
    if lit20 and lit10:
        d = sorted([{"name": prov_en(_key(r)), "value": (r.get("illiterate_pct_total") or 0) - (m10.get(_key(r)) or 0)} for r in lit20 if m10.get(_key(r)) is not None], key=lambda x: x["value"])
        bl.append(B.rank("Change in illiteracy rate 2010→2020", d, unit="pp", width="g2", height=560, note="Negative is improvement; both years on the 15-and-over tabulation base."))
write_web("languages", extra={"blocks": bl}, coverage={"start": str(rate[0]["year"]) if rate else "2000", "end": str(rate[-1]["year"]) if rate else "2020"},
          sources=sources("cn_putonghua", "cn_ethnic_languages", "cn_ethnic_2020", "cn_literacy"),
          notes=["China's census does not ask about language; there is no official count of speakers by language or dialect. Putonghua "
                 "penetration is the State Language Commission's survey-based rate; the 2000 survey is the only full national language survey.",
                 "Ethnic-group languages are as stated on each group's official NEAC page; population is a proxy for potential speakers, not a measure of use."]
                + notes("cn_putonghua")[:1])
ckpt_mark("build_languages", rows=len(groups))
