"""Lane B (politics_*) — sitting Members of Parliament.

Primary source: parliament.gov.sg "List of Current MPs" page. It is a Next.js app that
streams its data as a Directus CMS JSON array embedded in an RSC payload
(`self.__next_f.push(...)` script blocks) rather than via a plain REST endpoint, so we
scrape+parse that payload instead of an API.

  politics_mps          current MPs: name, party, constituency, seat, designation/title
  politics_mps_annual   SingStat "Members of Parliament, Annual" 2012-2025 (counts by
                         type/sex) -- publisher: Parliament of Singapore, via SingStat.

Never invent a number: fields that are opaque CMS lookup codes in the source itself
(salutation, is_active, deceased, legislative_assembly) are kept verbatim as published,
not decoded/guessed.
"""
import sys, os, re, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import get_text, singstat_table, save_raw, ckpt_mark

MP_URL = "https://www.parliament.gov.sg/mps/list-of-current-mps"
PARL = "Parliament of Singapore"


def _find_matching_bracket(s: str, start: int) -> int:
    depth, in_str, esc = 0, False, False
    for i in range(start, len(s)):
        c = s[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        else:
            if c == '"':
                in_str = True
            elif c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    return i
    return -1


def fetch_mp_records() -> list[dict]:
    t = get_text(MP_URL, ttl=3600)
    blocks = re.findall(r"self\.__next_f\.push\((\[.*?\])\)</script>", t, re.S)
    best = None
    for b in blocks:
        try:
            arr = json.loads(b)
        except Exception:
            continue
        s = arr[1] if len(arr) > 1 else ""
        if isinstance(s, str) and '"full_name"' in s and (best is None or len(s) > len(best)):
            best = s
    if not best:
        raise RuntimeError("could not locate MP RSC payload on parliament.gov.sg")
    idx = best.find('"full_name":"Lawrence Wong"')
    if idx < 0:
        idx = best.find('"full_name"')
    start = best.rfind('[{"id"', 0, idx)
    if start < 0:
        raise RuntimeError("could not locate MP array start")
    end = _find_matching_bracket(best, start)
    if end < 0:
        raise RuntimeError("could not locate MP array end")
    return json.loads(best[start:end + 1])


# parliament.gov.sg gives NCMPs/NMPs a placeholder "constituency" record carrying one of
# these two labels instead of a real seat -- not a 34th/35th constituency.
_NON_CONSTITUENCY_LABELS = {"Nominated Member of Parliament", "Non-Constituency Member of Parliament"}


def clean_mp(r: dict) -> dict:
    cons = r.get("constituency") or {}
    cname = cons.get("constituency")
    desig = (r.get("designation") or "").strip()

    if desig == "Nominated Member of Parliament":
        mp_status = "NMP"
    elif desig == "Non-Constituency Member of Parliament":
        mp_status = "NCMP"
    else:
        mp_status = "Elected"          # incl. office-holders, Speaker, Deputy Speaker -- all elected MPs

    real_constituency = isinstance(cname, str) and cname not in _NON_CONSTITUENCY_LABELS
    if not real_constituency:
        cname = None
    ctype = None
    if real_constituency:
        # SMC constituency records from this CMS don't carry an "SMC" suffix the way
        # GRC ones carry "GRC" -- Singapore has only these two constituency types, so
        # anything real and not a GRC is an SMC.
        ctype = "GRC" if "GRC" in cname else "SMC"

    return {
        "full_name": r.get("full_name"),
        "salutation": r.get("salutation"),          # opaque CMS code as published
        "party_affliation": r.get("party_affliation"),  # sic -- source's own spelling
        "mp_status": mp_status,                      # Elected / NCMP / NMP
        "designation": r.get("designation"),         # full title incl. any ministerial portfolio
        "seat_code": r.get("seat_code"),
        "first_elected_to_parliament": r.get("first_elected_to_parliament"),
        "constituency": cname,
        "constituency_type": ctype,
        "constituency_seat_count": (len(cons.get("mps") or []) or None) if real_constituency else None,
        "constituency_mapping_status": cons.get("mapping_status") if real_constituency else None,
        "is_active": r.get("is_active"),             # opaque CMS code as published
        "deceased": r.get("deceased"),                # opaque CMS code as published
        "url": r.get("url"),
        "government_directory_link": r.get("government_directory_link"),
    }


def main():
    raw = fetch_mp_records()
    cleaned = [clean_mp(r) for r in raw]
    save_raw("politics_mps", cleaned, sources=[{
        "name": "List of Current MPs", "publisher": PARL, "url": MP_URL,
        "format": "HTML (Next.js/Directus RSC payload)",
    }])
    ckpt_mark("politics_mps", ok=True, rows=len(cleaned))
    print(f"  politics_mps: {len(cleaned)} MPs")

    js = singstat_table("M891031", ttl=86400)
    d = js.get("Data", {}) or {}
    rows = d.get("row", [])
    save_raw("politics_mps_annual", rows, sources=[{
        "name": "Members Of Parliament, Annual", "publisher": PARL + " (via SingStat Table Builder)",
        "url": "https://tablebuilder.singstat.gov.sg/table/TS/M891031", "resource_id": "M891031",
        "format": "JSON",
    }])
    ckpt_mark("politics_mps_annual", ok=True, rows=len(rows))
    print(f"  politics_mps_annual: {len(rows)} series")


if __name__ == "__main__":
    main()
