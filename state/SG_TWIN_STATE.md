# SG_TWIN_STATE — Singapore 3D digital twin on the Nation Tracker
Updated 2026-12-23 (main session). Read this + docs/twin/CONTRACT.md first; together ≈5k tokens.

## Goal (owner, 2026-12-23)
Simulate Singapore on the platform, above and below ground: every building clickable (name, history), roads with signs
at junctions, traffic, taxis, MRT incl. tunnels, utilities (water, power, gas, sewer tunnels), reservoirs, parks + trees,
police/government/offices, ports, airports with live flights, walk/drive/fly modes, stand on MBS and look at the skyline.
Owner: "treat this as a starting point… plan it in phases, but I want to take a look at it."
LOCALHOST-FIRST: lives at http://localhost:8800/twin/ ; publish to /nation/twin/ only on the owner's "publish".

## Phases
| Phase | Scope | State |
|---|---|---|
| 1 (this session) | Cesium page; OSM buildings (all, clickable, Wikipedia history), roads + graph, official rail with underground depths, road/utility tunnels, power/water/pipelines, parks/trees, POIs (police, fire, hospitals, schools, government…), airports + ports geometry, live taxis + traffic cameras + weather + flights, simulated traffic + trains labelled SIM, walk/drive/fly/underground modes, viewpoints, search | IN PROGRESS |
| 2 | LTA DataMall (owner key): live speed bands drive the sim, incidents, bus routes/arrivals → simulated buses, train alerts; AIS ships (owner key, aisstream.io); own terrain; 3D Tiles with LOD; building textures/roof shapes | planned |
| 3 | History depth: NHB/URA conservation data, HDB BTO timelines, Wikipedia per planning area, street-name origins; underground utility corridors from public EIA/URA docs; CRL/JRL/TEL5 construction sites | planned |
| 4 | Publish to /nation/twin/ (static mirror + Cloudflare Worker for live proxies), performance pass (LOD, workers), mobile | planned |

## Lanes (phase 1) — files each lane OWNS (no other lane edits them)
| Lane | Owns | Output |
|---|---|---|
| R1 research-live | docs/twin/SOURCES_TWIN.md | live API facts (taxi, cameras, weather, ADS-B, LTA), terms, CORS, rate limits; Cesium CDN version; OneMap tile terms; OSM extract URL; DEM source |
| R2 research-underground | data/twin/underground/known.json, docs/twin/UNDERGROUND_SOURCES.md | MRT station/line depths, DTSS, cable tunnels, JRC, CST, Causeway pipes, gas, road tunnels |
| R3 research-official-layers | docs/twin/OFFICIAL_LAYERS.md | data.gov.sg dataset ids + download method + licence for parks, trees, police, fire, hospitals, schools, reservoirs, gov buildings, bus stops, cycling paths, heritage… |
| E1 etl-osm | pipeline/twin/etl_osm.py, build_tiles.py, build_twin.sh, data/twin/{bld,roads,rail/other,underground/road_tunnels+pedestrian,utilities/*,nature/trees(osm),aero,ports} | tiles per CONTRACT §3 |
| V1 viewer-core | web/twin/index.html, twin.css, js/main.js, js/config.js, js/buildings.js, js/areas.js | page + TWIN API + buildings/areas modules |
| (stage 2) E2 etl-official | pipeline/twin/etl_official.py, data/twin/{pois,nature/parks,nature/trees(nparks),rail/lines+stations+future} + js/pois.js, js/nature.js, js/rail.js | official layers |
| (stage 2) L1 live | pipeline/twin/live_feed.py, js/live.js (taxis, cameras, weather), js/flights.js | live feeds |
| (stage 2) S1 sim | js/vehicles.js, js/trains.js | simulated traffic + trains, drive mode |
| (stage 2) U1 underground+signs | js/underground.js, js/utilities.js, js/signs.js, js/aero_ports.js | tunnels, utilities, signage, airports/ports |
| (stage 3) Q1 verify/fix | reports in state/twin/QA_*.md | browser QA + fixes |
| main session | web/app.js tab link, .gitignore, symlink, commits, memory | wiring |

## Rules that bite here
- Terms BEFORE use: every new source's licence/terms are read and quoted in docs/twin/SOURCES_TWIN.md before it is
  wired in. No usage-billed APIs, no accounts created by agents (owner creates keys: LTA DataMall, aisstream, OneMap).
- Disk: ~7 GB free. Raw downloads go to data/twin/raw/ (gitignored), ≤2 GB total; delete intermediates.
- Repo is PUBLIC on GitHub: no keys, no local paths, no personal data in committed files. Keys only in .env.
- Long downloads/ETL run detached (nohup + log in logs/twin_*.log), checkpointed; never `pgrep -f` loops.
- Never Read whole large data files; sample with python/head -c.
- Cesium: no ion token (no Cesium World Terrain / Bing); OneMap tiles as in web/map.js; destroy the viewer on page unload.
- Bump ?v= on web/twin JS/CSS edits (index.html script tags) — the page is served no-store locally but the public mirror caches.

## Owner actions wanted (phase 2 enablers; all free)
1. LTA DataMall account key → `.env` as `LTA_ACCOUNT_KEY` (live speed bands, incidents, buses, train alerts).
2. aisstream.io key → `.env` as `AISSTREAM_KEY` (live ships).
3. OneMap account token → `.env` as `ONEMAP_TOKEN` (search/geocode; tiles need no token).

## Decisions log
- 2026-12-23: CesiumJS chosen over MapLibre/deck.gl (walk/drive camera, underground via globe translucency, time-dynamic
  entities, no key). Client-side extrusion from compact tiles for phase 1; real 3D Tiles in phase 2.
- 2026-12-23: Buildings from OSM (names, levels, wikidata, start_date) joined to official HDB footprints/attributes; official
  MP2025 rail geometry (has ground_level) is the rail truth; OSM only adds depth/layer hints.
- 2026-12-23: Live = keyless data.gov.sg (taxis, cameras, NEA) + keyless ADS-B aggregator; everything with synthetic motion
  is labelled SIM; ships wait for an owner key.

## Status log
- 2026-12-23 21:30 scaffold: folders, symlink web/twin/data, .gitignore, CONTRACT written; stage 1 lanes launched.
- 2026-12-24 02:10 stage 1 DONE (4.6 h incl. a usage-limit pause): page live at /twin/ (Cesium 1.148, OneMap, TWIN API, buildings + areas modules,
  13 viewpoints, walk/fly/underground, Wikipedia/Wikidata history cards); OSM tiles 159,723 buildings (BBBike extract — Tekong + southern islands
  missing, fixed in stage 2 via Geofabrik), roads 272k ways + graph 246k nodes, 179 road tunnels, utilities, trees (OSM 5.5k), aero, ports;
  research: SOURCES_TWIN.md (live APIs: taxis/cameras/NEA keyless, flights adsb.fi primary, LTA needs key), UNDERGROUND_SOURCES.md + known.json
  (151 items, 34 station depths), OFFICIAL_LAYERS.md (79 dataset ids; LTA signs/signal heads/lamp posts keyless; Trees.SG terms block bulk use).
  Critic: state/twin/QA_stage1.md (15 gaps → stage-2 briefs). Headless test harness: pipeline/twin/dev/smoke.mjs.
- 2026-12-24 02:20 stage 2 launched (workflow wf_f01cd0dc-70f): E1b Geofabrik whole-island rebuild + terrain (AWS Terrarium z13) + SG clipping ·
  E2 official ETL (rail lines/stations with depths, LTA signs/aspects/lamp posts, POIs, parks, heritage trees, named water) · P1 rail/pois/nature modules ·
  L1 live_feed.py (started with nohup; pipeline/twin/LIVE.md) + live/flights modules · S1 roads + simulated vehicles/trains · U1 underground/utilities/
  signs/aero_ports · V1b core fixes + coverage board + hash deep links · then Q/F rounds (state/twin/QA_stage2_round*.md).

### 2026-12-24 08:15 — performance pass (owner: "it takes a lot of time to load or change any view")
- Measured with a forced `scene.render()` (CPU ms per frame): island view 57–72 ms → **7 ms** after the LOD gate; district (6 km over the CBD) 184 ms and street (MBS SkyPark) 327 ms, of which roads alone 146 / 270 ms — Cesium's PolylineCollection emitted ~1 draw command per way (12,178 commands) because consecutive polylines had different materials.
- Done (main session): `main.js` + `config.js` camera bands street/district/island (`cfg.lod`), gated modules (utilities*, aero_ports, nature, roads, underground drawn below 12 km; signs below 2.5 km) with "zoom in below N km" row notes, lazy init queue (one module at a time), per-band tick throttling, `buildings.js` island filter (named · ≥ islandMinH m · ≥ islandMinExt m footprints; 127k → 34k drawn), quality default medium, every quality streams the whole island; `roads.js` adds polylines grouped by material; `pipeline/serve.py` HTTP/1.1 keep-alive + accept backlog 128 (bursts of tile requests were reset).
- Running: workflow sg-twin-perf-lanes (run wf_bab3665d-b8d): lanes trains · pois · utilities (water) · aero_ports · nature · live, each followed by an adversarial review and a fix pass. Those six files stay uncommitted until the run ends.
- Next: re-measure all three bands (target ≤ 16 ms/frame), bump `cfg.version` → 3 (index.html + every `?v=2` import), QA round with read-only critics, commit the lane files, owner report with screenshots.
- Lesson: 23 orphan headless Chromes left by stage-2 lanes running `dev/smoke.mjs` (software WebGL) drove the Mac's load to 270–400 — never run smoke.mjs inside parallel lanes; one run at a time, killed afterwards. The first fixer agent (Opus) died on the 5-hour limit before editing anything.
