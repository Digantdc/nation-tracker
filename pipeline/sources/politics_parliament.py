"""Lane B (politics_*) — Parliament composition by term (11th-15th Parliaments).

There is no single official dataset that publishes "seats by party by Parliament term",
so this builds it from two things already landed by politics_elections.py /
politics_mps.py, each kept traceable to its own source:

  1. Elected seats by party, DERIVED from politics_elections (ELD "Parliamentary General
     Election Results by Candidate"): for each constituency in a given GE year, the
     winner is the only team on a walkover (a single row with vote_percentage "na"), or
     otherwise the team with the highest vote_percentage; a GRC team's seats = its
     candidate count (each name in the "|"-joined list wins one seat). This is a
     mechanical read of Singapore's own plurality/GRC-block rules applied to published
     results, not an invented number -- and is marked "derived" in the output.
  2. Total MPs / elected / NCMP / NMP by calendar year, SOURCED verbatim from SingStat
     table M891031 ("Members Of Parliament, Annual", already saved as
     politics_mps_annual by politics_mps.py) -- covers 2012-2025 only, i.e. does not
     reach back to the 11th Parliament (2006-2011). No NCMP/NMP figure is invented for
     years outside that coverage; the term row is simply left without one.

Parliament-number <-> GE-year mapping is itself sourced, not assumed: every current MP's
`parliamentary_questions_link` on parliament.gov.sg (see politics_mps.py /
raw/politics_mps.json) points at the official Hansard search sprs.parl.gov.sg with
`parlno=15` for the Parliament elected 3 May 2025 -- e.g.
https://sprs.parl.gov.sg/search/#/result?mpId=374&section=PQ&parlno=15 for an MP first
elected in 2011. Counting back one GE at a time from that anchor gives 11th=2006,
12th=2011, 13th=2015, 14th=2020, 15th=2025.

  politics_parliament   one row per term: parliament_no, election_year, election_date,
                         seats_by_party (derived), elected/ncmp/nmp/total (SingStat, where
                         covered).
"""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import raw_data, save_raw, ckpt_mark

ELD = "Elections Department"
PARL = "Parliament of Singapore"

# parliament_no -> GE year. Anchored on sprs.parl.gov.sg parlno=15 for the 3-May-2025 GE
# (see module docstring); each prior Parliament is one GE back.
TERMS = [(11, "2006"), (12, "2011"), (13, "2015"), (14, "2020"), (15, "2025")]


def team_size(candidates_field: str) -> int:
    return len([c for c in (candidates_field or "").split("|") if c.strip()])


def winners_for_year(pge_rows: list[dict], year: str) -> list[dict]:
    by_c = {}
    for r in pge_rows:
        if r.get("year") != year:
            continue
        by_c.setdefault(r["constituency"], []).append(r)
    winners = []
    for cons, rows in by_c.items():
        if len(rows) == 1:
            w = rows[0]
            walkover = True
        else:
            def pct(r):
                try:
                    return float(r.get("vote_percentage") or -1)
                except (TypeError, ValueError):
                    return -1
            w = max(rows, key=pct)
            walkover = False
        winners.append({
            "constituency": cons, "constituency_type": w.get("constituency_type"),
            "party": w.get("party"), "seats": team_size(w.get("candidates")),
            "walkover": walkover,
        })
    return winners


def seats_by_party(winners: list[dict]) -> dict:
    out = {}
    for w in winners:
        out[w["party"]] = out.get(w["party"], 0) + w["seats"]
    return out


def annual_lookup(mps_annual: list[dict], year: str) -> dict:
    """Pull Total/Elected/NCMP/NMP for `year` out of SingStat M891031's row-of-series
    shape ({seriesNo, rowText, columns:[{key:year, value}]}) -- returns {} if that year
    isn't in the table's coverage (2012-2025)."""
    want = {"1": "total_mps", "2": "elected_mps", "3": "ncmps", "4": "nmps"}
    out = {}
    for row in mps_annual or []:
        label = want.get(row.get("seriesNo"))
        if not label:
            continue
        for c in row.get("columns", []):
            if c.get("key") == year:
                try:
                    out[label] = int(float(c["value"]))
                except (TypeError, ValueError):
                    pass
    return out


def main():
    pge = raw_data("politics_elections", default=None)
    dates = {r["year"]: r.get("polling_day") for r in (raw_data("politics_elections_dates", default=[]) or [])}
    mps_annual = raw_data("politics_mps_annual", default=[])
    if pge is None:
        print("  [error] raw/politics_elections.json not found -- run politics_elections.py first", file=sys.stderr)
        sys.exit(1)

    out = []
    for term_no, year in TERMS:
        winners = winners_for_year(pge, year)
        sbp = seats_by_party(winners)
        row = {
            "parliament_no": term_no,
            "election_year": year,
            "polling_day": dates.get(year),
            "elected_seats_by_party_derived": sbp,
            "elected_seats_total_derived": sum(sbp.values()),
            "walkover_constituencies_derived": [w["constituency"] for w in winners if w["walkover"]],
        }
        row.update(annual_lookup(mps_annual, year))     # total_mps/elected_mps/ncmps/nmps, SingStat-sourced, where covered
        if year == "2025":
            # Verified against MND's official Town-Council/constituency table (33
            # constituencies; see politics_towncouncils.py), which is one more than the
            # 32 found in this ELD CSV for 2025 -- "Marine Parade-Braddell Heights GRC"
            # (a GRC that appears in every ELD by-candidate CSV row from 1976-2020) has
            # no 2025 rows at all in the published dataset. That is a gap in ELD's own
            # export, not a parsing issue on this end: elected_seats_total_derived is
            # therefore short by that GRC's seat count (5, going by comparable GRC
            # sizes, but this script does not assume that -- it is not counted here).
            row["data_quality_note"] = (
                "ELD's Parliamentary General Election Results by Candidate CSV has no rows for "
                "'Marine Parade-Braddell Heights GRC' in 2025, though it appears in every prior "
                "GE (1976-2020) and is listed as a current constituency on MND's Town Council page "
                "(see politics_towncouncils.py). elected_seats_by_party_derived / "
                "elected_seats_total_derived for this term are undercounted by that GRC's seats."
            )
        out.append(row)
        print(f"  {term_no}th Parliament ({year}): {row['elected_seats_total_derived']} elected seats derived, "
              f"party split {sbp}, SingStat cross-check: "
              f"{ {k: row[k] for k in ('total_mps','elected_mps','ncmps','nmps') if k in row} }")

    save_raw("politics_parliament", out, sources=[
        {"name": "Parliamentary General Election Results by Candidate", "publisher": ELD,
         "url": "https://data.gov.sg/datasets/d_581a30bee57fa7d8383d6bc94739ad00/view",
         "notes": "elected_seats_* fields are derived from this by summing winning-team sizes per "
                  "constituency; walkover = a constituency with only one team on the ballot"},
        {"name": "Parliamentary General Election Dates", "publisher": ELD,
         "url": "https://data.gov.sg/datasets/d_00d89e5d100a612e36432d91493785bd/view"},
        {"name": "Members Of Parliament, Annual", "publisher": PARL + " (via SingStat Table Builder)",
         "url": "https://tablebuilder.singstat.gov.sg/table/TS/M891031", "resource_id": "M891031",
         "notes": "total_mps/elected_mps/ncmps/nmps fields, where present -- covers calendar years 2012-2025 only, "
                  "so the 11th Parliament (2006) row has none"},
        {"name": "List of Current MPs (parliamentary_questions_link -> sprs.parl.gov.sg parlno=15)",
         "publisher": PARL, "url": "https://www.parliament.gov.sg/mps/list-of-current-mps",
         "notes": "anchors the parliament_no <-> election_year mapping (see module docstring)"},
    ])
    ckpt_mark("politics_parliament", ok=True, rows=len(out))
    print(f"\n  politics_parliament: {len(out)} terms")


if __name__ == "__main__":
    main()
