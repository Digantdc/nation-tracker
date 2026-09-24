"""Ethnicity tab (China) -- the 56 recognised ethnic groups across two censuses: size, where they live,
change 2010→2020, age and schooling (2010), mixed households, ethnic autonomous areas.
Inputs: cn_ethnic_2010 (HTML tables), cn_ethnic_2020 (transcribed from NBS images, double-entry checked),
cn_autonomous_areas (NEAC)."""
import sys, os, re, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import sources, notes, raw_data
from cn_lib import prov_en, MAINLAND
from common import write_web, ckpt_mark
import blocks as B

E10 = raw_data("cn_ethnic_2010", {}) or {}
E20 = raw_data("cn_ethnic_2020", {}) or {}
AA = raw_data("cn_autonomous_areas", {}) or {}
pct = lambda a, b: (a / b * 100) if a is not None and b else None
TOTAL_ROWS = {"合计", "总计"}
# the 55 recognised minorities are exactly the rows the census flags as recognised nationalities, minus the Han;
# derived aggregates ("少数民族"), the unidentified and the naturalised are never counted as groups
RECOG = ({r["ethnic_zh"] for r in E20.get("national_ethnic", []) if r.get("recognised_nationality")} |
         {r["zh"] for r in E10.get("ethnic_register", []) if r.get("recognised_nationality")})
def is_minority(z): return z in RECOG and z != "汉族"

def census_view(rows):
    """rows: region_key / ethnic_zh / ethnic_en / total / male / female -> national dict, province table."""
    nat = {r["ethnic_zh"]: r for r in rows if r["region_key"] == "全国"}
    TOT = next((r["total"] for z, r in nat.items() if z in TOTAL_ROWS), None)
    HAN = nat.get("汉族", {}).get("total")
    mins = sorted([r for z, r in nat.items() if is_minority(z)], key=lambda r: -(r["total"] or 0))
    MIN = sum(r["total"] or 0 for r in mins)
    unid = sum(r["total"] or 0 for z, r in nat.items() if z.startswith("未识别"))
    natur = sum(r["total"] or 0 for z, r in nat.items() if "入籍" in z or "外国" in z)
    prov = collections.defaultdict(dict)
    for r in rows:
        if r["region_key"] != "全国": prov[r["region_key"]][r["ethnic_zh"]] = r
    prow = []
    for k in MAINLAND:
        d = prov.get(k)
        if not d: continue
        t = next((r["total"] for z, r in d.items() if z in TOTAL_ROWS), None); h = d.get("汉族", {}).get("total")
        ms = sorted([(z, r["total"] or 0) for z, r in d.items() if is_minority(z)], key=lambda x: -x[1])
        m = sum(v for _, v in ms)
        prow.append({"key": k, "en": prov_en(k), "total": t, "han": h, "minority": m, "min_pct": pct(m, t),
                     "top": [(nat.get(z, {}).get("ethnic_en") or z, v, pct(v, t)) for z, v in ms[:3]]})
    prow.sort(key=lambda r: -(r["min_pct"] or 0))
    return {"nat": nat, "TOT": TOT, "HAN": HAN, "mins": mins, "MIN": MIN, "unid": unid, "natur": natur, "prow": prow, "prov": prov}

rows10 = [r for r in E10.get("region_ethnic_sex", []) if r.get("residence") == "total"]
rows20 = list(E20.get("region_ethnic", []))
V10 = census_view(rows10) if rows10 else None
V20 = census_view(rows20) if rows20 else None
V = V20 or V10                                       # the lead census
LEAD = "2020" if V20 else "2010"
if not V:
    raise SystemExit("  ethnicity: no census rows — run the ethnicity fetchers")

# ---- residence cut (2010 only), age/schooling/sex ratio (2010 only)
res_share = {}
for res in ("urban (城市)", "town (镇)", "rural (乡村)"):
    rr = {r["ethnic_zh"]: r for r in E10.get("region_ethnic_sex", []) if r.get("residence") == res and r["region_key"] == "全国"}
    t = rr.get("合计", {}).get("total"); m = sum(r["total"] or 0 for z, r in rr.items() if is_minority(z))
    res_share[res] = pct(m, t)
groups = ["汉族"] + [r["ethnic_zh"] for r in V["mins"][:10]]
glabels = [(V["nat"].get(g) or {}).get("ethnic_en") or g for g in groups]
def band_lo(a):
    m = re.match(r"^(\d+)", str(a)); return int(m.group(1)) if m else None
age = collections.defaultdict(dict)
for r in E10.get("ethnic_age_sex", []):
    if r["age_kind"] == "band": age[r["ethnic_zh"]][band_lo(r["age"])] = r["total"]
    if r["age_kind"] == "total": age[r["ethnic_zh"]]["total"] = r["total"]
young = [pct(sum((v or 0) for k, v in age[g].items() if k != "total" and k is not None and k < 15), age[g].get("total")) for g in groups]
old = [pct(sum((v or 0) for k, v in age[g].items() if k != "total" and k is not None and k >= 65), age[g].get("total")) for g in groups]
edu = collections.defaultdict(dict)
for r in E10.get("ethnic_education_sex", []): edu[r["ethnic_zh"]][r["edu_en"]] = r["total"]
def edu_share(g, *levels):
    base = edu[g].get("Population aged 6 and over"); return pct(sum(edu[g].get(l) or 0 for l in levels), base)
tertiary = [edu_share(g, "College (3-year)", "University (bachelor)", "Postgraduate") for g in groups]
never = [edu_share(g, "Never attended school") for g in groups]
n10 = V10["nat"] if V10 else {}
sexr = [(n10[g]["male"] / n10[g]["female"] * 100) if n10.get(g, {}).get("female") else None for g in groups]

# ---- change 2010 -> 2020 by group and by province
chg = {r["ethnic_zh"]: r for r in E20.get("change_vs_2010_derived", [])}
pchg = []
if V10 and V20:
    m10 = {r["key"]: r for r in V10["prow"]}
    for r in V20["prow"]:
        o = m10.get(r["key"])
        if o and o["min_pct"] is not None and r["min_pct"] is not None:
            pchg.append({"en": r["en"], "d": r["min_pct"] - o["min_pct"], "m20": r["min_pct"], "m10": o["min_pct"],
                         "mgrow": pct(r["minority"] - o["minority"], o["minority"]), "hgrow": pct(r["han"] - o["han"], o["han"])})
    pchg.sort(key=lambda x: -x["d"])
# ---- mixed households
def mixed(rows):
    nat = next((r for r in rows if r["region_key"] == "全国"), {})
    prov = sorted([r for r in rows if r["region_key"] != "全国"], key=lambda r: -(100 - (r.get("single_pct_of_family_households") or 100)))
    return nat, prov
mh10n, mh10p = mixed([r for r in E10.get("region_mixed_households", []) if r.get("residence") == "total"])
mh20n, mh20p = mixed(E20.get("region_mixed_households", []))
mixed_pct = lambda r: (100 - r["single_pct_of_family_households"]) if r and r.get("single_pct_of_family_households") is not None else None
# ---- autonomous areas
areas = AA.get("areas") or []
lvl = collections.Counter(a.get("level_en") for a in areas)

top = V["mins"][:15]; prow = V["prow"]
verdict = (
    f"The {LEAD} census counted <b>{V['TOT']/1e9:.3f} billion</b> people on the mainland: <b>{V['HAN']/1e6:,.0f} million</b> "
    f"(<b>{pct(V['HAN'], V['TOT']):.2f}%</b>) Han and <b>{V['MIN']/1e6:,.1f} million</b> (<b>{pct(V['MIN'], V['TOT']):.2f}%</b>) in the "
    f"55 recognised minorities, led by the <b>{top[0]['ethnic_en']}</b> ({top[0]['total']/1e6:.1f}m), <b>{top[1]['ethnic_en']}</b> "
    f"({top[1]['total']/1e6:.1f}m) and <b>{top[2]['ethnic_en']}</b> ({top[2]['total']/1e6:.1f}m)."
    + (f" Since 2010 the minority population grew <b>{pct(V20['MIN'] - V10['MIN'], V10['MIN']):.1f}%</b> against <b>{pct(V20['HAN'] - V10['HAN'], V10['HAN']):.1f}%</b> for the Han, "
       f"so the Han share slipped from {pct(V10['HAN'], V10['TOT']):.2f}% to {pct(V20['HAN'], V20['TOT']):.2f}%." if V10 and V20 else "")
    + f" Minorities are concentrated: <b>{prow[0]['en']}</b> is <b>{prow[0]['min_pct']:.0f}%</b> minority, <b>{prow[1]['en']}</b> "
      f"<b>{prow[1]['min_pct']:.0f}%</b>, <b>{prow[2]['en']}</b> <b>{prow[2]['min_pct']:.0f}%</b>, while "
      f"{sum(1 for r in prow if (r['min_pct'] or 0) < 2)} provinces are under 2%."
    + (f" They are more rural — <b>{res_share['rural (乡村)']:.1f}%</b> of villagers against <b>{res_share['urban (城市)']:.1f}%</b> of city dwellers in 2010 —" if res_share.get("rural (乡村)") else "")
    + (f" and <b>{mixed_pct(mh20n):.2f}%</b> of family households now mix two or more ethnic groups"
       + (f", up from {mixed_pct(mh10n):.2f}% in 2010" if mh10n else "") + "." if mh20n else "")
    + (f" The state organises this through <b>{lvl.get('autonomous region', 0)}</b> autonomous regions, <b>{lvl.get('autonomous prefecture', 0)}</b> "
       f"autonomous prefectures and <b>{sum(v for k, v in lvl.items() if k and 'count' in k)}</b> autonomous counties and banners." if areas else ""))

kp = [B.kpi("Han", f"{pct(V['HAN'], V['TOT']):.2f}", unit="%", asof=f"Census {LEAD}"),
      B.kpi("Ethnic minorities", f"{V['MIN']/1e6:.1f}", unit="m", asof=f"{pct(V['MIN'], V['TOT']):.2f}% of people, {LEAD}"),
      B.kpi("Recognised minority groups", "55", asof="plus Han"),
      B.kpi("Largest minority", top[0]["ethnic_en"], asof=f"{top[0]['total']/1e6:.1f}m, {LEAD}"),
      B.kpi("Most-minority province", prow[0]["en"], asof=f"{prow[0]['min_pct']:.0f}% minority, {LEAD}")]
if V10 and V20: kp.append(B.kpi("Minority growth 2010→2020", f"{pct(V20['MIN'] - V10['MIN'], V10['MIN']):.1f}", unit="%", asof=f"Han {pct(V20['HAN'] - V10['HAN'], V10['HAN']):.1f}%"))
if mh20n: kp.append(B.kpi("Mixed-ethnicity households", f"{mixed_pct(mh20n):.2f}", unit="%", asof=f"of family households, 2020" + (f"; {mixed_pct(mh10n):.2f}% in 2010" if mh10n else "")))
if areas: kp.append(B.kpi("Ethnic autonomous areas", str(len(areas)), asof=f"{lvl.get('autonomous region', 0)} regions · {lvl.get('autonomous prefecture', 0)} prefectures · {len(areas) - lvl.get('autonomous region', 0) - lvl.get('autonomous prefecture', 0)} counties/banners"))

bl = [B.verdict("Fifty-six peoples, two censuses", verdict), B.kpis(kp),
      B.section("Who is counted, and how many",
                f"Population by ethnic group as tabulated by the {LEAD} census. 'Unidentified' and 'naturalised' are the census's "
                "own residual rows. The 2020 table was transcribed from the NBS's published image and reconciles to its printed "
                "totals on every row and column."),
      B.donut(f"Population by ethnic group, {LEAD}", [
          {"name": "Han", "value": V["HAN"], "color": "#ef3340"}, {"name": "55 minorities", "value": V["MIN"], "color": "#39a0ed"},
          {"name": "Unidentified", "value": V["unid"], "color": "#94a3b8"}, {"name": "Naturalised foreigners", "value": V["natur"], "color": "#f0a832"}],
          center=f"{V['TOT']/1e9:.2f}bn", center_sub=f"people, {LEAD}", width="g2"),
      B.rank(f"The fifteen largest minorities, {LEAD}", [{"name": r["ethnic_en"], "value": r["total"]} for r in top], unit="people", width="g2")]
if chg:
    fast = sorted([c for c in chg.values() if is_minority(c["ethnic_zh"]) and (c.get("pop_2010") or 0) >= 100000], key=lambda c: -(c["pct_change"] or 0))
    bl += [B.section("2010 → 2020", "Change in each group's population between the two censuses (derived from the two tabulations; "
                                   "groups under 100,000 in 2010 are left out of the ranking because small bases swing wildly)."),
           B.rank("Fastest-growing groups, 2010→2020", [{"name": c["ethnic_en"], "value": c["pct_change"]} for c in fast[:12]], unit="%", width="g2"),
           B.rank("Slowest-growing and shrinking groups, 2010→2020", [{"name": c["ethnic_en"], "value": c["pct_change"]} for c in fast[-12:][::-1]], unit="%", width="g2")]
bl += [B.section("Where they live",
                 f"Share of each province's population belonging to a minority ({LEAD}), and its three largest minority groups. "
                 "Five provinces are autonomous regions named for a minority (Inner Mongolia, Guangxi, Tibet, Ningxia, Xinjiang)."),
       B.rank(f"Minority share of the population by province, {LEAD}", [{"name": r["en"], "value": r["min_pct"]} for r in prow], unit="%", width="g2", height=560)]
if pchg:
    bl.append(B.rank("Change in minority share, 2010→2020", [{"name": r["en"], "value": r["d"]} for r in pchg], unit="pp", width="g2", height=560,
                     note="Percentage-point change; a rising share can come from faster minority growth or Han out-migration."))
if res_share.get("rural (乡村)"):
    bl.append(B.bar("Minority share by type of settlement, 2010", ["Cities (城市)", "Towns (镇)", "Villages (乡村)"],
                    [B.s("Minority share", [res_share["urban (城市)"], res_share["town (镇)"], res_share["rural (乡村)"]], "#39a0ed")],
                    unit="%", width="g2", height=240, stacked=False, note="The 2020 settlement cuts were not transcribed."))
bl.append(B.table(f"Every province, {LEAD}", ["Province", "Population", "Han %", "Minority %", "Largest minority", "%", "Second", "%", "Third", "%"] + (["Minority % 2010", "Minority growth %", "Han growth %"] if pchg else []),
                  [[r["en"], r["total"], pct(r["han"], r["total"]), r["min_pct"]] + sum(([t[0], t[2]] for t in r["top"][:3]), []) + [None] * (6 - 2 * len(r["top"][:3]))
                   + ([next(((c["m10"], c["mgrow"], c["hgrow"]) for c in pchg if c["en"] == r["en"]), (None, None, None))] and list(next(((c["m10"], c["mgrow"], c["hgrow"]) for c in pchg if c["en"] == r["en"]), (None, None, None))) if pchg else [])
                   for r in prow],
                  fmt=["s", "int", "d1", "d1", "s", "d1", "s", "d1", "s", "d1"] + (["d1", "d1", "d1"] if pchg else []), width="g1"))
if n10:
    bl += [B.section("Younger, older, schooled", "Age structure and schooling of the Han and the ten largest minorities, 2010 census "
                                                  "(the 2020 age-by-group table is an image too wide to have been transcribed yet)."),
           B.bar("Share of the group aged under 15 and 65 or over, 2010", glabels, [B.s("Under 15", young, "#38c793"), B.s("65 and over", old, "#94a3b8")], unit="%", width="g2", height=300, stacked=False),
           B.bar("Schooling, population aged 6 and over, 2010", glabels, [B.s("College or above", tertiary, "#39a0ed"), B.s("Never attended school", never, "#ef3340")], unit="%", width="g2", height=300, stacked=False),
           B.bar("Sex ratio (males per 100 females), 2010", glabels, [B.s("Males per 100 females", sexr, "#a78bfa")], unit="per 100", width="g2", height=260, stacked=False)]
if mh20p or mh10p:
    rows = mh20p or mh10p; yr = "2020" if mh20p else "2010"
    bl += [B.section("Mixed households", f"Family households whose members belong to more than one ethnic group (census table 5-3, {yr})."),
           B.rank(f"Provinces with the most mixed-ethnicity households, {yr}", [{"name": prov_en(r["region_key"]), "value": mixed_pct(r)} for r in rows[:15]], unit="%", width="g2")]
    if mh20p and mh10p:
        m10 = {r["region_key"]: mixed_pct(r) for r in mh10p}
        d = sorted([{"name": prov_en(r["region_key"]), "value": mixed_pct(r) - m10[r["region_key"]]} for r in mh20p if r["region_key"] in m10 and mixed_pct(r) is not None and m10[r["region_key"]] is not None], key=lambda x: -x["value"])
        bl.append(B.rank("Change in mixed-household share, 2010→2020", d[:15], unit="pp", width="g2"))
if areas:
    bl += [B.section("Ethnic autonomous areas", "The State Ethnic Affairs Commission's register of autonomous regions, prefectures and counties/banners, each with the groups it is named for."),
           B.table("Autonomous areas", ["Area", "Level", "Province", "Titular groups"],
                   [[a.get("name_zh"), a.get("level_en"), a.get("province_en"), ", ".join(g.get("en") or g.get("zh") for g in a.get("titular_groups") or [])] for a in areas],
                   fmt=["s", "s", "s", "s"], width="g1")]
bl.append(B.table(f"All groups, {LEAD}", ["Group", "中文", "Population", "Male", "Female", "Share %", "Males per 100 females"] + (["2010", "Change %"] if chg else []),
                  [[r["ethnic_en"], z, r["total"], r.get("male"), r.get("female"), pct(r["total"], V["TOT"]), (r["male"] / r["female"] * 100) if r.get("male") and r.get("female") else None]
                   + ([chg.get(z, {}).get("pop_2010"), chg.get(z, {}).get("pct_change")] if chg else [])
                   for z, r in sorted(V["nat"].items(), key=lambda kv: -(kv[1]["total"] or 0)) if z not in TOTAL_ROWS],
                  fmt=["s", "s", "int", "int", "int", "d2", "d1"] + (["int", "d1"] if chg else []), width="g1",
                  foot="2020 male/female are transcribed only for the largest groups; blanks mean not transcribed, not zero."))
write_web("ethnicity", extra={"blocks": bl}, coverage={"start": "2010", "end": LEAD},
          sources=sources("cn_ethnic_2010", "cn_ethnic_2020", "cn_autonomous_areas"),
          notes=["Ethnic group is the census's legal classification into the 56 recognised nationalities (民族), not self-identified ancestry. "
                 "Hong Kong, Macao and Taiwan are outside the tabulation; the 2 million servicemen are tabulated separately.",
                 "The 2020 tables are transcribed from the NBS's published images; every row and column reconciles to the printed totals (see the raw file's checks).",
                 "Between censuses no ethnic breakdown is published, so this tab has exactly two observations."] + notes("cn_ethnic_2020")[:1])
ckpt_mark("build_ethnicity", rows=len(prow))
