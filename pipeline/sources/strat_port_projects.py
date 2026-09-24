"""Lane F fetcher -- strat_port_projects: Tuas Port development.

Phases, berths, TEU capacity targets, official completion years, and the PSA
terminal-consolidation timeline (Tanjong Pagar / Keppel / Brani / Pasir Panjang
-> Tuas).

There is no data.gov.sg dataset, SingStat table, or downloadable file for any
of this -- MPA/PSA/MOT publish it only as prose in press releases, media
factsheets, and ministerial speeches. Per the Lane F task brief, for this slug
ONLY, official MPA, PSA, and Singapore-government announcements (including
PSA's own corporate press releases) are acceptable primary sources -- no
secondhand news coverage, no analyst notes. Every fact below was pulled
verbatim from one of the mpa.gov.sg / mot.gov.sg / globalpsa.com pages listed
in its own source_url and cross-checked across at least two of those official
pages where the numbers recur. Nothing here is a queryable time series, so
the payload is two lists of flat, individually-sourced fact dicts rather than
a {series:[{t,v}]} shape.

Total committed investment (SGD) was checked and could NOT be confirmed from
any official MPA/MOT/PSA page (see docs/.frag_F_port.md NOT AVAILABLE) -- the
S$20bn figure that circulates is only ever attributed to secondary trade press
(Container News, gcaptain, ship-technology.com), never to MPA/MOT/PSA
themselves, so it is intentionally omitted here rather than reported as fact.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark, now_sgt

MPA_FACTSHEET = "https://www.mpa.gov.sg/media-centre/details/strenghtening-singapore-s-competitveness-as-a-hub-port-and-international-maritime-centre"
MPA_MEDIA_FACTSHEET_2026 = "https://www.mpa.gov.sg/media-centre/details/media-factsheet-charting-singapore-forward-as-a-hub-port-and-international-maritime-centre"
MPA_PORT_OF_FUTURE = "https://www.mpa.gov.sg/maritime-singapore/port-of-the-future"
MPA_PHASE2_BEGINS = "https://www.mpa.gov.sg/media-centre/details/development-of-tuas-next-generation-port-phase-2-begins"
MPA_PHASE1_RECLAIM_DONE = "https://www.mpa.gov.sg/media-centre/details/first-phase-of-tuas-port-reclamation-works-completes"
MOT_ISWARAN_PHASE1_SPEECH = "https://www.mot.gov.sg/news-resources/newsroom/remarks-by-minister-for-transport-mr-s-iswaran-at-the-mpa-25th-anniversary-completion-of-tuas-port-phase-1-reclamation-event/"
MOT_COS_2026_MURALI = "https://www.mot.gov.sg/news-resources/newsroom/speech-by-senior-minister-of-state-for-transport-and-law-mr-murali-pillai-at-ministry-of-transport-s-committee-of-supply-2026-debate/"
PSA_NEW_CHAPTER = "https://www.globalpsa.com/psa-new-chapter-tuas-port-singapore/"


def build() -> None:
    phases = [
        {
            "phase": "Phase 1", "berths": 21, "capacity_teu_per_year": 20_000_000,
            "land_hectares": 414, "reclamation_start": "2015-02", "reclamation_complete": "2021-11",
            "first_berths_operational": "2021-12",
            "status_note": "11 berths operational with 7 more scheduled by 2027 (MOT Committee of "
                           "Supply 2026 debate, 2026-03); fully-operationalised target 2027 (MPA factsheet)",
            "target_full_operation_year": 2027,
            "source_url": MPA_FACTSHEET, "source_name": "MPA Media Factsheet: Strengthening Singapore's "
            "Competitiveness as a Hub Port and International Maritime Centre",
        },
        {
            "phase": "Phase 2", "berths": 21, "capacity_teu_per_year": 21_000_000,
            "land_hectares": 387, "reclamation_start": "2018-03",
            "wharf_km": 8.6, "wharf_caissons": 227,
            "status_note": "Largest reclamation of the 4 phases (387 ha); reclamation targeted for "
                           "completion 2027",
            "target_completion_year": 2027,
            "source_url": MPA_PHASE2_BEGINS,
            "source_name": "MPA: Development of Tuas Next-Generation Port Phase 2 Begins (2019-07-04)",
        },
        {
            "phase": "Phase 3", "berths": None, "capacity_teu_per_year": None,
            "status_note": "Planning commenced; reclamation targeted for completion mid-2030s. Berth "
                           "count and TEU capacity not yet published.",
            "target_reclamation_completion": "mid-2030s",
            "source_url": MPA_PORT_OF_FUTURE, "source_name": "MPA: Port of the Future",
        },
        {
            "phase": "Phase 4", "berths": None, "capacity_teu_per_year": None,
            "status_note": "Counted in MPA/PSA's stated 'four phases' total but no phase-specific "
                           "berth count, capacity, or completion year has been published separately.",
            "source_url": MPA_PORT_OF_FUTURE, "source_name": "MPA: Port of the Future",
        },
        {
            "phase": "All phases (final build-out)", "berths": 66, "capacity_teu_per_year": 65_000_000,
            "land_hectares": 1337, "wharf_km": 26,
            "status_note": "MPA media factsheet states 66 berths / 26 km of deepwater berths at full "
                           "build-out; PSA's own 2019 release states '26 kilometres of deepwater berths'; "
                           "Minister Iswaran's Nov-2021 speech states '29 kilometres of wharf structures' "
                           "for the same end-state (both figures kept, both officially sourced).",
            "target_completion": "2040s",
            "source_url": MPA_MEDIA_FACTSHEET_2026,
            "source_name": "MPA Media Factsheet: Charting Singapore Forward as a Hub Port and "
            "International Maritime Centre",
        },
    ]
    # second citation for the 29km / 1,337ha final-state figures, kept as a separate fact so both
    # source pages are preserved rather than silently picking one
    phases.append({
        "phase": "All phases (final build-out) -- alternate wharf-length citation",
        "wharf_km": 29, "land_hectares": 1337, "capacity_teu_per_year": 65_000_000,
        "status_note": "Remarks by Minister for Transport Mr S Iswaran, MPA 25th Anniversary / Tuas Port "
                       "Phase 1 Reclamation Completion Event, 2021-11-30: 'Tuas Port will provide "
                       "shipping lines with a capacity of 65 million TEUs per year' across '29 kilometres "
                       "of wharf structures' on '1,337 hectares of land'.",
        "target_completion": "2040s",
        "source_url": MOT_ISWARAN_PHASE1_SPEECH,
        "source_name": "MOT: Remarks by Minister S Iswaran at MPA 25th Anniversary / Tuas Port Phase 1 "
        "Reclamation Completion Event (2021-11-30)",
    })

    terminal_consolidation = [
        {"terminal": "Tanjong Pagar Terminal", "moves_to_tuas_by": "2027",
         "note": "PSA expects to move all operations at Tanjong Pagar, Keppel and Brani Terminals to "
                 "Tuas Port by 2027.",
         "source_url": MPA_FACTSHEET, "source_name": "MPA Media Factsheet (strengthening-singapore's-competitiveness)"},
        {"terminal": "Keppel Terminal", "moves_to_tuas_by": "2027",
         "note": "Same 2027 consolidation as Tanjong Pagar and Brani.",
         "source_url": MPA_FACTSHEET, "source_name": "MPA Media Factsheet (strengthening-singapore's-competitiveness)"},
        {"terminal": "Brani Terminal", "moves_to_tuas_by": "2027",
         "note": "Same 2027 consolidation as Tanjong Pagar and Keppel.",
         "source_url": MPA_FACTSHEET, "source_name": "MPA Media Factsheet (strengthening-singapore's-competitiveness)"},
        {"terminal": "Pasir Panjang Terminal", "moves_to_tuas_by": "2040s",
         "note": "Operations at Pasir Panjang Terminal will be consolidated at Tuas Port by the 2040s, "
                 "once Tuas Phase 3/4 are complete.",
         "source_url": MPA_PORT_OF_FUTURE, "source_name": "MPA: Port of the Future"},
    ]
    # cross-check: PSA's own corporate site states the same two dates independently
    for row in terminal_consolidation:
        row["cross_check_source_url"] = PSA_NEW_CHAPTER
        row["cross_check_source_name"] = "PSA International: PSA Begins A New Chapter with Tuas Port (2019-10-04)"

    payload = {"phases": phases, "terminal_consolidation": terminal_consolidation}

    sources = [
        {"name": "MPA Media Factsheet: Strengthening Singapore's Competitiveness as a Hub Port and "
                  "International Maritime Centre", "publisher": "MPA", "url": MPA_FACTSHEET},
        {"name": "MPA Media Factsheet: Charting Singapore Forward as a Hub Port and International "
                  "Maritime Centre", "publisher": "MPA", "url": MPA_MEDIA_FACTSHEET_2026},
        {"name": "MPA: Port of the Future", "publisher": "MPA", "url": MPA_PORT_OF_FUTURE},
        {"name": "MPA: Development of Tuas Next-Generation Port Phase 2 Begins", "publisher": "MPA",
         "url": MPA_PHASE2_BEGINS},
        {"name": "MPA: First Phase of Tuas Port Reclamation Works Completes", "publisher": "MPA",
         "url": MPA_PHASE1_RECLAIM_DONE},
        {"name": "MOT: Remarks by Minister S Iswaran at MPA 25th Anniversary / Tuas Port Phase 1 "
                  "Reclamation Completion Event (2021-11-30)", "publisher": "Ministry of Transport",
         "url": MOT_ISWARAN_PHASE1_SPEECH},
        {"name": "MOT: Speech by Senior Minister of State Murali Pillai, Committee of Supply 2026 Debate",
         "publisher": "Ministry of Transport", "url": MOT_COS_2026_MURALI},
        {"name": "PSA International: PSA Begins A New Chapter with Tuas Port (2019-10-04)",
         "publisher": "PSA International (corporate site, scoped as official per Lane F brief)",
         "url": PSA_NEW_CHAPTER},
    ]
    notes = [
        "Every fact carries its own source_url; this is prose from official press releases/factsheets/"
        "speeches, not a queryable dataset, so there is no {t,v} time series here.",
        "Total committed investment (SGD) NOT AVAILABLE from any official MPA/MOT/PSA page checked -- "
        "see docs/.frag_F_port.md. Only secondhand trade press (not admissible per the hard rules) "
        "states a ~S$20bn figure; it is deliberately omitted from this payload.",
        "Phase 3 and Phase 4 have no published berth count or TEU capacity as of the sources checked "
        "(2026-09); recorded with berths/capacity_teu_per_year = null rather than estimated.",
    ]

    p = save_raw("strat_port_projects", payload, sources=sources, notes=notes)
    n_rows = len(phases) + len(terminal_consolidation)
    ckpt_mark("strat_port_projects", ok=n_rows > 0, rows=n_rows)
    print(f"  [strat_port_projects] {len(phases)} phase rows + {len(terminal_consolidation)} "
          f"consolidation rows -> {p}")


if __name__ == "__main__":
    build()
