/* Singapore twin — Utilities (lane U1): power grid, water, pipelines. OSM features from utilities/*.json (lane E1), facts
   joined from the hand-researched underground/known.json (capacity, opened, operator) where a name or a nearby point matches.
   Three layer rows: "Power grid" (this module), "Water", "Pipelines". Nothing invented: missing fields are omitted.
   Perf pass 2026-12-24 — camera bands come from main.js (street < 2.5 km, district < 12 km, island beyond; main.js hides all three
   rows at the island band and skips their tick/onCamera there):
   · every static polygon class is ONE GroundPrimitive (reservoirs · lakes · the largest river/canal/bay polygons · all power
     polygons) and canals + rivers (+ dam/weir lines) are ONE Primitive of PolylineGeometry instances — one draw command, no
     per-frame bookkeeping;
   · drains/streams/ditches, ponds/basins, the smaller water polygons and the minor water labels exist only at the street band:
     onCamera builds them for the 0.02° cells under the view (bbox + one cell of margin, clamped to ±2 cells of the camera),
     skips the rebuild while that cell window is unchanged (15 % height hysteresis at the 2.5 km edge), and releases them when
     the camera leaves or the row is hidden;
   · PolylineCollections (power lines, pipelines) share one Material per style and are added grouped by material, because a
     PolylineCollection starts a new draw command every time the material changes between consecutive polylines.
   Fix round 2026-12-25 (honesty H1 · perf review P7 + minors):
   · every row declares its badges (OSM + research · official names · approx) — main.js infers nothing from the provenance text;
   · Water and Pipelines are self-contained modules: declared as `children` of this one (main.js may register them with the parent
     row, so they exist at the island view and follow #layers= at boot) and registered here as a fallback on the first line of
     init(). Each row loads its own file once, the first time it is shown with the camera below the island band — also when Power
     grid is off — so nothing is fetched at the island view; a failed load clears its loader so main.js's "failed ↻" retry refetches,
     and every build starts by removing what an earlier (failed) build left in the scene;
   · the 9 MB official-names file is fetched + parsed in a Worker in an idle slot (only the names cross to the main thread);
   · every water feature draws somewhere (default fill · grey structure lines · street-range points), unnamed low-kV point
     substations and poles draw as 4 km dots, and a researched reservoir with no OSM polygon within 1.5 km gets an icon. */
import cfg from "./config.js?v=5";
import { esc, fmtNum, title, distM, ringsOf, ringCentroid } from "./util.js?v=5";
import { icon } from "./sign_canvas.js?v=5";

const C = window.Cesium;
let T, scene, labelsOn = true, lastCam = null, wired = false;
const shown = { power: false, water: false, pipes: false };    // what setVisible last asked for (a LOD-hidden row keeps main.js's _on = true)
const built = { power: false, water: false, pipes: false };    // data fetched and primitives in the scene
const loading = { known: null, power: null, water: null, pipes: null };   // memoised load promises; a rejected one is cleared so a retry refetches
const LABEL = { power: "Power grid", water: "Water", pipes: "Pipelines" };
const FONT = `600 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`;
const gh = (lon, lat) => T.terrain ? T.terrain.heightAt(lon, lat) : 0;
const pos = (lon, lat, h) => C.Cartesian3.fromDegrees(lon, lat, h);
const col = (hex, a = 1) => C.Color.fromCssColorString(hex).withAlpha(a);
const norm = s => String(s || "").toLowerCase().replace(/\b(pub|the|plant|station|power|factory|works|waterworks|reservoir)\b/g, "").replace(/[^a-z0-9]+/g, " ").trim();
const centroidOf = f => { if (f.geometry.type === "Point") return f.geometry.coordinates; const rings = ringsOf(f.geometry); const outer = rings.slice().sort((a, b) => b.length - a.length)[0]; return outer ? ringCentroid(outer) : null; };
const polysOf = g => g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
const linesOf = g => g.type === "LineString" ? [g.coordinates] : g.type === "MultiLineString" ? g.coordinates : [];

/* ---------- camera bands + 0.02° cell index for the street-band features ---------- */
const CELL = 0.02, STREET_H = cfg.lod?.streetH ?? 2500, ISLAND_H = cfg.lod?.islandH ?? 12000, WIN_R = 2;   // WIN_R cells each side of the camera ≈ ±4.4 km
const BUDGET = { minor: 600, poly: 400, labels: 120 };   // most features built per street window, nearest cells first (the rest draw as the camera nears them)
const bandOf = cam => cam.band || (cam.height < STREET_H ? "street" : cam.height >= ISLAND_H ? "island" : "district");
const camH = () => { try { return scene.camera.positionCartographic.height; } catch (e) { return Infinity; } };   // live camera height (main.js sends onCamera only to shown rows)
const allowedNow = () => camH() < ISLAND_H;   // the three rows are gated at the district band (config.js cfg.lod.gate): nothing is fetched from the island view
const cellIx = v => Math.floor(v / CELL);
function featBbox(g) {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
  const walk = a => { if (typeof a[0] === "number") { if (a[0] < w) w = a[0]; if (a[0] > e) e = a[0]; if (a[1] < s) s = a[1]; if (a[1] > n) n = a[1]; } else for (const b of a) walk(b); };
  walk(g.coordinates); return [w, s, e, n];
}
function indexInto(index, rec) { const [w, s, e, n] = rec.bb; for (let x = cellIx(w), x1 = cellIx(e); x <= x1; x++) for (let y = cellIx(s), y1 = cellIx(n); y <= y1; y++) { const k = `${x}_${y}`; let a = index.get(k); if (!a) index.set(k, a = []); a.push(rec); } }
/* cells under the view: (cam.bbox + one cell of margin) ∩ (camera cell ± WIN_R, stretched to the screen-centre ground point when
   that is near) — an oblique street view's bbox can reach the horizon; nearest cells first so the budgets cut the far ones. */
function windowOf(cam) {
  const [w, s, e, n] = cam.bbox || [cam.lon - 0.03, cam.lat - 0.03, cam.lon + 0.03, cam.lat + 0.03], cx = cellIx(cam.lon), cy = cellIx(cam.lat);
  const c = cam.centre && Math.abs(cam.centre.lon - cam.lon) < 0.08 && Math.abs(cam.centre.lat - cam.lat) < 0.08 ? cam.centre : null;
  const ccx = c ? cellIx(c.lon) : cx, ccy = c ? cellIx(c.lat) : cy;
  const x0 = Math.max(cellIx(w) - 1, Math.min(cx, ccx) - WIN_R), x1 = Math.min(cellIx(e) + 1, Math.max(cx, ccx) + WIN_R);
  const y0 = Math.max(cellIx(s) - 1, Math.min(cy, ccy) - WIN_R), y1 = Math.min(cellIx(n) + 1, Math.max(cy, ccy) + WIN_R);
  const cells = []; for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) cells.push({ k: `${x}_${y}`, d: (x - cx) ** 2 + (y - cy) ** 2 });
  cells.sort((a, b) => a.d - b.d);
  return { key: cells.length ? `${x0}_${y0}_${x1}_${y1}` : "none", cells: cells.map(o => o.k) };
}
function gather(index, cells, budget) { const seen = new Set(), out = []; for (const k of cells) { const a = index.get(k); if (!a) continue; for (const r of a) if (!seen.has(r)) { seen.add(r); out.push(r); } if (out.length >= budget) break; } return out; }
/* a slot holds one live primitive plus the replacement being built; the old one leaves only once the new one is ready (no flash) */
const slot = () => ({ cur: null, next: null, n: 0 });
function slotSet(s, prim, n) { if (s.next) scene.primitives.remove(s.next); s.next = null; s.n = n; if (!prim) { if (s.cur) scene.primitives.remove(s.cur); s.cur = null; return; } scene.primitives.add(prim); if (s.cur) s.next = prim; else s.cur = prim; }
function slotTick(s) { if (s.next && s.next.ready) { if (s.cur) scene.primitives.remove(s.cur); s.cur = s.next; s.next = null; } }
function slotClear(s) { for (const p of [s.cur, s.next]) if (p) scene.primitives.remove(p); s.cur = s.next = null; s.n = 0; }

/* ---------- shared setup + per-row loaders ---------- */
/* Each row owns its file and loads it once, when first needed: from init() when the row is on and the camera is already below the
   island band (main.js shows "loading…" and a "failed ↻" retry), otherwise from setVisible/onCamera the first time it is shown
   there. known.json (research facts) is shared by all three. */
function setup(_T) {
  if (wired) return; wired = true; T = _T; scene = T.scene; labelsOn = T.state.labels !== false;
  T.on("labels", on => { labelsOn = on; if (PW.labels) PW.labels.show = shown.power && on; for (const lc of [WT.labels, WT.slabels]) if (lc) lc.show = shown.water && on; if (PL.labels) PL.labels.show = shown.pipes && on; });
  T.on("theme", () => recolour([PW.labels, WT.labels, WT.slabels, PL.labels]));
}
const ensureKnown = () => loading.known || (loading.known = T.data.json(`${cfg.paths.underground}/known.json`).then(k => (known = Array.isArray(k) ? k : [])).catch(() => (known = [])));
const FILES = { power: "power.json", water: "water.json", pipes: "pipelines.json" };
function ensure(kind) {
  if (loading[kind]) return loading[kind];
  const u = cfg.paths.utilities;
  const p = (async () => {
    await ensureKnown();
    const fc = await T.data.json(`${u}/${FILES[kind]}`).catch(e => { if (kind === "pipes") return { features: [] }; throw e; });   // pipelines.json is optional
    if (kind === "power") buildPower(fc); else if (kind === "water") buildWater(fc); else buildPipelines(fc);
    built[kind] = true;
    applyShow(kind);
    if (kind === "water") loadOfficialNames(u);
  })();
  loading[kind] = p; p.catch(() => { loading[kind] = null; });
  return p;
}
/* a row shown before its data exists (hash deep link, parent off, lazy boot) loads it now — only with the camera below the island band */
function kick(kind) {
  if (built[kind] || loading[kind] || !allowedNow()) return;
  ensure(kind).catch(e => { console.warn(`[twin] utilities: ${LABEL[kind]} failed to load`, e); T.ui?.toast?.(`${LABEL[kind]} layer failed to load: ${e?.message || e}`, 4000); });
}
function applyShow(kind) {   // after a build: honour what main.js asked for while the data was loading
  if (kind === "power") powerVisible(shown.power);
  else if (kind === "water") { waterVisible(shown.water); if (shown.water && lastCam) waterCamera(lastCam); }
  else pipesVisible(shown.pipes);
}

/* ---------- shared builders ---------- */
function fillInstances(f, color, id) {
  const out = [];
  for (const poly of polysOf(f.geometry)) {
    if (!poly[0] || poly[0].length < 4) continue;
    try { out.push(new C.GeometryInstance({ geometry: new C.PolygonGeometry({ polygonHierarchy: new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(poly[0].flat()), poly.slice(1).filter(h => h.length >= 4).map(h => new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(h.flat())))), vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
      attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id })); } catch (e) { /* degenerate ring */ }
  }
  return out;
}
const addPrim = p => { if (p) scene.primitives.add(p); return p; };
function groundPrim(instances, show = false) { return instances.length ? new C.GroundPrimitive({ geometryInstances: instances, asynchronous: true, allowPicking: true, classificationType: C.ClassificationType.TERRAIN, show }) : null; }
function solidPrim(instances) { return instances.length ? new C.Primitive({ geometryInstances: instances, appearance: new C.PerInstanceColorAppearance({ closed: true, translucent: false }), asynchronous: true, allowPicking: true, show: false }) : null; }
/* static lines: one Primitive of PolylineGeometry instances = one draw command, built once on a worker (a PolylineCollection re-walks
   every polyline each frame to batch it by material) */
function lineInstance(line, h, width, color, id) {
  const ps = []; let px = NaN, py = NaN;
  for (const c of line) { if (c[0] === px && c[1] === py) continue; px = c[0]; py = c[1]; ps.push(pos(c[0], c[1], gh(c[0], c[1]) + h)); }
  return ps.length < 2 ? null : new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions: ps, width, vertexFormat: C.PolylineColorAppearance.VERTEX_FORMAT, arcType: C.ArcType.NONE }), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id });
}
function linePrim(instances, translucent, show = false) { return instances.length ? new C.Primitive({ geometryInstances: instances, appearance: new C.PolylineColorAppearance({ translucent }), asynchronous: true, allowPicking: true, show }) : null; }
/* PolylineCollection: one cached Material per style, polylines added sorted by style so equal materials sit next to each other */
const MATS = new Map();
function lineMat(hex, alpha, dash) { const k = `${hex}|${alpha}|${dash || 0}`; let m = MATS.get(k); if (!m) { m = dash ? C.Material.fromType("PolylineDash", { color: col(hex, alpha), dashLength: dash }) : C.Material.fromType("Color", { color: col(hex, alpha) }); m._twinKey = k; MATS.set(k, m); } return m; }
function addGrouped(pc, items) { items.sort((a, b) => (a.material._twinKey < b.material._twinKey ? -1 : a.material._twinKey > b.material._twinKey ? 1 : 0)); for (const it of items) pc.add(it); }
function makeLines() { const pc = new C.PolylineCollection(); pc.show = false; scene.primitives.add(pc); return pc; }
function makeLabels() { const l = new C.LabelCollection({ scene }); l.show = false; scene.primitives.add(l); return l; }
function makePoints() { const p = new C.PointPrimitiveCollection(); p.show = false; scene.primitives.add(p); return p; }
function addPoint(pc, lon, lat, h, colour, id, far = 4000, size = 5) { return pc.add({ position: pos(lon, lat, gh(lon, lat) + h), color: col(colour), pixelSize: size, outlineColor: C.Color.WHITE, outlineWidth: 1, distanceDisplayCondition: new C.DistanceDisplayCondition(0, far), id }); }
function addLabel(lc, lon, lat, h, text, id, near = 0, far = 6000, size = 12) {
  const p = T.palette();
  return lc.add({ position: pos(lon, lat, h), text, font: FONT.replace("12px", `${size}px`), fillColor: col(p.text), outlineColor: col(p.light ? "#ffffff" : "#0a0c10", 0.9), outlineWidth: 4, style: C.LabelStyle.FILL_AND_OUTLINE,
    pixelOffset: new C.Cartesian2(0, -16), disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new C.DistanceDisplayCondition(near, far), scaleByDistance: new C.NearFarScalar(800, 1, far, 0.6), id });
}
function recolour(lcs) { const p = T.palette(); for (const lc of lcs) if (lc) for (let i = 0; i < lc.length; i++) { const l = lc.get(i); l.fillColor = col(p.text); l.outlineColor = col(p.light ? "#ffffff" : "#0a0c10", 0.9); } }
function makeBillboards() { const b = new C.BillboardCollection({ scene }); b.show = false; scene.primitives.add(b); return b; }
function addIcon(bc, lon, lat, h, glyph, colour, id, far = 8000, shape) {
  const sp = icon(glyph, colour, { shape });
  return bc.add({ position: pos(lon, lat, h), image: sp.canvas, imageId: `icon:${glyph}:${colour}:${shape || "disc"}`, width: 22, height: 22, verticalOrigin: C.VerticalOrigin.CENTER, disableDepthTestDistance: Number.POSITIVE_INFINITY,
    distanceDisplayCondition: new C.DistanceDisplayCondition(0, far), scaleByDistance: new C.NearFarScalar(500, 1, far, 0.55), id });
}
const removeAll = ps => { for (const p of ps) if (p) scene.primitives.remove(p); };
const linkList = urls => urls?.length ? `<ul class="src-list">${urls.map(u => `<li><a href="${esc(u)}" target="_blank" rel="noopener">${esc(String(u).replace(/^https?:\/\/(www\.)?/, "").slice(0, 70))}</a></li>`).join("")}</ul>` : "";
const wikiRows = p => [["Wikipedia", p.wikipedia ? `<a href="https://en.wikipedia.org/wiki/${esc(encodeURIComponent(String(p.wikipedia).replace(/^en:/, "")))}" target="_blank" rel="noopener">${esc(String(p.wikipedia).replace(/^en:/, ""))}</a>` : null, { html: true }],
  ["Wikidata", p.wikidata ? `<a href="https://www.wikidata.org/wiki/${esc(p.wikidata)}" target="_blank" rel="noopener">${esc(p.wikidata)}</a>` : null, { html: true }]];

let known = [];
function knownNear(kind, lon, lat, maxM, name) {
  let best = null, bd = maxM;
  for (const k of known) { if (k.kind !== kind) continue; if (name && norm(k.name) && norm(name) && (norm(k.name) === norm(name) || norm(k.name).startsWith(norm(name)) || norm(name).startsWith(norm(k.name)))) return k;
    const d = distM(k.coords[0][0], k.coords[0][1], lon, lat); if (d < bd) { bd = d; best = k; } }
  return best;
}
function knownRows(k) { return k ? [["Operator (research)", k.operator], ["Opened", k.opened], ["Status", k.status], ["Capacity", k.capacity_mw ? `${fmtNum(k.capacity_mw)} MW` : k.capacity_m3 ? `${fmtNum(k.capacity_m3 / 1e6, 1)} million m³` : k.capacity_ml_d ? `${fmtNum(k.capacity_ml_d)} ML/day` : null], ["Fuel", k.fuel], ["Voltage (research)", k.voltage_kv ? `${fmtNum(k.voltage_kv)} kV` : null], ["Confidence", k.confidence]] : []; }
function knownHtml(k) { return k ? (k.notes ? `<p>${esc(k.notes)}</p>` : "") + linkList(k.sources) : ""; }
const nearAny = (cs, lon, lat, m) => cs.some(c => distM(c[0], c[1], lon, lat) < m);

/* ====================================================================== POWER ====================================================================== */
const PW = { feats: new Map(), lines: null, towers: null, fills: null, icons: null, labels: null, points: null };
const pwStats = { lines: 0, telecomCablesSkipped: 0, towers: 0, poles: 0, substationPolygons: 0, substationPoints: 0, plants: 0, generators: 0, generatorPolygons: 0, landings: 0, knownFacilities: 0 };
const pwMats = new Set();   // material keys used by this row (MATS is shared with the pipelines)
const kvColour = kv => kv >= 230 ? "#ef4444" : kv >= 132 ? "#f97316" : kv >= 66 ? "#f59e0b" : kv > 0 ? "#eab308" : "#9ca3af";
const kvWidth = kv => kv >= 400 ? 3.2 : kv >= 230 ? 2.8 : kv >= 132 ? 2.2 : kv >= 66 ? 1.8 : 1.4;
const SG_BBOX = [103.58, 1.15, 104.10, 1.48];
const ICON_KM = 8000;   // substation / transformer icons: within 8 km only (plants, interconnector landings and researched facilities keep their long range: few and landmark-scale)

function resetPower() {
  removeAll([PW.lines, PW.towers, PW.fills, PW.icons, PW.labels, PW.points]); PW.lines = PW.towers = PW.fills = PW.icons = PW.labels = PW.points = null;
  PW.feats.clear(); pwMats.clear(); for (const k in pwStats) pwStats[k] = 0; built.power = false;
}
function buildPower(fc) {
  resetPower();   // idempotent: a retry after a failed build starts from an empty scene
  PW.lines = makeLines(); PW.icons = makeBillboards(); PW.labels = makeLabels(); PW.points = makePoints();
  const towerInst = [], fillInst = [], lineItems = [], drawn = new Set();   // drawn = known.json ids matched to an OSM plant (no flags on the shared known array)
  for (const f of fc.features) {
    const p = f.properties, kind = p.kind; PW.feats.set(p.id, f);
    const id = { module: "utilities", kind: "power", key: p.id, tip: p.name ? `${p.name}${p.voltage_kv ? ` · ${fmtNum(p.voltage_kv)} kV` : p.output ? ` · ${p.output}` : ""}` : `${title(kind.replace(/_/g, " "))}${p.voltage_kv ? ` · ${fmtNum(p.voltage_kv)} kV` : ""}` };
    if (kind === "line" || kind === "cable" || kind === "minor_line" || kind === "cable_submarine") {
      if (kind === "cable_submarine" && !p.voltage && !p.voltage_kv && !/power|electric|interconnect/i.test(`${p.operator || ""} ${p.name || ""}`)) { pwStats.telecomCablesSkipped++; continue; }
      const kv = p.voltage_kv || 0, buried = kind === "cable" || kind === "cable_submarine", h = kind === "line" ? 32 : kind === "minor_line" ? 9 : 0.6;
      const material = lineMat(kvColour(kv), 1, buried ? 12 : 0); pwMats.add(material._twinKey);
      for (const line of linesOf(f.geometry)) {
        if (line.length < 2) continue;
        lineItems.push({ positions: line.map(c => pos(c[0], c[1], gh(c[0], c[1]) + h)), width: kvWidth(kv), id, material, distanceDisplayCondition: new C.DistanceDisplayCondition(0, kv >= 132 ? 60000 : 15000) });
        pwStats.lines++;
        if (kind === "cable_submarine") for (const end of [line[0], line[line.length - 1]]) if (end[0] > SG_BBOX[0] && end[0] < SG_BBOX[2] && end[1] > SG_BBOX[1] && end[1] < SG_BBOX[3]) {
          addIcon(PW.icons, end[0], end[1], 2, "⇄", "#7c3aed", { module: "utilities", kind: "landing", key: p.id, tip: `Interconnector landing · ${p.name || ""}`.trim() }, 30000, "square"); pwStats.landings++; }
      }
    } else if (kind === "tower" || kind === "portal") {
      const [lon, lat] = f.geometry.coordinates; const g = gh(lon, lat), len = 42;
      towerInst.push(new C.GeometryInstance({ geometry: new C.CylinderGeometry({ length: len, topRadius: 0.6, bottomRadius: 1.8, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), modelMatrix: C.Transforms.eastNorthUpToFixedFrame(pos(lon, lat, g + len / 2)), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col("#8b949e")) }, id }));
      pwStats.towers++;
    } else if (kind === "pole") {
      if (f.geometry.type === "Point") { addPoint(PW.points, f.geometry.coordinates[0], f.geometry.coordinates[1], 2, "#8b949e", id); pwStats.poles++; }
    } else if (kind === "substation" || kind === "transformer" || kind === "switch") {
      const c = centroidOf(f); if (!c) continue; const kv = p.voltage_kv || 0;
      if (f.geometry.type !== "Point") { fillInst.push(...fillInstances(f, col("#eab308", 0.45), id)); pwStats.substationPolygons++; } else pwStats.substationPoints++;
      if (p.name || kv >= 66) { addIcon(PW.icons, c[0], c[1], gh(c[0], c[1]) + 3, kv ? `${fmtNum(kv)}` : "kV", kvColour(kv || 22), id, ICON_KM, "square"); if (p.name) addLabel(PW.labels, c[0], c[1], gh(c[0], c[1]) + 3, `${p.name}${kv ? ` · ${fmtNum(kv)} kV` : ""}`, id, 0, kv >= 230 ? 30000 : 5000); }
      else if (f.geometry.type === "Point") addPoint(PW.points, c[0], c[1], 2, kvColour(kv || 22), id);   // unnamed low-kV point: a 4 km dot instead of nothing
    } else if (kind === "plant") {
      const c = centroidOf(f); if (!c) continue; fillInst.push(...fillInstances(f, col("#ef4444", 0.35), id)); pwStats.plants++;
      const k = knownNear("power_plant", c[0], c[1], 900, p.name); const mw = p.output || (k?.capacity_mw ? `${fmtNum(k.capacity_mw)} MW` : null);
      addIcon(PW.icons, c[0], c[1], gh(c[0], c[1]) + 6, "MW", "#dc2626", id, 60000);
      addLabel(PW.labels, c[0], c[1], gh(c[0], c[1]) + 6, `${p.name || "Power plant"}${mw ? ` · ${mw}` : ""}`, id, 0, 60000, 13);
      if (k) drawn.add(k.id);
    } else if (kind === "generator") {
      if (f.geometry.type !== "Point") { fillInst.push(...fillInstances(f, col("#f59e0b", 0.35), id)); pwStats.generatorPolygons++; } else addPoint(PW.points, f.geometry.coordinates[0], f.geometry.coordinates[1], 2, "#f59e0b", id, 4000, 6);
      pwStats.generators++;
      if (p.name && /MW/i.test(p.output || "")) { const c = centroidOf(f); addLabel(PW.labels, c[0], c[1], gh(c[0], c[1]) + 3, `${p.name} · ${p.output}`, id, 0, ICON_KM); }
    }
  }
  /* known.json surface facilities (power) not already matched to an OSM plant; plant centroids computed once */
  const plantC = []; for (const f of PW.feats.values()) if (f.properties.kind === "plant") { const c = centroidOf(f); if (c) plantC.push(c); }
  for (const k of known) {
    if (!(k.kind === "power_plant" || k.kind === "substation" || k.kind === "gas_terminal") || (k.depth_m || 0) < 0 || drawn.has(k.id) || !k.coords?.length) continue;
    const [lon, lat] = k.coords[0]; const id = { module: "utilities", kind: "known", key: k.id, tip: k.name };
    if (k.kind === "power_plant" && nearAny(plantC, lon, lat, 900)) continue;
    addIcon(PW.icons, lon, lat, gh(lon, lat) + 4, k.kind === "power_plant" ? "MW" : k.kind === "gas_terminal" ? "LNG" : (k.voltage_kv ? `${fmtNum(k.voltage_kv)}` : "kV"), k.kind === "power_plant" ? "#dc2626" : k.kind === "gas_terminal" ? "#f97316" : kvColour(k.voltage_kv || 230), id, 40000, k.kind === "substation" ? "square" : "disc");
    addLabel(PW.labels, lon, lat, gh(lon, lat) + 4, `${k.name.split(" (")[0]}${k.capacity_mw ? ` · ${fmtNum(k.capacity_mw)} MW` : k.voltage_kv ? ` · ${fmtNum(k.voltage_kv)} kV` : ""}`, id, 0, 30000);
    pwStats.knownFacilities++;
  }
  addGrouped(PW.lines, lineItems);
  PW.towers = addPrim(solidPrim(towerInst)); PW.fills = addPrim(groundPrim(fillInst));   // substations + plants + generator polygons: one GroundPrimitive
}
function powerVisible(on) { shown.power = on; for (const p of [PW.lines, PW.towers, PW.fills, PW.icons, PW.points]) if (p) p.show = on; if (PW.labels) PW.labels.show = on && labelsOn; if (on && !built.power) kick("power"); }
function powerCard(id) {
  if (id.kind === "known") { const k = known.find(x => x.id === id.key); return k && knownCard(k); }
  const f = PW.feats.get(id.key); if (!f) return; const p = f.properties, kind = p.kind, c = centroidOf(f);
  const k = kind === "plant" && c ? knownNear("power_plant", c[0], c[1], 900, p.name) : kind === "substation" && c && p.voltage_kv >= 230 ? knownNear("substation", c[0], c[1], 600, p.name) : null;
  const label = { line: "Overhead transmission line", cable: "Underground cable", minor_line: "Minor overhead line", cable_submarine: "Submarine cable", tower: "Transmission tower", portal: "Line portal", pole: "Pole", substation: "Substation", transformer: "Transformer", switch: "Switch", plant: "Power plant", generator: "Generator" }[kind] || title(kind);
  const rows = [["Type", label], ["Voltage", p.voltage_kv ? `${fmtNum(p.voltage_kv)} kV` : p.voltage], ["Output", p.output], ["Source", p.plant_source || p.generator_source], ["Method", p.plant_method || p.generator_method], ["Operator", p.operator], ["Substation class", p.substation ? title(String(p.substation).replace(/_/g, " ")) : null], ["Location", p.location], ["Cables", p.cables], ["Started", p.start_date], ...wikiRows(p), ...knownRows(k), ["OSM id", p.id]];
  if (id.kind === "landing") rows.unshift(["Landing point", "end of a submarine power cable on the Singapore shore (OSM geometry)"]);
  const badges = [{ text: "OSM", kind: "osm" }]; if (k) badges.push({ text: `research · ${k.confidence}`, kind: k.confidence === "low" ? "approx" : "", title: "facts joined from the hand-researched known.json" });
  return { key: `pw:${p.id}`, title: p.name || label, subtitle: `${label}${p.operator ? " · " + p.operator : ""}`, badges, rows, html: knownHtml(k),
    actions: c ? [{ label: "Look at it", run: () => T.camera.lookAtTarget(c[0], c[1], gh(c[0], c[1]), { distance: kind === "plant" ? 1500 : 400, heading: 30, pitch: -35 }) }] : [],
    source: "OpenStreetMap power features (ODbL)" + (k ? "; research facts from UNDERGROUND_SOURCES.md." : ".") };
}
function knownCard(k) {
  const kindLabel = { power_plant: "Power plant", substation: "Substation", gas_terminal: "Gas terminal", reservoir: "Reservoir", water_plant: "Water plant", water_pipeline: "Water supply works" }[k.kind] || title(k.kind);
  const badges = [{ text: `research · ${k.confidence}`, kind: k.confidence === "low" ? "approx" : "" }]; if (k.approx) badges.push({ text: "approx", kind: "approx", title: "approximate position" });
  return { key: `ug:${k.id}`, title: k.name, subtitle: `${kindLabel}${k.operator ? " · " + k.operator : ""}`, badges, rows: [["Kind", kindLabel], ["Plant type", k.plant_type ? title(k.plant_type) : null], ...knownRows(k)], html: knownHtml(k),
    actions: [{ label: "Look at it", run: () => T.camera.lookAtTarget(k.coords[0][0], k.coords[0][1], gh(k.coords[0][0], k.coords[0][1]), { distance: 800, heading: 30, pitch: -35 }) }],
    source: "Hand-researched from the operator's publications linked above (docs/twin/UNDERGROUND_SOURCES.md)." };
}

/* ====================================================================== WATER ====================================================================== */
/* static (district + street): reservoirs, lakes, the largest river/canal/bay polygons, canals + rivers + dam/weir lines, reservoir + plant
   labels, plant icons, structure points (taps, wells, tanks, lock gates: 3 km range).
   street only, per cell window: drains/streams/ditches (WT.minor), ponds/basins + smaller water polygons (WT.ponds), lake/river/canal names (WT.slabels). */
const WT = { feats: new Map(), res: null, lake: null, big: null, lines: null, points: null, icons: null, labels: null, slabels: null, minor: slot(), ponds: slot(), idx: { minor: new Map(), poly: new Map(), label: new Map() }, key: null, band: null, officialNames: new Map() };
const wtStats = { reservoirs: 0, lakes: 0, ponds: 0, otherWaterPolygons: 0, largeWaterPolygons: 0, canalsRivers: 0, drainsStreams: 0, structureLines: 0, points: 0, plants: 0, knownPlants: 0, knownReservoirs: 0, officialNames: 0, labels: 0 };
const PLANT = { waterworks: ["WW", "#0ea5e9", "Waterworks"], newater_plant: ["NEW", "#8b5cf6", "NEWater factory"], desalination_plant: ["DES", "#06b6d4", "Desalination plant"], water_reclamation_plant: ["WRP", "#14b8a6", "Water reclamation plant"], wastewater_plant: ["WWT", "#64748b", "Wastewater plant"], pumping_station: ["PS", "#3b82f6", "Pumping station"] };
const FILL = { reservoir: ["#1d6fd1", 0.58], service_reservoir: ["#0d9488", 0.5], lake: ["#3b82f6", 0.45], pond: ["#60a5fa", 0.4], basin: ["#60a5fa", 0.4], water: ["#3b82f6", 0.4], river: ["#2563eb", 0.5], canal: ["#2563eb", 0.5], dock: ["#1e40af", 0.4], reflecting_pool: ["#60a5fa", 0.4], moat: ["#2563eb", 0.5] };
const OTHER_FILL = kind => /tank|tower|wastewater|aquaculture|industrial|dam|weir|groyne|tunnel/i.test(kind) ? ["#94a3b8", 0.4] : ["#3b82f6", 0.4];   // any other polygon kind: structures grey, water blue
const STRUCT = ["#94a3b8", 1, 2];   // [hex, alpha, px] dam / weir / lock lines (static, drawn with the canals)
const POINT_COL = kind => /tap|well|tank|tower|lock|gate|fountain/i.test(kind) ? "#94a3b8" : "#3b82f6";
const BIG_DEG = 0.012;   // bbox span (≈1.3 km) from which an "other" water polygon (Marina Bay, Singapore River, Kallang Basin…) stays in the district set (35 of 873)
const MAJOR = ["#3b82f6", 1, 2.5], MINOR = ["#60a5fa", 0.8, 1.2];   // [hex, alpha, px] canal/river · drain/stream/ditch
const officialName = name => WT.officialNames.get(norm(name)) || name;
const streetSet = () => WT.key !== null || !!(WT.minor.cur || WT.minor.next || WT.ponds.cur || WT.ponds.next || WT.slabels?.length);   // anything built for the street band?

function resetWater() {
  waterRelease(); removeAll([WT.lines, WT.res, WT.lake, WT.big, WT.points, WT.icons, WT.labels, WT.slabels]);
  WT.lines = WT.res = WT.lake = WT.big = WT.points = WT.icons = WT.labels = WT.slabels = null; WT.minor = slot(); WT.ponds = slot();
  WT.feats.clear(); WT.officialNames.clear(); for (const ix of Object.values(WT.idx)) ix.clear(); WT.key = null; WT.band = null;
  for (const k in wtStats) wtStats[k] = 0; built.water = false;
}
function buildWater(fc) {
  resetWater();
  WT.icons = makeBillboards(); WT.labels = makeLabels(); WT.slabels = makeLabels(); WT.points = makePoints();
  const res = [], lake = [], big = [], major = [], majorCol = col(MAJOR[0], MAJOR[1]), structCol = col(STRUCT[0], STRUCT[1]), drawn = new Set();
  for (const f of fc.features) {
    const p = f.properties, kind = p.kind, g = f.geometry; WT.feats.set(p.id, f);
    const id = { module: "utilities", kind: "water", key: p.id, tip: p.name ? `${p.name} · ${title(kind.replace(/_/g, " "))}` : title(kind.replace(/_/g, " ")) };
    const isPoly = g.type === "Polygon" || g.type === "MultiPolygon", isLine = g.type === "LineString" || g.type === "MultiLineString";
    if (PLANT[kind]) {
      const c = centroidOf(f); if (!c) continue; const [glyph, colour] = PLANT[kind];
      addIcon(WT.icons, c[0], c[1], gh(c[0], c[1]) + 4, glyph, colour, id, 30000); wtStats.plants++;
      if (p.name) { addLabel(WT.labels, c[0], c[1], gh(c[0], c[1]) + 4, p.name, id, 0, 20000); wtStats.labels++; }
      const k = knownNear("water_plant", c[0], c[1], 500, p.name); if (k) drawn.add(k.id);
    } else if (isPoly) {
      const cls = kind === "reservoir" || kind === "service_reservoir" ? "reservoir" : kind === "lake" ? "lake" : kind === "pond" || kind === "basin" ? "pond" : "other";
      const [hex, a] = FILL[kind] || OTHER_FILL(kind), bb = featBbox(g);
      if (cls === "reservoir") { wtStats.reservoirs++; res.push(...fillInstances(f, col(hex, a), id)); }
      else if (cls === "lake") { wtStats.lakes++; lake.push(...fillInstances(f, col(hex, a), id)); }
      else if (cls === "other" && Math.max(bb[2] - bb[0], bb[3] - bb[1]) >= BIG_DEG) { wtStats.otherWaterPolygons++; wtStats.largeWaterPolygons++; big.push(...fillInstances(f, col(hex, a), id)); }
      else { if (cls === "pond") wtStats.ponds++; else wtStats.otherWaterPolygons++; indexInto(WT.idx.poly, { f, id, hex, a, bb }); }
      if (p.name && (cls === "reservoir" || cls === "lake" || kind === "river" || kind === "canal")) {
        const c = centroidOf(f);
        if (c && cls === "reservoir") { addLabel(WT.labels, c[0], c[1], gh(c[0], c[1]) + 2, officialName(p.name), id, 0, kind === "reservoir" ? 40000 : 8000, 13); wtStats.labels++; }
        else if (c) { indexInto(WT.idx.label, { id, lon: c[0], lat: c[1], h: 2, name: p.name, far: 8000, size: 12, bb: [c[0], c[1], c[0], c[1]] }); wtStats.labels++; }
      }
    } else if (isLine && (kind === "canal" || kind === "river")) {
      wtStats.canalsRivers++;
      for (const line of linesOf(g)) { const inst = lineInstance(line, 0.4, MAJOR[2], majorCol, id); if (inst) major.push(inst); }
      if (p.name) { let l = null; for (const x of linesOf(g)) if (!l || x.length > l.length) l = x; if (l && l.length > 6) { const m = l[Math.floor(l.length / 2)]; indexInto(WT.idx.label, { id, lon: m[0], lat: m[1], h: 1, name: p.name, far: 5000, size: 11, bb: [m[0], m[1], m[0], m[1]] }); wtStats.labels++; } }
    } else if (isLine && (kind === "drain" || kind === "stream" || kind === "ditch")) {
      wtStats.drainsStreams++; indexInto(WT.idx.minor, { f, id, bb: featBbox(g) });
    } else if (isLine) {   // dams, weirs and other structure lines: static grey, in the same Primitive as the canals
      wtStats.structureLines++; for (const line of linesOf(g)) { const inst = lineInstance(line, 0.6, STRUCT[2], structCol, id); if (inst) major.push(inst); }
    } else if (g.type === "Point") {   // taps, wells, tanks, towers, lock gates: dots within 3 km
      addPoint(WT.points, g.coordinates[0], g.coordinates[1], 1, POINT_COL(kind), id, 3000, 6); wtStats.points++;
    }
  }
  /* known.json water facilities with no OSM feature of their own: a plant within 500 m or a reservoir within 1.5 km already carries the facts on its card (knownNear) */
  const plantC = [], resC = [];
  for (const f of WT.feats.values()) { const k = f.properties.kind; if (PLANT[k]) { const c = centroidOf(f); if (c) plantC.push(c); } else if (k === "reservoir" || k === "service_reservoir") { const c = centroidOf(f); if (c) resC.push(c); } }
  for (const k of known) {
    const single = k.coords?.length === 1;
    if ((k.depth_m || 0) < 0 || drawn.has(k.id) || !((k.kind === "water_plant" && k.coords?.length) || ((k.kind === "water_pipeline" || k.kind === "reservoir") && single))) continue;
    const [lon, lat] = k.coords[0]; const id = { module: "utilities", kind: "known", key: k.id, tip: k.name };
    if (k.kind === "reservoir") {
      if (nearAny(resC, lon, lat, 1500)) continue;
      addIcon(WT.icons, lon, lat, gh(lon, lat) + 4, "RES", "#1d6fd1", id, 40000); addLabel(WT.labels, lon, lat, gh(lon, lat) + 4, `${k.name.split(" (")[0]}${k.capacity_m3 ? ` · ${fmtNum(k.capacity_m3 / 1e6, 1)} million m³` : ""}`, id, 0, 40000, 13); wtStats.knownReservoirs++; wtStats.labels++;
      continue;
    }
    if (nearAny(plantC, lon, lat, 500)) continue;
    const pt = k.plant_type || ""; const glyph = /newater/i.test(pt) ? "NEW" : /desal/i.test(pt) ? "DES" : /reclam|wrp/i.test(pt) ? "WRP" : k.kind === "water_pipeline" ? "DAM" : "WW";
    addIcon(WT.icons, lon, lat, gh(lon, lat) + 4, glyph, "#0ea5e9", id, 30000); addLabel(WT.labels, lon, lat, gh(lon, lat) + 4, k.name.split(" (")[0], id, 0, 20000); wtStats.knownPlants++; wtStats.labels++;
  }
  WT.res = addPrim(groundPrim(res)); WT.lake = addPrim(groundPrim(lake)); WT.big = addPrim(groundPrim(big)); WT.lines = addPrim(linePrim(major, false));
}
/* street band: (re)build the minor features for the cells under the view; a no-op while the cell window is unchanged */
function waterStreet(cam) {
  const win = windowOf(cam); if (win.key === WT.key) return; WT.key = win.key;
  const minor = gather(WT.idx.minor, win.cells, BUDGET.minor), polys = gather(WT.idx.poly, win.cells, BUDGET.poly), labs = gather(WT.idx.label, win.cells, BUDGET.labels);
  const li = [], minorCol = col(MINOR[0], MINOR[1]);
  for (const r of minor) for (const line of linesOf(r.f.geometry)) { const inst = lineInstance(line, 0.4, MINOR[2], minorCol, r.id); if (inst) li.push(inst); }
  slotSet(WT.minor, linePrim(li, true, shown.water), minor.length);
  const pi = []; for (const r of polys) pi.push(...fillInstances(r.f, col(r.hex, r.a), r.id));
  slotSet(WT.ponds, groundPrim(pi, shown.water), polys.length);
  WT.slabels.removeAll(); for (const r of labs) addLabel(WT.slabels, r.lon, r.lat, gh(r.lon, r.lat) + r.h, officialName(r.name), r.id, 0, r.far, r.size);
}
function waterRelease() { slotClear(WT.minor); slotClear(WT.ponds); if (WT.slabels) WT.slabels.removeAll(); WT.key = null; }
function waterCamera(cam) {
  lastCam = cam; WT.band = bandOf(cam);
  if (!built.water) { if (shown.water) kick("water"); return; }
  // 15 % hysteresis: a camera hovering at the 2.5 km edge keeps its street set instead of releasing + rebuilding it on every crossing
  const street = WT.band === "street" || (WT.key !== null && cam.height < STREET_H * 1.15);
  if (street && shown.water) waterStreet(cam); else if (streetSet()) waterRelease();   // release only when something is built
}
function waterTick() { slotTick(WT.minor); slotTick(WT.ponds); }
function waterVisible(on) {
  const was = shown.water; shown.water = on;
  for (const p of [WT.icons, WT.res, WT.lake, WT.big, WT.lines, WT.points]) if (p) p.show = on;
  for (const lc of [WT.labels, WT.slabels]) if (lc) lc.show = on && labelsOn;
  if (!on) { WT.band = null; if (streetSet()) waterRelease(); return; }   // a hidden row reports no band in stats()
  if (!built.water) { kick("water"); return; }
  // hidden → shown: main.js follows setVisible(true) with onCamera(fresh cam); if nothing arrives, rebuild from the last camera we saw
  if (!was) { WT.key = null; if (lastCam) setTimeout(() => { if (shown.water && built.water && WT.key === null && lastCam) waterCamera(lastCam); }, 0); }
}
/* official spellings (SLA National Map + URA MP2025 waterbody layer via data.gov.sg, 9 MB) load after the build so the row is ready
   without them: fetched + parsed in a Worker in an idle slot, only the feature names cross to the main thread (T.data.json fallback
   when Workers are unavailable). Labels already on screen are retitled. */
function loadOfficialNames(u) {
  const path = `${u}/water_official.json`;
  const apply = names => {
    if (!built.water || !Array.isArray(names)) return;
    for (const n of names) if (n) WT.officialNames.set(norm(n), n);
    wtStats.officialNames = WT.officialNames.size;
    for (const lc of [WT.labels, WT.slabels]) if (lc) for (let i = 0; i < lc.length; i++) { const l = lc.get(i), f = l.id?.kind === "water" ? WT.feats.get(l.id.key) : null; if (f?.properties.name && !PLANT[f.properties.kind]) l.text = officialName(f.properties.name); }
  };
  const mainThread = () => T.data.json(path).then(wo => apply((wo?.features || []).map(f => f.properties?.name))).catch(() => {});
  const run = () => {
    if (typeof Worker !== "function" || typeof Blob !== "function" || typeof URL?.createObjectURL !== "function") return mainThread();
    try {
      const src = "onmessage=async e=>{try{const r=await fetch(e.data);if(!r.ok)throw 0;const j=await r.json();postMessage((j.features||[]).map(f=>f.properties&&f.properties.name).filter(Boolean))}catch(x){postMessage(null)}}";
      const url = URL.createObjectURL(new Blob([src], { type: "text/javascript" })), w = new Worker(url);
      const done = names => { w.terminate(); URL.revokeObjectURL(url); if (names) apply(names); else mainThread(); };
      w.onmessage = e => done(e.data); w.onerror = () => done(null);
      w.postMessage(new URL(T.data.url(path), location.href).href);
    } catch (e) { mainThread(); }
  };
  if (typeof requestIdleCallback === "function") requestIdleCallback(run, { timeout: 5000 }); else setTimeout(run, 1500);
}
function waterCard(id) {
  if (id.kind === "known") { const k = known.find(x => x.id === id.key); return k && knownCard(k); }
  const f = WT.feats.get(id.key); if (!f) return; const p = f.properties, kind = p.kind, c = centroidOf(f);
  const label = PLANT[kind]?.[2] || { reservoir: "Reservoir", service_reservoir: "Service reservoir (covered)", lake: "Lake / former quarry", pond: "Pond", canal: "Canal", drain: "Drain", river: "River", stream: "Stream", ditch: "Ditch", basin: "Basin", dock: "Dock", water: "Water body", yes: "Water body", dam: "Dam", weir: "Weir", lock_gate: "Lock gate", water_tank: "Water tank", water_tower: "Water tower", water_tap: "Water tap", water_well: "Well", wastewater: "Wastewater basin", aquaculture: "Aquaculture pond", groyne: "Groyne" }[kind] || title(kind.replace(/_/g, " "));
  const k = (kind === "reservoir" || kind === "service_reservoir") && c ? knownNear("reservoir", c[0], c[1], 1500, p.name) : PLANT[kind] && c ? knownNear("water_plant", c[0], c[1], 500, p.name) : null;
  const official = p.name && WT.officialNames.has(norm(p.name));
  const badges = [{ text: "OSM", kind: "osm" }]; if (official) badges.push({ text: "official", kind: "official", title: "name confirmed in the SLA / MP2025 waterbody layer" }); if (k) badges.push({ text: `research · ${k.confidence}`, kind: k.confidence === "low" ? "approx" : "" });
  const rows = [["Type", label], ["Operator", p.operator || (kind === "reservoir" || PLANT[kind] ? k?.operator : null)], ["Layer", p.layer], ["Started", p.start_date], ...wikiRows(p), ...knownRows(k), ["OSM id", p.id]];
  return { key: `wt:${p.id}`, title: p.name || label, subtitle: label, badges, rows, html: knownHtml(k),
    actions: c ? [{ label: "Look at it", run: () => T.camera.lookAtTarget(c[0], c[1], gh(c[0], c[1]), { distance: kind === "reservoir" ? 3000 : 500, heading: 30, pitch: -40 }) }] : [],
    source: "OpenStreetMap water features (ODbL)" + (k ? "; capacity/opened from the hand-researched known.json (PUB publications)." : "") + (official ? " Names cross-checked with SLA National Map / MP2025 Waterbody (data.gov.sg)." : "") };
}

/* ====================================================================== PIPELINES ====================================================================== */
const PL = { feats: new Map(), lines: null, points: null, labels: null };
const plStats = { pipelines: 0, underground: 0, valves: 0, byLocation: {} };
const plMats = new Set();   // material keys used by this row
const SUBST = { gas: "#f97316", water: "#3b82f6", oil: "#78350f", hydrocarbons: "#78350f", steam: "#d1d5db", chemical: "#a855f7", sewage: "#8b5a2b" };
function resetPipes() {
  removeAll([PL.lines, PL.points, PL.labels]); PL.lines = PL.points = PL.labels = null;
  PL.feats.clear(); plMats.clear(); plStats.pipelines = plStats.underground = plStats.valves = 0; plStats.byLocation = {}; built.pipes = false;
}
function buildPipelines(fc) {
  resetPipes();
  PL.lines = makeLines(); PL.labels = makeLabels(); PL.points = makePoints();
  const items = [];
  for (const f of fc.features) {
    const p = f.properties; PL.feats.set(p.id, f); const subst = (p.substance || "").toLowerCase(); const colour = SUBST[subst] || "#9ca3af";
    const id = { module: "utilities", kind: "pipe", key: p.id, tip: `${p.name || "Pipeline"}${subst ? ` · ${subst}` : ""}${p.depth_m ? ` · ${fmtNum(p.depth_m)} m` : ""}` };
    if (f.geometry.type === "Point") { addPoint(PL.points, f.geometry.coordinates[0], f.geometry.coordinates[1], 1, colour, id, 3000, 7); plStats.valves++; continue; }
    const loc = p.location || "unknown"; plStats.byLocation[loc] = (plStats.byLocation[loc] || 0) + 1;
    const under = p.depth_m < 0 || loc === "underground"; const h = under ? (p.depth_m || -3) : loc === "overhead" ? 6 : loc === "overground" || loc === "surface" || loc === "outdoor" ? 2.5 : 1.2;
    const material = lineMat(colour, 1, under ? 10 : 0); plMats.add(material._twinKey);
    for (const line of linesOf(f.geometry)) { if (line.length < 2) continue; items.push({ positions: line.map(c => pos(c[0], c[1], gh(c[0], c[1]) + h)), width: 2.6, material, distanceDisplayCondition: new C.DistanceDisplayCondition(0, 20000), id }); }
    plStats.pipelines++; if (under) plStats.underground++;
    if (p.name) { const l = linesOf(f.geometry)[0]; if (l?.length) { const m = l[Math.floor(l.length / 2)]; addLabel(PL.labels, m[0], m[1], gh(m[0], m[1]) + h, p.name, id, 0, 8000, 11); } }
  }
  addGrouped(PL.lines, items);
}
function pipesVisible(on) { shown.pipes = on; for (const p of [PL.lines, PL.points]) if (p) p.show = on; if (PL.labels) PL.labels.show = on && labelsOn; if (on && !built.pipes) kick("pipes"); }
function pipeCard(id) {
  const f = PL.feats.get(id.key); if (!f) return; const p = f.properties; const subst = p.substance ? title(p.substance) : null;
  const under = p.depth_m < 0 || p.location === "underground";
  const badges = [{ text: "OSM", kind: "osm" }]; if (under && p.depth_source !== "osm") badges.push({ text: "approx", kind: "approx", title: "depth is the −3 m default for underground pipelines" });
  return { key: `pl:${p.id}`, title: p.name || `${subst || ""} pipeline`.trim(), subtitle: p.kind === "valve" ? "Pipeline valve" : "Pipeline", badges,
    rows: [["Substance", subst], ["Operator", p.operator], ["Location", p.location], ["Depth", under ? `${fmtNum(p.depth_m || -3)} m${p.depth_source === "osm" ? "" : " (default)"}` : null], ["Diameter", p.diameter], ["Usage", p.usage], ["OSM id", p.id]],
    source: "OpenStreetMap man_made=pipeline (ODbL)" };
}

/* ====================================================================== modules ====================================================================== */
/* Row badges are declared, never inferred (CONTRACT §5): OSM = geometry, "research" = hand-researched operator facts (not a government
   dataset), "official" on Water = names only. The two sub-rows carry parent: "utilities" (row order) and load their own data. */
const yesNo = v => v ? "yes" : "no";
const water = {
  id: "utilities_water", parent: "utilities", label: "Water", group: "Utilities", defaultOn: true,
  badges: [{ text: "OSM", kind: "osm", title: "OpenStreetMap water features (ODbL) — all geometry" },
    { text: "official", kind: "official", title: "names only: reservoir / waterbody names cross-checked with the SLA National Map + URA MP2025 Waterbody layer (data.gov.sg); the geometry is OpenStreetMap" },
    { text: "research", kind: "approx", title: "PUB capacities / opening years hand-researched from PUB publications (docs/twin/UNDERGROUND_SOURCES.md) — not a government dataset" }],
  attribution: ["PUB publications (hand-researched facts)"],
  provenance: "OpenStreetMap reservoirs, canals, drains, rivers, dams, water plants (all geometry); names cross-checked with the SLA / URA MP2025 waterbody layer (data.gov.sg); PUB capacities hand-researched (known.json). Drains, ponds and minor names draw below 2.5 km only",
  legend: [["#1d6fd1", "Reservoir"], ["#0d9488", "Service reservoir"], ["#3b82f6", "Canal / river"], ["#60a5fa", "Drain / stream"], ["#94a3b8", "Dam / weir / structure"], ["#0ea5e9", "Waterworks"], ["#8b5cf6", "NEWater"], ["#06b6d4", "Desalination"], ["#14b8a6", "Water reclamation"]],
  async init(_T) { setup(_T); if (T.layer?.isOn?.(water.id) && allowedNow()) await ensure("water"); },   // instant at the island view: the file loads when the row is first shown below 12 km
  setVisible: waterVisible, onCamera: waterCamera, tick: waterTick,
  pick(picked) { const id = picked?.id; if (id?.module === "utilities" && (id.kind === "water" || id.kind === "known")) return waterCard(id) || powerCard(id); },
  search(q) { const s = q.toLowerCase(), out = []; for (const f of WT.feats.values()) { const p = f.properties; if (p.name && p.name.toLowerCase().includes(s) && (p.kind === "reservoir" || PLANT[p.kind] || p.kind === "lake" || p.kind === "canal" || p.kind === "river")) { const c = centroidOf(f); if (c) out.push({ label: p.name, sub: PLANT[p.kind]?.[2] || title(p.kind), lon: c[0], lat: c[1], height: p.kind === "reservoir" ? 3500 : 900, id: p.id }); if (out.length >= 6) break; } } return out; },
  stats: () => {
    const polygons = wtStats.reservoirs + wtStats.lakes + wtStats.ponds + wtStats.otherWaterPolygons, lines = wtStats.canalsRivers + wtStats.drainsStreams + wtStats.structureLines;
    return { loaded: yesNo(built.water), shown: yesNo(shown.water), band: WT.band || "—", polygons, polygonsDrawn: shown.water ? wtStats.reservoirs + wtStats.lakes + wtStats.largeWaterPolygons + WT.ponds.n : 0, lines, linesDrawn: shown.water ? wtStats.canalsRivers + wtStats.structureLines + WT.minor.n : 0,
      labels: wtStats.labels, labelsDrawn: shown.water ? (WT.labels?.length || 0) + (WT.slabels?.length || 0) : 0, points: wtStats.points, reservoirs: wtStats.reservoirs, lakes: wtStats.lakes, canalsRivers: wtStats.canalsRivers, drainsStreams: wtStats.drainsStreams, structureLines: wtStats.structureLines,
      officialNames: wtStats.officialNames, ponds: wtStats.ponds, otherWaterPolygons: wtStats.otherWaterPolygons, largeWaterPolygons: wtStats.largeWaterPolygons, plants: wtStats.plants, knownPlants: wtStats.knownPlants, knownReservoirs: wtStats.knownReservoirs };
  },
  destroy() { resetWater(); shown.water = false; loading.water = null; },
};
const pipelines = {
  id: "utilities_pipelines", parent: "utilities", label: "Pipelines", group: "Utilities", defaultOn: true,
  badges: [{ text: "OSM", kind: "osm", title: "OpenStreetMap man_made=pipeline (ODbL)" }, { text: "approx", kind: "approx", title: "underground pipelines without an OSM depth tag are drawn at the −3 m default" }],
  provenance: "OpenStreetMap man_made=pipeline (gas, water, oil); underground ones drawn at −3 m unless OSM gives a depth (visible in Underground mode)",
  legend: [["#f97316", "Gas"], ["#3b82f6", "Water"], ["#78350f", "Oil"], ["#9ca3af", "Unknown substance"]],
  async init(_T) { setup(_T); if (T.layer?.isOn?.(pipelines.id) && allowedNow()) await ensure("pipes"); },
  setVisible: pipesVisible, pick(picked) { const id = picked?.id; if (id?.module === "utilities" && id.kind === "pipe") return pipeCard(id); },
  stats: () => ({ loaded: yesNo(built.pipes), shown: yesNo(shown.pipes), pipelines: plStats.pipelines, pipelinesDrawn: shown.pipes ? plStats.pipelines : 0, underground: plStats.underground, valves: plStats.valves, materials: plMats.size, byLocation: Object.entries(plStats.byLocation).map(([k, v]) => `${k} ${v}`).join(", ") }),
  destroy() { resetPipes(); shown.pipes = false; loading.pipes = null; },
};
const power = {
  id: "utilities", label: "Power grid", group: "Utilities", defaultOn: true,
  badges: [{ text: "OSM", kind: "osm", title: "OpenStreetMap power features (ODbL) — all geometry" },
    { text: "research", kind: "approx", title: "plant capacities / interconnectors hand-researched from EMA + SP Group publications (docs/twin/UNDERGROUND_SOURCES.md) — not a government dataset" }],
  attribution: ["EMA / SP Group publications (hand-researched facts)"],
  provenance: "OpenStreetMap power lines, towers, substations, plants (ODbL); plant capacities and interconnectors hand-researched from EMA and SP Group publications (known.json — research, not a government dataset)",
  legend: [["#ef4444", "≥230 kV line"], ["#f97316", "132 kV"], ["#f59e0b", "66 kV"], ["#eab308", "Substation / ≤22 kV"], ["#8b949e", "Tower / pole"], ["#dc2626", "Power plant"], ["#7c3aed", "Interconnector landing"]],
  children: [water, pipelines],   // sub-rows: main.js may register them with this row (rows exist at the island view, #layers= applies at boot); init() registers any it did not
  async init(_T) {
    setup(_T);
    for (const m of power.children) if (!T.modules?.has(m.id)) T.register(m);   // before any await: the rows exist as soon as this module starts loading
    await ensure("power");
  },
  setVisible: powerVisible,
  pick(picked) { const id = picked?.id; if (id?.module === "utilities" && (id.kind === "power" || id.kind === "landing" || id.kind === "known")) return powerCard(id) || waterCard(id); },
  search(q) { const s = q.toLowerCase(), out = []; for (const f of PW.feats.values()) { const p = f.properties; if (p.name && p.name.toLowerCase().includes(s)) { const c = centroidOf(f); if (c) out.push({ label: p.name, sub: title(p.kind) + (p.voltage_kv ? ` · ${fmtNum(p.voltage_kv)} kV` : ""), lon: c[0], lat: c[1], height: 1200, id: p.id }); if (out.length >= 6) break; } } return out; },
  stats: () => ({ loaded: yesNo(built.power), shown: yesNo(shown.power), ...pwStats, polygonsDrawn: shown.power ? pwStats.substationPolygons + pwStats.plants + pwStats.generatorPolygons : 0, materials: pwMats.size, iconRangeKm: ICON_KM / 1000 }),
  destroy() { resetPower(); shown.power = false; loading.power = null; },
};
export default power;
