"""Politics tab (China) — what official data records about who holds office and who belongs to the
ruling party. There are no competitive national elections, so there is no vote share, no turnout and
no polling on this tab; that absence is the tab's first statement, not a gap in the fetch.

What there is: the National People's Congress's published composition across three convocations, the
CPPCC and the NPC Standing Committee as stated, the Communist Party's own annual statistical
communiqué 2013–2025, the State Council's 67 bodies, and the administrative map."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import sources, notes, raw_data
from common import write_web, ckpt_mark
import blocks as B

PO = raw_data("cn_politics", {}) or {}
AA = raw_data("cn_autonomous_areas", {}) or {}
E20 = raw_data("cn_ethnic_2020", {}) or {}
NPC = PO.get("npc_deputies") or {}
NPCSC = PO.get("npc_standing_committee") or {}
CPPCC = PO.get("cppcc_national_committee") or {}
CPC = (PO.get("cpc_membership") or {}).get("years") or {}
SC = PO.get("state_council") or {}
AD = PO.get("administrative_divisions") or {}
NA = PO.get("not_available") or []
WAN = 1e4

CONV = sorted(NPC, key=lambda k: int(k))          # ["12","13","14"]
CY = [str(NPC[c]["elected"]) for c in CONV]       # ["2013","2018","2023"]
LATEST = CONV[-1] if CONV else None


def nf(conv, field, key="value"):
    return ((NPC.get(conv, {}).get("fields") or {}).get(field) or {}).get(key)


def share(conv, field):
    """The published share where the source prints one, otherwise derived from the two counts."""
    s = nf(conv, field, "share_pct")
    if s is not None:
        return s, False
    v, t = nf(conv, field), nf(conv, "deputies_total")
    return ((v / t * 100) if v and t else None), True


def cf(year, field, key="value"):
    return ((CPC.get(year, {}).get("fields") or {}).get(field) or {}).get(key)


CPCY = sorted(y for y in CPC if y.isdigit())                     # 2013..2025, no 2020
CPCY_ALL = sorted(CPC, key=lambda y: (y[:4], y))                 # includes the 2021-06-05 snapshot

# ------------------------------------------------------------------ NPC composition
NPC_ROWS = [("women", "Women", "#ef3340"), ("ethnic_minority", "Ethnic minorities", "#f0a832"),
            ("workers_farmers", "Front-line workers and farmers", "#38c793"),
            ("professionals", "Professional and technical staff", "#39a0ed"),
            ("party_gov_cadres", "Party and government leading cadres", "#a78bfa"),
            ("re_elected", "Serving a further term", "#22d3ee")]
derived_shares = False
npc_series = []
for f, lab, col in NPC_ROWS:
    vals = []
    for c in CONV:
        v, der = share(c, f)
        derived_shares = derived_shares or (der and v is not None)
        vals.append(v)
    if any(v is not None for v in vals):
        npc_series.append(B.s(lab, vals, col))

npc_rows = []
for f, lab, _ in NPC_ROWS + [("returned_overseas_chinese", "Returned overseas Chinese", None),
                             ("migrant_worker_deputies", "of whom migrant workers", None)]:
    r = [lab]
    for c in CONV:
        v, _ = share(c, f)
        r += [nf(c, f), v]
    npc_rows.append(r)
npc_rows.append(["Deputies, total"] + sum(([nf(c, "deputies_total"), 100.0] for c in CONV), []))
npc_rows.append(["Electoral units returning deputies"] + sum(([nf(c, "electoral_units"), None] for c in CONV), []))

# ------------------------------------------------------------------ the derived minority comparison
cen = (E20.get("communique") or {})
cen_share = cen.get("minority_share_pct")
npc_min, _ = share(LATEST, "ethnic_minority") if LATEST else (None, None)
cpc_min = cf(CPCY[-1], "minority_10k", "share_pct") if CPCY else None

# ------------------------------------------------------------------ verdict
tot14 = nf(LATEST, "deputies_total") if LATEST else None
w14, _ = share(LATEST, "women") if LATEST else (None, None)
cad14, _ = share(LATEST, "party_gov_cadres") if LATEST else (None, None)
wf14, _ = share(LATEST, "workers_farmers") if LATEST else (None, None)
memb = cf(CPCY[-1], "members_total_10k") if CPCY else None
memb_g = cf(CPCY[-1], "members_growth_pct") if CPCY else None
fem = cf(CPCY[-1], "female_10k", "share_pct") if CPCY else None
coll = cf(CPCY[-1], "college_10k", "share_pct") if CPCY else None
orgs = cf(CPCY[-1], "grassroots_orgs_10k") if CPCY else None
newm = cf(CPCY[-1], "new_members_10k") if CPCY else None

verdict = (
    "<b>China holds no competitive national election, so there is no vote share, no turnout and no "
    "opinion polling on this tab.</b> Deputies to the National People's Congress are elected "
    "indirectly, by the people's congresses of the provinces, autonomous regions and municipalities, "
    "by the armed forces and by the Hong Kong, Macao and Taiwan electoral units; no body publishes "
    "vote counts for those elections, and no government or Party organ publishes an approval or "
    "voting-intention series. What is published, and published in detail, is <i>composition</i> — who "
    "the deputies and the Party members are — and that is what this tab shows. "
    + (f"The {LATEST}th NPC seats <b>{tot14:,.0f}</b> deputies returned by "
       f"<b>{nf(LATEST, 'electoral_units'):.0f}</b> electoral units: <b>{w14:.1f}%</b> women, "
       f"<b>{npc_min:.1f}%</b> from ethnic minorities, <b>{wf14:.1f}%</b> front-line workers and farmers, "
       f"and <b>{cad14:.1f}%</b> Party and government leading cadres. " if tot14 else "")
    + (f"The Communist Party itself reported <b>{memb*WAN/1e6:.1f} million</b> members at the end of "
       f"{CPCY[-1]} ({memb_g:+.1f}% on the year), <b>{fem:.1f}%</b> of them women and <b>{coll:.1f}%</b> "
       f"holding a college qualification or above, organised in <b>{orgs*WAN/1e6:.2f} million</b> grassroots "
       f"organisations, with <b>{newm*WAN/1e6:.2f} million</b> admitted that year. " if memb else "")
    + (f"<b>A derived comparison:</b> ethnic minorities are <b>{cen_share:.2f}%</b> of the population at the "
       f"2020 census, <b>{npc_min:.2f}%</b> of NPC deputies and <b>{cpc_min:.1f}%</b> of Party members — "
       f"over-represented in the legislature, under-represented in the Party. That ratio is computed here; "
       f"no official source publishes it." if cen_share and npc_min and cpc_min else ""))

bl = [
    B.verdict("No election to report, so here is what is reported", verdict),
    B.kpis([k for k in [
        B.kpi("NPC deputies", f"{tot14:,.0f}" if tot14 else None, asof=f"{LATEST}th NPC, elected {CY[-1]}" if CY else None),
        B.kpi("Women deputies", f"{w14:.1f}" if w14 else None, unit="%", asof=CY[-1] if CY else None),
        B.kpi("Minority deputies", f"{npc_min:.1f}" if npc_min else None, unit="%", asof=CY[-1] if CY else None),
        B.kpi("Party and government cadres", f"{cad14:.1f}" if cad14 else None, unit="%", asof=CY[-1] if CY else None,
              invert=True),
        B.kpi("CPC members", f"{memb*WAN/1e6:.1f}" if memb else None, unit="m", asof=CPCY[-1] if CPCY else None,
              delta=memb_g, delta_note="YoY"),
        B.kpi("Grassroots Party organisations", f"{orgs*WAN/1e6:.2f}" if orgs else None, unit="m",
              asof=CPCY[-1] if CPCY else None),
        B.kpi("CPPCC members", f"{(CPPCC.get('fields') or {}).get('members_total', {}).get('value'):,.0f}"
              if (CPPCC.get("fields") or {}).get("members_total") else None,
              asof=f"{CPPCC.get('convocation')}th National Committee" if CPPCC.get("convocation") else None),
        B.kpi("State Council bodies", str(len(SC.get("bodies") or [])) if SC.get("bodies") else None),
        B.kpi("Provincial-level units", str(AD.get("provincial_level_total")) if AD.get("provincial_level_total") else None),
        B.kpi("Ethnic autonomous areas", str(AA.get("total")) if AA.get("total") else None),
    ] if k["value"] is not None]),
]

if npc_series:
    bl += [
        B.section("The National People's Congress, three convocations",
                  "The NPC's Credentials Committee publishes a composition report after every election, and it is "
                  "the only quantitative record of who sits in the chamber. Deputies are not full-time "
                  "legislators: the same report classifies each one by their day job, which is why 'workers and "
                  "farmers', 'professionals' and 'leading cadres' add to most of the chamber."),
        B.bar("Composition of the National People's Congress", CY, npc_series,
              unit="% of deputies", width="g2", height=300, stacked=False, x_every=1,
              note="Shares as the Credentials Committee printed them. The categories overlap by design "
                   "(a woman deputy may also be a cadre), so they do not sum to 100."),
        B.table("Deputies by category, 12th to 14th NPC",
                ["Category"] + sum(([f"{c}th NPC ({y})", "%"] for c, y in zip(CONV, CY)), []),
                npc_rows, fmt=["s"] + ["int", "d2"] * len(CONV), width="g1",
                foot="Source: each convocation's 代表资格审查报告 on npc.gov.cn. A blank cell means that report "
                     "did not print the figure — the 12th NPC's report gives no migrant-worker count, and only "
                     "the 12th prints a college-educated share, so no trend can be drawn for either."
                     + (" Percentages not printed by the source are derived from the two counts."
                        if derived_shares else "")),
    ]

# ------------------------------------------------------------------ Standing Committee and CPPCC
if NPCSC:
    sc_rows = [[NPCSC.get(k, {}).get("label_zh"), lab, NPCSC.get(k, {}).get("count"),
                ", ".join(NPCSC.get(k, {}).get("names") or [])]
               for k, lab in (("chairman", "Chairman"), ("vice_chairpersons", "Vice-Chairpersons"),
                              ("secretary_general", "Secretary-General")) if NPCSC.get(k)]
    bl += [
        B.section("The Standing Committee, and what is not published about it",
                  "The NPC meets in full for about ten days a year; its Standing Committee is the body that "
                  "actually legislates between sessions. Its leadership is published as a roster; its total size "
                  "is not published as a figure anywhere reachable, only as a roll of names in the NPC gazette."),
        B.table(f"{NPCSC.get('convocation')}th NPC Standing Committee leadership",
                ["Office (as published)", "Office", "Count", "Names"], sc_rows,
                fmt=["s", "s", "int", "s"], width="g1",
                foot=(NPCSC.get("members_total_note") or "") +
                     f" Leadership block: {NPCSC.get('leadership_total')} people."),
    ]
if (CPPCC.get("fields") or {}):
    f = CPPCC["fields"]
    cp_rows = [[v.get("label"), v.get("value"), v.get("unit")] for k, v in f.items()]
    tot = (f.get("members_total") or {}).get("value")
    bl += [
        B.section("The CPPCC",
                  "The Chinese People's Political Consultative Conference is the united-front chamber: it advises "
                  "and does not legislate, and it is where the eight legally recognised non-Communist parties, "
                  "business, religious and professional groups are seated. Its formation article prints the "
                  "figures below and nothing else — there is no published breakdown by sector, sex or ethnicity."),
        B.donut("CPPCC National Committee: Party and non-Party members",
                [{"name": "Communist Party members", "value": (f.get("cpc_members") or {}).get("value"), "color": "#ef3340"},
                 {"name": "Non-Party members", "value": (f.get("non_cpc_members") or {}).get("value"), "color": "#39a0ed"}],
                unit="members", width="g2", center=f"{tot:,.0f}" if tot else None,
                center_sub=f"{CPPCC.get('convocation')}th National Committee",
                note="Roughly three in five members sit outside the Communist Party — the point of the chamber.")
        if (f.get("cpc_members") and f.get("non_cpc_members")) else None,
        B.table(f"{CPPCC.get('convocation')}th CPPCC National Committee, as stated",
                ["Measure", "Value", "Unit"], cp_rows, fmt=["s", "n", "s"], width="g2",
                foot=f"The {len(CPPCC.get('not_found') or [])} field(s) the formation article does not print "
                     f"({', '.join(CPPCC.get('not_found') or []) or 'none'}) are left out rather than estimated. "
                     "The 34 界别 (sectoral groups) are named in the members' list but never counted or broken "
                     "down in any published table."),
    ]
    bl = [b for b in bl if b is not None]

# ------------------------------------------------------------------ the Party
if CPCY:
    tot = [cf(y, "members_total_10k") for y in CPCY]
    bl += [
        B.section("The Communist Party of China, 2013–2025",
                  "The Organisation Department publishes a statistical communiqué on the Party every year — "
                  "membership, composition, admissions and the grassroots organisation count. With about one adult "
                  "in eleven a member, this is the largest published membership series of any political "
                  "organisation anywhere, and it is the closest thing China has to a published measure of "
                  "political participation."),
        B.line("Party membership", CPCY,
               [B.s("Members", [None if v is None else v * WAN for v in tot], "#ef3340")],
               unit="people", width="g2", height=260, x_every=1, zero=False,
               note="There is no end-2020 point: the Organisation Department published no 截至2020年12月31日 "
                    "communiqué, only a centenary snapshot dated 5 June 2021, which is not a year-end and is "
                    "therefore not spliced into this line."),
        B.line("Growth in membership and admissions", CPCY,
               [B.s("Growth in members, %", [cf(y, "members_growth_pct") for y in CPCY], "#ef3340"),
                B.s("Members admitted, millions", [None if cf(y, "new_members_10k") is None
                                                   else cf(y, "new_members_10k") * WAN / 1e6 for y in CPCY], "#39a0ed")],
               unit="% / millions", width="g2", height=260, x_every=1,
               note="Two units on one axis: the red line is the percentage growth in the stock, the blue the "
                    "number admitted that year in millions. Admissions were squeezed hard in the mid-2010s and "
                    "have been running above two million a year since 2021."),
        B.line("Who the members are", CPCY,
               [B.s("Women", [cf(y, "female_10k", "share_pct") for y in CPCY], "#ef3340"),
                B.s("Ethnic minorities", [cf(y, "minority_10k", "share_pct") for y in CPCY], "#f0a832"),
                B.s("College-educated or above", [cf(y, "college_10k", "share_pct") for y in CPCY], "#39a0ed")],
               unit="% of members", width="g2", height=270, x_every=1, zero=False,
               note="Shares as printed in each year's communiqué. The minority and college shares are missing for "
                    "the earliest years, where the communiqué printed counts only."),
        B.line("Who is being admitted", CPCY,
               [B.s("Women among new members", [cf(y, "new_female_10k", "share_pct") for y in CPCY], "#ef3340"),
                B.s("Minorities among new members", [cf(y, "new_minority_10k", "share_pct") for y in CPCY], "#f0a832"),
                B.s("Under 35 among new members", [cf(y, "new_under35_10k", "share_pct") for y in CPCY], "#38c793"),
                B.s("College-educated among new members", [cf(y, "new_college_10k", "share_pct") for y in CPCY], "#39a0ed")],
               unit="% of admissions", width="g2", height=270, x_every=1, zero=False,
               note="The intake is far younger, better educated and more female than the stock — which is how the "
                    "stock's own composition is changing."),
    ]
    AGE = [("age_le30_10k", "30 and under", "#38c793"), ("age_31_35_10k", "31–35", "#4ade80"),
           ("age_36_40_10k", "36–40", "#39a0ed"), ("age_41_45_10k", "41–45", "#22d3ee"),
           ("age_46_50_10k", "46–50", "#a78bfa"), ("age_51_55_10k", "51–55", "#f0a832"),
           ("age_56_60_10k", "56–60", "#fb923c"), ("age_ge61_10k", "61 and over", "#ef3340")]
    ay = [y for y in CPCY if cf(y, "age_le30_10k") is not None]
    if ay:
        bl.append(B.bar("Party members by age band", ay,
                        [B.s(lab, [None if cf(y, f) is None else cf(y, f) * WAN for y in ay], col)
                         for f, lab, col in AGE if any(cf(y, f) is not None for y in ay)],
                        unit="people", width="g2", height=300, x_every=1,
                        note="The communiqué's own bands. Its internal check — the bands summing to the printed "
                             "total — passes in every year landed."))
    OCC = [("occ_workers_10k", "Workers", "#ef3340"), ("occ_farmers_herders_fishers_10k", "Farmers, herders and fishers", "#38c793"),
           ("occ_professionals_10k", "Professional and technical staff", "#39a0ed"),
           ("occ_managers_10k", "Managers in enterprises and institutions", "#22d3ee"),
           ("occ_party_gov_staff_10k", "Party and government staff", "#a78bfa"),
           ("occ_students_10k", "Students", "#f0a832"), ("occ_retired_10k", "Retired", "#94a3b8"),
           ("occ_other_10k", "Other", "#64748b")]
    oy = [y for y in CPCY if cf(y, "occ_farmers_herders_fishers_10k") is not None]
    if oy:
        bl.append(B.bar("Party members by occupation", oy,
                        [B.s(lab, [None if cf(y, f) is None else cf(y, f) * WAN for y in oy], col)
                         for f, lab, col in OCC if any(cf(y, f) is not None for y in oy)],
                        unit="people", width="g2", height=300, x_every=1,
                        note="'Workers' and 'managers' are printed only from the later editions; the earlier "
                             "communiqués fold them into other categories, so those bars begin part-way along."))
    ORG = [("grassroots_committees_10k", "Grassroots Party committees", "#ef3340"),
           ("general_branches_10k", "General branches", "#39a0ed"), ("branches_10k", "Branches", "#38c793")]
    bl.append(B.bar("Grassroots Party organisations", CPCY,
                    [B.s(lab, [None if cf(y, f) is None else cf(y, f) * WAN for y in CPCY], col) for f, lab, col in ORG],
                    unit="organisations", width="g2", height=270, x_every=1,
                    note="A branch in every village, every state firm, every ministry and increasingly every "
                         "private company — the organisational layer beneath the membership number."))
    ROWS = [("members_total_10k", "Members, total", WAN, "int"),
            ("members_net_increase_10k", "Net increase", WAN, "int"),
            ("members_growth_pct", "Growth %", 1, "d1"),
            ("female_10k", "Women", WAN, "int"), ("minority_10k", "Ethnic minorities", WAN, "int"),
            ("college_10k", "College-educated or above", WAN, "int"),
            ("new_members_10k", "Admitted in the period", WAN, "int"),
            ("applicants_10k", "Applicants", WAN, "int"), ("activists_10k", "Activists", WAN, "int"),
            ("grassroots_orgs_10k", "Grassroots organisations", WAN, "int"),
            ("local_committees", "Local Party committees", 1, "int")]
    bl.append(B.table("The Party's own statistical communiqué, every edition",
                      ["As of", "Published"] + [lab for _, lab, _, _ in ROWS],
                      [[CPC[y].get("as_of"), (CPC[y].get("title") or "")[:46]] +
                       [None if cf(y, f) is None else cf(y, f) * sc for f, _, sc, _ in ROWS]
                       for y in reversed(CPCY_ALL)],
                      fmt=["s", "s"] + [k for _, _, _, k in ROWS], width="g1",
                      foot="Every edition the Organisation Department has published since 2013, including the "
                           "5 June 2021 centenary snapshot — which is dated to a day, not a year-end, and so is "
                           "listed here but excluded from the charts above."))

# ------------------------------------------------------------------ the derived representation check
if cen_share and npc_min and cpc_min:
    bl += [
        B.section("Representation of ethnic minorities: a derived comparison",
                  "Three official numbers, published by three different bodies for three different purposes, "
                  "put side by side. Nothing official compares them; this comparison is <b>derived here</b> and "
                  "the caveat matters: the census counts the whole population, the NPC counts deputies, and the "
                  "Party counts members, so the three denominators are not the same people."),
        B.bar("Ethnic-minority share: population, deputies, Party members",
              ["Population (2020 census)", f"NPC deputies ({CY[-1]})", f"CPC members ({CPCY[-1]})"],
              [B.s("Minority share", [cen_share, npc_min, cpc_min], "#f0a832")],
              unit="%", width="g2", height=250, stacked=False, x_every=1,
              note=f"Census: {cen.get('quote', '')[:80]}… Minorities are "
                   f"{npc_min - cen_share:+.2f}pp over-represented among deputies and "
                   f"{cpc_min - cen_share:+.2f}pp under-represented among Party members — both derived."),
        B.table("The three published figures behind that chart",
                ["Body", "Measure", "Minority share %", "Source"],
                [["National Bureau of Statistics", "Population, 7th national census (2020)", cen_share,
                  cen.get("url")],
                 ["National People's Congress", f"Deputies to the {LATEST}th NPC, elected {CY[-1]}", npc_min,
                  NPC.get(LATEST, {}).get("source_url")],
                 ["CPC Organisation Department", f"Party members at end-{CPCY[-1]}", cpc_min,
                  CPC.get(CPCY[-1], {}).get("source_url")]],
                fmt=["s", "s", "d2", "url"], width="g2",
                foot="The NPC report states that all 55 recognised minority nationalities have at least one "
                     "deputy in the current convocation — a floor written into the electoral law, which is why "
                     "the deputy share exceeds the population share."),
    ]

# ------------------------------------------------------------------ the executive
if SC.get("bodies"):
    order = list((SC.get("counts_by_type") or {}).keys())
    bodies = sorted(SC["bodies"], key=lambda b: (order.index(b.get("type_zh")) if b.get("type_zh") in order else 99,
                                                 b.get("name_en") or ""))
    bl += [
        B.section("The State Council",
                  "The executive. Twenty-six constituent ministries and commissions sit at the top; beneath them "
                  "are directly-subordinate agencies, public institutions and the national bureaus that report "
                  "through a ministry. The distinction is not decorative — it sets rank, budget line and who the "
                  "body answers to."),
        B.bar("State Council bodies by type",
              [t for t in (SC.get("counts_by_type") or {})],
              [B.s("Bodies", list((SC.get("counts_by_type") or {}).values()), "#ef3340")],
              unit="bodies", width="g2", height=250, stacked=False, x_every=1,
              note="Categories as the State Council's own organisation page groups them."),
        B.table("Every body of the State Council",
                ["Chinese name", "English name", "Type (as published)", "Type"],
                [[b.get("name_zh"), b.get("name_en"), b.get("type_zh"), b.get("type")] for b in bodies],
                fmt=["s", "s", "s", "s"], width="g1",
                foot=(SC.get("name_en_note") or "") + " Several bodies carry a second nameplate — the Ministry of "
                     "Education also being the State Language Commission, for instance; the organisation page's "
                     "own notes record those and they are not listed twice here."),
    ]

# ------------------------------------------------------------------ the map of authority
if AD.get("provincial_level_total") or AA.get("total"):
    lvl = AA.get("counts_by_level") or {}
    LVL_EN = {"自治区": "Autonomous regions", "自治州": "Autonomous prefectures",
              "自治县、旗": "Autonomous counties and banners"}
    bl += [
        B.section("The administrative map",
                  "Who governs where. Above the provinces there is one tier; inside five of them, and inside "
                  "twenty provinces in total, sit ethnic autonomous areas with their own statutes — the "
                  "constitutional answer to a state that is 91% Han and 9% something else."),
        B.kpis([k for k in [
            B.kpi("Provincial-level units", str(AD.get("provincial_level_total"))),
            B.kpi("Provinces", str(AD.get("provinces"))),
            B.kpi("Autonomous regions", str(AD.get("autonomous_regions"))),
            B.kpi("Municipalities", str(AD.get("municipalities"))),
            B.kpi("Special administrative regions", str(AD.get("special_administrative_regions"))),
            B.kpi("Ethnic autonomous areas", str(AA.get("total")) if AA.get("total") else None),
            B.kpi("Autonomous prefectures", str(lvl.get("自治州")) if lvl.get("自治州") else None),
            B.kpi("Autonomous counties and banners", str(lvl.get("自治县、旗")) if lvl.get("自治县、旗") else None),
        ] if k["value"] not in (None, "None")]),
    ]
    if AA.get("counts_by_province"):
        cbp = AA["counts_by_province"]
        try:
            from cn_lib import prov_en
        except Exception:
            prov_en = lambda k: k
        bl.append(B.rank("Ethnic autonomous areas by province",
                         [{"name": prov_en(k), "value": v} for k, v in
                          sorted(cbp.items(), key=lambda kv: -kv[1])],
                         unit="areas", width="g2", height=420,
                         note=f"{AA.get('total')} areas across {len(cbp)} of the 31 mainland provincial-level "
                              f"units. Yunnan alone has {max(cbp.values())}."))
    if AD.get("note"):
        bl.append(B.html(f"<p class='mut'>{AD['note']} Published wording: “{AD.get('quote', '')}”</p>"))

# ------------------------------------------------------------------ the named gaps
if NA:
    bl += [
        B.section("What official data does not record",
                  "Every entry here was checked against a named publisher page and not found. None of it is "
                  "filled from a secondary source."),
        B.table("Named gaps", ["Not available"], [[x] for x in NA], fmt=["s"], width="g1",
                foot="These bullets also feed the Home tab's gap register."),
    ]

write_web("politics", extra={"blocks": bl},
          coverage={"start": CY[0] if CY else (CPCY[0] if CPCY else "2013"),
                    "end": CPCY[-1] if CPCY else (CY[-1] if CY else "2025")},
          sources=sources("cn_politics", "cn_autonomous_areas", "cn_ethnic_2020"),
          notes=[
              "<b>China holds no competitive national election.</b> There is no vote share, no turnout, no "
              "constituency result and no opinion polling on this tab, because no official body publishes any. "
              "NPC deputies are elected indirectly by lower people's congresses; those elections' vote counts are "
              "not published. Village and township election statistics were searched for on gov.cn, npc.gov.cn "
              "and the Ministry of Civil Affairs' pages and were not found as a series.",
              "Sources are the publishers themselves: npc.gov.cn for the NPC, cppcc.gov.cn for the CPPCC, "
              "12371.cn / the Organisation Department for the Party statistics, gov.cn for the State Council and "
              "the administrative divisions.",
              "The minority-representation comparison is DERIVED: three separately published shares put side by "
              "side. Their denominators differ — the whole population, the deputies, the members — and no "
              "official source compares them.",
              "The NPC Standing Committee's total size is not published as a figure anywhere reachable, only as "
              "a roll of names in the NPC gazette; it is left blank rather than counted from a name list.",
              "The Party membership series has no end-2020 point: the Organisation Department published a "
              "centenary snapshot dated 5 June 2021 instead of a year-end communiqué for 2020.",
          ] + [f"Not available: {x}" for x in NA])
ckpt_mark("build_politics", rows=len(CPCY) + len(CONV) + len(SC.get("bodies") or []))
print(f"  politics: {len(bl)} blocks | NPC {CONV} | CPC years {len(CPCY)} ({CPCY[0]}–{CPCY[-1]}) | "
      f"State Council {len(SC.get('bodies') or [])} bodies | autonomous areas {AA.get('total')} | gaps {len(NA)}")
