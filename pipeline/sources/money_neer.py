"""Lane D (money_*) - SGD NEER index + MAS monetary policy stance decisions.

1. S$NEER numeric index: MAS does not publish the exact Nominal Effective Exchange Rate index to
   the public (the policy band's slope/width/centre are deliberately undisclosed) -- confirmed by
   SingStat searches for "nominal effective exchange rate", "effective exchange rate", "S$NEER"
   (0 hits; a bare "NEER" keyword alone returns 237 unrelated fuzzy-matched tables -- e.g. balance
   of payments, retrenchment counts -- so it is deliberately excluded from the search list here).

2. MAS monetary policy stance decisions: mas.gov.sg was serving a site-wide "Maintenance" page
   for most of this lane's session (2026-09-03, checked repeatedly ~20:05-20:35 SGT) but came back
   up before the run that produced this file's data. The site's News search widget is client-
   rendered, but the underlying Sitecore search API (`/api/v1/search`) and each statement's own
   content page are plain server-rendered HTML -- both fetchable directly, no browser needed:
     - search API lists all N "Monetary Policy Statements" docs with exact date + page_url
     - each statement page's "MONETARY POLICY" section has the real decision paragraph
       ("MAS will [increase/reduce/maintain] the rate of appreciation...", width/centre sentences)
   stance/slope_change/width_change/centre_change below are a best-effort keyword classification
   of that REAL verbatim paragraph (which is itself stored in full as decision_text) -- treat the
   classification as a labelled interpretive aid, not an independent fact; decision_text is the
   ground truth for any edge case the keywords misread. Singapore's policy language has shifted
   over the years (e.g. 2008-2020 crisis periods used "zero percent per annum" / re-centring
   language rather than the recent "increase/reduce the rate of appreciation" phrasing) so older
   statements may classify less cleanly than recent ones.

This fetch is ~65 sequential HTTP calls (1 search + ~64 statement pages) against a site that was
down for most of the session, so it's written with per-item error handling (one failed statement
page doesn't lose the other 63) and prints progress as it goes.
"""
import sys, os, re, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import get_json, get_text, singstat_search, save_raw, ckpt_mark

SEARCH_API = ("https://www.mas.gov.sg/api/v1/search?json.nl=map"
             "&fq={!tag=mas_contenttype_s}mas_contenttype_s:(%22Monetary%20Policy%20Statements%22)"
             "&fq=mas_mastercontenttypes_sm:%22News%22&q=*:*&fq=site_s:MAS"
             "&sort=mas_date_tdt+desc&rows=200&start=0&wt=json")


def _classify(decision_text: str) -> dict:
    t = decision_text.lower()
    # order matters: check the more specific "shift FROM zero TO appreciation" (tightening) and
    # "adopt/shift...to...zero" (easing) patterns before the generic zero-percent check, since a
    # bare "zero percent per annum" mention is ambiguous between "we are moving to zero" (easing)
    # and "we continue at zero" (neutral/maintain).
    stance = "unclear"
    if re.search(r"shift(?:ed)?\s+the\s+policy\s+band\s+from\s+(?:that\s+of\s+)?a?\s*zero", t):
        stance = "tightening"          # e.g. 2010: shift FROM zero appreciation TO modest appreciation
    elif re.search(r"(?:adopt|shift|move)(?:ed)?[^.]{0,60}zero\s+per\s?cent", t):
        stance = "easing"              # e.g. 2020: adopt a zero % p.a. band (from a positive slope)
    elif re.search(r"(increase|steepen)[^.]{0,40}rate of appreciation", t):
        stance = "tightening"
    elif re.search(r"(reduce|decrease|flatten)[^.]{0,40}rate of appreciation", t):
        stance = "easing"
    elif re.search(r"(maintain|unchanged|no change to)[^.]{0,60}(rate of appreciation|monetary policy stance|policy of a)", t):
        stance = "neutral/maintain"
    elif "zero per cent per annum" in t or "zero percent per annum" in t:
        stance = "neutral/maintain"    # continuing an already-zero band

    width_change = "no_change" if re.search(r"no change to[^.]{0,25}width", t) else (
        "widened" if re.search(r"widen(?:ed|ing)?\s+the[^.]{0,20}(band|width)", t) else (
        "narrowed" if re.search(r"narrow(?:ed|ing)?\s+the[^.]{0,20}(band|width)", t) else "not_mentioned"))

    centre_change = "no_change" if re.search(r"no change to[^.]{0,70}(level at which|centred|centre)", t) else (
        "re-centred" if re.search(r"re-?centre", t) else "not_mentioned")

    return {"stance": stance, "width_change": width_change, "centre_change": centre_change}


_END_MARKERS = (" *** ", " Related: Past Monetary Policy Decisions")


def _extract_decision_paragraph(page_text: str) -> str:
    # The real section heading is rendered in full caps ("MONETARY POLICY") in the article body;
    # a plain case-insensitive search instead matches the page <title>, nav-menu links, and footer
    # link list first (all Title Case "Monetary Policy ..."), none of which are the real content --
    # confirmed by inspecting several statements across 2001-2026: the literal-case match is unique
    # and lands exactly on the section heading every time.
    idx = page_text.find("MONETARY POLICY")
    if idx < 0:
        return ""
    window = page_text[idx:idx + 2200]
    for marker in _END_MARKERS:
        cut = window.find(marker)
        if cut > 0:
            window = window[:cut]
            break
    return re.sub(r"\s+", " ", window).strip()


def main():
    # --- part 1: NEER index (expected to be unavailable, kept as a real live check) ---
    raw_hits = []
    for kw in ("nominal effective exchange rate", "effective exchange rate", "S$NEER"):
        raw_hits += singstat_search(kw)
    neer_hits = [r for r in raw_hits if ("effective exchange rate" in (r.get("title") or "").lower()
                                          or "neer" in (r.get("title") or "").lower())]
    if neer_hits:
        save_raw("money_neer_index", neer_hits, sources=[{"name": "SingStat NEER search hit", "url": "https://tablebuilder.singstat.gov.sg/", "publisher": "SingStat"}])

    # --- part 2: MAS monetary policy statements ---
    try:
        js = get_json(SEARCH_API, ttl=3600)
    except Exception as e:
        print(f"money_neer: MAS search API failed ({e}). 0 statements fetched.")
        ckpt_mark("money_neer", ok=bool(neer_hits), rows=0, note=f"search API failed: {e}")
        return

    docs = js.get("response", {}).get("docs", [])
    print(f"money_neer: MAS search API returned {len(docs)} Monetary Policy Statements. Fetching each page...")

    statements = []
    failures = 0
    for i, d in enumerate(docs):
        title = (d.get("document_title_string_s") or "").strip()
        date = (d.get("mas_date_tdt") or "")[:10]
        path = d.get("page_url_s") or ""
        url = f"https://www.mas.gov.sg{path}"
        try:
            html = get_text(url, ttl=86400 * 30)
        except Exception as e:
            failures += 1
            print(f"  [{i+1}/{len(docs)}] FAILED {date} {title}: {e}")
            continue
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"&nbsp;|&#160;", " ", text)
        text = re.sub(r"\s+", " ", text)
        decision_text = _extract_decision_paragraph(text)
        entry = {"date": date, "title": title, "url": url, "decision_text": decision_text}
        if decision_text:
            entry.update(_classify(decision_text))
        else:
            entry["stance"] = "extract_failed"
        statements.append(entry)
        print(f"  [{i+1}/{len(docs)}] OK {date} {title} -> {entry.get('stance')}")

    statements.sort(key=lambda e: e["date"])
    n_rows = len(statements)
    if n_rows:
        save_raw("money_neer_policy", statements, sources=[
            {"name": "MAS News search API (Monetary Policy Statements)", "url": "https://www.mas.gov.sg/news/monetary-policy-statements", "publisher": "MAS"},
        ], notes=[
            "Each entry's decision_text is the real verbatim decision paragraph from that statement's "
            "MONETARY POLICY section. stance/width_change/centre_change are a best-effort keyword "
            "classification of that text -- treat decision_text as ground truth, the classification "
            "as a labelled interpretive aid (see module docstring). "
            f"{failures} of {len(docs)} statement pages failed to fetch and are omitted." if failures else
            "All statement pages fetched successfully."
        ])

    print(f"money_neer: {n_rows} policy statements written ({failures} fetch failures out of {len(docs)}).")
    ckpt_mark("money_neer", ok=n_rows > 0, rows=n_rows, note=f"{failures} fetch failures")


if __name__ == "__main__":
    main()
