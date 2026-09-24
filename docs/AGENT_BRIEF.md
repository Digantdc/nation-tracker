# Lane brief — read this, then work. Do NOT read SPEC.md unless you need the tab map.

ROOT = <repo root>  (this project's top-level directory, e.g. `"$(cd "$(dirname "$0")" && pwd)"` from a script under pipeline/)
PY   = python3  (3.13; adjust if your `python3` resolves elsewhere)

## Your job
Fetch REAL official Singapore data for your lane and land it as raw JSON. You do NOT build UI.

1. Write fetchers at `pipeline/sources/<lane>_*.py`. Import the shared helpers:
   ```python
   import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
   from common import (get_json, get_text, get_csv, fetch, dgs_datastore, dgs_poll_download,
                       singstat_search, singstat_table, save_raw, raw_data, num, ser, ckpt_mark)
   ```
   `common.py` already handles TLS (certifi), retry, and a 24h on-disk HTTP cache — never re-implement.
2. Persist with `save_raw("<slug>", payload, sources=[{"name":..., "url":..., "publisher":...}])`.
   Slugs must start with your lane prefix (given in your task).
3. **Run every fetcher you write** and confirm real rows land in `data/raw/`. A script that was
   never executed, or that wrote 0 rows, is a failure — say so rather than claiming success.
4. Append one row per endpoint to `docs/SOURCES_<LANE>.md`:
   `| slug | publisher | endpoint URL | cadence | coverage start-end | rows |`

## Hard rules
- **Official Singapore publishers only** (data.gov.sg, SingStat, MOF/Budget, MAS, LTA, URA, HDB,
  MPA, CAAS, MINDEF, SPF, MOM, CPF, ELD, Parliament, SLA/OneMap). World Bank/IMF only as a
  labelled cross-check. No paid feeds, no logins, no Yahoo.
- **20 years where available** (FY2005→now). If the publisher only has less, record the real start.
- **Never invent a number.** If a series does not exist officially, write nothing and note it in
  `docs/SOURCES_<LANE>.md` under `## NOT AVAILABLE` with what you checked.
- Keep raw payloads tidy: normalise to a list of flat dicts or {series: [{t,v}]} — not raw HTML.
- Token discipline: probe with small `limit=`/`head -c`, never dump whole payloads into your context.

## Useful endpoint shapes (verified working today)
- Dataset list:  `https://api-production.data.gov.sg/v2/public/api/datasets?page=N`  (paginate, filter client-side on `name`)
- Datastore:     `dgs_datastore("d_xxx", limit=10000)`  → all rows
- File dataset (CSV/GeoJSON/SHP): `dgs_poll_download("d_xxx")` → bytes
- SingStat find: `singstat_search("household income")` → records with `id` + `title`
- SingStat data: `singstat_table(resource_id, time_filter="2005,2026")`
- OneMap search: `https://www.onemap.gov.sg/api/common/elastic/search?searchVal=X&returnGeom=Y&getAddrDetails=Y`

## Finish
Print a 10-line summary: slugs written, row counts, coverage years, anything unavailable. Nothing else.
