"""society_lifestyle -- the "how Singaporeans live" residue: recreation & culture spending (from
HES, already landed by society_households), car ownership rate per household (derived from
society_vehicles / society_households), and documented checks on golf-course land leases and
private/country club counts. Run society_households.py and society_vehicles.py first.

Golf course membership pricing and a golf-course/country-club count/land-lease register have NO
official structured-data source (checked SingStat, data.gov.sg dataset catalogue, and SportSG's
own facilities list -- see notes/docs/SOURCES_E.md ## NOT AVAILABLE). Live web search was
unavailable in this session (WebSearch budget exhausted; WebFetch on MND/SLA newsroom pages
returned JS-shell only, no renderable press-release list) -- so no news/press-release lease-expiry
facts are asserted here; this fetcher records what was checked, not invented figures.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark, raw_data
from society_lib import src, count_rows

DGS_DS = "https://data.gov.sg/datasets/{}/view"


def main():
    payload, sources, notes = {}, [], []

    hh = raw_data("society_households", {}) or {}
    rec_cult = [r for r in hh.get("household_expenditure_by_category", [])
                if r.get("series", "").strip().lower().startswith("recreation")]
    payload["recreation_culture_expenditure"] = rec_cult
    if rec_cult:
        sources.append(src("Average Monthly Household Expenditure -- Recreation, Sport And "
                            "Culture (subset of society_households/household_expenditure_by_category)",
                            "internal:society_households", "Singapore Department of Statistics (data.gov.sg)"))
    else:
        notes.append("recreation_culture_expenditure is EMPTY -- run society_households.py "
                     "first (it must land data/raw/society_households.json before this script "
                     "can read the 'Recreation, Sport And Culture' HES category out of it).")

    veh = raw_data("society_vehicles", {}) or {}
    car_pts = {}
    for r in veh.get("by_type_annual", {}).get("Total > Private & Company Cars", {}).get("points", []):
        car_pts[r["t"]] = r["v"]
    hh_pts = {}
    for r in hh.get("households_by_dwelling_type", {}).get("Resident Households", {}).get("points", []):
        hh_pts[r["t"]] = r["v"]
    years = sorted(set(car_pts) & set(hh_pts))
    payload["car_ownership_rate_per_household_derived"] = [
        {"t": y, "v": round(car_pts[y] / hh_pts[y], 4)} for y in years if hh_pts[y]
    ]
    if years:
        notes.append("car_ownership_rate_per_household_derived[t].v = private_and_company_cars"
                     "_stock[t] / resident_households[t] (both raw counts, unit='Number' in "
                     "SingStat) -- DERIVED from two official series already landed by this lane "
                     "(society_vehicles/by_type_annual 'Total > Private & Company Cars'; "
                     "society_households/households_by_dwelling_type 'Resident Households'). "
                     "Excludes taxis/private-hire/company-pool cars other than the 'Private & "
                     "Company Cars' category SingStat itself separates out from Taxis/Private "
                     "Hire Cars. No official 'car ownership rate per household' series is "
                     "separately published.")
    else:
        notes.append("car_ownership_rate_per_household_derived is EMPTY -- run "
                     "society_vehicles.py and society_households.py first.")

    notes.append("## GOLF -- NOT AVAILABLE. No official SG source publishes golf-club membership "
                 "prices (expected -- private commercial pricing, not government data). Checked "
                 "for an official land-lease register / count of golf courses: SingStat keyword "
                 "search ('golf', 'country club') = 0 hits; data.gov.sg dataset catalogue (4,624 "
                 "datasets scanned for 'golf') = 0 hits; SportSG's own public facilities dataset "
                 "(d_9b87bab59d036a60fad2a91530e10773, 45 facilities) contains no golf venues -- "
                 "private golf/country clubs sit on SLA state-land leases administered outside "
                 "SportSG's public-facility register. SLA's 'Breakdown by Use of SLA Managed "
                 "Properties' dataset (d_e89cd21c636e5b7588b73cec0090de00) only reports GFA by "
                 "broad usage category (Residential/Commercial/Industrial/Social-Civic/Vacant), "
                 "not per-site leases. Individual lease-expiry/non-renewal announcements (e.g. for "
                 "specific clubs) are typically made via MND/SLA press releases or Parliamentary "
                 "replies (sprs.parl.gov.sg) rather than structured data -- this session's "
                 "WebSearch quota was exhausted (shared across concurrently-running lane agents) "
                 "before this fetcher could search for them, and WebFetch against the MND "
                 "newsroom index page returned only its JS app shell (no renderable release "
                 "list). Logged here rather than guessed at.")
    notes.append("## PRIVATE / COUNTRY CLUB COUNT -- NOT AVAILABLE. No official enumerated list "
                 "found. Checked: SingStat ('registered societies', 'club' -- no matching "
                 "official count table), data.gov.sg ('club' keyword -- only Community Clubs, "
                 "which are public People's Association facilities, not private members' clubs). "
                 "The Registry of Societies (under MHA) is the plausible official registrar of "
                 "private clubs as societies, but does not publish an open categorised dataset.")

    save_raw("society_lifestyle", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_lifestyle", ok=True, rows=rows)
    print(f"society_lifestyle OK: {list(payload.keys())}, ~{rows} data points (golf + club count: NOT AVAILABLE, see notes)")


if __name__ == "__main__":
    main()
