"""Shared plumbing for the Singapore Nation Tracker pipeline.

Contract for every fetcher (pipeline/sources/*.py):
  * fetch raw payloads with `get_json` / `get_text` / `get_csv` (cached to data/raw/_http)
  * persist the cleaned raw payload with `save_raw(slug, obj, sources=[...])`
  * never write into web/data — that is the builders' job

Contract for every builder (pipeline/build/*.py):
  * read data/raw/*.json with `load_raw`
  * emit exactly one web/data/<tab>.json via `write_web(tab, series=, tables=, kpis=, ...)`
"""
from __future__ import annotations
import json, os, time, hashlib, csv, io, re, sys, datetime as _dt
from typing import Any, Iterable
import urllib.request, urllib.parse, urllib.error
import ssl
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wb360                                                          # noqa: E402
try:                                   # macOS python.org builds ship no system CA chain
    import certifi
    SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:                      # noqa: BLE001
    SSL_CTX = ssl.create_default_context()
    SSL_CTX.check_hostname = False
    SSL_CTX.verify_mode = ssl.CERT_NONE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# One pipeline, several countries. Singapore keeps the original paths; any other country (env
# SGNT_COUNTRY=cn ...) gets its own raw / geo / web-data / state trees so lanes never collide.
COUNTRY = os.environ.get("SGNT_COUNTRY", "sg").strip().lower() or "sg"
_CC = [] if COUNTRY == "sg" else [COUNTRY]
RAW = os.path.join(ROOT, "data", *_CC, "raw")
GEO = os.path.join(ROOT, "data", *_CC, "geo")
WEB = os.path.join(ROOT, "web", "data", *_CC)
STATE = os.path.join(ROOT, "state", *_CC)
HTTP_CACHE = os.path.join(RAW, "_http")
for _d in (RAW, GEO, WEB, STATE, HTTP_CACHE):
    os.makedirs(_d, exist_ok=True)
for _d in (RAW, GEO, WEB, STATE, HTTP_CACHE):
    os.makedirs(_d, exist_ok=True)

SGT = _dt.timezone(_dt.timedelta(hours=8))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"


def now_sgt() -> str:
    return _dt.datetime.now(SGT).isoformat(timespec="seconds")


def today() -> str:
    return _dt.datetime.now(SGT).date().isoformat()


# ---------------------------------------------------------------- http
def _cache_path(url: str, body: bytes | None) -> str:
    h = hashlib.sha1((url + (body.decode("utf8", "ignore") if body else "")).encode()).hexdigest()[:20]
    return os.path.join(HTTP_CACHE, h + ".cache")


class BotChallenge(RuntimeError):
    """The host answered with a bot challenge instead of the page. Never cached, retried or bypassed."""


class HostBlocked(RuntimeError):
    """The host refused the request outright with HTTP 401: it now wants credentials (an account, key or token) that this
    pipeline does not have, and creating them is the owner's call. Never cached or retried (asking again gets the same
    answer). run_refresh.sh reports a fetcher whose output ends with a 'HostBlocked: ...' line as skipped (host blocking)
    instead of retrying it; the fetcher's last good output stays on disk."""


def _challenge(status: int, hdrs, data: bytes) -> str | None:
    # A web-application firewall challenge arrives as a 2xx (HTTP 202, empty body, a "...-waf-action: challenge" header),
    # so urllib reports success; on 2026-10-10 two such answers were cached as the page and the parsers then reported a
    # missing table, and the retry pass read the same empty cache entry instead of asking again.
    action = next((v for k, v in hdrs.items() if k.lower().endswith("-waf-action")), None)
    if action:
        return f"HTTP {status}, waf-action: {action}"
    if status == 202 and not data:
        return "HTTP 202 with an empty body"
    return None


def fetch(url: str, *, headers: dict | None = None, body: bytes | None = None,
          ttl: int = 86400, retries: int = 3, timeout: int = 45, verbose: bool = True) -> bytes:
    """GET/POST with on-disk cache (ttl seconds) and retry. Returns raw bytes. Raises BotChallenge (no retry) when
    the host answers with a challenge, and HostBlocked (no retry) when it answers HTTP 401; an empty body is returned but
    never cached, and an empty cache file is a miss."""
    cp = _cache_path(url, body)
    if ttl and os.path.exists(cp) and os.path.getsize(cp) and (time.time() - os.path.getmtime(cp)) < ttl:
        with open(cp, "rb") as f:
            return f.read()
    if body is None and wb360.asks(url):                          # the older World Bank address hangs: ask Data360 first
        try:
            data = wb360.answer(url, lambda u: json.loads(fetch(u, ttl=ttl, retries=retries, timeout=timeout, verbose=verbose)))
            if data:
                return data
        except Exception as e:                                    # noqa: BLE001
            print(f"  Data360 could not answer ({str(e)[:90]}); trying the older address", file=sys.stderr)
        retries, timeout = 1, min(timeout, 20)
    hdrs = {"User-Agent": UA, "Accept": "*/*"}
    if headers:
        hdrs.update(headers)
    last = None
    for a in range(retries):
        try:
            req = urllib.request.Request(url, data=body, headers=hdrs, method="POST" if body else "GET")
            with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
                data = r.read()
                why = _challenge(r.status, r.headers, data)
            if why:
                raise BotChallenge(f"bot challenge from {urllib.parse.urlsplit(url).netloc} ({why}): "
                                   f"not cached, not retried; the previous raw file stays")
            if data:
                with open(cp, "wb") as f:
                    f.write(data)
            return data
        except BotChallenge:
            raise
        except Exception as e:                                    # noqa: BLE001
            if isinstance(e, urllib.error.HTTPError) and e.code == 401:
                raise HostBlocked(f"{urllib.parse.urlsplit(url).netloc} answered HTTP 401 {e.reason} (it now wants "
                                  f"credentials this pipeline does not have): not cached, not retried; the previous "
                                  f"output stays") from None
            last = e
            if verbose:
                print(f"  retry {a+1}/{retries} {url[:90]} :: {e}", file=sys.stderr)
            time.sleep(1.5 * (a + 1))
    raise RuntimeError(f"fetch failed: {url} :: {last}")


def get_json(url: str, **kw) -> Any:
    return json.loads(fetch(url, **kw).decode("utf8", "replace"))


def get_text(url: str, **kw) -> str:
    return fetch(url, **kw).decode("utf8", "replace")


def get_csv(url: str, **kw) -> list[dict]:
    txt = fetch(url, **kw).decode("utf8-sig" if False else "utf8", "replace").lstrip("﻿")
    return list(csv.DictReader(io.StringIO(txt)))


# ------------------------------------------------- data.gov.sg helpers
DGS_V2 = "https://api-production.data.gov.sg/v2/public/api"
DGS_V1 = "https://data.gov.sg/api/action"
# initiate-download / poll-download only exist on the api-open v1 host, not DGS_V2
# (confirmed against https://guide.data.gov.sg/developer-guide/dataset-apis/download-dataset
#  2026-09-03: DGS_V2 + /initiate-download 404s; this host works).
DGS_OPEN = "https://api-open.data.gov.sg/v1/public/api"
# The datastore API (DGS_V1) now answers non-browser clients with a Cloudflare bot challenge; every dataset is read through
# the official download flow on the api-open host instead (pipeline/dgs_open.py: spaced, cached, stops on 429/challenge).
from dgs_open import DgsOpenError, DgsOpenStop, records as _dgs_records, download_bytes as _dgs_download_bytes  # noqa: E402,F401


def dgs_datastore(resource_id: str, *, limit: int = 10000, filters: dict | None = None,
                  max_rows: int = 400000, ttl: int = 86400) -> list[dict]:
    """A data.gov.sg dataset as a list of record dicts ({"_id": row number, <column>: <text>, ...}), the shape the datastore
    API (DGS_V1/datastore_search) returned. Rows come from the official download flow on the api-open host (see
    pipeline/dgs_open.py): same dataset ids, spaced requests, a per-dataset cache; raises DgsOpenStop on 429 / a challenge."""
    return _dgs_records(resource_id, limit=limit, filters=filters, max_rows=max_rows, ttl=ttl)


def dgs_poll_download(dataset_id: str, *, ttl: int = 86400) -> bytes:
    """initiate+poll download flow for file datasets (CSV/GeoJSON), via the api-open v1 host: spaced, cached per dataset id
    for ttl seconds, DgsOpenStop on 429 / a bot challenge (pipeline/dgs_open.py)."""
    return _dgs_download_bytes(dataset_id, ttl=ttl)


def dgs_metadata(dataset_id: str) -> dict:
    return get_json(f"{DGS_V2}/public/api/datasets/{dataset_id}/metadata".replace("/public/api/public/api", "/public/api"))


# --------------------------------------------- SingStat Table Builder
SINGSTAT = "https://tablebuilder.singstat.gov.sg/api"


def singstat_search(keyword: str, option: str = "all") -> list[dict]:
    js = get_json(f"{SINGSTAT}/table/resourceid?keyword={urllib.parse.quote(keyword)}&searchOption={option}",
                  headers={"Accept": "application/json"})
    return (js.get("Data") or {}).get("records", [])


def singstat_table(resource_id: str, *, series_no: str | None = None, limit: int = 5000,
                   time_filter: str | None = None, search: str | None = None, ttl: int = 86400) -> dict:
    q = {"limit": limit}
    if series_no:
        q["seriesNoORrowNo"] = series_no
    if time_filter:
        q["timeFilter"] = time_filter
    if search:
        q["search"] = search
    url = f"{SINGSTAT}/table/tabledata/{resource_id}?" + urllib.parse.urlencode(q)
    return get_json(url, headers={"Accept": "application/json"}, ttl=ttl)


_SS_MONTHS = {"Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
             "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"}


def _singstat_key_to_t(key: str) -> tuple[str, int]:
    """'1988 Jan' -> ('1988-01', 1988); '1995 1Q' -> ('1995-Q1', 1995); '1988' -> ('1988', 1988)."""
    parts = key.split()
    year = int(parts[0])
    if len(parts) == 1:
        return str(year), year
    if parts[1].endswith("Q"):
        return f"{year}-Q{parts[1][0]}", year
    return f"{year}-{_SS_MONTHS[parts[1]]}", year


def singstat_series(resource_id: str, *, searches: list[str] | None = None,
                    start_year: int | None = None, ttl: int = 86400) -> tuple[dict, dict]:
    """Fetch a SingStat table and flatten it into {qualified_label: {seriesNo, unit, points}}.

    Two undocumented quirks this works around (found while building the money_* lane, verified
    against the live API 2026-09-03):

    1. A no-argument tabledata call only returns a "default view" of the row tree -- e.g. the CPI
       table (M213751) really has 90+ line items across 11 major groups, but returns just the 22
       under "Food" unless you pass a `search=` keyword. Pass `searches=["Transport","Housing",
       "Clothing", ...]` (one per branch you need) to pull each explicitly; results are merged
       and de-duplicated by seriesNo, so overlapping search terms are safe.
    2. Leaf rowText is reused under different parents (e.g. "15 - 19 Years" appears identically
       under "Total/Male/Female Resident Participation Rate"). Keying a dict by rowText alone
       silently drops same-named siblings. This function keys by seriesNo internally and returns
       a '>'-joined ancestry path (walking seriesNo's dotted prefix) as the label, so siblings
       never collide.

    Returns (series_dict, table_meta) where table_meta has id/title/datasource/frequency/updated.
    """
    seen: dict[str, dict] = {}
    meta: dict = {}

    def _pull(js):
        nonlocal meta
        d = js.get("Data", {})
        if not meta:
            meta = {"id": d.get("id"), "title": d.get("title"), "datasource": d.get("datasource"),
                    "frequency": d.get("frequency"), "updated": d.get("dataLastUpdated")}
        for r in d.get("row", []):
            sn = r.get("seriesNo")
            if sn is not None:
                seen[str(sn)] = r

    _pull(singstat_table(resource_id, ttl=ttl))
    for kw in (searches or []):
        _pull(singstat_table(resource_id, search=kw, ttl=ttl))

    def _path(sn: str) -> str:
        text = (seen[sn].get("rowText") or "").strip()
        parent = sn.rsplit(".", 1)[0] if "." in sn else None
        if parent and parent in seen:
            return _path(parent) + " > " + text
        return text

    out = {}
    for sn, r in seen.items():
        label = _path(sn)
        pts = []
        for c in r.get("columns", []):
            t, year = _singstat_key_to_t(c.get("key", ""))
            if start_year and year < start_year:
                continue
            v = num(c.get("value"))
            if v is not None:
                pts.append({"t": t, "v": v})
        pts.sort(key=lambda x: x["t"])
        if pts:
            out[label] = {"seriesNo": sn, "unit": r.get("uoM"), "points": pts}
    return out, meta


# ---------------------------------------------------------- persistence
def save_raw(slug: str, payload: Any, *, sources: list[dict] | None = None, notes: list[str] | None = None) -> str:
    doc = {"_meta": {"slug": slug, "retrieved": now_sgt(),
                     "sources": sources or [], "notes": notes or []},
           "data": payload}
    p = os.path.join(RAW, f"{slug}.json")
    with open(p, "w") as f:
        json.dump(doc, f, separators=(",", ":"))
    n = len(payload) if isinstance(payload, (list, dict)) else 1
    print(f"  raw/{slug}.json  ({n} items, {os.path.getsize(p)/1024:.0f} KB)")
    return p


def load_raw(slug: str, default=None):
    p = os.path.join(RAW, f"{slug}.json")
    if not os.path.exists(p):
        return default
    with open(p) as f:
        return json.load(f)


def raw_data(slug: str, default=None):
    d = load_raw(slug)
    return default if d is None else d.get("data", default)


def raw_sources(*slugs: str) -> list[dict]:
    """Collect provenance from the raw files a builder consumed."""
    seen, out = set(), []
    for s in slugs:
        d = load_raw(s) or {}
        for src in (d.get("_meta") or {}).get("sources", []):
            k = src.get("url")
            if k and k not in seen:
                seen.add(k)
                out.append({**src, "retrieved": src.get("retrieved") or (d.get("_meta") or {}).get("retrieved")})
    return out


def period_key(label) -> tuple | None:
    """Parse a chart label into a sortable (year, fraction-of-year, resolution) key.

    Accepts the five label shapes the builders emit — '2025', 'FY2026', '2026-07', '2026-Q2',
    '2026 H1' — and returns None for anything that is not a period ('5Y', 'PMO', '85 - 89 Years'),
    so a non-time axis can never move a tab's coverage.
    """
    s = str(label).strip()
    m = re.fullmatch(r"(FY)?((?:19|20)\d{2})", s)
    if m:                                        # FY2026 opens after calendar 2026 begins, and
        return (int(m.group(2)), 0.0, 1 if m.group(1) else 0)   # outranks a bare year on a tie
    m = re.fullmatch(r"((?:19|20)\d{2})-(0[1-9]|1[0-2])", s)
    if m:
        return (int(m.group(1)), (int(m.group(2)) - 1) / 12.0, 4)
    m = re.fullmatch(r"((?:19|20)\d{2})[-\s]?Q([1-4])", s, re.I)
    if m:
        return (int(m.group(1)), (int(m.group(2)) - 1) / 4.0, 3)
    m = re.fullmatch(r"((?:19|20)\d{2})[-\s]?H([12])", s, re.I)
    if m:
        return (int(m.group(1)), (int(m.group(2)) - 1) / 2.0, 2)
    return None


def _latest_plotted(blocks) -> tuple | None:
    """Newest period actually drawn on a chart axis, as (key, original label string).
    Rank and table blocks are ignored — their rows are not a time axis."""
    best = None
    for b in blocks or []:
        if not isinstance(b, dict) or b.get("type") in ("rank", "table"):
            continue
        for lab in (b.get("labels") or []):
            k = period_key(lab)
            if k is not None and (best is None or k > best[0]):
                best = (k, str(lab))
    return best


def write_web(tab: str, *, series: dict | None = None, tables: dict | None = None,
              kpis: list | None = None, sources: list[dict] | None = None,
              coverage: dict | None = None, notes: list[str] | None = None,
              extra: dict | None = None) -> str:
    doc = {"meta": {"tab": tab, "generated": now_sgt(),
                    "coverage": coverage or {}, "sources": sources or [], "notes": notes or []},
           "series": series or {}, "tables": tables or {}, "kpis": kpis or []}
    if extra:
        doc.update(extra)
    # coverage.end must never be older than the newest period the tab actually plots: several
    # builders take it from one headline series while other cards run further forward.
    cov = doc["meta"]["coverage"]
    end_key = period_key(cov.get("end")) if cov.get("end") else None
    if end_key is not None:
        latest = _latest_plotted(doc.get("blocks"))
        if latest and latest[0] > end_key:       # only ever raise it, never lower it
            cov["end"] = latest[1]
    p = os.path.join(WEB, f"{tab}.json")
    with open(p, "w") as f:
        json.dump(doc, f, separators=(",", ":"), default=str)
    print(f"  web/data/{tab}.json  ({os.path.getsize(p)/1024:.0f} KB)")
    return p


# ------------------------------------------------------------ checkpoint
CKPT = os.path.join(STATE, "checkpoint.json")


def ckpt_read() -> dict:
    if os.path.exists(CKPT):
        with open(CKPT) as f:
            return json.load(f)
    return {}


def ckpt_mark(stage: str, *, ok: bool = True, rows: int = 0, note: str = "") -> None:
    c = ckpt_read()
    c[stage] = {"ok": ok, "rows": rows, "note": note, "at": now_sgt()}
    with open(CKPT, "w") as f:
        json.dump(c, f, indent=1)


# ---------------------------------------------------------------- utils
def num(x, default=None):
    try:
        if x is None or x == "" or (isinstance(x, str) and x.strip() in {"-", "na", "n.a.", "NA", "..", "s"}):
            return default
        return float(str(x).replace(",", "").replace("$", "").replace("%", ""))
    except Exception:
        return default


def ser(pairs: Iterable[tuple]) -> list[dict]:
    """[(t, v), ...] -> [{"t":t,"v":v}, ...] dropping Nones, sorted by t."""
    out = [{"t": str(t), "v": v} for t, v in pairs if v is not None]
    out.sort(key=lambda d: d["t"])
    return out
