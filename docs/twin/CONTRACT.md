# Singapore 3D Twin — data + module contract (v1, 2026-12-23)

Every lane builds against THIS file. Change it only in the main session; lanes that need a new field
ADD it (never rename or remove) and note the addition at the bottom under "Additions".

## 1. Where things live
```
pipeline/twin/            python: etl_osm.py, etl_official.py, build_tiles.py, build_terrain.py, live_feed.py, build_twin.sh
data/twin/                (gitignored) raw/  bld/  roads/  rail/  underground/  utilities/  nature/  pois/  aero/  ports/  live/  terrain/
web/twin/index.html       the page  (served at http://localhost:8800/twin/ ; later https://markets.digantdc.com/nation/twin/)
web/twin/twin.css
web/twin/js/main.js       viewer core (TWIN namespace, layer panel, picking, camera modes, search, time)
web/twin/js/config.js     module list + constants (grid origin, tile size, paths)
web/twin/js/<module>.js   one file per layer module (see §4) — a lane owns its files only
web/twin/data -> ../../data/twin   (symlink, exists)   so the page fetches  data/<...>.json
web/geo/*.geojson         official layers already built by the nation tracker — fetch as ../geo/<file>.geojson
```
Libraries: CesiumJS from the official CDN (no ion token; `Cesium.Ion.defaultAccessToken` left unset, no Cesium World
Terrain, no Bing imagery — base imagery = OneMap raster tiles like web/map.js). Flat ellipsoid terrain unless
`data/twin/terrain/heights.png` exists (then `CustomHeightmapTerrainProvider`, see §3.10).

## 2. Grid
Origin lon0 = 103.55, lat0 = 1.10, cell = 0.02° (≈2.2 km). `tx = floor((lon-103.55)/0.02)`, `ty = floor((lat-1.10)/0.02)`.
Singapore incl. Tekong/Ubin/Jurong Island/southern islands fits tx 0..27, ty 0..19. Tile file name `{tx}_{ty}.json`.
Coordinates inside a tile: `[dx, dy, dx, dy, ...]` integers, `lon = o[0] + dx*1e-6`, `lat = o[1] + dy*1e-6`, `o` = tile
origin (lon0+tx*0.02, lat0+ty*0.02). A feature crossing tiles is written into EVERY tile its bbox touches (viewer
de-duplicates by `i`). Every tiled folder has `index.json`: `{"v":1,"cell":0.02,"o":[103.55,1.10],"tiles":{"tx_ty":{"n":count,"bytes":n}}}`.

## 3. Data files (all JSON, UTF-8, no NaN; null = unknown; metres everywhere; heights above ground)

### 3.1 Buildings  `bld/{tx}_{ty}.json`
```
{"v":1,"tx":12,"ty":9,"o":[103.79,1.28],"src":"osm 2026-12-xx","b":[
 {"i":"w123456","n":"Marina Bay Sands Tower 1","h":194.0,"he":0,"l":57,"mh":0,"t":"hotel","c":"hotel",
  "z":3.2,"a":"10 Bayfront Avenue, 018956","y":2010,"w":"Q211158","wp":"Marina Bay Sands",
  "pa":"DOWNTOWN CORE","sz":"BAYFRONT SUBZONE","lu":"COMMERCIAL",
  "hdb":{"blk":"277","street":"Toh Guan Rd","storeys":21,"units":111,"year":1997,"town":"JURONG EAST","postal":"600277"},
  "p":[[dx,dy,...outer ring...],[dx,dy,...hole...]] }]}
```
i = `w<osm way id>` | `r<relation id>` | `hdb<entity_id>` (official HDB footprint when OSM has no polygon there).
h = height m: OSM `height` → else `building:levels`×3.3 (+1 for roof) → else class default (hdb: storeys×2.9; house 7;
industrial 10; other 10); `he`=1 when estimated. c ∈ {hdb, residential, house, condo, commercial, office, retail, hotel,
industrial, warehouse, civic, education, health, religious, transport, military, utility, parking, other}.
z = ground elevation m (0 if no terrain). y = year built (OSM start_date / HDB year) or null. w = wikidata Q-id, wp =
wikipedia title (en) when tagged. hdb present only for HDB blocks (join by postal/blk+street or footprint overlap).
`bld/names.json` = search index: `[["Marina Bay Sands",103.8607,1.2834,"12_9","w123456","hotel"], ...]` (every named
building, ≤60k rows). `bld/stats.json` = counts by class, height histogram, named share, estimated-height share.

### 3.2 Roads  `roads/{tx}_{ty}.json`
```
{"v":1,"o":[..],"r":[{"i":"w777","n":"Bayfront Avenue","ref":null,"c":"primary","l":3,"ms":50,"ow":1,"tn":0,"br":0,"ly":0,
  "dest":null,"p":[dx,dy,...]}]}
```
c ∈ OSM highway values (motorway, motorway_link, trunk, trunk_link, primary, primary_link, secondary, secondary_link,
tertiary, tertiary_link, residential, unclassified, living_street, service, pedestrian, footway, cycleway, path, steps,
busway). ref = PIE/AYE/… ; dest = OSM `destination` (and `destination:ref`) text for *_link ways (exit signs); ms = maxspeed km/h
(null → viewer default by class: motorway 90, trunk 70, primary 60, others 50, residential 40, service 20).
`roads/graph.json` — drivable graph for the vehicle sim: `{"v":1,"nodes":[lon,lat,lon,lat,...] (Float, index = node id),
"edges":[[a,b,classIdx,oneway,lenM,lanes,maxspeed,wayId],...],"classes":["motorway",...],"signals":[nodeIdx,...],
"names":{"wayId":"name"}}`. Drivable = motorway…service except footway/path/cycleway/steps/pedestrian. Keep OSM
node ids only internally; graph node ids are dense 0..N.
`roads/signals.json` = `[[lon,lat,"nodeid"],...]` (highway=traffic_signals) · `roads/crossings.json` likewise (highway=crossing).
`roads/junctions.json` = named crossroads for signage: `[{"lon":..,"lat":..,"names":["Orchard Road","Scotts Road"]}]` (nodes
shared by ≥2 distinct named roads of class ≤ tertiary).

### 3.3 Rail  `rail/lines.json`, `rail/stations.json`, `rail/future.json`, `rail/other.json`
lines.json features (GeoJSON FeatureCollection, WGS84): properties `{line_code, line_name, colour, ground_level
("ABOVEGROUND"|"UNDERGROUND"), depth_m (negative, e.g. -18; 0 above ground), elev_m (viaduct height, 0 if at grade),
source}`. Built from ../geo/mrt_lines.geojson (official MP2025 geometry, has ground_level) + OSM `layer`/`tunnel` for
depth hints + research table `underground/known.json` for station depths. stations.json: `{name, codes[], lines[],
ground_level, depth_m, lon, lat, polygon?, opened (year|null), exits:[[lon,lat,label]]}`. future.json from
../geo/mrt_future.geojson. other.json = Sentosa Express, Changi Skytrain, Bukit Panjang/Sengkang/Punggol LRT if missing.

### 3.4 Underground  `underground/road_tunnels.json` (GeoJSON lines: name, ref, depth_m, length_m, opened, source),
`underground/known.json` (hand-researched, each item `{id, kind: "utility_tunnel"|"cable_tunnel"|"sewer_tunnel"|"cavern"|
"water_pipeline"|"gas_pipeline"|"pedestrian_link"|"services_tunnel", name, operator, depth_m, diameter_m, length_km, opened,
status, approx: true|false, coords:[[lon,lat],...], notes, sources:[url]}`), `underground/pedestrian.json` (OSM footways
tunnel=yes / indoor underground links, GeoJSON), `underground/stations_depth.json` (`{"Bencoolen":-43, ...}` with sources).
Depth defaults when unknown: MRT tunnel −20, LRT n/a, road tunnel −12, cable tunnel −60, DTSS −35, pedestrian −6. Every
approximate alignment carries `approx: true` and the viewer says so on its card.

### 3.5 Utilities  `utilities/power.json` (GeoJSON: power=line/cable/minor_line lines with voltage; plant/substation
polygons/points with name, operator, output), `utilities/water.json` (reservoirs polygons: name, type, capacity if known;
canals/drains lines; waterworks/NEWater plants/desalination plants points), `utilities/pipelines.json` (OSM man_made=pipeline
+ research items: substance, operator, location above/underground), `utilities/gas.json` if separate.

### 3.6 Nature  `nature/parks.json` (GeoJSON polygons: name, type park|nature_reserve|park_connector|garden, agency, area_ha,
source), `nature/trees/{tx}_{ty}.json` = `{"o":[..],"t":[[dx,dy,speciesIdx,heightM|null,girthM|null],...],"species":[...]}`
with `nature/trees/index.json` + `"coverage":"nparks"|"osm"` field saying which source. `nature/waterbodies.json` optional.

### 3.7 Places  `pois/pois.json` = `[{"id":"spf_12","n":"Bukit Merah West NPC","cat":"police","sub":"Neighbourhood Police
Centre","lon":..,"lat":..,"a":"address","src":"SPF via data.gov.sg","bld":"w123"|null,"props":{...}}]`
cat ∈ {police, fire, hospital, polyclinic, school, university, government, embassy, court, worship, hawker, library,
community_club, sports, mall, hotel, museum, monument, attraction, checkpoint, military}. `pois/categories.json` = counts + icon + colour.

### 3.8 Airports + ports  `aero/aero.json` (GeoJSON: aeroway runway/taxiway/apron/terminal/tower/hangar/gate with ref,
name, surface, icao; airports list with ICAO/IATA, lon/lat, role), `ports/ports.json` (GeoJSON: terminals, berths, quays,
cranes, anchorages (seamark), ferry terminals, shipyards; operator PSA/Jurong Port/…).

### 3.9 Live  `live/*.json` written by pipeline/twin/live_feed.py, read by the page every 10–60 s (same origin)
```
live/status.json  {"t":"2026-12-23T13:00:00+08:00","sources":{"taxis":{"ok":true,"t":"...","n":2731,"err":null,"every_s":30},...}}
live/taxis.json   {"t":"...","n":2731,"pts":[[lon,lat],...]}                             data.gov.sg keyless
live/cameras.json {"t":"...","cams":[{"id":"1701","lon":..,"lat":..,"img":"https://...","ts":"..."}]}   data.gov.sg keyless
live/flights.json {"t":"...","ac":[{"hex":"76cdb2","call":"SIA321","lon":..,"lat":..,"alt_m":1200,"gs_ms":120,"trk":205,
                   "vr_ms":-5,"type":"A359","reg":"9V-SHA","from":"WSSS","to":"LFPG","ground":0,"seen_s":2}]}   keyless ADS-B aggregator
live/weather.json {"t":"...","rain":[{"id":"S107","name":"East Coast Parkway","lon":..,"lat":..,"mm":0.2}],"wind":[...],"temp":[...]}
live/lta.json     {"t":"...","speedbands":[{"id":"...","a":[lon,lat],"b":[lon,lat],"band":1..8,"road":"PIE"}],"incidents":[{"type":"Accident",
                   "lon":..,"lat":..,"msg":"..."}],"train_alerts":{...},"erp":[...]}       only when LTA_ACCOUNT_KEY in .env
```
Each live file has `t` (ISO with +08:00). The page shows a source as STALE when `now - t > 3×every_s`. When a live file is
missing/stale, the page may fall back to a direct browser fetch of the same keyless API if that API sends CORS headers
(record which do in docs/twin/SOURCES_TWIN.md).

### 3.10 Terrain (stretch) `terrain/heights.png` 16-bit grey PNG covering `terrain/terrain.json` `{"bbox":[w,s,e,n],"w":px,
"h":px,"scale":0.1,"offset":0,"source":"Copernicus GLO-30"}` (h_m = px*scale+offset). Buildings' `z` sampled from it.
**Served since 2026-12-27:** `heights.bin` (uint16 LE, scale 0.05, offset -50) with `model: "bare-earth estimate v2"`, made from Copernicus GLO-30.
New terrain.json fields: `licence`, `licence_notice` (liability sentence, must be shown with `attribution`), `source_id`, `source_years`, `source_files`,
`vertical_datum`, `variant` {name, base, steps, flags}, top-level `samples`. Gone: `tiles`, `zoom`, `registry`. Detail: TERRAIN_SOURCES.md section 8.

## 4. Client module contract (ES modules, one file per module, all under web/twin/js/)
`main.js` boots Cesium, then `for (const path of config.modules) import(path).then(m => TWIN.register(m.default)).catch(log)`.
A module file default-exports:
```js
export default {
  id: "buildings", label: "Buildings", group: "City",   // groups: City · Transport · Underground · Utilities · Nature · Places · Live · Sim
  defaultOn: true, legend: [["#8fa3bf","HDB"],...] /*optional*/, provenance: "OpenStreetMap + HDB (data.gov.sg)", live: false /*true = real-time feed*/, simulated: false /*true = synthetic motion*/,
  async init(T) {},            // T = window.TWIN (below). Create Cesium primitives/collections; respect defaultOn.
  setVisible(on) {},
  tick(dtSeconds, nowDate) {}, // optional, every frame (keep it cheap)
  onCamera(cam) {},            // optional, throttled (≤4/s): {lon,lat,height,heading,pitch,bbox:[w,s,e,n],tiles:["tx_ty",...]} tiles = grid cells in view within T.cfg.tileRadius
  pick(picked) {},             // picked = result of scene.pick; return a Card (below) if this module owns it, else undefined
  search(q) {},                // optional: return [{label, sub, lon, lat, height, id}] for the search box
  destroy() {}
};
```
`window.TWIN` (owned by main.js):
```
TWIN.viewer, TWIN.scene, TWIN.cfg (config.js), TWIN.state {mode, time, underground:boolean, quality}, TWIN.modules (Map id→module)
TWIN.register(mod)                       // adds to the layer panel under mod.group with provenance/live/simulated badges
TWIN.ui.card(card|null)                  // right-hand info card: {title, subtitle, badges:[{text, kind:"live"|"sim"|"approx"|"official"|"osm"}], rows:[[label, value],...], html, image, actions:[{label, run(){}}]}
TWIN.ui.toast(text, ms)
TWIN.camera.flyTo({lon,lat,height,heading,pitch,duration}) · TWIN.camera.lookAt(lon,lat,heightAboveGround,heading,pitch) · TWIN.camera.follow(getPositionFn|null, {offsetBack, offsetUp}) (drive/ride mode) · TWIN.camera.mode("orbit"|"walk"|"drive"|"fly"|"underground")
TWIN.data.url(path)                      // "data/" + path with cache-bust from status
TWIN.data.json(path)                     // fetch+parse with memo; rejects on 404
TWIN.data.tilesInView()                  // ["tx_ty",...] for the current camera (same as onCamera.tiles)
TWIN.geo.toCartesian(lon,lat,h) · TWIN.geo.tileOf(lon,lat) · TWIN.geo.decode(o, flatInts) → [lon,lat,...] floats
TWIN.on(evt, fn) / TWIN.emit(evt, payload)  // events: "camera", "mode", "time", "underground", "pick", "layer" ({id,on}), "live" ({source,data})
TWIN.palette()                           // CSS tokens (bg, panel, text, accent, line) read from the page (follows Nation Tracker theme)
```
Picking: main.js does `scene.pick(position)` on click and `scene.drillPick` on shift-click; it asks every visible module's
`pick(picked)` in registration order and shows the first Card. Hover shows a tooltip from `picked.id?.tip` when a module
sets `id = {module:"buildings", key:"w123", tip:"Marina Bay Sands"}` on its GeometryInstance/entity/primitive id.
Camera modes (main.js): orbit (default Cesium), walk (eye 1.7 m above ground, WASD/arrows + mouse-look, shift = run),
fly (free), drive (follows a vehicle supplied by the sim module via TWIN.camera.follow), underground (globe translucency
on, camera may go below 0, surface fades to 35 %). Viewpoints list lives in config.js (MBS SkyPark, Merlion, Changi tower,
Tuas Port, Jurong Island, Bukit Timah summit, Woodlands Causeway, Sentosa, Pulau Ubin, Marina Barrage, Punggol, Orchard).

## 5. Honesty rules (the page must obey; the verifier checks)
- Every layer shows its provenance + a badge: OFFICIAL (SG government), OSM, LIVE (real-time feed), SIM (synthetic motion),
  APPROX (hand-digitised alignment). Cards repeat it. Simulated vehicles/trains are never labelled as real vehicles.
- Estimated heights say "est." on the card; unknown fields are omitted, never invented.
- Attribution strip (bottom): OneMap © SLA · © OpenStreetMap contributors (ODbL) · data.gov.sg (Singapore Open Data Licence)
  · LTA DataMall · NEA · ADS-B source name · CesiumJS. Add any new source here when you add it.

## Additions
(append `- <date> <lane>: <field/file> — <why>`)
- 2026-12-23 E1: bld tiles — extra optional keys `an` (alt_name), `ne` (name:en when ≠ n), `arch` (architect), `d` (description), `op` (operator), `roof` (roof:shape), `lu_lv` (levels underground); `hdb.eid` (HDB entity_id) and `hdb.also` (other block numbers sharing one OSM polygon); MultiPolygon buildings are split into parts `w123_0`, `w123_1`… — why: tags the viewer card can show without a second fetch; multipolygon parts extrude independently.
- 2026-12-23 E1: roads tiles — extra keys `j` (junction=roundabout|circular), `sv` (service type), `lv` (level); `highway=construction` ways go to `roads/construction.json` (GeoJSON) instead of the tiles; `track|bridleway→path`, `corridor→footway`, `bus_guideway→busway`, `road→unclassified`, `raceway→service` — why: sim needs roundabouts; construction roads are not drivable.
- 2026-12-23 E1: roads/graph.json — edges exclude service=parking_aisle|driveway and motor_vehicle=no ways; shape nodes with ≤1 m deviation are dropped (anchors = endpoints, shared nodes, signals); extra top-level `n_nodes`, `n_edges`, `default_speed`; `classes` order is fixed: motorway, motorway_link, trunk, trunk_link, primary, primary_link, secondary, secondary_link, tertiary, tertiary_link, residential, unclassified, living_street, service, busway.
- 2026-12-23 E1: roads/crossings.json rows carry a 4th element (OSM crossing type); new files roads/exits.json `[[lon,lat,ref,name]]` (motorway_junction = expressway exit signs) and roads/bus_stops_osm.json `[[lon,lat,name,code]]` (OSM bus stops; LTA DataMall replaces them in phase 2); junctions.json items carry `n_nodes`.
- 2026-12-23 E1: rail/osm_rail.json — every OSM railway way (`covered_by_official`, `near_official_line`, tunnel/layer, depth_m/elev_m hints) + every station/stop/entrance node (station polygons where OSM has them) — why: lane E2 needs the OSM depth hints and exits; rail/other.json items carry `system`, `status` (railway value: subway|monorail|construction|abandoned…), `depth_source`.
- 2026-12-23 E1: underground/road_tunnels.json properties add `classes`, `depth_source` (osm_layer|default), `ways`, `way_ids`; pedestrian.json adds `kind` (tunnel|building_passage|indoor|underpass), `highway`, `level`, `length_m`.
- 2026-12-23 E1: utilities/*.json every feature has `kind` + `id` + `source`; power adds `voltage_kv`, `output`; water `kind` ∈ reservoir|service_reservoir|waterworks|newater_plant|desalination_plant|water_reclamation_plant|wastewater_plant|pumping_station|canal|drain|river|stream|pond|lake|basin|dock|dam|…; pipelines `depth_m` -3 default for location=underground (`depth_source`).
- 2026-12-23 E1: nature/woods.json (GeoJSON vegetation polygons: wood, forest, wetland, scrub, grass, meadow, sand…) and coastline.json (OSM natural=coastline lines) — why: tree canopy / sea-land rendering; nature/trees tiles carry `tx`,`ty`,`v`.
- 2026-12-23 E1: aero/aero.json `airports[].role` ∈ international|civil|military|military+civil|airfield; ports/ports.json `kind` ∈ port|shipyard|ferry_terminal|marina|ferry_route|pier|breakwater|crane|quay|berth|dock|anchorage|harbour|navaid|industrial_waterfront|lighthouse|<seamark:type>.
- 2026-12-23 E1: osm_pois.json adds cats `clinic`, `office`, `transport` (bus stations) beyond §3.7 and items carry `poly` (OSM polygon id) — why: OSM has them; lane E2 may drop or merge.
- 2026-12-23 E1: data/twin/manifest.json `{built, osm_file, osm_date, osm_source, extract_bbox, grid, counts, bytes, validation}`; data/twin/raw/_checkpoint.json written by build_twin.sh.
- 2026-12-24 main: underground/stations_depth.json values are OBJECTS `{depth_m: <negative m>|null, source, note, confidence, line?, crl_depth_m?, rts_depth_m?}` (null = unknown → draw at the line default −20 m with an APPROX badge and the words "depth: default"); keys = `properties.name` of ../geo/mrt_stations.geojson (one key may be a future station).
- 2026-12-24 main: underground/known.json kinds also include rail_tunnel, road_tunnel, substation, power_plant, reservoir, water_plant, gas_terminal; `depth_m` 0 = surface facility; every item carries `confidence` (high|medium|low); rail_tunnel polylines are schematic (station centroids) — the official rail geometry stays ../geo/mrt_lines.geojson.
- 2026-12-24 main: bld tiles — `x`:1 marks buildings outside Singapore (Johor Bahru/Batam parts of the extract). The viewer HIDES them by default (a "Show neighbours" toggle may reveal them dimmed). Roads/graph/junctions/signals/trees/pois are CLIPPED to Singapore (planning areas + 1 km buffer, plus Tekong/Ubin/southern islands) by the ETL from stage 2 on.
- 2026-12-24 main: bld/names.json id column holds the FIRST PART id for multipolygon buildings (`r123_0`), so search → card resolves; consumers may still see `r123_1…` parts in tiles.
- 2026-12-24 main: §3.10 terrain — `terrain/terrain.json` `{bbox:[w,s,e,n], w, h, scale, offset, source, attribution}` with EITHER `heights.png` (8-bit grey, h = px*scale+offset) OR `heights.bin` (raw uint16 little-endian, same formula; field `bin:"heights.bin"`). Heights are orthometric DEM values used directly as ellipsoid heights (consistent across terrain and building `z`; sea = 0).
- 2026-12-24 main: nature/coastline.json (moved from the data root) = OSM natural=coastline lines; nature/trees tiles: `species[0] = ""` means unknown species; `nature/heritage_trees.json` = `[[lon,lat,species,girthM|null,heightM|null,id]]` (NParks Heritage Trees, official).
- 2026-12-24 main: module objects may declare `attribution: ["string", ...]` — main.js appends unique strings to the attribution strip when the module registers (LIVE modules add their feed names: "NEA", "adsb.fi (ADS-B)", "LTA DataMall").
- 2026-12-24 main: official transport fixtures (lane E2 writes, lane U1 draws), same grid as §2:
  `signs/traffic_signs/{tx_ty}.json` `{"o":[..],"s":[[dx,dy,codeIdx,bearingDeg|null],...],"codes":["R1",...]}` + `signs/sign_codes.json` `{"R1":{"name":"Stop","kind":"regulatory|warning|info|directional|other","shape":"octagon|circle|triangle|square|rect","colour":"#rrggbb","text":"STOP"|null}}` (unknown codes → kind "other", name = code);
  `signs/signal_aspects/{tx_ty}.json` `{"o":[..],"a":[[dx,dy,bearingDeg|null,typeIdx],...],"types":[...]}` (LTA Traffic Signal Aspect heads);
  `signs/lampposts/{tx_ty}.json` `{"o":[..],"l":[[dx,dy],...]}`; each folder has index.json per §2.
  `transport/bus_stops.json` `[[lon,lat,code,name|null,road|null]]` · `transport/mrt_exits.json` `[[lon,lat,station,exit]]` · `transport/cycling_paths.json` (GeoJSON) · `transport/carparks.json` `[{id,n,lon,lat,type,lots|null,agency}]`.
- 2026-12-24 main: official places + heritage (lane E2 writes, lane P1 draws): `pois/pois.json` per §3.7 = official records FIRST (SPF, SCDF, MOH polyclinics, MOE schools, ECDA, NLB, PA, NEA hawker, SportSG, STB attractions, hotels), then OSM items from data/twin/osm_pois.json that are not within 60 m of an official record of the same cat; every item keeps `src`. `heritage/sites.json` `[{id,n,lon,lat,desc|null,src,url|null,kind:"historic_site"|"monument"|"unesco"}]`, `heritage/conservation_areas.json` (GeoJSON), `utilities/water_official.json` (GeoJSON named waterbodies from SLA National Map Polygon + MP2025 Waterbody: name, kind river|canal|reservoir|pond|sea|…, source), `data/twin/official_manifest.json` `{built, datasets:{<slug>:{dataset_id, rows, bytes, fetched, licence, status:"ok"|"failed"|"skipped", note}}}` updated after EVERY dataset so concurrent lanes can read what exists.
- 2026-12-24 E1b: source switch — tiles are built from the Geofabrik malaysia-singapore-brunei extract bbox-filtered to the grid (whole island incl. Tekong + southern islands); `manifest.json` adds `osm_source_id` (geofabrik|bbbike), `osm_source_url`, `etl_filter_bbox`, `etl_data_bbox` (extent of the NDJSON), `extract_bbox` = bbox of features actually written (clipped to the grid; JB/Batam fringes inside the grid count), `singapore_bbox` (planning areas + 1 km), `clip` {rule, dropped per layer}, `terrain` {ok, source, attribution, px_m, height_range_m} (was a bare boolean).
- 2026-12-24 E1b: roads/graph.json adds `component` (array, one int per node; 0 = largest weakly-connected component, ranked by size), `n_components`, `largest_component_share`, `component_sizes` (desc, ≤200), `clip`; components with < 20 nodes are DROPPED (node ids re-indexed densely), ways entirely outside Singapore (planning areas + 1 km) are dropped from the tiles and the graph, ways touching Singapore are kept whole (a few nodes on the Causeway / Second Link lie outside). Sim lanes: spawn where `component[n] === 0`.
- 2026-12-24 E1b: terrain/terrain.json (heights.bin, uint16 LE) extra fields `dtype`, `projection` ("equirectangular": rows are linear in latitude — the Web-Mercator rows were resampled, so `px = (lon-w)/(e-w)*W - 0.5`, `py = (n-lat)/(n-s)*H - 0.5`, sample bilinearly), `px_m` (≈19 m at z13), `zoom`, `tiles`, `height_range_m`, `checks`, `note` (SRTM-derived surface model: canopy/tall buildings read high), `attribution` (the USGS line, show on the strip), `licence_url`, `registry`. Buildings' `z` = bilinear sample at the footprint centroid, clamped ≥ 0; bld/stats.json adds `z_range_m` + `z_source`.
- 2026-12-24 E1b: `nature/coastline.json` is the only coastline file (the data-root copy is deleted); bld/names.json id column = first part id (`r123_0`) for multipolygon buildings (done); nature/woods.json is also clipped to Singapore + 1 km; ports/aero are NOT clipped (anchorages / fairways in the strait belong to the port layer). Every E1 output is written atomically (.tmp → rename); stale tiles are removed only after the new index.json is in place.
- 2026-12-24 U1: ownership split of `underground/known.json` items so nothing is drawn twice — underground.js draws every polyline item (tubes at depth_m), every `cavern`, every point with depth_m<0 (shaft cylinder) and depth-0 points of kinds sewer_tunnel/water_pipeline/gas_pipeline (surface markers); utilities.js draws depth-0 points of kinds substation/power_plant/reservoir/water_plant/gas_terminal (icons + labels, facts joined to OSM features within 500–900 m or by normalised name). `rail_tunnel` items are a separate layer row `underground_rail` (OFF by default, APPROX; the Rail layer owns the official geometry).
- 2026-12-24 U1: underground.js auto-switches its layer ON when `TWIN.state.underground` becomes true and OFF again when leaving IF it was the one that switched it on (a user-set preference is never overridden); outside underground mode every tunnel also shows as a dashed ground projection (GroundPolylinePrimitive per kind).
- 2026-12-24 U1: `signs/sign_codes.json` as written by E2 is WRAPPED: `{v, src, note, inferred:true, n_codes, kinds, codes:{<code>:{name,kind,shape,colour,text|null,n}}}` (CONTRACT sketch showed the bare map) — consumers read `d.codes || d`; `inferred:true` ⇒ the viewer badges every sign card APPROX ("shape/colour/kind inferred from the sign name by rule"). signs.js treats BEARG_NUM as the direction the sign FACES; `export const FACE_FLIP` in signs.js inverts it if LTA means direction of travel.
- 2026-12-24 U1: traffic-signal light STATE is simulated (90 s cycle keyed by the nearest OSM `roads/signals.json` node, perpendicular approaches inverted, pedestrian heads green while the crossing traffic is red); every signal-head card carries the SIM badge and the words "State simulated". Lamp posts light between 19:00 and 07:00 on the SCENE clock (`TWIN.state.time`), not wall time.
- 2026-12-24 U1: modules expose `stats()` → `{label: number}` (underground, underground_rail, utilities, utilities_water, utilities_pipelines, signs, aero_ports); aero_ports also exposes `viewpoints()` → `{changi_02l:{lon,lat,heading}, tuas_gantry:{lon,lat,heading}}` computed from the data. Requested config.js viewpoints (V1b): `{id:"changi_02l", label:"Changi runway 02L threshold", lon:103.97746, lat:1.34895, height:3, heading:23, pitch:-2, stand:true}` and `{id:"tuas_gantry", label:"Tuas Port gantry", lon:103.61303, lat:1.24502, height:55, heading:337, pitch:-15, stand:true}`.
- 2026-12-24 U1: nature/coastline.json is NOT on disk (the file is still `data/twin/coastline.json`); aero_ports.js tries `nature/coastline.json` first and falls back to `coastline.json` — whoever moves the file need not tell the viewer.
- 2026-12-24 P1: client events — pois.js "Show building" emits `pick:building` `{id, lon, lat, name, from:"pois"}` AND `search:select` `{module:"buildings", id, tile, label, lon, lat}` (buildings.js already opens a card on the latter; the core may handle `pick:building` natively later). Cross-module helpers: `pois.countNear(lon,lat,r)` → count, `rail.stationNear(lon,lat,r)` → `{name,codes,lines,dist_m}|null`, `rail.depthOf(name)` → `{d,src,def}`. rail/pois/nature `stats()` return flat `{label: number}` (pois adds one key per visible category).
- 2026-12-24 P1: layer-row sub-panel — rail/pois/nature append `div.p1-sub` (file status lines "<file>: … | not fetched yet", sub-toggles with counts, Reload/Defaults buttons) to `mod._row` after init; style injected once as `<style id="p1-style">` (twin.css untouched). Request to V1b: keep `mod._row` stable across re-renders, or expose `T.ui.layerExtra(mod, el)`.
- 2026-12-24 P1: consumes E2's actual shapes — `rail/stations.json` = `{v, src, exits_src, depth_default_m, n, stations:[{name, codes[], lines[] (codes), line_names[], ground_level, ground_levels{code:level}, depth_m, depth_source ("surface"|"research"|"default" → APPROX), depth_confidence, depth_note, depth_ref, lon, lat, polygon (GeoJSON Polygon|MultiPolygon|GeometryCollection), opened, opened_src, exits[[lon,lat,label]], exits_src, status, wikidata, wikipedia, name_zh/ms/ta}]}`; `pois/categories.json` = `{v, n, n_official, cats:{cat:{label, icon (name: star|flame|shield|…), colour, n, official, osm}}}`; `heritage/sites.json` = `{v, n, kinds, src, sites:[{id,n,lon,lat,desc,src,url,photo,a,kind}]}`. Loaders also accept the bare-list forms of §3.7 / Additions.
- 2026-12-24 L1: live/status.json — top-level `pid`, `started`, `attribution[]`; each `sources.<name>` adds `fails`, `feed_t` (upstream stamp), `src` (flights: adsb.fi|adsb.lol), `airborne`/`ground` (flights), `needs_key` (lta) — why: the page shows "as of" from the upstream stamp and which ADS-B source is live. Source names: taxis, cameras, flights, weather, forecast2h, psi, lta.
- 2026-12-24 L1: live/taxis.json + cameras.json carry `feed_t` (upstream stamp; `t` = daemon write time), `src`, `attribution`; camera items add `w`, `h`, `md5`. live/flights.json top-level `src`, `airborne`, `ground`, `feed_now`, `attribution`; aircraft add `airline` (pipeline/twin/callsigns.json prefix table), `desc`, `op`, `cat`, `msg` (adsb message type), `pos_t` (epoch s of the fix, for dead reckoning) and `trail` `[[lon,lat,alt_m,epoch_s],…]` (≤20 distinct fixes, kept 10 min after last sight). `from`/`to` stay null (no free route lookup).
- 2026-12-24 L1: live/weather.json — `rain[] {id,name,lon,lat,mm}` (mm per 5 min), `wind[] {…,kt,deg}` (direction the wind blows FROM), `temp[] {…,c}`, `rh[] {…,pct}`, `readings_t {rain,wind,temp,rh}`, `errors` (null or list of failed NEA calls). NEW live/forecast.json `{t, two_hr:{t, valid:[start,end], areas:[{n,lon,lat,f}]}, psi:{t, updated, regions:{north|south|east|west|central:{lon,lat,psi,band,pm25,pm10,o3}}}, day:{t,date,forecast,temperature,rh,wind,valid,periods}}` — why: forecasts/PSI have their own cadences; one merged file is cheaper for the page than three.
- 2026-12-24 L1: live/lta.json — `needs_key:true` (arrays empty) until LTA_ACCOUNT_KEY exists; with a key `bands_t`, `speedbands[] {id,a,b,band,road,cat,min,max}`, `incidents[] {type,lon,lat,msg}`, `train_alerts {status (1 normal|2 disrupted), affected[], message[]}`. Poll cadences follow each dataset's publish rate (incidents + alerts 120 s, speed bands 300 s).
- 2026-12-24 L1: viewer — modules expose `stats()` → `{label: number|string}` (live: taxis, cameras, rain_stations…, browser_fetch 0|1; flights: aircraft, airborne, on_ground, feed_age_s, source). A module may append its own sub-rows/meta inside its layer row (`mod._row`, classes `tw-live-subs`, `tw-live-meta`, `tw-live-mode`; inline-styled until twin.css gets rules). URL switch `?live=browser` forces the browser-fetch fallback (dev/test). Until main.js reads `mod.attribution`, live.js/flights.js append their strings to `#attrib` themselves (de-duplicated by text).
- 2026-12-24 S1: events `sim:load` `{wayId(number): vehiclesNow}` and `sim:flow` `{wayId: entriesPerMin over the last 60 s}` emitted by vehicles.js every 5 s; `TWIN.modules.get("vehicles").loadOn(wayId|"w123")` → `{now, perMin, t}` for cards (roads.js uses it). Both are SIM figures and must be badged as such wherever shown.
- 2026-12-24 S1: `web/twin/js/sim_worker.js` (Web Worker, lane S1) fetches `roads/graph.json` + `underground/road_tunnels.json` itself and re-reads graph.json when its Content-Length changes (vehicles.js HEAD-polls every 60 s) — ETL lanes may rewrite graph.json at any time but must write it atomically (write temp + rename), or the worker sees a truncated file and retries 60 s later.
- 2026-12-24 S1: `trains.js` reads `rail/lines.json` (+ `rail/stations.json` list or `{stations:[…]}`, `status` ≠ "open" skipped) and falls back to `../geo/mrt_lines.geojson` + `mrt_stations.geojson` + `underground/stations_depth.json` (`.depth_m`); station order per service is hand-listed in trains.js (CCL run as a closed ring incl. CCL6; Bukit Brown / Brickland / Founders' Memorial / Mount Pleasant skipped). Gaps in the official line geometry (> 1.5 km, e.g. NSL Bukit Gombak–Choa Chu Kang, Yew Tee–Kranji, NEL HarbourFront–Outram Park) are bridged by straight lines and counted in `stats().gaps_bridged`.
- 2026-12-24 S1: module objects may append their own status line to their layer row (`mod._row`, class `prov`) — vehicles/trains write "N vehicles · moving · ms/frame" and "paused above 60×" there; roads.js adds a "Traffic density (sim colours)" checkbox the same way. REQUEST to V1b: a declared `controls:[{label, kind:"toggle", get(), set(v)}]` hook so modules stop touching `_row`.
- 2026-12-24 S1: REQUEST to E1b: per-edge vertical hint in `roads/graph.json` edges (9th element: layer or `{tn, br, ly}` code) so simulated vehicles ride bridges at +6 m and non-expressway tunnels at depth; today only ways listed in `underground/road_tunnels.json` get a depth (472 ways), everything else is drawn at +0.6 m.
- 2026-12-24 S1: `TWIN.state.quality` is "high" by default in main.js, so vehicles.js maps low → 1,500 · (anything else) → 4,000 · "max" → 10,000 vehicles; `?vehicles=N` (100–20,000) overrides for tests.
- 2026-12-24 E2: container shapes are literal — `rail/stations.json`, `heritage/sites.json`, `nature/heritage_trees.json`, `transport/bus_stops.json`, `transport/mrt_exits.json`, `transport/carparks.json` are plain JSON ARRAYS (no wrapper object); GeoJSON files are FeatureCollections with top-level `src` (+ `kinds`/`types` counters). Per-dataset metadata lives in `official_manifest.json` (`datasets.<slug>` gains `agency`, `outputs:[paths]`, `built`, `note`; `rows` = records written).
- 2026-12-24 E2: rail/stations.json records add `id`, `name_official` (MP2025 spelling when it differs: "River Valley"→Fort Canning, "Garden By The Bay"→Gardens by the Bay, "Jelepang"→Jelapang, Harbourfront/Macpherson/One North casing), `line_names[]`, `rail_type`, `ground_levels{code:level}`, `status` ("open" = LTA exits or Wikidata opening ≤ today, else "unverified" — placeholder stations De1/De2/Ns6/Brickland/Bukit Brown…), `depth_source` (research|default|surface), `depth_confidence`, `depth_note`, `depth_ref` (url), `depth_line`, `opened_src` (osm:start_date | wikidata:P1619 | wikidata:P571), `exits_src`, `wikidata`, `wikipedia`, `name_zh/ms/ta`, `approx` (true when depth is the −20 default), `src`. `exits` rows are `[lon,lat,label]` from LTA MRT Station Exit (OSM subway_entrance nodes only where LTA has none, said in `exits_src`).
- 2026-12-24 E2: rail/lines.json feature properties add `id`, `line_codes[]`, `rail_type`, `shared`, `depth_source` (station_depth(n)|default|surface), `elev_source` (osm_bridge|grade), `approx`; top level `depth_default_m` −20, `viaduct_default_m` 12. rail/future.json properties: `id`, `kind` (station|line), `station`, `local_code`, `line`, `stage`, `target_year`, `status`, `ground_level`, `geometry_source`, `depth_m`, `depth_source`, `elev_m` 0, `approx` true, `lon/lat`, `exits` (LTA rows keyed by the station code, e.g. TE30/DT36/DT37), `source`. 3 features with null geometry were dropped.
- 2026-12-24 E2: signs/traffic_signs tiles carry a PER-TILE `codes` list (codeIdx indexes it); signs/sign_codes.json is `{v, src, note, inferred:true, n_codes, kinds, codes:{code:{name,kind,shape,colour,text,family,n}}}` — name is the LTA TYP_CD text, kind/shape/colour are inferred from the LTA code family (1xxx prohibitory, 2xxx warning, 3xxx information, 4xxx plates/directional, 5xxx mandatory, 6xxx street-name) + name rules; `family` ∈ prohibitory|warning|information|plate|mandatory|street_name|confirmation|null. signal_aspects tiles carry a per-tile `types` list; lampposts rows have an optional 3rd element = LTA lamp-post number (string). Every tile has `v, tx, ty, o`; index.json adds `n` (total rows), `src`, `row` (row layout string).
- 2026-12-24 E2: signs/markings/{tx_ty}.json (LTA Word + Arrow Marking) `{"o":[..],"m":[[dx,dy,textIdx,bearingDeg|null,kindIdx]],"texts":[...],"kinds":["word","arrow"]}` — same shape as traffic_signs with a text pool.
- 2026-12-24 E2: pois/pois.json adds cat `preschool` (ECDA, 2,290 — kept apart from `school`), keeps E1's `clinic|office|transport`; every item carries `official` (bool) and `src` ("<agency> via data.gov.sg (<dataset id>)" | "OpenStreetMap"); official records' `props.osm_id` = the OSM item they absorbed (within 60 m, same cat) and inherit its `bld` when the footprint join found none. pois/categories.json = `{v, n, n_official, merge_rule, src[], cats:{cat:{label,icon,colour,n,official,osm}}}`. heritage/sites.json items add `photo`, `a` (address), `monument_no`, `area_m2`, `polygon` (GeoJSON, monuments + UNESCO); national monuments are ALSO pois (cat monument) so OSM monuments dedupe against them.
- 2026-12-24 E2: nature/parks.json features: `properties.type` ∈ park|nature_reserve|park_connector; `agency`, `code` (NParks L_CODE), `status`/`planned` (MP2025 PRP_STATUS; planned parks are reserved sites), `classification`, `area_ha`, `source`. MP2025 park polygons ≥60 % covered by an NParks park are not repeated. nature/heritage_trees.json rows are `[lon,lat,species,girthM|null,heightM|null,id,url|null,desc|null]`. utilities/water_official.json features: `kind` ∈ reservoir|river|canal|drain|pond|lake|marsh|sea|island|coastline|runway|waterbody, `folder` (SLA FOLDERPATH), `status`/`planned` (MP2025), `name_source` ("SLA National Map Polygon overlap" when an MP2025 polygon took its name from SLA), `area_ha`; top-level `reservoirs` = sorted reservoir names present.
- 2026-12-24 E2: transport/bus_stops.json rows `[lon,lat,code,name|null,road|null]` (road always null in phase 1: the LTA layer has no road field); transport/carparks.json items add `code` (HDB car_park_no), `system`, `short_term`, `free`, `night`, `decks`, `gantry_m`, `basement`, `src`; `lots` is null (capacity = realtime API, lane L1).
- 2026-12-24 V1b: main.js now reads `mod.attribution` (array of strings) at register time and appends unique strings to the strip; `TWIN.attribution.add([...])` / `.list()` exist for late additions (live.js/flights.js may keep their own ensureAttrib — it de-duplicates by text). The terrain attribution line from terrain.json is appended automatically.
- 2026-12-24 V1b: declared layer-row controls (answers S1/P1): `mod.controls = [{label, kind:"toggle"|"select"|"button", get(), set(v), run(), options:[[value,label]], badge:{text,kind}, title}]` are rendered by main.js under the row (`div.ctl`); `TWIN.ui.refreshControls(mod)` re-reads `get()`; `TWIN.ui.layerExtra(mod, el)` appends `el` into the row's `div.extra` and returns that container. `mod._row` is created once per module and never re-rendered; `.ctl` and `.extra` are hidden while the layer is off (a module's own `.prov` lines are left alone). Event `control` `{id, label, value}`.
- 2026-12-24 V1b: `TWIN.state.quality` ∈ low|medium|high (persisted as localStorage `sgtwin-quality`, header selector, `#quality=` in the hash, `TWIN.setQuality(q)`), event `quality` (payload = the name). `TWIN.quality` = the active profile from config.js `quality[q]` `{resolutionScale, msaa, fxaa, sse, tileRadiusByHeight, maxTilesLoaded, maxTilesInView, islandHeight, lodHeight, lodMinH, fogDensity}`. Camera payload (`onCamera` / event `camera`) adds `quality`, `island` (camera above islandHeight) and `tilesAll` (every grid cell the view rectangle touches, nearest first; null below islandHeight) — `tiles` keeps today's ring semantics, now sized by the profile.
- 2026-12-24 V1b: every module hook (init, setVisible, tick, onCamera, pick, search, stats, controls) runs inside try/catch; errors are counted on `mod._errors` (+ `mod._lastError`) and shown as a red `N err` badge in the layer row; `tick` is switched off after 5 errors (`mod._tickOff`), `onCamera` after 10 (`mod._camOff`); event `module:error` `{id, hook, error, count}`; helper `TWIN.call(mod, "hook", ...args)`.
- 2026-12-24 V1b: `TWIN.coverage()` → `{t, version, cesium, quality, mode, fps, terrain, modules:[{id,label,group,provenance,badges[],live,simulated,approx,on,ready,failed,errors,lastError,tickOff,stats,attribution[],datasets,sources}], errors, manifests:{osm (manifest.json), official (official_manifest.json), live (live/status.json), terrain (terrain/terrain.json), loadedAt}, notYet[], phases[], attribution[]}`; `TWIN.coverage.load()` re-reads the manifests first. Optional module hints for the "Data as of" column: `datasets: ["<official_manifest slug>", …]`, `sources: ["taxis", …]` (live source names). Board: header button "What's in this twin" / key `i` / `TWIN.ui.coverage(true|false)` (returns a promise of the coverage object); event `coverage` (bool). The "Not in this twin yet" list and the phase table live in config.js `coverage.notYet` / `coverage.phases`.
- 2026-12-24 V1b: hash deep links — `#vp=<viewpoint id>` · `#mode=orbit|walk|fly|underground|drive` · `#at=lon,lat,height,heading,pitch` · `#layers=id,id` (exact set of layers ON, not persisted) · `#quality=low|medium|high`, joined with `&`. Read at boot (`#at` beats `#vp`; `#mode` without a position lands at config.js `modeDefaults[mode]`, Raffles Place) and on `hashchange`; written with history.replaceState when the camera settles (moveEnd), the mode changes, a layer is toggled or the quality changes (`vp=` survives until the camera moves). `TWIN.hash.{read, current, write, apply, link}`; event `hash` (the string). `?dev=1` is untouched and only adds console detail (data paths no longer change).
- 2026-12-24 V1b: Drive button follows the `drive:available` event (`TWIN.sim.registerDrive(fn)` emits it; `TWIN.sim.driveAvailable()`), key `5`. Viewpoints: `TWIN.viewpoint(id, {duration})`, `TWIN.viewpoints()`; config.js viewpoints may carry `agl` (metres above the DEM at lon/lat, used instead of `height` when terrain is loaded); U1's `changi_02l` and `tuas_gantry` are in.
- 2026-12-24 V1b: terrain — `TWIN.terrain = {ok:true, meta, heightAt(lon,lat), source, attribution, px_m, built, range, kind:"bin"|"png"}` only when data/twin/terrain loaded (undefined on the flat ellipsoid; `TWIN.terrainInfo = {ok:false, reason}` then); heightAt uses E1b's pixel-centre formula with bilinear sampling, raw uint16 kept in memory. Walk / fly / underground floors and the depth read-out are relative to `TWIN.geo.groundHeight` (underground floor = ground − 80 m). MODULES THAT PLACE OBJECTS AT ABSOLUTE HEIGHTS (roads at +0.6 m, vehicles, trains at grade, taxis, trees, POI icons…) must add `TWIN.geo.groundHeight(lon,lat)` (or `TWIN.terrain?.heightAt`) or use HeightReference.CLAMP_TO_GROUND — with the DEM live, ground reaches 30–110 m in the CBD / Bukit Timah and anything at +0.6 m is buried.
- 2026-12-24 V1b: buildings.js — tiles' `x:1` buildings are not built at all unless the row control "Neighbouring JB / Batam (dimmed)" is on (then a second translucent primitive at config `neighbourAlpha` 0.35, card badge "outside Singapore"; `mod.setNeighbours(bool)`, persisted `sgtwin-bld-neighbours`); footprints stand on the terrain (base = lowest ring vertex − 1 m, top = tile `z` + `h`; without terrain z = 0); above `quality.lodHeight` unnamed buildings under `lodMinH` m are skipped (`stats().lod_skipped`, rebuilt when the camera descends); the island view streams `cam.tilesAll` capped at `maxTilesInView`; `search:select` / `pick:building` ids resolve to `<id>_0` for multipolygons (`mod.findFeature(id)`); HDB rows with null storeys/units are omitted. `stats()` → `{tiles, drawn, loading, index, lod_skipped, neighbours_hidden, neighbours_drawn, terrain, lod, island}`.
- 2026-12-24 V1b: `TWIN.perf = {fps, lowSince, hinted, hints}`; when fps < 20 for 10 s a hint suggests quality "low" (event `perf:low` `{fps, quality}`, at most every 180 s). `cfg.version` is 2 from this run: every module import goes through `import(`${p}?v=${cfg.version}`)`; modules importing `./config.js?v=1` / `./util.js?v=1` keep working (same files) but should move to `?v=2` on their next edit.
- 2026-12-24 V1b: small extras — `mod.parent: "<id>"` sorts a sub-module's row right after its parent (rows otherwise follow config.js module order); `TWIN.layer.retry(id)` re-runs a failed module's init (the row's "failed ↻" badge does the same on click); `TWIN.data.json/geojson` retry network failures 3× (HTTP errors are not retried); buildings.js `hasTile(lon,lat)`; walk mode steps out of a building once the footprints around the eye have streamed (settleWalk, ≤30 s).
