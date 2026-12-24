/* Singapore twin — planning areas, subzones and Master Plan land use (lane V1). Official URA boundaries from ../geo/,
   per-area figures from ../data/regions.json (SingStat + HDB via the Nation Tracker's own pipeline). Nothing is invented:
   a figure that is missing in regions.json is simply not shown. */
import cfg from "./config.js?v=2";
import { esc, fmtNum, title, ringsOf, ringCentroid, pointInRing, bboxOf, rad } from "./util.js?v=2";

const C = window.Cesium;
let T, scene, labelsOn = true;
const S = { pa: null, sz: null, lu: null, regions: null, paIdx: [], szIdx: [] };
const L = { pa: null, sz: null, lu: [] };          // primitives
const LB = { pa: null, sz: null };                  // label collections
let luLoading = null;

const twoD = ring => ring.flatMap(p => [p[0], p[1]]);
const closeRing = r => (r[0][0] === r[r.length - 1][0] && r[0][1] === r[r.length - 1][1]) ? r : r.concat([r[0]]);

function indexFeatures(fc, nameKey) {
  return fc.features.map(f => {
    const rings = ringsOf(f.geometry).map(closeRing); const pts = rings.flat(); const outer = rings.slice().sort((a, b) => b.length - a.length)[0] || [];
    return { f, name: f.properties[nameKey], rings, bbox: bboxOf(pts), centroid: ringCentroid(outer) };
  });
}
function locate(idx, lon, lat) {
  for (const it of idx) { const [w, s, e, n] = it.bbox; if (lon < w || lon > e || lat < s || lat > n) continue; for (const r of it.rings) if (pointInRing(lon, lat, r)) return it; }
  return null;
}
function outlines(idx, colorHex, width, kind) {
  const color = C.Color.fromCssColorString(colorHex); const inst = [];
  for (const it of idx) for (const ring of it.rings) {
    if (ring.length < 3) continue;
    inst.push(new C.GeometryInstance({ geometry: new C.GroundPolylineGeometry({ positions: C.Cartesian3.fromDegreesArray(twoD(ring)), width }),
      attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id: { module: "areas", kind, key: it.name, tip: `${title(it.name)}${kind === "sz" ? ` · ${title(it.f.properties.planning_area)}` : ` · ${title(it.f.properties.region)}`}` } }));
  }
  return new C.GroundPolylinePrimitive({ geometryInstances: inst, appearance: new C.PolylineColorAppearance(), asynchronous: true, allowPicking: true });
}
function labels(idx, near, far, size, weight) {
  const p = T.palette(); const col = new C.LabelCollection({ scene });
  for (const it of idx) col.add({ position: C.Cartesian3.fromDegrees(it.centroid[0], it.centroid[1], 4), text: title(it.name), font: `${weight} ${size}px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif`,
    fillColor: C.Color.fromCssColorString(p.text), outlineColor: C.Color.fromCssColorString(p.light ? "#ffffff" : "#0a0c10").withAlpha(0.9), outlineWidth: 4, style: C.LabelStyle.FILL_AND_OUTLINE,
    disableDepthTestDistance: Number.POSITIVE_INFINITY, distanceDisplayCondition: new C.DistanceDisplayCondition(near, far), scaleByDistance: new C.NearFarScalar(near, 1.0, far, 0.55), id: { module: "areas", kind: "label", key: it.name } });
  scene.primitives.add(col); return col;
}
function recolourLabels() {
  const p = T.palette(); for (const col of [LB.pa, LB.sz]) if (col) for (let i = 0; i < col.length; i++) { const l = col.get(i); l.fillColor = C.Color.fromCssColorString(p.text); l.outlineColor = C.Color.fromCssColorString(p.light ? "#ffffff" : "#0a0c10").withAlpha(0.9); }
}
function fmtMetric(v, unit) {
  if (v == null) return null;
  switch (unit) { case "%": return `${fmtNum(v, 1)} %`; case "S$": return `S$ ${fmtNum(v)}`; case "S$/m²": return `S$ ${fmtNum(v)} / m²`; case "km²": return `${fmtNum(v, 2)} km²`; case "per km²": return `${fmtNum(v)} / km²`; default: return fmtNum(v); }
}
function flyToBbox(bbox, pitch = -50) {
  scene.camera.flyTo({ destination: C.Rectangle.fromDegrees(bbox[0] - 0.004, bbox[1] - 0.012, bbox[2] + 0.004, bbox[3] + 0.004), orientation: { heading: 0, pitch: rad(pitch), roll: 0 }, duration: 1.6 });
}
function paCard(it, szIt, extraRows = []) {
  const p = it.f.properties, fig = S.regions?.areas?.[it.name]; const rows = [];
  for (const m of S.regions?.metrics || []) { const v = fig?.[m.key]; if (v == null) continue; rows.push([m.label, fmtMetric(v, m.unit)]); }
  if (fig?.constituency) rows.push(["Constituency", title(fig.constituency)]);
  rows.push(...extraRows); rows.push(["Planning-area code", p.code]);
  const src = S.regions?.meta?.sources?.map(s => s.name).filter(Boolean) || [];
  return { key: `pa:${it.name}`, title: title(it.name), subtitle: `${title(p.region)} · planning area${szIt ? ` · ${title(szIt.name)} subzone` : ""}`,
    badges: [{ text: "official", kind: "official", title: "URA Master Plan boundaries · SingStat · HDB" }], rows,
    html: rows.length <= 1 ? `<p class="muted">No per-area figures published for this area in the tracker's regions data.</p>` : "",
    actions: [{ label: "Fly over", run: () => { T.camera.mode("orbit"); flyToBbox(it.bbox); } },
              { label: "Figures in the tracker", run: () => window.open("../#regions", "_blank") }],
    source: `Boundaries: URA Master Plan 2019 planning areas (data.gov.sg). ${src.length ? `Figures: ${src.slice(0, 2).join("; ")}${src.length > 2 ? ` and ${src.length - 2} more` : ""}; land area from the Master Plan polygons.` : ""}` };
}

/* ---------- land use (lazy, 10 MB) ---------- */
async function loadLanduse() {
  if (S.lu) return S.lu; if (luLoading) return luLoading;
  T.ui.toast("Loading Master Plan land use (10 MB)…", 4000);
  luLoading = T.data.geojson("../geo/landuse.geojson").then(fc => {
    S.lu = fc;
    for (const f of fc.features) {
      const cls = f.properties.land_use, hex = cfg.landUse[String(cls).toUpperCase()] || "#3f4a58"; const color = C.Color.fromCssColorString(hex).withAlpha(0.5);
      const polys = f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : [];
      const inst = [];
      for (const poly of polys) {
        if (!poly[0] || poly[0].length < 4) continue;
        try { inst.push(new C.GeometryInstance({ geometry: new C.PolygonGeometry({ polygonHierarchy: new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(twoD(poly[0])), poly.slice(1).filter(h => h.length >= 4).map(h => new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(twoD(h))))), vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
          attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id: { module: "areas", kind: "lu", key: cls, tip: `Land use: ${title(cls)}` } })); } catch {}
      }
      if (!inst.length) continue;
      const prim = new C.GroundPrimitive({ geometryInstances: inst, asynchronous: true, allowPicking: true, classificationType: C.ClassificationType.TERRAIN, show: landuse._on });
      scene.primitives.add(prim); L.lu.push(prim);
    }
    return fc;
  }).catch(e => { luLoading = null; T.ui.toast("Land use failed to load: " + e.message); throw e; });
  return luLoading;
}

/* ---------- sub-modules (registered by areas.init) ---------- */
const subzones = {
  id: "subzones", parent: "areas", label: "Subzones", group: "City", defaultOn: false, provenance: "URA Master Plan 2019 subzones (data.gov.sg)", legendKind: "line", legend: [["#6f7f94", "Subzone"]],
  async init() { },
  async ensure() { if (S.sz) return; S.sz = await T.data.geojson("../geo/subzones.geojson"); S.szIdx = indexFeatures(S.sz, "name"); L.sz = outlines(S.szIdx, "#6f7f94", 1.4, "sz"); scene.primitives.add(L.sz); LB.sz = labels(S.szIdx, 250, 9000, 11, 500); },
  setVisible(on) { if (on) subzones.ensure().then(() => { if (L.sz) L.sz.show = subzones._on; if (LB.sz) LB.sz.show = subzones._on && labelsOn; }); if (L.sz) L.sz.show = on; if (LB.sz) LB.sz.show = on && labelsOn; },
  pick(picked, ground) {
    const id = picked?.id; if (id?.module === "areas" && id.kind === "sz") { const it = S.szIdx.find(x => x.name === id.key); if (it) return szCard(it); }
  },
  async search(q) { await subzones.ensure(); const s = q.toLowerCase(); return S.szIdx.filter(it => it.name.toLowerCase().includes(s)).slice(0, 6).map(it => ({ label: title(it.name), sub: `subzone · ${title(it.f.properties.planning_area)}`, lon: it.centroid[0], lat: it.centroid[1], height: 2200 })); },
  stats() { return { subzones: S.szIdx.length, loaded: S.sz ? 1 : 0 }; },
  destroy() { if (L.sz) scene.primitives.remove(L.sz); if (LB.sz) scene.primitives.remove(LB.sz); },
};
function szCard(it) {
  const p = it.f.properties; const pa = S.paIdx.find(x => x.name === p.planning_area);
  const card = pa ? paCard(pa, it, [["Subzone code", p.code]]) : { key: `sz:${it.name}`, title: title(it.name), subtitle: `${title(p.planning_area)} · ${title(p.region)}`, badges: [{ text: "official", kind: "official" }], rows: [["Subzone code", p.code]] };
  card.key = `sz:${it.name}`; card.title = title(it.name); card.subtitle = `Subzone of ${title(p.planning_area)} · ${title(p.region)}`;
  if (pa) card.html = `<p class="muted">Figures below are for the whole ${title(p.planning_area)} planning area; SingStat does not publish them per subzone in the tracker.</p>` + (card.html || "");
  card.actions = [{ label: "Fly over", run: () => { T.camera.mode("orbit"); flyToBbox(it.bbox, -55); } }];
  return card;
}
const landuse = {
  id: "landuse", parent: "areas", label: "Land use (Master Plan)", group: "City", defaultOn: false, provenance: "URA Master Plan 2019 land use (data.gov.sg), dissolved by class · 10 MB, loads on demand",
  legend: ["RESIDENTIAL", "COMMERCIAL", "BUSINESS 1", "BUSINESS 2", "BUSINESS PARK", "PARK", "OPEN SPACE", "EDUCATIONAL INSTITUTION", "HEALTH & MEDICAL CARE", "PLACE OF WORSHIP", "CIVIC & COMMUNITY INSTITUTION", "TRANSPORT FACILITIES", "PORT / AIRPORT", "UTILITY", "WATERBODY", "RESERVE SITE"].map(k => [cfg.landUse[k], title(k)]),
  async init() { },
  setVisible(on) { if (on) loadLanduse().then(() => { for (const p of L.lu) p.show = landuse._on; }).catch(() => {}); for (const p of L.lu) p.show = on; },
  pick(picked, ground) {
    const id = picked?.id; if (id?.module !== "areas" || id.kind !== "lu") return;
    const pa = ground ? locate(S.paIdx, ground.lon, ground.lat) : null; const sz = ground && S.szIdx.length ? locate(S.szIdx, ground.lon, ground.lat) : null;
    if (pa) return paCard(pa, sz, [["Land use here", title(id.key)]]);
    return { key: `lu:${id.key}`, title: `Land use: ${title(id.key)}`, badges: [{ text: "official", kind: "official" }], rows: [["Class", title(id.key)]], source: "URA Master Plan 2019 land use (data.gov.sg)" };
  },
  stats() { return { classes_drawn: L.lu.length, loaded: L.lu.length ? 1 : 0 }; },
  destroy() { for (const p of L.lu) scene.primitives.remove(p); L.lu = []; },
};

/* ---------- main module ---------- */
const areas = {
  id: "areas", label: "Planning areas", group: "City", defaultOn: true,
  provenance: "URA Master Plan 2019 planning areas (data.gov.sg) · figures from the tracker's Regions tab (SingStat GHS 2025, HDB resale)",
  legendKind: "line", legend: [["#8fa3bf", "Planning area"]],
  async init(_T) {
    T = _T; scene = T.scene;
    S.pa = await T.data.geojson("../geo/planning_areas.geojson"); S.paIdx = indexFeatures(S.pa, "name");
    S.regions = await T.data.geojson("../data/regions.json").catch(e => { console.info("[areas] regions.json not available:", e.message); return null; });
    L.pa = outlines(S.paIdx, "#8fa3bf", 2.2, "pa"); scene.primitives.add(L.pa);
    LB.pa = labels(S.paIdx, 1200, 24000, 13, 600);
    T.on("labels", on => { labelsOn = on; if (LB.pa) LB.pa.show = areas._on && on; if (LB.sz) LB.sz.show = subzones._on && on; });
    T.on("theme", recolourLabels);
    T.register(subzones); T.register(landuse);
  },
  setVisible(on) { if (L.pa) L.pa.show = on; if (LB.pa) LB.pa.show = on && labelsOn; },
  pick(picked, ground) {
    const id = picked?.id;
    if (id?.module === "areas" && (id.kind === "pa" || id.kind === "label")) { const it = S.paIdx.find(x => x.name === id.key); if (it) return paCard(it, ground && S.szIdx.length ? locate(S.szIdx, ground.lon, ground.lat) : null); }
    if (id?.module === "areas" && id.kind === "sz") return;                     // the subzones module answers
    if (id?.module && id.module !== "areas") return;                            // belongs to another module
    if (!picked && ground) { const it = locate(S.paIdx, ground.lon, ground.lat); if (it) return paCard(it, S.szIdx.length ? locate(S.szIdx, ground.lon, ground.lat) : null); }
  },
  search(q) { const s = q.toLowerCase(); return S.paIdx.filter(it => it.name.toLowerCase().includes(s)).slice(0, 6).map(it => ({ label: title(it.name), sub: `planning area · ${title(it.f.properties.region)}`, lon: it.centroid[0], lat: it.centroid[1], height: 6500 })); },
  locate: (lon, lat) => { const pa = locate(S.paIdx, lon, lat), sz = S.szIdx.length ? locate(S.szIdx, lon, lat) : null; return { planning_area: pa?.name || null, subzone: sz?.name || null, region: pa?.f.properties.region || null }; },
  stats() { return { planning_areas: S.paIdx.length, with_figures: S.regions ? Object.keys(S.regions.areas || S.regions || {}).length : 0, labels: LB.pa ? LB.pa.length : 0 }; },
  destroy() { if (L.pa) scene.primitives.remove(L.pa); if (LB.pa) scene.primitives.remove(LB.pa); },
};
export default areas;
