/* Singapore twin — transport module (lane M-transport). The public-transport street furniture from data/twin/transport/*.json
   (lane E2, CONTRACT Additions 2026-12-24 main / E2): LTA bus stops `[lon,lat,code,name|null,road|null]`, LTA MRT station exits
   `[lon,lat,station,exit]`, HDB car parks `[{id,n,lon,lat,type,lots|null,agency,code,…}]`, LTA cycling paths (GeoJSON lines, on demand)
   and — when a lane writes it — `transport/taxi_stands.json` (rows `[lon,lat,name|null,code|null,type|null]`, objects or GeoJSON points;
   not produced in phase 1, the row says "not fetched yet" until the file appears). Every record is a government dataset via data.gov.sg
   (Singapore Open Data Licence); the ONLY OpenStreetMap content is the bus-stop NAME, which E2 joined by stop code (official_manifest
   note "5190 named via OSM codes") — the layer carries an OSM badge for that, every bus-stop card says so beside the name.
   Drawing: street band only (cfg.lod.gate.transport = "street", lazy init — main.js hides the layer above 2.5 km and says "zoom in"),
   and only the items inside the camera's view box: cam.bbox clamped to ±REACH around the eye, quantised to the 0.02° grid plus one
   cell of margin. Items are indexed by grid cell once at load; a camera step that moves the quantised box switches .show for the
   cells that entered or left it — nothing scans 8k items per frame and nothing is created per frame. One PointPrimitiveCollection
   (bus stops, taxi stands), one BillboardCollection (lettered MRT-exit markers, "P" car-park markers), one LabelCollection = a POOL of
   LABEL_MAX labels created once and re-pointed at the nearest shown items (≤ LABEL_R from the view centre, camera below LABEL_H).
   Cycling paths are one ground-clamped polyline primitive, fetched only when its toggle is on (3 MB).
   Ground (TERRAIN CONTRACT): every marker stands on the ground main.js serves + its class offset (CLASS[k].z); the module never assumes
   the grid is a surface model or a bare-earth estimate — T.terrain.bare / terrain.json `model` word the row and every card. Mass
   seating (every marker at build and again whenever the grid changes: "terrain" event or a new terrainStamp() seen on a camera step)
   reads T.terrain.heightAt, the grid T.geo.groundHeight itself stands on; T.geo.groundHeight's rendered-mesh correction (a globe pick,
   ~0.4 ms) is applied to the ≤ LABEL_MAX labelled markers as their label appears, to card rows and to camera targets — below 2.5 km
   the globe is rendered from the same grid at ≤ 19 m spacing, so grid and mesh agree to well under a metre there. */
import cfg from "./config.js?v=5";
import { esc, title, fmtNum, distM, bearing, offsetM } from "./util.js?v=5";
import * as K from "./icons.js?v=5";

const C = window.Cesium;
const CELL = cfg.grid?.cell || 0.02, STREET_H = cfg.lod?.streetH ?? 2500, ISLAND_H = cfg.lod?.islandH ?? 12000;
const REACH = 0.05;                                  // view box clamp around the eye (°) — the raw rectangle reaches the horizon at low pitch
const LABEL_MAX = 150, LABEL_H = 1500, LABEL_R = 700;   // label pool size · camera height below which names show · radius around the view centre
const FAR = 4500, BUILD_CHUNK = 2000, SEAT_CHUNK = 2500;
const OPTS_KEY = "sgtwin-transport", DIR = cfg.paths?.transport || "transport", LIC = "Singapore Open Data Licence v1.0";
/* class → label · colour · z (metres above local ground: pole / sign height) · file · official_manifest slug · default on */
const CLASS = {
  bus:   { label: "Bus stops",       colour: "#ff7a1a", z: 2.6, file: "bus_stops.json",     slug: "bus_stops",     on: true,  agency: "LTA" },
  exit:  { label: "MRT exits",       colour: "#111111", z: 3.2, file: "mrt_exits.json",     slug: "mrt_exits",     on: true,  agency: "LTA" },
  park:  { label: "Car parks (HDB)", colour: "#1d5fc2", z: 2.4, file: "carparks.json",      slug: "hdb_carparks",  on: true,  agency: "HDB" },
  taxi:  { label: "Taxi stands",     colour: "#f5c400", z: 2.6, file: "taxi_stands.json",   slug: "taxi_stands",   on: true,  agency: "LTA" },
  cycle: { label: "Cycling paths",   colour: "#2e9e5b", z: 0,   file: "cycling_paths.json", slug: "cycling_paths", on: false, agency: "LTA" },
};
const POINT_CLASSES = ["bus", "exit", "park", "taxi"];
const OFFICIAL = t => ({ text: "official", kind: "official", title: t || "Singapore government data via data.gov.sg" });

let T, scene, prims, pts, bb, labels, destroyed = false, visible = false, lastCam = null, band = "island";
let items = [], MAN = null, buildGen = 0, building = 0, seatGen = 0, seatedN = 0, reseats = 0, groundStamp = "", loading = null, cycleLoading = null, stopWatch = null, extraEl = null;
const byKey = new Map();          // pick / search key → item
const cells = new Map();          // "tx_ty" → [item index, …]   (built once per load)
const shownCells = new Set(); let boxKey = "", drawnN = 0;
const pool = [], poolItem = new Int32Array(LABEL_MAX).fill(-1), slotOf = new Map(); let labelKey = "", labelsShown = 0;
const have = { bus: null, exit: null, park: null, taxi: null, cycle: null };   // null = not tried · true = loaded · false = missing (404)
const counts = { bus: 0, exit: 0, park: 0, taxi: 0, cycle: 0 };
const P = {}; let cycleFeats = [], cycleSrc = null;
const offs = [];                  // event unsubscribers
let SBD, DDC, LBL_SBD, LBL_OFF, SCRATCH3, COL, OUTLINE;
const saved = (() => { try { return JSON.parse(localStorage.getItem(OPTS_KEY) || "{}"); } catch { return {}; } })();
const opts = {}; for (const k of Object.keys(CLASS)) opts[k] = typeof saved[k] === "boolean" ? saved[k] : CLASS[k].on;
const saveOpts = () => { try { localStorage.setItem(OPTS_KEY, JSON.stringify(opts)); } catch {} };
const idle = () => new Promise(res => setTimeout(res, 0));

/* ---------- ground (TERRAIN CONTRACT) ---------- */
const gridAt = (lon, lat) => { try { const f = T?.terrain?.heightAt; if (typeof f !== "function") return 0; const g = f(lon, lat); return Number.isFinite(g) ? g : 0; } catch { return 0; } };
const ground = (lon, lat) => { try { if (typeof T?.geo?.groundHeight !== "function") return gridAt(lon, lat); const g = T.geo.groundHeight(lon, lat); return Number.isFinite(g) ? g : gridAt(lon, lat); } catch { return gridAt(lon, lat); } };
const bareGrid = () => { const t = T?.terrain; return !!t && (t.bare === true || /bare/i.test(String(t.meta?.model || t.model || ""))); };
const terrainStamp = () => { const t = T?.terrain; return t ? `${bareGrid() ? "bare" : "surface"}|${t.built || t.meta?.built || ""}|${t.kind || ""}|${t.meta?.w || ""}x${t.meta?.h || ""}` : "none"; };
const groundWord = () => !T?.terrain ? "no DEM — ellipsoid 0 m" : bareGrid() ? "bare-earth est." : "surface DEM (est.; may read rooftops / canopy)";
/* seat item at ground g (+ class z); mesh = g came from T.geo.groundHeight (rendered mesh where a fine tile exists) */
function seat(it, g, mesh) {
  it.g = g; it.gm = mesh ? 1 : 0; if (!it.prim) return;
  it.prim.position = C.Cartesian3.fromDegrees(it.lon, it.lat, g + CLASS[it.k].z, undefined, SCRATCH3);
  const slot = slotOf.get(it.i); if (slot !== undefined) pool[slot].position = it.prim.position;
}
async function seatAll(why) {
  if (destroyed || building || !items.length) return;
  const gen = ++seatGen, bgen = buildGen; groundStamp = terrainStamp();
  let n = 0;
  for (let i = 0; i < items.length; i++) {
    if (destroyed || gen !== seatGen || bgen !== buildGen) return;
    seat(items[i], gridAt(items[i].lon, items[i].lat), 0); n++;
    if ((i + 1) % SEAT_CHUNK === 0 && i + 1 < items.length) await idle();
  }
  seatedN = n; reseats++; labelKey = ""; if (lastCam) updateLabels(lastCam); updateExtra();
  console.info(`[transport] ${n} markers re-seated on ${groundWord()} (${why})`);
}

/* ---------- canvas markers ---------- */
const canvasCache = new Map();
function roundRect(ctx, x, y, w, h, r) { ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); }
/* MRT exit: black rounded square with the exit letter / number in white (the LTA exit-sign look) */
function exitCanvas(glyph) {
  const key = `exit|${glyph}`; if (canvasCache.has(key)) return canvasCache.get(key);
  const s = 40, cv = document.createElement("canvas"); cv.width = s; cv.height = s; const ctx = cv.getContext("2d");
  roundRect(ctx, 1, 1, s - 2, s - 2, 7); ctx.fillStyle = "rgba(255,255,255,0.95)"; ctx.fill();
  roundRect(ctx, 3.5, 3.5, s - 7, s - 7, 5.5); ctx.fillStyle = CLASS.exit.colour; ctx.fill();
  ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.font = `700 ${glyph.length > 1 ? (glyph.length > 2 ? 15 : 19) : 24}px system-ui, -apple-system, 'Segoe UI', sans-serif`;
  ctx.fillText(glyph, s / 2, s / 2 + 1);
  canvasCache.set(key, cv); return cv;
}
/* car park: blue square, white P (international sign); basement car parks get a darker blue */
function parkCanvas(variant) {
  const key = `park|${variant}`; if (canvasCache.has(key)) return canvasCache.get(key);
  const s = 40, cv = document.createElement("canvas"); cv.width = s; cv.height = s; const ctx = cv.getContext("2d");
  roundRect(ctx, 1, 1, s - 2, s - 2, 6); ctx.fillStyle = "rgba(255,255,255,0.95)"; ctx.fill();
  roundRect(ctx, 3.5, 3.5, s - 7, s - 7, 4.5); ctx.fillStyle = variant === "basement" ? "#123a7a" : CLASS.park.colour; ctx.fill();
  ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.font = "700 26px system-ui, -apple-system, 'Segoe UI', sans-serif"; ctx.fillText("P", s / 2, s / 2 + 1);
  if (variant === "multi") { ctx.fillStyle = "rgba(255,255,255,0.9)"; ctx.fillRect(7, s - 9, s - 14, 2.5); }   // a deck line for multi-storey car parks
  canvasCache.set(key, cv); return cv;
}
const parkVariant = it => /basement/i.test(it.type || "") || it.rec?.basement === "Y" ? "basement" : /multi/i.test(it.type || "") ? "multi" : "surface";

/* ---------- parsing (tolerant: E2's rows, objects, or GeoJSON points) ---------- */
const str = v => v === null || v === undefined ? null : String(v).trim() || null;
const okLL = (lon, lat) => Number.isFinite(lon) && Number.isFinite(lat) && lon > 100 && lon < 106 && lat > 0.5 && lat < 2.5;
const exitGlyph = e => (String(e || "").replace(/^exit\s*/i, "").trim().slice(0, 3)) || "•";
const exitLabel = it => !it.exit ? "Exit" : /^exit/i.test(it.exit) ? it.exit : `Exit ${it.exit}`;
function listOf(doc) {
  if (Array.isArray(doc)) return doc;
  if (doc?.features) return doc.features.map(f => ({ ...(f.properties || {}), lon: f.geometry?.coordinates?.[0], lat: f.geometry?.coordinates?.[1] }));
  return doc?.rows || doc?.items || doc?.stops || doc?.exits || doc?.carparks || doc?.stands || [];
}
function parse(k, doc) {
  const out = [];
  for (const r of listOf(doc)) {
    let it = null;
    if (Array.isArray(r)) {
      const lon = +r[0], lat = +r[1]; if (!okLL(lon, lat)) continue;
      if (k === "bus") it = { lon, lat, code: str(r[2]), n: str(r[3]), road: str(r[4]), services: r[5] ?? null };
      else if (k === "exit") it = { lon, lat, station: str(r[2]) || "MRT station", exit: str(r[3]) || "" };
      else if (k === "taxi") it = { lon, lat, n: str(r[2]), code: str(r[3]), type: str(r[4]) };
      else it = { lon, lat, n: str(r[2]), code: str(r[3]) };
    } else if (r && typeof r === "object") {
      const lon = +(r.lon ?? r.lng ?? r.longitude ?? r.Longitude), lat = +(r.lat ?? r.latitude ?? r.Latitude); if (!okLL(lon, lat)) continue;
      it = { lon, lat, code: str(r.code ?? r.BusStopCode ?? r.stop_code ?? (k === "park" ? r.car_park_no : null)), n: str(r.n ?? r.name ?? r.Description ?? r.Name), road: str(r.road ?? r.RoadName), services: r.services ?? null,
        station: str(r.station ?? r.station_name ?? r.n ?? r.name), exit: str(r.exit ?? r.label ?? r.exit_code), type: str(r.type ?? r.Type), rec: r };
      if (k === "exit" && !it.station) it.station = "MRT station";
    }
    if (!it) continue;
    it.k = k;
    if (k === "exit") { it.glyph = exitGlyph(it.exit); it.key = `x:${out.length}`; it.hay = `${it.station} ${exitLabel(it)}`.toLowerCase(); }
    else if (k === "bus") { it.key = `b:${it.code || out.length}`; it.hay = `${it.code || ""} ${it.n || ""} ${it.road || ""}`.toLowerCase(); }
    else if (k === "park") { it.key = `p:${it.rec?.id || it.code || out.length}`; it.hay = `${it.n || ""} ${it.code || ""}`.toLowerCase(); }
    else { it.key = `t:${it.code || it.rec?.id || out.length}`; it.hay = `${it.n || ""} ${it.code || ""}`.toLowerCase(); }
    out.push(it);
  }
  return out;
}
const dataset = k => MAN?.datasets?.[CLASS[k].slug] || null;
const srcOf = k => { const d = dataset(k); return d ? `${d.agency || CLASS[k].agency} via data.gov.sg${d.dataset_id ? ` (${d.dataset_id})` : ""}` : `${CLASS[k].agency} via data.gov.sg`; };
const licOf = k => dataset(k)?.licence || LIC;

/* ---------- loading ---------- */
async function loadAll(fresh) {
  if (destroyed || !scene) return; if (loading) return loading;          // !scene = a control clicked before init: opts are saved, init loads them
  loading = (async () => {
    try { MAN = await K.loadJSON("official_manifest.json", { fresh }); } catch { MAN = MAN || null; }
    const next = [];
    for (const k of POINT_CLASSES) {                                        // one file at a time: the local server resets sockets under parallel load
      let doc = null;
      try { doc = await K.loadJSON(`${DIR}/${CLASS[k].file}`, { fresh }); have[k] = true; }
      catch (e) { have[k] = false; counts[k] = 0; if (!/^404 /.test(String(e?.message || ""))) console.warn(`[transport] ${CLASS[k].file}:`, e.message); continue; }
      const list = parse(k, doc); counts[k] = list.length; next.push(...list);
    }
    items = next; byKey.clear();
    for (let i = 0; i < items.length; i++) { const it = items[i]; it.i = i; if (byKey.has(it.key)) it.key = `${it.key}#${i}`; byKey.set(it.key, it); }
    await build();
    if (opts.cycle) await loadCycling(fresh);
    updateExtra();
    console.info(`[transport] bus stops ${counts.bus} · MRT exits ${counts.exit} · car parks ${counts.park} · taxi stands ${have.taxi ? counts.taxi : "no file"} · cycling paths ${opts.cycle ? counts.cycle : "off"}`);
  })();
  try { await loading; } finally { loading = null; }
}
const tipOf = it => it.k === "bus" ? `${it.code ? `Bus stop ${it.code}` : "Bus stop"}${it.n ? ` · ${it.n}` : ""}`
  : it.k === "exit" ? `${it.station} · ${exitLabel(it)}` : it.k === "park" ? `${it.n || "Car park"} · ${it.type || "car park"} (HDB)` : `Taxi stand${it.n ? ` · ${it.n}` : ""}`;
/* one primitive per item, all hidden; the cell index drives .show (updateBox) */
async function build() {
  const gen = ++buildGen; building = gen;
  pts.removeAll(); bb.removeAll(); cells.clear(); shownCells.clear(); boxKey = ""; drawnN = 0; clearLabels(); groundStamp = terrainStamp(); seatedN = 0;
  for (let i = 0; i < items.length; i++) {
    if (destroyed || gen !== buildGen) return;
    const it = items[i], g = gridAt(it.lon, it.lat); it.g = g; it.gm = 0;
    const position = C.Cartesian3.fromDegrees(it.lon, it.lat, g + CLASS[it.k].z), id = { module: "transport", key: it.key, tip: tipOf(it) };
    if (it.k === "exit" || it.k === "park") {
      const b = bb.add({ position, show: false, verticalOrigin: C.VerticalOrigin.BOTTOM, scale: it.k === "exit" ? 0.62 : 0.55, scaleByDistance: SBD, distanceDisplayCondition: DDC, disableDepthTestDistance: Number.POSITIVE_INFINITY, id });
      if (it.k === "exit") b.setImage(`tr:exit:${it.glyph}`, exitCanvas(it.glyph)); else { const v = parkVariant(it); b.setImage(`tr:park:${v}`, parkCanvas(v)); }
      it.prim = b;
    } else {
      it.prim = pts.add({ position, show: false, color: COL[it.k], outlineColor: OUTLINE, outlineWidth: 1.5, pixelSize: it.k === "taxi" ? 8 : 7, scaleByDistance: SBD, distanceDisplayCondition: DDC, disableDepthTestDistance: Number.POSITIVE_INFINITY, id });
    }
    const ck = T.geo.tileKey(it.lon, it.lat); let arr = cells.get(ck); if (!arr) cells.set(ck, arr = []); arr.push(i);
    if ((i + 1) % BUILD_CHUNK === 0 && i + 1 < items.length) await idle();
  }
  seatedN = items.length; if (building === gen) building = 0;
  boxKey = ""; shownCells.clear(); drawnN = 0;                             // every primitive is show:false here: redo the box pass from scratch
  applyVisibility();
  if (terrainStamp() !== groundStamp) seatAll("grid changed during build");
}
/* cycling paths: fetched on demand (3 MB), one ground-clamped primitive (per-vertex grid heights when ground lines are unsupported) */
async function loadCycling(fresh) {
  if (destroyed || !scene) return; if (cycleLoading) return cycleLoading;
  cycleLoading = (async () => {
    let doc = null;
    try { doc = await K.loadJSON(`${DIR}/${CLASS.cycle.file}`, { fresh }); have.cycle = true; }
    catch (e) { have.cycle = false; counts.cycle = 0; cycleFeats = []; K.removePrim(P, "cycle"); if (!/^404 /.test(String(e?.message || ""))) console.warn("[transport] cycling_paths.json:", e.message); updateExtra(); return; }
    cycleFeats = (doc?.features || []).filter(f => f && f.geometry); counts.cycle = cycleFeats.length; cycleSrc = doc?.src || null;
    buildCycling(); updateExtra();
  })();
  try { await cycleLoading; } finally { cycleLoading = null; }
}
function buildCycling() {
  K.removePrim(P, "cycle"); if (destroyed || !cycleFeats.length) return;
  const groundOK = !!K.groundSupport().lines, col = K.color(CLASS.cycle.colour, 0.9), inst = [];
  for (let idx = 0; idx < cycleFeats.length; idx++) {
    const f = cycleFeats[idx], p = f.properties || {}, id = { module: "transport", key: `c:${idx}`, tip: `Cycling path · ${p.kind || "LTA"}` };
    for (const raw of K.geomLines(f.geometry)) {
      const l = K.cleanLine(raw); if (!l) continue;
      try {
        if (groundOK) inst.push(K.lineInstance(l, { width: 3, color: col, id, ground: true }));
        else { const arr = []; for (const q of l) arr.push(q[0], q[1], gridAt(q[0], q[1]) + 0.8);
          inst.push(new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions: C.Cartesian3.fromDegreesArrayHeights(arr), width: 3, vertexFormat: C.PolylineColorAppearance.VERTEX_FORMAT, arcType: C.ArcType.NONE }), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col) }, id })); }
      } catch (e) { console.warn("[transport] cycling segment skipped", e.message); }
    }
  }
  K.addPrim(P, "cycle", K.linePrimitive(inst, { ground: groundOK }), groundOK ? scene.groundPrimitives : scene.primitives);
  if (P.cycle) P.cycle.show = visible && band === "street" && opts.cycle;
}

/* ---------- visibility: band → view box → cells → labels ---------- */
const bandOf = cam => {
  if (!cam) return "island";
  if (cam.band === "street" || cam.band === "district" || cam.band === "island") return cam.band;
  return cam.height < STREET_H ? "street" : cam.height >= ISLAND_H ? "island" : "district";   // fallback: main.js thresholds
};
function applyVisibility() {
  if (destroyed) return;
  band = bandOf(lastCam); const on = visible && band === "street";
  prims.show = on; if (P.cycle) P.cycle.show = on && opts.cycle;
  if (on) updateBox(lastCam, false);
  updateLabels(lastCam);
}
/* the quantised view box as grid-cell indices [x0, y0, x1, y1]: cam.bbox clamped to ±REACH around the eye, one cell of margin, grid bounds */
function boxOf(cam) {
  const G = cfg.grid, box = Array.isArray(cam.bbox) && cam.bbox.length === 4 ? cam.bbox : null, cx = cam.centre?.lon ?? cam.lon, cy = cam.centre?.lat ?? cam.lat;
  let w = Math.max(box ? box[0] : cx - 0.03, cam.lon - REACH), e = Math.min(box ? box[2] : cx + 0.03, cam.lon + REACH);
  let s = Math.max(box ? box[1] : cy - 0.03, cam.lat - REACH), n = Math.min(box ? box[3] : cy + 0.03, cam.lat + REACH);
  if (!(w < e) || !(s < n)) { w = cam.lon - 0.03; e = cam.lon + 0.03; s = cam.lat - 0.03; n = cam.lat + 0.03; }   // view entirely beyond reach: the eye's own surroundings
  const [x0, y0] = T.geo.tileOf(w, s), [x1, y1] = T.geo.tileOf(e, n);
  return [Math.max(0, x0 - 1), Math.max(0, y0 - 1), Math.min(G.txMax ?? 27, x1 + 1), Math.min(G.tyMax ?? 19, y1 + 1)];
}
function setCell(k, on) {
  const arr = cells.get(k); if (!arr) return;
  for (const i of arr) { const it = items[i], s = on && opts[it.k] === true; if (it.prim && it.prim.show !== s) { it.prim.show = s; drawnN += s ? 1 : -1; } }
}
function updateBox(cam, force) {
  if (!cam || !items.length || building) return;                      // mid-build: build() runs the full pass when the last chunk is in
  const [x0, y0, x1, y1] = boxOf(cam), key = `${x0},${y0},${x1},${y1}`;
  if (!force && key === boxKey) return; boxKey = key;
  const want = new Set();
  for (let ty = y0; ty <= y1; ty++) for (let tx = x0; tx <= x1; tx++) { const k = `${tx}_${ty}`; if (cells.has(k)) want.add(k); }
  for (const k of shownCells) if (!want.has(k)) { setCell(k, false); shownCells.delete(k); }
  for (const k of want) if (!shownCells.has(k)) { setCell(k, true); shownCells.add(k); }
}
function clearLabels() { for (let s = 0; s < pool.length; s++) { if (poolItem[s] !== -1) { pool[s].show = false; poolItem[s] = -1; } } slotOf.clear(); labelKey = ""; labelsShown = 0; }
const labelText = it => { const t = it.k === "bus" ? `${it.code || ""}${it.code && it.n ? " " : ""}${it.n || ""}`.trim() || "Bus stop" : it.k === "exit" ? `${it.station} ${exitLabel(it)}` : it.k === "park" ? (it.n || "Car park") : (it.n || "Taxi stand"); return t.length > 36 ? t.slice(0, 34) + "…" : t; };
const SEL = [];
/* the ≤ LABEL_MAX shown items nearest the view centre (within LABEL_R, camera below LABEL_H) take a pool slot; the set is diffed, so a
   camera step re-points a handful of labels instead of rebuilding them; a newly labelled item is mesh-corrected once (see "ground") */
function updateLabels(cam) {
  if (destroyed) return;
  if (building) return;
  if (!visible || band !== "street" || !cam || cam.height > LABEL_H || T.state?.labels === false || !items.length || !pool.length) { if (slotOf.size) clearLabels(); return; }
  const clon = cam.centre?.lon ?? cam.lon, clat = cam.centre?.lat ?? cam.lat, sel = SEL; sel.length = 0;
  for (const k of shownCells) for (const i of cells.get(k)) {
    const it = items[i]; if (!it.prim?.show) continue;
    const dx = it.lon - clon; if (dx > 0.0075 || dx < -0.0075) continue; const dy = it.lat - clat; if (dy > 0.0075 || dy < -0.0075) continue;
    const d = distM(clon, clat, it.lon, it.lat); if (d < LABEL_R) sel.push([d, i]);
  }
  sel.sort((a, b) => a[0] - b[0]); if (sel.length > LABEL_MAX) sel.length = LABEL_MAX;
  let key = ""; for (let k = 0; k < sel.length; k++) key += sel[k][1] + "|";
  if (key === labelKey) { sel.length = 0; return; } labelKey = key;
  const want = new Set(); for (let k = 0; k < sel.length; k++) want.add(sel[k][1]);
  for (const [i, s] of slotOf) if (!want.has(i)) { pool[s].show = false; poolItem[s] = -1; slotOf.delete(i); }
  let free = 0;
  for (let k = 0; k < sel.length; k++) {
    const i = sel[k][1]; if (slotOf.has(i)) continue;
    while (free < LABEL_MAX && poolItem[free] !== -1) free++; if (free >= LABEL_MAX) break;
    const it = items[i], l = pool[free];
    if (it.gm === 0) seat(it, ground(it.lon, it.lat), 1);     // the rendered mesh under this marker, once per seating
    l.position = it.prim.position; l.text = labelText(it); l.id = it.prim.id; l.show = true; poolItem[free] = i; slotOf.set(i, free);
  }
  labelsShown = slotOf.size; sel.length = 0;
}
function makePool() {
  const lc = K.labelColors(T);
  for (let s = 0; s < LABEL_MAX; s++) pool.push(labels.add({ position: C.Cartesian3.fromDegrees(103.85, 1.29, 0), text: "", show: false, font: "500 11px system-ui, -apple-system, 'Segoe UI', sans-serif", fillColor: lc.fill, outlineColor: lc.outline, outlineWidth: 3,
    style: C.LabelStyle.FILL_AND_OUTLINE, verticalOrigin: C.VerticalOrigin.TOP, horizontalOrigin: C.HorizontalOrigin.CENTER, pixelOffset: LBL_OFF, scaleByDistance: LBL_SBD, disableDepthTestDistance: Number.POSITIVE_INFINITY }));
}
function recolourPool() { const lc = K.labelColors(T); for (const l of pool) { l.fillColor = lc.fill; l.outlineColor = lc.outline; } }
/* class toggle: re-apply .show inside the shown cells, refresh labels; cycling paths fetch on first switch-on */
function setClass(k, on) {
  if (!(k in CLASS)) return; opts[k] = !!on; saveOpts();
  if (k === "cycle") { if (!scene) return; if (on && !cycleFeats.length) loadCycling(false); else if (P.cycle) P.cycle.show = visible && band === "street" && on; updateExtra(); return; }
  for (const ck of shownCells) for (const i of cells.get(ck)) { const it = items[i]; if (it.k !== k || !it.prim) continue; const s = !!on; if (it.prim.show !== s) { it.prim.show = s; drawnN += s ? 1 : -1; } }
  labelKey = ""; if (lastCam) updateLabels(lastCam); updateExtra();
}

/* ---------- layer-row status line ---------- */
function updateExtra() {
  if (destroyed || !T?.ui) return;
  if (!extraEl) { if (typeof T.ui.layerExtra !== "function") return; extraEl = document.createElement("div"); extraEl.className = "tr-status"; extraEl.style.cssText = "font-size:10.5px;color:var(--dim);line-height:1.4;padding-top:2px"; if (!T.ui.layerExtra(mod, extraEl)) { extraEl = null; return; } }
  const part = k => { const c = CLASS[k]; if (have[k] === false) return `<span style="color:var(--amber)">${esc(c.label.toLowerCase())}: not fetched yet (${esc(DIR)}/${esc(c.file)})</span>`; if (have[k] === null) return `${esc(c.label.toLowerCase())}: ${k === "cycle" ? "off (fetched when switched on)" : "…"}`; return `${esc(c.label.toLowerCase())} ${esc(fmtNum(counts[k]) || "0")}`; };
  extraEl.innerHTML = `<div>${POINT_CLASSES.map(part).join(" · ")} · ${part("cycle")}</div>` +
    `<div title="Markers stand on the ground main.js serves (T.geo.groundHeight) plus a pole / sign offset; re-seated when the grid changes">ground: ${esc(groundWord())} · markers 2.4–3.2 m above local ground · drawn below ${STREET_H / 1000} km inside the view${have.bus ? " · bus-stop names: OpenStreetMap, matched by stop code" : ""}</div>`;
}

/* ---------- cards ---------- */
const groundRow = it => T?.terrain ? ["Ground", `${fmtNum(ground(it.lon, it.lat), 1)} m · ${groundWord()}`] : null;
const railNear = (it, r) => { try { return T.modules.get("rail")?.stationNear?.(it.lon, it.lat, r) || null; } catch { return null; } };
const actionsFor = it => [
  { label: "Go there", title: "Walk mode beside it", run: () => goThere(it) },
  { label: "Fly to", run: () => T.camera.lookAtTarget(it.lon, it.lat, ground(it.lon, it.lat) + 3, { distance: 160, heading: (T.camera.info().heading + 20) % 360, pitch: -35 }) },
];
function cardFor(it) {
  if (it.k === "bus") {
    const st = railNear(it, 600), services = Array.isArray(it.services) ? it.services.join(", ") : (typeof it.services === "string" ? it.services : null);
    const badges = [OFFICIAL(`LTA bus stop (position, code) — ${srcOf("bus")}`)]; if (it.n) badges.push({ text: "OSM", kind: "osm", title: "stop name from OpenStreetMap (ODbL), matched by stop code" });
    return { key: `transport:${it.key}`, title: it.n || (it.code ? `Bus stop ${it.code}` : "Bus stop"), subtitle: `Bus stop${it.code ? ` · code ${it.code}` : ""}`, badges,
      rows: [["Stop code", it.code], ["Name", it.n ? `${it.n} (OpenStreetMap, matched by code)` : null], ["Road", it.road], ["Services", services], ["Nearest MRT", st ? `${st.name}${st.codes?.length ? ` (${st.codes.join(" · ")})` : ""} · ${st.dist_m} m` : null], groundRow(it), ["Dataset", srcOf("bus")]],
      actions: actionsFor(it), source: `${srcOf("bus")} · ${licOf("bus")} · name: OpenStreetMap contributors (ODbL), joined by stop code${services ? "" : " · bus services need the LTA DataMall key (phase 2)"}` };
  }
  if (it.k === "exit") {
    const st = railNear(it, 400); let n = 0; for (const o of items) if (o.k === "exit" && o.station === it.station) n++;
    return { key: `transport:${it.key}`, title: `${it.station} — ${exitLabel(it)}`, subtitle: "MRT station exit", badges: [OFFICIAL(`LTA MRT Station Exit — ${srcOf("exit")}`)],
      rows: [["Station", it.station], ["Exit", exitLabel(it)], ["Lines", st?.lines?.length ? st.lines.join(" · ") : null], ["Station codes", st?.codes?.length ? st.codes.join(" · ") : null], ["Exits at this station", n ? String(n) : null], groundRow(it), ["Dataset", srcOf("exit")]],
      actions: actionsFor(it), source: `${srcOf("exit")} · ${licOf("exit")}` };
  }
  if (it.k === "park") {
    const r = it.rec || {}, yn = v => v == null || v === "" ? null : /^y(es)?$/i.test(String(v)) ? "yes" : /^n(o)?$/i.test(String(v)) ? "no" : String(v);
    return { key: `transport:${it.key}`, title: it.n || "Car park", subtitle: `${it.type || "Car park"} · HDB`, badges: [OFFICIAL(`HDB car park — ${srcOf("park")}`)],
      rows: [["Car park code", it.code || r.car_park_no], ["Type", it.type], ["Decks", Number.isFinite(+r.decks) && +r.decks > 0 ? fmtNum(r.decks) : null], ["Basement", yn(r.basement)], ["Gantry height", Number.isFinite(+r.gantry_m) && +r.gantry_m > 0 ? `${fmtNum(r.gantry_m, 1)} m` : null],
        ["Parking system", r.system ? title(r.system) : null], ["Short-term parking", r.short_term ? title(r.short_term) : null], ["Free parking", r.free ? (/^no$/i.test(r.free) ? "no" : title(r.free)) : null], ["Night parking", yn(r.night)], ["Lots", r.lots != null ? fmtNum(r.lots) : null], ["Agency", r.agency || "HDB"], groundRow(it), ["Dataset", r.src || srcOf("park")]],
      actions: actionsFor(it), source: `${r.src || srcOf("park")} · ${licOf("park")}${r.lots == null ? " · lot counts are not in this file (live availability = phase 2)" : ""}` };
  }
  const r = it.rec || {}, extra = Object.entries(r).filter(([k, v]) => v != null && v !== "" && typeof v !== "object" && !/^(lon|lat|lng|longitude|latitude|n|name|code|id|type|src)$/i.test(k)).slice(0, 12).map(([k, v]) => [title(k.replace(/_/g, " ")), String(v)]);
  return { key: `transport:${it.key}`, title: it.n || "Taxi stand", subtitle: `Taxi stand${it.type ? ` · ${it.type}` : ""}`, badges: [OFFICIAL(`LTA taxi stand — ${srcOf("taxi")}`)],
    rows: [["Code", it.code], ["Type", it.type], ...extra, groundRow(it), ["Dataset", r.src || srcOf("taxi")]], actions: actionsFor(it), source: `${r.src || srcOf("taxi")} · ${licOf("taxi")}` };
}
function cycleCard(idx) {
  const f = cycleFeats[idx]; if (!f) return; const p = f.properties || {}; let L = 0;
  for (const raw of K.geomLines(f.geometry)) { const l = K.cleanLine(raw); if (l) L += K.lineLengthM(l); }
  return { key: `transport:c:${idx}`, title: `Cycling path — ${p.kind || "LTA network"}`, subtitle: "LTA cycling path · ground-clamped line", badges: [OFFICIAL(`LTA Cycling Path — ${p.src || cycleSrc || srcOf("cycle")}`)],
    rows: [["Town / network", p.kind], ["Length", L ? `${fmtNum(L)} m` : null], ["Agency", p.agency || "Land Transport Authority"], ["Segment id", p.id], ["Dataset", p.src || cycleSrc || srcOf("cycle")]], source: `${p.src || cycleSrc || srcOf("cycle")} · ${licOf("cycle")}` };
}
function goThere(it) {
  const cam = T.camera.info(), brg = distM(it.lon, it.lat, cam.lon, cam.lat) > 5 ? bearing(it.lon, it.lat, cam.lon, cam.lat) : 180;
  let p = offsetM(it.lon, it.lat, brg, 9); const open = T.modules.get("buildings")?.nearestOpen; if (open) { try { p = open(p[0], p[1]); } catch {} }
  T.camera.mode("walk"); T.camera.lookAt(p[0], p[1], cfg.walk?.eye ?? 1.7, bearing(p[0], p[1], it.lon, it.lat), 2);
  T.ui.toast(`Beside ${it.k === "bus" ? `bus stop ${it.code || ""}`.trim() : it.k === "exit" ? `${it.station} ${exitLabel(it)}` : it.n || "the stand"} — W A S D to walk`, 3000);
}

/* ---------- manifest watcher: a file that was missing (taxi stands) appears → reload ---------- */
async function retryMissing({ changed }) {
  if (!changed || loading || destroyed) return;
  const missing = POINT_CLASSES.filter(k => have[k] === false); if (!missing.length) return;
  for (const k of missing) if (await K.dataExists(`${DIR}/${CLASS[k].file}`)) { console.info(`[transport] ${CLASS[k].file} appeared — reloading`); await loadAll(true); T.ui.toast(`Transport: ${CLASS[k].label.toLowerCase()} loaded`, 2200); return; }
}

/* ---------- module ---------- */
const toggle = (k, titleText) => ({ label: CLASS[k].label, kind: "toggle", title: titleText, get: () => opts[k] === true, set: v => setClass(k, v) });
const mod = {
  id: "transport", label: "Bus stops, exits & carparks", group: "Transport", defaultOn: false,
  provenance: "LTA bus stops + MRT station exits, HDB car parks, LTA cycling paths (data.gov.sg, Singapore Open Data Licence); bus-stop names matched from OpenStreetMap by stop code",
  badges: [OFFICIAL("LTA + HDB datasets via data.gov.sg (Singapore Open Data Licence): positions, codes, exits, car parks"), { text: "OSM", kind: "osm", title: "bus-stop NAMES only — OpenStreetMap, joined by stop code (official_manifest note)" }],
  attribution: ["LTA (data.gov.sg): bus stops, MRT station exits, cycling paths", "HDB (data.gov.sg): car parks"],
  datasets: ["bus_stops", "mrt_exits", "hdb_carparks", "cycling_paths"],
  legend: [[CLASS.bus.colour, "Bus stop"], [CLASS.exit.colour, "MRT exit"], [CLASS.park.colour, "Car park (HDB)"], [CLASS.taxi.colour, "Taxi stand"], [CLASS.cycle.colour, "Cycling path"]],
  controls: [
    toggle("bus", "LTA bus stops (5,205) — orange points, code + name labels nearby"),
    toggle("exit", "LTA MRT station exits — lettered black markers"),
    toggle("park", "HDB car parks — blue P markers (surface, multi-storey, basement)"),
    toggle("taxi", "LTA taxi stands — drawn once data/twin/transport/taxi_stands.json exists (not fetched in phase 1)"),
    toggle("cycle", "LTA cycling paths — 3 MB GeoJSON fetched when switched on, drawn as ground-clamped green lines"),
    { label: "Reload files", kind: "button", title: "Re-read data/twin/transport/*.json (picks up files a pipeline lane added)", run: () => loadAll(true).then(() => T.ui.toast("Transport files re-read", 1800)) },
  ],
  async init(_T) {
    T = _T; scene = T.scene; K.initGround(scene);
    SBD = new C.NearFarScalar(150, 1.0, FAR, 0.55); DDC = new C.DistanceDisplayCondition(0, FAR); LBL_SBD = new C.NearFarScalar(100, 1.0, LABEL_H, 0.6); LBL_OFF = new C.Cartesian2(0, 4); SCRATCH3 = new C.Cartesian3();
    COL = { bus: K.color(CLASS.bus.colour), taxi: K.color(CLASS.taxi.colour) }; OUTLINE = C.Color.WHITE.withAlpha(0.95);
    prims = new C.PrimitiveCollection(); scene.primitives.add(prims); prims.show = false;
    pts = prims.add(new C.PointPrimitiveCollection()); bb = prims.add(new C.BillboardCollection({ scene })); labels = prims.add(new C.LabelCollection());
    makePool();
    offs.push(T.on("labels", () => updateLabels(lastCam)), T.on("theme", () => recolourPool()),
      T.on("terrain", () => { if (items.length && !building) seatAll("terrain ready"); }),            // main.js announces a (re)loaded grid; a camera step also notices a changed terrainStamp()
      T.on("search:select", r => { if (r?.module === "transport" && r.id) { const it = byKey.get(r.id); if (it) setTimeout(() => { if (!destroyed) T.ui.card(cardFor(it)); }, 300); } }));
    stopWatch = K.manifestWatch(retryMissing);
    await loadAll(false);
    applyVisibility();
  },
  setVisible(on) { visible = !!on; applyVisibility(); },
  onCamera(cam) { lastCam = cam; if (items.length && !building && terrainStamp() !== groundStamp) seatAll("grid changed"); applyVisibility(); },
  pick(picked) {
    const id = picked?.id; if (!id || id.module !== "transport") return;
    if (String(id.key).startsWith("c:")) return cycleCard(+String(id.key).slice(2));
    const it = byKey.get(id.key); return it ? cardFor(it) : undefined;
  },
  search(q) {
    const s = String(q || "").toLowerCase().trim(); if (s.length < 2) return []; const out = [];
    for (const it of items) {
      const i = it.hay.indexOf(s); if (i < 0) continue;
      const sub = it.k === "bus" ? `Bus stop${it.code ? ` ${it.code}` : ""}${it.road ? ` · ${it.road}` : ""}` : it.k === "exit" ? "MRT station exit" : it.k === "park" ? `${it.type || "Car park"} · HDB${it.code ? ` · ${it.code}` : ""}` : "Taxi stand";
      out.push({ score: (i === 0 ? 0 : 1) + it.hay.length / 200 + (opts[it.k] ? 0 : 0.3), label: it.k === "exit" ? `${it.station} ${exitLabel(it)}` : (it.n || tipOf(it)), sub, lon: it.lon, lat: it.lat, height: 350, id: it.key });
      if (out.length > 300) break;
    }
    out.sort((a, b) => a.score - b.score); return out.slice(0, 10);
  },
  stats() {
    return { bus_stops: counts.bus, mrt_exits: counts.exit, carparks: counts.park, taxi_stands: have.taxi ? counts.taxi : "no file", cycling_paths: opts.cycle ? counts.cycle : "off",
      drawn: prims?.show ? drawnN : 0, labels: prims?.show ? labelsShown : 0, label_pool: LABEL_MAX, cells_shown: shownCells.size, band, terrain: !T?.terrain ? "none" : bareGrid() ? "bare" : "surface", seated: seatedN, reseats, ground_stamp: groundStamp,
      files_missing: POINT_CLASSES.filter(k => have[k] === false).join(",") || 0 };
  },
  countNear(lon, lat, r = 300, k = null) { let n = 0; for (const it of items) { if (k && it.k !== k) continue; if (Math.abs(it.lon - lon) > 0.004 || Math.abs(it.lat - lat) > 0.004) continue; if (distM(lon, lat, it.lon, it.lat) <= r) n++; } return n; },
  destroy() {
    destroyed = true; buildGen++; seatGen++; if (stopWatch) { stopWatch(); stopWatch = null; }
    for (const off of offs) { try { off?.(); } catch {} } offs.length = 0;
    slotOf.clear(); lastCam = null; try { extraEl?.remove(); } catch {} K.clearPrims(P); try { scene.primitives.remove(prims); } catch {}
  },
};
export default mod;
