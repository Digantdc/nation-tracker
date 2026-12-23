/* Singapore twin — configuration (lane V1 owns this file). CONTRACT.md §2 grid, §4 module list.
   Paths are relative to web/twin/ ; data/ is a symlink to ../../data/twin. */
const q = new URLSearchParams(location.search);
export const DEV = q.get("dev") === "1";

const CESIUM_VERSION = "1.148";

export default {
  version: 1,
  grid: { lon0: 103.55, lat0: 1.10, cell: 0.02, txMax: 27, tyMax: 19 },
  tileRadius: 2,              // grid cells streamed around the camera footprint (eye-level views)
  tileRadiusByHeight: [[3000, 2], [10000, 3], [Infinity, 4]],   // [maxCameraHeightM, radius]: wider ring from higher up
  unloadMargin: 2,            // unload tiles beyond radius + margin
  maxConcurrentFetch: 4,          // the local python server resets sockets beyond a handful of parallel requests
  maxTilesLoaded: 100,
  cameraEventHz: 4,

  cesium: { version: CESIUM_VERSION, base: `https://cesium.com/downloads/cesiumjs/releases/${CESIUM_VERSION}/Build/Cesium/` },
  /* OneMap raster basemap (SLA) — the same styles web/map.js uses, so the twin follows the tracker's theme. */
  onemap: { light: "Grey_HD", dark: "Night_HD", min: 11, max: 19,
            url: style => `https://www.onemap.gov.sg/maps/tiles/${style}/{z}/{x}/{y}.png`,
            credit: "OneMap © Singapore Land Authority" },

  paths: { bld: DEV ? "bld_dev" : "bld", roads: "roads", rail: "rail", underground: "underground", utilities: "utilities",
           nature: "nature", pois: "pois", aero: "aero", ports: "ports", live: "live", terrain: "terrain" },

  /* One file per layer module (§4). Missing files are tolerated: main.js logs console.info and moves on. */
  modules: ["./buildings.js", "./areas.js", "./rail.js", "./roads.js", "./underground.js", "./utilities.js", "./nature.js",
            "./pois.js", "./aero_ports.js", "./live.js", "./flights.js", "./vehicles.js", "./trains.js", "./signs.js"],
  groups: ["City", "Transport", "Underground", "Utilities", "Nature", "Places", "Live", "Sim"],

  /* Orbit default: the whole island from the south, city centre ahead. */
  home: { lon: 103.84, lat: 1.15, height: 28000, heading: 0, pitch: -55 },

  /* Viewpoints: height = metres above the ellipsoid (flat terrain → ground ≈ 0). stand:true = eye-level views. */
  viewpoints: [
    /* SkyPark deck = OSM roof of the three towers (193 m); the eye stands 1.7 m above it at the deck's bay-side edge */
    { id: "mbs",      label: "MBS SkyPark → skyline",  lon: 103.86042, lat: 1.28358, height: 196.5, heading: 285, pitch: -5, stand: true,
      note: "Standing on the SkyPark, 195 m up: Marina Bay and the CBD skyline ahead, the sea and Sentosa to the left." },
    { id: "mbs_sea",  label: "MBS SkyPark → sea",      lon: 103.86015, lat: 1.28240, height: 196.5, heading: 160, pitch: -6, stand: true,
      note: "South end of the deck, facing the Singapore Strait anchorage and Marina Barrage." },
    { id: "merlion",  label: "Merlion",                lon: 103.8545, lat: 1.2868, height: 8,   heading: 112, pitch: -3,  stand: true },
    { id: "changi",   label: "Changi control tower",   lon: 103.9915, lat: 1.3644, height: 85,  heading: 35,  pitch: -18, stand: true },
    { id: "tuas",     label: "Tuas Port",              lon: 103.6263, lat: 1.2446, height: 420, heading: 200, pitch: -32 },
    { id: "jurong",   label: "Jurong Island",          lon: 103.7000, lat: 1.2667, height: 900, heading: 180, pitch: -38 },
    { id: "bktimah",  label: "Bukit Timah summit",     lon: 103.7763, lat: 1.3547, height: 170, heading: 135, pitch: -8,  stand: true,
      note: "Summit 164 m: with flat terrain the eye hovers at the true summit height." },
    { id: "causeway", label: "Woodlands Causeway",     lon: 103.7692, lat: 1.4480, height: 180, heading: 350, pitch: -22 },
    { id: "sentosa",  label: "Sentosa",                lon: 103.8303, lat: 1.2494, height: 450, heading: 20,  pitch: -32 },
    { id: "ubin",     label: "Pulau Ubin",             lon: 103.9620, lat: 1.4120, height: 600, heading: 90,  pitch: -36 },
    { id: "barrage",  label: "Marina Barrage",         lon: 103.8710, lat: 1.2805, height: 60,  heading: 300, pitch: -10, stand: true },
    { id: "punggol",  label: "Punggol",                lon: 103.9020, lat: 1.4050, height: 550, heading: 0,   pitch: -40 },
    { id: "orchard",  label: "Orchard",                lon: 103.8318, lat: 1.3040, height: 260, heading: 90,  pitch: -34 },
  ],

  speeds: [1, 10, 60, 600],
  walk: { eye: 1.7, speed: 1.5, run: 4, minEye: 1.2, maxEye: 3.0, lookSensitivity: 0.0028 },
  fly: { speed: 20, boost: 5 },
  underground: { minHeight: -80, frontFaceAlpha: 0.35, nearGround: 30 },
  live: { statusEvery: 30 },

  /* Building classes (§3.1 c) → muted palette. */
  classColors: {
    hdb: "#d9c7a8", residential: "#cdbba3", house: "#c9b89c", condo: "#9fb0c4", commercial: "#7f98b8", office: "#7a92b3",
    retail: "#90a5bf", hotel: "#9a7a98", industrial: "#737c88", warehouse: "#7d858f", civic: "#6fa3a0", education: "#d2a85c",
    health: "#8fc3a7", religious: "#a48bc9", transport: "#6fb6c9", military: "#8a8f7a", utility: "#8e949c", parking: "#9a9ea6",
    other: "#a3a7ad",
  },
  classLabels: {
    hdb: "HDB block", residential: "Residential", house: "House", condo: "Condominium", commercial: "Commercial", office: "Office",
    retail: "Retail", hotel: "Hotel", industrial: "Industrial", warehouse: "Warehouse", civic: "Civic / government", education: "Education",
    health: "Health", religious: "Religious", transport: "Transport", military: "Military", utility: "Utility", parking: "Car park", other: "Other",
  },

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
