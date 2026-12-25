/* Singapore twin — live feeds module (lane L1): taxis, traffic cameras, NEA weather (rain · wind · temperature ·
   PSI · forecasts) and LTA DataMall (speed bands / incidents / train alerts once the owner adds LTA_ACCOUNT_KEY).
   Reads data/live/*.json written by pipeline/twin/live_feed.py (CONTRACT §3.9). Browser fallback: when live/status.json
   is missing or older than 5 min, the page fetches the CORS-enabled data.gov.sg v1 taxi + traffic-images + NEA
   rainfall endpoints itself at the same cadences and the rows say "browser fetch" (docs/twin/SOURCES_TWIN.md §1 rows
   1a, 1b, 2b; forecasts/PSI stay daemon-only to respect the shared NEA budget). Licence: Singapore Open Data Licence v1.0.
   Perf pass 2026-12-24: no per-frame work (no tick); every renderer keeps the key of the readings it drew and skips the
   rebuild when a poll returns the same readings; the two area overlays (Rain areas, PSI tint) are off-by-default sub-rows
   drawn only at the island band (alpha ≤ 0.10) from onCamera and released when the camera comes closer; speed bands are
   one static Primitive with a colour per link instead of one material per polyline; camera poles and wind arrows are two small
   Primitives for the same reason. QA fixes 12-24: the area overlays tessellate in the worker, PSI labels follow the labels switch,
   the band is forgotten while the layer is hidden, stats() keeps the feed totals first (the coverage board shows 12 entries). */
import cfg from "./config.js?v=4";
import { esc, fmtNum, offsetM, distM } from "./util.js?v=4";

const C = window.Cesium;
const V1 = "https://api.data.gov.sg/v1/";
const ATTR = ["Contains information from data.gov.sg (taxi availability, traffic images, NEA weather) made available under the Singapore Open Data Licence v1.0", "NEA"];
const STATUS_EVERY_S = 30, STATUS_STALE_S = 300, PREFS_KEY = "twin.live.subs.v1";
/* dev/test switch: ?live=browser forces the browser-fetch fallback even while the daemon runs (harness checks that path) */
const FORCE_MODE = new URLSearchParams(location.search).get("live") === "browser" ? "browser" : null;
const SUBS = {
  taxis:    { label: "Taxis",           every: 60,  on: true },
  cams:     { label: "Traffic cameras", every: 60,  on: true },
  weather:  { label: "Weather",         every: 300, on: true },
  rainArea: { label: "Rain areas",      every: 300, on: false, child: true },   // discs around wet stations · island view only · alpha ≤ 0.10
  psi:      { label: "PSI tint",        every: 300, on: false, child: true },   // 7.5 km region circles + labels · circles at the island view only
  lta:      { label: "LTA traffic",     every: 120, on: true },
};
const AREA_ALPHA = 0.10;                   // ceiling for both area overlays (owner, 12-24: translucent blobs made the 6 km view illegible)
const BAND_CAP = 30000;                    // speed-band links drawn at most
const hhmmss = iso => { const ms = Date.parse(iso || ""); return Number.isFinite(ms) ? new Date(ms).toLocaleTimeString("en-GB", { timeZone: "Asia/Singapore", hour12: false }) : "—"; };
const ageOf = iso => { const ms = Date.parse(iso || ""); return Number.isFinite(ms) ? Math.max(0, Math.round((Date.now() - ms) / 1000)) : null; };
const col = (hex, a = 1) => C.Color.fromCssColorString(hex).withAlpha(a);
const PSI_BANDS = [[50, "#22c55e", "Good"], [100, "#3b82f6", "Moderate"], [200, "#f59e0b", "Unhealthy"], [300, "#ef4444", "Very unhealthy"], [Infinity, "#7f1d1d", "Hazardous"]];
const psiBand = v => PSI_BANDS.find(b => v <= b[0]) || PSI_BANDS[PSI_BANDS.length - 1];
const SPEED_BANDS = { 1: "#dc2626", 2: "#ef4444", 3: "#f97316", 4: "#f59e0b", 5: "#facc15", 6: "#a3e635", 7: "#4ade80", 8: "#22c55e" };
const SPEED_LABEL = { 1: "0–9 km/h", 2: "10–19", 3: "20–29", 4: "30–39", 5: "40–49", 6: "50–59", 7: "60–69", 8: "≥70 km/h" };

let T, scene, root, taxiPts, camBB, camPoles = null, camLabels, wxRoot, rainMarks = null, rainAreas = null, windLines = null, tempLabels, psiRoot, psiLabels, psiTint = null, ltaRoot, bandPrim = null, incBB, incLabels;
let visible = true, timer = null, status = null, statusAt = 0, statusErr = null, mode = "none", subsEl = null, CAM_GLYPH = null, WARN_GLYPH = null;
let band = null, lastLab = null, SH = null;        // camera band from onCamera (street | district | island) · labels flag last applied · shared Cesium value objects (init)
const data = { taxis: null, cams: null, weather: null, forecast: null, lta: null };
const built = { taxis: null, cams: null, weather: null, rainAreas: null, psi: null, psiTint: null, lta: null };   // key of the readings each primitive set was built from
const drawn = { rainMarks: 0, rainAreas: 0, wind: 0, temp: 0, psiLabels: 0, psiTint: 0, bands: 0, incidents: 0 };
const st = Object.fromEntries(Object.keys(SUBS).map(k => [k, { nextAt: 0, err: null, mode: "none", busy: false }]));
let forecastAt = 0;
/* band from main.js's camera payload, or from the height thresholds when a caller leaves it out */
const bandOf = cam => cam?.band || ((cam?.height ?? 0) < (cfg.lod?.streetH ?? 2500) ? "street" : (cam?.height ?? 0) >= (T?.quality?.islandHeight || cfg.lod?.islandH || 12000) ? "island" : "district");

/* ---------- prefs ---------- */
function loadPrefs() { try { const p = JSON.parse(localStorage.getItem(PREFS_KEY) || "{}"); for (const k in p) if (SUBS[k]) SUBS[k].on = !!p[k]; } catch {} }
function savePrefs() { try { localStorage.setItem(PREFS_KEY, JSON.stringify(Object.fromEntries(Object.entries(SUBS).map(([k, v]) => [k, v.on])))); } catch {} }

/* ---------- glyphs (white → tinted by billboard.color) ---------- */
function cameraGlyph() {
  const cv = document.createElement("canvas"); cv.width = 44; cv.height = 36; const g = cv.getContext("2d");
  g.fillStyle = "#fff"; g.strokeStyle = "rgba(0,0,0,.6)"; g.lineWidth = 2; g.lineJoin = "round";
  g.beginPath(); g.roundRect(4, 8, 26, 20, 5); g.fill(); g.stroke();                 // body
  g.beginPath(); g.moveTo(30, 14); g.lineTo(41, 8); g.lineTo(41, 28); g.lineTo(30, 22); g.closePath(); g.fill(); g.stroke();   // lens hood
  g.fillStyle = "rgba(0,0,0,.55)"; g.beginPath(); g.arc(14, 18, 5, 0, Math.PI * 2); g.fill();   // lens
  return cv;
}
function warnGlyph() {
  const cv = document.createElement("canvas"); cv.width = cv.height = 40; const g = cv.getContext("2d");
  g.fillStyle = "#fff"; g.strokeStyle = "rgba(0,0,0,.6)"; g.lineWidth = 2; g.lineJoin = "round";
  g.beginPath(); g.moveTo(20, 3); g.lineTo(38, 36); g.lineTo(2, 36); g.closePath(); g.fill(); g.stroke();
  g.fillStyle = "rgba(0,0,0,.7)"; g.fillRect(18, 13, 4, 13); g.fillRect(18, 29, 4, 4); return cv;
}

/* ---------- fetch helpers ---------- */
async function fileJson(name) {
  const r = await fetch(T.data.url(`${cfg.paths.live}/${name}`), { cache: "no-store" });
  if (!r.ok) throw new Error(`HTTP ${r.status} ${name}`); return r.json();
}
async function apiJson(path) {
  const r = await fetch(V1 + path, { headers: { Accept: "application/json" } });
  if (!r.ok) throw new Error(`HTTP ${r.status} ${path}`); return r.json();
}
async function pollStatus() {
  try {
    status = await fileJson("status.json"); statusErr = null; statusAt = Date.now();
    const age = ageOf(status.t); mode = FORCE_MODE || (age != null && age <= STATUS_STALE_S ? "daemon" : "browser");
  } catch (e) { status = null; statusErr = e.message; mode = "browser"; }
  if (FORCE_MODE) { mode = FORCE_MODE; statusErr = statusErr || "forced by ?live=browser"; }
  statusAt = Date.now();
  updateMeta();
}
const daemonSource = name => status?.sources?.[name] || null;

/* ---------- polls (cadences unchanged; the renderers decide whether anything has to be rebuilt) ---------- */
async function pollTaxis() {
  if (mode === "daemon") { data.taxis = await fileJson("taxis.json"); st.taxis.mode = "daemon"; }
  else {
    const d = await apiJson("transport/taxi-availability"); const f = d.features?.[0] || {}; const p = f.properties || {};
    data.taxis = { t: p.timestamp, feed_t: p.timestamp, n: p.taxi_count ?? (f.geometry?.coordinates || []).length, pts: f.geometry?.coordinates || [] }; st.taxis.mode = "browser";
  }
  renderTaxis();
}
async function pollCams() {
  if (mode === "daemon") { data.cams = await fileJson("cameras.json"); st.cams.mode = "daemon"; }
  else {
    const d = await apiJson("transport/traffic-images"); const it = d.items?.[0] || {};
    data.cams = { t: it.timestamp, feed_t: it.timestamp, n: (it.cameras || []).length, cams: (it.cameras || []).map(c => ({ id: String(c.camera_id), lon: c.location?.longitude, lat: c.location?.latitude, img: c.image, ts: c.timestamp, w: c.image_metadata?.width, h: c.image_metadata?.height })) };
    st.cams.mode = "browser";
  }
  renderCams();
}
async function pollWeather() {
  if (mode === "daemon") {
    data.weather = await fileJson("weather.json"); st.weather.mode = "daemon";
    try { data.forecast = await fileJson("forecast.json"); forecastAt = Date.now(); } catch (e) { /* forecast is optional */ }
  } else {
    const d = await apiJson("environment/rainfall"); const stations = new Map((d.metadata?.stations || []).map(s => [s.id, s])); const it = d.items?.[0] || {};
    const rain = (it.readings || []).map(r => { const s = stations.get(r.station_id); return s ? { id: s.id, name: s.name, lon: s.location?.longitude, lat: s.location?.latitude, mm: r.value } : null; }).filter(Boolean);
    data.weather = { t: it.timestamp, readings_t: { rain: it.timestamp }, rain, wind: [], temp: [], rh: [], browser: true }; st.weather.mode = "browser";
  }
  renderWeather(); renderPsi();
}
async function pollLta() {
  if (mode !== "daemon") { st.lta.mode = "none"; data.lta = null; renderLta(); return; }
  data.lta = await fileJson("lta.json"); st.lta.mode = "daemon"; renderLta();
}
const POLLERS = { taxis: pollTaxis, cams: pollCams, weather: pollWeather, lta: pollLta };
async function runPoll(key) {
  const s = st[key]; if (s.busy) return; s.busy = true; s.nextAt = Date.now() + SUBS[key].every * 1000;
  try { await POLLERS[key](); s.err = null; } catch (e) { s.err = e.message || String(e); console.warn(`[twin] live ${key}`, s.err); }
  finally { s.busy = false; updateMeta(); }
}
function step() {
  const now = Date.now();
  if (now - statusAt >= STATUS_EVERY_S * 1000) { statusAt = now; pollStatus().then(() => { if (mode === "browser" && !data.taxis) for (const k of Object.keys(POLLERS)) st[k].nextAt = 0; }); }
  if (!visible) return;
  for (const k of Object.keys(POLLERS)) if (SUBS[k].on && now >= st[k].nextAt) runPoll(k);
  const lab = T.state.labels !== false; if (lab !== lastLab) applySubVisibility();   // safety net beside the "labels" event; otherwise no work per step
}

/* ---------- primitive helpers ---------- */
/* a flat translucent disc as one geometry instance (position-only vertex format: the appearance is flat, so normals are not needed) */
const disc = (lon, lat, r, h, color, id) => new C.GeometryInstance({ geometry: new C.EllipseGeometry({ center: C.Cartesian3.fromDegrees(lon, lat), semiMajorAxis: r, semiMinorAxis: r, height: h, vertexFormat: C.PerInstanceColorAppearance.FLAT_VERTEX_FORMAT }),
  attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id });
/* one Primitive for a batch of discs = one draw command per 64k vertices; async → geometry is built in Cesium's worker, so a poll never stalls a frame */
function addDiscs(parent, inst, what, inWorker = false) {
  if (!inst.length) return null;
  try { return parent.add(new C.Primitive({ geometryInstances: inst, appearance: new C.PerInstanceColorAppearance({ flat: true, translucent: true }), asynchronous: inWorker, allowPicking: true })); }
  catch (e) { console.warn(`[twin] ${what}`, e); return null; }
}
/* a two-point line as one geometry instance (camera poles, wind arrows); a colour only for the per-instance-colour appearance */
const lineInst = (a, b, width, vertexFormat, id, color) => new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions: [a, b], width, arcType: C.ArcType.NONE, vertexFormat }),
  attributes: color ? { color: C.ColorGeometryInstanceAttribute.fromColor(color) } : {}, id });
/* one Primitive for a batch of lines = one draw command and one appearance, instead of a PolylineCollection whose polylines each carry a
   Material (it re-derives a material id per polyline every frame, and removeAll() destroys every polyline's Material, so one shared Material
   would not survive a rebuild). A few dozen vertices → built synchronously, so a rebuild never blinks. */
function addLines(parent, inst, appearance, what) {
  if (!inst.length) return null;
  try { return parent.add(new C.Primitive({ geometryInstances: inst, appearance, asynchronous: false, allowPicking: true })); }
  catch (e) { console.warn(`[twin] ${what}`, e); return null; }
}

/* ---------- renderers (each skips the rebuild when the poll returned the readings it already drew) ---------- */
function renderTaxis() {
  const d = data.taxis, key = d?.pts ? `${d.feed_t || d.t}|${d.n}|${d.pts.length}` : null;
  if (key !== built.taxis) {
    built.taxis = key; taxiPts.removeAll();
    if (key) {
      const color = col("#ffd21f"), outline = col("#5a4500", 0.9), tip = `Taxi · ${fmtNum(d.n)} available · as of ${hhmmss(d.feed_t || d.t)}`;
      const id = { module: "live", key: "taxi", tip };
      for (const p of d.pts) { if (!Array.isArray(p) || p.length < 2) continue; taxiPts.add({ position: C.Cartesian3.fromDegrees(p[0], p[1], T.geo.groundHeight(p[0], p[1]) + 2), color, outlineColor: outline, outlineWidth: 1, pixelSize: 6, scaleByDistance: SH.taxiScale, id }); }
    }
  }
  taxiPts.show = SUBS.taxis.on && visible;
  if (key) T.emit("live", { source: "taxis", data: { n: d.n, t: d.t } });
}
function areaOf(lon, lat) {
  if (lat > 1.43) return "Woodlands Causeway / Checkpoint area"; if (lon < 103.66) return "Tuas Second Link / Checkpoint area";
  if (lat < 1.27 && lon > 103.8 && lon < 103.86) return "Sentosa Gateway area"; return "Singapore";
}
function renderCams() {
  const d = data.cams, key = d?.cams ? JSON.stringify(d.cams.map(c => [c.id, c.lon, c.lat, c.ts])) : null;
  if (key !== built.cams) {
    built.cams = key; camBB.removeAll(); camLabels.removeAll(); if (camPoles) { root.remove(camPoles); camPoles = null; }
    if (key) {
      const pal = T.palette(); const tint = col(pal.accent || "#38bdf8"), pole = col(pal.text || "#e5e7eb", 0.85), poles = [];
      for (const c of d.cams) {
        if (c.lon == null || c.lat == null) continue; const gz = T.geo.groundHeight(c.lon, c.lat), tip = `Traffic camera ${c.id} · ${areaOf(c.lon, c.lat)} · ${hhmmss(c.ts)}`;
        const id = { module: "live", key: `cam:${c.id}`, tip }, top = C.Cartesian3.fromDegrees(c.lon, c.lat, gz + 9.5);
        poles.push(lineInst(C.Cartesian3.fromDegrees(c.lon, c.lat, gz), C.Cartesian3.fromDegrees(c.lon, c.lat, gz + 9), 2, C.PolylineColorAppearance.VERTEX_FORMAT, id, pole));
        const b = camBB.add({ position: top, color: tint, scale: 0.75, verticalOrigin: C.VerticalOrigin.BOTTOM, scaleByDistance: SH.camScale, id });
        b.setImage("twin-cam", CAM_GLYPH);
        camLabels.add({ position: top, text: `Cam ${c.id}`, font: "11px system-ui, sans-serif", fillColor: C.Color.WHITE, outlineColor: SH.ink, outlineWidth: 3, style: C.LabelStyle.FILL_AND_OUTLINE,
                        pixelOffset: SH.camOffset, verticalOrigin: C.VerticalOrigin.BOTTOM, scale: 0.9, distanceDisplayCondition: SH.dd30, id });
      }
      camPoles = addLines(root, poles, new C.PolylineColorAppearance({ translucent: true }), "camera poles");   // the 8 poles = one primitive
    }
  }
  const on = SUBS.cams.on && visible; camBB.show = on; if (camPoles) camPoles.show = on; camLabels.show = on && T.state.labels !== false;
  if (key) T.emit("live", { source: "cameras", data: { n: d.n, t: d.t } });
}
/* the readings' own stamps, not the fetch time: a poll that returns the same NEA readings rebuilds nothing */
const weatherKeyOf = w => JSON.stringify([w.readings_t || w.t, (w.rain || []).length, (w.wind || []).length, (w.temp || []).length, (w.rh || []).length, w.browser ? 1 : 0]);
function clearWeather() { if (rainMarks) { wxRoot.remove(rainMarks); rainMarks = null; } if (windLines) { wxRoot.remove(windLines); windLines = null; } tempLabels.removeAll(); drawn.rainMarks = drawn.wind = drawn.temp = 0; }
function renderWeather() {
  const w = data.weather, key = w ? weatherKeyOf(w) : null;
  if (key !== built.weather) {
    built.weather = key; clearWeather();
    if (key) {
      const pal = T.palette(), blue = pal.blue || "#3b82f6", cyan = pal.cyan || "#22d3ee", amber = col(pal.amber || "#f59e0b");
      /* station marks: one static primitive of 140 m discs at every rain station (faint when dry, brighter with the 5-min total);
         the wide rain-area discs live in the Rain areas sub-row (syncAreas) so they never blanket the district or street view */
      const inst = [];
      for (const s of w.rain || []) {
        if (s.lon == null || s.lat == null) continue; const mm = s.mm || 0;
        inst.push(disc(s.lon, s.lat, 140, T.geo.groundHeight(s.lon, s.lat) + 0.8, col(blue, mm > 0 ? Math.min(0.55, 0.28 + mm * 0.06) : 0.10), { module: "live", key: `rain:${s.id}`, tip: `${s.name} · rain ${fmtNum(mm, 1)} mm / 5 min` }));
      }
      rainMarks = addDiscs(wxRoot, inst, "rain marks", true); drawn.rainMarks = rainMarks ? inst.length : 0;
      /* wind arrows: one Primitive with one PolylineArrow material for every station (was one Material per polyline) */
      const arrows = [];
      for (const s of w.wind || []) {
        if (s.lon == null || s.lat == null || s.deg == null) continue; const gz = T.geo.groundHeight(s.lon, s.lat), len = Math.min(2500, 300 + (s.kt || 0) * 70);
        const [lon2, lat2] = offsetM(s.lon, s.lat, (s.deg + 180) % 360, len);
        arrows.push(lineInst(C.Cartesian3.fromDegrees(s.lon, s.lat, gz + 45), C.Cartesian3.fromDegrees(lon2, lat2, gz + 45), 9, C.PolylineMaterialAppearance.VERTEX_FORMAT,
                             { module: "live", key: `wind:${s.id}`, tip: `${s.name} · wind ${fmtNum(s.kt, 1)} kt from ${fmtNum(s.deg)}°` }));
      }
      windLines = addLines(wxRoot, arrows, new C.PolylineMaterialAppearance({ material: C.Material.fromType("PolylineArrow", { color: col(cyan, 0.9) }) }), "wind arrows"); drawn.wind = windLines ? arrows.length : 0;
      const rhById = new Map((w.rh || []).map(s => [s.id, s.pct]));
      for (const s of w.temp || []) {
        if (s.lon == null || s.lat == null) continue; const gz = T.geo.groundHeight(s.lon, s.lat), rh = rhById.get(s.id);
        tempLabels.add({ position: C.Cartesian3.fromDegrees(s.lon, s.lat, gz + 60), text: `${fmtNum(s.c, 1)} °C`, font: "bold 12px system-ui, sans-serif", fillColor: amber, outlineColor: SH.ink, outlineWidth: 3,
                         style: C.LabelStyle.FILL_AND_OUTLINE, scale: 0.95, distanceDisplayCondition: SH.dd90,
                         id: { module: "live", key: `temp:${s.id}`, tip: `${s.name} · ${fmtNum(s.c, 1)} °C${rh != null ? ` · RH ${fmtNum(rh)} %` : ""}` } }); drawn.temp++;
      }
    }
  }
  applySubVisibility();   // also builds or releases the island-only rain-area discs for the new readings
  if (key) T.emit("live", { source: "weather", data: { rain: (w.rain || []).length, t: w.t } });
}
const psiKeyOf = p => JSON.stringify([p.updated || p.t, Object.entries(p.regions || {}).map(([n, r]) => [n, r.psi, r.lon, r.lat])]);
function renderPsi() {
  const p = data.forecast?.psi, key = p?.regions && SUBS.psi.on ? psiKeyOf(p) : null;   // PSI numbers (labels) belong to the PSI sub-row, as before
  if (key !== built.psi) {
    built.psi = key; psiLabels.removeAll(); drawn.psiLabels = 0;
    if (key) for (const [name, r] of Object.entries(p.regions)) {
      if (r.lon == null || r.lat == null || r.psi == null) continue; const b = psiBand(r.psi);
      psiLabels.add({ position: C.Cartesian3.fromDegrees(r.lon, r.lat, 400), text: `${name.toUpperCase()} · PSI ${r.psi} · ${b[2]}`, font: "bold 13px system-ui, sans-serif", fillColor: col(b[1]), outlineColor: SH.ink, outlineWidth: 4,
                      style: C.LabelStyle.FILL_AND_OUTLINE, id: { module: "live", key: `psi:${name}`, tip: `PSI ${name} ${r.psi} · ${b[2]}` } }); drawn.psiLabels++;
    }
  }
  applySubVisibility();   // the tint circles are built by syncAreas at the island band only
}
function clearLta() { if (bandPrim) { ltaRoot.remove(bandPrim); bandPrim = null; } incBB.removeAll(); incLabels.removeAll(); drawn.bands = drawn.incidents = 0; }
function renderLta() {
  const l = data.lta, key = l && !l.needs_key ? JSON.stringify([l.bands_t || l.t, (l.speedbands || []).length, l.incidents || []]) : null;
  if (key !== built.lta) {
    built.lta = key; clearLta();
    if (key) {
      /* speed bands: one static Primitive with a colour per link (one draw command per 64k vertices, built in the worker) instead of up to
         30,000 polylines each carrying its own material — a PolylineCollection re-derives a material id per polyline every frame */
      const bands = l.speedbands || [], inst = [], cap = Math.min(bands.length, BAND_CAP);
      for (let i = 0; i < cap; i++) {
        const b = bands[i]; if (!b.a || !b.b) continue;
        inst.push(new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions: [C.Cartesian3.fromDegrees(b.a[0], b.a[1], 1.5), C.Cartesian3.fromDegrees(b.b[0], b.b[1], 1.5)], width: 3, arcType: C.ArcType.NONE, vertexFormat: C.PolylineColorAppearance.VERTEX_FORMAT }),
          attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(col(SPEED_BANDS[b.band] || "#9ca3af", 0.9)) }, id: { module: "live", key: `band:${i}`, tip: `${b.road || "road"} · band ${b.band} (${SPEED_LABEL[b.band] || "?"})` } }));
      }
      if (inst.length) { try { bandPrim = ltaRoot.add(new C.Primitive({ geometryInstances: inst, appearance: new C.PolylineColorAppearance({ translucent: true }), asynchronous: true, allowPicking: true })); drawn.bands = inst.length; } catch (e) { console.warn("[twin] speed bands", e); } }
      (l.incidents || []).forEach((inc, i) => {
        if (inc.lon == null || inc.lat == null) return; const gz = T.geo.groundHeight(inc.lon, inc.lat), id = { module: "live", key: `inc:${i}`, tip: `${inc.type}: ${inc.msg || ""}` }, pos = C.Cartesian3.fromDegrees(inc.lon, inc.lat, gz + 12);
        const b = incBB.add({ position: pos, color: col("#f59e0b"), scale: 0.8, verticalOrigin: C.VerticalOrigin.BOTTOM, scaleByDistance: SH.incScale, id }); b.setImage("twin-warn", WARN_GLYPH);
        incLabels.add({ position: pos, text: inc.type || "Incident", font: "11px system-ui, sans-serif", fillColor: C.Color.WHITE, outlineColor: SH.ink, outlineWidth: 3, style: C.LabelStyle.FILL_AND_OUTLINE,
                        pixelOffset: SH.incOffset, verticalOrigin: C.VerticalOrigin.BOTTOM, scale: 0.9, distanceDisplayCondition: SH.dd40, id }); drawn.incidents++;
      });
    }
  }
  applySubVisibility();
}

/* ---------- island-only area overlays: Rain areas · PSI tint (sub-rows, off by default, alpha ≤ AREA_ALPHA) ----------
   Built here only while the camera is at the island band and the sub-row is on, from readings already in memory; released the moment
   the camera comes closer or the sub-row / layer goes off. Called from applySubVisibility (poll, toggle, labels) and onCamera (band change).
   Both disc sets tessellate in Cesium's worker (asynchronous), so a band change, a toggle or new readings never stall a frame — the faint
   overlay reappears a few frames after the swap instead. */
const wantAreas = () => visible && SUBS.weather.on && band === "island";
function syncAreas() {
  const w = data.weather, wKey = w && wantAreas() && SUBS.rainArea.on ? weatherKeyOf(w) : null;
  if (!wKey) { if (rainAreas) { wxRoot.remove(rainAreas); rainAreas = null; } built.rainAreas = null; drawn.rainAreas = 0; }
  else if (wKey !== built.rainAreas) {
    if (rainAreas) { wxRoot.remove(rainAreas); rainAreas = null; }
    built.rainAreas = wKey; const blue = T.palette().blue || "#3b82f6", inst = [];
    for (const s of w.rain || []) {
      const mm = s.mm || 0; if (!(mm > 0) || s.lon == null || s.lat == null) continue;   // dry stations keep their 140 m mark only
      inst.push(disc(s.lon, s.lat, Math.min(3000, 250 + mm * 600), T.geo.groundHeight(s.lon, s.lat) + 15, col(blue, Math.min(AREA_ALPHA, 0.05 + mm * 0.01)), { module: "live", key: `rain:${s.id}`, tip: `${s.name} · rain ${fmtNum(mm, 1)} mm / 5 min` }));
    }
    rainAreas = addDiscs(wxRoot, inst, "rain areas", true); drawn.rainAreas = rainAreas ? inst.length : 0;   // worker-built: up to 92 discs of ≤ 3 km
  }
  const p = data.forecast?.psi, pKey = p?.regions && wantAreas() && SUBS.psi.on ? psiKeyOf(p) : null;
  if (!pKey) { if (psiTint) { psiRoot.remove(psiTint); psiTint = null; } built.psiTint = null; drawn.psiTint = 0; }
  else if (pKey !== built.psiTint) {
    if (psiTint) { psiRoot.remove(psiTint); psiTint = null; }
    built.psiTint = pKey; const inst = [];
    for (const [name, r] of Object.entries(p.regions)) {
      if (r.lon == null || r.lat == null || r.psi == null) continue; const b = psiBand(r.psi);
      inst.push(disc(r.lon, r.lat, 7500, 2, col(b[1], AREA_ALPHA), { module: "live", key: `psi:${name}`, tip: `PSI ${name} ${r.psi} · ${b[2]} (24-h, approx. region circle)` }));
    }
    psiTint = addDiscs(psiRoot, inst, "psi tint", true); drawn.psiTint = psiTint ? inst.length : 0;   // worker-built: five 7.5 km discs
  }
}

/* ---------- cards ---------- */
const modeNote = k => st[k].mode === "browser" ? "browser fetch (daemon off)" : st[k].mode === "daemon" ? "live_feed.py" : "no feed";
const LIVE_OFFICIAL = [{ text: "live", kind: "live" }, { text: "official", kind: "official" }];
function taxiCard() {
  const d = data.taxis; return { title: "Taxis available", subtitle: "LTA taxi availability via data.gov.sg", key: "live:taxis", badges: LIVE_OFFICIAL,
    rows: d ? [["Taxis", fmtNum(d.n)], ["Feed stamp", `${hhmmss(d.feed_t || d.t)} SGT`], ["Fetched", `${hhmmss(d.t)} · ${ageOf(d.t)} s ago`], ["Via", modeNote("taxis")]] : [["Status", st.taxis.err || "waiting"]],
    source: "Positions of taxis available for hire, refreshed every 60 s. The feed is partial some minutes — the count is what LTA published, not the fleet. " + ATTR[0] };
}
function camCard(id) {
  const c = data.cams?.cams?.find(x => x.id === id); if (!c) return;
  return { title: `Traffic camera ${c.id}`, subtitle: `${areaOf(c.lon, c.lat)} (area from coordinates)`, key: `live:cam:${c.id}`, badges: LIVE_OFFICIAL, image: c.img,
    rows: [["Captured", `${hhmmss(c.ts)} SGT`], ["Image", c.w && c.h ? `${c.w}×${c.h} JPEG` : "JPEG"], ["Position", `${fmtNum(c.lat, 5)}, ${fmtNum(c.lon, 5)}`], ["Via", modeNote("cams")], ["Source", "LTA via data.gov.sg"]],
    actions: [{ label: "Look here", run: () => T.camera.flyTo({ lon: c.lon, lat: c.lat, height: 220, heading: 0, pitch: -50, duration: 1.4 }) },
              { label: "Open image", run: () => window.open(c.img, "_blank", "noopener") }],
    source: "LTA via data.gov.sg — one of the 8 cameras currently published (checkpoints and Sentosa). " + ATTR[0] };
}
function forecastSections() {
  const f = data.forecast, secs = [];
  if (f?.two_hr?.areas?.length) {
    const groups = new Map(); for (const a of f.two_hr.areas) { if (!groups.has(a.f)) groups.set(a.f, []); groups.get(a.f).push(a.n); }
    const html = `<p class="muted">Valid ${hhmmss(f.two_hr.valid?.[0])}–${hhmmss(f.two_hr.valid?.[1])} SGT</p>` + [...groups.entries()].sort((a, b) => b[1].length - a[1].length)
      .map(([k, v]) => `<p><b>${esc(k)}</b> <span class="muted">(${v.length})</span>: ${esc(v.join(", "))}</p>`).join("");
    secs.push({ id: "fc2", title: "2-hour forecast (NEA)", badge: { text: "official", kind: "official" }, html });
  }
  if (f?.day) { const d = f.day; secs.push({ id: "fc24", title: "24-hour outlook (NEA)", badge: { text: "official", kind: "official" }, rows: [["Forecast", d.forecast], ["Temperature", d.temperature ? `${d.temperature.low}–${d.temperature.high} °C` : null], ["Humidity", d.rh ? `${d.rh.low}–${d.rh.high} %` : null], ["Wind", d.wind ? `${d.wind.direction || ""} ${d.wind.speed ? `${d.wind.speed.low}–${d.wind.speed.high} km/h` : ""}`.trim() : null], ["Valid", d.valid?.text || null]] }); }
  if (f?.psi?.regions) { secs.push({ id: "psi", title: "PSI 24-h (NEA)", badge: { text: "official", kind: "official" }, rows: Object.entries(f.psi.regions).map(([n, r]) => [n[0].toUpperCase() + n.slice(1), r.psi != null ? `${r.psi} · ${psiBand(r.psi)[2]}${r.pm25 != null ? ` · PM2.5 ${r.pm25}` : ""}` : null]).concat([["Updated", `${hhmmss(f.psi.updated || f.psi.t)} SGT`]]) }); }
  if (!secs.length) secs.push({ id: "fc2", title: "Forecasts", html: `<p class="muted">${mode === "browser" ? "Forecasts and PSI need the live_feed.py daemon (browser fetch covers rainfall only, to respect NEA's shared request budget)." : "No forecast file yet."}</p>` });
  return secs;
}
function weatherCard(kind, id) {
  const w = data.weather || {}; const find = arr => (arr || []).find(s => s.id === id);
  const rain = find(w.rain), wind = find(w.wind), temp = find(w.temp), rh = find(w.rh), any = rain || wind || temp || rh;
  const nearest = (arr, lon, lat) => { let best = null, bd = Infinity; for (const s of arr || []) { if (s.id === id) continue; const d = distM(lon, lat, s.lon, s.lat); if (d < bd) { bd = d; best = s; } } return best && bd < 6000 ? { s: best, d: bd } : null; };
  const rows = [];
  if (any) {
    rows.push(["Station", `${any.name} (${any.id})`]);
    if (rain) rows.push(["Rain, last 5 min", `${fmtNum(rain.mm, 1)} mm`]); else if (any.lon != null) { const n = nearest(w.rain, any.lon, any.lat); if (n) rows.push(["Rain (nearest)", `${fmtNum(n.s.mm, 1)} mm at ${n.s.name}, ${fmtNum(n.d / 1000, 1)} km`]); }
    if (wind) rows.push(["Wind", `${fmtNum(wind.kt, 1)} kt from ${fmtNum(wind.deg)}°`]); else if (any.lon != null) { const n = nearest(w.wind, any.lon, any.lat); if (n) rows.push(["Wind (nearest)", `${fmtNum(n.s.kt, 1)} kt from ${fmtNum(n.s.deg)}° at ${n.s.name}`]); }
    if (temp) rows.push(["Air temperature", `${fmtNum(temp.c, 1)} °C`]); else if (any.lon != null) { const n = nearest(w.temp, any.lon, any.lat); if (n) rows.push(["Temperature (nearest)", `${fmtNum(n.s.c, 1)} °C at ${n.s.name}`]); }
    if (rh) rows.push(["Relative humidity", `${fmtNum(rh.pct)} %`]);
    const f2 = data.forecast?.two_hr?.areas; if (f2?.length && any.lon != null) { let best = null, bd = Infinity; for (const a of f2) { const d = distM(any.lon, any.lat, a.lon, a.lat); if (d < bd) { bd = d; best = a; } } if (best) rows.push(["2-h forecast here", `${best.f} (${best.n})`]); }
  }
  rows.push(["Readings", w.readings_t ? Object.entries(w.readings_t).filter(([, v]) => v).map(([k, v]) => `${k} ${hhmmss(v)}`).join(" · ") : null], ["Via", modeNote("weather")]);
  return { title: any ? any.name : "Weather (NEA)", subtitle: any ? `NEA ${kind === "rain" ? "rainfall" : kind === "wind" ? "wind" : "climate"} station` : "NEA real-time weather via data.gov.sg", key: `live:wx:${id || "all"}`,
    badges: LIVE_OFFICIAL, rows, sections: forecastSections(),
    source: "Station discs brighten with the last 5-minute rain total; the Rain areas sub-row (off by default, island view only) adds a faint disc that widens with the total; wind arrows point downwind, length by speed; PSI tint circles (sub-row, island view only) are approximations around NEA's region label points, not official boundaries. " + ATTR[0] };
}
function psiCard(name) {
  const r = data.forecast?.psi?.regions?.[name]; if (!r) return weatherCard("psi");
  const bd = psiBand(r.psi);
  return { title: `PSI ${name[0].toUpperCase() + name.slice(1)} · ${r.psi}`, subtitle: `${bd[2]} (24-hour PSI)`, key: `live:psi:${name}`, badges: [...LIVE_OFFICIAL, { text: "approx", kind: "approx", title: "region circle is approximate" }],
    rows: [["PSI (24-h)", `${r.psi} · ${bd[2]}`], ["PM2.5 (24-h)", r.pm25 != null ? `${r.pm25} µg/m³` : null], ["PM10 (24-h)", r.pm10 != null ? `${r.pm10} µg/m³` : null], ["Ozone (8-h max)", r.o3 != null ? `${r.o3} µg/m³` : null], ["Updated", `${hhmmss(data.forecast.psi.updated || data.forecast.psi.t)} SGT`]],
    source: "NEA via data.gov.sg. The tinted circle (7.5 km, PSI tint sub-row, island view only) is drawn around NEA's region label point — the official regions are not circles. " + ATTR[0] };
}
function ltaCard(kind, idx) {
  const l = data.lta;
  if (!l || l.needs_key) return { title: "LTA DataMall", subtitle: "speed bands · incidents · train alerts", key: "live:lta", badges: [{ text: "official", kind: "official" }],
    html: `<p>Needs a free LTA DataMall account key: put <code>LTA_ACCOUNT_KEY=…</code> in <code>.env</code> (never committed) and restart <code>pipeline/twin/live_feed.sh</code>. See state/SG_TWIN_STATE.md "Owner actions wanted".</p>`, source: "LTA DataMall — Singapore Open Data Licence v1.0" };
  const ta = l.train_alerts; const rows = [["Speed bands", `${fmtNum((l.speedbands || []).length)} links${l.bands_t ? ` · ${hhmmss(l.bands_t)} SGT` : ""}`], ["Incidents", fmtNum((l.incidents || []).length)],
    ["Train service", ta ? (ta.status === 2 ? "DISRUPTED" : ta.status === 1 ? "normal" : String(ta.status ?? "—")) : null], ["Fetched", `${hhmmss(l.t)} SGT`]];
  const card = { title: "LTA traffic", subtitle: "LTA DataMall (live)", key: "live:lta", badges: LIVE_OFFICIAL, rows, source: "LTA DataMall — Singapore Open Data Licence v1.0" };
  if (kind === "inc") { const inc = l.incidents?.[idx]; if (inc) { card.title = inc.type || "Incident"; card.subtitle = "LTA traffic incident"; card.rows = [["Message", inc.msg], ["Position", `${fmtNum(inc.lat, 5)}, ${fmtNum(inc.lon, 5)}`], ["Fetched", `${hhmmss(l.t)} SGT`]]; } }
  if (kind === "band") { const b = l.speedbands?.[idx]; if (b) { card.title = b.road || "Road link"; card.subtitle = "LTA traffic speed band"; card.rows = [["Speed band", `${b.band} · ${SPEED_LABEL[b.band] || ""}`], ["Range", b.min != null ? `${b.min}–${b.max} km/h` : null], ["Road category", b.cat], ["Link", b.id], ["As of", l.bands_t ? `${hhmmss(l.bands_t)} SGT` : null]]; } }
  if (ta?.message?.length) card.sections = [{ id: "train", title: "Train service alerts", rows: ta.message.map((m, i) => [`#${i + 1}`, typeof m === "string" ? m : m.Content || JSON.stringify(m)]) }];
  return card;
}

/* ---------- layer-row sub-rows ---------- */
function buildSubRows() {
  if (!mod._row) return;
  subsEl = document.createElement("div"); subsEl.className = "tw-live-subs";
  subsEl.style.cssText = "display:flex;flex-direction:column;gap:2px;padding:4px 0 1px 21px;font-size:11px";
  subsEl.innerHTML = Object.entries(SUBS).map(([k, s]) =>
    `<label style="display:flex;align-items:center;gap:6px;cursor:pointer;${s.child ? "padding-left:14px" : ""}"><input type="checkbox" data-sub="${k}" ${s.on ? "checked" : ""} style="margin:0;accent-color:var(--accent)">` +
    `<span class="n" data-open="${k}" style="color:var(--text);white-space:nowrap" title="Open card">${esc(s.label)}</span>` +
    `<span class="m" data-meta="${k}" style="flex:1;text-align:right;color:var(--muted);font-variant-numeric:tabular-nums;font-size:10.5px;line-height:1.3">…</span></label>`).join("");
  subsEl.addEventListener("change", e => { const k = e.target?.dataset?.sub; if (!k) return; SUBS[k].on = e.target.checked; savePrefs(); applySubVisibility(); if (SUBS[k].on) { if (k === "psi") renderPsi(); else if (POLLERS[k]) st[k].nextAt = 0; } updateMeta(); });
  subsEl.addEventListener("click", e => { const k = e.target?.dataset?.open; if (!k) return; e.preventDefault(); openSub(k); });
  mod._row.appendChild(subsEl);
}
function openSub(k) {
  const card = k === "taxis" ? taxiCard() : k === "cams" ? camsCard() : k === "weather" || k === "rainArea" ? weatherCard(k === "rainArea" ? "rain" : "all") : k === "psi" ? (Object.keys(data.forecast?.psi?.regions || {})[0] ? weatherCard("psi") : weatherCard("all")) : ltaCard();
  if (card) T.ui.card(card);
}
function camsCard() {
  const d = data.cams; const html = d?.cams?.length ? `<div style="display:grid;grid-template-columns:1fr 1fr;gap:6px">${d.cams.map(c => `<figure style="margin:0"><img src="${esc(c.img)}" alt="Camera ${esc(c.id)}" loading="lazy" style="width:100%;border-radius:6px;display:block;cursor:pointer" data-cam="${esc(c.id)}"><figcaption class="muted" style="font-size:10.5px">Cam ${esc(c.id)} · ${esc(hhmmss(c.ts))} · ${esc(areaOf(c.lon, c.lat))}</figcaption></figure>`).join("")}</div>` : `<p class="muted">${esc(st.cams.err || "waiting for the feed")}</p>`;
  const card = { title: "Traffic cameras", subtitle: `${d ? fmtNum(d.n) : 0} cameras · LTA via data.gov.sg`, key: "live:cams", badges: LIVE_OFFICIAL, rows: d ? [["Feed stamp", `${hhmmss(d.feed_t || d.t)} SGT`], ["Via", modeNote("cams")]] : [], html,
    source: "Only 8 cameras are published today (Woodlands and Tuas checkpoints, Sentosa). Images refresh every 1–5 min. " + ATTR[0] };
  setTimeout(() => document.querySelectorAll("#card img[data-cam]").forEach(img => img.onclick = () => { const c = camCard(img.dataset.cam); if (c) T.ui.card(c); }), 0);
  return card;
}
function applySubVisibility() {
  const lab = T.state.labels !== false; lastLab = lab;
  taxiPts.show = visible && SUBS.taxis.on;
  camBB.show = visible && SUBS.cams.on; if (camPoles) camPoles.show = camBB.show; camLabels.show = visible && SUBS.cams.on && lab;
  wxRoot.show = visible && SUBS.weather.on; tempLabels.show = visible && SUBS.weather.on && lab; psiRoot.show = visible && SUBS.weather.on && SUBS.psi.on;
  psiLabels.show = psiRoot.show && lab;   // the PSI numbers follow the global labels switch like every other label class; the tint stays with psiRoot
  ltaRoot.show = visible && SUBS.lta.on; incLabels.show = visible && SUBS.lta.on && lab;
  if (subsEl) subsEl.style.display = visible ? "" : "none";
  syncAreas();
}
const zoomOut = k => SUBS[k].on && SUBS.weather.on && band && band !== "island" ? " · zoom out to see" : "";
function metaFor(k) {
  const s = st[k], src = daemonSource(k === "cams" ? "cameras" : k);
  if (k === "psi") { const p = data.forecast?.psi; return p ? `${Object.keys(p.regions || {}).length} regions · ${hhmmss(p.updated || p.t)} · tint at island view${zoomOut(k)}` : (mode === "browser" ? "needs daemon" : "…"); }
  if (k === "rainArea") { const w = data.weather; if (!w) return st.weather.err ? `error: ${st.weather.err}` : "…"; const rain = w.rain || []; return `${rain.filter(x => x.mm > 0).length} wet of ${rain.length} stations · island view only${zoomOut(k)}`; }
  if (k === "lta") { if (data.lta?.needs_key || (mode === "daemon" && src?.err === "needs key")) return "needs LTA DataMall key (free) — see state/SG_TWIN_STATE.md"; if (!data.lta) return mode === "browser" ? "needs daemon + key" : (s.err || "…");
    return `${fmtNum((data.lta.speedbands || []).length)} links · ${fmtNum((data.lta.incidents || []).length)} incidents · ${hhmmss(data.lta.t)}${isStale(data.lta.t, SUBS.lta.every) ? " · STALE" : ""}`; }
  const d = data[k]; if (!d) return s.err ? `error: ${s.err}` : "…";
  const stale = isStale(d.t, SUBS[k].every), bf = s.mode === "browser" ? " · browser fetch" : "";
  if (k === "taxis") return `${fmtNum(d.n)} · as of ${hhmmss(d.feed_t || d.t)}${stale ? " · STALE" : ""}${bf}`;
  if (k === "cams") return `${fmtNum(d.n)} · as of ${hhmmss(d.feed_t || d.t)}${stale ? " · STALE" : ""}${bf}`;
  if (k === "weather") { const n = (d.rain || []).length, wet = (d.rain || []).filter(x => x.mm > 0).length; return `${n} rain stations (${wet} wet) · ${(d.wind || []).length} wind · ${(d.temp || []).length} temp · ${hhmmss(d.readings_t?.rain || d.t)}${stale ? " · STALE" : ""}${bf}`; }
  return "";
}
const isStale = (iso, every) => { const a = ageOf(iso); return a == null || a > 3 * every; };
function updateMeta() {
  if (!subsEl) return;
  for (const k of Object.keys(SUBS)) { const el = subsEl.querySelector(`[data-meta="${k}"]`); if (!el) continue; const txt = metaFor(k); el.textContent = txt; el.style.color = /STALE|error|needs|no feed/.test(txt) ? "var(--amber, #f59e0b)" : "var(--muted)"; }
  if (mod._row) { let m = mod._row.querySelector(".tw-live-mode"); if (!m) { m = document.createElement("div"); m.className = "prov tw-live-mode"; mod._row.appendChild(m); }
    m.textContent = mode === "daemon" ? `feed: live_feed.py · status ${hhmmss(status?.t)} · ${Object.values(status?.sources || {}).filter(s => s.ok).length}/${Object.keys(status?.sources || {}).length} sources ok` : mode === "browser" ? (FORCE_MODE ? "feed: browser fetch forced by ?live=browser (dev)" : `feed: browser fetch — live_feed.py ${statusErr ? "not running" : "stale"} (start pipeline/twin/live_feed.sh)`) : "feed: checking…"; }
}
function ensureAttrib(list) {
  const el = document.querySelector("#attrib"); if (!el) return;
  const have = new Set([...el.querySelectorAll("span")].map(s => s.textContent.trim()));
  for (const s of list) if (!have.has(s)) el.insertAdjacentHTML("beforeend", `<span>${esc(s)}</span>`);
}

/* ---------- module ---------- */
const mod = {
  id: "live", label: "Live feeds", group: "Live", defaultOn: true, live: true, simulated: false,
  provenance: "data.gov.sg (LTA taxis + traffic cameras, NEA weather) via live_feed.py; LTA DataMall with a key",
  legend: [["#ffd21f", "taxi"], ["#38bdf8", "camera"], ["#3b82f6", "rain (5 min)"], ["#22d3ee", "wind"], ["#f59e0b", "temperature"]],
  attribution: ATTR,
  async init(_T) {
    T = _T; scene = T.scene; loadPrefs(); CAM_GLYPH = cameraGlyph(); WARN_GLYPH = warnGlyph();
    /* shared value objects (Cesium clones or only reads them; nothing here mutates them) — no per-item allocation of these on a poll */
    SH = { taxiScale: new C.NearFarScalar(1500, 1.6, 80000, 0.45), camScale: new C.NearFarScalar(1000, 1.2, 60000, 0.5), incScale: new C.NearFarScalar(1000, 1.2, 80000, 0.5),
           camOffset: new C.Cartesian2(0, -34), incOffset: new C.Cartesian2(0, -36), dd30: new C.DistanceDisplayCondition(0, 30000), dd40: new C.DistanceDisplayCondition(0, 40000), dd90: new C.DistanceDisplayCondition(0, 90000), ink: col("#0b1020") };
    root = scene.primitives.add(new C.PrimitiveCollection());
    taxiPts = root.add(new C.PointPrimitiveCollection());
    camBB = root.add(new C.BillboardCollection({ scene })); camLabels = root.add(new C.LabelCollection({ scene }));   // camPoles = one Primitive, made per rebuild in renderCams
    wxRoot = root.add(new C.PrimitiveCollection()); tempLabels = root.add(new C.LabelCollection({ scene }));         // windLines = one Primitive under wxRoot, made in renderWeather
    psiRoot = root.add(new C.PrimitiveCollection()); psiLabels = psiRoot.add(new C.LabelCollection({ scene }));
    ltaRoot = root.add(new C.PrimitiveCollection()); incBB = ltaRoot.add(new C.BillboardCollection({ scene })); incLabels = root.add(new C.LabelCollection({ scene }));
    buildSubRows(); ensureAttrib(ATTR); applySubVisibility();
    T.on("labels", () => applySubVisibility());
    await pollStatus(); step(); timer = setInterval(step, 2000);
  },
  /* main.js stops calling onCamera while the layer is off and always follows setVisible(true) with onCamera(lastCam), so the band is
     forgotten on hide: the area overlays are then built once for the real band instead of first for the band remembered from before */
  setVisible(on) { visible = on; root.show = on; if (!on) band = null; applySubVisibility(); if (on) for (const k of Object.keys(POLLERS)) if (!data[k]) st[k].nextAt = 0; },
  /* ≤ 4×/s from main.js: only the band matters here (area overlays are island-only); same band → nothing to do, no allocation */
  onCamera(cam) { const b = bandOf(cam); if (b === band) return; band = b; syncAreas(); updateMeta(); },
  pick(picked) {
    const id = picked?.id; if (!id || id.module !== "live") return;
    const [kind, rest] = String(id.key).split(/:(.*)/s);
    if (kind === "taxi") return taxiCard(); if (kind === "cam") return camCard(rest);
    if (kind === "rain" || kind === "wind" || kind === "temp") return weatherCard(kind, rest); if (kind === "psi") return psiCard(rest);
    if (kind === "inc") return ltaCard("inc", +rest); if (kind === "band") return ltaCard("band", +rest);
  },
  search(q) {
    const s = q.toLowerCase(), out = [];
    for (const c of data.cams?.cams || []) if (`camera ${c.id} ${areaOf(c.lon, c.lat)}`.toLowerCase().includes(s)) out.push({ label: `Traffic camera ${c.id}`, sub: areaOf(c.lon, c.lat), lon: c.lon, lat: c.lat, height: 220, id: `cam:${c.id}`, module: "live" });
    for (const w of data.weather?.rain || []) if (w.name?.toLowerCase().includes(s)) out.push({ label: w.name, sub: `NEA rain station · ${fmtNum(w.mm, 1)} mm`, lon: w.lon, lat: w.lat, height: 900, id: `rain:${w.id}`, module: "live" });
    return out.slice(0, 8);
  },
  /* feed totals first, in the order the coverage board (main.js, first 12 entries per module) has always shown — lta_needs_key stays on it;
     then the band and what is on screen right now (0 when the layer, the sub-row or the band hides it) */
  stats() {
    const w = data.weather || {}, l = data.lta || {}, rain = w.rain || [], wet = rain.filter(x => x.mm > 0).length, on = (coll, n) => visible && coll?.show ? n : 0;
    return { taxis: data.taxis?.n ?? 0, taxi_points: on(taxiPts, taxiPts?.length ?? 0), cameras: data.cams?.n ?? 0, rain_stations: rain.length, wet_stations: wet,
             wind_stations: (w.wind || []).length, temp_stations: (w.temp || []).length, psi_regions: Object.keys(data.forecast?.psi?.regions || {}).length,
             forecast_areas: data.forecast?.two_hr?.areas?.length ?? 0, speedbands: (l.speedbands || []).length, incidents: (l.incidents || []).length, lta_needs_key: l.needs_key ? 1 : 0,
             taxi_age_s: ageOf(data.taxis?.t) ?? -1, status_age_s: ageOf(status?.t) ?? -1, browser_fetch: mode === "browser" ? 1 : 0, sources_ok: Object.values(status?.sources || {}).filter(s => s.ok).length,
             band: band || "—", camera_points: on(camBB, camBB?.length ?? 0), rain_marks_drawn: on(wxRoot, drawn.rainMarks), rain_areas_on: SUBS.rainArea.on ? 1 : 0, rain_areas_drawn: drawn.rainAreas,
             wind_drawn: on(wxRoot, drawn.wind), temp_drawn: on(tempLabels, drawn.temp), psi_on: SUBS.psi.on ? 1 : 0, psi_labels_drawn: on(psiLabels, drawn.psiLabels), psi_tint_drawn: drawn.psiTint,
             forecast_areas_drawn: 0, speedbands_drawn: on(ltaRoot, drawn.bands), incidents_drawn: on(ltaRoot, drawn.incidents) };
  },
  destroy() { if (timer) clearInterval(timer); timer = null; scene.primitives.remove(root); },
};
export default mod;
