# Singapore 3D twin — OSM lane (E1): extract → NDJSON → terrain → CONTRACT §3 tiles

Builds every OpenStreetMap-derived layer of the twin (`docs/twin/CONTRACT.md`): buildings with HDB/URA joins and ground
heights, roads + drivable graph + signals/crossings/junction signage, non-official railways, road and pedestrian tunnels,
power / water / pipelines, OSM trees + vegetation, airports, ports, coastline and an OSM fallback POI set — plus the
terrain grid every layer stands on. Official layers (parks, NParks trees, official MRT lines/stations, data.gov.sg POIs)
are lane E2's; live feeds are lane L1's.

## Run
```
./pipeline/twin/build_twin.sh                  # download if the extract is >7 days old → etl_osm.py → build_terrain.py → build_tiles.py (+ validation)
./pipeline/twin/build_twin.sh --build-only     # skip the download
./pipeline/twin/build_twin.sh --force          # re-download and rebuild everything
./pipeline/twin/build_twin.sh --source bbbike  # fallback extract (BBBike Singapore polygon — no Pulau Tekong, nothing south of lat 1.2385)
./pipeline/twin/build_twin.sh --terrain        # rebuild the v2 terrain beside the served grid (dev/terrain_rebuild_v2.sh; installed only when no grid is served)
./pipeline/twin/build_twin.sh --terrain-legacy # old AWS-tile build; overwrites the served grid (warning printed)
```
Real runs go detached: `nohup ./pipeline/twin/build_twin.sh > /dev/null 2>&1 &`, then poll `logs/twin_build_<stamp>.log`
and `data/twin/raw/_checkpoint.json` (`{download|etl|terrain|tiles: {ok, at, seconds, md5}}`). Steps whose input extract (md5)
is unchanged are skipped, so re-running is cheap and idempotent. Wall clock on an M-series Mac (2026-12-24 run): Geofabrik
download ≈2 min (255 MB), ETL ≈15.5 min (30.5 M nodes streamed, peak RSS ≈0.7 GB), terrain ≈2 min (140 PNG tiles), tiles
≈3.5 min (peak RSS ≈1.5 GB, `MallocLargeCache=0`). Requirements: Python 3.13, `osmium` (pyosmium 4.4), `shapely` 2.x, `numpy`,
`pillow`; `certifi` is used for HTTPS when present (the python.org build ships no root certificates; `curl` is the fallback).

Individual steps: `python3 pipeline/twin/etl_osm.py [--source geofabrik|bbbike] [--pbf …] [--bbox w,s,e,n|none] [--out …]
[--supplement extra.osm …]`, `python3 pipeline/twin/build_terrain.py [--zoom 13] [--force]`,
`python3 pipeline/twin/build_tiles.py [--only bld,roads,rail,utilities,nature,aero,ports,pois] [--no-validate] [--no-clip]`.

**Terrain since 2026-12-27:** the served grid is the bare-earth estimate v2 on Copernicus GLO-30, built in two steps (fetch with the venv, then
`build_terrain.py --surface-npy …`). `bash pipeline/twin/dev/terrain_rebuild_v2.sh` holds the exact flags and checks the md5. The AWS-tile notes
below describe the older grid; `build_twin.sh --terrain` now runs the v2 recipe beside the served grid (installing it only when no grid
is served) and `--terrain-legacy` builds the old one, overwriting the served files. The page now credits
Copernicus instead of Mapzen / USGS (notice, licence, rollback: `docs/twin/TERRAIN_SOURCES.md` section 8).

Every output file is written atomically (`<name>.tmp` → rename) and stale tiles are deleted only after the new `index.json`
is in place, so the page (and the other lanes) never read a half-written tile during a rebuild.

## Sources and licences (read before use — quotes verbatim)
| Source | Used for | Terms (quote) | Verdict |
|---|---|---|---|
| Geofabrik extract — https://download.geofabrik.de/asia/malaysia-singapore-brunei-latest.osm.pbf (255,429,847 B, header `osmosis_replication_timestamp` 2026-12-22T21:21:12Z, daily) | the whole lane (default source) | https://download.geofabrik.de/asia/malaysia-singapore-brunei.html : "Data processed by Geofabrik GmbH and created by OpenStreetMap Contributors \| License: ODbL 1.0" (recorded by lane R1 in docs/twin/SOURCES_TWIN.md row 7b) | USE. Streamed once with a bbox filter 103.55–104.12 E / 1.10–1.50 N; one download per week at most. |
| OpenStreetMap — https://www.openstreetmap.org/copyright | licence of the data itself | "OpenStreetMap is open data, licensed under the Open Data Commons Open Database License (ODbL) by the OpenStreetMap Foundation (OSMF). … You are free to copy, distribute, transmit and adapt our data, as long as you credit OpenStreetMap and its contributors. If you alter or build upon our data, you may distribute the result only under the same license." | USE with attribution "© OpenStreetMap contributors (ODbL)" on the page (CONTRACT §5) and share-alike for derived data files. |
| BBBike Singapore extract — https://download.bbbike.org/osm/bbbike/Singapore/ (`Singapore.osm.pbf`, 37 MB) | `--source bbbike` fallback only | https://download.bbbike.org/osm/ : "All data from OpenStreetMap is licensed under the Open Database License (ODbL). Extracts on this page are created and updated by BBBike.org. The database is updated daily at 0:00 UTC." | FALLBACK. Its polygon stops at lat 1.2385 and cuts Pulau Tekong (stage-1 QA gap 1). |
| AWS Terrain Tiles (Mapzen Terrarium PNG, SRTM/GMTED-derived here) — https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png | `terrain/heights.bin` + building ground `z` | Registry https://registry.opendata.aws/terrain-tiles/ : "License https://github.com/tilezen/joerd/blob/master/docs/attribution.md". That page: "Attribution is required for many terrain tile data providers … ***Required attribution:*** … United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy of the U.S. Geological Survey." and, when using the hosted service, "Mapzen". (Lane R1 recorded the same in SOURCES_TWIN row 8b, verdict FALLBACK server-side; keyless, no CORS, 140 tiles ≈7 MB fetched once and cached.) | USE server-side (fetched by `build_terrain.py`, never by the browser); attribution string written into `terrain/terrain.json` for the page's strip. |
| Overpass API public instances — https://wiki.openstreetmap.org/wiki/Overpass_API | considered as an island supplement | overpass-api.de usage policy: "This server is for use by the OSM community only. You may use it for one-off manual queries and for running regular scripts to help with QA of …" | NOT USED (not needed since the Geofabrik switch; a scripted data pull is outside the stated use). |
| HDB blocks, URA planning areas / subzones, Master Plan land use (`data/geo/*.geojson`, data.gov.sg, Singapore Open Data Licence) | joins + the Singapore clip mask | already licensed for the Nation Tracker | USE (attribution "data.gov.sg" is on the page). |

Attribution the page must show: **© OpenStreetMap contributors (ODbL)** · data.gov.sg (Singapore Open Data Licence) ·
**Terrain: Mapzen / AWS Terrain Tiles — United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy
of the U.S. Geological Survey.** `data/twin/` is gitignored (regenerated by this script); only code and docs are committed.

## Pipeline
1. `etl_osm.py` — pyosmium `SimpleHandler` with `locations=True` (`sparse_mem_array` index: 30.5 M nodes ≈ 0.5 GB) and an
   `area()` callback, so closed ways and multipolygon relations arrive as polygons with holes. Untagged nodes are never
   materialised. A bbox filter (default = the twin grid 103.55–104.12 E / 1.10–1.50 N) drops every tagged node, way and area
   whose geometry lies entirely outside it while streaming; objects touching the box are kept whole (submarine cables to
   India/Japan survive here and are clipped in step 3). 2026-12-24 run: 4.12 M ways → 1.76 M dropped, 2.01 M areas → 1.74 M
   dropped, 415 k tagged nodes dropped; 924 s. One record per line in `data/twin/raw/osm/<layer>.ndjson`
   (`{"id":"w…|n…|r…","g":<GeoJSON>,"t":{tags},"nodes":[…] (roads)}`) for buildings, roads, road_nodes, rail, rail_nodes, power,
   water, pipelines, trees, woods, aero, ports, coastline, pois; `_meta.json` records the source, counts, the filter box, the
   data extent and the extract timestamp.
2. `build_terrain.py` — fetches the z13 Terrarium tiles covering the box (x 6452–6465, y 4061–4070 = 140 tiles, ≈19 m/px),
   decodes `h = R·256 + G + B/256 − 32768`, re-samples the Web-Mercator rows to an equirectangular grid (rows linear in
   latitude, so consumers map lon/lat → pixel linearly), clamps heights < 0.5 m to 0 (sea) and writes `terrain/heights.bin`
   (uint16 LE, 3584×2560, `h = v·0.05 − 50`) + `terrain/terrain.json` (bbox, size, scale/offset, source, attribution, checks).
   It is a SURFACE model: forest canopy and tall-building clusters read 10–30 m high (Bukit Timah summit, surveyed 163.6 m,
   reads 178.9 m); reclaimed land near sea level reads 0. Raw tiles are cached under `data/twin/raw/terrain/`.
3. `build_tiles.py` — joins, clips and tiles (grid: origin 103.55/1.10, cell 0.02°, tx 0..27, ty 0..19, coordinates as
   integer micro-degree offsets from the tile origin; a feature is written to every tile its bbox touches):
   * Singapore clip: `SGMask` = union of the 55 URA planning areas buffered 1 km (covers Tekong, Ubin, Jurong Island and the
     southern islands), rasterised at ~55 m. Roads (tiles, graph, tunnels, pedestrian links, junctions), road nodes (signals,
     crossings, exits, bus stops), trees, woods, utilities, rail/other and OSM POIs keep only features with a vertex inside it
     (features touching Singapore stay whole, so the Causeway and Second Link roads keep a few nodes in Johor). Buildings
     outside every planning area are kept and flagged `x`:1 (the viewer hides them); building polygons crossing the grid edge
     are dropped. Ports and aero are NOT clipped (anchorages and fairways in the strait belong to the port layer).
   * buildings: HDB footprint overlap join (shapely STRtree; a block counts as covered at ≥35 % of its area or ≥50 % of the
     OSM polygon), 185 official footprints without an OSM polygon are added as `hdb<entity_id>`; planning area + subzone +
     land-use class by centroid; height = OSM `height` → `building:levels`×3.3+1 → HDB storeys×2.9+1 → class default
     (`he`=1 when estimated); ground `z` = bilinear sample of the terrain grid at the centroid (clamped ≥ 0); multipolygon
     buildings become parts `r123_0`, `r123_1`… and `names.json` points at the first part.
   * roads: tiles for every highway class; drivable graph (dense node ids, per-segment edges, shape nodes with ≤1 m deviation
     dropped, class order fixed in `graph.json.classes`); weakly-connected components via union-find — components with fewer
     than 20 nodes are dropped and every node carries `component` (0 = largest); signals, crossings, expressway exits, OSM bus
     stops; junction signage = nodes shared by ≥2 distinct named roads of class ≤ tertiary, clustered within 80 m.
   * rail: OSM railway ways matched to the official MP2025 geometry (≥50 % of vertices within 60 m → official); the rest
     (depot/yard tracks, Sentosa Express, lines under construction, the former KTM corridor) go to `rail/other.json`;
     everything with depth/layer hints and station/entrance nodes to `rail/osm_rail.json` for lane E2.
   * underground: road tunnels (class ≤ tertiary or *_link, tunnel=yes|building_passage) merged by name/ref with depth from
     `layer` (-1→-12, -2→-22, -3→-32 m; none → -12 "default"); pedestrian links (footways with tunnel / negative level /
     underground location; depth default -6 m).
   * utilities: power (lines, cables, substations, plants with output, generators, towers), water (reservoirs, canals, drains,
     rivers, service reservoirs, waterworks, NEWater / desalination / water reclamation plants, pumping stations; oil and
     chemical storage tanks are excluded), pipelines (+ seamark submarine pipelines).
   * nature: OSM `natural=tree` tiles (coverage "osm"; NParks trees from lane E2 replace them), vegetation polygons,
     `nature/coastline.json` (OSM natural=coastline).
   * aero: every aeroway feature + an `airports` list with ICAO/IATA and role; ports: piers, cranes, berths, anchorages,
     navaids, ferry terminals and routes, shipyards, marinas, named industrial land within 400 m of the coastline.
   * `osm_pois.json` in CONTRACT §3.7 shape (src "OpenStreetMap"; unnamed items only for police/fire/hospital/checkpoint/
     military/embassy; border-control lanes collapsed to one point per checkpoint).
   * validation: every file re-parsed with NaN rejected, every coordinate checked against the grid box; results in
     `data/twin/manifest.json` (`validation`), plus counts, bytes per folder, the clip's per-layer drop counts, the real
     `extract_bbox` (features actually written) and `singapore_bbox`.

## Known gaps
* The grid box still holds the Johor Bahru waterfront and Batam's north shore: 61,285 buildings there carry `x`:1; roads,
  POIs, trees, utilities and rail there are dropped (manifest `clip.dropped`), except features that touch the 1 km buffer
  (JB roads near the Causeway form one 553-node graph component of their own).
* Heights: only ≈1.6 % of buildings carry an OSM `height`; everything else is estimated (`he`=1, "est." on the card).
* Terrain is SRTM-derived surface data at ≈19 m/px (see step 2) — fine for ground `z`, not a bare-earth DEM.
* Building classes come from OSM tags + land use; `condo` = non-HDB residential with ≥4 levels / ≥13 m / a name.
* `trees/index.json` coverage is "osm" (5.3 k trees) until the NParks decision (lane E2); species index 0 = unknown.

## Output inventory
<!-- inventory:start -->
| File(s) | Content | Size |
|---|---|---|
| `bld/{tx}_{ty}.json ×301 + index/names/stats` | 187,982 buildings (126,697 in SG planning areas, 61,285 flagged x:1; named 21,577; OSM height tag 2,937; HDB joined 13,108 + 185 HDB-only footprints; 253 grid-edge polygons dropped; ground z 0–179.3 m in SG) | 54.1 MB |
| `roads/{tx}_{ty}.json ×236 + graph/signals/crossings/junctions/exits/bus_stops_osm/construction` | 255,025 ways (38,857 outside Singapore dropped); graph 199,263 nodes / 221,697 edges, 45 components, largest 97.4 % (15.9 MB); signals 5,163; crossings 34,431; junctions 1,752; exits 257; bus stops 5,685; construction ways 3,688 | 66.1 MB |
| `rail/other.json, rail/osm_rail.json` | 1,465 non-official lines + 356 points; all OSM rail ways 2,092 + nodes 1,565 | 3.6 MB |
| `underground/road_tunnels.json, pedestrian.json` | 99 road tunnels (from 306 ways; 60 named/ref); 1,231 pedestrian links | 0.6 MB |
| `utilities/power.json, water.json, pipelines.json` | power 1,360; water 5,583; pipelines 173 | 3.3 MB |
| `nature/trees/{tx}_{ty}.json ×95, nature/woods.json, nature/coastline.json` | trees 5,261 (coverage osm); vegetation polygons 5,201; coastline ways 376 | 4.3 MB |
| `aero/aero.json` | 2,356 features, 9 airports (incl. Pulau Sudong) | 0.8 MB |
| `ports/ports.json` | 1,947 features | 0.9 MB |
| `osm_pois.json` | 7,743 POIs (886 outside Singapore dropped) | 1.9 MB |
| `terrain/heights.bin + terrain.json` | 3584×2560 uint16 grid, 0–195.8 m (max in Johor), 140 z13 tiles | 18.4 MB |

Built 2026-12-24 from `data/twin/raw/msb.osm.pbf` (Geofabrik malaysia-singapore-brunei, OSM data timestamp 2026-12-22T21:21:12Z),
bbox-filtered while parsing. Validation: 656 files, 788,876 features re-parsed, 0 coordinates outside the grid, 0 errors.
Clip (planning areas + 1 km) dropped per layer: road nodes 2,423 · rail/other 77 · power 732 · water 1,524 · pipelines 16 · trees 313 · woods 946 (plus 38,857 road ways and 886 POIs).
Whole-island check: 425 buildings in the North-Eastern Islands planning area (Pulau Tekong + Ubin; 0 before), 520 buildings
south of lat 1.235 (St John's, Lazarus, Kusu, Semakau, Bukom; 0 before), 1,521 in the Western Islands PA, 1,220 in the
Southern Islands PA. Before → after the source switch (BBBike 12-19 → Geofabrik 12-22 + clip): buildings 159,723 → 187,982
(SG 125,782 → 126,697; named 21,505 → 21,577), road ways 272,691 → 255,025, graph 245,747 nodes / 274,017 edges / 732
components / largest 82.5 % → 199,263 / 221,697 / 45 / 97.4 %, trees 5,528 → 5,261 (JB trees out), road tunnels 179 → 99
(JB/Batam unnamed passages out), terrain none → 0–179 m.
Total under data/twin/ (E1 outputs incl. terrain): ≈154 MB; raw inputs data/twin/raw/: 468 MB (msb 244 MB, NDJSON 183 MB, BBBike pbf 37 MB, terrain cache 3.5 MB).
<!-- inventory:end -->
