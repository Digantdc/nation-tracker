/* Singapore twin — Underground analysis (lane UG-tools). The analysis layer over the unified underground catalogue written by
   pipeline/twin/underground_compile.py (data/twin/underground/{structures,crossings,profiles,index}.json):
     1  crossing markers at every plan-view intersection / parallel run, coloured by vertical separation (< 5 m red, 5–15 m amber,
        > 15 m green; a parallel run is a short line), hover "DTL 3 m under CCL", card with both depths + a "List crossings" table;
     2  "Probe" — click the map in Underground mode: what lies below that point (60 m radius, +30 → −150 m, vertical stack diagram);
     3  depth profile per MRT / LRT line (chainage × depth: ground line, track curve, stations, portals) — control select or the
        "underground:profile" event;
     4  "Section here" — a vertical slice perpendicular to the camera heading (±150 m wide, ≥ 80 m deep, tubes at true diameter);
     5  rankings — deepest structures, longest tunnels, busiest crossing clusters (500 m cells).
   Honesty (CONTRACT §5): every depth is the structure's own and badged published / derived / interpolated / default / OSM layer; a
   separation is only as good as its weakest depth source (card badge APPROX whenever a default or interpolation is involved); a
   pair has NO claimed vertical order when crossings.json says so (known_order false + order_basis, underground_compile.py: both depths
   are defaults — line/kind default or OSM layer not anchored by a published order —, the two sit within 0.3 m, or a clearance conflict
   stayed unresolved; a published over/under relation orders a pair): it is titled "order unknown", drawn grey (2 m stick), sorted last
   and left out of the gap buckets — the same rule is applied here when the flag is missing; the
   ground is drawn flat (depths are metres below LOCAL ground); nothing here is a survey. Sources: URA Master Plan 2025 rail layer
   (data.gov.sg), LTA / operator / press publications, Wikipedia (CC BY-SA 4.0), Wikidata (CC0), OpenStreetMap (ODbL).
   Ground (TERRAIN CONTRACT 2026-12-25): crossing markers, probes, section frames and camera targets stand on T.geo.groundHeight — the
   bare-earth terrain grid when main.js serves one (T.terrain.bare === true; terrain.json model "bare-earth estimate"), nothing filtered
   on top of it. While the served grid is still the SRTM-type surface model they borrow the x-ray layer's own bare-earth estimate
   (underground.js api.ground) so they sit where the tubes are — markers built before that layer is ready stand on the surface and are
   re-seated when it reports ready — and the probe card says which ground was used. The SVG figures keep depths below local ground,
   ground drawn flat. Nothing here assumes which model the grid is.
   CONTRACT §4 module API + Additions (controls, stats, attribution). No per-frame work (no tick); markers drawn at every band. */
import cfg from "./config.js?v=5";
import { esc, fmtNum, distM, offsetM, clamp, pointInRing } from "./util.js?v=5";

const C = window.Cesium;
const ID = "underground_tools";
let T, scene, visible = false, probeOn = false, profileLine = "", listFilter = "all", lastCam = null, lastProbeT = 0;
const unsub = [];

/* data (loaded once in init) · primitives · counters · last analyses (redrawn on theme change, re-opened from their markers) */
const D = { ok: false, built: null, structures: [], byId: new Map(), crossings: [], byXid: new Map(), relations: [], profiles: { lines: {} }, index: null, sources: new Map(), defaults: {}, stations: [] };
const P = { points: null, sticks: null, probe: null, probePts: null, probeLabels: null, section: null, groundModel: null };   // groundModel = the ground the crossing markers were seated on
const stats = { crossings: 0, parallels: 0, relations: 0, published_matches: 0, order_unknown: 0, probes: 0, sections: 0, profiles: 0 };
const last = { probe: null, section: null, probeCard: null, sectionCard: null };

/* ---------- small helpers ---------- */
/* Ground (TERRAIN CONTRACT 2026-12-25) — the same ground the tubes hang from. "bare": the served grid is the bare-earth estimate
   (T.terrain.bare === true, or terrain.json's model word while a core without the flag serves one) → T.geo.groundHeight directly, no
   second filter. "xray": surface grid still served and the x-ray layer (underground.js) is ready → its bare-earth estimate (api.ground),
   so markers meet the tubes. "surface": surface grid served, x-ray layer not ready yet → T.geo.groundHeight (the surface; crossing markers
   are re-seated when the layer reports ready). "flat": no DEM → T.geo.groundHeight (0 on the ellipsoid). */
const bareGrid = () => { const t = T?.terrain; return !!t && (t.bare === true || /bare/i.test(String(t.meta?.model || t.model || ""))); };
const viewGround = () => { const f = viewLane()?.api?.ground; return typeof f === "function" ? f : null; };
const groundModel = () => bareGrid() ? "bare" : !T?.terrain ? "flat" : viewGround() ? "xray" : "surface";
const GROUND_WORDS = { bare: "bare-earth terrain grid", xray: "x-ray layer's bare-earth estimate of the surface DEM", surface: "DEM surface model — the x-ray layer's bare-earth estimate is not loaded yet", flat: "no DEM, flat" };
function gh(lon, lat) {
  try {
    if (groundModel() === "xray") { const h = viewGround()(lon, lat); if (Number.isFinite(h)) return h; }
    const h = T.geo?.groundHeight ? T.geo.groundHeight(lon, lat) : (T.terrain ? T.terrain.heightAt(lon, lat) : 0);
    return Number.isFinite(h) ? h : 0;
  } catch { return 0; }
}
const groundNote = () => { const t = T?.terrain; return `${GROUND_WORDS[groundModel()]}${t?.px_m ? `, ${num(t.px_m)} m cells` : ""}`; };
const pos = (lon, lat, h) => C.Cartesian3.fromDegrees(lon, lat, h);
const col = (hex, a = 1) => { const c = C.Color.fromCssColorString(hex); return a === 1 ? c : c.withAlpha(a); };
const num = (v, dp = 0) => fmtNum(v, dp) ?? "—";
const mm = (v, dp = 1) => (v === null || v === undefined || !Number.isFinite(+v)) ? "—" : `${fmtNum(v, dp)} m`;
const r1 = v => Math.round(v * 10) / 10;
const cut = (s, n) => { s = String(s ?? ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; };
const isParallel = x => x.type === "parallel" || x.kind === "parallel";
const compass = h => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round((((h % 360) + 360) % 360) / 45) % 8];
const noData = () => { T.ui.toast("Underground analysis: data not built yet (data/twin/underground/structures.json + crossings.json)", 4000); return null; };

/* separation classes (legend colours) */
const SEP = { tight: { c: "#e5484d", l: "< 5 m apart" }, close: { c: "#f0a832", l: "5–15 m apart" }, clear: { c: "#38c793", l: "> 15 m apart" }, unknown: { c: "#9aa3ad", l: "order or gap unknown" } };
const sepClass = s => (s === null || s === undefined || !Number.isFinite(+s)) ? "unknown" : s < 5 ? "tight" : s <= 15 ? "close" : "clear";
const sepColour = s => SEP[sepClass(s)].c;

/* kinds → label, colour, default diameter (m), rectangular section (width × height) */
const KIND = {
  rail_tunnel:     { l: "Rail tunnel",               c: "#9aa3ad", d: 5.8 },
  rail_station:    { l: "Station box",               c: "#c7ced6", d: 22,  rect: true, h: 9 },
  rail_depot:      { l: "Rail depot",                c: "#b8c0c8", d: 40,  rect: true, h: 10 },
  future_rail:     { l: "Future rail tunnel",        c: "#94a3b8", d: 5.8 },
  road_tunnel:     { l: "Road tunnel",               c: "#5b6270", d: 12,  rect: true, h: 5.5 },
  pedestrian_link: { l: "Pedestrian link",           c: "#22d3ee", d: 4,   rect: true, h: 3 },
  sewer_tunnel:    { l: "Sewer tunnel (DTSS)",       c: "#8b5a2b", d: 6 },
  cable_tunnel:    { l: "Cable tunnel / cable",      c: "#e6c229", d: 6 },
  water_tunnel:    { l: "Water tunnel / culvert",    c: "#2e86de", d: 2.4 },
  utility_tunnel:  { l: "Utility tunnel / pipeline", c: "#1abc9c", d: 8,   rect: true, h: 4 },
  gas:             { l: "Gas pipeline",              c: "#f39c12", d: 1.6 },
  cavern:          { l: "Cavern",                    c: "#a855f7", d: 40,  rect: true, h: 20 },
  shaft:           { l: "Shaft",                     c: "#e6c229", d: 6 },
  other:           { l: "Other structure",           c: "#9aa3ad", d: 3 },
};
const LINE_COLOURS = { NSL: "#D42E12", EWL: "#009645", "EWL-CG": "#009645", NEL: "#9900AA", CCL: "#FA9E0D", DTL: "#005EC4", TEL: "#9D5B25", JRL: "#0099AA", CRL: "#97C616", RTS: "#87CEFA", BPLRT: "#748477", SKLRT: "#748477", PGLRT: "#748477" };
const RAIL_KINDS = new Set(["rail_tunnel", "rail_station", "rail_depot", "future_rail"]);
const TUNNEL_KINDS = new Set(["rail_tunnel", "future_rail", "road_tunnel", "sewer_tunnel", "cable_tunnel", "water_tunnel", "utility_tunnel", "gas", "pedestrian_link"]);
const BELOW_KINDS = new Set([...TUNNEL_KINDS, "rail_station", "rail_depot", "cavern", "shaft"]);
const kindOf = s => KIND[s?.kind] || KIND.other;
const lineColour = code => D.profiles.lines[code]?.colour || LINE_COLOURS[code] || LINE_COLOURS[String(code || "").split("-")[0]] || "#9aa3ad";
const colourOf = s => RAIL_KINDS.has(s?.kind) && s.line ? lineColour(s.line) : kindOf(s).c;
const diamOf = s => s?.diameter_m || s?.width_m || kindOf(s).d || 4;

/* depth-source badges: every depth says where it comes from (CONTRACT §5) */
const SRC = {
  published:    { text: "published",    kind: "",       title: "a published figure (operator, LTA, press or encyclopaedia — see sources)" },
  derived:      { text: "derived",      kind: "",       title: "derived from the levels of the tunnels on both sides" },
  interpolated: { text: "interpolated", kind: "approx", title: "interpolated between published depths — not measured" },
  default:      { text: "default",      kind: "approx", title: "the line / kind default depth — no published figure" },
  osm_layer:    { text: "OSM layer",    kind: "osm",    title: "depth from the OpenStreetMap layer tag" },
  surface:      { text: "surface",      kind: "",       title: "at or above ground" },
};
const srcBadge = src => T.ui.badges([SRC[src] || { text: src || "unknown", kind: "approx", title: "depth source not stated" }]);
const isApproxSrc = src => !src || src === "default" || src === "interpolated";
/* vertical order of a pair (BROWSER_FINDINGS #2 / #10, J-09): crossings.json known_order + order_basis (underground_compile.py
   _order_basis / mark_unresolved) rule when the compiler wrote them; the same rule is applied here when they are missing: a published
   over/under relation orders the pair; two weak depths (line/kind default or OSM layer, not derived from a published order) carry no
   order; two depths within 0.3 m are one level; a pair the clearance pass left overlapping is unresolved. Unknown = grey marker, "order
   unknown" title, listed last, outside the gap buckets. Set on every crossing in load(). */
const SAME_LEVEL_M = 0.3;
const isWeak = s => (!s?.depth_source || s.depth_source === "default" || s.depth_source === "osm_layer") && s?.level_basis !== "derived" && !s?.anchors;
const pubRel = x => /^a (over|under) b$/.test(String(x.published?.relation || "")) ? x.published : null;
function orderOf(x, a, b) {                                                   // → { known, basis }
  if (typeof x.known_order === "boolean") return { known: x.known_order, basis: x.order_basis || (x.known_order ? "" : "the catalogue marks this pair unresolved") };
  if (x.order === "unknown") return { known: false, basis: x.order_basis || "the catalogue marks this pair unresolved" };
  if (x.clearance_unresolved && Number.isFinite(+x.separation_m) && x.separation_m < 0.5) return { known: false, basis: "clearance unresolved: the envelopes overlap and neither structure could move — the drawn gap is not an order" };
  const p = pubRel(x);
  if (p) return { known: true, basis: `published relation ${p.id || ""}`.trim() + (p.agrees_with_model === false ? " (the drawn order disagrees — the relation is the truth)" : "") };
  if (isWeak(a) && isWeak(b)) return { known: false, basis: "both depths are defaults (line/kind default or OSM layer): the vertical order is unknown, not a 0 m gap" };
  if (Number.isFinite(+x.separation_m) && x.separation_m < SAME_LEVEL_M) return { known: false, basis: "same level within 0.3 m — order undetermined" };
  return { known: true, basis: isWeak(a) || isWeak(b) ? "one depth founded (published/interpolated/derived level), the other a default: order likely, gap approximate" : "both depths founded (published/interpolated)" };
}
const whyShort = x => String(x.orderBasis || "order unknown").split(/:| — /)[0];     // the clause before the explanation, for titles and tips
const aboveOf = x => x.published?.above === "a" || x.published?.above === "b" ? x.published.above : x.above;   // a published relation's side wins over the drawn one
const xClass = x => x.orderKnown === false ? "unknown" : sepClass(x.separation_m);
const xColour = x => SEP[xClass(x)].c;

/* ---------- names ---------- */
function stationName(s) { const m = /^(.*?) station(?:\s*·\s*.*?\((\w+)\))?/i.exec(s?.name || ""); return m ? `${m[1]}${m[2] ? ` (${m[2]})` : ""}` : cut(s?.name, 30); }
/* the shortest handle for tips and titles: "DTL", "CRL (future)", "KPE", a short name or the kind */
function handle(s) {
  if (!s) return "?";
  if (s.kind === "rail_station") return stationName(s);
  if (s.line) return s.kind === "future_rail" ? `${s.line} (future)` : s.line;
  if (s.ref) return s.ref;
  const n = String(s.name || ""); return n.length <= 28 ? n : kindOf(s).l;
}
function shortName(s, max = 46) {
  if (!s) return "?";
  if (s.kind === "rail_tunnel" || s.kind === "future_rail") {
    const st = Array.isArray(s.stations) && s.stations.length ? s.stations.join(" – ") : null;
    if (st) return cut(`${s.line || "rail"} ${st}${s.bore && s.bore !== "single" ? ` · bore ${s.bore}` : ""}`, max);
  }
  if (s.kind === "rail_station") return cut(`${stationName(s)}${s.line ? ` · ${s.line}` : ""}`, max);
  let n = String(s.name || s.id); const i = n.indexOf(" ("); if (i > 10) n = n.slice(0, i); return cut(n, max);
}
function sourceLinks(list) {
  const items = (list || []).map(u => { const known = D.sources.get(u); const url = known?.url || (/^https?:/.test(u) ? u : null); const label = known?.title || (url ? url.replace(/^https?:\/\/(www\.)?/, "").slice(0, 60) : u); return { url, label, licence: known?.licence }; });
  if (!items.length) return "";
  return `<ul class="src-list ugt-src">${items.map(i => `<li>${i.url ? `<a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.label)}</a>` : esc(i.label)}${i.licence ? ` <span class="s">(${esc(i.licence)})</span>` : /wikipedia\.org/.test(i.url || "") ? ` <span class="s">(CC BY-SA 4.0)</span>` : /wikidata\.org/.test(i.url || "") ? ` <span class="s">(CC0)</span>` : ""}</li>`).join("")}</ul>`;
}

/* ---------- geometry (local metric: equirectangular about the query point) ---------- */
const M_LAT = 110574, mLon = lat => 111320 * Math.cos(lat * Math.PI / 180);
/* nearest point of a structure to (lon,lat): {d metres, depth at that point, lon, lat, brg (segment bearing)} */
function nearest(s, lon, lat) {
  const cs = s?.coords; if (!cs?.length) return null;
  const k = mLon(lat), X = c => (c[0] - lon) * k, Y = c => (c[1] - lat) * M_LAT;
  if (s.geometry === "point" || cs.length === 1) return { d: Math.hypot(X(cs[0]), Y(cs[0])), depth: cs[0][2] ?? 0, lon: cs[0][0], lat: cs[0][1], brg: null };
  if (s.geometry === "polygon" && pointInRing(lon, lat, cs)) return { d: 0, depth: cs[0][2] ?? 0, lon, lat, brg: null };
  let best = null;
  for (let i = 1; i < cs.length; i++) {
    const ax = X(cs[i - 1]), ay = Y(cs[i - 1]), bx = X(cs[i]), by = Y(cs[i]), dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
    const t = L2 > 0 ? clamp(-(ax * dx + ay * dy) / L2, 0, 1) : 0, qx = ax + t * dx, qy = ay + t * dy, d = Math.hypot(qx, qy);
    if (!best || d < best.d) { const da = cs[i - 1][2] ?? 0, db = cs[i][2] ?? 0; best = { d, depth: da + (db - da) * t, lon: lon + qx / k, lat: lat + qy / M_LAT, brg: (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360 }; }
  }
  return best;
}
function lengthOf(s) { if (s._len != null) return s._len; let L = 0; const cs = s.coords || []; if (s.geometry !== "point") for (let i = 1; i < cs.length; i++) L += distM(cs[i - 1][0], cs[i - 1][1], cs[i][0], cs[i][1]); return (s._len = L); }
function deepestVertex(s) { let best = null; for (const c of s.coords || []) if (!best || (c[2] ?? 0) < best[2]) best = [c[0], c[1], c[2] ?? 0]; return best; }
/* candidate structure ids around a point from index.json (0.005° cells); every structure when the index is missing */
function candidates(lon, lat, rM) {
  const ix = D.index, out = new Set();
  if (!ix) { for (const s of D.structures) out.add(s.id); return out; }
  const [o0, o1] = ix.o, cell = ix.cell, dLon = rM / mLon(lat), dLat = rM / M_LAT;
  const tx0 = Math.floor((lon - dLon - o0) / cell), tx1 = Math.floor((lon + dLon - o0) / cell), ty0 = Math.floor((lat - dLat - o1) / cell), ty1 = Math.floor((lat + dLat - o1) / cell);
  for (let tx = tx0; tx <= tx1; tx++) for (let ty = ty0; ty <= ty1; ty++) { const ids = ix.cells[`${tx}_${ty}`]; if (ids) for (const id of ids) out.add(id); }
  return out;
}
function bboxNear(s, lon, lat, rM) { const b = s._bb, dLon = rM / mLon(lat), dLat = rM / M_LAT; return !(b[0] > lon + dLon || b[2] < lon - dLon || b[1] > lat + dLat || b[3] < lat - dLat); }
/* every structure whose alignment passes within rM metres (plan) of the point, with its depth there */
function structuresNear(lon, lat, rM) {
  const hits = [];
  for (const id of candidates(lon, lat, rM)) { const s = D.byId.get(id); if (!s || !bboxNear(s, lon, lat, rM)) continue; const q = nearest(s, lon, lat); if (q && q.d <= rM) hits.push({ s, ...q }); }
  return hits;
}
const bearingAt = (s, lon, lat) => nearest(s, lon, lat)?.brg ?? null;
function nearestStation(lon, lat) { let best = null, bd = Infinity; for (const st of D.stations) { const d = distM(lon, lat, st.lon, st.lat); if (d < bd) { bd = d; best = st; } } return best ? { ...best, d: bd } : null; }
function cell500(lon, lat) { const k = mLon(lat); return `${Math.floor((lon - 103.55) * k / 500)}_${Math.floor((lat - 1.10) * M_LAT / 500)}`; }

/* vertical plane through (lon,lat) perpendicular to headingDeg: structures that pierce it within ±half m, station boxes it cuts,
   tunnels that run along it within tol m. Items: {s, type:"cross"|"box"|"span"|"point", along, depth, a1, a2, oblique} */
function collectSection(lon, lat, headingDeg, half = 150, tol = 25) {
  const hr = headingDeg * Math.PI / 180, nx = Math.sin(hr), ny = Math.cos(hr), ux = Math.cos(hr), uy = -Math.sin(hr);   // n = view direction, u = right
  const k = mLon(lat), X = c => (c[0] - lon) * k, Y = c => (c[1] - lat) * M_LAT;
  const along = (px, py) => px * ux + py * uy, off = (px, py) => px * nx + py * ny;
  const items = [], r = Math.hypot(half, tol) + 10;
  for (const id of candidates(lon, lat, r)) {
    const s = D.byId.get(id); if (!s || !bboxNear(s, lon, lat, r)) continue; const cs = s.coords; if (!cs?.length) continue;
    if (s.geometry === "point" || cs.length === 1) { const px = X(cs[0]), py = Y(cs[0]), a = along(px, py); if (Math.abs(off(px, py)) <= tol && Math.abs(a) <= half) items.push({ s, type: "point", along: a, depth: cs[0][2] ?? 0 }); continue; }
    const xs = []; let aMin = Infinity, aMax = -Infinity, nearA = Infinity, nearDepth = 0;
    for (const c of cs) { const px = X(c), py = Y(c), a = along(px, py), o = off(px, py); if (Math.abs(o) <= tol) { aMin = Math.min(aMin, a); aMax = Math.max(aMax, a); if (Math.abs(a) < nearA) { nearA = Math.abs(a); nearDepth = c[2] ?? 0; } } }
    for (let i = 1; i < cs.length; i++) {
      const p = cs[i - 1], q = cs[i], px = X(p), py = Y(p), qx = X(q), qy = Y(q), op = off(px, py), oq = off(qx, qy);
      if (!((op <= 0 && oq > 0) || (op > 0 && oq <= 0))) continue;
      const t = op / (op - oq), a = along(px, py) * (1 - t) + along(qx, qy) * t; if (Math.abs(a) > half) continue;
      const L = Math.hypot(qx - px, qy - py) || 1, cosv = Math.abs(((qx - px) * nx + (qy - py) * ny) / L);   // 1 = crosses square-on, 0 = runs along the plane
      xs.push({ a, depth: (p[2] ?? 0) + ((q[2] ?? 0) - (p[2] ?? 0)) * t, oblique: cosv < 0.5 });
    }
    if (s.geometry === "polygon" && xs.length >= 2) { xs.sort((u, v) => u.a - v.a); for (let i = 0; i + 1 < xs.length; i += 2) items.push({ s, type: "box", a1: xs[i].a, a2: xs[i + 1].a, depth: xs[i].depth }); }
    else if (xs.length) for (const c of xs) items.push({ s, type: "cross", along: c.a, depth: c.depth, oblique: c.oblique });
    else if (aMin !== Infinity) { const a1 = clamp(aMin, -half, half), a2 = clamp(aMax, -half, half); if (a2 - a1 >= 5) items.push({ s, type: "span", a1, a2, depth: nearDepth }); }
  }
  items.sort((p, q) => q.depth - p.depth || (p.along ?? p.a1 ?? 0) - (q.along ?? q.a1 ?? 0));
  return items;
}

/* ---------- load ---------- */
function load(S, X, Pf, I) {
  D.ok = true; D.built = S.built || X.built || null; D.defaults = S.defaults || {};
  for (const src of S.sources || []) if (src?.id) D.sources.set(src.id, src);
  D.structures = Array.isArray(S.structures) ? S.structures.filter(s => s && s.id) : [];
  for (const s of D.structures) {
    const cs = Array.isArray(s.coords) ? s.coords : []; s.coords = cs;
    let w = Infinity, so = Infinity, e = -Infinity, n = -Infinity, dmin = Infinity, dmax = -Infinity;
    for (const c of cs) { if (c[0] < w) w = c[0]; if (c[0] > e) e = c[0]; if (c[1] < so) so = c[1]; if (c[1] > n) n = c[1]; const d = c[2] ?? 0; if (d < dmin) dmin = d; if (d > dmax) dmax = d; }
    s._bb = [w, so, e, n]; s._dmin = cs.length ? dmin : 0; s._dmax = cs.length ? dmax : 0; s._len = null; D.byId.set(s.id, s);
    if (s.kind === "rail_station" && cs.length) { let sx = 0, sy = 0; for (const c of cs) { sx += c[0]; sy += c[1]; } D.stations.push({ id: s.id, name: stationName(s), line: s.line, lon: sx / cs.length, lat: sy / cs.length, depth: s._dmin, src: s.depth_source }); }
  }
  D.crossings = (Array.isArray(X.crossings) ? X.crossings : []).filter(x => x && x.id && x.a && x.b && Number.isFinite(+x.lon) && Number.isFinite(+x.lat));
  for (const x of D.crossings) {
    const a = D.byId.get(x.a), b = D.byId.get(x.b);
    if (!Array.isArray(x.lines)) x.lines = [a?.line ?? null, b?.line ?? null];
    if (!Array.isArray(x.kinds)) x.kinds = [a?.kind ?? "other", b?.kind ?? "other"];
    if (!Array.isArray(x.names)) x.names = [a?.name ?? x.a, b?.name ?? x.b];
    if (x.separation_m == null && Number.isFinite(x.depth_a) && Number.isFinite(x.depth_b)) x.separation_m = Math.abs(x.depth_a - x.depth_b);
    if (!x.above && Number.isFinite(x.depth_a) && Number.isFinite(x.depth_b)) x.above = x.depth_a >= x.depth_b ? "a" : "b";
    const o = orderOf(x, a, b); x.orderKnown = o.known; x.orderBasis = o.basis; x.orderWhy = o.known ? "" : whyShort(x);
    D.byXid.set(x.id, x);
  }
  D.relations = Array.isArray(X.published_relations) ? X.published_relations : Array.isArray(X.relations) ? X.relations : [];
  D.profiles = Pf && Pf.lines ? Pf : { lines: {} }; D.index = I && I.cells && Array.isArray(I.o) && I.cell ? I : null;
  stats.parallels = D.crossings.filter(isParallel).length; stats.crossings = D.crossings.length - stats.parallels;
  stats.relations = D.relations.length; stats.published_matches = D.crossings.filter(x => x.published).length;
  stats.order_unknown = D.crossings.filter(x => x.orderKnown === false).length;
}

/* ---------- crossing markers (one PointPrimitiveCollection + one Primitive of vertical "gap" sticks / parallel bars) ---------- */
function relWord(x) { return isParallel(x) ? "beside" : aboveOf(x) === "a" ? "over" : "under"; }
function titleOf(x) {
  const a = D.byId.get(x.a), b = D.byId.get(x.b), sep = x.separation_m;
  if (x.orderKnown === false) return isParallel(x) ? `${handle(a)} beside ${handle(b)} — gap unknown (${x.orderWhy})` : `${handle(a)} and ${handle(b)} — order unknown (${x.orderWhy})`;
  return `${handle(a)} ${num(sep, sep < 10 ? 1 : 0)} m ${relWord(x)} ${handle(b)}`;
}
function tipOf(x) { const a = D.byId.get(x.a), b = D.byId.get(x.b); const approx = isApproxSrc(a?.depth_source) || isApproxSrc(b?.depth_source); return `${titleOf(x)}${isParallel(x) ? ` · side by side ${num(x.length_m)} m` : ""}${approx ? " · approx" : ""}`; }
function lineInstance(positions, hex, width, id) {
  return new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions, width, vertexFormat: C.PolylineColorAppearance.VERTEX_FORMAT, arcType: C.ArcType.NONE }), attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col(hex)) }, id });
}
function buildCrossings() {
  P.points = new C.PointPrimitiveCollection(); P.points.show = false; P.groundModel = groundModel();
  const inst = [];
  for (const x of D.crossings) {
    const g = gh(x.lon, x.lat), da = Number.isFinite(x.depth_a) ? x.depth_a : -20, db = Number.isFinite(x.depth_b) ? x.depth_b : -20, mid = (da + db) / 2, hex = xColour(x);
    const id = { module: ID, kind: "crossing", key: x.id, tip: tipOf(x) };
    try {
      if (isParallel(x)) {
        const brg = bearingAt(D.byId.get(x.a), x.lon, x.lat) ?? 0, half = clamp((x.length_m || 300) / 2, 40, 150);
        const [l1, b1] = offsetM(x.lon, x.lat, brg, -half), [l2, b2] = offsetM(x.lon, x.lat, brg, half);
        inst.push(lineInstance([pos(l1, b1, g + mid), pos(l2, b2, g + mid)], hex, 6, id));
      } else {
        let top = Math.max(da, db), bot = Math.min(da, db); if (x.orderKnown === false || top - bot < 0.6) { top = mid + 1; bot = mid - 1; }      // a 2 m stick (grey) when no order is claimed
        inst.push(lineInstance([pos(x.lon, x.lat, g + top), pos(x.lon, x.lat, g + bot)], hex, 3, id));
      }
    } catch (e) { console.warn("[underground_tools] marker skipped", x.id, e.message); }
    P.points.add({ position: pos(x.lon, x.lat, g + mid), color: col(hex), pixelSize: isParallel(x) ? 7 : 9, outlineColor: C.Color.BLACK.withAlpha(0.55), outlineWidth: 1.5,
      disableDepthTestDistance: Number.POSITIVE_INFINITY, scaleByDistance: new C.NearFarScalar(400, 1.15, 16000, 0.5), id });
  }
  if (inst.length) { P.sticks = new C.Primitive({ geometryInstances: inst, appearance: new C.PolylineColorAppearance({ translucent: false }), asynchronous: true, allowPicking: true, show: false }); scene.primitives.add(P.sticks); }
  scene.primitives.add(P.points);
}
/* The ground under the markers changed (the x-ray layer's bare-earth estimate became available while a surface grid is served): re-seat them. */
function rebuildCrossings() {
  for (const p of [P.points, P.sticks]) if (p) { try { scene.primitives.remove(p); } catch {} }
  P.points = P.sticks = null; buildCrossings(); applyVisibility();
}
function applyVisibility() {
  const on = visible && !!T.state.underground;
  if (P.points) P.points.show = on; if (P.sticks) P.sticks.show = on;
  for (const p of [P.probe, P.probePts, P.probeLabels, P.section]) if (p) p.show = visible;
}

/* ---------- camera helpers ---------- */
function lookAt(lon, lat, depth, { distance = 240, heading, pitch = -28 } = {}) {
  if (T.state.mode !== "underground") T.camera.mode("underground");
  T.camera.lookAtTarget(lon, lat, gh(lon, lat) + Math.min(depth ?? -10, 0), { distance, heading: heading ?? (lastCam?.heading ?? 30), pitch });
}
function lookAtCrossing(x) { const brg = bearingAt(D.byId.get(x.a), x.lon, x.lat) ?? 0; lookAt(x.lon, x.lat, ((x.depth_a ?? -20) + (x.depth_b ?? -20)) / 2, { distance: 200, pitch: -22, heading: (brg + 75) % 360 }); }
/* the Underground x-ray layer (underground.js) owns the structures: it listens to "underground:lookat" / "underground:card" (id) */
const viewLane = () => { const ug = T.modules.get("underground"); return ug && ug._ready && !ug._failed ? ug : null; };
function lookAtStructure(s) {
  if (T.state.mode !== "underground") T.camera.mode("underground");
  if (viewLane()) { T.emit("underground:lookat", s.id); return; }
  const q = s.coords[Math.floor(s.coords.length / 2)]; if (!q) return; lookAt(q[0], q[1], Math.min(q[2] ?? 0, -2), { distance: s.geometry === "line" ? 520 : 260 });
}

/* ---------- inline SVG figures (CSS tokens of the page; no external styles) ---------- */
const svgOpen = (w, h) => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="100%" style="display:block;max-width:100%;height:auto;font:10.5px system-ui,-apple-system,'Segoe UI',sans-serif">`;
const outlineStyle = approx => approx ? "stroke:var(--amber);stroke-dasharray:3 2;stroke-width:1.2" : "stroke:#fff;stroke-width:1.1";
function soilAndTicks(L, plotW, y, deepest, step, labelGround = "ground") {
  let s = `<rect x="${L}" y="${y(0)}" width="${plotW}" height="${r1(y(deepest) - y(0))}" style="fill:var(--panel2);opacity:.9"/>`;
  for (let d = -step; d >= deepest; d -= step) s += `<line x1="${L}" x2="${L + plotW}" y1="${y(d)}" y2="${y(d)}" style="stroke:var(--line);stroke-width:.6"/><text x="${L - 5}" y="${r1(y(d) + 3.5)}" text-anchor="end" style="fill:var(--dim)">${d}</text>`;
  s += `<line x1="${L}" x2="${L + plotW}" y1="${y(0)}" y2="${y(0)}" style="stroke:var(--text);stroke-width:1.2"/><text x="${L - 5}" y="${r1(y(0) + 3.5)}" text-anchor="end" style="fill:var(--text);font-weight:600">${labelGround}</text>`;
  return s;
}
/* the probe's borehole log: depth down, distance from the probe across; numbered markers sized by diameter */
function stackSvg(items, width = 336) {
  const L = 46, R = 10, TOP = 30, BOT = 16, plotW = width - L - R;
  const deepest = Math.min(-12, ...items.map(i => i.depth - (i.diam || 4) / 2)) - 3, range = -deepest, sc = clamp(250 / range, 1.4, 7), H = r1(TOP + range * sc + BOT);
  const y = d => r1(TOP + (-d) * sc), x = dist => r1(L + 16 + clamp(dist, 0, 60) / 60 * (plotW - 32)), step = range > 80 ? 20 : range > 40 ? 10 : 5;
  let s = svgOpen(width, H) + soilAndTicks(L, plotW, y, deepest, step);
  s += `<line x1="${x(0)}" x2="${x(0)}" y1="${TOP - 14}" y2="${H - BOT + 4}" style="stroke:var(--text);stroke-width:1;stroke-dasharray:4 3"/><text x="${x(0)}" y="${TOP - 17}" text-anchor="middle" style="fill:var(--text);font-weight:600">probe</text>`;
  s += `<text x="${L + plotW}" y="${TOP - 17}" text-anchor="end" style="fill:var(--dim)">→ metres from the probe (0–60)</text>`;
  for (const it of items) {
    const cx = x(it.dist), cy = y(it.depth), r = Math.max(4.5, (it.diam || 4) / 2 * sc), st = outlineStyle(isApproxSrc(it.src));
    s += it.rect ? `<rect x="${r1(cx - r)}" y="${r1(cy - Math.max(3, r * 0.5))}" width="${r1(2 * r)}" height="${r1(Math.max(6, r))}" rx="1.5" style="fill:${it.colour};fill-opacity:.9;${st}"/>`
                 : `<circle cx="${cx}" cy="${cy}" r="${r1(r)}" style="fill:${it.colour};fill-opacity:.9;${st}"/>`;
    s += `<text x="${r1(cx + r + 3)}" y="${r1(cy + 3.5)}" style="fill:var(--text);font-weight:700">${it.n}</text>`;
  }
  s += "</svg>";
  return `<div class="ugt-fig">${s}<div class="ugt-key">marker size = diameter · white outline = published, derived or OSM depth · <span style="color:var(--amber)">dashed amber</span> = default or interpolated · depths are metres below local ground (ground drawn flat)</div></div>`;
}
/* two tubes of a crossing at their depths (stacked at one spot; side by side for a parallel run) with the gap arrow */
function pairSvg(a, b, x) {
  const W = 336, L = 46, R = 12, TOP = 26, BOT = 16, par = isParallel(x), dA = x.depth_a ?? -20, dB = x.depth_b ?? -20, rA = diamOf(a) / 2, rB = diamOf(b) / 2;
  const deepest = Math.min(dA - rA, dB - rB, -12) - 4, range = -deepest, sc = clamp(190 / range, 1.5, 6), H = r1(TOP + range * sc + BOT);
  const y = d => r1(TOP + (-d) * sc), cx = L + (W - L - R) / 2 - 30, gap = par ? Math.max(x.min_plan_gap_m ?? 10, rA + rB + 1.5) : 0, xA = r1(cx - gap * sc / 2), xB = r1(cx + gap * sc / 2);
  const step = range > 80 ? 20 : range > 40 ? 10 : 5;
  let s = svgOpen(W, H) + soilAndTicks(L, W - L - R, y, deepest, step);
  const tube = (st, X, d, rr) => { const k = kindOf(st), c = colourOf(st), o = outlineStyle(isApproxSrc(st?.depth_source)), r = Math.max(4, rr * sc);
    return k.rect ? `<rect x="${r1(X - r)}" y="${r1(y(d) - Math.max(3, (st?.height_m || k.h || rr) * sc / 2))}" width="${r1(2 * r)}" height="${r1(Math.max(6, (st?.height_m || k.h || rr) * sc))}" rx="1.5" style="fill:${c};fill-opacity:.9;${o}"/>` : `<circle cx="${X}" cy="${y(d)}" r="${r1(r)}" style="fill:${c};fill-opacity:.9;${o}"/>`; };
  s += tube(a, xA, dA, rA) + tube(b, xB, dB, rB);
  const lab = (st, X, d, anchor) => `<text x="${r1(X + (anchor === "end" ? -1 : 1) * (Math.max(4, diamOf(st) / 2 * sc) + 6))}" y="${r1(y(d) + 3.5)}" text-anchor="${anchor}" style="fill:var(--text);font-weight:600">${esc(handle(st))} ${esc(mm(d))}</text>`;
  s += lab(a, xA, dA, "end") + lab(b, xB, dB, "start");
  const gx = W - R - 26, y1 = Math.min(y(dA), y(dB)), y2 = Math.max(y(dA), y(dB)), gc = xColour(x), unknown = x.orderKnown === false;
  if (y2 - y1 > 2) s += `<line x1="${gx}" x2="${gx}" y1="${y1}" y2="${y2}" style="stroke:${gc};stroke-width:2${unknown ? ";stroke-dasharray:3 3" : ""}"/><line x1="${gx - 5}" x2="${gx + 5}" y1="${y1}" y2="${y1}" style="stroke:${gc};stroke-width:2"/><line x1="${gx - 5}" x2="${gx + 5}" y1="${y2}" y2="${y2}" style="stroke:${gc};stroke-width:2"/>`;
  s += unknown ? `<text x="${W - R}" y="${r1(y1 - 6)}" text-anchor="end" style="fill:${gc};font-weight:700">order unknown</text>`
               : `<text x="${gx}" y="${r1(y1 - 6)}" text-anchor="middle" style="fill:${gc};font-weight:700">Δ ${esc(mm(x.separation_m))}</text>`;
  if (par) s += `<text x="${cx}" y="${H - 3}" text-anchor="middle" style="fill:var(--dim)">plan gap ${esc(mm(x.min_plan_gap_m))} for ${num(x.length_m)} m</text>`;
  s += "</svg>";
  return `<div class="ugt-fig">${s}<div class="ugt-key">centre-to-centre depths at the crossing · tube size = diameter · <span style="color:var(--amber)">dashed amber</span> outline = default or interpolated depth${x.orderKnown === false ? " · grey dashed gap = no vertical order claimed" : ""}</div></div>`;
}
/* longitudinal profile of one line: chainage across, depth down (viaducts above the ground line), stations and portals */
function profileSvg(L) {
  const S = Array.isArray(L.samples) ? L.samples : [], st = Array.isArray(L.stations) ? L.stations : [];
  if (S.length < 2) return `<p class="muted">No alignment samples for this line.</p>`;
  const len = L.length_m || S[S.length - 1][0] || 1, W = Math.max(640, st.length * 66), H = 272, LM = 42, RM = 18, TOP = 36, BOT = 86;
  const ds = S.map(p => +p[1] || 0), dMin = Math.min(-40, ...ds) - 6, dMax = Math.max(14, ...ds) + 4;
  const x = ch => r1(LM + (ch || 0) / len * (W - LM - RM)), y = d => r1(TOP + (dMax - d) / (dMax - dMin) * (H - TOP - BOT)), colour = L.colour || lineColour(L.line);
  let s = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" style="display:block;font:10px system-ui,-apple-system,'Segoe UI',sans-serif">`;
  s += `<rect x="${LM}" y="${y(0)}" width="${W - LM - RM}" height="${r1(y(dMin) - y(0))}" style="fill:var(--panel2);opacity:.9"/>`;
  for (let d = Math.floor(dMax / 10) * 10; d >= dMin; d -= 10) { if (d === 0) continue; s += `<line x1="${LM}" x2="${W - RM}" y1="${y(d)}" y2="${y(d)}" style="stroke:var(--line);stroke-width:.6"/><text x="${LM - 5}" y="${r1(y(d) + 3.5)}" text-anchor="end" style="fill:var(--dim)">${d > 0 ? "+" + d : d}</text>`; }
  s += `<line x1="${LM}" x2="${W - RM}" y1="${y(0)}" y2="${y(0)}" style="stroke:var(--text);stroke-width:1.2"/><text x="${LM - 5}" y="${r1(y(0) + 3.5)}" text-anchor="end" style="fill:var(--text);font-weight:600">0</text>`;
  s += `<text x="${LM}" y="${TOP - 24}" style="fill:var(--muted)">metres above (+) / below (−) local ground · ground drawn flat · ${num(len / 1000, 1)} km</text>`;
  let flip = 0;
  for (let i = 1; i < S.length; i++) if (S[i][4] !== S[i - 1][4] && (S[i][4] === "underground" || S[i - 1][4] === "underground")) { const px = x(S[i][0]); s += `<line x1="${px}" x2="${px}" y1="${TOP - 4}" y2="${y(0)}" style="stroke:var(--amber);stroke-width:1;stroke-dasharray:3 3"/><text x="${px}" y="${TOP - 7 - (flip++ % 2) * 9}" text-anchor="middle" style="fill:var(--amber)">portal</text>`; }
  s += `<path d="${S.map((p, i) => `${i ? "L" : "M"}${x(p[0])} ${y(p[1])}`).join("")}" style="fill:none;stroke:${colour};stroke-width:2.4;stroke-linejoin:round"/>`;
  for (const t of st) {
    const cx = x(t.chainage_m), cy = y(t.depth_m ?? 0), src = t.depth_source, under = t.ground_level === "underground", filled = under && !isApproxSrc(src) && src !== "surface";
    s += `<line x1="${cx}" x2="${cx}" y1="${cy}" y2="${H - BOT + 6}" style="stroke:var(--line);stroke-width:.6"/>`;
    s += under ? `<circle cx="${cx}" cy="${cy}" r="4.2" style="fill:${filled ? colour : "var(--panel)"};stroke:${colour};stroke-width:1.6${filled ? "" : ";stroke-dasharray:2 1.5"}"><title>${esc(t.name)} · ${esc(mm(t.depth_m))} · ${esc(src || "source not stated")}${t.stacked ? " · stacked platforms" : ""}</title></circle>`
               : `<rect x="${r1(cx - 3.5)}" y="${r1(cy - 3.5)}" width="7" height="7" style="fill:${colour};opacity:.75"><title>${esc(t.name)} · ${t.ground_level === "elevated" ? "elevated viaduct" : "at grade"}</title></rect>`;
    s += `<text transform="translate(${r1(cx + 3)},${H - BOT + 10}) rotate(-52)" text-anchor="end" style="fill:var(--${under ? "text" : "muted"})">${esc(cut(t.name, 22))}</text>`;
  }
  s += "</svg>";
  return `<div class="ugt-scroll">${s}</div><div class="ugt-key">● published or derived platform depth · ◌ default / interpolated (dashed) · ■ elevated or at grade · <span style="color:var(--amber)">portal</span> = the track enters or leaves the ground · track depth between stations is interpolated · scroll sideways for the whole line</div>`;
}
/* the cross-section slice: left/right of the camera centre across, depth down, true scale */
function sectionSvg(items, half = 150) {
  const W = 680, LM = 44, RM = 16, TOP = 30, BOT = 18, sc = (W - LM - RM) / (2 * half);
  const deepest = Math.min(-80, ...items.map(i => i.depth - (i.type === "box" ? (i.s.height_m || kindOf(i.s).h || 9) : diamOf(i.s) / 2))) - 4;
  const H = r1(TOP + (-deepest) * sc + BOT), x = a => r1(LM + (a + half) * sc), y = d => r1(TOP + (-d) * sc);
  let s = svgOpen(W, H) + soilAndTicks(LM, W - LM - RM, y, deepest, 10, "0");
  s += `<path d="M${x(0) - 5} ${TOP - 13} L${x(0) + 5} ${TOP - 13} L${x(0)} ${TOP - 5} Z" style="fill:var(--accent)"/><text x="${x(0)}" y="${TOP - 17}" text-anchor="middle" style="fill:var(--muted)">camera centre</text>`;
  s += `<text x="${LM}" y="${TOP - 17}" style="fill:var(--dim)">← ${half} m left</text><text x="${W - RM}" y="${TOP - 17}" text-anchor="end" style="fill:var(--dim)">${half} m right →</text>`;
  items.forEach((i, n) => {
    const k = kindOf(i.s), colour = colourOf(i.s), o = outlineStyle(isApproxSrc(i.s.depth_source)); let lx, ly;
    if (i.type === "box") { const h = Math.max(4, (i.s.height_m || k.h || 9) * sc), x1 = x(i.a1), x2 = x(i.a2); s += `<rect x="${x1}" y="${r1(y(i.depth) - h / 2)}" width="${r1(Math.max(3, x2 - x1))}" height="${r1(h)}" rx="1.5" style="fill:${colour};fill-opacity:.55;${o}"/>`; lx = r1((x1 + x2) / 2); ly = y(i.depth) - h / 2 - 3; }
    else if (i.type === "span") { const w = Math.max(2.5, diamOf(i.s) * sc); s += `<line x1="${x(i.a1)}" x2="${x(i.a2)}" y1="${y(i.depth)}" y2="${y(i.depth)}" style="stroke:${colour};stroke-width:${r1(w)};stroke-linecap:round;opacity:.85${isApproxSrc(i.s.depth_source) ? ";stroke-dasharray:6 4" : ""}"/>`; lx = r1((x(i.a1) + x(i.a2)) / 2); ly = y(i.depth) - w / 2 - 3; }
    else { const cx = x(i.along), cy = y(i.depth);
      if (k.rect) { const w = Math.max(4, (i.s.width_m || k.d || 4) * sc), h = Math.max(3, (i.s.height_m || k.h || (k.d || 4) * 0.45) * sc); s += `<rect x="${r1(cx - w / 2)}" y="${r1(cy - h / 2)}" width="${r1(w)}" height="${r1(h)}" rx="1.5" style="fill:${colour};fill-opacity:.9;${o}"/>`; lx = cx; ly = cy - h / 2 - 3; }
      else { const r = Math.max(3.5, diamOf(i.s) / 2 * sc); s += `<circle cx="${cx}" cy="${cy}" r="${r1(r)}" style="fill:${colour};fill-opacity:.9;${o}"/>`; lx = cx; ly = cy - r - 3; } }
    s += `<text x="${lx}" y="${r1(ly)}" text-anchor="middle" style="fill:var(--text);font-weight:700;font-size:11px">${n + 1}</text>`;
  });
  if (!items.length) s += `<text x="${x(0)}" y="${y(-30)}" text-anchor="middle" style="fill:var(--dim)">nothing in the catalogue within this slice</text>`;
  s += "</svg>";
  return `<div class="ugt-fig">${s}<div class="ugt-key">true scale: circles = bores at their diameter where they pierce the plane, boxes = station / road-tunnel hints (not measured), bars = tunnels running along the slice · white outline = published / OSM depth · <span style="color:var(--amber)">dashed amber</span> = default or interpolated</div></div>`;
}
/* ranked rows with an inline bar */
function barTable(rows) {
  const max = Math.max(1, ...rows.map(r => r.value || 0));
  return `<table class="ugt"><tbody>${rows.map((r, i) => `<tr><td class="n">${i + 1}</td><td><div class="l">${r.label}</div>${r.sub ? `<div class="s">${r.sub}</div>` : ""}<div class="bar"><i style="width:${((r.value || 0) / max * 100).toFixed(1)}%;background:${r.colour || "var(--accent)"}"></i></div></td><td class="v">${r.text}</td><td class="a">${r.look ? `<button class="ugt-mini" data-ugt="look" data-lon="${r.look.lon}" data-lat="${r.look.lat}" data-depth="${r.look.depth}">Look</button>` : ""}${r.id ? ` <button class="ugt-mini" data-ugt="${r.card || "struct"}" data-arg="${esc(r.id)}">info</button>` : ""}</td></tr>`).join("")}</tbody></table>`;
}

/* ---------- cards (picture first, then rows; every card ends with a one-line "how computed") ---------- */
function publishedRow(x, a, b) {
  const p = x.published;
  if (p) { const rel = String(p.relation || "").replace(/\ba\b/g, handle(a)).replace(/\bb\b/g, handle(b)); const host = /gov\.sg/.test(p.source || "");
    return `${esc(rel)}${p.separation_m != null ? ` · ${esc(mm(p.separation_m))}` : ""}${p.where ? ` · ${esc(p.where)}` : ""} ${T.ui.badges([host ? { text: "official", kind: "official" } : { text: "published", kind: "" }, p.agrees_with_model === false ? { text: "model disagrees", kind: "approx", title: "the modelled order differs from the published one" } : { text: "agrees", kind: "" }])}${p.source ? ` <a href="${esc(p.source)}" target="_blank" rel="noopener">source</a>` : ""}`; }
  const la = a?.line, lb = b?.line; if (!la || !lb) return null;
  const r = D.relations.find(q => (q.a === la && q.b === lb) || (q.a === lb && q.b === la)); if (!r) return null;
  return `elsewhere on these lines: ${esc(r.a)} ${esc(r.relation)} ${esc(r.b)}${r.separation_m != null ? ` · ${esc(mm(r.separation_m))}` : ""}${r.where ? ` · ${esc(r.where)}` : ""}${r.source ? ` <a href="${esc(r.source)}" target="_blank" rel="noopener">source</a>` : ""}`;
}
function crossingCard(x) {
  const a = D.byId.get(x.a), b = D.byId.get(x.b), par = isParallel(x), unknown = x.orderKnown === false, upA = unknown || aboveOf(x) !== "b";
  const U = upA ? a : b, Lw = upA ? b : a, dU = upA ? x.depth_a : x.depth_b, dL = upA ? x.depth_b : x.depth_a;
  const approx = isApproxSrc(U?.depth_source) || isApproxSrc(Lw?.depth_source), cls = xClass(x);
  const badges = [{ text: par ? "side by side" : "crossing", kind: "" },
    ...(unknown ? [{ text: "order unknown", kind: "approx", title: `${x.orderBasis} — no vertical order or clearance is claimed for this pair` }] : []),
    ...(x.clearance_unresolved && !unknown ? [{ text: "clearance unresolved", kind: "approx", title: x.clearance_note || "the clearance pass could not separate these envelopes — the drawn gap is as modelled, not a clearance" }] : []),
    ...(approx ? [{ text: "approx", kind: "approx", title: "at least one depth is a line/kind default or interpolated — the gap inherits that uncertainty" }] : []),
    { text: `confidence ${x.confidence || "?"}`, kind: "", title: "low = a default depth is involved · medium = published or interpolated depths · high = both published" }];
  const who = (s, d) => `<b>${esc(shortName(s))}</b><div class="s">${esc(kindOf(s).l)}${s?.status && s.status !== "open" ? ` · ${esc(s.status)}` : ""} · ${esc(mm(d))} ${srcBadge(s?.depth_source)}</div>`;
  const rows = [
    [unknown ? "Structure A" : par ? "Shallower" : "Above", who(U, dU), { html: true }],
    [unknown ? "Structure B" : par ? "Deeper" : "Below", who(Lw, dL), { html: true }],
    ["Vertical gap", unknown ? `<i class="ugt-dot" style="background:${SEP.unknown.c}"></i>unknown — ${esc(x.orderBasis)} · the modelled depths differ by ${esc(mm(x.separation_m))}, which is not a clearance`
                             : `<i class="ugt-dot" style="background:${xColour(x)}"></i>${esc(mm(x.separation_m))} centre to centre · ${esc(SEP[cls].l)}${x.orderBasis ? `<div class="s">${esc(x.orderBasis)}</div>` : ""}`, { html: true }],
    x.clearance_unresolved ? ["Clearance", `<span class="s">${esc(x.clearance_note || "left as drawn by the clearance pass")}</span>`, { html: true }] : null,
    par ? ["Side by side", `${num(x.length_m)} m long · plan gap ${mm(x.min_plan_gap_m)}`] : null,
    ["Published", publishedRow(x, a, b), { html: true }],
    ["Depth basis", x.ground_level_note],
    ["Where", `${(+x.lat).toFixed(5)}, ${(+x.lon).toFixed(5)}`],
  ];
  const brg = bearingAt(a, x.lon, x.lat) ?? 0;
  return { key: `ugt:x:${x.id}`, title: titleOf(x), subtitle: par ? `parallel run · ${num(x.length_m)} m within ${mm(x.min_plan_gap_m)} in plan${unknown ? " · which is shallower is not known" : ""}` : unknown ? "plan-view crossing of two alignments · vertical order not known" : "plan-view crossing of two alignments", badges,
    html: pairSvg(a, b, x), sections: [{ id: "ugt-detail", title: "The two structures", rows }],
    actions: [{ label: "Look", run: () => lookAtCrossing(x) }, { label: "Probe here", run: () => probeAt(x.lon, x.lat) }, { label: "Section across", run: () => { if (!T.state.underground) T.camera.mode("underground"); sectionAt(x.lon, x.lat, (brg + 90) % 360); } }, { label: "List crossings", run: () => T.ui.card(listCard()) }],
    source: "How computed: the two alignments intersect in plan here; each depth is that structure's own at its nearest vertex (published / derived / interpolated / default / OSM layer, as badged), metres below local ground; the gap is their difference, centre to centre — only as good as the weaker depth source. When both depths are defaults (line/kind default or OSM layer, not anchored by a published order), or lie within 0.3 m of each other, or the clearance pass left the pair overlapping, no vertical order is claimed ('order unknown': grey marker, listed last, left out of the gap buckets); a published over/under relation fixes the order (crossings.json known_order / order_basis). Not a survey." };
}
function listCard(filter = listFilter) {
  listFilter = filter; const all = D.crossings; let rows = all;
  if (filter === "rail") rows = all.filter(x => x.kinds.every(k => RAIL_KINDS.has(k)));
  else if (filter === "parallel") rows = all.filter(isParallel);
  else if (filter === "published") rows = all.filter(x => x.published);
  else if (filter === "tight") rows = all.filter(x => xClass(x) === "tight");
  else if (filter === "unknown") rows = all.filter(x => x.orderKnown === false);
  else if (filter !== "all") rows = all.filter(x => x.lines.includes(filter));
  const rank = x => x.orderKnown === false ? 1e9 + (x.separation_m ?? 0) : (x.separation_m ?? 1e8);     // known order first, smallest gap first; unknown last
  rows = [...rows].sort((p, q) => rank(p) - rank(q)); const shown = rows.slice(0, 150), nUnknown = rows.filter(x => x.orderKnown === false).length;
  const lines = [...new Set(all.flatMap(x => x.lines).filter(Boolean))].sort();
  const chips = [["all", `All ${all.length}`], ["tight", "Under 5 m"], ["rail", "Rail × rail"], ["parallel", "Side by side"], ["published", "Published"], ["unknown", `Order unknown ${stats.order_unknown}`], ...lines.map(l => [l, l])]
    .map(([v, l]) => `<button class="ugt-chip${v === filter ? " on" : ""}" data-ugt="filter" data-arg="${esc(v)}">${esc(l)}</button>`).join("");
  const table = `<table class="ugt"><thead><tr><th>gap</th><th>${listFilter === "parallel" ? "shallower" : "above"}</th><th></th><th>${listFilter === "parallel" ? "deeper" : "below"}</th><th></th></tr></thead><tbody>${shown.map(x => {
    const unknown = x.orderKnown === false, upA = unknown || aboveOf(x) !== "b", U = D.byId.get(upA ? x.a : x.b), Lw = D.byId.get(upA ? x.b : x.a), dU = upA ? x.depth_a : x.depth_b, dL = upA ? x.depth_b : x.depth_a, approx = isApproxSrc(U?.depth_source) || isApproxSrc(Lw?.depth_source);
    const gap = unknown ? `—<div class="s" title="${esc(x.orderBasis)}">order unknown</div>` : `${esc(mm(x.separation_m))}${x.clearance_unresolved ? `<div class="s" style="color:var(--amber)" title="${esc(x.clearance_note || "")}">clearance unresolved</div>` : approx ? `<div class="s" style="color:var(--amber)">approx</div>` : ""}`;
    return `<tr><td class="v"><i class="dot" style="background:${xColour(x)}"></i>${gap}</td><td>${esc(handle(U))}<div class="s">${esc(mm(dU))}</div></td><td class="rel">${isParallel(x) ? "beside" : unknown ? "and" : "over"}</td><td>${esc(handle(Lw))}<div class="s">${esc(mm(dL))}</div></td><td class="a"><button class="ugt-mini" data-ugt="look" data-arg="${esc(x.id)}">Look</button> <button class="ugt-mini" data-ugt="card" data-arg="${esc(x.id)}">info</button></td></tr>`; }).join("")}</tbody></table>`;
  return { key: "ugt:list", title: "Crossings", subtitle: `${rows.length} of ${all.length} · known order first, smallest gap first${nUnknown ? ` · ${nUnknown} with unknown order last` : ""}${rows.length > shown.length ? ` · first ${shown.length} shown` : ""}`,
    badges: [{ text: "approx", kind: "approx", title: "most gaps rest on line-default depths — see the badge on each crossing" }, { text: `${stats.published_matches} published`, kind: "", title: "crossings with a published relation attached" }, ...(stats.order_unknown ? [{ text: `${stats.order_unknown} order unknown`, kind: "approx", title: "both depths are defaults (line/kind default or OSM layer), the two sit within 0.3 m, or a clearance conflict stayed unresolved — no over/under is claimed" }] : [])],
    html: `<div class="ugt-chips">${chips}</div>${table}`,
    source: "How computed: plan-view intersections and parallel runs (< 15 m apart for ≥ 200 m) between structures of different lines or kinds; gap = |depth A − depth B| at the crossing from each structure's own depth (published / interpolated / default) — as good as its weakest depth source. Pairs whose depths are both defaults (line/kind default or OSM layer), or within 0.3 m of each other, or left overlapping by the clearance pass, are 'order unknown' (crossings.json known_order): no over/under or gap is claimed, they are listed last and left out of the gap buckets; a published over/under relation fixes the order. Not a survey." };
}
function probeCard(lon, lat, g, hits) {
  const anyApprox = hits.some(h => isApproxSrc(h.s.depth_source));
  const rows = hits.map((h, i) => [`${i + 1}`, `<b>${esc(shortName(h.s))}</b><div class="s">${esc(kindOf(h.s).l)} · ${esc(mm(h.depth))}${h.d > 1 ? ` · ${num(h.d)} m away` : " · right below"} ${srcBadge(h.s.depth_source)} <button class="ugt-mini" data-ugt="look" data-lon="${h.lon}" data-lat="${h.lat}" data-depth="${h.depth}">Look</button> <button class="ugt-mini" data-ugt="struct" data-arg="${esc(h.s.id)}">info</button></div>`, { html: true }]);
  const html = hits.length ? stackSvg(hits.map((h, i) => ({ n: i + 1, depth: h.depth, dist: h.d, diam: diamOf(h.s), colour: colourOf(h.s), rect: !!kindOf(h.s).rect, src: h.s.depth_source })))
                           : `<p class="muted">Nothing in the catalogue within 60 m of this point down to −150 m. The catalogue holds published tunnels, the official rail alignments and OSM tunnels — not every pipe and cable (those networks are not published).</p>`;
  return { key: "ugt:probe", title: "Below this point", subtitle: `${lat.toFixed(5)}, ${lon.toFixed(5)} · ground ${num(g)} m (${groundNote()}) · ${hits.length} structure${hits.length === 1 ? "" : "s"} within 60 m`,
    badges: [{ text: "probe", kind: "" }, ...(anyApprox ? [{ text: "approx", kind: "approx", title: "at least one depth is a default or interpolated" }] : [])],
    html, sections: hits.length ? [{ id: "ugt-stack", title: "Shallowest first", rows }] : [],
    actions: [{ label: "Section here", run: () => sectionAt(lon, lat, lastCam?.heading ?? T.camera.info().heading ?? 0) }, { label: "Look", run: () => lookAt(lon, lat, hits[0]?.depth ?? -20, { distance: 180, pitch: -35 }) }, { label: "Clear probe", run: () => { clearProbe(); T.ui.card(null); } }],
    source: "How computed: every catalogued structure whose alignment passes within 60 m (plan) of the click; depth = the structure's own depth at its nearest vertex (published / derived / interpolated / default / OSM layer, as badged), metres below local ground. Ground = T.geo.groundHeight at the clicked point — the bare-earth terrain grid when main.js serves one, else the x-ray layer's bare-earth estimate of the surface DEM (the subtitle says which; bilinear between cells) — so on a slope it can differ by tens of metres from a point 100 m away. Not a survey; unpublished pipe and cable networks are absent." };
}
function profileCard(L) {
  const st = Array.isArray(L.stations) ? L.stations : [], under = st.filter(t => t.ground_level === "underground"), S = Array.isArray(L.samples) ? L.samples : [];
  const deepest = under.slice().sort((p, q) => (p.depth_m ?? 0) - (q.depth_m ?? 0))[0], shallow = under.slice().sort((p, q) => (q.depth_m ?? 0) - (p.depth_m ?? 0))[0];
  const bySrc = {}; for (const t of under) bySrc[t.depth_source || "?"] = (bySrc[t.depth_source || "?"] || 0) + 1;
  let portals = 0; for (let i = 1; i < S.length; i++) if (S[i][4] !== S[i - 1][4] && (S[i][4] === "underground" || S[i - 1][4] === "underground")) portals++;
  const posOf = t => { let best = null, bd = Infinity; for (const p of S) { const d = Math.abs(p[0] - (t.chainage_m || 0)); if (d < bd) { bd = d; best = p; } } return best; };
  const stRow = t => { const p = t && posOf(t); return t ? `${esc(t.name)} · ${esc(mm(t.depth_m))} ${srcBadge(t.depth_source)}${p ? ` <button class="ugt-mini" data-ugt="look" data-lon="${p[2]}" data-lat="${p[3]}" data-depth="${t.depth_m}">Look</button>` : ""}` : null; };
  const approx = under.some(t => isApproxSrc(t.depth_source));
  const rows = [["Line", `${esc(L.name || L.line)} <i class="ugt-dot" style="background:${L.colour || lineColour(L.line)}"></i>`, { html: true }], ["Length", `${num((L.length_m || 0) / 1000, 1)} km`], ["Stations", `${st.length} · ${under.length} underground · ${st.length - under.length} elevated / at grade`],
    ["Deepest station", stRow(deepest), { html: true }], ["Shallowest underground", shallow && shallow !== deepest ? stRow(shallow) : null, { html: true }],
    ["Depth sources", under.length ? Object.entries(bySrc).map(([k, n]) => `${n} ${k}`).join(" · ") : null], ["Portals", portals || null], ["Geometry gaps bridged", L.gaps_bridged || null], ["Stations without geometry", L.missing_stations?.length ? L.missing_stations.join(", ") : null]];
  const others = Object.keys(D.profiles.lines).filter(k => k !== (L.line || "")).slice(0, 12);
  return { key: `ugt:profile:${L.line}`, title: `${L.name || L.line} · depth profile`, subtitle: `${under.length} of ${st.length} stations underground · ${num((L.length_m || 0) / 1000, 1)} km`,
    badges: [{ text: "official", kind: "official", title: "alignment: URA Master Plan 2025 rail-line layer (data.gov.sg)" }, ...(approx ? [{ text: "approx", kind: "approx", title: "some station depths are the line default or interpolated" }] : [])],
    html: profileSvg(L), sections: [{ id: "ugt-facts", title: "Facts", rows }, { id: "ugt-more", title: "Other lines", html: `<div class="ugt-chips">${others.map(k => `<button class="ugt-chip" data-ugt="profile" data-arg="${esc(k)}">${esc(k)}</button>`).join("")}</div>` }],
    actions: deepest ? [{ label: "Look at the deepest station", run: () => { const p = posOf(deepest); if (p) lookAt(p[2], p[3], deepest.depth_m, { distance: 320, pitch: -30 }); } }] : [],
    source: "How computed: chainage along the official MP2025 alignment (gaps bridged straight where the layer has none); station depths = platform level (published where known, derived from neighbours, else the line default); the track between stations is interpolated with 150 m ramps at portals; depths are metres below local ground, ground drawn flat. Not a survey." };
}
function sectionCard(lon, lat, hdg, items) {
  const anyApprox = items.some(i => isApproxSrc(i.s.depth_source));
  const rows = items.map((i, n) => [`${n + 1}`, `<b>${esc(shortName(i.s))}</b><div class="s">${esc(kindOf(i.s).l)} · ${esc(mm(i.depth))}${i.type === "cross" || i.type === "point" ? ` · ${i.along < 0 ? `${num(-i.along)} m left` : `${num(i.along)} m right`}${i.oblique ? " · oblique cut" : ""}` : i.type === "box" ? ` · box ${num(i.a2 - i.a1)} m across the slice` : ` · runs along the slice for ${num(i.a2 - i.a1)} m`} ${srcBadge(i.s.depth_source)} <button class="ugt-mini" data-ugt="struct" data-arg="${esc(i.s.id)}">info</button></div>`, { html: true }]);
  return { key: "ugt:section", title: "Cross-section", subtitle: `${items.length} structure${items.length === 1 ? "" : "s"} in a 300 m × 80 m slice · facing ${compass(hdg)} (${num(hdg)}°) · ${lat.toFixed(5)}, ${lon.toFixed(5)}`,
    badges: [{ text: "section", kind: "" }, ...(anyApprox ? [{ text: "approx", kind: "approx", title: "at least one depth is a default or interpolated" }] : [])],
    html: sectionSvg(items), sections: items.length ? [{ id: "ugt-items", title: "Shallowest first", rows }] : [],
    actions: [{ label: "Turn 90°", run: () => sectionAt(lon, lat, (hdg + 90) % 360) }, { label: "Probe centre", run: () => probeAt(lon, lat) }, { label: "Look", run: () => lookAt(lon, lat, items[0]?.depth ?? -20, { heading: hdg, distance: 260, pitch: -20 }) }, { label: "Clear", run: () => { clearSection(); T.ui.card(null); } }],
    source: "How computed: a vertical plane through the camera centre, perpendicular to the heading; every alignment that pierces it within ±150 m (tube drawn at its diameter), station boxes where the plane cuts their footprint (platform level ± box height — hints, not measurements) and tunnels running along the plane within 25 m (bars). Depths are metres below local ground, ground drawn flat. Not a survey." };
}
function rankingsCard() {
  const deep = D.structures.filter(s => s._dmin < -5 && BELOW_KINDS.has(s.kind)).sort((p, q) => p._dmin - q._dmin).slice(0, 10);
  const long = D.structures.filter(s => s.geometry === "line" && TUNNEL_KINDS.has(s.kind) && s.kind !== "pedestrian_link" && !["culvert", "submarine_cable"].includes(s.sub)).map(s => ({ s, len: lengthOf(s) })).filter(r => r.len > 0).sort((p, q) => q.len - p.len).slice(0, 10);
  const cells = new Map();
  for (const x of D.crossings) { const key = cell500(x.lon, x.lat); let c = cells.get(key); if (!c) cells.set(key, c = { n: 0, tight: 0, unknown: 0, lon: 0, lat: 0, dsum: 0, lines: new Set() }); c.n++; c.lon += +x.lon; c.lat += +x.lat; c.dsum += ((x.depth_a ?? -20) + (x.depth_b ?? -20)) / 2; if (xClass(x) === "tight") c.tight++; if (x.orderKnown === false) c.unknown++; for (const l of x.lines) if (l) c.lines.add(l); }
  const busy = [...cells.values()].map(c => ({ ...c, lon: c.lon / c.n, lat: c.lat / c.n, depth: c.dsum / c.n })).sort((p, q) => q.n - p.n).slice(0, 8);
  /* the three gap buckets count only pairs with a claimed order; the grey row is what was left out */
  const known = D.crossings.filter(x => x.orderKnown !== false), excluded = D.crossings.length - known.length;
  const mix = [...["tight", "close", "clear"].map(k => ({ k, n: known.filter(x => sepClass(x.separation_m) === k).length, arg: k === "tight" ? "tight" : "all" })), { k: "unknown", n: excluded, arg: "unknown" }];
  const mixHtml = `<table class="ugt"><tbody>${mix.map(r => `<tr><td><i class="dot" style="background:${SEP[r.k].c}"></i>${esc(SEP[r.k].l)}<div class="bar"><i style="width:${(r.n / Math.max(1, D.crossings.length) * 100).toFixed(1)}%;background:${SEP[r.k].c}"></i></div></td><td class="v">${r.n}</td><td class="a"><button class="ugt-mini" data-ugt="filter" data-arg="${r.arg}">list</button></td></tr>`).join("")}</tbody></table><div class="ugt-note">${excluded} of ${D.crossings.length} pairs have no claimed order (both depths defaults — line/kind default or OSM layer —, within 0.3 m of each other, or clearance unresolved) and are left out of the three gap buckets · ${stats.parallels} parallel runs · ${stats.published_matches} crossings carry a published relation · ${stats.relations} published relations in the register</div>`;
  const deepRows = deep.map(s => { const v = deepestVertex(s); return { label: esc(shortName(s)), sub: `${esc(kindOf(s).l)} ${srcBadge(s.depth_source)}`, value: -s._dmin, text: esc(mm(s._dmin, 0)), colour: colourOf(s), look: v ? { lon: v[0], lat: v[1], depth: v[2] } : null, id: s.id }; });
  const longRows = long.map(({ s, len }) => { const q = s.coords[Math.floor(s.coords.length / 2)]; return { label: esc(shortName(s)), sub: `${esc(kindOf(s).l)} · ${esc(mm(s._dmin, 0))} ${srcBadge(s.depth_source)}`, value: len, text: `${num(len / 1000, 1)} km`, colour: colourOf(s), look: q ? { lon: q[0], lat: q[1], depth: q[2] ?? -10 } : null, id: s.id }; });
  const busyRows = busy.map(c => { const st = nearestStation(c.lon, c.lat); return { label: st ? `near ${esc(st.name)}${st.d > 400 ? ` (${num(st.d / 1000, 1)} km)` : ""}` : `${c.lat.toFixed(3)}, ${c.lon.toFixed(3)}`, sub: `${c.tight} under 5 m${c.unknown ? ` · ${c.unknown} order unknown` : ""} · ${esc([...c.lines].join(" · ") || "no rail line")}`, value: c.n, text: `${c.n}`, colour: c.tight ? SEP.tight.c : SEP.close.c, look: { lon: c.lon, lat: c.lat, depth: c.depth } }; });
  return { key: "ugt:rank", title: "Underground rankings", subtitle: `${D.structures.length} structures · ${D.crossings.length} crossings${D.built ? ` · built ${esc(String(D.built).slice(0, 10))}` : ""}`,
    badges: [{ text: "approx", kind: "approx", title: "depths are published / interpolated / default per row badge — not a survey" }],
    sections: [{ id: "ugt-mix", title: "Crossings by vertical gap", html: mixHtml }, { id: "ugt-deep", title: "Deepest structures", html: barTable(deepRows) }, { id: "ugt-long", title: "Longest tunnels", html: barTable(longRows) }, { id: "ugt-busy", title: "Busiest crossing clusters · 500 m cells", html: barTable(busyRows) }],
    source: "How computed: deepest = each structure's lowest vertex (surface facilities excluded); longest = alignment length (culverts and submarine cables excluded); gap buckets count only pairs with a claimed vertical order (crossings.json known_order; pairs whose depths are both defaults — line/kind default or OSM layer —, or within 0.3 m, or clearance-unresolved, are the grey row instead); clusters = crossings counted in 500 m cells, named after the nearest station. Every depth badged with its source; nothing is a survey." };
}
function structureCard(s) {
  const k = kindOf(s), approx = s.approx || isApproxSrc(s.depth_source), srcs = s.sources || [];
  const badges = [srcs.includes("mp2025") ? { text: "official", kind: "official", title: "alignment: URA Master Plan 2025 (data.gov.sg)" } : srcs.includes("osm") || s.depth_source === "osm_layer" ? { text: "OSM", kind: "osm" } : null, approx ? { text: "approx", kind: "approx", title: "schematic alignment or default / interpolated depth — not a survey" } : null, { text: `confidence ${s.confidence || "?"}`, kind: "" }].filter(Boolean);
  const depth = s._dmin === s._dmax ? mm(s._dmin) : `${mm(s._dmax, 0)} to ${mm(s._dmin, 0)}`;
  const rows = [["Kind", k.l], ["Line", s.line], ["Operator", s.operator], ["Status", s.status_detail || s.status], ["Opened", s.opened], ["Depth", `${esc(depth)} ${srcBadge(s.depth_source)}`, { html: true }],
    ["Size", s.diameter_m ? `⌀ ${mm(s.diameter_m)}` : s.width_m || s.height_m ? `${mm(s.width_m, 0)} × ${mm(s.height_m, 0)}` : null], ["Length", s.geometry === "line" ? `${num(lengthOf(s) / 1000, 1)} km` : null], ["Bore", s.bore && s.bore !== "single" ? s.bore : null], ["Stations", Array.isArray(s.stations) ? s.stations.join(" – ") : null]];
  const q = s.coords[Math.floor(s.coords.length / 2)], brg = q ? bearingAt(s, q[0], q[1]) ?? 0 : 0;
  const actions = q ? [{ label: "Look", run: () => lookAtStructure(s) }, { label: "Probe", run: () => probeAt(q[0], q[1]) }, { label: "Section across", run: () => { if (!T.state.underground) T.camera.mode("underground"); sectionAt(q[0], q[1], (brg + 90) % 360); } }] : [];
  if (s.line && RAIL_KINDS.has(s.kind) && D.profiles.lines[s.line]) actions.push({ label: "Depth profile", run: () => openProfile(s.line) });
  if (viewLane()) actions.push({ label: "Tunnel card", title: "The Underground x-ray layer's own card for this structure", run: () => T.emit("underground:card", s.id) });
  return { key: `ugt:s:${s.id}`, title: shortName(s, 70), subtitle: s.name !== shortName(s, 70) ? cut(s.name, 90) : k.l, badges, rows, html: (s.notes ? `<p>${esc(s.notes)}</p>` : "") + sourceLinks(srcs),
    actions,
    source: "Alignment: MP2025 rail layer (data.gov.sg) / OpenStreetMap (ODbL) / hand-digitised (APPROX) per the sources above; depth as badged — not a survey. Wikipedia text CC BY-SA 4.0 · Wikidata CC0." };
}

/* ---------- probe ---------- */
function ensureProbePrims() { if (P.probe) return; P.probe = new C.PolylineCollection(); P.probePts = new C.PointPrimitiveCollection(); P.probeLabels = new C.LabelCollection({ scene }); for (const p of [P.probe, P.probePts, P.probeLabels]) scene.primitives.add(p); }
function clearProbe() { if (P.probe) { P.probe.removeAll(); P.probePts.removeAll(); P.probeLabels.removeAll(); } last.probe = null; }
function drawProbe(lon, lat, g, hits) {
  ensureProbePrims(); if (P.probe) { P.probe.removeAll(); P.probePts.removeAll(); P.probeLabels.removeAll(); }
  const p = T.palette(), ink = p.light ? "#0f141b" : "#ffffff";
  P.probe.add({ positions: [pos(lon, lat, g + 30), pos(lon, lat, g - 150)], width: 2, material: C.Material.fromType("PolylineDash", { color: col(ink, 0.9), gapColor: C.Color.TRANSPARENT, dashLength: 12 }), id: { module: ID, kind: "probe", key: "axis", tip: "probe · +30 to −150 m" } });
  P.probePts.add({ position: pos(lon, lat, g), color: col(p.accent || "#d81f2c"), pixelSize: 8, outlineColor: C.Color.WHITE, outlineWidth: 1.5, disableDepthTestDistance: Number.POSITIVE_INFINITY, id: { module: ID, kind: "probe", key: "ground", tip: "probe · ground" } });
  hits.forEach((h, i) => {
    const id = { module: ID, kind: "struct", key: h.s.id, tip: `${i + 1} · ${shortName(h.s)} · ${mm(h.depth)}` }, c = colourOf(h.s);
    P.probePts.add({ position: pos(h.lon, h.lat, g + h.depth), color: col(c), pixelSize: 10, outlineColor: C.Color.WHITE, outlineWidth: 1.5, disableDepthTestDistance: Number.POSITIVE_INFINITY, id });
    if (h.d > 0.5) P.probe.add({ positions: [pos(lon, lat, g + h.depth), pos(h.lon, h.lat, g + h.depth)], width: 1.5, material: C.Material.fromType("Color", { color: col(c, 0.85) }), id });
    P.probeLabels.add({ position: pos(h.lon, h.lat, g + h.depth), text: String(i + 1), font: "700 11px system-ui, -apple-system, sans-serif", fillColor: C.Color.WHITE, outlineColor: C.Color.BLACK.withAlpha(0.85), outlineWidth: 3, style: C.LabelStyle.FILL_AND_OUTLINE, pixelOffset: new C.Cartesian2(11, -7), disableDepthTestDistance: Number.POSITIVE_INFINITY, id });
  });
  for (const q of [P.probe, P.probePts, P.probeLabels]) q.show = visible;
  last.probe = { lon, lat, g, hits };
}
function probeAt(lon, lat) {
  if (!D.ok) return noData();
  if (!T.state.underground) T.camera.mode("underground");
  const g = gh(lon, lat), hits = structuresNear(lon, lat, 60).filter(h => h.depth < -0.5 || BELOW_KINDS.has(h.s.kind));
  hits.sort((p, q) => q.depth - p.depth || p.d - q.d);
  drawProbe(lon, lat, g, hits); stats.probes++;
  last.probeCard = probeCard(lon, lat, g, hits); T.ui.card(last.probeCard);
}
function setProbe(on) {
  probeOn = !!on;
  if (probeOn) { if (!D.ok) { probeOn = false; noData(); } else { if (!T.state.underground) T.camera.mode("underground"); T.ui.hint("Probe on: click anywhere on the map to see what lies beneath that point (60 m around, down to −150 m)", 6000); } }
  else clearProbe();
  T.ui.refreshControls?.(mod);
}
function onPickEvent(payload) {
  if (!probeOn || !visible || !T.state.underground) return;
  if (payload?.module === ID && payload.card) return;                         // a click on our own marker opens its card
  const g = payload?.ground; if (!g || !Number.isFinite(g.lon)) { T.ui.toast("Probe: click on the ground"); return; }
  const now = performance.now(); if (now - lastProbeT < 80) return; lastProbeT = now;
  const c = lastCam?.centre || T.camera.info(); if (distM(g.lon, g.lat, c.lon, c.lat) > 6000) { T.ui.toast("Probe: aim at the ground, not the sky"); return; }
  probeAt(g.lon, g.lat);
}

/* ---------- section ---------- */
function ensureSectionPrim() { if (!P.section) { P.section = new C.PolylineCollection(); scene.primitives.add(P.section); } }
function clearSection() { if (P.section) P.section.removeAll(); last.section = null; }
function drawSectionTrace(lon, lat, hdg, half = 150) {
  ensureSectionPrim(); P.section.removeAll(); const g = gh(lon, lat);
  const [l1, b1] = offsetM(lon, lat, hdg + 90, -half), [l2, b2] = offsetM(lon, lat, hdg + 90, half), top = g + 2, bot = g - 80;
  P.section.add({ positions: [pos(l1, b1, top), pos(l2, b2, top), pos(l2, b2, bot), pos(l1, b1, bot), pos(l1, b1, top)], width: 2, material: C.Material.fromType("PolylineDash", { color: col(T.palette().accent || "#d81f2c", 0.95), gapColor: C.Color.TRANSPARENT, dashLength: 10 }), id: { module: ID, kind: "section", key: "frame", tip: `section plane · ${2 * half} m wide · to −80 m · facing ${compass(hdg)}` } });
  P.section.show = visible; last.section = { lon, lat, hdg };
}
function sectionAt(lon, lat, hdg) {
  if (!D.ok) return noData();
  hdg = ((+hdg || 0) % 360 + 360) % 360; const items = collectSection(lon, lat, hdg, 150, 25);
  drawSectionTrace(lon, lat, hdg); stats.sections++;
  last.sectionCard = sectionCard(lon, lat, hdg, items); T.ui.card(last.sectionCard);
}
function sectionHere() {
  if (!D.ok) return noData();
  const info = T.camera.info(), c = lastCam?.centre || { lon: info.lon, lat: info.lat }, hdg = lastCam?.heading ?? info.heading ?? 0;
  if (!T.state.underground) T.camera.mode("underground");
  sectionAt(c.lon, c.lat, hdg);
}

/* ---------- profile ---------- */
function openProfile(code) {
  if (!D.ok) return noData();
  const key = typeof code === "string" ? code : code?.line || code?.code || "", L = D.profiles.lines[key] || D.profiles.lines[String(key).toUpperCase()] || Object.values(D.profiles.lines).find(l => (l.name || "").toLowerCase() === String(key).toLowerCase());
  if (!L) { T.ui.toast(`No depth profile for "${key}"`); return; }
  profileLine = L.line || key; stats.profiles++; T.ui.refreshControls?.(mod); T.ui.card(profileCard(L));
}
function refreshLineOptions() {
  const ctl = mod.controls.find(c => c.kind === "select"), i = mod.controls.indexOf(ctl), sel = mod._row?.querySelector(`select[data-ctl="${i}"]`) || mod._row?.querySelector("select[data-ctl]");
  const keys = Object.keys(D.profiles.lines); if (!ctl || !sel || !keys.length) return;
  const opts = [["", "choose a line…"], ...keys.map(k => [k, `${k} · ${D.profiles.lines[k].name || k}`])]; ctl.options = opts;
  sel.innerHTML = opts.map(o => `<option value="${esc(o[0])}">${esc(o[1])}</option>`).join(""); sel.value = profileLine;
}

/* ---------- card buttons (one delegated listener on #card; rows carry data-ugt="…") ---------- */
function onCardClick(e) {
  const b = e.target.closest("[data-ugt]"); if (!b) return; e.preventDefault(); e.stopPropagation(); const act = b.dataset.ugt, arg = b.dataset.arg;
  if (act === "filter") T.ui.card(listCard(arg || "all"));
  else if (act === "card") { const x = D.byXid.get(arg); if (x) T.ui.card(crossingCard(x)); }
  else if (act === "look") { const x = arg && D.byXid.get(arg); if (x) lookAtCrossing(x); else if (b.dataset.lon) lookAt(+b.dataset.lon, +b.dataset.lat, +b.dataset.depth, { distance: 220 }); else { const s = arg && D.byId.get(arg); if (s) lookAtStructure(s); } }
  else if (act === "struct") { const s = D.byId.get(arg); if (s) T.ui.card(structureCard(s)); }
  else if (act === "profile") openProfile(arg);
}
function wireCardClicks() { const el = document.getElementById("card"); if (!el || el._ugtWired) return; el._ugtWired = true; el.addEventListener("click", onCardClick); }
function unwireCardClicks() { const el = document.getElementById("card"); if (el?._ugtWired) { el.removeEventListener("click", onCardClick); el._ugtWired = false; } }
function injectStyle() {
  if (document.getElementById("ugt-style")) return;
  const st = document.createElement("style"); st.id = "ugt-style";
  st.textContent = `
.ugt{width:100%;border-collapse:collapse;font-size:11.5px;margin:2px 0}
.ugt th{font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:var(--dim);font-weight:600;text-align:left;padding:3px 4px;border-bottom:1px solid var(--line)}
.ugt td{padding:4px 4px;border-bottom:1px solid color-mix(in srgb,var(--line) 70%,transparent);vertical-align:top;line-height:1.35}
.ugt td.v{white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}.ugt td.n{color:var(--dim);width:14px;padding-right:0}.ugt td.a{white-space:nowrap;text-align:right}
.ugt .s,.tw-card .ugt-src .s{font-size:10.5px;color:var(--muted);font-weight:400}.ugt .rel{color:var(--dim);font-style:italic;white-space:nowrap}.ugt .l{font-weight:600}
.ugt .bar{height:4px;background:var(--panel2);border-radius:2px;margin-top:3px;overflow:hidden}.ugt .bar i{display:block;height:100%}
.ugt .dot,.ugt-dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px;vertical-align:-.5px;box-shadow:0 0 0 1px var(--line2)}
.ugt-mini{border:1px solid var(--line2);background:var(--panel);border-radius:999px;padding:1px 7px;font-size:10.5px;cursor:pointer;color:var(--text);line-height:1.5}.ugt-mini:hover{border-color:var(--accent)}
.ugt-chips{display:flex;flex-wrap:wrap;gap:4px;margin:2px 0 6px}.ugt-chip{border:1px solid var(--line2);background:var(--panel);border-radius:999px;padding:2px 8px;font-size:10.5px;cursor:pointer;color:var(--muted)}.ugt-chip.on,.ugt-chip:hover{color:var(--text);border-color:var(--accent)}
.ugt-fig{margin:4px 0 2px}.ugt-key,.ugt-note{font-size:10px;color:var(--dim);margin-top:4px;line-height:1.4}
.ugt-scroll{overflow-x:auto;margin:4px -12px 0;padding:0 12px}.ugt-scroll svg{display:block}
.tw-card .sec[data-sec^="ugt-"] .r>span:first-child{color:var(--muted);flex:0 0 auto}.tw-card .sec[data-sec^="ugt-"] .r>span:last-child{text-align:left;flex:1 1 auto;min-width:0}`;
  document.head.appendChild(st);
}

/* ---------- module hooks ---------- */
function pick(picked) {
  const id = picked?.id; if (!id || typeof id !== "object" || id.module !== ID) return;
  if (id.kind === "crossing") { const x = D.byXid.get(id.key); return x && crossingCard(x); }
  if (id.kind === "struct") { const s = D.byId.get(id.key); return s && structureCard(s); }
  if (id.kind === "probe") return last.probeCard || undefined;
  if (id.kind === "section") return last.sectionCard || undefined;
}
function search(q) {
  if (!D.ok) return []; const toks = String(q || "").toLowerCase().split(/\s+/).filter(Boolean); if (!toks.length) return [];
  const hits = [];
  for (const x of D.crossings) { const hay = `${x.lines.join(" ")} ${x.names.join(" ")} ${x.kinds.join(" ")} crossing ${isParallel(x) ? "parallel side by side" : ""}`.toLowerCase(); if (toks.every(t => hay.includes(t))) hits.push(x); }
  const rank = x => x.orderKnown === false ? 1e9 + (x.separation_m ?? 0) : (x.separation_m ?? 1e8);
  hits.sort((p, q2) => rank(p) - rank(q2));
  return hits.slice(0, 6).map(x => ({ label: titleOf(x), sub: `${isParallel(x) ? "parallel run" : "crossing"} · ${x.orderKnown === false ? `gap not claimed — ${x.orderWhy}` : `${mm(x.separation_m)} apart`} · confidence ${x.confidence || "?"}`, lon: +x.lon, lat: +x.lat, height: 450, id: x.id }));
}

const LINE_OPTIONS = [["", "choose a line…"], ["NSL", "NSL · North South"], ["EWL", "EWL · East West"], ["EWL-CG", "EWL · Changi branch"], ["NEL", "NEL · North East"], ["CCL", "CCL · Circle"], ["DTL", "DTL · Downtown"], ["TEL", "TEL · Thomson-East Coast"],
  ["BPLRT", "Bukit Panjang LRT"], ["SKLRT-E", "Sengkang LRT · East"], ["SKLRT-W", "Sengkang LRT · West"], ["PGLRT-E", "Punggol LRT · East"], ["PGLRT-W", "Punggol LRT · West"]];

const mod = {
  id: ID, label: "Underground analysis", group: "Underground", defaultOn: true, approx: true,
  provenance: "Computed from the unified underground catalogue (MP2025 rail alignments, published depths, OSM tunnels): crossings, probes, profiles, sections — depths published / interpolated / default, never a survey",
  attribution: ["Wikipedia (CC BY-SA) · Wikidata (CC0)"],
  legend: [[SEP.tight.c, "crossing < 5 m apart"], [SEP.close.c, "5–15 m"], [SEP.clear.c, "> 15 m"], [SEP.unknown.c, "order unknown (both depths default / OSM layer) · parallel run = short bar"]],
  controls: [
    { label: "Probe · click the map", kind: "toggle", get: () => probeOn, set: v => setProbe(v), title: "What lies below a clicked point: a vertical probe from +30 to −150 m with a marker per structure within 60 m, and a stack diagram" },
    { label: "List crossings", kind: "button", run: () => { if (!D.ok) return noData(); T.ui.card(listCard()); }, title: "Every crossing and parallel run, smallest vertical gap first" },
    { label: "Section here", kind: "button", run: sectionHere, title: "A vertical slice through the camera centre, perpendicular to the heading (±150 m, 80 m deep)" },
    { label: "Rankings", kind: "button", run: () => { if (!D.ok) return noData(); T.ui.card(rankingsCard()); }, title: "Deepest structures, longest tunnels, busiest crossing clusters" },
    { label: "Depth profile", kind: "select", options: LINE_OPTIONS, get: () => profileLine, set: v => { profileLine = v || ""; if (v) openProfile(v); }, title: "Chainage × depth along one line: ground line, track, stations, portals" },
  ],
  async init(_T) {
    T = _T; scene = T.scene; visible = !!mod._on; injectStyle(); wireCardClicks();
    const ug = cfg.paths?.underground || "underground", j = f => T.data.json(`${ug}/${f}`).catch(e => { console.warn(`[underground_tools] ${f}: ${e.message}`); return null; });
    const [S, X, Pf, I] = await Promise.all([j("structures.json"), j("crossings.json"), j("profiles.json"), j("index.json")]);
    unsub.push(T.on("underground", on => { applyVisibility(); if (!on && probeOn) setProbe(false); }));
    unsub.push(T.on("module", m => { if (m?.id === "underground" && m.ready && P.points && P.groundModel !== groundModel()) rebuildCrossings(); }));   // x-ray layer ready: its estimate now seats the markers
    unsub.push(T.on("theme", () => { if (last.probe) drawProbe(last.probe.lon, last.probe.lat, last.probe.g, last.probe.hits); if (last.section) drawSectionTrace(last.section.lon, last.section.lat, last.section.hdg); }));
    unsub.push(T.on("underground:profile", openProfile));
    unsub.push(T.on("pick", onPickEvent));
    unsub.push(T.on("pick:ground", g => onPickEvent({ ground: g })));
    unsub.push(T.on("search:select", r => { if (r?.module !== ID) return; const x = D.byXid.get(r.id); if (x) T.ui.card(crossingCard(x)); }));
    if (!S || !X) { D.ok = false; console.warn("[underground_tools] structures.json / crossings.json missing — analysis tools idle until pipeline/twin/underground_compile.py has run"); return; }
    load(S, X, Pf, I); buildCrossings(); refreshLineOptions(); applyVisibility();
  },
  setVisible(on) { visible = !!on; applyVisibility(); },
  onCamera(cam) { lastCam = cam; },
  pick, search,
  stats: () => ({ structures: D.structures.length, crossings: stats.crossings, parallels: stats.parallels, relations: stats.relations, published_matches: stats.published_matches, order_unknown: stats.order_unknown, probes: stats.probes, sections: stats.sections, profiles: stats.profiles, probe_on: probeOn ? 1 : 0, ground_model: groundModel(), terrain_bare: bareGrid() ? 1 : 0 }),
  destroy() {
    for (const u of unsub) { try { u(); } catch {} } unsub.length = 0;
    for (const p of [P.points, P.sticks, P.probe, P.probePts, P.probeLabels, P.section]) if (p) { try { scene.primitives.remove(p); } catch {} }
    P.points = P.sticks = P.probe = P.probePts = P.probeLabels = P.section = null;
    unwireCardClicks(); document.getElementById("ugt-style")?.remove();
  },
};
export default mod;
/* pure helpers for a node-side check (no Cesium needed): load → nearest / structuresNear / collectSection / the SVG builders */
export const _test = { D, stats, P, load, gh, groundModel, groundNote, probeCard, buildCrossings, rebuildCrossings, setScene: s => { scene = s; }, nearest, structuresNear, collectSection, stackSvg, pairSvg, profileSvg, sectionSvg, sepClass, xClass, orderOf, isWeak, aboveOf, handle, shortName, titleOf, crossingCard, listCard, rankingsCard, search, cell500, nearestStation, lengthOf, setT: t => { T = t; } };
