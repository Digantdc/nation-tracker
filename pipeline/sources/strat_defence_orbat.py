"""Lane F (strat_) -- publicly announced Singapore Armed Forces order of battle.

This is a hand-curated dataset, not an API pull -- there is no datastore/CSV
endpoint for MINDEF fact sheets, news releases, or Parliamentary replies.
Every row was built from a WebFetch-verified quote of an official Singapore
government page (mindef.gov.sg, or army.gov.sg -- MINDEF/Singapore Army's own
.gov.sg site, reached via a 301 redirect from mindef.gov.sg/army/*) and
several load-bearing figures were independently spot-checked a second time
against the primary source on 2026-09-03.

Discipline applied throughout (per the "never invent a number" rule):
  * `quantity` is populated ONLY when MINDEF stated it, either as a single
    explicit figure ("six Multi-Role Combat Vessels") or as a count of
    individually MINDEF-named hulls/airframes across its own releases (noted
    explicitly in `quantity_note` when that's the basis, e.g. Formidable-class
    and Endurance-class, where no single consolidated MINDEF sentence gives a
    total). It is left `null` with a `quantity_note` explaining what was
    checked wherever MINDEF has not disclosed a figure -- this is the
    expected, common case (OPSEC policy), not a research failure.
  * No number from Wikipedia, IISS Military Balance, Janes, GlobalSecurity.org,
    Army/Air/Naval-Recognition/Technology, or news reporting was used as a
    `quantity` or `in_service_year` value anywhere in this file, even where
    such a number is widely repeated in the press. Two AI-search-synthesis
    misattributions (a "Primus commissioned 2004" / "Pegasus commissioned
    2005" claim briefly surfaced during research) were caught by re-fetching
    the cited page directly, found unsupported, and discarded.
  * The F-35A/F-35B split follows MINDEF's own disclosure boundary exactly:
    the combined programme total (20) and the F-35B-specific total (12) are
    both official figures; the arithmetic difference (8, implying F-35A) is
    NOT reported anywhere in this file because MINDEF has never stated an
    F-35A-specific number.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark  # noqa: E402

SLUG = "strat_defence_orbat"
MINDEF = "https://www.mindef.gov.sg/news-and-events/latest-releases/"


def row(service, category, platform, quantity, in_service_year, source_url, **extra):
    r = {"service": service, "category": category, "platform": platform,
         "quantity": quantity, "in_service_year": in_service_year, "source_url": source_url}
    r.update(extra)
    return r


def main() -> None:
    out = []

    # ------------------------------------------------------------- ARMY
    out.append(row("Army", "main battle tank", "Leopard 2SG", None, 2008,
        MINDEF + "11jun19_speech",
        quantity_note="MINDEF fact sheets/speeches refer only to 'the L2SG fleet'; no fleet total found "
                       "across the pages checked (COS speeches 2019/2020/2023/2026, Armour formation page, "
                       "incident reports).",
        in_service_note="Acquired as Leopard 2A4 in Dec 2008, subsequently upgraded/overhauled by ST "
                         "Engineering and redesignated Leopard 2SG."))
    out.append(row("Army", "armoured fighting vehicle", "Hunter AFV", None, 2019,
        MINDEF + "11jun19_nr/",
        quantity_note="No fleet total found (fact sheet 11jun19_fs, commissioning release 11jun19_nr, "
                       "commissioning speech 11jun19_speech all describe capability, not count).",
        in_service_note="Commissioned 11 Jun 2019 at Armour Formation's 50th Anniversary Parade, Sungei "
                         "Gedong Camp. Singapore's first fully digitalised armoured platform.",
        source_urls=[MINDEF + "11jun19_nr/", MINDEF + "11jun19_fs/"]))
    out.append(row("Army", "infantry fighting vehicle", "Bionix (incl. Bionix II)", None, None,
        MINDEF + "11feb19_fs2/",
        quantity_note="No fleet total found (fact sheets 11feb19_fs2, 11feb19_fs3; Armour formation page). "
                       "11feb19_fs2 refers only to 'all the Bionix Infantry Fighting Vehicles in the training fleet'.",
        in_service_note="NOT AVAILABLE -- no MINDEF page checked states a commissioning/entry-into-service "
                         "year for Bionix or Bionix II."))
    out.append(row("Army", "infantry carrier vehicle", "Terrex ICV", None, 2011,
        "https://www.mindef.gov.sg/news-and-events/latest-releases/2011may31-speeches-00115",
        quantity_note="No fleet total found (fact sheet 2011may18-news-releases-02181 gives per-vehicle "
                       "capacity only; 2017 Hong Kong-detention PQ reply 09jan17_pq2 refers only to 'the SAF "
                       "Terrexes' generically, no number).",
        in_service_note="2011 speech: 2nd Singapore Infantry Regiment (2 SIR, the Army's first motorised "
                         "infantry battalion) 'took delivery of the Terrex in July last year [2010]' and had "
                         "operationalised it by the time of this May 2011 speech. This is a first-unit "
                         "operationalisation date, NOT an explicit Army-wide FOC statement.",
        source_urls=[MINDEF + "2011may31-speeches-00115", MINDEF + "2011may18-news-releases-02181/"]))
    out.append(row("Army", "rocket artillery", "HIMARS (M142)", None, 2011,
        MINDEF + "2011sep05-news-releases-00935/",
        quantity_note="No launcher count found (fact sheet 2011sep05-news-releases-00222 gives per-launcher "
                       "specs only; a Jul 2025 Talisman Sabre release mentions 'two HIMARS deployed' but that "
                       "is an exercise contingent, not the fleet total).",
        in_service_note="Commissioning of HIMARS and operationalisation of the first HIMARS Battery, Khatib "
                         "Camp, 5 Sep 2011. SAF took delivery Jul 2010; inaugural battery live-firing Nov 2010, "
                         "Fort Sill, Oklahoma."))
    out.append(row("Army", "self-propelled howitzer", "Primus (SSPH1)", None, None,
        MINDEF + "30jan19_fs/",
        quantity_note="No fleet total found (Singapore Artillery formation page; fact sheet 30jan19_fs and "
                       "related 2019 releases concern a training-safety incident, not fleet size).",
        in_service_note="NOT AVAILABLE -- no dedicated MINDEF commissioning fact sheet located; Singapore "
                         "Artillery formation page's induction history does not mention Primus."))
    out.append(row("Army", "lightweight howitzer", "Pegasus (SLWH)", None, None,
        "https://www.army.gov.sg/our-forces/formations/singapore-artillery",
        quantity_note="No fleet total found (Singapore Artillery formation page).",
        in_service_note="NOT AVAILABLE -- Singapore Artillery formation page gives no Pegasus/SLWH "
                         "commissioning date."))
    out.append(row("Army", "formation", "Army formations (functional arms/corps)", 16, None,
        "https://www.army.gov.sg/our-forces/formations",
        quantity_note="Count of formations MINDEF's own Army site lists (page last updated 4 Sep 2025): "
                       "Armour, Army Intelligence, Army Medical Services, Commandos, Guards, Infantry, "
                       "Maintenance & Engineering Support, PERSCOM, SAF Ammunition Command, SAF Military "
                       "Police Command, SAF Volunteer Corps, Signals, Singapore Artillery, Singapore Combat "
                       "Engineers, Supply, Transport.",
        in_service_note=None,
        detail=["Armour", "Army Intelligence", "Army Medical Services", "Commandos", "Guards", "Infantry",
                "Maintenance & Engineering Support", "PERSCOM", "SAF Ammunition Command",
                "SAF Military Police Command", "SAF Volunteer Corps", "Signals", "Singapore Artillery",
                "Singapore Combat Engineers", "Supply", "Transport"],
        note="MINDEF/Army publishes functional formations (arms and corps), NOT a numbered-division order "
             "of battle. Divisional names (e.g. 3rd/6th/9th Singapore Division) appear only on Wikipedia in "
             "this research pass and were NOT confirmed against any fetched official page -- deliberately "
             "excluded here; see docs/.frag_F_defence.md NOT AVAILABLE."))

    # -------------------------------------------------------------- RSN
    out.append(row("RSN", "frigate", "Formidable-class frigate", 6, 2007,
        MINDEF + "21jul18_fs/",
        quantity_note="Count of 6 individually MINDEF-named hulls across separate official releases: RSS "
                       "Formidable, RSS Stalwart, RSS Supreme, RSS Intrepid, RSS Tenacious, RSS Steadfast. No "
                       "single fetched MINDEF page states 'six' as a total.",
        in_service_note="'The commissioning of the first frigate in 2007' (RSS Formidable) is the only "
                         "individually dated hull confirmed by direct quote in this research pass; "
                         "commissioning dates for the other 5 hulls were not found in a single consolidated "
                         "official statement.",
        detail=["RSS Formidable", "RSS Stalwart", "RSS Supreme", "RSS Intrepid", "RSS Tenacious", "RSS Steadfast"],
        source_urls=[MINDEF + "21jul18_fs/", MINDEF + "13may17_nr", MINDEF + "may17_fs1/", MINDEF + "05sep16_nr/"]))
    out.append(row("RSN", "submarine", "Invincible-class submarine", 6, 2024,
        MINDEF + "24sep24_nr/",
        quantity_note="Officially disclosed in full: 4 originally ordered and named (Invincible, Impeccable, "
                       "Illustrious, Inimitable; fact sheet 18feb19_fs), plus 2 more ordered May 2025, MINDEF "
                       "explicitly stating this reaches 'a steady state of six submarines for our submarine "
                       "fleet' (news release 8may25_nr).",
        in_service_note="RSS Invincible and RSS Impeccable commissioned and 'fully operational' 24 Sep 2024 "
                         "(2 of 6). RSS Illustrious and RSS Inimitable 'expected to return to Singapore by "
                         "2028' (delivery, not yet stated as commissioning). The 2 additional boats from the "
                         "May 2025 contract are 'projected for delivery from 2034'.",
        detail=[{"name": "RSS Invincible", "status": "commissioned 24 Sep 2024"},
                {"name": "RSS Impeccable", "status": "commissioned 24 Sep 2024"},
                {"name": "RSS Illustrious", "status": "expected return to Singapore by 2028"},
                {"name": "RSS Inimitable", "status": "expected return to Singapore by 2028"},
                {"name": "(2 additional, unnamed as of research date)", "status": "ordered May 2025, projected delivery from 2034"}],
        source_urls=[MINDEF + "18feb19_fs/", MINDEF + "24sep24_nr/", MINDEF + "8may25_nr/"]))
    out.append(row("RSN", "littoral mission vessel", "Independence-class LMV", 8, 2017,
        MINDEF + "26jan19_fs/",
        quantity_note="Officially disclosed in full: 'all eight LMVs are expected to be fully operational by "
                       "2020' (fact sheet 26jan19_fs), confirmed complete in news release 31jan20_nr: 'all "
                       "eight LMVs are operationalised.'",
        in_service_note="All 8 hulls individually dated by MINDEF: RSS Independence 5 May 2017; RSS "
                         "Sovereignty & RSS Unity 14 Nov 2017; RSS Justice & RSS Indomitable 26 Sep 2018; RSS "
                         "Fortitude, RSS Dauntless & RSS Fearless 31 Jan 2020.",
        detail=[{"name": "RSS Independence", "commissioned": "2017-05-05"},
                {"name": "RSS Sovereignty", "commissioned": "2017-11-14"},
                {"name": "RSS Unity", "commissioned": "2017-11-14"},
                {"name": "RSS Justice", "commissioned": "2018-09-26"},
                {"name": "RSS Indomitable", "commissioned": "2018-09-26"},
                {"name": "RSS Fortitude", "commissioned": "2020-01-31"},
                {"name": "RSS Dauntless", "commissioned": "2020-01-31"},
                {"name": "RSS Fearless", "commissioned": "2020-01-31"}],
        source_urls=[MINDEF + "26jan19_fs/", MINDEF + "14nov17_nr/", MINDEF + "26sep18_nr", MINDEF + "31jan20_nr"]))
    out.append(row("RSN", "landing ship tank", "Endurance-class LST", 4, None,
        MINDEF + "13oct23_fs/",
        quantity_note="Count of 4 individually MINDEF-named hulls: RSS Endeavour, RSS Endurance, RSS "
                       "Resolution, RSS Persistence. No single fetched MINDEF page states a total; the most "
                       "recent MINDEF statement on this class (written PQ reply 5mar26-pq, 5 Mar 2026) gives "
                       "no fleet count either.",
        in_service_note="NOT AVAILABLE -- no MINDEF page checked states individual commissioning dates. "
                         "Closest data point: RSS Endurance 'set sail for the RSN's first round-the-world "
                         "voyage in Sail Navy 2000' on 5 May 2000 (fact sheet may17_fs1), which implies "
                         "in-service by then but is not an explicit commissioning statement.",
        detail=["RSS Endeavour", "RSS Endurance", "RSS Resolution", "RSS Persistence"],
        source_urls=[MINDEF + "may17_fs1/", MINDEF + "13oct23_fs/", MINDEF + "5mar26-pq/"]))
    out.append(row("RSN", "multi-role combat vessel", "MRCV programme", 6, 2028,
        MINDEF + "27mar23_nr",
        quantity_note="Explicit MINDEF quantity: 'detailed design and construction of six Multi-Role Combat "
                       "Vessels (MRCVs)' (news release 27mar23_nr). Will replace the Victory-class Missile "
                       "Corvettes.",
        in_service_note="'Delivered progressively from 2028 onwards' (both 27mar23_nr and fact sheet "
                         "21oct25-fs); no per-hull individual in-service year stated. First-of-class Victory "
                         "launched 21 Oct 2025.",
        detail=["Victory (88)", "Valour (89)", "Vigilance (90)", "Valiant (91)", "Vigour (92)", "Vengeance (93)"],
        source_urls=[MINDEF + "27mar23_nr", MINDEF + "21oct25-fs/", MINDEF + "21oct25-nr/"]))
    out.append(row("RSN", "joint multi-mission ship", "JMMS (Endurance-class LST replacement)", None, None,
        MINDEF + "5mar26-pq/",
        quantity_note="NOT AVAILABLE. Most recent MINDEF statement (written PQ reply, Min Chan Chun Sing, 5 "
                       "Mar 2026): 'We will provide further updates on the LSTs' replacement, closer to the "
                       "date when they are due to be replaced.' No ship count given.",
        in_service_note="NOT AVAILABLE. Same reply states the Endurance-class LSTs being replaced 'remain "
                         "operationally safe and fit-for-mission' and are believed to 'continue to serve "
                         "Singapore well into the 2030s' -- context on timing, not a JMMS delivery/in-service "
                         "year."))

    # ------------------------------------------------------------- RSAF
    out.append(row("RSAF", "fighter aircraft", "F-15SG", None, 2010,
        MINDEF + "17jan18_fs/",
        quantity_note="No fleet total found across FOC release, RSAF history fact sheet, 149 Sqn inauguration "
                       "speech, Guam detachment fact sheet, RSAF55 Open House fact sheet, or COS2022 speech.",
        in_service_note="'Began operating the F-15SG in 2010' (first aircraft delivered May 2009); Full "
                         "Operational Capability declared 18 Sep 2013.",
        source_urls=[MINDEF + "17jan18_fs/", MINDEF + "2013sep18-news-releases-02501/"]))
    out.append(row("RSAF", "fighter aircraft", "F-16C/D", None, 1998,
        MINDEF + "24sep23_fs/",
        quantity_note="No fleet/upgrade-programme quantity found (upgraded-F-16 fact sheet 24sep23_fs; 2015 "
                       "Upgrade Programme fact sheet; Peace Carvin V 10th-anniversary speech).",
        in_service_note="'The RSAF's F-16s, which entered service in 1998' (consistent wording across two "
                         "separately dated fact sheets).",
        source_urls=[MINDEF + "24sep23_fs/", MINDEF + "2015jun30-news-releases-01884"]))
    out.append(row("RSAF", "fighter aircraft (5th-gen, combined programme)", "F-35 (A+B combined programme total)", 20, None,
        MINDEF + "12sep25-nr/",
        quantity_note="Official combined total for F-35A+F-35B together ('Singapore's first of 20 F-35 "
                       "fighter aircraft is on track for delivery in end-2026', news release 12sep25-nr; also "
                       "referenced as '20 F-35 jets' in written PQ reply 25sep25-pq2). MINDEF has not broken "
                       "this into A-specific and B-specific totals beyond the F-35B figure recorded separately "
                       "below (12) -- the arithmetic remainder (8) is NOT reported here as it is not an "
                       "official MINDEF figure.",
        in_service_note="Programme-wide: first of 20 aircraft on track for delivery end-2026. A Feb 2026 "
                         "written PQ reply (9feb26-mq) states the local basing/delivery timeline 'has not been "
                         "finalised'.",
        source_urls=[MINDEF + "12sep25-nr/", MINDEF + "25sep25-pq2", MINDEF + "9feb26-mq/"]))
    out.append(row("RSAF", "fighter aircraft (5th-gen, STOVL)", "F-35B", 12, None,
        MINDEF + "28feb24_fs2/",
        quantity_note="Explicit MINDEF figure, disclosed in two stages: 'an initial four F-35B fighter "
                       "aircraft, with an option to acquire eight more' (Mar 2019 announcement, as recapped in "
                       "28feb24_fs2), option subsequently exercised ('MINDEF will exercise the option and "
                       "purchase eight additional F-35Bs'). Independently confirmed as a round number: 'a new "
                       "fleet of twelve F-35B Joint Strike Fighter aircraft... by the early 2030s' "
                       "(13apr23_addendum).",
        in_service_note="No firm single year -- MINDEF's own phrasing is a range: 'by the early 2030s' "
                         "(13apr23_addendum). A since-superseded 2020 fact sheet (29jun20_fs5) said of the "
                         "initial 4 only: 'still expected to be delivered around 2026'.",
        source_urls=[MINDEF + "28feb24_fs2/", MINDEF + "13apr23_addendum", MINDEF + "29jun20_fs5/"]))
    out.append(row("RSAF", "fighter aircraft (5th-gen, CTOL)", "F-35A", None, None,
        MINDEF + "12sep25-nr/",
        quantity_note="NOT AVAILABLE variant-specifically. MINDEF has stated the combined programme total (20) "
                       "and the F-35B-specific total (12, see separate row) but has never published an "
                       "F-35A-specific quantity in the sources checked. Deliberately NOT reporting 20-12=8 -- "
                       "that is our arithmetic, not an official MINDEF statement.",
        in_service_note="NOT AVAILABLE variant-specifically; see F-35 combined-programme row for the "
                         "programme-wide delivery timeline."))
    out.append(row("RSAF", "tanker transport aircraft", "A330 MRTT", None, 2021,
        MINDEF + "20apr21_nr",
        quantity_note="No fleet total found (fact sheet 20apr21_fs, FOC release 20apr21_nr, Progress of Key "
                       "SAF Projects fact sheet 29jun20_fs5); only operating unit named (112 Squadron).",
        in_service_note="Full Operational Capability declared 20 Apr 2021 ('The RSAF's Next-Generation Tanker "
                         "Transport Attains Full Operational Capability').",
        source_urls=[MINDEF + "20apr21_nr", MINDEF + "20apr21_fs/"]))
    out.append(row("RSAF", "airborne early warning aircraft", "G550 AEW", 4, 2007,
        MINDEF + "2012apr13-news-releases-00184/",
        quantity_note="Explicit MINDEF figure: 'The RSAF took delivery of all four aircraft between Feb 2009 "
                       "and Oct 2011' (2012apr13-news-releases-00184).",
        in_service_note="'The RSAF acquired the Gulfstream 550 - Airborne Early Warning (G550-AEW) in 2007'; "
                         "deliveries Feb 2009-Oct 2011; Full Operational Capability declared 13 Apr 2012.",
        source_urls=[MINDEF + "2012apr13-news-releases-00184/", MINDEF + "13apr12-nr/"]))
    out.append(row("RSAF", "heavy-lift helicopter", "CH-47F Chinook", None, 2024,
        MINDEF + "11apr24_nr/",
        quantity_note="No ordered/delivered quantity found across fact sheet 11apr24_fs, FOC release "
                       "11apr24_nr, Progress of Key SAF Projects fact sheet, 15dec21_nr, COS2019/COS2022 "
                       "speeches -- only that CH-47F 'will replace' the CH-47D (in service since 1994).",
        in_service_note="Full Operational Capability declared 11 Apr 2024, in a combined ceremony with the "
                         "H225M ('The RSAF's H225M and CH-47F Helicopters are Fully Operational'). Deliveries "
                         "'from early 2021 onwards instead of the previously projected end-2020' per an "
                         "earlier (2020) fact sheet.",
        source_urls=[MINDEF + "11apr24_nr/", MINDEF + "11apr24_fs/"]))
    out.append(row("RSAF", "medium-lift helicopter", "H225M", None, 2024,
        MINDEF + "11apr24_nr/",
        quantity_note="No quantity found (fact sheet 11apr24_fs2, FOC release 11apr24_nr, Progress of Key SAF "
                       "Projects fact sheet) -- only that H225M 'will replace' the AS332M Super Puma (in "
                       "service since 1985).",
        in_service_note="Full Operational Capability declared 11 Apr 2024 (same combined ceremony as CH-47F).",
        source_urls=[MINDEF + "11apr24_nr/", MINDEF + "11apr24_fs2/"]))
    out.append(row("RSAF", "attack helicopter", "AH-64D Apache", None, None,
        MINDEF + "2013nov19-news-releases-00049/",
        quantity_note="No fleet total found across both AH-64D fact sheet versions, RSAF55 Open House fact "
                       "sheet, COS2022 speech -- only operating unit named (120 Squadron).",
        in_service_note="NOT AVAILABLE -- no MINDEF/parliament source checked in this pass contains an "
                         "explicit 'entered service in YYYY' sentence for AH-64D."))
    out.append(row("RSAF", "unmanned aerial vehicle", "Heron 1", None, 2017,
        MINDEF + "15mar17_nr/",
        quantity_note="No fleet total found (fact sheet 2012may23-news-releases-00188; RSAF55 Open House fact "
                       "sheet lists 'Heron 1 UAVs' with no count).",
        in_service_note="Full Operational Capability declared 15 Mar 2017, Murai Camp. No separate "
                         "'entered service' year distinct from FOC found.",
        source_urls=[MINDEF + "15mar17_nr/", MINDEF + "2012may23-news-releases-00188/"]))
    out.append(row("RSAF", "unmanned aerial vehicle", "Hermes 450", None, 2015,
        MINDEF + "2015mar30-news-releases-02366/",
        quantity_note="No fleet total found (fact sheet 2015mar30-news-releases-01655; RSAF55 Open House fact "
                       "sheet lists 'H-450' with no count).",
        in_service_note="Full Operational Capability declared 30 Mar 2015, Murai Camp.",
        source_urls=[MINDEF + "2015mar30-news-releases-02366/", MINDEF + "2015mar30-news-releases-01655/"]))

    notes = [
        "Hand-curated from WebFetch-verified quotes of mindef.gov.sg (and army.gov.sg, reached via a 301 "
        "redirect from mindef.gov.sg/army/* and stamped 'A Singapore Government Agency Website') -- there is "
        "no bulk API/CSV/JSON endpoint for MINDEF fact sheets, news releases, or Parliamentary replies.",
        "Two research domains were found to redirect OFF the approved mindef.gov.sg/parliament.gov.sg domains "
        "during this work: mindef.gov.sg/rsaf/* now redirects to rsaf.gov.sg, and mindef.gov.sg/navy/* related "
        "material was likewise sometimes hosted cross-domain. Content on those redirected non-.gov.sg-verified "
        "domains was NOT used. army.gov.sg was used (see above) because it resolved as an official .gov.sg "
        "Singapore Government Agency site, unlike any *.gov.sg-external redirect target.",
        "parliament.gov.sg's Hansard/PQ full-text archive (sprs.parliament.gov.sg) was not reachable via web "
        "search in this research pass; the few PQ replies used (JMMS, F-35 basing) are MINDEF's own mirrored "
        "copies published on mindef.gov.sg.",
        "Every `quantity: null` and `in_service_year: null` row is a genuine, actively-checked NOT AVAILABLE, "
        "not an unresearched gap -- see each row's quantity_note/in_service_note for exactly what was searched. "
        "This matches the calibration expectation: Singapore does not disclose exact platform quantities for "
        "most Army/RSAF systems (OPSEC policy), while RSN surface-combatant and submarine programmes have "
        "unusually full disclosure via formal contract-signing and commissioning press releases.",
    ]
    sources = [{"name": "MINDEF news releases, fact sheets and Committee of Supply speeches (multiple, see "
                         "per-row source_url/source_urls)", "url": "https://www.mindef.gov.sg/news-and-events/latest-releases/",
                "publisher": "Ministry of Defence, Singapore (MINDEF)"},
               {"name": "Singapore Army official formations listing", "url": "https://www.army.gov.sg/our-forces/formations",
                "publisher": "Singapore Army (MINDEF)"},
               {"name": "Written Parliamentary Question replies mirrored on mindef.gov.sg",
                "url": "https://www.mindef.gov.sg/news-and-events/latest-releases/5mar26-pq/",
                "publisher": "MINDEF / Parliament of Singapore"}]
    save_raw(SLUG, out, sources=sources, notes=notes)
    ckpt_mark(SLUG, ok=len(out) > 0, rows=len(out),
              note=f"{len(out)} platforms/entries across Army/RSN/RSAF")
    have_qty = sum(1 for r in out if r["quantity"] is not None)
    have_year = sum(1 for r in out if r["in_service_year"] is not None)
    print(f"{SLUG}: {len(out)} rows ({have_qty} with an official quantity, {have_year} with an official in-service year)")


if __name__ == "__main__":
    main()
