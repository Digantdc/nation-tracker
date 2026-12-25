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

### 2026-12-24 13:20 — perf lanes done · Underground becomes an x-ray · underground rebuild running
- Perf lanes (workflow wf_bab3665d-b8d: trains, pois, utilities, aero_ports, nature, live; each adversarially reviewed, trains' box-tier index bug fixed) are in. Measured in the main session with every layer on (forced render CPU ms): island 6.4 · district CBD 6 km 7.2 · street MBS 900 m 11.5 (was 57–72 · 184 · 327). Backlog of minor review findings: state/twin/PERF_REVIEW_2026-12-24.md.
- Owner report 12-24: "when I clicked Underground I was not able to load it". Cause: at the island view the underground modules were LOD-gated (nothing drawn), the globe stayed opaque, and the roads auto-toggle drew ~12k commands. Fix: Underground mode is now an x-ray — globe frontFaceAlpha by band (cfg.underground.xray 0.4/0.3/0.22), buildings ghosted via buildings.setXray (alpha 0.16, landmark LOD above 2.5 km), fly-in to cfg.underground.overview (city centre 5.2 km) when entered from the island band; underground + underground_rail un-gated; roads gated to street. Measured 22 ms at the overview.
- cfg.version bumped 2 → 3 and every static `?v=` import normalised to 3 (they were mixed v=1/v=2: util.js and config.js were loaded twice as separate module instances). underground.js / underground_tools.js keep their literals until the underground workflow finishes — normalise them then.
- RUNNING: underground 3D rebuild workflow wf_e701ae26-8ec (lanes UG-research ✓ 08:38 → UG-data v1 (pipeline/twin/underground_compile.py → data/twin/underground/{structures,crossings,profiles,index}.json) → UG-view (underground.js rewrite) ∥ UG-tools (underground_tools.js: crossings, probe, depth profiles, section, rankings) ∥ UG-data v2 (merge research) → critic → fixers → verifier). Paused 11:50–13:00 by the usage limit. Main session must then: normalise `?v=` in the two underground files, run the critic's browser_checks, commit by path, launch the QA workflow (scratchpad sg-twin-qa-wf.js), report.
- Not wired yet: the "Twin 3D" link in web/index.html / web/app.js (peer consolidation session owns them).
- 13:25 roads: the layer no longer switches itself on in Underground mode (underground.js draws road tunnels as structures; the surface network cost 120 ms/frame at street with 9 tiles, 29k ways); roads.js now skips tiles absent from roads/index.json (sea cells gave 404s). RUNNING: roads rewrite workflow wf_7fb12266-b25 (PolylineCollections → static PolylineColorAppearance Primitives, target ≤ 15 ms extra at street; adversarial review + fix). After it: re-measure Roads on at MBS street, commit roads.js by path.
- 18:40 underground build phase done (research → compiler → view + tools → data v2; critic: no blockers, 5 majors in the compiler/docs being fixed). Browser checks in the pane: structures.json 3,762 (3,629 drawn), 998 crossings, cards/search/profile/section/probe/rankings all work, no JS errors, ≈ 8 ms per frame at the 5.2 km overview. Main session added the x-ray focus (cfg.underground.hideLayers: pois, live, vehicles, areas, nature, signs, aero_ports, flights, utilities are hidden while the mode is on and restored on leaving) — the first overview frame was unreadable through POI chips and area labels. Findings for the QA fixers: state/twin/BROWSER_FINDINGS_2026-12-24.md. Roads rewrite wf_7fb12266-b25 landed (27 static primitives at street; review ok, 4 minors in PERF_REVIEW backlog territory); roads off by default, no auto-toggle.
- 19:55 underground workflow wf_e701ae26-8ec DONE (9 agents; paused twice by usage limits, 11:50–13:00 and ~17:00–18:00): critic 13 findings → 5 majors fixed (tube clearances at crossings, future boxes meet their tunnels, nominal figures demoted from "published", relation conflicts, sources register) → verifier left 1 major (TEL Tanjong Rhu–Katong Park cover depth used as a track control) + 5 minors open → listed in state/twin/UNDERGROUND_CRITIC_2026-12-24.md. Browser re-check 19:50 passed (F1 DTL 6.8–7.4 m over NEL at Fort Canning; F2 CRL tube −30→−51.5 reaches the KAP box; NSC now line default; 4.7 ms steady at Raffles Place). COMMITTED f558557 + pushed (all `?v=` tags now 3). RUNNING: QA workflow wf_6fa78099-876 (6 read-only critics → one fixer per file group incl. the six perf modules + roads with the PERF_REVIEW backlog and BROWSER_FINDINGS → verifier writes state/twin/QA_stage2_round1.md). After it: browser pass on its browser_checks, commit by path, report. Owner has NOT been asked to publish; localhost only.
- 2026-12-25 04:06 QA round RESTARTED (owner held it 12-24 20:10 "start after 4 a.m."; the first run was stopped before any critic finished, so all six critics run afresh). Script copy outside the scratchpad: ~/.claude/projects/-Users-digant-Trading-View/<session>/workflows/scripts/sg-twin-qa-wf.js. After it: browser pass on its browser_checks, commit by path, report. Still localhost-only; no publish asked.
- 2026-12-25 04:30 PAUSED AGAIN at the owner's request (relayed by the restarter session: all development waits until the Gujarat tender research is done). Stopped my QA workflow weoijail5 (run wf_6fa78099-876); progress at the stop: started: ['critic:boot_contract', 'critic:honesty', 'critic:data_integrity', 'critic:journeys', 'critic:hygiene', 'critic:perf_review', 'critic:data_integrity', 'critic:journeys', 'critic:perf_review', 'critic:boot_contract', 'critic:honesty', 'critic:hygiene', 'fix:mod:trains', 'fix:mod:pois', 'fix. Nothing else of mine runs in the background (the live feed daemon pipeline/twin/live_feed.py is not mine and stays up). Resume recipe: Workflow({scriptPath: "/private/tmp/claude-501/s/294537703864/scratchpad/sg-twin-qa-wf.js" (copy in ~/.claude/projects/-Users-digant-Trading-View/<session>/workflows/scripts/), resumeFromRunId: "wf_6fa78099-876"}) → browser pass on its browser_checks → commit by path → report. Uncommitted: only this state file. No publish asked; localhost only.
  CORRECTION 04:31: the QA run had gone further than first noted — all six critics finished (4+11+14+10+14+18 = 71 findings) and 8 fixers had started (mod:trains, pois, utilities, aero_ports, nature, live, roads, core); 6 fixer results are in the journal, 2 were interrupted mid-edit by the stop. Working tree therefore holds fixer edits (uncommitted, NOT discarded): state/SG_TWIN_STATE.md web/twin/js/aero_ports.js web/twin/js/buildings.js web/twin/js/config.js web/twin/js/live.js web/twin/js/nature.js web/twin/js/pois.js web/twin/js/rail.js web/twin/js/roads.js web/twin/js/trains.js web/twin/js/utilities.js . Syntax check at the stop: ok:aero_ports.js ok:buildings.js ok:config.js ok:live.js ok:nature.js ok:pois.js ok:rail.js ok:roads.js ok:trains.js ok:utilities.js . Fixer reports: FIXER done: files ['pois.js'] fixed 6 skipped 3 FIXER done: files ['trains.js'] fixed 2 skipped 1 FIXER done: files ['nature.js'] fixed 6 skipped 5 FIXER done: files ['aero_ports.js'] fixed 6 skipped 4 FIXER done: files ['live.js'] fixed 5 skipped 3 FIXER done: files ['utilities.js'] fixed 13 skipped 5 . On resume: re-read each modified file against its fixer report (journal.jsonl of wf_6fa78099-876), finish the two interrupted fixers' findings, run the verifier (resume replays finished agents from cache), browser pass, commit by path.
- 2026-12-25 13:55 go-ahead relayed from the owner → QA workflow RESUMED (same run wf_6fa78099-876: six critics + six finished fixers replay from cache; roads + core fixers and the verifier run now). Live feed daemon confirmed up (pid 46816, status.json 13:51). Pre-resume copies of the 10 edited modules kept in the session scratchpad for diffing.
- 2026-12-25 13:59 live feed: the daemon (pid 46816, up since 12-24 02:32) was stopped by an external SIGTERM at 13:51:26 (log: "signal 15 → stopping"; not from this session). Restarted with `pipeline/twin/live_feed.sh start` → pid 3184; status 13:59: cameras/flights/forecast/psi/taxis ok, lta "needs key" (expected), weather HTTP 429 (two instances polled within a minute; retries in 30 s — re-check). QA workflow wmz02ydpn (run wf_6fa78099-876) still running.
