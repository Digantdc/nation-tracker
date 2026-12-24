/* Singapore twin — shared helpers for the lane-P1 modules (rail.js, pois.js, nature.js): canvas pin / tree glyphs, the
   layer-row sub-panel (file status · sub-toggles · Reload), the official_manifest.json watcher, GeoJSON → Cesium geometry
   helpers and small colour/label utilities. Nothing here draws on its own. */
import { esc, distM } from "./util.js?v=1";

const C = window.Cesium;

/* ---------- style (injected once; twin.css belongs to the viewer core) ---------- */
let styled = false;
export function ensureStyle() {
  if (styled || document.getElementById("p1-style")) { styled = true; return; }
  styled = true;
  const s = document.createElement("style"); s.id = "p1-style";
  s.textContent = `
.p1-sub{padding:3px 0 0 21px;font-size:10.5px;color:var(--muted);line-height:1.5}
.tw-mod.off .p1-sub{display:none}
.p1-sub .files{display:flex;flex-direction:column;gap:0;color:var(--dim)}
.p1-sub .files span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.p1-sub .files b{font-weight:600;color:var(--muted)}
.p1-sub .files .miss{color:var(--amber)}
.p1-sub .cats{display:flex;flex-wrap:wrap;gap:1px 8px;margin-top:2px}
.p1-sub .cats label{display:inline-flex;align-items:center;gap:4px;cursor:pointer;white-space:nowrap}
.p1-sub .cats input{margin:0;width:11px;height:11px;accent-color:var(--accent)}
.p1-sub .cats i{display:inline-block;width:9px;height:9px;border-radius:50%;box-shadow:0 0 0 1px var(--line2)}
.p1-sub .cats small{color:var(--dim)}
.p1-sub .acts{margin-top:3px;display:flex;gap:6px;flex-wrap:wrap}
.p1-sub .acts button,.p1-exits button{font:inherit;font-size:10.5px;padding:1px 7px;border-radius:5px;border:1px solid var(--line2);background:var(--panel2);color:var(--text);cursor:pointer}
.p1-sub .acts button:hover,.p1-exits button:hover{border-color:var(--accent)}
.p1-exits{display:flex;flex-wrap:wrap;gap:4px;padding:2px 0}
.p1-exits small{color:var(--dim);align-self:center}
.p1-chips{display:inline-flex;flex-wrap:wrap;gap:3px;justify-content:flex-end}
.p1-chip{display:inline-block;padding:0 6px;border-radius:9px;font-size:10px;font-weight:700;color:#fff;line-height:16px;letter-spacing:.03em;text-shadow:0 0 2px rgba(0,0,0,.35)}
`;
  document.head.appendChild(s);
}

/* ---------- layer-row sub-panel ---------- */
export function subPanel(mod) {
  ensureStyle();
  const el = document.createElement("div"); el.className = "p1-sub";
  el.innerHTML = `<div class="files"></div><div class="cats"></div><div class="acts"></div>`;
  if (mod._row) mod._row.appendChild(el);
  const files = el.querySelector(".files"), cats = el.querySelector(".cats"), acts = el.querySelector(".acts");
  const toggles = new Map();
  return {
    el,
    /* list: [{label, ok, note, miss, title}] → "label: note" (amber when missing / fallback) */
    files(list) {
      files.innerHTML = list.filter(Boolean).map(f => {
        const text = f.ok ? (f.note || "✓") : (f.note || "not fetched yet");
        return `<span class="${(!f.ok || f.miss) ? "miss" : ""}" title="${esc(f.title || text)}"><b>${esc(f.label)}:</b> ${esc(text)}</span>`;
      }).join("");
    },
    toggle(id, label, on, colour, onChange, hint) {
      const lab = document.createElement("label"); lab.title = hint || "";
      lab.innerHTML = `<input type="checkbox" ${on ? "checked" : ""}>${colour ? `<i style="background:${esc(colour)}"></i>` : ""}<span>${esc(label)}</span><small></small>`;
      lab.querySelector("input").addEventListener("change", e => onChange(e.target.checked));
      cats.appendChild(lab); toggles.set(id, lab); return lab;
    },
    setChecked(id, on) { const i = toggles.get(id)?.querySelector("input"); if (i) i.checked = !!on; },
    count(id, n) { const lab = toggles.get(id); if (lab) lab.querySelector("small").textContent = n == null ? "" : String(n); },
    separator() { const b = document.createElement("div"); b.style.cssText = "flex-basis:100%;height:0"; cats.appendChild(b); },
    action(label, fn, title) { const b = document.createElement("button"); b.textContent = label; b.title = title || ""; b.onclick = fn; acts.appendChild(b); return b; },
  };
}

/* ---------- official_manifest.json watcher (one 60 s poller shared by the P1 modules) ---------- */
const watchers = new Set(); let timer = null, lastBuilt = undefined, manifest = null, polling = null;
export function manifestWatch(fn, everyMs = 60000) {
  watchers.add(fn);
  if (!timer) timer = setInterval(() => manifestPoll(), everyMs);
  return () => { watchers.delete(fn); if (!watchers.size && timer) { clearInterval(timer); timer = null; } };
}
export async function manifestPoll() {
  if (polling) return polling;
  polling = (async () => {
    const T = window.TWIN; let m = null;
    try { m = await T.data.json("official_manifest.json", { fresh: true }); } catch { m = null; }
    const built = m?.built ?? null; const changed = built !== lastBuilt; lastBuilt = built; manifest = m;
    for (const fn of [...watchers]) { try { await fn({ manifest: m, changed }); } catch (e) { console.warn("[p1] manifest watcher", e); } }
  })();
  try { await polling; } finally { polling = null; }
}
export const manifestNow = () => manifest;
/* T.data.json with retry + backoff for transient network failures (the local python server resets sockets under load); 404s are not retried. */
export async function loadJSON(path, { fresh = false, tries = 3 } = {}) {
  const T = window.TWIN;
  for (let i = 0; ; i++) {
    try { return await T.data.json(path, { fresh: fresh || i > 0 }); }
    catch (e) { if (/^\d{3} /.test(String(e?.message || "")) || i >= tries - 1) throw e; await new Promise(r => setTimeout(r, 400 * (i + 1) + Math.random() * 300)); }
  }
}
/* Cheap existence probe for a data file (HEAD; 404 = absent). */
export async function dataExists(path) {
  try { const r = await fetch(window.TWIN.data.url(path), { method: "HEAD", cache: "no-store" }); return r.ok; } catch { return false; }
}
/* Status of a manifest dataset by slug, if the manifest lists it. */
export function datasetStatus(slug) { return manifest?.datasets?.[slug] || null; }

/* ---------- canvas glyphs ---------- */
const canvasCache = new Map();
const GLYPH_FONT = '-apple-system, "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", system-ui, sans-serif';
/* Map pin: coloured drop with a white halo and a glyph (emoji or 1–2 letters). */
export function pinCanvas(glyph, colour, size = 44) {
  const key = `pin|${glyph}|${colour}|${size}`; if (canvasCache.has(key)) return canvasCache.get(key);
  const cv = document.createElement("canvas"); const w = size, h = Math.round(size * 1.32); cv.width = w; cv.height = h;
  const ctx = cv.getContext("2d"); const r = w * 0.36, cx = w / 2, cy = r + 3;
  const drop = (rr, dy) => { ctx.beginPath(); ctx.arc(cx, cy, rr, Math.PI * 0.85, Math.PI * 2.15); ctx.lineTo(cx, h - 1 - dy); ctx.closePath(); };
  drop(r + 2.5, 0); ctx.fillStyle = "rgba(255,255,255,0.96)"; ctx.fill();
  drop(r, 3); ctx.fillStyle = colour; ctx.fill();
  ctx.fillStyle = "#fff"; ctx.font = `${Math.round(r * 1.25)}px ${GLYPH_FONT}`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  if (glyph && !/\p{Extended_Pictographic}/u.test(glyph)) { ctx.font = `700 ${Math.round(r * (glyph.length > 1 ? 0.95 : 1.25))}px system-ui, sans-serif`; }
  ctx.fillText(glyph || "•", cx, cy + 1);
  canvasCache.set(key, cv); return cv;
}
/* Tree glyph: canopy disc on a trunk, optional ring (heritage). */
export function treeCanvas(colour = "#2e7d32", ring = null, size = 30) {
  const key = `tree|${colour}|${ring}|${size}`; if (canvasCache.has(key)) return canvasCache.get(key);
  const cv = document.createElement("canvas"); cv.width = size; cv.height = Math.round(size * 1.25); const ctx = cv.getContext("2d");
  const cx = size / 2, r = size * 0.36, cy = r + 2;
  if (ring) { ctx.beginPath(); ctx.arc(cx, cy, r + 3, 0, Math.PI * 2); ctx.fillStyle = ring; ctx.fill(); }
  ctx.fillStyle = "#6d4c2a"; ctx.fillRect(cx - size * 0.07, cy, size * 0.14, cv.height - cy - 1);
  ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); ctx.fillStyle = colour; ctx.fill();
  ctx.strokeStyle = "rgba(255,255,255,0.9)"; ctx.lineWidth = 1.5; ctx.stroke();
  canvasCache.set(key, cv); return cv;
}
/* Soft canopy disc used as a world-sized sprite near the camera. */
export function canopyCanvas(colour = "#3f9a4a", size = 64) {
  const key = `canopy|${colour}|${size}`; if (canvasCache.has(key)) return canvasCache.get(key);
  const cv = document.createElement("canvas"); cv.width = cv.height = size; const ctx = cv.getContext("2d");
  const g = ctx.createRadialGradient(size / 2, size / 2, size * 0.1, size / 2, size / 2, size / 2);
  const c = C.Color.fromCssColorString(colour) || C.Color.GREEN; const rgb = `${Math.round(c.red * 255)},${Math.round(c.green * 255)},${Math.round(c.blue * 255)}`;
  g.addColorStop(0, `rgba(${rgb},0.95)`); g.addColorStop(0.7, `rgba(${rgb},0.75)`); g.addColorStop(1, `rgba(${rgb},0)`);
  ctx.fillStyle = g; ctx.fillRect(0, 0, size, size);
  canvasCache.set(key, cv); return cv;
}

/* ---------- colours, chips, label colours ---------- */
export function color(hex, alpha = 1, fallback = "#888888") {
  let c = null; try { c = C.Color.fromCssColorString(String(hex || "")); } catch {}
  if (!c) c = C.Color.fromCssColorString(fallback);
  return alpha === 1 ? c : c.withAlpha(alpha);
}
export const chips = list => `<span class="p1-chips">${list.map(c => `<span class="p1-chip" style="background:${esc(c.colour || "#888")}" title="${esc(c.title || "")}">${esc(c.text)}</span>`).join("")}</span>`;
export function labelColors(T) {
  const p = T.palette(); const light = p.light;
  return { fill: color(p.text, 1, light ? "#0f141b" : "#e7eef7"), outline: light ? C.Color.WHITE.withAlpha(0.92) : C.Color.BLACK.withAlpha(0.85), muted: color(p.muted, 1, "#8b98a9") };
}
export function recolour(collection, lc) {
  if (!collection) return;
  for (let i = 0; i < collection.length; i++) { const l = collection.get(i); if (l._p1keep) continue; l.fillColor = lc.fill; l.outlineColor = lc.outline; }
}

/* ---------- GeoJSON → clean rings / lines ---------- */
export function geomRings(geom) {
  if (!geom) return [];
  if (geom.type === "Polygon") return [{ outer: geom.coordinates[0], holes: geom.coordinates.slice(1) }];
  if (geom.type === "MultiPolygon") return geom.coordinates.map(p => ({ outer: p[0], holes: p.slice(1) }));
  if (geom.type === "GeometryCollection") return (geom.geometries || []).flatMap(geomRings);
  return [];
}
export function geomLines(geom) {
  if (!geom) return [];
  if (geom.type === "LineString") return [geom.coordinates];
  if (geom.type === "MultiLineString") return geom.coordinates;
  if (geom.type === "GeometryCollection") return (geom.geometries || []).flatMap(geomLines);
  return [];
}
export function cleanLine(coords) {
  const out = [];
  for (const p of coords || []) {
    if (!Array.isArray(p) || !Number.isFinite(+p[0]) || !Number.isFinite(+p[1])) continue;
    const q = out[out.length - 1]; if (q && Math.abs(q[0] - p[0]) < 1e-7 && Math.abs(q[1] - p[1]) < 1e-7) continue;
    out.push([+p[0], +p[1]]);
  }
  return out.length >= 2 ? out : null;
}
export function cleanRing(ring) {
  const out = cleanLine(ring) || [];
  if (out.length && (out[0][0] !== out[out.length - 1][0] || out[0][1] !== out[out.length - 1][1])) out.push(out[0]);
  return out.length >= 4 ? out : null;
}
export function degArr(coords, h) { const a = []; for (const p of coords) { a.push(p[0], p[1]); if (h !== undefined) a.push(h); } return a; }
export function positions(coords, h) { return h === undefined ? C.Cartesian3.fromDegreesArray(degArr(coords)) : C.Cartesian3.fromDegreesArrayHeights(degArr(coords, h)); }
export function hierarchy(rings) {
  const outer = positions(rings.outer);
  const holes = (rings.holes || []).map(r => cleanRing(r)).filter(Boolean).map(r => new C.PolygonHierarchy(positions(r)));
  return new C.PolygonHierarchy(outer, holes);
}
export function lineLengthM(coords) { let L = 0; for (let i = 1; i < coords.length; i++) L += distM(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1]); return L; }
/* Planar area at Singapore's latitude (m²); good to <0.1 % at this scale. */
export function ringAreaM2(ring) {
  const kx = 111320 * Math.cos(1.3 * Math.PI / 180), ky = 110574; let a = 0;
  for (let i = 0, n = ring.length - 1; i < n; i++) { const x0 = ring[i][0] * kx, y0 = ring[i][1] * ky, x1 = ring[i + 1][0] * kx, y1 = ring[i + 1][1] * ky; a += x0 * y1 - x1 * y0; }
  return Math.abs(a) / 2;
}
export function polyAreaHa(rings) { let a = 0; for (const r of rings) { const o = cleanRing(r.outer); if (!o) continue; a += ringAreaM2(o); for (const h of r.holes || []) { const hh = cleanRing(h); if (hh) a -= ringAreaM2(hh); } } return a / 10000; }

/* ---------- Cesium geometry instances / primitives ---------- */
let GROUND_LINES = false, GROUND_FILLS = false;
export function initGround(scene) {
  try { GROUND_LINES = C.GroundPolylinePrimitive.isSupported(scene); } catch { GROUND_LINES = false; }
  try { GROUND_FILLS = C.GroundPrimitive.isSupported(scene); } catch { GROUND_FILLS = false; }
  return { lines: GROUND_LINES, fills: GROUND_FILLS };
}
export const groundSupport = () => ({ lines: GROUND_LINES, fills: GROUND_FILLS });
/* A polyline instance: ground-clamped when `ground` (and supported) and no height given; else a straight polyline at `height`. */
export function lineInstance(coords, { width = 4, height = null, color: col, id, ground = false, material = false } = {}) {
  const attributes = material ? undefined : { color: C.ColorGeometryInstanceAttribute.fromColor(col || C.Color.GRAY) };
  if (ground && height == null && GROUND_LINES) return new C.GeometryInstance({ geometry: new C.GroundPolylineGeometry({ positions: positions(coords), width }), attributes, id });
  const vertexFormat = material ? C.PolylineMaterialAppearance.VERTEX_FORMAT : C.PolylineColorAppearance.VERTEX_FORMAT;
  return new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions: positions(coords, height ?? 0.6), width, vertexFormat, arcType: C.ArcType.NONE }), attributes, id });
}
export function linePrimitive(instances, { ground = false, dash = null } = {}) {
  if (!instances?.length) return null;
  const appearance = dash
    ? new C.PolylineMaterialAppearance({ material: C.Material.fromType("PolylineDash", { color: dash.color, gapColor: C.Color.TRANSPARENT, dashLength: dash.length || 16 }) })
    : new C.PolylineColorAppearance({ translucent: true });
  if (ground && GROUND_LINES) return new C.GroundPolylinePrimitive({ geometryInstances: instances, appearance, asynchronous: true, allowPicking: true });
  return new C.Primitive({ geometryInstances: instances, appearance, asynchronous: true, allowPicking: true, releaseGeometryInstances: true });
}
/* Polygon instance: `ground` → classification fill (or a 0.4 m slab when unsupported); else height/extrudedHeight in metres. */
export function polygonInstance(rings, { height, extrudedHeight, color: col, id, ground = false } = {}) {
  const ph = hierarchy(rings);
  const geometry = (ground && GROUND_FILLS)
    ? new C.PolygonGeometry({ polygonHierarchy: ph })
    : new C.PolygonGeometry({ polygonHierarchy: ph, height: ground ? 0.4 : height, extrudedHeight: ground ? undefined : extrudedHeight, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT });
  return new C.GeometryInstance({ geometry, attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col || C.Color.GRAY) }, id });
}
export function fillPrimitive(instances, { ground = false, translucent = true, closed = false } = {}) {
  if (!instances?.length) return null;
  if (ground && GROUND_FILLS) return new C.GroundPrimitive({ geometryInstances: instances, appearance: new C.PerInstanceColorAppearance({ flat: true, translucent }), asynchronous: true, allowPicking: true });
  return new C.Primitive({ geometryInstances: instances, appearance: new C.PerInstanceColorAppearance({ translucent, closed }), asynchronous: true, allowPicking: true, releaseGeometryInstances: true });
}
/* Tube (hexagonal cross-section) along coords at a constant height — MRT tunnels. */
export function tubeInstance(coords, height, radius, col, id) {
  const shape = []; for (let i = 0; i < 6; i++) { const a = i / 6 * Math.PI * 2; shape.push(new C.Cartesian2(radius * Math.cos(a), radius * Math.sin(a))); }
  return new C.GeometryInstance({ geometry: new C.PolylineVolumeGeometry({ polylinePositions: positions(coords, height), shapePositions: shape, cornerType: C.CornerType.BEVELED, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
    attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col || C.Color.GRAY) }, id });
}
/* Add/remove helpers that remember which collection holds a primitive. */
export function addPrim(store, key, prim, collection) { if (!prim) return null; prim._p1coll = collection; collection.add(prim); store[key] = prim; return prim; }
export function removePrim(store, key) { const p = store[key]; if (!p) return; try { p._p1coll.remove(p); } catch {} delete store[key]; }
export function clearPrims(store) { for (const k of Object.keys(store)) removePrim(store, k); }
