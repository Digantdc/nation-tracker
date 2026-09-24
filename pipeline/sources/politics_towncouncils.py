"""Lane B (politics_*) — Town Councils.

Source: MND (Ministry of National Development) "About Town Councils" page, which carries
an official table of all 19 Town Councils and the constituencies each covers (current as
at the 2025 GE boundary review). MND states there are 19 Town Councils Singapore-wide.

  politics_towncouncils   one row per TC: name, constituencies covered (as published),
                           managing_party (derived: the party holding those
                           constituencies per politics_elections' 2025 results -- a Town
                           Council is formed and run by the MP(s) elected for the
                           constituencies it covers, so this is a direct, mechanical
                           read of two official sources, not an invented fact).

Never invent a number: if a constituency named in the MND table has no matching 2025
winner in politics_elections (see politics_parliament.py's data-quality note on the
missing "Marine Parade-Braddell Heights GRC" row), managing_party is left null rather
than guessed.
"""
import sys, os, re, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import get_text, raw_data, save_raw, ckpt_mark

MND_URL = "https://www.mnd.gov.sg/our-work/regulating-town-councils/about-town-councils"
MND = "Ministry of National Development"


def fetch_tc_table() -> list[dict]:
    t = get_text(MND_URL, ttl=86400)
    blocks = re.findall(r"self\.__next_f\.push\((\[.*?\])\)</script>", t, re.S)
    decoded = []
    for b in blocks:
        try:
            arr = json.loads(b)
            decoded.append(arr[1] if len(arr) > 1 else "")
        except Exception:
            decoded.append("")
    full = "\n".join(decoded)
    anchor = full.find("<strong>Town Council</strong>")
    if anchor < 0:
        raise RuntimeError("could not locate the Town Council table on the MND page")
    start = full.rfind("<table", 0, anchor)
    end = full.find("</table>", anchor) + len("</table>")
    tbl = full[start:end]
    rows_html = re.findall(r"<tr[^>]*>(.*?)</tr>", tbl, re.S)
    out = []
    for rh in rows_html[1:]:                      # skip header row
        cells = re.findall(r"<td[^>]*>(.*?)</td>", rh, re.S)
        if len(cells) != 2:
            continue
        name = re.sub(r"<[^>]+>", "", cells[0]).strip()
        cons = [c.strip() for c in re.split(r"<br\s*/?>", cells[1]) if c.strip()]
        if name:
            out.append({"town_council": name, "constituencies": cons})
    return out


def winner_party_by_constituency(year: str) -> dict:
    pge = raw_data("politics_elections", default=[]) or []
    by_c = {}
    for r in pge:
        if r.get("year") != year:
            continue
        by_c.setdefault(r["constituency"], []).append(r)
    out = {}
    for cons, rows in by_c.items():
        if len(rows) == 1:
            w = rows[0]
        else:
            def pct(r):
                try:
                    return float(r.get("vote_percentage") or -1)
                except (TypeError, ValueError):
                    return -1
            w = max(rows, key=pct)
        ctype = w.get("constituency_type") or ""
        full_name = f"{cons} {ctype}".strip()
        out[full_name] = w.get("party")
    return out


def main():
    tcs = fetch_tc_table()
    winners = winner_party_by_constituency("2025")
    for tc in tcs:
        parties = sorted({winners[c] for c in tc["constituencies"] if c in winners})
        tc["managing_party_derived"] = parties[0] if len(parties) == 1 else (parties or None)
        missing = [c for c in tc["constituencies"] if c not in winners]
        if missing:
            tc["constituencies_missing_2025_result"] = missing   # see politics_parliament.py note

    save_raw("politics_towncouncils", tcs, sources=[
        {"name": "About Town Councils", "publisher": MND, "url": MND_URL,
         "format": "HTML (Next.js RSC payload)",
         "notes": f"{len(tcs)} Town Councils and the constituencies each covers, as published"},
        {"name": "Parliamentary General Election Results by Candidate (2025)", "publisher": "Elections Department",
         "url": "https://data.gov.sg/datasets/d_581a30bee57fa7d8383d6bc94739ad00/view",
         "notes": "managing_party_derived is the 2025 winning party for the TC's constituencies"},
    ])
    ckpt_mark("politics_towncouncils", ok=True, rows=len(tcs))
    print(f"  politics_towncouncils: {len(tcs)} town councils")
    for tc in tcs:
        flag = " [!missing 2025 result: " + ", ".join(tc.get("constituencies_missing_2025_result", [])) + "]" \
            if tc.get("constituencies_missing_2025_result") else ""
        print(f"    {tc['town_council']}: {tc['constituencies']} -> {tc['managing_party_derived']}{flag}")


if __name__ == "__main__":
    main()
