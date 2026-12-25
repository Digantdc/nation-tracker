/* Singapore twin — simulated traffic (lane S1). SIM badge everywhere: synthetic vehicles on the real OSM road graph
   (roads/graph.json, CONTRACT §3.2); real car positions are not public. The integration runs in sim_worker.js (Web Worker)
   at 10 Hz; this thread extrapolates positions (p + v·dt in ECEF) and moves PointPrimitives (far) / Billboard sprites (near).
   Pick → card with Ride along · Track · Stop; TWIN.sim.registerDrive makes the core's Drive button ride a vehicle.
   Emits TWIN "sim:load" {wayId: vehiclesNow} and "sim:flow" {wayId: vehiclesPerMin} every 5 s for roads.js.
   Signals (J-04): re-emits the worker's signal TABLE as "sim:signals" {gen, n, t, cycle, windows:{A:{green,amber},B:{…}}, axisTol, colours,
   node:Int32Array, lon:Float64Array, lat:Float64Array, axis:Float32Array, offset:Float32Array} once per graph generation (signs.js lights
   every head within 60 m of a row on that row's offset + axis — the colours the cars obey) and the worker's 1 Hz colours as
   "sim:signals:state" {gen, n, t, phase, colourA, colourB, nextA, nextB} (Uint8Arrays per table row; colour 1 green 2 amber 3 red, next = s
   to the group's next colour). mod.signals() returns the table for a listener that loaded late; mod.signalAt(lon, lat, heading?, date?)
   reads the nearest row's colour on the page clock. All SIM: real signal timings are not published. */
import { esc, deg, clamp } from "./util.js?v=5";

const C = window.Cesium;
const STRIDE = 10;
const KIND = ["car", "taxi", "bus", "lorry"], KIND_LABEL = ["Car", "Taxi", "Bus", "Lorry / van"];
const KIND_HEX = ["#d7dbe2", "#f2c531", "#3fae6a", "#aab4c0"];
const CAR_TINTS = ["#f1f3f6", "#cfd5dd", "#9aa6b5", "#4c5a6b", "#7fa7d8", "#b94a48", "#2f3b4c", "#d9d2c5"];
const SPRITE_PX = { car: [12, 26], taxi: [12, 26], bus: [14, 56], lorry: [13, 38] };     // px at 0.2 m/px → 2.4×5.2 m, bus 2.8×11 m
const M_PER_PX = 0.2;
const NEAR_R = 2500, SPRITE_MAX_CAM_H = 2000, POINT_UPDATE_SPLIT = 3;

let T, scene, pts, bbs, worker, ready = false, info = {}, lastErr = null;
let N = 0, snap = null, snapT = 0, snapMeta = { moving: 0, queued: 0, red: 0, frozen: false, respawns: 0, uturns: 0, stepMs: 0 }, snapshots = 0;
let ptRefs = [], ids = [], bbPool = [], slotVeh = null, vehSlot = null, slotKind = null, spriteCap = 800, spritesOn = false, nearCount = 0;
let hiddenRide = -1, ptsShown = false, rr = 0, msFrame = 0, msFrameMax = 0, lastClockPost = 0, lastSpeed = -1, lastPlaying = null, night = null, visible = true;
let lastCam = null, loadNow = new Map(), loadPerMin = new Map(), loadT = 0, graphBytes = 0, headTimer = null;
let riding = -1, tracking = -1, trackTimer = null, card = null, cardVeh = -1, describeCache = new Map(), requested = -1, rowNote = null;
let sigTable = null, sigState = null, sigCells = null, sigStatePosts = 0, sigTables = 0;   // traffic-signal table (per graph generation) + the worker's latest 1 Hz colours (J-04)
const scratch = new C.Cartesian3(), carto = new C.Cartographic();
const M_LON = 111320, M_LAT = 110574, SIG_NEAR = 60;                                        // metres per degree near the equator · signalAt search radius (= signs.js SIM_NEAR)
const angDiff = (a, b) => { let d = Math.abs(a - b) % 360; return d > 180 ? 360 - d : d; };
const sprites = new Map();   // key → canvas

const speedMult = () => T.viewer?.clock?.multiplier ?? 1;
const isNight = d => { const h = ((d.getTime() / 3.6e6) + 8) % 24; return h >= 18.75 || h < 6.75; };
const vehicleCount = () => {
  const q = new URLSearchParams(location.search).get("vehicles"); if (q) return clamp(+q || 4000, 100, 20000);
  const ql = T.state.quality; return ql === "low" ? 1500 : ql === "max" ? 10000 : 4000;
};

/* ---------- sprites (top-down, canvas) ---------- */
function sprite(kind, nightMode) {
  const key = `${kind}:${nightMode ? "n" : "d"}`; if (sprites.has(key)) return sprites.get(key);
  const [w, h] = SPRITE_PX[kind], cv = document.createElement("canvas"); cv.width = w * 4; cv.height = h * 4;
  const g = cv.getContext("2d"); g.scale(4, 4);
  const body = kind === "car" ? "#ffffff" : KIND_HEX[KIND.indexOf(kind)];
  const rr = (x, y, ww, hh, r) => { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + ww, y, x + ww, y + hh, r); g.arcTo(x + ww, y + hh, x, y + hh, r); g.arcTo(x, y + hh, x, y, r); g.arcTo(x, y, x + ww, y, r); g.closePath(); };
  g.fillStyle = nightMode ? "#0b0d12" : "rgba(0,0,0,0.35)"; rr(0.5, 0.5, w - 1, h - 1, 2.5); g.fill();           // shadow / dark outline
  g.fillStyle = body; rr(1.5, 1.5, w - 3, h - 3, 2); g.fill();
  g.fillStyle = nightMode ? "#1a2230" : "#2b3542";                                                               // glass
  if (kind === "bus") { rr(3, 3, w - 6, 5, 1); g.fill(); for (let y = 10; y < h - 6; y += 6) { rr(2.5, y, 2.5, 4, 0.5); g.fill(); rr(w - 5, y, 2.5, 4, 0.5); g.fill(); } }
  else if (kind === "lorry") { rr(3, 3, w - 6, 5, 1); g.fill(); g.fillStyle = nightMode ? "#5c6673" : "#8e98a4"; rr(2, 11, w - 4, h - 13, 1); g.fill(); }
  else { rr(3, 6, w - 6, 5, 1); g.fill(); rr(3, h - 9, w - 6, 3.5, 1); g.fill(); if (kind === "taxi") { g.fillStyle = "#1c1c1c"; rr(w / 2 - 2, 12, 4, 3, 0.8); g.fill(); } }
  // lights: brighter at night (headlights white-yellow at the top = front, tail lights red at the bottom)
  g.fillStyle = nightMode ? "#fff5c8" : "#e8e4d0"; g.fillRect(2, 1, 2.5, 1.6); g.fillRect(w - 4.5, 1, 2.5, 1.6);
  g.fillStyle = nightMode ? "#ff5a4a" : "#b23a30"; g.fillRect(2, h - 2.6, 2.5, 1.6); g.fillRect(w - 4.5, h - 2.6, 2.5, 1.6);
  if (nightMode) { g.fillStyle = "rgba(255,240,190,0.35)"; g.beginPath(); g.moveTo(1, 1); g.lineTo(w - 1, 1); g.lineTo(w + 3, -8); g.lineTo(-3, -8); g.closePath(); g.fill(); }
  sprites.set(key, cv); return cv;
}
const tintOf = (v, kind) => {
  if (kind !== 0) return C.Color.WHITE;
  const c = C.Color.fromCssColorString(CAR_TINTS[(v * 7) % CAR_TINTS.length]); return c;
};

/* ---------- worker ---------- */
function startWorker() {
  worker = new Worker(new URL("./sim_worker.js?v=5", import.meta.url));
  worker.onmessage = ev => {
    const m = ev.data;
    if (m.type === "ready") { ready = true; info = m; graphBytes = m.bytes; N = m.n; buildPrimitives(); if (m.reloaded) T.ui.toast("Traffic sim: road graph reloaded"); console.info("[twin] vehicles worker ready", m.n, "vehicles ·", m.component, "nodes in the largest component"); }
    else if (m.type === "snap") onSnap(m);
    else if (m.type === "load") onLoad(m);
    else if (m.type === "signals") onSignals(m);
    else if (m.type === "signals:state") onSignalState(m);
    else if (m.type === "describe") onDescribe(m);
    else if (m.type === "error") { lastErr = m.msg; console.warn("[twin] vehicles worker:", m.msg); }
  };
  worker.onerror = e => { lastErr = e.message; console.error("[twin] vehicles worker failed", e.message); };
  worker.postMessage({ type: "init", graphUrl: new URL(T.data.url("roads/graph.json"), location.href).href, tunnelsUrl: new URL(T.data.url("underground/road_tunnels.json"), location.href).href, n: vehicleCount(), seed: 7 });
}
function postClock(now, force) {
  const clock = T.viewer.clock, sp = clock.multiplier, pl = clock.shouldAnimate, t = performance.now();
  if (!force && sp === lastSpeed && pl === lastPlaying && t - lastClockPost < 1000) return;
  lastSpeed = sp; lastPlaying = pl; lastClockPost = t; worker.postMessage({ type: "clock", simMs: now.getTime(), speed: sp, playing: pl });
}

/* ---------- primitives ---------- */
function buildPrimitives() {
  if (pts) { scene.primitives.remove(pts); pts = null; } if (bbs) { scene.primitives.remove(bbs); bbs = null; }
  pts = scene.primitives.add(new C.PointPrimitiveCollection()); bbs = scene.primitives.add(new C.BillboardCollection({ scene }));
  pts.show = visible; bbs.show = visible && spritesOn; ptsShown = false;
  ptRefs = new Array(N); ids = new Array(N); const pxs = T.state.quality === "low" ? 3 : 4;
  for (let v = 0; v < N; v++) {
    const id = { module: "vehicles", key: v, get tip() { return tipOf(v); } }; ids[v] = id;
    ptRefs[v] = pts.add({ position: C.Cartesian3.ZERO, color: C.Color.fromCssColorString("#cfd5dd"), pixelSize: pxs, id, disableDepthTestDistance: 0, show: false });
  }
  spriteCap = T.state.quality === "low" ? 400 : 800; bbPool = new Array(spriteCap); slotVeh = new Int32Array(spriteCap).fill(-1); slotKind = new Int8Array(spriteCap).fill(-1); vehSlot = new Int32Array(N).fill(-1);
  for (let s = 0; s < spriteCap; s++) bbPool[s] = bbs.add({ position: C.Cartesian3.ZERO, image: sprite("car", false), show: false, sizeInMeters: true, scale: M_PER_PX, alignedAxis: C.Cartesian3.UNIT_Z, verticalOrigin: C.VerticalOrigin.CENTER, horizontalOrigin: C.HorizontalOrigin.CENTER });
}
function tipOf(v) {
  if (!snap) return "Simulated vehicle";
  const o = v * STRIDE, k = snap[o + 8] | 0, sp = Math.round(snap[o + 7] * 3.6), d = describeCache.get(v);
  return `Simulated ${KIND[k]} · ${sp} km/h${d?.road ? ` · ${d.road}` : ""}`;
}
function onSnap(m) {
  snap = m.buf; snapT = m.t; snapshots++; snapMeta = m; N = m.n;
  if (!ptRefs.length || ptRefs.length !== N) return;
  if (!ptsShown) { ptsShown = true; for (let v = 0; v < N; v++) { ptRefs[v].position = extrapolate(v, 0, scratch); ptRefs[v].show = true; } }
  // kinds/colours of points are set once (vehicles keep their kind until respawn, which keeps the kind too — respawn changes kind rarely; refresh every 50th snapshot)
  if (snapshots % 50 === 1) for (let v = 0; v < N; v++) { const k = snap[v * STRIDE + 8] | 0; ptRefs[v].color = C.Color.fromCssColorString(KIND_HEX[k]); }
  assignSprites();
}
/* Near set → billboard slots (10 Hz). */
function assignSprites() {
  if (!spritesOn || !lastCam) { if (nearCount) { for (let s = 0; s < spriteCap; s++) if (slotVeh[s] >= 0) { ptRefs[slotVeh[s]].show = true; bbPool[s].show = false; slotVeh[s] = -1; } vehSlot.fill(-1); nearCount = 0; } return; }
  const cam = scene.camera.positionWC, cx = cam.x, cy = cam.y, cz = cam.z, r2 = NEAR_R * NEAR_R;
  const near = [];
  for (let v = 0; v < N; v++) { const o = v * STRIDE, dx = snap[o] - cx, dy = snap[o + 1] - cy, dz = snap[o + 2] - cz, d2 = dx * dx + dy * dy + dz * dz; if (d2 < r2) near.push([d2, v]); }
  near.sort((a, b) => a[0] - b[0]); if (near.length > spriteCap) near.length = spriteCap;
  const keep = new Uint8Array(N); for (const [, v] of near) keep[v] = 1;
  const free = [];
  for (let s = 0; s < spriteCap; s++) { const v = slotVeh[s]; if (v >= 0 && !keep[v]) { ptRefs[v].show = true; bbPool[s].show = false; vehSlot[v] = -1; slotVeh[s] = -1; } if (slotVeh[s] < 0) free.push(s); }
  const nm = night ?? false;
  for (const [, v] of near) {
    if (vehSlot[v] >= 0) continue; const s = free.pop(); if (s === undefined) break;
    const k = snap[v * STRIDE + 8] | 0, bb = bbPool[s];
    bb.setImage(`veh:${KIND[k]}:${nm ? "n" : "d"}`, sprite(KIND[k], nm)); bb.color = nm ? C.Color.WHITE : tintOf(v, k); bb.id = ids[v]; bb.show = true; slotKind[s] = k;
    slotVeh[s] = v; vehSlot[v] = s; ptRefs[v].show = false;
  }
  nearCount = near.length;
}
function reimageSprites() { const nm = night ?? false; for (let s = 0; s < spriteCap; s++) { const v = slotVeh[s]; if (v < 0) continue; const k = slotKind[s]; bbPool[s].setImage(`veh:${KIND[k]}:${nm ? "n" : "d"}`, sprite(KIND[k], nm)); bbPool[s].color = nm ? C.Color.WHITE : tintOf(v, k); } }

/* ---------- per frame ---------- */
function extrapolate(v, e, out) { const o = v * STRIDE; out.x = snap[o] + snap[o + 3] * e; out.y = snap[o + 1] + snap[o + 4] * e; out.z = snap[o + 2] + snap[o + 5] * e; return out; }
function tick(dt, now) {
  if (!worker) return; postClock(now, false);
  if (!ready || !snap || !ptRefs.length || ptRefs.length !== N) return;
  const t0 = performance.now();
  const nm = isNight(now); if (nm !== night) { night = nm; reimageSprites(); }
  const sp = speedMult(), e = snapMeta.frozen ? 0 : clamp((now.getTime() - snapT) / 1000, 0, 0.3 * Math.max(1, sp) + 0.2);
  // near sprites every frame (the ridden vehicle itself is hidden: the chase camera sits right behind it)
  for (let s = 0; s < spriteCap; s++) { const v = slotVeh[s]; if (v < 0) continue; const bb = bbPool[s]; bb.position = extrapolate(v, e, scratch); bb.rotation = -snap[v * STRIDE + 6] * Math.PI / 180; if (v === riding) { bb.show = false; } else if (!bb.show && hiddenRide === v) { bb.show = true; } }
  if (riding !== hiddenRide) { if (hiddenRide >= 0) { const s0 = vehSlot[hiddenRide]; if (s0 >= 0) bbPool[s0].show = true; else ptRefs[hiddenRide].show = true; } hiddenRide = riding; if (riding >= 0 && vehSlot[riding] < 0) ptRefs[riding].show = false; }
  // far points: a third of them per frame (round robin)
  const chunk = Math.ceil(N / POINT_UPDATE_SPLIT); let v = rr;
  for (let i = 0; i < chunk; i++, v++) { if (v >= N) v = 0; if (vehSlot[v] >= 0) continue; ptRefs[v].position = extrapolate(v, e, scratch); }
  rr = v;
  const ms = performance.now() - t0; msFrame = msFrame ? msFrame * 0.95 + ms * 0.05 : ms; if (ms > msFrameMax) msFrameMax = ms;
  if (!tick._note || performance.now() - tick._note > 1000) { tick._note = performance.now(); updateRow(); }
}
function updateRow() {
  if (!rowNote) { const row = mod._row; if (!row) return; rowNote = document.createElement("div"); rowNote.className = "prov"; row.appendChild(rowNote); }
  const sp = speedMult();
  rowNote.textContent = !ready ? (lastErr ? `sim failed: ${lastErr}` : "loading the road graph…") :
    snapMeta.frozen ? (T.viewer.clock.shouldAnimate ? `paused above 60× (clock ${sp}×) · ${N.toLocaleString()} vehicles` : `paused with the clock · ${N.toLocaleString()} vehicles`) :
    `${N.toLocaleString()} vehicles · ${snapMeta.moving.toLocaleString()} moving · ${(snapMeta.queued + snapMeta.red).toLocaleString()} waiting · ${msFrame.toFixed(1)} ms/frame${sp > 1 ? ` · ${sp}×` : ""}`;
}

/* ---------- camera / visibility ---------- */
function onCamera(cam) {
  lastCam = cam; const on = cam.height < SPRITE_MAX_CAM_H;
  if (on !== spritesOn) { spritesOn = on; if (bbs) bbs.show = visible && spritesOn; if (!on) assignSprites(); }
}
function setVisible(on) { visible = on; if (pts) pts.show = on; if (bbs) bbs.show = on && spritesOn; if (!on) stopFollow(); }

/* ---------- load for roads.js ---------- */
function onLoad(m) {
  loadNow = new Map(); loadPerMin = new Map(); const obj = {}, flow = {};
  for (let i = 0; i < m.ways.length; i++) { const w = m.ways[i]; loadNow.set(w, m.now[i]); loadPerMin.set(w, m.perMin[i]); if (m.now[i]) obj[w] = m.now[i]; if (m.perMin[i]) flow[w] = m.perMin[i]; }
  loadT = m.t; T.emit("sim:load", obj); T.emit("sim:flow", flow);
}

/* ---------- traffic signals for signs.js and cards (J-04): the worker owns the clock, this thread only forwards and reads ---------- */
const sigCell = (lon, lat) => `${Math.floor(lon * 1000)},${Math.floor(lat * 1000)}`;   // 0.001° cells (≈ 111 m), the same key signs.js uses
function onSignals(m) {
  const { type, ...table } = m;                                                           // the message minus its routing field = the event payload
  if (!(table.n > 0) || !table.lon || !table.offset) return;
  table.source = "sim_worker.js fixed 90 s cycle — SIMULATED, real signal timings are not published";
  sigTable = table; sigState = null; sigTables++;
  sigCells = new Map(); for (let i = 0; i < table.n; i++) { const k = sigCell(table.lon[i], table.lat[i]); let c = sigCells.get(k); if (!c) sigCells.set(k, c = []); c.push(i); }
  T.emit("sim:signals", table);
  console.info("[twin] vehicles: signal table", table.n, "nodes → sim:signals (signs.js heads now share the cars' clock)");
}
function onSignalState(m) {
  if (!sigTable || m.gen !== sigTable.gen || m.n !== sigTable.n) return;                  // a state from before a graph reload
  const { type, ...state } = m; sigState = state; sigStatePosts++; T.emit("sim:signals:state", state);
}
/* colour · seconds to the next colour · that colour, for one approach group at cycle time x (s) — the worker's groupColour/groupNext in table terms */
function groupAt(tbl, onA, x) {
  const w = onA ? tbl.windows.A : tbl.windows.B, [g0, g1] = w.green, [a0, a1] = w.amber;
  const colour = x >= g0 && x < g1 ? "green" : x >= a0 && x < a1 ? "amber" : "red";
  const next = x < g0 ? g0 - x : x < g1 ? g1 - x : x < a1 ? a1 - x : tbl.cycle - x + g0;
  return { colour, next, nextColour: colour === "green" ? "amber" : colour === "amber" ? "red" : "green" };
}
/* Nearest simulated signal node within 60 m and its colour for an approach heading (degrees; omitted = group A) at `date` (default: the scene clock). */
function signalAt(lon, lat, heading, date) {
  if (!sigTable || !sigCells) return null;
  const t = sigTable, cx = Math.floor(lon * 1000), cy = Math.floor(lat * 1000); let best = -1, bd = SIG_NEAR;
  for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const c = sigCells.get(`${cx + dx},${cy + dy}`); if (!c) continue;
    for (const i of c) { const d = Math.hypot((t.lon[i] - lon) * M_LON, (t.lat[i] - lat) * M_LAT); if (d < bd) { bd = d; best = i; } } }
  if (best < 0) return null;
  const ms = (date || T.state.time || new Date()).getTime(), x = ((ms / 1000 + t.offset[best]) % t.cycle + t.cycle) % t.cycle, axis = t.axis[best];
  const onA = heading == null || !Number.isFinite(+heading) ? true : angDiff(+heading, axis) <= t.axisTol || angDiff(+heading, (axis + 180) % 360) <= t.axisTol;
  const g = groupAt(t, onA, x);
  return { node: t.node[best], lon: t.lon[best], lat: t.lat[best], dist_m: +bd.toFixed(1), axis, offset: t.offset[best], group: onA ? "A" : "B", phase: +x.toFixed(1), cycle: t.cycle,
           colour: g.colour, next_s: Math.ceil(g.next), next: g.nextColour, simulated: true };
}

/* ---------- card / ride / track ---------- */
function posOf(v) {
  if (!snap) return null; const sp = speedMult(), e = snapMeta.frozen ? 0 : clamp((T.state.time.getTime() - snapT) / 1000, 0, 0.3 * Math.max(1, sp) + 0.2);
  const p = extrapolate(v, e, scratch); const c = C.Cartographic.fromCartesian(p, C.Ellipsoid.WGS84, carto); if (!c) return null;
  return { lon: deg(c.longitude), lat: deg(c.latitude), height: c.height, heading: snap[v * STRIDE + 6] };
}
function describe(v) { if (worker && ready) worker.postMessage({ type: "describe", v }); }
function onDescribe(m) {
  if (!m.info) return; describeCache.set(m.v, m.info);
  if (card && cardVeh === m.v) T.ui.cardSection(card, section(m.v, m.info));
}
function section(v, d) {
  const o = v * STRIDE, sp = Math.round(snap[o + 7] * 3.6), k = snap[o + 8] | 0;
  if (!d || d.limitKmh === undefined) return { id: "sim", title: "Simulated state", badge: { text: "sim", kind: "sim" }, rows: [["Kind", KIND_LABEL[k]], ["Speed", `${sp} km/h`], ["Road", "reading the simulation…"]] };
  const rows = [["Kind", KIND_LABEL[KIND.indexOf(d.kind) >= 0 ? KIND.indexOf(d.kind) : k]], ["Road", d.road || `unnamed ${d.cls || "road"}`], ["Class", d.cls], ["Speed", `${sp} km/h (limit ${d.limitKmh} km/h${d.todFactor < 1 ? ` · ${d.todFactor === 0.55 ? "peak" : "daytime"} flow ×${d.todFactor}` : ""})`],
    ["Next junction", d.nextJunction ? `${d.nextJunction} · ${d.distToNode} m` : `${d.distToNode} m ahead`],
    ["Signal ahead", d.signalNode ? `${d.signal}${d.signalNextS != null && !snapMeta.frozen ? ` · ${d.signalNext} in ${d.signalNextS} s` : ""} (simulated, shared with the Signs heads)` : "none at the next node"], ["State", snapMeta.frozen ? "frozen (clock paused or above 60×)" : d.state],
    ["One-way", d.oneway ? "yes" : "no"], ["Lanes", d.lanes], d.depth ? ["Depth", `${d.depth} m (road tunnel)`] : null];
  return { id: "sim", title: "Simulated state", badge: { text: "sim", kind: "sim" }, rows };
}
function showCard(v, show = true) {
  cardVeh = v; const d = describeCache.get(v) || {}; const k = snap[v * STRIDE + 8] | 0;
  card = { title: `Simulated vehicle · ${KIND_LABEL[k]}`, subtitle: "Traffic (simulated)", badges: [{ text: "sim", kind: "sim" }, { text: "OSM roads", kind: "osm" }],
    html: `<p class="tw-note">Synthetic traffic on the real road graph; real car positions are not public. Speeds follow the road's limit × a time-of-day factor; signals run a fixed 90 s cycle — the same clock the Signs layer's heads show, so the cars queue at the red you see.</p>`,
    sections: [section(v, describeCache.get(v))],
    actions: [{ label: riding === v ? "Riding…" : "Ride along", title: "Chase camera behind this vehicle (Drive mode)", run() { requested = v; if (T.state.mode === "drive") startDrive(); else T.camera.mode("drive"); } },
              { label: tracking === v ? "Tracking…" : "Track", title: "Keep this card updating", run() { track(v); } },
              { label: "Stop", title: "Stop riding / tracking", run() { stopFollow(); untrack(); if (T.state.mode === "drive") T.camera.mode("orbit"); } }],
    source: "Simulation · OpenStreetMap road graph (ODbL)" };
  if (show) T.ui.card(card); describe(v); return card;
}
function track(v) { untrack(); tracking = v; trackTimer = setInterval(() => { if (!T.ui.current() || T.ui.current() !== card) { untrack(); return; } describe(v); }, 1000); if (card) { card.actions[1].label = "Tracking…"; T.ui.card(card); } }
function untrack() { if (trackTimer) clearInterval(trackTimer); trackTimer = null; tracking = -1; }
function pick(picked) {
  if (!picked?.id || picked.id.module !== "vehicles") return undefined;
  const v = picked.id.key; return showCard(v, false);
}
function bestVehicle() {
  if (!snap) return -1; let best = -1, bestScore = -1;
  for (let v = 0; v < N; v++) { const o = v * STRIDE, sp = snap[o + 7]; if (sp < 8) continue; const score = sp + (snap[o + 8] === 0 ? 5 : 0) + Math.random() * 3; if (score > bestScore) { bestScore = score; best = v; } }
  return best;
}
function startDrive() {
  const v = requested >= 0 ? requested : bestVehicle(); requested = -1;
  if (v < 0) { T.ui.toast("No moving simulated vehicle yet — wait for the traffic sim"); return; }
  riding = v; T.camera.follow(() => posOf(v), { offsetBack: 14, offsetUp: 5 });
  showCard(v); track(v); T.ui.toast(`Riding simulated ${KIND[snap[v * STRIDE + 8] | 0]} #${v}`);
}
function stopFollow() { if (riding >= 0) { riding = -1; T.camera.follow(null); } }

/* ---------- graph reload watch (lane E1b rebuilds graph.json during the run) ---------- */
async function checkGraphSize() {
  try { const r = await fetch(T.data.url("roads/graph.json"), { method: "HEAD", cache: "no-store" }); const len = +r.headers.get("content-length") || 0;
    if (ready && len && graphBytes && len !== graphBytes) { graphBytes = len; console.info("[twin] vehicles: graph.json changed size → reload"); worker.postMessage({ type: "reload" }); } } catch { /* offline */ }
}

const mod = {
  id: "vehicles", label: "Traffic (simulated)", group: "Sim", defaultOn: true, simulated: true,
  provenance: "Synthetic vehicles on the OpenStreetMap road graph — timed signals, queues, class speeds; not real traffic",
  legend: [["#d7dbe2", "car"], ["#f2c531", "taxi"], ["#3fae6a", "bus"], ["#aab4c0", "lorry / van"]],
  badges: [{ text: "sim", kind: "sim" }, { text: "OSM", kind: "osm" }],
  async init(_T) {
    T = _T; scene = T.scene; startWorker();
    T.sim.registerDrive(startDrive);
    T.on("mode", m => { if (m !== "drive" && riding >= 0) { riding = -1; } });
    T.on("card", c => { if (!c || c !== card) { untrack(); if (c !== card) { card = null; cardVeh = -1; } } });
    headTimer = setInterval(checkGraphSize, 60000);
  },
  setVisible, tick, onCamera, pick,
  /* vehicles now / per minute on an OSM way (for roads.js cards) */
  loadOn(wayId) { const w = +String(wayId).replace(/^w/, ""); return { now: loadNow.get(w) || 0, perMin: loadPerMin.get(w) || 0, t: loadT }; },
  /* traffic signals (J-04): the table signs.js pulls when it loads after the "sim:signals" event; the latest 1 Hz colours; a point query */
  signals() { return sigTable; },
  signalState() { return sigState; },
  signalAt,
  stats() {
    return { vehicles: N, moving: snapMeta.moving || 0, queued: snapMeta.queued || 0, stopped_signal: snapMeta.red || 0, ms_frame: +msFrame.toFixed(2), ms_frame_max: +msFrameMax.toFixed(1), ms_worker_step: +(snapMeta.stepMs || 0).toFixed(2),
             component_nodes: info.component || 0, component_share: info.componentShare || 0, components: info.components || 0, signals: info.signals || 0, snapshots, sprites: nearCount, frozen: snapMeta.frozen ? 1 : 0,
             respawns: snapMeta.respawns || 0, uturns: snapMeta.uturns || 0, graph_kb: Math.round(graphBytes / 1024), tunnel_ways: info.tunnelWays || 0, ready: ready ? 1 : 0, riding: riding >= 0 ? 1 : 0,
             signal_nodes: sigTable?.n || 0, signal_tables: sigTables, signal_state_posts: sigStatePosts, signal_state_age_s: sigState ? +((T.state.time?.getTime?.() ?? Date.now()) / 1000 - sigState.t / 1000).toFixed(1) : null };
  },
  destroy() { stopFollow(); untrack(); if (headTimer) clearInterval(headTimer); if (worker) worker.terminate(); worker = null; if (pts) scene.primitives.remove(pts); if (bbs) scene.primitives.remove(bbs); pts = bbs = null; sigTable = sigState = sigCells = null; },
};
export default mod;
