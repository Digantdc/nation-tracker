/* Singapore twin — Airports & ports (lane U1, group Transport). OSM aeroway features (aero/aero.json) and port/seamark
   features (ports/ports.json) from lane E1, plus the OSM coastline. Runways are ground corridors with centreline, threshold
   bars and designator labels; cranes are schematic box+boom models (badged APPROX: size and heading are not surveyed).
   Nothing here is live: airport cards point at the Flights layer.
   Drawing tiers (perf pass 2026-12-24). The data, cards, search and stats cover every feature whatever is drawn right now:
   · district tier (camera 2.5–12 km; also at street): runways, aprons, helipads, towers, port basins / shipyards / docks,
     anchorage outlines, ferry routes, lighthouses, airport / port icons and labels — nine static batched objects: ONE
     GroundPrimitive for every ground fill, ONE Primitive for the ferry-route dashes, ONE GroundPolylinePrimitive for the
     coastline in a single colour (was 378 polylines; vertices simplified to 2 m), one for runway marks + anchorage outlines,
     one solid Primitive for towers + lighthouses, one icon, point and label collection each — O(1) CPU per frame each.
   · street tier (camera < 2.5 km): taxiway centrelines, piers / quays / breakwaters, cranes, anchorage hatch, gate, pier and
     berth labels are built in onCamera for the features inside the view box only (cam.bbox ∩ centre ± 0.06°, plus one 0.02°
     grid cell of margin on every side) and released when the camera leaves the band or the layer is hidden. A rebuild happens
     only when the cells the view needs leave the padded range already built — orbiting, tilting and small pans inside the
     margin rebuild nothing. Lines go into Primitives (one draw command per set and no per-polyline CPU work per frame — a
     PolylineCollection walks every polyline every frame); new sets are staged hidden and swapped in by tick() once their
     async geometry is ready, so a rebuild never blanks the view; stats() reports a set as drawn only once it is live.
   · island band: main.js (cfg.lod.gate = district) calls setVisible(false) and skips onCamera; handled here too as a fallback.
   Ferry-route chords longer than 2 km are split so the straight PolylineGeometry stays above the sea (a 20 km chord sags ~8 m).
   The Coastline card reads the extract from manifest.json and its island coverage from the coastline data — no hard-coded notes. */
import cfg from "./config.js?v=4";
import { esc, fmtNum, title, distM, bearing, offsetM, ringsOf, ringCentroid, bboxOf, rad } from "./util.js?v=4";
import { icon } from "./sign_canvas.js?v=4";

const C = window.Cesium;
let T, scene, labelsOn = true, shown = false, band = null, lastCam = null, streetKey = null, osmMan = null;   // streetKey = padded cell range [x0,y0,x1,y1] the street tier is built for (null = none); osmMan = manifest.json
const FONT = `600 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`;
const GRID = cfg.grid || { lon0: 103.55, lat0: 1.10, cell: 0.02 };
const STREET_H = cfg.lod?.streetH ?? 2500, ISLAND_H = cfg.lod?.islandH ?? 12000;
const CAP = 0.06;                     // street box = cam.bbox ∩ (centre ± CAP degrees): a tilted view's rectangle runs to the horizon
const gh = (lon, lat) => T.terrain ? T.terrain.heightAt(lon, lat) : 0;
const pos = (lon, lat, h) => C.Cartesian3.fromDegrees(lon, lat, h);
const col = (hex, a = 1) => C.Color.fromCssColorString(hex).withAlpha(a);
const polysOf = g => g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : [];
const linesOf = g => g.type === "LineString" ? [g.coordinates] : g.type === "MultiLineString" ? g.coordinates : [];
const centroidOf = f => { if (f.geometry.type === "Point") return f.geometry.coordinates; const rings = ringsOf(f.geometry); const outer = rings.slice().sort((a, b) => b.length - a.length)[0]; return outer ? ringCentroid(outer) : (linesOf(f.geometry)[0] || [])[0] || null; };
/* one Color per style, made once — never a Color per item */
const K = { runway: col("#3a3d42", 0.96), mark: col("#f1f5f9"), taxi: col("#64748b", 0.9), apron: col("#4b5563", 0.6), helipad: col("#9ca3af", 0.7),
  port: col("#475569", 0.45), shipyard: col("#57534e", 0.45), dock: col("#1e40af", 0.4), pier: col("#6b7280", 0.7), breakwater: col("#44403c", 0.7), pierLine: col("#9ca3af"),
  crane: col("#4f86c6"), steel: col("#94a3b8"), hatch: col("#1d4ed8", 0.8), anchorage: col("#1d4ed8"), coast: col("#94a3b8", 0.9), ferry: col("#22d3ee"),
  tower: col("#cbd5e1"), towerTop: col("#94a3b8"), light: col("#f8fafc"), lightTop: col("#ef4444"), lamp: col("#fde047"), lampRim: col("#f59e0b"), berth: col("#0ea5e9"), taxiFill: col("#64748b", 0.5) };

const A = { fc: null, airports: [], feats: new Map(), runways: [] };
const Pt = { fc: null, feats: new Map(), coast: null };
const IX = { lines: [], polys: [], cranes: [], anch: [], labels: [], berths: [] };   // street-tier index (bb = [w,s,e,n] degrees, or lon/lat)
const S = { ground: null, centre: null, glines: null, coast: null, ferry: null, solid: null, icons: null, pts: null, labels: null };   // district tier, static
const D = { lines: null, ground: null, cranes: null, hatch: null, labels: null, pts: null };   // street tier, rebuilt per view box
let pend = null;                      // staged street-tier primitives waiting for their async geometry: { items: [[slot, prim]], t0 }
const st = { airports: 0, runways: 0, aprons: 0, taxiways: 0, gates: 0, ports: 0, piers: 0, cranes: 0, hatchSegments: 0, berths: 0, terminals: 0, helipads: 0, towersDrawn: 0, shipyards: 0, breakwaters: 0, anchorages: 0, ferryRoutes: 0, ferryTerminals: 0, lighthouses: 0, coastlineLines: 0, coastVertices: 0 };
const zeroDrawn = () => ({ taxiways: 0, piers: 0, cranes: 0, hatch: 0, gates: 0, berths: 0, labels: 0 });
let drawn = zeroDrawn();
const views = {};
const cov = { tekong: false, south: false };   // coastline coverage read off the data itself (Coastline card): any vertex inside the Pulau Tekong / southern-islands boxes

/* ---------- geometry factories (nothing here touches the scene) ---------- */
function fillInstances(f, color, id) {
  const out = [];
  for (const poly of polysOf(f.geometry)) { if (!poly[0] || poly[0].length < 4) continue;
    try { out.push(new C.GeometryInstance({ geometry: new C.PolygonGeometry({ polygonHierarchy: new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(poly[0].flat()), poly.slice(1).filter(h => h.length >= 4).map(h => new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(h.flat())))), vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id })); } catch {} }
  return out;
}
const groundPrim = inst => inst.length ? new C.GroundPrimitive({ geometryInstances: inst, asynchronous: true, allowPicking: true, classificationType: C.ClassificationType.TERRAIN }) : null;
const solidPrim = inst => inst.length ? new C.Primitive({ geometryInstances: inst, appearance: new C.PerInstanceColorAppearance({ closed: true, translucent: false }), asynchronous: true, allowPicking: true }) : null;
const groundLines = (inst, dash) => inst.length ? new C.GroundPolylinePrimitive({ geometryInstances: inst, appearance: dash ? new C.PolylineMaterialAppearance({ material: C.Material.fromType("PolylineDash", { color: col("#f8fafc"), dashLength: 24 }) }) : new C.PolylineColorAppearance(), asynchronous: true, allowPicking: true }) : null;
const gline = (flat, width, color, id) => new C.GeometryInstance({ geometry: new C.GroundPolylineGeometry({ positions: C.Cartesian3.fromDegreesArray(flat), width }), attributes: color ? { color: C.ColorGeometryInstanceAttribute.fromColor(color) } : undefined, id });
/* free-standing polylines (taxiways, piers, ferry routes) as PolylineGeometry instances: one Primitive per set = one draw command
   however many lines, and no per-polyline work per frame. color = per-instance colour; null = the primitive's material */
const pline = (positions, width, color, id) => new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions, width, arcType: C.ArcType.NONE, vertexFormat: color ? C.PolylineColorAppearance.VERTEX_FORMAT : C.PolylineMaterialAppearance.VERTEX_FORMAT }), attributes: color ? { color: C.ColorGeometryInstanceAttribute.fromColor(color) } : undefined, id });
const linePrim = (inst, material) => inst.length ? new C.Primitive({ geometryInstances: inst, appearance: material ? new C.PolylineMaterialAppearance({ material }) : new C.PolylineColorAppearance(), asynchronous: true, allowPicking: true }) : null;
function addLabel(lc, lon, lat, h, text, id, far = 6000, size = 12, offY = -14, p = T.palette()) {
  return lc.add({ position: pos(lon, lat, h), text, font: FONT.replace("12px", `${size}px`), fillColor: col(p.text), outlineColor: col(p.light ? "#ffffff" : "#0a0c10", 0.9), outlineWidth: 4, style: C.LabelStyle.FILL_AND_OUTLINE,
    pixelOffset: new C.Cartesian2(0, offY), disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new C.DistanceDisplayCondition(0, far), scaleByDistance: new C.NearFarScalar(1000, 1, far, 0.6), id });
}
function recolour() { const p = T.palette(); for (const lc of [S.labels, D.labels]) if (lc) for (let i = 0; i < lc.length; i++) { const l = lc.get(i); l.fillColor = col(p.text); l.outlineColor = col(p.light ? "#ffffff" : "#0a0c10", 0.9); } }
function addIcon(bc, lon, lat, h, glyph, colour, id, far = 12000, shape) {
  const sp = icon(glyph, colour, { shape });
  return bc.add({ position: pos(lon, lat, h), image: sp.canvas, imageId: `icon:${glyph}:${colour}:${shape || "disc"}`, width: 22, height: 22, disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new C.DistanceDisplayCondition(0, far), scaleByDistance: new C.NearFarScalar(500, 1, far, 0.55), id });
}
/* local box: dims [x,y,z] metres, centre offset [dx,dy,dz] in a frame rotated so +x points along `bearingDeg` */
function box(lon, lat, h, dims, bearingDeg, offset, color, id) {
  const enu = C.Transforms.eastNorthUpToFixedFrame(pos(lon, lat, h)); const rot = C.Matrix3.fromRotationZ(rad(90 - bearingDeg));
  const local = C.Matrix4.fromRotationTranslation(rot, new C.Cartesian3(0, 0, 0)); C.Matrix4.multiplyByTranslation(local, new C.Cartesian3(...offset), local);
  return new C.GeometryInstance({ geometry: C.BoxGeometry.fromDimensions({ dimensions: new C.Cartesian3(...dims), vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), modelMatrix: C.Matrix4.multiply(enu, local, new C.Matrix4()), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id });
}
function cylinder(lon, lat, h, len, rTop, rBot, color, id) {
  return new C.GeometryInstance({ geometry: new C.CylinderGeometry({ length: len, topRadius: rTop, bottomRadius: rBot, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), modelMatrix: C.Transforms.eastNorthUpToFixedFrame(pos(lon, lat, h + len / 2)), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id });
}
const angDiff = (a, b) => { const d = Math.abs(((a - b) % 360 + 540) % 360 - 180); return d; };
const wikiRows = p => [["Wikipedia", p.wikipedia ? `<a href="https://en.wikipedia.org/wiki/${esc(encodeURIComponent(String(p.wikipedia).replace(/^en:/, "")))}" target="_blank" rel="noopener">${esc(String(p.wikipedia).replace(/^en:/, ""))}</a>` : null, { html: true }], ["Wikidata", p.wikidata ? `<a href="https://www.wikidata.org/wiki/${esc(p.wikidata)}" target="_blank" rel="noopener">${esc(p.wikidata)}</a>` : null, { html: true }]];
/* horizontal hatch lines through a lon/lat ring every spacingM metres (scanline clip) → [x0, lat, x1, lat] quads */
function hatchSegs(ring, spacingM) {
  const bb = bboxOf(ring), s = bb[1], n = bb[3], dLat = spacingM / 111320, out = [];
  for (let lat = s + dLat / 2; lat < n; lat += dLat) {
    const xs = [];
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [x0, y0] = ring[j], [x1, y1] = ring[i]; if ((y0 > lat) !== (y1 > lat)) xs.push(x0 + (lat - y0) * (x1 - x0) / (y1 - y0)); }
    xs.sort((a, b) => a - b);
    for (let k = 0; k + 1 < xs.length; k += 2) if (xs[k + 1] - xs[k] > 2e-5) out.push([xs[k], lat, xs[k + 1], lat]);
  }
  return out;
}
function seaBearing(lon, lat, coast) {
  /* bearing from a crane to the nearest coastline vertex (boom points over the water) */
  let bd = Infinity, best = null;
  for (const v of coast) { const dx = (v[0] - lon) * 111320 * 0.9998, dy = (v[1] - lat) * 110574; const d = dx * dx + dy * dy; if (d < bd) { bd = d; best = v; } }
  return best && bd < 1500 * 1500 ? bearing(lon, lat, best[0], best[1]) : 180;
}
/* Douglas–Peucker on [lon,lat] points (tolerance in degrees): the coast keeps its shape at street level with far fewer
   ground-polyline segments (each one is a shadow volume on the GPU) */
function simplify(line, tol) {
  const n = line.length; if (n <= 2) return line;
  const keep = new Uint8Array(n); keep[0] = keep[n - 1] = 1; const stack = [[0, n - 1]], t2 = tol * tol;
  while (stack.length) {
    const [a, b] = stack.pop(); if (b - a < 2) continue;
    const ax = line[a][0], ay = line[a][1], dx = line[b][0] - ax, dy = line[b][1] - ay, L = dx * dx + dy * dy;
    let best = -1, bd = t2;
    for (let i = a + 1; i < b; i++) {
      const px = line[i][0] - ax, py = line[i][1] - ay; let d;
      if (L === 0) d = px * px + py * py; else { const t = Math.max(0, Math.min(1, (px * dx + py * dy) / L)), ex = px - t * dx, ey = py - t * dy; d = ex * ex + ey * ey; }
      if (d > bd) { bd = d; best = i; }
    }
    if (best >= 0) { keep[best] = 1; stack.push([a, best], [best, b]); }
  }
  const out = []; for (let i = 0; i < n; i++) if (keep[i]) out.push(line[i]); return out;
}
/* split chords longer than stepM metres (linear in lon/lat): a straight PolylineGeometry chord (ArcType.NONE) sags below the
   ellipsoid at its middle — 20 km ≈ 8 m, the 22.9 km Harbour Bay–Tanjung Balai leg ≈ 10 m — and vanishes under the sea with
   depth testing on; 2 km steps keep the sag under 10 cm (+281 vertices over the 40 ferry routes, still one draw command) */
function densify(line, stepM) {
  const out = [line[0]];
  for (let i = 1; i < line.length; i++) {
    const a = line[i - 1], b = line[i], n = Math.ceil(distM(a[0], a[1], b[0], b[1]) / stepM);
    for (let k = 1; k < n; k++) out.push([a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n]);
    out.push(b);
  }
  return out;
}

/* ---------- district tier: static, batched; also indexes the street-tier features ---------- */
function buildStatic(names) {
  const p = T.palette();
  S.labels = new C.LabelCollection({ scene }); S.icons = new C.BillboardCollection({ scene }); S.pts = new C.PointPrimitiveCollection();
  const ground = [], centre = [], glines = [], solid = [], ferry = [];
  const towerNames = (names || []).filter(r => /control tower/i.test(r[0]));
  A.airports = (A.fc.airports || []).map(a => ({ ...a, runways: [] }));
  for (const f of A.fc.features) {
    const pr = f.properties, kind = pr.kind; A.feats.set(pr.id, f);
    const id = { module: "aero_ports", kind: "aero", key: pr.id, tip: kind === "runway" ? `Runway ${pr.ref || ""}`.trim() : kind === "taxiway" ? `Taxiway ${pr.ref || ""}`.trim() : pr.name || (pr.ref ? `${title(kind)} ${pr.ref}` : title(kind.replace(/_/g, " "))) };
    if (kind === "runway") {
      const line = linesOf(f.geometry)[0]; if (!line || line.length < 2) continue;
      const w = Math.max(18, +pr.width || 45), a = line[0], b = line[line.length - 1], brg = bearing(a[0], a[1], b[0], b[1]), lenM = line.slice(1).reduce((s, c, i) => s + distM(line[i][0], line[i][1], c[0], c[1]), 0);
      ground.push(new C.GeometryInstance({ geometry: new C.CorridorGeometry({ positions: C.Cartesian3.fromDegreesArray(line.flat()), width: w, cornerType: C.CornerType.MITERED, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(K.runway) }, id }));
      centre.push(gline(line.flat(), 2, null, id));
      /* threshold bar + piano keys at each end; designator from ref "02L/20R": the end an aircraft departs from on heading 02x */
      const des = String(pr.ref || "").split("/").map(s => s.trim()).filter(Boolean); let labA = des[0] || null, labB = des[1] || null;
      if (des.length === 2) { const hA = parseInt(des[0], 10) * 10; if (Number.isFinite(hA) && angDiff(brg, hA) > 90) [labA, labB] = [labB, labA]; }
      for (const [end, other, lab] of [[a, b, labA], [b, a, labB]]) {
        const out = bearing(other[0], other[1], end[0], end[1]);     // pointing outward past this threshold
        const inA = offsetM(end[0], end[1], out, -12), l = offsetM(inA[0], inA[1], out + 90, w / 2 - 2), r = offsetM(inA[0], inA[1], out - 90, w / 2 - 2);
        glines.push(gline([l[0], l[1], r[0], r[1]], 5, K.mark, id));
        const keys = w >= 45 ? 6 : 4;
        for (let k = 0; k < keys; k++) { const off = (k - (keys - 1) / 2) * (w / (keys + 1)); const s0 = offsetM(inA[0], inA[1], out, -20), s = offsetM(s0[0], s0[1], out + 90, off), e = offsetM(s[0], s[1], out, -32); glines.push(gline([s[0], s[1], e[0], e[1]], 4, K.mark, id)); }
        if (lab) { const lp = offsetM(end[0], end[1], out, 70); addLabel(S.labels, lp[0], lp[1], gh(lp[0], lp[1]) + 1, lab, id, 9000, 15, 0, p); }
      }
      const rw = { f, ref: pr.ref, lengthM: pr.length ? +pr.length : Math.round(lenM), width: pr.width ? +pr.width : null, surface: pr.surface, a, b, labA, labB, brg, mid: line[Math.floor(line.length / 2)] };
      A.runways.push(rw); st.runways++;
      if (labA === "02L") views.changi_02l = { lon: a[0], lat: a[1], heading: brg }; else if (labB === "02L") views.changi_02l = { lon: b[0], lat: b[1], heading: (brg + 180) % 360 };
    } else if (kind === "taxiway" || kind === "taxilane" || kind === "stopway") {       // street tier, inside the view box; cls = kind so taxiways_drawn counts taxiways only
      if (f.geometry.type === "Polygon" || f.geometry.type === "MultiPolygon") { const rings = ringsOf(f.geometry); if (rings.length) IX.polys.push({ cls: kind, f, bb: bboxOf(rings.flat()), color: K.taxiFill, id }); }   // 2 area taxiways
      else { const lines = linesOf(f.geometry).filter(l => l.length >= 2); if (lines.length) IX.lines.push({ cls: kind, lines, bb: bboxOf(lines.flat()), width: kind === "taxiway" ? 3 : 1.6, lift: 0.3, color: K.taxi, id }); }
      if (kind === "taxiway") st.taxiways++;
    } else if (kind === "apron") { ground.push(...fillInstances(f, K.apron, id)); st.aprons++; if (pr.name && !/^[A-Z]\d{1,2}$/.test(pr.name)) { const c = centroidOf(f); addLabel(S.labels, c[0], c[1], gh(c[0], c[1]) + 1, pr.name, id, 3000, 11, -14, p); } }
    else if (kind === "helipad") { if (f.geometry.type !== "Point") ground.push(...fillInstances(f, K.helipad, id)); const c = centroidOf(f); addLabel(S.labels, c[0], c[1], gh(c[0], c[1]) + 1, "H", id, 2500, 13, 0, p); st.helipads++; }
    else if (kind === "terminal") { const c = centroidOf(f); addLabel(S.labels, c[0], c[1], gh(c[0], c[1]) + 30, pr.name || "Terminal", id, 15000, 13, -14, p); st.terminals++; }
    else if (kind === "gate") { st.gates++; if (pr.ref) { const c = f.geometry.coordinates; IX.labels.push({ cls: "gate", lon: c[0], lat: c[1], lift: 8, text: pr.ref, id, far: 900, size: 10, offY: 0 }); } }
    else if (kind === "tower") {
      const c = centroidOf(f); const hasBld = towerNames.some(r => distM(r[1], r[2], c[0], c[1]) < 80);
      if (!hasBld) { solid.push(cylinder(c[0], c[1], gh(c[0], c[1]), 60, 4, 5, K.tower, id), cylinder(c[0], c[1], gh(c[0], c[1]) + 60, 8, 9, 9, K.towerTop, id)); st.towersDrawn++; }
      addLabel(S.labels, c[0], c[1], gh(c[0], c[1]) + 70, pr.name || "Control tower", id, 20000, 12, -14, p);
    } else if (kind === "aerodrome" && f.geometry.type !== "Point") { /* boundary */ }
  }
  for (const rw of A.runways) { let best = null, bd = Infinity; for (const ap of A.airports) { const d = distM(ap.lon, ap.lat, rw.mid[0], rw.mid[1]); if (d < bd) { bd = d; best = ap; } } if (best && bd < 6000) { best.runways.push(rw); rw.airport = best; } }
  for (const ap of A.airports) { const id = { module: "aero_ports", kind: "airport", key: ap.id, tip: `${ap.name}${ap.icao ? " · " + ap.icao : ""}` }; addIcon(S.icons, ap.lon, ap.lat, gh(ap.lon, ap.lat) + 4, "✈", ap.role === "military" ? "#64748b" : "#0ea5e9", id, 80000); addLabel(S.labels, ap.lon, ap.lat, gh(ap.lon, ap.lat) + 4, `${ap.name}${ap.icao ? ` · ${ap.icao}` : ""}`, id, 80000, 13, -20, p); st.airports++; }

  /* ports */
  const coastV = []; if (Pt.coast) for (const f of Pt.coast.features) for (const line of linesOf(f.geometry)) for (let i = 0; i < line.length; i += 3) { const v = line[i]; coastV.push(v);
    if (v[0] >= 104.0 && v[0] <= 104.1 && v[1] >= 1.37 && v[1] <= 1.43) cov.tekong = true; else if (v[0] >= 103.7 && v[0] <= 103.85 && v[1] >= 1.17 && v[1] <= 1.23) cov.south = true; }
  for (const f of Pt.fc.features) {
    const pr = f.properties, kind = pr.kind; Pt.feats.set(pr.id, f);
    const name = pr.name || pr.seamark_name || null;
    const id = { module: "aero_ports", kind: "port", key: pr.id, tip: name ? `${name} · ${title(kind.replace(/_/g, " "))}` : title(kind.replace(/_/g, " ")) };
    const isPoly = f.geometry.type === "Polygon" || f.geometry.type === "MultiPolygon";
    if (kind === "port" || kind === "shipyard" || kind === "dock") { ground.push(...fillInstances(f, kind === "port" ? K.port : kind === "shipyard" ? K.shipyard : K.dock, id)); if (kind === "port") st.ports++; else if (kind === "shipyard") st.shipyards++; if (name) { const c = centroidOf(f); addLabel(S.labels, c[0], c[1], gh(c[0], c[1]) + 2, name, id, 60000, 13, -14, p); } }
    else if (kind === "pier" || kind === "breakwater" || kind === "quay" || kind === "berth" && isPoly) {   // street tier, inside the view box
      if (isPoly) IX.polys.push({ cls: kind, f, bb: bboxOf(ringsOf(f.geometry).flat()), color: kind === "breakwater" ? K.breakwater : K.pier, id });
      else { const lines = linesOf(f.geometry).filter(l => l.length >= 2); if (lines.length) IX.lines.push({ cls: kind, lines, bb: bboxOf(lines.flat()), width: 2.5, lift: 1, color: K.pierLine, id }); }
      if (kind === "pier") st.piers++; else if (kind === "breakwater") st.breakwaters++;
      if (name && kind !== "breakwater") { const c = centroidOf(f); if (c) IX.labels.push({ cls: "pier", lon: c[0], lat: c[1], lift: 2, text: name, id, far: 3500, size: 11, offY: -14 }); }
    } else if (kind === "berth") { const c = f.geometry.coordinates; IX.berths.push({ lon: c[0], lat: c[1], id }); if (name) IX.labels.push({ cls: "berth", lon: c[0], lat: c[1], lift: 1, text: name, id, far: 2500, size: 10, offY: -14 }); st.berths++; }
    else if (kind === "crane") {
      const c = centroidOf(f); if (!c) continue; const brg = seaBearing(c[0], c[1], coastV), gantry = !/portal/.test(pr.crane_type || "") && isPoly;
      IX.cranes.push({ lon: c[0], lat: c[1], brg, gantry, id }); st.cranes++;
      if (!views.tuas_gantry || distM(c[0], c[1], 103.6263, 1.2446) < distM(views.tuas_gantry.lon, views.tuas_gantry.lat, 103.6263, 1.2446)) views.tuas_gantry = { lon: c[0], lat: c[1], heading: brg };
    } else if (kind === "anchorage") {
      const rings = ringsOf(f.geometry); if (!rings.length) continue; const ring = rings[0], segs = hatchSegs(ring, 160);
      IX.anch.push({ segs, bb: bboxOf(ring), id }); st.hatchSegments += segs.length;                 // hatch: street tier
      glines.push(gline(ring.flat(), 2, K.anchorage, id));                                             // outline: district tier
      const c = ringCentroid(ring); if (name) addLabel(S.labels, c[0], c[1], 1, name, id, 40000, 12, -14, p); st.anchorages++;
    } else if (kind === "ferry_route") { for (const line of linesOf(f.geometry)) { if (line.length < 2) continue; ferry.push(pline(densify(line, 2000).map(c => pos(c[0], c[1], 1.5)), 2, null, id)); } st.ferryRoutes++; if (name) { const l = linesOf(f.geometry)[0]; const m = l[Math.floor(l.length / 2)]; addLabel(S.labels, m[0], m[1], 2, name.length > 44 ? name.slice(0, 42) + "…" : name, id, 25000, 10.5, -14, p); } }
    else if (kind === "ferry_terminal" || kind === "marina") { const c = centroidOf(f); if (!c) continue; addIcon(S.icons, c[0], c[1], gh(c[0], c[1]) + 4, kind === "marina" ? "M" : "FT", kind === "marina" ? "#8b5cf6" : "#0284c7", id, 30000); if (name) addLabel(S.labels, c[0], c[1], gh(c[0], c[1]) + 4, name, id, 15000, 11, -14, p); if (kind === "ferry_terminal") st.ferryTerminals++; }
    else if (kind === "lighthouse") { const c = centroidOf(f); if (!c) continue; const g = gh(c[0], c[1]), h = Math.min(30, +pr.seamark_light_1_height || +pr.height || 14); solid.push(cylinder(c[0], c[1], g, h, 1.8, 2.6, K.light, id), cylinder(c[0], c[1], g + h, 2.2, 1.6, 1.6, K.lightTop, id)); S.pts.add({ position: pos(c[0], c[1], g + h + 2), color: K.lamp, pixelSize: 9, outlineColor: K.lampRim, outlineWidth: 2, disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new C.DistanceDisplayCondition(0, 50000), id }); if (name) addLabel(S.labels, c[0], c[1], g + h + 2, name, id, 50000, 11, -14, p); st.lighthouses++; }
  }
  /* coastline: ONE GroundPolylinePrimitive in one colour (was 378 separate polylines = 378 draw commands) */
  if (Pt.coast) {
    const inst = [];
    for (const f of Pt.coast.features) for (const raw of linesOf(f.geometry)) { if (raw.length < 2) continue; const line = simplify(raw, 1.8e-5); st.coastVertices += line.length; inst.push(gline(line.flat(), 1.5, K.coast, { module: "aero_ports", kind: "coast", key: f.properties.id, tip: "Coastline (OSM)" })); st.coastlineLines++; }
    S.coast = groundLines(inst, false);
  }
  S.ground = groundPrim(ground); S.centre = groundLines(centre, true); S.glines = groundLines(glines, false); S.solid = solidPrim(solid);
  S.ferry = linePrim(ferry, C.Material.fromType("PolylineDash", { color: K.ferry, dashLength: 16 }));
  for (const k in S) if (S[k]) { S[k].show = false; scene.primitives.add(S[k]); }
}

/* ---------- street tier: the features inside the view box, rebuilt only when the cells the view needs leave the built range ---------- */
/* grid cells (unpadded) the clipped view rectangle touches. The tier is built one cell wider on every side (streetKey) and rebuilt
   only when this range is no longer inside it, so orbiting / tilting in place — the far edge of cam.bbox swinging across cell
   boundaries on most 4 Hz camera events — and small pans cost nothing (an exact key match rebuilt on 11 of 16 heading steps). */
function streetCells(cam) {
  const c = cam.centre || cam, cell = GRID.cell;
  let [w, s, e, n] = cam.bbox || [c.lon - 0.03, c.lat - 0.03, c.lon + 0.03, c.lat + 0.03];
  w = Math.max(w, c.lon - CAP); e = Math.min(e, c.lon + CAP); s = Math.max(s, c.lat - CAP); n = Math.min(n, c.lat + CAP);
  if (!(e > w && n > s)) { w = c.lon - 0.01; e = c.lon + 0.01; s = c.lat - 0.01; n = c.lat + 0.01; }   // centre outside the view rectangle (sky-filled view): footprint
  return [Math.floor((w - GRID.lon0) / cell), Math.floor((s - GRID.lat0) / cell), Math.floor((e - GRID.lon0) / cell), Math.floor((n - GRID.lat0) / cell)];
}
const cellsInside = (u, b) => !!b && u[0] >= b[0] && u[1] >= b[1] && u[2] <= b[2] && u[3] <= b[3];
const cellBox = r => [GRID.lon0 + r[0] * GRID.cell, GRID.lat0 + r[1] * GRID.cell, GRID.lon0 + (r[2] + 1) * GRID.cell, GRID.lat0 + (r[3] + 1) * GRID.cell];
function craneBoxes(c, out) {
  const g = gh(c.lon, c.lat), L = c.gantry ? 70 : 52;
  out.push(box(c.lon, c.lat, g, [9, 9, 34], c.brg, [0, 0, 17], K.crane, c.id),           // pedestal / portal legs
    box(c.lon, c.lat, g, [3, 3, 16], c.brg, [0, 0, 42], K.steel, c.id),                 // A-frame
    box(c.lon, c.lat, g, [L, 3, 3], c.brg, [L / 2 - 6, 0, 40], K.crane, c.id),           // boom over the water
    box(c.lon, c.lat, g, [16, 3, 2], c.brg, [-11, 0, 36], K.steel, c.id));              // counterweight
}
function buildStreet(bx) {
  if (!D.labels || !D.pts || !A.fc) return;                                 // after destroy(): nothing to draw into
  const [w, s, e, n] = bx, hit = b => b[2] >= w && b[0] <= e && b[3] >= s && b[1] <= n, inBox = (lon, lat) => lon >= w && lon <= e && lat >= s && lat <= n;
  const p = T.palette(), d = zeroDrawn();
  D.labels.removeAll(); D.pts.removeAll();                                   // synchronous collections swap at once
  for (const l of IX.labels) if (inBox(l.lon, l.lat)) { addLabel(D.labels, l.lon, l.lat, gh(l.lon, l.lat) + l.lift, l.text, l.id, l.far, l.size, l.offY, p); d.labels++; if (l.cls === "gate") d.gates++; }
  for (const b of IX.berths) if (inBox(b.lon, b.lat)) { D.pts.add({ position: pos(b.lon, b.lat, gh(b.lon, b.lat) + 1), color: K.berth, pixelSize: 6, outlineColor: C.Color.WHITE, outlineWidth: 1, distanceDisplayCondition: new C.DistanceDisplayCondition(0, 4000), id: b.id }); d.berths++; }
  const lines = [], ground = [], cranes = [], hatch = [];
  for (const r of IX.lines) if (hit(r.bb)) { for (const line of r.lines) lines.push(pline(line.map(c => pos(c[0], c[1], gh(c[0], c[1]) + r.lift)), r.width, r.color, r.id)); if (r.cls === "taxiway") d.taxiways++; else if (r.cls === "pier") d.piers++; }
  for (const r of IX.polys) if (hit(r.bb)) { ground.push(...fillInstances(r.f, r.color, r.id)); if (r.cls === "pier") d.piers++; else if (r.cls === "taxiway") d.taxiways++; }
  for (const c of IX.cranes) if (inBox(c.lon, c.lat)) { craneBoxes(c, cranes); d.cranes++; }
  for (const a of IX.anch) if (hit(a.bb)) { for (const q of a.segs) hatch.push(gline(q, 1.5, K.hatch, a.id)); d.hatch += a.segs.length; }
  drawn = { ...drawn, labels: d.labels, gates: d.gates, berths: d.berths };   // labels + berth points are live now; the staged sets count once they are shown
  stage([["lines", linePrim(lines)], ["ground", groundPrim(ground)], ["cranes", solidPrim(cranes)], ["hatch", groundLines(hatch, false)]], d);
}
/* async primitives are added hidden and shown (the previous set removed) once ready — or after 3 s regardless — so a rebuild never blanks the view */
function stage(items, d) {
  cancelPending(); pend = { items, d, t0: performance.now() };
  for (const [, pr] of items) if (pr) { pr.show = false; scene.primitives.add(pr); }
  checkSwap();
}
function checkSwap() {
  if (!pend) return;
  if (!pend.items.every(([, pr]) => !pr || pr.ready) && performance.now() - pend.t0 < 3000) return;
  for (const [slot, pr] of pend.items) { if (D[slot]) scene.primitives.remove(D[slot]); D[slot] = pr; }
  drawn = pend.d; pend = null; apply();
}
function cancelPending() { if (!pend) return; for (const [, pr] of pend.items) if (pr) scene.primitives.remove(pr); pend = null; }
function releaseStreet() {
  cancelPending();
  for (const slot of ["lines", "ground", "cranes", "hatch"]) if (D[slot]) { scene.primitives.remove(D[slot]); D[slot] = null; }
  D.labels?.removeAll(); D.pts?.removeAll(); streetKey = null; drawn = zeroDrawn();
}
/* show flags from (layer on, band, labels on): district tier at district + street, street tier at street only */
function apply() {
  const dist = shown && band !== "island", street = dist && band === "street";
  for (const k in S) if (S[k]) S[k].show = k === "labels" ? dist && labelsOn : dist;
  for (const k in D) if (D[k]) D[k].show = k === "labels" ? street && labelsOn : street;
}
const bandOf = cam => cam.band || (cam.height < STREET_H ? "street" : cam.height >= ISLAND_H ? "island" : "district");
function onCamera(cam) {
  if (!cam) return; lastCam = cam;
  const b = bandOf(cam), changed = b !== band; band = b;
  if (!shown) { if (streetKey || pend) releaseStreet(); return; }
  if (b !== "street") { if (streetKey || pend) releaseStreet(); if (changed) apply(); return; }
  const u = streetCells(cam);
  if (!cellsInside(u, streetKey)) { streetKey = [u[0] - 1, u[1] - 1, u[2] + 1, u[3] + 1]; buildStreet(cellBox(streetKey)); }   // needed cells still inside the built range → nothing to do
  if (changed) apply();
}

/* ---------- cards ---------- */
function airportCard(ap) {
  const rows = [["ICAO", ap.icao], ["IATA", ap.iata], ["Role", title(String(ap.role || "").replace(/\+/g, " + "))], ["Operator", ap.operator], ["Runways", ap.runways.length ? ap.runways.map(r => `${r.ref || "?"}${r.lengthM ? ` · ${fmtNum(r.lengthM)} m` : ""}${r.width ? ` × ${fmtNum(r.width)} m` : ""}`).join("; ") : null],
    ["Live flights", "see the Flights layer (Live group) — nothing here is live"], ["Wikidata", ap.wikidata ? `<a href="https://www.wikidata.org/wiki/${esc(ap.wikidata)}" target="_blank" rel="noopener">${esc(ap.wikidata)}</a>` : null, { html: true }]];
  return { key: `ap:${ap.id}`, title: ap.name, subtitle: `Airport · ${title(String(ap.role || ""))}`, badges: [{ text: "OSM", kind: "osm" }], rows,
    actions: [{ label: "Fly over", run: () => T.camera.flyTo({ lon: ap.lon, lat: ap.lat - 0.03, height: 2600, heading: 0, pitch: -40, duration: 2 }) }, ...(ap.runways[0] ? [{ label: "Stand at the threshold", run: () => standAt(ap.runways[0]) }] : [])],
    source: "OpenStreetMap aeroway features (ODbL); runway lengths from OSM tags or measured on the geometry." };
}
function standAt(rw) { T.camera.mode("fly"); T.camera.lookAt(rw.a[0], rw.a[1], 2, rw.brg, -2); }
function aeroCard(id) {
  const f = A.feats.get(id.key); if (!f) return; const p = f.properties, kind = p.kind, c = centroidOf(f);
  const rw = A.runways.find(r => r.f === f);
  const rows = [["Type", title(kind.replace(/_/g, " "))], ["Ref", p.ref], ["Airport", rw?.airport?.name], ["Length", rw ? `${fmtNum(rw.lengthM)} m${p.length ? "" : " (measured)"}` : null], ["Width", p.width ? `${p.width} m` : null], ["Surface", p.surface], ["Elevation", p.ele ? `${p.ele} m` : null], ["Thresholds", rw && (rw.labA || rw.labB) ? `${rw.labA || "?"} (heading ${fmtNum(rw.brg)}°) / ${rw.labB || "?"}` : null], ["Operator", p.operator], ["Opened", p.start_date], ...wikiRows(p), ["OSM id", p.id]];
  const badges = [{ text: "OSM", kind: "osm" }]; if (kind === "tower" && st.towersDrawn) badges.push({ text: "approx", kind: "approx", title: "schematic cylinder — no building footprint" });
  return { key: `aero:${p.id}`, title: p.name || (p.ref ? `${title(kind)} ${p.ref}` : title(kind.replace(/_/g, " "))), subtitle: rw?.airport ? `${rw.airport.name}` : "Airfield feature", badges, rows,
    actions: c ? [{ label: rw ? "Stand at the threshold" : "Look at it", run: () => rw ? standAt(rw) : T.camera.lookAtTarget(c[0], c[1], gh(c[0], c[1]), { distance: 400, heading: 30, pitch: -35 }) }] : [], source: "OpenStreetMap aeroway features (ODbL)" };
}
/* Coastline: the extract comes from manifest.json (loaded at init; the coverage board's copy as a fallback) and the island coverage
   from the coastline vertices themselves — a hard-coded "BBBike omits Tekong + the southern islands" note outlived the Geofabrik rebuild */
function coastCard() {
  const m = osmMan || T.coverage?.cache?.osm || null, missing = [!cov.tekong && "Pulau Tekong", !cov.south && "the southern islands"].filter(Boolean);
  const rows = [["Source", "OpenStreetMap natural=coastline"],
    ["Extract", m ? `${m.osm_source_id || "OSM"} · data ${m.osm_date || "date unknown"}${m.built ? ` · built ${String(m.built).slice(0, 16).replace("T", " ")}` : ""}` : "manifest.json not found"],
    ["Covers", ["main island", cov.tekong ? "Pulau Tekong" : null, cov.south ? "southern islands" : null].filter(Boolean).join(" · ")],
    ["Missing", missing.length ? `${missing.join(", ")} — the extract has no coastline there` : null],
    ["Drawn", `${fmtNum(st.coastlineLines)} lines · ${fmtNum(st.coastVertices)} vertices (simplified to 2 m)`]];
  return { key: "coast", title: "Coastline", badges: [{ text: "OSM", kind: "osm" }], rows, source: "OpenStreetMap (ODbL)" };
}
function portCard(id) {
  if (id.kind === "coast") return coastCard();
  const f = Pt.feats.get(id.key); if (!f) return; const p = f.properties, kind = p.kind, c = centroidOf(f), name = p.name || p.seamark_name;
  const label = { port: "Port terminal", pier: "Pier / jetty", berth: "Berth", crane: "Crane", anchorage: "Anchorage", ferry_route: "Ferry route", ferry_terminal: "Ferry terminal", lighthouse: "Lighthouse", shipyard: "Shipyard", breakwater: "Breakwater", marina: "Marina", dock: "Dock" }[kind] || title(kind.replace(/_/g, " "));
  const badges = [{ text: "OSM", kind: "osm" }]; if (kind === "crane") badges.push({ text: "approx", kind: "approx", title: "schematic box-and-boom model ≈ 40 m; heading points at the nearest coastline" });
  const light = p.seamark_light_1_character ? `${p.seamark_light_1_character} ${p.seamark_light_1_colour || ""} ${p.seamark_light_1_period ? p.seamark_light_1_period + " s" : ""}`.trim() : null;
  const rows = [["Type", label], ["Crane type", p.crane_type ? title(p.crane_type.replace(/_/g, " ")) : null], ["Operator", p.operator], ["Anchorage code", kind === "anchorage" ? p.seamark_name : null], ["Seamark", p.seamark_type], ["Light", light], ["Light height", p.seamark_light_1_height ? `${p.seamark_light_1_height} m` : null], ["Range", p.seamark_light_1_range ? `${p.seamark_light_1_range} nmi` : null], ["Duration", p.duration], ["Route", p.route], ["Industrial", p.industrial], ...wikiRows(p), ["OSM id", p.id]];
  return { key: `port:${p.id}`, title: name || label, subtitle: label + (p.operator ? ` · ${p.operator}` : ""), badges, rows,
    actions: c ? [{ label: "Look at it", run: () => T.camera.lookAtTarget(c[0], c[1], gh(c[0], c[1]), { distance: kind === "port" || kind === "anchorage" ? 2500 : 300, heading: 30, pitch: -35 }) }] : [],
    source: "OpenStreetMap port, pier, crane and seamark features (ODbL). Anchorage names are OSM seamark:name tags, not an MPA chart." };
}

/* ---------- module ---------- */
const mod = {
  id: "aero_ports", label: "Airports & ports", group: "Transport", defaultOn: true,
  provenance: "OpenStreetMap aeroway, port, pier, crane, seamark and coastline features (ODbL) · cranes are schematic models",
  legend: [["#3a3d42", "Runway"], ["#4b5563", "Apron"], ["#475569", "Port terminal"], ["#6b7280", "Pier"], ["#4f86c6", "Crane (schematic)"], ["#1d4ed8", "Anchorage"], ["#22d3ee", "Ferry route"], ["#f8fafc", "Lighthouse"]],
  async init(_T) {
    T = _T; scene = T.scene; labelsOn = T.state.labels !== false;
    const [aero, ports, coast, names, man] = await Promise.all([T.data.json(`${cfg.paths.aero}/aero.json`), T.data.json(`${cfg.paths.ports}/ports.json`),
      T.data.json(`${cfg.paths.nature}/coastline.json`).catch(() => T.data.json("coastline.json")).catch(() => null), T.data.json(`${cfg.paths.bld}/names.json`).catch(() => []),
      T.data.json("manifest.json").catch(() => null)]);
    A.fc = aero; Pt.fc = ports; Pt.coast = coast; osmMan = man;
    D.labels = new C.LabelCollection({ scene }); D.pts = new C.PointPrimitiveCollection();
    for (const pr of [D.labels, D.pts]) { pr.show = false; scene.primitives.add(pr); }
    buildStatic(names);
    if (views.changi_02l) console.info("[aero_ports] viewpoint candidate: Changi runway 02L threshold", JSON.stringify(views.changi_02l));
    if (views.tuas_gantry) console.info("[aero_ports] viewpoint candidate: Tuas Port gantry", JSON.stringify(views.tuas_gantry));
    T.on("labels", on => { labelsOn = on; apply(); });
    T.on("theme", recolour);
    T.on("search:select", r => { if (r.module !== "aero_ports") return; const ap = A.airports.find(a => a.id === r.id); if (ap) T.ui.card(airportCard(ap)); });
  },
  /* off: hide the district tier, release the street tier and forget the camera — main.js sends no onCamera while a layer is off or
     LOD-hidden, so the remembered one may be a street view the camera left long ago; it follows every setVisible(true) with a fresh
     onCamera (toggle, lazy init, LOD re-entry), which does the street build. on: show for the current band. */
  setVisible(on) {
    shown = !!on;
    if (!shown) { releaseStreet(); lastCam = null; apply(); return; }
    apply(); if (lastCam) onCamera(lastCam);
  },
  onCamera,
  tick() { if (pend) checkSwap(); },
  pick(picked) {
    const id = picked?.id; if (!id || id.module !== "aero_ports") return;
    if (id.kind === "airport") { const ap = A.airports.find(a => a.id === id.key); return ap && airportCard(ap); }
    if (id.kind === "aero") return aeroCard(id);
    return portCard(id);
  },
  search(q) {
    const s = q.toLowerCase(), out = [];
    for (const ap of A.airports) if (`${ap.name} ${ap.icao || ""} ${ap.iata || ""}`.toLowerCase().includes(s)) out.push({ label: ap.name, sub: `airport${ap.icao ? " · " + ap.icao : ""}`, lon: ap.lon, lat: ap.lat, height: 3000, id: ap.id });
    for (const f of Pt.feats.values()) { const p = f.properties, n = p.name || p.seamark_name; if (n && n.toLowerCase().includes(s) && ["port", "ferry_terminal", "anchorage", "lighthouse", "shipyard", "marina"].includes(p.kind)) { const c = centroidOf(f); if (c) out.push({ label: n, sub: title(p.kind.replace(/_/g, " ")), lon: c[0], lat: c[1], height: 1800, id: p.id }); } if (out.length >= 8) break; }
    return out.slice(0, 8);
  },
  viewpoints: () => ({ ...views }),
  /* totals come from the data; *_drawn = what the street tier has live right now (0 above the street band; a staged rebuild counts once shown) */
  stats: () => ({ airports: st.airports, runways: st.runways, aprons: st.aprons, taxiways: st.taxiways, taxiways_drawn: drawn.taxiways, gates: st.gates, gates_drawn: drawn.gates, ports: st.ports, piers: st.piers, piers_drawn: drawn.piers, cranes: st.cranes, cranes_drawn: drawn.cranes,
    hatchSegments: st.hatchSegments, hatch_drawn: drawn.hatch, berths: st.berths, berths_drawn: drawn.berths, street_labels_drawn: drawn.labels, terminals: st.terminals, helipads: st.helipads, towersDrawn: st.towersDrawn, shipyards: st.shipyards, breakwaters: st.breakwaters, anchorages: st.anchorages,
    ferryRoutes: st.ferryRoutes, ferryTerminals: st.ferryTerminals, lighthouses: st.lighthouses, coastlineLines: st.coastlineLines, coastVertices: st.coastVertices, band: band || "—" }),
  destroy() {
    releaseStreet();
    for (const k in S) if (S[k]) { scene.primitives.remove(S[k]); S[k] = null; }
    for (const k of ["labels", "pts"]) if (D[k]) { scene.primitives.remove(D[k]); D[k] = null; }
    shown = false; lastCam = null; band = null;                               // a later onCamera / setVisible(true) is a no-op (buildStreet also guards)
  },
};
export default mod;
