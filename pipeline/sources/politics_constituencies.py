"""Lane B (politics_*) — GRCs and SMCs.

  politics_constituencies_current      Every current (15th Parliament) constituency:
                                        name, type (GRC/SMC), seat count, MPs elected --
                                        grouped straight out of politics_mps.py's raw
                                        output (which itself carries the constituency's
                                        already-joined MP list from parliament.gov.sg).
  politics_constituencies_historical   Constituency list per General Election year,
                                        1955-2025: name, type, seats and winning party --
                                        DERIVED from politics_elections (ELD results by
                                        candidate): a constituency's seat count is its
                                        winning team's candidate count (walkover or
                                        highest vote share -- Singapore is first-past-
                                        the-post/block vote, no separate "seats" column
                                        is published per constituency so this is read
                                        mechanically off the official results, not
                                        invented).

Depends on raw/politics_mps.json and raw/politics_elections.json already existing --
run politics_mps.py and politics_elections.py first.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import raw_data, save_raw, ckpt_mark

ELD = "Elections Department"
PARL = "Parliament of Singapore"


def build_current() -> list[dict]:
    mps = raw_data("politics_mps", default=None)
    if mps is None:
        print("  [error] raw/politics_mps.json not found -- run politics_mps.py first", file=sys.stderr)
        return []
    by_c = {}
    for r in mps:
        cname = r.get("constituency")
        if not cname:
            continue                                    # NCMPs/NMPs have no constituency
        by_c.setdefault(cname, {
            "constituency": cname,
            "constituency_type": r.get("constituency_type"),
            "seat_count": r.get("constituency_seat_count"),
            "mapping_status": r.get("constituency_mapping_status"),
            "mps": [],
        })["mps"].append({"full_name": r.get("full_name"), "party_affliation": r.get("party_affliation")})
    out = sorted(by_c.values(), key=lambda x: x["constituency"])
    for c in out:
        if c["seat_count"] and len(c["mps"]) != c["seat_count"]:
            # Seen for "Marine Parade-Braddell Heights GRC": parliament.gov.sg's own
            # constituency record declares 5 seats but only 4 MP records currently
            # resolve to it -- consistent with the same GRC being entirely absent from
            # ELD's 2025 by-candidate results (see politics_parliament.py's note).
            c["data_quality_note"] = (
                f"constituency record declares {c['seat_count']} seat(s) but only "
                f"{len(c['mps'])} MP record(s) currently resolve to it"
            )
    return out


def team_size(candidates_field: str) -> int:
    return len([c for c in (candidates_field or "").split("|") if c.strip()])


def build_historical() -> list[dict]:
    pge = raw_data("politics_elections", default=None)
    if pge is None:
        print("  [error] raw/politics_elections.json not found -- run politics_elections.py first", file=sys.stderr)
        return []
    by_yc = {}
    for r in pge:
        key = (r["year"], r["constituency"])
        by_yc.setdefault(key, []).append(r)
    out = []
    for (year, cons), rows in by_yc.items():
        if len(rows) == 1:
            w, walkover = rows[0], True
        else:
            def pct(r):
                try:
                    return float(r.get("vote_percentage") or -1)
                except (TypeError, ValueError):
                    return -1
            w, walkover = max(rows, key=pct), False
        out.append({
            "year": year, "constituency": cons, "constituency_type": w.get("constituency_type"),
            "seats_derived": team_size(w.get("candidates")),
            "winning_party": w.get("party"), "walkover": walkover,
        })
    return sorted(out, key=lambda x: (x["year"], x["constituency"]))


def main():
    current = build_current()
    save_raw("politics_constituencies_current", current, sources=[{
        "name": "List of Current MPs (constituency field)", "publisher": PARL,
        "url": "https://www.parliament.gov.sg/mps/list-of-current-mps",
        "notes": "seat_count = number of MPs parliament.gov.sg's own constituency record lists",
    }])
    ckpt_mark("politics_constituencies_current", ok=True, rows=len(current))
    print(f"  politics_constituencies_current: {len(current)} constituencies")

    hist = build_historical()
    save_raw("politics_constituencies_historical", hist, sources=[{
        "name": "Parliamentary General Election Results by Candidate", "publisher": ELD,
        "url": "https://data.gov.sg/datasets/d_581a30bee57fa7d8383d6bc94739ad00/view",
        "notes": "seats_derived = winning team's candidate count per constituency-year; "
                 "see politics_parliament.py's note on the 2025 Marine Parade-Braddell Heights GRC gap",
    }])
    ckpt_mark("politics_constituencies_historical", ok=True, rows=len(hist))
    years = sorted(set(h["year"] for h in hist))
    print(f"  politics_constituencies_historical: {len(hist)} constituency-year rows, "
          f"{years[0]}-{years[-1]} ({len(years)} election years)")


if __name__ == "__main__":
    main()
