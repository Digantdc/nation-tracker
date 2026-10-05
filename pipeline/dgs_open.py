"""data.gov.sg open-data download client: the official, documented public flow on the api-open host.

    GET {BASE}/datasets/{dataset_id}/initiate-download   asks the portal to prepare (or reuse) the CSV export
    GET {BASE}/datasets/{dataset_id}/poll-download       answers {"data": {"status", "url"}} once the file is ready
    GET <signed url>                                      the file itself (object storage, not the API host)

Why this exists: data.gov.sg's datastore API (data.gov.sg/api/action/datastore_search) now answers non-browser clients
with a Cloudflare bot challenge, so the Singapore fetchers that called it could not refresh. The same datasets (same
dataset ids) are served by the download flow above, which answers. `records()` hands back what the datastore handed
back (a list of dicts: `_id` first, the 1-based row number in file order; every other value the CSV text as a string, or
None for an empty cell: the datastore never returned an empty string), so common.dgs_datastore(), the datastore_retry()
wrappers, every fetcher and every builder are unchanged.

Rules this client keeps (owner rules, 2026-10-06):
  * Documented public API only. Nothing here solves, waits out or imitates a bot challenge: no browser, no cookies, no
    borrowed or rotating identity. It names itself honestly in the User-Agent.
  * Spaced requests: at most one API request per MIN_INTERVAL seconds (default 20 s = 3 a minute; the host allows ~5)
    across ALL processes (a flock-ed state file under data/raw/_http). The signed file URL is object storage, not the
    API host, and is not counted.
  * HTTP 429: the first one backs off (the server's Retry-After, 65 s when absent) and retries once; a second 429 within
    15 minutes, in any call or process, STOPS: a cool-down is written and every later call raises DgsOpenStop at once, with
    no request, until it ends (default 2 h). A bot challenge stops immediately with a longer cool-down (default 12 h).
    Callers must not retry DgsOpenStop.
  * One cache per dataset id (default 24 h) under data/raw/_http/dgs_open: a dataset two fetchers need, or a re-run,
    costs no further request.

Environment (tests and tuning): NT_DGS_MIN_INTERVAL (s, 20), NT_DGS_RATE_COOLDOWN (s, 7200), NT_DGS_CHALLENGE_COOLDOWN
(s, 43200), NT_DGS_DIR (state + cache dir), NT_DGS_OPEN_BASE (API base URL).
CLI:  python3 pipeline/dgs_open.py status | blocked | reset | get <dataset_id>
      (`blocked` exits 0 when a cool-down is active, 1 when requests may be sent.)
"""
from __future__ import annotations

import csv
import fcntl
import hashlib
import io
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request

try:                                   # macOS python.org builds ship no system CA chain
    import certifi
    _SSL = ssl.create_default_context(cafile=certifi.where())
except Exception:                      # noqa: BLE001
    _SSL = ssl.create_default_context()

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "SGNationTracker-refresh/1.0 (open-data CSV download client; at most 3 requests a minute)"
POLL_TRIES = 8                          # polls after initiate-download when it returned no file URL
_ID = re.compile(r"^[A-Za-z0-9_]{3,80}$")


class DgsOpenError(RuntimeError):
    """A download that failed for an ordinary reason (HTTP 5xx, network, bad file). Callers may retry it."""


class DgsOpenStop(DgsOpenError):
    """The portal asked us to stop (HTTP 429 twice, or a bot challenge). NOT to be retried: every call raises at once
    until the cool-down in the state file ends."""


# ------------------------------------------------------------------ config (read per call so tests can change it)
def _base() -> str:
    return os.environ.get("NT_DGS_OPEN_BASE", "https://api-open.data.gov.sg/v1/public/api").rstrip("/")


def _dir() -> str:
    d = os.environ.get("NT_DGS_DIR") or os.path.join(ROOT, "data", "raw", "_http")
    os.makedirs(d, exist_ok=True)
    return d


def _num_env(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return float(default)


def _log(msg: str) -> None:
    print(f"  [dgs-open] {msg}", file=sys.stderr, flush=True)


# ------------------------------------------------------------------ cross-process state (spacing + cool-down)
class _State:
    """flock-ed JSON state file: {"last_request": epoch, "cooldown_until": epoch, "reason": str}."""

    def __enter__(self):
        base = os.path.join(_dir(), "dgs_open_state")
        self._lock = open(base + ".lock", "a+")
        fcntl.flock(self._lock, fcntl.LOCK_EX)
        self._path = base + ".json"
        try:
            with open(self._path) as f:
                self.s = json.load(f)
            if not isinstance(self.s, dict):
                self.s = {}
        except (OSError, ValueError):
            self.s = {}
        self.dirty = False
        return self

    def __exit__(self, *exc):
        try:
            if self.dirty:
                tmp = self._path + ".tmp"
                with open(tmp, "w") as f:
                    json.dump(self.s, f)
                os.replace(tmp, self._path)
        finally:
            fcntl.flock(self._lock, fcntl.LOCK_UN)
            self._lock.close()
        return False


def _await_turn() -> None:
    """Block until one request is allowed under the spacing rule, then claim the slot. Raises DgsOpenStop during a
    cool-down (no request is sent)."""
    gap = _num_env("NT_DGS_MIN_INTERVAL", 20.0)
    while True:
        with _State() as st:
            now = time.time()
            until = float(st.s.get("cooldown_until") or 0)
            if until > now:
                raise DgsOpenStop(f"api-open cool-down active for another {int(until - now)} s "
                                  f"({st.s.get('reason', 'stopped')}); no request sent")
            wait = float(st.s.get("last_request") or 0) + gap - now
            if wait <= 0:
                st.s["last_request"] = now
                st.dirty = True
                return
        time.sleep(min(wait, 30.0))


def _note_rate_hit() -> int:
    """Record an HTTP 429 in the shared state; returns how many were seen in the last 15 minutes (this one included)."""
    with _State() as st:
        now = time.time()
        hits = [t for t in st.s.get("rate_hits", []) if now - t < 900] + [now]
        st.s["rate_hits"] = hits
        st.dirty = True
        return len(hits)


def _trip(reason: str, seconds: float) -> None:
    with _State() as st:
        st.s["cooldown_until"] = time.time() + seconds
        st.s["reason"] = reason
        st.s["tripped_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        st.dirty = True
    _log(f"STOP: {reason}; no further api-open requests for {seconds / 3600:.1f} h")


def status() -> dict:
    with _State() as st:
        now = time.time()
        until = float(st.s.get("cooldown_until") or 0)
        return {"blocked": until > now, "reason": st.s.get("reason") if until > now else "",
                "seconds_left": max(0, int(until - now)),
                "last_request": (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.s["last_request"]))
                                 if st.s.get("last_request") else None)}


def reset() -> None:
    """Clear the cool-down (owner action, after checking the portal answers again)."""
    with _State() as st:
        st.s.pop("cooldown_until", None)
        st.s.pop("reason", None)
        st.dirty = True


# ------------------------------------------------------------------ HTTP
def _is_challenge(status_code: int, headers, body: bytes) -> bool:
    if str(headers.get("cf-mitigated", "")).lower() == "challenge":
        return True
    low = (body or b"")[:4000].lower()
    return status_code in (403, 429, 503) and (b"just a moment" in low or b"challenges.cloudflare.com" in low
                                               or b"cf-chl" in low)


def _retry_after(headers) -> float:
    try:
        return max(1.0, min(float(headers.get("Retry-After")), 120.0))
    except (TypeError, ValueError):
        return 65.0


def _api_get(path: str) -> dict:
    """One GET against the API host, spaced, with the stop rules above. Returns the parsed JSON body."""
    url = f"{_base()}/{path}"
    transient = 0
    while True:
        _await_turn()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=45, context=_SSL) as r:
                body = r.read()
            js = json.loads(body.decode("utf8", "replace"))
        except urllib.error.HTTPError as e:
            body = b""
            try:
                body = e.read()
            except Exception:                                                  # noqa: BLE001
                pass
            if _is_challenge(e.code, e.headers, body):
                _trip(f"bot challenge from api-open (HTTP {e.code}); not bypassed",
                      _num_env("NT_DGS_CHALLENGE_COOLDOWN", 43200))
                raise DgsOpenStop(f"api-open answered with a bot challenge (HTTP {e.code}): stopped") from None
            if e.code == 429:
                if _note_rate_hit() < 2:                               # the first one in 15 minutes: back off, retry once
                    wait = _retry_after(e.headers)
                    _log(f"HTTP 429 on {path.split('/')[-1]}: backing off {wait:.0f} s, then one retry")
                    time.sleep(wait)
                    continue
                _trip("HTTP 429 twice within 15 minutes from api-open", _num_env("NT_DGS_RATE_COOLDOWN", 7200))
                raise DgsOpenStop("api-open is rate-limiting (HTTP 429 twice): stopped") from None
            if e.code >= 500 and transient < 2:
                transient += 1
                _log(f"HTTP {e.code} on {path.split('/')[-1]}: retry {transient}/2 in {10 * transient} s")
                time.sleep(10 * transient)
                continue
            raise DgsOpenError(f"api-open HTTP {e.code} on {path}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:              # network, timeout, bad JSON
            if transient < 2:
                transient += 1
                _log(f"{type(e).__name__} on {path.split('/')[-1]}: retry {transient}/2 in {10 * transient} s")
                time.sleep(10 * transient)
                continue
            raise DgsOpenError(f"api-open request failed on {path}: {type(e).__name__}") from None
        if not isinstance(js, dict) or js.get("code") not in (0, "0", None):
            raise DgsOpenError(f"api-open refused {path}: {str((js or {}).get('errorMsg') or js)[:160]}")
        return js


class _NotReady(Exception):
    pass


def _download(url: str) -> tuple[bytes, dict]:
    """The signed file URL (object storage). Never logged: it carries temporary credentials."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=240, context=_SSL) as r:
            data = r.read()
            hdr = r.headers
            meta = {"last_modified": hdr.get("Last-Modified"), "etag": hdr.get("ETag")}
            want = hdr.get("Content-Length")
    except urllib.error.HTTPError as e:
        body = b""
        try:
            body = e.read()
        except Exception:                                                      # noqa: BLE001
            pass
        if _is_challenge(e.code, e.headers, body):
            _trip(f"bot challenge on the file host (HTTP {e.code}); not bypassed",
                  _num_env("NT_DGS_CHALLENGE_COOLDOWN", 43200))
            raise DgsOpenStop("file host answered with a bot challenge: stopped") from None
        if e.code in (403, 404):
            raise _NotReady() from None
        raise DgsOpenError(f"file download HTTP {e.code}") from None
    except (urllib.error.URLError, OSError) as e:
        raise DgsOpenError(f"file download failed: {type(e).__name__}") from None
    if want and want.isdigit() and int(want) != len(data):
        raise DgsOpenError(f"file download truncated ({len(data)} of {want} bytes)")
    if not data:
        raise DgsOpenError("file download empty")
    return data, meta


# ------------------------------------------------------------------ cache
def _cache_paths(dataset_id: str) -> tuple[str, str]:
    d = os.path.join(_dir(), "dgs_open")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, dataset_id + ".bin"), os.path.join(d, dataset_id + ".json")


def _cache_get(dataset_id: str, ttl: float) -> bytes | None:
    p, _ = _cache_paths(dataset_id)
    try:
        if ttl and os.path.getsize(p) > 0 and time.time() - os.path.getmtime(p) < ttl:
            with open(p, "rb") as f:
                return f.read()
    except OSError:
        pass
    return None


def _cache_put(dataset_id: str, data: bytes, meta: dict) -> None:
    p, m = _cache_paths(dataset_id)
    for path, blob in ((p, data), (m, json.dumps({
            "dataset_id": dataset_id, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "retrieved": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **meta}).encode())):
        tmp = path + ".part"
        with open(tmp, "wb") as f:
            f.write(blob)
        os.replace(tmp, path)


# ------------------------------------------------------------------ public API
def download_bytes(dataset_id: str, *, ttl: float = 86400) -> bytes:
    """The dataset's file (CSV/GeoJSON bytes) via initiate-download (+ poll-download when the answer carries no file
    URL). Served from the per-dataset cache when younger than ttl seconds. Raises DgsOpenStop when the portal asks us
    to stop (never retry that), DgsOpenError for an ordinary failure."""
    if not _ID.match(str(dataset_id)):
        raise DgsOpenError(f"not a dataset id: {dataset_id!r}")
    hit = _cache_get(dataset_id, ttl)
    if hit is not None:
        return hit
    js = _api_get(f"datasets/{dataset_id}/initiate-download")
    data = meta = None
    url = (js.get("data") or {}).get("url")
    if url:
        try:
            data, meta = _download(url)
        except _NotReady:
            data = None                                 # export not ready yet: poll for it
    for _ in range(POLL_TRIES if data is None else 0):
        d = _api_get(f"datasets/{dataset_id}/poll-download").get("data") or {}
        state = str(d.get("status") or "").upper()
        if d.get("url"):
            try:
                data, meta = _download(d["url"])
                break
            except _NotReady:
                pass
        if "FAIL" in state or "ERROR" in state:
            raise DgsOpenError(f"export of {dataset_id} failed ({state})")
    if data is None:
        raise DgsOpenError(f"export of {dataset_id} not ready after {POLL_TRIES} polls")
    _cache_put(dataset_id, data, meta or {})
    _log(f"{dataset_id}: {len(data):,} bytes" + (f" (file dated {meta['last_modified']})" if (meta or {}).get("last_modified") else ""))
    return data


def parse_csv(data: bytes) -> list[dict]:
    """CSV bytes -> list of {column: text} dicts in file order (header row = keys; blank lines skipped; short rows are
    padded with empty strings)."""
    rd = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    try:
        header = next(rd)
    except StopIteration:
        return []
    out = []
    for cells in rd:
        if not cells:
            continue
        if len(cells) < len(header):
            cells = cells + [""] * (len(header) - len(cells))
        out.append(dict(zip(header, cells)))
    return out


def _datastore_columns(header: list[str]) -> list[str]:
    """Column order the datastore API used. 94 of the 101 datasets the fetchers read list their columns in file order; the 7
    SingStat-style wide tables ('DataSeries' + one column per year, newest year first in the CSV) were listed alphabetically:
    years ascending, DataSeries last. The fetchers emit one point per column in key order, so that order is kept."""
    if len(header) > 2 and header[0] == "DataSeries" and all(h.isdigit() for h in header[1:]):
        return sorted(header)
    return header


def records(dataset_id: str, *, limit: int = 10000, filters: dict | None = None, max_rows: int = 400000,
            ttl: float = 86400) -> list[dict]:
    """Drop-in for the datastore API's record list: [{"_id": 1, <column>: <text or None>, ...}, ...] in file order.
    `filters` (field -> value or list of values) and the `limit`/`max_rows` paging window behave as the datastore
    loop in common.dgs_datastore() did (filters match on the text; `_id` is the row number before filtering)."""
    rows = parse_csv(download_bytes(dataset_id, ttl=ttl))
    cols = _datastore_columns(list(rows[0])) if rows else []
    recs = [{"_id": i, **{k: (None if r[k] == "" else r[k]) for k in cols}}        # an empty cell was null in the datastore
            for i, r in enumerate(rows, 1)]
    if filters:
        def keep(r):
            for k, want in filters.items():
                vals = want if isinstance(want, (list, tuple)) else [want]
                if str(r.get(k)) not in {str(v) for v in vals}:
                    return False
            return True
        recs = [r for r in recs if keep(r)]
    out, offset = [], 0
    while offset < max_rows:
        page = recs[offset:offset + limit]
        out.extend(page)
        if len(page) < limit:
            break
        offset += limit
    return out


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "status":
        print(json.dumps(status()))
    elif cmd == "blocked":
        sys.exit(0 if status()["blocked"] else 1)
    elif cmd == "reset":
        reset()
        print(json.dumps(status()))
    elif cmd == "get" and len(sys.argv) > 2:
        rows = records(sys.argv[2])
        print(f"{sys.argv[2]}: {len(rows)} rows; columns: {[k for k in (rows[0] if rows else {}) if k != '_id']}")
    else:
        sys.exit("usage: dgs_open.py status | blocked | reset | get <dataset_id>")
