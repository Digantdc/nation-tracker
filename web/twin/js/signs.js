/* Singapore twin — Signs & street furniture (lane U1, group City).
   (a) street-name blade signs at OSM junctions (roads/junctions.json) · (b) expressway exit boards (roads/exits.json + the
   destination text of nearby *_link ways in the road tiles) · (c) official LTA traffic signs (signs/traffic_signs tiles +
   sign_codes.json) · (d) traffic-signal heads (signs/signal_aspects tiles, falling back to OSM roads/signals.json) told apart by
   LTA aspect type — three-lamp vehicle heads, pedestrian heads, green filter arrows / bus B-signals, flashing beacons, countdown
   timers, crossing floodlights — whose light STATE is simulated (badged SIM) on the SAME 90 s clock as the traffic simulation:
   vehicles.js emits "sim:signals" (the worker's signal nodes: position, junction axis, cycle offset) and every head within 60 m of
   such a node follows it, so the cars queue at the red the user sees; without the sim table a head hashes its OSM node id as
   before · (e) LTA lamp posts (signs/lampposts tiles) lit at night · (f) zebra / marked pedestrian crossings (roads/crossings.json)
   as striped ground patches · (g) LTA word + arrow road markings (signs/markings tiles) as ground-clamped textured patches.
   Everything is pooled around the camera: only what is within a few hundred metres exists as a billboard or ground patch.
   Official tiles are written by lane E2 while this runs — their presence is re-checked every 60 s (official_manifest.json + index.json).
   TERRAIN CONTRACT: every billboard stands at T.geo.groundHeight(lon, lat) + its kind's GROUND_OFFSET (0 for all five: each sprite draws
   its own pole down to the bottom edge and the billboard is bottom-anchored); the zebra / marking patches are classification polygons
   draped on whatever terrain the globe renders. The module never assumes the grid is a surface or a bare-earth model — T.terrain.bare /
   meta.model only NAME it on cards and stats — and re-seats every pooled billboard when the grid changes (the core's "terrain" /
   "terrain:ready" event, or a changed terrainStamp() seen by tick() once a second). */
import cfg from "./config.js?v=5";
import { esc, fmtNum, title, bearing, offsetM } from "./util.js?v=5";
import { bladeSign, exitBoard, trafficSignFace, signBack, signalHead, pedSignalHead, lampPost, spriteCacheSize } from "./sign_canvas.js?v=5";

const C = window.Cesium;
let T, scene, labelsOn = true, lastCam = null, night = false, officialTimer = null, offSim = null, offMod = null, offTer = null, offTer2 = null;
const G = cfg.grid;
/* ---------- ground (terrain contract) ----------
   gh() = T.geo.groundHeight: the rendered mesh where the globe has a fine tile, else the DEM grid, else 0 (flat ellipsoid). Its globe
   pick costs ≈ 0.4 ms, so a camera step seats at most SEAT.meshPerUpdate NEW billboards with it (nearest first) and the rest on the
   grid (gridAt, microseconds; below 3 km the globe is rendered from that same grid, so the two agree to well under a metre); tick()
   then mesh-corrects the grid-seated ones, SEAT.meshPerTick a frame. A billboard is seated once, when it enters its pool (never per
   camera step), and again whenever the grid changes (reseatAll). */
const GROUND_OFFSET = { blade: 0, exit: 0, sign: 0, signal: 0, lamp: 0 };   // m above the ground per pool; 0 = the sprite's own pole reaches the ground
const SEAT = { meshPerUpdate: 16, meshPerTick: 8 };   // 16 globe picks ≈ 6 ms a camera step (≤4 steps/s on a drive); tick() meshes the rest 8 a frame (≈480/s) — the grid seat is already within a metre below 3 km, so nothing visibly jumps
const gridAt = (lon, lat) => { try { const f = T?.terrain?.heightAt; if (typeof f !== "function") return 0; const g = f(lon, lat); return Number.isFinite(g) ? g : 0; } catch { return 0; } };
const gh = (lon, lat) => { try { if (typeof T?.geo?.groundHeight !== "function") return gridAt(lon, lat); const g = T.geo.groundHeight(lon, lat); return Number.isFinite(g) ? g : gridAt(lon, lat); } catch { return gridAt(lon, lat); } };
const seatH = (kind, lon, lat, mesh) => (mesh ? gh : gridAt)(lon, lat) + (GROUND_OFFSET[kind] || 0);
const bareGrid = () => { const t = T?.terrain; return !!t && (t.bare === true || /bare/i.test(String(t.meta?.model || t.model || ""))); };
const terrainStamp = () => { const t = T?.terrain; return t ? `${bareGrid() ? "bare" : "not-bare"}|${t.built || t.meta?.built || ""}|${t.kind || ""}|${t.meta?.w || ""}x${t.meta?.h || ""}` : "none"; };
const groundWord = () => { const t = T?.terrain; return !t ? "flat ellipsoid (no DEM) — 0 m" : bareGrid() ? "bare-earth estimate" : (t.meta?.model ? String(t.meta.model) : "DEM grid (model not stated; SRTM-type surface readings may sit above the real ground)"); };
const groundFn = () => typeof T?.geo?.groundHeight === "function" ? "T.geo.groundHeight" : T?.terrain ? "T.terrain.heightAt" : "0 (flat)";
const TER = { stamp: "", ref: null, budget: 0, pending: [], head: 0, reseats: 0, last: null };   // grid the pools stand on · per-update mesh budget · grid-seated entries awaiting a mesh height (queue + read index)
const pos = (lon, lat, h) => C.Cartesian3.fromDegrees(lon, lat, h);
const col = (hex, a = 1) => C.Color.fromCssColorString(hex).withAlpha(a);
/* fast metres between points near the equator */
const M_LON = 111320, M_LAT = 110574;
const fastD = (lon1, lat1, lon2, lat2) => Math.hypot((lon1 - lon2) * M_LON, (lat1 - lat2) * M_LAT);
const angDiff = (a, b) => Math.abs(((a - b) % 360 + 540) % 360 - 180);
const compass = b => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(((b % 360) + 360) % 360 / 45) % 8];

const RANGE = { blade: 350, exit: 1200, sign: 250, signal: 250, lamp: 250, zebra: 150, mark: 140 };
const CAP = { blade: 400, exit: 60, sign: 1500, signal: 400, lamp: 800, zebra: 40, mark: 240 };
const ATLAS_LIMIT = { blade: 320, exit: 120, sign: 260, signal: 1000, lamp: 1000 };   // unique images per pool before its texture atlas is rebuilt
const CYCLE = 90;                                       // s, simulated signal cycle (= sim_worker.js CYCLE)
const SIM_NEAR = 60;                                    // m: a head follows the traffic-sim signal node within this distance
export const FACE_FLIP = false;                        // set true if LTA BEARG_NUM turns out to be the direction of travel, not the facing
/* Road-marking texture orientation (PolygonGraphics.stRotation). Cesium rotates the texture COORDINATES counter-clockwise by
   stRotation, which turns the image's top to compass bearing +stRotation, so a word / arrow is drawn with its top along the LTA
   bearing (the direction of travel: a driver reads it the right way up). Browser check at Orchard Road: words upside down →
   MARK_ROT_OFFSET = 180; words sideways → MARK_ROT_SIGN = -1. */
const MARK_ROT_SIGN = 1, MARK_ROT_OFFSET = 0;
const MARK = { eye: 500, keep: 200, minMove: 10 };    // patches exist only with the eye < 500 m above ground; kept until 200 m away; the set is refreshed after a 10 m move

const S = { junctions: [], exits: [], signals: [], crossings: [], codes: null, codesMeta: null, roadTiles: new Map(), exitDest: new Map(), crossBearing: new Map(),
  official: { traffic_signs: { index: null, tiles: new Map(), key: "s" }, signal_aspects: { index: null, tiles: new Map(), key: "a" }, lampposts: { index: null, tiles: new Map(), key: "l" },
              markings: { index: null, tiles: new Map(), key: "m" } }, manifest: null };
const SIM = { grid: new Map(), n: 0, at: 0 };           // traffic-sim signal nodes (vehicles.js "sim:signals"): 0.001° cell → [{lon, lat, axis, offset}]
const BB = {};                                          // pools: name → { col, map: Map(key → entry), images: n }
let zebraDs = null; const zebras = new Map();
let markDs = null; const marks = new Map(); let markCam = null; const markMats = new Map();
const st = { junctions: 0, exits: 0, signalsOsm: 0, crossingsZebra: 0, blades: 0, exitBoards: 0, signs: 0, signalHeads: 0, beacons: 0, timers: 0, lamps: 0, zebras: 0, markings: 0,
  simSignals: 0, signalClock: "hash of the OSM node id (traffic-sim signal table not received)", signalSource: "none", spriteCache: 0, localSprites: 0, night: false, lastUpdateMs: 0, atlasRebuilds: 0, polls: 0,
  officialTiles: {}, loadedTiles: {} };

/* ---------- pools ---------- */
function pool(name) {
  if (BB[name]) return BB[name];
  const c = new C.BillboardCollection({ scene }); c.show = !!signs._on; scene.primitives.add(c);
  return BB[name] = { col: c, map: new Map(), images: 0, ids: new Set() };
}
function rebuildPool(name) {           // a fresh collection = a fresh texture atlas (blade sprites are all unique)
  const p = BB[name]; if (!p) return; scene.primitives.remove(p.col); delete BB[name]; st.atlasRebuilds++; pool(name);
}
function bb(p, key, sprite, imageId, lon, lat, id, range, opts = {}) {
  const e = p.map.get(key); if (e) { e.seen = true; return e; }
  const mesh = TER.budget > 0; if (mesh) TER.budget--; const h = seatH(opts.pool, lon, lat, mesh);   // seated ONCE, here, on the ground (terrain contract); reseatAll re-seats when the grid changes
  const b = p.col.add({ position: pos(lon, lat, h), image: sprite.canvas, imageId, sizeInMeters: true, width: sprite.m[0], height: sprite.m[1], verticalOrigin: C.VerticalOrigin.BOTTOM,
    horizontalOrigin: C.HorizontalOrigin.CENTER, distanceDisplayCondition: new C.DistanceDisplayCondition(0, range * 1.08), scaleByDistance: new C.NearFarScalar(opts.near ?? 50, 1, range, opts.farScale ?? 2.2), id, ...opts.extra });
  if (!p.ids.has(imageId)) { p.ids.add(imageId); p.images++; } const entry = { b, seen: true, imageId, lon, lat, h, mesh, kind: opts.pool, key, meta: opts.meta }; p.map.set(key, entry);
  if (!mesh) TER.pending.push(entry); return entry;
}
function sweep(p, name) { for (const [k, e] of p.map) { if (!e.seen) { p.col.remove(e.b); p.map.delete(k); } else e.seen = false; }
  if (name && p.images > (ATLAS_LIMIT[name] || 1000)) rebuildPool(name);   // bounded atlas: the next update re-adds what is in range
}
function setImage(e, imageId, sprite, p) { if (e.imageId === imageId) return; e.imageId = imageId; e.b.setImage(imageId, sprite.canvas); e.b.width = sprite.m[0]; e.b.height = sprite.m[1]; if (p && !p.ids.has(imageId)) { p.ids.add(imageId); p.images++; } }

/* ---------- local sprites (beacons, filter arrows, countdown timers, road markings) — the shared ones live in sign_canvas.js ---------- */
const LS = new Map(); const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';
function lcv(w, h, dpr = 2) { const c = document.createElement("canvas"); c.width = Math.ceil(w * dpr); c.height = Math.ceil(h * dpr); const g = c.getContext("2d"); g.scale(dpr, dpr); return [c, g]; }
function lmemo(key, fn) { let v = LS.get(key); if (!v) { v = fn(); LS.set(key, v); } return v; }
function rrect(g, x, y, w, h, r) { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); }
function headBox(g, w, headH, r = 7) { rrect(g, 2, 2, w - 4, headH - 4, r); g.fillStyle = "#111827"; g.fill(); g.strokeStyle = "#374151"; g.lineWidth = 1.5; g.stroke(); }
/* Flashing amber beacon (zebra crossings, advance warning / jumping amber lights): one lamp on a 3 m pole. 0.5 m × 3.25 m. */
function beaconLamp(on) { return lmemo(`bcn:${on ? 1 : 0}`, () => { const w = 40, h = 260, cy = 22; const [c, g] = lcv(w, h);
  g.fillStyle = "#4b5563"; g.fillRect(w / 2 - 3, cy + 10, 6, h - cy - 10);
  if (on) { const r = g.createRadialGradient(w / 2, cy, 8, w / 2, cy, 21); r.addColorStop(0, "rgba(245,158,11,0.8)"); r.addColorStop(1, "rgba(245,158,11,0)"); g.fillStyle = r; g.beginPath(); g.arc(w / 2, cy, 21, 0, Math.PI * 2); g.fill(); }
  g.beginPath(); g.arc(w / 2, cy, 14, 0, Math.PI * 2); g.fillStyle = on ? "#f59e0b" : "#4a3208"; g.fill(); g.lineWidth = 2; g.strokeStyle = "#1f2937"; g.stroke();
  return { canvas: c, m: [0.5, 0.5 * h / w] }; }); }
/* Single-lamp head: green filter arrow (drawn as a left-turn arrow — the turn direction is not in the data) or a bus 'B' signal. 0.5 m × 4.3 m. */
function arrowHead(glyph, lit) { return lmemo(`arw:${glyph}:${lit ? 1 : 0}`, () => { const w = 40, headH = 44, poleH = 300, h = headH + poleH, cx = w / 2, cy = headH / 2; const [c, g] = lcv(w, h);
  g.fillStyle = "#4b5563"; g.fillRect(cx - 3, headH - 6, 6, poleH + 6); headBox(g, w, headH);
  g.beginPath(); g.arc(cx, cy, 15, 0, Math.PI * 2); g.fillStyle = lit && glyph !== "B" ? "#0f3d22" : "#1f2937"; g.fill();
  const ink = lit ? (glyph === "B" ? "#f8fafc" : "#4ade80") : "#374151";
  if (glyph === "B") { g.fillStyle = ink; g.font = `800 20px ${FONT}`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("B", cx, cy + 1); }
  else { g.strokeStyle = ink; g.fillStyle = ink; g.lineWidth = 3.5; g.lineCap = "round"; g.lineJoin = "round";
    g.beginPath(); g.moveTo(cx + 5, cy + 10); g.lineTo(cx + 5, cy - 2); g.lineTo(cx - 4, cy - 2); g.stroke();
    g.beginPath(); g.moveTo(cx - 11, cy - 2); g.lineTo(cx - 3, cy - 8); g.lineTo(cx - 3, cy + 4); g.closePath(); g.fill(); }
  return { canvas: c, m: [0.5, 0.5 * h / w] }; }); }
/* Pedestrian countdown timer: a small display beside the ped head showing the seconds of green man left (blank on red man). 0.5 m × 2.5 m. */
function timerBox(n) { return lmemo(`tmr:${n ?? "-"}`, () => { const w = 40, boxH = 30, poleH = 170, h = boxH + poleH; const [c, g] = lcv(w, h);
  g.fillStyle = "#4b5563"; g.fillRect(w / 2 - 3, boxH - 4, 6, poleH + 4); headBox(g, w, boxH, 4);
  if (n != null) { g.fillStyle = "#fbbf24"; g.font = `800 19px ${FONT}`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(String(n), w / 2, boxH / 2 + 1); }
  return { canvas: c, m: [0.5, 0.5 * h / w] }; }); }
/* Road-marking patch: a white word stretched along the lane (4 m) or a 1 × 5 m straight arrow; the canvas top = direction of travel. */
function markSprite(text, kind) { return lmemo(`mk:${kind}:${text}`, () => {
  if (kind === "arrow") { const w = 48, h = 240; const [c, g] = lcv(w, h, 1); g.fillStyle = "#f3f4f6"; g.fillRect(w / 2 - 6, 70, 12, h - 70);
    g.beginPath(); g.moveTo(w / 2, 2); g.lineTo(w - 2, 84); g.lineTo(2, 84); g.closePath(); g.fill(); return { canvas: c, m: [1.0, 5.0] }; }
  const t = String(text).toUpperCase(), across = Math.min(3.2, Math.max(1.6, 0.6 * t.length + 0.5)), along = 4.0, w = Math.round(64 * across), h = Math.round(64 * along);
  const [c, g] = lcv(w, h, 1); g.fillStyle = "#f3f4f6"; g.textAlign = "center"; g.textBaseline = "middle";
  let size = 90; for (;;) { g.font = `800 ${size}px ${FONT}`; if (g.measureText(t).width <= w - 10 || size <= 10) break; size -= 2; }
  const stretch = Math.min(3.5, Math.max(1, (h * 0.84) / (size * 0.74)));              // road letters are elongated along the lane so they read from a low angle
  g.save(); g.translate(w / 2, h / 2); g.scale(1, stretch); g.fillText(t, 0, 0); g.restore();
  return { canvas: c, m: [across, along] }; }); }

/* ---------- data: road tiles (dest text, road bearings) ---------- */
function roadTile(key) {
  if (S.roadTiles.has(key)) return S.roadTiles.get(key);
  const p = T.data.json(`${cfg.paths.roads}/${key}.json`).then(t => { const o = t.o, ways = t.r.map(r => ({ ...r, xy: T.geo.decode(o, r.p) })); const v = { ways, links: ways.filter(w => w.dest && /_link$/.test(w.c)) }; S.roadTiles.set(key, v); return v; }).catch(() => { const v = { ways: [], links: [] }; S.roadTiles.set(key, v); return v; });
  S.roadTiles.set(key, p); return p;
}
async function exitDests(i) {
  if (S.exitDest.has(i)) return S.exitDest.get(i);
  const [lon, lat] = S.exits[i]; S.exitDest.set(i, null);
  const t = await roadTile(T.geo.tileKey(lon, lat)); const out = new Set();
  for (const w of t.links) { let near = false; for (let k = 0; k < w.xy.length; k += 2) if (fastD(w.xy[k], w.xy[k + 1], lon, lat) < 160) { near = true; break; } if (near) for (const part of String(w.dest).split(/;/)) out.add(part.trim()); }
  const dests = [...out].slice(0, 3); S.exitDest.set(i, dests); return dests;
}
async function roadBearingAt(lon, lat) {
  const key = `${lon},${lat}`; if (S.crossBearing.has(key)) return S.crossBearing.get(key);
  S.crossBearing.set(key, null);
  const t = await roadTile(T.geo.tileKey(lon, lat)); let best = Infinity, brg = null;
  for (const w of t.ways) { if (/footway|path|steps|cycleway|pedestrian/.test(w.c)) continue; const xy = w.xy;
    for (let k = 2; k < xy.length; k += 2) { const ax = xy[k - 2], ay = xy[k - 1], bx = xy[k], by = xy[k + 1]; const dx = (bx - ax) * M_LON, dy = (by - ay) * M_LAT, px = (lon - ax) * M_LON, py = (lat - ay) * M_LAT, L2 = dx * dx + dy * dy || 1;
      const u = Math.max(0, Math.min(1, (px * dx + py * dy) / L2)); const d = Math.hypot(px - u * dx, py - u * dy); if (d < best) { best = d; brg = bearing(ax, ay, bx, by); } } }
  const v = best < 25 ? brg : null; S.crossBearing.set(key, v); return v;
}

/* ---------- data: official tiles (E2) ---------- */
async function pollOfficial(first = false) {
  st.polls++;
  S.manifest = await T.data.json("official_manifest.json", { fresh: true }).catch(() => null);
  for (const [folder, o] of Object.entries(S.official)) {
    const ds = S.manifest?.datasets?.[folder]; const had = !!o.index;
    if (!o.index || !first) o.index = await T.data.json(`signs/${folder}/index.json`, { fresh: true }).catch(() => null);
    st.officialTiles[folder] = o.index ? Object.keys(o.index.tiles || {}).length : 0;
    if (o.index && !had) { console.info(`[signs] official ${folder}: ${st.officialTiles[folder]} tiles (${ds?.rows ?? o.index.n ?? "?"} rows)`); if (lastCam) update(lastCam); }
  }
  if (!S.codes) { const sc = await T.data.json("signs/sign_codes.json", { fresh: true }).catch(() => null); if (sc) { S.codes = sc.codes || sc; S.codesMeta = sc.codes ? sc : null; } }
}
function officialTile(folder, key) {
  const o = S.official[folder]; if (!o.index || !o.index.tiles?.[key]) return null;
  if (o.tiles.has(key)) { const v = o.tiles.get(key); return v instanceof Promise ? null : v; }
  const p = T.data.json(`signs/${folder}/${key}.json`).then(t => { const o2 = t.o, rows = t[o.key] || [], out = { rows, lon: new Float64Array(rows.length), lat: new Float64Array(rows.length), codes: t.codes || [], types: t.types || [], texts: t.texts || [], kinds: t.kinds || [] };
    for (let i = 0; i < rows.length; i++) { out.lon[i] = o2[0] + rows[i][0] * 1e-6; out.lat[i] = o2[1] + rows[i][1] * 1e-6; } o.tiles.set(key, out); st.loadedTiles[folder] = (st.loadedTiles[folder] || 0) + 1; if (folder === "markings") markCam = null; if (lastCam) update(lastCam); return out; }).catch(() => { o.tiles.set(key, { rows: [], lon: [], lat: [], codes: [], types: [], texts: [], kinds: [] }); });
  o.tiles.set(key, p); return null;
}
function nearTiles(lon, lat) { const [cx, cy] = T.geo.tileOf(lon, lat), out = []; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const tx = cx + dx, ty = cy + dy; if (tx >= 0 && ty >= 0 && tx <= G.txMax && ty <= G.tyMax) out.push(`${tx}_${ty}`); } return out; }
function officialNear(folder, lon, lat, range, cap) {
  const out = [];
  for (const key of nearTiles(lon, lat)) { const t = officialTile(folder, key); if (!t) continue;
    for (let i = 0; i < t.rows.length; i++) { const d = fastD(t.lon[i], t.lat[i], lon, lat); if (d <= range) out.push({ d, key: `${key}:${i}`, tile: t, i, lon: t.lon[i], lat: t.lat[i], row: t.rows[i] }); } }
  out.sort((a, b) => a.d - b.d); return out.length > cap ? out.slice(0, cap) : out;
}

/* ---------- simulated signal state: one 90 s clock shared with the traffic sim (sim_worker.js signalState) ----------
   The worker owns the clock: per signal node an offset (s) and a reference axis (bearing of its first incoming edge); traffic whose
   heading is within 45° of the axis or its reverse is group A (green 0–40, amber 40–43), the rest group B (green 45–85, amber
   85–88). vehicles.js forwards that table as "sim:signals" (Map keyed `${round(lon·1e5)},${round(lat·1e5)}` → {axis, offset},
   or typed arrays {lon, lat, axis, offset}); a head takes the node within 60 m, so the colours the user sees are the colours the
   cars obey. With no table (sim off, or it emitted before this lazy module loaded and exposes nothing to pull) the head falls
   back to a hash of its OSM node id and says so on its card. */
function hashStr(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0); }
function nearestSignalNode(lon, lat) { let best = null, bd = 60; for (const s of S.signals) { const d = fastD(s[0], s[1], lon, lat); if (d < bd) { bd = d; best = s; } } return best; }
const simCellKey = (lon, lat) => `${Math.floor(lon * 1000)},${Math.floor(lat * 1000)}`;
function simNear(lon, lat) {
  if (!SIM.n) return null; let best = null, bd = SIM_NEAR; const cx = Math.floor(lon * 1000), cy = Math.floor(lat * 1000);
  for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const cell = SIM.grid.get(`${cx + dx},${cy + dy}`); if (!cell) continue;
    for (const w of cell) { const d = fastD(w.lon, w.lat, lon, lat); if (d < bd) { bd = d; best = w; } } }
  return best;
}
function parseSimSignals(p, depth = 0) {
  const out = []; if (!p || typeof p !== "object") return out;
  const push = (lon, lat, axis, offset) => { if (!Number.isFinite(lon) || !Number.isFinite(lat) || !Number.isFinite(offset)) return; out.push({ lon, lat, axis: Number.isFinite(axis) ? ((axis % 360) + 360) % 360 : null, offset: ((offset % CYCLE) + CYCLE) % CYCLE }); };
  const isMap = p instanceof Map;
  if (!isMap && p.lon && p.offset && typeof p.lon.length === "number") { for (let i = 0; i < p.lon.length; i++) push(+p.lon[i], +(p.lat?.[i]), p.axis ? +p.axis[i] : NaN, +p.offset[i]); return out; }
  if (!isMap && depth === 0 && p.signals && typeof p.signals === "object") return parseSimSignals(p.signals, 1);
  for (const [k, v] of isMap ? p.entries() : Object.entries(p)) {
    let lon = NaN, lat = NaN, axis = NaN, offset = NaN;
    if (Array.isArray(v) || ArrayBuffer.isView(v)) { if (v.length >= 4) { lon = +v[0]; lat = +v[1]; axis = +v[2]; offset = +v[3]; } else if (v.length >= 2) { axis = +v[0]; offset = +v[1]; } }
    else if (v && typeof v === "object") { lon = +v.lon; lat = +v.lat; axis = +(v.axis ?? NaN); offset = +(v.offset ?? v.phase ?? NaN); }
    else continue;
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) { const m = /^(-?\d+),(-?\d+)$/.exec(String(k)); if (m) { lon = +m[1] / 1e5; lat = +m[2] / 1e5; } }
    push(lon, lat, axis, offset);
  }
  return out;
}
function onSimSignals(payload) {
  const rows = parseSimSignals(payload); if (!rows.length) return 0;
  SIM.grid = new Map(); for (const w of rows) { const k = simCellKey(w.lon, w.lat); let cell = SIM.grid.get(k); if (!cell) SIM.grid.set(k, cell = []); cell.push(w); }
  SIM.n = rows.length; SIM.at = Date.now(); st.simSignals = SIM.n; st.signalClock = "traffic simulation (sim_worker node offsets via vehicles.js)";
  const pg = BB.signal; if (pg) for (const e of pg.map.values()) assignClock(e.meta, e.lon, e.lat);
  lastTickSec = -1;                                       // the next tick re-images every head on the shared clock
  console.info(`[signs] signal heads now follow the traffic sim clock: ${SIM.n} signal nodes`);
  return SIM.n;
}
function pullSimSignals() {                               // the sim may have emitted before this lazy module loaded: ask the module for its table if it exposes one
  const v = T.modules?.get?.("vehicles"); if (!v) return 0;
  for (let c of [T.sim?.signals, v.signals, v.signalTable]) { if (typeof c === "function") { try { c = c.call(v); } catch { c = null; } } if (c && typeof c === "object" && onSimSignals(c)) return SIM.n; }
  return 0;
}
/* Which clock a head follows: the traffic-sim node within 60 m (offset + axis), else a hash of its OSM node id (as before). */
function assignClock(m, lon, lat) {
  const w = simNear(lon, lat);
  if (w) { m.sim = w; m.off = w.offset; m.clock = "sim"; } else { m.sim = null; m.off = hashStr(m.nodeKey) % CYCLE; m.clock = "hash"; }
  m.grp = groupOf(m);
}
function groupOf(m) {
  if (m.brg == null) return 0;
  if (m.sim && m.sim.axis != null) return (angDiff(m.brg, m.sim.axis) <= 45 || angDiff(m.brg, m.sim.axis + 180) <= 45) ? 0 : 1;   // the worker's own test (facing vs travel heading differ by 180°, which this test ignores)
  return Math.round(m.brg / 90) % 2;
}
const vehAt = (g, x) => g === 0 ? (x < 40 ? "green" : x < 43 ? "amber" : "red") : (x < 45 ? "red" : x < 85 ? "green" : x < 88 ? "amber" : "red");   // GREEN_A / AMBER_A / GREEN_B / AMBER_B
const pedAt = (g, x) => vehAt(1 - g, x) === "red" ? "green" : "red";                  // pedestrians cross the road whose traffic runs across their facing
const phaseAt = (m, s) => ((s + m.off) % CYCLE + CYCLE) % CYCLE;
function pedLeft(m, s) { const x = phaseAt(m, s); for (let k = 1; k <= CYCLE; k++) if (pedAt(m.grp, (x + k) % CYCLE) !== "green") return k; return CYCLE; }
/* LTA aspect type → what the head is (J-04: beacons, floodlights and timers are not three-lamp vehicle heads). */
function classOf(type) {
  const t = type || "";
  if (/^Count ?Down Timer/i.test(t)) return "timer";                        // 'Count Down Timer for Pedestrian' — a display beside the ped head
  if (/Pedestrian|Bicycle Crossing/i.test(t)) return "ped";                  // incl. 'Pedestrian Signal with Intergrated Count Down Timer'
  if (/Floodlight/i.test(t)) return "flood";                                 // zebra-crossing floodlight: a lamp, lit at night
  if (/Beacon|Advance Warning|Jumping Amber|School Zone/i.test(t)) return "beacon";   // flashing amber lamp
  if (/Green Filter Arrow|B-Signal/i.test(t)) return "arrow";                // single-lamp filter arrow / bus 'B' signal
  return "veh";                                                              // Ground / Overhead / RAG / Centre Median / Signal / Miniature → three-lamp head
}
function imageFor(m, s) {
  const c = m.cls;
  if (c === "flood") return { key: `lamp:${night ? "n" : "d"}`, sprite: lampPost(night), state: night ? "lit (night on the scene clock)" : "off (daytime)" };
  if (c === "beacon") { const on = (s & 1) === 1; return { key: `bcn:${on ? 1 : 0}`, sprite: beaconLamp(on), state: "flashing amber" }; }
  const x = phaseAt(m, s);
  if (c === "veh") { const v = vehAt(m.grp, x); return { key: `sig:${v}`, sprite: signalHead(v), state: v }; }
  if (c === "arrow") { const lit = vehAt(m.grp, x) === "red"; return { key: `arw:${m.glyph}:${lit ? 1 : 0}`, sprite: arrowHead(m.glyph, lit), state: lit ? (m.glyph === "B" ? "bus signal lit" : "green filter arrow lit") : "dark" }; }
  const p = pedAt(m.grp, x);
  if (c === "ped") return { key: `ped:${p}`, sprite: pedSignalHead(p), state: p === "green" ? "green man" : "red man" };
  const left = p === "green" ? pedLeft(m, s) : null;
  return { key: `tmr:${left ?? "-"}`, sprite: timerBox(left), state: left != null ? `${left} s of green man left` : "blank (red man)" };
}
const tipFor = (m, state) => `${m.type} · ${state} (simulated)`;
function sceneSeconds() { const d = T.state.time || new Date(); return Math.floor(d.getTime() / 1000); }
function isNight() { const d = T.state.time || new Date(); const h = +new Intl.DateTimeFormat("en-SG", { timeZone: "Asia/Singapore", hour: "2-digit", hour12: false }).format(d); return h < 7 || h >= 19; }

/* ---------- update around the camera ---------- */
function update(cam) {
  lastCam = cam; if (!signs._on) return;
  TER.budget = SEAT.meshPerUpdate;                                                   // new billboards this step: the nearest get the rendered-mesh height now, the rest from tick()
  const t0 = performance.now(); const { lon, lat, height } = cam; const eye = height - gh(lon, lat);   // eye above the ground (rendered terrain where it exists)
  const low = eye < 900, mid = eye < 3000;
  // (a) blades
  const pb = pool("blade");
  if (low) { const cand = []; for (let i = 0; i < S.junctions.length; i++) { const j = S.junctions[i]; const d = fastD(j.lon, j.lat, lon, lat); if (d <= RANGE.blade) cand.push([d, i]); } cand.sort((a, b) => a[0] - b[0]);
    for (const [, i] of cand.slice(0, CAP.blade)) { const j = S.junctions[i]; const sp = bladeSign(j.names); bb(pb, i, sp, `blade:${i}`, j.lon, j.lat, { module: "signs", kind: "blade", key: i, tip: j.names.join(" / ") }, RANGE.blade, { pool: "blade" }); } }
  sweep(pb, "blade"); st.blades = pb.map.size;
  // (b) exit boards
  const pe = pool("exit");
  if (mid) { const cand = []; for (let i = 0; i < S.exits.length; i++) { const e = S.exits[i]; const d = fastD(e[0], e[1], lon, lat); if (d <= RANGE.exit) cand.push([d, i]); } cand.sort((a, b) => a[0] - b[0]);
    for (const [, i] of cand.slice(0, CAP.exit)) { const e = S.exits[i]; const dests = S.exitDest.get(i); const lines = [...new Set([e[3], ...(dests || [])].filter(Boolean))];
      const sp = exitBoard(e[2], lines); const entry = bb(pe, i, sp, `exit:${i}:${lines.join("|")}`, e[0], e[1], { module: "signs", kind: "exit", key: i, tip: `Exit ${e[2] || ""} ${lines[0] || ""}`.trim() }, RANGE.exit, { near: 150, farScale: 2.6, pool: "exit" });
      if (dests === undefined) exitDests(i).then(ds => { const l2 = [...new Set([e[3], ...(ds || [])].filter(Boolean))]; if (pe.map.get(i) === entry) setImage(entry, `exit:${i}:${l2.join("|")}`, exitBoard(e[2], l2), pe); }); else if (dests && entry) setImage(entry, `exit:${i}:${lines.join("|")}`, sp, pe); } }
  sweep(pe, "exit"); st.exitBoards = pe.map.size;
  // (c) official traffic signs
  const ps = pool("sign");
  if (low && S.official.traffic_signs.index) {
    for (const s of officialNear("traffic_signs", lon, lat, RANGE.sign, CAP.sign)) { const code = s.tile.codes[s.row[2]], def = S.codes?.[code], brg = s.row[3];
      const front = brg == null ? true : (angDiff(bearing(s.lon, s.lat, lon, lat), brg) < 90) !== FACE_FLIP; const sp = front ? trafficSignFace(code, def) : signBack();
      const e = bb(ps, s.key, sp, front ? `sign:${code}` : "sign:back", s.lon, s.lat, { module: "signs", kind: "sign", key: s.key, tip: def?.name ? `${def.name} [${code}]` : `Sign ${code}` }, RANGE.sign, { near: 40, farScale: 2.0, pool: "sign", meta: { code, brg } });
      setImage(e, front ? `sign:${code}` : "sign:back", sp, ps); } }
  sweep(ps, "sign"); st.signs = ps.map.size;
  // (d) signal heads — official aspects (typed), else OSM signal nodes; state on the traffic sim's clock
  const pg = pool("signal"); const now = sceneSeconds();
  if (low) {
    const add = (key, hlon, hlat, type, brg, nodeKey, osm) => {
      const have = pg.map.get(key); if (have) { have.seen = true; return; }
      const m = { type, brg, cls: classOf(type), glyph: /B-Signal/i.test(type) ? "B" : "L", nodeKey, osm, sim: null, off: 0, grp: 0, clock: "hash", state: "" };
      assignClock(m, hlon, hlat); const im = imageFor(m, now); m.state = im.state;
      bb(pg, key, im.sprite, im.key, hlon, hlat, { module: "signs", kind: "signal", key, tip: tipFor(m, im.state) }, RANGE.signal, { near: 40, farScale: 1.8, pool: "signal", meta: m });
    };
    if (S.official.signal_aspects.index) { st.signalSource = "LTA Traffic Signal Aspect";
      for (const s of officialNear("signal_aspects", lon, lat, RANGE.signal, CAP.signal)) { const have = pg.map.get(s.key); if (have) { have.seen = true; continue; }
        const node = nearestSignalNode(s.lon, s.lat); add(s.key, s.lon, s.lat, s.tile.types[s.row[3]] || "Signal", s.row[2], node ? node[2] : s.key, false); } }
    else { st.signalSource = "OSM traffic_signals nodes (official aspects not yet present)";
      for (let i = 0; i < S.signals.length; i++) { const s = S.signals[i]; if (fastD(s[0], s[1], lon, lat) > RANGE.signal) continue; add(`osm:${i}`, s[0], s[1], "OSM traffic_signals", null, s[2], true); } }
  }
  sweep(pg, "signal"); st.signalHeads = pg.map.size;
  { let nb = 0, nt = 0; for (const e of pg.map.values()) { if (e.meta.cls === "beacon") nb++; else if (e.meta.cls === "timer") nt++; } st.beacons = nb; st.timers = nt; }
  // (e) lamp posts
  const pl = pool("lamp");
  if (low && S.official.lampposts.index) { const sp = lampPost(night);
    for (const s of officialNear("lampposts", lon, lat, RANGE.lamp, CAP.lamp)) { const e = bb(pl, s.key, sp, `lamp:${night ? "n" : "d"}`, s.lon, s.lat, { module: "signs", kind: "lamp", key: s.key, tip: `Lamp post ${s.row[2] || ""}`.trim() }, RANGE.lamp, { near: 30, farScale: 1.6, pool: "lamp", meta: { num: s.row[2] } }); setImage(e, `lamp:${night ? "n" : "d"}`, sp, pl); } }
  sweep(pl, "lamp"); st.lamps = pl.map.size;
  // (f) zebra crossings · (g) road markings
  updateZebras(lon, lat, low);
  updateMarkings(lon, lat, eye);
  st.spriteCache = spriteCacheSize(); st.localSprites = LS.size; st.night = night; st.lastUpdateMs = Math.round(performance.now() - t0);
}
function updateZebras(lon, lat, low) {
  if (!zebraDs) return; const seen = new Set();
  if (low) { const cand = []; for (let i = 0; i < S.crossings.length; i++) { const c = S.crossings[i]; const d = fastD(c[0], c[1], lon, lat); if (d <= RANGE.zebra) cand.push([d, i]); } cand.sort((a, b) => a[0] - b[0]);
    for (const [, i] of cand.slice(0, CAP.zebra)) { seen.add(i); if (zebras.has(i)) continue; const c = S.crossings[i]; zebras.set(i, null);
      roadBearingAt(c[0], c[1]).then(brg => { if (!zebras.has(i)) return; const b = brg ?? 0; const along = 3.2, across = c[3] === "zebra" ? 7 : 6;   // along the road × across it
        const p = (a, m) => offsetM(c[0], c[1], a, m); const q1 = p(b, along / 2), q2 = p(b + 180, along / 2);
        const c1 = offsetM(q1[0], q1[1], b + 90, across / 2), c2 = offsetM(q1[0], q1[1], b - 90, across / 2), c3 = offsetM(q2[0], q2[1], b - 90, across / 2), c4 = offsetM(q2[0], q2[1], b + 90, across / 2);
        const ent = zebraDs.entities.add({ polygon: { hierarchy: C.Cartesian3.fromDegreesArray([...c1, ...c2, ...c3, ...c4]), classificationType: C.ClassificationType.TERRAIN,
          material: new C.StripeMaterialProperty({ evenColor: C.Color.WHITE.withAlpha(0.92), oddColor: C.Color.TRANSPARENT, repeat: c[3] === "zebra" ? 7 : 4, orientation: C.StripeOrientation.HORIZONTAL }), stRotation: C.Math.toRadians(90 - b) } });
        ent._twinId = { module: "signs", kind: "zebra", key: i, tip: `${title(c[3])} crossing` }; zebras.set(i, ent); }); } }
  for (const [i, ent] of zebras) if (!seen.has(i)) { if (ent) zebraDs.entities.remove(ent); zebras.delete(i); }
  st.zebras = zebras.size;
}
/* (g) LTA word + arrow markings: ground-clamped textured rectangles (along the lane × across it), one shared ImageMaterialProperty
   per sprite so the entity layer batches every "SLOW" / every type-D arrow in range into one ground primitive. Only with the eye
   under 500 m (they are 1–5 m objects), within 140 m, capped at 240; the set is kept while the camera moves < 10 m and a patch
   lives until it is 200 m away, so driving along a road adds a few and drops a few per update instead of rebuilding everything. */
function markMaterial(sp) { let mat = markMats.get(sp.canvas); if (!mat) { mat = new C.ImageMaterialProperty({ image: sp.canvas, transparent: true }); markMats.set(sp.canvas, mat); } return mat; }
function addMarking(s) {
  const text = s.tile.texts[s.row[2]] ?? "?", kind = s.tile.kinds?.[s.row[4]] || (s.row[4] === 1 ? "arrow" : "word"), b = s.row[3] ?? 0, sp = markSprite(text, kind), [across, along] = sp.m;
  const q1 = offsetM(s.lon, s.lat, b, along / 2), q2 = offsetM(s.lon, s.lat, b + 180, along / 2);
  const c1 = offsetM(q1[0], q1[1], b + 90, across / 2), c2 = offsetM(q1[0], q1[1], b - 90, across / 2), c3 = offsetM(q2[0], q2[1], b - 90, across / 2), c4 = offsetM(q2[0], q2[1], b + 90, across / 2);
  const ent = markDs.entities.add({ polygon: { hierarchy: C.Cartesian3.fromDegreesArray([...c1, ...c2, ...c3, ...c4]), classificationType: C.ClassificationType.TERRAIN, material: markMaterial(sp), stRotation: C.Math.toRadians(MARK_ROT_SIGN * b + MARK_ROT_OFFSET) } });
  ent._twinId = { module: "signs", kind: "mark", key: s.key, tip: kind === "arrow" ? `Lane arrow · LTA type ${text}` : `Road marking "${text}"`, lon: s.lon, lat: s.lat, text, mkind: kind, brg: s.row[3] };
  marks.set(s.key, ent);
}
function clearMarkings() { for (const ent of marks.values()) markDs.entities.remove(ent); marks.clear(); markCam = null; st.markings = 0; }
function updateMarkings(lon, lat, eye) {
  if (!markDs) return;
  if (eye >= MARK.eye || !S.official.markings.index) { if (marks.size) clearMarkings(); return; }
  if (markCam && marks.size && fastD(markCam[0], markCam[1], lon, lat) < MARK.minMove) return;   // barely moved: keep the set (every change rebuilds a ground primitive)
  markCam = [lon, lat];
  const near = officialNear("markings", lon, lat, RANGE.mark, CAP.mark), seen = new Set();
  for (const s of near) { seen.add(s.key); if (!marks.has(s.key)) addMarking(s); }
  for (const [k, ent] of marks) { if (seen.has(k)) continue; const t = ent._twinId; if (fastD(t.lon, t.lat, lon, lat) > MARK.keep || marks.size > CAP.mark * 1.3) { markDs.entities.remove(ent); marks.delete(k); } }
  st.markings = marks.size;
}
/* ---------- terrain readiness: the grid normally loads before any module (main.js awaits makeTerrain), so billboards are seated on it
   as they are pooled; when it is late or swapped (a bare-earth grid replacing the surface one) every pooled billboard is re-seated — on
   the core's "terrain" / "terrain:ready" event at once, and tick() compares terrainStamp() + the T.terrain identity once a second in
   case the core swaps without one. Zebra / marking patches are classification polygons: they drape on the new terrain by themselves. */
function reseatAll(why) {
  TER.stamp = terrainStamp(); TER.ref = T.terrain || null; TER.pending.length = 0; TER.head = 0; let n = 0;
  for (const p of Object.values(BB)) for (const e of p.map.values()) { e.h = seatH(e.kind, e.lon, e.lat, false); e.mesh = false; e.b.position = pos(e.lon, e.lat, e.h); TER.pending.push(e); n++; }   // grid now (microseconds each), mesh from tick()
  TER.reseats++; TER.last = new Date().toISOString();
  console.info(`[signs] ${n} billboards re-seated on the ${groundWord()} (${why})`);
  if (lastCam) update(lastCam); return n;
}
function checkTerrain(why) { if (terrainStamp() === TER.stamp && (T.terrain || null) === TER.ref) return false; reseatAll(why); return true; }
function meshPending(max) {                               // a few grid-seated billboards a frame take the rendered-mesh height (pools fill nearest first, so does this queue)
  let done = 0; const q = TER.pending;
  while (TER.head < q.length && done < max) { const e = q[TER.head++]; if (e.mesh || BB[e.kind]?.map.get(e.key) !== e) continue;   // already meshed, swept or re-pooled meanwhile
    const h = seatH(e.kind, e.lon, e.lat, true); if (Math.abs(h - e.h) > 0.02) { e.h = h; e.b.position = pos(e.lon, e.lat, h); } e.mesh = true; done++; }
  if (TER.head >= q.length) { q.length = 0; TER.head = 0; }
}
/* signal lights advance on the scene clock, lamps follow night/day; grid-seated billboards take the mesh height a few per frame */
let lastTickSec = -1;
function tick() {
  if (TER.head < TER.pending.length) meshPending(SEAT.meshPerTick);
  const s = sceneSeconds(); if (s === lastTickSec) return; lastTickSec = s;
  checkTerrain("terrain grid changed");                   // once a second; the event path above is immediate
  const pg = BB.signal; if (pg) for (const e of pg.map.values()) { const m = e.meta, im = imageFor(m, s); if (im.key !== e.imageId) { m.state = im.state; setImage(e, im.key, im.sprite, pg); e.b.id.tip = tipFor(m, im.state); } }
  if (s % 30 === 0) { const n = isNight(); if (n !== night) { night = n; if (lastCam) update(lastCam); } }
}

/* ---------- cards ---------- */
/* what a billboard stands on: its seated ground height, where it came from, and the grid's own name (never an assumed model) */
function groundRow(name, key) { const e = BB[name]?.map.get(key); return e ? ["Stands on", `ground ${fmtNum(e.h - (GROUND_OFFSET[name] || 0), 1)} m (${e.mesh ? "rendered terrain" : "DEM grid"}) · ${groundWord()}`] : ["Stands on", groundWord()]; }
const DRAPED = ["Placement", "draped on the rendered terrain surface (ground-classified patch)"];
function card(id) {
  if (id.kind === "blade") { const j = S.junctions[id.key]; return j && { key: `signs:blade:${id.key}`, title: j.names.join(" / "), subtitle: "Street-name signs at this junction", badges: [{ text: "OSM", kind: "osm" }, { text: "approx", kind: "approx", title: "schematic placement at the OSM junction node; the real blades stand on the kerb" }],
    rows: [["Roads", j.names.join(" · ")], ["Junction nodes", j.n_nodes], ["Rendered as", "Singapore-style green blade signs, one board per road name"], groundRow("blade", id.key)], source: "OpenStreetMap road names at shared nodes (ODbL)" }; }
  if (id.kind === "exit") { const e = S.exits[id.key], dests = S.exitDest.get(id.key) || []; return e && { key: `signs:exit:${id.key}`, title: `Exit ${e[2] || "(no number)"}`, subtitle: "Expressway exit board", badges: [{ text: "OSM", kind: "osm" }],
    rows: [["Destinations", [...new Set([e[3], ...dests].filter(Boolean))].join(" · ") || null], ["Exit ref", e[2]], ["Position", `${e[1].toFixed(5)}, ${e[0].toFixed(5)}`], groundRow("exit", id.key)], html: !dests.length && !e[3] ? `<p class="muted">No destination text on the nearby link roads in OSM; the board shows the exit number only.</p>` : "",
    source: "OpenStreetMap motorway_junction nodes + destination tags on link roads (ODbL); board design schematic." }; }
  if (id.kind === "sign") { const e = BB.sign?.map.get(id.key); const m = e?.meta || {}; const def = S.codes?.[m.code] || {}; return { key: `signs:sign:${id.key}`, title: def.name || `Sign ${m.code}`, subtitle: `Traffic sign · code ${m.code}`,
    badges: [{ text: "official", kind: "official", title: "LTA Traffic Sign (data.gov.sg)" }, ...(S.codesMeta?.inferred ? [{ text: "approx", kind: "approx", title: "shape / colour / kind inferred from the LTA sign name by rule, not from a sign catalogue" }] : [])],
    rows: [["Meaning", def.name], ["Code", m.code], ["Kind", def.kind ? title(def.kind) : null], ["Shape", def.shape], ["Facing", m.brg != null ? `${fmtNum(m.brg)}° (${compass(m.brg)})` : "not given"], ["Occurrences island-wide", def.n ? fmtNum(def.n) : null], groundRow("sign", id.key)],
    source: `LTA Traffic Sign layer via data.gov.sg (Singapore Open Data Licence)${S.codesMeta?.src ? ` · ${S.codesMeta.src}` : ""}` }; }
  if (id.kind === "signal") { const e = BB.signal?.map.get(id.key); const m = e?.meta || {}; const cls = m.cls || "veh";
    const what = { veh: "Vehicle signal head (three lamps)", ped: "Pedestrian signal head (red / green man)", arrow: m.glyph === "B" ? "Bus signal (white B lamp)" : "Green filter arrow (single lamp)", beacon: "Flashing amber beacon / warning light", flood: "Crossing floodlight (lit at night)", timer: "Pedestrian countdown timer display" }[cls] || "Signal head";
    const clock = m.clock === "sim" ? `traffic simulation — the same 90 s clock the simulated cars obey (cycle offset ${m.off} s · junction axis ${m.sim?.axis != null ? `${fmtNum(m.sim.axis)}°` : "n/a"} · group ${m.grp === 0 ? "A" : "B"})`
                                     : `hash of OSM signal node ${m.nodeKey} — the traffic sim's signal table has not been received, so the cars may not agree with this head`;
    return { key: `signs:signal:${id.key}`, title: m.type || "Traffic signal", subtitle: what,
    badges: [m.osm ? { text: "OSM", kind: "osm" } : { text: "official", kind: "official", title: "LTA Traffic Signal Aspect (data.gov.sg)" }, { text: "sim", kind: "sim", title: "light state is simulated" },
             ...(cls === "arrow" && m.glyph !== "B" ? [{ text: "approx", kind: "approx", title: "the arrow's turn direction is not in the data; drawn as a left-turn filter arrow" }] : [])],
    rows: [["Light now", `${m.state} — SIMULATED, not a live feed`], ["Clock", clock], ["Facing", m.brg != null ? `${fmtNum(m.brg)}° (${compass(m.brg)})` : "not given"], ["Type", m.type], groundRow("signal", id.key)],
    html: `<p class="muted">Real-time signal timings are not published; the colours follow a fixed 90 s cycle${m.clock === "sim" ? " shared with the simulated traffic, so the cars queue at the red you see" : ""}. State simulated.</p>`,
    source: m.osm ? "Position: OpenStreetMap highway=traffic_signals (ODbL). State: simulated." : "Position + facing + type: LTA Traffic Signal Aspect via data.gov.sg. State: simulated." }; }
  if (id.kind === "lamp") { const e = BB.lamp?.map.get(id.key); return { key: `signs:lamp:${id.key}`, title: `Lamp post ${e?.meta?.num || ""}`.trim(), subtitle: "Street lighting", badges: [{ text: "official", kind: "official", title: "LTA Lamp Post (data.gov.sg)" }],
    rows: [["LTA lamp post number", e?.meta?.num], ["Lit", night ? "yes (scene clock is night, 19:00–07:00)" : "no (daytime on the scene clock)"], groundRow("lamp", id.key)], source: "LTA Lamp Post layer via data.gov.sg (Singapore Open Data Licence); pole model schematic (9 m)." }; }
  if (id.kind === "zebra") { const c = S.crossings[id.key]; return c && { key: `signs:zebra:${id.key}`, title: `${title(c[3])} pedestrian crossing`, badges: [{ text: "OSM", kind: "osm" }, { text: "approx", kind: "approx", title: "stripe patch oriented to the nearest road way; size schematic" }],
    rows: [["Crossing type", c[3]], ["OSM node", c[2]], DRAPED], source: "OpenStreetMap highway=crossing (ODbL)" }; }
  if (id.kind === "mark") { const m = marks.get(id.key)?._twinId || id; const arrow = m.mkind === "arrow";
    return { key: `signs:mark:${id.key}`, title: arrow ? `Lane arrow · LTA type ${m.text}` : `Road marking "${m.text}"`, subtitle: arrow ? "Arrow marking on the carriageway" : "Word / symbol marking on the carriageway",
    badges: [{ text: "official", kind: "official", title: "LTA Word Marking + Arrow Marking (data.gov.sg)" },
             { text: "approx", kind: "approx", title: arrow ? "LTA's arrow type letter is not decoded: every arrow is drawn as a straight arrow along the recorded bearing; size schematic" : "size schematic (the text is stretched over a 4 m patch); symbol names such as TRIANGLE or FOOTPRINTS are shown as words" }],
    rows: [[arrow ? "LTA arrow type" : "Text", m.text], ["Kind", arrow ? "arrow" : "word / symbol"], ["Direction of travel", m.brg != null ? `${fmtNum(m.brg)}° (${compass(m.brg)})` : "not given"], ["Position", m.lat != null ? `${m.lat.toFixed(5)}, ${m.lon.toFixed(5)}` : null], DRAPED],
    html: arrow ? `<p class="muted">The LTA layer records each arrow's position, bearing and a type letter (A–Q) whose shape key is not published with the data, so the twin draws a straight arrow and keeps the letter here.</p>` : "",
    source: "LTA Word Marking + Arrow Marking via data.gov.sg (Singapore Open Data Licence)" }; }
}

/* ---------- module ---------- */
const signs = {
  id: "signs", label: "Signs & street furniture", group: "City", defaultOn: true,
  provenance: "Street names + exits + crossings from OpenStreetMap; traffic signs, signal heads, lamp posts and word / arrow road markings from LTA (data.gov.sg) when their tiles exist; signal light states are simulated on the traffic sim's 90 s clock",
  simulated: true,
  legend: [["#0b6b3a", "Street-name blade / exit board"], ["#c8102e", "Regulatory sign"], ["#1c4fa0", "Mandatory / info sign"], ["#f5c518", "Warning sign"], ["#22c55e", "Signal head (state SIM)"], ["#f59e0b", "Flashing beacon (state SIM)"], ["#fde68a", "Lamp post (lit at night)"], ["#f8fafc", "Zebra crossing"], ["#e5e7eb", "Road marking (LTA word / arrow)"]],
  attribution: ["LTA (data.gov.sg): traffic signs, signal aspects, lamp posts, word + arrow markings"],
  async init(_T) {
    T = _T; scene = T.scene; labelsOn = T.state.labels !== false;
    const r = cfg.paths.roads;
    const [j, e, s, c] = await Promise.all([T.data.json(`${r}/junctions.json`).catch(() => []), T.data.json(`${r}/exits.json`).catch(() => []), T.data.json(`${r}/signals.json`).catch(() => []), T.data.json(`${r}/crossings.json`).catch(() => [])]);
    S.junctions = j.filter(x => x.names?.length); S.exits = e; S.signals = s; S.crossings = c.filter(x => x[3] === "zebra" || x[3] === "marked");
    st.junctions = S.junctions.length; st.exits = S.exits.length; st.signalsOsm = S.signals.length; st.crossingsZebra = S.crossings.length;
    zebraDs = new C.CustomDataSource("twin-signs-zebra"); await T.viewer.dataSources.add(zebraDs); zebraDs.show = !!signs._on;
    markDs = new C.CustomDataSource("twin-signs-markings"); await T.viewer.dataSources.add(markDs); markDs.show = !!signs._on;
    night = isNight();
    TER.stamp = terrainStamp(); TER.ref = T.terrain || null;             // the grid the pools stand on (billboards are seated as they are pooled)
    offTer = T.on("terrain", () => { try { reseatAll("terrain event"); } catch (err) { console.warn("[signs] terrain", err); } });
    offTer2 = T.on("terrain:ready", () => { try { checkTerrain("terrain:ready event"); } catch (err) { console.warn("[signs] terrain:ready", err); } });
    offSim = T.on("sim:signals", p => { try { onSimSignals(p); } catch (err) { console.warn("[signs] sim:signals", err); } });
    offMod = T.on("module", m => { if (m?.id === "vehicles" && m.ready && !SIM.n) pullSimSignals(); });
    pullSimSignals();
    await pollOfficial(true); officialTimer = setInterval(() => pollOfficial(false).catch(() => {}), 60000);
  },
  setVisible(on) { for (const p of Object.values(BB)) p.col.show = on; if (zebraDs) zebraDs.show = on; if (markDs) markDs.show = on; if (on && lastCam) update(lastCam); },
  onCamera(cam) { try { update(cam); } catch (e) { console.error("[signs] update", e); } },
  tick,
  pick(picked) {
    const id = picked?.id; if (id?.module === "signs") return card(id);
    const tid = picked?.id?._twinId || picked?.primitive?.id?._twinId; if (tid?.module === "signs") return card(tid);   // zebra + marking entities
  },
  stats: () => { let m = 0, g = 0; for (const p of Object.values(BB)) for (const e of p.map.values()) { if (e.mesh) m++; else g++; }
    return { ...st, spriteCache: spriteCacheSize(), localSprites: LS.size, officialTiles: { ...st.officialTiles }, loadedTiles: { ...st.loadedTiles },
      groundModel: groundWord(), groundBare: bareGrid() ? 1 : 0, groundFn: groundFn(), groundStamp: TER.stamp, reseats: TER.reseats, lastReseat: TER.last, seatedMesh: m, seatedGrid: g, meshQueue: TER.pending.length - TER.head }; },   // seatedGrid = billboards still awaiting the mesh height; meshQueue = raw queue incl. slots of swept entries
  destroy() { clearInterval(officialTimer); offSim?.(); offMod?.(); if (typeof offTer === "function") offTer(); if (typeof offTer2 === "function") offTer2(); offTer = offTer2 = null; TER.pending.length = 0; TER.head = 0; for (const p of Object.values(BB)) scene.primitives.remove(p.col); if (zebraDs) T.viewer.dataSources.remove(zebraDs, true); if (markDs) T.viewer.dataSources.remove(markDs, true); marks.clear(); },
};
export default signs;
