/* Singapore twin — traffic simulation worker (lane S1). Owns the integration of N synthetic vehicles on roads/graph.json
   (CONTRACT §3.2) so the page thread only moves sprites. Everything here is SIMULATED: real vehicle positions are not public.
   Messages in : {type:"init", graphUrl, tunnelsUrl, n, seed, spawnBox, terrainUrl?, groundFallback?}  {type:"clock", simMs, speed, playing}
                 {type:"describe", v}  {type:"reload"}  {type:"count", n}  {type:"nodes"}  {type:"signals"} (re-post the signal table)
                 {type:"nodeZ", buf:Float32Array(nodes)} — ground height (m, ellipsoid) per graph node from the page thread (TWIN.geo.groundHeight)
   Messages out: {type:"ready", ...stats, needNodeZ, ground:"page"|"dem"|"none", nodeLL?:Float64Array(lon,lat per node; init/reload only)}
                 {type:"snap", buf:Float64Array(n*STRIDE), t:simMs, n, stepMs}  {type:"nodes", lonlat:Float64Array, n}  {type:"ground", source, n?, reason?}
                 {type:"load", ways:Int32Array, now:Uint16Array, perMin:Float32Array, t}  {type:"describe", v, info}  {type:"error", msg}
                 {type:"signals", gen, n, t, cycle, windows, axisTol, colours, node:Int32Array, lon:Float64Array, lat:Float64Array, axis:Float32Array, offset:Float32Array}
                   — the signal TABLE (one row per graph signal node: position, junction axis = bearing of its first incoming edge, cycle offset s),
                   posted once after every graph load/reload; vehicles.js re-emits it as TWIN "sim:signals" so signs.js lights its heads on this clock
                 {type:"signals:state", gen, n, t, phase:Uint8Array, colourA:Uint8Array, colourB:Uint8Array, nextA:Uint8Array, nextB:Uint8Array}
                   — the colours the cars obey at sim time t, 1 Hz (phase = s into the 90 s cycle; colour 1 green 2 amber 3 red per approach group;
                   next = s until that group's colour changes); vehicles.js re-emits it as "sim:signals:state"
   Signals (J-04): every signal node runs the fixed CYCLE below; approaches within 45° of the node's axis (or its reverse) are group A
   (green 0–40 s, amber 40–43), the rest group B (green 45–85, amber 85–88); the phase is (simMs/1000 + offset) mod CYCLE, the same
   arithmetic signs.js applies to the scene clock, so the lights the user sees are the lights the simulated cars stop at.
   Ground (J-01, 12-24): the globe is the DEM (depthTestAgainstTerrain), so every vehicle sits at local ground + tunnel depth + VEH_Z, never at
   an absolute 0.6 m. Ground per node comes from the page (nodeZ) or, GROUND_GRACE_MS after "ready" without it, from terrain/terrain.json +
   heights.bin sampled here with the page's own pixel-centre bilinear formula (CONTRACT Additions E1b); no terrain file = flat globe = 0.
   Page nodeZ → ground interpolated between the edge's two nodes; worker DEM → exact ground at the vehicle (grid stays resident, 18 MB,
   freed as soon as the page sends nodeZ). Velocity carries an up component (speed × edge slope) so page-side extrapolation follows the slope. */
const STRIDE = 10;            // x y z vx vy vz heading speed kind state   (ECEF metres, m/s, degrees, enum, enum)
const KIND = ["car", "taxi", "bus", "lorry"];
const CLASS_W = { motorway: 8, motorway_link: 4, trunk: 6, trunk_link: 3, primary: 5, primary_link: 2.5, secondary: 3, secondary_link: 1.5,
  tertiary: 2, tertiary_link: 1, residential: 1, unclassified: 1, living_street: 0.4, service: 0.3, busway: 0 };
const DEFAULT_SPEED_FALLBACK = { motorway: 90, trunk: 70, primary: 60, secondary: 50, tertiary: 50, residential: 40, service: 20 };
const CYCLE = 90, GREEN_A = [0, 40], AMBER_A = [40, 43], GREEN_B = [45, 85], AMBER_B = [85, 88];
const STOP_BACK = 8, VEH_LEN = 4.8, MIN_GAP = 8, HEADWAY_S = 0.6, ACC = 2.2, BRAKE = 5.5;
const SNAP_MS = 100, LOAD_MS = 5000, SIG_MS = 1000, MAX_SPEED_MULT = 60, SUBSTEP = 0.5;   // SIG_MS: signal-state post cadence (≤ 1 Hz, J-04)
const SIG_AXIS_TOL = 45;      // degrees: an approach within this of the node's axis (or its reverse) is group A
const VEH_Z = 0.6, MAX_SLOPE = 0.35, GROUND_GRACE_MS = 3000;   // metres above local ground · |dz/ds| cap for the slope velocity (DEM steps on short edges) · wait for the page's nodeZ
const KIND_SPEED = [1.0, 1.02, 0.85, 0.82];

let G = null;                 // graph arrays
let N = 0, rng = mulberry32(7);
let V = null;                 // vehicle typed arrays
let simMs = Date.now(), speed = 1, playing = true, lastClockReal = performance.now(), frozen = false;
let stepMsAvg = 0, timer = null, loadTimer = 0, sigTimer = 0, tunnelDepth = new Map(), inited = false, graphUrl = null, tunnelsUrl = null, spawnBox = null;
let respawns = 0, uturns = 0, entriesRing = null, ringSlot = 0, lastRingT = 0;
let nodeZ = null, pendingNodeZ = null, groundSrc = "none", groundTimer = 0, graphGen = 0, terrainUrl = null, groundFallback = true;   // ground per node (J-01)
let demAt = null;             // fallback only: (lon,lat) → DEM height over the resident grid (18 MB); null once the page supplies nodeZ

function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const rad = d => d * Math.PI / 180, deg = r => r * 180 / Math.PI;
function bearing(lon1, lat1, lon2, lat2) {
  const φ1 = rad(lat1), φ2 = rad(lat2), Δλ = rad(lon2 - lon1);
  const y = Math.sin(Δλ) * Math.cos(φ2), x = Math.cos(φ1) * Math.sin(φ2) - Math.sin(φ1) * Math.cos(φ2) * Math.cos(Δλ);
  return (deg(Math.atan2(y, x)) + 360) % 360;
}
const angDiff = (a, b) => { let d = Math.abs(a - b) % 360; return d > 180 ? 360 - d : d; };
/* WGS84 geodetic → ECEF (metres). */
const A = 6378137, E2 = 6.69437999014e-3;
function ecef(lon, lat, h, out, o) {
  const φ = rad(lat), λ = rad(lon), sφ = Math.sin(φ), cφ = Math.cos(φ), Nn = A / Math.sqrt(1 - E2 * sφ * sφ);
  out[o] = (Nn + h) * cφ * Math.cos(λ); out[o + 1] = (Nn + h) * cφ * Math.sin(λ); out[o + 2] = (Nn * (1 - E2) + h) * sφ;
}
/* ENU velocity (east/north from heading + speed, up = speed × road slope so the page's p + v·dt extrapolation follows the terrain) → ECEF. */
function enuVelocity(lon, lat, headingDeg, sp, up, out, o) {
  const φ = rad(lat), λ = rad(lon), h = rad(headingDeg), e = sp * Math.sin(h), n = sp * Math.cos(h);
  const sλ = Math.sin(λ), cλ = Math.cos(λ), sφ = Math.sin(φ), cφ = Math.cos(φ);
  out[o] = -sλ * e - sφ * cλ * n + cφ * cλ * up; out[o + 1] = cλ * e - sφ * sλ * n + cφ * sλ * up; out[o + 2] = cφ * n + sφ * up;
}

/* ---------------- graph ---------------- */
async function loadGraph() {
  const r = await fetch(graphUrl, { cache: "no-store" }); if (!r.ok) throw new Error(`graph ${r.status}`);
  const bytes = +r.headers.get("content-length") || 0; const g = await r.json();
  const nodes = g.nodes, nN = nodes.length / 2, edges = g.edges, nE = edges.length, classes = g.classes;
  const defSpeed = Object.assign({}, DEFAULT_SPEED_FALLBACK, g.default_speed || {});
  const classSpeed = classes.map(c => { if (defSpeed[c]) return defSpeed[c]; const base = c.replace(/_link$/, ""); if (defSpeed[base]) return c.endsWith("_link") ? Math.round(defSpeed[base] * 0.7) : defSpeed[base]; if (c === "living_street") return 30; return 50; });
  const classW = classes.map(c => CLASS_W[c] ?? 1);
  // directed edges: de = e*2 + dir ; dir 1 exists only for two-way edges
  const eFrom = new Int32Array(nE), eTo = new Int32Array(nE), eClass = new Uint8Array(nE), eOneway = new Uint8Array(nE), eLen = new Float32Array(nE), eLanes = new Uint8Array(nE), eLimit = new Float32Array(nE), eWay = new Int32Array(nE), eHead = new Float32Array(nE);
  const outCount = new Int32Array(nN + 1);
  for (let i = 0; i < nE; i++) {
    const e = edges[i]; eFrom[i] = e[0]; eTo[i] = e[1]; eClass[i] = e[2]; eOneway[i] = e[3] ? 1 : 0; eLen[i] = Math.max(0.5, e[4]); eLanes[i] = e[5] || 0;
    eLimit[i] = (e[6] || classSpeed[e[2]] || 50) / 3.6; eWay[i] = e[7];
    eHead[i] = bearing(nodes[e[0] * 2], nodes[e[0] * 2 + 1], nodes[e[1] * 2], nodes[e[1] * 2 + 1]);
    outCount[e[0] + 1]++; if (!eOneway[i]) outCount[e[1] + 1]++;
  }
  for (let i = 1; i <= nN; i++) outCount[i] += outCount[i - 1];
  const outStart = outCount, outList = new Int32Array(outStart[nN]), fill = outStart.slice(0, nN);
  for (let i = 0; i < nE; i++) { outList[fill[eFrom[i]]++] = i * 2; if (!eOneway[i]) outList[fill[eTo[i]]++] = i * 2 + 1; }
  // weakly connected components (union-find)
  const parent = new Int32Array(nN); for (let i = 0; i < nN; i++) parent[i] = i;
  const find = x => { while (parent[x] !== x) { parent[x] = parent[parent[x]]; x = parent[x]; } return x; };
  for (let i = 0; i < nE; i++) { const a = find(eFrom[i]), b = find(eTo[i]); if (a !== b) parent[a] = b; }
  const compSize = new Map(); let bigRoot = -1, bigSize = 0;
  for (let i = 0; i < nN; i++) { const r = find(i); const s = (compSize.get(r) || 0) + 1; compSize.set(r, s); if (s > bigSize) { bigSize = s; bigRoot = r; } }
  const inBig = new Uint8Array(nN); for (let i = 0; i < nN; i++) inBig[i] = find(i) === bigRoot ? 1 : 0;
  // signals: per node, the reference axis = heading of the first incoming edge; sigList = the distinct valid signal nodes in file order (the table's rows)
  const isSignal = new Uint8Array(nN), sigAxis = new Float32Array(nN), sigOffset = new Float32Array(nN), sigList = [];
  for (const n of g.signals || []) { if (!(Number.isInteger(n) && n >= 0 && n < nN) || isSignal[n]) continue; isSignal[n] = 1; sigAxis[n] = -1; sigOffset[n] = ((n * 2654435761) >>> 0) % CYCLE; sigList.push(n); }
  for (let i = 0; i < nE; i++) { if (isSignal[eTo[i]] && sigAxis[eTo[i]] < 0) sigAxis[eTo[i]] = eHead[i]; if (!eOneway[i] && isSignal[eFrom[i]] && sigAxis[eFrom[i]] < 0) sigAxis[eFrom[i]] = (eHead[i] + 180) % 360; }
  for (let n = 0; n < nN; n++) if (isSignal[n] && sigAxis[n] < 0) sigAxis[n] = 0;
  // tunnel depth per way (from underground/road_tunnels.json when present)
  const eZ = new Float32Array(nE);
  if (tunnelDepth.size) for (let i = 0; i < nE; i++) { const d = tunnelDepth.get(eWay[i]); if (d !== undefined) eZ[i] = d; }
  // spawn candidates: directed edges inside the largest component and the Singapore spawn box, weight = class weight × length
  const cand = [], cw = [];
  let acc = 0;
  for (let i = 0; i < nE; i++) {
    if (!inBig[eFrom[i]]) continue; const w = classW[eClass[i]]; if (w <= 0) continue;
    const lon = (nodes[eFrom[i] * 2] + nodes[eTo[i] * 2]) / 2, lat = (nodes[eFrom[i] * 2 + 1] + nodes[eTo[i] * 2 + 1]) / 2;
    if (spawnBox && !inSpawnBox(lon, lat)) continue;
    cand.push(i * 2); acc += w * eLen[i]; cw.push(acc);
    if (!eOneway[i]) { cand.push(i * 2 + 1); acc += w * eLen[i]; cw.push(acc); }
  }
  G = { nN, nE, nodes, classes, classW, classSpeed, eFrom, eTo, eClass, eOneway, eLen, eLanes, eLimit, eWay, eHead, eZ, outStart, outList, inBig, bigSize, nComp: compSize.size,
        isSignal, sigAxis, sigOffset, sigList: Int32Array.from(sigList), names: g.names || {}, cand: Int32Array.from(cand), cw: Float64Array.from(cw), bytes, src: g.src || "", nSignals: sigList.length,
        deHead: new Int32Array(nE * 2).fill(-1), deTail: new Int32Array(nE * 2).fill(-1), deCount: new Uint16Array(nE * 2) };
  graphGen++; nodeZ = null; groundSrc = "none"; if (groundTimer) { clearTimeout(groundTimer); groundTimer = 0; }   // node ids changed: ground must be re-sampled
  if (demAt) { nodeZ = sampleNodes(demAt); groundSrc = "dem"; }                                                    // resident DEM: new nodes sampled at once
}

/* ---------------- ground per node (J-01) ---------------- */
function setNodeZ(src) {
  const z = src instanceof Float32Array ? src : src instanceof ArrayBuffer ? new Float32Array(src) : (ArrayBuffer.isView(src) || Array.isArray(src)) ? Float32Array.from(src) : null;
  if (!z) throw new Error("nodeZ: expected a Float32Array with one ground height per graph node");
  if (!G) { pendingNodeZ = z; return; }                                                   // graph still loading: applied after it
  if (z.length !== G.nN) { postMessage({ type: "ground", source: groundSrc, rejected: z.length, expected: G.nN }); return; }
  nodeZ = z; groundSrc = "page"; demAt = null; if (groundTimer) { clearTimeout(groundTimer); groundTimer = 0; }   // the page's ground is authoritative; the grid is freed
  postMessage({ type: "ground", source: "page", n: z.length });
}
/* Fallback: no nodeZ from the page GROUND_GRACE_MS after "ready" → read the DEM the page itself renders (terrain/terrain.json + heights.bin,
   uint16 LE, h = raw*scale+offset) and sample it at every node with main.js's heightAt formula. The page's own nodeZ always wins when it comes. */
function scheduleGround() {
  if (groundTimer) clearTimeout(groundTimer);
  if (!groundFallback) return;
  const gen = graphGen;
  groundTimer = setTimeout(async () => {
    groundTimer = 0; if (nodeZ || !G || gen !== graphGen) return;
    try {
      const { dem, meta } = await sampleTerrain();
      if (nodeZ || gen !== graphGen) return;                                              // the page answered meanwhile, or the graph was reloaded
      demAt = dem; nodeZ = sampleNodes(dem); groundSrc = "dem";
      postMessage({ type: "ground", source: "dem", n: nodeZ.length, src: meta.source || null, px_m: meta.px_m ?? null });
    } catch (e) { postMessage({ type: "ground", source: "none", reason: String(e && e.message || e) }); }
  }, GROUND_GRACE_MS);
}
async function sampleTerrain() {
  const metaUrl = terrainUrl || new URL("../terrain/terrain.json", graphUrl).href;
  const r = await fetch(metaUrl); if (!r.ok) throw new Error(`terrain.json ${r.status} (flat globe: vehicles stay at ${VEH_Z} m)`);
  const meta = await r.json(); if (!meta.bin) throw new Error("terrain.json without heights.bin (png only): ground needs the page's nodeZ");
  const rb = await fetch(new URL(meta.bin, metaUrl).href); if (!rb.ok) throw new Error(`${meta.bin} ${rb.status}`);
  const grid = new Uint16Array(await rb.arrayBuffer()), W = meta.w, H = meta.h;
  if (grid.length !== W * H) throw new Error(`${meta.bin} has ${grid.length} samples, terrain.json says ${W}×${H}`);
  const [bw, bs, be, bn] = meta.bbox, scale = meta.scale ?? 0.1, offset = meta.offset ?? 0;
  const dem = (lon, lat) => {                                                             // = main.js heightAt: pixel centres (CONTRACT Additions, E1b), bilinear, sea/outside = 0
    if (lon < bw || lon > be || lat < bs || lat > bn) return 0;
    let fx = (lon - bw) / (be - bw) * W - 0.5, fy = (bn - lat) / (bn - bs) * H - 0.5;
    fx = fx < 0 ? 0 : fx > W - 1 ? W - 1 : fx; fy = fy < 0 ? 0 : fy > H - 1 ? H - 1 : fy;
    const x0 = Math.floor(fx), y0 = Math.floor(fy), x1 = x0 + 1 < W ? x0 + 1 : W - 1, y1 = y0 + 1 < H ? y0 + 1 : H - 1, tx = fx - x0, ty = fy - y0;
    const r0 = y0 * W, r1 = y1 * W;
    const h = ((grid[r0 + x0] * (1 - tx) + grid[r0 + x1] * tx) * (1 - ty) + (grid[r1 + x0] * (1 - tx) + grid[r1 + x1] * tx) * ty) * scale + offset;
    return h > 0 ? h : 0;
  };
  return { dem, meta };
}
function sampleNodes(dem) { const nodes = G.nodes, z = new Float32Array(G.nN); for (let i = 0; i < G.nN; i++) z[i] = dem(nodes[i * 2], nodes[i * 2 + 1]); return z; }
function inSpawnBox(lon, lat) {
  // Singapore only (JB / Batam roads sit in the same extract until lane E1b clips the graph): main island + southern islands
  if (lat < 1.15 || lat > 1.4705 || lon < 103.60 || lon > 104.10) return false;
  if (lon < 103.625 && lat > 1.33) return false;            // Gelang Patah side of the Second Link
  if (lat > 1.4525 && lon < 103.79) return false;           // Johor Bahru north of the Causeway (Woodlands checkpoint is 1.4495)
  return true;
}
const deEdge = de => de >> 1, deDir = de => de & 1;
const deFrom = de => deDir(de) ? G.eTo[de >> 1] : G.eFrom[de >> 1];
const deTo = de => deDir(de) ? G.eFrom[de >> 1] : G.eTo[de >> 1];
const deHeading = de => deDir(de) ? (G.eHead[de >> 1] + 180) % 360 : G.eHead[de >> 1];
const deReverse = de => G.eOneway[de >> 1] ? -1 : de ^ 1;

/* ---------------- vehicles ---------------- */
function allocVehicles(n) {
  N = n;
  V = { de: new Int32Array(n), pos: new Float32Array(n), spd: new Float32Array(n), kind: new Uint8Array(n), state: new Uint8Array(n), fac: new Float32Array(n),
        ahead: new Int32Array(n).fill(-1), behind: new Int32Array(n).fill(-1), still: new Float32Array(n), uturn: new Uint8Array(n), sigAhead: new Uint8Array(n) };
  for (let v = 0; v < n; v++) spawn(v, true);
}
function pickKind(cls) {
  const r = rng(); const c = G.classes[cls] || "";
  if (c === "busway") return 2;
  if (c.startsWith("motorway") || c.startsWith("trunk")) return r < 0.62 ? 0 : r < 0.74 ? 1 : r < 0.80 ? 2 : 3;
  if (c === "service" || c === "unclassified") return r < 0.62 ? 0 : r < 0.70 ? 1 : r < 0.74 ? 2 : 3;
  return r < 0.70 ? 0 : r < 0.82 ? 1 : r < 0.88 ? 2 : 3;        // car 70 · taxi 12 · bus 6 · lorry/van 12
}
function spawn(v, initial) {
  if (!initial) unlink(v);
  const r = rng() * G.cw[G.cw.length - 1]; let lo = 0, hi = G.cw.length - 1;
  while (lo < hi) { const m = (lo + hi) >> 1; if (G.cw[m] < r) lo = m + 1; else hi = m; }
  const de = G.cand[lo], len = G.eLen[de >> 1];
  V.de[v] = de; V.kind[v] = pickKind(G.eClass[de >> 1]); V.fac[v] = 0.8 + rng() * 0.2; V.state[v] = 0; V.still[v] = 0; V.uturn[v] = 0;
  const limit = G.eLimit[de >> 1] * V.fac[v] * KIND_SPEED[V.kind[v]]; V.spd[v] = limit * (0.5 + rng() * 0.5);
  insertSorted(v, de, rng() * Math.max(0.5, len - 1));
  if (!initial) respawns++;
}
/* Queue per directed edge: head = furthest along (leader) … tail = last entered. `ahead[v]` is the vehicle in front. */
function insertSorted(v, de, pos) {
  V.pos[v] = pos; let cur = G.deHead[de], prev = -1;
  while (cur >= 0 && V.pos[cur] >= pos) { prev = cur; cur = V.behind[cur]; }
  // prev is ahead of v (or -1 → v becomes head), cur is behind v (or -1 → v becomes tail)
  V.ahead[v] = prev; V.behind[v] = cur;
  if (prev >= 0) V.behind[prev] = v; else G.deHead[de] = v;
  if (cur >= 0) V.ahead[cur] = v; else G.deTail[de] = v;
  G.deCount[de]++;
}
function unlink(v) {
  const de = V.de[v], a = V.ahead[v], b = V.behind[v];
  if (a >= 0) V.behind[a] = b; else G.deHead[de] = b;
  if (b >= 0) V.ahead[b] = a; else G.deTail[de] = a;
  V.ahead[v] = V.behind[v] = -1; G.deCount[de]--;
}
function appendTail(v, de, pos) {
  const t = G.deTail[de];
  if (t >= 0) pos = Math.max(0, Math.min(pos, V.pos[t] - VEH_LEN - 1));
  V.pos[v] = pos; V.ahead[v] = t; V.behind[v] = -1;
  if (t >= 0) V.behind[t] = v; else G.deHead[de] = v;
  G.deTail[de] = v; G.deCount[de]++;
}
function todFactor(ms) {
  const h = ((ms / 3.6e6) + 8) % 24;                 // SGT hour (UTC+8, no DST)
  if ((h >= 7 && h < 9) || (h >= 17 && h < 20)) return 0.55;
  if (h >= 22 || h < 6) return 1.0;
  return 0.8;
}
/* Signal clock (J-04). Allocation-free: step() asks per vehicle per substep. */
const sigPhase = (node, ms) => ((ms / 1000) + G.sigOffset[node]) % CYCLE;                                   // seconds into the cycle
const sigOnA = (node, hdg) => { const axis = G.sigAxis[node]; return angDiff(hdg, axis) <= SIG_AXIS_TOL || angDiff(hdg, (axis + 180) % 360) <= SIG_AXIS_TOL; };
/* 1 green · 2 amber · 3 red for one approach group at cycle time t (s). */
function groupColour(onA, t) {
  const g0 = onA ? GREEN_A[0] : GREEN_B[0], g1 = onA ? GREEN_A[1] : GREEN_B[1], a0 = onA ? AMBER_A[0] : AMBER_B[0], a1 = onA ? AMBER_A[1] : AMBER_B[1];
  if (t >= g0 && t < g1) return 1; if (t >= a0 && t < a1) return 2; return 3;
}
/* Seconds until that group's colour next changes (group B's red at 88–90 s runs on into the next cycle's 0–45 s). */
function groupNext(onA, t) {
  const g0 = onA ? GREEN_A[0] : GREEN_B[0], g1 = onA ? GREEN_A[1] : GREEN_B[1], a1 = onA ? AMBER_A[1] : AMBER_B[1];
  if (t < g0) return g0 - t; if (t < g1) return g1 - t; if (t < a1) return a1 - t; return CYCLE - t + g0;
}
/* 0 none · 1 green · 2 amber · 3 red  for a vehicle approaching `node` with travel bearing `hdg` at sim time ms. */
function signalState(node, hdg, ms) {
  if (!G.isSignal[node]) return 0;
  return groupColour(sigOnA(node, hdg), sigPhase(node, ms));
}
/* The signal TABLE — static per graph generation (node ids, hence offsets, change on reload): one row per signal node. */
function postSignalTable() {
  const list = G.sigList, n = list.length, node = new Int32Array(n), lon = new Float64Array(n), lat = new Float64Array(n), axis = new Float32Array(n), offset = new Float32Array(n);
  for (let i = 0; i < n; i++) { const k = list[i]; node[i] = k; lon[i] = G.nodes[k * 2]; lat[i] = G.nodes[k * 2 + 1]; axis[i] = G.sigAxis[k]; offset[i] = G.sigOffset[k]; }
  postMessage({ type: "signals", gen: graphGen, n, t: simMs, cycle: CYCLE, windows: { A: { green: GREEN_A.slice(), amber: AMBER_A.slice() }, B: { green: GREEN_B.slice(), amber: AMBER_B.slice() } },
                axisTol: SIG_AXIS_TOL, colours: ["none", "green", "amber", "red"], node, lon, lat, axis, offset }, [node.buffer, lon.buffer, lat.buffer, axis.buffer, offset.buffer]);
}
/* The colours the cars obey right now, per table row, 1 Hz (≈ 26 KB for 5 k nodes). */
function postSignalState() {
  const list = G.sigList, n = list.length, phase = new Uint8Array(n), colourA = new Uint8Array(n), colourB = new Uint8Array(n), nextA = new Uint8Array(n), nextB = new Uint8Array(n);
  for (let i = 0; i < n; i++) { const t = sigPhase(list[i], simMs); phase[i] = t; colourA[i] = groupColour(true, t); colourB[i] = groupColour(false, t); nextA[i] = Math.ceil(groupNext(true, t)); nextB[i] = Math.ceil(groupNext(false, t)); }
  postMessage({ type: "signals:state", gen: graphGen, n, t: simMs, phase, colourA, colourB, nextA, nextB }, [phase.buffer, colourA.buffer, colourB.buffer, nextA.buffer, nextB.buffer]);
}
function chooseNext(v, de) {
  const node = deTo(de), s = G.outStart[node], e = G.outStart[node + 1], rev = deReverse(de), hdg = deHeading(de), bus = V.kind[v] === 2;
  let total = 0, best = -1; const opts = [], ws = [];
  for (let i = s; i < e; i++) {
    const nd = G.outList[i]; if (nd === rev) continue;
    const c = G.classes[G.eClass[nd >> 1]]; if (c === "busway" && !bus) continue;
    const turn = angDiff(hdg, deHeading(nd)); if (turn > 150 && e - s > 2) continue;
    const w = (G.classW[G.eClass[nd >> 1]] + 0.2) * (1.15 + Math.cos(rad(turn))) * (G.deCount[nd] > 12 ? 0.3 : 1);
    opts.push(nd); ws.push(w); total += w;
  }
  if (!opts.length) { if (rev >= 0) { uturns++; V.uturn[v]++; return rev; } return -2; }
  let r = rng() * total; for (let i = 0; i < opts.length; i++) { r -= ws[i]; if (r <= 0) { best = opts[i]; break; } }
  return best < 0 ? opts[opts.length - 1] : best;
}

function step(dt, ms) {
  const tod = todFactor(ms);
  for (let v = 0; v < N; v++) {
    const de = V.de[v], e = de >> 1, len = G.eLen[e];
    let target = G.eLimit[e] * tod * V.fac[v] * KIND_SPEED[V.kind[v]], state = 0;
    // leader on the same directed edge
    const a = V.ahead[v];
    if (a >= 0) {
      const gap = V.pos[a] - V.pos[v] - VEH_LEN, want = MIN_GAP + HEADWAY_S * V.spd[v];
      if (gap <= 1.5) { target = 0; state = 2; }
      else if (gap < want) { target = Math.min(target, Math.max(0, V.spd[a] * (gap / want) + (gap - MIN_GAP) * 0.4)); if (target < 0.5) state = 2; }
    }
    // signal at the end node
    const node = deTo(de); let sig = 0;
    if (G.isSignal[node]) {
      sig = signalState(node, deHeading(de), ms); const stopAt = len - STOP_BACK, dist = stopAt - V.pos[v];
      if ((sig === 3 || (sig === 2 && dist > 6)) && dist > -1) {
        const vStop = Math.sqrt(Math.max(0, 2 * 3.0 * Math.max(0, dist)));           // speed from which 3 m/s² braking still stops at the line
        if (vStop < target) { target = vStop; if (dist < 1.0) { target = 0; state = 1; } else if (target < 0.6) state = 1; }
      }
    }
    V.sigAhead[v] = sig;
    // kinematics
    let sp = V.spd[v]; const dv = target - sp; sp += dv > 0 ? Math.min(dv, ACC * dt) : Math.max(dv, -BRAKE * dt); if (sp < 0.02) sp = 0;
    V.spd[v] = sp; let pos = V.pos[v] + sp * dt;
    if (state === 1 && pos > len - STOP_BACK) pos = len - STOP_BACK;
    V.state[v] = state;
    V.still[v] = sp < 0.1 ? V.still[v] + dt : 0;
    if (V.still[v] > 240) { spawn(v, false); continue; }            // gridlock breaker (counted)
    if (pos >= len) {
      const nd = chooseNext(v, de);
      if (nd === -2) { spawn(v, false); continue; }                   // one-way dead end: respawn elsewhere
      unlink(v); V.de[v] = nd; appendTail(v, nd, Math.min(pos - len, 3)); bumpWay(G.eWay[nd >> 1]);
      if (V.uturn[v] > 3) { V.uturn[v] = 0; spawn(v, false); continue; }
    } else V.pos[v] = pos;
  }
}
/* way-load ring: entries per way over the last 60 s (12 slots × 5 s) */
function bumpWay(way) { let slot = entriesRing.get(way); if (!slot) { slot = new Uint16Array(12); entriesRing.set(way, slot); } slot[ringSlot]++; }
function rotateRing() { ringSlot = (ringSlot + 1) % 12; for (const slot of entriesRing.values()) slot[ringSlot] = 0; }

/* ---------------- loop ---------------- */
function tickLoop() {
  const nowReal = performance.now();
  const sp = playing ? speed : 0; frozen = !playing || speed > MAX_SPEED_MULT;
  const dtSim = frozen ? 0 : (SNAP_MS / 1000) * sp;
  const t0 = performance.now();
  if (dtSim > 0) { let left = dtSim; while (left > 1e-6) { const h = Math.min(SUBSTEP, left); simMs += h * 1000; step(h, simMs); left -= h; } }
  const ms = performance.now() - t0; stepMsAvg = stepMsAvg ? stepMsAvg * 0.9 + ms * 0.1 : ms;
  postSnapshot(ms);
  if (nowReal - loadTimer >= LOAD_MS) { loadTimer = nowReal; rotateRing(); postLoad(); }
  if (nowReal - sigTimer >= SIG_MS) { sigTimer = nowReal; postSignalState(); }
}
function postSnapshot(stepMs) {
  const buf = new Float64Array(N * STRIDE); let moving = 0, queued = 0, red = 0;
  for (let v = 0; v < N; v++) {
    const de = V.de[v], e = de >> 1, f = deFrom(de), t = deTo(de), len = G.eLen[e], u = Math.min(1, V.pos[v] / len);
    const lon = G.nodes[f * 2] + (G.nodes[t * 2] - G.nodes[f * 2]) * u, lat = G.nodes[f * 2 + 1] + (G.nodes[t * 2 + 1] - G.nodes[f * 2 + 1]) * u;
    const o = v * STRIDE, hdg = deHeading(de), sp = frozen ? 0 : V.spd[v];
    let gz = 0, up = 0;                                                                   // local ground along the edge + slope velocity (J-01)
    if (nodeZ) { const zf = nodeZ[f], zt = nodeZ[t]; gz = demAt ? demAt(lon, lat) : zf + (zt - zf) * u; let sl = (zt - zf) / len; if (sl > MAX_SLOPE) sl = MAX_SLOPE; else if (sl < -MAX_SLOPE) sl = -MAX_SLOPE; up = sp * sl; }
    ecef(lon, lat, gz + G.eZ[e] + VEH_Z, buf, o); enuVelocity(lon, lat, hdg, sp, up, buf, o + 3);
    buf[o + 6] = hdg; buf[o + 7] = V.spd[v]; buf[o + 8] = V.kind[v]; buf[o + 9] = V.state[v];
    if (V.spd[v] > 0.5) moving++; else if (V.state[v] === 1) red++; else queued++;
  }
  postMessage({ type: "snap", buf, t: simMs, n: N, stepMs, moving, queued, red, frozen, respawns, uturns }, [buf.buffer]);
}
function postLoad() {
  const ways = [], now = [], perMin = [];
  const counts = new Map();
  for (let v = 0; v < N; v++) { const w = G.eWay[V.de[v] >> 1]; counts.set(w, (counts.get(w) || 0) + 1); }
  for (const [w, c] of counts) { ways.push(w); now.push(c); const slot = entriesRing.get(w); let s = 0; if (slot) for (let i = 0; i < 12; i++) s += slot[i]; perMin.push(s); }
  for (const [w, slot] of entriesRing) { if (counts.has(w)) continue; let s = 0; for (let i = 0; i < 12; i++) s += slot[i]; if (!s) { entriesRing.delete(w); continue; } ways.push(w); now.push(0); perMin.push(s); }
  postMessage({ type: "load", ways: Int32Array.from(ways), now: Uint16Array.from(now), perMin: Float32Array.from(perMin), t: simMs });
}
function describe(v) {
  if (!G || !V || v < 0 || v >= N) return null;
  const de = V.de[v], e = de >> 1, node = deTo(de), way = G.eWay[e], hdg = deHeading(de);
  const name = G.names[way] || null, cls = G.classes[G.eClass[e]];
  // next junction = other named ways meeting at the end node
  const others = new Set(); for (let i = G.outStart[node]; i < G.outStart[node + 1]; i++) { const n2 = G.names[G.eWay[G.outList[i] >> 1]]; if (n2 && n2 !== name) others.add(n2); }
  const sig = V.sigAhead[v], f = deFrom(de), u = Math.min(1, V.pos[v] / G.eLen[e]);
  const gz = !nodeZ ? 0 : demAt ? demAt(G.nodes[f * 2] + (G.nodes[node * 2] - G.nodes[f * 2]) * u, G.nodes[f * 2 + 1] + (G.nodes[node * 2 + 1] - G.nodes[f * 2 + 1]) * u) : nodeZ[f] + (nodeZ[node] - nodeZ[f]) * u;
  // the signal ahead as the table/state messages describe it: its phase now, seconds to its next colour for this approach, and that colour
  let signalPhase = null, signalNextS = null, signalNext = null, signalGroup = null;
  if (G.isSignal[node]) { const onA = sigOnA(node, hdg), t = sigPhase(node, simMs), nx = groupNext(onA, t); signalPhase = Math.floor(t); signalNextS = Math.ceil(nx); signalNext = ["none", "green", "amber", "red"][groupColour(onA, (t + nx + 0.5) % CYCLE)]; signalGroup = onA ? "A" : "B"; }
  return { kind: KIND[V.kind[v]], road: name, cls, ref: null, groundM: nodeZ ? +gz.toFixed(1) : null, groundSrc, speedKmh: Math.round(V.spd[v] * 3.6), limitKmh: Math.round(G.eLimit[e] * 3.6), oneway: !!G.eOneway[e], lanes: G.eLanes[e] || null,
           distToNode: Math.max(0, Math.round(G.eLen[e] - V.pos[v])), nextJunction: [...others].slice(0, 2).join(" / ") || null, signalNode: !!G.isSignal[node],
           signal: ["none", "green", "amber", "red"][sig], signalPhase, signalNextS, signalNext, signalGroup, signalCycle: CYCLE, nodeId: node,
           state: ["moving", "stopped at signal", "queued", "frozen"][V.state[v]] || "moving", heading: Math.round(hdg), wayId: way, depth: G.eZ[e] || 0,
           todFactor: todFactor(simMs) };
}

function postReady(extra, withNodes) {
  const m = { type: "ready", n: N, nodes: G.nN, edges: G.nE, component: G.bigSize, componentShare: +(G.bigSize / G.nN).toFixed(3), components: G.nComp, signals: G.nSignals, candidates: G.cand.length, bytes: G.bytes, src: G.src, tunnelWays: tunnelDepth.size,
              needNodeZ: !nodeZ, ground: groundSrc, ...extra };
  if (withNodes) { m.nodeLL = Float64Array.from(G.nodes); postMessage(m, [m.nodeLL.buffer]); } else postMessage(m);   // lon,lat per node so the page can sample its ground
}
async function init(msg) {
  graphUrl = msg.graphUrl; tunnelsUrl = msg.tunnelsUrl || null; terrainUrl = msg.terrainUrl || null; groundFallback = msg.groundFallback !== false; spawnBox = msg.spawnBox !== false; rng = mulberry32(msg.seed || 7);
  if (tunnelsUrl) { try { const r = await fetch(tunnelsUrl); if (r.ok) { const j = await r.json(); for (const f of j.features || []) { const d = f.properties?.depth_m; if (typeof d !== "number") continue; for (const w of f.properties?.way_ids || []) tunnelDepth.set(+String(w).replace(/^w/, ""), d); } } } catch (e) { /* tunnels optional */ } }
  await loadGraph(); entriesRing = new Map(); ringSlot = 0;
  if (pendingNodeZ) { if (pendingNodeZ.length === G.nN) { nodeZ = pendingNodeZ; groundSrc = "page"; } pendingNodeZ = null; }
  allocVehicles(msg.n || 4000); inited = true;
  postReady(undefined, true); postSignalTable();
  if (timer) clearInterval(timer); loadTimer = performance.now(); sigTimer = 0; timer = setInterval(tickLoop, SNAP_MS);   // sigTimer 0: the first tick posts a state at once
  scheduleGround();
}
onmessage = async ev => {
  const m = ev.data;
  try {
    if (m.type === "init") await init(m);
    else if (m.type === "clock") { simMs = m.simMs; speed = m.speed; playing = m.playing; lastClockReal = performance.now(); }
    else if (m.type === "describe") postMessage({ type: "describe", v: m.v, info: describe(m.v) });
    else if (m.type === "nodeZ") setNodeZ(m.buf ?? m.nodeZ ?? m.z);
    else if (m.type === "nodes" && G) { const ll = Float64Array.from(G.nodes); postMessage({ type: "nodes", lonlat: ll, n: G.nN }, [ll.buffer]); }
    else if (m.type === "count" && inited) { if (timer) clearInterval(timer); G.deHead.fill(-1); G.deTail.fill(-1); G.deCount.fill(0); allocVehicles(m.n); timer = setInterval(tickLoop, SNAP_MS); postReady(); }
    else if (m.type === "signals" && G) postSignalTable();   // a late consumer may ask for the table again
    else if (m.type === "reload" && inited) { if (timer) clearInterval(timer); timer = null; const n = N; await loadGraph(); entriesRing = new Map(); allocVehicles(n); postReady({ reloaded: true }, true); postSignalTable(); sigTimer = 0; timer = setInterval(tickLoop, SNAP_MS); scheduleGround(); }
  } catch (e) { postMessage({ type: "error", msg: String(e && e.message || e) }); }
};
