/* Singapore twin — road network (lane S1). OSM badge: polylines from roads/{tx}_{ty}.json (CONTRACT §3.2) for the tiles in view,
   width/colour by class, tunnels (tn=1) at depth (underground/road_tunnels.json by way id, else layer×−10), bridges at +6 m.
   OFF by default in orbit (the basemap already draws roads) and AUTO-ON in underground mode. Name labels within 600 m.
   "Traffic density" sub-toggle colours ways by the simulated load from vehicles.js (TWIN "sim:load", SIM). */
import cfg from "./config.js?v=3";
import { esc, distM, title, LRU } from "./util.js?v=3";

const C = window.Cesium;
const DEFAULT_SPEED = { motorway: 90, motorway_link: 60, trunk: 70, trunk_link: 50, primary: 60, secondary: 50, tertiary: 50, residential: 40, service: 20, living_street: 30, unclassified: 50, busway: 50 };
const TIER = c => /^(motorway|trunk|primary|secondary)/.test(c) ? 0 : /^(tertiary|residential|unclassified|living_street|busway)/.test(c) ? 1 : 2;
const DOTTED = new Set(["footway", "cycleway", "path", "steps", "pedestrian"]);
const STYLE = {   // [hex, alpha, width px]
  motorway: ["#f5a623", 1, 4], motorway_link: ["#f5a623", 0.9, 2.5], trunk: ["#f2b544", 1, 3.5], trunk_link: ["#f2b544", 0.9, 2.2],
  primary: ["#e8edf3", 0.95, 3], primary_link: ["#e8edf3", 0.8, 2], secondary: ["#d3dae3", 0.9, 2.5], secondary_link: ["#d3dae3", 0.75, 1.8],
  tertiary: ["#b9c2cd", 0.9, 2], tertiary_link: ["#b9c2cd", 0.7, 1.5], residential: ["#a3adba", 0.85, 1.5], unclassified: ["#a3adba", 0.8, 1.5], living_street: ["#a3adba", 0.7, 1.3],
  service: ["#6f7a86", 0.45, 1], busway: ["#5fb37a", 0.9, 2], pedestrian: ["#9ec5e8", 0.7, 1.5], footway: ["#9ec5e8", 0.75, 1.2], cycleway: ["#7fd0a8", 0.8, 1.2], path: ["#9ec5e8", 0.6, 1], steps: ["#9ec5e8", 0.6, 1.5],
};
const TIER_MAX_H = [Infinity, 8000, 2500];        // tier shown while camera height < this
const LABEL_R = 600, LABEL_MAX = 40, LABEL_MAX_H = 1500;
const DENSITY = [["#4b5563", 0.55], ["#3fae6a", 0.95], ["#f2c531", 1], ["#ef3340", 1]];  // per-km buckets: 0 · <3 · <8 · ≥8 vehicles/km

let T, scene, root, labels, visible = false, lastCam = null, tunnelDepth = new Map(), autoOn = false, densityOn = false;
const tiles = new Map();       // key → { tiers: [PolylineCollection|null ×3], doc, ways: Map(id → {r, pl, lenKm, tier}), built:[bool×3] }
const loading = new Set(); let queue = [], inflight = 0, tierShown = 0;
let loadNow = {}, loadT = 0, labelPool = [], matCache = new Map(), drawn = 0, tunnels = 0, bridges = 0;

const mat = (hex, alpha, dotted) => {
  const k = `${hex}:${alpha}:${dotted ? 1 : 0}`; if (matCache.has(k)) return matCache.get(k);
  const color = C.Color.fromCssColorString(hex).withAlpha(alpha);
  const m = dotted ? C.Material.fromType("PolylineDash", { color, gapColor: C.Color.TRANSPARENT, dashLength: 10 }) : C.Material.fromType("Color", { color });
  matCache.set(k, m); return m;
};
const styleOf = c => STYLE[c] || ["#a3adba", 0.7, 1.2];
const classLabel = c => ({ motorway: "Expressway", motorway_link: "Expressway slip road", trunk: "Major road", trunk_link: "Major road link", primary: "Primary road", primary_link: "Primary link", secondary: "Secondary road", secondary_link: "Secondary link", tertiary: "Tertiary road", tertiary_link: "Tertiary link", residential: "Residential street", unclassified: "Minor road", living_street: "Living street", service: "Service road", busway: "Busway", pedestrian: "Pedestrian street", footway: "Footway", cycleway: "Cycleway", path: "Path", steps: "Steps" }[c] || title(c));
function heightOf(r) {
  if (r.tn) { const d = tunnelDepth.get(r.i); if (typeof d === "number") return d; const ly = +r.ly || 0; return ly < 0 ? ly * 10 : -10; }
  if (r.br) { const ly = +r.ly || 0; return ly >= 2 ? ly * 6 : 6; }
  return 0.4;
}

/* ---------- tiles ---------- */
function ensureTile(key) {
  if (tiles.has(key) || loading.has(key)) return; loading.add(key); queue.push(key); pump();
}
function pump() {
  while (inflight < (cfg.maxConcurrentFetch || 4) && queue.length) {
    const key = queue.shift(); if (!lastCam?.tiles.includes(key)) { loading.delete(key); continue; }
    inflight++;
    T.data.json(`${cfg.paths.roads}/${key}.json`).then(doc => { tiles.set(key, { doc, tiers: [null, null, null], ways: new Map(), built: [false, false, false] }); buildTiers(key); })
      .catch(e => { if (!/404/.test(e.message)) console.warn("[twin] roads tile", key, e.message); tiles.set(key, { doc: null, tiers: [null, null, null], ways: new Map(), built: [true, true, true] }); })
      .finally(() => { inflight--; loading.delete(key); pump(); });
  }
}
function buildTiers(key) {
  const t = tiles.get(key); if (!t?.doc) return;
  for (let tier = 0; tier <= tierShown; tier++) if (!t.built[tier]) buildTier(key, t, tier);
}
function buildTier(key, t, tier) {
  t.built[tier] = true; const doc = t.doc, o = doc.o, [tx, ty] = key.split("_").map(Number), rect = T.geo.tileRect(tx, ty);
  const col = new C.PolylineCollection(); let n = 0; const items = [];
  for (const r of doc.r || []) {
    if (!r.p || r.p.length < 4 || TIER(r.c) !== tier) continue;
    const lon0 = o[0] + r.p[0] * 1e-6, lat0 = o[1] + r.p[1] * 1e-6;
    if (!(lon0 >= rect[0] && lon0 < rect[2] && lat0 >= rect[1] && lat0 < rect[3])) continue;    // drawn by the tile holding the first vertex
    const h = heightOf(r), flat = T.geo.decode(o, r.p), hs = new Array(flat.length / 2 * 3); let lenM = 0;
    for (let i = 0, j = 0; i < flat.length; i += 2, j += 3) { hs[j] = flat[i]; hs[j + 1] = flat[i + 1]; hs[j + 2] = h; if (i) lenM += distM(flat[i - 2], flat[i - 1], flat[i], flat[i + 1]); }
    const [hex, alpha, width] = styleOf(r.c), dotted = DOTTED.has(r.c);
    let positions; try { positions = C.Cartesian3.fromDegreesArrayHeights(hs); } catch { continue; }
    const id = { module: "roads", key: r.i, tile: key, tip: r.n ? `${r.n}${r.ref ? ` (${r.ref})` : ""}` : (r.ref || classLabel(r.c)) };
    const a = r.tn ? alpha * 0.7 : alpha;
    items.push({ r, positions, width: r.tn ? Math.max(1, width - 0.5) : width, mk: `${hex}:${a}:${dotted ? 1 : 0}`, m: mat(hex, a, dotted), id, lenM, flat, base: [hex, alpha, dotted] });
  }
  /* Cesium's PolylineCollection starts a new draw command whenever the material object changes between consecutively
     added polylines: added in file order the ways of one tile produced ~1 command each (12,000 commands and 150–270 ms
     of CPU per frame at the street view, 2026-12-24). Grouped by style a tile's tier costs one command per style. */
  items.sort((x, y) => (x.mk < y.mk ? -1 : x.mk > y.mk ? 1 : 0));
  for (const it of items) {
    const pl = col.add({ positions: it.positions, width: it.width, material: it.m, id: it.id, show: true });
    const flat = it.flat; t.ways.set(it.r.i, { r: it.r, pl, lenKm: it.lenM / 1000, tier, mid: [flat[flat.length >> 1 & ~1], flat[(flat.length >> 1 & ~1) + 1]], base: it.base });
    n++; if (it.r.tn) tunnels++; if (it.r.br) bridges++;
  }
  col.show = visible; root.add(col); t.tiers[tier] = col; drawn += n;
  if (densityOn && tier < 2) applyDensity(t);
  if (lastCam && tier < 2) scheduleLabels();
}
let labelTimer = null;
function scheduleLabels() { if (labelTimer) return; labelTimer = setTimeout(() => { labelTimer = null; if (lastCam) updateLabels(lastCam); }, 250); }
function dropTile(key) {
  const t = tiles.get(key); if (!t) return; for (const col of t.tiers) if (col) root.remove(col);
  drawn -= t.ways.size; for (const w of t.ways.values()) { if (w.r.tn) tunnels--; if (w.r.br) bridges--; } tiles.delete(key);
}
const TILE_CAP = { street: 9, district: 25, island: 0 };   // nearest grid cells drawn per band (cam.tiles is sorted nearest first)
function onCamera(cam) {
  lastCam = cam;
  const band = cam.band || (cam.height < 2500 ? "street" : cam.height < 12000 ? "district" : "island");
  const wantList = cam.tiles.slice(0, TILE_CAP[band] ?? 25), want = new Set(wantList);
  tierShown = cam.height < TIER_MAX_H[2] ? 2 : cam.height < TIER_MAX_H[1] ? 1 : 0;
  for (const key of wantList) ensureTile(key);
  for (const [key, t] of tiles) {
    if (!want.has(key)) { const [tx, ty] = key.split("_").map(Number), [cx, cy] = cam.tile.split("_").map(Number); const far = Math.max(Math.abs(tx - cx), Math.abs(ty - cy)) > (band === "street" ? 2 : cam.radius + (cfg.unloadMargin || 2)); if (far) dropTile(key); else for (const col of t.tiers) if (col) col.show = false; continue; }
    if (t.doc) { for (let tier = 0; tier < 3; tier++) { if (tier <= tierShown && !t.built[tier]) buildTier(key, t, tier); if (t.tiers[tier]) t.tiers[tier].show = visible && tier <= tierShown; } }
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

/* ---------- traffic density (SIM) ---------- */
function bucketOf(way) { const now = loadNow[way.r.i.replace(/^w/, "")] || 0; if (!now) return 0; const perKm = now / Math.max(0.05, way.lenKm); return perKm < 3 ? 1 : perKm < 8 ? 2 : 3; }
function applyDensity(t) {
  for (const w of t.ways.values()) {
    if (w.tier === 2) continue;
    if (!densityOn) { if (w.bucket !== undefined) { w.pl.material = mat(w.base[0], w.base[1], w.base[2]); w.bucket = undefined; } continue; }
    const b = bucketOf(w); if (b === w.bucket) continue; w.bucket = b; const [hex, alpha] = DENSITY[b]; w.pl.material = mat(hex, alpha, false);
  }
}
function setDensity(on) { densityOn = !!on; for (const t of tiles.values()) applyDensity(t); syncToggle(); }

/* ---------- card ---------- */
function pick(picked) {
  if (!picked?.id || picked.id.module !== "roads") return undefined;
  let w = null; for (const t of tiles.values()) { w = t.ways.get(picked.id.key); if (w) break; } if (!w) return undefined;
  const r = w.r, veh = T.modules.get("vehicles"), load = veh?.loadOn ? veh.loadOn(r.i) : null, h = heightOf(r);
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
  provenance: "OpenStreetMap highways (ODbL): class, lanes, speed, one-way; tunnels drawn at depth, bridges at +6 m. Off in orbit (the basemap shows roads), on underground.",
  legend: [["#f5a623", "expressway / major"], ["#e8edf3", "primary · secondary"], ["#a3adba", "residential"], ["#9ec5e8", "foot · cycle (dotted)"], ["#6f7a86", "service"]], legendKind: "line",
  badges: [{ text: "OSM", kind: "osm" }],
  async init(_T) {
    T = _T; scene = T.scene; root = new C.PrimitiveCollection(); scene.primitives.add(root); labels = scene.primitives.add(new C.LabelCollection({ scene }));
    try { const j = await T.data.json(`${cfg.paths.underground}/road_tunnels.json`); for (const f of j.features || []) { const d = f.properties?.depth_m; if (typeof d !== "number") continue; for (const w of f.properties?.way_ids || []) tunnelDepth.set(String(w).startsWith("w") ? String(w) : `w${w}`, d); } } catch { /* optional */ }
    T.on("underground", on => {
      if (on && !T.layer.isOn("roads")) { autoOn = true; T.layer.set("roads", true, { persist: false }); T.ui.toast("Roads shown for the underground view"); }
      else if (!on && autoOn) { autoOn = false; T.layer.set("roads", false, { persist: false }); }
    });
    T.on("sim:load", obj => { loadNow = obj || {}; loadT = Date.now(); if (densityOn) for (const t of tiles.values()) applyDensity(t); });
    T.on("labels", () => { if (lastCam) updateLabels(lastCam); });
    addRowControl();
    if (T.state.underground && !T.layer.isOn("roads")) { autoOn = true; T.layer.set("roads", true, { persist: false }); }
  },
  setVisible(on) { visible = on; for (const t of tiles.values()) for (let tier = 0; tier < 3; tier++) if (t.tiers[tier]) t.tiers[tier].show = on && tier <= tierShown; if (lastCam) updateLabels(lastCam); else if (!on) for (const l of labelPool) l.show = false; },
  onCamera, pick,
  setDensity,
  debug: () => { const out = []; for (const t of tiles.values()) for (const w of t.ways.values()) { if (out.length < 5 && w.r.n) out.push(w.r.i); } return out; },
  stats() { return { tiles_loaded: [...tiles.values()].filter(t => t.doc).length, tiles_pending: loading.size, ways_drawn: drawn, tunnels_drawn: tunnels, bridges_drawn: bridges, labels: labelPool.filter(l => l.show).length, tier: tierShown, density_on: densityOn ? 1 : 0, tunnel_ways_known: tunnelDepth.size, load_ways: Object.keys(loadNow).length, visible: visible ? 1 : 0, auto_on: autoOn ? 1 : 0 }; },
  destroy() { for (const key of [...tiles.keys()]) dropTile(key); scene.primitives.remove(root); scene.primitives.remove(labels); },
};
export default mod;
