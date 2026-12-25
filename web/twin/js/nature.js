/* Singapore twin — nature module (lane P1). Parks, nature reserves, gardens and park connectors (NParks / URA via
   data.gov.sg, nature/parks.json by lane E2) as ground fills/lines with name labels; NParks Heritage Trees as tree glyphs
   with species; tree-conservation-area outlines; OSM trees from nature/trees tiles (points far, canopy sprites ≤ 400 m;
   coverage badge "OSM sample" until the index says nparks); OSM vegetation polygons (nature/woods.json) as light-green
   canopy fills at 35 %. Files that do not exist yet show "not fetched yet" in the layer row and load when they appear.
   Level of detail (perf pass 2026-12-24; main.js hides the whole module at the island band, ≥ 12 km):
   · parks + gardens, nature reserves, park connectors, tree-conservation outlines — one static terrain-classified ground
     primitive per class (one draw batch each), drawn at the district and street bands;
   · vegetation polygons (woods / grass / scrub) — street band only (< 2.5 km): built in onCamera for the 0.02° grid cells the
     view rectangle touches plus one cell of margin, rebuilt only when the view's own cells leave that built rectangle
     (hysteresis; a build capped at WOODS_MAX keeps the polygons nearest the camera and rebuilds on any cell change), the
     finished primitive replaces the old one so nothing blinks; released when the camera leaves the band or the layer is off;
     the panel count and stats().woods_drawn report what is visible (0 while the sub-toggle is off), woods_built what is held;
   · park / conservation-area name labels — a pool of ≤ LABEL_MAX labels re-pointed in onCamera to the nearest named areas
     (district) or to the areas whose footprint meets the view rectangle (street); no other label objects exist;
   · trees — streamed per grid tile below TREE_STREAM_H, points far, canopy sprites within TREE_NEAR.
   Ground (QA J-01 · F3, 2026-12-25): every tree point, canopy sprite, heritage-tree glyph + species label and park / conservation-area
   name label stands on the ground main.js serves + its own offset (PT_UP · height × CANOPY_K · HTREE_UP · LABEL_UP), surface model or
   bare-earth estimate alike (the module never assumes which — T.terrain.bare says; flat ellipsoid = 0). Mass seating — a tile as it is
   built, every heritage tree and name label, and all of them again when the grid changes (event "terrain", or a new / re-flagged
   T.terrain seen in tick: reseatAll) — reads T.terrain.heightAt, the bilinear grid the globe itself is rendered from (microseconds a call:
   the 982-tree tile 14_13 seats in about a millisecond). T.geo.groundHeight's rendered-mesh correction is a globe pick (≈ 0.4 ms; a whole
   tile would be 0.4 s of stall — F3), so it is spent only where a seat error could be seen and only from a per-frame queue (tick):
   canopy sprites within MESH_R of the camera and heritage glyphs within HER_R, street band only, nearest first, ≤ MESH_PER_FRAME picks and
   ≤ MESH_MS a frame; a corrected tree is read again once the camera stands less than half as high above the ground as when it was read
   (the globe refined meanwhile). Name labels (depth test off, LABEL_UP above the grid) never need the mesh.
   Park / reserve / connector / vegetation fills and outlines are terrain-classified ground primitives and need no height. */
import cfg from "./config.js?v=5";
import { esc, fmtNum, title, distM, ringCentroid, bboxOf } from "./util.js?v=5";
import * as K from "./icons.js?v=5";

const C = window.Cesium;
const OPTS_KEY = "sgtwin-nature-opts";
const FILES = { parks: `${cfg.paths.nature}/parks.json`, heritage: `${cfg.paths.nature}/heritage_trees.json`, tca: `${cfg.paths.nature}/tree_conservation.json`, woods: `${cfg.paths.nature}/woods.json`, trees: `${cfg.paths.nature}/trees/index.json` };
const TYPE = { park: ["#3aa655", 0.38, "Park"], nature_reserve: ["#1f7a3f", 0.42, "Nature reserve"], garden: ["#7bc96f", 0.42, "Garden"], park_connector: ["#39b54a", 1, "Park connector"], other: ["#55a86a", 0.35, "Green space"] };
const CANOPY = new Set(["wood", "forest", "scrub", "wetland", "orchard", "plant_nursery", "heath", "mangrove", "tree_row"]);
const GRASS = new Set(["grass", "meadow", "grassland", "village_green", "recreation_ground", "allotments", "farmland", "greenfield", "farmyard", "cemetery", "garden"]);
const TREE_NEAR = 400, TREE_FAR = 14000, TREE_STREAM_H = 12000;
const LABEL_MAX = 150;          // name labels alive at once (pool; nearest to the camera first)
const WOODS_MAX = 1500;         // vegetation polygons built for one view (nearest first) — bounds the main-thread rebuild
const WOODS_MARGIN = 1;         // grid cells of margin around the view rectangle
const PT_UP = 2, CANOPY_K = 0.62, HTREE_UP = 0.5, LABEL_UP = 3;   // metres above the ground: tree point · canopy centre = tree height × K (8 m when unknown) · heritage glyph + label · area name label
const MESH_R = TREE_NEAR + 50, HER_R = 2000;   // m from the camera (3-D) within which a canopy sprite / heritage glyph takes the rendered-mesh height — the sprite ring plus a few steps of walking · heritage glyphs stay legible to ~2 km
const MESH_PER_FRAME = 40, MESH_MS = 6;        // rendered-mesh picks drained from the queue per frame: a count cap and a time cap (≈ 0.4 ms a pick)
const FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif";
const streetH = () => cfg.lod?.streetH ?? 2500, islandH = () => cfg.lod?.islandH ?? 12000;

let T, scene, prims, gprims, labels, hbb, hlabels, pts, canopy, panel, lastCam = null, visible = true, stopWatch = null, loading = null, dead = false;
const have = { parks: false, heritage: false, tca: false, woods: false, trees: false };
const S = { parks: [], conns: [], htrees: [], tca: [], woods: [], index: null };
const P = {};                                                                      // static ground primitives: parks · reserves · conns · tca
const W = { key: null, rect: null, capped: false, prim: null, pending: null, pendingN: 0, since: 0, drawn: 0 };  // vegetation primitive for the current street-band cell range (rect = built rectangle, capped = hit WOODS_MAX)
const L = { pool: [], byKey: new Map(), free: [], key: null, drawn: 0 };           // name-label pool
const GZ = { ref: undefined, bare: false, built: null, reseats: 0, off: null };    // terrain grid the seats were read from (J-01): object, model flag, build stamp; reseats = tile/heritage passes
const MQ = { list: [], head: 0, dirty: false, hag: Infinity, picks: 0 };           // rendered-mesh queue (F3): trees nearest first, read index, rebuild flag, camera height above ground at the build, picks so far
const counts = new Map();                                                          // last value written to each panel counter (DOM written only on change)
const tiles = new Map(), tloading = new Map(); let tqueue = [], inflight = 0;
const opts = { parks: true, conns: true, heritage: true, trees: true, woods: true, tca: true };
try { Object.assign(opts, JSON.parse(localStorage.getItem(OPTS_KEY) || "{}")); } catch {}
const saveOpts = () => { try { localStorage.setItem(OPTS_KEY, JSON.stringify(opts)); } catch {} };
const idOf = (key, tip) => ({ module: "nature", key, tip });

/* ---------- camera helpers (cam.band / cam.bbox / cam.centre come from main.js; height thresholds when a field is missing) ---------- */
const bandOf = cam => cam.band || (cam.height < streetH() ? "street" : cam.height >= islandH() ? "island" : "district");
const bboxOfCam = cam => (Array.isArray(cam.bbox) && cam.bbox.length === 4 && cam.bbox.every(Number.isFinite)) ? cam.bbox : [cam.lon - 0.03, cam.lat - 0.03, cam.lon + 0.03, cam.lat + 0.03];
const centreOf = cam => cam.centre || { lon: cam.lon, lat: cam.lat };
const meets = (a, b) => a[0] <= b[2] && a[2] >= b[0] && a[1] <= b[3] && a[3] >= b[1];   // two [w,s,e,n] rectangles overlap
const contains = (o, i) => i[0] >= o[0] && i[1] >= o[1] && i[2] <= o[2] && i[3] <= o[3];  // rectangle o holds rectangle i
const unionBox = (a, b) => a ? [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[2], b[2]), Math.max(a[3], b[3])] : b;
/* Grid cells (cfg.grid, 0.02°) a rectangle touches plus `margin` cells all round: a stable key and the cell range's own rectangle. */
function cellRange(bbox, margin) {
  const G = cfg.grid, c = G.cell || 0.02;
  const x0 = Math.floor((bbox[0] - G.lon0) / c) - margin, x1 = Math.floor((bbox[2] - G.lon0) / c) + margin;
  const y0 = Math.floor((bbox[1] - G.lat0) / c) - margin, y1 = Math.floor((bbox[3] - G.lat0) / c) + margin;
  return { key: `${x0}_${y0}_${x1}_${y1}`, rect: [G.lon0 + x0 * c, G.lat0 + y0 * c, G.lon0 + (x1 + 1) * c, G.lat0 + (y1 + 1) * c] };
}
/* Sort records that carry lon/lat by planar distance from a centre (good enough at 1.3° N; no trig per item). */
function nearestFirst(list, c) { const kx = Math.cos(c.lat * Math.PI / 180); for (const it of list) { const dx = (it.lon - c.lon) * kx, dy = it.lat - c.lat; it._d2 = dx * dx + dy * dy; } return list.sort((a, b) => a._d2 - b._d2); }
/* The twin has no 3D Tiles: classifying terrain only halves every ground primitive's stencil passes and draw commands. */
const terrainOnly = prim => { if (prim) prim.classificationType = C.ClassificationType.TERRAIN; return prim; };
const dropPrim = p => { if (p) try { gprims.remove(p); } catch {} };
/* Every panel counter goes through one memo, so a ≤ 4 Hz onCamera or a district-band release never rewrites unchanged DOM text (0 shows blank, as before). */
function setCount(id, n) { const v = n || null; if (counts.get(id) === v) return; counts.set(id, v); panel?.count(id, v); }
/* The vegetation count tells what is on screen: nothing while the sub-toggle hides the built primitive. */
const woodsShown = () => !!(W.prim && W.prim.show);
const woodsCount = () => setCount("woods", woodsShown() ? W.drawn : null);
/* Forget which pool label shows which area (a data re-read may renumber park:<idx>; destroy): every pool label hidden and free again. */
function resetLabelPool() { for (const l of L.pool) l.show = false; L.byKey.clear(); L.free = L.pool.slice(); L.key = null; L.drawn = 0; }

/* ---------- ground (QA J-01 · F3) ---------- */
/* gridAt = T.terrain.heightAt: the bilinear read of the grid the globe is rendered from (microseconds; surface model or bare-earth estimate
   alike — the module never assumes which; 0 on a flat ellipsoid). meshAt = T.geo.groundHeight: the rendered globe where it agrees with the
   DEM, else that same grid — a globe pick (≈ 0.4 ms), spent only through the per-frame queue below. Neither is ever NaN nor throws. */
function gridAt(lon, lat) { try { const f = T.terrain?.heightAt; if (typeof f !== "function") return 0; const h = f(lon, lat); return Number.isFinite(h) ? h : 0; } catch { return 0; } }
function meshAt(lon, lat) { try { if (typeof T.geo?.groundHeight !== "function") return gridAt(lon, lat); const h = T.geo.groundHeight(lon, lat); return Number.isFinite(h) ? h : gridAt(lon, lat); } catch { return gridAt(lon, lat); } }
const atGrid = (lon, lat, up) => C.Cartesian3.fromDegrees(lon, lat, gridAt(lon, lat) + up);
const groundNote = () => T.terrain ? (T.terrain.bare === true ? "bare-earth est." : "DEM surface model, est.") : "flat ellipsoid";
const groundRow = (g, m) => (T.terrain && Number.isFinite(g)) ? `${fmtNum(g, 1)} m (${groundNote()} · ${m ? "rendered terrain" : "DEM grid"})` : null;   // card row; omitted without terrain
/* Remember which terrain grid the seats were read from; terrainChanged() is three property reads per frame (tick). */
function noteTerrain() { const t = T.terrain; GZ.ref = t; GZ.bare = !!t && t.bare === true; GZ.built = t ? (t.built ?? null) : null; }
const terrainChanged = () => { const t = T.terrain; return t !== GZ.ref || (!!t && ((t.bare === true) !== GZ.bare || (t.built ?? null) !== GZ.built)); };
/* A seat record is a tile tree { lon, lat, height, g, m, mh, p: point, s: canopy sprite } or a heritage tree { …, b: glyph, l: species label }:
   g = the ground it stands on, m = 1 once that ground came from the rendered mesh, mh = camera height above ground at that read (Infinity =
   grid). place() moves whichever handles exist: point PT_UP and canopy centre height × CANOPY_K (8 m when unknown), glyph + label HTREE_UP. */
function place(t, g) {
  t.g = g;
  if (t.p) t.p.position = C.Cartesian3.fromDegrees(t.lon, t.lat, g + PT_UP);
  if (t.s) t.s.position = C.Cartesian3.fromDegrees(t.lon, t.lat, g + (t.height || 8) * CANOPY_K);
  if (t.b || t.l) { const p = C.Cartesian3.fromDegrees(t.lon, t.lat, g + HTREE_UP); if (t.b) t.b.position = p; if (t.l) t.l.position = p; }
}
const seatGrid = t => { t.m = 0; t.mh = Infinity; place(t, gridAt(t.lon, t.lat)); };                 // mass seating: the grid, microseconds a tree
const seatMesh = (t, hag) => { t.m = 1; t.mh = hag; MQ.picks++; place(t, meshAt(t.lon, t.lat)); };    // one globe pick — only ever called from meshPending
/* One tree tile on the grid (build, grid change). */
function seatTile(rec) { for (const t of rec.trees) seatGrid(t); GZ.reseats++; }
/* A new terrain grid (bare-earth swap, rebuild, late load): every seat is read again from the grid, once, synchronously (a few thousand
   bilinear reads, about a millisecond per thousand) — trees, heritage trees and the name labels (pool reset so refreshLabels re-points every
   label it keeps); the mesh queue then re-reads the near canopy sprites and heritage glyphs over the following frames. */
function reseatAll(why) {
  noteTerrain(); if (dead) return; let trees = 0;
  for (const rec of tiles.values()) { seatTile(rec); trees += rec.trees.length; }
  for (const t of S.htrees) seatGrid(t); if (S.htrees.length) GZ.reseats++;
  resetLabelPool(); refreshLabels(lastCam, true); queueMesh(lastCam);
  console.info(`[nature] re-seated ${trees} trees · ${S.htrees.length} heritage trees · ${L.drawn} labels on ${groundNote()} (${why})`);
}

/* ---------- rendered-mesh correction: a bounded queue (F3) ---------- */
/* needMesh: the seat came from the grid, or from the mesh while the camera stood more than twice as high above the ground as it does now
   (the globe has refined since; a handful of re-reads over a whole descent, none while walking or underground — hag is floored at 1 m). */
const needMesh = (t, hag) => t.m === 0 || hag < t.mh * 0.5;
/* Rebuild the queue for a camera: street band only; the trees of the loaded tiles whose cell lies within MESH_R of the camera, each within
   MESH_R in 3-D (camera to canopy centre — a sprite is drawn only inside TREE_NEAR of the camera, so a 2 km-high camera queues nothing), plus
   heritage trees within HER_R; nearest first. Runs per camera event (≤ 4 Hz: one planar distance per tree of ≤ 4 nearby tiles) and from
   tick() after a tile or the heritage list changed (MQ.dirty). Leaving the street band, hiding the module or losing T.geo.groundHeight
   empties it. */
function queueMesh(cam) {
  const q = MQ.list; MQ.dirty = false; q.length = 0; MQ.head = 0;
  if (!cam || !visible || !Number.isFinite(cam.height) || bandOf(cam) !== "street" || typeof T.geo?.groundHeight !== "function") return;
  const h = cam.height, hag = Math.max(1, h - gridAt(cam.lon, cam.lat)); MQ.hag = hag;
  const M = 111320, kx = Math.cos(cam.lat * Math.PI / 180);
  const d2 = (t, up) => { const dx = (t.lon - cam.lon) * kx * M, dy = (t.lat - cam.lat) * M, dz = h - (t.g + up); return dx * dx + dy * dy + dz * dz; };
  if (opts.trees && tiles.size) {
    const rx = MESH_R / (M * kx), ry = MESH_R / M, r2 = MESH_R * MESH_R;
    for (const rec of tiles.values()) {
      const b = rec.rect; if (cam.lon < b[0] - rx || cam.lon > b[2] + rx || cam.lat < b[1] - ry || cam.lat > b[3] + ry) continue;
      for (const t of rec.trees) if (needMesh(t, hag)) { const d = d2(t, (t.height || 8) * CANOPY_K); if (d <= r2) { t._d2 = d; q.push(t); } }
    }
  }
  if (opts.heritage) { const r2 = HER_R * HER_R; for (const t of S.htrees) if (needMesh(t, hag)) { const d = d2(t, HTREE_UP); if (d <= r2) { t._d2 = d; q.push(t); } } }
  if (q.length > 1) q.sort((a, b) => a._d2 - b._d2);
}
/* Drain the queue: ≤ MESH_PER_FRAME picks and ≤ MESH_MS per frame, nearest first; entries unloaded or already read meanwhile are skipped. */
function meshPending() {
  const q = MQ.list; if (MQ.head >= q.length) return;
  const t0 = performance.now(), hag = MQ.hag; let n = 0;
  while (MQ.head < q.length && n < MESH_PER_FRAME) { const t = q[MQ.head++]; if (t.gone || !needMesh(t, hag)) continue; seatMesh(t, hag); n++; if (performance.now() - t0 >= MESH_MS) break; }
  if (MQ.head >= q.length) { q.length = 0; MQ.head = 0; }
}

/* ---------- loading ---------- */
async function get(key, fresh) { try { const d = await K.loadJSON(FILES[key], { fresh }); have[key] = true; return d; } catch { have[key] = false; return null; } }
async function loadAll(fresh) {
  if (loading) return loading;
  loading = (async () => {
    const [parks, her, tca, woods, index] = await Promise.all([get("parks", fresh), get("heritage", fresh), get("tca", fresh), get("woods", fresh), get("trees", fresh)]);
    if (dead) return;                                        // destroyed while the files were loading: the collections are gone
    buildParks(parks); buildHeritage(her); buildTCA(tca); buildWoods(woods);
    S.index = index; if (fresh) { for (const k of [...tiles.keys()]) unloadTile(k); } if (lastCam) mod.onCamera(lastCam);
    applyVisibility(); updatePanel();
    console.info(`[nature] parks ${S.parks.length} · connectors ${S.conns.length} · heritage trees ${S.htrees.length} · woods ${S.woods.length} · tree tiles ${S.index ? Object.keys(S.index.tiles || {}).length : 0} (${S.index?.coverage || "none"})`);
  })();
  try { await loading; } finally { loading = null; }
}
const parkType = p => { const t = String(p.type || p.kind || "").toLowerCase(); if (TYPE[t]) return t; const n = `${p.name || p.NAME || ""} ${t}`; if (/nature reserve|reserve/i.test(n)) return "nature_reserve"; if (/connector|pcn/i.test(n)) return "park_connector"; if (/garden/i.test(n)) return "garden"; return p.type || p.kind ? "other" : "park"; };
const parkName = p => p.name || p.NAME || p.n || p.PARK || null;
function labelOpts(lc, far, extra) {
  return { font: `600 12px ${FONT}`, fillColor: lc.fill, outlineColor: lc.outline, outlineWidth: 3, style: C.LabelStyle.FILL_AND_OUTLINE, verticalOrigin: C.VerticalOrigin.CENTER, horizontalOrigin: C.HorizontalOrigin.CENTER,
    scaleByDistance: new C.NearFarScalar(800, 1.0, 20000, 0.6), distanceDisplayCondition: new C.DistanceDisplayCondition(0, far), disableDepthTestDistance: Number.POSITIVE_INFINITY, ...extra };
}
/* What a pool label shows for a named park: position, text, pick id, font and visible range by area — built once, applied in refreshLabels. */
const parkLabel = (idx, it, id) => ({ key: `park:${idx}`, lon: it.lon, lat: it.lat, text: it.name, id,
  ddc: new C.DistanceDisplayCondition(0, it.areaHa > 100 ? 45000 : it.areaHa > 20 ? 16000 : it.areaHa > 4 ? 7000 : 3000), font: `${it.areaHa > 20 ? 600 : 500} ${it.areaHa > 100 ? 13 : 11.5}px ${FONT}` });
function buildParks(doc) {
  K.removePrim(P, "parks"); K.removePrim(P, "reserves"); K.removePrim(P, "conns"); S.parks = []; S.conns = []; resetLabelPool();
  const feats = doc?.features || doc?.parks || doc?.items || (Array.isArray(doc) ? doc : null); if (!feats) return;
  const fills = [], rfills = [], lines = [];
  for (const f of feats) {
    const p = f.properties || {}; const type = parkType(p); const name = parkName(p); const [hex, alpha, tl] = TYPE[type] || TYPE.other; const col = K.color(hex, alpha);
    const rings = K.geomRings(f.geometry).map(r => ({ outer: K.cleanRing(r.outer), holes: r.holes })).filter(r => r.outer);
    const lns = K.geomLines(f.geometry).map(K.cleanLine).filter(Boolean);
    if (rings.length) {
      const areaHa = Number.isFinite(+p.area_ha) ? +p.area_ha : K.polyAreaHa(rings); const idx = S.parks.push({ p, type, name, areaHa, rings }) - 1; const it = S.parks[idx]; const i = idOf(`park:${idx}`, `${name || tl} · ${tl}`);
      const bucket = type === "nature_reserve" ? rfills : fills;
      for (const r of rings) { try { bucket.push(K.polygonInstance(r, { color: col, id: i, ground: true })); } catch (e) { console.warn("[nature] park polygon", name, e.message); } }
      let big = rings[0].outer, bb = null; for (const r of rings) { if (K.ringAreaM2(r.outer) > K.ringAreaM2(big)) big = r.outer; bb = unionBox(bb, bboxOf(r.outer)); }
      const [cx, cy] = ringCentroid(big); it.lon = cx; it.lat = cy; it.bb = bb;
      if (name) it.lab = parkLabel(idx, it, i);
    }
    if (lns.length) { const idx = S.conns.push({ p, type, name, len: lns.reduce((a, l) => a + K.lineLengthM(l), 0) }) - 1; const i = idOf(`conn:${idx}`, `${name || tl} · ${type === "park_connector" ? "park connector" : tl}`);
      for (const l of lns) { try { lines.push(K.lineInstance(l, { width: type === "park_connector" ? 3 : 2, color: K.color(hex, 0.95), id: i, ground: true })); } catch {} } }
  }
  K.addPrim(P, "parks", terrainOnly(K.fillPrimitive(fills, { ground: true, translucent: true })), gprims);
  K.addPrim(P, "reserves", terrainOnly(K.fillPrimitive(rfills, { ground: true, translucent: true })), gprims);
  K.addPrim(P, "conns", terrainOnly(K.linePrimitive(lines, { ground: true })), gprims);
}
function buildHeritage(doc) {
  hbb.removeAll(); hlabels.removeAll(); for (const t of S.htrees) t.gone = true; S.htrees = []; MQ.dirty = true;
  if (!doc) return; const lc = K.labelColors(T);
  const list = Array.isArray(doc) ? doc : doc.trees || doc.rows || doc.items || null;
  const rows = list ? list.map(r => Array.isArray(r) ? r : [r.lon, r.lat, r.species || r.n || r.name, r.girth_m ?? r.girth ?? null, r.height_m ?? r.height ?? null, r.id])
    : (doc.features || []).map(f => [f.geometry?.coordinates?.[0], f.geometry?.coordinates?.[1], f.properties?.species || f.properties?.NAME || f.properties?.name, f.properties?.girth_m ?? f.properties?.girth ?? null, f.properties?.height_m ?? f.properties?.HT ?? null, f.properties?.id]);
  const img = K.treeCanvas("#2e7d32", "#f0c419", 32);
  for (const r of rows) {
    if (r[0] == null || r[1] == null || !Number.isFinite(+r[0]) || !Number.isFinite(+r[1])) continue;
    const num = v => (v == null || v === "" || !Number.isFinite(+v)) ? null : +v;
    const idx = S.htrees.push({ lon: +r[0], lat: +r[1], species: r[2] || null, girth: num(r[3]), height: num(r[4]), id: r[5] ?? null, b: null, l: null, g: 0, m: 0, mh: Infinity }) - 1;
    const t = S.htrees[idx]; const i = idOf(`htree:${idx}`, `Heritage tree · ${t.species || "species unknown"}`);
    t.g = gridAt(t.lon, t.lat); const pos = C.Cartesian3.fromDegrees(t.lon, t.lat, t.g + HTREE_UP);   // grid ground + HTREE_UP (J-01), not an absolute 0.5 m; the mesh read comes from the queue (F3)
    const b = hbb.add({ position: pos, verticalOrigin: C.VerticalOrigin.BOTTOM, scale: 0.8, scaleByDistance: new C.NearFarScalar(300, 1.0, 8000, 0.45), distanceDisplayCondition: new C.DistanceDisplayCondition(0, 25000), disableDepthTestDistance: Number.POSITIVE_INFINITY, id: i });
    b.setImage("p1-heritage-tree", img); t.b = b;
    if (t.species) t.l = hlabels.add({ position: pos, text: t.species, id: i, ...labelOpts(lc, 900, { font: `italic 500 11px ${FONT}`, verticalOrigin: C.VerticalOrigin.TOP, pixelOffset: new C.Cartesian2(0, 3), scaleByDistance: new C.NearFarScalar(100, 1.0, 900, 0.6) }) });
  }
  if (S.htrees.length) GZ.reseats++;
}
function buildTCA(doc) {
  K.removePrim(P, "tca"); S.tca = []; resetLabelPool(); const feats = doc?.features || doc?.areas || doc?.items || (Array.isArray(doc) ? doc : null); if (!feats) return; const inst = [], col = K.color("#1b5e20", 0.9);
  for (const f of feats) { const p = f.properties || {}; const name = p.name || p.NAME || "Tree conservation area"; const idx = S.tca.push({ p, name }) - 1; const it = S.tca[idx]; const i = idOf(`tca:${idx}`, `${name} · tree conservation area`);
    const rings = K.geomRings(f.geometry).map(r => K.cleanRing(r.outer)).filter(Boolean);
    for (const r of rings) { try { inst.push(K.lineInstance(r, { width: 2.5, color: col, id: i, ground: true })); } catch {} }
    for (const raw of K.geomLines(f.geometry)) { const l = K.cleanLine(raw); if (l) try { inst.push(K.lineInstance(l, { width: 2.5, color: col, id: i, ground: true })); } catch {} }
    if (rings[0]) { const [cx, cy] = ringCentroid(rings[0]); it.lon = cx; it.lat = cy; it.bb = rings.reduce((b, r) => unionBox(b, bboxOf(r)), null);
      it.lab = { key: `tca:${idx}`, lon: cx, lat: cy, text: `${name}\ntree conservation area`, id: i, ddc: new C.DistanceDisplayCondition(0, 12000), font: `500 11px ${FONT}` }; } }
  K.addPrim(P, "tca", terrainOnly(K.linePrimitive(inst, { ground: true })), gprims);
}
/* Vegetation polygons are only indexed here (clean rings + bounding box + colour); refreshWoods builds the ones the street view needs. */
function buildWoods(doc) {
  releaseWoods(); S.woods = []; if (!doc?.features) return; const cCanopy = K.color("#8fd19e", 0.35), cGrass = K.color("#b7e4a8", 0.2), cOther = K.color("#cfe3c0", 0.18);
  for (const f of doc.features) { const p = f.properties || {}; const kind = p.kind || p.natural || p.landuse || "vegetation"; if (/sand|beach|bare_rock|mud|reef|coastline/.test(kind)) continue;
    const rings = []; let bb = null;
    for (const r of K.geomRings(f.geometry)) { const outer = K.cleanRing(r.outer); if (!outer) continue; rings.push({ outer, holes: r.holes }); bb = unionBox(bb, bboxOf(outer)); }
    if (!rings.length) continue;
    const idx = S.woods.push({ p, kind, rings, bb, lon: (bb[0] + bb[2]) / 2, lat: (bb[1] + bb[3]) / 2, col: CANOPY.has(kind) ? cCanopy : GRASS.has(kind) ? cGrass : cOther }) - 1;
    S.woods[idx].id = idOf(`wood:${idx}`, `${title(kind.replace(/_/g, " "))} (OSM)`); }
}

/* ---------- vegetation polygons: street band only, the view's grid cells + margin, swapped in once the new primitive is ready ---------- */
function refreshWoods(cam) {
  if (!visible || !cam || !S.woods.length || bandOf(cam) !== "street") { releaseWoods(); return; }
  if (W.prim) { W.prim.show = opts.woods; woodsCount(); }
  if (!opts.woods) return;                                   // sub-toggle off: keep what is built, build nothing new
  const bbox = bboxOfCam(cam), view = cellRange(bbox, 0);
  /* Hysteresis: the built rectangle carries WOODS_MARGIN cells all round, so a view edge crossing a 0.02° line while panning or
     turning is no reason to rebuild as long as the view's own cells still sit inside it. A capped build (over WOODS_MAX candidates,
     nearest kept) covers only the camera's neighbourhood, so it keeps rebuilding whenever the view's cells change. */
  const stale = (W.rect && !W.capped) ? !contains(W.rect, view.rect) : view.key !== W.key;
  if (stale) {
    const { rect } = cellRange(bbox, WOODS_MARGIN); W.key = view.key; W.rect = rect;
    let sel = []; for (const it of S.woods) if (meets(it.bb, rect)) sel.push(it);
    W.capped = sel.length > WOODS_MAX;
    // rank by the camera's own position: cam.centre is the screen-centre ground pick, 5–15 km ahead at a shallow pitch, which left the near field empty
    if (W.capped) sel = nearestFirst(sel, { lon: cam.lon, lat: cam.lat }).slice(0, WOODS_MAX);
    const inst = []; for (const it of sel) for (const r of it.rings) { try { inst.push(K.polygonInstance(r, { color: it.col, id: it.id, ground: true })); } catch {} }
    dropPrim(W.pending); W.pending = null; W.pendingN = 0;
    const prim = terrainOnly(K.fillPrimitive(inst, { ground: true, translucent: true }));
    if (!prim) { dropPrim(W.prim); W.prim = null; W.drawn = 0; woodsCount(); }
    else { prim.show = false; gprims.add(prim); W.pending = prim; W.pendingN = sel.length; W.since = performance.now(); }   // hidden while the workers build it
  }
  swapWoods();
}
function swapWoods() {
  const p = W.pending; if (!p) return;
  if (!p.ready && performance.now() - W.since < 4000) return;   // still in the web workers; a ready flag that never comes falls through after 4 s
  dropPrim(W.prim); W.prim = p; W.pending = null; W.drawn = W.pendingN; W.pendingN = 0; p.show = visible && opts.woods; woodsCount();
}
function releaseWoods() {
  if (!W.pending && !W.prim && W.key == null) return;        // nothing held (every district-band onCamera lands here): no work, no DOM write
  dropPrim(W.pending); dropPrim(W.prim); W.pending = W.prim = null; W.key = null; W.rect = null; W.capped = false; W.drawn = W.pendingN = 0; woodsCount();
}

/* ---------- name labels: a pool of ≤ LABEL_MAX labels re-pointed to the areas the camera needs ---------- */
function refreshLabels(cam, force) {
  if (!visible || !cam || T.state.labels === false) { if (L.byKey.size) resetLabelPool(); else L.key = null; return; }
  const band = bandOf(cam); let cands = [];
  if (band === "street") { const [w, s, e, n] = bboxOfCam(cam), m = cfg.grid.cell || 0.02, r = [w - m, s - m, e + m, n + m];
    if (opts.parks) for (const it of S.parks) if (it.lab && meets(it.bb, r)) cands.push(it);
    if (opts.tca) for (const it of S.tca) if (it.lab && meets(it.bb, r)) cands.push(it); }
  else { if (opts.parks) for (const it of S.parks) if (it.lab) cands.push(it); if (opts.tca) for (const it of S.tca) if (it.lab) cands.push(it); }
  if (cands.length > LABEL_MAX) cands = nearestFirst(cands, centreOf(cam)).slice(0, LABEL_MAX);
  const key = cands.map(it => it.lab.key).sort().join("|");
  if (!force && key === L.key) return; L.key = key;
  const want = new Set(); for (const it of cands) want.add(it.lab.key);
  for (const [k, l] of L.byKey) if (!want.has(k)) { l.show = false; L.byKey.delete(k); L.free.push(l); }
  const lc = K.labelColors(T);
  for (const it of cands) { const k = it.lab.key; if (L.byKey.has(k)) continue; let l = L.free.pop(); if (!l) { if (L.pool.length >= LABEL_MAX) break; l = labels.add(labelOpts(lc, 1e6, { text: "" })); L.pool.push(l); } pointLabel(l, it.lab); L.byKey.set(k, l); }
  L.drawn = L.byKey.size;
}
/* The label's height is read when it is (re)pointed — grid ground + LABEL_UP (J-01) — so a pool label never carries the old area's seat; labels
   draw without a depth test, so the rendered-mesh pick would buy nothing (F3: up to LABEL_MAX picks per re-point avoided). */
function pointLabel(l, lab) { l.position = atGrid(lab.lon, lab.lat, LABEL_UP); l.text = lab.text; l.id = lab.id; l.font = lab.font; l.distanceDisplayCondition = lab.ddc; l.show = true; }

/* ---------- OSM / NParks tree tiles (streamed by camera) ---------- */
function unloadTile(k) { const t = tiles.get(k); if (!t) return; for (const p of t.pts) pts.remove(p); for (const b of t.sprites) canopy.remove(b); for (const tr of t.trees) tr.gone = true; tiles.delete(k); MQ.dirty = true; }
function buildTile(k, doc) {
  const [tx, ty] = k.split("_").map(Number), G = cfg.grid, c = G.cell || 0.02;
  const o = doc.o || T.geo.tileOrigin(tx, ty); const species = doc.species || []; const rows = doc.t || [];
  const rec = { pts: [], sprites: [], trees: [], src: doc.coverage || S.index?.coverage || "osm", rect: [G.lon0 + tx * c, G.lat0 + ty * c, G.lon0 + (tx + 1) * c, G.lat0 + (ty + 1) * c] };
  const green = K.color("#2f8f46"), dark = K.color("#1b4d27"); const img = K.canopyCanvas("#3f9a4a");
  for (let i = 0; i < rows.length; i++) {
    const r = rows[i]; const lon = o[0] + r[0] * 1e-6, lat = o[1] + r[1] * 1e-6; const sp = species[r[2]] || "";
    const num = v => (v == null || v === "" || !Number.isFinite(+v)) ? null : +v; const h = num(r[3]), girth = num(r[4]);
    const g = gridAt(lon, lat);                                                          // J-01 / F3: one GRID read per tree, shared by point and sprite; the rendered-mesh read comes from the queue
    const t = { lon, lat, species: sp, height: h, girth, g, m: 0, mh: Infinity, p: null, s: null }; rec.trees.push(t);
    const id = idOf(`tree:${k}:${i}`, `${sp || "Tree (species unknown)"}${h ? ` · ${h} m` : ""} · ${rec.src === "nparks" ? "NParks" : "OSM"}`);
    t.p = pts.add({ position: C.Cartesian3.fromDegrees(lon, lat, g + PT_UP), pixelSize: 4, color: green, outlineColor: dark, outlineWidth: 1, distanceDisplayCondition: new C.DistanceDisplayCondition(TREE_NEAR - 20, TREE_FAR), id }); rec.pts.push(t.p);
    const hh = h || 8, dia = Math.max(3, Math.min(22, hh * 0.65));
    t.s = canopy.add({ position: C.Cartesian3.fromDegrees(lon, lat, g + hh * CANOPY_K), sizeInMeters: true, width: dia, height: dia, distanceDisplayCondition: new C.DistanceDisplayCondition(0, TREE_NEAR), id }); t.s.setImage("p1-canopy", img); rec.sprites.push(t.s);
  }
  tiles.set(k, rec); GZ.reseats++; MQ.dirty = true;                                      // the near sprites take the mesh height from tick()
}

async function fetchTile(k) {
  for (let attempt = 0; ; attempt++) {
    try { const r = await fetch(T.data.url(`${cfg.paths.nature}/trees/${k}.json`)); if (r.status === 404) return null; if (!r.ok) throw new Error(`HTTP ${r.status}`); return await r.json(); }
    catch (e) { if (attempt >= 3) throw e; await new Promise(res => setTimeout(res, 300 * (attempt + 1) + Math.random() * 250)); }
  }
}
function pump() {
  while (inflight < (cfg.maxConcurrentFetch || 4) && tqueue.length) {
    const k = tqueue.shift(); if (tiles.has(k) || tloading.has(k)) continue; tloading.set(k, true); inflight++;
    fetchTile(k).then(doc => { if (doc && tloading.has(k) && visible && opts.trees) buildTile(k, doc); }).catch(e => console.warn("[nature] tree tile", k, e.message)).finally(() => { tloading.delete(k); inflight--; pump(); });
  }
}
function streamTrees(cam) {
  if (!S.index?.tiles || !visible || !opts.trees) return;
  if (cam.height > TREE_STREAM_H) { for (const k of [...tiles.keys()]) unloadTile(k); tqueue = []; return; }
  const want = cam.tiles.filter(k => S.index.tiles[k]); tqueue = want.filter(k => !tiles.has(k) && !tloading.has(k));
  const [cx, cy] = cam.tile.split("_").map(Number); const keep = (cam.radius ?? cfg.tileRadius) + (cfg.unloadMargin ?? 2);
  for (const k of [...tiles.keys()]) { const [tx, ty] = k.split("_").map(Number); if (Math.max(Math.abs(tx - cx), Math.abs(ty - cy)) > keep) unloadTile(k); }
  pump();
}

/* ---------- visibility / panel ---------- */
function applyVisibility() {
  if (dead) return;                                          // the "labels" event still reaches a destroyed module
  const on = visible, lab = T.state.labels !== false; const set = (k, v) => { if (P[k]) P[k].show = !!v; };
  set("parks", on && opts.parks); set("reserves", on && opts.parks); set("conns", on && opts.conns); set("tca", on && opts.tca);
  hbb.show = on && opts.heritage; hlabels.show = on && opts.heritage && lab; pts.show = on && opts.trees; canopy.show = on && opts.trees; labels.show = on && lab;
  if (!(on && opts.trees)) { for (const k of [...tiles.keys()]) unloadTile(k); tqueue = []; } else if (lastCam) streamTrees(lastCam);
  refreshWoods(lastCam); refreshLabels(lastCam, true);
}
function updatePanel() {
  const cov = S.index?.coverage || null; let treesDrawn = 0; for (const t of tiles.values()) treesDrawn += t.trees.length;
  panel.files([
    { label: "parks", ok: have.parks, note: have.parks ? `nature/parks.json · ${S.parks.length} areas, ${S.conns.length} connector lines` : "nature/parks.json not fetched yet (NParks Parks & Nature Reserves + URA Park Connector)" },
    { label: "heritage trees", ok: have.heritage, note: have.heritage ? `nature/heritage_trees.json · ${S.htrees.length} trees (NParks)` : "nature/heritage_trees.json not fetched yet" },
    { label: "tree conservation", ok: have.tca, note: have.tca ? `nature/tree_conservation.json · ${S.tca.length} areas` : "nature/tree_conservation.json not fetched yet" },
    { label: "trees", ok: have.trees, miss: !have.trees || cov !== "nparks", note: have.trees ? `${cov === "nparks" ? "NParks" : "OSM sample"} · ${fmtNum(S.index?.n ?? 0)} trees in ${Object.keys(S.index?.tiles || {}).length} tiles${cov !== "nparks" ? " (species mostly unknown; NParks data awaits an owner decision)" : ""}` : "nature/trees/index.json not fetched yet" },
    { label: "vegetation", ok: have.woods, note: have.woods ? `nature/woods.json · ${S.woods.length} OSM polygons · drawn for the view below ${streetH() / 1000} km` : "nature/woods.json not fetched yet" },
  ]);
  setCount("trees", treesDrawn); setCount("heritage", S.htrees.length); setCount("parks", S.parks.length); setCount("conns", S.conns.length); woodsCount(); setCount("tca", S.tca.length);
  // the coverage badge lives in the row's .tw-badges (a sibling of panel.el, not inside it): look it up on the row, or every updatePanel adds another chip
  const badge = mod._row?.querySelector(".p1-cov"); if (cov && cov !== "nparks") { if (!badge) mod._row?.querySelector(".tw-badges")?.insertAdjacentHTML("beforeend", `<span class="tw-b osm p1-cov" title="OSM natural=tree sample only; NParks tree data not yet licensed for use">OSM sample</span>`); } else badge?.remove();
}
function recolourLabels() { if (dead) return; const lc = K.labelColors(T); K.recolour(labels, lc); K.recolour(hlabels, lc); }

/* ---------- cards ---------- */
function parkCard(idx) {
  const it = S.parks[idx]; if (!it) return; const p = it.p; const tl = (TYPE[it.type] || TYPE.other)[2];
  const extra = Object.entries(p).filter(([k, v]) => v != null && v !== "" && typeof v !== "object" && !/^(name|NAME|type|kind|agency|area_ha|source|src|id)$/.test(k)).slice(0, 10).map(([k, v]) => [title(k.replace(/_/g, " ")), String(v)]);
  return { key: `nat:park:${idx}`, title: it.name || tl, subtitle: tl, badges: [{ text: "official", kind: "official", title: p.source || p.src || "NParks / URA via data.gov.sg" }],
    rows: [["Type", tl], ["Agency", p.agency || (it.type === "park_connector" ? "URA / NParks" : "NParks")], ["Area", it.areaHa ? `${fmtNum(it.areaHa, it.areaHa < 10 ? 1 : 0)} ha${Number.isFinite(+p.area_ha) ? "" : " (from polygon)"}` : null], ["Source", p.source || p.src || null], ...extra],
    actions: [{ label: "Fly to", run: () => { const span = Math.sqrt(it.areaHa * 10000); T.camera.flyTo({ lon: it.lon, lat: it.lat, height: Math.max(350, span * 1.6), heading: 0, pitch: -55, duration: 1.6 }); } },
      { label: "Walk in", title: "Walk mode at the park centre", run: () => { T.camera.mode("walk"); T.camera.lookAt(it.lon, it.lat, cfg.walk.eye, T.camera.info().heading, 0); T.ui.toast(`Inside ${it.name || tl} — W A S D to walk`, 3000); } }],
    source: `${p.source || p.src || "NParks Parks and Nature Reserves / URA Master Plan 2025 Park Connector (data.gov.sg)"} · Singapore Open Data Licence` };
}
function connCard(idx) { const it = S.conns[idx]; if (!it) return; const p = it.p; return { key: `nat:conn:${idx}`, title: it.name || "Park connector", subtitle: (TYPE[it.type] || TYPE.other)[2], badges: [{ text: "official", kind: "official" }],
  rows: [["Length", `${fmtNum(it.len / 1000, 1)} km`], ["Status", p.status || p.PRP_STATUS || null], ["Agency", p.agency || "URA / NParks"], ["Source", p.source || p.src || null]], source: `${p.source || p.src || "URA Master Plan Park Connector line (data.gov.sg)"} · Singapore Open Data Licence` }; }
function heritageCard(idx) { const t = S.htrees[idx]; if (!t) return; return { key: `nat:htree:${idx}`, title: t.species || "Heritage tree (species unknown)", subtitle: "NParks Heritage Tree", badges: [{ text: "official", kind: "official", title: "NParks Heritage Trees (data.gov.sg)" }],
  rows: [["Species", t.species || "species unknown"], ["Girth", t.girth != null ? `${fmtNum(t.girth, 1)} m` : null], ["Height", t.height != null ? `${fmtNum(t.height, 0)} m` : null], ["Ground", groundRow(t.g, t.m)], ["ID", t.id]],
  actions: [{ label: "Stand beside it", run: () => { T.camera.mode("walk"); const [lon, lat] = [t.lon + 0.00012, t.lat - 0.00008]; T.camera.lookAt(lon, lat, cfg.walk.eye, 300, 12); } }], source: "NParks Heritage Trees (data.gov.sg, Singapore Open Data Licence)" }; }
function treeCard(k, i) { const t = tiles.get(k)?.trees[i]; if (!t) return; const np = tiles.get(k).src === "nparks";
  return { key: `nat:tree:${k}:${i}`, title: t.species || "Tree", subtitle: t.species ? "tree" : "species unknown", badges: [np ? { text: "official", kind: "official", title: "NParks" } : { text: "OSM", kind: "osm", title: "OpenStreetMap natural=tree (ODbL)" }],
    rows: [["Species", t.species || "species unknown"], ["Girth", t.girth != null ? `${fmtNum(t.girth, 1)} m` : null], ["Height", t.height != null ? `${fmtNum(t.height, 0)} m` : null], ["Ground", groundRow(t.g, t.m)], ["Tile", k]], source: np ? "NParks tree data (data.gov.sg)" : "OpenStreetMap natural=tree (ODbL) — a sample of Singapore's trees; the full NParks inventory is not open data" }; }
function woodCard(idx) { const it = S.woods[idx]; if (!it) return; const p = it.p; return { key: `nat:wood:${idx}`, title: title(it.kind.replace(/_/g, " ")), subtitle: "vegetation polygon", badges: [{ text: "OSM", kind: "osm", title: "OpenStreetMap (ODbL)" }], rows: [["Kind", it.kind], ["Name", p.name || null], ["ID", p.id || null]], source: "OpenStreetMap natural/landuse polygons (ODbL) via nature/woods.json" }; }
function tcaCard(idx) { const it = S.tca[idx]; if (!it) return; const p = it.p; const rows = Object.entries(p).filter(([, v]) => v != null && v !== "" && typeof v !== "object").slice(0, 12).map(([k, v]) => [title(k.replace(/_/g, " ")), String(v)]);
  return { key: `nat:tca:${idx}`, title: it.name, subtitle: "Tree conservation area (NParks)", badges: [{ text: "official", kind: "official" }], rows, source: "NParks Tree Conservation Area (data.gov.sg, Singapore Open Data Licence)" }; }
function cardFor(key) { const [kind, ...rest] = key.split(":"); if (kind === "park") return parkCard(+rest[0]); if (kind === "conn") return connCard(+rest[0]); if (kind === "htree") return heritageCard(+rest[0]); if (kind === "tree") return treeCard(rest[0], +rest[1]); if (kind === "wood") return woodCard(+rest[0]); if (kind === "tca") return tcaCard(+rest[0]); }

/* ---------- manifest watcher ---------- */
async function retryMissing({ changed, manifest }) {
  if (loading || dead) return; const missing = Object.keys(FILES).filter(k => !have[k] || (k === "trees" && S.index?.coverage !== "nparks"));
  if (!missing.length) { if (stopWatch) { stopWatch(); stopWatch = null; } return; }
  for (const k of missing) { if (k === "trees" && have.trees) continue; if (await K.dataExists(FILES[k])) { console.info(`[nature] ${FILES[k]} appeared — reloading`); await loadAll(true); T.ui.toast("Nature: official files loaded", 2200); return; } }
  if (have.trees && S.index?.coverage !== "nparks") { try { const idx = await K.loadJSON(FILES.trees, { fresh: true }); if (idx?.coverage === "nparks") { console.info("[nature] tree coverage is now nparks — reloading"); await loadAll(true); } } catch {} }
}

/* ---------- module ---------- */
const mod = {
  id: "nature", label: "Parks & trees", group: "Nature", defaultOn: true,
  provenance: "NParks parks, nature reserves, heritage trees, tree conservation areas + URA park connectors (data.gov.sg) · trees + vegetation: OpenStreetMap",
  legend: [["#3aa655", "park"], ["#1f7a3f", "nature reserve"], ["#7bc96f", "garden"], ["#39b54a", "park connector"], ["#8fd19e", "canopy (OSM)"], ["#f0c419", "heritage tree"]],
  async init(_T) {
    T = _T; scene = T.scene; K.initGround(scene);
    prims = new C.PrimitiveCollection(); scene.primitives.add(prims); gprims = scene.groundPrimitives;
    labels = prims.add(new C.LabelCollection()); hbb = prims.add(new C.BillboardCollection({ scene })); hlabels = prims.add(new C.LabelCollection()); pts = prims.add(new C.PointPrimitiveCollection()); canopy = prims.add(new C.BillboardCollection({ scene }));
    panel = K.subPanel(mod);
    const tog = (k, label, colour, hint) => panel.toggle(k, label, opts[k], colour, v => { opts[k] = v; saveOpts(); applyVisibility(); updatePanel(); }, hint);
    tog("parks", "Parks & reserves", "#3aa655", "NParks Parks and Nature Reserves polygons"); tog("conns", "Park connectors", "#39b54a", "URA Park Connector Network lines"); tog("heritage", "Heritage trees", "#f0c419", "NParks Heritage Trees");
    tog("trees", "Trees", "#2f8f46", "Individual trees: points far, canopy sprites within 400 m"); tog("woods", "Vegetation (OSM)", "#8fd19e", `OpenStreetMap wood / forest / scrub / grass polygons — drawn for the view below ${streetH() / 1000} km`); tog("tca", "Tree conservation areas", "#1b5e20", "NParks Tree Conservation Area outlines");
    panel.action("Reload", () => loadAll(true).then(() => T.ui.toast("Nature layers re-read", 1800)), "Re-read nature/*.json");
    T.on("labels", applyVisibility); T.on("theme", recolourLabels);
    noteTerrain(); GZ.off = T.on("terrain", () => { if (!dead) reseatAll("terrain event"); });   // the core's grid swap (bare-earth) re-seats every tree; tick also watches T.terrain itself
    T.on("search:select", r => { if (r.module === "nature" && r.id) setTimeout(() => { const c = cardFor(r.id); if (c) T.ui.card(c); }, 300); });
    stopWatch = K.manifestWatch(retryMissing);
    await loadAll(false);
  },
  setVisible(on) { if (dead) return; visible = on; applyVisibility(); },
  onCamera(cam) {
    if (dead) return; lastCam = cam; if (!visible) return;
    streamTrees(cam); queueMesh(cam); refreshWoods(cam); refreshLabels(cam, false);
    let n = 0; for (const t of tiles.values()) n += t.trees.length; setCount("trees", n);
  },
  tick() { if (MQ.dirty) queueMesh(lastCam); if (MQ.head < MQ.list.length) meshPending(); if (W.pending) swapWoods(); if (terrainChanged()) reseatAll("T.terrain changed"); },   // per frame: ≤ MESH_PER_FRAME rendered-mesh picks (F3); promote a finished vegetation primitive; three property reads for the terrain grid
  pick(picked) { const id = picked?.id; if (!id || id.module !== "nature") return; return cardFor(id.key); },
  search(q) {
    const s = q.toLowerCase(); const out = [];
    for (let i = 0; i < S.parks.length; i++) { const it = S.parks[i]; if (!it.name) continue; const l = it.name.toLowerCase(), j = l.indexOf(s); if (j < 0) continue; out.push({ score: (j === 0 ? 0 : 1) + l.length / 200, label: it.name, sub: (TYPE[it.type] || TYPE.other)[2], lon: it.lon, lat: it.lat, height: Math.max(400, Math.sqrt(it.areaHa * 10000) * 1.6), id: `park:${i}` }); }
    for (let i = 0; i < S.htrees.length && out.length < 40; i++) { const t = S.htrees[i]; if (t.species && t.species.toLowerCase().includes(s)) out.push({ score: 2, label: t.species, sub: "heritage tree", lon: t.lon, lat: t.lat, height: 180, id: `htree:${i}` }); }
    out.sort((a, b) => a.score - b.score); return out.slice(0, 8);
  },
  stats() {
    let treesDrawn = 0, treesMesh = 0; for (const rec of tiles.values()) { treesDrawn += rec.trees.length; for (const t of rec.trees) treesMesh += t.m; } let heritageMesh = 0; for (const t of S.htrees) heritageMesh += t.m;
    let named = 0; for (const it of S.parks) if (it.lab) named++; for (const it of S.tca) if (it.lab) named++;
    return { parks: S.parks.filter(p => p.type !== "nature_reserve").length, reserves: S.parks.filter(p => p.type === "nature_reserve").length, connectors: S.conns.length, trees_drawn: treesDrawn, tree_tiles: tiles.size, trees_total: S.index?.n ?? 0,
      heritage_trees: S.htrees.length, woods: S.woods.length, woods_drawn: woodsShown() ? W.drawn : 0, woods_built: W.drawn, woods_capped: W.capped ? 1 : 0, woods_pending: W.pending ? 1 : 0, labels_drawn: L.drawn, labels_total: named, label_pool: L.pool.length, band: lastCam ? bandOf(lastCam) : null,
      conservation_areas: S.tca.length, nparks_coverage: S.index?.coverage === "nparks" ? 1 : 0, official_files: Object.values(have).filter(Boolean).length,
      terrain: T?.terrain ? 1 : 0, terrain_bare: T?.terrain?.bare === true ? 1 : 0, reseats: GZ.reseats,   // J-01: seats stand on the ground model (1 = DEM present, bare = bare-earth estimate); reseats = tile + heritage grid passes
      trees_mesh: treesMesh, heritage_mesh: heritageMesh, mesh_queue: MQ.list.length - MQ.head, mesh_picks: MQ.picks };   // F3: seats read from the rendered mesh · picks still queued · globe picks made in all
  },
  /* QA hook: feed documents directly (parks/heritage/tca/woods GeoJSON) without fetching; `Reload` restores the files. */
  _debugLoad(docs = {}) { if (docs.parks) { have.parks = true; buildParks(docs.parks); } if (docs.heritage) { have.heritage = true; buildHeritage(docs.heritage); } if (docs.tca) { have.tca = true; buildTCA(docs.tca); } if (docs.woods) buildWoods(docs.woods); applyVisibility(); updatePanel(); return mod.stats(); },
  /* After destroy every entry point is inert: removing `prims` destroys the label/billboard/point collections, so a later onCamera
     or setVisible(true) would otherwise call labels.add on a destroyed collection and rebuild vegetation into scene.groundPrimitives. */
  destroy() {
    if (dead) return; dead = true; visible = false; lastCam = null;
    if (stopWatch) { stopWatch(); stopWatch = null; } if (GZ.off) { try { GZ.off(); } catch {} GZ.off = null; }
    K.clearPrims(P); releaseWoods();
    tiles.clear(); tloading.clear(); tqueue = []; MQ.list.length = 0; MQ.head = 0; MQ.dirty = false;   // the tree points and sprites go with `prims` below; no per-tree removes
    try { scene.primitives.remove(prims); } catch {}
    L.pool.length = 0; L.free = []; L.byKey.clear(); L.key = null; L.drawn = 0; counts.clear();
    S.parks = []; S.conns = []; S.htrees = []; S.tca = []; S.woods = []; S.index = null;
  },
};
export default mod;
