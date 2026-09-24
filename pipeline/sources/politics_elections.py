"""Lane B (politics_*) — Singapore election results, official ELD data via data.gov.sg.

Fetches, one save_raw() per official endpoint (kept separate rather than merged, so
provenance per source stays exact):
  politics_elections                    Parliamentary GE results by candidate/team, 1955-2025
  politics_elections_turnout            PGE registered electors / rejected votes / spoilt ballots
  politics_elections_dates              PGE polling dates
  politics_parties                      Registered political parties
  politics_elections_presidential            Presidential Election results, 1993-2023
  politics_elections_presidential_turnout    PE registered electors / rejected / spoilt
  politics_elections_presidential_dates      PE polling dates
  politics_elections_byelections             Parliamentary by-election results by candidate
  politics_elections_byelections_turnout     By-election turnout
  politics_elections_byelections_dates       By-election dates

Source: data.gov.sg, publisher Elections Department (ELD). Collections:
  https://data.gov.sg/collections/1531/view  (Parliamentary General Election Results)
  https://data.gov.sg/collections/1530/view  (Presidential Election Results)
  https://data.gov.sg/collections/1529/view  (Parliamentary By-Election Results)
"""
import sys, os, csv, io, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_poll_download, save_raw, ckpt_mark

ELD = "Elections Department"
BASE = "https://data.gov.sg/datasets/{}/view"


def poll_csv(dataset_id: str, *, tries: int = 6, base_sleep: int = 12) -> list[dict]:
    """dgs_poll_download + CSV parse, with extra backoff for the shared 5 req/min quota."""
    last = None
    for a in range(tries):
        try:
            b = dgs_poll_download(dataset_id, ttl=86400)
            txt = b.decode("utf-8-sig", "replace")
            return list(csv.DictReader(io.StringIO(txt)))
        except Exception as e:                                   # noqa: BLE001
            last = e
            sleep_s = base_sleep * (a + 1)
            print(f"    [retry {a+1}/{tries}] {dataset_id} :: {e} -- sleeping {sleep_s}s", file=sys.stderr)
            time.sleep(sleep_s)
    raise RuntimeError(f"poll_csv giving up on {dataset_id}: {last}")


JOBS = [
    # slug, dataset_id, human name
    ("politics_elections", "d_581a30bee57fa7d8383d6bc94739ad00",
     "Parliamentary General Election Results by Candidate"),
    ("politics_elections_turnout", "d_fdfb854fcb7428b29734d2e0c0674220",
     "Parliamentary General Election - Registered Electors, Rejected Votes and Spoilt Ballots"),
    ("politics_elections_dates", "d_00d89e5d100a612e36432d91493785bd",
     "Parliamentary General Election Dates"),
    ("politics_parties", "d_ef163fd9ebc3c2f21032c29da3bd3f77",
     "List of Political Parties"),
    ("politics_elections_presidential", "d_c7f1fb58083c1c44bb8418eb4d909fd5",
     "Presidential Election Results"),
    ("politics_elections_presidential_turnout", "d_f6ac3c09e5eaf6a1d33fda03f397e619",
     "Presidential Election - Registered Electors, Rejected Votes and Spoilt Ballots"),
    ("politics_elections_presidential_dates", "d_417c05185b5b72b82f69373a088da1ce",
     "Presidential Election Dates"),
    ("politics_elections_byelections", "d_ba8da764a37ca36b34e4e5ad866294f8",
     "Parliamentary By-Election Results by Candidate"),
    ("politics_elections_byelections_turnout", "d_f237c2349833df4247d2f93102e714d5",
     "Parliamentary By-Election - Registered Electors, Rejected Votes and Spoilt Ballots"),
    ("politics_elections_byelections_dates", "d_3ae9116b99b4bc1e64883f0d75aee967",
     "Parliamentary By-Election Dates"),
]


def main():
    results = []
    for i, (slug, did, human) in enumerate(JOBS):
        print(f"[{i+1}/{len(JOBS)}] {slug} <- {human} ({did})")
        rows = poll_csv(did)
        save_raw(slug, rows, sources=[{
            "name": human, "publisher": ELD, "url": BASE.format(did),
            "dataset_id": did, "format": "CSV",
        }])
        ckpt_mark(slug, ok=True, rows=len(rows))
        results.append((slug, len(rows)))
        if i < len(JOBS) - 1:
            time.sleep(12)          # stay well under the shared 5 req/min data.gov.sg quota
    print("\n--- politics_elections* summary ---")
    for slug, n in results:
        print(f"  {slug}: {n} rows")


if __name__ == "__main__":
    main()
