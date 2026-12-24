/* Singapore twin — Underground (lane U1): hand-researched tunnels, caverns and shafts (underground/known.json), OSM road
   tunnels and pedestrian links at their depth, MRT station depth markers. Tubes are PolylineVolumes at depth_m; above the
   surface (any mode but underground) every tunnel also shows as a dashed ground projection. Every hand-digitised alignment
   is badged APPROX ("schematic alignment, not a survey"); nothing here is a survey. CONTRACT §3.4 + Additions (kinds, confidence). */
import cfg from "./config.js?v=1";
import { esc, fmtNum, title, distM, ringsOf, ringCentroid } from "./util.js?v=1";

const C = window.Cesium;
let T, scene, labelsOn = true, autoOn = false;

/* kind → colour, label, default diameter (m), shape (circle | rect) */
const KIND = {
  sewer_tunnel:    { c: "#8b5a2b", l: "Sewer tunnel (DTSS)",      d: 6,   shape: "circle" },
  cable_tunnel:    { c: "#e6c229", l: "Cable tunnel",             d: 6,   shape: "circle" },
  water_pipeline:  { c: "#2e86de", l: "Water pipeline",           d: 2.4, shape: "circle" },
  gas_pipeline:    { c: "#f39c12", l: "Gas pipeline",             d: 1.6, shape: "circle" },
  rail_tunnel:     { c: "#9aa3ad", l: "Rail tunnel (schematic)",  d: 6.3, shape: "circle" },
  road_tunnel:     { c: "#3b3f46", l: "Road tunnel",              d: 12,  shape: "rect" },
  services_tunnel: { c: "#1abc9c", l: "Common services tunnel",   d: 8,   shape: "rect" },
  pedestrian_link: { c: "#22d3ee", l: "Pedestrian link",          d: 4,   shape: "rect" },
  cavern:          { c: "#a855f7", l: "Cavern / underground structure" },
  substation:      { c: "#e6c229", l: "Substation" }, power_plant: { c: "#ef4444", l: "Power plant" }, reservoir: { c: "#2e86de", l: "Reservoir" },
  water_plant:     { c: "#0ea5e9", l: "Water plant" }, gas_terminal: { c: "#f97316", l: "Gas terminal" },
};
/* depth-0 point facilities of these kinds are drawn by utilities.js (with the known.json facts joined) — not here */
const SURFACE_TO_UTILITIES = new Set(["substation", "power_plant", "reservoir", "water_plant", "gas_terminal"]);
const DEFAULT_STATION_DEPTH = -20;

const S = { known: [], byId: new Map(), roads: null, ped: null, depths: null, stations: null, stationIdx: new Map() };
const P = { tubes: null, rail: null, railProj: null, caverns: null, shafts: null, roads: null, ped: null, proj: [], stationLines: null, points: null };
const LB = { labels: null, rail: null };
const stats = { known: 0, tubes: 0, railTubes: 0, caverns: 0, shafts: 0, surfacePoints: 0, roadTunnels: 0, roadSegments: 0, pedestrianLinks: 0, stations: 0, stationsDefaultDepth: 0, projections: 0 };

const gh = (lon, lat) => T.terrain ? T.terrain.heightAt(lon, lat) : 0;
const pos = (lon, lat, h) => C.Cartesian3.fromDegrees(lon, lat, h);
const colorOf = (kind, a = 1) => C.Color.fromCssColorString((KIND[kind] || KIND.cavern).c).withAlpha(a);
const isApprox = it => !!it.approx || it.confidence === "low";

/* ---------- geometry builders ---------- */
function dedupe(coords) { const out = []; for (const c of coords) { const l = out[out.length - 1]; if (!l || Math.abs(l[0] - c[0]) > 1e-7 || Math.abs(l[1] - c[1]) > 1e-7) out.push(c); } return out; }
function lengthM(coords) { let s = 0; for (let i = 1; i < coords.length; i++) s += distM(coords[i - 1][0], coords[i - 1][1], coords[i][0], coords[i][1]); return s; }
function shapeFor(kind, diameter) {
  const k = KIND[kind] || KIND.cavern, d = diameter || k.d || 4;
  if (k.shape === "rect") { const w = d / 2, h = Math.max(2.5, d * 0.45); return [new C.Cartesian2(-w, -h / 2), new C.Cartesian2(w, -h / 2), new C.Cartesian2(w, h / 2), new C.Cartesian2(-w, h / 2)]; }
  const r = Math.max(1.2, d / 2), n = 10, out = []; for (let i = 0; i < n; i++) { const a = i / n * Math.PI * 2; out.push(new C.Cartesian2(r * Math.cos(a), r * Math.sin(a))); } return out;
}
function tubeInstance(coords, depth, kind, diameter, id) {
  const pts = dedupe(coords); if (pts.length < 2 || lengthM(pts) < 12) return null;
  const positions = pts.map(c => pos(c[0], c[1], gh(c[0], c[1]) + depth));
  try {
    return new C.GeometryInstance({ geometry: new C.PolylineVolumeGeometry({ polylinePositions: positions, shapePositions: shapeFor(kind, diameter), cornerType: C.CornerType.MITERED, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
      attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(colorOf(kind)) }, id });
  } catch (e) { console.warn("[underground] tube skipped", id?.key, e.message); return null; }
}
function solidPrimitive(instances) { return new C.Primitive({ geometryInstances: instances, appearance: new C.PerInstanceColorAppearance({ closed: true, translucent: false }), asynchronous: true, allowPicking: true, show: false }); }
function enu(lon, lat, h) { return C.Transforms.eastNorthUpToFixedFrame(pos(lon, lat, h)); }
function boxInstance(lon, lat, depth, dims, kind, id) {
  return new C.GeometryInstance({ geometry: C.BoxGeometry.fromDimensions({ dimensions: new C.Cartesian3(...dims), vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), modelMatrix: enu(lon, lat, gh(lon, lat) + depth),
    attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(colorOf(kind, 0.9)) }, id });
}
function ellipsoidInstance(lon, lat, depth, radii, kind, id) {
  return new C.GeometryInstance({ geometry: new C.EllipsoidGeometry({ radii: new C.Cartesian3(...radii), vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), modelMatrix: enu(lon, lat, gh(lon, lat) + depth),
    attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(colorOf(kind, 0.9)) }, id });
}
function shaftInstance(lon, lat, depth, radius, kind, id) {
  const g = gh(lon, lat), len = Math.abs(depth) + 1.5;      // from depth up to 1.5 m above ground (a visible head)
  return new C.GeometryInstance({ geometry: new C.CylinderGeometry({ length: len, topRadius: radius, bottomRadius: radius, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }), modelMatrix: enu(lon, lat, g + depth + len / 2),
    attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(colorOf(kind)) }, id });
}
function cavernSize(it) {
  switch (it.cavern_type) {
    case "hydrocarbon_storage": return { box: [340, 120, 27] };            // JRC: 9 caverns ≈ 340 m long, 27 m high — one schematic block
    case "service_reservoir": return { box: [70, 45, 10] };
    case "military": case "proposal": return { ellipsoid: [90, 60, 25] };
    case "heritage": return { box: [40, 18, 5] };
    default: return it.id === "rail_ecid" ? { box: [400, 160, 14] } : { box: [60, 40, 12] };
  }
}
function dashedProjection(groups) {
  /* groups: Map(kind → [{positions2d, id}]) → one GroundPolylinePrimitive per kind (dash material cannot be per-instance) */
  const out = [];
  for (const [kind, items] of groups) {
    const inst = items.map(x => new C.GeometryInstance({ geometry: new C.GroundPolylineGeometry({ positions: C.Cartesian3.fromDegreesArray(x.flat), width: 3 }), id: x.id }));
    if (!inst.length) continue;
    const prim = new C.GroundPolylinePrimitive({ geometryInstances: inst, appearance: new C.PolylineMaterialAppearance({ material: C.Material.fromType("PolylineDash", { color: colorOf(kind), gapColor: C.Color.TRANSPARENT, dashLength: 14 }) }), asynchronous: true, allowPicking: true, show: false });
    scene.primitives.add(prim); out.push(prim); stats.projections += inst.length;
  }
  return out;
}
function label(col, lon, lat, h, text, kind, key, near = 0, far = 7000) {
  const p = T.palette();
  return col.add({ position: pos(lon, lat, h), text, font: `600 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`, fillColor: C.Color.fromCssColorString(p.text),
    outlineColor: C.Color.fromCssColorString(p.light ? "#ffffff" : "#0a0c10").withAlpha(0.9), outlineWidth: 4, style: C.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new C.Cartesian2(0, -10),
    disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new C.DistanceDisplayCondition(near, far), scaleByDistance: new C.NearFarScalar(500, 1, far, 0.6), id: { module: "underground", kind, key, tip: text } });
}
function recolourLabels() { const p = T.palette(); for (const col of [LB.labels, LB.rail]) if (col) for (let i = 0; i < col.length; i++) { const l = col.get(i); l.fillColor = C.Color.fromCssColorString(p.text); l.outlineColor = C.Color.fromCssColorString(p.light ? "#ffffff" : "#0a0c10").withAlpha(0.9); } }

/* ---------- build ---------- */
function buildKnown() {
  const tubes = [], rail = [], caverns = [], shafts = [], proj = new Map(), railProj = new Map();
  LB.labels = new C.LabelCollection({ scene }); LB.rail = new C.LabelCollection({ scene });
  for (const it of S.known) {
    S.byId.set(it.id, it); const kind = it.kind, depth = it.depth_m ?? 0, id = { module: "underground", kind: "known", key: it.id, tip: it.name };
    if (it.coords.length > 1) {
      const inst = tubeInstance(it.coords, depth < 0 ? depth : -1.5, kind, it.diameter_m, id); if (!inst) continue;
      const mid = it.coords[Math.floor(it.coords.length / 2)];
      const flat = dedupe(it.coords).flat();
      if (kind === "rail_tunnel") { rail.push(inst); (railProj.get(kind) || railProj.set(kind, []).get(kind)).push({ flat, id }); label(LB.rail, mid[0], mid[1], gh(mid[0], mid[1]) + depth, `${it.line_code || ""} ${fmtNum(depth)} m`.trim(), "known", it.id); stats.railTubes++; }
      else { tubes.push(inst); (proj.get(kind) || proj.set(kind, []).get(kind)).push({ flat, id }); label(LB.labels, mid[0], mid[1], gh(mid[0], mid[1]) + Math.min(depth, -1.5), `${shortName(it.name)} · ${fmtNum(depth)} m`, "known", it.id); stats.tubes++; }
    } else {
      const [lon, lat] = it.coords[0];
      if (kind === "cavern") { const sz = cavernSize(it); caverns.push(sz.box ? boxInstance(lon, lat, depth, sz.box, kind, id) : ellipsoidInstance(lon, lat, depth, sz.ellipsoid, kind, id)); label(LB.labels, lon, lat, gh(lon, lat) + depth, `${shortName(it.name)} · ${fmtNum(depth)} m`, "known", it.id); stats.caverns++; }
      else if (depth < 0) { shafts.push(shaftInstance(lon, lat, depth, 3, kind, id)); label(LB.labels, lon, lat, gh(lon, lat) + 2, `${shortName(it.name)} · shaft to ${fmtNum(depth)} m`, "known", it.id); stats.shafts++; }
      else if (!SURFACE_TO_UTILITIES.has(kind)) { if (!P.points) { P.points = new C.PointPrimitiveCollection(); scene.primitives.add(P.points); P.points.show = false; }
        P.points.add({ position: pos(lon, lat, gh(lon, lat) + 1), color: colorOf(kind), pixelSize: 9, outlineColor: C.Color.WHITE, outlineWidth: 1.5, disableDepthTestDistance: 4000, id }); label(LB.labels, lon, lat, gh(lon, lat) + 2, shortName(it.name), "known", it.id, 0, 5000); stats.surfacePoints++; }
      /* substations / plants / reservoirs / water plants / gas terminals at depth 0 → utilities.js */
    }
  }
  if (tubes.length) { P.tubes = solidPrimitive(tubes); scene.primitives.add(P.tubes); }
  if (rail.length) { P.rail = solidPrimitive(rail); scene.primitives.add(P.rail); }
  if (caverns.length) { P.caverns = solidPrimitive(caverns); scene.primitives.add(P.caverns); }
  if (shafts.length) { P.shafts = solidPrimitive(shafts); scene.primitives.add(P.shafts); }
  P.proj = dashedProjection(proj); P.railProj = dashedProjection(railProj);
  scene.primitives.add(LB.labels); scene.primitives.add(LB.rail); LB.labels.show = false; LB.rail.show = false;
  stats.known = S.known.length;
}
function shortName(n) { const s = String(n || ""); const i = s.indexOf(" ("); return (i > 8 ? s.slice(0, i) : s).slice(0, 48); }

function buildRoadTunnels() {
  const inst = [], proj = new Map();
  for (const f of S.roads.features) {
    const p = f.properties, depth = p.depth_m ?? -12, id = { module: "underground", kind: "road", key: p.name || p.ref || f.properties.way_ids?.[0] || String(inst.length), tip: `${p.name || p.ref || "Road tunnel"} · ${fmtNum(depth)} m` };
    const lines = f.geometry.type === "MultiLineString" ? f.geometry.coordinates : [f.geometry.coordinates];
    let n = 0;
    for (const line of lines) { const t = tubeInstance(line, depth, "road_tunnel", null, id); if (t) { inst.push(t); n++; (proj.get("road_tunnel") || proj.set("road_tunnel", []).get("road_tunnel")).push({ flat: dedupe(line).flat(), id }); } }
    if (n) { stats.roadTunnels++; stats.roadSegments += n; const mid = lines[0][Math.floor(lines[0].length / 2)]; if (p.name && (p.length_m || 0) > 300) label(LB.labels, mid[0], mid[1], gh(mid[0], mid[1]) + depth, `${p.ref ? p.ref + " · " : ""}${p.name} · ${fmtNum(depth)} m`, "road", id.key, 0, 9000); }
  }
  if (inst.length) { P.roads = solidPrimitive(inst); scene.primitives.add(P.roads); }
  P.proj.push(...dashedProjection(proj));
}
function buildPedestrian() {
  const inst = [];
  for (const f of S.ped.features) {
    const p = f.properties; if (!(p.depth_m < 0) || p.kind === "building_passage") continue;
    const id = { module: "underground", kind: "ped", key: p.id, tip: `${p.name || title(p.kind)} · ${fmtNum(p.depth_m)} m` };
    const lines = f.geometry.type === "MultiLineString" ? f.geometry.coordinates : [f.geometry.coordinates];
    for (const line of lines) { const t = tubeInstance(line, p.depth_m, "pedestrian_link", 4, id); if (t) { inst.push(t); stats.pedestrianLinks++; } }
  }
  if (inst.length) { P.ped = solidPrimitive(inst); scene.primitives.add(P.ped); }
}
function buildStations() {
  /* stations_depth.json keys = properties.name of ../geo/mrt_stations.geojson (polygons, one per line for interchanges) */
  for (const f of S.stations.features) { const n = f.properties.name; const rings = ringsOf(f.geometry); if (!rings.length) continue; const c = ringCentroid(rings[0]); const e = S.stationIdx.get(n) || { pts: [], lines: [] }; e.pts.push(c); e.lines.push(...(f.properties.lines || [])); S.stationIdx.set(n, e); }
  P.stationLines = new C.PolylineCollection(); P.stationLines.show = false;
  for (const [name, d] of Object.entries(S.depths)) {
    const st = S.stationIdx.get(name); if (!st) continue;
    const lon = st.pts.reduce((a, p) => a + p[0], 0) / st.pts.length, lat = st.pts.reduce((a, p) => a + p[1], 0) / st.pts.length;
    const known = Number.isFinite(d.depth_m), depth = known ? d.depth_m : DEFAULT_STATION_DEPTH, g = gh(lon, lat);
    const colour = C.Color.fromCssColorString(st.lines[0]?.colour || "#9aa3ad");
    const id = { module: "underground", kind: "station", key: name, tip: `${name} · platform ${fmtNum(depth)} m${known ? "" : " (default)"}` };
    P.stationLines.add({ positions: [pos(lon, lat, g + depth), pos(lon, lat, g + 3)], width: known ? 3 : 2, material: C.Material.fromType(known ? "Color" : "PolylineDash", known ? { color: colour } : { color: colour, dashLength: 10 }), id });
    label(LB.labels, lon, lat, g + depth, `${name} ${fmtNum(depth)} m${known ? "" : " (default)"}`, "station", name, 0, 12000);
    stats.stations++; if (!known) stats.stationsDefaultDepth++;
  }
  scene.primitives.add(P.stationLines);
}

/* ---------- visibility ---------- */
function applyVisibility() {
  const on = underground._on, ug = !!T.state.underground, railOn = !!railOverlay._on;
  for (const p of [P.tubes, P.caverns, P.shafts, P.roads, P.ped, P.stationLines, P.points]) if (p) p.show = on;
  for (const p of P.proj) p.show = on && !ug;
  if (P.rail) P.rail.show = railOn; for (const p of P.railProj) p.show = railOn && !ug;
  if (LB.labels) LB.labels.show = on && labelsOn; if (LB.rail) LB.rail.show = railOn && labelsOn;
}

/* ---------- cards ---------- */
const linkList = urls => urls?.length ? `<ul class="src-list">${urls.map(u => `<li><a href="${esc(u)}" target="_blank" rel="noopener">${esc(u.replace(/^https?:\/\/(www\.)?/, "").slice(0, 70))}</a></li>`).join("")}</ul>` : "";
function knownCard(it) {
  const k = KIND[it.kind] || KIND.cavern, approx = isApprox(it);
  const badges = [];
  if (approx) badges.push({ text: "approx", kind: "approx", title: "schematic alignment, not a survey" });
  badges.push({ text: `confidence ${it.confidence || "?"}`, kind: "", title: "high = official/OSM point or published figure · medium = published fact, digitised alignment · low = inferred" });
  if (it.kind === "rail_tunnel") badges.push({ text: "schematic", kind: "approx", title: "polyline through station centroids; the official rail geometry is the Rail layer" });
  const rows = [["Kind", k.l], ["Operator", it.operator], ["Depth", it.depth_m ? `${fmtNum(it.depth_m)} m` : (it.coords.length > 1 ? "surface / shallow" : "surface")], ["Diameter", it.diameter_m ? `${fmtNum(it.diameter_m, 1)} m` : null],
    ["Length", it.length_km ? `${fmtNum(it.length_km, 1)} km` : null], ["Opened", it.opened], ["Status", it.status], ["Line", it.line_code], ["Voltage", it.voltage_kv ? `${fmtNum(it.voltage_kv)} kV` : null],
    ["Capacity", it.capacity_mw ? `${fmtNum(it.capacity_mw)} MW` : it.capacity_m3 ? `${fmtNum(it.capacity_m3 / 1e6, 1)} million m³` : it.capacity_ml_d ? `${fmtNum(it.capacity_ml_d)} ML/day` : null],
    ["Fuel", it.fuel], ["Cavern type", it.cavern_type ? title(it.cavern_type.replace(/_/g, " ")) : null], ["OSM name", it.osm_name], ["Ref", it.ref]];
  const html = (it.notes ? `<p>${esc(it.notes)}</p>` : "") + (approx ? `<p class="muted">Alignment is schematic (hand-digitised from published descriptions), not a survey.</p>` : "") + linkList(it.sources);
  return { key: `ug:${it.id}`, title: it.name, subtitle: `${k.l}${it.operator ? " · " + it.operator : ""}`, badges, rows, html,
    actions: [{ label: "Look at it", run: () => lookAt(it) }],
    source: "Hand-researched from the operator's and press publications linked above (docs/twin/UNDERGROUND_SOURCES.md)." };
}
function lookAt(it) {
  const c = it.coords[Math.floor(it.coords.length / 2)], depth = it.depth_m || 0;
  if (depth < 0 && T.state.mode !== "underground") T.camera.mode("underground");
  T.camera.lookAtTarget(c[0], c[1], gh(c[0], c[1]) + depth, { distance: it.coords.length > 1 ? 900 : 300, heading: 20, pitch: depth < 0 ? -20 : -35 });
}
function roadCard(f) {
  const p = f.properties, known = S.known.find(k => k.kind === "road_tunnel" && k.osm_name && k.osm_name === p.name);
  const dflt = p.depth_source !== "osm_layer", badges = [{ text: "OSM", kind: "osm" }];
  if (dflt || p.approx) badges.push({ text: "approx", kind: "approx", title: dflt ? "depth is the −12 m default (no OSM layer tag)" : "approximate alignment" });
  const rows = [["Ref", p.ref], ["Depth", `${fmtNum(p.depth_m)} m${dflt ? " (default)" : " (OSM layer)"}`], ["Length", p.length_m ? `${fmtNum(p.length_m / 1000, 1)} km` : null], ["Opened", p.opened || known?.opened], ["Road class", (p.classes || []).join(", ")], ["OSM ways", p.ways]];
  if (known) rows.push(["Operator", known.operator], ["Status", known.status], ["Published depth", known.depth_m ? `${fmtNum(known.depth_m)} m` : null], ["Published length", known.length_km ? `${fmtNum(known.length_km, 1)} km` : null]);
  return { key: `ug:road:${p.name}`, title: p.name || p.ref || "Road tunnel", subtitle: "Road tunnel", badges, rows, html: (known?.notes ? `<p>${esc(known.notes)}</p>` : "") + linkList(known?.sources),
    source: "Alignment: OpenStreetMap tunnel ways (ODbL)" + (known ? "; facts: hand-researched (UNDERGROUND_SOURCES.md)." : ".") };
}
function pedCard(f) {
  const p = f.properties, known = S.known.find(k => k.kind === "pedestrian_link" && k.name && p.name && k.name.toLowerCase().startsWith(p.name.toLowerCase()));
  return { key: `ug:ped:${p.id}`, title: p.name || `${title(p.kind)} (unnamed)`, subtitle: "Pedestrian link", badges: [{ text: "OSM", kind: "osm" }, ...(p.depth_m === -6 ? [{ text: "approx", kind: "approx", title: "depth is the −6 m default" }] : [])],
    rows: [["Kind", title(p.kind)], ["Way", p.highway], ["Level", p.level], ["Depth", `${fmtNum(p.depth_m)} m`], ["Length", p.length_m ? `${fmtNum(p.length_m)} m` : null], ["Operator", known?.operator], ["Opened", known?.opened]],
    html: known?.notes ? `<p>${esc(known.notes)}</p>` : "", source: "OpenStreetMap footway/underpass ways (ODbL)" };
}
function stationCard(name) {
  const d = S.depths[name] || {}, st = S.stationIdx.get(name), known = Number.isFinite(d.depth_m);
  const badges = [{ text: "official", kind: "official", title: "station footprint: URA Master Plan 2025 (data.gov.sg)" }];
  if (!known) badges.push({ text: "approx", kind: "approx", title: "no published depth — drawn at the −20 m line default" });
  const rows = [["Lines", [...new Set((st?.lines || []).map(l => `${l.name} (${l.code})`))].join(", ")], ["Platform depth", known ? `${fmtNum(d.depth_m)} m` : "depth: default (−20 m)"], ["Which line", d.line], ["Future CRL platform", d.crl_depth_m ? `${fmtNum(d.crl_depth_m)} m` : null], ["Future RTS platform", d.rts_depth_m ? `${fmtNum(d.rts_depth_m)} m` : null], ["Confidence", d.confidence]];
  return { key: `ug:st:${name}`, title: `${name} MRT station`, subtitle: "Station depth marker", badges, rows, html: (d.note ? `<p>${esc(d.note)}</p>` : "") + linkList(d.source ? [d.source] : []),
    source: "Depth: hand-researched (UNDERGROUND_SOURCES.md); footprint: MP2025 rail stations (data.gov.sg)." };
}

/* ---------- modules ---------- */
function pick(picked) {
  const id = picked?.id; if (!id || id.module !== "underground") return;
  if (id.kind === "known") { const it = S.byId.get(id.key); return it && knownCard(it); }
  if (id.kind === "road") { const f = S.roads?.features.find(x => (x.properties.name || x.properties.ref || x.properties.way_ids?.[0]) === id.key); return f && roadCard(f); }
  if (id.kind === "ped") { const f = S.ped?.features.find(x => x.properties.id === id.key); return f && pedCard(f); }
  if (id.kind === "station") return stationCard(id.key);
}
function search(q) {
  const s = q.toLowerCase(), out = [];
  for (const it of S.known) if (it.name.toLowerCase().includes(s) || (it.operator || "").toLowerCase().includes(s)) { const c = it.coords[Math.floor(it.coords.length / 2)]; out.push({ label: shortName(it.name), sub: `${(KIND[it.kind] || KIND.cavern).l} · ${fmtNum(it.depth_m || 0)} m`, lon: c[0], lat: c[1], height: it.coords.length > 1 ? 2500 : 600, id: it.id }); if (out.length >= 6) break; }
  return out;
}

const railOverlay = {
  id: "underground_rail", label: "MRT tunnels (schematic)", group: "Underground", defaultOn: false, approx: true,
  provenance: "Hand-digitised polylines through station centroids at published depths — the official rail geometry is the Rail layer",
  legendKind: "line", legend: [[KIND.rail_tunnel.c, "schematic rail tunnel"]],
  async init() {}, setVisible() { applyVisibility(); }, pick, destroy() {},
  stats: () => ({ railTubes: stats.railTubes }),
};

const underground = {
  id: "underground", label: "Tunnels, caverns & shafts", group: "Underground", defaultOn: false,
  provenance: "Hand-researched known.json (PUB, SP Group, LTA, URA, JTC publications) + OpenStreetMap tunnel ways · depths from published figures; alignments schematic",
  legend: Object.entries(KIND).filter(([k]) => !SURFACE_TO_UTILITIES.has(k) && k !== "rail_tunnel").map(([, v]) => [v.c, v.l]),
  async init(_T) {
    T = _T; scene = T.scene; labelsOn = T.state.labels !== false;
    const ug = cfg.paths.underground;
    [S.known, S.roads, S.ped, S.depths, S.stations] = await Promise.all([
      T.data.json(`${ug}/known.json`), T.data.json(`${ug}/road_tunnels.json`).catch(() => ({ features: [] })), T.data.json(`${ug}/pedestrian.json`).catch(() => ({ features: [] })),
      T.data.json(`${ug}/stations_depth.json`).catch(() => ({})), T.data.geojson("../geo/mrt_stations.geojson").catch(() => ({ features: [] })) ]);
    buildKnown(); buildRoadTunnels(); buildPedestrian(); buildStations();
    T.on("labels", on => { labelsOn = on; applyVisibility(); });
    T.on("theme", recolourLabels);
    /* auto-on in underground mode (and off again when leaving, if we switched it on) */
    T.on("underground", on => {
      if (on && !underground._on) { autoOn = true; T.layer.set("underground", true); }
      else if (!on && autoOn) { autoOn = false; T.layer.set("underground", false); }
      applyVisibility();
    });
    T.on("search:select", r => { if (r.module !== "underground") return; const it = S.byId.get(r.id); if (it) { T.ui.card(knownCard(it)); } });
    T.register(railOverlay);
    if (T.state.underground && !underground._on) { autoOn = true; T.layer.set("underground", true); }
    applyVisibility();
  },
  setVisible() { applyVisibility(); },
  pick, search,
  stats: () => ({ ...stats }),
  destroy() { for (const p of [P.tubes, P.rail, P.caverns, P.shafts, P.roads, P.ped, P.stationLines, P.points, LB.labels, LB.rail, ...P.proj, ...P.railProj]) if (p) scene.primitives.remove(p); },
};
export default underground;
