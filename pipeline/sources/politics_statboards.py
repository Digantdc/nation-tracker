"""Lane B (politics_*) — Singapore statutory boards register.

Source: the Public Sector (Governance) Act 2018, First/Second/Third Schedules (Singapore
Statutes Online, sso.agc.gov.sg -- publisher: Attorney-General's Chambers). This is the
legally definitive register of Singapore's statutory boards ("public bodies"), grouped
into Group 1/2/3 by governance tier, each with its constitutional Act -- fetched as the
consolidated PDF so it reflects the current in-force text (this copy is the "Informal
Consolidation - version in force from 1/8/2026" edition, i.e. it already includes 2025/
2026 amendments such as the Communicable Diseases Agency and Skills and Workforce
Development Agency, and marks recently-dissolved bodies as "[Deleted by Act ...]").

  politics_statboards   one row per public body: number, name, constitutional_act, group
                         (1A/1B/1C/2A/2B/3A/3B), status ("active" or the deletion note).

Data.gov.sg (paged through in full, ~4,600 datasets), SGDI (sgdi.gov.sg -- a JS
single-page app with no static bulk listing reachable by a plain HTTP fetch) and this Act
were all checked for a *ministry-tagged* board registry; none exists in a form this
fetcher could pull programmatically, so parent_ministry is NOT populated here -- seeing
it correctly would need a per-board lookup this session did not have budget for. See
docs/SOURCES_POLITICS.md's NOT AVAILABLE section. politics_ministries below (the 16
current ministries, read off the Cabinet's own portfolios) is the closest available
"ministry side" of that mapping.

PDF text extraction (pypdf) mis-renders a small, consistent set of tokens in this
particular PDF's font (a stray space inside e.g. "Technology" -> "T echnology",
"Aviation" -> "A viation") -- fixed via an explicit, auditable find/replace list built by
inspecting the extracted text, not a generic heuristic, so nothing else is altered.
"""
import sys, os, re, json, difflib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import fetch, save_raw, ckpt_mark, load_raw

AGC = "Attorney-General's Chambers (Singapore Statutes Online)"
PMO = "Prime Minister's Office"
PDF_URL = "https://sso.agc.gov.sg/Act/PSGA2018?ViewType=Pdf"

# Explicit, observed PDF-extraction artifacts in this document only -- see module
# docstring. Order matters: fix the 2-part "Office" artifacts before the generic ones.
_TEXT_FIXES = [
    ("Offi ce", "Office"), ("Of fice", "Office"),
    ("T echnology", "Technology"), ("T echnical", "Technical"),
    ("T ransport", "Transport"), ("T own", "Town"), ("T eam", "Team"),
    ("T ourism", "Tourism"), ("T otalisator", "Totalisator"), ("T emasek", "Temasek"),
    ("A viation", "Aviation"), ("Ener gy", "Energy"), ("Y usof", "Yusof"),
    ("W orkforce", "Workforce"), ("T raditional", "Traditional"),
    ("People’ s", "People's"), ("\n1 1.", "\n11."),
]

_ENTRY_PAT = re.compile(r"(?:^|\n)(\d+[A-Z]?)\.\s+(.*?)(?=\n\d+[A-Z]?\.\s|\Z)", re.S)

# Recurring page footer/header boilerplate (e.g. "Public Sector (Governance) Act
# 20182020 Ed. 38 Informal Consolidation - version in force from 1/8/2026 FIRST
# SCHEDULE - continued Public body Constitutional Act") lands mid-text at every page
# break with no entry-number before it, so it glues onto whichever entry precedes the
# break unless stripped first. The page number is extracted inconsistently by pypdf --
# sometimes right after "2018", sometimes right after "Ed." -- hence the two \d* slots.
_FOOTER_PAT = re.compile(
    r"Public Sector\s*\(Governance\)\s*Act\s*2018\d*\s*2020\s*Ed\.\s*\d*\s*"
    r"Informal Consolidation\s*[–-]\s*version in force from 1/8/2026\s*"
    r"(?:(?:FIRST|SECOND|THIRD) SCHEDULE\s*[—-]\s*continued\s*)?"
    r"(?:Public body Constitutional Act\s*)?"
)
# "P AR T <n>" Part-boundary labels carry no information this parser needs (Group
# boundaries are found via the "GROUP <1A|1B|...> PUBLIC BODIES" headings instead), so
# they are dropped unconditionally rather than handled as part/group structure.
_PART_PAT = re.compile(r"\bP\s*AR\s*T\s*\d+\b\s*")


def clean_text(t: str) -> str:
    for bad, good in _TEXT_FIXES:
        t = t.replace(bad, good)
    return t


def split_name_and_act(body: str):
    """body is "<Public body name> <that name, ~repeated, as it opens the Constitutional
    Act's title> Act <year>" (the PDF table's two columns, flattened by text extraction
    with no delimiter between them). The repeat is usually exact but sometimes a
    shortened variant (e.g. body "Institute of Technical Education, Singapore" vs Act
    "Institute of Technical Education Act 1992"), so the split point is found by
    scanning candidate word-boundary splits of the pre-"Act <year>" text and taking the
    one where the two halves are most textually similar -- the correct boundary between
    two (near-)copies of the same name -- rather than assuming a byte-exact repeat.
    """
    # A trailing "[10/2018; 11/2019; ...]" is an SSO amendment-citation footnote (seen
    # on the People's Association entry), not part of the Act name -- allowed but not
    # captured, so it doesn't block the "Act <year>$" end-anchor below.
    m = re.search(r"Act (\d{4}[A-Za-z]?)\s*(?:\[[\d/;\s]*\]\s*)?$", body)
    if not m:
        return body.strip(), None
    year = m.group(1)
    head = body[:m.start()].strip()
    positions = [i for i, c in enumerate(head) if c == " "]
    if not positions:
        return head, f"Act {year}"
    best_k, best_ratio = positions[len(positions) // 2], -1.0
    for k in positions:
        a, b = head[:k].strip(), head[k:].strip()
        if not a or not b:
            continue
        ratio = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
        if ratio > best_ratio:
            best_ratio, best_k = ratio, k
    name = head[:best_k].strip()
    act_name = head[best_k:].strip() or name
    return name, f"{act_name} Act {year}"


def parse_group(block: str, group: str) -> list[dict]:
    out = []
    for m in _ENTRY_PAT.finditer(block):
        num, body = m.group(1), " ".join(m.group(2).split())
        if body.startswith("[Deleted"):
            out.append({"number": num, "name": None, "constitutional_act": None,
                        "group": group, "status": body})
            continue
        name, constitutional_act = split_name_and_act(body)
        out.append({"number": num, "name": name, "constitutional_act": constitutional_act,
                    "group": group, "status": "active"})
    return out


def main():
    b = fetch(PDF_URL, ttl=86400, timeout=90)
    from pypdf import PdfReader
    import io
    reader = PdfReader(io.BytesIO(b))
    full = clean_text("\n".join(p.extract_text() or "" for p in reader.pages))
    # Schedules end where the (unrelated) Legislative History / Comparative Table
    # appendices begin -- without this cut, Group 3B (the last schedule) would run to
    # end-of-document and swallow that appendix text as if it were more entries.
    history_idx = full.find("LEGISLA")
    if history_idx > 0:
        full = full[:history_idx]
    # Replace with a newline, not a space: _ENTRY_PAT's next-entry lookahead requires a
    # literal "\n<number>." boundary, which a same-line space would erase, silently
    # merging the following entry into whatever precedes the stripped footer/label.
    full = _FOOTER_PAT.sub("\n", full)
    full = _PART_PAT.sub("\n", full)
    # "SECOND SCHEDULE / Sections 2 and 42" (and THIRD) sits between the last entry of
    # one schedule and its "GROUP N PUBLIC BODIES" heading, so without stripping it too
    # it tails onto that last entry the same way the footer boilerplate did.
    full = re.sub(r"(?:SECOND|THIRD) SCHEDULE\s*Sections 2 and 42\s*", "\n", full)

    # Match both the sub-group headings (GROUP 1A/1B/1C/...) that carry entries and the
    # bare per-Schedule headings (GROUP 1/2/3, no letter) that don't -- the bare ones
    # are needed purely as cut points (e.g. "GROUP 1C PUBLIC BODIES" is immediately
    # followed by "SECOND SCHEDULE ... GROUP 2 PUBLIC BODIES" with no Part/page-footer
    # boilerplate in between to strip, so without this the 1C block would run on and
    # swallow that heading text) -- and dropped again below since they have no entries.
    bounds = [(m.start(), m.group(1)) for m in re.finditer(r"GROUP (\d[A-Z]?) PUBLIC BODIES", full)]
    bounds.append((len(full), None))
    rows = []
    for i, (start, group) in enumerate(bounds[:-1]):
        if not re.match(r"\d[A-Z]$", group):        # skip bare "1"/"2"/"3" Schedule headings
            continue
        block = full[start:bounds[i + 1][0]]
        block = block.split("Public body Constitutional Act", 1)[-1]
        rows.extend(parse_group(block, group))

    save_raw("politics_statboards", rows, sources=[{
        "name": "Public Sector (Governance) Act 2018 -- First/Second/Third Schedules",
        "publisher": AGC, "url": "https://sso.agc.gov.sg/Act/PSGA2018",
        "format": "PDF (text-extracted)",
        "notes": "legally definitive register of statutory boards by governance Group (1A/1B/1C/2A/2B/3A/3B) "
                 "with each board's constitutional Act; parent_ministry is not in this source",
    }], notes=[
        "NOT AVAILABLE from this fetcher: parent_ministry per board. Checked: data.gov.sg dataset "
        "catalogue (paged in full, no registry dataset found besides staff-headcount-by-sex stats); "
        "sgdi.gov.sg/statutory-boards (a client-rendered SPA with no bulk listing reachable by a plain "
        "HTTP fetch). politics_ministries (this file) is the closest available ministry-side reference.",
    ])
    ckpt_mark("politics_statboards", ok=True, rows=len(rows))
    active = [r for r in rows if r["status"] == "active"]
    print(f"  politics_statboards: {len(rows)} rows ({len(active)} active, {len(rows) - len(active)} deleted/repealed)")
    for g in ("1A", "1B", "1C", "2A", "2B", "3A", "3B"):
        n = len([r for r in active if r["group"] == g])
        print(f"    Group {g}: {n} active public bodies")

    # Ministries: the solid "ministry side" of the mapping, read off politics_cabinet's
    # own whitelist (built from pmo.gov.sg Cabinet titles -- see politics_cabinet.py).
    cabinet_doc = load_raw("politics_cabinet")
    if cabinet_doc is None:
        print("  [warn] raw/politics_cabinet.json not found -- run politics_cabinet.py first; "
              "skipping politics_ministries", file=sys.stderr)
        return
    from politics_cabinet import build_ministry_whitelist       # noqa: E402  (reuse, don't refetch)
    titles = [c["title"] for c in cabinet_doc["data"]]
    ministries = [m for m in build_ministry_whitelist(titles) if m != "Prime Minister's Office"]
    save_raw("politics_ministries", ministries, sources=[{
        "name": "The Cabinet (ministry names read off portfolio titles)", "publisher": PMO,
        "url": "https://www.pmo.gov.sg/about-us/the-cabinet/",
        "notes": "list of current ministries; see politics_cabinet.py for the name<->minister mapping",
    }])
    ckpt_mark("politics_ministries", ok=True, rows=len(ministries))
    print(f"  politics_ministries: {len(ministries)} ministries")


if __name__ == "__main__":
    main()
