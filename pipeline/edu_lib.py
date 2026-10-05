"""Shared helpers for the edu_* (Lane H) fetchers. Not a fetcher itself -- no slugs saved here.

Lives beside common.py (not inside pipeline/sources/) so it is never mistaken for one of the
fetcher scripts that `docs/AGENT_BRIEF.md` step 3 says to "run every one of" (same convention
Lane E's society_lib.py established).
"""
from __future__ import annotations
import sys, os, time
sys.path.insert(0, os.path.dirname(__file__))
from common import dgs_datastore, singstat_table, num, DgsOpenStop  # noqa: E402


def datastore_retry(resource_id: str, *, tries: int = 8, base_delay: float = 10.0, **kw) -> list[dict]:
    """dgs_datastore() wrapped with a long backoff -- data.gov.sg's datastore_search host 429s
    heavily under concurrent load from other lane agents fetching at once; common.py's own
    fetch() retry (3x, ~1.5s backoff) is too short-lived for that shared-resource contention
    (confirmed while building this lane, 2026-09-04)."""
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


def singstat_table_retry(resource_id: str, *, tries: int = 6, base_delay: float = 8.0, **kw) -> dict:
    last = None
    for a in range(tries):
        try:
            return singstat_table(resource_id, **kw)
        except Exception as ex:  # noqa: BLE001
            last = ex
            time.sleep(base_delay * (a + 1))
    raise RuntimeError(f"singstat_table_retry exhausted for {resource_id}: {last}")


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


def wide_indent_to_long(rows: list[dict], *, label_field: str = "DataSeries") -> list[dict]:
    """A couple of data.gov.sg MOE/SSG datasets publish a real hierarchy via leading-space
    indentation on the label (e.g. 'Total Intake Of Students/Trainees' > '    Engineering:
    Diploma' > '    Info-Communications Technology: Diploma', one indent level deep in the
    tables this lane uses). Ancestry-paths each row by its indent-stack position so a flat
    label->value read never silently collapses a child into its parent's series (same technique
    Lane E's society_lib.hierarchical_wide_to_long uses, reimplemented here to avoid a
    cross-lane import while several lane agents edit pipeline/ concurrently).
    Returns [{"series": "Total Intake... > Engineering: Diploma", "t": "2011", "v": 14452.0}, ...].
    """
    stack: list[tuple[int, str]] = []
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


def flat_rows(records: list[dict], *, numeric_fields: list[str]) -> list[dict]:
    """Pass data.gov.sg datastore records through, coercing `numeric_fields` via num() and
    dropping the CKAN `_id` bookkeeping column. Most MOE-direct datasets on data.gov.sg are
    already tidy (one fact per row: year/level/course/sex + value columns), unlike SingStat's
    nested seriesNo tree or MOM's indentation-encoded wide CSVs -- so no reshaping is needed,
    just numeric coercion."""
    out = []
    for r in records:
        rec = {k: v for k, v in r.items() if k != "_id"}
        for f in numeric_fields:
            if f in rec:
                rec[f] = num(rec.get(f))
        out.append(rec)
    return out
