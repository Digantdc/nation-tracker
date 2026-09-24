# Singapore Nation Tracker

A locally-served analytical platform that reads the Republic of Singapore the way an equity analyst
reads a company — P&L, balance sheet, segment reporting, capex plan, KPIs, guidance versus delivery —
and joins that to the political, geographic, military and social machinery that produces the numbers.

**Run:** `./serve.sh 8800` → http://localhost:8800 · **Refresh:** `./run_all.sh`

- 17 tabs, 192 distinct official endpoints, history to FY1997 (fiscal), 1960 (GDP), 1955 (elections).
- Official Singapore publishers only: data.gov.sg, SingStat, MOF, MAS, LTA, URA, HDB, MPA, CAAS,
  MINDEF, SPF/SCDF, MOM, CPF, ELD, Parliament, SLA/OneMap.
- Every figure carries its source URL and retrieval date. Derived numbers are labelled.
  Where no official series exists, the gap is **named** on the Home tab rather than filled.
- 2D/3D map on OneMap (SLA) tiles: 55 planning areas extruded by any indicator, 332 subzones,
  GRC/SMC boundaries, the rail network and the lines under construction, 13,436 HDB blocks
  extruded by published storey count, and the Master Plan land-use layer.

See `SPEC.md` for the brief, `PROJECT_STATE.md` to resume work, `docs/SOURCES.md` for the data register.

## What's on the site

17 tabs per country lane (Home, P&L, Balance Sheet, Ministries, Capex, Map, Politics, Population,
Income, Housing, Transport, Ports & Airports, Defence, Money, Economy, Targets, Regions), each reading
that country the way an equity analyst reads a company. Two lanes today — Singapore (native) and China
(added as a second country behind the same shell, `SGNT_COUNTRY=cn`) — switched from the UI. This is
one section of `markets.digantdc.com` (`/nation/`), reached from the header switcher shared with the
Trading Cockpit and Bonds & Credit sites.

## Architecture

```
pipeline/
  common.py           shared fetch/cache/checkpoint helpers; RAW/GEO/WEB/STATE resolve per-country
                        (paths are constants inside common.py, keyed off the SGNT_COUNTRY env var)
  sources/*.py         ~80 SG fetchers, one file per official endpoint or small group, by lane
                        prefix (politics_, money_, society_, fiscal_, edu_, health_, peer_, strat_,
                        resil_, geo_) -> data/raw/<slug>.json
  build/build_<tab>.py  one builder per tab -> web/data/<tab>.json (zz_build_home.py runs last)
  cn/sources/, cn/build/   the same shape for the China lane -> data/cn/raw, web/data/cn
  geo_util.py           GeoJSON load/reproject/simplify helpers used by both lanes
web/                 index.html, app.js, map.js, map_cn.js, charts.js, styles.css, data/ (served JSON)
data/                raw pulls + HTTP/geo caches (gitignored), geo boundary layers (gitignored, >25MB),
                      data/cn/geo (small, tracked)
state/, logs/        per-lane checkpoints and run logs (gitignored)
docs/                SOURCES_<LANE>.md registers (one row per endpoint), AGENT_BRIEF.md (fetcher
                      contract), cn/ (China-lane briefs + source registers)
```

## Replicate in steps

1. Python 3.13. `python3 -m venv .venv && source .venv/bin/activate`
2. `pip install -r requirements.txt` (numpy, pandas, openpyxl, beautifulsoup4, pypdf, pyproj, shapely,
   certifi)
3. First run must fetch (official endpoints only, ~20y history where published):
   `./run_all.sh` (Singapore) and, for the China lane, `./run_all.sh --country cn`.
4. Subsequent rebuilds without re-fetching: `./run_all.sh --build-only` (add `--country cn` for China).
   **Do not pass `--fresh`** except deliberately — it forces every official endpoint to be re-hit.
5. Run one tab only while iterating: `./run_all.sh --only <builder_or_source_name>`.
6. Serve: `./serve.sh 8800` -> `http://localhost:8800`.
7. Schedule (owner's setup, generic form): one OS-scheduler job keeps the server always-on
   (auto-restart on failure/reboot); a separate job runs the SG+CN refresh on a daily cadence.

## Data sources & licensing

Official publishers only — see the README intro for the full Singapore list and `docs/cn/` for the
China register (NBS, State Council/gov.cn, PBoC, MoF). World Bank is used only as a labelled
cross-check in the peers tab. This is public official statistics, re-presented with attribution, not
resold; every served figure carries its source URL and retrieval date (`meta.sources` in each JSON —
see `DATA_MANIFEST.md`). Geo layers come from SLA/OneMap and URA/HDB. Never re-fetch with `--fresh`
as a matter of course.

## Data manifest

See `DATA_MANIFEST.md` for every data file the pipeline needs or produces (path, what it is, size,
as-of, producer, source).

## Status & known gaps

- v1 complete: 16 data tabs + map = 17, from 192 distinct official Singapore endpoints; 71 raw slugs;
  36 named gaps recorded and rendered on the Home tab (a year or series that genuinely doesn't exist
  officially is shown as a labelled gap, never interpolated or filled from an unofficial source).
- China lane added 2026-09-18: full parity tab family, 41 named gaps of its own (see
  `PROJECT_STATE.md` "China parity").
- Known open item: an ageing-cost projection is blocked on a real input gap — Singapore publishes no
  age-specific per-capita health-cost curve, so any projection would need a labelled non-Singapore
  input; not implemented rather than silently approximated (owner's call, see `PROJECT_STATE.md`).
- Voting-by-nationality/birthplace breakdowns are named gaps, not available from official sources at
  constituency level.
- `web/geo` and `web/data/cn/geo` are symlinks into `data/geo`/`data/cn/geo`; `data/geo` (28MB) is not
  shipped in git (see `DATA_MANIFEST.md`) and must be rebuilt locally via `./run_all.sh` before the
  map layer resolves.
