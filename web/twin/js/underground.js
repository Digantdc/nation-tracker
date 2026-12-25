/* Singapore twin — Underground x-ray (lane UG-view, rewrite 2026-12-24).
   Draws every structure of the unified underground contract (data/twin/underground/structures.json, written by
   pipeline/twin/underground_compile.py) as solid 3-D geometry at depth below LOCAL ground: every vertex sits at
   bare-earth ground + depth_m ("ground model" below), so a tunnel follows the terrain the way the real one does.
   · Tunnels = PolylineVolume tubes. Rail bores: 5.8 m circles (16 points) in the official line colour, each twin bore its own tube
     (bore "up" / "down" are separate structures in the data, side by side or stacked where published); sewer / cable / water tunnels
     use the diameter in the data; road tunnels 12 × 6 m box sections; pedestrian links 4 × 3 m; culverts boxes; OSM pipes and cables
     thin tubes drawn at ≥ 1.6 m so they stay visible (schematic — the card says so). Future lines are translucent tubes.
   · Stations = the official MP2025 footprint extruded over the platform level (track level −1.5 m … platform + box height), a shaft
     line up to the surface, and ONE label per station listing every line's platform depth with its source; the few point-only stations
     are boxes turned along the nearest tunnel of their line. Depots = extruded footprints. Caverns = boxes / ellipsoids (size from the
     data or a schematic hint); shafts = cylinders to the surface.
   · Few draw calls: one Primitive per kind, rail kinds one per line (PerInstanceColorAppearance, closed, opaque; future translucent).
     Per-instance colour / show attributes drive the "colour by depth band" tint and the "published depths only" filter in place —
     nothing is rebuilt. Dashed surface traces (GroundPolylinePrimitive, major tunnels only) are built lazily and exist only while
     the camera is below ground in Underground mode (they clutter the x-ray from above).
   Visibility: main.js no longer gates this module by camera band — the tubes are in the scene at every zoom; outside Underground
   mode the opaque globe hides them (nothing to do here). Labels, shaft lines and traces show only while T.state.underground is true,
   so above ground and out of the mode nothing extra is drawn. As before, entering Underground mode switches the layer on
   (and off again on leaving if this module switched it on).
   Sub-module: the old `underground_rail` row is NOT registered any more — "MRT tunnels" is a toggle inside this module (controls).
   main.js ignores a saved layer pref or #layers= entry for an unknown id, so old prefs are harmless. Control states persist in
   localStorage "sgtwin-underground".
   Events (T.on): "underground" · "labels" · "theme" · "search:select"; for underground_tools.js: "underground:lookat" (id | {id})
   and "underground:card" (id | {id}); the card's "Depth profile" action emits "underground:profile" with the line code (string).
   Also exposed: mod.api = { get(id), lookAt(id), card(id), list(kind), lineColour(code), kinds, ground(lon, lat), groundModel(), groundModelName() }
   — ground() is the same ground the tubes hang from (underground_tools.js seats its markers on it while the served grid is not bare-earth).
   Honesty (CONTRACT §5): every depth states published / interpolated / line default / OSM layer tag; APPROX badge on anything not
   published or of low confidence; nothing here is a survey. Attribution: URA Master Plan 2025 (data.gov.sg), OpenStreetMap (ODbL),
   Wikipedia (CC BY-SA 4.0), Wikidata (CC0), twin research register (docs/twin/UNDERGROUND_SOURCES.md).
   Ground model (J-03 → TERRAIN CONTRACT 2026-12-25): every structure hangs from T.geo.groundHeight(lon, lat) + its depth. When main.js
   serves the bare-earth grid (T.terrain.bare === true; terrain.json model "bare-earth estimate", built by build_terrain.py from the
   surface tiles with buildings / forest masked and filled from the open cells around them) that grid IS the ground — nothing is
   filtered on top of it here (an opening of a bare grid would lower every hill twice). Only while the served grid is still the
   SRTM-type SURFACE model (tall-building clusters and canopy read as ground: Raffles Place ≈ 94 m where the street is ≈ 5 m, so tubes
   hung from it made the NSL climb 90 m under the CBD towers) does this module fall back to its own grey opening of that grid (min over
   a 150 m disc, then max back over the same disc; cached per ~20 m cell). The camera floor, the below-ground test and the card's
   surface figure always use the rendered surface; the card's "Ground here" row says which model the structure hangs from ("est.").
   Known limit of the fallback opening (checked against the surface heights.bin 2026-12-24): the CBD arch is gone (NSL City Hall →
   Raffles Place swing 90 m → 9 m) but hill summits narrower than ~300 m are trimmed too (Bukit Timah 178 → 135, Fort Canning 54 → 29)
   — the served bare grid has no such trim, which is why it is used as-is.
   Labels are tiered by camera height above ground (BROWSER_FINDINGS #3): above 3 km only interchange stations and named non-rail
   structures; below 3 km every station plus road / future tunnel names; below 800 m also tunnel segments and pedestrian links.
   Depth words (J-10): a level DERIVED from a published vertical ordering says so (never "line default"); nominal placeholders say
   so; the PUBLISHED badge is green (official) only when a government source is cited, neutral for Wikipedia / press / papers;
   stats() reports drawn vs shown under the current filters; planned, never-built items follow the Future toggle.
   Fallback: without structures.json the old files (known.json, road_tunnels.json, pedestrian.json, stations_depth.json +
   ../geo/mrt_stations.geojson) are adapted into the same contract in memory (console.info). CONTRACT §3.4, §4, §5. */
import cfg, { DEV } from "./config.js?v=5";
import { esc, fmtNum, title, distM, bearing, clamp, deg, rad, ringCentroid } from "./util.js?v=5";

const C = window.Cesium;
const MODULE = "underground";
const LS_KEY = "sgtwin-underground";
const TRACK_BELOW_DEFAULT = 1.5;      // metres of track below the platform figure (structures.json defaults.track_below_platform_m)
const MIN_VISIBLE_D = 1.6;            // thin OSM pipes / cables are drawn at this diameter (schematic) so they stay visible
const LABEL_FONT = `600 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`;

/* Official line colours (same values as rail.js / profiles.json). */
const LINE = {
  NSL: ["#d42e12", "North South Line"], EWL: ["#009645", "East West Line"], "EWL-CG": ["#009645", "East West Line (Changi branch)"],
  NEL: ["#9900aa", "North East Line"], CCL: ["#fa9e0d", "Circle Line"], DTL: ["#005ec4", "Downtown Line"], TEL: ["#9d5b25", "Thomson-East Coast Line"],
  JRL: ["#0099aa", "Jurong Region Line"], CRL: ["#97c616", "Cross Island Line"], RTS: ["#1e7fd8", "RTS Link"], LRT: ["#748477", "LRT"],
};
const LINE_FILTER = ["NSL", "EWL", "NEL", "CCL", "DTL", "TEL", "CRL", "JRL", "RTS"];
const lineColour = code => LINE[code]?.[0] || (code && /LRT/i.test(code) ? LINE.LRT[0] : null);
const lineName = code => LINE[code]?.[1] || (code && /LRT/i.test(code) ? `${code} (LRT)` : code || null);

/* kind → label, panel toggle, fixed colour (rail kinds take the line colour) */
const KIND = {
  rail_tunnel:     { l: "MRT tunnel",                      ctl: "rail",     c: null },
  rail_station:    { l: "MRT station",                     ctl: "stations", c: null },
  rail_depot:      { l: "Underground depot",               ctl: "stations", c: "#6b7280" },
  future_rail:     { l: "Future rail tunnel",              ctl: "future",   c: null },
  road_tunnel:     { l: "Road tunnel",                     ctl: "road",     c: "#b8bec7" },
  sewer_tunnel:    { l: "Sewer tunnel (DTSS)",             ctl: "sewer",    c: "#8b5a2b" },
  cable_tunnel:    { l: "Cable tunnel / cable",            ctl: "cable",    c: "#e6c229" },
  water_tunnel:    { l: "Water tunnel / pipe / culvert",   ctl: "water",    c: "#2e86de" },
  utility_tunnel:  { l: "Utility tunnel (CST)",            ctl: "utility",  c: "#5b7fa6" },
  gas:             { l: "Gas pipeline",                    ctl: "gas",      c: "#f39c12" },
  cavern:          { l: "Cavern",                          ctl: "caverns",  c: "#a855f7" },
  shaft:           { l: "Shaft",                           ctl: "caverns",  c: "#c084fc" },
  other:           { l: "Underground structure",           ctl: "caverns",  c: "#8a8f98" },
  pedestrian_link: { l: "Pedestrian link",                 ctl: "ped",      c: "#d9c39a" },
};
const RAIL_KINDS = new Set(["rail_tunnel", "rail_station", "future_rail", "rail_depot"]);
const PROJ_KINDS = new Set(["rail_tunnel", "future_rail", "road_tunnel", "sewer_tunnel", "cable_tunnel", "water_tunnel", "utility_tunnel", "gas"]);
const BANDS = [{ to: -15, c: "#4ade80", l: "shallow, 0–15 m" }, { to: -40, c: "#38bdf8", l: "MRT band, 15–40 m" }, { to: -Infinity, c: "#f472b6", l: "deep, below 40 m" }];
const bandOf = d => d > -15 ? BANDS[0] : d > -40 ? BANDS[1] : BANDS[2];
const SRC = { published: "published", interpolated: "interpolated", default: "line default", osm_layer: "OSM layer tag", surface: "surface" };
const SRC_SHORT = { published: "published", interpolated: "interpolated", default: "default", osm_layer: "OSM layer", surface: "surface" };   // label rows
const GOV_RE = /data\.gov|lta\.gov|pub\.gov|ura\.gov|ema\.gov|jtc\.gov|mse\.gov|nlb\.gov|\.gov\.sg/;                              // Singapore government hosts
const LABEL_TIER_M = [3000, 800];      // camera height above ground: > 3 km tier 0 only · < 3 km tiers 0–1 · < 800 m every label (tier 2)
const SOURCE_TITLES = { mp2025: "URA Master Plan 2025 rail layers (data.gov.sg, Singapore Open Data Licence)", osm: "OpenStreetMap contributors (ODbL)", wikipedia: "Wikipedia (CC BY-SA 4.0)", wikidata: "Wikidata (CC0)", r2: "twin research register (docs/twin/UNDERGROUND_SOURCES.md)" };

/* ---------- state ---------- */
let T, scene, layerOn = false, ugOn = false, labelsOn = true, belowGround = false, autoOn = false, labelTier = 0;
const ctl = { rail: true, stations: true, road: true, sewer: true, cable: true, water: true, utility: true, gas: true, caverns: true, ped: true, future: true, bands: false, published: false, line: "all" };
const S = { list: [], byId: new Map(), defaults: {}, sources: [], xBy: new Map() };
const P = new Map();                    // primKey → { prim, kind, line, meta: [{ id, base, rep, pub, alpha }], styled }
const X = { shafts: null, labels: null, labelMeta: [], proj: [], projBuilt: false };
const stats = { source: "structures.json", structures: 0, drawn: {}, skipped: 0, surfaceSkipped: 0, stations: { published: 0, interpolated: 0, default: 0 }, tunnels: { published: 0, interpolated: 0, default: 0, osm_layer: 0 }, labels: 0, traces: 0, crossings: 0 };
const offs = [];                        // T.on unsubscribers
let lastPtr = null, postRenderFn = null;
const shapeCache = new Map();
const PIX_OFF = () => new C.Cartesian2(0, -10);

function loadCtl() { try { const v = JSON.parse(localStorage.getItem(LS_KEY) || "{}"); for (const k of Object.keys(ctl)) if (k in v && typeof v[k] === typeof ctl[k]) ctl[k] = v[k]; } catch {} if (ctl.line !== "all" && !LINE_FILTER.includes(ctl.line)) ctl.line = "all"; }
function saveCtl() { try { localStorage.setItem(LS_KEY, JSON.stringify(ctl)); } catch {} }
loadCtl();

/* ---------- small helpers ---------- */
/* ---------- ground model (TERRAIN CONTRACT 2026-12-25) ---------- */
/* The served terrain as rendered — T.geo.groundHeight (globe mesh where a fine tile exists, else the DEM grid, else 0): the camera
   floor, the below-ground test and the card's surface figure. When the served grid is the bare-earth estimate it is also the ground
   every structure hangs from. */
const demAt = (lon, lat) => { try { const h = T.geo?.groundHeight ? T.geo.groundHeight(lon, lat) : (T.terrain ? T.terrain.heightAt(lon, lat) : 0); return Number.isFinite(h) ? h : 0; } catch { return 0; } };
/* Is the served grid the bare-earth estimate? main.js says so (T.terrain.bare === true); terrain.json's own model word is the tie-break
   while a core without the flag serves a bare grid. Never assumed either way (CONTRACT: no module assumes surface or bare). */
const bareGrid = () => { const t = T?.terrain; return !!t && (t.bare === true || /bare/i.test(String(t.meta?.model || t.model || ""))); };
/* Which ground the structures hang from — "bare": the served bare-earth grid, T.geo.groundHeight directly · "core": a bare grid main.js
   offers beside a surface grid (T.geo.bareHeight) · "est": this module's opening of the surface DEM (fallback) · "flat": no DEM. */
const groundModel = () => bareGrid() ? "bare" : typeof T?.geo?.bareHeight === "function" ? "core" : T?.terrain?.heightAt ? "est" : "flat";   // T-safe: stats() may be polled before init
const GROUND_WORDS = { bare: "bare-earth terrain grid (T.geo.groundHeight)", core: "bare-earth grid (main.js bareHeight)", est: "client-side opening of the surface DEM, 150 m (est.)", flat: "flat (no DEM)" };
const groundModelName = () => GROUND_WORDS[groundModel()];
/* Fallback only (surface grid served): grey opening = erosion (min over a 150 m disc, 13 samples) then dilation (max of those minima
   over the same disc, 7 centres), so a bump narrower than ~300 m (a tower cluster) is removed while a hill wider than that survives.
   Short-circuit: where the DEM is within 3 m of its local minimum there is no bump to remove. Cached per ~20 m cell (one DEM pixel). */
const BARE_R_M = 150, BARE_CACHE = new Map();
const M_LON = 1 / (111320 * Math.cos(1.35 * Math.PI / 180)), M_LAT = 1 / 110574;      // degrees per metre around Singapore
const RING = n => Array.from({ length: n }, (_, i) => [Math.cos(i / n * Math.PI * 2), Math.sin(i / n * Math.PI * 2)]);
const EROSION_PTS = [[0, 0], ...RING(8).map(([x, y]) => [x * BARE_R_M, y * BARE_R_M]), ...RING(4).map(([x, y]) => [x * BARE_R_M / 2, y * BARE_R_M / 2])];
const DILATION_PTS = [[0, 0], ...RING(6).map(([x, y]) => [x * BARE_R_M, y * BARE_R_M])];
function openingAt(lon, lat) {
  const dem = T?.terrain?.heightAt; if (!dem) return demAt(lon, lat);
  const key = `${Math.round(lon / (20 * M_LON))},${Math.round(lat / (20 * M_LAT))}`;
  let h = BARE_CACHE.get(key); if (h !== undefined) return h;
  const d0 = dem(lon, lat);
  const erode = (x, y) => { let m = Infinity; for (const [dx, dy] of EROSION_PTS) { const v = dem(x + dx * M_LON, y + dy * M_LAT); if (v < m) m = v; } return m; };
  const e0 = erode(lon, lat);
  if (e0 >= d0 - 3) h = d0;                                                   // locally flat: nothing to remove
  else { h = -Infinity; for (const [dx, dy] of DILATION_PTS) { const v = dx === 0 && dy === 0 ? e0 : erode(lon + dx * M_LON, lat + dy * M_LAT); if (v > h) h = v; } h = Math.min(h, d0); }
  if (!Number.isFinite(h)) h = d0;
  BARE_CACHE.set(key, h); return h;
}
/* Every structure vertex, shaft, label and camera target hangs from this. */
function ground(lon, lat) {
  try {
    switch (groundModel()) {
      case "bare": case "flat": return demAt(lon, lat);                          // the served grid is the ground: nothing filtered on top of it
      case "core": { const h = T.geo.bareHeight(lon, lat); return Number.isFinite(h) ? h : demAt(lon, lat); }
      default: return openingAt(lon, lat);                                       // surface grid served: this module's bare-earth estimate
    }
  } catch { return demAt(lon, lat); }
}
const pos = (lon, lat, h) => C.Cartesian3.fromDegrees(lon, lat, h);
const css = (hex, a = 1) => { let c = null; try { c = C.Color.fromCssColorString(String(hex || "")); } catch {} if (!c) c = C.Color.fromCssColorString("#888888"); return a === 1 ? c : c.withAlpha(a); };
const fmtDepth = d => d == null || !Number.isFinite(+d) ? null : +d >= 0 ? "surface" : `−${fmtNum(-d, Math.abs(d) < 10 ? 1 : 0)} m`;
/* Depth-source words for tips, cards and search (srcWord) and label rows (srcShort). Take the STRUCTURE (preferred) or a bare
   depth_source string. A level the compiler DERIVED from a published vertical ordering (level_basis "derived": Dhoby Ghaut NSL −23 /
   CCL −26, Bugis EWL −13 …) is not a line default and says so; the four derived from an interpolated tunnel profile say that; a nominal
   placeholder (no source states the figure) says so; "line default" only for rail kinds, plain "default" for the rest. */
const derivedWord = s => s.depth_source === "interpolated" ? "derived from the tunnel profile ±" : "derived from published order ±";
const srcWord = s => {
  if (s && typeof s === "object") {
    if (s.level_basis === "derived") return derivedWord(s);
    if (s.nominal && s.depth_source === "default") return "nominal placeholder, no source";
    if (s.depth_source === "default" && !RAIL_KINDS.has(s.kind)) return "default";
    return SRC[s.depth_source] || s.depth_source || "unknown";
  }
  return SRC[s] || s || "unknown";
};
const srcShort = s => s && typeof s === "object" ? (s.level_basis === "derived" ? "derived ±" : s.nominal && s.depth_source === "default" ? "nominal" : SRC_SHORT[s.depth_source] || s.depth_source || "?") : (SRC_SHORT[s] || s || "?");
const trackBelow = () => Number.isFinite(S.defaults?.track_below_platform_m) ? S.defaults.track_below_platform_m : TRACK_BELOW_DEFAULT;
const statKey = s => (s === "published" || s === "interpolated" || s === "osm_layer") ? s : "default";
const baseColour = s => (s.kind === "rail_tunnel" || s.kind === "rail_station" || s.kind === "future_rail") ? (lineColour(s.line) || "#9aa3ad") : (KIND[s.kind]?.c || KIND.other.c);
const kindOn = kind => !!ctl[KIND[kind]?.ctl || "caverns"];
/* Rail line filter: rail kinds must match the chosen line (an unidentified segment with no line code hides too); other kinds ignore it. */
const lineOn = (kind, line, lines) => ctl.line === "all" || !RAIL_KINDS.has(kind) || (lines ? lines.includes(ctl.line) : line === ctl.line);
const chips = list => `<span class="p1-chips">${list.map(c => `<span class="p1-chip" style="display:inline-block;background:${esc(c.colour || "#888")};color:#fff;padding:0 6px;border-radius:999px;font-size:10px;font-weight:700;margin-right:4px" title="${esc(c.title || "")}">${esc(c.text)}</span>`).join("")}</span>`;
function labelColours() { const p = T.palette(); return { fill: css(p.text || (p.light ? "#0f141b" : "#e7eef7")), outline: (p.light ? C.Color.WHITE : C.Color.BLACK).withAlpha(0.9) }; }

/* Name → card title / subtitle (+ station name and code). Names follow underground_compile.py: "Bayfront station · Circle Line (CC34)",
   "Downtown Line tunnel · Bugis – Promenade · bore up", "DTSS Phase 1 North Tunnel (Kranji WRP to Changi WRP)". */
function nameParts(s) {
  const n = String(s.name || "").trim();
  if (s.kind === "rail_station") {
    const m = n.match(/^(.*?)\s+station\s*·\s*(.*?)\s*\(([A-Za-z]{2,3}\d*[A-Za-z]?)\)\s*$/);
    if (m) return { title: `${m[1]} station`, sub: `${m[2]} (${m[3]})`, stn: m[1], code: m[3] };
    const stn = n.replace(/\s+station.*$/i, ""); return { title: n, sub: lineName(s.line) || "", stn, code: null };
  }
  if (s.kind === "rail_tunnel" || s.kind === "future_rail") { const parts = n.split(" · "); if (parts.length >= 2) return { title: parts[1], sub: [parts[0], ...parts.slice(2)].join(" · ") }; }
  const i = n.indexOf(" ("); return i > 8 ? { title: n.slice(0, i), sub: n.slice(i + 2).replace(/\)\s*$/, "") } : { title: n, sub: "" };
}
const tipFor = s => `${nameParts(s).title}${s.kind === "rail_tunnel" && s.bore && s.bore !== "single" ? ` · bore ${s.bore}` : ""} · ${fmtDepth(s._rep)} (${srcWord(s)})${s.status !== "open" ? ` · ${s.status}` : ""}`;

/* ---------- geometry cleaning ---------- */
function dedupe(pts) { const out = []; for (const c of pts) { const l = out[out.length - 1]; if (!l || distM(l[0], l[1], c[0], c[1]) >= 0.75) out.push([c[0], c[1], c[2]]); else if (c[2] < l[2]) l[2] = c[2]; } return out; }
function dehairpin(pts) {      // a turn sharper than 120° between consecutive legs is a data artefact (and a mitre spike): drop the vertex
  if (pts.length < 3) return { pts, changed: false };
  const out = [pts[0]]; let changed = false;
  for (let i = 1; i < pts.length - 1; i++) {
    const a = bearing(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]), b = bearing(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]);
    let t = Math.abs(b - a) % 360; if (t > 180) t = 360 - t;
    if (t > 120) { changed = true; continue; } out.push(pts[i]);
  }
  out.push(pts[pts.length - 1]); return { pts: out, changed };
}
function cleanLine(coords) {
  let pts = dedupe(coords);
  for (let pass = 0; pass < 3; pass++) { const r = dehairpin(pts); pts = dedupe(r.pts); if (!r.changed) break; }
  if (pts.length < 2) return null;
  let len = 0; for (let i = 1; i < pts.length; i++) len += distM(pts[i - 1][0], pts[i - 1][1], pts[i][0], pts[i][1]);
  return len >= 2 ? { pts, len } : null;
}
function cleanRing(coords) { const pts = dedupe(coords); if (pts.length > 1 && distM(pts[0][0], pts[0][1], pts[pts.length - 1][0], pts[pts.length - 1][1]) < 0.75) pts.pop(); return pts.length >= 3 ? pts : null; }

/* ---------- cross-sections (cached, shared between instances) ---------- */
function circleShape(d, n) { const key = `c${d}:${n}`; let s = shapeCache.get(key); if (!s) { const r = d / 2; s = []; for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2; s.push(new C.Cartesian2(r * Math.cos(a), r * Math.sin(a))); } shapeCache.set(key, s); } return { shape: s, r: d / 2, text: `Ø ${fmtNum(d, 1)} m` }; }
function rectShape(w, h) { const key = `r${w}:${h}`; let s = shapeCache.get(key); if (!s) { s = [new C.Cartesian2(-w / 2, -h / 2), new C.Cartesian2(w / 2, -h / 2), new C.Cartesian2(w / 2, h / 2), new C.Cartesian2(-w / 2, h / 2)]; shapeCache.set(key, s); } return { shape: s, r: h / 2, text: `${fmtNum(w, 1)} × ${fmtNum(h, 1)} m box section` }; }
function sectionFor(s) {
  const k = s.kind, minor = s.klass === "minor", d = s.diameter_m, w = s.width_m, h = s.height_m;
  switch (k) {
    case "rail_tunnel": case "future_rail": return circleShape(d || 5.8, 16);
    case "road_tunnel": return rectShape(w || 12, h || 6);
    case "pedestrian_link": return rectShape(w || 4, h || 3);
    case "sewer_tunnel": return circleShape(d || 6, 12);
    case "cable_tunnel": return minor ? circleShape(Math.max(d || 0, MIN_VISIBLE_D), 8) : circleShape(d || 6, 12);
    case "water_tunnel": return s.sub === "culvert" ? rectShape(w || 2.4, h || 1.8) : minor ? circleShape(Math.max(d || 0, MIN_VISIBLE_D), 8) : circleShape(d || 3, 12);
    case "utility_tunnel": return minor ? circleShape(Math.max(d || 0, MIN_VISIBLE_D), 8) : rectShape(w || 8, h || 5);
    case "gas": return circleShape(Math.max(d || 0, MIN_VISIBLE_D), 8);
    default: return circleShape(d || 3, 10);
  }
}
const sectionKnown = s => !!(s.diameter_m || s.width_m || s.height_m);

/* ---------- geometry instances ---------- */
const VF = () => C.PerInstanceColorAppearance.VERTEX_FORMAT;
const attrs = col => ({ color: C.ColorGeometryInstanceAttribute.fromColor(col), show: new C.ShowGeometryInstanceAttribute(true) });
function enuAt(lon, lat, h, headingDeg) {
  const m = C.Transforms.eastNorthUpToFixedFrame(pos(lon, lat, h));
  if (headingDeg == null || !Number.isFinite(headingDeg)) return m;
  return C.Matrix4.multiplyByMatrix3(m, C.Matrix3.fromRotationZ(rad(90 - headingDeg)), new C.Matrix4());   // box x-axis → heading
}
function tubeInstance(s, col) {
  const cl = cleanLine(s.coords); if (!cl) return null;
  const sec = sectionFor(s); s._pts = cl.pts; s._len = cl.len; s._sec = sec.text;
  const positions = new Array(cl.pts.length);
  for (let i = 0; i < cl.pts.length; i++) { const p = cl.pts[i]; positions[i] = pos(p[0], p[1], ground(p[0], p[1]) + Math.min(p[2], -(sec.r + 0.5))); }   // whole tube stays below the surface (portal ramps included)
  return new C.GeometryInstance({ geometry: new C.PolylineVolumeGeometry({ polylinePositions: positions, shapePositions: sec.shape, cornerType: C.CornerType.BEVELED, vertexFormat: VF() }), attributes: attrs(col), id: s._pid });
}
function footprintInstance(s, col) {
  const ring = cleanRing(s.coords); if (!ring) return null;
  const c = ringCentroid(ring), g = ground(c[0], c[1]), depth = s.coords[0][2];
  const h = s.height_m || (s.kind === "rail_station" ? 9 : 12);
  const bottom = g + depth - (s.kind === "rail_station" ? trackBelow() : 0), top = Math.max(bottom + 1, Math.min(bottom + h, g - 0.5));
  s._top = top; s._len = s.length_m || null;
  const flat = []; for (const p of ring) flat.push(p[0], p[1]);
  return new C.GeometryInstance({ geometry: C.PolygonGeometry.fromPositions({ positions: C.Cartesian3.fromDegreesArray(flat), height: bottom, extrudedHeight: top, vertexFormat: VF() }), attributes: attrs(col), id: s._pid });
}
function boxInstance(lon, lat, hCentre, dims, headingDeg, col, id) {
  return new C.GeometryInstance({ geometry: C.BoxGeometry.fromDimensions({ dimensions: new C.Cartesian3(dims[0], dims[1], dims[2]), vertexFormat: VF() }), modelMatrix: enuAt(lon, lat, hCentre, headingDeg), attributes: attrs(col), id });
}
function ellipsoidInstance(lon, lat, hCentre, radii, col, id) {
  return new C.GeometryInstance({ geometry: new C.EllipsoidGeometry({ radii: new C.Cartesian3(radii[0], radii[1], radii[2]), stackPartitions: 12, slicePartitions: 16, vertexFormat: VF() }), modelMatrix: enuAt(lon, lat, hCentre, null), attributes: attrs(col), id });
}
function cylinderInstance(lon, lat, hCentre, length, radius, col, id) {
  return new C.GeometryInstance({ geometry: new C.CylinderGeometry({ length, topRadius: radius, bottomRadius: radius, slices: 16, vertexFormat: VF() }), modelMatrix: enuAt(lon, lat, hCentre, null), attributes: attrs(col), id });
}
/* Cavern sizes: from the data when given, else a schematic hint by type (the card says "size schematic"). */
function cavernSize(s) {
  const n = String(s.name || "").toLowerCase();
  if (/jurong rock|hydrocarbon/.test(n)) return { box: [s.length_m || 340, 120, s.height_m || 27], hint: "five 340 m galleries drawn as one block" };
  if (s.length_m || s.width_m || s.height_m) return { box: [s.length_m || 80, s.width_m || 30, s.height_m || 15], hint: "size from the data where given" };
  if (/reservoir/.test(n)) return { box: [70, 45, 10], hint: "service reservoir, schematic size" };
  if (/ammunition|military|science city|proposal/.test(n)) return { ellipsoid: [90, 60, 25], hint: "schematic size" };
  if (/battlebox|bunker|tunnels|command/.test(n)) return { box: [40, 18, 5], hint: "schematic size" };
  return { box: [60, 40, 12], hint: "schematic size" };
}
/* Heading of the nearest tunnel vertex pair of the same line (for point-only stations). */
function railHeadingAt(lon, lat, line) {
  let best = Infinity, hd = null;
  for (const t of S.list) {
    if (t.kind !== "rail_tunnel" || (line && t.line !== line)) continue;
    const c = t.coords; for (let i = 0; i < c.length; i++) { const d = distM(lon, lat, c[i][0], c[i][1]); if (d < best) { best = d; const j = i + 1 < c.length ? i + 1 : i - 1; if (j >= 0) hd = bearing(c[Math.min(i, j)][0], c[Math.min(i, j)][1], c[Math.max(i, j)][0], c[Math.max(i, j)][1]); } }
  }
  return best < 1500 ? hd : null;
}
function pointInstance(s, col) {
  const [lon, lat, depth] = s.coords[0]; if (!(depth < 0)) return null;      // surface facilities are utilities.js's
  const g = ground(lon, lat), k = s.kind;
  if (k === "shaft") { const len = Math.max(2, -depth - 0.3); s._top = g - 0.3; return cylinderInstance(lon, lat, g - 0.3 - len / 2, len, s.diameter_m ? s.diameter_m / 2 : 4, col, s._pid); }
  if (k === "rail_station") { const dims = [s.length_m || 140, s.width_m || 22, s.height_m || 9]; const bottom = g + depth - trackBelow(); s._top = Math.min(bottom + dims[2], g - 0.5); return boxInstance(lon, lat, bottom + dims[2] / 2, dims, railHeadingAt(lon, lat, s.line), col, s._pid); }
  if (k === "cavern") { const sz = cavernSize(s); s._sizeHint = sz.hint; return sz.ellipsoid ? ellipsoidInstance(lon, lat, g + depth, sz.ellipsoid, col, s._pid) : boxInstance(lon, lat, g + depth, sz.box, null, col, s._pid); }
  if (k === "rail_depot") return boxInstance(lon, lat, g + depth, [s.length_m || 400, s.width_m || 160, s.height_m || 14], null, col, s._pid);
  return boxInstance(lon, lat, g + depth, [s.length_m || 40, s.width_m || 30, s.height_m || 8], null, col, s._pid);
}

/* ---------- data ---------- */
function prepare(data) {
  S.defaults = data.defaults || {}; S.sources = Array.isArray(data.sources) ? data.sources : [];
  const list = [];
  for (const s of data.structures || []) {
    if (!s || !Array.isArray(s.coords) || !s.coords.length || !s.id) continue;
    if (!KIND[s.kind]) s.kind = "other";
    s.coords = s.coords.map(c => [+c[0], +c[1], Number.isFinite(+c[2]) ? +c[2] : 0]).filter(c => Number.isFinite(c[0]) && Number.isFinite(c[1]));
    if (!s.coords.length) continue;
    if (s.geometry !== "line" && s.geometry !== "polygon") s.geometry = s.coords.length > 1 && s.geometry === "polygon" ? "polygon" : s.coords.length > 1 ? "line" : "point";
    s.surface = !!s.surface || (s.geometry === "point" && !(s.coords[0][2] < 0));
    if (s.geometry === "polygon") { const c = ringCentroid(s.coords); s._mid = [c[0], c[1], s.coords[0][2]]; } else s._mid = s.coords[Math.floor(s.coords.length / 2)];
    s._rep = s._mid[2]; let mn = 0, mx = -Infinity; for (const c of s.coords) { if (c[2] < mn) mn = c[2]; if (c[2] > mx) mx = c[2]; } s._min = mn; s._max = mx;
    s._pub = s.depth_source === "published";
    s._pid = { module: MODULE, kind: s.kind, key: s.id, tip: tipFor(s) };
    s._hay = `${s.name || ""} ${s.line || ""} ${lineName(s.line) || ""} ${s.operator || ""} ${s.sub || ""} ${s.ref || ""} ${s.id}`.toLowerCase();
    list.push(s); S.byId.set(s.id, s);
  }
  S.list = list; stats.structures = list.length;
}
function indexCrossings(x) {
  S.xBy.clear(); const xs = Array.isArray(x?.crossings) ? x.crossings : [];
  for (const c of xs) { if (!c?.a || !c?.b) continue; (S.xBy.get(c.a) || S.xBy.set(c.a, []).get(c.a)).push(c); (S.xBy.get(c.b) || S.xBy.set(c.b, []).get(c.b)).push(c); }
  stats.crossings = xs.length;
}
/* Fallback: the stage-1 files adapted into the contract (schematic polylines, point stations) — only when structures.json is missing. */
async function loadLegacy(ug) {
  console.info("[underground] structures.json not found — drawing the old schematic files (known.json, road_tunnels.json, pedestrian.json, stations_depth.json); run pipeline/twin/underground_compile.py for the unified 3-D contract");
  const [known, roads, ped, depths, stations] = await Promise.all([
    T.data.json(`${ug}/known.json`).catch(() => []), T.data.json(`${ug}/road_tunnels.json`).catch(() => ({ features: [] })), T.data.json(`${ug}/pedestrian.json`).catch(() => ({ features: [] })),
    T.data.json(`${ug}/stations_depth.json`).catch(() => ({})), T.data.geojson("../geo/mrt_stations.geojson").catch(() => ({ features: [] }))]);
  const KMAP = { water_pipeline: "water_tunnel", gas_pipeline: "gas", services_tunnel: "utility_tunnel", substation: "other", power_plant: "other", reservoir: "other", water_plant: "other", gas_terminal: "other" };
  const out = [], base = { operator: null, line: null, bore: null, width_m: null, height_m: null, diameter_m: null, notes: null, klass: "major", sub: null };
  for (const it of Array.isArray(known) ? known : []) {
    const kind = KMAP[it.kind] || (KIND[it.kind] ? it.kind : "other"), d = Number.isFinite(it.depth_m) ? it.depth_m : 0, coords = (it.coords || []).map(c => [c[0], c[1], d]); if (!coords.length) continue;
    out.push({ ...base, id: `known:${it.id}`, kind, name: it.name, operator: it.operator || null, line: it.line_code || null, status: it.status || "open", opened: it.opened || null, geometry: coords.length > 1 ? "line" : "point", coords, diameter_m: it.diameter_m || null,
      depth_source: d < 0 ? "published" : "default", confidence: it.confidence || "low", approx: it.approx !== false, sources: it.sources || [], notes: it.notes || null, sub: KMAP[it.kind] ? it.kind : null, surface: d >= 0 && coords.length === 1, length_m: it.length_km ? it.length_km * 1000 : null });
  }
  const linesOf = g => g?.type === "MultiLineString" ? g.coordinates : g?.type === "LineString" ? [g.coordinates] : [];
  (roads?.features || []).forEach((f, fi) => { const p = f.properties || {}, d = Number.isFinite(p.depth_m) ? p.depth_m : -12;
    linesOf(f.geometry).forEach((ln, i) => { if (ln.length < 2) return; out.push({ ...base, id: `road:${p.name || p.ref || "tunnel"}:${fi}:${i}`, kind: "road_tunnel", name: p.name || p.ref || "Road tunnel", status: "open", opened: p.opened || null, geometry: "line", coords: ln.map(c => [c[0], c[1], d]), width_m: 12, height_m: 6,
      depth_source: p.depth_source === "osm_layer" ? "osm_layer" : "default", confidence: p.depth_source === "osm_layer" ? "medium" : "low", approx: true, sources: ["osm"], ref: p.ref || null }); }); });
  for (const f of ped?.features || []) { const p = f.properties || {}; if (!(p.depth_m < 0) || p.kind === "building_passage") continue;
    linesOf(f.geometry).forEach((ln, i) => { if (ln.length < 2) return; out.push({ ...base, id: `ped:${p.id || i}:${i}`, kind: "pedestrian_link", name: p.name || `${title(String(p.kind || "underpass"))} (unnamed)`, status: "open", opened: null, geometry: "line", coords: ln.map(c => [c[0], c[1], p.depth_m]), width_m: 4, height_m: 3,
      depth_source: p.layer != null ? "osm_layer" : "default", confidence: "low", approx: true, sources: ["osm"], klass: "minor", sub: p.kind || null }); }); }
  const idx = new Map();
  for (const f of stations?.features || []) { const n = f.properties?.name, g = f.geometry, rings = g?.type === "Polygon" ? g.coordinates : g?.type === "MultiPolygon" ? g.coordinates.flat() : []; if (!n || !rings.length) continue; const c = ringCentroid(rings[0]); const e = idx.get(n) || { pts: [], lines: [] }; e.pts.push(c); e.lines.push(...(f.properties.lines || [])); idx.set(n, e); }
  for (const [name, d] of Object.entries(depths || {})) {
    const st = idx.get(name); if (!st) continue; const lon = st.pts.reduce((a, p) => a + p[0], 0) / st.pts.length, lat = st.pts.reduce((a, p) => a + p[1], 0) / st.pts.length;
    const known = Number.isFinite(d.depth_m), code = d.line || st.lines[0]?.code || null, ln = st.lines.find(l => l.code === code) || st.lines[0];
    out.push({ ...base, id: `station:${code || "x"}:${name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`, kind: "rail_station", name: `${name} station · ${ln?.name || code || "MRT"}`, line: code, status: "open", opened: null, geometry: "point", coords: [[lon, lat, known ? d.depth_m : -20]], width_m: 22, height_m: 9, length_m: 140,
      depth_source: known ? "published" : "default", confidence: d.confidence || (known ? "medium" : "low"), approx: !known, sources: [...(d.source ? [d.source] : []), "mp2025"], notes: d.note || null, interchange: [...new Set(st.lines.map(l => l.code))] });
  }
  return { v: 0, built: null, sources: [{ id: "mp2025", title: SOURCE_TITLES.mp2025 }, { id: "osm", title: SOURCE_TITLES.osm }], defaults: { track_below_platform_m: TRACK_BELOW_DEFAULT }, structures: out };
}

/* ---------- build ---------- */
function build() {
  const groups = new Map();
  for (const s of S.list) {
    if (s.surface) { stats.surfaceSkipped++; continue; }
    const alpha = s.kind === "future_rail" ? 0.55 : 1, col = css(baseColour(s), alpha);
    let inst = null;
    try { inst = s.geometry === "line" ? tubeInstance(s, col) : s.geometry === "polygon" ? footprintInstance(s, col) : pointInstance(s, col); }
    catch (e) { if (DEV) console.warn("[underground] geometry skipped", s.id, e?.message); }
    if (!inst) { stats.skipped++; continue; }
    const rail = RAIL_KINDS.has(s.kind), key = rail ? `${s.kind}:${s.line || "?"}` : s.kind;
    let g = groups.get(key); if (!g) { g = { key, kind: s.kind, line: rail ? (s.line || null) : null, translucent: s.kind === "future_rail", inst: [], meta: [], styled: STYLE_NONE }; groups.set(key, g); }
    g.inst.push(inst); g.meta.push({ id: s._pid, base: col, rep: s._rep, pub: s._pub, alpha, planned: s.status === "planned" });
    s._drawn = true; stats.drawn[s.kind] = (stats.drawn[s.kind] || 0) + 1;
    if (s.kind === "rail_station") stats.stations[statKey(s.depth_source) === "osm_layer" ? "default" : statKey(s.depth_source)]++;
    else if (s.geometry === "line") stats.tunnels[statKey(s.depth_source)]++;
  }
  for (const g of groups.values()) {
    g.prim = new C.Primitive({ geometryInstances: g.inst, appearance: new C.PerInstanceColorAppearance({ closed: true, translucent: g.translucent }), asynchronous: true, allowPicking: true, show: false });
    scene.primitives.add(g.prim); g.inst = null; P.set(g.key, g);
  }
}
function addLabel(text, lon, lat, h, { kind, line = null, lines = null, far = 7000, key = null, tier = 1, planned = false }) {
  if (!X.labels) { X.labels = new C.LabelCollection({ scene }); scene.primitives.add(X.labels); X.labels.show = false; }
  const lc = labelColours();
  const l = X.labels.add({ position: pos(lon, lat, h), text, font: LABEL_FONT, fillColor: lc.fill, outlineColor: lc.outline, outlineWidth: 4, style: C.LabelStyle.FILL_AND_OUTLINE, pixelOffset: PIX_OFF(),
    verticalOrigin: C.VerticalOrigin.BOTTOM, horizontalOrigin: C.HorizontalOrigin.CENTER, disableDepthTestDistance: Number.POSITIVE_INFINITY,
    distanceDisplayCondition: new C.DistanceDisplayCondition(0, far), scaleByDistance: new C.NearFarScalar(600, 1, far, 0.55), show: false, id: key ? S.byId.get(key)?._pid : undefined });
  X.labelMeta.push({ l, kind, line, lines, tier, planned }); stats.labels++;
}
/* Station shaft lines (platform box → surface; faint when the depth is a default) + one label per station naming every line's depth. */
function buildStationExtras() {
  const inst = [], byName = new Map();
  for (const s of S.list) {
    if (s.kind !== "rail_station" || !s._drawn) continue;
    const [lon, lat] = s._mid, g = ground(lon, lat), depth = s._rep, col = css(baseColour(s), s._pub ? 1 : 0.45), top = Number.isFinite(s._top) ? s._top : g + depth;
    try { inst.push(new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions: [pos(lon, lat, top), pos(lon, lat, g - 0.2)], width: s._pub ? 3 : 2, vertexFormat: C.PolylineColorAppearance.VERTEX_FORMAT }), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col) }, id: s._pid })); } catch {}
    const np = nameParts(s), e = byName.get(np.stn) || { lon: 0, lat: 0, n: 0, rows: [], lines: [], codes: new Set(), minDepth: 0, key: s.id };
    e.lon += lon; e.lat += lat; e.n++; e.rows.push(`${np.code || s.line || ""} ${fmtDepth(depth)} (${srcShort(s)})${s.status === "planned" ? " planned" : s.status !== "open" ? " u/c" : ""}`.trim()); e.lines.push(s.line);
    if (s.line) e.codes.add(s.line); for (const c of (Array.isArray(s.interchange) ? s.interchange : [])) if (c) e.codes.add(c);
    if (depth < e.minDepth) e.minDepth = depth; byName.set(np.stn, e);
  }
  if (inst.length) { X.shafts = new C.Primitive({ geometryInstances: inst, appearance: new C.PolylineColorAppearance({ translucent: true }), asynchronous: true, allowPicking: true, show: false }); scene.primitives.add(X.shafts); }
  for (const [stn, e] of byName) { const lon = e.lon / e.n, lat = e.lat / e.n; addLabel(`${stn}\n${e.rows.join("\n")}`, lon, lat, ground(lon, lat) + e.minDepth, { kind: "rail_station", lines: e.lines, far: 12000, key: e.key, tier: e.codes.size >= 2 ? 0 : 1 }); }   // interchanges label from the island
}
/* Tunnel labels: one per rail station pair (bore up / single), the longest piece per named road / future tunnel, every named major
   tunnel, cavern and shaft, published pedestrian links. Minor OSM pipes / culverts / cables have hover tips only.
   Tiers (camera height above ground): 0 = named non-rail structures (DTSS, cable tunnels, CST, caverns, shafts, depots, gas),
   1 = road / future tunnel names (< 3 km), 2 = rail segments + pedestrian links (< 800 m). Stations: interchanges 0, the rest 1. */
function buildLabels() {
  const longest = new Map();
  for (const s of S.list) if (s._drawn && (s.kind === "road_tunnel" || s.kind === "future_rail")) { const k = `${s.kind}:${s.line || ""}:${s.name}`; const cur = longest.get(k); if (!cur || (s._len || 0) > (cur._len || 0)) longest.set(k, s); }
  const longestSet = new Set(longest.values());
  for (const s of S.list) {
    if (!s._drawn) continue; const k = s.kind, m = s._mid;
    if (k === "rail_station") continue;
    if (k === "rail_tunnel") { if (s.bore === "down") continue; addLabel(`${s.line || "rail"} ${fmtDepth(m[2])} (${srcShort(s)})`, m[0], m[1], ground(m[0], m[1]) + m[2], { kind: k, line: s.line, far: 4500, key: s.id, tier: 2 }); continue; }
    if (k === "future_rail") { if (!longestSet.has(s)) continue; addLabel(`${s.line || "future rail"} ${fmtDepth(m[2])} (${srcShort(s)}) · ${s.status === "planned" ? "planned" : "u/c"}`, m[0], m[1], ground(m[0], m[1]) + m[2], { kind: k, line: s.line, far: 9000, key: s.id, tier: 1, planned: s.status === "planned" }); continue; }
    if (k === "road_tunnel") { if (!longestSet.has(s) || !((s._len || 0) >= 300) || !s.name || /^road tunnel$/i.test(s.name)) continue; }
    else if (k === "pedestrian_link") { if (!s._pub) continue; }
    else if ((k === "water_tunnel" || k === "cable_tunnel" || k === "utility_tunnel") && s.klass === "minor") continue;
    const np = nameParts(s);
    addLabel(`${np.title.slice(0, 48)} ${fmtDepth(m[2])} (${srcShort(s)})${s.status === "planned" ? " · planned" : ""}`, m[0], m[1], ground(m[0], m[1]) + Math.min(m[2], -1), { kind: k, far: k === "road_tunnel" ? 7000 : 9000, key: s.id, tier: k === "road_tunnel" ? 1 : k === "pedestrian_link" ? 2 : 0, planned: s.status === "planned" });
  }
}
/* Dashed surface traces of the major tunnels — built on first use (camera below ground in Underground mode). */
function buildTraces() {
  if (X.projBuilt) return; X.projBuilt = true;
  let ok = false; try { ok = C.GroundPolylinePrimitive.isSupported(scene); } catch {}
  if (!ok) return;
  const groups = new Map();
  for (const s of S.list) {
    if (!s._drawn || !s._pts || !PROJ_KINDS.has(s.kind) || s.klass === "minor") continue;
    const rail = RAIL_KINDS.has(s.kind), key = rail ? `${s.kind}:${s.line || "?"}` : s.kind;
    let g = groups.get(key); if (!g) { g = { kind: s.kind, line: rail ? (s.line || null) : null, colour: baseColour(s), inst: [] }; groups.set(key, g); }
    const flat = []; for (const p of s._pts) flat.push(p[0], p[1]);
    try { g.inst.push(new C.GeometryInstance({ geometry: new C.GroundPolylineGeometry({ positions: C.Cartesian3.fromDegreesArray(flat), width: 2.5 }), id: s._pid })); } catch {}
  }
  for (const g of groups.values()) {
    if (!g.inst.length) continue;
    try {
      const prim = new C.GroundPolylinePrimitive({ geometryInstances: g.inst, appearance: new C.PolylineMaterialAppearance({ material: C.Material.fromType("PolylineDash", { color: css(g.colour, 0.9), gapColor: C.Color.TRANSPARENT, dashLength: 12 }) }), asynchronous: true, allowPicking: false, show: false });
      scene.primitives.add(prim); X.proj.push({ prim, kind: g.kind, line: g.line }); stats.traces += g.inst.length;
    } catch (e) { if (DEV) console.warn("[underground] traces skipped", e?.message); }
  }
  applyVisibility();
}

/* ---------- visibility + in-place restyle ---------- */
function applyVisibility() {
  const base = layerOn, ug = ugOn;
  for (const g of P.values()) g.prim.show = base && kindOn(g.kind) && lineOn(g.kind, g.line);
  if (X.shafts) X.shafts.show = base && ug && ctl.stations;
  if (X.labels) { X.labels.show = base && ug && labelsOn; if (X.labels.show) for (const m of X.labelMeta) m.l.show = m.tier <= labelTier && kindOn(m.kind) && lineOn(m.kind, m.line, m.lines) && (ctl.future || !m.planned); }
  for (const t of X.proj) t.prim.show = base && ug && belowGround && kindOn(t.kind) && lineOn(t.kind, t.line);
}
/* Per-instance restyle key: depth-band tint · published-only filter · Future toggle (planned, never-built items of any kind hide with it). */
const styleKey = () => `${ctl.bands}|${ctl.published}|${ctl.future}`, STYLE_NONE = "false|false|true";
const isShown = s => layerOn && !!s._drawn && kindOn(s.kind) && lineOn(s.kind, s.line) && (!ctl.published || s._pub) && (ctl.future || s.status !== "planned");
/* Label tier for a camera height above ground, with 15 % hysteresis so a hovering camera does not flicker labels. */
const tierFor = agl => agl > LABEL_TIER_M[0] * (labelTier > 0 ? 1.15 : 1) ? 0 : agl > LABEL_TIER_M[1] * (labelTier > 1 ? 1.15 : 1) ? 1 : 2;
function restyle() {
  const key = styleKey(); let pending = false; for (const g of P.values()) if (g.styled !== key) pending = true;
  if (!pending || postRenderFn) return;
  postRenderFn = () => applyRestyle(); scene.postRender.addEventListener(postRenderFn);
}
function applyRestyle() {          // runs after each frame until every primitive is ready and recoloured, then unhooks itself
  const key = styleKey(); let done = true;
  for (const g of P.values()) {
    if (g.styled === key) continue;
    if (!g.prim.ready) { done = false; continue; }
    for (const m of g.meta) {
      let a = null; try { a = g.prim.getGeometryInstanceAttributes(m.id); } catch { a = null; } if (!a) continue;
      const col = ctl.bands ? css(bandOf(m.rep).c, m.alpha) : m.base;
      a.color = C.ColorGeometryInstanceAttribute.toValue(col, a.color);
      a.show = C.ShowGeometryInstanceAttribute.toValue((!ctl.published || m.pub) && (ctl.future || !m.planned), a.show);
    }
    g.styled = key;
  }
  if (done && postRenderFn) { scene.postRender.removeEventListener(postRenderFn); postRenderFn = null; }
}
function recolourLabels() { if (!X.labels) return; const lc = labelColours(); for (let i = 0; i < X.labels.length; i++) { const l = X.labels.get(i); l.fillColor = lc.fill; l.outlineColor = lc.outline; } }

/* ---------- picking + cards ---------- */
function onPointerDown(e) { lastPtr = { x: e.offsetX, y: e.offsetY }; }
/* The vertex nearest the clicked 3-D point (scene.pickPosition on the tube), else the structure's middle vertex. */
function pickedVertex(s) {
  let v = s._mid, how = "mid";
  try {
    if (lastPtr && scene.pickPositionSupported) {
      const p = scene.pickPosition(new C.Cartesian2(lastPtr.x, lastPtr.y));
      if (p) { const c = C.Cartographic.fromCartesian(p), lon = deg(c.longitude), lat = deg(c.latitude); let bd = Infinity, bv = null;
        for (const q of s.coords) { const d = distM(lon, lat, q[0], q[1]); if (d < bd) { bd = d; bv = q; } }
        if (bv && bd < 80) { v = bv; how = "click"; } }
    }
  } catch {}
  return { v, how };
}
function approxReason(s) {
  const r = [];
  if (s.level_basis === "derived") r.push(s.depth_source === "interpolated" ? "level read off the line's interpolated tunnel profile (±), not a published depth" : "level derived from the published vertical ordering of the lines at this station (which is above which), not a published depth");
  else if (s.nominal && s.depth_source === "default") r.push("nominal placeholder: no source states this depth");
  else if (s.depth_source === "default") r.push(RAIL_KINDS.has(s.kind) ? "depth is the line default, not a published figure" : "depth is a default for this kind, not a published figure"); else if (s.depth_source === "interpolated") r.push("depth interpolated between published points"); else if (s.depth_source === "osm_layer") r.push("depth from the OpenStreetMap layer tag (schematic)");
  if (s.confidence === "low") r.push("low confidence (inferred alignment or uncited figure)");
  if (s.approx && !r.length) r.push("schematic alignment, not a survey");
  return r.join(" · ") || "not a survey";
}
function badgesFor(s) {
  const b = [], src = (s.sources || []).join(" ").toLowerCase();
  if (s._pub) { const gov = GOV_RE.test(src); b.push({ text: "published", kind: gov ? "official" : "", title: gov ? "depth figure from a Singapore government publication (LTA / PUB / NLB… — see sources)" : "depth figure from a non-government publication (Wikipedia, press, engineering papers — see sources); not a government survey" }); }
  if (s.level_basis === "derived") b.push({ text: "derived", kind: "approx", title: approxReason(s) });
  if (src.includes("mp2025") || GOV_RE.test(src)) b.push({ text: "official", kind: "official", title: "alignment / facts from a Singapore government source (URA Master Plan 2025, LTA, PUB…)" });
  if (/\bosm\b|openstreetmap/.test(src) || /^(water|ped|road|cable|pipe):/.test(s.id)) b.push({ text: "OSM", kind: "osm", title: "OpenStreetMap geometry (ODbL)" });
  if (/wikipedia|wikidata/.test(src)) b.push({ text: "wiki", kind: "", title: "facts from Wikipedia (CC BY-SA 4.0) / Wikidata (CC0)" });
  if ((s.approx || !s._pub || s.confidence === "low") && s.level_basis !== "derived") b.push({ text: "approx", kind: "approx", title: approxReason(s) });   // the "derived" chip above already carries the approx class + reason
  if (s.status === "construction") b.push({ text: "u/c", kind: "", title: s.status_detail || "under construction" }); else if (s.status === "planned") b.push({ text: "planned", kind: "", title: s.status_detail || "planned, not built" });
  return b;
}
function sectionText(s) {
  if (s.geometry !== "line") return s.kind === "rail_station" ? `${fmtNum(s.width_m || 22)} × ${fmtNum(s.length_m || 140)} × ${fmtNum(s.height_m || 9)} m box (schematic hint, not measured)` : s.kind === "cavern" ? `${s._sizeHint || "schematic size"}` : null;
  const t = s._sec || sectionFor(s).text; return sectionKnown(s) ? t : `${t} — size not published (drawn schematic)`;
}
function alignmentText(s) {
  const src = (s.sources || []).join(" ").toLowerCase(); const bits = [];
  if (src.includes("mp2025") || /mrt_lines|master plan/.test(src)) bits.push("official URA Master Plan 2025 rail layer (plan view)");
  else if (/\bosm\b|openstreetmap/.test(src) || /^(water|ped|road|cable|pipe):/.test(s.id)) bits.push("OpenStreetMap ways");
  else bits.push("hand-digitised from published descriptions (schematic)");
  bits.push(`depth ${srcWord(s)}${s.inherited_from ? ` (from research item ${s.inherited_from})` : ""}`);
  return bits.join(" · ");
}
function sourcesHtml(s) {
  const items = (s.sources || []).map(u => { const k = String(u); if (SOURCE_TITLES[k]) return esc((S.sources.find(x => x.id === k) || {}).title || SOURCE_TITLES[k]); if (/^https?:\/\//.test(k)) return `<a href="${esc(k)}" target="_blank" rel="noopener">${esc(k.replace(/^https?:\/\/(www\.)?/, "").slice(0, 72))}</a>`; return esc(k); });
  const uniq = [...new Set(items)];
  const attr = []; const src = (s.sources || []).join(" ").toLowerCase();
  if (src.includes("wikipedia")) attr.push("Wikipedia text CC BY-SA 4.0"); if (src.includes("wikidata")) attr.push("Wikidata CC0"); if (/\bosm\b|openstreetmap/.test(src) || /^(water|ped|road|cable|pipe):/.test(s.id)) attr.push("© OpenStreetMap contributors, ODbL");
  return (s.notes ? `<p>${esc(s.notes)}</p>` : "") + (uniq.length ? `<ul class="src-list">${uniq.map(x => `<li>${x}</li>`).join("")}</ul>` : "") + (attr.length ? `<p class="muted">${esc(attr.join(" · "))}</p>` : "");
}
function crossingSection(s, xs) {
  const sorted = [...xs].sort((a, b) => (a.separation_m ?? 999) - (b.separation_m ?? 999)).slice(0, 10), rows = [];
  for (const x of sorted) {
    const meA = x.a === s.id, otherId = meA ? x.b : x.a, o = S.byId.get(otherId);
    const oName = o ? nameParts(o).title : (Array.isArray(x.names) ? x.names[meA ? 1 : 0] : otherId) || otherId;
    const myDepth = meA ? x.depth_a : x.depth_b, oDepth = meA ? x.depth_b : x.depth_a;
    const rel = x.type === "parallel" ? "runs alongside" : x.above === (meA ? "a" : "b") ? "passes over" : "passes under";
    const oKind = KIND[o?.kind || (Array.isArray(x.kinds) ? x.kinds[meA ? 1 : 0] : "")]?.l || "";
    rows.push([oName, `${rel}${oKind ? ` the ${oKind.toLowerCase()}` : ""} · ${fmtNum(x.separation_m)} m apart (${fmtDepth(myDepth)} vs ${fmtDepth(oDepth)})${x.confidence ? ` · ${esc(x.confidence)}` : ""}${o ? ` · <a href="#" data-ug-look="${esc(otherId)}">look</a>` : ""}`, { html: true }]);
  }
  const more = xs.length > rows.length ? `<p class="muted">${xs.length - rows.length} more — the Underground tools list every crossing.</p>` : "";
  return { id: "crossings", title: `Crosses ${xs.length} other structure${xs.length === 1 ? "" : "s"}`, badge: { text: "approx", kind: "approx", title: "plan-view intersections of schematic alignments; separation = difference of the two depth figures" }, rows,
    html: more + `<p class="muted">Separation is the difference between two depth figures (published, interpolated or default) where the alignments cross — not a survey.</p>` };
}
function cardFor(s, at) {
  const kind = KIND[s.kind] || KIND.other, np = nameParts(s), { v, how } = at || { v: s._mid, how: "mid" }, g = ground(v[0], v[1]), dem = demAt(v[0], v[1]);
  const inter = (Array.isArray(s.interchange) ? s.interchange : []).filter(l => l && l !== s.line);
  const len = s._len || s.length_m || null;
  const rows = [
    ["Kind", `${kind.l}${s.sub && s.sub !== "cavern" && s.sub !== s.kind ? ` · ${title(String(s.sub).replace(/_/g, " "))}` : ""}${s.klass === "minor" && s.geometry === "line" ? " (minor)" : ""}`],
    ["Line", s.line ? chips([{ text: s.line, colour: lineColour(s.line) || "#888", title: lineName(s.line) || s.line }]) : null, { html: true }],
    ["Bore", s.bore === "up" || s.bore === "down" ? `${s.bore} track (one of two bores)` : s.bore === "single" ? "single bore" : null],
    ["Operator", s.operator],
    [how === "click" ? "Depth at the click" : "Depth (mid-point)", `${fmtDepth(v[2])} below ground · ${srcWord(s)} · confidence ${s.confidence || "?"}`],
    ["Depth along it", Number.isFinite(s._min) && Number.isFinite(s._max) && Math.abs(s._min - s._max) >= 0.5 ? `${fmtDepth(s._max)} to ${fmtDepth(s._min)}` : null],
    ["Published range", Array.isArray(s.depth_range_m) && s.depth_range_m.length === 2 ? `${fmtDepth(s.depth_range_m[0])} to ${fmtDepth(s.depth_range_m[1])}` : null],
    ["Ground here", groundText(dem, g), { html: true }],
    ["Section", sectionText(s)],
    ["Length", len ? (len >= 1000 ? `${fmtNum(len / 1000, 1)} km` : `${fmtNum(len)} m`) : null],
    ["Opened", s.opened],
    ["Status", `${title(String(s.status || "open"))}${s.status_detail && s.status_detail !== "operating" ? ` · ${s.status_detail}` : ""}`],
    ["Stacked platforms", s.stacked ? "yes (published)" : null],
    ["Interchange with", inter.length ? chips(inter.map(l => ({ text: l, colour: lineColour(l) || "#888", title: lineName(l) || l }))) : null, { html: true }],
    ["Alignment", alignmentText(s)],
  ].filter(r => r[1] !== null && r[1] !== undefined && r[1] !== "");     // unknown fields are omitted, never shown as "null"
  const sections = []; const xs = S.xBy.get(s.id); if (xs?.length) sections.push(crossingSection(s, xs));
  sections.push({ id: "src", title: "Notes & sources", html: sourcesHtml(s) || `<p class="muted">No notes.</p>` });
  const actions = [{ label: "Look at it", title: "Fly the x-ray camera to this structure (enters Underground mode)", run: () => lookAt(s) }];
  if (s.line && (s.kind === "rail_tunnel" || s.kind === "rail_station" || s.kind === "future_rail")) actions.push({ label: "Depth profile", title: `Open the ${lineName(s.line) || s.line} depth profile (Underground tools)`, run: () => T.emit("underground:profile", s.line) });
  return { key: `ug:${s.id}`, title: np.title, subtitle: [np.sub, s.kind === "rail_station" && s.operator ? s.operator : null].filter(Boolean).join(" · ") || kind.l, badges: badgesFor(s), rows, sections, actions,
    source: `Depths are published figures, interpolated between published points, derived from a published ordering, or line defaults — never a survey; ground = ${groundModelName()}, an estimate. ${alignmentText(s).split(" · ")[0]}. Sources listed above; register: docs/twin/UNDERGROUND_SOURCES.md.` };
}
/* "Ground here": which ground the structure hangs from, in the words of the model that is live — the served bare-earth grid, or (surface
   grid still served) this module's opening of it, with the surface figure beside it where the two differ. Always an estimate ("est."). */
function groundText(dem, bare) {
  const model = groundModel(), t = T.terrain || {};
  const est = chips([{ text: "est.", colour: "#8a8f98", title: `ground model: ${groundModelName()} — an estimate (${t.source || "DEM"}${t.px_m ? `, ${Math.round(t.px_m)} m cells` : ""}), not a survey` }]);
  if (model === "bare") { const b = t.meta?.bare || {}, how = typeof b.method === "string" && b.method ? ` · ${esc(b.method.length > 90 ? b.method.slice(0, 89) + "…" : b.method)}` : ""; return `${esc(fmtNum(bare))} m · bare-earth terrain grid served by main.js — the structure hangs from it, no second filter${how} ${est}`; }
  if (model === "core") return `${esc(fmtNum(bare))} m · bare-earth grid from main.js — the structure hangs from it · rendered surface ${esc(fmtNum(dem))} m ${est}`;
  if (model === "flat") return `${esc(fmtNum(bare))} m · no terrain grid loaded (flat ellipsoid)`;
  const gap = dem - bare;
  if (gap >= 3) return `${esc(fmtNum(dem))} m DEM — surface model reading building tops / tree canopy here · bare-earth est. ${esc(fmtNum(bare))} m from this module's 150 m opening of that DEM (the structure hangs from the estimate; the served grid is not bare-earth yet) ${est}`;
  return `${esc(fmtNum(dem))} m DEM, surface model — this module's 150 m opening agrees within 3 m (the structure hangs from the opening; the served grid is not bare-earth yet) ${est}`;
}
function wireCardLinks() {
  const el = document.getElementById("card"); if (!el || el._ugWired) return; el._ugWired = true;
  el.addEventListener("click", e => { const a = e.target?.closest?.("[data-ug-look]"); if (!a) return; e.preventDefault(); const s = S.byId.get(a.dataset.ugLook); if (s) { T.ui.card(cardFor(s)); lookAt(s); } });
}
function lookAt(s) {
  const m = s._mid, h = ground(m[0], m[1]) + Math.min(m[2], -3), len = s._len || (s.geometry === "polygon" ? 150 : 60), distance = clamp(len * 0.7, 220, 1500);
  let heading = 20; if (s._pts && s._pts.length > 1) { const a = s._pts[0], b = s._pts[s._pts.length - 1]; heading = bearing(a[0], a[1], b[0], b[1]) + 35; }
  if (T.state.mode !== "underground") T.camera.mode("underground");
  T.camera.lookAtTarget(m[0], m[1], h, { distance, heading, pitch: -20, duration: 1.4 });
}
const byId = p => S.byId.get(typeof p === "string" ? p : p?.id) || null;

/* ---------- module ---------- */
const toggle = (key, label, badge, hint, after) => ({ label, kind: "toggle", badge, title: hint, get: () => !!ctl[key], set: v => { ctl[key] = !!v; saveCtl(); applyVisibility(); after?.(); } });
const mod = {
  id: MODULE, label: "Underground structures (3D)", group: "Underground", defaultOn: false,
  provenance: "Official MP2025 rail alignment + station footprints (data.gov.sg), OpenStreetMap tunnels, culverts, pipes (ODbL), hand-researched tunnels, caverns and shafts · depths = published figures, interpolated between them, derived from published orderings, or line defaults — not a survey · ground = bare-earth estimate: the served terrain grid when main.js serves one (T.terrain.bare), else this module's opening of the surface DEM — est., each card says which",
  badges: [{ text: "official", kind: "official", title: "rail alignment + station footprints: URA Master Plan 2025 (data.gov.sg)" }, { text: "OSM", kind: "osm", title: "road tunnels, pedestrian links, culverts, pipes, cables: OpenStreetMap (ODbL)" }, { text: "approx", kind: "approx", title: "depths are published, interpolated, derived from a published ordering or line defaults (each card says which); alignments schematic where no official geometry exists; ground = bare-earth estimate (the served terrain grid when it is one, else this module's opening of the surface DEM — each card says which)" }],
  legend: [["#d42e12", "NSL"], ["#009645", "EWL"], ["#9900aa", "NEL"], ["#fa9e0d", "CCL"], ["#005ec4", "DTL"], ["#9d5b25", "TEL"], ["#97c616", "CRL (u/c)"], ["#0099aa", "JRL (u/c)"],
    ["#b8bec7", "road tunnel"], ["#d9c39a", "pedestrian link"], ["#8b5a2b", "sewer (DTSS)"], ["#e6c229", "cable tunnel"], ["#2e86de", "water / culvert"], ["#5b7fa6", "utility tunnel"], ["#f39c12", "gas"], ["#a855f7", "cavern"], ["#6b7280", "depot"],
    [BANDS[0].c, `band: ${BANDS[0].l}`], [BANDS[1].c, `band: ${BANDS[1].l}`], [BANDS[2].c, `band: ${BANDS[2].l}`]],
  controls: [
    toggle("rail", "MRT tunnels (official alignment)", { text: "official", kind: "official" }, "Every bore of the MP2025 rail layer as a 5.8 m tube at depth; twin bores side by side or stacked where published"),
    toggle("stations", "Stations + depots", { text: "official", kind: "official" }, "MP2025 station footprints extruded over the platform level with a shaft to the surface; label = each line's platform depth and its source"),
    toggle("future", "Future / under construction", { text: "approx", kind: "approx" }, "CRL, DTL3e, TEL5, RTS and reserved alignments as translucent tubes; also governs planned, never-built proposals of other kinds (Underground Science City)", restyle),
    toggle("road", "Road tunnels", { text: "OSM", kind: "osm" }, "OpenStreetMap tunnel carriageways as 12 × 6 m box sections (depth from the layer tag or the −12 m default)"),
    toggle("ped", "Pedestrian links", { text: "OSM", kind: "osm" }, "Underpasses and station links as 4 × 3 m box sections"),
    toggle("sewer", "Sewer tunnels (DTSS)", { text: "approx", kind: "approx" }, "PUB Deep Tunnel Sewerage System phases 1–2 (schematic alignment, published depths where known)"),
    toggle("cable", "Cable tunnels + cables", { text: "approx", kind: "approx" }, "SP Group 400 kV cable tunnels (schematic) and OpenStreetMap buried / submarine cables"),
    toggle("water", "Water tunnels, pipes + culverts", { text: "OSM", kind: "osm" }, "PUB transmission tunnels (schematic) plus OpenStreetMap culverts and buried water pipes"),
    toggle("utility", "Utility tunnels (CST)", { text: "approx", kind: "approx" }, "Marina Bay Common Services Tunnel + district cooling (schematic) and OpenStreetMap buried pipelines"),
    toggle("gas", "Gas pipelines", { text: "approx", kind: "approx" }, "Subsea import pipelines and the PowerGas transmission hint (schematic)"),
    toggle("caverns", "Caverns, shafts + other", { text: "approx", kind: "approx" }, "Jurong Rock Caverns, service reservoirs, Battlebox, cable shafts, underground substations"),
    { label: "Rail line", kind: "select", options: [["all", "all lines"], ...LINE_FILTER.map(l => [l, l])], title: "Isolate one line's tunnels and stations (see which bores sit beside or under each other)", get: () => ctl.line, set: v => { ctl.line = LINE_FILTER.includes(v) ? v : "all"; saveCtl(); applyVisibility(); } },
    { label: "Colour by depth band", kind: "toggle", title: "Tint every structure by its depth: green 0–15 m · blue 15–40 m · pink below 40 m", get: () => ctl.bands, set: v => { ctl.bands = !!v; saveCtl(); restyle(); } },
    { label: "Published depths only", kind: "toggle", badge: { text: "official", kind: "official" }, title: "Hide every structure whose depth is a line default, derived from a published ordering, interpolated or an OpenStreetMap layer tag", get: () => ctl.published, set: v => { ctl.published = !!v; saveCtl(); restyle(); } },
  ],
  async init(_T) {
    T = _T; scene = T.scene; labelsOn = T.state.labels !== false; ugOn = !!T.state.underground;
    const ug = cfg.paths.underground;
    let data = null;
    try { data = await T.data.json(`${ug}/structures.json`); } catch (e) { if (e?.status !== 404) console.warn("[underground] structures.json failed:", e?.message || e); }
    if (!data || !Array.isArray(data.structures)) { data = await loadLegacy(ug); stats.source = "legacy files (known.json, road_tunnels.json, pedestrian.json, stations_depth.json)"; }
    prepare(data);
    T.data.json(`${ug}/crossings.json`).then(indexCrossings).catch(() => {});
    build(); buildStationExtras(); buildLabels();
    if (ctl.bands || ctl.published || !ctl.future) restyle();
    scene.canvas.addEventListener("pointerdown", onPointerDown, { passive: true });
    wireCardLinks();
    offs.push(T.on("labels", on => { labelsOn = on !== false; applyVisibility(); }));
    offs.push(T.on("theme", recolourLabels));
    offs.push(T.on("underground", on => {
      ugOn = !!on; if (!on) belowGround = false;
      if (on && !T.layer.isOn(MODULE)) { autoOn = true; T.layer.set(MODULE, true); } else if (!on && autoOn) { autoOn = false; T.layer.set(MODULE, false); }
      applyVisibility();
    }));
    offs.push(T.on("search:select", r => { if (r?.module !== MODULE) return; const s = byId(r.id); if (s) { T.ui.card(cardFor(s)); lookAt(s); } }));
    offs.push(T.on("underground:lookat", p => { const s = byId(p); if (s) lookAt(s); }));
    offs.push(T.on("underground:card", p => { const s = byId(p); if (s) T.ui.card(cardFor(s)); }));
    if (ugOn && !T.layer.isOn(MODULE)) { autoOn = true; T.layer.set(MODULE, true); }
    applyVisibility();
  },
  setVisible(on) { layerOn = !!on; applyVisibility(); },
  onCamera(cam) {
    if (!cam || !Number.isFinite(cam.height)) return;
    const dem = demAt(cam.lon, cam.lat), below = ugOn && cam.height < dem - 0.5, tier = tierFor(cam.height - dem);
    let changed = false;
    if (below !== belowGround) { belowGround = below; if (below) buildTraces(); changed = true; }
    if (tier !== labelTier) { labelTier = tier; changed = true; }
    if (changed) applyVisibility();
  },
  pick(picked) { const id = picked?.id; if (!id || id.module !== MODULE) return undefined; const s = S.byId.get(id.key); return s ? cardFor(s, pickedVertex(s)) : undefined; },
  search(q) {
    const s = String(q || "").trim().toLowerCase(); if (s.length < 2) return [];
    const hits = [];
    for (const it of S.list) { if (it.surface) continue; const i = it._hay.indexOf(s); if (i === -1) continue; hits.push([i, it]); if (hits.length >= 60) break; }
    hits.sort((a, b) => a[0] - b[0] || (b[1]._pub - a[1]._pub));
    return hits.slice(0, 8).map(([, it]) => ({ label: nameParts(it).title, sub: `${(KIND[it.kind] || KIND.other).l}${it.line ? ` · ${it.line}` : ""} · ${fmtDepth(it._rep)} (${srcWord(it)})${it.status && it.status !== "open" ? ` · ${it.status}` : ""}`, lon: it._mid[0], lat: it._mid[1], height: it.geometry === "line" ? 1600 : 600, id: it.id, action: () => lookAt(it) }));
  },
  /* drawn = built at init (never changes); shown = what the current filters leave visible (layer, kind toggles, Rail line, Published only, Future). */
  stats: () => {
    const shown = {}; let shownN = 0, drawnN = 0;
    for (const s of S.list) { if (!s._drawn) continue; drawnN++; if (isShown(s)) { shown[s.kind] = (shown[s.kind] || 0) + 1; shownN++; } }
    return { source: stats.source, structures: stats.structures, drawn: { ...stats.drawn }, drawnTotal: drawnN, shown, shownTotal: shownN, hiddenByFilters: drawnN - shownN, skipped: stats.skipped, surfaceLeftToUtilities: stats.surfaceSkipped,
      stations: { ...stats.stations }, tunnelDepths: { ...stats.tunnels }, labels: stats.labels, labelTier, traces: stats.traces, crossings: stats.crossings, lineFilter: ctl.line, depthBands: ctl.bands, publishedOnly: ctl.published, future: ctl.future, groundModel: groundModelName(), terrain_bare: bareGrid() ? 1 : 0 };
  },
  destroy() {
    for (const g of P.values()) scene.primitives.remove(g.prim); P.clear();
    for (const p of [X.shafts, X.labels]) if (p) scene.primitives.remove(p); for (const t of X.proj) scene.primitives.remove(t.prim);
    X.shafts = X.labels = null; X.labelMeta = []; X.proj = []; X.projBuilt = false;
    for (const off of offs) { try { off?.(); } catch {} } offs.length = 0;
    scene.canvas.removeEventListener("pointerdown", onPointerDown);
    if (postRenderFn) { scene.postRender.removeEventListener(postRenderFn); postRenderFn = null; }
  },
  api: { get: id => byId(id), lookAt: id => { const s = byId(id); if (s) lookAt(s); return !!s; }, card: id => { const s = byId(id); if (s) T.ui.card(cardFor(s)); return !!s; }, list: kind => S.list.filter(s => !kind || s.kind === kind).map(s => s.id), lineColour, kinds: KIND,
    ground: (lon, lat) => (T ? ground(lon, lat) : undefined), groundModel: () => groundModel(), groundModelName },
};
export default mod;
