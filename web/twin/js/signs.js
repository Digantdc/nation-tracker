/* Singapore twin — Signs & street furniture (lane U1, group City).
   (a) street-name blade signs at OSM junctions (roads/junctions.json) · (b) expressway exit boards (roads/exits.json + the
   destination text of nearby *_link ways in the road tiles) · (c) official LTA traffic signs (signs/traffic_signs tiles +
   sign_codes.json) · (d) traffic-signal heads (signs/signal_aspects tiles, falling back to OSM roads/signals.json) whose
   light STATE is simulated on a 90 s cycle (badged SIM) · (e) LTA lamp posts (signs/lampposts tiles) lit at night ·
   (f) zebra / marked pedestrian crossings (roads/crossings.json) as striped ground patches.
   Everything is pooled around the camera: only what is within a few hundred metres exists as a billboard. Official tiles
   are written by lane E2 while this runs — their presence is re-checked every 60 s (official_manifest.json + index.json). */
import cfg from "./config.js?v=1";
import { esc, fmtNum, title, bearing, offsetM } from "./util.js?v=1";
import { bladeSign, exitBoard, trafficSignFace, signBack, signalHead, pedSignalHead, lampPost, spriteCacheSize } from "./sign_canvas.js?v=1";

const C = window.Cesium;
let T, scene, labelsOn = true, lastCam = null, night = false, officialTimer = null;
const G = cfg.grid;
const gh = (lon, lat) => T.terrain ? T.terrain.heightAt(lon, lat) : 0;
const pos = (lon, lat, h) => C.Cartesian3.fromDegrees(lon, lat, h);
const col = (hex, a = 1) => C.Color.fromCssColorString(hex).withAlpha(a);
/* fast metres between points near the equator */
const M_LON = 111320, M_LAT = 110574;
const fastD = (lon1, lat1, lon2, lat2) => Math.hypot((lon1 - lon2) * M_LON, (lat1 - lat2) * M_LAT);
const angDiff = (a, b) => Math.abs(((a - b) % 360 + 540) % 360 - 180);
const compass = b => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(((b % 360) + 360) % 360 / 45) % 8];

const RANGE = { blade: 350, exit: 1200, sign: 250, signal: 250, lamp: 250, zebra: 150 };
const CAP = { blade: 400, exit: 60, sign: 1500, signal: 400, lamp: 800, zebra: 40 };
const ATLAS_LIMIT = { blade: 320, exit: 120, sign: 260, signal: 1000, lamp: 1000 };   // unique images per pool before its texture atlas is rebuilt
const CYCLE = 90;                                       // s, simulated signal cycle
export const FACE_FLIP = false;                        // set true if LTA BEARG_NUM turns out to be the direction of travel, not the facing

const S = { junctions: [], exits: [], signals: [], crossings: [], codes: null, codesMeta: null, roadTiles: new Map(), exitDest: new Map(), crossBearing: new Map(),
  official: { traffic_signs: { index: null, tiles: new Map(), key: "s" }, signal_aspects: { index: null, tiles: new Map(), key: "a" }, lampposts: { index: null, tiles: new Map(), key: "l" } }, manifest: null };
const BB = {};                                          // pools: name → { col, map: Map(key → entry), images: n }
let zebraDs = null; const zebras = new Map();
const st = { junctions: 0, exits: 0, signalsOsm: 0, crossingsZebra: 0, officialTiles: {}, loadedTiles: {}, blades: 0, exitBoards: 0, signs: 0, signalHeads: 0, signalSource: "none", lamps: 0, zebras: 0, spriteCache: 0, night: false, lastUpdateMs: 0, atlasRebuilds: 0, polls: 0 };

/* ---------- pools ---------- */
function pool(name) {
  if (BB[name]) return BB[name];
  const c = new C.BillboardCollection({ scene }); c.show = !!signs._on; scene.primitives.add(c);
  return BB[name] = { col: c, map: new Map(), images: 0, ids: new Set() };
}
function rebuildPool(name) {           // a fresh collection = a fresh texture atlas (blade sprites are all unique)
  const p = BB[name]; if (!p) return; scene.primitives.remove(p.col); delete BB[name]; st.atlasRebuilds++; pool(name);
}
function bb(p, key, sprite, imageId, lon, lat, h, id, range, opts = {}) {
  const e = p.map.get(key); if (e) { e.seen = true; return e; }
  const b = p.col.add({ position: pos(lon, lat, h), image: sprite.canvas, imageId, sizeInMeters: true, width: sprite.m[0], height: sprite.m[1], verticalOrigin: C.VerticalOrigin.BOTTOM,
    horizontalOrigin: C.HorizontalOrigin.CENTER, distanceDisplayCondition: new C.DistanceDisplayCondition(0, range * 1.08), scaleByDistance: new C.NearFarScalar(opts.near ?? 50, 1, range, opts.farScale ?? 2.2), id, ...opts.extra });
  if (!p.ids.has(imageId)) { p.ids.add(imageId); p.images++; } const entry = { b, seen: true, imageId, lon, lat, meta: opts.meta }; p.map.set(key, entry); return entry;
}
function sweep(p, name) { for (const [k, e] of p.map) { if (!e.seen) { p.col.remove(e.b); p.map.delete(k); } else e.seen = false; }
  if (name && p.images > (ATLAS_LIMIT[name] || 1000)) rebuildPool(name);   // bounded atlas: the next update re-adds what is in range
}
function setImage(e, imageId, sprite, p) { if (e.imageId === imageId) return; e.imageId = imageId; e.b.setImage(imageId, sprite.canvas); e.b.width = sprite.m[0]; e.b.height = sprite.m[1]; if (p && !p.ids.has(imageId)) { p.ids.add(imageId); p.images++; } }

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
    if (o.index && !had) { console.info(`[signs] official ${folder}: ${st.officialTiles[folder]} tiles (${ds?.rows ?? "?"} rows)`); if (lastCam) update(lastCam); }
  }
  if (!S.codes) { const sc = await T.data.json("signs/sign_codes.json", { fresh: true }).catch(() => null); if (sc) { S.codes = sc.codes || sc; S.codesMeta = sc.codes ? sc : null; } }
}
function officialTile(folder, key) {
  const o = S.official[folder]; if (!o.index || !o.index.tiles?.[key]) return null;
  if (o.tiles.has(key)) { const v = o.tiles.get(key); return v instanceof Promise ? null : v; }
  const p = T.data.json(`signs/${folder}/${key}.json`).then(t => { const o2 = t.o, rows = t[o.key] || [], out = { rows, lon: new Float64Array(rows.length), lat: new Float64Array(rows.length), codes: t.codes || [], types: t.types || [] };
    for (let i = 0; i < rows.length; i++) { out.lon[i] = o2[0] + rows[i][0] * 1e-6; out.lat[i] = o2[1] + rows[i][1] * 1e-6; } o.tiles.set(key, out); st.loadedTiles[folder] = (st.loadedTiles[folder] || 0) + 1; if (lastCam) update(lastCam); return out; }).catch(() => { o.tiles.set(key, { rows: [], lon: [], lat: [], codes: [], types: [] }); });
  o.tiles.set(key, p); return null;
}
function nearTiles(lon, lat) { const [cx, cy] = T.geo.tileOf(lon, lat), out = []; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const tx = cx + dx, ty = cy + dy; if (tx >= 0 && ty >= 0 && tx <= G.txMax && ty <= G.tyMax) out.push(`${tx}_${ty}`); } return out; }
function officialNear(folder, lon, lat, range, cap) {
  const out = [];
  for (const key of nearTiles(lon, lat)) { const t = officialTile(folder, key); if (!t) continue;
    for (let i = 0; i < t.rows.length; i++) { const d = fastD(t.lon[i], t.lat[i], lon, lat); if (d <= range) out.push({ d, key: `${key}:${i}`, tile: t, i, lon: t.lon[i], lat: t.lat[i], row: t.rows[i] }); } }
  out.sort((a, b) => a.d - b.d); return out.length > cap ? out.slice(0, cap) : out;
}

/* ---------- simulated signal state ---------- */
function hashStr(s) { let h = 2166136261; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); } return (h >>> 0); }
function nearestSignalNode(lon, lat) { let best = null, bd = 60; for (const s of S.signals) { const d = fastD(s[0], s[1], lon, lat); if (d < bd) { bd = d; best = s; } } return best; }
function signalState(nodeKey, brg, ped, t) {
  const phase = hashStr(nodeKey) % CYCLE, x = ((t + phase) % CYCLE + CYCLE) % CYCLE, grp = brg == null ? 0 : Math.round(brg / 90) % 2;
  const veh = g => g === 0 ? (x < 40 ? "green" : x < 43 ? "amber" : "red") : (x < 45 ? "red" : x < 85 ? "green" : x < 88 ? "amber" : "red");
  if (!ped) return veh(grp);
  const other = veh(1 - grp);                     // pedestrians cross the road whose traffic runs across their facing
  return other === "red" ? "green" : "red";
}
function sceneSeconds() { const d = T.state.time || new Date(); return Math.floor(d.getTime() / 1000); }
function isNight() { const d = T.state.time || new Date(); const h = +new Intl.DateTimeFormat("en-SG", { timeZone: "Asia/Singapore", hour: "2-digit", hour12: false }).format(d); return h < 7 || h >= 19; }

/* ---------- update around the camera ---------- */
function update(cam) {
  lastCam = cam; if (!signs._on) return;
  const t0 = performance.now(); const { lon, lat, height } = cam; const eye = height - gh(lon, lat);
  const low = eye < 900, mid = eye < 3000;
  // (a) blades
  const pb = pool("blade");
  if (low) { const cand = []; for (let i = 0; i < S.junctions.length; i++) { const j = S.junctions[i]; const d = fastD(j.lon, j.lat, lon, lat); if (d <= RANGE.blade) cand.push([d, i]); } cand.sort((a, b) => a[0] - b[0]);
    for (const [, i] of cand.slice(0, CAP.blade)) { const j = S.junctions[i]; const sp = bladeSign(j.names); bb(pb, i, sp, `blade:${i}`, j.lon, j.lat, gh(j.lon, j.lat), { module: "signs", kind: "blade", key: i, tip: j.names.join(" / ") }, RANGE.blade, { pool: "blade" }); } }
  sweep(pb, "blade"); st.blades = pb.map.size;
  // (b) exit boards
  const pe = pool("exit");
  if (mid) { const cand = []; for (let i = 0; i < S.exits.length; i++) { const e = S.exits[i]; const d = fastD(e[0], e[1], lon, lat); if (d <= RANGE.exit) cand.push([d, i]); } cand.sort((a, b) => a[0] - b[0]);
    for (const [, i] of cand.slice(0, CAP.exit)) { const e = S.exits[i]; const dests = S.exitDest.get(i); const lines = [...new Set([e[3], ...(dests || [])].filter(Boolean))];
      const sp = exitBoard(e[2], lines); const entry = bb(pe, i, sp, `exit:${i}:${lines.join("|")}`, e[0], e[1], gh(e[0], e[1]), { module: "signs", kind: "exit", key: i, tip: `Exit ${e[2] || ""} ${lines[0] || ""}`.trim() }, RANGE.exit, { near: 150, farScale: 2.6, pool: "exit" });
      if (dests === undefined) exitDests(i).then(ds => { const l2 = [...new Set([e[3], ...(ds || [])].filter(Boolean))]; if (pe.map.get(i) === entry) setImage(entry, `exit:${i}:${l2.join("|")}`, exitBoard(e[2], l2), pe); }); else if (dests && entry) setImage(entry, `exit:${i}:${lines.join("|")}`, sp, pe); } }
  sweep(pe, "exit"); st.exitBoards = pe.map.size;
  // (c) official traffic signs
  const ps = pool("sign");
  if (low && S.official.traffic_signs.index) {
    for (const s of officialNear("traffic_signs", lon, lat, RANGE.sign, CAP.sign)) { const code = s.tile.codes[s.row[2]], def = S.codes?.[code], brg = s.row[3];
      const front = brg == null ? true : (angDiff(bearing(s.lon, s.lat, lon, lat), brg) < 90) !== FACE_FLIP; const sp = front ? trafficSignFace(code, def) : signBack();
      const e = bb(ps, s.key, sp, front ? `sign:${code}` : "sign:back", s.lon, s.lat, gh(s.lon, s.lat), { module: "signs", kind: "sign", key: s.key, tip: def?.name ? `${def.name} [${code}]` : `Sign ${code}` }, RANGE.sign, { near: 40, farScale: 2.0, pool: "sign", meta: { code, brg } });
      setImage(e, front ? `sign:${code}` : "sign:back", sp, ps); } }
  sweep(ps, "sign"); st.signs = ps.map.size;
  // (d) signal heads — official aspects, else OSM signal nodes
  const pg = pool("signal"); const now = sceneSeconds();
  if (low) {
    if (S.official.signal_aspects.index) { st.signalSource = "LTA Traffic Signal Aspect";
      for (const s of officialNear("signal_aspects", lon, lat, RANGE.signal, CAP.signal)) { const type = s.tile.types[s.row[3]] || "Signal", brg = s.row[2], ped = /pedestrian/i.test(type);
        let e = pg.map.get(s.key); if (!e) { const node = nearestSignalNode(s.lon, s.lat); const nodeKey = node ? node[2] : s.key; const state = signalState(nodeKey, brg, ped, now); const sp = ped ? pedSignalHead(state) : signalHead(state);
          e = bb(pg, s.key, sp, `${ped ? "ped" : "sig"}:${state}`, s.lon, s.lat, gh(s.lon, s.lat), { module: "signs", kind: "signal", key: s.key, tip: `${type} · ${state} (simulated)` }, RANGE.signal, { near: 40, farScale: 1.8, pool: "signal", meta: { type, brg, ped, nodeKey, state } }); } else e.seen = true; } }
    else { st.signalSource = "OSM traffic_signals nodes (official aspects not yet present)";
      for (let i = 0; i < S.signals.length; i++) { const s = S.signals[i]; const d = fastD(s[0], s[1], lon, lat); if (d > RANGE.signal) continue; const key = `osm:${i}`; let e = pg.map.get(key);
        if (!e) { const state = signalState(s[2], null, false, now); e = bb(pg, key, signalHead(state), `sig:${state}`, s[0], s[1], gh(s[0], s[1]), { module: "signs", kind: "signal", key, tip: `Traffic signal · ${state} (simulated)` }, RANGE.signal, { near: 40, farScale: 1.8, pool: "signal", meta: { type: "OSM traffic_signals", brg: null, ped: false, nodeKey: s[2], state, osm: true } }); } else e.seen = true; } } }
  sweep(pg, "signal"); st.signalHeads = pg.map.size;
  // (e) lamp posts
  const pl = pool("lamp");
  if (low && S.official.lampposts.index) { const sp = lampPost(night);
    for (const s of officialNear("lampposts", lon, lat, RANGE.lamp, CAP.lamp)) { const e = bb(pl, s.key, sp, `lamp:${night ? "n" : "d"}`, s.lon, s.lat, gh(s.lon, s.lat), { module: "signs", kind: "lamp", key: s.key, tip: `Lamp post ${s.row[2] || ""}`.trim() }, RANGE.lamp, { near: 30, farScale: 1.6, pool: "lamp", meta: { num: s.row[2] } }); setImage(e, `lamp:${night ? "n" : "d"}`, sp, pl); } }
  sweep(pl, "lamp"); st.lamps = pl.map.size;
  // (f) zebra crossings
  updateZebras(lon, lat, low);
  st.spriteCache = spriteCacheSize(); st.night = night; st.lastUpdateMs = Math.round(performance.now() - t0);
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
/* signal lights advance on the scene clock, lamps follow night/day */
let lastTickSec = -1;
function tick() {
  const s = sceneSeconds(); if (s === lastTickSec) return; lastTickSec = s;
  const pg = BB.signal; if (pg) for (const e of pg.map.values()) { const m = e.meta; const state = signalState(m.nodeKey, m.brg, m.ped, s); if (state !== m.state) { m.state = state; setImage(e, `${m.ped ? "ped" : "sig"}:${state}`, m.ped ? pedSignalHead(state) : signalHead(state), pg); e.b.id.tip = `${m.type} · ${state} (simulated)`; } }
  if (s % 30 === 0) { const n = isNight(); if (n !== night) { night = n; if (lastCam) update(lastCam); } }
}

/* ---------- cards ---------- */
function card(id) {
  if (id.kind === "blade") { const j = S.junctions[id.key]; return j && { key: `signs:blade:${id.key}`, title: j.names.join(" / "), subtitle: "Street-name signs at this junction", badges: [{ text: "OSM", kind: "osm" }, { text: "approx", kind: "approx", title: "schematic placement at the OSM junction node; the real blades stand on the kerb" }],
    rows: [["Roads", j.names.join(" · ")], ["Junction nodes", j.n_nodes], ["Rendered as", "Singapore-style green blade signs, one board per road name"]], source: "OpenStreetMap road names at shared nodes (ODbL)" }; }
  if (id.kind === "exit") { const e = S.exits[id.key], dests = S.exitDest.get(id.key) || []; return e && { key: `signs:exit:${id.key}`, title: `Exit ${e[2] || "(no number)"}`, subtitle: "Expressway exit board", badges: [{ text: "OSM", kind: "osm" }],
    rows: [["Destinations", [...new Set([e[3], ...dests].filter(Boolean))].join(" · ") || null], ["Exit ref", e[2]], ["Position", `${e[1].toFixed(5)}, ${e[0].toFixed(5)}`]], html: !dests.length && !e[3] ? `<p class="muted">No destination text on the nearby link roads in OSM; the board shows the exit number only.</p>` : "",
    source: "OpenStreetMap motorway_junction nodes + destination tags on link roads (ODbL); board design schematic." }; }
  if (id.kind === "sign") { const e = BB.sign?.map.get(id.key); const m = e?.meta || {}; const def = S.codes?.[m.code] || {}; return { key: `signs:sign:${id.key}`, title: def.name || `Sign ${m.code}`, subtitle: `Traffic sign · code ${m.code}`,
    badges: [{ text: "official", kind: "official", title: "LTA Traffic Sign (data.gov.sg)" }, ...(S.codesMeta?.inferred ? [{ text: "approx", kind: "approx", title: "shape / colour / kind inferred from the LTA sign name by rule, not from a sign catalogue" }] : [])],
    rows: [["Meaning", def.name], ["Code", m.code], ["Kind", def.kind ? title(def.kind) : null], ["Shape", def.shape], ["Facing", m.brg != null ? `${fmtNum(m.brg)}° (${compass(m.brg)})` : "not given"], ["Occurrences island-wide", def.n ? fmtNum(def.n) : null]],
    source: `LTA Traffic Sign layer via data.gov.sg (Singapore Open Data Licence)${S.codesMeta?.src ? ` · ${S.codesMeta.src}` : ""}` }; }
  if (id.kind === "signal") { const e = BB.signal?.map.get(id.key); const m = e?.meta || {}; return { key: `signs:signal:${id.key}`, title: m.type || "Traffic signal", subtitle: "Signal head",
    badges: [m.osm ? { text: "OSM", kind: "osm" } : { text: "official", kind: "official", title: "LTA Traffic Signal Aspect (data.gov.sg)" }, { text: "sim", kind: "sim", title: "light state is simulated" }],
    rows: [["Light now", `${m.state} — SIMULATED 90 s cycle, not a live feed`], ["Cycle key", `nearest OSM signal node ${m.nodeKey}`], ["Facing", m.brg != null ? `${fmtNum(m.brg)}° (${compass(m.brg)})` : "not given"], ["Type", m.type]],
    html: `<p class="muted">Real-time signal timings are not published; the colours follow a fixed 90 s cycle so that heads at one junction change together. State simulated.</p>`,
    source: m.osm ? "Position: OpenStreetMap highway=traffic_signals (ODbL). State: simulated." : "Position + facing: LTA Traffic Signal Aspect via data.gov.sg. State: simulated." }; }
  if (id.kind === "lamp") { const e = BB.lamp?.map.get(id.key); return { key: `signs:lamp:${id.key}`, title: `Lamp post ${e?.meta?.num || ""}`.trim(), subtitle: "Street lighting", badges: [{ text: "official", kind: "official", title: "LTA Lamp Post (data.gov.sg)" }],
    rows: [["LTA lamp post number", e?.meta?.num], ["Lit", night ? "yes (scene clock is night, 19:00–07:00)" : "no (daytime on the scene clock)"]], source: "LTA Lamp Post layer via data.gov.sg (Singapore Open Data Licence); pole model schematic (9 m)." }; }
  if (id.kind === "zebra") { const c = S.crossings[id.key]; return c && { key: `signs:zebra:${id.key}`, title: `${title(c[3])} pedestrian crossing`, badges: [{ text: "OSM", kind: "osm" }, { text: "approx", kind: "approx", title: "stripe patch oriented to the nearest road way; size schematic" }],
    rows: [["Crossing type", c[3]], ["OSM node", c[2]]], source: "OpenStreetMap highway=crossing (ODbL)" }; }
}

/* ---------- module ---------- */
const signs = {
  id: "signs", label: "Signs & street furniture", group: "City", defaultOn: true,
  provenance: "Street names + exits + crossings from OpenStreetMap; traffic signs, signal heads and lamp posts from LTA (data.gov.sg) when their tiles exist; signal light states are simulated",
  simulated: true,
  legend: [["#0b6b3a", "Street-name blade / exit board"], ["#c8102e", "Regulatory sign"], ["#1c4fa0", "Mandatory / info sign"], ["#f5c518", "Warning sign"], ["#22c55e", "Signal head (state SIM)"], ["#fde68a", "Lamp post (lit at night)"], ["#f8fafc", "Zebra crossing"]],
  attribution: ["LTA (data.gov.sg): traffic signs, signal aspects, lamp posts"],
  async init(_T) {
    T = _T; scene = T.scene; labelsOn = T.state.labels !== false;
    const r = cfg.paths.roads;
    const [j, e, s, c] = await Promise.all([T.data.json(`${r}/junctions.json`).catch(() => []), T.data.json(`${r}/exits.json`).catch(() => []), T.data.json(`${r}/signals.json`).catch(() => []), T.data.json(`${r}/crossings.json`).catch(() => [])]);
    S.junctions = j.filter(x => x.names?.length); S.exits = e; S.signals = s; S.crossings = c.filter(x => x[3] === "zebra" || x[3] === "marked");
    st.junctions = S.junctions.length; st.exits = S.exits.length; st.signalsOsm = S.signals.length; st.crossingsZebra = S.crossings.length;
    zebraDs = new C.CustomDataSource("twin-signs-zebra"); await T.viewer.dataSources.add(zebraDs); zebraDs.show = !!signs._on;
    night = isNight();
    await pollOfficial(true); officialTimer = setInterval(() => pollOfficial(false).catch(() => {}), 60000);
  },
  setVisible(on) { for (const p of Object.values(BB)) p.col.show = on; if (zebraDs) zebraDs.show = on; if (on && lastCam) update(lastCam); },
  onCamera(cam) { try { update(cam); } catch (e) { console.error("[signs] update", e); } },
  tick,
  pick(picked) {
    const id = picked?.id; if (id?.module === "signs") return card(id);
    const tid = picked?.id?._twinId || picked?.primitive?.id?._twinId; if (tid?.module === "signs") return card(tid);   // zebra entities
  },
  stats: () => ({ ...st, officialTiles: { ...st.officialTiles }, loadedTiles: { ...st.loadedTiles } }),
  destroy() { clearInterval(officialTimer); for (const p of Object.values(BB)) scene.primitives.remove(p.col); if (zebraDs) T.viewer.dataSources.remove(zebraDs, true); },
};
export default signs;
