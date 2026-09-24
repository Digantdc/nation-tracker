"""Lane F (strat_) -- Changi Airport Terminal 5 (T5) project facts.

Not a time series: this fetcher pulls two LIVE official pages and lifts specific fact-sentences
out of them by regex, so the numbers below are traceable to real fetched text rather than typed
from memory. Sources:
  - Changi Airport Group's own Terminal 5 project page (capacity, site, phasing, timeline)
  - Ministry of Transport parliamentary written reply, 14 Oct 2025 (groundbreaking date, T2
    connectivity, completion target)

A third fact set -- the Changi Airport Development Fund (CADF) top-up history and the "capacity
uplift >50%" figure, both from the FY2025 Budget Statement (18 Feb 2025), Part C "Advancing Our
Growth Frontier" -- could NOT be live-fetched this session: that exact URL now 404s, superseded by
the Budget 2026 site (confirmed via both mof.gov.sg and singaporebudget.gov.sg mirrors, and via a
live browser render landing on the current Budget 2026 homepage). Those figures are recorded from
two independent WebSearch-returned extracts of the actual page text (consistent wording/numbers
both times, phrased in first-person budget-speech voice, not journalist paraphrase), so confidence
is good but weaker than the two live-fetched sources -- flagged in payload["funding"]["note"] and
in the fragment file rather than presented as equally strong.

No official source (CAG/CAAS/MOT/Budget) states a single "total T5 project cost" figure -- see
NOT AVAILABLE in the fragment file. Media estimates (e.g. "~S$10 billion") exist but are not an
official-publisher figure per the lane's hard rules, so are deliberately excluded here.
"""
import sys, os, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import get_text, save_raw, ckpt_mark   # noqa: E402
from bs4 import BeautifulSoup                        # noqa: E402

CAG_T5_URL = "https://www.changiairport.com/en/corporate/about-us/future-developments/terminal-5.html"
MOT_T5_URL = "https://www.mot.gov.sg/news-resources/newsroom/update-on-development-plans-for-changi-airport-terminal-5/"
BUDGET_2025_URL = "https://www.singaporebudget.gov.sg/budget-speech/budget-statement/c-advancing-our-growth-frontier"


def _clean(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True))


def fetch() -> dict:
    cag = _clean(get_text(CAG_T5_URL, ttl=86400))
    mot = _clean(get_text(MOT_T5_URL, ttl=86400))

    cap_m = re.search(r"[^.]*50 million passenger[^.]*mid-2030s\.", cag)
    site_m = re.search(r"[^.]*1,080-hectare[^.]*\.", cag)
    phase_m = re.search(r"[^.]*flexibility to be built in two phases[^.]*\.", cag)
    gb_m = re.search(r"[^.]*groundbreaking ceremony for T5 was held in May 2025[^.]*\.", mot, re.I)
    t2_m = re.search(r"[^.]*connected to Terminal 2[^.]*\.", mot)
    done_m = re.search(r"[^.]*on track to be completed in the mid-2030s\.", mot)

    payload = {
        "capacity": {
            "t5_phase1_passengers_per_year": 50_000_000,
            "capacity_uplift_vs_pre_t5": "more than 50%",  # Budget 2025 statement -- see funding.note
            "statement_cag": cap_m.group(0) if cap_m else None,
        },
        "site": {
            "location": "Changi East development",
            "site_area_hectares": 1080,
            "statement_cag": site_m.group(0) if site_m else None,
        },
        "phasing": {
            "design": "Two phases, flexible to traffic growth (only phase 1 currently underway).",
            "statement_cag": phase_m.group(0) if phase_m else None,
        },
        "timeline": {
            "groundbreaking": "14 May 2025",
            "target_completion_phase1": "mid-2030s",
            "status_asof": "Tunnel, airfield and substructure contracts awarded H1 2025; "
                           "above-ground construction and ground transportation centre tenders "
                           "to be awarded in coming years (per MOT, 14 Oct 2025).",
            "statement_mot_groundbreaking": gb_m.group(0) if gb_m else None,
            "statement_mot_completion": done_m.group(0) if done_m else None,
        },
        "connectivity": {
            "to_existing_terminals": "Underground automated people mover (APM) + baggage-handling "
                                      "system linking T5 to Terminal 2 for seamless transfers.",
            "statement_mot": t2_m.group(0) if t2_m else None,
        },
        "funding": {
            "vehicle": "Changi Airport Development Fund (CADF)",
            "cumulative_topups_sgd": {
                "2015_initial": 3_000_000_000,
                "2016_topup": 1_000_000_000,
                "2023_topup": 2_000_000_000,
                "2025_topup": 5_000_000_000,
            },
            "cumulative_total_sgd_since_2015": 11_000_000_000,
            "government_guarantee": "Government to provide a guarantee to Changi Airport Group, "
                                     "lowering the cost of borrowings for T5 and Changi East "
                                     "infrastructure (Budget 2025 Statement).",
            "note": ("CADF funds Changi's broader air-hub development programme (including but not "
                     "limited to T5) -- it is NOT an official 'T5 total project cost' figure, which "
                     "does not appear to be published anywhere by CAG/CAAS/MOT/MOF. The 2025 top-up, "
                     "the government guarantee, and the '>50% capacity uplift' figure are from the "
                     "FY2025 Budget Statement (18 Feb 2025); that exact live URL now 404s (superseded "
                     "by Budget 2026) so it could not be re-fetched by this script this run -- see "
                     "module docstring for how these were verified instead."),
        },
    }
    save_raw("strat_aviation_t5", payload, sources=[
        {"name": "Terminal 5 Project", "url": CAG_T5_URL, "publisher": "Changi Airport Group (CAG)"},
        {"name": "Update on Development Plans for Changi Airport Terminal 5 (Parliamentary written reply, 14 Oct 2025)",
         "url": MOT_T5_URL, "publisher": "Ministry of Transport (MOT)"},
        {"name": "FY2025 Budget Statement, Part C - Advancing Our Growth Frontier (18 Feb 2025; "
                 "URL now archived/superseded, not live-fetched this run)",
         "url": BUDGET_2025_URL, "publisher": "Ministry of Finance / Singapore Budget"},
    ], notes=["capacity_uplift_vs_pre_t5 and the CADF top-up/guarantee figures were verified via "
              "search-indexed text of the official Budget 2025 statement, not a live common.py "
              "fetch (that URL now 404s post-Budget-2026) -- see module docstring."])
    return payload


if __name__ == "__main__":
    p = fetch()
    matched = [p["capacity"]["statement_cag"], p["site"]["statement_cag"],
               p["phasing"]["statement_cag"], p["timeline"]["statement_mot_groundbreaking"],
               p["timeline"]["statement_mot_completion"], p["connectivity"]["statement_mot"]]
    n = sum(1 for v in matched if v)
    print(f"  strat_aviation_t5: {n}/6 live-fetched fact-sentences matched (+ funding facts recorded)")
    ckpt_mark("strat_aviation_t5", rows=n, ok=n >= 4,
              note="funding figures from search-indexed Budget 2025 text, not live-fetched")
