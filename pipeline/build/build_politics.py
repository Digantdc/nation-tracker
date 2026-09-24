"""Politics tab — the Cabinet, every sitting MP, every constituency, and five general elections."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark, raw_data
import blocks as B

EL = u.rows("politics_elections")
TO = u.rows("politics_elections_turnout")
MPS = u.rows("politics_mps")
CAB = u.rows("politics_cabinet_officeholders") or u.rows("politics_cabinet")
PARL = u.rows("politics_parliament")
PARTY = {r["abbreviation"]: r["political_party"] for r in u.rows("politics_parties")}
PRES = u.rows("politics_elections_presidential")
CUR = u.rows("politics_constituencies_current")
TC = u.rows("politics_towncouncils")
SB = u.rows("politics_statboards")
Y0 = 2006


def wide(slug):
    """SingStat wide rows -> {rowText: [{t,v}]}."""
    out = {}
    for r in u.rows(slug):
        pts = [{"t": str(c.get("key")), "v": u.num(c.get("value"))}
               for c in (r.get("columns") or []) if u.num(c.get("value")) is not None]
        if pts:
            out[str(r.get("rowText"))] = sorted(pts, key=lambda p: p["t"])
    return out


CRIME = wide("politics_crime")
CRATE = wide("politics_crime_rate_per_100k")
CMAJOR = wide("politics_crime_major_offences")

for r in EL:
    r["_y"] = int(r["year"]) if str(r["year"]).isdigit() else 0
    r["_v"] = u.num(r.get("vote_count")) or 0
    r["_p"] = (u.num(r.get("vote_percentage")) or 0) * 100
YEARS = sorted({r["_y"] for r in EL if r["_y"] >= Y0})
LATEST = YEARS[-1]

# national vote share by party and year
votes = collections.defaultdict(lambda: collections.defaultdict(float))
for r in EL:
    if r["_y"] in YEARS:
        votes[r["_y"]][r["party"]] += r["_v"]
tot_votes = {y: sum(votes[y].values()) for y in YEARS}
parties = sorted({p for y in YEARS for p in votes[y]},
                 key=lambda p: -votes[LATEST].get(p, 0))
PCOL = {"PAP": "#ef3340", "WP": "#39a0ed", "PSP": "#f0a832", "SDP": "#38c793",
        "NSP": "#a78bfa", "SPP": "#22d3ee", "SDA": "#f472b6", "RP": "#facc15",
        "PP": "#94a3b8", "RDU": "#818cf8", "SUP": "#4ade80", "PAR": "#fb7185"}
share_series = [B.s(PARTY.get(p, p).replace("’", "'")[:34],
                    [votes[y].get(p, 0) / tot_votes[y] * 100 if tot_votes[y] else None for y in YEARS],
                    PCOL.get(p))
                for p in parties if any(votes[y].get(p, 0) / (tot_votes[y] or 1) > 0.005 for y in YEARS)]

# turnout
# ELD's definition: votes cast (valid + rejected) over registered electors in CONTESTED constituencies.
# The turnout file lists electors for walkover constituencies too (2006: 37 of 84 seats, 2011: Tanjong
# Pagar), which no votes were cast in; leaving them in the denominator showed 2006 at 53%.
import re as _re
_nm = lambda x: _re.sub(r"[^A-Z0-9]", "", str(x).upper())
_contested = {(r["_y"], _nm(r["constituency"])) for r in EL if r["_v"] > 0}
tro = collections.defaultdict(lambda: [0.0, 0.0])
for r in TO:
    y = int(r["year"]) if str(r["year"]).isdigit() else 0
    if y in YEARS and (y, _nm(r.get("constituency"))) in _contested:
        tro[y][0] += u.num(r.get("no_of_registered_electors")) or 0
        tro[y][1] += u.num(r.get("no_of_rejected_votes")) or 0
for r in EL:
    if r["_y"] in YEARS:
        tro[r["_y"]][1] += r["_v"]
turnout = [tro[y][1] / tro[y][0] * 100 if tro[y][0] else None for y in YEARS]

# parliament composition
parl_rows, seat_series = [], []
if PARL:
    by_party = collections.defaultdict(dict)
    for p in PARL:
        y = str(p.get("election_year"))
        for pty, n in (p.get("elected_seats_by_party_derived") or {}).items():
            by_party[pty][y] = n
        parl_rows.append([p.get("parliament_no"), y, p.get("polling_day"),
                          p.get("elected_seats_total_derived"),
                          ", ".join(f"{k} {v}" for k, v in sorted((p.get("elected_seats_by_party_derived") or {}).items(),
                                                                  key=lambda kv: -kv[1])),
                          len(p.get("walkover_constituencies_derived") or [])])
    pyears = [str(y) for y in YEARS]
    seat_series = [B.s(k, [by_party[k].get(y) for y in pyears], PCOL.get(k)) for k in
                   sorted(by_party, key=lambda k: -sum(by_party[k].values()))]

# constituency results, latest election
res = collections.defaultdict(list)
for r in EL:
    if r["_y"] == LATEST:
        res[r["constituency"]].append(r)
cons_rows = []
for c, rs in sorted(res.items()):
    rs.sort(key=lambda r: -r["_v"])
    win = rs[0]
    margin = win["_p"] - (rs[1]["_p"] if len(rs) > 1 else 0)
    cons_rows.append([c, win.get("constituency_type", "").upper(), win["party"], win["_p"],
                      margin if len(rs) > 1 else None, len(rs),
                      "walkover" if len(rs) == 1 and not win["_v"] else "contested",
                      win.get("candidates", "")[:70]])

DQ = next((p.get("data_quality_note") for p in PARL if str(p.get("election_year")) == str(LATEST) and p.get("data_quality_note")), None)
pap_share = votes[LATEST].get("PAP", 0) / (tot_votes[LATEST] or 1) * 100
pap_prev = votes[YEARS[-2]].get("PAP", 0) / (tot_votes[YEARS[-2]] or 1) * 100
opp_seats = sum(n for p in PARL if str(p.get("election_year")) == str(LATEST)
                for k, n in (p.get("elected_seats_by_party_derived") or {}).items() if k != "PAP")
tot_seats = next((p.get("elected_seats_total_derived") for p in PARL if str(p.get("election_year")) == str(LATEST)), None)
grcs = sum(1 for r in cons_rows if r[1] == "GRC")
smcs = sum(1 for r in cons_rows if r[1] == "SMC")
# The constituency register carries seat counts, so the true chamber size is knowable even
# though the by-candidate results file omits the uncontested GRC.
true_seats = sum(u.num(c.get("seat_count")) or 0 for c in CUR) if CUR else None
true_cons = len(CUR) if CUR else None
if CUR:                      # the register, not the results file, is the count of seats
    grcs = sum(1 for c in CUR if str(c.get("constituency_type")).upper() == "GRC")
    smcs = sum(1 for c in CUR if str(c.get("constituency_type")).upper() == "SMC")
walkovers = sum(1 for r in cons_rows if r[6] == "walkover")

verdict = (
    f"At the <b>{LATEST}</b> general election the People's Action Party took <b>{pap_share:.1f}%</b> of the national "
    f"vote (<b>{pap_share-pap_prev:+.1f}pp</b> on {YEARS[-2]}) and <b>{(tot_seats or 0)-opp_seats}</b> of the "
    f"<b>{tot_seats}</b> elected seats that appear in the Elections Department's by-candidate results; the "
    f"opposition holds <b>{opp_seats}</b>. Turnout was <b>{turnout[-1]:.1f}%</b> across <b>{grcs}</b> group "
    f"representation constituencies and <b>{smcs}</b> single-member seats. "
    + (f"<b>Caveat, straight from the source data:</b> {DQ} Uncontested seats cast no votes, so they never enter a "
       f"by-candidate results file. The constituency register does carry seat counts, and it puts the full chamber "
       f"at <b>{true_seats:,.0f} elected seats across {true_cons} constituencies</b> — that is the number to use. "
       if DQ and true_seats else "") +
    f"There are <b>{len(MPS)}</b> members of the current Parliament and <b>{len(CAB)}</b> office-holders in the "
    f"political leadership."
)
_FR0 = None
try:
    import politics_lib as _PL0
    _FR0 = _PL0.franchise(LATEST, EL, TO)
except Exception as _e:
    print(f"  politics: franchise unavailable for the verdict: {_e}")
if _FR0 and _FR0.get("total") and _FR0.get("citizens"):
    _nv = (_FR0["pr"] or 0) + (_FR0["nonres"] or 0)
    verdict += (f" <b>Nationality decides who votes at all:</b> citizens are <b>{_FR0['citizens']/_FR0['total']*100:.0f}%</b> "
                f"of the <b>{_FR0['total']/1e6:.2f}m</b> people here; the <b>{_nv/_FR0['total']*100:.0f}%</b> who are "
                f"Permanent Residents or non-residents cast no ballot, and no official source records how any "
                f"nationality or ethnic group voted — the sections below show what official data can and cannot say.")

bl = [
    B.verdict(f"Parliament and the vote, {LATEST}", verdict),
    B.kpis([
        B.kpi("PAP vote share", f"{pap_share:.1f}", unit="%", asof=str(LATEST),
              delta=pap_share - pap_prev, delta_note=f"vs {YEARS[-2]}"),
        B.kpi("Elected seats", f"{true_seats:,.0f}" if true_seats else str(tot_seats), asof=str(LATEST),
              delta=None),
        B.kpi("Seats in results file", str(tot_seats), asof=str(LATEST)),
        B.kpi("Opposition seats", str(opp_seats), asof=str(LATEST)),
        B.kpi("Turnout", f"{turnout[-1]:.1f}", unit="%", asof=str(LATEST)),
        B.kpi("GRCs", str(grcs), asof=str(LATEST)),
        B.kpi("SMCs", str(smcs), asof=str(LATEST)),
        B.kpi("Sitting MPs", str(len(MPS))),
        B.kpi("Office-holders", str(len(CAB))),
    ]),

    B.section("Twenty years of general elections",
              "National vote share is every vote cast for a party's candidates, over every vote cast. Walkover seats "
              "cast no votes, which is why share and seats move differently."),
    B.line("National vote share", [str(y) for y in YEARS], share_series, unit="%", width="g2", height=290),
    B.bar("Elected seats by party, contested constituencies only", [str(y) for y in YEARS], seat_series, unit="seats", width="g2", height=290,
          x_every=1, foot=(DQ if DQ else None)),
    B.line("Turnout", [str(y) for y in YEARS], [B.s("Turnout", turnout, "#a78bfa")], unit="%", width="g2",
           height=250, zero=False, note="Votes cast (valid plus rejected) over registered electors in contested "
                                        "constituencies — the Elections Department's definition. Voting is compulsory."),
]
if parl_rows:
    bl.append(B.table("Parliaments", ["No.", "Election", "Polling day", "Seats", "Composition", "Walkovers"],
                      parl_rows, fmt=["int", "s", "s", "int", "s", "int"], width="g2"))

bl += [
    B.section(f"Every constituency, {LATEST}"),
    B.table(f"{LATEST} general election results", ["Constituency", "Type", "Won by", "Vote %", "Margin pp", "Contestants", "Status", "Elected"],
            cons_rows, fmt=["s", "s", "s", "d1", "d1", "int", "tag", "s"], width="g1"),
]

# ---- who can vote, and who lives where the vote was cast. Everything here is DERIVED from
# SingStat residency / Census subzone tables and ELD's files; method in pipeline/politics_lib.py.
import politics_lib as PL
FR = PL.franchise(LATEST, EL, TO)
ECO = {}
try:
    _geo = PL._load_geo()
    for _y in YEARS[-2:]:
        try:
            ECO[_y] = PL.join(_y, EL, TO, _geo)
        except Exception as e:          # a boundary year that is not on disk must not kill the tab
            print(f"  politics: ecological join skipped for {_y}: {e}")
except Exception as e:
    print(f"  politics: geo layers unavailable, ecological section dropped: {e}")

_M = lambda v: f"{v/1e6:.2f}" if v is not None else "—"
if FR.get("total") and FR.get("citizens") and FR.get("electors"):
    _pct = lambda a, b: (a / b * 100) if a and b else 0
    _novote = (FR["pr"] or 0) + (FR["nonres"] or 0)
    _under20 = FR.get("citizens_under20")
    _not_reg = FR["citizens"] - (_under20 or 0) - FR["electors"]
    _no_vote = FR["electors"] - FR["valid_votes"] - FR["rejected"]
    _ceth = FR.get("citizens_eth") or {}
    _ctot = sum(v for v in _ceth.values() if v) or None
    bl += [
        B.section("Who can vote",
                  f"Only Singapore citizens aged 21 and over may vote, so nationality decides the franchise itself: "
                  f"Permanent Residents and non-residents — <b>{_pct(_novote, FR['total']):.0f}%</b> of the people "
                  f"living here in {FR['pop_year']} — cast no ballot. That is the whole of what official data says about "
                  f"voting by nationality. How any nationality, ethnic group, age group or sex actually voted is not "
                  f"published: the ballot is secret, the Elections Department releases constituency totals only, and "
                  f"there is no official exit poll or register of electors by ethnicity."),
        B.kpis([
            B.kpi("People", _M(FR["total"]), unit="m", asof=str(FR["pop_year"])),
            B.kpi("Citizens", _M(FR["citizens"]), unit="m", asof=f"{_pct(FR['citizens'], FR['total']):.0f}% of people"),
            B.kpi("No vote: PRs + non-residents", _M(_novote), unit="m", asof=f"{_pct(_novote, FR['total']):.0f}% of people"),
            B.kpi("Registered electors", _M(FR["electors"]), unit="m",
                  asof=f"GE{LATEST}, {FR['constituencies_in_file']} constituencies in file"),
            B.kpi("Valid votes", _M(FR["valid_votes"]), unit="m", asof=f"{_pct(FR['valid_votes'], FR['electors']):.1f}% of electors"),
            B.kpi("Electors per 100 people", f"{_pct(FR['electors'], FR['total']):.0f}", asof=str(LATEST)),
        ]),
        B.waterfall(f"From people to valid votes, {LATEST}", [
            {"label": "People", "value": FR["total"], "total": True},
            {"label": "Non-residents", "value": -(FR["nonres"] or 0)},
            {"label": "Permanent residents", "value": -(FR["pr"] or 0)},
            {"label": "Citizens", "value": FR["citizens"], "total": True},
        ] + ([{"label": "Citizens under 20", "value": -_under20}] if _under20 else []) + [
            {"label": "Not on register", "value": -_not_reg},
            {"label": "Registered electors", "value": FR["electors"], "total": True},
            {"label": "Did not vote", "value": -_no_vote},
            {"label": "Rejected ballots", "value": -FR["rejected"]},
            {"label": "Valid votes", "value": FR["valid_votes"], "total": True},
        ], unit="people", width="g2", height=320,
            note=(f"Residency from SingStat's {FR['pop_year']} population series; citizens by age in 5-year bands, so the "
                  f"cut is at 20 although the voting age is 21. Electors are ELD's registers for the "
                  f"{FR['constituencies_in_file']} constituencies in its turnout file"
                  + (" — the uncontested GRC has no row, so its electors sit in 'Not on register' here." if DQ else ".")
                  + " 'Not on register' also holds citizens aged 20 and those overseas or unregistered.")),
        B.donut("Who holds the vote", [
            {"name": "Citizens", "value": FR["citizens"], "color": "#ef3340"},
            {"name": "Permanent residents", "value": FR["pr"] or 0, "color": "#f0a832"},
            {"name": "Non-residents", "value": FR["nonres"] or 0, "color": "#94a3b8"},
        ], center=f"{FR['total']/1e6:.2f}m", center_sub=f"people, {FR['pop_year']}", width="g2",
            note="Only the citizen slice can vote, and only from age 21."),
    ]
    if _ctot:
        bl.append(B.donut("Citizens by ethnic group — the electorate's shape, by proxy", [
            {"name": e, "value": v or 0, "color": c} for (e, v), c in
            zip(_ceth.items(), ("#ef3340", "#38c793", "#f0a832", "#a78bfa"))],
            center=f"{_ctot/1e6:.2f}m", center_sub=f"citizens, {FR['pop_year']}", width="g2",
            note="SingStat publishes citizens by ethnic group, not electors; this is the closest official measure of "
                 "the electorate's ethnic composition."))

# ---- where the electorate was born: Census place-of-birth x ethnic group (residents), plus the
# citizenship grants that feed the register. National only: no table gives place of birth by area or by
# residential status, so this cannot be joined to votes even ecologically.
_OR = raw_data("society_origin", {}) or {}
_CZraw = u.all_series("society_citizenship") if u.have("society_citizenship") else {}
# all_series keys read "grants_profile / Total SCs Granted / points"; strip to the row label
_CZ = {k.split(" / ", 1)[1].rsplit(" / points", 1)[0]: v for k, v in _CZraw.items() if " / " in k}

def _bp_group(label):
    l = str(label).lower().strip()
    if l in ("total", "outside singapore"): return None
    if l == "singapore": return "Singapore"
    if l.startswith("malaysia"): return "Malaysia"
    if "china" in l: return "China"
    if l.startswith("india") or "south asia" in l: return "India / South Asia"
    if l.startswith("indonesia"): return "Indonesia"
    if "other asian" in l: return "Other Asia"
    return "Elsewhere"

BP_ORDER = ["Singapore", "Malaysia", "China", "India / South Asia", "Indonesia", "Other Asia", "Elsewhere"]
BP_COL = {"Singapore": "#ef3340", "Malaysia": "#f0a832", "China": "#39a0ed", "India / South Asia": "#38c793",
          "Indonesia": "#a78bfa", "Other Asia": "#22d3ee", "Elsewhere": "#94a3b8"}
ETH_ORDER = ["Chinese", "Malays", "Indians", "Others"]
_bpe = _OR.get("birthplace_by_ethnic") or {}
_vint = sorted(_bpe)                                  # ["2000","2010","2020"]
_cnt = {}                                            # (year, ethnic, group) -> count
for _y, _rows in _bpe.items():
    for r in _rows:
        if r.get("sex") != "Total": continue
        g = _bp_group(r.get("birthplace"))
        if g is None: continue
        _cnt[(_y, r["ethnic"], g)] = _cnt.get((_y, r["ethnic"], g), 0.0) + (r.get("value") or 0.0)
if _vint:
    _yl = _vint[-1]
    _tot = lambda y, e: sum(_cnt.get((y, e, g), 0.0) for g in BP_ORDER)
    _sh = lambda y, e, g: (_cnt.get((y, e, g), 0.0) / _tot(y, e) * 100) if _tot(y, e) else None
    # adults (20+) by birthplace, latest census: the closest published shape of the voting-age population
    _adult = {}
    for r in (_OR.get("birthplace_by_age") or {}).get(_yl, []):
        if r.get("sex") != "Total": continue
        lo = PL._band_lo(r.get("age_band"))
        g = _bp_group(r.get("birthplace"))
        if lo is None or lo < 20 or g is None: continue
        _adult[g] = _adult.get(g, 0.0) + (r.get("value") or 0.0)
    _adult_tot = sum(_adult.values())
    # citizenships granted since the previous general election (calendar years after it, as published)
    _sc = {p["t"]: p["v"] for p in (_CZ.get("Total SCs Granted") or []) if p.get("v") is not None}
    _since = {y: v for y, v in _sc.items() if str(y).isdigit() and int(y) > YEARS[-2]}
    _sc_since = sum(_since.values()) if _since else None
    _sc_u20 = {p["t"]: p["v"] for p in (_CZ.get("Total SCs Granted > Aged 20 Years And Below") or [])}
    _sea = {p["t"]: p["v"] for p in (_CZ.get("Total SCs Granted > From Southeast Asian Countries") or [])}
    _oa = {p["t"]: p["v"] for p in (_CZ.get("Total SCs Granted > From Other Asian Countries") or [])}
    _last_sc_y = max(_sc) if _sc else None
    bl += [
        B.section("Where the electorate was born",
                  f"Whether Singapore-born Chinese vote differently from Malaysia-born or China-born Chinese, or "
                  f"Indians born in India from those born here, is <b>not knowable from any official source</b>: no "
                  f"voting data exists by place of birth, and unlike ethnicity, place of birth is published only "
                  f"nationally — never by planning area or subzone — so it cannot even be read against constituency "
                  f"results the way the section below does. What the Census does record is where residents were born, "
                  f"within each ethnic group, and the citizenship grants that add new voters to the register each year. "
                  f"In {_yl}, <b>{_sh(_yl, 'Chinese', 'Singapore'):.0f}%</b> of Chinese residents were Singapore-born, "
                  f"<b>{_sh(_yl, 'Chinese', 'Malaysia'):.0f}%</b> Malaysia-born and <b>{_sh(_yl, 'Chinese', 'China'):.0f}%</b> "
                  f"China-born; <b>{_sh(_yl, 'Indians', 'India / South Asia'):.0f}%</b> of Indian residents were born in "
                  f"India or South Asia and <b>{_sh(_yl, 'Malays', 'Singapore'):.0f}%</b> of Malays were Singapore-born. "
                  f"Residents include Permanent Residents, who cannot vote."),
        B.kpis([B.kpi(f"Adults born in {g}", f"{_adult.get(g, 0) / _adult_tot * 100:.1f}", unit="%",
                      asof=f"residents 20+, Census {_yl}") for g in ("Singapore", "Malaysia", "China", "India / South Asia")
                if _adult_tot] +
               ([B.kpi(f"Citizenships granted since GE{YEARS[-2]}", f"{_sc_since:,.0f}",
                       asof=f"{min(_since)}–{max(_since)}, published years",
                       delta=(_sc_since / FR["electors"] * 100) if FR.get("electors") else None,
                       delta_unit="% of 2025 electors", delta_dp=1)] if _sc_since else []) +
               ([B.kpi("New citizens from Southeast Asia", f"{_sea.get(_last_sc_y):.0f}", unit="%", asof=str(_last_sc_y)),
                 B.kpi("New citizens from other Asia", f"{_oa.get(_last_sc_y):.0f}", unit="%", asof=str(_last_sc_y)),
                 B.kpi("New citizens aged 20 or below", f"{_sc_u20.get(_last_sc_y):.0f}", unit="%", asof=str(_last_sc_y))]
                if _last_sc_y and _sea.get(_last_sc_y) is not None else [])),
        B.bar(f"Where residents were born, by ethnic group, {_yl}", ETH_ORDER,
              [B.s(g, [_sh(_yl, e, g) for e in ETH_ORDER], BP_COL[g]) for g in BP_ORDER], unit="%", width="g2",
              height=300, note="Share of each ethnic group's residents by place of birth. 'Elsewhere' covers Europe, "
                               "the Americas, Australasia and unstated."),
        B.bar("Singapore-born share of each ethnic group, by census", _vint,
              [B.s(e, [_sh(y, e, "Singapore") for y in _vint], c) for e, c in
               zip(ETH_ORDER, ("#ef3340", "#38c793", "#f0a832", "#a78bfa"))], unit="%", width="g2", height=300,
              stacked=False, note="Residents born in Singapore as a share of the ethnic group, Census 2000 / 2010 / 2020."),
        B.table("Where residents were born, by ethnic group and census",
                ["Ethnic group", "Born in"] + [f"Census {y}" for y in _vint] + [f"Share {_yl} %"],
                [[e, g] + [round(_cnt.get((y, e, g), 0.0)) for y in _vint] + [_sh(_yl, e, g)]
                 for e in ETH_ORDER for g in BP_ORDER if any(_cnt.get((y, e, g), 0) for y in _vint)],
                fmt=["s", "s"] + ["int"] * len(_vint) + ["d1"], width="g1",
                foot="Census labels change between vintages and are grouped here: 'China' is 'Mainland China' in 2020 "
                     "but included Hong Kong and Macao in 2010 and Hong Kong and Taiwan in 2000; 'India / South Asia' is "
                     "'India' in 2020, 'India, Pakistan, Bangladesh and Sri Lanka' in 2010 and 'South Asia' in 2000. "
                     "Residents include Permanent Residents. Citizenship grants are on the Population tab."),
    ]

# ---- per-constituency results + census mix for the map (web/data/_electoral.json; the leading
# underscore keeps it out of the tab register). One entry per election year on disk.
if ECO:
    _EK = ("division", "type", "won_by", "pap_pct", "win_pct", "margin", "turnout", "electors", "votes", "contested",
           "residents", "Chinese", "Malays", "Indians", "Others", "hdb", "condo", "landed", "age65", "under20")
    _years = {}
    for _y, (_rows, _diag) in ECO.items():
        _years[str(_y)] = {
            "divisions": {PL._norm(r["division"]): {k: (round(r[k], 2) if isinstance(r.get(k), float) else r.get(k)) for k in _EK}
                          for r in _rows},
            "diag": {k: _diag.get(k) for k in ("divisions", "split_subzones", "hdb_weighted", "area_weighted",
                                                "residents_allocated", "residents_total", "no_result")}}
    write_web("_electoral", extra={
        "years": _years, "latest": str(LATEST), "party_colours": PCOL,
        "metrics": [
            {"key": "won_by", "label": "Winning party", "kind": "party"},
            {"key": "pap_pct", "label": "PAP vote share", "unit": "%"},
            {"key": "margin", "label": "Winning margin", "unit": "pp"},
            {"key": "turnout", "label": "Turnout", "unit": "%"},
            {"key": "electors", "label": "Registered electors", "unit": "electors"},
            {"key": "Chinese", "label": "Chinese residents (Census, derived)", "unit": "%"},
            {"key": "Malays", "label": "Malay residents (Census, derived)", "unit": "%"},
            {"key": "Indians", "label": "Indian residents (Census, derived)", "unit": "%"},
            {"key": "hdb", "label": "Residents in HDB flats (Census, derived)", "unit": "%"},
            {"key": "age65", "label": "Residents aged 65+ (Census, derived)", "unit": "%"},
            {"key": "under20", "label": "Residents under 20 (Census, derived)", "unit": "%"},
        ]},
        sources=u.sources("politics_elections", "politics_elections_turnout", "society_population_area"),
        notes=["Results are the Elections Department's by-candidate file; an uncontested constituency has no "
               "result row. Census columns are residents apportioned into the boundaries (see politics_lib.py) "
               "and describe places, not voters."])
    print(f"  _electoral: {', '.join(f'{y} x {len(v[chr(100)+chr(105)+chr(118)+chr(105)+chr(115)+chr(105)+chr(111)+chr(110)+chr(115)]) if False else len(v['divisions'])}' for y, v in _years.items())} divisions")

if ECO.get(LATEST):
    rows, diag = ECO[LATEST]
    prev = YEARS[-2] if ECO.get(YEARS[-2]) else None
    C = [r for r in rows if r.get("contested") and r.get("pap_pct") is not None]
    Cp = [r for r in ECO[prev][0] if r.get("contested") and r.get("pap_pct") is not None] if prev else []
    R = lambda v, k="pap_pct", rs=C: PL.pearson([r[v] for r in rs], [r[k] for r in rs])
    rs = {v: R(v) for v in ("Chinese", "Malays", "Indians", "Others", "hdb", "condo", "age65", "under20")}
    rt = {v: R(v, "turnout") for v in ("Chinese", "Malays", "Indians", "Others", "hdb", "condo", "age65", "under20")}
    rp = {v: R(v, rs=Cp) for v in ("Chinese", "Malays", "Indians", "Others")} if Cp else {}
    fr_ = lambda t: "n/a" if t[0] is None else f"{t[0]:+.2f}"
    eth_max = max(abs(rs[v][0] or 0) for v in ("Chinese", "Malays", "Indians", "Others"))
    n = rs["Malays"][1]
    verdict_eco = (
        f"Across the <b>{n}</b> contested divisions of {LATEST} the ethnic mix of a place "
        + ("<b>does not predict</b> its result" if eth_max < 0.35 else "is only <b>weakly related</b> to its result")
        + f": Malay share r = <b>{fr_(rs['Malays'])}</b>, Indian share <b>{fr_(rs['Indians'])}</b>, Chinese share "
          f"<b>{fr_(rs['Chinese'])}</b> against the PAP vote share"
        + (f" (in {prev}: {fr_(rp['Malays'])}, {fr_(rp['Indians'])}, {fr_(rp['Chinese'])} — the signs move between "
           f"elections, which is what noise looks like)" if rp else "")
        + f". What the mix does track is <b>turnout</b>: HDB share r = <b>{fr_(rt['hdb'])}</b>, Malay share "
          f"<b>{fr_(rt['Malays'])}</b>, 'Others' share <b>{fr_(rt['Others'])}</b>, condominium share <b>{fr_(rt['condo'])}</b>. "
          f"Age tracked the {LATEST} result more than ethnicity did: residents 65+ <b>{fr_(rs['age65'])}</b>, "
          f"under-20 <b>{fr_(rs['under20'])}</b>. These are correlations across places, not statements about how any "
          f"group votes — residents include PRs and children, and the Ethnic Integration Policy keeps every HDB estate "
          f"near the national mix by design."
    )
    pts = lambda v, k, rs_: [(r[v], r[k], r["division"]) for r in rs_ if r.get(v) is not None and r.get(k) is not None]
    two = lambda v, k: [B.sc(f"GE{LATEST}", pts(v, k, C), "#ef3340")] + ([B.sc(f"GE{prev}", pts(v, k, Cp), "#94a3b8")] if Cp else [])
    t_rows = sorted(rows, key=lambda r: (r.get("pap_pct") is None, r.get("pap_pct") or 0))
    bl += [
        B.section("Who lives there, and how it voted (ecological, derived)", verdict_eco),
        B.kpis([B.kpi(f"{lab} vs PAP share", fr_(rs[v]), unit="r", asof=f"GE{LATEST}, n={rs[v][1]}")
                for v, lab in (("Malays", "Malay share"), ("Indians", "Indian share"), ("Chinese", "Chinese share"),
                               ("age65", "65+ share"), ("hdb", "HDB share"))] +
               [B.kpi(f"{lab} vs turnout", fr_(rt[v]), unit="r", asof=f"GE{LATEST}, n={rt[v][1]}")
                for v, lab in (("hdb", "HDB share"), ("Malays", "Malay share"), ("Others", "'Others' share"))]),
        B.scatter("Malay share of residents vs PAP vote share", two("Malays", "pap_pct"), fit=True,
                  x_label="Malay residents, %", y_label="PAP vote share, %", x_unit="%", y_unit="%", width="g2"),
        B.scatter("Residents aged 65+ vs PAP vote share", two("age65", "pap_pct"), fit=True,
                  x_label="Residents 65+, %", y_label="PAP vote share, %", x_unit="%", y_unit="%", width="g2"),
        B.scatter("HDB share of residents vs turnout", two("hdb", "turnout"), fit=True,
                  x_label="Residents in HDB flats, %", y_label="Turnout, %", x_unit="%", y_unit="%", width="g2"),
        B.scatter("Indian share of residents vs PAP vote share", two("Indians", "pap_pct"), fit=True,
                  x_label="Indian residents, %", y_label="PAP vote share, %", x_unit="%", y_unit="%", width="g2"),
        B.table(f"GE{LATEST}: each division's residents and its result",
                ["Division", "Won by", "PAP %", "Margin pp", "Turnout %", "Electors", "Residents est.",
                 "Chinese %", "Malay %", "Indian %", "Others %", "HDB %", "65+ %", "Under-20 %"],
                [[r["division"], r.get("won_by") or "uncontested", r.get("pap_pct"), r.get("margin"), r.get("turnout"),
                  r.get("electors"), round(r["residents"]), r["Chinese"], r["Malays"], r["Indians"], r["Others"],
                  r["hdb"], r["age65"], r["under20"]] for r in t_rows],
                fmt=["s", "tag", "d1", "d1", "d1", "int", "int", "d1", "d1", "d1", "d1", "d1", "d1", "d1"], width="g1",
                foot=(f"Residents are the {LATEST} Census/GHS subzone counts apportioned into ELD's {LATEST} boundaries: "
                      f"{diag['split_subzones']} of {diag['subzones']} subzones straddle a boundary "
                      f"({diag['hdb_weighted']} apportioned by HDB dwelling units, {diag['area_weighted']} by land area); "
                      f"{diag['residents_allocated']:,.0f} of {diag['residents_total']:,.0f} residents placed; "
                      f"{diag['suppressed_cells']} suppressed census cells read as zero. Residents include PRs and "
                      f"children; electors are citizens 21+. Divisions with no result row were uncontested.")),
    ]

if MPS:
    mp_rows = [[m.get("full_name"), m.get("party_affliation"), m.get("constituency"),
                m.get("constituency_type"), m.get("designation"), m.get("first_elected_to_parliament")]
               for m in sorted(MPS, key=lambda m: (m.get("constituency") or "", m.get("full_name") or ""))]
    bl += [B.section("The people in it"),
           B.table("Members of Parliament", ["Name", "Party", "Constituency", "Type", "Designation", "First elected"],
                   mp_rows, fmt=["s", "s", "s", "s", "s", "s"], width="g1")]
if CAB:
    cab_rows = [[c.get("name"), c.get("title"), c.get("party_affliation"), c.get("constituency")]
                for c in CAB]
    bl.append(B.table("Political office-holders", ["Name", "Office", "Party", "Constituency"],
                      cab_rows, fmt=["s", "s", "s", "s"], width="g1"))
if PRES:
    pr = [[p.get("year"), p.get("candidates") or p.get("candidate"), p.get("party", ""),
           u.num(p.get("vote_count")), (u.num(p.get("vote_percentage")) or 0) * 100] for p in PRES]
    bl.append(B.table("Presidential elections", ["Year", "Candidate", "Party", "Votes", "Share %"],
                      pr, fmt=["s", "s", "s", "int", "d1"], width="g2"))

if CUR:
    cur_rows = [[c.get("constituency"), c.get("constituency_type"), u.num(c.get("seat_count")),
                 ", ".join(m.get("full_name", "") for m in (c.get("mps") or [])),
                 ", ".join(sorted({m.get("party_affliation", "") for m in (c.get("mps") or [])}))]
                for c in sorted(CUR, key=lambda c: c.get("constituency") or "")]
    bl += [B.section("The constituency register",
                     "The official current list, with seat counts — the authoritative answer to how big Parliament is."),
           B.table("Current constituencies", ["Constituency", "Type", "Seats", "Members", "Party"],
                   cur_rows, fmt=["s", "s", "int", "s", "s"], width="g1")]

if TC:
    bl += [B.section("Who runs the ground",
                     "Town councils manage the common property of HDB estates — lifts, corridors, car parks — and "
                     "are run by the MPs of the constituencies they cover. They are where national politics becomes "
                     "a maintenance budget."),
           B.table("Town councils", ["Town council", "Constituencies covered", "Managing party"],
                   [[t.get("town_council"), ", ".join(t.get("constituencies") or []), t.get("managing_party_derived")]
                    for t in sorted(TC, key=lambda t: t.get("town_council") or "")],
                   fmt=["s", "s", "tag"], width="g1")]

if SB:
    active = [b for b in SB if str(b.get("status")).lower() == "active"]
    bl += [B.section("The statutory boards",
                     f"{len(active)} active statutory boards constituted under their own Acts. These — not the "
                     "ministries — are what actually operate the country: HDB builds the flats, LTA the rail, "
                     "MPA the port, CPF the retirement system."),
           B.table("Statutory boards", ["Board", "Constituting Act", "Group", "Status"],
                   [[b.get("name"), b.get("constitutional_act"), b.get("group"), b.get("status")]
                    for b in sorted(SB, key=lambda b: b.get("name") or "") if b.get("name")],
                   fmt=["s", "s", "s", "tag"], width="g1",
                   foot=(f"{sum(1 for b in SB if not b.get('name'))} repealed Schedule entries with no board name "
                         f"are omitted from this table." if any(not b.get("name") for b in SB) else None))]

CRIME_PICKS = [("Physical crime cases", CRIME), ("Total Cases Recorded", CRIME), ("Total", CMAJOR)]
crime_blocks = []
for store, title, note in ((CRIME, "Crime cases recorded", "Singapore Police Force, as published through SingStat."),
                           (CRATE, "Rates per 100,000 population", "Per-offence rates; SPF publishes no single blended rate."),
                           (CMAJOR, "Major offences", "")):
    if not store:
        continue
    keys = sorted(store, key=lambda k: -(store[k][-1]["v"] or 0))[:8]
    t = sorted({p["t"] for k in keys for p in store[k]})
    crime_blocks.append(B.line(title, t, [B.s(k[:40], u.align(store[k], t)) for k in keys],
                               unit="", width="g2", height=270, note=note or None))
if crime_blocks:
    bl += [B.section("Crime and policing",
                     "Recorded crime is the one hard public measure of internal security. Scam and cheating cases "
                     "are the reason the totals rose while physical crime did not.")] + crime_blocks

write_web("politics", extra={"blocks": bl}, coverage={"start": str(YEARS[0]), "end": str(LATEST)},
          sources=u.sources("politics_elections", "politics_elections_turnout", "politics_mps",
                            "politics_cabinet_officeholders", "politics_parliament", "politics_parties",
                            "politics_elections_presidential", "politics_constituencies_current",
                            "politics_towncouncils", "politics_statboards", "politics_crime",
                            "politics_crime_rate_per_100k", "politics_crime_major_offences",
                            "society_population", "society_population_area", "society_origin", "society_citizenship"),
          notes=["Election records are the Elections Department's published results as republished on data.gov.sg.",
                 "Place of birth is published nationally only (Census 2000/2010/2020, residents), never by area or by "
                 "residential status; no official data records how people born in any country vote.",
                 "The 'Who can vote' and 'Who lives there' sections are derived: SingStat residency and Census/GHS "
                 "subzone tables joined to ELD boundaries (area / HDB-unit weighted). No official source publishes how "
                 "any nationality or ethnic group votes; those sections describe places, not voters.",
                 "Seat counts are elected seats only; NCMP and NMP seats are additional.",
                 "Uncontested (walkover) constituencies cast no votes and so do not appear in the by-candidate "
                 "results file. Where that affects a seat total it is stated on the chart rather than patched."])
ckpt_mark("build_politics", rows=len(cons_rows))
