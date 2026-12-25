/* Singapore twin — rail module (lane P1 · H-rail). Official MRT/LRT geometry (URA Master Plan 2025 via data.gov.sg): every line in
   its official colour — at-grade track clamped to the globe, viaducts at LOCAL GROUND + elev_m, tunnels as 6 m tubes at LOCAL GROUND +
   depth_m (plus a translucent surface trace so tunnels read from orbit); station footprints extruded 8 m above their own ground or as
   boxes at ground + depth; future lines dashed and labelled u/c; other rail (LRT depots, Sentosa Express, RTS…) thinner. CONTRACT §3.3
   files rail/lines.json · stations.json · future.json · other.json are written by lane E2; until they exist the module falls back to the
   same official geometry in ../geo/mrt_lines.geojson, mrt_stations.geojson, mrt_future.geojson (depth −20 m default, APPROX) and
   underground/stations_depth.json (lane R2). Exits come from stations.json or, in fallback, OSM subway_entrance nodes in rail/osm_rail.json.
   Terrain contract (J-01): "ground" is the served height grid — whatever it models (an SRTM-type SURFACE model, or the bare-earth
   estimate build_terrain.py ships, T.terrain.bare === true); nothing here assumes which, every height is ground + an offset, and the
   geometry is re-placed when the grid changes ('terrain' event, or a swapped T.terrain seen on the next camera tick). Mass geometry
   reads the grid itself (T.terrain.heightAt — the grid the globe is rendered from); the mesh-corrected T.geo.groundHeight is kept for
   card rows and camera targets only (QA F2: one globe pick ≈0.3 ms × 13k vertices was a multi-second freeze on every "terrain:ready").
   Honesty (CONTRACT §5): segments are picked by `line:<code>:<segIdx>` so the card states THIS segment's depth / viaduct height, where it
   came from (line default = APPROX; viaduct +12 m = the file's default height) and which ground model it hangs from; the layer row carries
   an APPROX badge whose title counts the default-depth stations and segments and names the ground model. Underground (x-ray) mode: the
   "Underground structures (3D)" layer owns every tunnel and station box there, so this module's tubes, deep lines, station boxes and OSM
   deep lines hide whenever that layer is on (J-02) — surface traces, viaducts, at-grade track and surface stations stay. */
import cfg from "./config.js?v=5";
import { esc, fmtNum, distM, bearing, offsetM, ringCentroid, bboxOf, title } from "./util.js?v=5";
import * as K from "./icons.js?v=5";

const C = window.Cesium;
const DEPTH_DEFAULT = -20, VIADUCT_DEFAULT = 12, STN_H = 8, TUBE_R = 3, LABEL_FAR = 22000, TUBE_NEAR = 3000;
const STEP_M = 120, AT_GRADE_LIFT = 0.5;   // relief lines are densified to ≤ STEP_M between official vertices · at-grade lift where ground clamping is unsupported
/* structures.json depth_source words (underground.js SRC is not exported) — for the station card's x-ray cross-reference row. */
const XRAY_SRC = { published: "published", interpolated: "interpolated", default: "line default", osm_layer: "OSM layer tag" };
const FILES = { lines: `${cfg.paths.rail}/lines.json`, stations: `${cfg.paths.rail}/stations.json`, future: `${cfg.paths.rail}/future.json`, other: `${cfg.paths.rail}/other.json`, depths: `${cfg.paths.underground}/stations_depth.json` };
const FALLBACK = { lines: "../geo/mrt_lines.geojson", stations: "../geo/mrt_stations.geojson", future: "../geo/mrt_future.geojson" };
const OTHER_COLOURS = [[/sentosa/i, "#f2b705"], [/rapid transit system|\brts\b/i, "#1e7fd8"], [/cross island/i, "#97c616"], [/jurong region/i, "#0099aa"],
  [/thomson|east coast/i, "#9D5B25"], [/downtown/i, "#005EC4"], [/north south/i, "#D42E12"], [/east west/i, "#009645"], [/circle/i, "#FA9E0D"], [/north east/i, "#9900AA"],
  [/lrt/i, "#748477"], [/depot|yard/i, "#8a8f98"], [/corridor|ktm|abandoned|disused/i, "#a08f70"]];
const OPTS_KEY = "sgtwin-rail-opts";

let T, scene, prims, gprims, labels, flabels, panel, lastCam = null, visible = true, wasNear = false, stopWatch = null, exitsLoaded = false, exitsPromise = null, loading = null, rebuildTimer = null;
const have = { lines: false, stations: false, future: false, other: false, depths: false };
const S = { segs: [], lineInfo: new Map(), stations: new Map(), future: null, other: null, depths: null, futureItems: [], otherItems: [], depthDefault: DEPTH_DEFAULT, viaductDefault: VIADUCT_DEFAULT,
  rebuilds: 0, meshReads: 0, builtTerrain: null, builtStamp: null };   // builtTerrain / builtStamp = the T.terrain the geometry was last placed on · meshReads = card / camera picks of the rendered mesh (F2)
const P = {};
const xray = { tunnels: false, stations: false };   // true while the Underground structures (3D) layer owns the tunnels / station boxes in x-ray (stats)
const opts = { trace: true, future: true, other: true, depots: false };
try { Object.assign(opts, JSON.parse(localStorage.getItem(OPTS_KEY) || "{}")); } catch {}
const saveOpts = () => { try { localStorage.setItem(OPTS_KEY, JSON.stringify(opts)); } catch {} };
const idOf = (key, tip) => ({ module: "rail", key, tip });

/* ---------- terrain-relative placement (J-01 · terrain contract) ----------
   Ground for the MASS geometry = T.terrain.heightAt(lon, lat): a bilinear read of the served grid (≈19 m px), the very grid the globe
   mesh is rendered from, so grid and mesh agree to well under a metre wherever a fine tile exists — and the viaduct +12 m / tunnel −20 m
   offsets dwarf that difference anyway. T.geo.groundHeight (the mesh pick: a tile walk + ray–triangle tests, ≈0.2–0.4 ms a call) is NOT
   used here: one rebuild samples ≈13k vertices (lines densified to ≤ STEP_M, ≤24 ring vertices a station footprint, future rings, other
   rail), which was a 3–5 s main-thread freeze on every "terrain:ready" and grid swap (QA F2) — and a build-time mesh read only bakes in
   whatever LOD the globe happened to hold at that moment, which the grid never does. No grid (flat ellipsoid) = 0. Every height in this
   module is that ground + an offset: at-grade track clamped to the globe (+0.5 m where clamping is unsupported), viaducts ground + elev_m,
   tunnels ground + depth_m, station boxes and labels at their footprint's ground. Samples are cached per ~1 m cell for one build (shared
   nodes, ring vertices reused by labels); long edges are densified to ≤ STEP_M so a line follows the relief between the official vertices.
   meshGroundAt() keeps the mesh-corrected read for the few points a person looks at: card rows and camera targets. */
const gCache = new Map();
function groundAt(lon, lat) {
  const key = Math.round(lon * 1e5) * 1e7 + Math.round(lat * 1e5);
  let g = gCache.get(key); if (g !== undefined) return g;
  try { g = typeof T.terrain?.heightAt === "function" ? T.terrain.heightAt(lon, lat) : 0; } catch { g = 0; }
  if (!Number.isFinite(g)) g = 0;
  gCache.set(key, g); return g;
}
/* One point a person is looking at (card "Ground here", Fly to / Below ground targets): the rendered mesh where the globe holds a fine
   tile there, else the grid — a handful of picks per click, never one per vertex. */
function meshGroundAt(lon, lat) {
  let g; try { g = typeof T.geo?.groundHeight === "function" ? T.geo.groundHeight(lon, lat) : groundAt(lon, lat); } catch { g = groundAt(lon, lat); }
  if (!Number.isFinite(g)) g = groundAt(lon, lat);
  S.meshReads++; return g;
}
function densify(coords, step = STEP_M) {
  const out = [coords[0]];
  for (let i = 1; i < coords.length; i++) {
    const a = coords[i - 1], b = coords[i], n = Math.min(40, Math.ceil(distM(a[0], a[1], b[0], b[1]) / step));
    for (let k = 1; k < n; k++) out.push([a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n]);
    out.push(b);
  }
  return out;
}
function posAt(coords, off) { const a = []; for (const p of coords) a.push(p[0], p[1], groundAt(p[0], p[1]) + off); return C.Cartesian3.fromDegreesArrayHeights(a); }
/* A polyline `off` metres above (+) or below (−) the local ground at every densified vertex — viaducts, deep tunnel lines. */
function reliefLine(coords, off, { width = 4, color: col, id, material = false } = {}) {
  const vertexFormat = material ? C.PolylineMaterialAppearance.VERTEX_FORMAT : C.PolylineColorAppearance.VERTEX_FORMAT;
  return new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions: posAt(densify(coords), off), width, vertexFormat, arcType: C.ArcType.NONE }),
    attributes: material ? undefined : { color: C.ColorGeometryInstanceAttribute.fromColor(col || C.Color.GRAY) }, id });
}
/* Hexagonal tube hanging `off` metres below the local ground — the tunnels shown near the camera. */
function reliefTube(coords, off, radius, col, id) {
  const shape = []; for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2; shape.push(new C.Cartesian2(radius * Math.cos(a), radius * Math.sin(a))); }
  return new C.GeometryInstance({ geometry: new C.PolylineVolumeGeometry({ polylinePositions: posAt(densify(coords), off), shapePositions: shape, cornerType: C.CornerType.BEVELED, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
    attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col || C.Color.GRAY) }, id });
}
/* At-grade track / surface traces: clamped to the globe where GroundPolylinePrimitive works (it follows the rendered terrain exactly),
   else a relief line 0.5 m above the local ground. Pair with groundColl() for the collection the primitive belongs in. */
function surfaceLine(coords, opts) { return K.groundSupport().lines ? K.lineInstance(coords, { ...opts, ground: true }) : reliefLine(coords, AT_GRADE_LIFT, opts); }
const groundColl = () => K.groundSupport().lines ? gprims : prims;
/* Ground under a footprint: lowest / highest of ≤ 24 ring vertices plus the centroid — a box's base sits at the lowest, its roof above
   the highest (the span is capped at 12 m so a DEM step across the footprint cannot stretch a station into a tower). */
function footGround(outer, lon, lat) {
  let lo = Infinity, hi = -Infinity; const step = Math.max(1, Math.floor(outer.length / 24));
  for (let i = 0; i < outer.length; i += step) { const g = groundAt(outer[i][0], outer[i][1]); if (g < lo) lo = g; if (g > hi) hi = g; }
  const c = Number.isFinite(lon) ? groundAt(lon, lat) : (lo + hi) / 2; if (c < lo) lo = c; if (c > hi) hi = c;
  return { lo, hi: Math.min(hi, lo + 12), c };
}
const terrainStamp = () => T?.terrain ? `${T.terrain.built || ""}|${T.terrain.bare === true ? "bare" : "surface"}|${T.terrain.kind || ""}|${T.terrain.meta?.model || ""}` : "flat";
const terrainChanged = () => !!S.builtStamp && (S.builtTerrain !== (T.terrain || null) || S.builtStamp !== terrainStamp());
/* Re-place everything on the current ground (debounced; a load in flight ends in its own rebuild on the same terrain). */
function scheduleRebuild(why) {
  if (rebuildTimer) return;
  rebuildTimer = setTimeout(() => { rebuildTimer = null; if (loading || !S.builtStamp || !labels) return; console.info(`[rail] terrain ${why} — re-placing geometry on the ${groundModel().word}`); rebuild(); }, 80);
}
/* What the heights hang from, in plain words for cards and badges (CONTRACT §5: a DEM-derived ground is an estimate, never a survey). */
function groundModel() {
  const t = T?.terrain; if (typeof t?.heightAt !== "function") return { word: "flat ellipsoid", text: "no terrain grid loaded — heights are metres above sea level", bare: false };
  if (t.bare === true || /bare/i.test(t.meta?.model || "")) return { word: "bare-earth est.", text: `bare-earth estimate of the terrain grid (${t.source || "DEM"}${t.px_m ? `, ${Math.round(t.px_m)} m/px` : ""}) — est.`, bare: true };
  return { word: "surface DEM", text: `surface DEM (${t.source || "SRTM-type"}): tower clusters and tree canopy read above the real ground, so these heights are estimates — est.`, bare: false };
}

/* ---------- loading + normalising ---------- */
async function fetchOne(key, fresh) {
  try { const d = await K.loadJSON(FILES[key], { fresh }); have[key] = true; return d; }
  catch (e) {
    have[key] = false;
    if (FALLBACK[key]) { try { return await T.data.geojson(FALLBACK[key]); } catch (e2) { console.warn("[rail] fallback", key, e2.message); } }
    return null;
  }
}
async function loadAll(fresh) {
  if (loading) return loading;
  loading = (async () => {
    S.depths = await fetchOne("depths", fresh);
    const L = normLines(await fetchOne("lines", fresh)); S.segs = L.segs; S.lineInfo = L.info;
    S.stations = normStations(await fetchOne("stations", fresh));
    S.future = await fetchOne("future", fresh);
    S.other = await fetchOne("other", fresh);
    if (!have.stations) { exitsLoaded = false; exitsPromise = null; }
    rebuild();
    console.info(`[rail] ${S.lineInfo.size} lines / ${S.segs.length} segments · ${S.stations.size} stations · official files ${Object.values(have).filter(Boolean).length}/5`);
  })();
  try { await loading; } finally { loading = null; }
}
function normLines(doc) {
  const segs = [], info = new Map();
  S.depthDefault = Number.isFinite(+doc?.depth_default_m) && +doc.depth_default_m < 0 ? +doc.depth_default_m : DEPTH_DEFAULT;
  S.viaductDefault = Number.isFinite(+doc?.viaduct_default_m) && +doc.viaduct_default_m > 0 ? +doc.viaduct_default_m : VIADUCT_DEFAULT;
  for (const f of doc?.features || []) {
    const p = f.properties || {}; const code = p.line_code || p.code || "?", name = p.line_name || p.name || code, colour = p.colour || p.color || "#888888";
    const ug = String(p.ground_level || "").toUpperCase() === "UNDERGROUND";
    const depth = Number.isFinite(+p.depth_m) && +p.depth_m < 0 ? +p.depth_m : (ug ? S.depthDefault : 0);
    const elev = Number.isFinite(+p.elev_m) && +p.elev_m > 0 ? +p.elev_m : 0;
    // depth_source (lane E2): "default" = the line default (approx), "station_depth(n)" = n researched station depths averaged within
    // 400 m; the ../geo fallback carries none, so every tunnel is a default. elev_m is the file's viaduct default wherever OSM tags bridge=yes.
    const depthSrc = ug ? (p.depth_source || (Number.isFinite(+p.depth_m) && +p.depth_m < 0 ? "file" : "default")) : "surface";
    const elevSrc = elev > 0 ? (p.elev_source || null) : null, elevDefault = elev > 0 && elev === S.viaductDefault;
    for (const raw of K.geomLines(f.geometry)) {
      const coords = K.cleanLine(raw); if (!coords) continue; const len = K.lineLengthM(coords);
      segs.push({ code, name, colour, ug, depth, elev, coords, len, shared: !!p.shared, codes: p.line_codes || [code], type: p.rail_type || "MRT", depthSrc, elevSrc, elevDefault });
      const li = info.get(code) || { code, name, colour, type: p.rail_type || "MRT", len: 0, ugLen: 0, elevLen: 0, segs: 0, ugSegs: 0, defSegs: 0, viaDefSegs: 0, bbox: [Infinity, Infinity, -Infinity, -Infinity] };
      li.len += len; li.segs++;
      if (ug) { li.ugLen += len; li.ugSegs++; if (depthSrc === "default") li.defSegs++; }
      if (elev > 0) { li.elevLen += len; if (elevDefault) li.viaDefSegs++; }
      const bb = bboxOf(coords); li.bbox = [Math.min(li.bbox[0], bb[0]), Math.min(li.bbox[1], bb[1]), Math.max(li.bbox[2], bb[2]), Math.max(li.bbox[3], bb[3])];
      info.set(code, li);
    }
  }
  return { segs, info };
}
/* 'lines' as a python repr string: "[{'code': 'NSL', 'name': 'North South Line', 'colour': '#D42E12'}]" */
function parsePyLines(s) {
  const out = []; const re = /'code':\s*'([^']*)'(?:,\s*'name':\s*'([^']*)')?(?:,\s*'colour':\s*'([^']*)')?/g; let m;
  while ((m = re.exec(s))) out.push({ code: m[1], name: m[2] || m[1], colour: m[3] || "#888888" });
  return out;
}
function lineObj(l) {
  if (typeof l === "string") { const li = S.lineInfo.get(l); return { code: l, name: li?.name || l, colour: li?.colour || "#888888" }; }
  const code = l.code || l.line_code || "?"; const li = S.lineInfo.get(code);
  return { code, name: l.name || l.line_name || li?.name || code, colour: l.colour || l.color || li?.colour || "#888888" };
}
function merge(map, name, rec) {
  const s = map.get(name);
  if (!s) { map.set(name, { name, ...rec, lines: [...rec.lines], codes: [...(rec.codes || [])], levels: { ...(rec.levels || {}) } }); return; }
  for (const l of rec.lines) if (!s.lines.some(x => x.code === l.code)) s.lines.push(l);
  s.polys.push(...rec.polys); s.codes = [...new Set([...s.codes, ...(rec.codes || [])])]; s.ug = s.ug || rec.ug; Object.assign(s.levels, rec.levels || {});
  if (s.depth == null && rec.depth != null) { s.depth = rec.depth; s.depthSrc = rec.depthSrc; }
  for (const k of ["opened", "openedSrc", "exits", "exitsSrc", "status", "wikidata", "wikipedia", "names", "depthConf", "depthNote", "depthRef"]) if (s[k] == null && rec[k] != null) s[k] = rec[k];
  if (!Number.isFinite(s.lon) && Number.isFinite(rec.lon)) { s.lon = rec.lon; s.lat = rec.lat; }
}
function normStations(doc) {
  const map = new Map();
  const ringsOfPoly = (g, ug, lines) => {
    const out = []; if (!g) return out;
    const rings = g.type ? K.geomRings(g) : (Array.isArray(g) && Array.isArray(g[0]) && typeof g[0][0] === "number" ? [{ outer: g, holes: [] }] : []);
    for (const r of rings) { const outer = K.cleanRing(r.outer); if (outer) out.push({ outer, holes: r.holes || [], ug, colour: lines[0]?.colour || "#888888", code: lines[0]?.code }); }
    return out;
  };
  const list = Array.isArray(doc) ? doc : Array.isArray(doc?.stations) ? doc.stations : Array.isArray(doc?.items) ? doc.items : null;
  if (list) {                                                 // CONTRACT stations.json (lane E2: {v, src, exits_src, stations:[…]} or a bare list)
    for (const s of list) {
      if (!s?.name) continue; const lines = (s.lines || []).map(lineObj); const ug = String(s.ground_level || "").toUpperCase() === "UNDERGROUND";
      const levels = {}; for (const [code, lv] of Object.entries(s.ground_levels || {})) levels[code] = String(lv).toLowerCase();
      merge(map, s.name, { codes: s.codes || [], lines, polys: ringsOfPoly(s.polygon, ug, lines), lon: +s.lon, lat: +s.lat, ug, levels,
        depth: Number.isFinite(+s.depth_m) && +s.depth_m < 0 ? +s.depth_m : null, depthSrc: s.depth_source || null, depthConf: s.depth_confidence || null, depthNote: s.depth_note || null, depthRef: s.depth_ref || null,
        opened: s.opened ?? null, openedSrc: s.opened_src || null, exits: Array.isArray(s.exits) ? s.exits : null, exitsSrc: s.exits_src || doc?.exits_src || null, status: s.status || null,
        wikidata: s.wikidata || null, wikipedia: s.wikipedia || null, names: [s.name_zh, s.name_ms, s.name_ta].filter(Boolean).join(" · ") || null,
        type: s.rail_type || (lines.some(l => /LRT/i.test(l.code)) ? "LRT" : "MRT") });
    }
  } else {                                                    // GeoJSON mrt_stations.geojson (official MP2025 footprints)
    for (const f of doc?.features || []) {
      const p = f.properties || {}; if (!p.name || !f.geometry) continue;
      let lines = p.lines; if (typeof lines === "string") lines = parsePyLines(lines); lines = (lines || []).map(lineObj);
      const ug = String(p.ground_level || "").toUpperCase() === "UNDERGROUND";
      merge(map, p.name, { codes: [], lines, polys: ringsOfPoly(f.geometry, ug, lines), ug, type: p.rail_type || "MRT", depth: null, depthSrc: null, opened: null, exits: null });
    }
  }
  for (const s of map.values()) {
    if (!Number.isFinite(s.lon)) { let sx = 0, sy = 0, n = 0; for (const pl of s.polys) { const [cx, cy] = ringCentroid(pl.outer); sx += cx; sy += cy; n++; } if (n) { s.lon = sx / n; s.lat = sy / n; } }
    s.ug = s.polys.some(pl => pl.ug) || !!s.ug;
    const lv = Object.values(s.levels || {}); s.levelList = lv.length ? [...new Set(lv)] : [...new Set(s.polys.map(pl => pl.ug ? "underground" : "aboveground"))];
    if (!s.levelList.length) s.levelList = [s.ug ? "underground" : "aboveground"];
  }
  return map;
}
function depthOf(s) {
  if (!s.ug) return { d: 0, src: "surface", def: false };
  if (s.depth != null) { const def = /default/i.test(s.depthSrc || ""); return { d: s.depth, src: def ? "default" : (s.depthRef || s.depthSrc || "rail/stations.json"), def, conf: s.depthConf || null, note: s.depthNote || null }; }
  const e = S.depths?.[s.name]; const d = e && typeof e === "object" ? e.depth_m : (typeof e === "number" ? e : null);
  if (Number.isFinite(d) && d < 0) return { d, src: e?.source || "underground/stations_depth.json", def: false, conf: e?.confidence, note: e?.note };
  return { d: DEPTH_DEFAULT, src: "default", def: true, note: e?.note };
}

/* ---------- build ---------- */
function labelOpts(lc, extra) {
  return { font: "600 12px system-ui, -apple-system, 'Segoe UI', sans-serif", fillColor: lc.fill, outlineColor: lc.outline, outlineWidth: 3, style: C.LabelStyle.FILL_AND_OUTLINE,
    verticalOrigin: C.VerticalOrigin.BOTTOM, horizontalOrigin: C.HorizontalOrigin.CENTER, pixelOffset: new C.Cartesian2(0, -6),
    scaleByDistance: new C.NearFarScalar(600, 1.0, 14000, 0.55), distanceDisplayCondition: new C.DistanceDisplayCondition(0, LABEL_FAR), disableDepthTestDistance: Number.POSITIVE_INFINITY, ...extra };
}
function rebuild() {
  K.clearPrims(P); labels.removeAll(); flabels.removeAll();
  gCache.clear(); S.builtTerrain = T.terrain || null; S.builtStamp = terrainStamp(); S.rebuilds++;   // every height below = this terrain's ground + offset
  const above = [], elev = [], trace = [], deep = [], tubes = [];
  for (let idx = 0; idx < S.segs.length; idx++) {
    const sg = S.segs[idx]; const col = K.color(sg.colour);
    const tip = `${sg.name} · ${sg.ug ? `tunnel ${sg.depth} m below ground · ${sg.depthSrc === "default" ? "line default (approx)" : "from station depths"}` : sg.elev > 0 ? `viaduct +${sg.elev} m above ground${sg.elevDefault ? " (default height)" : ""}` : "at grade"}`;
    const i = idOf(`line:${sg.code}:${idx}`, tip);   // segment-keyed (H6): the card states this segment's depth / height and its source
    try {
      if (sg.ug) {
        trace.push(surfaceLine(sg.coords, { width: 3, color: col.withAlpha(0.5), id: i }));
        deep.push(reliefLine(sg.coords, sg.depth, { width: 6, color: col, id: i }));
        if (sg.len > 8) tubes.push(reliefTube(sg.coords, sg.depth, TUBE_R, col, i));
      } else if (sg.elev > 0) elev.push(reliefLine(sg.coords, sg.elev, { width: 5, color: col, id: i }));
      else above.push(surfaceLine(sg.coords, { width: 5, color: col, id: i }));
    } catch (e) { console.warn("[rail] segment", sg.code, e.message); }
  }
  K.addPrim(P, "above", K.linePrimitive(above, { ground: true }), groundColl());
  K.addPrim(P, "elev", K.linePrimitive(elev), prims);
  K.addPrim(P, "trace", K.linePrimitive(trace, { ground: true }), groundColl());
  K.addPrim(P, "deep", K.linePrimitive(deep), prims);
  K.addPrim(P, "tubes", K.fillPrimitive(tubes, { translucent: false, closed: true }), prims);
  const stA = [], stU = [], lc = K.labelColors(T);
  for (const s of S.stations.values()) {
    const dp = depthOf(s); const tip = `${s.name}${s.codes.length ? ` (${s.codes.join(" · ")})` : ""}${s.ug ? ` · ${dp.d} m below ground${dp.def ? " · line default (approx)" : ""}` : ""}`;
    for (const pl of s.polys) {
      const col = K.color(pl.colour); const i = idOf(`stn:${s.name}`, tip);
      try {
        const fg = footGround(pl.outer, s.lon, s.lat);   // the footprint's own ground: boxes sit on it (surface) or hang from it (depth)
        if (pl.ug) stU.push(K.polygonInstance(pl, { height: fg.c + dp.d - 3, extrudedHeight: fg.c + dp.d + 3, color: col.withAlpha(0.95), id: i }));
        else stA.push(K.polygonInstance(pl, { height: fg.lo, extrudedHeight: fg.hi + STN_H, color: col.withAlpha(0.85), id: i }));
      } catch (e) { console.warn("[rail] station polygon", s.name, e.message); }
    }
    if (Number.isFinite(s.lon)) {
      const sub = s.codes.length ? s.codes.join(" ") : s.lines.map(l => l.code).join(" · ");
      labels.add({ position: C.Cartesian3.fromDegrees(s.lon, s.lat, groundAt(s.lon, s.lat) + (s.ug ? 4 : STN_H + 4)), text: sub ? `${s.name}\n${sub}` : s.name, id: idOf(`stn:${s.name}`, tip), ...labelOpts(lc) });
    }
  }
  K.addPrim(P, "stnA", K.fillPrimitive(stA, { translucent: true, closed: true }), prims);
  K.addPrim(P, "stnU", K.fillPrimitive(stU, { translucent: true, closed: true }), prims);
  buildFuture(); buildOther(); applyVisibility(); updatePanel();
}
function buildFuture() {
  K.removePrim(P, "futureLines"); K.removePrim(P, "futureStn"); flabels.removeAll(); S.futureItems = [];
  if (!S.future) return;
  const lines = [], polys = [], grey = K.color("#7d8590"), lc = K.labelColors(T);
  for (const f of S.future.features || []) {
    const p = f.properties || {}; const g = f.geometry; if (!g) continue;
    if (/Line/.test(g.type)) {
      for (const raw of K.geomLines(g)) {
        const coords = K.cleanLine(raw); if (!coords) continue; const idx = S.futureItems.push({ kind: "line", p, coords, len: K.lineLengthM(coords) }) - 1;
        try { lines.push(surfaceLine(coords, { width: 3, id: idOf(`future:${idx}`, `Future rail alignment (${(p.ground_level || "").toLowerCase() || "level unknown"}) · u/c`), material: true })); } catch {}
      }
    } else {
      const rings = K.geomRings(g); const name = p.station || p.name || "Future station"; const yr = p.target_year || null;
      const idx = S.futureItems.push({ kind: "station", p, rings, name, yr }) - 1; const i = idOf(`future:${idx}`, `${name} · u/c${yr ? ` ${yr}` : ""}`);
      const outer0 = rings[0] && K.cleanRing(rings[0].outer); const [cx, cy] = outer0 ? ringCentroid(outer0) : [NaN, NaN];
      for (const r of rings) { const outer = K.cleanRing(r.outer); if (!outer) continue; try { const fg = footGround(outer, cx, cy); polys.push(K.polygonInstance({ outer, holes: r.holes }, { height: fg.lo, extrudedHeight: fg.hi + 6, color: grey.withAlpha(0.55), id: i })); } catch {} }
      if (outer0) { S.futureItems[idx].lon = cx; S.futureItems[idx].lat = cy;
        flabels.add({ position: C.Cartesian3.fromDegrees(cx, cy, groundAt(cx, cy) + 10), text: `${name}\nu/c${yr ? ` · ${yr}` : ""}${p.local_code ? ` · ${p.local_code}` : ""}`, id: i,
          ...labelOpts(lc, { font: "500 11px system-ui, -apple-system, 'Segoe UI', sans-serif", fillColor: lc.fill.withAlpha(0.85), distanceDisplayCondition: new C.DistanceDisplayCondition(0, 16000) }) }); }
    }
  }
  K.addPrim(P, "futureLines", K.linePrimitive(lines, { ground: true, dash: { color: grey, length: 14 } }), groundColl());
  K.addPrim(P, "futureStn", K.fillPrimitive(polys, { translucent: true, closed: true }), prims);
}
const colourOther = p => { if (/^#[0-9a-f]{6}$/i.test(p.colour || "")) return p.colour; const s = `${p.system || ""} ${p.name || ""} ${p.network || ""} ${p.status || ""}`; for (const [re, c] of OTHER_COLOURS) if (re.test(s)) return c; return "#8a8f98"; };
function buildOther() {
  K.removePrim(P, "otherG"); K.removePrim(P, "otherE"); K.removePrim(P, "otherD"); S.otherItems = [];
  if (!S.other) return;
  const ground = [], elev = [], deep = [];
  for (const f of S.other.features || []) {
    const p = f.properties || {}; if (!f.geometry || !/Line/.test(f.geometry.type) || p.covered_by_official) continue;
    const isDepot = /depot|yard/i.test(p.system || ""); if (isDepot && !opts.depots) continue;
    const name = p.name || p.system || "Rail"; const colour = colourOther(p); const faint = /abandoned|disused/.test(p.status || ""); const col = K.color(colour, faint ? 0.55 : 0.9);
    for (const raw of K.geomLines(f.geometry)) {
      const coords = K.cleanLine(raw); if (!coords) continue; const idx = S.otherItems.push({ p, coords, name, colour, len: K.lineLengthM(coords), depot: isDepot }) - 1;
      const i = idOf(`other:${idx}`, `${name}${p.status ? ` · ${p.status}` : ""}`);
      try {
        if (+p.depth_m < 0) deep.push(reliefLine(coords, +p.depth_m, { width: 3, color: col, id: i }));
        else if (+p.elev_m > 0) elev.push(reliefLine(coords, +p.elev_m, { width: 2.5, color: col, id: i }));
        else ground.push(surfaceLine(coords, { width: 2.5, color: col, id: i }));
      } catch {}
    }
  }
  K.addPrim(P, "otherG", K.linePrimitive(ground, { ground: true }), groundColl()); K.addPrim(P, "otherE", K.linePrimitive(elev), prims); K.addPrim(P, "otherD", K.linePrimitive(deep), prims);
}
/* J-02 (terrain contract): in Underground (x-ray) mode the "Underground structures (3D)" layer owns every tunnel and station box — it
   hangs them from the same local ground + depth, so two sets would overdraw. Our deep lines, hex tubes, station boxes and OSM deep lines
   hide whenever that layer is on in x-ray (a layer that failed to load does not count) and return when it is switched off or outside
   x-ray. Re-decided on the 'underground', 'layer' and 'module' events. */
function xrayHides() {
  if (!T.state?.underground || !T.layer?.isOn?.("underground")) return false;
  return !T.modules.get("underground")?._failed;
}
function applyVisibility() {
  const on = visible, near = (lastCam?.height ?? 1e9) < TUBE_NEAR, lab = T.state.labels !== false;
  const x = xrayHides(); xray.tunnels = x; xray.stations = x;
  const set = (k, v) => { if (P[k]) P[k].show = !!v; };
  set("above", on); set("elev", on); set("stnA", on); set("stnU", on && !x);
  set("trace", on && opts.trace); set("deep", on && !near && !x); set("tubes", on && near && !x);
  set("futureLines", on && opts.future); set("futureStn", on && opts.future);
  set("otherG", on && opts.other); set("otherE", on && opts.other); set("otherD", on && opts.other && !x);   // OSM deep lines (CRL / DTL3e / TEL5 u/c, depots) are x-ray future_rail / depot structures
  labels.show = on && lab; flabels.show = on && lab && opts.future;
}
const segCounts = () => { let ug = 0, def = 0, via = 0; for (const s of S.segs) { if (s.ug) { ug++; if (s.depthSrc === "default") def++; } else if (s.elevDefault) via++; } return { ug, def, via }; };
function updatePanel() {
  const st = [...S.stations.values()], ugN = st.filter(s => s.ug).length, withDepth = st.filter(s => s.ug && !depthOf(s).def).length, sc = segCounts();
  panel.files([
    { label: "lines", ok: S.segs.length > 0, miss: !have.lines, note: S.segs.length ? (have.lines ? `rail/lines.json · ${S.lineInfo.size} lines, ${S.segs.length} segments${sc.def ? ` · ${sc.def}/${sc.ug} tunnel segments at the ${S.depthDefault} m default (approx)` : ""}` : `rail/lines.json not fetched yet → MP2025 geometry via ../geo (${S.lineInfo.size} lines, ${S.segs.length} segments; every tunnel at the ${S.depthDefault} m default, approx)`) : "not fetched yet" },
    { label: "stations", ok: st.length > 0, miss: !have.stations, note: st.length ? (have.stations ? `rail/stations.json · ${st.length}` : `rail/stations.json not fetched yet → MP2025 footprints via ../geo (${st.length}); exits from OSM`) : "not fetched yet" },
    { label: "depths", ok: have.depths, miss: !have.depths || withDepth < ugN, note: have.depths ? `${withDepth}/${ugN} underground stations researched · others default −20 m (approx)` : "stations_depth.json not fetched yet · all tunnels −20 m (approx)" },
    { label: "future", ok: !!S.future, miss: !have.future, note: S.future ? (have.future ? `rail/future.json · ${S.futureItems.length} items` : `rail/future.json not fetched yet → mrt_future.geojson via ../geo (${S.futureItems.length} items)`) : "not fetched yet" },
    { label: "other", ok: have.other, note: have.other ? `rail/other.json · ${S.otherItems.length} drawn${opts.depots ? "" : " (depots hidden)"}` : "rail/other.json not fetched yet" },
  ]);
  panel.count("future", S.futureItems.length || null); panel.count("other", S.otherItems.length || null);
  updateBadges();
}
/* Layer-row APPROX badge (CONTRACT §5, review H6): its title counts what is drawn at a default rather than a published figure, from
   the loaded files; main.js renders mod.badges once at registration, so the one badge element is updated in place here. */
function updateBadges() {
  const st = [...S.stations.values()], ugN = st.filter(s => s.ug).length, defN = st.filter(s => s.ug && depthOf(s).def).length, sc = segCounts();
  const parts = [];
  if (defN || sc.def) parts.push(`${defN}/${ugN} underground stations and ${sc.def}/${sc.ug} tunnel segments drawn at the ${S.depthDefault} m line default (no published depth)`);
  if (sc.via) parts.push(`${sc.via} viaduct segments at the +${S.viaductDefault} m default height (OSM bridge tag, not a measured height)`);
  const gm = groundModel(); parts.push(`heights hang from the local ground of a ${gm.word === "flat ellipsoid" ? "flat ellipsoid (no terrain grid)" : gm.text}`);
  const title = parts.length ? parts.join(" · ") : null;
  mod.badges = mod.badges.filter(b => b.kind !== "approx"); if (title) mod.badges.push({ text: "approx", kind: "approx", title });
  const wrap = mod._row?.querySelector?.(".tw-badges"); if (!wrap) return;
  let el = wrap.querySelector(".tw-b.approx");
  if (!title) { el?.remove(); return; }
  if (!el) { el = document.createElement("span"); el.className = "tw-b approx"; el.textContent = "approx"; wrap.insertBefore(el, wrap.querySelector(".tw-b.err")); }
  el.title = title;
}
function recolourLabels() { const lc = K.labelColors(T); K.recolour(labels, lc); K.recolour(flabels, lc); }

/* ---------- exits (fallback: OSM subway_entrance nodes) ---------- */
function loadExitsOSM() {
  if (exitsPromise) return exitsPromise;
  exitsPromise = K.loadJSON(`${cfg.paths.rail}/osm_rail.json`).then(doc => {
    const ents = (doc.features || []).filter(f => f.geometry?.type === "Point" && /entrance/.test(f.properties?.railway || ""));
    const stns = [...S.stations.values()].filter(s => Number.isFinite(s.lon));
    for (const s of stns) if (!have.stations) s.exits = null;
    for (const e of ents) {
      const [lon, lat] = e.geometry.coordinates; const nm = e.properties.name || ""; let best = null, bd = 420;
      for (const s of stns) { if (Math.abs(s.lon - lon) > 0.006 || Math.abs(s.lat - lat) > 0.006) continue; const d = distM(lon, lat, s.lon, s.lat) * (nm && nm.startsWith(s.name) ? 0.5 : 1); if (d < bd) { bd = d; best = s; } }
      if (best) (best.exits ||= []).push([lon, lat, e.properties.ref ? `Exit ${e.properties.ref}` : (nm || "Exit")]);
    }
    for (const s of stns) if (s.exits) s.exits.sort((a, b) => String(a[2]).localeCompare(String(b[2]), "en", { numeric: true }));
    exitsLoaded = true; return true;
  }).catch(e => { console.info("[rail] osm_rail.json exits unavailable:", e.message); exitsLoaded = true; return false; });
  return exitsPromise;
}

/* ---------- cards ---------- */
function nearPois(s) { const pm = T.modules.get("pois"); if (!pm?.countNear || !pm._ready) return null; const n = pm.countNear(s.lon, s.lat, 400); return n == null ? null : `${n} within 400 m`; }
function belowAt(lon, lat, depth) {
  T.ui.card(T.ui.current()); T.camera.mode("underground");
  const [elon, elat] = offsetM(lon, lat, (T.camera.info().heading + 180) % 360, 90);
  // depth below LOCAL ground: main.js floors the x-ray camera at ground + minHeight and the x-ray tubes sit at ground + depth
  const g = meshGroundAt(elon, elat);   // one mesh-corrected pick: the x-ray camera stands where the person looks
  const below = Math.max((cfg.underground?.minHeight ?? -80) + 3, depth + 6), h = g + below;
  scene.camera.setView({ destination: C.Cartesian3.fromDegrees(elon, elat, h), orientation: { heading: C.Math.toRadians(bearing(elon, elat, lon, lat)), pitch: C.Math.toRadians(-6), roll: 0 } });
  T.ui.toast(`Below ground at ${fmtNum(below, 0)} m — W A S D to move, R/F up and down`, 3500);
}
function standAt(lon, lat, towardLon, towardLat, what) {
  const open = T.modules.get("buildings")?.nearestOpen; let p = [lon, lat]; if (open) { try { p = open(lon, lat); } catch {} }
  T.camera.mode("walk"); T.camera.lookAt(p[0], p[1], cfg.walk.eye, bearing(p[0], p[1], towardLon, towardLat), 2);
  T.ui.toast(`Standing at ${what} — W A S D to walk`, 3200);
}
function exitsSection(s) {
  const ex = s.exits || [];
  if (!ex.length) return { id: "exits", title: "Exits", html: `<p class="muted">${have.stations ? "No exits recorded in rail/stations.json." : exitsLoaded ? "No OSM entrance nodes within 420 m." : "Looking up OSM entrances…"}</p>` };
  const html = `<div class="p1-exits">${ex.slice(0, 14).map((e, i) => `<button data-exit="${i}" title="Fly to ${esc(e[2] || "exit")}">${esc(e[2] || `Exit ${i + 1}`)}</button>`).join("")}${ex.length > 14 ? `<small>+${ex.length - 14} more</small>` : ""}</div>`;
  setTimeout(() => document.querySelectorAll("#card [data-exit]").forEach(b => { b.onclick = () => { const e = ex[+b.dataset.exit]; if (!e) return;
    T.camera.flyTo({ lon: e[0], lat: e[1] - 0.0011, height: 130, heading: 0, pitch: -46, duration: 1.4 }); T.ui.toast(`${s.name} — ${e[2]}`, 2200); }; }), 0);
  const official = have.stations && /lta|data\.gov/i.test(s.exitsSrc || "") && !/osm|openstreetmap/i.test(s.exitsSrc || "");
  return { id: "exits", title: `Exits (${ex.length})`, badge: official ? { text: "official", kind: "official", title: s.exitsSrc || "LTA MRT Station Exit (data.gov.sg)" } : { text: "OSM", kind: "osm", title: "OpenStreetMap subway_entrance nodes (ODbL)" }, html };
}
/* The x-ray module's per-line platform depths for this station (structures.json ids station:<line>:<slug>), when it is loaded — so the
   two cards agree on what is published, interpolated, derived or a default (J-02); silent when the module is off or has no entry. */
function xrayDepths(s) {
  const u = T.modules.get("underground"); if (!u?._ready || typeof u.api?.get !== "function") return null;
  const slug = s.name.toLowerCase().replace(/[^a-z0-9]+/g, "-"); const out = [];
  for (const l of s.lines) {
    let st = null; try { st = u.api.get(`station:${l.code}:${slug}`); } catch { st = null; } if (!st) continue;
    const d = Number.isFinite(st._rep) ? st._rep : st.coords?.[0]?.[2]; if (!Number.isFinite(d)) continue;
    out.push(`${l.code} ${fmtNum(d, 0)} m (${XRAY_SRC[st.depth_source] || st.depth_source || "unknown"}${st.level_basis === "derived" ? ", derived from the published order" : ""})`);
  }
  return out.length ? out.join(" · ") : null;
}
function stationCard(name) {
  const s = S.stations.get(name); if (!s) return; const dp = depthOf(s); const gm = groundModel(), g = Number.isFinite(s.lon) ? meshGroundAt(s.lon, s.lat) : null;   // the card reads the rendered ground, fresh (F2)
  const badges = [{ text: "official", kind: "official", title: "Footprint + lines: URA Master Plan 2025 (data.gov.sg)" }];
  if (s.ug && dp.def) badges.push({ text: "approx", kind: "approx", title: "depth: default −20 m — no published figure" });
  const rows = [
    ["Codes", s.codes.length ? s.codes.join(" · ") : null],
    ["Lines", K.chips(s.lines.map(l => ({ text: l.code, colour: l.colour, title: l.name }))), { html: true }],
    ["Type", `${s.type} station${s.status && s.status !== "open" ? ` · ${s.status}` : ""}`],
    ["Ground level", Object.keys(s.levels || {}).length > 1 && s.levelList.length > 1 ? Object.entries(s.levels).map(([c, l]) => `${c} ${l}`).join(" · ") : s.levelList.map(title).join(" + ")],
    ["Ground here", g != null ? `${fmtNum(g, 0)} m · ${gm.word}${gm.word === "flat ellipsoid" ? "" : " (est.)"}` : null],
    ["Depth", s.ug ? (dp.def ? `${fmtNum(dp.d, 0)} m below ground · line default (approx)` : `${fmtNum(dp.d, 0)} m below ground${dp.conf ? ` · ${dp.conf} confidence` : ""}`) : null],
    ["Depth note", dp.note && !dp.def ? dp.note : null],
    ["Platform depths (x-ray)", s.ug ? xrayDepths(s) : null],
    ["Opened", s.opened != null ? `${s.opened}${s.openedSrc ? ` (${String(s.openedSrc).replace(/^wikidata:/, "Wikidata ")})` : ""}` : null],
    ["Other names", s.names || null],
    ["Wikipedia", s.wikipedia ? `<a href="https://en.wikipedia.org/wiki/${esc(encodeURIComponent(String(s.wikipedia).replace(/^en:/, "").replace(/ /g, "_")))}" target="_blank" rel="noopener">${esc(String(s.wikipedia).replace(/^en:/, ""))}</a>` : null, { html: true }],
    ["Nearby places", nearPois(s)],
  ];
  const card = { key: `rail:stn:${name}`, title: s.name, subtitle: s.lines.map(l => l.name).join(" · "), badges, rows, sections: [], actions: [
      { label: "Fly to", run: () => T.camera.lookAtTarget(s.lon, s.lat, meshGroundAt(s.lon, s.lat) + 10, { distance: 450, heading: (T.camera.info().heading + 15) % 360, pitch: -36 }) },
      ...(s.ug ? [{ label: "Below ground", title: "Underground mode beside the platforms", run: () => belowAt(s.lon, s.lat, dp.d) }] : []),
      { label: "Stand at an exit", title: "Walk mode at the first exit (or beside the station)", run: () => { const e = s.exits?.[0]; if (e) standAt(...offsetM(e[0], e[1], 200, 7), e[0], e[1], `${s.name} ${e[2]}`); else standAt(...offsetM(s.lon, s.lat, 180, 35), s.lon, s.lat, s.name); } }],
    source: `Footprint + lines: URA Master Plan 2025 rail layers (data.gov.sg, Singapore Open Data Licence). ${s.ug ? (dp.def ? `Depth: default ${DEPTH_DEFAULT} m, no published figure (approx). ` : `Depth source: ${dp.src}. `) : ""}Heights: local ground + offset, ground = ${gm.text}. ${have.stations ? (s.exitsSrc ? `Exits: ${s.exitsSrc}.` : "") : "Exits: OpenStreetMap (ODbL)."}` };
  card.sections.push(exitsSection(s));
  if (!have.stations && !exitsLoaded) loadExitsOSM().then(() => { if (T.ui.current() === card) T.ui.cardSection(card, exitsSection(s)); });
  return card;
}
/* Plain words for a segment's depth_source. */
function depthWord(sg) {
  if (!sg.ug) return null;
  if (sg.depthSrc === "default") return "line default (approx)";
  const m = /^station_depth\((\d+)\)$/.exec(sg.depthSrc || ""); if (m) return `from ${m[1]} researched station depth${m[1] === "1" ? "" : "s"} within 400 m`;
  return sg.depthSrc === "file" ? "rail/lines.json" : (sg.depthSrc || "unknown");
}
/* segIdx = the picked segment (ids are line:<code>:<segIdx>, H6): the card then states that segment's depth / height and its source;
   the search box opens the line alone. */
function lineCard(code, segIdx) {
  const li = S.lineInfo.get(code); if (!li) return;
  const sg = Number.isInteger(segIdx) && S.segs[segIdx]?.code === code ? S.segs[segIdx] : null;
  const stns = [...S.stations.values()].filter(s => s.lines.some(l => l.code === code));
  const share = li.len ? Math.round(100 * li.ugLen / li.len) : 0; const [w, s0, e, n] = li.bbox; const span = Math.max(e - w, n - s0) * 111000;
  const ugSeg = sg?.ug ? sg : S.segs.find(x => x.code === code && x.ug);
  const badges = [{ text: "official", kind: "official", title: "URA Master Plan 2025 rail layer (data.gov.sg)" }];
  if (sg) {
    if (sg.ug && sg.depthSrc === "default") badges.push({ text: "approx", kind: "approx", title: `depth is the ${S.depthDefault} m line default — no published figure for this segment` });
    else if (!sg.ug && sg.elevDefault) badges.push({ text: "approx", kind: "approx", title: `viaduct height is the +${S.viaductDefault} m default (OSM bridge tag, not a measured height)` });
  } else if (li.defSegs || li.viaDefSegs) {
    badges.push({ text: "approx", kind: "approx", title: [li.defSegs ? `${li.defSegs}/${li.ugSegs} tunnel segments at the ${S.depthDefault} m line default` : null, li.viaDefSegs ? `${li.viaDefSegs} viaduct segments at the +${S.viaductDefault} m default height` : null].filter(Boolean).join(" · ") });
  }
  const rows = [["Line", K.chips([{ text: code, colour: li.colour, title: li.name }]), { html: true }], ["Length", `${fmtNum(li.len / 1000, 1)} km`], ["Stations", stns.length || null],
    ["Underground share", `${share} %`], ["Elevated share", li.elevLen ? `${Math.round(100 * li.elevLen / li.len)} %` : null], ["Segments", li.segs]];
  if (sg) rows.push(
    ["Segment here", `${fmtNum(sg.len / 1000, 2)} km${sg.shared && sg.codes.length > 1 ? ` · shared with ${sg.codes.filter(c => c !== code).join(", ")}` : ""}`],
    ["Depth here", sg.ug ? `${fmtNum(sg.depth, 0)} m below local ground · ${depthWord(sg)}` : null],
    ["Elevation", sg.ug ? null : sg.elev > 0 ? `+${fmtNum(sg.elev, 0)} m viaduct above local ground · ${sg.elevDefault ? `default viaduct height (approx)${sg.elevSrc === "osm_bridge" ? ", OSM bridge tag" : sg.elevSrc ? `, ${sg.elevSrc}` : ""}` : (sg.elevSrc || "rail/lines.json")}` : "at grade (clamped to the terrain)"],
    ["Ground model", groundModel().text]);
  rows.push(["Tunnel depths", li.ugSegs ? `${li.defSegs}/${li.ugSegs} tunnel segments at the ${S.depthDefault} m line default (approx)${li.ugSegs > li.defSegs ? ` · ${li.ugSegs - li.defSegs} from researched station depths` : ""}` : null]);
  return { key: `rail:line:${code}${sg ? `:${segIdx}` : ""}`, title: li.name, subtitle: `${li.type} line · ${code}${sg ? ` · ${sg.ug ? "tunnel" : sg.elev > 0 ? "viaduct" : "at-grade"} segment` : ""}`, badges, rows,
    actions: [{ label: "Fit to line", run: () => T.camera.flyTo({ lon: (w + e) / 2, lat: (s0 + n) / 2, height: Math.max(3000, span * 1.25), heading: 0, pitch: -62, duration: 1.8 }) },
      ...(ugSeg ? [{ label: "Below ground", title: sg?.ug ? "Underground mode at this tunnel segment" : "Underground mode at a tunnel segment", run: () => { const m = ugSeg.coords[Math.floor(ugSeg.coords.length / 2)]; belowAt(m[0], m[1], ugSeg.depth); } }] : [])],
    source: have.lines ? `rail/lines.json (lane E2: URA Master Plan 2025 geometry; tunnel depth = researched station depths averaged within 400 m, else the ${S.depthDefault} m line default, approx; viaducts +${S.viaductDefault} m where OSM tags a bridge, approx)`
      : `URA Master Plan 2025 rail layer (data.gov.sg, Singapore Open Data Licence) via the Nation Tracker · every tunnel at the ${S.depthDefault} m default (approx)` };
}
function futureCard(idx) {
  const it = S.futureItems[idx]; if (!it) return; const p = it.p;
  if (it.kind === "line") return { key: `rail:future:${idx}`, title: "Future rail alignment", subtitle: "under construction / announced", badges: [{ text: "official", kind: "official", title: "URA Master Plan 2025 (data.gov.sg)" }],
    rows: [["Status", "u/c"], ["Level", p.ground_level ? title(p.ground_level) : null], ["Segment length", `${fmtNum(it.len / 1000, 2)} km`], ["Type", p.rail_type || null]],
    source: have.future ? "rail/future.json (URA Master Plan 2025 rail layer)" : "URA Master Plan 2025 rail layer via the Nation Tracker's mrt_future.geojson (data.gov.sg)" };
  return { key: `rail:future:${idx}`, title: it.name, subtitle: `${p.line || "future station"} · u/c${it.yr ? ` ${it.yr}` : ""}`, badges: [{ text: "official", kind: "official", title: "URA Master Plan 2025 reserved site" }],
    rows: [["Code", p.local_code || null], ["Line", p.line || null], ["Stage", p.stage || null], ["Target", it.yr], ["Status", p.status || "under construction / announced"], ["Level", p.ground_level ? title(p.ground_level) : null], ["Geometry", p.geometry_source || null]],
    actions: [{ label: "Fly to", run: () => T.camera.lookAtTarget(it.lon, it.lat, meshGroundAt(it.lon, it.lat) + 6, { distance: 400, heading: 20, pitch: -35 }) }],
    source: have.future ? "rail/future.json" : "URA Master Plan 2025 reserved-site footprint (data.gov.sg) via the Nation Tracker" };
}
function otherCard(idx) {
  const it = S.otherItems[idx]; if (!it) return; const p = it.p;
  return { key: `rail:other:${idx}`, title: it.name, subtitle: [p.system && p.system !== it.name ? p.system : null, p.status].filter(Boolean).join(" · ") || "rail", badges: [{ text: "OSM", kind: "osm", title: "OpenStreetMap (ODbL)" }],
    rows: [["Railway", p.railway || null], ["Operator", p.operator || null], ["Network", p.network || null], ["Service", p.service || null], ["Level", +p.depth_m < 0 ? `${p.depth_m} m${p.depth_source ? ` (${p.depth_source})` : ""}` : +p.elev_m > 0 ? `+${p.elev_m} m` : "at grade"],
      ["Segment length", `${fmtNum(it.len / 1000, 2)} km`], ["Near official line", p.near_official_line || null], ["Gauge", p.gauge || null], ["Electrified", p.electrified || null], ["ID", p.id || null]],
    source: "OpenStreetMap railway ways not covered by the official MP2025 geometry (ODbL), via rail/other.json" };
}
function openKey(key) { const card = openKeyCard(key); if (card) T.ui.card(card); return card; }

/* ---------- manifest watcher: load official files when they appear ---------- */
async function retryMissing({ changed, manifest }) {
  if (loading) return;
  const missing = Object.keys(FILES).filter(k => !have[k]); if (!missing.length) { if (stopWatch) { stopWatch(); stopWatch = null; } return; }
  for (const k of missing) if (await K.dataExists(FILES[k])) { console.info(`[rail] ${FILES[k]} appeared — reloading`); await loadAll(true); T.ui.toast("Rail: official files loaded", 2200); return; }
}

/* ---------- module ---------- */
const mod = {
  id: "rail", label: "Rail (MRT · LRT)", group: "Transport", defaultOn: true,
  provenance: "URA Master Plan 2025 rail layers (data.gov.sg) · depths: LTA/press research · exits + other rail: OpenStreetMap",
  /* CONTRACT §5 row badges; updateBadges() fills the APPROX title with the default-depth counts once the files are loaded (H6). */
  badges: [{ text: "official", kind: "official", title: "line geometry + station footprints: URA Master Plan 2025 rail layers (data.gov.sg)" },
    { text: "OSM", kind: "osm", title: "other rail (Sentosa Express, RTS Link, depots) and fallback exits: OpenStreetMap (ODbL)" },
    { text: "approx", kind: "approx", title: `tunnel depths: researched station depths where known, else the ${DEPTH_DEFAULT} m line default (counts fill in once rail/*.json load); heights hang from the terrain grid's local ground (est.)` }],
  legend: [["#D42E12", "NSL"], ["#009645", "EWL"], ["#9900AA", "NEL"], ["#FA9E0D", "CCL"], ["#005EC4", "DTL"], ["#9D5B25", "TEL"], ["#748477", "LRT"], ["#7d8590", "future (u/c)"]], legendKind: "line",
  async init(_T) {
    T = _T; scene = T.scene; K.initGround(scene);
    prims = new C.PrimitiveCollection(); scene.primitives.add(prims); gprims = scene.groundPrimitives;
    labels = prims.add(new C.LabelCollection()); flabels = prims.add(new C.LabelCollection());
    panel = K.subPanel(mod);
    panel.toggle("trace", "Tunnel surface trace", opts.trace, "#9D5B25", v => { opts.trace = v; saveOpts(); applyVisibility(); }, "Translucent trace of tunnel alignments at the surface (tunnels themselves show in underground mode)");
    panel.toggle("future", "Future lines (u/c)", opts.future, "#7d8590", v => { opts.future = v; saveOpts(); applyVisibility(); });
    panel.toggle("other", "Other rail", opts.other, "#f2b705", v => { opts.other = v; saveOpts(); applyVisibility(); }, "Sentosa Express, RTS Link, OSM rail not in the official layer");
    panel.toggle("depots", "Depot tracks", opts.depots, "#8a8f98", v => { opts.depots = v; saveOpts(); buildOther(); applyVisibility(); updatePanel(); }, "OSM depot / yard tracks (OSM)");
    panel.action("Reload", () => loadAll(true).then(() => T.ui.toast("Rail layers re-read", 1800)), "Re-read rail/*.json and stations_depth.json");
    T.on("underground", applyVisibility); T.on("labels", applyVisibility); T.on("theme", recolourLabels);
    // J-02: re-decide who draws the tunnels when the x-ray layer is switched or its module becomes ready / fails
    const ugEvt = e => { if (e?.id === "underground") applyVisibility(); };
    T.on("module", ugEvt); T.on("layer", ugEvt);
    // terrain contract: re-place every height when the GRID changes ("terrain" = a new T.terrain; onCamera also notices a swapped one).
    // "terrain:ready" only says the mesh caught up with the grid we already stand on — nothing to re-place unless a newer grid slipped in
    // between (F2: the unconditional rebuild here cost ≈13k mesh picks = seconds of freeze a few seconds after every boot).
    T.on("terrain", () => scheduleRebuild("reloaded")); T.on("terrain:ready", () => { if (terrainChanged()) scheduleRebuild("ready on a newer grid"); });
    T.on("search:select", r => { if (r.module === "rail" && r.id) setTimeout(() => openKey(r.id), 300); });
    stopWatch = K.manifestWatch(retryMissing);
    await loadAll(false);
  },
  setVisible(on) { visible = on; applyVisibility(); },
  onCamera(cam) { lastCam = cam; const near = cam.height < TUBE_NEAR; if (near !== wasNear) { wasNear = near; applyVisibility(); } if (terrainChanged()) scheduleRebuild("changed"); },
  pick(picked) { const id = picked?.id; if (!id || id.module !== "rail") return; return openKeyCard(id.key); },
  search(q) {
    const s = q.toLowerCase(); const out = [];
    for (const st of S.stations.values()) {
      const i = st.name.toLowerCase().indexOf(s); const ci = st.codes.findIndex(c => c.toLowerCase().startsWith(s)); if (i < 0 && ci < 0) continue;
      out.push({ score: (i === 0 || ci >= 0 ? 0 : 1) + st.name.length / 100, label: st.name, sub: `${st.type} station · ${st.codes.length ? st.codes.join(" ") : st.lines.map(l => l.code).join(" ")}`, lon: st.lon, lat: st.lat, height: 700, id: `stn:${st.name}` });
    }
    for (const li of S.lineInfo.values()) if (li.name.toLowerCase().includes(s) || li.code.toLowerCase() === s) out.push({ score: 0.5, label: li.name, sub: `${li.type} line · ${li.code}`, lon: (li.bbox[0] + li.bbox[2]) / 2, lat: (li.bbox[1] + li.bbox[3]) / 2, height: 9000, id: `line:${li.code}` });
    out.sort((a, b) => a.score - b.score); return out.slice(0, 8);
  },
  stats() {
    const st = [...S.stations.values()], ug = st.filter(s => s.ug), sc = segCounts();
    return { lines: S.lineInfo.size, segments: S.segs.length, stations: st.length, underground_stations: ug.length, with_depth: ug.filter(s => !depthOf(s).def).length,
      tunnel_segments: sc.ug, default_depth_segments: sc.def, default_height_viaducts: sc.via, xray_draws: { ...xray },
      ground_model: groundModel().word, terrain_bare: groundModel().bare ? 1 : 0, terrain_rebuilds: S.rebuilds, ground_samples: gCache.size, ground_read: "grid", mesh_reads: S.meshReads,
      future_lines: S.futureItems.filter(f => f.kind === "line").length, future_stations: S.futureItems.filter(f => f.kind === "station").length, other_lines: S.otherItems.length,
      labels: labels?.length ?? 0, official_files: Object.values(have).filter(Boolean).length, fallback: have.lines ? 0 : 1 };
  },
  depthOf: name => { const s = S.stations.get(name); return s ? depthOf(s) : null; },
  /* QA hook: feed documents directly (e.g. the ../geo GeoJSON fallback shapes) without fetching; `Reload` restores the files. */
  _debugLoad(docs = {}) {
    if (docs.depths !== undefined) S.depths = docs.depths; if (docs.lines) { have.lines = !!docs.officialLines; const L = normLines(docs.lines); S.segs = L.segs; S.lineInfo = L.info; }
    if (docs.stations) { have.stations = !!docs.officialStations; S.stations = normStations(docs.stations); exitsLoaded = false; exitsPromise = null; }
    if (docs.future !== undefined) S.future = docs.future; if (docs.other !== undefined) S.other = docs.other; rebuild(); return mod.stats();
  },
  stationNear(lon, lat, r = 400) { let best = null, bd = r; for (const s of S.stations.values()) { const d = distM(lon, lat, s.lon, s.lat); if (d < bd) { bd = d; best = s; } } return best ? { name: best.name, codes: best.codes, lines: best.lines.map(l => l.code), dist_m: Math.round(bd) } : null; },
  destroy() { if (stopWatch) stopWatch(); if (rebuildTimer) { clearTimeout(rebuildTimer); rebuildTimer = null; } K.clearPrims(P); try { scene.primitives.remove(prims); } catch {} },
};
/* Keys: stn:<name> · line:<code> (search) · line:<code>:<segIdx> (picked segment) · future:<idx> · other:<idx>. */
function openKeyCard(key) {
  const [kind, ...rest] = String(key || "").split(":"); const v = rest.join(":");
  if (kind === "stn") return stationCard(v);
  if (kind === "line") return lineCard(rest[0], rest.length > 1 && /^\d+$/.test(rest[1]) ? +rest[1] : null);
  if (kind === "future") return futureCard(+v); if (kind === "other") return otherCard(+v);
}
export default mod;
