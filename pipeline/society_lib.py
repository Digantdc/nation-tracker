"""Shared helpers for the society_* (Lane E) fetchers. Not a fetcher itself — no slugs saved here.

Lives beside common.py (not inside pipeline/sources/) so it is never mistaken for one of the
fetcher scripts that `docs/AGENT_BRIEF.md` step 3 says to "run every one of".
"""
from __future__ import annotations
import sys, os, json, time
sys.path.insert(0, os.path.dirname(__file__))
from common import num, dgs_poll_download, dgs_datastore, DgsOpenStop  # noqa: E402


def poll_download_retry(dataset_id: str, *, tries: int = 6, base_delay: float = 8.0, **kw) -> bytes:
    """dgs_poll_download() wrapped with a longer backoff -- data.gov.sg's initiate/poll-download
    host 429s under the concurrent load of several lane agents hitting it at once; common.py's
    own fetch() retry (3x, ~1.5s backoff) is too short-lived for that shared-resource contention."""
    last = None
    for a in range(tries):
        try:
            return dgs_poll_download(dataset_id, **kw)
        except DgsOpenStop:          # the portal said stop (429 / bot challenge): retrying only adds requests
            raise
        except Exception as ex:  # noqa: BLE001
            last = ex
            time.sleep(base_delay * (a + 1))
    raise RuntimeError(f"poll_download_retry exhausted for {dataset_id}: {last}")


def datastore_retry(resource_id: str, *, tries: int = 6, base_delay: float = 8.0, **kw) -> list[dict]:
    """dgs_datastore() wrapped with a longer backoff -- see poll_download_retry()."""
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


def _walk(node, path, out):
    """Recurse into SingStat's nested {"key":..., "columns":[...]} snapshot-table shape."""
    if not node:
        return
    for item in node:
        key = item.get("key")
        cols = item.get("columns")
        if cols:
            _walk(cols, path + [key], out)
        else:
            out.append(path + [key, item.get("value")])


def singstat_snapshot_flatten(js: dict, *, row_label: str, dim_names: list[str],
                              ancestry: bool = False) -> list[dict]:
    """Flatten a SingStat *thematic* table (Census/GHS single-point tables — rows keyed by
    `rowNo`/`rowText`, not `seriesNo`; see singstat_series() in common.py for the other shape).

    `row_label` names the outer row (e.g. "area" for a Planning-Area/Subzone table).
    `dim_names` names each nested column level in order (e.g. ["sex","age_band"]) -- pass one
    entry per level actually seen in a probe; a leaf shallower than dim_names simply doesn't get
    that key (zip() stops at the shorter side), a leaf DEEPER than dim_names silently drops the
    extra levels instead of erroring, so always verify depth against a live probe first (some
    branches nest 1 level, e.g. "HDB Dwellings" under a dwelling-type row, while sibling branches
    at the SAME row don't nest at all).

    `ancestry=True` builds `row_label` as parent-rowText-qualified ("Bishan > Marymount") by
    walking the row's dotted `rowNo` (e.g. "4.2") up to its top-level parent ("4") -- pre-2010
    Master Plan / DGP-era subzone names are NOT guaranteed unique across different parent areas
    (e.g. "Marymount" both as its own top-level entry and reused as a subzone elsewhere), so a
    bare rowText can collide; ancestry disambiguates. Leave False when the exact bare name string
    must be preserved for an external join key (e.g. current Master Plan planning-area names).
    Returns a flat list of dicts: [{row_label: ..., dim0: ..., dim1: ..., "value": num}, ...].
    """
    d = js.get("Data", {})
    rows = d.get("row", [])
    by_no = {r.get("rowNo"): r for r in rows} if ancestry else {}

    def _label(row):
        if not ancestry:
            return row.get("rowText")
        no = row.get("rowNo")
        text = (row.get("rowText") or "").strip()
        parent_no = no.rsplit(".", 1)[0] if no and "." in no else None
        if parent_no and parent_no in by_no:
            return _label(by_no[parent_no]) + " > " + text
        return text

    out = []
    for row in rows:
        leaves: list = []
        _walk(row.get("columns") or [], [], leaves)
        for leaf in leaves:
            *dims, value = leaf
            rec = {row_label: _label(row)}
            for name, dv in zip(dim_names, dims):
                rec[name] = dv
            rec["value"] = num(value)
            out.append(rec)
    return out


def singstat_meta(js: dict) -> dict:
    d = js.get("Data", {})
    return {"id": d.get("id"), "title": d.get("title"), "tableType": d.get("tableType"),
            "datasource": d.get("dataSource"), "frequency": d.get("frequency"),
            "updated": d.get("dataLastUpdated"), "footnote": d.get("footnote")}


def geojson_props(raw_bytes: bytes) -> list[dict]:
    """GeoJSON FeatureCollection -> list of `properties` dicts (geometry dropped; this is
    tabular attribute data, not a map layer -- Lane C owns geometry)."""
    js = json.loads(raw_bytes)
    return [f.get("properties", {}) for f in js.get("features", [])]


def wide_csv_to_long(rows: list[dict], *, label_field: str = "DataSeries") -> list[dict]:
    """SingStat/URA CSVs shaped as one row per series with one column per period
    (e.g. {"DataSeries":"Landed","2026Q2":"258.4",...}) -> long [{"series":.., "t":.., "v":..}]."""
    out = []
    for r in rows:
        label = (r.get(label_field) or "").strip()
        if not label:
            continue
        for k, v in r.items():
            if k == label_field or k.startswith("_"):
                continue
            n = num(v)
            if n is not None:
                out.append({"series": label, "t": k, "v": n})
    return out


def hierarchical_wide_to_long(rows: list[dict], *, label_field: str = "DataSeries") -> list[dict]:
    """Some data.gov.sg 'DataSeries' wide tables encode a real hierarchy via leading-space
    indentation on the label, INCLUDING re-used child labels under different parents (e.g. MOM's
    occupation-by-age-group table repeats the same 9 occupation-group labels once under each of
    11 age-band parent rows -- a true cross-tab, not just cosmetic indentation). A flat
    label_field->value mapping (wide_csv_to_long) silently collapses those repeats into one
    series. This walks rows IN ORDER, tracks an indent-depth stack, and emits a '>'-joined
    ancestry path per row so same-named siblings under different parents never collide -- the
    same technique common.py's singstat_series() uses for SingStat's dotted seriesNo ancestry.

    Rows must preserve source order (dgs_datastore's `_id` does). Returns
    [{"series": "Employed Residents Aged 20 - 24 Years > Professionals", "t":.., "v":..}, ...].
    """
    stack: list[tuple[int, str]] = []  # [(indent, label), ...] ancestors, shallow-to-deep
    out = []
    for r in rows:
        raw_label = r.get(label_field) or ""
        label = raw_label.strip()
        if not label:
            continue
        indent = len(raw_label) - len(raw_label.lstrip(" "))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        path = " > ".join([s[1] for s in stack] + [label])
        stack.append((indent, label))
        for k, v in r.items():
            if k == label_field or k.startswith("_"):
                continue
            n = num(v)
            if n is not None:
                out.append({"series": path, "t": k, "v": n})
    return out


def auto_long(rows: list[dict]) -> list[dict]:
    """Pass tidy (one-fact-per-row) data.gov.sg datastore rows through unchanged; reshape
    'DataSeries' wide tables (see hierarchical_wide_to_long) automatically. Several MOM/SingStat
    resources on data.gov.sg are published wide even via the JSON datastore API, not just as CSV
    -- always route dgs_datastore()/datastore_retry() results through this rather than assuming
    shape from the dataset title alone."""
    if rows and "DataSeries" in rows[0]:
        return hierarchical_wide_to_long(rows, label_field="DataSeries")
    return rows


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
