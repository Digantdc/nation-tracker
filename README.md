# Nation Tracker

Thirty countries, the same six questions: are people getting richer, is money cheap or dear, can the state pay its way, does it
earn its way in the world, will there be enough workers, what keeps it going. One screen compares them, and one page per country
says what is strong, where the pressure is and which public line it is closest to crossing.

Behind that, Singapore and China are read in depth, the way an equity analyst reads a company — P&L, balance sheet, segment
reporting, capex plan, KPIs, guidance versus delivery — joined to the political, geographic, military and social machinery that
produces the numbers.

**Run:** `./serve.sh 8800` → http://localhost:8800 · **Refresh:** `./run_all.sh` (`--country cn`, `--country world`)

The Singapore lane:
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

| Page | Address | What it answers |
|---|---|---|
| All countries | `#all` | a table of 30 countries on six questions; also as a picture, a shock test and what changed in a year |
| One country | `#c/us` | a one-line verdict, strengths, pressures, the lines it is closest to crossing, how it earns its living, six question cards |
| Compare | `#compare/sg,ie,hk` | up to four countries side by side |
| Singapore, China | `#c/sg/money` | five topics (Money, Economy, People, Power, Places) as cards, each opening the full page it came from |
| The full pages | `#pnl`, `#cn/pnl` | the older deep pages; old links still work |

Every verdict line is put together from the numbers by rule; nothing is typed in per country. A number that would mislead for one
country (Ireland's income, Singapore's debt) is shown with the reason and carries no verdict.

This is one section of `markets.digantdc.com` (`/nation/`), reached from the header switcher shared with the Trading Cockpit and
Bonds & Credit sites.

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
  world/sources/, world/build/   the 30-country lane; world/spec.py is its one list of countries, measures and public lines
                        -> data/world/raw, web/data/world (world.json, hist.json, chapters.json = the topic cards)
  geo_util.py           GeoJSON load/reproject/simplify helpers used by both lanes
web/                 index.html, app.js, map.js, map_cn.js, charts.js, styles.css, data/ (served JSON);
                      world.js, world_charts.js, world.css = the 30-country pages and the topic cards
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
   `./run_all.sh` (Singapore), `./run_all.sh --country cn` (China), `./run_all.sh --country world` (30 countries).
4. Subsequent rebuilds without re-fetching: `./run_all.sh --build-only` (add `--country cn` for China).
   **Do not pass `--fresh`** except deliberately — it forces every official endpoint to be re-hit.
5. Run one tab only while iterating: `./run_all.sh --only <builder_or_source_name>`.
6. Serve: `./serve.sh 8800` -> `http://localhost:8800`.
7. Schedule (owner's setup, generic form): one OS-scheduler job keeps the server always-on (auto-restart on
   failure/reboot); a second job runs `./run_refresh.sh` once a week (SG, CN, then the 30-country lane, never `--fresh`). Failed
   fetchers, and fetchers whose raw file shrank, get one retry pass (partial page failures usually heal, and
   the retry re-requests only what failed); a raw file that stays thin (an upstream outage can make a
   fetcher save a fraction of its series and still report ok; rules in `pipeline/raw_guard.py`) is put back
   to its previous copy; `logs/refresh_last.json` records what failed, was skipped or was restored, and the
   exit status is non-zero unless every stage is ok. Weekly rather than daily because the official series
   publish monthly to annually and one full pass re-fetches ~190 endpoints from hosts that rate-limit
   (data.gov.sg: about 5 requests a minute). data.gov.sg datasets are read through the official download flow
   (initiate-download / poll-download on the api-open host; `pipeline/dgs_open.py`: at most 3 requests a minute across
   all processes, one 24 h cache per dataset), because its datastore API now answers bots with a Cloudflare challenge.
   If that host rate-limits (HTTP 429 twice in 15 minutes) or challenges, the client stops and writes a cool-down
   (`python3 pipeline/dgs_open.py status`); the wrapper then skips the fetchers that need it and reports them. It never
   works around a challenge: those tabs keep their last good data until the host answers again.
   Tests: `python3 -m pytest -q tests/test_run_refresh.py tests/test_dgs_open.py`.

## Data sources & licensing

Official publishers only — see the README intro for the full Singapore list and `docs/cn/` for the
China register (NBS, State Council/gov.cn, PBoC, MoF). In those two lanes World Bank is used only as a labelled
cross-check. The 30-country pages use World Bank (CC BY 4.0) and TradingView series: `docs/SOURCES_WORLD.md`. This is public official statistics, re-presented with attribution, not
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
