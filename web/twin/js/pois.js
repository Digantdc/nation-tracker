/* Singapore twin — places module (lane P1). Official points of interest (police, fire, hospitals, polyclinics, schools,
   government, embassies, courts, hawker centres, libraries, community clubs, attractions, monuments, museums, checkpoints,
   military…) from pois/pois.json (lane E2: official records first, then OpenStreetMap items that have no official twin),
   heritage sites from heritage/sites.json, conservation-area outlines from heritage/conservation_areas.json. Until E2's
   files exist the module shows data/twin/osm_pois.json (OpenStreetMap only, badge OSM) and says so in its layer row.
   Rendering by camera band (cam.band from main.js; height thresholds are the fallback when it is missing):
   · island (≥ 12 km): ONE count chip per planning area (every switched-on place, glyph + colour of the biggest group), no pins;
   · district (2.5–12 km): up to THREE chips per planning area (largest groups, one row), pins only once the camera is below 3 km;
   · street (< 2.5 km): pins — canvas glyph + category colour in one BillboardCollection, but only the items inside the view
     rectangle (quantised to the 0.02° grid plus one cell of margin, clamped to ±0.05° around the camera) have .show = true;
     that pass runs in onCamera only when the cell box or the band changed. Name labels within 650 m of the view centre
     below 1,600 m. Every billboard exists once (built in chunks at load, hidden above 3 km); nothing is created per frame.
   Both chip sets are built once per category change and switched by LabelCollection.show, so a band change costs nothing.
   Ground (TERRAIN CONTRACT): pins, name labels and chips stand on the served height grid + their own offset (PIN_Z / CHIP_Z); the
   module never assumes the grid is a surface or a bare-earth model — T.terrain.bare says which, the layer row and every card repeat
   it. Positions are seated at build and re-seated when the grid changes (a "terrain" event, or a different terrainStamp() seen on a
   camera step); the "ground" section below says where T.geo.groundHeight's rendered-mesh correction is applied. */
import cfg from "./config.js?v=5";
import { esc, title, fmtNum, distM, bearing, offsetM, pointInRing, bboxOf, ringCentroid } from "./util.js?v=5";
import * as K from "./icons.js?v=5";

const C = window.Cesium;
const PIN_H = 3000, PIN_REACH = 0.05, PIN_FAR = 9000, LABEL_H = 1600, LABEL_R = 650, LABEL_MAX = 120, BUILD_CHUNK = 3000;
const PIN_Z = 1.5, CHIP_Z = 20, SEAT_CHUNK = 2500;   // metres above local ground: pin tip (+ its name label) · cluster chip; pins re-seated per SEAT_CHUNK slice
const CELL = cfg.grid?.cell || 0.02, STREET_H = cfg.lod?.streetH ?? 2500, ISLAND_H = cfg.lod?.islandH ?? 12000;
const CHIP_FONT = "700 11px system-ui, -apple-system, 'Segoe UI', sans-serif", CHIP_FONT_ISLAND = "700 12px system-ui, -apple-system, 'Segoe UI', sans-serif";
const OPTS_KEY = "sgtwin-pois-cats";
const DEFAULT_ON = new Set(["police", "fire", "hospital", "polyclinic", "school", "government", "embassy", "court", "hawker", "library", "community_club", "attraction", "monument", "museum", "checkpoint", "military", "heritage"]);
/* cat → [label, glyph, colour, group] — overridden by pois/categories.json fields (label|name, icon|glyph, colour|color, group) when present */
const CAT = {
  police: ["Police", "🚓", "#1f5fbf", "safety"], fire: ["Fire station", "🚒", "#d63b3b", "safety"], checkpoint: ["Checkpoint", "🛂", "#7a4ea6", "safety"], military: ["Military", "🪖", "#5c6b3d", "safety"],
  hospital: ["Hospital", "🏥", "#e0457b", "health"], polyclinic: ["Polyclinic", "➕", "#d9607f", "health"], clinic: ["Clinic", "🩺", "#e08aa0", "health"],
  school: ["School", "🏫", "#d99a1e", "education"], university: ["University", "🎓", "#b8860b", "education"], library: ["Library", "📚", "#8a6d3b", "education"],
  government: ["Government", "🏛", "#2b7a78", "civic"], embassy: ["Embassy", "🏳", "#3a8f8c", "civic"], court: ["Court", "⚖", "#2f6f6d", "civic"], community_club: ["Community club", "🤝", "#4c9a8f", "civic"],
  hawker: ["Hawker centre", "🍜", "#e67e22", "food"], mall: ["Mall", "🛍", "#c0699a", "retail"], hotel: ["Hotel", "🛏", "#8e6bb8", "retail"],
  attraction: ["Attraction", "★", "#f0a832", "culture"], monument: ["Monument", "🗿", "#a0744f", "culture"], museum: ["Museum", "🏺", "#9c5b2b", "culture"], heritage: ["Heritage site", "📜", "#b5651d", "culture"],
  worship: ["Place of worship", "⛩", "#a855f7", "worship"], sports: ["Sports", "⚽", "#22a06b", "sports"], office: ["Office", "🏢", "#6b7a90", "office"], transport: ["Transport", "🚏", "#0d8fa8", "transport"],
  preschool: ["Pre-school", "🧒", "#e9a23b", "education"], other: ["Other", "•", "#7b8794", "other"],
};
/* icon NAMES used by pois/categories.json → glyphs drawn on the pins */
const ICONS = { bag: "🛍", bed: "🛏", book: "📚", briefcase: "💼", building: "🏢", bus: "🚏", checkpoint: "🛂", child: "🧒", cross: "➕", dumbbell: "🏋", flag: "🏳", flame: "🚒", graduation: "🎓", hospital: "🏥", military: "🪖",
  monument: "🗿", museum: "🏺", pray: "🙏", school: "🏫", shield: "🚓", star: "★", stethoscope: "🩺", users: "🤝", utensils: "🍜", scroll: "📜", landmark: "🏛", court: "⚖" };
const GROUPS = { safety: ["Safety", "#1f5fbf"], health: ["Health", "#e0457b"], education: ["Education", "#d99a1e"], civic: ["Civic", "#2b7a78"], food: ["Food", "#e67e22"], retail: ["Retail & hotels", "#8e6bb8"],
  culture: ["Culture & heritage", "#f0a832"], worship: ["Worship", "#a855f7"], sports: ["Sports", "#22a06b"], office: ["Offices", "#6b7a90"], transport: ["Transport", "#0d8fa8"], other: ["Other", "#7b8794"] };

let T, scene, prims, bb, nameLabels, chipsIsland, chipsDistrict, panel, lastCam = null, visible = true, band = "island", stopWatch = null, loading = null, lastLabelKey = "", destroyed = false;
let pinKey = "", pinsDrawn = 0, officialN = 0, buildGen = 0;
let GZ = null, GM = null, seatedN = 0, reseats = 0, seatGen = 0, building = 0, groundStamp = "";   // ground per item (m) · 1 = mesh-corrected · pins seated in the last pass · re-seat passes · re-seat generation · buildGen of a build in progress · grid the positions stand on
const chipGround = new Map();   // planning area → ground at its chip centroid (cleared whenever the grid changes)
let N = 0, LON = null, LAT = null, CATI = null, BILL = [], CATS = [], onFlag = null;   // parallel arrays over items, built once per load: the per-camera passes read these, never the mixed-shape item objects
const labelById = new Map();   // item index → name Label on screen (diffed on each camera step, not rebuilt)
let PIN_SBD, PIN_DDC, CHIP_SBD, CHIP_PAD, LBL_OFF, LBL_SBD, SCRATCH3;   // shared immutable Cesium option objects (created in init; Billboard/Label keep them by reference)
const have = { pois: false, categories: false, heritage: false, conservation: false };
let items = [], PA = null, paPending = null, catDoc = null, consDoc = null;
const cats = new Map();       // cat → {label, glyph, colour, group, on, n}
const P = {};
const saved = (() => { try { return JSON.parse(localStorage.getItem(OPTS_KEY) || "{}"); } catch { return {}; } })();
const saveOpts = () => { try { const o = {}; for (const [k, c] of cats) o[k] = c.on; o._cons = consOn; localStorage.setItem(OPTS_KEY, JSON.stringify(o)); } catch {} };
let consOn = saved._cons !== false;

/* ---------- ground ---------- */
/* TERRAIN CONTRACT: everything stands on the served height grid + its own offset; the module never assumes the grid is a surface or
   a bare-earth model (T.terrain.bare says which). Mass seating — every pin at build, and again whenever the grid changes — reads
   T.terrain.heightAt, the grid T.geo.groundHeight itself stands on. groundHeight's rendered-mesh correction is a globe pick that scans
   every triangle of a tile (≈ 0.4 ms a call; 10.6k pins = seconds, the densest pin box alone holds 4.6k), so it is applied where it
   can be seen and afforded: each labelled pin once, as its name label appears (a handful per camera step, ≤ LABEL_MAX), the ≤ 60
   cluster-chip centroids (cached per grid), card rows and camera targets. Below 3 km the globe is rendered from the same grid at
   ≤ 19 m sample spacing, so grid and mesh agree to well under a metre there. */
const gridAt = (lon, lat) => { try { const f = T?.terrain?.heightAt; if (typeof f !== "function") return 0; const g = f(lon, lat); return Number.isFinite(g) ? g : 0; } catch { return 0; } };
const ground = (lon, lat) => { try { if (typeof T?.geo?.groundHeight !== "function") return gridAt(lon, lat); const g = T.geo.groundHeight(lon, lat); return Number.isFinite(g) ? g : gridAt(lon, lat); } catch { return gridAt(lon, lat); } };
const bareGrid = () => { const t = T?.terrain; return !!t && (t.bare === true || /bare/i.test(String(t.meta?.model || t.model || ""))); };
const terrainStamp = () => { const t = T?.terrain; return t ? `${bareGrid() ? "bare" : "surface"}|${t.built || t.meta?.built || ""}|${t.kind || ""}|${t.meta?.w || ""}x${t.meta?.h || ""}` : "none"; };
const groundWord = () => !T?.terrain ? "no DEM — ellipsoid 0 m" : bareGrid() ? "bare-earth est." : "surface DEM (est.; may read rooftops / canopy)";
/* seat pin i at ground g (+ PIN_Z); mesh = g came from T.geo.groundHeight (rendered mesh where a fine tile exists) */
function seatPin(i, g, mesh) { const b = BILL[i]; if (b === null) return; GZ[i] = g; GM[i] = mesh ? 1 : 0; b.position = C.Cartesian3.fromDegrees(LON[i], LAT[i], g + PIN_Z, undefined, SCRATCH3); }
function chipGroundAt(pa, c) { let g = chipGround.get(pa); if (g === undefined) { g = ground(c[0], c[1]); chipGround.set(pa, g); } return g; }
/* Re-seat every pin on the current grid in SEAT_CHUNK slices, then the chips (fresh centroid ground) and the name labels (re-added at
   the new positions, each pin mesh-corrected again as its label appears). Skipped while a build runs: build() seats as it creates and
   re-seats at its end if the grid changed meanwhile. */
async function seatAll(why) {
  if (destroyed || building || !N) return;
  const gen = ++seatGen, bgen = buildGen; groundStamp = terrainStamp(); chipGround.clear(); clearNameLabels();
  let n = 0;
  for (let i = 0; i < N; i++) {
    if (destroyed || gen !== seatGen || bgen !== buildGen) return;
    if (BILL[i] === null) continue; seatPin(i, gridAt(LON[i], LAT[i]), false); n++;
    if ((i + 1) % SEAT_CHUNK === 0 && i + 1 < N) await idle();
  }
  seatedN = n; reseats++;
  recluster(); if (lastCam) updateNameLabels(lastCam);
  console.info(`[pois] ${n} pins re-seated on ${groundWord()} (${why})`);
}

/* ---------- loading ---------- */
async function loadAll(fresh) {
  if (destroyed) return; if (loading) return loading;
  loading = (async () => {
    let doc = null;
    try { doc = await K.loadJSON(`${cfg.paths.pois}/pois.json`, { fresh }); have.pois = true; }
    catch { have.pois = false; try { doc = await K.loadJSON("osm_pois.json", { fresh }); } catch (e) { console.warn("[pois] no POI file yet:", e.message); doc = []; } }
    try { catDoc = await K.loadJSON(`${cfg.paths.pois}/categories.json`, { fresh }); have.categories = true; } catch { have.categories = false; catDoc = null; }
    let her = null; try { her = await K.loadJSON("heritage/sites.json", { fresh }); have.heritage = true; } catch { have.heritage = false; }
    try { consDoc = await K.loadJSON("heritage/conservation_areas.json", { fresh }); have.conservation = true; } catch { have.conservation = false; consDoc = null; }
    const list = Array.isArray(doc) ? doc : (doc?.items || doc?.pois || doc?.features?.map(f => ({ ...f.properties, lon: f.geometry?.coordinates?.[0], lat: f.geometry?.coordinates?.[1] })) || []);
    items = list.filter(x => x && x.lon != null && x.lat != null && Number.isFinite(+x.lon) && Number.isFinite(+x.lat)).map((x, i) => ({ ...x, id: x.id || `poi_${i}`, n: x.n || x.name || "", lon: +x.lon, lat: +x.lat, cat: x.cat || "other", official: typeof x.official === "boolean" ? x.official : !/openstreetmap|\bosm\b/i.test(x.src || "") }));   // the pipeline's boolean first (QA H13); the text test only for files without it
    const herList = Array.isArray(her) ? her : her?.sites || her?.items || her?.features?.map(f => ({ ...f.properties, lon: f.geometry?.coordinates?.[0], lat: f.geometry?.coordinates?.[1] })) || [];
    for (const h of herList) if (h && h.lon != null && h.lat != null && Number.isFinite(+h.lon) && Number.isFinite(+h.lat)) items.push({ id: h.id || `her_${items.length}`, n: h.n || h.name || "Heritage site", cat: "heritage", sub: h.kind || "historic_site", lon: +h.lon, lat: +h.lat, a: h.a || null,
      src: h.src || "NHB via data.gov.sg", bld: h.bld || null, photo: h.photo || null, desc: h.desc || null, props: { url: h.url || null, kind: h.kind || null }, official: typeof h.official === "boolean" ? h.official : !/openstreetmap|\bosm\b/i.test(h.src || "") });
    officialN = 0; for (const it of items) if (it.official) officialN++;
    buildCats(); await build(); buildConservation();
    const prevPA = paPending; if (prevPA) prevPA.catch(() => {}).then(() => assignPA()); else assignPA();   // a pass still running for the previous items aborts on the new buildGen; re-run it for these items
    updatePanel();
    console.info(`[pois] ${items.length} places · ${cats.size} categories · official file ${have.pois ? "yes" : "no (OSM fallback)"}`);
  })();
  try { await loading; } finally { loading = null; }
}
function buildCats() {
  const prev = new Map([...cats].map(([k, c]) => [k, c.on]));
  cats.clear();
  const add = (k, def) => { const on = prev.has(k) ? prev.get(k) : (k in saved ? !!saved[k] : DEFAULT_ON.has(k)); cats.set(k, { label: def[0], glyph: def[1], colour: def[2], group: def[3], on, n: 0 }); };
  for (const [k, def] of Object.entries(CAT)) add(k, def);
  const entries = Array.isArray(catDoc) ? catDoc.map(c => [c.cat || c.id || c.key, c]) : Object.entries(catDoc?.cats || catDoc?.categories || catDoc || {});
  for (const [k, c] of entries) { if (!k || !c || typeof c !== "object") continue; const d = CAT[k] || CAT.other; if (!cats.has(k)) add(k, d);
    const e = cats.get(k); e.label = c.label || c.name || e.label; const ic = c.glyph || c.icon; e.glyph = ICONS[ic] || (ic && [...ic].length <= 2 ? ic : null) || e.glyph;
    e.colour = /^#[0-9a-f]{3,8}$/i.test(c.colour || c.color || "") ? (c.colour || c.color) : e.colour; e.group = c.group || e.group; e.official_n = c.official ?? c.n_official ?? null; e.osm_n = c.osm ?? null; }
  for (const it of items) { if (!cats.has(it.cat)) add(it.cat, [title(it.cat.replace(/_/g, " ")), "•", "#7b8794", "other"]); cats.get(it.cat).n++; }
  for (const [k, c] of [...cats]) if (!c.n && !CAT[k]) cats.delete(k);
}

/* ---------- build ---------- */
const idle = () => new Promise(res => setTimeout(res, 0));
/* One billboard per place, all hidden; updatePins() switches .show for the items inside the camera's cell box below PIN_H.
   Built in BUILD_CHUNK slices so the page keeps painting while 11k billboards are created (the collection is hidden
   until the camera drops below 3 km, so Cesium writes its vertex buffers once, on first use). */
async function build() {
  const gen = ++buildGen;
  bb.removeAll(); clearNameLabels(); pinKey = ""; pinsDrawn = 0; bb.show = false;
  CATS = [...cats.values()]; const catIndex = new Map(CATS.map((c, i) => [c, i])); onFlag = new Uint8Array(CATS.length);
  N = items.length; LON = new Float64Array(N); LAT = new Float64Array(N); CATI = new Uint16Array(N); BILL = new Array(N).fill(null);
  building = gen; groundStamp = terrainStamp(); chipGround.clear(); GZ = new Float32Array(N); GM = new Uint8Array(N); seatedN = 0;   // seated on the grid as created (see "ground")
  for (let i = 0; i < N; i++) { const it = items[i]; it._cat = cats.get(it.cat) || cats.get("other"); it._b = null; LON[i] = it.lon; LAT[i] = it.lat; CATI[i] = catIndex.get(it._cat); }
  for (let i = 0; i < N; i++) {
    if (destroyed || gen !== buildGen) return;
    const it = items[i], c = it._cat, g = gridAt(it.lon, it.lat); GZ[i] = g;
    const b = bb.add({ position: C.Cartesian3.fromDegrees(it.lon, it.lat, g + PIN_Z, undefined, SCRATCH3), verticalOrigin: C.VerticalOrigin.BOTTOM, scale: 0.68, show: false,
      scaleByDistance: PIN_SBD, distanceDisplayCondition: PIN_DDC, disableDepthTestDistance: Number.POSITIVE_INFINITY,
      id: { module: "pois", key: it.id, tip: `${it.n || c.label}${c.label && it.n ? ` · ${c.label}` : ""}${it.official ? "" : " (OSM)"}` } });
    b.setImage(`p1pin|${it.cat}|${c.colour}|${c.glyph}`, K.pinCanvas(c.glyph, c.colour)); it._b = b; BILL[i] = b;
    if ((i + 1) % BUILD_CHUNK === 0 && i + 1 < N) await idle();
  }
  seatedN = N; if (building === gen) building = 0;
  pinKey = ""; recluster(); applyVisibility(); if (lastCam) updateNameLabels(lastCam);
  if (terrainStamp() !== groundStamp) seatAll("grid changed during build");
}
function buildConservation() {
  K.removePrim(P, "cons"); S_cons.length = 0;
  if (!consDoc?.features) return;
  const inst = [], col = K.color("#b5651d", 0.9);
  for (const f of consDoc.features) { const p = f.properties || {}; const name = p.name || p.NAME || p.n || "Conservation area"; const idx = S_cons.push({ p, name }) - 1;
    for (const r of K.geomRings(f.geometry)) { const outer = K.cleanRing(r.outer); if (!outer) continue; try { inst.push(K.lineInstance(outer, { width: 2, color: col, id: { module: "pois", key: `cons:${idx}`, tip: `${name} · conservation area` }, ground: true })); } catch {} }
    for (const raw of K.geomLines(f.geometry)) { const l = K.cleanLine(raw); if (l) try { inst.push(K.lineInstance(l, { width: 2, color: col, id: { module: "pois", key: `cons:${idx}`, tip: `${name} · conservation area` }, ground: true })); } catch {} } }
  K.addPrim(P, "cons", K.linePrimitive(inst, { ground: true }), scene.groundPrimitives); if (P.cons) P.cons.show = visible && consOn;
}
const S_cons = [];
/* planning areas → clusters */
async function assignPA() {
  if (paPending) return paPending;
  paPending = (async () => {
    const gen = buildGen, mine = items;   // the items this pass is for; a newer load (buildGen moved on) or destroy() aborts it
    if (!PA) {
      try {
        const fc = await T.data.geojson("../geo/planning_areas.geojson"); const feats = [];
        for (const f of fc.features || []) { const name = f.properties?.name || f.properties?.PLN_AREA_N || "?"; const rings = K.geomRings(f.geometry).map(r => K.cleanRing(r.outer)).filter(Boolean); if (!rings.length) continue;
          let big = rings[0]; for (const r of rings) if (K.ringAreaM2(r) > K.ringAreaM2(big)) big = r;
          feats.push({ name, rings, bboxes: rings.map(bboxOf), centroid: ringCentroid(big) }); }
        PA = { feats, centroid: new Map(feats.map(f => [f.name, f.centroid])) };
      } catch (e) { console.info("[pois] planning areas unavailable, clustering by grid cell:", e.message); PA = { feats: [], centroid: new Map() }; }
    }
    let i = 0;
    for (const it of mine) { if (destroyed || gen !== buildGen) return; if (it.pa !== undefined) continue; it.pa = paOf(it.lon, it.lat); if (++i % 1500 === 0) await idle(); }
    if (destroyed || gen !== buildGen) return;
    recluster();
  })();
  try { await paPending; } finally { paPending = null; }
}
function paOf(lon, lat) {
  for (const f of PA.feats) for (let i = 0; i < f.rings.length; i++) { const b = f.bboxes[i]; if (lon < b[0] || lon > b[2] || lat < b[1] || lat > b[3]) continue; if (pointInRing(lon, lat, f.rings[i])) return f.name; }
  const [tx, ty] = T.geo.tileOf(lon, lat); const key = `cell ${tx}_${ty}`; if (!PA.centroid.has(key)) { const [w, s, e, n] = T.geo.tileRect(tx, ty); PA.centroid.set(key, [(w + e) / 2, (s + n) / 2]); } return key;
}
/* planning-area name for chips and cards; items outside every URA polygon are keyed `cell tx_ty` (offshore, coast, grid fringe) */
const paName = pa => pa.startsWith("cell ") ? `Outside planning areas · grid ${pa.slice(5)}` : title(pa);
const glyphOfGroup = g => { for (const c of cats.values()) if (c.group === g && c.on) return c.glyph; return "•"; };
/* Two chip sets per planning area, both built here and switched by band in applyVisibility():
   chipsIsland — one chip: every switched-on place, glyph + colour of the biggest group (card: cluster:<pa>:*);
   chipsDistrict — the three largest groups side by side (card: cluster:<pa>:<group>). */
function recluster() {
  if (destroyed) return;
  chipsIsland.removeAll(); chipsDistrict.removeAll(); if (!PA) return;
  const counts = new Map();
  for (const it of items) { if (!it._cat?.on || !it.pa) continue; const g = it._cat.group || "other"; let m = counts.get(it.pa); if (!m) counts.set(it.pa, m = new Map()); m.set(g, (m.get(g) || 0) + 1); }
  const base = { font: CHIP_FONT, fillColor: C.Color.WHITE, showBackground: true, backgroundPadding: CHIP_PAD, horizontalOrigin: C.HorizontalOrigin.CENTER, verticalOrigin: C.VerticalOrigin.CENTER, disableDepthTestDistance: Number.POSITIVE_INFINITY, scaleByDistance: CHIP_SBD };
  for (const [pa, m] of counts) {
    const c = PA.centroid.get(pa); if (!c) continue;
    const groups = [...m.entries()].sort((a, b) => b[1] - a[1]); let total = 0; for (const [, n] of groups) total += n;
    const pos = C.Cartesian3.fromDegrees(c[0], c[1], chipGroundAt(pa, c) + CHIP_Z), [g0, n0] = groups[0], G0 = GROUPS[g0] || GROUPS.other;
    chipsIsland.add({ ...base, position: pos, text: `${glyphOfGroup(g0)} ${total}`, font: CHIP_FONT_ISLAND, backgroundColor: K.color(G0[1], 0.92), pixelOffset: C.Cartesian2.ZERO,
      id: { module: "pois", key: `cluster:${pa}:*`, tip: `${paName(pa)} · ${total} places (${G0[0]} ${n0})` } });
    const top = groups.slice(0, 3), cols = top.length;
    for (let k = 0; k < cols; k++) { const [g, n] = top[k], G = GROUPS[g] || GROUPS.other;
      chipsDistrict.add({ ...base, position: pos, text: `${glyphOfGroup(g)} ${n}`, backgroundColor: K.color(G[1], 0.92), pixelOffset: new C.Cartesian2((k - (cols - 1) / 2) * 50, 0),
        id: { module: "pois", key: `cluster:${pa}:${g}`, tip: `${paName(pa)} · ${G[0]}: ${n}` } }); }
  }
  applyVisibility();
}
/* ---------- visibility by band ---------- */
const bandOf = cam => {
  if (!cam) return "island";
  if (cam.band === "street" || cam.band === "district" || cam.band === "island") return cam.band;
  return cam.height < STREET_H ? "street" : cam.height >= ISLAND_H ? "island" : "district";   // fallback: main.js thresholds
};
function applyVisibility() {
  if (destroyed) return;
  band = bandOf(lastCam); const labelsOn = T.state.labels !== false;
  chipsIsland.show = visible && labelsOn && band === "island";
  chipsDistrict.show = visible && labelsOn && band === "district";
  updatePins(lastCam);
  nameLabels.show = visible && labelsOn && bb.show;
  if (P.cons) P.cons.show = visible && consOn;
}
/* Pins: below PIN_H (or at the street band) switch .show per billboard for the items inside the camera's view rectangle,
   quantised to CELL (0.02°) plus one cell of margin and clamped to ±PIN_REACH around the camera (the raw rectangle reaches
   the horizon at low pitch). The pass is skipped while the quantised box is unchanged; above PIN_H the whole collection
   is hidden (BillboardCollection.update returns at once, no draw or pick commands). No allocation per item. */
function updatePins(cam) {
  const want = visible && !!cam && items.length > 0 && band !== "island" && (cam.height < PIN_H || band === "street");
  if (!want) { bb.show = false; pinKey = ""; pinsDrawn = 0; return; }
  const box = Array.isArray(cam.bbox) && cam.bbox.length === 4 ? cam.bbox : null;
  const cx = cam.centre?.lon ?? cam.lon, cy = cam.centre?.lat ?? cam.lat;
  let w = Math.max(box ? box[0] : cx - 0.03, cam.lon - PIN_REACH), e = Math.min(box ? box[2] : cx + 0.03, cam.lon + PIN_REACH);
  let s = Math.max(box ? box[1] : cy - 0.03, cam.lat - PIN_REACH), n = Math.min(box ? box[3] : cy + 0.03, cam.lat + PIN_REACH);
  if (!(w < e) || !(s < n)) { w = cam.lon - 0.03; e = cam.lon + 0.03; s = cam.lat - 0.03; n = cam.lat + 0.03; }   // view entirely beyond reach: the camera's own surroundings
  const wi = Math.floor(w / CELL) - 1, si = Math.floor(s / CELL) - 1, ei = Math.floor(e / CELL) + 1, ni = Math.floor(n / CELL) + 1;
  const key = wi + "," + si + "," + ei + "," + ni;
  if (key === pinKey) { bb.show = true; return; }
  pinKey = key;
  const bw = wi * CELL, bs = si * CELL, be = (ei + 1) * CELL, bn = (ni + 1) * CELL;
  for (let k = 0; k < CATS.length; k++) onFlag[k] = CATS[k].on ? 1 : 0;
  let drawn = 0;
  for (let i = 0; i < N; i++) {
    const b = BILL[i]; if (b === null) continue;
    const lon = LON[i], lat = LAT[i];
    const on = onFlag[CATI[i]] === 1 && lon >= bw && lon <= be && lat >= bs && lat <= bn;
    b.show = on; if (on) drawn++;     // Billboard.show only dirties when the value changes
  }
  pinsDrawn = drawn; bb.show = true;
}
function clearNameLabels() { if (!destroyed && nameLabels.length) nameLabels.removeAll(); labelById.clear(); lastLabelKey = ""; }
const SEL = [];   // scratch [distance, index] pairs
/* Name labels: the ≤ LABEL_MAX shown pins within LABEL_R of the view centre (camera below LABEL_H). The set is diffed
   against labelById — a camera step adds and removes a handful of labels instead of rebuilding all of them. */
function updateNameLabels(cam) {
  if (destroyed) return;
  if (!visible || !bb.show || cam.height > LABEL_H || T.state.labels === false) { clearNameLabels(); return; }
  const clon = cam.centre?.lon ?? cam.lon, clat = cam.centre?.lat ?? cam.lat; const sel = SEL; sel.length = 0;
  for (let i = 0; i < N; i++) {
    const b = BILL[i]; if (b === null || !b.show) continue;
    const dx = LON[i] - clon; if (dx > 0.008 || dx < -0.008) continue; const dy = LAT[i] - clat; if (dy > 0.008 || dy < -0.008) continue;
    const d = distM(clon, clat, LON[i], LAT[i]); if (d < LABEL_R) sel.push([d, i]);
  }
  sel.sort((a, b) => a[0] - b[0]); if (sel.length > LABEL_MAX) sel.length = LABEL_MAX;
  let key = ""; for (let k = 0; k < sel.length; k++) key += sel[k][1] + "|";
  if (key === lastLabelKey) { sel.length = 0; return; } lastLabelKey = key;
  const want = new Set(); for (let k = 0; k < sel.length; k++) want.add(sel[k][1]);
  for (const [i, l] of labelById) if (!want.has(i)) { nameLabels.remove(l); labelById.delete(i); }
  const lc = K.labelColors(T);
  for (let k = 0; k < sel.length; k++) { const i = sel[k][1]; if (labelById.has(i)) continue; const it = items[i]; if (!it.n) continue;
    if (GM[i] === 0) seatPin(i, ground(LON[i], LAT[i]), true);   // the rendered mesh under this pin, once per seating (a handful of picks per camera step)
    labelById.set(i, nameLabels.add({ position: it._b.position, text: it.n.length > 38 ? it.n.slice(0, 36) + "…" : it.n, font: "500 11px system-ui, -apple-system, 'Segoe UI', sans-serif", fillColor: lc.fill, outlineColor: lc.outline, outlineWidth: 3,
      style: C.LabelStyle.FILL_AND_OUTLINE, verticalOrigin: C.VerticalOrigin.TOP, horizontalOrigin: C.HorizontalOrigin.CENTER, pixelOffset: LBL_OFF, scaleByDistance: LBL_SBD, disableDepthTestDistance: Number.POSITIVE_INFINITY, id: it._b.id })); }
  sel.length = 0;
}
const meshCount = () => { let n = 0; if (GM) for (let i = 0; i < GM.length; i++) n += GM[i]; return n; };   // pins whose ground came from the rendered mesh
/* after any category change: rebuild both chip sets, redo the pin pass for the current box, refresh the name labels */
function afterCats() { pinKey = ""; lastLabelKey = ""; recluster(); applyVisibility(); if (lastCam) updateNameLabels(lastCam); }
function setCat(k, on) { const c = cats.get(k); if (!c) return; c.on = on; saveOpts(); afterCats(); }
function updatePanel() {
  panel.files([
    { label: "places", ok: have.pois, miss: !have.pois, note: have.pois ? `pois/pois.json · ${items.length} (${officialN} official, ${items.length - officialN} OSM)` : items.length ? `pois/pois.json not fetched yet → OpenStreetMap places only (${items.length}, badge OSM)` : "not fetched yet" },
    { label: "categories", ok: have.categories, note: have.categories ? "pois/categories.json" : "pois/categories.json not fetched yet → built-in table" },
    { label: "heritage", ok: have.heritage, note: have.heritage ? `heritage/sites.json · ${items.filter(i => i.cat === "heritage").length} sites` : "heritage/sites.json not fetched yet" },
    { label: "conservation", ok: have.conservation, note: have.conservation ? `heritage/conservation_areas.json · ${S_cons.length} areas` : "heritage/conservation_areas.json not fetched yet" },
    { label: "ground", ok: !!T.terrain, miss: !T.terrain, note: `${groundWord()} · pins ${PIN_Z} m and chips ${CHIP_Z} m above local ground`, title: "Pins, name labels and chips stand on the served height grid (T.geo.groundHeight) plus their own offset; re-seated when the grid changes" },
  ]);
  for (const [k, c] of cats) panel.count(k, c.n || null);
}
function wirePanel() {
  const order = Object.keys(GROUPS);
  const byGroup = [...cats].sort((a, b) => order.indexOf(a[1].group) - order.indexOf(b[1].group) || a[1].label.localeCompare(b[1].label));
  for (const [k, c] of byGroup) panel.toggle(k, `${c.glyph} ${c.label}`, c.on, c.colour, v => setCat(k, v), `${GROUPS[c.group]?.[0] || "Other"} · ${c.label}`);
  panel.separator();
  panel.toggle("_cons", "Conservation areas", consOn, "#b5651d", v => { consOn = v; saveOpts(); applyVisibility(); }, "URA conservation-area outlines (heritage/conservation_areas.json)");
  panel.action("Reload", () => loadAll(true).then(() => { rewirePanel(); T.ui.toast("Places re-read", 1800); }), "Re-read pois/*.json and heritage/*.json");
  panel.action("Defaults", () => { for (const [k, c] of cats) { c.on = DEFAULT_ON.has(k); panel.setChecked(k, c.on); } saveOpts(); afterCats(); }, "Default categories on");
  panel.action("All", () => { for (const [k, c] of cats) { c.on = true; panel.setChecked(k, true); } saveOpts(); afterCats(); });
}
function rewirePanel() { panel.el.remove(); panel = K.subPanel(mod); wirePanel(); updatePanel(); }

/* ---------- cards ---------- */
const isUrl = v => /^https?:\/\//i.test(String(v));
function cardFor(it) {
  const c = it._cat || {}; const sub = it.sub && it.sub !== it.cat ? title(String(it.sub).replace(/_/g, " ")) : null;
  const badges = [it.official ? { text: "official", kind: "official", title: it.src || "Singapore government data (data.gov.sg)" } : { text: "OSM", kind: "osm", title: "OpenStreetMap (ODbL)" }];
  const g = ground(it.lon, it.lat);   // lookAtTarget takes an ABSOLUTE height: the pin stands on local ground, so the camera targets must too
  const rows = [["Category", c.label || title(it.cat)], ["Type", sub], ["Address", it.a || null], ["Planning area", it.pa && !it.pa.startsWith("cell") ? title(it.pa) : null], ["Ground", T.terrain ? `${fmtNum(g, 1)} m · ${groundWord()}` : null], ["Agency / dataset", it.src || null], ["Building", it.bld || null], ["ID", it.id]];
  const props = it.props && typeof it.props === "object" ? Object.entries(it.props).filter(([, v]) => v != null && v !== "" && typeof v !== "object").slice(0, 28) : [];
  const desc = it.desc || it.props?.description || it.props?.desc || null;
  const card = { key: `poi:${it.id}`, title: it.n || c.label || "Place", subtitle: [c.label, sub].filter(Boolean).join(" · "), badges, rows, sections: [], image: it.photo || it.props?.photo || null,
    html: desc ? `<p>${esc(String(desc)).slice(0, 900)}</p>` : null,
    actions: [
      { label: "Go there", title: "Walk mode at the door", run: () => goThere(it) },
      { label: "Fly to", run: () => T.camera.lookAtTarget(it.lon, it.lat, ground(it.lon, it.lat) + 4, { distance: 240, heading: (T.camera.info().heading + 20) % 360, pitch: -33 }) },
      ...(it.bld ? [{ label: "Show building", title: "Open the building this place sits in", run: () => showBuilding(it) }] : []),
    ],
    source: `${it.src || (it.official ? "data.gov.sg" : "OpenStreetMap")} · ${it.official ? "Singapore Open Data Licence" : "ODbL"}` };
  if (props.length) card.sections.push({ id: "props", title: "Record", badge: badges[0], rows: props.map(([k, v]) => isUrl(v) ? [title(k.replace(/_/g, " ")), `<a href="${esc(v)}" target="_blank" rel="noopener">${esc(String(v).replace(/^https?:\/\//, "").slice(0, 60))}</a>`, { html: true }] : [title(k.replace(/_/g, " ")), String(v)]) });
  const st = T.modules.get("rail")?.stationNear?.(it.lon, it.lat, 500); if (st) card.rows.push(["Nearest MRT", `${st.name} (${st.dist_m} m)`]);
  return card;
}
/* g = a group id (district chips) or "*" = every switched-on group (the island chip) */
function clusterCard(pa, g) {
  const all = g === "*"; const list = items.filter(it => it.pa === pa && it._cat?.on && (all || (it._cat.group || "other") === g)); const G = all ? ["Places", "#7b8794"] : (GROUPS[g] || GROUPS.other);
  const byCat = new Map(), byGroup = new Map(); let nOff = 0;   // byCat: label → {n, off}; badges and the mix row come from the places actually counted (OSM-only categories such as hospital, office, mall must not read OFFICIAL)
  for (const it of list) { let e = byCat.get(it._cat.label); if (!e) byCat.set(it._cat.label, e = { n: 0, off: 0 }); e.n++; if (it.official) { e.off++; nOff++; } const gl = (GROUPS[it._cat.group] || GROUPS.other)[0]; byGroup.set(gl, (byGroup.get(gl) || 0) + 1); }
  const nOsm = list.length - nOff, mix = (n, off) => off === n ? `${n} official` : off === 0 ? `${n} OSM` : `${n} (${off} official, ${n - off} OSM)`;
  const c = PA?.centroid.get(pa) || [list[0]?.lon, list[0]?.lat];
  const card = { key: `poi:cluster:${pa}:${g}`, title: `${paName(pa)} — ${G[0]}`, subtitle: `${list.length} places · zoom below 3 km for pins`,
    badges: [...(nOff ? [{ text: "official", kind: "official", title: `${nOff} government records (data.gov.sg)` }] : []), ...(nOsm ? [{ text: "OSM", kind: "osm", title: `${nOsm} OpenStreetMap places (ODbL)` }] : [])],
    rows: [["Official / OSM", `${nOff} / ${nOsm}`], ...[...byCat].sort((a, b) => b[1].n - a[1].n).map(([k, e]) => [k, mix(e.n, e.off)])], sections: [], actions: [{ label: "Zoom in", title: "Pins and name labels appear below 3 km", run: () => T.camera.flyTo({ lon: c[0], lat: c[1], height: ground(c[0], c[1]) + 2200, heading: 0, pitch: -60, duration: 1.6 }) }],
    source: "Counts per planning area (URA) of the visible categories · official = government records via data.gov.sg (Singapore Open Data Licence), OSM = OpenStreetMap (ODbL)" };
  if (all && byGroup.size > 1) card.sections.push({ id: "groups", title: "By group", rows: [...byGroup].sort((a, b) => b[1] - a[1]).map(([k, n]) => [k, String(n)]) });
  return card;
}
function consCard(idx) { const it = S_cons[idx]; if (!it) return; const p = it.p; const rows = Object.entries(p).filter(([, v]) => v != null && v !== "" && typeof v !== "object").slice(0, 16).map(([k, v]) => [title(k.replace(/_/g, " ")), String(v)]);
  return { key: `poi:cons:${idx}`, title: it.name, subtitle: "URA conservation area", badges: [{ text: "official", kind: "official", title: "URA Master Plan conservation areas (data.gov.sg)" }], rows, source: "URA Master Plan 2025 conservation areas (data.gov.sg, Singapore Open Data Licence)" }; }
function goThere(it) {
  const cam = T.camera.info(); const brg = distM(it.lon, it.lat, cam.lon, cam.lat) > 5 ? bearing(it.lon, it.lat, cam.lon, cam.lat) : 180;
  let p = offsetM(it.lon, it.lat, brg, 12); const open = T.modules.get("buildings")?.nearestOpen; if (open) { try { p = open(p[0], p[1]); } catch {} }
  T.camera.mode("walk"); T.camera.lookAt(p[0], p[1], cfg.walk.eye, bearing(p[0], p[1], it.lon, it.lat), 3);
  T.ui.toast(`At the door of ${it.n || "the place"} — W A S D to walk`, 3200);
}
function showBuilding(it) {
  T.emit("pick:building", { id: it.bld, lon: it.lon, lat: it.lat, name: it.n, from: "pois" });
  T.emit("search:select", { module: "buildings", id: it.bld, tile: T.geo.tileKey(it.lon, it.lat), label: it.n, lon: it.lon, lat: it.lat });
  T.camera.lookAtTarget(it.lon, it.lat, ground(it.lon, it.lat) + 10, { distance: 260, heading: (T.camera.info().heading + 25) % 360, pitch: -30 });
}

/* ---------- manifest watcher ---------- */
async function retryMissing({ changed, manifest }) {
  if (loading || destroyed) return; const want = { pois: `${cfg.paths.pois}/pois.json`, categories: `${cfg.paths.pois}/categories.json`, heritage: "heritage/sites.json", conservation: "heritage/conservation_areas.json" };
  const missing = Object.keys(want).filter(k => !have[k]); if (!missing.length) { if (stopWatch) { stopWatch(); stopWatch = null; } return; }
  for (const k of missing) if (await K.dataExists(want[k])) { console.info(`[pois] ${want[k]} appeared — reloading`); await loadAll(true); rewirePanel(); T.ui.toast("Places: official files loaded", 2200); return; }
}

/* ---------- module ---------- */
const mod = {
  id: "pois", label: "Places", group: "Places", defaultOn: true,
  provenance: "Official places (SPF, SCDF, MOH, MOE, NLB, PA, NEA, STB, NHB… via data.gov.sg) + OpenStreetMap where no official record exists",
  async init(_T) {
    T = _T; scene = T.scene; K.initGround(scene);
    PIN_SBD = new C.NearFarScalar(300, 1.0, 6000, 0.45); PIN_DDC = new C.DistanceDisplayCondition(0, PIN_FAR); CHIP_SBD = new C.NearFarScalar(8000, 1.0, 60000, 0.75); CHIP_PAD = new C.Cartesian2(5, 3); LBL_OFF = new C.Cartesian2(0, 3); LBL_SBD = new C.NearFarScalar(100, 1.0, 1600, 0.6); SCRATCH3 = new C.Cartesian3();
    prims = new C.PrimitiveCollection(); scene.primitives.add(prims);
    bb = prims.add(new C.BillboardCollection({ scene })); bb.show = false;
    nameLabels = prims.add(new C.LabelCollection()); chipsIsland = prims.add(new C.LabelCollection()); chipsDistrict = prims.add(new C.LabelCollection());
    panel = K.subPanel(mod);
    T.on("labels", () => applyVisibility()); T.on("theme", () => { clearNameLabels(); if (lastCam) updateNameLabels(lastCam); });
    T.on("terrain", () => { if (N && !building) seatAll("terrain ready"); });   // main.js announces a (re)loaded grid; a camera step also notices a changed terrainStamp()
    T.on("search:select", r => { if (r.module === "pois" && r.id) { const it = items.find(x => x.id === r.id); if (it) setTimeout(() => T.ui.card(cardFor(it)), 300); } });
    stopWatch = K.manifestWatch(retryMissing);
    await loadAll(false); wirePanel(); updatePanel(); applyVisibility();
  },
  setVisible(on) { visible = on; applyVisibility(); if (on && lastCam) updateNameLabels(lastCam); else if (!on) clearNameLabels(); },
  onCamera(cam) { lastCam = cam; if (N && !building && terrainStamp() !== groundStamp) seatAll("grid changed"); applyVisibility(); updateNameLabels(cam); },
  pick(picked) {
    const id = picked?.id; if (!id || id.module !== "pois") return;
    if (String(id.key).startsWith("cluster:")) { const [, pa, g] = id.key.split(":"); return clusterCard(pa, g); }
    if (String(id.key).startsWith("cons:")) return consCard(+id.key.slice(5));
    const it = items.find(x => x.id === id.key); return it ? cardFor(it) : undefined;
  },
  search(q) {
    const s = q.toLowerCase(); const out = [];
    for (const it of items) { if (!it.n) continue; const l = it.n.toLowerCase(), i = l.indexOf(s); if (i < 0) continue; out.push({ score: (i === 0 ? 0 : 1) + l.length / 200 + (it._cat?.on ? 0 : 0.3), label: it.n, sub: `${it._cat?.label || it.cat}${it.a ? ` · ${it.a}` : ""}${it.official ? "" : " · OSM"}`, lon: it.lon, lat: it.lat, height: 400, id: it.id }); if (out.length > 400) break; }
    out.sort((a, b) => a.score - b.score); return out.slice(0, 10);
  },
  countNear(lon, lat, r = 400) { let n = 0; for (const it of items) { if (Math.abs(it.lon - lon) > 0.005 || Math.abs(it.lat - lat) > 0.005) continue; if (distM(lon, lat, it.lon, it.lat) <= r) n++; } return n; },
  /* drawn = pins with .show on right now (0 above 3 km); pins_on = places in switched-on categories; chips = chips shown at this band */
  stats() {
    let pinsOn = 0; for (const c of cats.values()) if (c.on) pinsOn += c.n;
    const chips = (chipsIsland?.show ? chipsIsland.length : 0) + (chipsDistrict?.show ? chipsDistrict.length : 0);
    const out = { total: items.length, drawn: bb?.show ? pinsDrawn : 0, pins_on: pinsOn, chips, chips_total: (chipsIsland?.length ?? 0) + (chipsDistrict?.length ?? 0), clusters: chips, cluster_mode: band === "street" ? 0 : 1,
      labels: nameLabels?.show ? nameLabels.length : 0, band, official: officialN, conservation_areas: S_cons.length, official_file: have.pois ? 1 : 0,
      terrain: !T?.terrain ? "none" : bareGrid() ? "bare" : "surface", seated: seatedN, seated_mesh: meshCount(), reseats, pin_z: PIN_Z, chip_z: CHIP_Z, ground_stamp: groundStamp };
    for (const [k, c] of cats) if (c.on) out[k] = c.n; return out;
  },
  destroy() { destroyed = true; buildGen++; seatGen++; if (stopWatch) { stopWatch(); stopWatch = null; } labelById.clear(); lastCam = null; try { panel?.el?.remove(); } catch {} K.clearPrims(P); try { scene.primitives.remove(prims); } catch {} },
};
export default mod;
