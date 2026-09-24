"""Lane F (strat_) -- National Service intake / SAF manpower.

Singapore does NOT officially publish SAF regular, NSF, or NSmen force-strength
totals (standing OPSEC policy, verified below by direct search of mindef.gov.sg
and parliament.gov.sg -- see notes[]). The one genuinely-disclosed numeric
series is National Service full-time enlistment (intake), given as 5-year
annual averages in a Feb 2026 MINDEF written Parliamentary reply covering all
three uniformed services (SAF conscription is legally one NS system spanning
SAF/SPF/SCDF), plus one older MINDEF public statement from 2011.

This is a hand-verified small dataset (WebFetch-checked against the primary
source below), not an API pull -- there is no datastore/CSV endpoint for
Parliamentary replies. Every figure here was fetched and quote-checked
against https://www.mindef.gov.sg/news-and-events/latest-releases/12feb26-pq/
and https://www.mindef.gov.sg/news-and-events/latest-releases/2011mar14-forum-letter-076/
on 2026-09-03.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark  # noqa: E402

SLUG = "strat_defence_manpower"

PQ_2026 = "https://www.mindef.gov.sg/news-and-events/latest-releases/12feb26-pq/"
FORUM_2011 = "https://www.mindef.gov.sg/news-and-events/latest-releases/2011mar14-forum-letter-076/"


def main() -> None:
    out = [
        # National Service full-time enlistment, 5-year annual averages, by uniformed agency.
        # MINDEF written PQ reply, Coordinating Minister for Public Services and Minister for
        # Defence Chan Chun Sing, 12 Feb 2026, answering Mr Kenneth Tiong Boon Kiat's question on
        # "full-time National Servicemen enlisted over the last 10 years by agency". MINDEF gave
        # 5-year averages only (stated year-by-year figures as "less meaningful"), rounded to the
        # nearest 100.
        {"category": "ns_intake_annual_avg", "agency": "SAF", "period": "2016-2020",
         "avg_annual_enlistment": 19100, "rounding": "nearest 100", "source_url": PQ_2026},
        {"category": "ns_intake_annual_avg", "agency": "SAF", "period": "2021-2025",
         "avg_annual_enlistment": 17300, "rounding": "nearest 100", "source_url": PQ_2026},
        {"category": "ns_intake_annual_avg", "agency": "SPF", "period": "2016-2020",
         "avg_annual_enlistment": 2400, "rounding": "nearest 100", "source_url": PQ_2026},
        {"category": "ns_intake_annual_avg", "agency": "SPF", "period": "2021-2025",
         "avg_annual_enlistment": 2200, "rounding": "nearest 100", "source_url": PQ_2026},
        {"category": "ns_intake_annual_avg", "agency": "SCDF", "period": "2016-2020",
         "avg_annual_enlistment": 1900, "rounding": "nearest 100", "source_url": PQ_2026},
        {"category": "ns_intake_annual_avg", "agency": "SCDF", "period": "2021-2025",
         "avg_annual_enlistment": 1800, "rounding": "nearest 100", "source_url": PQ_2026},
        # Completion rate, same reply.
        {"category": "ns_completion_rate", "agency": "all (SAF+SPF+SCDF)", "period": "2016-2025",
         "value_text": "consistently exceeded 95%",
         "note": "share of full-time enlistees who progress to complete their two-year term", "source_url": PQ_2026},
        # Older standalone MINDEF public statement -- not on the same 5-year-average basis as the
        # 2026 PQ reply, kept separate rather than spliced into the series above.
        {"category": "ns_intake_historical_statement", "agency": "all (unspecified split)", "period": "2011",
         "value_text": "more than 20,000 enlistees every year",
         "note": "MINDEF Response to Straits Times Forum Letters on NS enlistment scheduling, 14 Mar 2011; "
                 "predates the agency-level 5-year-average breakdown format used from the 2026 PQ reply.",
         "source_url": FORUM_2011},
    ]

    notes = [
        "Singapore has a longstanding, deliberate policy of NOT disclosing exact SAF Regular, "
        "full-time NSF, or NSmen (operationally ready reservist) force-strength totals, in any year "
        "-- these are treated as classified/OPSEC. Verified directly: searched mindef.gov.sg and "
        "parliament.gov.sg Hansard for SAF/NSF/NSmen strength figures across COS speeches 2014-2026 "
        "and Parliamentary Question replies; no total headcount for any of the three categories was "
        "found in any year. See docs/.frag_F_defence.md ## NOT AVAILABLE for the specific checks made.",
        "The only close approach found: Oral PQ Reply by Minister Ng Eng Hen, 9 May 2022, on "
        "servicewomen, states '...more than 1,600 uniformed servicewomen in the SAF who make up "
        "about 8% of our Regulars.' This is a ratio disclosure, not a headcount -- back-solving it "
        "for an implied total Regulars figure would be an ESTIMATE derived by us, not an official "
        "number, so it is deliberately NOT included as a data row here.",
        "NS intake/enlistment figures above ARE an official disclosure (distinct from force-strength "
        "stocks) and are given as 5-year rolling averages by MINDEF's own choice, not annual figures "
        "-- MINDEF's reply explicitly frames single-year figures as 'less meaningful'. Do not "
        "interpolate an annual figure from these averages.",
    ]
    sources = [
        {"name": "Written PQ Reply: Ten-Year Breakdown of Full-Time National Servicemen Numbers "
                 "(Kenneth Tiong Boon Kiat, ans. Chan Chun Sing, 12 Feb 2026)",
         "url": PQ_2026, "publisher": "MINDEF / Parliament of Singapore"},
        {"name": "MINDEF Response to Straits Times Forum Letters on NS Enlistment (14 Mar 2011)",
         "url": FORUM_2011, "publisher": "MINDEF"},
    ]
    save_raw(SLUG, out, sources=sources, notes=notes)
    ckpt_mark(SLUG, ok=len(out) > 0, rows=len(out), note="NS intake only; strength=NOT AVAILABLE")
    print(f"{SLUG}: {len(out)} rows (NS intake/enlistment only -- SAF/NSF/NSmen strength NOT AVAILABLE, see notes)")


if __name__ == "__main__":
    main()
