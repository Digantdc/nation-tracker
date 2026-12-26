/* Singapore twin — configuration (lane V1 owns this file). CONTRACT.md §2 grid, §4 module list.
   Paths are relative to web/twin/ ; data/ is a symlink to ../../data/twin. */
const q = new URLSearchParams(location.search);
/* ?dev=1 only adds console detail and a "dev" tag in the header — it never changes which data is loaded. */
export const DEV = q.get("dev") === "1";

/* One Cesium release for the whole page: index.html's two <link>/<script> tags and CESIUM_BASE_URL carry the same string.
   1.148 is live and verified (curl HEAD 200 on Cesium.js + widgets.css, 2026-12-24). Change it HERE and in index.html together. */
const CESIUM_VERSION = "1.148";

export default {
  version: 6,
  grid: { lon0: 103.55, lat0: 1.10, cell: 0.02, txMax: 27, tyMax: 19 },
  tileRadius: 2,              // grid cells streamed around the camera footprint (eye-level views) — overridden by the quality profile
  tileRadiusByHeight: [[3000, 2], [10000, 3], [Infinity, 4]],   // [maxCameraHeightM, radius]: wider ring from higher up (quality "high")
  unloadMargin: 2,            // unload tiles beyond radius + margin
  maxConcurrentFetch: 4,          // the local python server resets sockets beyond a handful of parallel requests
  maxTilesLoaded: 100,        // overridden by the quality profile
  cameraEventHz: 4,

  /* Render-quality profiles (TWIN.state.quality, persisted as localStorage "sgtwin-quality"; header selector; event "quality").
     tileRadiusByHeight = ring streamed around the camera at eye level; above islandHeight the ring is replaced by every grid
     cell the view rectangle touches (nearest first) capped at maxTilesInView, so the island view at "medium"/"high" streams all
     of Singapore ("low" keeps the nearest 160 cells: the far half of the island stays empty — the escape hatch the low-fps hint
     points at). lodHeight = camera height above which buildings.js skips unnamed buildings under lodMinH metres.
     Island band (>= islandHeight), two steps so the density does not collapse in one camera event (perf review P4, measured on
     130,704 SG buildings): below lod.farH the "mid" rule keeps named buildings, buildings at least islandMidH m tall whose height is
     KNOWN (an OSM tag or storeys — 98 % of heights are estimates and a class default must not pass a height test) or footprints at
     least islandMidExt m across (medium: 46.5k = 36 %); from lod.farH up only the "far" rule (islandMinH / islandMinExt; medium:
     35.3k = 27 %). The district rule (lodHeight..islandHeight) keeps 74.5 %. */
  quality: {
    low:    { label: "Low",    resolutionScale: 0.7,  msaa: 1, fxaa: false, sse: 4,   tileRadiusByHeight: [[3000, 1], [10000, 2], [Infinity, 2]], maxTilesLoaded: 320, maxTilesInView: 160, islandHeight: 12000, lodHeight: 4000, lodMinH: 12, islandMinH: 30, islandMinExt: 80, islandMidH: 22, islandMidExt: 50, fogDensity: 0.00018 },
    medium: { label: "Medium", resolutionScale: 0.85, msaa: 2, fxaa: true,  sse: 2.5, tileRadiusByHeight: [[3000, 2], [10000, 3], [Infinity, 3]], maxTilesLoaded: 320, maxTilesInView: 320, islandHeight: 12000, lodHeight: 6000, lodMinH: 10, islandMinH: 22, islandMinExt: 60, islandMidH: 15, islandMidExt: 35, fogDensity: 0.00014 },
    high:   { label: "High",   resolutionScale: 1.0,  msaa: 4, fxaa: true,  sse: 2,   tileRadiusByHeight: [[3000, 2], [10000, 3], [Infinity, 4]], maxTilesLoaded: 320, maxTilesInView: 320, islandHeight: 12000, lodHeight: 8000, lodMinH: 9,  islandMinH: 18, islandMinExt: 50, islandMidH: 12, islandMidExt: 28, fogDensity: 0.00012 },
  },
  qualityDefault: "medium",
  /* Camera-height level of detail (main.js applyLod; 2026-12-24 perf pass). band = street (< streetH) / district / island (>= islandHeight).
     gate = coarsest band at which a module is drawn: gated out, it keeps the user's on/off choice and its row says "zoom in".
     lazy = init() (and its data fetch) waits until the camera first enters an allowed band, so the island view boots with buildings,
     areas, rail, places and the live layers only. islandMinH / islandMinExt (quality profiles) = what buildings.js still draws from
     the island: named buildings, anything at least islandMinH m tall, or footprints at least islandMinExt m across.
     tickEvery = per-band frame skipping for per-frame modules (dt is accumulated, so the simulation keeps its pace).
     hysteresis = the band only changes once the height crosses a threshold by this fraction (street is left above streetH × 1.1,
     island below islandH × 0.9), so a camera hovering at 2.5 km or 12 km does not flip every module 4× a second (perf review P8).
     farH = height above which buildings.js hides its island "mid" set (see the quality profiles). */
  lod: { streetH: 2500, islandH: 12000, farH: 20000, hysteresis: 0.1,
    gate: { utilities: "district", utilities_water: "district", utilities_pipelines: "district", aero_ports: "district", nature: "district",
            roads: "street", signs: "street", transport: "street" },   // underground + underground_tools draw at every band (cheap; the x-ray view needs them from the island)
    lazy: ["utilities", "aero_ports", "nature", "roads", "signs", "transport"],
    tickEvery: { island: { trains: 3, vehicles: 2, flights: 2 }, district: { trains: 2 } } },
  perfGuard: { fps: 20, seconds: 10, repeatAfterS: 180 },   // fps below `fps` for `seconds` → hint "try quality: low" (at most once per repeatAfterS)

  cesium: { version: CESIUM_VERSION, base: `https://cesium.com/downloads/cesiumjs/releases/${CESIUM_VERSION}/Build/Cesium/` },
  /* OneMap raster basemap (SLA) — the same styles web/map.js uses, so the twin follows the tracker's theme. */
  onemap: { light: "Grey_HD", dark: "Night_HD", min: 11, max: 19,
            url: style => `https://www.onemap.gov.sg/maps/tiles/${style}/{z}/{x}/{y}.png`,
            credit: "OneMap © Singapore Land Authority" },

  paths: { bld: "bld", roads: "roads", rail: "rail", underground: "underground", utilities: "utilities",
           nature: "nature", pois: "pois", aero: "aero", ports: "ports", live: "live", terrain: "terrain",
           transport: "transport", signs: "signs", heritage: "heritage" },   // transport/ = LTA bus stops, MRT exits, HDB car parks, cycling paths (CONTRACT Additions, E2)

  /* One file per layer module (§4). Missing files are tolerated: main.js logs console.info and moves on — but a missing file still
     costs three import attempts (~1.5 s) before boot continues, so list a module only once its file exists. "./transport.js" (group
     Transport, OFFICIAL + OSM names; LTA bus stops, MRT exits, HDB car parks, cycling paths from data/twin/transport/*, street band,
     lazy) joined 2026-12-25 — its lod gate/lazy entries above were in place already. */
  modules: ["./buildings.js", "./areas.js", "./rail.js", "./roads.js", "./underground.js", "./utilities.js", "./nature.js",
            "./pois.js", "./aero_ports.js", "./live.js", "./flights.js", "./vehicles.js", "./trains.js", "./signs.js", "./transport.js", "./underground_tools.js"],
  groups: ["City", "Transport", "Underground", "Utilities", "Nature", "Places", "Live", "Sim"],

  /* Orbit default: the whole island from the south, city centre ahead. */
  home: { lon: 103.84, lat: 1.15, height: 28000, heading: 0, pitch: -55 },

  /* Viewpoints: height = metres above the ellipsoid (flat terrain). agl = metres above the TERRAIN at lon/lat — used instead of
     height whenever data/twin/terrain is loaded (so the eye stays 1.7 m above a roof or a summit whatever the DEM says there).
     roof = a building id: the eye stands 1.7 m above THAT footprint's extruded top (tile z + h) as soon as its tile is loaded
     (main.js viewpointHeight / settleViewpoint); height / agl are only the fallback until then. stand:true = eye-level views. */
  viewpoints: [
    /* SkyPark = OSM way w116800998 (bld/15_9.json: z 4 m, slab 197–211 m, h 207) — both eyes stand INSIDE that ring (checked 2026-12-25
       with point-in-ring against the tile; the old coordinates hung beside the slab / inside it). height = 207 + 1.7 (flat), agl = 211 + 1.7 − DEM. */
    { id: "mbs",      label: "MBS SkyPark → skyline",  lon: 103.86102, lat: 1.28445, height: 208.7, agl: 212.2, roof: "w116800998", heading: 275, pitch: -5, stand: true,
      note: "Standing on the SkyPark, 211 m up at the north end of the deck: Marina Bay and the CBD skyline ahead, the sea and Sentosa to the left." },
    { id: "mbs_sea",  label: "MBS SkyPark → sea",      lon: 103.86019, lat: 1.28269, height: 208.7, agl: 204.7, roof: "w116800998", heading: 140, pitch: -6, stand: true,
      note: "South end of the deck, over Tower 1: Marina Barrage to the left, the Singapore Strait anchorage ahead." },
    { id: "merlion",  label: "Merlion",                lon: 103.8545, lat: 1.2868, height: 8,   agl: 8,   heading: 112, pitch: -3,  stand: true },
    { id: "changi",   label: "Changi control tower",   lon: 103.9915, lat: 1.3644, height: 85,  agl: 85,  heading: 35,  pitch: -18, stand: true },
    { id: "changi_02l", label: "Changi runway 02L threshold", lon: 103.97746, lat: 1.34895, height: 3, agl: 3, heading: 23, pitch: -2, stand: true,
      note: "Eye level at the 02L threshold — the runway, taxiways and aprons are OpenStreetMap geometry." },
    { id: "tuas",     label: "Tuas Port",              lon: 103.6263, lat: 1.2446, height: 420, heading: 200, pitch: -32 },
    { id: "tuas_gantry", label: "Tuas Port gantry",    lon: 103.61303, lat: 1.24502, height: 55, agl: 55, heading: 337, pitch: -15, stand: true,
      note: "55 m up a quay crane (schematic model) at Tuas Port, looking back along the berths." },
    { id: "jurong",   label: "Jurong Island",          lon: 103.7000, lat: 1.2667, height: 900, heading: 180, pitch: -38 },
    { id: "bktimah",  label: "Bukit Timah summit",     lon: 103.7763, lat: 1.3547, height: 170, agl: 6, heading: 135, pitch: -8,  stand: true,
      note: "Summit 164 m (surveyed 163.6 m). The eye stands 6 m above the terrain grid's estimate of the ground here — the coverage board (i) names the grid's model." },
    { id: "causeway", label: "Woodlands Causeway",     lon: 103.7692, lat: 1.4480, height: 180, heading: 350, pitch: -22 },
    { id: "sentosa",  label: "Sentosa",                lon: 103.8303, lat: 1.2494, height: 450, heading: 20,  pitch: -32 },
    { id: "ubin",     label: "Pulau Ubin",             lon: 103.9620, lat: 1.4120, height: 600, heading: 90,  pitch: -36 },
    { id: "barrage",  label: "Marina Barrage",         lon: 103.8710, lat: 1.2805, height: 60,  agl: 60,  heading: 300, pitch: -10, stand: true },
    { id: "punggol",  label: "Punggol",                lon: 103.9020, lat: 1.4050, height: 550, heading: 0,   pitch: -40 },
    { id: "orchard",  label: "Orchard",                lon: 103.8318, lat: 1.3040, height: 260, heading: 90,  pitch: -34 },
  ],
  /* Where a hash #mode=… lands when the URL carries no #at / #vp (Raffles Place: the densest underground junction). */
  modeDefaults: {
    walk:        { lon: 103.85145, lat: 1.28395, heading: 330, pitch: -2 },
    underground: { lon: 103.85145, lat: 1.28395, height: -28, heading: 300, pitch: -8 },
    fly:         { lon: 103.8530, lat: 1.2790, height: 260, heading: 320, pitch: -14 },
  },

  speeds: [1, 10, 60, 600],
  walk: { eye: 1.7, speed: 1.5, run: 4, minEye: 1.2, maxEye: 3.0, lookSensitivity: 0.0028 },
  fly: { speed: 20, boost: 5 },
  /* Underground mode = x-ray: the globe is see-through from above (xray alpha per camera band), buildings are ghosted (buildingAlpha),
     the surface fades further (frontFaceAlpha) once the camera is within nearGround metres of the ground or below it; entered from the
     island view the camera first flies to `overview` (city centre, every CBD line in one picture). */
  underground: { minHeight: -80, frontFaceAlpha: 0.35, nearGround: 30, xray: { island: 0.4, district: 0.3, street: 0.22 }, buildingAlpha: 0.16,
                 overview: { lon: 103.852, lat: 1.262, height: 5200, heading: 0, pitch: -50 },
                 hideLayers: ["pois", "live", "vehicles", "areas", "nature", "signs", "aero_ports", "flights", "utilities", "utilities_water", "utilities_pipelines", "subzones", "landuse"] },
  live: { statusEvery: 30 },

  /* Coverage board ("What's in this twin"): manifests read for data dates, plus the honest list of what is NOT here yet. */
  coverage: {
    manifests: { osm: "manifest.json", official: "official_manifest.json", live: "live/status.json", terrain: "terrain/terrain.json" },
    notYet: [
      { what: "Ships (AIS)",                         why: "needs an aisstream.io key (owner action; free)",                              phase: 2 },
      { what: "Buses (routes, arrivals → simulated buses)", why: "needs an LTA DataMall key (owner action; free)",                    phase: 2 },
      { what: "Real-time traffic speeds / incidents", why: "needs an LTA DataMall key; the traffic shown today is simulated (SIM)",    phase: 2 },
      { what: "Real train positions",                why: "not published by SMRT / SBS Transit — trains here are simulated (SIM)",     phase: null },
      { what: "Underground pipe networks (PUB water + sewer, SP Group cables, City Energy gas)", why: "not published; only published tunnels are drawn, schematic (APPROX)", phase: 3 },
      { what: "NParks Trees.SG (every street tree)", why: "terms require NParks consent for bulk use; OSM tree sample + Heritage Trees only", phase: null },
      { what: "Building textures / roof shapes / real 3D Tiles", why: "phase 2 (client-side extrusion today: flat roofs, class colours)", phase: 2 },
      { what: "Measured building heights",        why: "98.4 % of the 187,982 heights are estimates — storeys × 3.3 m or a class default (OSM height tags on 2,937 buildings; bld/stats.json estimated_share); surveyed heights / 3D Tiles in phase 2", phase: 2 },
      { what: "Taxi stands",                         why: "transport.js draws data/twin/transport/taxi_stands.json (LTA via data.gov.sg) as soon as a pipeline writes it — not built yet", phase: 1 },
      { what: "Police posts / fire stations as their own building class", why: "the ETL files them under Civic / government; POI pins (SPF, SCDF) mark them until build_tiles.py gets police / fire classes", phase: 1 },
      { what: "Surveyed bare-earth terrain (DTM)",   why: "the served grid is a bare-earth ESTIMATE v2: the Copernicus GLO-30 surface model with building and forest masks filled from the open ground around them, water bodies levelled and land younger than the source floored at its platform (build_terrain.py, since 2026-12-27) — the coverage board's Terrain row names the model and its check points; a surveyed DTM needs an official source (FABDEM rejected: non-commercial licence)", phase: 2 },
      { what: "Public site /nation/twin/",           why: "localhost-first; publishes only on the owner's word (phase 4)",             phase: 4 },
    ],
    phases: [
      ["1", "Cesium page; OSM buildings (clickable, Wikipedia history), roads + graph, official rail with depths, tunnels, utilities, parks + trees, POIs, airports + ports, live taxis / cameras / weather / flights, simulated traffic + trains (SIM), walk / drive / fly / underground, viewpoints, search", "in progress"],
      ["2", "LTA DataMall (live speed bands drive the sim, incidents, buses, train alerts); AIS ships; own terrain; 3D Tiles with LOD; textures", "planned"],
      ["3", "History depth: NHB / URA conservation, HDB BTO timelines, Wikipedia per planning area, street-name origins; utility corridors from public EIA / URA documents; CRL / JRL / TEL5 construction sites", "planned"],
      ["4", "Publish to /nation/twin/ (static mirror + Worker for live proxies), performance pass (LOD, workers), mobile", "planned"],
    ],
  },

  /* Building classes (§3.1 c) → muted palette. office is a clearly different blue from commercial / retail (the three were within a few
     units of each other); police / fire are ready for the ETL (build_tiles.py still files both under civic — see coverage.notYet). */
  classColors: {
    hdb: "#d9c7a8", residential: "#cdbba3", house: "#c9b89c", condo: "#9fb0c4", commercial: "#7f98b8", office: "#5c6f9e",
    retail: "#90a5bf", hotel: "#9a7a98", industrial: "#737c88", warehouse: "#7d858f", civic: "#6fa3a0", education: "#d2a85c",
    health: "#8fc3a7", religious: "#a48bc9", transport: "#6fb6c9", military: "#8a8f7a", utility: "#8e949c", parking: "#9a9ea6",
    police: "#2b4fa8", fire: "#c0392b", other: "#a3a7ad",
  },
  classLabels: {
    hdb: "HDB block", residential: "Residential", house: "House", condo: "Condominium", commercial: "Commercial", office: "Office",
    retail: "Retail", hotel: "Hotel", industrial: "Industrial", warehouse: "Warehouse", civic: "Civic / government", education: "Education",
    health: "Health", religious: "Religious", transport: "Transport", military: "Military", utility: "Utility", parking: "Car park",
    police: "Police", fire: "Fire station", other: "Other",
  },
  neighbourAlpha: 0.35,       // JB / Batam buildings (tile flag x:1) when the "Neighbouring JB / Batam" sub-row is on

  /* Master Plan land-use palette — identical to web/map.js so the two maps read alike. */
  landUse: { "RESIDENTIAL": "#f0a832", "COMMERCIAL": "#ef3340", "COMMERCIAL & RESIDENTIAL": "#f0716f",
    "RESIDENTIAL WITH COMMERCIAL AT 1ST STOREY": "#fbbf24", "BUSINESS 1": "#a78bfa", "BUSINESS 2": "#8b5cf6",
    "BUSINESS PARK": "#c4b5fd", "BUSINESS 1 - WHITE": "#a78bfa", "BUSINESS 2 - WHITE": "#8b5cf6", "BUSINESS PARK - WHITE": "#c4b5fd",
    "WHITE": "#e2e8f0", "PORT / AIRPORT": "#22d3ee", "TRANSPORT FACILITIES": "#0ea5e9",
    "ROAD": "#475569", "RAPID TRANSIT": "#38bdf8", "MASS RAPID TRANSIT": "#38bdf8", "LIGHT RAPID TRANSIT": "#7dd3fc", "UTILITY": "#64748b",
    "OPEN SPACE": "#22c55e", "PARK": "#16a34a", "BEACH AREA": "#fde68a", "WATERBODY": "#1d4ed8",
    "RESERVE SITE": "#334155", "SPECIAL USE": "#f472b6", "AGRICULTURE": "#84cc16",
    "CEMETERY": "#57534e", "EDUCATIONAL INSTITUTION": "#2dd4bf", "HEALTH & MEDICAL CARE": "#fb7185",
    "PLACE OF WORSHIP": "#e879f9", "CIVIC & COMMUNITY INSTITUTION": "#f97316", "COMMERCIAL / INSTITUTION": "#fb923c",
    "SPORTS & RECREATION": "#4ade80", "RESIDENTIAL / INSTITUTION": "#fcd34d", "HOTEL": "#c026d3" },

  attribution: ["OneMap © SLA", "© OpenStreetMap contributors (ODbL)", "data.gov.sg (Singapore Open Data Licence)",
                "Wikipedia (CC BY-SA) · Wikidata (CC0)", "CesiumJS"],
};
