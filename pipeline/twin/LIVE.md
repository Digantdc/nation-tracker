# Live feeds for the Singapore twin (lane L1)

One daemon, `pipeline/twin/live_feed.py`, polls the keyless live sources and writes small JSON files under
`data/twin/live/` (gitignored); the page (`web/twin/js/live.js`, `web/twin/js/flights.js`) reads them every 10–300 s.
Sources, cadences, budgets and terms are fixed in `docs/twin/SOURCES_TWIN.md` §3 — change that file first.

## Run / stop

```
pipeline/twin/live_feed.sh start      # nohup, pid in data/twin/live/.pid, log logs/twin_live.log (rotates at 5 MB)
pipeline/twin/live_feed.sh status     # pid + one line per source: ok · n · age · cadence · error
pipeline/twin/live_feed.sh stop       # SIGTERM, waits ≤10 s, then SIGKILL
pipeline/twin/live_feed.sh restart
python3 pipeline/twin/live_feed.py --once    # poll every source one time and exit (test); --fg logs to stderr
```

The daemon survives page reloads and needs no browser. If it is not running, or `status.json` is older than 5 min,
the page falls back to fetching the CORS-enabled data.gov.sg v1 endpoints itself (taxis, cameras, NEA rainfall only)
and the Live rows say "browser fetch". Flights have no browser fallback (neither ADS-B aggregator sends CORS).
Dev switch: open `/twin/?live=browser` to force the fallback path while the daemon runs.

Python: stdlib only, plus `certifi` when importable (the python.org build on macOS ships without a CA bundle for
`urllib`; `SSL_CERT_FILE` in the environment also works).

## Files written (CONTRACT §3.9 + Additions)

| File | Every | Source | Notes |
|---|---|---|---|
| `status.json` | each poll | — | `sources.<name> {ok, t, n, err, every_s, fails, src?, feed_t?, needs_key?}`; `attribution[]` |
| `taxis.json` | 60 s | data.gov.sg v1 taxi-availability | `t` = write time, `feed_t` = LTA stamp, `n` = `taxi_count`, `pts [[lon,lat],…]` (feed is partial some minutes) |
| `cameras.json` | 60 s | data.gov.sg v1 traffic-images | 8 cameras (checkpoints + Sentosa); JPEG shown by the page via `<img>` (no CORS → never a texture) |
| `flights.json` | 10 s | adsb.fi v3 (fallback adsb.lol v2 ≤ 1/200 s) | ft→m, kt→m/s, ft/min→m/s, `"ground"`→`ground:1`; `airline` from `callsigns.json`; `trail` = last 20 fixes `[lon,lat,alt_m,epoch_s]` |
| `weather.json` | 300 s | NEA v2 rainfall · wind-speed · wind-direction · air-temperature · relative-humidity (2 s apart) | rain mm/5 min (92 stations), wind kt + direction FROM, °C, RH % (18 stations each) |
| `forecast.json` | 1800 s / 3600 s | NEA v1 2-hour forecast; NEA v2 psi + twenty-four-hr-forecast | `two_hr.areas[47]`, `psi.regions{north…}` with band, `day` outlook |
| `lta.json` | 120 s (speed bands 300 s) | LTA DataMall — only with `LTA_ACCOUNT_KEY` | without a key: `{needs_key:true}` and status `err:"needs key"` |

## LTA DataMall (owner action, free)

1. Register at the LTA DataMall "Request for API access" page (owner only — the form asks for personal details).
2. Put `LTA_ACCOUNT_KEY=<key>` in `<repo>/.env` or `<repo>/../.env` (both gitignored; the key is never logged).
3. `pipeline/twin/live_feed.sh restart` — the `lta` thread also re-reads `.env` every 120 s, so a restart is optional.
Speed bands (v4, paged 500, ≤200 pages) colour the road links, incidents get warning glyphs, train alerts show on the
LTA card. Poll rates follow each dataset's publish cadence (incidents/alerts 2 min, speed bands 5 min).

## Behaviour to know

- Back-off: a failing source waits `every × 2^fails` (capped 120 s flights · 10 min taxis/cameras · 30 min weather);
  an HTTP 429 waits 30 s (or `Retry-After`). NEA's anonymous budget is 6 calls / 10 s per IP — keep the stagger.
- Staleness: the page marks a row STALE when the file's `t` is older than 3× its cadence; the status pill in the
  header shows `live ok/total` (LTA counts as not-ok until a key exists, so 6/7 is the expected reading).
- Terms: adsb.fi data is "for personal, non-commercial use only" — fine on localhost; re-read the terms before any
  public publish of `/nation/twin/` and switch the flights source if needed. data.gov.sg feeds require the licence
  notice that `live.js` and `flights.js` append to the attribution strip.
- Night: the taxi feed often publishes a few dozen points with a lagging stamp between 02:00 and 05:00; the row shows
  the published count and stamp, never a fleet size.
