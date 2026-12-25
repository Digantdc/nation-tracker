/* Singapore twin — simulated trains (lane S1). SIM badge everywhere: a timetable simulation on the OFFICIAL rail geometry
   (rail/lines.json from lane E2 when present, else ../geo/mrt_lines.geojson = URA Master Plan 2025 rail layer) with station
   order hand-listed per service; real train positions are not published. Positions are a pure function of the scene clock
   (headway departures 05:30–00:30 SGT, dwell 30 s, cruise 70 km/h MRT / 55 LRT / 45 monorail, accel 1 m/s²), so pausing or
   speeding the clock just works; above 60× the trains freeze (said in the layer row). Depths: stations_depth.json (OBJECTS,
   `.depth_m`), else the line default −20 m (APPROX).
   Heights (terrain contract, 2026-12-25): a route vertex carries its RAIL LEVEL relative to the local ground — 0 at grade (+LIFT),
   elev_m on viaducts (rail/lines.json, +12 m default where OSM tags a bridge, as rail.js reads it), depth_m in tunnels (negative, the
   published platform depth; the train sits TUNNEL_SEAT lower so its floor is at track level inside underground.js's 5.8 m bores and
   station boxes). Every render-table sample stands at T.geo.groundHeight(lon, lat) + rail level, whatever grid main.js serves
   (surface DEM or bare-earth estimate — never assumed here, only reported from T.terrain). The tables are re-seated in REHEIGHT_CHUNK
   slices per tick when the core's "terrain" event fires or a 1 s poll (≤ 60 s) sees T.terrain appear or change; a finished route
   re-lerps its trains. Tunnel trains are hidden by the opaque globe outside underground (x-ray) mode and visible inside it.
   Rendering tiers (2026-12-24 perf pass): every train in service is a 6 px point in one PointPrimitiveCollection; at the street
   and district bands trains within SPRITE_R of the view centre become line-coloured sprites; at the street band trains within
   BOX_R of the camera (plus the ridden train) become 6-car box primitives, nearest first, at most nearCap (8 · 4 at quality low),
   created lazily and moved via modelMatrix. Each route is a flat ECEF Float64Array with chainage, so a tick lerps three numbers
   per train from a segment cursor (no fromDegrees/bearing, no allocations); a point/sprite position is rewritten only when the
   train moved more than ~¼ px at its distance; the tiers are recomputed when onCamera sees a view change, when underground mode or
   the ridden train changes, and at least once a second (trains move while the camera rests). Pick → card with next station + ETA,
   Ride (camera in the front car). */
import { esc, rad, clamp, distM, bearing, offsetM, ringCentroid } from "./util.js?v=5";

const C = window.Cesium;
const VMAX = { MRT: 70 / 3.6, LRT: 55 / 3.6, monorail: 45 / 3.6 }, ACCEL = 1.0, DWELL = 30;
const HEADWAY = { MRT: { peak: 150, day: 210, late: 360 }, LRT: { peak: 240, day: 420, late: 420 }, monorail: { peak: 300, day: 300, late: 300 } };
const SERVICE = { MRT: [5.5 * 3600, 24.5 * 3600], LRT: [5.5 * 3600, 24.5 * 3600], monorail: [7 * 3600, 24 * 3600] };
const UG_DEFAULT = -20, SNAP_M = 30, STATION_R = 90, GAP_BRIDGE_M = 500, RAMP_M = 200;
const TRAIN_LEN = 138, CARS = 6, CAR_LEN = 22.4, CAR_W = 3.0, CAR_H = 3.6, LRT_CARS = 2, LRT_CAR_LEN = 11.8, LRT_CAR_W = 2.7, LRT_CAR_H = 3.2;
const MAX_SPEED_MULT = 60;
const STREET_H = 2500, ISLAND_H = 12000;            // band fallbacks when cam.band is undefined (config.js lod.streetH / islandH)
const SPRITE_R = 6000, BOX_R = 1500, LIFT = 1.8;    // sprite radius from the view centre · box radius from the camera · point/sprite height above the rail
const PX_FRAC = 0.00025, RECLASS_MS = 1000;         // skip a point/sprite rewrite while the move is under ~¼ px at its distance · tier refresh period
const DENSIFY_M = 400, UG_Z = -3;                   // render-table spacing on long segments · below this rail level a train counts as underground
const TUNNEL_SEAT = 2.1, SEAT_RAMP_M = 6;           // tunnel trains sit this far below the published platform depth (track 1.5 m below the platform = structures.json defaults.track_below_platform_m, + placeBoxTrain's 0.6 m floor clearance), eased in over the first SEAT_RAMP_M of depth so portal ramps stay continuous
const REHEIGHT_CHUNK = 100, TERRAIN_POLL_MS = 1000, TERRAIN_POLL_N = 60;   // table samples re-seated per tick (globe.getHeight ≈ 0.1 ms once fine tiles are in) · T.terrain poll period · number of polls (≤ 60 s)

/* Service patterns (official station spelling as in ../geo/mrt_stations.geojson). Stations the official layer lacks are skipped and
   counted in stats().stations_missing. CCL runs as a closed ring (CCL6 Keppel–Cantonment–Prince Edward Road are in the MP2025 layer). */
const SERVICES = [
  { code: "NSL", system: "MRT", seq: ["Jurong East", "Bukit Batok", "Bukit Gombak", "Choa Chu Kang", "Yew Tee", "Kranji", "Marsiling", "Woodlands", "Admiralty", "Sembawang", "Canberra", "Yishun", "Khatib", "Yio Chu Kang", "Ang Mo Kio", "Bishan", "Braddell", "Toa Payoh", "Novena", "Newton", "Orchard", "Somerset", "Dhoby Ghaut", "City Hall", "Raffles Place", "Marina Bay", "Marina South Pier"] },
  { code: "EWL", system: "MRT", seq: ["Pasir Ris", "Tampines", "Simei", "Tanah Merah", "Bedok", "Kembangan", "Eunos", "Paya Lebar", "Aljunied", "Kallang", "Lavender", "Bugis", "City Hall", "Raffles Place", "Tanjong Pagar", "Outram Park", "Tiong Bahru", "Redhill", "Queenstown", "Commonwealth", "Buona Vista", "Dover", "Clementi", "Jurong East", "Chinese Garden", "Lakeside", "Boon Lay", "Pioneer", "Joo Koon", "Gul Circle", "Tuas Crescent", "Tuas West Road", "Tuas Link"] },
  { code: "EWL", system: "MRT", name: "East West Line · Changi Airport branch", seq: ["Tanah Merah", "Expo", "Changi Airport"] },
  { code: "NEL", system: "MRT", seq: ["Harbourfront", "Outram Park", "Chinatown", "Clarke Quay", "Dhoby Ghaut", "Little India", "Farrer Park", "Boon Keng", "Potong Pasir", "Woodleigh", "Serangoon", "Kovan", "Hougang", "Buangkok", "Sengkang", "Punggol", "Punggol Coast"] },
  { code: "CCL", system: "MRT", loop: true, seq: ["Promenade", "Nicoll Highway", "Stadium", "Mountbatten", "Dakota", "Paya Lebar", "Macpherson", "Tai Seng", "Bartley", "Serangoon", "Lorong Chuan", "Bishan", "Marymount", "Caldecott", "Botanic Gardens", "Farrer Road", "Holland Village", "Buona Vista", "One North", "Kent Ridge", "Haw Par Villa", "Pasir Panjang", "Labrador Park", "Telok Blangah", "Harbourfront", "Keppel", "Cantonment", "Prince Edward Road", "Marina Bay", "Bayfront"] },
  { code: "CCL", system: "MRT", name: "Circle Line · Dhoby Ghaut shuttle", seq: ["Dhoby Ghaut", "Bras Basah", "Esplanade", "Promenade"] },
  { code: "DTL", system: "MRT", seq: ["Bukit Panjang", "Cashew", "Hillview", "Hume", "Beauty World", "King Albert Park", "Sixth Avenue", "Tan Kah Kee", "Botanic Gardens", "Stevens", "Newton", "Little India", "Rochor", "Bugis", "Promenade", "Bayfront", "Downtown", "Telok Ayer", "Chinatown", "Fort Canning", "Bencoolen", "Jalan Besar", "Bendemeer", "Geylang Bahru", "Mattar", "Macpherson", "Ubi", "Kaki Bukit", "Bedok North", "Bedok Reservoir", "Tampines West", "Tampines", "Tampines East", "Upper Changi", "Expo"] },
  { code: "TEL", system: "MRT", seq: ["Woodlands North", "Woodlands", "Woodlands South", "Springleaf", "Lentor", "Mayflower", "Bright Hill", "Upper Thomson", "Caldecott", "Stevens", "Napier", "Orchard Boulevard", "Orchard", "Great World", "Havelock", "Outram Park", "Maxwell", "Shenton Way", "Marina Bay", "Garden By The Bay", "Tanjong Rhu", "Katong Park", "Tanjong Katong", "Marine Parade", "Marine Terrace", "Siglap", "Bayshore"] },
  { code: "BPLRT", system: "LRT", name: "Bukit Panjang LRT", seq: ["Choa Chu Kang", "South View", "Keat Hong", "Teck Whye", "Phoenix", "Bukit Panjang", "Petir", "Pending", "Bangkit", "Fajar", "Segar", "Jelepang", "Senja", "Bukit Panjang"] },
  { code: "SKLRT", system: "LRT", loop: true, name: "Sengkang LRT · East loop", seq: ["Sengkang", "Compassvale", "Rumbia", "Bakau", "Kangkar", "Ranggung"] },
  { code: "SKLRT", system: "LRT", loop: true, name: "Sengkang LRT · West loop", seq: ["Sengkang", "Cheng Lim", "Farmway", "Kupang", "Thanggam", "Fernvale", "Layar", "Tongkang", "Renjong"] },
  { code: "PGLRT", system: "LRT", loop: true, name: "Punggol LRT · East loop", seq: ["Punggol", "Cove", "Meridian", "Coral Edge", "Riviera", "Kadaloor", "Oasis", "Damai"] },
  { code: "PGLRT", system: "LRT", loop: true, name: "Punggol LRT · West loop", seq: ["Punggol", "Sam Kee", "Teck Lee", "Punggol Point", "Samudera", "Nibong", "Sumang", "Soo Teck"] },
];
const ALIASES = { "gardenbythebay": "gardensbythebay", "jelepang": "jelapang", "harbourfront": "harbourfront", "onenorth": "onenorth" };
function lev(a, b) { if (Math.abs(a.length - b.length) > 2) return 9; const m = a.length, n = b.length, d = new Array(n + 1); for (let j = 0; j <= n; j++) d[j] = j; for (let i = 1; i <= m; i++) { let prev = d[0]; d[0] = i; for (let j = 1; j <= n; j++) { const t = d[j]; d[j] = Math.min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] === b[j - 1] ? 0 : 1)); prev = t; } } return d[n]; }
function findStation(stations, name, code) {
  const n0 = norm(name), cands = [n0, ALIASES[n0]].filter(Boolean);
  for (const nn of cands) { const hit = stations.find(s => norm(s.name) === nn && s.lines.includes(code)) || stations.find(s => norm(s.name) === nn); if (hit) return hit; }
  let best = null, bd = 3; for (const s of stations) { const d = lev(norm(s.name), n0); if (d < bd || (d === bd && best && !best.lines.includes(code) && s.lines.includes(code))) { bd = d; best = s; } }
  return bd <= 2 ? best : null;
}
const LINE_NAMES = { NSL: "North South Line", EWL: "East West Line", NEL: "North East Line", CCL: "Circle Line", DTL: "Downtown Line", TEL: "Thomson-East Coast Line", BPLRT: "Bukit Panjang LRT", SKLRT: "Sengkang LRT", PGLRT: "Punggol LRT", SE: "Sentosa Express" };
const LINE_COLOURS = { NSL: "#D42E12", EWL: "#009645", NEL: "#9900AA", CCL: "#FA9E0D", DTL: "#005EC4", TEL: "#9D5B25", BPLRT: "#748477", SKLRT: "#748477", PGLRT: "#748477", SE: "#F39C2B" };

let T, scene, pts, bbs, boxes, routes = [], active = new Map(), pool = [], poolFree = [], visible = true;
let lastCam = null, frozen = false, msFrame = 0, rowNote = null, source = "", depthSource = "", stationsMatched = 0, stationsMissing = [], missingSeen = new Set();
let ridingKey = null, card = null, cardKey = null, cardTimer = null, boxSlots = [], nearCap = 8, sprites = new Map(), lastRow = 0;
let band = "island", needClass = true, lastClass = 0, boxesCapped = 0, nPt = 0, nSpr = 0, nBox = 0;   // rendering tiers (reclassify)
let groundModel = "flat (no DEM)", terrainSig = "", terrainRef = null, reheightJob = null, reheights = 0, tableSamples = 0, pollTimer = null, pollsLeft = 0, offTerrain = null;   // ground-relative heights (terrain contract)
const scratch = new C.Cartesian3(), normal = new C.Cartesian3(), camPos = new C.Cartesian3(), centrePos = new C.Cartesian3(), hpr = new C.HeadingPitchRoll();
const lrtScale = new C.Cartesian3(LRT_CAR_W / CAR_W, LRT_CAR_LEN / CAR_LEN, LRT_CAR_H / CAR_H), nearList = [], colours = new Map(), OUTLINE = C.Color.BLACK.withAlpha(0.6);
const colourOf = css => { let c = colours.get(css); if (!c) { c = C.Color.fromCssColorString(css); colours.set(css, c); } return c; };

/* ---------------- helpers ---------------- */
const key2 = (lon, lat) => `${Math.round(lon * 2000)}_${Math.round(lat * 2000)}`;   // ~55 m cells
const norm = s => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
function explode(feature) {
  const g = feature.geometry; if (!g) return [];
  if (g.type === "LineString") return [g.coordinates]; if (g.type === "MultiLineString") return g.coordinates; return [];
}
function serviceSecond(d) { let s = ((d.getTime() / 1000 + 8 * 3600) % 86400 + 86400) % 86400; if (s < 3 * 3600) s += 86400; return s; }
function headwayAt(sys, sec) { const h = (sec / 3600) % 24, H = HEADWAY[sys]; if ((h >= 7 && h < 9) || (h >= 17 && h < 20)) return H.peak; if (h >= 22 || h < 6.5) return H.late; return H.day; }

/* ---------------- ground (terrain contract) ---------------- */
/* Local ground under a sample = T.geo.groundHeight (the rendered globe where a fine tile is in, else the DEM grid, else 0) — whatever
   model main.js serves; this module never assumes surface or bare. Missing / throwing / non-finite → 0 (flat ellipsoid). */
function groundAt(lon, lat) {
  if (typeof T?.geo?.groundHeight !== "function") return 0;
  let h; try { h = T.geo.groundHeight(lon, lat); } catch { h = 0; }
  return Number.isFinite(h) ? h : 0;
}
/* How far below the published platform depth the rail sits in a tunnel: 0 at and above ground, the full TUNNEL_SEAT below SEAT_RAMP_M. */
const seat = z => z >= 0 ? 0 : TUNNEL_SEAT * Math.min(1, -z / SEAT_RAMP_M);
/* What the trains stand on, in main.js's own words (T.terrain.bare / terrain.json `model`), never this module's guess. */
function modelName() { const t = T?.terrain; if (!t?.ok) return "flat (no DEM)"; return t.meta?.model || (t.bare === true ? "bare-earth estimate" : "DEM grid"); }
const terrainKey = () => { const t = T?.terrain; return t?.ok ? `${t.built || t.meta?.built || ""}|${t.bare === true ? "bare" : "grid"}|${t.meta?.model || ""}` : "flat"; };

/* ---------------- geometry: line graph + routing ---------------- */
class LineGraph {
  constructor() { this.nodes = []; this.cells = new Map(); this.adj = []; this.polys = []; }
  nodeAt(lon, lat, tol = SNAP_M) {
    const cx = Math.round(lon * 2000), cy = Math.round(lat * 2000);
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) { const list = this.cells.get(`${cx + dx}_${cy + dy}`); if (!list) continue; for (const i of list) if (distM(lon, lat, this.nodes[i][0], this.nodes[i][1]) <= tol) return i; }
    const i = this.nodes.length; this.nodes.push([lon, lat]); this.adj.push([]); const k = key2(lon, lat); if (!this.cells.has(k)) this.cells.set(k, []); this.cells.get(k).push(i); return i;
  }
  addPoly(coords, meta) {
    let len = 0; for (let i = 1; i < coords.length; i++) len += distM(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1]);
    const a = this.nodeAt(coords[0][0], coords[0][1]), b = this.nodeAt(coords[coords.length - 1][0], coords[coords.length - 1][1]);
    const p = this.polys.length; this.polys.push({ coords, meta, len, a, b }); this.adj[a].push([b, len, p, 1]); this.adj[b].push([a, len, p, -1]); return p;
  }
  addLink(a, b, len, kind) { const p = this.polys.length; this.polys.push({ coords: null, meta: { kind }, len, a, b }); this.adj[a].push([b, len, p, 1]); this.adj[b].push([a, len, p, -1]); }
  nearestOnPolys(lon, lat, maxM) {
    let best = null; const kx = 111320 * Math.cos(lat * Math.PI / 180), ky = 110574;
    for (let p = 0; p < this.polys.length; p++) { const P = this.polys[p]; if (!P.coords || P.removed) continue; const c = P.coords;
      for (let i = 0; i < c.length - 1; i++) { const ax = (c[i][0] - lon) * kx, ay = (c[i][1] - lat) * ky, bx = (c[i + 1][0] - lon) * kx, by = (c[i + 1][1] - lat) * ky, dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
        const t = L2 > 0 ? clamp(-(ax * dx + ay * dy) / L2, 0, 1) : 0, px = ax + dx * t, py = ay + dy * t, d = Math.hypot(px, py);
        if (d < (best?.d ?? maxM)) best = { p, seg: i, t, d, lon: c[i][0] + (c[i + 1][0] - c[i][0]) * t, lat: c[i][1] + (c[i + 1][1] - c[i][1]) * t }; } }
    return best;
  }
  /* split polyline p at segment seg / param t; returns the node id at the split point (reuses an endpoint when t is at an end) */
  splitPoly(p, seg, t, lon, lat) {
    const P = this.polys[p], c = P.coords;
    if (seg === 0 && t < 1e-6) return P.a; if (seg === c.length - 2 && t > 1 - 1e-6) return P.b;
    const m = this.nodeAt(lon, lat, 3); if (m === P.a || m === P.b) return m;
    const A = c.slice(0, seg + 1).concat([[lon, lat]]), B = [[lon, lat]].concat(c.slice(seg + 1));
    this.adj[P.a] = this.adj[P.a].filter(e => e[2] !== p); this.adj[P.b] = this.adj[P.b].filter(e => e[2] !== p); P.removed = true;
    if (A.length >= 2) this.addPolyBetween(A, P.meta, P.a, m); if (B.length >= 2) this.addPolyBetween(B, P.meta, m, P.b);
    return m;
  }
  addPolyBetween(coords, meta, a, b) {
    let len = 0; for (let i = 1; i < coords.length; i++) len += distM(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1]);
    const p = this.polys.length; this.polys.push({ coords, meta, len, a, b }); this.adj[a].push([b, len, p, 1]); this.adj[b].push([a, len, p, -1]); return p;
  }
  endpointsNear(lon, lat, r) { const out = []; for (let i = 0; i < this.nodes.length; i++) { if (this.isStation?.[i]) continue; const d = distM(lon, lat, this.nodes[i][0], this.nodes[i][1]); if (d <= r) out.push([i, d]); } return out; }
  bridgeGaps(maxM) {
    const deg1 = []; for (let i = 0; i < this.nodes.length; i++) if (this.adj[i].length === 1 && !this.isStation?.[i]) deg1.push(i);
    for (const i of deg1) {
      if (this.adj[i].length !== 1) continue; let best = -1, bd = maxM;
      for (const j of deg1) { if (j === i || this.adj[j].length !== 1) continue; if (this.adj[i][0][0] === j) continue; const d = distM(this.nodes[i][0], this.nodes[i][1], this.nodes[j][0], this.nodes[j][1]); if (d < bd) { bd = d; best = j; } }
      if (best >= 0) this.addLink(i, best, bd, "gap");
    }
  }
  /* label connected components; returns {comp:Int32Array, n} */
  components() {
    const n = this.nodes.length, comp = new Int32Array(n).fill(-1); let nc = 0;
    for (let i = 0; i < n; i++) { if (comp[i] >= 0) continue; const st = [i]; comp[i] = nc; while (st.length) { const u = st.pop(); for (const [v] of this.adj[u]) if (comp[v] < 0) { comp[v] = nc; st.push(v); } } nc++; }
    return { comp, n: nc };
  }
  /* Kruskal over the closest node pairs between components: link every pair of components closer than maxM (station-length gaps,
     parallel tracks). Returns the number of links added. */
  connectComponents(maxM) {
    const { comp, n: nc } = this.components(); if (nc <= 1) return 0;
    const n = this.nodes.length, best = new Map();
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      if (comp[i] === comp[j]) continue; const d = distM(this.nodes[i][0], this.nodes[i][1], this.nodes[j][0], this.nodes[j][1]); if (d > maxM) continue;
      const k = comp[i] < comp[j] ? comp[i] * nc + comp[j] : comp[j] * nc + comp[i]; const b = best.get(k); if (!b || d < b[0]) best.set(k, [d, i, j]);
    }
    const parent = Array.from({ length: nc }, (_, i) => i), find = x => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
    let added = 0;
    for (const [d, i, j] of [...best.values()].sort((a, b) => a[0] - b[0])) { const a = find(comp[i]), b = find(comp[j]); if (a === b) continue; parent[a] = b; this.addLink(i, j, Math.max(1, d), "gap"); added++; }
    return added;
  }
  /* Dijkstra a→b; returns [[polyIdx, dir], ...] or null */
  path(a, b) {
    const n = this.nodes.length, dist = new Float64Array(n).fill(Infinity), prev = new Int32Array(n).fill(-1), via = new Int32Array(n).fill(-1), viaDir = new Int8Array(n), done = new Uint8Array(n);
    dist[a] = 0; const heap = [[0, a]];
    while (heap.length) {
      let bi = 0; for (let i = 1; i < heap.length; i++) if (heap[i][0] < heap[bi][0]) bi = i; const [d, u] = heap.splice(bi, 1)[0];
      if (done[u]) continue; done[u] = 1; if (u === b) break;
      for (const [v, w, p, dir] of this.adj[u]) { const nd = d + w; if (nd < dist[v]) { dist[v] = nd; prev[v] = u; via[v] = p; viaDir[v] = dir; heap.push([nd, v]); } }
    }
    if (!Number.isFinite(dist[b])) return null;
    const out = []; let u = b; while (u !== a) { out.push([via[u], viaDir[u]]); u = prev[u]; } out.reverse(); out.length_m = dist[b]; return out;
  }
}

function buildRoute(svc, feats, stations, depthOf) {
  const g = new LineGraph(); const code = svc.code;
  for (const f of feats) { const p = f.properties || {}; const codes = p.line_codes || [p.line_code]; if (!codes.includes(code)) continue;
    const ug = (p.ground_level || "").toUpperCase() === "UNDERGROUND"; const z = ug ? (typeof p.depth_m === "number" && p.depth_m < 0 ? p.depth_m : UG_DEFAULT) : (typeof p.elev_m === "number" ? p.elev_m : 0);
    for (const c of explode(f)) if (c.length >= 2) g.addPoly(c, { ug, z }); }
  if (!g.polys.length) return null;
  // station nodes
  g.isStation = {}; const stNodes = [], missing = [];
  for (const name of svc.seq) {
    const st = findStation(stations, name, code);
    if (!st) { missing.push(name); continue; }
    // snap the station onto the nearest point of the line (splitting that polyline there), plus any endpoints close by
    const proj = g.nearestOnPolys(st.lon, st.lat, 1200); const near = g.endpointsNear(st.lon, st.lat, Math.max(STATION_R, (st.r || 0) + 40));
    if (!proj && !near.length) { missing.push(name); continue; }
    const i = g.nodeAt(st.lon, st.lat, 0.5); g.isStation[i] = true;
    if (proj) { const m = g.splitPoly(proj.p, proj.seg, proj.t, proj.lon, proj.lat); if (m !== i) g.addLink(i, m, Math.max(1, proj.d), "station"); }
    for (const [j, d] of near) if (j !== i) g.addLink(i, j, Math.max(1, d), "station");
    stNodes.push({ node: i, name: st.name, depth: depthOf(st.name), ug: st.ug, lon: st.lon, lat: st.lat });
  }
  if (stNodes.length < 2) return null;
  g.connectComponents(GAP_BRIDGE_M);                 // station-length gaps + parallel tracks (≤ 500 m)
  const seq = svc.loop ? [...stNodes, stNodes[0]] : stNodes;
  // walk consecutive stations
  const lon = [], lat = [], z0 = [], ug = [], stationS = []; let gaps = 0;
  const push = (x, y, zz, u) => { if (lon.length && Math.abs(lon[lon.length - 1] - x) < 1e-7 && Math.abs(lat[lat.length - 1] - y) < 1e-7) return; lon.push(x); lat.push(y); z0.push(zz); ug.push(u); };
  for (let k = 0; k < seq.length - 1; k++) {
    const A = seq[k], B = seq[k + 1]; const direct = distM(A.lon, A.lat, B.lon, B.lat); let path = g.path(A.node, B.node);
    const detour = p => p && p.length_m > Math.max(2.5 * direct, direct + 600);      // ring detours / wrong-way loops → treat as a gap
    if (detour(path)) path = null;
    if (!path && !g._wide) { g._wide = true; g.connectComponents(1500); path = g.path(A.node, B.node); if (detour(path)) path = null; }   // one wider pass for real data gaps
    if (lon.length === 0) push(A.lon, A.lat, A.ug ? (A.depth ?? UG_DEFAULT) : 0, !!A.ug); stationS.push(lon.length - 1);
    if (!path) { gaps++; push(B.lon, B.lat, B.ug ? (B.depth ?? UG_DEFAULT) : 0, !!B.ug); continue; }
    for (const [pi, dir] of path) { const P = g.polys[pi]; if (!P.coords) { const n = g.nodes[dir > 0 ? P.b : P.a]; const last = lon.length - 1; push(n[0], n[1], z0[last], ug[last]); continue; }
      const cs = dir > 0 ? P.coords : [...P.coords].reverse(); for (const c of cs) push(c[0], c[1], P.meta.z, P.meta.ug); }
    push(B.lon, B.lat, B.ug ? (B.depth ?? UG_DEFAULT) : 0, !!B.ug);
  }
  stationS.push(lon.length - 1);
  // chainage
  const n = lon.length, s = new Float64Array(n); for (let i = 1; i < n; i++) s[i] = s[i - 1] + distM(lon[i - 1], lat[i - 1], lon[i], lat[i]);
  // depth refinement between stations (known station depths), then ramps at above/below transitions
  const z = Float32Array.from(z0);
  for (let k = 0; k < seq.length - 1; k++) {
    const i0 = stationS[k], i1 = stationS[k + 1], d0 = seq[k].ug ? (seq[k].depth ?? null) : null, d1 = seq[k + 1].ug ? (seq[k + 1].depth ?? null) : null;
    if (d0 === null && d1 === null) continue;
    for (let i = i0; i <= i1; i++) { if (!ug[i]) continue; const t = (s[i] - s[i0]) / Math.max(1, s[i1] - s[i0]); const a = d0 ?? z0[i], b = d1 ?? z0[i]; z[i] = a + (b - a) * t; }
  }
  for (let i = 1; i < n; i++) {
    if (ug[i] === ug[i - 1]) continue; const st = s[i], sa = st - RAMP_M, sb = st + RAMP_M;
    let ia = i - 1; while (ia > 0 && s[ia] > sa) ia--; let ib = i; while (ib < n - 1 && s[ib] < sb) ib++;
    const za = z[ia], zb = z[ib]; for (let j = ia; j <= ib; j++) { const t = clamp((s[j] - s[ia]) / Math.max(1, s[ib] - s[ia]), 0, 1); z[j] = za + (zb - za) * t; }
  }
  const stationsOut = seq.map((st, k) => ({ name: st.name, s: s[stationS[k]], depth: st.depth ?? null, ug: !!st.ug }));
  return { code, system: svc.system, name: svc.name || LINE_NAMES[code] || code, colour: LINE_COLOURS[code] || "#888", loop: !!svc.loop, lon: Float64Array.from(lon), lat: Float64Array.from(lat), z, s, len: s[n - 1], stations: stationsOut, missing, gaps };
}
/* Sentosa Express: no official stations → longest path through the OSM monorail segments, stations projected from OSM points. */
function buildSentosa(other) {
  const segs = other.features.filter(f => f.properties?.system === "Sentosa Express" && f.geometry?.type === "LineString" && f.properties.railway === "monorail" && !/old|former|abandoned|disused/i.test(`${f.properties.name || ""} ${f.properties.status || ""}`));
  if (segs.length < 2) return null;
  const g = new LineGraph(); for (const f of segs) g.addPoly(f.geometry.coordinates, { ug: false, z: Math.min(12, Math.max(4, +f.properties.elev_m || 8)) });
  g.connectComponents(300);
  const ends = []; for (let i = 0; i < g.nodes.length; i++) if (g.adj[i].length === 1) ends.push(i);
  let best = null, bl = 0;
  for (const a of ends) for (const b of ends) { if (a >= b) continue; const p = g.path(a, b); if (!p) continue; const L = p.length_m; if (L > bl) { bl = L; best = [a, p]; } }
  if (!best) {   // a loop at one end (Resorts World) leaves a single dead end: take the farthest node from it by track distance
    const a = ends[0] ?? 0; let far = -1, fd = 0;
    for (let b = 0; b < g.nodes.length; b++) { if (b === a) continue; const p = g.path(a, b); if (p && p.length_m > fd) { fd = p.length_m; far = b; } }
    if (far >= 0) best = [a, g.path(a, far)];
  }
  if (!best) return null;
  const lon = [], lat = [], z = []; const push = (x, y, zz) => { if (lon.length && Math.abs(lon[lon.length - 1] - x) < 1e-7 && Math.abs(lat[lat.length - 1] - y) < 1e-7) return; lon.push(x); lat.push(y); z.push(zz); };
  push(g.nodes[best[0]][0], g.nodes[best[0]][1], 8);
  for (const [pi, dir] of best[1]) { const P = g.polys[pi]; if (!P.coords) { const nn = g.nodes[dir > 0 ? P.b : P.a]; push(nn[0], nn[1], z[z.length - 1]); continue; } const cs = dir > 0 ? P.coords : [...P.coords].reverse(); for (const c of cs) push(c[0], c[1], P.meta.z); }
  const n = lon.length, s = new Float64Array(n); for (let i = 1; i < n; i++) s[i] = s[i - 1] + distM(lon[i - 1], lat[i - 1], lon[i], lat[i]);
  // stations: OSM station points on/near the route + the two ends
  const names = ["Resorts World", "Imbiah", "Beach"], stations = [];
  const nearest = (x, y) => { let bi = 0, bd = Infinity; for (let i = 0; i < n; i++) { const d = distM(x, y, lon[i], lat[i]); if (d < bd) { bd = d; bi = i; } } return [bi, bd]; };
  for (const f of other.features) { const p = f.properties || {}; if (f.geometry?.type !== "Point" || p.railway !== "station" || !names.includes(p.name)) continue; const [i, d] = nearest(f.geometry.coordinates[0], f.geometry.coordinates[1]); if (d < 120 && !stations.some(st => st.name === p.name)) stations.push({ name: p.name, s: s[i], depth: null, ug: false }); }
  // north end (near VivoCity, lat ≈ 1.264) and south end
  const endN = lat[0] > lat[n - 1] ? 0 : n - 1, endS = endN === 0 ? n - 1 : 0;
  let note = null;
  if (!stations.some(st => Math.abs(st.s - s[endN]) < 150)) { if (lat[endN] > 1.262) stations.push({ name: "VivoCity", s: s[endN], depth: null, ug: false }); else { stations.push({ name: "north end of the mapped track", s: s[endN], depth: null, ug: false }); } }
  if (lat[endN] < 1.262) note = "VivoCity leg missing from the OSM extract — trains run Beach ↔ Resorts World only";
  if (!stations.some(st => Math.abs(st.s - s[endS]) < 150)) stations.push({ name: stations.some(st => st.name === "Beach") ? "Beach terminus" : "Beach", s: s[endS], depth: null, ug: false });
  stations.sort((a, b) => a.s - b.s);
  if (lat[0] < lat[n - 1]) { /* make the route run north→south first: reverse arrays */ lon.reverse(); lat.reverse(); z.reverse(); const L = s[n - 1]; const s2 = new Float64Array(n); for (let i = 0; i < n; i++) s2[i] = L - s[n - 1 - i]; for (const st of stations) st.s = L - st.s; stations.sort((a, b) => a.s - b.s); return finishSentosa(lon, lat, z, s2, stations, note); }
  return finishSentosa(lon, lat, z, s, stations, note);
}
function finishSentosa(lon, lat, z, s, stations, note) { if (s[s.length - 1] < 800 || stations.length < 2) return null; return { code: "SE", system: "monorail", name: "Sentosa Express", colour: LINE_COLOURS.SE, loop: false, lon: Float64Array.from(lon), lat: Float64Array.from(lat), z: Float32Array.from(z), s, len: s[s.length - 1], stations, missing: [], gaps: 0, osm: true, note }; }

/* ---------------- timetable ---------------- */
function profile(route, dir) {
  // stations in travel order with chainage from the departure terminus
  const L = route.len, st = dir > 0 ? route.stations.map(x => ({ ...x })) : route.stations.map(x => ({ ...x, s: L - x.s })).reverse();
  const vmax = VMAX[route.system], arr = [0], dep = [0], legs = [];
  for (let k = 1; k < st.length; k++) {
    const D = Math.max(1, st[k].s - st[k - 1].s); let t, ta, tc, vp;
    if (D >= vmax * vmax / ACCEL) { ta = vmax / ACCEL; tc = (D - vmax * vmax / ACCEL) / vmax; vp = vmax; t = 2 * ta + tc; } else { vp = Math.sqrt(ACCEL * D); ta = vp / ACCEL; tc = 0; t = 2 * ta; }
    legs.push({ D, ta, tc, vp }); arr.push(dep[k - 1] + t); dep.push(arr[k] + (k === st.length - 1 ? 0 : DWELL));
  }
  return { st, arr, dep, legs, dur: arr[arr.length - 1] };
}
/* position along the leg k at time t since departure from station k */
function legDist(leg, t) {
  if (t <= 0) return 0; if (t < leg.ta) return 0.5 * ACCEL * t * t;
  if (t < leg.ta + leg.tc) return 0.5 * ACCEL * leg.ta * leg.ta + leg.vp * (t - leg.ta);
  const td = t - leg.ta - leg.tc; if (td >= leg.ta) return leg.D; return leg.D - 0.5 * ACCEL * (leg.ta - td) * (leg.ta - td);
}
function legSpeed(leg, t) { if (t < leg.ta) return ACCEL * t; if (t < leg.ta + leg.tc) return leg.vp; const td = t - leg.ta - leg.tc; return Math.max(0, leg.vp - ACCEL * td); }
function departures(route, dir) {
  const [s0, s1] = SERVICE[route.system]; const out = []; let t = s0 + (dir > 0 ? 0 : headwayAt(route.system, s0) / 2) + (route.phase || 0);
  while (t <= s1) { out.push(t); t += headwayAt(route.system, t); }
  return out;
}
function prepare(route, idx) {
  route.idx = idx; route.phase = (idx * 37) % 90;
  route.dirs = [1, -1].map(d => ({ dir: d, prof: profile(route, d), deps: departures(route, d), terminus: d > 0 ? route.stations[route.stations.length - 1].name : route.stations[0].name, recs: [], lo: 0, hi: 0 }));
  // render table: the route's vertices plus points every ≤ DENSIFY_M on long (gap-bridging) segments — lon/lat (rlon/rlat, kept so the
  // table can be re-seated on a new ground), chainage (rs), segment heading (hdg), rail level relative to the ground (rz: reclassify's
  // tunnel test; route.z is per ORIGINAL vertex, never index it with the render-table cursor seg) and the flat ECEF coordinates (xyz,
  // by heightTable: local ground + rail level − tunnel seat + LIFT) — a tick lerps three numbers per train instead of fromDegrees +
  // bearing, on exactly the path sample() interpolates (a 400 m ECEF chord sags 3 mm below the lon/lat-interpolated point)
  const n0 = route.lon.length, S = route.s, rs = [], rlon = [], rlat = [], hdg = [], rz = [];
  const push = (lo, la, zz, s, h) => { rlon.push(lo); rlat.push(la); rs.push(s); hdg.push(h); rz.push(zz); };
  let h = 0;
  for (let i = 0; i < n0; i++) {
    if (i < n0 - 1) h = bearing(route.lon[i], route.lat[i], route.lon[i + 1], route.lat[i + 1]);
    push(route.lon[i], route.lat[i], route.z[i], S[i], h);
    if (i < n0 - 1) { const L = S[i + 1] - S[i], parts = Math.ceil(L / DENSIFY_M); for (let k = 1; k < parts; k++) { const t = k / parts; push(route.lon[i] + (route.lon[i + 1] - route.lon[i]) * t, route.lat[i] + (route.lat[i + 1] - route.lat[i]) * t, route.z[i] + (route.z[i + 1] - route.z[i]) * t, S[i] + L * t, h); } }
  }
  route.rs = Float64Array.from(rs); route.rlon = Float64Array.from(rlon); route.rlat = Float64Array.from(rlat); route.hdg = Float32Array.from(hdg); route.rz = Float32Array.from(rz);
  route.xyz = new Float64Array(rs.length * 3); heightTable(route, 0, rs.length);
}
/* ECEF of the table samples [a, b): T.geo.groundHeight + rail level (− tunnel seat) + LIFT, written in place (no allocation). */
function heightTable(route, a, b) {
  const X = route.xyz, lo = route.rlon, la = route.rlat, rz = route.rz;
  for (let k = a; k < b; k++) { const z = rz[k]; C.Cartesian3.fromDegrees(lo[k], la[k], groundAt(lo[k], la[k]) + z - seat(z) + LIFT, C.Ellipsoid.WGS84, scratch); const j = 3 * k; X[j] = scratch.x; X[j + 1] = scratch.y; X[j + 2] = scratch.z; }
}
/* Re-seat every table on the current ground, REHEIGHT_CHUNK samples per tick; a finished route re-lerps its trains (so dwelling ones
   move too — a moving train picks the new heights up as it advances). Scheduling while a job runs just rewinds it. */
function scheduleReheight(why) { if (!routes.length) return; reheightJob = { ri: 0, k: 0, why }; }
function stepReheight() {
  const job = reheightJob; let budget = REHEIGHT_CHUNK;
  while (budget > 0 && job.ri < routes.length) {
    const r = routes[job.ri], n = r.rs.length, b = Math.min(n, job.k + budget);
    heightTable(r, job.k, b); budget -= b - job.k; job.k = b;
    if (job.k >= n) { relerp(r); job.ri++; job.k = 0; }
  }
  if (job.ri >= routes.length) { reheightJob = null; reheights++; needClass = true; console.info(`[twin] trains: ${tableSamples} route samples re-seated on the ground (${job.why}; ${groundModel})`); }
}
/* Recompute the ECEF position of every train in service on route r from its unchanged chainage; points, sprites and boxes redraw next tick. */
function relerp(r) {
  for (const D of r.dirs) for (let i = D.lo; i < D.hi; i++) {
    const rec = D.recs[i]; if (!rec || !rec.ent || rec.s < 0) continue;
    const x = clamp(rec.s, 0, r.len); rec.seg = segOf(r, x, rec.seg); lerpAt(r, rec.seg, x, scratch); rec.x = scratch.x; rec.y = scratch.y; rec.z = scratch.z; rec.dirty = true; if (rec.box) rec.box.s = NaN;
  }
}
/* Terrain readiness: the DEM normally loads before any module (main.js awaits makeTerrain), so prepare() already stood on it. When it
   is late or swapped (a bare-earth grid replacing the surface one), the tables are re-seated: on the core's "terrain" event when it
   emits one, else a TERRAIN_POLL_MS poll of T.terrain (identity · ok · built · bare · model) for TERRAIN_POLL_N polls (≤ 60 s). */
function checkTerrain(why) {
  const sig = terrainKey(); if (sig === terrainSig && (T.terrain || null) === terrainRef) return false;
  terrainSig = sig; terrainRef = T.terrain || null; groundModel = modelName(); scheduleReheight(why); return true;
}
function watchTerrain() {
  terrainSig = terrainKey(); terrainRef = T.terrain || null; groundModel = modelName();
  try { const off = T.on("terrain", () => checkTerrain("terrain event")); if (typeof off === "function") offTerrain = off; } catch { /* core without events */ }
  pollsLeft = TERRAIN_POLL_N;
  pollTimer = setInterval(() => { try { checkTerrain("terrain poll"); } catch {} if (--pollsLeft <= 0) { clearInterval(pollTimer); pollTimer = null; } }, TERRAIN_POLL_MS);
}
/* lon/lat/z/heading at chainage s (route frame) — cards and the ride camera; the per-tick path uses segOf + lerpAt instead */
function sample(route, sAlong, out) {
  const s = route.s, n = s.length; let lo = 0, hi = n - 1; const x = clamp(sAlong, 0, route.len);
  while (lo < hi - 1) { const m = (lo + hi) >> 1; if (s[m] <= x) lo = m; else hi = m; }
  const t = (x - s[lo]) / Math.max(1e-6, s[hi] - s[lo]);
  out.lon = route.lon[lo] + (route.lon[hi] - route.lon[lo]) * t; out.lat = route.lat[lo] + (route.lat[hi] - route.lat[lo]) * t; out.z = route.z[lo] + (route.z[hi] - route.z[lo]) * t;
  out.heading = bearing(route.lon[lo], route.lat[lo], route.lon[hi], route.lat[hi]); return out;
}
/* render-table segment holding chainage x: walk from the hint (a train moves a few segments per tick), binary search on a far jump */
function segOf(route, x, hint) {
  const s = route.rs, n = s.length; let lo = hint;
  if (lo < 0 || lo > n - 2 || x < s[lo] - 2000 || x > s[lo + 1] + 2000) { lo = 0; let hi = n - 1; while (lo < hi - 1) { const m = (lo + hi) >> 1; if (s[m] <= x) lo = m; else hi = m; } }
  else { while (lo < n - 2 && s[lo + 1] <= x) lo++; while (lo > 0 && s[lo] > x) lo--; }
  return lo;
}
/* ECEF point at chainage x inside segment seg (LIFT m above the rail) → out; no trig, no allocation */
function lerpAt(route, seg, x, out) {
  const s = route.rs, X = route.xyz, j = 3 * seg, t = clamp((x - s[seg]) / Math.max(1e-6, s[seg + 1] - s[seg]), 0, 1);
  out.x = X[j] + (X[j + 3] - X[j]) * t; out.y = X[j + 1] + (X[j + 4] - X[j + 1]) * t; out.z = X[j + 2] + (X[j + 5] - X[j + 2]) * t; return out;
}
/* One record per departure, kept in D.recs[i] for reuse across its service life; `active` maps key → record while in service.
   Fields: timetable state (e, s, speed, dwell, nextIdx, station cursor k), segment cursor seg, ECEF position x/y/z + heading,
   rendering tier rep (0 point · 1 sprite · 2 box), pool entry ent, box slot, last written position w*, per-train rewrite threshold. */
function recFor(r, D, i) {
  let rec = D.recs[i];
  if (!rec) rec = D.recs[i] = { key: `${r.idx}:${D.dir}:${i}`, route: r, D, i, dep: D.deps[i], e: 0, s: -1, speed: 0, dwell: false, nextIdx: 0, k: 0, seg: -1,
    x: 0, y: 0, z: 0, hdg: 0, rep: 0, want: 0, ent: null, box: null, wx: 0, wy: 0, wz: 0, minMove2: 0, d2e: 0, dirty: true };
  return rec;
}
function activate(rec) { if (rec.ent) return; rec.ent = acquire(rec); rec.rep = 0; rec.want = 0; rec.dirty = true; rec.s = -1; active.set(rec.key, rec); needClass = true; }
function deactivate(rec) { if (!rec.ent) return; if (rec.box) freeSlot(rec.box); release(rec.ent); rec.ent = null; active.delete(rec.key); }
/* Advance the timetable to scene time d. Per direction the departures in service form one index window [lo, hi); records enter
   and leave at its edges (rare: one train every few seconds network-wide) and the rest are updated in place — no allocations. */
function advance(d) {
  const sec = serviceSecond(d);
  for (const r of routes) for (const D of r.dirs) {
    const deps = D.deps, P = D.prof, dur = P.dur, n = deps.length, last = P.arr.length - 1;
    let lo = 0, hi = n; while (lo < hi) { const m = (lo + hi) >> 1; if (deps[m] <= sec - dur) lo = m + 1; else hi = m; }   // first departure still running
    let a = lo, b = n; while (a < b) { const m = (a + b) >> 1; if (deps[m] <= sec) a = m + 1; else b = m; } hi = a;         // first departure not yet left
    if (lo !== D.lo || hi !== D.hi) {
      for (let i = D.lo; i < D.hi; i++) if ((i < lo || i >= hi) && D.recs[i]) deactivate(D.recs[i]);
      for (let i = lo; i < hi; i++) if (i < D.lo || i >= D.hi) activate(recFor(r, D, i));
      D.lo = lo; D.hi = hi;
    }
    for (let i = lo; i < hi; i++) {
      const rec = D.recs[i], e = sec - deps[i]; rec.e = e;
      let k = rec.k; while (k > 0 && P.dep[k] > e) k--; while (k < last && P.dep[k + 1] <= e) k++; rec.k = k;   // k = last station departed (or dwelling at k+1)
      let sDir, speed = 0, dwell = false, nextIdx;
      if (k >= P.legs.length) { sDir = P.st[last].s; nextIdx = -1; }
      else if (e >= P.arr[k + 1]) { sDir = P.st[k + 1].s; dwell = true; nextIdx = k + 1; }
      else { const tl = e - P.dep[k]; sDir = P.st[k].s + legDist(P.legs[k], tl); speed = legSpeed(P.legs[k], tl); nextIdx = k + 1; }
      rec.speed = speed; rec.dwell = dwell; rec.nextIdx = nextIdx;
      const s = D.dir > 0 ? sDir : r.len - sDir;
      if (s !== rec.s) { rec.s = s; const x = clamp(s, 0, r.len); rec.seg = segOf(r, x, rec.seg); lerpAt(r, rec.seg, x, scratch); rec.x = scratch.x; rec.y = scratch.y; rec.z = scratch.z; rec.hdg = r.hdg[rec.seg]; }
    }
  }
}

/* ---------------- rendering ---------------- */
function spriteFor(colour) {
  if (sprites.has(colour)) return sprites.get(colour);
  const cv = document.createElement("canvas"); cv.width = 24; cv.height = 96; const g = cv.getContext("2d");
  g.fillStyle = "rgba(0,0,0,0.45)"; g.beginPath(); g.roundRect(1, 1, 22, 94, 6); g.fill();
  g.fillStyle = colour; g.beginPath(); g.roundRect(3, 3, 18, 90, 5); g.fill();
  g.fillStyle = "rgba(255,255,255,0.55)"; for (let y = 8; y < 90; y += 15) g.fillRect(6, y, 12, 2);
  g.fillStyle = "#fff8d0"; g.fillRect(6, 3, 4, 3); g.fillRect(14, 3, 4, 3);
  sprites.set(colour, cv); return cv;
}
function ensurePools() {
  if (pts) return;
  pts = scene.primitives.add(new C.PointPrimitiveCollection()); bbs = scene.primitives.add(new C.BillboardCollection({ scene })); boxes = scene.primitives.add(new C.PrimitiveCollection());
  nearCap = T.state.quality === "low" ? 4 : 8; applyShow();   // box slots are created lazily by reclassify (nothing to build at load)
}
/* a collection is shown only while it has something to draw: a hidden collection skips its update() entirely */
function applyShow() { if (!pts) return; pts.show = visible; bbs.show = visible && nSpr > 0; boxes.show = visible && nBox > 0; }
function makeBoxTrain(slot) {   // 6 car primitives, created once per slot and moved via modelMatrix; hidden while the slot is free
  const cars = [], mats = [], id = { module: "trains", key: null, slot, get tip() { return tipOf(this.key); } };
  for (let i = 0; i < CARS; i++) {
    mats.push(new C.Matrix4());
    const prim = new C.Primitive({ geometryInstances: new C.GeometryInstance({ geometry: C.BoxGeometry.fromDimensions({ dimensions: new C.Cartesian3(CAR_W, CAR_LEN, CAR_H), vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
      attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(C.Color.GRAY) }, id }), appearance: new C.PerInstanceColorAppearance({ translucent: false, closed: true }), asynchronous: false, allowPicking: true, show: false });
    boxes.add(prim); cars.push(prim);
  }
  return { cars, mats, rec: null, id, colour: null, s: NaN };
}
function freeSlot(bt) { if (bt.rec) bt.rec.box = null; bt.rec = null; bt.id.key = null; bt.s = NaN; for (const p of bt.cars) if (p.show) p.show = false; }
function setBoxColour(bt, colour) {
  if (bt.colour === colour) return; let ok = true;
  for (const p of bt.cars) { if (!p.ready) { ok = false; continue; } const a = p.getGeometryInstanceAttributes(bt.id); if (a) a.color = C.ColorGeometryInstanceAttribute.toValue(colourOf(colour)); else ok = false; }
  if (ok) bt.colour = colour;
}
/* place the slot's cars behind the train's chainage (its front) along the track; LRT trains are 2 cars at LRT size (matrix scale) */
function placeBoxTrain(bt, rec) {
  const r = rec.route, isLrt = r.system !== "MRT", nCars = isLrt ? LRT_CARS : CARS, carLen = isLrt ? LRT_CAR_LEN : CAR_LEN, lift = (isLrt ? LRT_CAR_H : CAR_H) / 2 + 0.6 - LIFT;
  const dir = rec.D.dir, front = rec.s; let seg = rec.seg;
  for (let i = 0; i < bt.cars.length; i++) {
    const prim = bt.cars[i]; if (i >= nCars) { if (prim.show) prim.show = false; continue; }
    const x = clamp(front - dir * (i * (carLen + 0.6) + carLen / 2), 0, r.len); seg = segOf(r, x, seg); lerpAt(r, seg, x, scratch);
    C.Ellipsoid.WGS84.geodeticSurfaceNormal(scratch, normal); C.Cartesian3.multiplyByScalar(normal, lift, normal); C.Cartesian3.add(scratch, normal, scratch);
    const hd = r.hdg[seg]; hpr.heading = rad(dir > 0 ? hd : hd + 180); hpr.pitch = 0; hpr.roll = 0;
    const m = C.Transforms.headingPitchRollToFixedFrame(scratch, hpr, C.Ellipsoid.WGS84, C.Transforms.eastNorthUpToFixedFrame, bt.mats[i]);
    prim.modelMatrix = isLrt ? C.Matrix4.multiplyByScale(m, lrtScale, m) : m; if (!prim.show) prim.show = true;
  }
  bt.s = rec.s; setBoxColour(bt, r.colour);
}
const tmp = { lon: 0, lat: 0, z: 0, heading: 0 };   // sample() scratch for cards and the ride camera
function tipOf(key) { const st = active.get(key); if (!st) return "Simulated train"; const nx = st.nextIdx >= 0 ? st.D.prof.st[st.nextIdx].name : st.D.terminus; return `Simulated train · ${st.route.name} → ${st.D.terminus} · ${st.dwell ? "at" : "next"} ${nx}`; }

/* pool of (sprite, point) pairs, one per train in service, reused across departures; one atlas image per line colour */
function acquire(rec) {
  const r = rec.route; let ent = poolFree.pop();
  if (!ent) {
    const id = { module: "trains", key: rec.key, get tip() { return tipOf(this.key); } };
    ent = { id, colour: null, bb: bbs.add({ sizeInMeters: true, scale: 1.5, alignedAxis: C.Cartesian3.UNIT_Z, id, show: false }), pt: pts.add({ pixelSize: 6, color: C.Color.WHITE, outlineColor: OUTLINE, outlineWidth: 1, id, show: false, disableDepthTestDistance: 0 }) };
    pool.push(ent);
  }
  ent.id.key = rec.key;
  if (ent.colour !== r.colour) { ent.bb.setImage(`train:${r.colour}`, spriteFor(r.colour)); ent.pt.color = colourOf(r.colour); ent.colour = r.colour; }
  ent.bb.scale = r.system === "MRT" ? 1.5 : 0.7;    // 24×96 px → 36×144 m (MRT), 17×67 m (LRT)
  ent.pt.show = true; ent.bb.show = false;          // a new train is a point until the tier pass in the same tick
  return ent;
}
function release(ent) { ent.id.key = null; ent.bb.show = false; ent.pt.show = false; poolFree.push(ent); }

/* Rendering tiers for every train in service — run from tick when onCamera flagged a view change, when underground mode or the
   ridden train changed (needClass), and at least every RECLASS_MS:
   point (all) → sprite (≤ SPRITE_R from the view centre at street/district) → 6-car box (≤ BOX_R from the camera at street, or
   the ridden train), nearest first up to nearCap slots. Slots are created lazily, two per pass (a pass that ran out flags the next
   tick), so a first close-up costs little per frame yet reaches the cap within a few frames.
   Also sets each train's rewrite threshold (¼ px at its camera distance) used by draw(). */
function reclassify() {
  lastClass = performance.now(); needClass = false;
  const cam = lastCam, h = cam?.height ?? scene.camera.positionCartographic.height;
  band = cam?.band || (h < STREET_H ? "street" : h >= ISLAND_H ? "island" : "district");
  C.Cartesian3.clone(scene.camera.positionWC, camPos);
  const c = cam?.centre || cam;
  if (c && Number.isFinite(c.lon) && Number.isFinite(c.lat)) C.Cartesian3.fromDegrees(c.lon, c.lat, 0, C.Ellipsoid.WGS84, centrePos); else C.Cartesian3.clone(camPos, centrePos);
  const spritesOn = band !== "island", boxesOn = band === "street", R2s = SPRITE_R * SPRITE_R, R2b = BOX_R * BOX_R, f2 = PX_FRAC * PX_FRAC;
  const ugOn = !!(T.state.underground || T.state.mode === "underground");   // tunnels are hidden by the globe unless the twin is underground: no slots for trains nobody can see
  nearList.length = 0;
  for (const rec of active.values()) {
    const dxc = rec.x - centrePos.x, dyc = rec.y - centrePos.y, dzc = rec.z - centrePos.z, dxe = rec.x - camPos.x, dye = rec.y - camPos.y, dze = rec.z - camPos.z;
    const d2c = dxc * dxc + dyc * dyc + dzc * dzc, d2e = dxe * dxe + dye * dye + dze * dze;
    rec.d2e = d2e; rec.minMove2 = f2 * d2e; rec.want = spritesOn && d2c < R2s ? 1 : 0;
    if ((boxesOn && d2e < R2b && (ugOn || rec.route.rz[rec.seg] > UG_Z)) || rec.key === ridingKey) nearList.push(rec);
  }
  nearList.sort((a, b) => (a.key === ridingKey ? -1 : b.key === ridingKey ? 1 : a.d2e - b.d2e));
  boxesCapped = Math.max(0, nearList.length - nearCap); if (nearList.length > nearCap) nearList.length = nearCap;
  for (const rec of nearList) rec.want = 2;
  for (const bt of boxSlots) if (bt.rec && bt.rec.want !== 2) freeSlot(bt);
  let created = 0;
  for (const rec of nearList) {
    if (rec.box) continue;
    let bt = null; for (const b of boxSlots) if (!b.rec) { bt = b; break; }
    if (!bt) { if (boxSlots.length >= nearCap || created >= 2) { if (boxSlots.length < nearCap) needClass = true; rec.want = spritesOn ? 1 : 0; continue; } bt = makeBoxTrain(boxSlots.length); boxSlots.push(bt); created++; }   // out of new slots this pass but not capped: re-tier next tick, so the cap fills in a few frames, not one pair per second
    bt.rec = rec; bt.id.key = rec.key; bt.s = NaN; rec.box = bt;
  }
  nPt = nSpr = nBox = 0;
  for (const rec of active.values()) {
    let want = rec.want; const ent = rec.ent;
    if (want === 2 && !rec.box) want = rec.want = spritesOn ? 1 : 0;   // defensive: a box tier always has a slot
    if (want !== rec.rep) { rec.rep = want; rec.dirty = true; ent.pt.show = want === 0; ent.bb.show = want === 1; }
    if (want === 0) nPt++; else if (want === 1) nSpr++; else nBox++;
  }
  applyShow();
}
/* write positions: boxes exactly when the train moved; points/sprites only past their ¼ px threshold (or after a tier change) */
function draw() {
  for (const rec of active.values()) {
    const ent = rec.ent;
    if (rec.rep === 2) { const bt = rec.box; if (bt && (bt.s !== rec.s || rec.dirty || bt.colour !== rec.route.colour)) { placeBoxTrain(bt, rec); rec.dirty = false; } continue; }
    const dx = rec.x - rec.wx, dy = rec.y - rec.wy, dz = rec.z - rec.wz;
    if (!rec.dirty && dx * dx + dy * dy + dz * dz <= rec.minMove2) continue;
    rec.dirty = false; rec.wx = rec.x; rec.wy = rec.y; rec.wz = rec.z; scratch.x = rec.x; scratch.y = rec.y; scratch.z = rec.z;
    if (rec.rep === 1) { ent.bb.position = scratch; ent.bb.rotation = -rad(rec.hdg + (rec.D.dir > 0 ? 0 : 180)); } else ent.pt.position = scratch;
  }
}

function updateRow() {
  if (!rowNote) { const row = mod._row; if (!row) return; rowNote = document.createElement("div"); rowNote.className = "prov"; row.appendChild(rowNote); }
  const sp = T.viewer.clock.multiplier;
  rowNote.textContent = frozen ? `paused above 60× (clock ${sp}×) · ${active.size} trains` : `${active.size} trains on ${routes.length} routes · ${source}${depthSource ? ` · depths ${depthSource}` : ""} · ground: ${groundModel}${reheightJob ? " (re-seating…)" : ""}${sp > 1 ? ` · ${sp}×` : ""}`;
}

/* ---------------- card / ride ---------------- */
function etaText(st) { if (st.nextIdx < 0) return "terminus"; const P = st.D.prof, tArr = P.arr[st.nextIdx] - st.e; if (st.dwell) { const left = Math.max(0, P.dep[st.nextIdx] - st.e); return `dwelling · departs in ${Math.round(left)} s`; } return tArr <= 0 ? "arriving" : tArr < 90 ? `in ${Math.round(tArr)} s` : `in ${(tArr / 60).toFixed(1)} min`; }
function section(key) {
  const st = active.get(key); if (!st) return { id: "sim", title: "Simulated state", rows: [["State", "out of service"]] };
  const P = st.D.prof, nx = st.nextIdx >= 0 ? P.st[st.nextIdx] : null; sample(st.route, st.s, tmp);
  const dep = st.dep, hh = Math.floor((dep % 86400) / 3600), mm = Math.floor((dep % 3600) / 60);
  return { id: "sim", title: "Simulated state", badge: { text: "sim", kind: "sim" }, rows: [["Line", st.route.name], ["Direction", `to ${st.D.terminus}`], ["Next station", nx ? `${nx.name} · ${etaText(st)}` : "—"], ["State", st.dwell ? "dwelling at the platform" : st.speed > 0.5 ? `running · ${Math.round(st.speed * 3.6)} km/h` : "stopped"],
    ["Departed terminus", `${String(hh % 24).padStart(2, "0")}:${String(mm).padStart(2, "0")} SGT`], ["Level", tmp.z < -1 ? `${tmp.z.toFixed(0)} m below ground (tunnel${nx && nx.ug && nx.depth === null ? ", depth: default" : ""})` : tmp.z > 1.5 ? `+${tmp.z.toFixed(0)} m above ground (viaduct)` : "at grade"], ["Ground here", T.terrain?.ok ? `${groundAt(tmp.lon, tmp.lat).toFixed(0)} m · ${groundModel}` : null], ["Headway now", `${headwayAt(st.route.system, serviceSecond(T.state.time)) / 60} min`], ["Formation", st.route.system === "MRT" ? "6 cars (sim)" : st.route.system === "LRT" ? "2 cars (sim)" : "monorail (sim)"]].filter(r => r[1] != null) };
}
function showCard(key, show = true) {
  const st = active.get(key); if (!st) return null; cardKey = key;
  card = { title: `Simulated train · ${st.route.name}`, subtitle: `to ${st.D.terminus}`, badges: [{ text: "sim", kind: "sim" }, { text: st.route.osm ? "OSM geometry" : "official geometry", kind: st.route.osm ? "osm" : "official" }].concat(st.route.stations.some(s => s.ug && s.depth === null) ? [{ text: "approx", kind: "approx", title: "some station depths default to −20 m" }] : []),
    html: `<p class="tw-note">Timetable simulation: real train positions are not published. Headways by time of day, 30 s dwell, 1 m/s² acceleration on the ${st.route.osm ? "OpenStreetMap" : "official Master Plan 2025"} line geometry.${st.route.note ? ` ${esc(st.route.note)}.` : ""}</p>`,
    sections: [section(key)],
    actions: [{ label: ridingKey === key ? "Riding…" : "Ride", title: "Camera inside the front car", run() { ride(key); } }, { label: "Stop", title: "Stop riding and tracking", run() { stopRide(); } }],
    source: `${st.route.osm ? "Simulation · OpenStreetMap (ODbL)" : "Simulation · URA Master Plan 2025 rail layer (data.gov.sg) · station depths from docs/twin/UNDERGROUND_SOURCES.md"} · heights = local ground (${groundModel}) + rail level` };
  if (show) T.ui.card(card);
  if (cardTimer) clearInterval(cardTimer); cardTimer = setInterval(() => { if (T.ui.current() !== card) { clearInterval(cardTimer); cardTimer = null; return; } T.ui.cardSection(card, section(key)); }, 1000);
  return card;
}
function pick(picked) { if (!picked?.id || picked.id.module !== "trains" || !picked.id.key) return undefined; return showCard(picked.id.key, false); }
function ride(key) {
  ridingKey = key; needClass = true; if (T.state.mode !== "fly") T.camera.mode("fly");   // the ridden train gets its box this tick, before the camera sits inside the car
  T.camera.follow(() => { const st = active.get(key); if (!st) { stopRide(); return null; } const dir = st.D.dir; sample(st.route, st.s - dir * 2, tmp); const h = dir > 0 ? tmp.heading : (tmp.heading + 180) % 360; const [lon, lat] = offsetM(tmp.lon, tmp.lat, h, 1); return { lon, lat, height: groundAt(lon, lat) + tmp.z - seat(tmp.z) + 2.4, heading: h }; }, { offsetBack: 1, offsetUp: 0 });   // eye 2.4 m over the rail, which stands on the local ground
  T.ui.toast(`Riding a simulated ${active.get(key)?.route.name || "train"}`); if (card && cardKey === key) { card.actions[0].label = "Riding…"; T.ui.card(card); }
}
function stopRide() { if (ridingKey) { ridingKey = null; needClass = true; T.camera.follow(null); if (T.state.mode === "fly") T.camera.mode("orbit"); } }

/* ---------------- data ---------------- */
async function loadData() {
  let feats = null, stations = [], depthOf = () => null;
  try { const j = await T.data.json("rail/lines.json"); if (j?.features?.length) { feats = j.features; source = "official geometry (rail/lines.json)"; } } catch { /* lane E2 not landed yet */ }
  if (!feats) { const j = await T.data.geojson("../geo/mrt_lines.geojson"); feats = j.features; source = "official MP2025 geometry"; }
  let depths = null; try { depths = await T.data.json("underground/stations_depth.json"); } catch { depths = null; }
  if (depths) { depthOf = name => { const v = depths[name] ?? depths[Object.keys(depths).find(k => norm(k) === norm(name)) || ""]; const d = v && typeof v === "object" ? v.depth_m : (typeof v === "number" ? v : null); return typeof d === "number" ? d : null; }; depthSource = `${Object.values(depths).filter(v => typeof (v?.depth_m ?? v) === "number").length} researched, rest −20 m default`; }
  try { const j = await T.data.json("rail/stations.json"); const list = Array.isArray(j) ? j : Array.isArray(j?.stations) ? j.stations : Object.values(j || {});
    const ok = list.filter(s => s && typeof s.lon === "number" && typeof s.lat === "number" && s.name && (!s.status || s.status === "open"));
    if (ok.length) { stations = ok.map(s => ({ name: s.name, lines: (s.lines || []).map(l => typeof l === "string" ? l : l.code), lon: s.lon, lat: s.lat, r: 80, ug: (s.ground_level || "").toUpperCase() === "UNDERGROUND" || Object.values(s.ground_levels || {}).includes("UNDERGROUND"), depth: typeof s.depth_m === "number" && s.depth_m < 0 ? s.depth_m : null }));
      source = source.replace("geometry", "geometry + stations"); if (!depths) depthOf = name => stations.find(s => norm(s.name) === norm(name))?.depth ?? null; } } catch { /* lane E2 not landed yet: official polygons below */ }
  if (!stations.length) {
    const j = await T.data.geojson("../geo/mrt_stations.geojson");
    for (const f of j.features) { const g = f.geometry; const rings = g.type === "Polygon" ? [g.coordinates[0]] : g.type === "MultiPolygon" ? g.coordinates.map(p => p[0]) : []; if (!rings.length) continue;
      const ring = rings.sort((a, b) => b.length - a.length)[0], [cx, cy] = ringCentroid(ring); let r = 0; for (const p of ring) r = Math.max(r, distM(cx, cy, p[0], p[1]));
      stations.push({ name: f.properties.name, lines: (f.properties.lines || []).map(l => l.code), lon: cx, lat: cy, r: Math.min(r, 220), ug: (f.properties.ground_level || "").toUpperCase() === "UNDERGROUND" }); }
  }
  return { feats, stations, depthOf };
}

const mod = {
  id: "trains", label: "Trains (simulated timetable)", group: "Sim", defaultOn: true, simulated: true,
  provenance: "Timetable simulation on the official MP2025 rail geometry (data.gov.sg) — headways, dwell, accel; not real train positions",
  legend: [["#D42E12", "NSL"], ["#009645", "EWL"], ["#9900AA", "NEL"], ["#FA9E0D", "CCL"], ["#005EC4", "DTL"], ["#9D5B25", "TEL"], ["#748477", "LRT"], ["#F39C2B", "Sentosa"]],
  badges: [{ text: "sim", kind: "sim" }, { text: "official", kind: "official" }],
  async init(_T) {
    T = _T; scene = T.scene; ensurePools();
    const { feats, stations, depthOf } = await loadData();
    for (const svc of SERVICES) { try { const r = buildRoute(svc, feats, stations, depthOf); if (r) { routes.push(r); for (const m of r.missing) if (!missingSeen.has(`${svc.code}:${m}`)) { missingSeen.add(`${svc.code}:${m}`); stationsMissing.push(`${svc.code}:${m}`); } stationsMatched += r.stations.length - (svc.loop ? 1 : 0); } else console.warn("[twin] trains: no route for", svc.code, svc.name || ""); } catch (e) { console.warn("[twin] trains: route failed", svc.code, e); } }
    try { const other = await T.data.json("rail/other.json"); const se = buildSentosa(other); if (se) { routes.push(se); source += " · Sentosa Express on OSM geometry"; } } catch (e) { console.info("[twin] trains: Sentosa Express skipped", e.message); }
    routes.forEach(prepare); tableSamples = routes.reduce((n, r) => n + r.rs.length, 0); watchTerrain();
    if (stationsMissing.length) console.info("[twin] trains: stations not in the official layer (skipped):", stationsMissing.join(", "));
    T.on("mode", m => { if (ridingKey && m !== "fly") { ridingKey = null; needClass = true; T.camera.follow(null); } });
    T.on("card", c => { if (c !== card && cardTimer) { clearInterval(cardTimer); cardTimer = null; } });
    T.on("quality", q => { nearCap = q === "low" ? 4 : 8; needClass = true; });
    T.on("underground", () => { needClass = true; });   // tunnel trains hold box slots only in underground mode (reclassify's ugOn): re-tier now, not after the 1 s timer
    console.info("[twin] trains ready:", routes.length, "routes,", routes.reduce((n, r) => n + r.stations.length, 0), "station stops; gaps bridged:", routes.reduce((n, r) => n + r.gaps, 0), `· ${tableSamples} route samples on the ground (${groundModel})`);
  },
  setVisible(on) { visible = !!on; if (!on) stopRide(); else needClass = true; applyShow(); },
  onCamera(cam) {
    const prev = lastCam; lastCam = cam; if (!visible) return;
    // re-tier on a band change or a view-centre / height move; the RECLASS_MS timer in tick covers trains moving under a resting camera
    const c = cam.centre || cam, p = prev?.centre || prev;
    if (!prev || cam.band !== prev.band || !p || Math.abs(c.lon - p.lon) > 0.001 || Math.abs(c.lat - p.lat) > 0.001 || Math.abs((cam.height ?? 0) - (prev.height ?? 0)) > 50) needClass = true;
  },
  tick(dt, now) {
    if (!routes.length || !visible || !pts) return;
    const t0 = performance.now(), sp = T.viewer.clock.multiplier, playing = T.viewer.clock.shouldAnimate;
    frozen = playing && sp > MAX_SPEED_MULT;
    if (reheightJob) stepReheight();   // one slice of a ground re-seat (terrain appeared or changed) before this tick's positions
    if (!frozen) advance(now);
    if (needClass || t0 - lastClass > RECLASS_MS) reclassify();
    draw();
    const ms = performance.now() - t0; msFrame = msFrame ? msFrame * 0.95 + ms * 0.05 : ms;
    if (t0 - lastRow > 1000) { lastRow = t0; updateRow(); }
  },
  pick,
  routes: () => routes,
  keys: () => [...active.keys()],
  reheight(why) { scheduleReheight(why || "requested"); return tableSamples; },   // re-seat every route on the current ground (core / QA hook)
  stats() {
    const sec = T?.state?.time ? serviceSecond(T.state.time) : 0; let nextDeps = 0, running = 0, dwelling = 0, nP = 0, nS = 0, nB = 0, cars = 0;
    for (const r of routes) for (const D of r.dirs) for (const d of D.deps) if (d > sec && d <= sec + 600) nextDeps++;
    for (const st of active.values()) { if (st.dwell) dwelling++; else if (st.speed > 0.5) running++; if (st.rep === 2) nB++; else if (st.rep === 1) nS++; else nP++; }
    for (const bt of boxSlots) if (bt.rec) for (const p of bt.cars) if (p.show) cars++;
    const on = visible && !!pts;
    return { trains: active.size, running, dwelling, lines: new Set(routes.map(r => r.code)).size, routes: routes.length, next_departures_10min: nextDeps, stations_matched: stationsMatched, stations_missing: stationsMissing.length,
             gaps_bridged: routes.reduce((n, r) => n + r.gaps, 0), route_km: +(routes.reduce((n, r) => n + r.len, 0) / 1000).toFixed(1), ms_frame: +msFrame.toFixed(2), frozen: frozen ? 1 : 0, band,
             drawn: on ? active.size : 0, points: on ? nP : 0, sprites: on ? nS : 0, boxes: on ? nB : 0, box_cars: on ? cars : 0, box_slots: boxSlots.length, boxes_capped: boxesCapped, pool: pool.length, riding: ridingKey ? 1 : 0, source,
             ground: groundModel, route_samples: tableSamples, reheights, reheight_pending: reheightJob ? 1 : 0 };
  },
  destroy() {
    stopRide(); if (cardTimer) { clearInterval(cardTimer); cardTimer = null; }
    if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } if (offTerrain) { try { offTerrain(); } catch {} offTerrain = null; } reheightJob = null; tableSamples = 0;
    for (const c of [pts, bbs, boxes]) if (c) scene.primitives.remove(c); pts = bbs = boxes = null;
    pool = []; poolFree = []; boxSlots = []; nearList.length = 0; active.clear(); nPt = nSpr = nBox = 0;
    for (const r of routes) for (const D of r.dirs || []) { D.recs = []; D.lo = D.hi = 0; }
    routes = []; stationsMatched = 0; stationsMissing = []; missingSeen.clear(); if (rowNote) { rowNote.remove(); rowNote = null; }
  },
};
export default mod;
