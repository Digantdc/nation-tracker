"""Lane B (politics_*) — Cabinet and office-holders.

  politics_cabinet             The Cabinet proper (PM/DPM/SM/Coordinating Minister/Minister),
                                as published by pmo.gov.sg, parsed into a name/title/ministry
                                mapping so another lane can join ministry budgets to it.
  politics_cabinet_officeholders  Broader office-holder roster incl. non-Cabinet ranks (Minister
                                of State, Senior Minister of State, Senior Parliamentary
                                Secretary, Mayor, Speaker) -- cross-checked from the same
                                parliament.gov.sg MP roster politics_mps was built from.
  politics_cabinet_annual      SingStat "Number of Ministers by Sex, Annual" 1999-2025.

Sources: https://www.pmo.gov.sg/about-us/the-cabinet/ (Prime Minister's Office) and
https://www.parliament.gov.sg/mps/list-of-current-mps (Parliament of Singapore).
"""
import sys, os, re, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import get_text, singstat_table, save_raw, ckpt_mark, raw_data

PMO_URL = "https://www.pmo.gov.sg/about-us/the-cabinet/"
PMO = "Prime Minister's Office"
PARL = "Parliament of Singapore"

NON_OFFICE_DESIGNATIONS = {
    "Member of Parliament", "Nominated Member of Parliament",
    "Non-Constituency Member of Parliament", "Deputy Speaker",
}

# Portfolio-text -> ministry-name parsing.
#
# Titles glue several roles together with "and"/"&"/commas (e.g. "Minister of State,
# Ministry of Culture, Community and Youth & Ministry of Transport"), and the ministry
# names themselves can contain "and"/commas ("Ministry of Culture, Community and
# Youth"), so splitting on punctuation is ambiguous and was producing wrong, truncated
# names (e.g. "Ministry of Culture"). Instead we match each title against a whitelist of
# real ministry names -- built from the pmo.gov.sg Cabinet titles themselves, where the
# full names appear unambiguously -- and only ever emit a name from that closed set.
# "Coordinating Minister for <policy area>" (e.g. National Security, Social Policies,
# Public Services) is a cross-ministry oversight role, not a ministry, so it is excluded
# via the negative lookbehind when building the whitelist: parsing it the same way as
# "Minister for <ministry>" would fabricate a ministry that does not exist.
_MINISTRY_PAT = re.compile(r"(?<!Coordinating )Minister(?:\s+of\s+State|\s*,)?\s+for\s+([A-Za-z,&\-\s]+?)(?=$|\s+and\s+(?:Second|Senior|Minister)|\s*\(|,\s*Ministry)")
_PMO_NAME = "Prime Minister's Office"
_PMO_PAT = re.compile(r"Prime Minister['’]s Office")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("&", "and").replace("’", "'")).strip().lower()


def build_ministry_whitelist(cabinet_titles: list[str]) -> list[str]:
    found = set()
    for ti in cabinet_titles:
        for m in _MINISTRY_PAT.finditer(ti):
            found.add("Ministry of " + m.group(1).strip().rstrip(","))
        if _PMO_PAT.search(ti):
            found.add(_PMO_NAME)
    return sorted(found)


def parse_portfolios(title: str, whitelist: list[str] | None = None) -> list[str]:
    """Extract ministry names mentioned in a title string, restricted to a closed set
    of real ministry names so nothing gets fabricated.

    Two complementary passes, since these titles use two different phrasings and
    neither pass alone covers both:
      1. Whitelist substring match ("Ministry of Culture, Community and Youth &
         Ministry of Transport") -- robust to ministry names that themselves contain a
         comma or "and", which naive punctuation-splitting truncates.
      2. Regex "Minister for X" match ("Minister for Law & Second Minister for Home
         Affairs"), where X is looked up against the whitelist's tails (the part after
         "Ministry of ") rather than emitted raw -- so an unrecognised fragment (e.g. a
         "Coordinating Minister for <policy area>" or "Minister-in-charge of <topic>"
         with no named ministry) is dropped rather than guessed into a fake ministry.
    With `whitelist=None` (only used while building the whitelist from the Cabinet's own
    titles), pass 2 is emitted raw since there is nothing to look up yet.
    """
    if not title:
        return []
    if whitelist is None:
        found = [("Ministry of " + m.group(1).strip().rstrip(","))
                  for m in _MINISTRY_PAT.finditer(title)]
        if _PMO_PAT.search(title):
            found.append(_PMO_NAME)
        return list(dict.fromkeys(found))

    nt = _norm(title)
    found = [w for w in whitelist if _norm(w) in nt]

    tails = {_norm(w[len("Ministry of "):]): w for w in whitelist if w.startswith("Ministry of ")}
    for m in _MINISTRY_PAT.finditer(title.replace("&", " and ")):
        frag = _norm(m.group(1))
        if frag in tails:
            found.append(tails[frag])

    return list(dict.fromkeys(found))


def fetch_cabinet() -> list[dict]:
    t = get_text(PMO_URL, ttl=3600)
    blocks = re.findall(r"self\.__next_f\.push\((\[.*?\])\)</script>", t, re.S)
    decoded = []
    for b in blocks:
        try:
            arr = json.loads(b)
            decoded.append(arr[1] if len(arr) > 1 else "")
        except Exception:
            decoded.append("")
    full = "\n".join(decoded)
    names = re.findall(r'"children":\["((?:Mr|Ms|Dr|Prof|Mrs)[^"]+?)",\[', full)
    titles = re.findall(r'"className":"prose-body-base text-base-content","children":"([^"]+)"', full)
    if not names or len(names) != len(titles):
        raise RuntimeError(f"pmo cabinet scrape mismatch: {len(names)} names vs {len(titles)} titles")
    whitelist = build_ministry_whitelist(titles)
    out = []
    for n, ti in zip(names, titles):
        out.append({"name": n, "title": ti, "portfolios_parsed": parse_portfolios(ti, whitelist)})
    return out, whitelist


def office_holders_from_mps(whitelist: list[str]) -> list[dict]:
    mps = raw_data("politics_mps", default=None)
    if mps is None:
        print("  [warn] raw/politics_mps.json not found -- run politics_mps.py first; skipping cross-check", file=sys.stderr)
        return []
    out = []
    for r in mps:
        desig = r.get("designation")
        if desig and desig.strip() not in NON_OFFICE_DESIGNATIONS:
            out.append({
                "name": r.get("full_name"), "title": desig.strip(),
                "party_affliation": r.get("party_affliation"),
                "constituency": r.get("constituency"),
                "portfolios_parsed": parse_portfolios(desig, whitelist),
            })
    return out


def main():
    cabinet, whitelist = fetch_cabinet()
    save_raw("politics_cabinet", cabinet, sources=[{
        "name": "The Cabinet", "publisher": PMO, "url": PMO_URL,
        "format": "HTML (Next.js RSC payload)",
        "notes": "complete list of Cabinet appointments as published; snapshot date is on the live page",
    }])
    ckpt_mark("politics_cabinet", ok=True, rows=len(cabinet))
    print(f"  politics_cabinet: {len(cabinet)} members")
    print(f"  ministry whitelist ({len(whitelist)}): {whitelist}")

    officeholders = office_holders_from_mps(whitelist)
    save_raw("politics_cabinet_officeholders", officeholders, sources=[{
        "name": "List of Current MPs (designation field)", "publisher": PARL,
        "url": "https://www.parliament.gov.sg/mps/list-of-current-mps",
        "format": "HTML (Next.js/Directus RSC payload)",
        "notes": "broader than Cabinet: includes Minister of State / Senior Minister of State / "
                 "Senior Parliamentary Secretary / Mayor / Speaker ranks",
    }])
    ckpt_mark("politics_cabinet_officeholders", ok=True, rows=len(officeholders))
    print(f"  politics_cabinet_officeholders: {len(officeholders)} office holders")

    js = singstat_table("M920261", ttl=86400)
    rows = (js.get("Data", {}) or {}).get("row", [])
    save_raw("politics_cabinet_annual", rows, sources=[{
        "name": "Number Of Ministers By Sex, Annual", "publisher": PARL + " (via SingStat Table Builder)",
        "url": "https://tablebuilder.singstat.gov.sg/table/TS/M920261", "resource_id": "M920261",
        "format": "JSON",
    }])
    ckpt_mark("politics_cabinet_annual", ok=True, rows=len(rows))
    print(f"  politics_cabinet_annual: {len(rows)} series")


if __name__ == "__main__":
    main()
