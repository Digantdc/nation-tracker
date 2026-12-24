/* Singapore twin — road network (lane S1). OSM badge: ways from roads/{tx}_{ty}.json (CONTRACT §3.2) for the tiles in view,
   width/colour by class, tunnels (tn=1) at depth (underground/road_tunnels.json by way id, else layer×−10; drawn translucent),
   bridges at +6 m. OFF by default (the basemap already draws roads; no Underground auto-toggle — the owner switches Roads on).
   Name labels within 600 m. "Traffic density" sub-toggle colours ways by the simulated load from vehicles.js (TWIN "sim:load", SIM).
   Drawing (perf pass 2026-12-24): one static C.Primitive of PolylineGeometry instances per tile per tier with a
   PolylineColorAppearance and one colour attribute per way — ONE draw command per tile-tier however many ways, and Cesium's
   per-frame work is per primitive, not per way. (The three PolylineCollections per tile this replaces walked every polyline
   every frame: 120 ms/frame and 193 extra draw commands for 29k ways at the street band.) Hover, selection and density colours
   are per-instance attribute writes (getGeometryInstanceAttributes, matched by the id object's identity). Geometry is built in
   Cesium's web workers (asynchronous: true): a primitive is only written to once `ready`, and one whose tile is dropped before
   then is parked hidden and destroyed when it becomes ready (or after ZOMBIE_MS). */
import cfg from "./config.js?v=3";
import { esc, distM, title } from "./util.js?v=3";

const C = window.Cesium;
const DEFAULT_SPEED = { motorway: 90, motorway_link: 60, trunk: 70, trunk_link: 50, primary: 60, secondary: 50, tertiary: 50, residential: 40, service: 20, living_street: 30, unclassified: 50, busway: 50 };
const TIER = c => /^(motorway|trunk|primary|secondary)/.test(c) ? 0 : /^(tertiary|residential|unclassified|living_street|busway)/.test(c) ? 1 : 2;
const STYLE = {   // [hex, alpha, width px]
  motorway: ["#f5a623", 1, 4], motorway_link: ["#f5a623", 0.9, 2.5], trunk: ["#f2b544", 1, 3.5], trunk_link: ["#f2b544", 0.9, 2.2],
  primary: ["#e8edf3", 0.95, 3], primary_link: ["#e8edf3", 0.8, 2], secondary: ["#d3dae3", 0.9, 2.5], secondary_link: ["#d3dae3", 0.75, 1.8],
  tertiary: ["#b9c2cd", 0.9, 2], tertiary_link: ["#b9c2cd", 0.7, 1.5], residential: ["#a3adba", 0.85, 1.5], unclassified: ["#a3adba", 0.8, 1.5], living_street: ["#a3adba", 0.7, 1.3],
  service: ["#6f7a86", 0.45, 1], busway: ["#5fb37a", 0.9, 2], pedestrian: ["#9ec5e8", 0.7, 1.5], footway: ["#9ec5e8", 0.75, 1.2], cycleway: ["#7fd0a8", 0.8, 1.2], path: ["#9ec5e8", 0.6, 1], steps: ["#9ec5e8", 0.6, 1.5],
};
const TIER_MAX_H = [Infinity, 8000, 2500];        // tier shown while camera height < this
const LABEL_R = 600, LABEL_MAX = 40, LABEL_MAX_H = 1500;
const DENSITY = [["#4b5563", 0.55], ["#3fae6a", 0.95], ["#f2c531", 1], ["#ef3340", 1]];  // per-km buckets: 0 · <3 · <8 · ≥8 vehicles/km
const HOVER_HEX = "#ffd166", SELECT_HEX = "#ef3340";   // same highlight colours as buildings.js
const TILE_CAP = { street: 9, district: 25, island: 0 };   // nearest grid cells drawn per band (cam.tiles is sorted nearest first)
const ZOMBIE_MS = 20000;   // a parked primitive whose workers never report back is destroyed after this long anyway

let T, scene, root, labels, visible = false, lastCam = null, tunnelDepth = new Map(), densityOn = false;
const tiles = new Map();       // key → { doc, prims: [Primitive|null ×3], built: [bool×3], ways: Map(id → way), order: [[way]×3] (instance order per tier) }
                               // way = { r, id (the GeometryInstance id object — getGeometryInstanceAttributes matches by identity), tier, lenKm, lk, mid, base, cur }
const loading = new Set(); let queue = [], inflight = 0, tierShown = 0, wanted = new Set();   // wanted = the capped tile list of the last camera
let loadNow = {}, labelPool = [], drawn = 0, tunnels = 0, bridges = 0, live = 0;
const pending = new Map();     // Primitive → { key, tier }: built, geometry still in Cesium's workers (not `ready`)
const zombies = [];            // [{ p, t0 }]: primitives of dropped tiles that were not ready yet — hidden, destroyed once ready
let hover = null, selected = null;   // { t, w }
let densV = null, hovV = null, selV = null, densityTimer = null, labelTimer = null;
const offs = [];               // TWIN event unsubscribers

/* One Cesium Color + one Uint8Array attribute value per (hex, alpha), shared by every way of that style: `cur === v` says "already that colour". */
const styles = new Map();
function style(hex, alpha) { const k = `${hex}:${alpha}`; let s = styles.get(k); if (!s) { const c = C.Color.fromCssColorString(hex).withAlpha(alpha); s = { c, v: C.ColorGeometryInstanceAttribute.toValue(c) }; styles.set(k, s); } return s; }
const styleOf = c => STYLE[c] || ["#a3adba", 0.7, 1.2];
const classLabel = c => ({ motorway: "Expressway", motorway_link: "Expressway slip road", trunk: "Major road", trunk_link: "Major road link", primary: "Primary road", primary_link: "Primary link", secondary: "Secondary road", secondary_link: "Secondary link", tertiary: "Tertiary road", tertiary_link: "Tertiary link", residential: "Residential street", unclassified: "Minor road", living_street: "Living street", service: "Service road", busway: "Busway", pedestrian: "Pedestrian street", footway: "Footway", cycleway: "Cycleway", path: "Path", steps: "Steps" }[c] || title(c));
/* Heights above the ellipsoid (unchanged): surface ways 0.4 m up so they sit on the basemap, bridges +6 m (layer×6 from layer 2), tunnels at depth. */
function heightOf(r) {
  if (r.tn) { const d = tunnelDepth.get(r.i); if (typeof d === "number") return d; const ly = +r.ly || 0; return ly < 0 ? ly * 10 : -10; }
  if (r.br) { const ly = +r.ly || 0; return ly >= 2 ? ly * 6 : 6; }
  return 0.4;
}

let tileIndex = null;          // keys of roads/index.json: tiles that exist on the server (sea cells are not fetched)
/* ---------- tiles ---------- */
function ensureTile(key) {
  if (tileIndex && !tileIndex.has(key)) return;
  if (tiles.has(key) || loading.has(key)) return; loading.add(key); queue.push(key); pump();
}
const blankTile = doc => ({ doc, prims: [null, null, null], built: [false, false, false], ways: new Map(), order: [[], [], []] });
function pump() {
  while (inflight < (cfg.maxConcurrentFetch || 4) && queue.length) {
    const key = queue.shift(); if (!wanted.has(key)) { loading.delete(key); continue; }
    inflight++;
    T.data.json(`${cfg.paths.roads}/${key}.json`).then(doc => { if (!wanted.has(key)) return; tiles.set(key, blankTile(doc)); buildTiers(key); })   // camera moved on while in flight → not built (T.data.json memoises the fetch)
      .catch(e => { if (!/404/.test(e.message)) console.warn("[twin] roads tile", key, e.message); if (!wanted.has(key)) return; const t = blankTile(null); t.built = [true, true, true]; tiles.set(key, t); })
      .finally(() => { inflight--; loading.delete(key); pump(); });
  }
}
function buildTiers(key) {
  const t = tiles.get(key); if (!t?.doc) return;
  for (let tier = 0; tier <= tierShown; tier++) if (!t.built[tier]) buildTier(key, t, tier);
}
/* One Primitive per tile per tier: every way of the tier whose first vertex lies in this tile (features crossing tiles are written
   into every tile they touch — the first-vertex rule draws each exactly once). Built only when the band needs the tier. */
function buildTier(key, t, tier) {
  t.built[tier] = true; const doc = t.doc, o = doc.o, [tx, ty] = key.split("_").map(Number), rect = T.geo.tileRect(tx, ty);
  const inst = [], order = t.order[tier]; let n = 0;
  for (const r of doc.r || []) {
    if (!r.p || r.p.length < 4 || TIER(r.c) !== tier) continue;
    const lon0 = o[0] + r.p[0] * 1e-6, lat0 = o[1] + r.p[1] * 1e-6;
    if (!(lon0 >= rect[0] && lon0 < rect[2] && lat0 >= rect[1] && lat0 < rect[3])) continue;    // drawn by the tile holding the first vertex
    const h = heightOf(r), flat = T.geo.decode(o, r.p), hs = new Array(flat.length / 2 * 3); let lenM = 0;
    for (let i = 0, j = 0; i < flat.length; i += 2, j += 3) { hs[j] = flat[i]; hs[j + 1] = flat[i + 1]; hs[j + 2] = h; if (i) lenM += distM(flat[i - 2], flat[i - 1], flat[i], flat[i + 1]); }
    let positions; try { positions = C.Cartesian3.fromDegreesArrayHeights(hs); } catch { continue; }
    const [hex, alpha, width] = styleOf(r.c), base = style(hex, r.tn ? alpha * 0.7 : alpha);   // tunnels: translucent and a little thinner
    const id = { module: "roads", key: r.i, tile: key, tier, tip: r.n ? `${r.n}${r.ref ? ` (${r.ref})` : ""}` : (r.ref || classLabel(r.c)) };
    inst.push(new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions, width: r.tn ? Math.max(1, width - 0.5) : width, arcType: C.ArcType.NONE, vertexFormat: C.PolylineColorAppearance.VERTEX_FORMAT }),
      attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(base.c) }, id }));
    const w = { r, id, tier, lenKm: lenM / 1000, lk: r.i.replace(/^w/, ""), mid: [flat[flat.length >> 1 & ~1], flat[(flat.length >> 1 & ~1) + 1]], base, cur: base.v };
    t.ways.set(r.i, w); order.push(w); n++; if (r.tn) tunnels++; if (r.br) bridges++;
  }
  drawn += n;
  if (inst.length) {
    const p = new C.Primitive({ geometryInstances: inst, appearance: new C.PolylineColorAppearance({ translucent: true }), asynchronous: true, allowPicking: true, releaseGeometryInstances: true, show: visible && tier <= tierShown });
    root.add(p); t.prims[tier] = p; live++; pending.set(p, { key, tier });   // colours (density) are applied once the workers report `ready` — see settle()
  }
  if (lastCam && tier < 2) scheduleLabels();
}
function scheduleLabels() { if (labelTimer) return; labelTimer = setTimeout(() => { labelTimer = null; if (lastCam) updateLabels(lastCam); }, 250); }
function retire(p) { live--; try { root.remove(p); } catch (e) { console.warn("[twin] roads primitive", e.message); } }
function dropTile(key) {
  const t = tiles.get(key); if (!t) return;
  if (hover?.t === t) hover = null; if (selected?.t === t) selected = null;
  for (const p of t.prims) if (p) { pending.delete(p); if (p.ready) retire(p); else { p.show = false; zombies.push({ p, t0: Date.now() }); } }
  drawn -= t.ways.size; for (const w of t.ways.values()) { if (w.r.tn) tunnels--; if (w.r.br) bridges--; } tiles.delete(key);
}
/* Primitives that finished building: apply the pending colours; destroy the parked ones. Cheap when nothing is pending. */
function settle() {
  if (pending.size) for (const [p, { key, tier }] of pending) {
    if (!p.ready) continue; pending.delete(p);
    const t = tiles.get(key); if (!t || t.prims[tier] !== p) { retire(p); continue; }
    if (densityOn && tier < 2) recolourTier(t, tier);
  }
  if (zombies.length) { const now = Date.now(); for (let i = zombies.length - 1; i >= 0; i--) { const z = zombies[i]; if (z.p.ready || now - z.t0 > ZOMBIE_MS) { zombies.splice(i, 1); retire(z.p); } } }
}
function onCamera(cam) {
  lastCam = cam; settle();
  const band = cam.band || (cam.height < 2500 ? "street" : cam.height < 12000 ? "district" : "island");
  const wantList = cam.tiles.slice(0, TILE_CAP[band] ?? 25), want = new Set(wantList); wanted = want;
  tierShown = cam.height < TIER_MAX_H[2] ? 2 : cam.height < TIER_MAX_H[1] ? 1 : 0;
  for (const key of wantList) ensureTile(key);
  for (const [key, t] of tiles) {
    if (!want.has(key)) { const [tx, ty] = key.split("_").map(Number), [cx, cy] = cam.tile.split("_").map(Number); const far = Math.max(Math.abs(tx - cx), Math.abs(ty - cy)) > (band === "street" ? 2 : cam.radius + (cfg.unloadMargin || 2)); if (far) dropTile(key); else for (const p of t.prims) if (p) p.show = false; continue; }
    if (t.doc) { for (let tier = 0; tier < 3; tier++) { if (tier <= tierShown && !t.built[tier]) buildTier(key, t, tier); const p = t.prims[tier]; if (p) p.show = visible && tier <= tierShown; } }
  }
  if (tiles.size > (cfg.maxTilesLoaded || 100)) { const far = [...tiles.keys()].filter(k => !want.has(k)); for (const k of far.slice(0, tiles.size - cfg.maxTilesLoaded)) dropTile(k); }
  updateLabels(cam);
}

/* ---------- labels ---------- */
function updateLabels(cam) {
  if (!labels) return;
  const on = visible && T.state.labels !== false && cam.height < LABEL_MAX_H;
  if (!on) { for (const l of labelPool) l.show = false; return; }
  const seen = new Map();
  for (const t of tiles.values()) for (const w of t.ways.values()) {
    const r = w.r; if (!r.n || w.tier === 2) continue; const d = distM(cam.centre.lon, cam.centre.lat, w.mid[0], w.mid[1]); if (d > LABEL_R) continue;
    const prev = seen.get(r.n); if (!prev || d < prev.d) seen.set(r.n, { d, w });
  }
  const list = [...seen.values()].sort((a, b) => a.d - b.d).slice(0, LABEL_MAX), pal = T.palette();
  for (let i = 0; i < Math.max(list.length, labelPool.length); i++) {
    if (i >= list.length) { if (labelPool[i]) labelPool[i].show = false; continue; }
    const { w } = list[i], h = heightOf(w.r) + 2;
    if (!labelPool[i]) labelPool[i] = labels.add({ font: "12px system-ui, sans-serif", style: C.LabelStyle.FILL_AND_OUTLINE, outlineWidth: 3, pixelOffset: new C.Cartesian2(0, -4), disableDepthTestDistance: Number.POSITIVE_INFINITY, scaleByDistance: new C.NearFarScalar(100, 1, 1500, 0.6), id: { module: "roads", key: w.r.i, tip: w.r.n } });
    const l = labelPool[i]; l.position = C.Cartesian3.fromDegrees(w.mid[0], w.mid[1], h); l.text = w.r.n; l.fillColor = C.Color.fromCssColorString(pal.text || "#e8edf3"); l.outlineColor = C.Color.fromCssColorString(pal.bg || "#0b0d12").withAlpha(0.85); l.id.key = w.r.i; l.id.tip = w.r.n; l.show = true;
  }
}

/* ---------- colours: selection > hover > density bucket > class style; written to the per-instance colour attribute ---------- */
function wantVal(w) {
  if (selected?.w === w) return selV; if (hover?.w === w) return hovV;
  if (densityOn && w.tier < 2) { const now = loadNow[w.lk] || 0; if (!now) return densV[0]; const perKm = now / Math.max(0.05, w.lenKm); return densV[perKm < 3 ? 1 : perKm < 8 ? 2 : 3]; }
  return w.base.v;
}
function paint(t, w, v) {
  if (w.cur === v) return true; const p = t.prims[w.tier]; if (!p || !p.ready) return false;   // not ready yet: settle() recolours the tier once it is
  let a; try { if (p.isDestroyed()) return false; a = p.getGeometryInstanceAttributes(w.id); } catch { return false; } if (!a) return false;
  a.color = v; w.cur = v; return true;
}
/* In instance order: Cesium's attribute lookup resumes from the last index, so a sequential pass is O(1) per way. */
function recolourTier(t, tier) { for (const w of t.order[tier]) paint(t, w, wantVal(w)); }
function recolourAll() { for (const t of tiles.values()) for (let tier = 0; tier < 2; tier++) if (t.prims[tier]?.ready) recolourTier(t, tier); }
/* Density repaints are batched: at most one pass per 250 ms (the sim reports every 5 s; the toggle repaints at once). */
function scheduleDensity() { if (densityTimer) return; densityTimer = setTimeout(() => { densityTimer = null; recolourAll(); }, 250); }
function setDensity(on) { densityOn = !!on; if (densityTimer) { clearTimeout(densityTimer); densityTimer = null; } recolourAll(); syncToggle(); }

/* ---------- hover + selection ---------- */
function wayOf(id) {
  if (!id?.key) return null;
  let t = id.tile ? tiles.get(id.tile) : null, w = t?.ways.get(id.key);
  if (!w) for (const tt of tiles.values()) { w = tt.ways.get(id.key); if (w) { t = tt; break; } }   // label ids carry no tile
  return w ? { t, w } : null;
}
function setHover(picked) {
  const id = picked?.id?.module === "roads" ? picked.id : null;
  if (hover && id && hover.w.r.i === id.key) return;
  const prev = hover; hover = null; if (prev) paint(prev.t, prev.w, wantVal(prev.w));
  const hit = id && wayOf(id); if (!hit || selected?.w === hit.w) return;
  hover = hit; paint(hit.t, hit.w, hovV);
}
function setSelected(id) {
  const prev = selected; selected = null; if (prev) paint(prev.t, prev.w, wantVal(prev.w));
  const hit = id && wayOf(id); if (!hit) return;
  if (hover?.w === hit.w) hover = null;
  selected = hit; paint(hit.t, hit.w, selV);
}

/* ---------- card ---------- */
function pick(picked) {
  if (!picked?.id || picked.id.module !== "roads") return undefined;
  const hit = wayOf(picked.id); if (!hit) return undefined;
  const w = hit.w, r = w.r, veh = T.modules.get("vehicles"), load = veh?.loadOn ? veh.loadOn(r.i) : null, h = heightOf(r);
  const rows = [["Ref", r.ref], ["Class", classLabel(r.c)], ["Lanes", r.l], ["Max speed", r.ms ? `${r.ms} km/h` : `default ${DEFAULT_SPEED[r.c] || 50} km/h`], ["One-way", r.ow ? "yes" : "no"],
    r.tn ? ["Tunnel", `${h} m${tunnelDepth.has(r.i) ? " (road_tunnels.json)" : " (layer default)"}`] : null, r.br ? ["Bridge", `+${h} m${r.ly ? ` · layer ${r.ly}` : ""}`] : null, r.j ? ["Junction", r.j] : null, r.dest ? ["Exit sign", r.dest] : null,
    ["OSM id", `<a href="https://www.openstreetmap.org/${r.i.startsWith("r") ? "relation" : "way"}/${esc(r.i.replace(/^[wr]/, ""))}" target="_blank" rel="noopener">${esc(r.i)}</a>`, { html: true }],
    ["Live speed band", "needs LTA DataMall key (phase 2)"], ["Length (drawn)", `${w.lenKm < 1 ? `${Math.round(w.lenKm * 1000)} m` : `${w.lenKm.toFixed(1)} km`}`]];
  const sim = load ? [["Vehicles on this way now", `${load.now} (SIM)`], ["Flow", `${load.perMin} entries/min over the last 60 s (SIM)`], ["Density", `${(load.now / Math.max(0.05, w.lenKm)).toFixed(1)} per km (SIM)`]] : [["Simulated traffic", "traffic sim not loaded"]];
  return { title: r.n || r.ref || classLabel(r.c), subtitle: `${classLabel(r.c)}${r.n && r.ref ? ` · ${r.ref}` : ""}`, badges: [{ text: "OSM", kind: "osm" }].concat(r.tn || r.br ? [{ text: r.tn ? "tunnel" : "bridge", kind: "" }] : []), rows,
    sections: [{ id: "sim", title: "Simulated traffic load", badge: { text: "sim", kind: "sim" }, rows: sim, html: `<p class="tw-note">Synthetic vehicles from the traffic simulation; real counts need the LTA DataMall speed-band feed.</p>` }],
    actions: [{ label: densityOn ? "Density colours off" : "Traffic density colours", run() { setDensity(!densityOn); syncToggle(); } }], source: "OpenStreetMap contributors (ODbL)" };
}

/* ---------- row control ---------- */
let toggle = null;
function syncToggle() { if (toggle) toggle.checked = densityOn; }
function addRowControl() {
  const row = mod._row; if (!row || toggle) return;
  const lab = document.createElement("label"); lab.className = "row"; lab.style.cssText = "padding-left:21px;font-size:11.5px;color:var(--muted)"; lab.innerHTML = `<input type="checkbox"> Traffic density (sim colours) <span class="tw-b sim">sim</span>`;
  toggle = lab.querySelector("input"); toggle.addEventListener("change", e => setDensity(e.target.checked)); row.appendChild(lab);
}

const mod = {
  id: "roads", label: "Roads (OSM network)", group: "Transport", defaultOn: false,
  provenance: "OpenStreetMap highways (ODbL): class, lanes, speed, one-way; tunnels drawn at depth, bridges at +6 m. Off by default (the basemap shows roads).",
  legend: [["#f5a623", "expressway / major"], ["#e8edf3", "primary · secondary"], ["#a3adba", "residential"], ["#9ec5e8", "foot · cycle"], ["#6f7a86", "service"]], legendKind: "line",
  badges: [{ text: "OSM", kind: "osm" }],
  async init(_T) {
    T = _T; scene = T.scene; root = new C.PrimitiveCollection(); scene.primitives.add(root); labels = scene.primitives.add(new C.LabelCollection({ scene }));
    densV = DENSITY.map(([hex, a]) => style(hex, a).v); hovV = style(HOVER_HEX, 1).v; selV = style(SELECT_HEX, 1).v;
    try { const idx = await T.data.json(`${cfg.paths.roads}/index.json`); tileIndex = new Set(Object.keys(idx?.tiles || {})); } catch { tileIndex = null; }   // no index → fetch every tile as before
    try { const j = await T.data.json(`${cfg.paths.underground}/road_tunnels.json`); for (const f of j.features || []) { const d = f.properties?.depth_m; if (typeof d !== "number") continue; for (const w of f.properties?.way_ids || []) tunnelDepth.set(String(w).startsWith("w") ? String(w) : `w${w}`, d); } } catch { /* optional */ }
    /* No auto-toggle in Underground mode: underground.js draws the road tunnels itself as structures — the owner switches Roads on when wanted. */
    offs.push(
      T.on("sim:load", obj => { loadNow = obj || {}; if (densityOn) scheduleDensity(); }),
      T.on("labels", () => { if (lastCam) updateLabels(lastCam); }),
      T.on("hover", e => setHover(e?.picked)),
      T.on("pick", e => setSelected(e?.module === "roads" && e.picked?.id?.module === "roads" ? e.picked.id : null)),
      T.on("card", card => { if (!card) setSelected(null); }));
    addRowControl();
  },
  setVisible(on) { visible = !!on; for (const t of tiles.values()) for (let tier = 0; tier < 3; tier++) { const p = t.prims[tier]; if (p) p.show = visible && tier <= tierShown; } if (lastCam) updateLabels(lastCam); else if (!visible) for (const l of labelPool) l.show = false; settle(); },
  onCamera, pick,
  tick() { if (pending.size || zombies.length) settle(); },
  setDensity,
  debug: () => { const out = []; for (const t of tiles.values()) for (const w of t.ways.values()) { if (out.length < 5 && w.r.n) out.push(w.r.i); } return out; },
  stats() {
    let shown = 0; for (const t of tiles.values()) for (const p of t.prims) if (p && p.show && p.ready) shown++;
    const lab = labelPool.filter(l => l.show).length;
    return { tiles_loaded: [...tiles.values()].filter(t => t.doc).length, tiles_pending: loading.size, ways_drawn: drawn, tunnels_drawn: tunnels, bridges_drawn: bridges, labels: lab, tier: tierShown, density_on: densityOn ? 1 : 0, tunnel_ways_known: tunnelDepth.size, load_ways: Object.keys(loadNow).length, visible: visible ? 1 : 0, auto_on: 0,
      primitives_live: live, primitives_pending: pending.size, primitives_parked: zombies.length, commands_est: shown + (lab ? 1 : 0) };
  },
  destroy() {
    for (const key of [...tiles.keys()]) dropTile(key); for (const z of zombies) retire(z.p); zombies.length = 0; pending.clear(); hover = selected = null;
    if (labelTimer) { clearTimeout(labelTimer); labelTimer = null; } if (densityTimer) { clearTimeout(densityTimer); densityTimer = null; }
    for (const off of offs) { try { off?.(); } catch { /* main.js returns an unsubscriber */ } } offs.length = 0;
    scene.primitives.remove(root); scene.primitives.remove(labels); labelPool = []; root = labels = null;
  },
};
export default mod;
