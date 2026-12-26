/* Singapore twin — viewer core (lane V1 / V1b). Boots CesiumJS, owns window.TWIN (CONTRACT §4 + Additions), the terrain grid and its
   events ("terrain" / "terrain:ready", TERRAIN CONTRACT — see makeTerrain), the layer panel, picking, camera modes, search, clock,
   status, quality profiles, the hash deep-link API and the coverage board.
   Modules live in one file each (see config.js); every module hook runs inside try/catch with a per-module error counter,
   so a failing module can never take the page down. */
import cfg, { DEV } from "./config.js?v=6";
import { throttle, debounce, esc, clamp, deg, rad, offsetM, bearing, fmtNum, pointInRing } from "./util.js?v=6";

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

/* ---------------- persisted quality ---------------- */
function loadQuality() { let q = null; try { q = localStorage.getItem("sgtwin-quality"); } catch {} return cfg.quality[q] ? q : (cfg.qualityDefault || "high"); }

/* ---------------- hash (deep links) ---------------- */
/* #vp=<viewpoint id> · #mode=orbit|walk|fly|underground|drive · #at=lon,lat,height,heading,pitch · #layers=id,id · #quality=low|medium|high
   Joined with "&" (#vp=mbs&mode=walk). Read at boot and on hashchange; written (history.replaceState) when the camera settles,
   the mode changes or a layer is toggled. ?dev=1 lives in the query string and is untouched. */
function readHash() {
  const h = location.hash.replace(/^#/, ""); const out = {}; if (!h) return out;
  try { for (const [k, v] of new URLSearchParams(h)) out[k] = v; } catch {}
  if (out.at) { const n = out.at.split(",").map(Number); out.at = n.length >= 2 && n.slice(0, 2).every(Number.isFinite) ? { lon: n[0], lat: n[1], height: Number.isFinite(n[2]) ? n[2] : 500, heading: Number.isFinite(n[3]) ? n[3] : 0, pitch: Number.isFinite(n[4]) ? n[4] : -45 } : null; }
  if (out.layers != null) out.layers = out.layers.split(",").map(s => s.trim()).filter(Boolean);
  return out;
}
const H0 = readHash();                                   // the hash the page was opened with
let hashLayers = Array.isArray(H0.layers) ? new Set(H0.layers) : null, layersTouched = !!hashLayers;
let hashVp = null, vpFlight = null, lastWrittenHash = null;

/* ---------------- TWIN namespace ---------------- */
const listeners = new Map();
const T = window.TWIN = {
  viewer: null, scene: null, cfg, DEV, version: cfg.version,
  state: { mode: "orbit", time: null, underground: false, quality: cfg.quality[H0.quality] ? H0.quality : loadQuality(), lighting: false, theme: themeName(), labels: true, shadows: false },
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
T.quality = cfg.quality[T.state.quality];                // the active profile (tile ring, caps, LOD) — modules may read it

/* ---------------- geo helpers ---------------- */
const G = cfg.grid;
T.geo = {
  toCartesian: (lon, lat, h = 0) => C.Cartesian3.fromDegrees(lon, lat, h),
  tileOf: (lon, lat) => [Math.floor((lon - G.lon0) / G.cell), Math.floor((lat - G.lat0) / G.cell)],
  tileKey: (lon, lat) => T.geo.tileOf(lon, lat).join("_"),
  tileOrigin: (tx, ty) => [G.lon0 + tx * G.cell, G.lat0 + ty * G.cell],
  tileRect: (tx, ty) => [G.lon0 + tx * G.cell, G.lat0 + ty * G.cell, G.lon0 + (tx + 1) * G.cell, G.lat0 + (ty + 1) * G.cell],
  decode(o, flat) { const out = new Array(flat.length); for (let i = 0; i < flat.length; i += 2) { out[i] = o[0] + flat[i] * 1e-6; out[i + 1] = o[1] + flat[i + 1] * 1e-6; } return out; },
  /* Ground = the rendered terrain surface when the globe has a fine tile there, else the DEM grid, else 0 (flat ellipsoid).
     Coarse globe tiles (levels 0–4, the first frames or a fast camera jump) render chords kilometres BELOW the surface, so the
     mesh height is trusted only when it agrees with the DEM within 25 m (or, without a DEM, is a plausible Singapore height).
     Until the grid's "terrain:ready" (T.terrain.meshReady, false on every new grid) the mesh is not read at all: right after a
     T.reloadTerrain() swap the globe still shows the PREVIOUS grid — which agrees with the new one within 25 m over most of the
     island (HDB precincts keep 5–15 m lifts), so the 25 m test alone handed every synchronous "terrain" listener the OLD heights
     (QA stage 2, F1) — and at boot it is the coarse first frames. The grid the globe is being built from is the answer then. */
  groundHeight(lon, lat) {
    const dem = T.terrain ? T.terrain.heightAt(lon, lat) : 0;
    if (T.terrain && !T.terrain.meshReady) return dem;                           // the mesh on screen may belong to another grid: never read it
    let h; try { h = T.scene?.globe.getHeight(C.Cartographic.fromDegrees(lon, lat)); } catch { h = undefined; }
    if (!Number.isFinite(h)) return dem;
    if (T.terrain) return Math.abs(h - dem) <= 25 ? h : dem;
    return h > -5 && h < 400 ? h : 0;
  },
  cameraCarto() { const c = C.Cartographic.fromCartesian(T.scene.camera.positionWC); return { lon: deg(c.longitude), lat: deg(c.latitude), height: c.height }; },
};

/* ---------------- data helpers ---------------- */
const memo = new Map();
T.data = {
  url: path => `data/${path}${path.includes("?") ? "&" : "?"}v=${T.data.stamp}`,
  /* Cache stamp: stable per DATA BUILD (manifest.json `built`, read at boot), not per page load — a per-load Date.now() made every
     reload refetch the 52 MB island set and every LOD descent refetch its tiles (perf review P3c). Live files are fetched with
     cache: "no-store" regardless. serve.py still sends no-store for everything; once it sends long max-age for the static folders
     (bld/, roads/, nature/, pois/, utilities/, aero/, ports/, rail/, underground/) this stamp is what makes that safe. */
  stamp: `v${cfg.version}`,
  /* fetch + parse with memo; rejects on 404. Network failures (the local python server resets sockets under parallel load) are
     retried 3× with backoff — HTTP errors are not. */
  async json(path, opts = {}) {
    const key = path; if (!opts.fresh && memo.has(key)) return memo.get(key);
    const once = () => fetch(T.data.url(path), { cache: opts.fresh ? "no-store" : "default" }).then(r => { if (!r.ok) { const e = new Error(`${r.status} ${path}`); e.status = r.status; throw e; } return r.json(); });
    const p = (async () => { for (let a = 0; ; a++) { try { return await once(); } catch (e) { if (e.status || a >= 3) throw e; await new Promise(r => setTimeout(r, 300 * (a + 1) + Math.random() * 300)); } } })();
    if (!opts.fresh) { memo.set(key, p); p.catch(() => memo.delete(key)); }
    return p;
  },
  async geojson(url) {
    for (let a = 0; ; a++) {
      try { const r = await fetch(url); if (!r.ok) { const e = new Error(`${r.status} ${url}`); e.status = r.status; throw e; } return await r.json(); }
      catch (e) { if (e.status || a >= 3) throw e; await new Promise(r => setTimeout(r, 300 * (a + 1) + Math.random() * 300)); }
    }
  },
  tilesInView: () => lastCam ? lastCam.tiles.slice() : [],
};
async function stampFromManifest() {
  try {
    const r = await fetch(`data/${cfg.coverage?.manifests?.osm || "manifest.json"}?v=${Date.now().toString(36)}`, { cache: "no-store" }); if (!r.ok) return;
    const m = await r.json(); covCache.osm = m;
    const t = Date.parse(m?.built); if (Number.isFinite(t)) T.data.stamp = `v${cfg.version}-${t.toString(36)}`;
  } catch {}
}

/* ---------------- module hooks: every call guarded, errors counted per module ---------------- */
function modErr(mod, hook, e) {
  mod._errors = (mod._errors || 0) + 1; mod._lastError = `${hook}: ${e?.message || e}`;
  console.error(`[twin] ${mod.id}.${hook} failed`, e);
  if (mod._row) {
    let b = mod._row.querySelector(".tw-b.err");
    if (!b) { b = document.createElement("span"); b.className = "tw-b err"; (mod._row.querySelector(".tw-badges") || mod._row.querySelector(".row")).appendChild(b); }
    b.textContent = `${mod._errors} err`; b.title = mod._lastError;
  }
  T.emit("module:error", { id: mod.id, hook, error: e, count: mod._errors });
}
/* call(mod, "hook", ...args) → the hook's return value, or undefined when the module has no such hook or it threw. */
function call(mod, hook, ...args) {
  const fn = mod[hook]; if (typeof fn !== "function") return undefined;
  try { return fn.apply(mod, args); } catch (e) { modErr(mod, hook, e); return undefined; }
}
T.call = call;

/* ---------------- UI: card, toast, tooltip, hint, layer extras, coverage ---------------- */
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
  /* Append an element under a module's layer row (the row is created once and never re-rendered). Returns the container. */
  layerExtra(mod, el) {
    const row = mod?._row; if (!row) return null;
    let x = row.querySelector(":scope > .extra"); if (!x) { x = document.createElement("div"); x.className = "extra"; row.appendChild(x); }
    if (el) x.appendChild(el); return x;
  },
  /* Re-read mod.controls[].get() into the rendered checkboxes / selects. */
  refreshControls(mod) {
    const row = mod?._row; if (!row || !Array.isArray(mod.controls)) return;
    row.querySelectorAll("[data-ctl]").forEach(el => { const c = mod.controls[+el.dataset.ctl]; if (!c || typeof c.get !== "function") return;
      let v; try { v = c.get(); } catch (e) { modErr(mod, "controls.get", e); return; }
      if (el.type === "checkbox") el.checked = !!v; else if (el.tagName === "SELECT") el.value = String(v); });
  },
  coverage(open = true) { return open ? openCoverage() : (closeCoverage(), Promise.resolve(null)); },
};

/* ---------------- status pill ---------------- */
const statusParts = new Map();
T.status = {
  set(key, text, cls) { statusParts.set(key, { text, cls }); const el = $(`#st${key[0].toUpperCase()}${key.slice(1)}`); if (el) { el.textContent = text; el.className = cls || (key === "depth" ? "tw-depth" : ""); } },
  get: key => statusParts.get(key) || null,
};

/* ---------------- boot ---------------- */
let viewer, scene, camera, canvas, lastCam = null, driveFn = null, followFn = null, followOpts = null;
const keys = new Set();
let walkEye = cfg.walk.eye;
let terrainAttribution = null, terrainGen = 0, terrainReadyOff = null, terrainReadyTimer = null;

/* ---------------- terrain (TERRAIN CONTRACT, 2026-12-25) ----------------
   T.terrain = { ok, meta, heightAt(lon,lat), source, attribution, px_m, built, range, kind, model, bare, surfaceBin, bareInfo, gen, meshReady }
   · model = terrain.json `model`. "bare-earth estimate" = build_terrain.py's bare pass (buildings + forest masked and filled from the open
     ground around them; the raw source surface (Copernicus GLO-30 since 2026-12-27, SRTM-type before) is kept beside it as `surface_bin`). A grid without the word is the SURFACE model: tower
     clusters and canopy read 10–90 m above the street (Raffles Place 89 m). bare === true exactly when the served grid is the bare-earth
     estimate; then T.geo.bareHeight === T.geo.groundHeight (the rendered ground IS the bare estimate). Without a bare grid T.geo.bareHeight
     is NOT defined — underground.js reads its absence as "open the surface DEM yourself". No module may assume either model: read T.terrain.bare.
   · heightAt = bilinear read of the grid the globe is built from (cheap, any count); T.geo.groundHeight = the rendered mesh where a fine
     tile exists, else heightAt. Modules place everything at T.geo.groundHeight(lon, lat) + their own offset.
   Events (payload = T.terrain; both are emitted by boot / reloadTerrain, never by makeTerrain itself):
   · "terrain"        a grid was (re)loaded AND the globe already holds its provider: T.terrain is a NEW object, gen += 1, meshReady = false,
                      T.geo.bareHeight set or removed. At boot it fires once the Viewer exists, before any module is registered (no listener
                      yet; modules read T.terrain in init); on every T.reloadTerrain() it fires right AFTER `viewer.terrainProvider` was
                      swapped. Until "terrain:ready" T.geo.groundHeight returns heightAt (the new grid) and never the mesh — which for the
                      next frame is still the previous grid's — so a synchronous listener re-seating on the event gets the new ground
                      (QA stage 2, F1: nature / live re-seated every tree and taxi at the OLD surface heights after a surface → bare swap).
                      Recompute every height you placed (buildings.js rebuilds its tiles; the seat tables of pois / signs / nature / rail /
                      trains / live / transport re-read the ground).
   · "terrain:ready"  once per grid, after the modules are registered and the globe has rendered its first complete tile set from the
                      provider (or 20 s passed): meshReady = true on the same object and T.geo.groundHeight now prefers the rendered mesh
                      around the camera (where it agrees with the grid within 25 m). For cheap re-checks (stamp compare, a few mesh picks);
                      the grid itself did not change. */
async function makeTerrain() {
  try {
    const reload = terrainGen > 0;
    const meta = await T.data.json(`${cfg.paths.terrain}/terrain.json`, { fresh: reload });
    const grid = await loadHeightGrid(meta, reload);
    const W = meta.w, H = meta.h, [bw, bs, be, bn] = meta.bbox, scale = meta.scale ?? 0.1, offset = meta.offset ?? 0;
    const isRaw = grid instanceof Uint16Array;
    const v = (x, y) => { const r = grid[y * W + x]; return isRaw ? r * scale + offset : r; };
    /* pixel centres (CONTRACT Additions, E1b): px = (lon-w)/(e-w)*W - 0.5, py = (n-lat)/(n-s)*H - 0.5, bilinear. Outside the bbox = sea (0). */
    const heightAt = (lon, lat) => {
      if (lon < bw || lon > be || lat < bs || lat > bn) return 0;
      const fx = clamp((lon - bw) / (be - bw) * W - 0.5, 0, W - 1), fy = clamp((bn - lat) / (bn - bs) * H - 0.5, 0, H - 1);
      const x0 = Math.floor(fx), y0 = Math.floor(fy), x1 = Math.min(W - 1, x0 + 1), y1 = Math.min(H - 1, y0 + 1), tx = fx - x0, ty = fy - y0;
      const h = (v(x0, y0) * (1 - tx) + v(x1, y0) * tx) * (1 - ty) + (v(x0, y1) * (1 - tx) + v(x1, y1) * tx) * ty;
      return h > 0 ? h : 0;
    };
    const model = String(meta.model || "surface model (not stated)"), bare = /bare/i.test(model);
    const ts = new C.GeographicTilingScheme(), N = 32;
    /* the provider is built BEFORE T.terrain is replaced: a grid the globe cannot render never becomes "the served grid" (a failed reload keeps the current one, as its toast says) */
    const provider = new C.CustomHeightmapTerrainProvider({ width: N, height: N, tilingScheme: ts, credit: meta.attribution ? new C.Credit(meta.attribution) : undefined, callback(x, y, level) {
      const rect = ts.tileXYToRectangle(x, y, level), out = new Float32Array(N * N);
      const w = deg(rect.west), e = deg(rect.east), s = deg(rect.south), n = deg(rect.north);
      if (e < bw || w > be || n < bs || s > bn) return out;                       // whole tile at sea / outside the DEM: all zeros
      for (let j = 0; j < N; j++) { const lat = n - (n - s) * j / (N - 1); for (let i = 0; i < N; i++) out[j * N + i] = heightAt(w + (e - w) * i / (N - 1), lat); }
      return out;
    } });
    /* meshReady: false on every new grid — T.geo.groundHeight reads heightAt alone until armTerrainReady fires "terrain:ready" for this object */
    T.terrain = { ok: true, meta, heightAt, source: meta.source || null, attribution: meta.attribution || null, px_m: meta.px_m ?? null, built: meta.built || null, range: meta.height_range_m || null, kind: meta.bin ? "bin" : "png",
                  model, bare, surfaceBin: meta.surface_bin || null, bareInfo: bare ? (meta.bare || {}) : null, gen: ++terrainGen, meshReady: false };
    if (bare) T.geo.bareHeight = T.geo.groundHeight; else delete T.geo.bareHeight;       // bareHeight exists only while the served grid is the bare estimate
    /* the credit sentence is the source's own; the strip also says what this project did to it (honesty: the grid is derived, not the USGS product) */
    const licNote = meta.licence_notice && !String(meta.attribution || "").includes(meta.licence_notice) ? (/[.!?]\s*$/.test(meta.attribution || "") ? " " : ". ") + meta.licence_notice : "";   // Copernicus: the liability sentence must accompany the notice
    terrainAttribution = meta.attribution ? meta.attribution + licNote + (bare ? " Bare-earth estimate derived from it by this project (building and forest masks filled from the open ground around them)." : "") : null;
    log(`terrain: custom heightmap (${meta.bin ? "uint16 bin" : "png"}, ${W}×${H}, ${meta.source || ""}) · model: ${model}${bare ? " · T.geo.bareHeight = groundHeight" : ""}${reload ? ` · reload #${terrainGen}` : ""}`);
    return provider;                                                            // the "terrain" event is the caller's: boot / reloadTerrain emit it once the globe holds this provider (F1)
  } catch (e) { log("terrain: flat ellipsoid (" + (e.message || e) + ")"); T.terrainInfo = { ok: false, reason: String(e.message || e) }; return null; }
}
/* "terrain:ready" (notes above): armed after the modules are registered and after every reload; fires once for the grid that was current
   when it was armed — a newer grid cancels the older arm and arms its own. */
function armTerrainReady() {
  if (terrainReadyOff) { terrainReadyOff(); terrainReadyOff = null; } clearTimeout(terrainReadyTimer); terrainReadyTimer = null;
  const ter = T.terrain; if (!ter || !scene) return;
  let n = 0;
  const fire = why => { if (terrainReadyOff) { terrainReadyOff(); terrainReadyOff = null; } clearTimeout(terrainReadyTimer); terrainReadyTimer = null;
    if (T.terrain !== ter || ter.meshReady) return; ter.meshReady = true; log(`terrain: mesh ready (${why}) · ${ter.model}`); T.emit("terrain:ready", ter); };
  terrainReadyOff = scene.postRender.addEventListener(() => { if (T.terrain !== ter) { fire("superseded"); return; } if (++n > 10 && scene.globe.tilesLoaded) fire("globe tiles loaded"); });
  terrainReadyTimer = setTimeout(() => fire("20 s timeout — tiles still streaming"), 20000);
}
/* Re-read terrain.json + heights.bin (cache bypassed) and swap the globe's provider: build_terrain.py can be re-run under a live page.
   Emits "terrain" (new T.terrain) AFTER the globe holds the new provider, then "terrain:ready"; a failed read keeps the current grid.
   Returns true on success. */
T.reloadTerrain = async function reloadTerrain() {
  const tp = await makeTerrain(); if (!tp) { ui.toast(`Terrain reload failed — keeping the current grid (${T.terrainInfo?.reason || "?"})`, 4000); return false; }
  if (viewer) { viewer.terrainProvider = tp; addAttribution([terrainAttribution]); armTerrainReady(); }
  T.emit("terrain", T.terrain);                 // F1: only now — listeners re-seat through T.geo.groundHeight, which reads the new grid (meshReady false), not the mesh still on screen
  if (viewer) dispatchCamera();
  ui.toast(`Terrain reloaded: ${T.terrain.model}`, 3000); return true;
};
async function loadHeightGrid(meta, fresh = false) {
  const scale = meta.scale ?? 0.1, offset = meta.offset ?? 0;
  if (meta.bin) {
    const r = await fetch(T.data.url(`${cfg.paths.terrain}/${meta.bin}`), { cache: fresh ? "no-store" : "default" }); if (!r.ok) throw new Error(`${r.status} ${meta.bin}`);
    const buf = await r.arrayBuffer(); const u = new Uint16Array(buf);
    if (u.length !== meta.w * meta.h) throw new Error(`heights.bin has ${u.length} samples, terrain.json says ${meta.w}×${meta.h}`);
    return u;                                                                      // raw uint16 kept (18 MB); scaled on read
  }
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

/* Attribution strip: cfg strings + every module's `attribution: [...]` (CONTRACT Additions) + the terrain line — unique by text.
   The strip wraps (twin.css) so nothing is clipped; short credits (source NAMES: OneMap, NEA, adsb.fi, LTA…) are kept in front of
   the long licence sentences (data.gov.sg, USGS terrain), so every name reads on the first line (honesty review H4). */
const ATTRIB_LONG = 60;
function addAttribution(list) {
  const el = $("#attrib"); if (!el || !list) return;
  const have = new Set([...el.querySelectorAll("span")].map(s => s.textContent.trim()));
  for (const s of [].concat(list)) {
    const t = String(s || "").trim(); if (!t || have.has(t)) continue; have.add(t);
    const span = document.createElement("span"); span.textContent = t; span.title = t;
    if (t.length > ATTRIB_LONG) { span.className = "long"; el.appendChild(span); }
    else { const firstLong = el.querySelector(":scope > span.long"); firstLong ? el.insertBefore(span, firstLong) : el.appendChild(span); }
  }
}
T.attribution = { add: addAttribution, list: () => [...document.querySelectorAll("#attrib span")].map(s => s.textContent.trim()).filter(Boolean) };
/* The strip's height is dynamic now: publish it as --attrib-h so the status pill, the hint and the layer panel sit above it. */
function wireAttribStrip() {
  const el = $("#attrib"); if (!el) return;
  const apply = () => document.documentElement.style.setProperty("--attrib-h", `${Math.max(24, Math.ceil(el.getBoundingClientRect().height))}px`);
  if ("ResizeObserver" in window) new ResizeObserver(apply).observe(el); else window.addEventListener("resize", apply);
  apply();
}

async function boot() {
  const splashMsg = $("#splashMsg");
  splashMsg.textContent = "terrain…";
  const [tp] = await Promise.all([makeTerrain(), stampFromManifest()]);   // the data-build stamp must be known before the first tile fetch
  const terrainProvider = tp || new C.EllipsoidTerrainProvider();          // no grid: flat ellipsoid, T.terrain stays undefined (T.terrainInfo says why)
  splashMsg.textContent = "scene…";
  const prof = T.quality;
  viewer = T.viewer = new C.Viewer("cesiumContainer", {
    baseLayer: new C.ImageryLayer(makeImagery(T.state.theme)), terrainProvider,
    geocoder: false, baseLayerPicker: false, animation: false, timeline: false, infoBox: false, selectionIndicator: false, homeButton: false,
    sceneModePicker: false, navigationHelpButton: false, fullscreenButton: false, vrButton: false, creditContainer: $("#credits"),
    shadows: false, requestRenderMode: false, skyAtmosphere: new C.SkyAtmosphere(), msaaSamples: prof.msaa,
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
  scene.fog.enabled = true; scene.fog.density = prof.fogDensity; scene.fog.screenSpaceErrorFactor = 2;
  scene.postProcessStages.fxaa.enabled = prof.fxaa;
  scene.screenSpaceCameraController.minimumZoomDistance = 1.5;
  scene.screenSpaceCameraController.enableCollisionDetection = true;
  scene.skyBox && (scene.skyBox.show = true);
  viewer.resolutionScale = prof.resolutionScale;
  globe.maximumScreenSpaceError = prof.sse;
  // clock on real time
  const clock = viewer.clock;
  clock.currentTime = C.JulianDate.fromDate(new Date()); clock.clockStep = C.ClockStep.SYSTEM_CLOCK_MULTIPLIER; clock.multiplier = 1; clock.shouldAnimate = true; clock.clockRange = C.ClockRange.UNBOUNDED;
  // lighting: sun by day, fixed studio light at night (toggle ☀)
  const h = sgHour(); setLighting(h >= 7 && h < 19);
  // first camera: #at wins, then #vp (instant), then the home view
  const vp0 = H0.vp && cfg.viewpoints.find(v => v.id === H0.vp);
  if (H0.at) camera.setView({ destination: C.Cartesian3.fromDegrees(H0.at.lon, H0.at.lat, H0.at.height), orientation: { heading: rad(H0.at.heading), pitch: rad(H0.at.pitch), roll: 0 } });
  else if (vp0) { const hh = viewpointHeight(vp0); camera.setView({ destination: C.Cartesian3.fromDegrees(vp0.lon, vp0.lat, hh), orientation: { heading: rad(vp0.heading), pitch: rad(vp0.pitch), roll: 0 } }); hashVp = vp0.id; }
  else camera.setView({ destination: C.Cartesian3.fromDegrees(cfg.home.lon, cfg.home.lat, cfg.home.height), orientation: { heading: rad(cfg.home.heading), pitch: rad(cfg.home.pitch), roll: 0 } });

  wireHeader(); wirePanel(); wirePicking(); wireKeys(); wireCamera(); wireClock(); wireStatus(); wireLive(); wireHash(); wireAttribStrip();
  addAttribution(cfg.attribution);                       // the terrain sentence joins the strip after the module credits (below)
  if (DEV) { $("#phase").textContent = "phase 1 · dev"; $("#dataNote").textContent = "?dev=1: verbose console (same data)"; }
  if (T.terrain) T.emit("terrain", T.terrain);           // the grid the globe was built with (terrain notes): no listener exists yet — modules read T.terrain in init — one emit path, same rule as reloadTerrain
  T.emit("ready", T);
  splashMsg.textContent = "layers…";
  // modules (a module import that fails on the network is retried twice; a missing file is logged and skipped)
  const importModule = async p => { for (let a = 0; ; a++) { try { return await import(`${p}?v=${cfg.version}`); } catch (e) { const net = /Failed to fetch dynamically imported module|Importing a module script failed/i.test(String(e?.message || e)); if (!net || a >= 2) throw e; await new Promise(r => setTimeout(r, 400 * (a + 1) + Math.random() * 300)); } } };
  await Promise.all(cfg.modules.map(p => importModule(p).then(m => T.register(m.default)).catch(e => {
    if (/Failed to fetch dynamically imported module|404|Importing a module script failed/i.test(String(e?.message || e))) log(`module ${p} not present yet`); else console.error(`[twin] module ${p} failed`, e);
  })));
  $("#layersMeta").textContent = `${T.modules.size} module${T.modules.size === 1 ? "" : "s"}`;
  if (terrainAttribution) addAttribution([terrainAttribution]);
  dispatchCamera();
  armTerrainReady();                                      // "terrain:ready" once the globe has rendered its first full tile set (terrain notes above)
  // #mode after the camera and the modules are in place (walk needs the ground, drive needs the sim)
  if (H0.mode && H0.mode !== "orbit") applyHashMode(H0.mode, !!(H0.at || vp0));
  if (vp0?.stand && !H0.mode) T.camera.mode("fly");
  if (vp0?.roof) settleViewpoint(vp0);                   // the roof tile was not streamed when the camera was placed: re-seat the eye once it is
  if (vp0?.note) setTimeout(() => ui.toast(vp0.note, 5000), 800);
  loadCoverageManifests().catch(() => {});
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

/* ---------------- quality ---------------- */
function applyQuality(q, { persist = true, silent = false } = {}) {
  const prof = cfg.quality[q]; if (!prof) return false;
  const prev = T.state.quality; T.state.quality = q; T.quality = prof;
  if (scene) {
    viewer.resolutionScale = prof.resolutionScale; scene.msaaSamples = prof.msaa; scene.postProcessStages.fxaa.enabled = prof.fxaa;
    scene.globe.maximumScreenSpaceError = prof.sse; scene.fog.density = prof.fogDensity;
  }
  const sel = $("#quality"); if (sel && sel.value !== q) sel.value = q;
  if (persist) { try { localStorage.setItem("sgtwin-quality", q); } catch {} }
  if (prev !== q) { T.emit("quality", q); if (!silent) ui.toast(`Quality: ${prof.label || q}${q === "low" ? ` — smaller tile ring, no anti-aliasing, nearest ${prof.maxTilesInView || 160} island cells only` : ""}`, 2600); writeHashSoon(); }
  if (canvas) dispatchCamera();
  return true;
}
T.setQuality = applyQuality;

/* ---------------- header ---------------- */
function wireHeader() {
  $("#modes").addEventListener("click", e => { const b = e.target.closest("button[data-mode]"); if (b && !b.disabled) T.camera.mode(b.dataset.mode); });
  const sel = $("#viewpoints");
  for (const v of cfg.viewpoints) { const o = document.createElement("option"); o.value = v.id; o.textContent = v.label; sel.appendChild(o); }
  sel.addEventListener("change", () => { if (sel.value) T.viewpoint(sel.value); sel.value = ""; sel.blur(); });
  const qs = $("#quality");
  if (qs) { qs.innerHTML = Object.entries(cfg.quality).map(([k, p]) => `<option value="${k}">Quality · ${esc(p.label || k)}</option>`).join(""); qs.value = T.state.quality; qs.addEventListener("change", () => { applyQuality(qs.value); qs.blur(); }); }
  $("#theme").addEventListener("click", () => { const t = T.state.theme === "dark" ? "light" : "dark"; try { localStorage.setItem("sgnt-theme", t); } catch {} applyTheme(t); });
  window.addEventListener("storage", e => { if (e.key === "sgnt-theme" && (e.newValue === "light" || e.newValue === "dark") && e.newValue !== T.state.theme) applyTheme(e.newValue); });
  $("#sun").addEventListener("click", () => setLighting(!T.state.lighting));
  $("#helpBtn").addEventListener("click", () => $("#help").classList.toggle("open"));
  $("#helpClose").addEventListener("click", () => $("#help").classList.remove("open"));
  $("#help").addEventListener("click", e => { if (e.target === e.currentTarget) e.currentTarget.classList.remove("open"); });
  $("#coverageBtn")?.addEventListener("click", () => { $("#coverage").classList.contains("open") ? closeCoverage() : openCoverage(); });
  $("#coverage")?.addEventListener("click", e => { if (e.target === e.currentTarget || e.target.closest(".close")) closeCoverage(); if (e.target.closest("[data-refresh]")) openCoverage(true); });
  $("#playPause").addEventListener("click", togglePlay);
  $("#speed").addEventListener("click", cycleSpeed);
  wireSearch();
}
function togglePlay() { const c = viewer.clock; c.shouldAnimate = !c.shouldAnimate; $("#playPause").textContent = c.shouldAnimate ? "❚❚" : "▶"; T.emit("time", { playing: c.shouldAnimate, speed: c.multiplier, date: C.JulianDate.toDate(c.currentTime) }); }
function cycleSpeed() { const c = viewer.clock, i = cfg.speeds.indexOf(c.multiplier); c.multiplier = cfg.speeds[(i + 1) % cfg.speeds.length]; $("#speed").textContent = `${c.multiplier}×`; T.emit("time", { playing: c.shouldAnimate, speed: c.multiplier, date: C.JulianDate.toDate(c.currentTime) }); }

/* ---------------- viewpoints ---------------- */
/* roof = a building id: the eye stands cfg.walk.eye above that footprint's extruded top (tile z + h) when its tile is loaded;
   else agl = metres above the terrain at the viewpoint (DEM loaded); else height = metres above the ellipsoid. */
function roofTop(v) {
  if (!v.roof) return null;
  const b = T.modules.get("buildings")?.findFeature?.(v.roof); if (!b || !Number.isFinite(+b.h)) return null;
  return (+b._z || 0) + (+b.h) + (v.eye ?? cfg.walk.eye);
}
function viewpointHeight(v) { const r = roofTop(v); if (r != null) return r; return (v.agl != null && T.terrain) ? T.geo.groundHeight(v.lon, v.lat) + v.agl : v.height; }
/* A roof viewpoint reached before its tile streamed stands on the agl fallback; once the footprint is in, re-seat the eye at the
   measured top (journeys review J-07) — only while the user is still on this viewpoint (hashVp) and near its coordinates. */
let vpSettleTimer = null;
function settleViewpoint(v) {
  clearInterval(vpSettleTimer); if (!v?.roof) return; let tries = 0;
  const fallback = (v.agl != null && T.terrain) ? T.geo.groundHeight(v.lon, v.lat) + v.agl : v.height;   // where the eye stands until the roof is known
  vpSettleTimer = setInterval(() => {
    const B = T.modules.get("buildings"), c = T.geo.cameraCarto();
    // stop once the user has left the spot (55 m sideways or 5 m up/down from the fallback height — a deliberate R/F climb is theirs to keep)
    const stillHere = Math.abs(c.lon - v.lon) < 0.0005 && Math.abs(c.lat - v.lat) < 0.0005 && Math.abs(c.height - fallback) < 5;
    if (!stillHere || ++tries > 20) { clearInterval(vpSettleTimer); vpSettleTimer = null; return; }
    const top = roofTop(v); if (top == null || !B?.hasTile?.(v.lon, v.lat)) return;
    clearInterval(vpSettleTimer); vpSettleTimer = null;
    try {   // is the eye really over the roof footprint? (its ring, decoded from the tile origin; a tower under the deck may share the point, so test this ring, not "whatever featureAt meets first")
      const b = B.findFeature(v.roof), [tx, ty] = String(b?._id?.tile || "").split("_").map(Number);
      if (b?.p?.[0] && Number.isFinite(tx)) { const f = T.geo.decode(T.geo.tileOrigin(tx, ty), b.p[0]); const ring = []; for (let i = 0; i < f.length; i += 2) ring.push([f[i], f[i + 1]]);
        if (!pointInRing(v.lon, v.lat, ring)) console.warn(`[twin] viewpoint ${v.id}: (${v.lon}, ${v.lat}) is not over its roof footprint ${v.roof} — move it inside the ring`); }
    } catch {}
    if (Math.abs(c.height - top) < 0.2) return;
    camera.setView({ destination: C.Cartesian3.fromDegrees(v.lon, v.lat, top), orientation: { heading: camera.heading, pitch: camera.pitch, roll: 0 } });
  }, 1000);
}
T.viewpoint = (id, { duration = 2.2 } = {}) => {
  const v = cfg.viewpoints.find(x => x.id === id); if (!v) return false;
  ui.card(null);
  if (v.stand) { T.camera.mode("fly"); } else if (T.state.mode !== "orbit") T.camera.mode("orbit");
  hashVp = v.id; vpFlight = { done: false };
  T.camera.flyTo({ lon: v.lon, lat: v.lat, height: viewpointHeight(v), heading: v.heading, pitch: v.pitch, duration, complete: () => { if (vpFlight) vpFlight.done = true; writeHashSoon(); if (v.roof) settleViewpoint(v); }, cancel: () => { vpFlight = null; hashVp = null; } });
  if (v.note) setTimeout(() => ui.toast(v.note, 5000), Math.min(1200, duration * 500));
  if (v.stand) ui.hint("Drag to look around · W A S D to move · 1 returns to orbit");
  return true;
};
T.viewpoints = () => cfg.viewpoints.map(v => ({ id: v.id, label: v.label, stand: !!v.stand }));

/* ---------------- search ---------------- */
/* Module order for stable ranking ties: config.js order (a sub-module sorts right after its parent), then arrival. */
function moduleRank(m) { const i = cfg.modules.findIndex(p => p.endsWith(`/${m.id}.js`)); if (i !== -1) return i * 10; const p = m.parent ? cfg.modules.findIndex(x => x.endsWith(`/${m.parent}.js`)) : -1; return p !== -1 ? p * 10 + 5 : 9999; }
function wireSearch() {
  const input = $("#search"), box = $("#searchResults"); let results = [], sel = -1, focused = false, seq = 0;
  const render = () => {
    if (!results.length) { box.innerHTML = input.value.trim().length >= 2 ? `<div class="empty">No match</div>` : ""; box.classList.toggle("open", !!box.innerHTML); return; }
    box.innerHTML = results.map((r, i) => `<div data-i="${i}" class="${i === sel ? "sel" : ""}"><span>${esc(r.label)}</span><small>${esc(r.sub || "")}</small></div>`).join(""); box.classList.add("open");
  };
  /* Deferred (lazy) modules that can answer a search are initialised on demand: the island view never fetched parks, airports or
     utilities, so "MacRitchie" or "Changi Airport" found nothing there (boot review C2). A gated-out module draws nothing when it
     initialises (setVisible(false) until the camera allows it), so this costs a fetch, not a frame. */
  const waiting = () => [...T.modules.values()].filter(m => m.search && m._on && !m._failed && !m._ready);
  const warm = () => { for (const m of waiting()) if (m._deferred || m._forceInit) queueLazy(m, true); };
  const run = debounce(async () => {
    const q = input.value.trim(); if (q.length < 2) { results = []; render(); return; }
    const my = ++seq, pend = waiting();
    if (pend.length) {
      box.innerHTML = `<div class="empty">loading ${esc(pend.map(m => (m.label || m.id).toLowerCase()).join(", "))}…</div>`; box.classList.add("open"); warm();
      const t0 = performance.now(); while (my === seq && pend.some(m => !m._ready && !m._failed) && performance.now() - t0 < 3000) await new Promise(r => setTimeout(r, 100));
      if (my !== seq || input.value.trim() !== q) return;
    }
    /* every hit gets a score (modules set one; 0.5 otherwise) — sorted by score, then label length, then module order; at most 4 per
       module in the first pass so one module cannot swallow all 14 rows, leftovers fill the rest (journeys review J-08) */
    const mods = [...T.modules.values()].filter(m => m.search && m._on && m._ready).sort((a, b) => moduleRank(a) - moduleRank(b));
    const per = [];
    for (const m of mods) { try { const r = await m.search(q); if (Array.isArray(r) && r.length) per.push(r.map(x => ({ ...x, module: x.module || m.id, _s: Number.isFinite(+x.score) ? +x.score : 0.5, _r: moduleRank(m) }))); } catch (e) { modErr(m, "search", e); } }
    if (my !== seq || input.value.trim() !== q) return;
    const byScore = (a, b) => (a._s - b._s) || (String(a.label || "").length - String(b.label || "").length) || (a._r - b._r);
    const first = [], rest = [];
    for (const list of per) { const s = list.slice().sort(byScore); first.push(...s.slice(0, 4)); rest.push(...s.slice(4)); }
    first.sort(byScore); rest.sort(byScore);
    results = first.concat(rest).slice(0, 14); sel = results.length ? 0 : -1; render();
  }, 160);
  const choose = i => { const r = results[i]; if (!r) return; box.classList.remove("open"); input.value = r.label; input.blur(); goTo(r); };
  const goTo = r => {
    ui.card(null);
    const ug = /^underground/.test(r.module || "");
    if (!ug && T.state.mode !== "orbit") T.camera.mode("orbit");          // an underground hit keeps the x-ray on (leaving + re-entering rebuilt every tile twice)
    if (typeof r.action === "function") { try { r.action(r); } catch (e) { console.error("[twin] search action", e); } }
    else if (Number.isFinite(+r.lon) && Number.isFinite(+r.lat)) T.camera.flyTo({ lon: r.lon, lat: r.lat, height: (r.height ?? 500) + (T.terrain ? T.geo.groundHeight(r.lon, r.lat) : 0), heading: 0, pitch: -42, duration: 1.8 });
    T.emit("search:select", r);
  };
  input.addEventListener("focus", () => { if (!focused) { focused = true; T.emit("search:focus"); } warm(); if (results.length) box.classList.add("open"); });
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
  return b;
}
/* Declared controls (CONTRACT Additions, V1b): mod.controls = [{label, kind:"toggle"|"button"|"select", get(), set(v), run(), options:[[value,label]], badge:{text,kind}, title}] */
function renderControls(mod) {
  const wrap = document.createElement("div"); wrap.className = "ctl";
  mod.controls.forEach((c, i) => {
    const kind = c.kind || "toggle"; let v; try { v = c.get?.(); } catch (e) { modErr(mod, "controls.get", e); }
    const badge = c.badge ? ui.badges([c.badge]) : "";
    if (kind === "toggle") {
      const lab = document.createElement("label"); lab.className = "row"; lab.title = c.title || "";
      lab.innerHTML = `<input type="checkbox" data-ctl="${i}" ${v ? "checked" : ""}><span class="name">${esc(c.label)}</span>${badge}`;
      lab.querySelector("input").addEventListener("change", e => { try { c.set?.(e.target.checked); } catch (err) { modErr(mod, "controls.set", err); } T.emit("control", { id: mod.id, label: c.label, value: e.target.checked }); });
      wrap.appendChild(lab);
    } else if (kind === "select") {
      const lab = document.createElement("label"); lab.className = "row"; lab.title = c.title || "";
      lab.innerHTML = `<span class="name">${esc(c.label)}</span><select data-ctl="${i}" class="tw-sel sm">${(c.options || []).map(o => `<option value="${esc(o[0])}" ${String(o[0]) === String(v) ? "selected" : ""}>${esc(o[1] ?? o[0])}</option>`).join("")}</select>${badge}`;
      lab.querySelector("select").addEventListener("change", e => { try { c.set?.(e.target.value); } catch (err) { modErr(mod, "controls.set", err); } T.emit("control", { id: mod.id, label: c.label, value: e.target.value }); });
      wrap.appendChild(lab);
    } else {
      const b = document.createElement("button"); b.className = "tw-ib ctlbtn"; b.title = c.title || ""; b.innerHTML = `${esc(c.label)}${badge}`;
      b.addEventListener("click", () => { try { (c.run || c.set)?.(true); } catch (err) { modErr(mod, "controls.run", err); } });
      wrap.appendChild(b);
    }
  });
  return wrap;
}
function renderLayerRow(mod) {
  const g = groupEl(mod.group || "City");
  const row = document.createElement("div"); row.className = `tw-mod pending ${mod._on ? "" : "off"}`; row.dataset.mod = mod.id;
  const leg = mod.legend?.length ? `<div class="leg ${mod.legendKind === "line" ? "line" : ""}">${mod.legend.map(l => `<span><i style="background:${esc(l[0])}"></i>${esc(l[1])}</span>`).join("")}</div>` : "";
  row.innerHTML = `<label class="row"><input type="checkbox" ${mod._on ? "checked" : ""}><span class="name">${esc(mod.label || mod.id)}</span>${ui.badges(badgesFor(mod)) || `<span class="tw-badges"></span>`}</label>` +
    (mod.provenance ? `<div class="prov">${esc(mod.provenance)}</div>` : "") + leg;
  row.querySelector("input").addEventListener("change", e => setLayer(mod.id, e.target.checked, { user: true }));
  if (Array.isArray(mod.controls) && mod.controls.length) row.appendChild(renderControls(mod));
  // stable order inside a group: config.js module order (sub-modules registered by a parent sort right after it), then arrival
  const idx = cfg.modules.findIndex(p => p.endsWith(`/${mod.id}.js`)); const parent = mod.parent ? cfg.modules.findIndex(p => p.endsWith(`/${mod.parent}.js`)) : -1;
  row.dataset.order = String(idx !== -1 ? idx * 10 : parent !== -1 ? parent * 10 + 5 : 9999);
  const next = [...g.querySelectorAll(":scope > .tw-mod")].find(r => +r.dataset.order > +row.dataset.order);
  g.insertBefore(row, next || null); mod._row = row;
}
function setLayer(id, on, { persist = true, user = false } = {}) {
  const mod = T.modules.get(id); if (!mod) return;
  mod._on = on; if (persist) { layerPrefs[id] = on; savePrefs(); } if (user) layersTouched = true;
  mod._row?.classList.toggle("off", !on); const cb = mod._row?.querySelector(":scope > .row input"); if (cb) cb.checked = on;
  if (mod._deferred) { if (on && lodAllows(mod, lastCam?.band)) queueLazy(mod); else lodNote(mod, on ? zoomNote(mod) : "loads when you switch it on"); }
  else if (mod._ready && !mod._lodHidden) { call(mod, "setVisible", on); if (on && mod.onCamera) { if (!lastCam) dispatchCamera(); else call(mod, "onCamera", lastCam); } }
  else if (mod._ready && mod._lodHidden && !on) call(mod, "setVisible", false);
  T.emit("layer", { id, on }); writeHashSoon();
}
T.layer = { set: setLayer, retry: retryInit, isOn: id => !!T.modules.get(id)?._on, list: () => [...T.modules.values()].map(m => ({ id: m.id, on: !!m._on, ready: !!m._ready, group: m.group, lodHidden: !!m._lodHidden, deferred: !!m._deferred })) };
/* ---------------- camera-height level of detail (cfg.lod; perf pass 2026-12-24) ----------------
   band = street | district | island (camPayload). A module listed in cfg.lod.gate is drawn only at that band or closer: gated out it
   keeps the user's on/off choice and its row says "zoom in". A module listed in cfg.lod.lazy is not initialised (no data fetched)
   until the camera first enters a band that allows it. */
const BAND_RANK = { street: 0, district: 1, island: 2 };
const bandKm = gate => ((gate === "street" ? cfg.lod?.streetH : cfg.lod?.islandH) ?? (gate === "street" ? 2500 : 12000)) / 1000;
function lodAllows(mod, band) { const gate = cfg.lod?.gate?.[mod.id]; return !gate || !band || (BAND_RANK[band] ?? 0) <= (BAND_RANK[gate] ?? 2); }
/* The note under a layer row ("zoom in below 2.5 km…", "loads when you switch it on"): its own class, not .prov, so an OFF row still
   shows it; a no-op when the text is unchanged (applyLod re-evaluates it 4× a second). */
function lodNote(mod, text) {
  let el = mod._row?.querySelector(":scope > .lodnote"); if (!text) { el?.remove(); return; }
  if (!el) { el = document.createElement("div"); el.className = "lodnote"; mod._row?.appendChild(el); } if (el.textContent !== text) el.textContent = text;
}
const zoomNote = mod => `zoom in below ${bandKm(cfg.lod?.gate?.[mod.id])} km to draw this layer`;
/* Row state classes: `pending` = initialising or failed (name dimmed); `deferred` = healthy, waits for zoom / for its switch (normal name). */
function markDeferred(mod, on) { const c = mod._row?.classList; if (!c) return; c.toggle("deferred", !!on); if (on) c.remove("pending"); }
async function initModule(mod, tag = "") {
  if (mod._ready || mod._initing) return; mod._initing = true; mod._deferred = false; markDeferred(mod, false); mod._row?.classList.add("pending"); lodNote(mod, "loading…");
  try {
    await mod.init?.(T); mod._ready = true; mod._row?.classList.remove("pending");
    if (mod._lodHidden) call(mod, "setVisible", false);
    else { call(mod, "setVisible", mod._on); if (mod._on && mod.onCamera && lastCam) call(mod, "onCamera", lastCam); }
    log(`module ${mod.id} ready${tag}`);
  } catch (e) { markFailed(mod, e); }
  lodNote(mod, mod._lodHidden ? zoomNote(mod) : null);
  mod._initing = false; T.emit("module", { id: mod.id, ready: mod._ready });
}
/* Lazy modules initialise one at a time (each fetches island-wide data and builds primitives): a burst of five at the
   island → district transition would freeze the page for seconds. A module that was switched off or gated out again
   while it waited goes back to deferred. */
const lazyQ = []; let lazyBusy = false;
/* force = initialise even while gated out (the search box needs the module's data; it stays setVisible(false) until the camera allows it). */
function queueLazy(mod, force = false) { if (force) mod._forceInit = true; if (mod._ready || mod._initing || lazyQ.includes(mod)) return; mod._deferred = false; lodNote(mod, "queued…"); lazyQ.push(mod); pumpLazy(); }
async function pumpLazy() {
  if (lazyBusy) return; lazyBusy = true;
  while (lazyQ.length) {
    const m = lazyQ.shift();
    if (!m._forceInit && (m._lodHidden || !m._on)) { m._deferred = true; markDeferred(m, true); lodNote(m, m._lodHidden ? zoomNote(m) : "loads when you switch it on"); continue; }
    await initModule(m, m._forceInit ? " (search)" : " (lazy)"); m._forceInit = false; await new Promise(r => setTimeout(r, 300));
  }
  lazyBusy = false;
}
function applyLod(cam) {
  if (!cam?.band) return;
  for (const m of T.modules.values()) {
    const gate = cfg.lod?.gate?.[m.id]; if (!gate) continue;
    if (lodAllows(m, cam.band)) {
      if (m._lodHidden) { m._lodHidden = false; lodNote(m, null); if (m._ready && m._on) { call(m, "setVisible", true); if (m.onCamera) call(m, "onCamera", cam); } }
      if (m._deferred && m._on) queueLazy(m);
      else if (m._deferred) lodNote(m, "loads when you switch it on");
    } else if (!m._lodHidden) {
      m._lodHidden = true; lodNote(m, zoomNote(m));
      if (m._ready && m._on) call(m, "setVisible", false);
    }
  }
}
T.register = async function register(mod) {
  if (!mod || !mod.id) { console.warn("[twin] register: module without id", mod); return; }
  if (T.modules.has(mod.id)) { console.warn("[twin] duplicate module", mod.id); return; }
  T.modules.set(mod.id, mod);
  mod._on = hashLayers ? hashLayers.has(mod.id) : (mod.id in layerPrefs ? !!layerPrefs[mod.id] : mod.defaultOn !== false); mod._ready = false; mod._errors = 0;
  renderLayerRow(mod);
  if (mod.attribution) addAttribution(mod.attribution);
  const gate = cfg.lod?.gate?.[mod.id], lazy = Array.isArray(cfg.lod?.lazy) && cfg.lod.lazy.includes(mod.id);
  if (gate && lastCam?.band && !lodAllows(mod, lastCam.band)) { mod._lodHidden = true; lodNote(mod, `zoom in below ${bandKm(gate)} km to draw this layer`); }
  if (lazy && (!lastCam?.band || mod._lodHidden || !mod._on)) {
    mod._deferred = true; markDeferred(mod, true);                    // healthy, just not loaded yet: normal name colour, note visible even on an OFF row
    if (!mod._lodHidden) lodNote(mod, mod._on ? `loads when you zoom in below ${bandKm(gate)} km` : "loads when you switch it on");
    T.emit("module", { id: mod.id, ready: false });
  }
  else await initModule(mod);
  return mod;
};
function markFailed(mod, e) {
  mod._failed = true; modErr(mod, "init", e); mod._row?.classList.add("pending");
  const name = mod._row?.querySelector(".name"); if (!name || name.querySelector(".tw-b.failed")) return;
  name.insertAdjacentHTML("beforeend", ` <span class="tw-b failed" title="${esc(e.message || e)} — click to retry">failed ↻</span>`);
  name.querySelector(".tw-b.failed").addEventListener("click", ev => { ev.preventDefault(); ev.stopPropagation(); retryInit(mod.id); });
}
async function retryInit(id) {
  const mod = T.modules.get(id); if (!mod || !mod._failed) return false;
  mod._failed = false; mod._row?.querySelector(".tw-b.failed")?.remove(); ui.toast(`Retrying ${mod.label || mod.id}…`, 1800);
  await initModule(mod, " (retry)"); return mod._ready;
}
/* Drive mode: the sim registers a start function; the header button follows the `drive:available` event (either path enables it). */
function setDriveButton(ok) { const b = $('#modes [data-mode="drive"]'); if (!b) return; b.disabled = !ok; b.title = ok ? "Ride a simulated vehicle (5)" : "Ride a simulated vehicle — enabled once the traffic simulation module loads"; }
T.sim = {
  registerDrive(fn) { driveFn = typeof fn === "function" ? fn : null; T.emit("drive:available", !!driveFn); },
  driveAvailable: () => !!driveFn,
};
T.on("drive:available", ok => setDriveButton(!!ok));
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
function visibleModules() { return [...T.modules.values()].filter(m => m._on && m._ready && !m._lodHidden); }
function doPick(pos, drill) {
  let list; try { list = drill ? scene.drillPick(pos, 10) : [scene.pick(pos)]; } catch (e) { console.warn("[twin] pick", e); list = [undefined]; }
  const ground = groundAt(pos), mods = visibleModules();
  for (const picked of list) for (const mod of mods) {
    if (!mod.pick) continue; const card = call(mod, "pick", picked, ground);
    if (card) { if (!card.badges?.length && mod.badges) card.badges = mod.badges; ui.card(card); T.emit("pick", { picked, card, ground, module: mod.id, position: pos }); return; }
  }
  ui.card(null); T.emit("pick", { picked: undefined, ground, position: pos });
}
function wirePicking() {
  const handler = new C.ScreenSpaceEventHandler(canvas);
  handler.setInputAction(e => doPick(e.position, false), C.ScreenSpaceEventType.LEFT_CLICK);
  handler.setInputAction(e => doPick(e.position, true), C.ScreenSpaceEventType.LEFT_CLICK, C.KeyboardEventModifier.SHIFT);
  /* Hover = one scene.pick (a full pick-pass render) on pointer PAUSE, not on every move: the old 70 ms throttle added up to 14 renders a
     second while the mouse moved, roughly halving the frame rate at district / street (perf review P5). Skipped while a button is
     held (drag), while the camera is still moving (changed within 150 ms) and at the island band (300 tiles to pick through, no
     tooltip worth it). Click / shift-click picking is unchanged. */
  let lastHover = null, tipAt = null, ptrDown = false, camMovedAt = 0;
  camera.changed.addEventListener(() => { camMovedAt = performance.now(); });
  canvas.addEventListener("pointerdown", () => { ptrDown = true; }); window.addEventListener("pointerup", () => { ptrDown = false; }); window.addEventListener("pointercancel", () => { ptrDown = false; });
  const clearHover = () => { ui.tooltip(null); tipAt = null; canvas.style.cursor = ""; if (lastHover) { lastHover = null; T.emit("hover", { picked: undefined }); } };
  const hover = debounce(pos => {
    if (dragging || ptrDown || performance.now() - camMovedAt < 150 || lastCam?.band === "island") return;
    let picked; try { picked = scene.pick(pos); } catch { picked = undefined; }
    const tip = picked?.id?.tip; ui.tooltip(tip, pos.x, pos.y); tipAt = tip ? pos : null; canvas.style.cursor = picked?.id ? "pointer" : "";
    const key = picked?.id ? `${picked.id.module}:${picked.id.key}` : null;
    if (key !== lastHover) { lastHover = key; T.emit("hover", { picked, position: pos }); }
  }, 80);
  handler.setInputAction(e => {
    const pos = e.endPosition;
    if (tipAt && (Math.abs(pos.x - tipAt.x) > 24 || Math.abs(pos.y - tipAt.y) > 24)) { ui.tooltip(null); tipAt = null; }   // the tooltip does not trail the pointer
    hover(pos);
  }, C.ScreenSpaceEventType.MOUSE_MOVE);
  canvas.addEventListener("mouseleave", clearHover);
  T._pickHandler = handler;
}

/* ---------------- camera API + modes ---------------- */
let dragging = false;
T.camera = {
  info() { const c = T.geo.cameraCarto(); return { ...c, heading: deg(camera.heading), pitch: deg(camera.pitch), roll: deg(camera.roll) }; },
  band() { return lastCam?.band || bandOfHeight(T.geo.cameraCarto().height); },     // street | district | island (the band modules were last told about)
  flyTo({ lon, lat, height, heading = 0, pitch = -45, duration = 1.6, roll = 0, complete, cancel }) {
    ui.tooltip(null);
    camera.flyTo({ destination: C.Cartesian3.fromDegrees(lon, lat, height), orientation: { heading: rad(heading), pitch: rad(pitch), roll: rad(roll) }, duration, easingFunction: C.EasingFunction.QUADRATIC_IN_OUT, complete, cancel });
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
    if (!["orbit", "walk", "fly", "underground", "drive"].includes(m)) return false;
    if (m === "drive" && !driveFn) { ui.toast("Drive waits for the traffic simulation module"); return false; }
    if (m === T.state.mode) return true;
    const prev = T.state.mode; leaveMode(prev); T.state.mode = m; enterMode(m, prev); ui.tooltip(null);
    document.querySelectorAll("#modes button").forEach(b => b.classList.toggle("on", b.dataset.mode === m));
    T.emit("mode", m); writeHashSoon();
    return true;
  },
};
const ssc = () => scene.screenSpaceCameraController;
function leaveMode(m) {
  if (m === "underground") {
    T.state.underground = false; scene.globe.translucency.enabled = false; scene.globe.translucency.frontFaceAlpha = 1; scene.globe.translucency.backFaceAlpha = 1; ssc().enableCollisionDetection = true;
    T.modules.get("buildings")?.setXray?.(false);
    xrayRestore();
    const c = T.geo.cameraCarto(), g = T.geo.groundHeight(c.lon, c.lat); if (c.height - g < 2) camera.setView({ destination: C.Cartesian3.fromDegrees(c.lon, c.lat, g + 40), orientation: { heading: camera.heading, pitch: rad(-25), roll: 0 } });
    T.status.set("depth", ""); T.emit("underground", false);
  }
  if (m === "drive") { T.camera.follow(null); }
  ssc().enableInputs = true; keys.clear();
}

/* Underground x-ray focus: surface-only layers (cfg.underground.hideLayers) are switched off while the mode is on — not persisted —
   and put back on leaving, so the tunnels are not read through 4,000 cars, POI chips and area labels. Switching one back on in the
   panel during the x-ray is respected (restore only re-enables what this code hid). */
let xrayHidden = [];
function xrayHide() {
  xrayHidden = [];
  for (const id of cfg.underground?.hideLayers || []) { const m = T.modules.get(id); if (m && m._on) { xrayHidden.push(id); setLayer(id, false, { persist: false }); } }
  if (xrayHidden.length) ui.toast(`X-ray: ${xrayHidden.length} surface layers hidden — switch any back on in the panel`);
}
function xrayRestore() { for (const id of xrayHidden) { const m = T.modules.get(id); if (m && !m._on) setLayer(id, true, { persist: false }); } xrayHidden = []; }
function enterMode(m, prev) {
  if (m === "orbit") { ssc().enableCollisionDetection = true; ui.hint("Orbit: drag to turn · wheel to zoom · click for details"); }
  else if (m === "walk") {
    ssc().enableInputs = false;
    const c = T.geo.cameraCarto(); let lon = c.lon, lat = c.lat;
    const g = groundAt(new C.Cartesian2(canvas.clientWidth / 2, canvas.clientHeight / 2)); if (g && c.height - T.geo.groundHeight(c.lon, c.lat) > 40) { lon = g.lon; lat = g.lat; }
    const open = T.modules.get("buildings")?.nearestOpen; if (open) { try { [lon, lat] = open(lon, lat); } catch (e) { console.warn("[twin] nearestOpen", e); } }
    T.camera.lookAt(lon, lat, walkEye, deg(camera.heading), -2);
    ui.hint("Walk: W A S D move · shift runs · drag to look · Q/E eye height");
    settleWalk();
  }
  else if (m === "fly") { ssc().enableInputs = false; ui.hint("Fly: W A S D move · R/F up/down · shift ×5 · drag to look"); }
  else if (m === "underground") {
    T.state.underground = true; ssc().enableCollisionDetection = false; scene.globe.translucency.enabled = true;
    // the band of the camera as it is NOW — lastCam is throttled to 4 Hz and is stale right after a programmatic jump (#mode=underground landed at the 5.2 km overview instead of −28 m at Raffles Place: boot review C1)
    const ug = cfg.underground || {}, bandNow = bandOfHeight(T.camera.info().height);
    scene.globe.translucency.frontFaceAlpha = ug.xray?.[bandNow] ?? 0.3; scene.globe.translucency.backFaceAlpha = 0.6;
    T.modules.get("buildings")?.setXray?.(true);
    xrayHide();
    if (bandNow === "island" && ug.overview) camera.flyTo({ destination: C.Cartesian3.fromDegrees(ug.overview.lon, ug.overview.lat, ug.overview.height), orientation: { heading: rad(ug.overview.heading || 0), pitch: rad(ug.overview.pitch ?? -50), roll: 0 }, duration: 2.2 });
    ui.hint("Underground x-ray: the surface is see-through · tunnels drawn at depth · wheel / F to dive below ground (to −80 m) · click a tunnel for depth and source"); T.emit("underground", true);
  }
  else if (m === "drive") { ssc().enableInputs = false; try { driveFn(T); } catch (e) { console.error("[twin] drive", e); ui.toast("Drive failed to start"); } ui.hint("Drive: riding a simulated vehicle · 1 returns to orbit"); }
}
/* Walk mode entered before the footprints around the eye were streamed (deep link, far jump): once the tile is in, step out of
   any building we landed inside. Polls the buildings module for up to 30 s, then gives up quietly. */
let walkSettleTimer = null;
function settleWalk() {
  clearInterval(walkSettleTimer); let tries = 0;
  walkSettleTimer = setInterval(() => {
    const B = T.modules.get("buildings");
    if (T.state.mode !== "walk" || ++tries > 15 || !B?.hasTile) { clearInterval(walkSettleTimer); walkSettleTimer = null; return; }
    const c = T.geo.cameraCarto(); if (!B.hasTile(c.lon, c.lat)) return;
    clearInterval(walkSettleTimer); walkSettleTimer = null;
    try { if (B.featureAt(c.lon, c.lat)) { const [lon, lat] = B.nearestOpen(c.lon, c.lat); T.camera.lookAt(lon, lat, walkEye, deg(camera.heading), deg(camera.pitch)); ui.toast("Stepped out of the building you landed in", 2200); } } catch (e) { console.warn("[twin] settleWalk", e); }
  }, 2000);
}
/* #mode=… from the URL: without #at / #vp the camera first goes to cfg.modeDefaults[mode] (Raffles Place). */
function applyHashMode(m, placed) {
  const d = cfg.modeDefaults?.[m];
  if (!placed && d) {
    if (m === "walk") T.camera.lookAt(d.lon, d.lat, walkEye, d.heading ?? 0, d.pitch ?? -2);
    else { const base = m === "underground" ? T.geo.groundHeight(d.lon, d.lat) : 0; camera.setView({ destination: C.Cartesian3.fromDegrees(d.lon, d.lat, base + (d.height ?? 200)), orientation: { heading: rad(d.heading ?? 0), pitch: rad(d.pitch ?? -10), roll: 0 } }); }
    dispatchCamera();                                    // refresh lastCam (band, tiles) for the new position before the mode reads it
  }
  if (m === "drive" && !driveFn) { ui.toast("#mode=drive: the traffic simulation has not registered a driver yet"); return; }
  T.camera.mode(m);
}

/* ---------------- keyboard + motion ---------------- */
function typing() { const a = document.activeElement; return a && (a.tagName === "INPUT" || a.tagName === "SELECT" || a.tagName === "TEXTAREA"); }
function wireKeys() {
  window.addEventListener("keydown", e => {
    if (typing()) return;
    const k = e.key;
    if (k === "?" ) { $("#help").classList.toggle("open"); return; }
    if (k === "Escape") { $("#help").classList.remove("open"); closeCoverage(); ui.card(null); return; }
    if (k === "/") { e.preventDefault(); $("#search").focus(); return; }
    if (k === "i" || k === "I") { $("#coverage")?.classList.contains("open") ? closeCoverage() : openCoverage(); return; }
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
  // per-frame motion + module ticks (a module whose tick keeps throwing is switched off after 5 errors; the page goes on)
  let tPrev = performance.now(), frameNo = 0;
  scene.preUpdate.addEventListener(() => {
    const now = performance.now(), dt = Math.min(0.1, (now - tPrev) / 1000); tPrev = now; frameNo++;
    stepMotion(dt); stepFollow(); stepUnderground();
    const when = T.state.time || new Date();
    const every = cfg.lod?.tickEvery?.[lastCam?.band] || null;   // per-band frame skipping (dt accumulates, so the pace is unchanged)
    for (const m of T.modules.values()) {
      if (!m._on || !m._ready || !m.tick || m._tickOff || m._lodHidden) continue;
      let d = dt; const n = every?.[m.id];
      if (n > 1) { m._tickAcc = (m._tickAcc || 0) + dt; if (frameNo % n) continue; d = Math.min(0.5, m._tickAcc); m._tickAcc = 0; }
      try { m.tick(d, when); }
      catch (e) { m._tickErrors = (m._tickErrors || 0) + 1; modErr(m, "tick", e); if (m._tickErrors >= 5) { m._tickOff = true; console.warn(`[twin] ${m.id}.tick switched off after 5 errors`); m._row?.querySelector(".tw-b.err")?.insertAdjacentText("beforeend", " · tick off"); } }
    }
  });
}
function stepMotion(dt) {
  const mode = T.state.mode; if (!keys.size) return;
  const has = k => keys.has(k), shift = has("shift");
  const fwd = (has("w") || has("arrowup") ? 1 : 0) - (has("s") || has("arrowdown") ? 1 : 0);
  const str = (has("d") || has("arrowright") ? 1 : 0) - (has("a") || has("arrowleft") ? 1 : 0);
  const vert = (has("r") || has("e") ? 1 : 0) - (has("f") || has("q") ? 1 : 0);
  if (mode === "walk") {
    const c = T.geo.cameraCarto(); let lon = c.lon, lat = c.lat, moved = false;
    const sp = (shift ? cfg.walk.run : cfg.walk.speed) * dt;
    if (fwd || str) {
      const hd = deg(camera.heading), [nlon, nlat] = offsetM(lon, lat, hd + deg(Math.atan2(str, fwd)), sp);
      const hit = walkBlocked(lon, lat, nlon, nlat);
      if (!hit) { lon = nlon; lat = nlat; moved = true; }
      else {                                                           // slide along the wall: the forward-only move, then the sideways-only move
        for (const a of [fwd ? hd + (fwd > 0 ? 0 : 180) : null, str ? hd + (str > 0 ? 90 : -90) : null]) {
          if (a == null) continue; const [x, y] = offsetM(lon, lat, a, sp); if (!walkBlocked(lon, lat, x, y)) { lon = x; lat = y; moved = true; break; }
        }
        if (!moved && performance.now() - lastBlockHint > 1500) { lastBlockHint = performance.now(); ui.hint(`Blocked by ${hit.n || (cfg.classLabels[hit.c] || "a building").toLowerCase()} — turn or step sideways`, 1800); }
      }
    }
    if (vert) walkEye = clamp(walkEye + vert * 0.8 * dt, cfg.walk.minEye, cfg.walk.maxEye);
    if (moved || vert) T.camera.lookAt(lon, lat, walkEye, deg(camera.heading), deg(camera.pitch));
  } else if (mode === "fly" || mode === "underground") {
    const sp = cfg.fly.speed * (shift ? cfg.fly.boost : 1) * dt;
    if (fwd) camera.moveForward(fwd * sp); if (str) camera.moveRight(str * sp); if (vert) camera.moveUp(vert * sp);
    const c = T.geo.cameraCarto(), g = T.geo.groundHeight(c.lon, c.lat); const floor = mode === "underground" ? g + cfg.underground.minHeight : g + 1.2;
    if (c.height < floor) camera.setView({ destination: C.Cartesian3.fromDegrees(c.lon, c.lat, floor), orientation: { heading: camera.heading, pitch: camera.pitch, roll: 0 } });
  }
}
/* Walk mode collision (journeys review J-05): the footprint the step from → to would enter, or null when it is open ground, when the
   Buildings layer is off / not streamed here yet, or when the walker is already inside one (so a bad landing can still be walked out
   of). featureAt is a centroid-prefiltered point-in-ring over ≤ 9 tiles — cheap enough for every frame a key is held. */
let lastBlockHint = 0;
function walkBlocked(lon, lat, nlon, nlat) {
  const B = T.modules.get("buildings"); if (!B?._ready || !B._on || !B.hasTile?.(nlon, nlat)) return null;
  try { const b = B.featureAt(nlon, nlat); if (!b || B.featureAt(lon, lat)) return null; return b; } catch { return null; }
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
  const xray = cfg.underground.xray?.[lastCam?.band || "district"] ?? 0.3;
  tr.frontFaceAlpha = near ? cfg.underground.frontFaceAlpha : xray; tr.backFaceAlpha = 0.6;
  const floor = ground + cfg.underground.minHeight;
  if (c.height < floor) camera.setView({ destination: C.Cartesian3.fromDegrees(c.lon, c.lat, floor), orientation: { heading: camera.heading, pitch: camera.pitch, roll: 0 } });
  const depth = ground - c.height; T.status.set("depth", depth > 0.5 ? `depth ${depth.toFixed(1)} m` : (near ? "surface" : ""));
}

/* ---------------- camera events ---------------- */
/* Camera band from height. With `prev`, hysteresis (cfg.lod.hysteresis, 0.1): street is only left above streetH × 1.1 and island only
   below islandH × 0.9, so a camera hovering at 2.5 km or 12 km does not flip roads / signs / utilities / nature / aero / pois / live /
   buildings on every 4 Hz event (perf review P8). Without `prev` it is the plain threshold test (one-off decisions). */
let prevBand = null;
function bandOfHeight(h, prev = null) {
  const sH = cfg.lod?.streetH ?? 2500, iH = T.quality?.islandHeight || cfg.lod?.islandH || 12000, hy = cfg.lod?.hysteresis ?? 0.1;
  if (prev === "street" && h < sH * (1 + hy)) return "street";
  if (prev === "island" && h >= iH * (1 - hy)) return "island";
  return h < sH ? "street" : h >= iH ? "island" : "district";
}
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
  const prof = T.quality || {};
  const r = (prof.tileRadiusByHeight || cfg.tileRadiusByHeight || []).find(([h]) => info.height < h)?.[1] ?? cfg.tileRadius;
  const band = bandOfHeight(info.height, prevBand); prevBand = band;
  for (let dy = -r; dy <= r; dy++) for (let dx = -r; dx <= r; dx++) {
    const tx = cx + dx, ty = cy + dy; if (tx < 0 || ty < 0 || tx > G.txMax || ty > G.tyMax) continue;
    const [w, s, e, n] = T.geo.tileRect(tx, ty); if (e < bbox[0] - G.cell || w > bbox[2] + G.cell || n < bbox[1] - G.cell || s > bbox[3] + G.cell) continue;
    tiles.push({ k: `${tx}_${ty}`, d: dx * dx + dy * dy });
  }
  tiles.sort((a, b) => a.d - b.d);
  // island band: every grid cell the view rectangle touches, nearest first (buildings.js uses this at the island band; follows the band's hysteresis)
  let tilesAll = null;
  if (band === "island") {
    tilesAll = [];
    const x0 = Math.max(0, Math.floor((bbox[0] - G.lon0) / G.cell)), x1 = Math.min(G.txMax, Math.floor((bbox[2] - G.lon0) / G.cell));
    const y0 = Math.max(0, Math.floor((bbox[1] - G.lat0) / G.cell)), y1 = Math.min(G.tyMax, Math.floor((bbox[3] - G.lat0) / G.cell));
    for (let ty = y0; ty <= y1; ty++) for (let tx = x0; tx <= x1; tx++) tilesAll.push({ k: `${tx}_${ty}`, d: (tx - cx) ** 2 + (ty - cy) ** 2 });
    tilesAll.sort((a, b) => a.d - b.d); tilesAll = tilesAll.map(t => t.k);
  }
  return { ...info, centre, bbox, tile: `${cx}_${cy}`, radius: r, tiles: tiles.map(t => t.k), tilesAll, quality: T.state.quality, island: !!tilesAll, band };
}
function dispatchCamera() {
  if (!canvas) return;
  try { lastCam = camPayload(); } catch (e) { console.warn("[twin] camera payload", e); return; }
  T.emit("camera", lastCam);
  applyLod(lastCam);
  for (const m of T.modules.values()) {
    if (!m._on || !m._ready || !m.onCamera || m._camOff || m._lodHidden) continue;
    try { m.onCamera(lastCam); }
    catch (e) { m._camErrors = (m._camErrors || 0) + 1; modErr(m, "onCamera", e); if (m._camErrors >= 10) { m._camOff = true; console.warn(`[twin] ${m.id}.onCamera switched off after 10 errors`); } }
  }
}
function wireCamera() {
  const fire = throttle(dispatchCamera, 1000 / cfg.cameraEventHz);
  T.camera.refresh = dispatchCamera;
  camera.percentageChanged = 0.003; camera.changed.addEventListener(fire); camera.moveEnd.addEventListener(fire);
  camera.changed.addEventListener(() => { if (!vpFlight) hashVp = null; });
  camera.moveEnd.addEventListener(() => { const f = vpFlight; vpFlight = null; if (f && !f.done) hashVp = null; writeHashSoon(); });
  window.addEventListener("resize", fire);
  // the first frames have no globe surface yet: fire again once the basemap has settled
  let n = 0; const early = scene.postRender.addEventListener(() => { if (++n === 2 || (scene.globe.tilesLoaded && n > 10)) { dispatchCamera(); if (scene.globe.tilesLoaded && n > 10) early(); } });
}

/* ---------------- hash API ---------------- */
function currentHash() {
  const parts = [];
  if (hashVp) parts.push(`vp=${encodeURIComponent(hashVp)}`);
  else if (camera) { const i = T.camera.info(); const hd = ((i.heading % 360) + 360) % 360; parts.push(`at=${i.lon.toFixed(5)},${i.lat.toFixed(5)},${i.height.toFixed(1)},${hd >= 359.95 ? "0.0" : hd.toFixed(1)},${i.pitch.toFixed(1)}`); }
  if (T.state.mode !== "orbit") parts.push(`mode=${T.state.mode}`);
  if (layersTouched) parts.push(`layers=${[...T.modules.values()].filter(m => m._on).map(m => m.id).join(",")}`);
  if (T.state.quality !== (cfg.qualityDefault || "high")) parts.push(`quality=${T.state.quality}`);
  return "#" + parts.join("&");
}
function writeHash() {
  if (!camera) return; const h = currentHash(); if (h === location.hash || h === lastWrittenHash) return;
  lastWrittenHash = h; try { history.replaceState(null, "", h); } catch {} T.emit("hash", h);
}
const writeHashSoon = debounce(writeHash, 400);
function applyHash(H) {
  if (H.quality && cfg.quality[H.quality]) applyQuality(H.quality, { persist: false });
  if (H.at) { hashVp = null; camera.setView({ destination: C.Cartesian3.fromDegrees(H.at.lon, H.at.lat, H.at.height), orientation: { heading: rad(H.at.heading), pitch: rad(H.at.pitch), roll: 0 } }); }
  else if (H.vp) T.viewpoint(H.vp, { duration: 1.2 });
  if (Array.isArray(H.layers)) { const want = new Set(H.layers); for (const m of T.modules.values()) if (!!m._on !== want.has(m.id)) setLayer(m.id, want.has(m.id), { persist: false, user: true }); layersTouched = true; }
  if (H.mode) { if (H.mode === "orbit") T.camera.mode("orbit"); else applyHashMode(H.mode, !!(H.at || H.vp)); }
  dispatchCamera();
}
function wireHash() {
  window.addEventListener("hashchange", () => { if (location.hash === lastWrittenHash) return; const H = readHash(); lastWrittenHash = location.hash; applyHash(H); });
}
T.hash = { read: readHash, current: currentHash, write: writeHash, apply: applyHash, link: () => location.origin + location.pathname + location.search + currentHash() };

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

/* ---------------- status: fps, tiles + performance guard ---------------- */
T.perf = { fps: null, lowSince: null, hinted: 0, hints: 0 };
function wireStatus() {
  let frames = 0, t0 = performance.now();
  const guard = cfg.perfGuard || { fps: 20, seconds: 10, repeatAfterS: 180 };
  scene.postRender.addEventListener(() => {
    frames++; const now = performance.now();
    if (now - t0 >= 1000) {
      const fps = Math.round(frames * 1000 / (now - t0)); frames = 0; t0 = now; T.perf.fps = fps;
      T.status.set("fps", `${fps} fps`, fps < 20 ? "bad" : fps < 40 ? "stale" : "");
      const n = scene.globe._surface?._tilesToRender?.length; T.status.set("tiles", `tiles ${n ?? "—"}${scene.globe.tilesLoaded ? "" : "…"}`);
      if (fps < guard.fps) {
        if (!T.perf.lowSince) T.perf.lowSince = now;
        else if (now - T.perf.lowSince >= guard.seconds * 1000 && (!T.perf.hinted || now - T.perf.hinted >= guard.repeatAfterS * 1000)) {
          T.perf.hinted = now; T.perf.hints++;
          const q = T.state.quality;
          ui.hint(q === "low" ? `Low frame rate (${fps} fps) at quality "low" — switch off Traffic, Trees or Signs in the layer panel` : `Low frame rate (${fps} fps for ${guard.seconds} s) — try Quality · Low in the header`, 9000);
          T.emit("perf:low", { fps, quality: q });
        }
      } else T.perf.lowSince = null;
    }
  });
}

/* ---------------- live status ---------------- */
let liveStatus = null;
function wireLive() {
  const every = (cfg.live.statusEvery || 30) * 1000; let missing = 0;
  const poll = async () => {
    try {
      const r = await fetch(T.data.url(`${cfg.paths.live}/status.json`), { cache: "no-store" });
      if (!r.ok) { missing++; liveStatus = null; T.status.set("live", "live: no feed", ""); T.emit("live:status", null); return; }
      const s = await r.json(); const now = Date.now(); let ok = 0, n = 0;
      for (const [name, src] of Object.entries(s.sources || {})) { n++; const age = (now - Date.parse(src.t || s.t || 0)) / 1000; src.stale = !src.ok || age > 3 * (src.every_s || 60); if (!src.stale) ok++; }
      liveStatus = s; covCache.live = s;
      T.status.set("live", `live ${ok}/${n}`, ok === n && n ? "ok" : ok ? "stale" : "bad"); T.emit("live:status", s);
    } catch (e) { T.status.set("live", "live: —", ""); }
  };
  poll(); setInterval(poll, every);
}

/* ---------------- coverage: TWIN.coverage() + the "What's in this twin" board ---------------- */
const covCache = { osm: null, official: null, live: null, terrain: null, loadedAt: null };
async function loadCoverageManifests() {
  const m = cfg.coverage?.manifests || {};
  const get = async p => { try { const r = await fetch(T.data.url(p), { cache: "no-store" }); return r.ok ? await r.json() : null; } catch { return null; } };
  const [osm, official, live, terrain] = await Promise.all([get(m.osm || "manifest.json"), get(m.official || "official_manifest.json"), get(m.live || "live/status.json"), get(m.terrain || "terrain/terrain.json")]);
  Object.assign(covCache, { osm, official, live: live || covCache.live, terrain, loadedAt: new Date().toISOString() });
  return covCache;
}
function safeStats(m) { if (typeof m.stats !== "function") return null; try { const s = m.stats(); return s && typeof s === "object" ? s : null; } catch (e) { modErr(m, "stats", e); return { error: String(e?.message || e) }; } }
function coverage() {
  const modules = [...T.modules.values()].map(m => ({
    id: m.id, label: m.label || m.id, group: m.group || "City", provenance: m.provenance || "", badges: badgesFor(m).map(b => b.text),
    live: !!m.live, simulated: !!m.simulated, approx: !!m.approx, on: !!m._on, ready: !!m._ready, failed: !!m._failed, errors: m._errors || 0, lastError: m._lastError || null,
    deferred: !!m._deferred, lodHidden: !!m._lodHidden, gateKm: cfg.lod?.gate?.[m.id] ? bandKm(cfg.lod.gate[m.id]) : null,   // lazy / gated state, so the board never calls a healthy deferred layer "loading"
    tickOff: !!m._tickOff, stats: safeStats(m), attribution: m.attribution ? [].concat(m.attribution) : [], datasets: m.datasets || null, sources: m.sources || null,
  }));
  return {
    t: new Date().toISOString(), version: cfg.version, cesium: cfg.cesium.version, quality: T.state.quality, mode: T.state.mode, fps: T.perf.fps,
    terrain: T.terrain ? { ok: true, source: T.terrain.source, kind: T.terrain.kind, px_m: T.terrain.px_m, built: T.terrain.built, range: T.terrain.range,
                           model: T.terrain.model, bare: T.terrain.bare, surface_bin: T.terrain.surfaceBin, samples: T.terrain.bareInfo?.samples || null, gen: T.terrain.gen, meshReady: T.terrain.meshReady } : (T.terrainInfo || { ok: false }),
    modules, errors: modules.reduce((a, m) => a + m.errors, 0), manifests: { osm: covCache.osm, official: covCache.official, live: covCache.live || liveStatus, terrain: covCache.terrain, loadedAt: covCache.loadedAt },
    notYet: cfg.coverage?.notYet || [], phases: cfg.coverage?.phases || [], attribution: T.attribution.list(),
  };
}
T.coverage = Object.assign(coverage, { load: async () => { await loadCoverageManifests(); return coverage(); }, cache: covCache });

const fmtT = iso => { if (!iso) return "—"; const d = new Date(iso); if (Number.isNaN(+d)) return String(iso); return new Intl.DateTimeFormat("en-SG", { timeZone: SG_TZ, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }).format(d); };
const ago = iso => { if (!iso) return ""; const s = (Date.now() - Date.parse(iso)) / 1000; if (!Number.isFinite(s)) return ""; return s < 90 ? `${Math.round(s)} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${(s / 3600).toFixed(1)} h ago` : `${Math.round(s / 86400)} d ago`; };
const chip = (k, v) => `<span class="chip"><b>${esc(String(v))}</b> ${esc(String(k).replace(/_/g, " "))}</span>`;
const LIVE_SOURCES_BY_ID = { live: ["taxis", "cameras", "weather", "forecast2h", "psi", "lta"], flights: ["flights"] };
function moduleAsOf(m, man) {
  const bits = [];
  if (m.live) {
    const src = man.live?.sources || {}; const names = m.sources || LIVE_SOURCES_BY_ID[m.id] || Object.keys(src);
    for (const n of names) { const s = src[n]; if (!s) continue; bits.push(s.needs_key ? `${n}: needs key` : s.ok ? `${n} ${fmtT(s.feed_t || s.t)}${s.n != null ? ` (${fmtNum(s.n)})` : ""}` : `${n}: ${s.err || "down"}`); }
    if (!bits.length) bits.push(man.live ? "no matching live source" : "live feed not running");
  } else {
    if (m.datasets && man.official?.datasets) for (const d of m.datasets) { const x = man.official.datasets[d]; if (x) bits.push(`${d}: ${x.status || "?"} ${fmtT(x.fetched || x.built)}${x.rows != null ? ` (${fmtNum(x.rows)} rows)` : ""}`); }
    if (!bits.length) {
      if (m.badges.includes("OSM") && man.osm?.osm_date) bits.push(`OSM extract ${man.osm.osm_date} (${man.osm.osm_source_id || "osm"}, built ${fmtT(man.osm.built)})`);
      if (m.badges.includes("official") && man.official?.built) bits.push(`official datasets built ${fmtT(man.official.built)}`);
    }
    if (m.simulated) bits.push("synthetic motion — not a feed");
  }
  return bits.join(" · ") || "—";
}
function renderCoverage(cov) {
  const box = $("#coverageBox"); if (!box) return;
  const man = cov.manifests || {};
  const groups = [...new Set([...(cfg.groups || []), ...cov.modules.map(m => m.group)])];
  const rows = groups.map(g => {
    const mods = cov.modules.filter(m => m.group === g); if (!mods.length) return "";
    return `<tr class="g"><th colspan="5">${esc(g)}</th></tr>` + mods.map(m => {
      const st = m.stats && !m.stats.error ? Object.entries(m.stats).filter(([k, v]) => v !== null && v !== undefined && v !== "").slice(0, 12).map(([k, v]) => chip(k, typeof v === "number" ? fmtNum(v, Number.isInteger(v) ? 0 : 2) : v)).join("") : (m.stats?.error ? `<span class="chip bad">stats failed</span>` : `<span class="dim">no stats()</span>`);
      const km = m.gateKm != null ? `${m.gateKm} km` : "";
      const state = m.failed ? `<span class="tw-b err">failed</span>`
        : m.deferred ? (m.on ? `<span class="tw-b" title="not loaded yet — its data is fetched when you zoom in below ${km}">waits for zoom &lt; ${km}</span>` : `<span class="tw-b" title="not loaded yet — fetched when you switch the layer on">off · loads on demand</span>`)
        : !m.ready ? `<span class="tw-b">loading</span>`
        : m.lodHidden ? `<span class="tw-b" title="loaded; drawn only below ${km}">${m.on ? "hidden at this height" : "hidden (layer off)"}</span>`
        : m.on ? `<span class="dot on" title="shown"></span>` : `<span class="dot" title="hidden (layer off)"></span>`;
      const errs = m.errors ? `<span class="tw-b err" title="${esc(m.lastError || "")}">${m.errors} err${m.tickOff ? " · tick off" : ""}</span>` : `<span class="dim">0</span>`;
      const badges = ui.badges([...badgesFor(T.modules.get(m.id))]);
      return `<tr data-mod="${esc(m.id)}"><td class="n">${state} <b>${esc(m.label)}</b>${badges}<div class="prov">${esc(m.provenance)}</div></td><td class="s">${st}</td><td class="d">${esc(moduleAsOf(m, man))}</td><td class="e">${errs}</td><td class="t"><button class="tw-ib sm" data-toggle="${esc(m.id)}">${m.on ? "hide" : "show"}</button></td></tr>`;
    }).join("");
  }).join("");
  const osm = man.osm, off = man.official, live = man.live, ter = man.terrain || cov.terrain;
  /* the grid's model word (an estimate either way → approx) and build_terrain.py's check points: surface reading → bare-earth estimate, metres */
  const terModel = ter?.model ? ` <span class="tw-b approx" title="${esc(/bare/i.test(ter.model) ? "bare-earth ESTIMATE derived from the " + (ter.source || "source") + " surface grid: buildings and forest masked and filled from the open ground around them, water bodies levelled, land younger than the source floored at its platform — not a surveyed DTM" : (ter.source || "Surface") + " SURFACE model: tower clusters and tree canopy read above the real ground")}">${esc(ter.model)}</span>` : "";
  const terSamples = ter?.bare?.samples || ter?.samples || null;
  const terChips = terSamples ? `<div class="chips">${Object.entries(terSamples).filter(([, v]) => Array.isArray(v) && v.length >= 2).map(([k, v]) =>
    `<span class="chip" title="surface grid ${fmtNum(v[0], 1)} m → bare-earth estimate ${fmtNum(v[1], 1)} m"><b>${esc(fmtNum(v[1], 1))} m</b> ${esc(k.replace(/_/g, " "))} <span class="dim">(was ${esc(fmtNum(v[0], 1))})</span></span>`).join("")}</div>` : "";
  const offRows = off?.datasets ? Object.entries(off.datasets).sort((a, b) => a[0].localeCompare(b[0])).map(([k, d]) => `<tr><td>${esc(k)}</td><td>${esc(d.agency || "")}</td><td class="num">${d.rows != null ? fmtNum(d.rows) : "—"}</td><td>${fmtT(d.fetched || d.built)}</td><td><span class="tw-b ${d.status === "ok" ? "official" : "err"}">${esc(d.status || "?")}</span></td></tr>`).join("") : "";
  const liveRows = live?.sources ? Object.entries(live.sources).map(([k, s]) => `<tr><td>${esc(k)}</td><td>${s.needs_key ? `<span class="tw-b approx">needs key</span>` : s.ok ? `<span class="tw-b official">ok</span>` : `<span class="tw-b err">down</span>`}</td><td class="num">${s.n != null ? fmtNum(s.n) : "—"}</td><td>${fmtT(s.feed_t || s.t)} <span class="dim">${esc(ago(s.feed_t || s.t))}</span></td><td class="dim">every ${s.every_s ?? "?"} s${s.src ? ` · ${esc(s.src)}` : ""}${s.err && !s.needs_key ? ` · ${esc(s.err)}` : ""}</td></tr>`).join("") : "";
  const counts = osm?.counts || {};
  const osmChips = [["buildings", counts.bld?.singapore ?? counts.bld?.total], ["of which outside SG (hidden)", counts.bld?.outside_sg], ["roads", counts.roads?.ways], ["graph nodes", counts.roads?.graph_nodes], ["road tunnels", counts.roads?.road_tunnels], ["POIs (OSM)", counts.pois?.pois], ["trees (OSM)", counts.nature?.trees], ["aero features", counts.aero?.features], ["port features", counts.ports?.features]].filter(x => x[1] != null).map(([k, v]) => chip(k, fmtNum(v))).join("");
  box.innerHTML = `
    <button class="tw-ib close" title="Close (esc)">✕</button>
    <h2>What's in this twin <small>v${esc(cov.version)} · CesiumJS ${esc(cov.cesium)} · quality ${esc(cov.quality)} · ${cov.modules.length} modules · ${cov.errors} module error${cov.errors === 1 ? "" : "s"}${cov.fps != null ? ` · ${cov.fps} fps` : ""}</small></h2>
    <p class="lead">Every layer carries its source: <span class="tw-b official">official</span> Singapore government data (data.gov.sg, URA, LTA, NParks, SLA…) · <span class="tw-b osm">OSM</span> OpenStreetMap · <span class="tw-b live">live</span> a real-time feed with its timestamp · <span class="tw-b sim">sim</span> synthetic motion — simulated traffic and trains are never real vehicles · <span class="tw-b approx">approx</span> hand-digitised or schematic alignments. Counts come from each module's <code>stats()</code> right now; dates from the data manifests on disk.</p>
    <div class="cols">
      <div>
        <h3>Layers</h3>
        <table class="cov"><thead><tr><th>Layer</th><th>Counts now</th><th>Data as of</th><th>Errors</th><th></th></tr></thead><tbody>${rows}</tbody></table>
      </div>
    </div>
    <h3>Not in this twin yet <small>honest list — nothing below is faked on the map</small></h3>
    <ul class="notyet">${(cov.notYet || []).map(n => `<li><b>${esc(n.what)}</b> — ${esc(n.why)}${n.phase ? ` <span class="tw-b">phase ${esc(n.phase)}</span>` : ` <span class="tw-b">no date</span>`}</li>`).join("")}</ul>
    <div class="cols two">
      <div>
        <h3>Data on disk</h3>
        <table class="kv">
          <tr><th>OSM extract</th><td>${osm ? `${esc(osm.osm_date || "?")} · ${esc(osm.osm_source_id || "")} · tiles built ${fmtT(osm.built)}<div class="chips">${osmChips}</div>` : `<span class="dim">manifest.json not found</span>`}</td></tr>
          <tr><th>Terrain</th><td>${ter && (ter.ok !== false) ? `${esc(ter.source || "custom heightmap")}${terModel} · ${ter.px_m ? `${ter.px_m} m px` : ""} · ${ter.height_range_m || ter.range ? `0–${fmtNum((ter.height_range_m || ter.range)[1], 0)} m` : ""} · built ${fmtT(ter.built)}${terChips}<div class="dim">${esc(ter.note || "")}</div>` : `<span class="dim">flat ellipsoid (no data/twin/terrain)</span>`}</td></tr>
          <tr><th>Official datasets</th><td>${off ? `${Object.keys(off.datasets || {}).length} datasets · built ${fmtT(off.built)}<details><summary>list</summary><table class="sub"><thead><tr><th>dataset</th><th>agency</th><th>rows</th><th>fetched</th><th></th></tr></thead><tbody>${offRows}</tbody></table></details>` : `<span class="dim">official_manifest.json not found</span>`}</td></tr>
          <tr><th>Live feed</th><td>${live ? `live_feed.py · status ${fmtT(live.t)} <span class="dim">${esc(ago(live.t))}</span><table class="sub"><thead><tr><th>source</th><th></th><th>n</th><th>feed time</th><th></th></tr></thead><tbody>${liveRows}</tbody></table>` : `<span class="dim">live/status.json not found — start pipeline/twin/live_feed.py</span>`}</td></tr>
        </table>
      </div>
      <div>
        <h3>Phases</h3>
        <table class="kv phases">${(cov.phases || []).map(p => `<tr><th>${esc(p[0])}</th><td>${esc(p[1])}</td><td><span class="tw-b ${/progress/.test(p[2]) ? "live" : ""}">${esc(p[2])}</span></td></tr>`).join("")}</table>
        <h3>Attribution</h3>
        <p class="dim small">${cov.attribution.map(esc).join(" · ")}</p>
        <p class="small"><button class="tw-ib sm" data-refresh="1">↻ Refresh counts</button> <span class="dim">manifests read ${fmtT(man.loadedAt)} · <code>TWIN.coverage()</code> returns this as JSON</span></p>
      </div>
    </div>`;
  box.querySelectorAll("[data-toggle]").forEach(b => b.addEventListener("click", () => { const id = b.dataset.toggle; setLayer(id, !T.layer.isOn(id), { user: true }); openCoverage(false); }));
}
let covTimer = null;
async function openCoverage(reload = true) {
  const el = $("#coverage"); if (!el) return null;
  el.classList.add("open"); renderCoverage(coverage());
  if (!covTimer) covTimer = setInterval(() => { if (el.classList.contains("open") && !el.querySelector("details[open]")) renderCoverage(coverage()); }, 5000);   // counts stay live while open
  if (reload || !covCache.loadedAt) { try { await loadCoverageManifests(); } catch {} if (el.classList.contains("open")) renderCoverage(coverage()); }
  T.emit("coverage", true); return coverage();
}
function closeCoverage() { const el = $("#coverage"); if (covTimer) { clearInterval(covTimer); covTimer = null; } if (el?.classList.contains("open")) { el.classList.remove("open"); T.emit("coverage", false); } }
T.on("module", () => { const el = $("#coverage"); if (el?.classList.contains("open")) renderCoverage(coverage()); });   // modules still registering while the board is open

boot().catch(e => { console.error("[twin] boot failed", e); $("#splashMsg").textContent = "Failed to start: " + (e.message || e); });
