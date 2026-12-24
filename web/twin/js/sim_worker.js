/* Singapore twin — traffic simulation worker (lane S1). Owns the integration of N synthetic vehicles on roads/graph.json
   (CONTRACT §3.2) so the page thread only moves sprites. Everything here is SIMULATED: real vehicle positions are not public.
   Messages in : {type:"init", graphUrl, tunnelsUrl, n, seed, spawnBox}  {type:"clock", simMs, speed, playing}
                 {type:"describe", v}  {type:"reload"}  {type:"count", n}
   Messages out: {type:"ready", ...stats}  {type:"snap", buf:Float64Array(n*STRIDE), t:simMs, n, stepMs}
                 {type:"load", ways:Int32Array, now:Uint16Array, perMin:Float32Array, t}  {type:"describe", v, info}  {type:"error", msg} */
const STRIDE = 10;            // x y z vx vy vz heading speed kind state   (ECEF metres, m/s, degrees, enum, enum)
const KIND = ["car", "taxi", "bus", "lorry"];
const CLASS_W = { motorway: 8, motorway_link: 4, trunk: 6, trunk_link: 3, primary: 5, primary_link: 2.5, secondary: 3, secondary_link: 1.5,
  tertiary: 2, tertiary_link: 1, residential: 1, unclassified: 1, living_street: 0.4, service: 0.3, busway: 0 };
const DEFAULT_SPEED_FALLBACK = { motorway: 90, trunk: 70, primary: 60, secondary: 50, tertiary: 50, residential: 40, service: 20 };
const CYCLE = 90, GREEN_A = [0, 40], AMBER_A = [40, 43], GREEN_B = [45, 85], AMBER_B = [85, 88];
const STOP_BACK = 8, VEH_LEN = 4.8, MIN_GAP = 8, HEADWAY_S = 0.6, ACC = 2.2, BRAKE = 5.5;
const SNAP_MS = 100, LOAD_MS = 5000, MAX_SPEED_MULT = 60, SUBSTEP = 0.5;
const KIND_SPEED = [1.0, 1.02, 0.85, 0.82];

let G = null;                 // graph arrays
let N = 0, rng = mulberry32(7);
let V = null;                 // vehicle typed arrays
let simMs = Date.now(), speed = 1, playing = true, lastClockReal = performance.now(), frozen = false;
let stepMsAvg = 0, timer = null, loadTimer = 0, tunnelDepth = new Map(), inited = false, graphUrl = null, tunnelsUrl = null, spawnBox = null;
let respawns = 0, uturns = 0, entriesRing = null, ringSlot = 0, lastRingT = 0;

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
function enuVelocity(lon, lat, headingDeg, sp, out, o) {
  const φ = rad(lat), λ = rad(lon), h = rad(headingDeg), e = sp * Math.sin(h), n = sp * Math.cos(h);
  const sλ = Math.sin(λ), cλ = Math.cos(λ), sφ = Math.sin(φ), cφ = Math.cos(φ);
  out[o] = -sλ * e - sφ * cλ * n; out[o + 1] = cλ * e - sφ * sλ * n; out[o + 2] = cφ * n;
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
  // signals: per node, the reference axis = heading of the first incoming edge
  const isSignal = new Uint8Array(nN), sigAxis = new Float32Array(nN), sigOffset = new Float32Array(nN);
  for (const n of g.signals || []) { isSignal[n] = 1; sigAxis[n] = -1; sigOffset[n] = ((n * 2654435761) >>> 0) % CYCLE; }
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
        isSignal, sigAxis, sigOffset, names: g.names || {}, cand: Int32Array.from(cand), cw: Float64Array.from(cw), bytes, src: g.src || "", nSignals: (g.signals || []).length,
        deHead: new Int32Array(nE * 2).fill(-1), deTail: new Int32Array(nE * 2).fill(-1), deCount: new Uint16Array(nE * 2) };
}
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
/* 0 none · 1 green · 2 amber · 3 red  for a vehicle approaching `node` with travel bearing `hdg` at sim time ms. */
function signalState(node, hdg, ms) {
  if (!G.isSignal[node]) return 0;
  const t = ((ms / 1000) + G.sigOffset[node]) % CYCLE;
  const axis = G.sigAxis[node], onA = angDiff(hdg, axis) <= 45 || angDiff(hdg, (axis + 180) % 360) <= 45;
  const [g0, g1] = onA ? GREEN_A : GREEN_B, [a0, a1] = onA ? AMBER_A : AMBER_B;
  if (t >= g0 && t < g1) return 1; if (t >= a0 && t < a1) return 2; return 3;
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
}
function postSnapshot(stepMs) {
  const buf = new Float64Array(N * STRIDE); let moving = 0, queued = 0, red = 0;
  for (let v = 0; v < N; v++) {
    const de = V.de[v], e = de >> 1, f = deFrom(de), t = deTo(de), len = G.eLen[e], u = Math.min(1, V.pos[v] / len);
    const lon = G.nodes[f * 2] + (G.nodes[t * 2] - G.nodes[f * 2]) * u, lat = G.nodes[f * 2 + 1] + (G.nodes[t * 2 + 1] - G.nodes[f * 2 + 1]) * u;
    const o = v * STRIDE, hdg = deHeading(de), sp = frozen ? 0 : V.spd[v];
    ecef(lon, lat, G.eZ[e] + 0.6, buf, o); enuVelocity(lon, lat, hdg, sp, buf, o + 3);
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
  const sig = V.sigAhead[v];
  return { kind: KIND[V.kind[v]], road: name, cls, ref: null, speedKmh: Math.round(V.spd[v] * 3.6), limitKmh: Math.round(G.eLimit[e] * 3.6), oneway: !!G.eOneway[e], lanes: G.eLanes[e] || null,
           distToNode: Math.max(0, Math.round(G.eLen[e] - V.pos[v])), nextJunction: [...others].slice(0, 2).join(" / ") || null, signalNode: !!G.isSignal[node],
           signal: ["none", "green", "amber", "red"][sig], state: ["moving", "stopped at signal", "queued", "frozen"][V.state[v]] || "moving", heading: Math.round(hdg), wayId: way, depth: G.eZ[e] || 0,
           todFactor: todFactor(simMs) };
}

async function init(msg) {
  graphUrl = msg.graphUrl; tunnelsUrl = msg.tunnelsUrl || null; spawnBox = msg.spawnBox !== false; rng = mulberry32(msg.seed || 7);
  if (tunnelsUrl) { try { const r = await fetch(tunnelsUrl); if (r.ok) { const j = await r.json(); for (const f of j.features || []) { const d = f.properties?.depth_m; if (typeof d !== "number") continue; for (const w of f.properties?.way_ids || []) tunnelDepth.set(+String(w).replace(/^w/, ""), d); } } } catch (e) { /* tunnels optional */ } }
  await loadGraph(); entriesRing = new Map(); ringSlot = 0;
  allocVehicles(msg.n || 4000); inited = true;
  postMessage({ type: "ready", n: N, nodes: G.nN, edges: G.nE, component: G.bigSize, componentShare: +(G.bigSize / G.nN).toFixed(3), components: G.nComp, signals: G.nSignals, candidates: G.cand.length, bytes: G.bytes, src: G.src, tunnelWays: tunnelDepth.size });
  if (timer) clearInterval(timer); loadTimer = performance.now(); timer = setInterval(tickLoop, SNAP_MS);
}
onmessage = async ev => {
  const m = ev.data;
  try {
    if (m.type === "init") await init(m);
    else if (m.type === "clock") { simMs = m.simMs; speed = m.speed; playing = m.playing; lastClockReal = performance.now(); }
    else if (m.type === "describe") postMessage({ type: "describe", v: m.v, info: describe(m.v) });
    else if (m.type === "count" && inited) { if (timer) clearInterval(timer); G.deHead.fill(-1); G.deTail.fill(-1); G.deCount.fill(0); allocVehicles(m.n); timer = setInterval(tickLoop, SNAP_MS); postMessage({ type: "ready", n: N, nodes: G.nN, edges: G.nE, component: G.bigSize, componentShare: +(G.bigSize / G.nN).toFixed(3), components: G.nComp, signals: G.nSignals, candidates: G.cand.length, bytes: G.bytes, src: G.src, tunnelWays: tunnelDepth.size }); }
    else if (m.type === "reload" && inited) { if (timer) clearInterval(timer); timer = null; const n = N; await loadGraph(); entriesRing = new Map(); allocVehicles(n); postMessage({ type: "ready", n: N, nodes: G.nN, edges: G.nE, component: G.bigSize, componentShare: +(G.bigSize / G.nN).toFixed(3), components: G.nComp, signals: G.nSignals, candidates: G.cand.length, bytes: G.bytes, src: G.src, tunnelWays: tunnelDepth.size, reloaded: true }); timer = setInterval(tickLoop, SNAP_MS); }
  } catch (e) { postMessage({ type: "error", msg: String(e && e.message || e) }); }
};
