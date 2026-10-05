"""Shared helpers for the health_* (Lane G) fetchers. Not a fetcher itself -- no slugs saved here.

Lives beside common.py (not inside pipeline/sources/) so it is never mistaken for one of the
fetcher scripts that docs/AGENT_BRIEF.md step 3 says to "run every one of" -- same convention as
society_lib.py / edu_lib.py for their lanes.
"""
from __future__ import annotations
import sys, os, time, io, subprocess
sys.path.insert(0, os.path.dirname(__file__))
from common import num, dgs_datastore, fetch, ser, HTTP_CACHE, DgsOpenStop  # noqa: E402


def src(name: str, url: str, publisher: str) -> dict:
    return {"name": name, "url": url, "publisher": publisher}


def count_rows(obj) -> int:
    """Best-effort count of leaf data points in a fetcher payload (for ckpt_mark/summaries)."""
    if isinstance(obj, dict):
        if "points" in obj and isinstance(obj["points"], list):
            return len(obj["points"])
        return sum(count_rows(v) for v in obj.values())
    if isinstance(obj, list):
        if not obj:
            return 0
        if isinstance(obj[0], (dict, list)):
            return sum(count_rows(v) for v in obj)
        return len(obj)
    return 1


def datastore_retry(resource_id: str, *, tries: int = 6, base_delay: float = 8.0, **kw) -> list[dict]:
    """dgs_datastore() wrapped with a longer backoff -- data.gov.sg's datastore_search host 429s
    under concurrent load from several lane agents hitting it at once (observed directly while
    building this lane: bursts of 4-5 back-to-back calls reliably 429, a further single retry
    after ~10s clears it). common.py's own fetch() retry (3x, ~1.5s backoff) is too short-lived
    for that shared-resource contention."""
    last = None
    for a in range(tries):
        try:
            return dgs_datastore(resource_id, **kw)
        except DgsOpenStop:          # the portal said stop (429 / bot challenge): retrying only adds requests
            raise
        except Exception as ex:  # noqa: BLE001
            last = ex
            time.sleep(base_delay * (a + 1))
    raise RuntimeError(f"datastore_retry exhausted for {resource_id}: {last}")


def dgs_points(records: list[dict], year_field: str, value_field: str, *, scale: float = 1.0,
              year_prefix: str = "") -> list[dict]:
    """data.gov.sg datastore records -> [{t,v}] points, e.g. [{'year':'2006','amt_claim':'115600000'}]
    with year_field='year', value_field='amt_claim' -> [{'t':'2006','v':115600000.0}, ...]."""
    pairs = []
    for r in records:
        y = r.get(year_field)
        if y is None:
            continue
        v = num(r.get(value_field))
        if v is None:
            continue
        pairs.append((f"{year_prefix}{str(y).strip()}", v * scale))
    return ser(pairs)


# --------------------------------------------------- MOH Hospital Bill Sizes workbook (2023)
# go.gov.sg/2023hospitalbillsizes -- MOH's periodic actual-transacted-bill benchmark release
# (Mediclaim/Casemix & Subvention System for public hospitals, Private Sector Casemix Platform
# for private hospitals; Singapore Citizens; discharges 1 Jan-31 Dec 2023). Confirmed 2026-09-04
# via `curl -IL` that the go.gov.sg short-link resolves (HTTP 200) straight to a real .xlsx
# (content-type application/vnd.openxmlformats-officedocument.spreadsheetml.sheet) on an AWS
# S3/CloudFront-fronted go.gov.sg bucket -- a genuine official file, not an HTML landing page.
BILL_SIZES_URL = "https://go.gov.sg/2023hospitalbillsizes"

# Header anchor common to all four data sheets in the workbook (row 9, 1-indexed, on every sheet)
_HEADER_ANCHORS = {"Setting", "Ward Type"}


def _find_header(rows: list[tuple]) -> tuple[int, list]:
    for i, row in enumerate(rows):
        cells = {c for c in row if isinstance(c, str)}
        if _HEADER_ANCHORS <= cells:
            return i, list(row)
    raise RuntimeError("header row (Setting/Ward Type) not found")


NUMERIC_HINT = ("P25", "P50", "P75", "ALOS")


def _rows_to_dicts(rows: list[tuple], keep: list[str]) -> list[dict]:
    hi, header = _find_header(rows)
    idx = {h: j for j, h in enumerate(header) if isinstance(h, str)}
    missing = [k for k in keep if k not in idx]
    if missing:
        raise RuntimeError(f"expected columns not found: {missing} (have {list(idx)})")
    out = []
    for row in rows[hi + 1:]:
        code_col = keep[0]
        if row[idx[code_col]] in (None, ""):
            continue
        d = {}
        for k in keep:
            v = row[idx[k]]
            if isinstance(k, str) and k.startswith(NUMERIC_HINT):
                v = num(v)
            d[k] = v
        out.append(d)
    return out


def _fetch_bill_sizes_bytes(*, ttl: int = 86400 * 30) -> bytes:
    """go.gov.sg / file.go.gov.sg sit behind Cloudflare bot mitigation that serves a ~2.6KB HTML
    interstitial (not the file) to a plain urllib request -- even with a browser User-Agent --
    while `curl` gets the real .xlsx straight through (verified 2026-09-04: same URL, urllib ->
    HTML shell, curl -> 1.24MB PK\\x03\\x04 zip/xlsx). common.fetch() cannot be reused here for
    that reason; this shells out to curl instead, with its own on-disk cache file (same HTTP_CACHE
    dir/ttl convention as common.fetch, just keyed by a fixed name since there's only one URL)."""
    cp = os.path.join(HTTP_CACHE, "health_bill_sizes_2023.xlsx")
    if ttl and os.path.exists(cp) and (time.time() - os.path.getmtime(cp)) < ttl:
        with open(cp, "rb") as f:
            return f.read()
    r = subprocess.run(["curl", "-sL", "--max-time", "60", BILL_SIZES_URL], capture_output=True)
    if r.returncode != 0 or not r.stdout.startswith(b"PK"):
        raise RuntimeError(f"curl fetch of {BILL_SIZES_URL} failed (rc={r.returncode}, "
                           f"{len(r.stdout)} bytes, head={r.stdout[:20]!r})")
    with open(cp, "wb") as f:
        f.write(r.stdout)
    return r.stdout


def fetch_bill_sizes_sheets() -> dict[str, list[dict]]:
    """Download+parse the MOH 2023 Hospital Bill Sizes workbook (4 data sheets) into trimmed
    flat records. Fee sub-component percentile columns (room/drug/investigation/doctor/operation/
    surgeon/anaesthetist/facility/implant fees) are dropped to keep payloads tidy -- only the
    TOTAL bill P25/P50/P75 (the actual "bill size by ward class" the brief asked for) and, for the
    per-hospital sheets, ALOS (average length of stay) are kept."""
    import openpyxl  # local import: heavy, only this fetcher family needs it
    raw = _fetch_bill_sizes_bytes()
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)

    def rows_of(sheet_name):
        return list(wb[sheet_name].iter_rows(values_only=True))

    tosp = _rows_to_dicts(rows_of("1. TOSP TOF & Bill Data"),
                          ["TOSP Code", "TOSP Description", "TOSP Table Number", "Setting",
                           "Ward Type", "P25 Bill", "P50 Bill", "P75 Bill"])
    drg = _rows_to_dicts(rows_of("3. Med DRG Bill Data"),
                         ["DRG", "DRG Description", "Setting", "Ward Type",
                          "P25 Bill", "P50 Bill", "P75 Bill"])
    alos_tosp = _rows_to_dicts(rows_of("2. TOSP - Hospital Level Data"),
                               ["TOSP code", "TOSP Description", "Hospital", "Setting",
                                "Ward Type", "ALOS"])
    alos_drg = _rows_to_dicts(rows_of("4. Med DRG- Hospital Level Data"),
                              ["DRG", "DRG Description", "Hospital", "Setting", "Ward Type", "ALOS"])
    wb.close()
    return {"tosp_bill_by_ward": tosp, "drg_bill_by_ward": drg,
           "tosp_alos_by_hospital": alos_tosp, "drg_alos_by_hospital": alos_drg}
