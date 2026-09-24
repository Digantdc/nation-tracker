"""Population tab — who actually lives in Singapore, and how that has changed over twenty years."""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

S = u.all_series("society_population")
REG = json_areas = None
Y0 = 2005


def pick(*needles, exclude=()):
    for n in needles:
        nl = n.lower()
        for k, v in S.items():
            kl = k.lower()
            if nl in kl and not any(x.lower() in kl for x in exclude):
                return v
    return None


def C(name, **kw):
    return pick(f"core_indicators / {name} /", **kw)


tot = C("Total Population")
res = C("Resident Population", exclude=("growth",))
cit = C("Singapore Citizen Population")
pr = C("Permanent Resident Population")
nr = C("Non-Resident Population")
growth = C("Total Population Growth")
rgrowth = C("Resident Population Growth")
dens = C("Population Density")
med_age = C("Median Age Of Resident Population")
sex_ratio = C("Sex Ratio")
oad = pick("core_indicators / Old-Age", "Old Age Support", "Dependency")

tfr = pick("births_fertility / Total Fertility Rate (TFR) /")
births = pick("births_fertility / Total Live-Births /")
cbr = pick("births_fertility / Crude Birth Rate /")
deaths = pick("Total Deaths", "Crude Death Rate")
netmig = pick("net_migration_derived")

YRS = [str(y) for y in range(Y0, u.yr(tot[-1]["t"]) + 1)]
A = lambda s: u.align(s, YRS)

PASS = [("Work Permit", "Work Permit Holders / points"), ("Migrant domestic workers", "Migrant Domestic Workers"),
        ("Long-term visit / dependant", "Long-Term Visit Pass"), ("Employment Pass", "Employment Pass Holders"),
        ("S Pass", "S Pass Holders"), ("Student Pass", "Student Pass Holders")]
pass_series, pass_mix = [], []
for lbl, needle in PASS:
    s = pick("nonresident_by_pass_type_share / " + needle)
    if s:
        pass_series.append(B.s(lbl, A(s)))
        pass_mix.append({"name": lbl, "value": s[-1]["v"]})

# ethnic mix of residents
ETH = ["Chinese", "Malays", "Indians", "Others"]
eth_mix = []
for e in ETH:
    s = pick(f"residents_by_age_ethnic_sex / Total Residents > {e} /", f"residents_by_age_ethnic_sex / {e} /")
    if s:
        eth_mix.append({"name": e, "value": s[-1]["v"]})

# age pyramid: resident totals by 5-year band, latest year
bands = {}
for k, v in S.items():
    if not k.startswith("residents_by_age_ethnic_sex"):
        continue
    label = k.split(" / ", 1)[1].replace(" / points", "")
    m = re.search(r"(\d+)\s*[-–]\s*(\d+)\s*Years$", label) or re.search(r"(\d+)\s*Years And Over$", label)
    if not m or ">" in label.replace("Total Residents >", "").strip(" >"):
        pass
    if m and label.count(">") <= 1 and "Total Residents" in label:
        bands[label.split(">")[-1].strip()] = v[-1]["v"]
pyr_lbls = sorted(bands, key=lambda b: int(re.match(r"(\d+)", b).group(1)))


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


nr_share = L(nr) / L(tot) * 100
cit_share = L(cit) / L(tot) * 100
pop_2005 = A(tot)[0]
verdict = (
    f"<b>{L(tot)/1e6:,.2f} million</b> people live in Singapore ({T(tot)}), up "
    f"<b>{(L(tot)/pop_2005-1)*100:.0f}%</b> since {YRS[0]}. Of those, <b>{L(cit)/1e6:,.2f}m</b> are citizens "
    f"(<b>{cit_share:.0f}%</b>), <b>{L(pr)/1000:,.0f}k</b> permanent residents, and <b>{L(nr)/1e6:,.2f}m</b> — "
    f"<b>{nr_share:.0f}% of everyone here</b> — are non-residents on work, student or dependant passes. "
    f"Density is <b>{L(dens):,.0f} people per km²</b>. "
    f"The resident median age has risen to <b>{L(med_age):.1f}</b>, and the total fertility rate is "
    f"<b>{L(tfr):.2f}</b> — less than half the replacement rate of 2.1, on <b>{L(births):,.0f}</b> live births "
    f"in {T(births)}. That gap between births and replacement is precisely why the non-resident share exists."
)

bl = [
    B.verdict(f"The population, {T(tot)}", verdict),
    B.kpis([
        B.kpi("Total population", V(L(tot)/1e6, 2), unit="m", asof=T(tot), delta=L(growth), delta_note="YoY"),
        B.kpi("Citizens", V(L(cit)/1e6, 2), unit="m", asof=T(cit)),
        B.kpi("Permanent residents", V(L(pr)/1000, 0), unit="k", asof=T(pr)),
        B.kpi("Non-residents", V(L(nr)/1e6, 2), unit="m", asof=T(nr),
              delta=nr_share, delta_unit="% of total", delta_note=""),
        B.kpi("Density", V(L(dens), 0), unit="/km²", asof=T(dens)),
        B.kpi("Median age", V(L(med_age)), unit="years", asof=T(med_age), invert=True),
        B.kpi("Total fertility rate", V(L(tfr), 2), asof=T(tfr)),
        B.kpi("Live births", V(L(births), 0), asof=T(births)),
    ]),

    B.section("Citizens, residents, and everyone else",
              "Singapore's headline population number contains three very different populations. The non-resident "
              "share is a policy lever, and it moves."),
    B.bar("Population by residency status", YRS,
          [B.s("Citizens", A(cit), "#ef3340"), B.s("Permanent residents", A(pr), "#f0a832"),
           B.s("Non-residents", A(nr), "#39a0ed")], unit="people", width="g2", height=290),
    B.line("Non-resident share of the population", YRS,
           [B.s("Non-residents as % of total", [None if (a is None or not b) else a/b*100
                                                for a, b in zip(A(nr), A(tot))], "#39a0ed")],
           unit="%", width="g2", height=290, area=True,
           note="The dip after 2020 is the pandemic exit of work-permit holders, and the recovery since."),
    B.line("Population growth", YRS,
           [B.s("Total population growth", A(growth), "#ef3340"),
            B.s("Resident population growth", A(rgrowth), "#39a0ed")],
           unit="%", width="g2", height=260),
    B.line("Density", YRS, [B.s("People per km²", A(dens), "#a78bfa")], unit="/km²", width="g2",
           height=260, area=True, zero=False),
]

if pass_mix:
    bl += [B.section("Who the non-residents are",
                     "SingStat publishes the non-resident population as a percentage composition by pass type."),
           B.donut("Non-residents by pass type", pass_mix, unit="%", width="g2", center=f"{L(nr)/1e6:,.2f}m"),
           B.bar("Pass-type composition over time", YRS, pass_series, unit="%", width="g2", height=280)]

bl += [
    B.section("Ageing, and the arithmetic behind it"),
    B.line("Median age of residents", YRS, [B.s("Median age", A(med_age), "#f0a832")],
           unit="years", width="g2", height=250, zero=False),
    B.line("Fertility and births", YRS,
           [B.s("Total fertility rate", A(tfr), "#ef3340")], unit="rate", width="g2", height=250, zero=False,
           note="Replacement is 2.1. Singapore has been below it since 1976 and below 1.0 since 2023."),
    # Counts (~30k) and the crude rate (~6-11 per 1,000) cannot share a y-axis — drawn together the
    # rate was a flat line on the floor. Two cards, one unit each.
    B.line("Live births", YRS, [B.s("Total live births", A(births), "#39a0ed")],
           unit="births", width="g2", height=250,
           note="SingStat's total live-births count, all residency statuses."),
]
if cbr:
    bl.append(B.line("Crude birth rate", YRS, [B.s("Live births per 1,000 population", A(cbr), "#38c793")],
                     unit="per 1,000", width="g2", height=250,
                     note="The same births measured against the size of the population — shown on its own axis "
                          "because a rate per 1,000 and a count in the tens of thousands cannot share one."))
if netmig:
    bl.append(B.line("Net migration (derived)", YRS,
                     [B.s("Net addition to the resident population from migration", A(netmig), "#22d3ee")],
                     unit="people", width="g2", height=260,
                     note="DERIVED, not an official series: resident population in year t, minus resident "
                          "population in t\u22121, minus resident natural increase in t \u2014 all three from "
                          "SingStat's population-trends table (M810001). Neither SingStat nor data.gov.sg "
                          "publishes a net-migration series, so this residual is the closest measurable "
                          "figure. It measures net additions to the RESIDENT population (citizens and "
                          "permanent residents), so it excludes movements of pass holders."))
if pyr_lbls:
    bl.append(B.bar(f"Resident population by age band, {T(tot)}", pyr_lbls,
                    [B.s("Residents", [bands[b] for b in pyr_lbls], "#39a0ed")],
                    unit="people", width="g2", height=280, stacked=False, x_every=1))
if eth_mix:
    bl.append(B.donut(f"Resident ethnic composition, {T(tot)}", eth_mix, unit="people", width="g2"))

# ---- citizenship and permanent residence granted (NPTD Population in Brief, via SingStat M810781/M810841)
CZ = u.all_series("society_citizenship") if u.have("society_citizenship") else {}
def cz(label):
    for k, v in CZ.items():
        if k.endswith(f" / {label} / points"):
            return v
    return []
if cz("Total SCs Granted"):
    CY = [p["t"] for p in cz("Total SCs Granted") if p.get("v") is not None]
    A = lambda label: u.align(cz(label), CY)
    sc, pr, cd = cz("Total SCs Granted"), cz("Total PRs Granted"), cz("Children Granted Citizenship By Descent")
    sc_tot = sum(p["v"] for p in sc if p.get("v") is not None)
    cit_now = L(cit) if cit else None
    sea_sc = A("Total SCs Granted > From Southeast Asian Countries")[-1]
    oa_sc = A("Total SCs Granted > From Other Asian Countries")[-1]
    u20_sc = A("Total SCs Granted > Aged 20 Years And Below")[-1]
    bl += [
        B.section("Citizenship and permanent residence granted",
                  f"In <b>{CY[-1]}</b> Singapore granted <b>{sc[-1]['v']:,.0f}</b> citizenships and <b>{pr[-1]['v']:,.0f}</b> "
                  f"permanent residencies, plus <b>{cd[-1]['v']:,.0f}</b> citizenships by descent to children born abroad. "
                  f"Since {CY[0]} <b>{sc_tot:,.0f}</b> citizenships have been granted"
                  + (f", equal to <b>{sc_tot / cit_now * 100:.1f}%</b> of today's citizen population" if cit_now else "")
                  + f". Of {CY[-1]}'s new citizens <b>{sea_sc:.0f}%</b> came from Southeast Asian countries and "
                  f"<b>{oa_sc:.0f}%</b> from other Asian countries, and <b>{u20_sc:.0f}%</b> were aged 20 or below. "
                  f"That three-bucket region split is the only origin breakdown published: nothing by country, "
                  f"ethnic group or month, and no figures on applications or renunciations."),
        B.kpis([k for k in [
            B.kpi("Citizenships granted", f"{sc[-1]['v']:,.0f}", asof=CY[-1],
                  delta=(sc[-1]["v"] / sc[-2]["v"] - 1) * 100 if len(sc) > 1 and sc[-2].get("v") else None, delta_note="YoY"),
            B.kpi("PRs granted", f"{pr[-1]['v']:,.0f}", asof=CY[-1],
                  delta=(pr[-1]["v"] / pr[-2]["v"] - 1) * 100 if len(pr) > 1 and pr[-2].get("v") else None, delta_note="YoY"),
            B.kpi("Citizenship by descent (children)", f"{cd[-1]['v']:,.0f}", asof=CY[-1]) if cd else None,
            B.kpi(f"Citizenships since {CY[0]}", f"{sc_tot / 1e3:,.0f}", unit="k",
                  asof=f"{sc_tot / cit_now * 100:.1f}% of citizens" if cit_now else None),
            B.kpi("New citizens from SE Asia", f"{sea_sc:.0f}", unit="%", asof=CY[-1]),
            B.kpi("New citizens from other Asia", f"{oa_sc:.0f}", unit="%", asof=CY[-1]),
            B.kpi("New PRs from SE Asia", f"{A('Total PRs Granted > From Southeast Asian Countries')[-1]:.0f}", unit="%", asof=CY[-1]),
        ] if k]),
        B.line("Citizenships and permanent residencies granted per year", CY,
               [B.s("Citizenships granted", A("Total SCs Granted"), "#ef3340"),
                B.s("PRs granted", A("Total PRs Granted"), "#f0a832"),
                B.s("Citizenship by descent (children born abroad)", A("Children Granted Citizenship By Descent"), "#94a3b8")],
               unit="persons", width="g2", height=290, x_every=1,
               note="Calendar-year counts from NPTD's Population in Brief, as republished by SingStat."),
        B.bar("New citizens by region of origin", CY,
              [B.s("Southeast Asian countries", A("Total SCs Granted > From Southeast Asian Countries"), "#38c793"),
               B.s("Other Asian countries", A("Total SCs Granted > From Other Asian Countries"), "#39a0ed"),
               B.s("Other countries", A("Total SCs Granted > From Other Countries"), "#94a3b8")],
              unit="%", width="g2", height=290, x_every=1,
              note="Share of the year's new citizens. NPTD publishes these three buckets only — no country detail."),
        B.bar("New permanent residents by region of origin", CY,
              [B.s("Southeast Asian countries", A("Total PRs Granted > From Southeast Asian Countries"), "#38c793"),
               B.s("Other Asian countries", A("Total PRs Granted > From Other Asian Countries"), "#39a0ed"),
               B.s("Other countries", A("Total PRs Granted > From Other Countries"), "#94a3b8")],
              unit="%", width="g2", height=290, x_every=1, note="Share of the year's new PRs."),
        B.bar("New citizens by age", CY,
              [B.s(lab, A(f"Total SCs Granted > {k}"), c) for k, lab, c in
               (("Aged 20 Years And Below", "20 and below", "#a78bfa"), ("Aged 21-30 Years", "21–30", "#39a0ed"),
                ("Aged 31-40 Years", "31–40", "#38c793"), ("Aged Above 40 Years", "Over 40", "#f0a832"))],
              unit="%", width="g2", height=290, x_every=1,
              note="Only those aged 21 and over join the electoral register at once."),
        B.bar("New citizens by qualification, aged 20 and over", CY,
              [B.s("Secondary and below", A("Total SCs Granted > With Secondary And Below Qualification Among Those Aged 20 Years & Over"), "#94a3b8"),
               B.s("Post-secondary", A("Total SCs Granted > With Post-Secondary Qualification Among Those Aged 20 Years & Over"), "#ef3340")],
              unit="%", width="g2", height=290, x_every=1),
    ]

bl += [
    B.section("Where they live",
              "Population by planning area lives on the <a href='#regions'>Regions</a> tab and on the "
              "<a href='#map'>3D map</a>, where it can be coloured and extruded on the ground."),
]

write_web("population", extra={"blocks": bl}, coverage={"start": YRS[0], "end": YRS[-1]},
          sources=u.sources("society_population", "society_population_area", "society_citizenship"),
          notes=["Resident = citizens plus permanent residents. Non-residents are pass holders and their dependants.",
                 "Citizenship and PR grants are NPTD Population in Brief figures (SingStat M810781/M810841): annual "
                 "totals with a three-bucket region-of-origin, age and qualification profile; nothing by country, "
                 "ethnic group or month is published.",
                 "Pass-type figures are published by SingStat as a percentage composition, not as headcounts.",
                 "Net migration is derived here (resident population change less resident natural increase, "
                 "both official SingStat series) and is labelled as such on its card \u2014 no official "
                 "net-migration series is published.",
                 "Density is SingStat's published figure, which divides the total population by Singapore's "
                 "published national land area. The Regions tab computes density per planning area from URA "
                 "Master Plan polygons instead, so the two are on different denominators."])
ckpt_mark("build_population", rows=len(YRS))
