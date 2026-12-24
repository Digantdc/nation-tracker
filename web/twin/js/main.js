/* Singapore twin — viewer core (lane V1). Boots CesiumJS, owns window.TWIN (CONTRACT §4), the layer panel, picking,
   camera modes, search, clock and status. Modules live in one file each (see config.js). */
import cfg, { DEV } from "./config.js?v=1";
import { throttle, debounce, esc, clamp, deg, rad, offsetM, bearing } from "./util.js?v=1";

const C = window.Cesium;
const $ = s => document.querySelector(s);
const log = (...a) => console.info("[twin]", ...a);
const SG_TZ = "Asia/Singapore";

/* ---------------- theme ---------------- */
function themeName() {
  const t = document.documentElement.dataset.theme;
  if (t === "light" || t === "dark") return t;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/* ---------------- TWIN namespace ---------------- */
const listeners = new Map();
const T = window.TWIN = {
  viewer: null, scene: null, cfg, DEV, version: cfg.version,
  state: { mode: "orbit", time: null, underground: false, quality: "high", lighting: false, theme: themeName(), labels: true, shadows: false },
  modules: new Map(),
  on(evt, fn) { if (!listeners.has(evt)) listeners.set(evt, new Set()); listeners.get(evt).add(fn); return () => listeners.get(evt)?.delete(fn); },
  off(evt, fn) { listeners.get(evt)?.delete(fn); },
  emit(evt, payload) { const s = listeners.get(evt); if (!s) return; for (const fn of [...s]) { try { fn(payload); } catch (e) { console.error(`[twin] listener for "${evt}" failed`, e); } } },
  palette() {
    const cs = getComputedStyle(document.documentElement), v = k => cs.getPropertyValue(k).trim();
    return { bg: v("--bg"), panel: v("--panel"), text: v("--text"), muted: v("--muted"), accent: v("--accent"), line: v("--line"),
             blue: v("--blue"), green: v("--green"), amber: v("--amber"), red: v("--red"), violet: v("--violet"), cyan: v("--cyan"), light: v("--is-light") === "1" };
  },
};

/* ---------------- geo helpers ---------------- */
const G = cfg.grid;
T.geo = {
  toCartesian: (lon, lat, h = 0) => C.Cartesian3.fromDegrees(lon, lat, h),
  tileOf: (lon, lat) => [Math.floor((lon - G.lon0) / G.cell), Math.floor((lat - G.lat0) / G.cell)],
  tileKey: (lon, lat) => T.geo.tileOf(lon, lat).join("_"),
  tileOrigin: (tx, ty) => [G.lon0 + tx * G.cell, G.lat0 + ty * G.cell],
  tileRect: (tx, ty) => [G.lon0 + tx * G.cell, G.lat0 + ty * G.cell, G.lon0 + (tx + 1) * G.cell, G.lat0 + (ty + 1) * G.cell],
  decode(o, flat) { const out = new Array(flat.length); for (let i = 0; i < flat.length; i += 2) { out[i] = o[0] + flat[i] * 1e-6; out[i + 1] = o[1] + flat[i + 1] * 1e-6; } return out; },
  groundHeight(lon, lat) { const h = T.scene?.globe.getHeight(C.Cartographic.fromDegrees(lon, lat)); return Number.isFinite(h) ? h : (T.terrain?.heightAt(lon, lat) ?? 0); },
  cameraCarto() { const c = C.Cartographic.fromCartesian(T.scene.camera.positionWC); return { lon: deg(c.longitude), lat: deg(c.latitude), height: c.height }; },
};

/* ---------------- data helpers ---------------- */
const memo = new Map();
T.data = {
  url: path => `data/${path}${path.includes("?") ? "&" : "?"}v=${T.data.stamp}`,
  stamp: Date.now().toString(36),
  async json(path, opts = {}) {
    const key = path; if (!opts.fresh && memo.has(key)) return memo.get(key);
    const p = fetch(T.data.url(path), { cache: opts.fresh ? "no-store" : "default" }).then(r => { if (!r.ok) throw new Error(`${r.status} ${path}`); return r.json(); });
    if (!opts.fresh) { memo.set(key, p); p.catch(() => memo.delete(key)); }
    return p;
  },
  async geojson(url) { const r = await fetch(url); if (!r.ok) throw new Error(`${r.status} ${url}`); return r.json(); },
  tilesInView: () => lastCam ? lastCam.tiles.slice() : [],
};

/* ---------------- UI: card, toast, tooltip, hint ---------------- */
const ui = T.ui = {
  _card: null,
  badges(list) { return list?.length ? `<span class="tw-badges">${list.map(b => `<span class="tw-b ${esc(b.kind || "")}" title="${esc(b.title || "")}">${esc(b.text)}</span>`).join("")}</span>` : ""; },
  rows(rows) {
    if (!rows?.length) return "";
    return `<div class="rows">${rows.filter(r => r && r[1] !== null && r[1] !== undefined && r[1] !== "").map(r =>
      `<div class="r"><span>${esc(r[0])}</span><span>${r[2]?.html ? r[1] : esc(r[1])}</span></div>`).join("")}</div>`;
  },
  section(s) {
    return `<div class="sec" data-sec="${esc(s.id || "")}"><h3>${esc(s.title || "")}${s.badge ? ui.badges([s.badge]) : ""}</h3>${s.rows ? ui.rows(s.rows) : ""}${s.html || ""}</div>`;
  },
  card(card) {
    const el = $("#card");
    if (!card) { ui._card = null; el.classList.remove("open"); el.innerHTML = ""; T.emit("card", null); return; }
    ui._card = card;
    el.innerHTML = `<div class="hd"><h2>${esc(card.title || "")}</h2>${card.subtitle ? `<div class="sub">${esc(card.subtitle)}</div>` : ""}${ui.badges(card.badges)}<button class="tw-ib x" title="Close (esc)">✕</button></div>` +
      (card.image ? `<img class="hero" src="${esc(card.image)}" alt="">` : "") + ui.rows(card.rows) + (card.html ? `<div class="html">${card.html}</div>` : "") +
      (card.sections || []).map(ui.section).join("") +
      (card.actions?.length ? `<div class="acts">${card.actions.map((a, i) => `<button data-act="${i}" title="${esc(a.title || "")}">${esc(a.label)}</button>`).join("")}</div>` : "") +
      (card.source ? `<div class="src">${esc(card.source)}</div>` : "");
    el.classList.add("open");
    el.querySelector(".x").onclick = () => ui.card(null);
    el.querySelectorAll("[data-act]").forEach(b => b.onclick = () => { try { card.actions[+b.dataset.act].run(); } catch (e) { console.error(e); ui.toast("Action failed: " + e.message); } });
    T.emit("card", card);
  },
  /* Replace (or append) one section of the card currently shown, if `card` is still the one on screen. */
  cardSection(card, sec) {
    if (ui._card !== card) return false;
    const el = $("#card"); let node = el.querySelector(`[data-sec="${CSS.escape(sec.id || "")}"]`);
    const html = ui.section(sec);
    if (node) node.outerHTML = html; else { const acts = el.querySelector(".acts, .src"); acts ? acts.insertAdjacentHTML("beforebegin", html) : el.insertAdjacentHTML("beforeend", html); }
    card.sections = (card.sections || []).filter(s => s.id !== sec.id).concat([sec]);
    return true;
  },
  current: () => ui._card,
  toast(text, ms = 2600) { const el = $("#toast"); el.textContent = text; el.classList.add("show"); clearTimeout(ui._tt); ui._tt = setTimeout(() => el.classList.remove("show"), ms); },
  hint(text, ms = 4500) { const el = $("#hint"); el.textContent = text; el.classList.add("show"); clearTimeout(ui._ht); ui._ht = setTimeout(() => el.classList.remove("show"), ms); },
  tooltip(text, x, y) {
    const el = $("#tooltip"); if (!text) { el.classList.remove("show"); return; }
    el.textContent = text; el.classList.add("show");
    const r = el.getBoundingClientRect(); el.style.left = Math.min(x + 14, innerWidth - r.width - 8) + "px"; el.style.top = Math.min(y + 16, innerHeight - r.height - 8) + "px";
  },
};

/* ---------------- status pill ---------------- */
const statusParts = new Map();
T.status = {
  set(key, text, cls) { statusParts.set(key, { text, cls }); const el = $(`#st${key[0].toUpperCase()}${key.slice(1)}`); if (el) { el.textContent = text; el.className = cls || (key === "depth" ? "tw-depth" : ""); } },
};

/* ---------------- boot ---------------- */
let viewer, scene, camera, canvas, lastCam = null, driveFn = null, followFn = null, followOpts = null;
const keys = new Set();
let walkEye = cfg.walk.eye;

async function makeTerrain() {
  try {
    const meta = await T.data.json(`${cfg.paths.terrain}/terrain.json`);
    const grid = await loadHeightGrid(meta);
    const W = meta.w, H = meta.h, [bw, bs, be, bn] = meta.bbox;
    const heightAt = (lon, lat) => {
      const fx = (lon - bw) / (be - bw) * (W - 1), fy = (bn - lat) / (bn - bs) * (H - 1);
      if (fx < 0 || fy < 0 || fx > W - 1 || fy > H - 1) return 0;
      const x0 = Math.floor(fx), y0 = Math.floor(fy), x1 = Math.min(W - 1, x0 + 1), y1 = Math.min(H - 1, y0 + 1), tx = fx - x0, ty = fy - y0;
      const v = (x, y) => grid[y * W + x];
      return (v(x0, y0) * (1 - tx) + v(x1, y0) * tx) * (1 - ty) + (v(x0, y1) * (1 - tx) + v(x1, y1) * tx) * ty;
    };
    T.terrain = { meta, heightAt };
    const ts = new C.GeographicTilingScheme(), N = 32;
    log("terrain: custom heightmap", meta.source || "");
    return new C.CustomHeightmapTerrainProvider({ width: N, height: N, tilingScheme: ts, callback(x, y, level) {
      const rect = ts.tileXYToRectangle(x, y, level), out = new Float32Array(N * N);
      const w = deg(rect.west), e = deg(rect.east), s = deg(rect.south), n = deg(rect.north);
      for (let j = 0; j < N; j++) { const lat = n - (n - s) * j / (N - 1); for (let i = 0; i < N; i++) out[j * N + i] = heightAt(w + (e - w) * i / (N - 1), lat); }
      return out;
    } });
  } catch (e) { log("terrain: flat ellipsoid (" + (e.message || e) + ")"); return new C.EllipsoidTerrainProvider(); }
}
async function loadHeightGrid(meta) {
  const scale = meta.scale ?? 0.1, offset = meta.offset ?? 0;
  if (meta.bin) { const buf = await (await fetch(T.data.url(`${cfg.paths.terrain}/${meta.bin}`))).arrayBuffer(); const u = new Uint16Array(buf); const g = new Float32Array(u.length); for (let i = 0; i < u.length; i++) g[i] = u[i] * scale + offset; return g; }
  const img = new Image(); img.src = T.data.url(`${cfg.paths.terrain}/heights.png`); await img.decode();
  const cv = document.createElement("canvas"); cv.width = meta.w; cv.height = meta.h; const ctx = cv.getContext("2d", { willReadFrequently: true }); ctx.drawImage(img, 0, 0);
  const px = ctx.getImageData(0, 0, meta.w, meta.h).data, g = new Float32Array(meta.w * meta.h);
  console.warn("[twin] terrain PNG decoded through canvas = 8-bit precision; add terrain.json.bin (raw uint16 LE) for full precision");
  for (let i = 0; i < g.length; i++) g[i] = px[i * 4] * 257 * scale + offset;
  return g;
}

function makeImagery(theme) {
  const style = theme === "dark" ? cfg.onemap.dark : cfg.onemap.light;
  return new C.UrlTemplateImageryProvider({ url: cfg.onemap.url(style), minimumLevel: 8, maximumLevel: cfg.onemap.max,
    rectangle: C.Rectangle.fromDegrees(103.55, 1.12, 104.15, 1.50), credit: new C.Credit(cfg.onemap.credit), tilingScheme: new C.WebMercatorTilingScheme() });
}

function sgHour(d = new Date()) { return +new Intl.DateTimeFormat("en-SG", { timeZone: SG_TZ, hour: "2-digit", hour12: false }).format(d); }

async function boot() {
  const splashMsg = $("#splashMsg");
  splashMsg.textContent = "terrain…";
  const terrainProvider = await makeTerrain();
  splashMsg.textContent = "scene…";
  viewer = T.viewer = new C.Viewer("cesiumContainer", {
    baseLayer: new C.ImageryLayer(makeImagery(T.state.theme)), terrainProvider,
    geocoder: false, baseLayerPicker: false, animation: false, timeline: false, infoBox: false, selectionIndicator: false, homeButton: false,
    sceneModePicker: false, navigationHelpButton: false, fullscreenButton: false, vrButton: false, creditContainer: $("#credits"),
    shadows: false, requestRenderMode: false, skyAtmosphere: new C.SkyAtmosphere(), msaaSamples: 4,
    contextOptions: { webgl: { powerPreference: "high-performance", antialias: true } },
  });
  scene = T.scene = viewer.scene; camera = scene.camera; canvas = scene.canvas;
  const globe = scene.globe;
  globe.depthTestAgainstTerrain = true;
  globe.baseColor = C.Color.fromCssColorString(T.state.theme === "dark" ? "#0d1116" : "#dfe6ee");
  globe.showGroundAtmosphere = true;
  globe.undergroundColor = C.Color.fromCssColorString("#2a241c");
  globe.undergroundColorAlphaByDistance = new C.NearFarScalar(100, 0.0, 4000, 0.9);
  globe.translucency.enabled = false;
  scene.fog.enabled = true; scene.fog.density = 0.00012; scene.fog.screenSpaceErrorFactor = 2;
  scene.postProcessStages.fxaa.enabled = true;
  scene.screenSpaceCameraController.minimumZoomDistance = 1.5;
  scene.screenSpaceCameraController.enableCollisionDetection = true;
  scene.skyBox && (scene.skyBox.show = true);
  viewer.resolutionScale = 1;
  // clock on real time
  const clock = viewer.clock;
  clock.currentTime = C.JulianDate.fromDate(new Date()); clock.clockStep = C.ClockStep.SYSTEM_CLOCK_MULTIPLIER; clock.multiplier = 1; clock.shouldAnimate = true; clock.clockRange = C.ClockRange.UNBOUNDED;
  // lighting: sun by day, fixed studio light at night (toggle ☀)
  const h = sgHour(); setLighting(h >= 7 && h < 19);
  // home view
  camera.setView({ destination: C.Cartesian3.fromDegrees(cfg.home.lon, cfg.home.lat, cfg.home.height), orientation: { heading: rad(cfg.home.heading), pitch: rad(cfg.home.pitch), roll: 0 } });

  wireHeader(); wirePanel(); wirePicking(); wireKeys(); wireCamera(); wireClock(); wireStatus(); wireLive();
  $("#attrib").insertAdjacentHTML("beforeend", cfg.attribution.map(a => `<span>${esc(a)}</span>`).join(""));
  if (DEV) { $("#phase").textContent = "phase 1 · DEV DATA"; $("#dataNote").textContent = "dev tiles (HDB + official footprints)"; }
  T.emit("ready", T);
  splashMsg.textContent = "layers…";
  // modules
  await Promise.all(cfg.modules.map(p => import(`${p}?v=${cfg.version}`).then(m => T.register(m.default)).catch(e => {
    if (/Failed to fetch dynamically imported module|404|Importing a module script failed/i.test(String(e?.message || e))) log(`module ${p} not present yet`); else console.error(`[twin] module ${p} failed`, e);
  })));
  $("#layersMeta").textContent = `${T.modules.size} module${T.modules.size === 1 ? "" : "s"}`;
  dispatchCamera();
  const hide = () => $("#splash").classList.add("gone");
  const once = scene.postRender.addEventListener(() => { if (globe.tilesLoaded) { once(); hide(); } }); setTimeout(hide, 6000);
  window.addEventListener("beforeunload", () => { for (const m of T.modules.values()) { try { m.destroy?.(); } catch {} } try { viewer.destroy(); } catch {} });
}

/* ---------------- lighting / theme ---------------- */
function setLighting(sun) {
  T.state.lighting = sun;
  if (sun) { scene.light = new C.SunLight(); scene.globe.enableLighting = true; }
  else {
    const enu = C.Transforms.eastNorthUpToFixedFrame(C.Cartesian3.fromDegrees(103.85, 1.30, 0));
    const east = C.Matrix4.getColumn(enu, 0, new C.Cartesian3()), north = C.Matrix4.getColumn(enu, 1, new C.Cartesian3()), up = C.Matrix4.getColumn(enu, 2, new C.Cartesian3());
    const d = new C.Cartesian3(); C.Cartesian3.multiplyByScalar(up, -1, d);
    C.Cartesian3.add(d, C.Cartesian3.multiplyByScalar(east, 0.45, new C.Cartesian3()), d); C.Cartesian3.add(d, C.Cartesian3.multiplyByScalar(north, -0.3, new C.Cartesian3()), d);
    C.Cartesian3.normalize(d, d);
    scene.light = new C.DirectionalLight({ direction: d, intensity: 2.2 }); scene.globe.enableLighting = false;
  }
  $("#sun").classList.toggle("on", sun); T.emit("lighting", sun);
}
function applyTheme(theme) {
  T.state.theme = theme; document.documentElement.dataset.theme = theme;
  const layers = viewer.imageryLayers; layers.removeAll(); layers.addImageryProvider(makeImagery(theme));
  scene.globe.baseColor = C.Color.fromCssColorString(theme === "dark" ? "#0d1116" : "#dfe6ee");
  T.emit("theme", theme);
}

/* ---------------- header ---------------- */
function wireHeader() {
  $("#modes").addEventListener("click", e => { const b = e.target.closest("button[data-mode]"); if (b && !b.disabled) T.camera.mode(b.dataset.mode); });
  const sel = $("#viewpoints");
  for (const v of cfg.viewpoints) { const o = document.createElement("option"); o.value = v.id; o.textContent = v.label; sel.appendChild(o); }
  sel.addEventListener("change", () => { if (sel.value) T.viewpoint(sel.value); sel.value = ""; sel.blur(); });
  $("#theme").addEventListener("click", () => { const t = T.state.theme === "dark" ? "light" : "dark"; try { localStorage.setItem("sgnt-theme", t); } catch {} applyTheme(t); });
  window.addEventListener("storage", e => { if (e.key === "sgnt-theme" && (e.newValue === "light" || e.newValue === "dark") && e.newValue !== T.state.theme) applyTheme(e.newValue); });
  $("#sun").addEventListener("click", () => setLighting(!T.state.lighting));
  $("#helpBtn").addEventListener("click", () => $("#help").classList.toggle("open"));
  $("#helpClose").addEventListener("click", () => $("#help").classList.remove("open"));
  $("#help").addEventListener("click", e => { if (e.target === e.currentTarget) e.currentTarget.classList.remove("open"); });
  $("#playPause").addEventListener("click", togglePlay);
  $("#speed").addEventListener("click", cycleSpeed);
  wireSearch();
}
function togglePlay() { const c = viewer.clock; c.shouldAnimate = !c.shouldAnimate; $("#playPause").textContent = c.shouldAnimate ? "❚❚" : "▶"; T.emit("time", { playing: c.shouldAnimate, speed: c.multiplier, date: C.JulianDate.toDate(c.currentTime) }); }
function cycleSpeed() { const c = viewer.clock, i = cfg.speeds.indexOf(c.multiplier); c.multiplier = cfg.speeds[(i + 1) % cfg.speeds.length]; $("#speed").textContent = `${c.multiplier}×`; T.emit("time", { playing: c.shouldAnimate, speed: c.multiplier, date: C.JulianDate.toDate(c.currentTime) }); }

/* ---------------- viewpoints ---------------- */
T.viewpoint = id => {
  const v = cfg.viewpoints.find(x => x.id === id); if (!v) return;
  ui.card(null);
  if (v.stand) { T.camera.mode("fly"); } else if (T.state.mode !== "orbit") T.camera.mode("orbit");
  T.camera.flyTo({ lon: v.lon, lat: v.lat, height: v.height, heading: v.heading, pitch: v.pitch, duration: 2.2 });
  if (v.note) setTimeout(() => ui.toast(v.note, 5000), 1200);
  if (v.stand) ui.hint("Drag to look around · W A S D to move · 1 returns to orbit");
};

/* ---------------- search ---------------- */
function wireSearch() {
  const input = $("#search"), box = $("#searchResults"); let results = [], sel = -1, focused = false;
  const render = () => {
    if (!results.length) { box.innerHTML = input.value.trim().length >= 2 ? `<div class="empty">No match</div>` : ""; box.classList.toggle("open", !!box.innerHTML); return; }
    box.innerHTML = results.map((r, i) => `<div data-i="${i}" class="${i === sel ? "sel" : ""}"><span>${esc(r.label)}</span><small>${esc(r.sub || "")}</small></div>`).join(""); box.classList.add("open");
  };
  const run = debounce(async () => {
    const q = input.value.trim(); if (q.length < 2) { results = []; render(); return; }
    const out = [];
    for (const m of T.modules.values()) { if (!m.search || !m._on) continue; try { const r = await m.search(q); if (Array.isArray(r)) for (const x of r) out.push({ ...x, module: m.id }); } catch (e) { console.warn("[twin] search", m.id, e); } }
    if (input.value.trim() !== q) return;
    results = out.slice(0, 14); sel = results.length ? 0 : -1; render();
  }, 160);
  const choose = i => { const r = results[i]; if (!r) return; box.classList.remove("open"); input.value = r.label; input.blur(); goTo(r); };
  const goTo = r => {
    ui.card(null); if (T.state.mode !== "orbit") T.camera.mode("orbit");
    T.camera.flyTo({ lon: r.lon, lat: r.lat, height: r.height ?? 500, heading: 0, pitch: -42, duration: 1.8 });
    T.emit("search:select", r);
  };
  input.addEventListener("focus", () => { if (!focused) { focused = true; T.emit("search:focus"); } if (results.length) box.classList.add("open"); });
  input.addEventListener("input", run);
  input.addEventListener("keydown", e => {
    if (e.key === "ArrowDown") { sel = Math.min(results.length - 1, sel + 1); render(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); render(); e.preventDefault(); }
    else if (e.key === "Enter") { if (sel >= 0) choose(sel); }
    else if (e.key === "Escape") { box.classList.remove("open"); input.blur(); }
    e.stopPropagation();
  });
  box.addEventListener("mousedown", e => { const d = e.target.closest("[data-i]"); if (d) { e.preventDefault(); choose(+d.dataset.i); } });
  document.addEventListener("click", e => { if (!e.target.closest(".tw-search")) box.classList.remove("open"); });
}

/* ---------------- layer panel ---------------- */
let layerPrefs = {}; try { layerPrefs = JSON.parse(localStorage.getItem("sgtwin-layers") || "{}"); } catch {}
function savePrefs() { try { localStorage.setItem("sgtwin-layers", JSON.stringify(layerPrefs)); } catch {} }
function groupEl(name) {
  const root = $("#layerGroups"); let el = root.querySelector(`[data-group="${CSS.escape(name)}"]`);
  if (el) return el;
  el = document.createElement("div"); el.dataset.group = name; el.innerHTML = `<div class="tw-grp">${esc(name)}</div>`;
  const order = cfg.groups, idx = order.indexOf(name);
  const next = [...root.children].find(c => { const j = order.indexOf(c.dataset.group); return j === -1 ? idx !== -1 : j > idx; });
  root.insertBefore(el, next || null); return el;
}
function badgesFor(mod) {
  if (mod.badges) return mod.badges;
  const b = [], prov = (mod.provenance || "").toLowerCase();
  if (/data\.gov|official|hdb|\bura\b|\blta\b|\bsla\b|nparks|\bnea\b|caas|\bmpa\b|singstat|\bspf\b|scdf|\bmoe\b|\bmoh\b|\bpub\b|\bema\b|master plan|onemap|government/.test(prov)) b.push({ text: "official", kind: "official" });
  if (/openstreetmap|\bosm\b/.test(prov)) b.push({ text: "OSM", kind: "osm" });
  if (mod.live) b.push({ text: "live", kind: "live" }); if (mod.simulated) b.push({ text: "sim", kind: "sim" }); if (mod.approx) b.push({ text: "approx", kind: "approx" });
  if (DEV && mod.id === "buildings") b.push({ text: "dev data", kind: "dev", title: "temporary development tiles" });
  return b;
}
function renderLayerRow(mod) {
  const g = groupEl(mod.group || "City");
  const row = document.createElement("div"); row.className = `tw-mod pending ${mod._on ? "" : "off"}`; row.dataset.mod = mod.id;
  const leg = mod.legend?.length ? `<div class="leg ${mod.legendKind === "line" ? "line" : ""}">${mod.legend.map(l => `<span><i style="background:${esc(l[0])}"></i>${esc(l[1])}</span>`).join("")}</div>` : "";
  row.innerHTML = `<label class="row"><input type="checkbox" ${mod._on ? "checked" : ""}><span class="name">${esc(mod.label || mod.id)}</span>${ui.badges(badgesFor(mod))}</label>` +
    (mod.provenance ? `<div class="prov">${esc(mod.provenance)}</div>` : "") + leg;
  row.querySelector("input").addEventListener("change", e => setLayer(mod.id, e.target.checked));
  g.appendChild(row); mod._row = row;
}
function setLayer(id, on) {
  const mod = T.modules.get(id); if (!mod) return;
  mod._on = on; layerPrefs[id] = on; savePrefs();
  mod._row?.classList.toggle("off", !on); const cb = mod._row?.querySelector("input"); if (cb) cb.checked = on;
  if (mod._ready) { try { mod.setVisible?.(on); if (on && mod.onCamera) { if (!lastCam) dispatchCamera(); else mod.onCamera(lastCam); } } catch (e) { console.error(`[twin] setVisible ${id}`, e); } }
  T.emit("layer", { id, on });
}
T.layer = { set: setLayer, isOn: id => !!T.modules.get(id)?._on };
T.register = async function register(mod) {
  if (!mod || !mod.id) { console.warn("[twin] register: module without id", mod); return; }
  if (T.modules.has(mod.id)) { console.warn("[twin] duplicate module", mod.id); return; }
  T.modules.set(mod.id, mod);
  mod._on = mod.id in layerPrefs ? !!layerPrefs[mod.id] : mod.defaultOn !== false; mod._ready = false;
  renderLayerRow(mod);
  try { await mod.init?.(T); mod._ready = true; mod._row?.classList.remove("pending"); mod.setVisible?.(mod._on); if (mod._on && mod.onCamera && lastCam) mod.onCamera(lastCam); log(`module ${mod.id} ready`); }
  catch (e) { console.error(`[twin] module ${mod.id} init failed`, e); mod._row?.classList.add("pending"); mod._row?.querySelector(".name")?.insertAdjacentHTML("beforeend", ` <span class="tw-b" title="${esc(e.message || e)}">failed</span>`); }
  T.emit("module", { id: mod.id, ready: mod._ready });
};
T.sim = {
  registerDrive(fn) { driveFn = fn; const b = $('#modes [data-mode="drive"]'); b.disabled = !fn; b.title = fn ? "Ride a simulated vehicle (5)" : b.title; T.emit("drive:available", !!fn); },
};
function wirePanel() {
  $("#layersHide").addEventListener("click", () => $("#layers").classList.add("hide"));
  $("#layersShow").addEventListener("click", () => $("#layers").classList.remove("hide"));
  $("#shadows").addEventListener("change", e => { T.state.shadows = e.target.checked; viewer.shadows = e.target.checked; viewer.terrainShadows = e.target.checked ? C.ShadowMode.RECEIVE_ONLY : C.ShadowMode.DISABLED; T.emit("shadows", e.target.checked); });
  $("#labels").addEventListener("change", e => { T.state.labels = e.target.checked; T.emit("labels", e.target.checked); });
}

/* ---------------- picking ---------------- */
function groundAt(pos) {
  const ray = camera.getPickRay(pos); if (!ray) return null;
  let p = scene.globe.pick(ray, scene); if (!p) p = camera.pickEllipsoid(pos, scene.globe.ellipsoid); if (!p) return null;
  const c = C.Cartographic.fromCartesian(p); return { lon: deg(c.longitude), lat: deg(c.latitude), height: c.height, cartesian: p };
}
function visibleModules() { return [...T.modules.values()].filter(m => m._on && m._ready); }
function doPick(pos, drill) {
  let list; try { list = drill ? scene.drillPick(pos, 10) : [scene.pick(pos)]; } catch (e) { console.warn("[twin] pick", e); list = [undefined]; }
  const ground = groundAt(pos), mods = visibleModules();
  for (const picked of list) for (const mod of mods) {
    if (!mod.pick) continue; let card; try { card = mod.pick(picked, ground); } catch (e) { console.error(`[twin] pick in ${mod.id}`, e); }
    if (card) { if (!card.badges?.length && mod.badges) card.badges = mod.badges; ui.card(card); T.emit("pick", { picked, card, ground, module: mod.id, position: pos }); return; }
  }
  ui.card(null); T.emit("pick", { picked: undefined, ground, position: pos });
}
function wirePicking() {
  const handler = new C.ScreenSpaceEventHandler(canvas);
  handler.setInputAction(e => doPick(e.position, false), C.ScreenSpaceEventType.LEFT_CLICK);
  handler.setInputAction(e => doPick(e.position, true), C.ScreenSpaceEventType.LEFT_CLICK, C.KeyboardEventModifier.SHIFT);
  let lastHover = null;
  const hover = throttle(pos => {
    if (dragging) return;
    let picked; try { picked = scene.pick(pos); } catch { picked = undefined; }
    const tip = picked?.id?.tip; ui.tooltip(tip, pos.x, pos.y); canvas.style.cursor = picked?.id ? "pointer" : "";
    const key = picked?.id ? `${picked.id.module}:${picked.id.key}` : null;
    if (key !== lastHover) { lastHover = key; T.emit("hover", { picked, position: pos }); }
  }, 70);
  handler.setInputAction(e => hover(e.endPosition), C.ScreenSpaceEventType.MOUSE_MOVE);
  canvas.addEventListener("mouseleave", () => { ui.tooltip(null); if (lastHover) { lastHover = null; T.emit("hover", { picked: undefined }); } });
  T._pickHandler = handler;
}

/* ---------------- camera API + modes ---------------- */
let dragging = false;
T.camera = {
  info() { const c = T.geo.cameraCarto(); return { ...c, heading: deg(camera.heading), pitch: deg(camera.pitch), roll: deg(camera.roll) }; },
  flyTo({ lon, lat, height, heading = 0, pitch = -45, duration = 1.6, roll = 0, complete }) {
    ui.tooltip(null);
    camera.flyTo({ destination: C.Cartesian3.fromDegrees(lon, lat, height), orientation: { heading: rad(heading), pitch: rad(pitch), roll: rad(roll) }, duration, easingFunction: C.EasingFunction.QUADRATIC_IN_OUT, complete });
  },
  /* Place the eye at lon/lat, `above` metres over the ground, facing heading/pitch (degrees). */
  lookAt(lon, lat, above = cfg.walk.eye, heading = deg(camera.heading), pitch = 0) {
    const h = T.geo.groundHeight(lon, lat) + above;
    camera.setView({ destination: C.Cartesian3.fromDegrees(lon, lat, h), orientation: { heading: rad(heading), pitch: rad(pitch), roll: 0 } });
  },
  /* Point the camera at a target from a distance (helper for cards). */
  lookAtTarget(lon, lat, h, { distance = 300, heading = 30, pitch = -30, duration = 1.2 } = {}) {
    const back = distance * Math.cos(rad(-pitch)), up = distance * Math.sin(rad(-pitch)); const [elon, elat] = offsetM(lon, lat, heading + 180, back);
    T.camera.flyTo({ lon: elon, lat: elat, height: h + up, heading, pitch, duration });
  },
  follow(fn, opts) { followFn = fn || null; followOpts = { offsetBack: 12, offsetUp: 4, ...(opts || {}) }; },
  mode(m) {
    if (m === "drive" && !driveFn) { ui.toast("Drive waits for the traffic simulation module"); return; }
    if (m === T.state.mode) return;
    const prev = T.state.mode; leaveMode(prev); T.state.mode = m; enterMode(m, prev); ui.tooltip(null);
    document.querySelectorAll("#modes button").forEach(b => b.classList.toggle("on", b.dataset.mode === m));
    T.emit("mode", m);
  },
};
const ssc = () => scene.screenSpaceCameraController;
function leaveMode(m) {
  if (m === "underground") {
    T.state.underground = false; scene.globe.translucency.enabled = false; scene.globe.translucency.frontFaceAlpha = 1; ssc().enableCollisionDetection = true;
    const c = T.geo.cameraCarto(); if (c.height < 2) camera.setView({ destination: C.Cartesian3.fromDegrees(c.lon, c.lat, 40), orientation: { heading: camera.heading, pitch: rad(-25), roll: 0 } });
    T.status.set("depth", ""); T.emit("underground", false);
  }
  if (m === "drive") { T.camera.follow(null); }
  ssc().enableInputs = true; keys.clear();
}
function enterMode(m, prev) {
  if (m === "orbit") { ssc().enableCollisionDetection = true; ui.hint("Orbit: drag to turn · wheel to zoom · click for details"); }
  else if (m === "walk") {
    ssc().enableInputs = false;
    const c = T.geo.cameraCarto(); let lon = c.lon, lat = c.lat;
    const g = groundAt(new C.Cartesian2(canvas.clientWidth / 2, canvas.clientHeight / 2)); if (g && c.height > 40) { lon = g.lon; lat = g.lat; }
    const open = T.modules.get("buildings")?.nearestOpen; if (open) { try { [lon, lat] = open(lon, lat); } catch (e) { console.warn("[twin] nearestOpen", e); } }
    T.camera.lookAt(lon, lat, walkEye, deg(camera.heading), -2);
    ui.hint("Walk: W A S D move · shift runs · drag to look · Q/E eye height");
  }
  else if (m === "fly") { ssc().enableInputs = false; ui.hint("Fly: W A S D move · R/F up/down · shift ×5 · drag to look"); }
  else if (m === "underground") {
    T.state.underground = true; ssc().enableCollisionDetection = false; scene.globe.translucency.enabled = true; scene.globe.translucency.frontFaceAlpha = 1;
    ui.hint("Underground: wheel / F to descend (to −80 m) · drag to turn · the surface fades near the ground"); T.emit("underground", true);
  }
  else if (m === "drive") { ssc().enableInputs = false; try { driveFn(T); } catch (e) { console.error("[twin] drive", e); ui.toast("Drive failed to start"); } ui.hint("Drive: riding a simulated vehicle · 1 returns to orbit"); }
}

/* ---------------- keyboard + motion ---------------- */
function typing() { const a = document.activeElement; return a && (a.tagName === "INPUT" || a.tagName === "SELECT" || a.tagName === "TEXTAREA"); }
function wireKeys() {
  window.addEventListener("keydown", e => {
    if (typing()) return;
    const k = e.key;
    if (k === "?" ) { $("#help").classList.toggle("open"); return; }
    if (k === "Escape") { $("#help").classList.remove("open"); ui.card(null); return; }
    if (k === "/") { e.preventDefault(); $("#search").focus(); return; }
    if (k === "1") return T.camera.mode("orbit"); if (k === "2") return T.camera.mode("walk"); if (k === "3") return T.camera.mode("fly"); if (k === "4") return T.camera.mode("underground"); if (k === "5") return T.camera.mode("drive");
    if (k === " ") { e.preventDefault(); return togglePlay(); } if (k === ".") return cycleSpeed();
    if (k === "l" || k === "L") return $("#layers").classList.toggle("hide");
    if (["w", "a", "s", "d", "q", "e", "r", "f", "W", "A", "S", "D", "Q", "E", "R", "F", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Shift"].includes(k)) { keys.add(k.toLowerCase()); if (k.startsWith("Arrow")) e.preventDefault(); }
  });
  window.addEventListener("keyup", e => keys.delete(e.key.toLowerCase()));
  window.addEventListener("blur", () => keys.clear());
  // mouse look in walk / fly; wheel = eye height (walk) or dolly (fly)
  let last = null;
  canvas.addEventListener("pointerdown", e => { if (e.button !== 0 || !(T.state.mode === "walk" || T.state.mode === "fly")) return; dragging = true; last = { x: e.clientX, y: e.clientY }; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointermove", e => {
    if (!dragging || !last) return; const dx = e.clientX - last.x, dy = e.clientY - last.y; last = { x: e.clientX, y: e.clientY };
    const s = cfg.walk.lookSensitivity; const heading = camera.heading + dx * s, pitch = clamp(camera.pitch - dy * s, rad(-89), rad(89));
    camera.setView({ destination: camera.positionWC, orientation: { heading, pitch, roll: 0 } });
  });
  const stop = () => { dragging = false; last = null; }; canvas.addEventListener("pointerup", stop); canvas.addEventListener("pointercancel", stop);
  canvas.addEventListener("wheel", e => {
    if (T.state.mode === "walk") { e.preventDefault(); walkEye = clamp(walkEye - Math.sign(e.deltaY) * 0.1, cfg.walk.minEye, cfg.walk.maxEye); const c = T.geo.cameraCarto(); T.camera.lookAt(c.lon, c.lat, walkEye, deg(camera.heading), deg(camera.pitch)); }
    else if (T.state.mode === "fly") { e.preventDefault(); camera.moveForward(-Math.sign(e.deltaY) * 8); }
  }, { passive: false });
  // per-frame motion
  let tPrev = performance.now();
  scene.preUpdate.addEventListener(() => {
    const now = performance.now(), dt = Math.min(0.1, (now - tPrev) / 1000); tPrev = now;
    stepMotion(dt); stepFollow(); stepUnderground();
    for (const m of T.modules.values()) if (m._on && m._ready && m.tick) { try { m.tick(dt, T.state.time || new Date()); } catch (e) { console.error(`[twin] tick ${m.id}`, e); m.tick = null; } }
  });
}
function stepMotion(dt) {
  const mode = T.state.mode; if (!keys.size) return;
  const has = k => keys.has(k), shift = has("shift");
  const fwd = (has("w") || has("arrowup") ? 1 : 0) - (has("s") || has("arrowdown") ? 1 : 0);
  const str = (has("d") || has("arrowright") ? 1 : 0) - (has("a") || has("arrowleft") ? 1 : 0);
  const vert = (has("r") || has("e") ? 1 : 0) - (has("f") || has("q") ? 1 : 0);
  if (mode === "walk") {
    const c = T.geo.cameraCarto(); let lon = c.lon, lat = c.lat;
    const sp = (shift ? cfg.walk.run : cfg.walk.speed) * dt;
    if (fwd || str) { const ang = deg(camera.heading) + deg(Math.atan2(str, fwd)); [lon, lat] = offsetM(lon, lat, ang, sp); }
    if (vert) walkEye = clamp(walkEye + vert * 0.8 * dt, cfg.walk.minEye, cfg.walk.maxEye);
    if (fwd || str || vert) T.camera.lookAt(lon, lat, walkEye, deg(camera.heading), deg(camera.pitch));
  } else if (mode === "fly" || mode === "underground") {
    const sp = cfg.fly.speed * (shift ? cfg.fly.boost : 1) * dt;
    if (fwd) camera.moveForward(fwd * sp); if (str) camera.moveRight(str * sp); if (vert) camera.moveUp(vert * sp);
    const c = T.geo.cameraCarto(); const floor = mode === "underground" ? cfg.underground.minHeight : T.geo.groundHeight(c.lon, c.lat) + 1.2;
    if (c.height < floor) camera.setView({ destination: C.Cartesian3.fromDegrees(c.lon, c.lat, floor), orientation: { heading: camera.heading, pitch: camera.pitch, roll: 0 } });
  }
}
function stepFollow() {
  if (!followFn) return; let p; try { p = followFn(); } catch (e) { console.error("[twin] follow", e); followFn = null; return; }
  if (!p) return;
  const back = followOpts.offsetBack, up = followOpts.offsetUp, hdg = p.heading ?? 0;
  const [elon, elat] = offsetM(p.lon, p.lat, hdg + 180, back); const eh = (p.height ?? T.geo.groundHeight(p.lon, p.lat)) + up;
  const pitch = -Math.atan2(up, back);
  camera.setView({ destination: C.Cartesian3.fromDegrees(elon, elat, eh), orientation: { heading: rad(bearing(elon, elat, p.lon, p.lat)), pitch, roll: 0 } });
}
function stepUnderground() {
  if (!T.state.underground) return;
  const c = T.geo.cameraCarto(); const ground = T.geo.groundHeight(c.lon, c.lat);
  const tr = scene.globe.translucency; const near = c.height - ground < cfg.underground.nearGround;
  tr.frontFaceAlpha = near ? cfg.underground.frontFaceAlpha : 1; tr.backFaceAlpha = near ? 0.6 : 1;
  if (c.height < cfg.underground.minHeight) camera.setView({ destination: C.Cartesian3.fromDegrees(c.lon, c.lat, cfg.underground.minHeight), orientation: { heading: camera.heading, pitch: camera.pitch, roll: 0 } });
  const depth = ground - c.height; T.status.set("depth", depth > 0.5 ? `depth ${depth.toFixed(1)} m` : (near ? "surface" : ""));
}

/* ---------------- camera events ---------------- */
function camPayload() {
  const info = T.camera.info();
  let g = groundAt(new C.Cartesian2(canvas.clientWidth / 2, canvas.clientHeight / 2));
  // below ground or looking at the sky the pick can land absurdly far away: fall back to the camera's own footprint
  if (g && (Math.abs(g.lon - info.lon) > 0.5 || Math.abs(g.lat - info.lat) > 0.5)) g = null;
  const centre = g ? { lon: g.lon, lat: g.lat } : { lon: info.lon, lat: info.lat };
  const rect = camera.computeViewRectangle(scene.globe.ellipsoid);
  let bbox = rect ? [deg(rect.west), deg(rect.south), deg(rect.east), deg(rect.north)] : [centre.lon - 0.03, centre.lat - 0.03, centre.lon + 0.03, centre.lat + 0.03];
  // a sky-filled view returns the whole globe → fall back to a footprint box
  if (bbox[2] - bbox[0] > 3) bbox = [centre.lon - 0.06, centre.lat - 0.06, centre.lon + 0.06, centre.lat + 0.06];
  const [cx, cy] = T.geo.tileOf(centre.lon, centre.lat), tiles = [];
  const r = (cfg.tileRadiusByHeight || []).find(([h]) => info.height < h)?.[1] ?? cfg.tileRadius;
  for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
    const tx = cx + dx, ty = cy + dy; if (tx < 0 || ty < 0 || tx > G.txMax || ty > G.tyMax) continue;
    const [w, s, e, n] = T.geo.tileRect(tx, ty); if (e < bbox[0] - G.cell || w > bbox[2] + G.cell || n < bbox[1] - G.cell || s > bbox[3] + G.cell) continue;
    tiles.push({ k: `${tx}_${ty}`, d: dx * dx + dy * dy });
  }
  tiles.sort((a, b) => a.d - b.d);
  return { ...info, centre, bbox, tile: `${cx}_${cy}`, radius: r, tiles: tiles.map(t => t.k) };
}
function dispatchCamera() {
  try { lastCam = camPayload(); } catch (e) { console.warn("[twin] camera payload", e); return; }
  T.emit("camera", lastCam);
  for (const m of T.modules.values()) if (m._on && m._ready && m.onCamera) { try { m.onCamera(lastCam); } catch (e) { console.error(`[twin] onCamera ${m.id}`, e); } }
}
function wireCamera() {
  const fire = throttle(dispatchCamera, 1000 / cfg.cameraEventHz);
  T.camera.refresh = dispatchCamera;
  camera.percentageChanged = 0.003; camera.changed.addEventListener(fire); camera.moveEnd.addEventListener(fire);
  window.addEventListener("resize", fire);
  // the first frames have no globe surface yet: fire again once the basemap has settled
  let n = 0; const early = scene.postRender.addEventListener(() => { if (++n === 2 || (scene.globe.tilesLoaded && n > 10)) { dispatchCamera(); if (scene.globe.tilesLoaded && n > 10) early(); } });
}

/* ---------------- clock ---------------- */
function wireClock() {
  const fmt = new Intl.DateTimeFormat("en-SG", { timeZone: SG_TZ, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
  const fmtD = new Intl.DateTimeFormat("en-SG", { timeZone: SG_TZ, weekday: "short", day: "2-digit", month: "short" });
  let lastSec = -1;
  viewer.clock.onTick.addEventListener(clock => {
    const d = C.JulianDate.toDate(clock.currentTime); T.state.time = d; const s = Math.floor(d.getTime() / 1000);
    if (s !== lastSec) { lastSec = s; $("#timeDisplay").textContent = `${fmt.format(d)}`; $("#timeDisplay").title = fmtD.format(d); T.emit("time", { date: d, playing: clock.shouldAnimate, speed: clock.multiplier }); }
  });
}

/* ---------------- status: fps, tiles ---------------- */
function wireStatus() {
  let frames = 0, t0 = performance.now();
  scene.postRender.addEventListener(() => {
    frames++; const now = performance.now();
    if (now - t0 >= 1000) {
      const fps = Math.round(frames * 1000 / (now - t0)); frames = 0; t0 = now; T.status.set("fps", `${fps} fps`, fps < 20 ? "bad" : fps < 40 ? "stale" : "");
      const n = scene.globe._surface?._tilesToRender?.length; T.status.set("tiles", `tiles ${n ?? "—"}${scene.globe.tilesLoaded ? "" : "…"}`);
    }
  });
}

/* ---------------- live status ---------------- */
function wireLive() {
  const every = (cfg.live.statusEvery || 30) * 1000; let missing = 0;
  const poll = async () => {
    try {
      const r = await fetch(T.data.url(`${cfg.paths.live}/status.json`), { cache: "no-store" });
      if (!r.ok) { missing++; T.status.set("live", "live: no feed", ""); T.emit("live:status", null); return; }
      const s = await r.json(); const now = Date.now(); let ok = 0, n = 0;
      for (const [name, src] of Object.entries(s.sources || {})) { n++; const age = (now - Date.parse(src.t || s.t || 0)) / 1000; src.stale = !src.ok || age > 3 * (src.every_s || 60); if (!src.stale) ok++; }
      T.status.set("live", `live ${ok}/${n}`, ok === n && n ? "ok" : ok ? "stale" : "bad"); T.emit("live:status", s);
    } catch (e) { T.status.set("live", "live: —", ""); }
  };
  poll(); setInterval(poll, every);
}

boot().catch(e => { console.error("[twin] boot failed", e); $("#splashMsg").textContent = "Failed to start: " + (e.message || e); });
