/* map_cn.js — China province map: 34 province-level units, choropleth-coloured by any metric the
   provinces builder publishes. Same module contract as map.js: initMap(host) / destroyMap().

   Two deliberate differences from the Singapore map:
   * No basemap. There is no official Chinese tile service usable without a registered key, so the
     style is a background layer plus our own vector sources — the provinces ARE the map.
   * The geometry is Alibaba DataV GeoAtlas, not an official publication (the Ministry of Natural
     Resources standard map service publishes images, not vector data). The caveat card says so.

   As in map.js, data loading and the controls are independent of the GL map: MapLibre only finishes
   loading its style once it has composited a frame, which never happens while the pane is hidden,
   so layer attachment is retried rather than awaited. */
const GEO = "data/cn/geo/";
const METRICS = "data/cn/provinces.json";
const GLYPHS = "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf";
/* CJK glyph ranges are rendered from the browser's own fonts rather than fetched from the glyph
   server, which only carries Latin — without this every Chinese label logs a failed glyph range. */
const CJK = "'PingFang SC','Noto Sans SC','Hiragino Sans GB','Microsoft YaHei',sans-serif";
const CAVEAT = `Boundaries: Alibaba DataV GeoAtlas (not an official publication); statistics cover the
  31 mainland units; Hong Kong, Macao and Taiwan are drawn but carry no NBS data.`;
const FIT = [[73.4, 17.8], [135.3, 53.7]];      // mainland + Hainan; the far southern islands are outside it

const cssVar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const isLight = () => cssVar("--is-light") === "1";
function palette() {
  const L = isLight();
  return { sea: cssVar("--mapbg") || (L ? "#e9edf2" : "#0d1116"),
           land: L ? "#dfe4ea" : "#1c2530", line: L ? "#98a3b1" : "#5c6b7e",
           jd: L ? "#8a97a8" : "#6b7a8f", label: L ? "#2b3440" : "#c8d3e0",
           sub: L ? "#66727f" : "#8b98a9", halo: L ? "#ffffff" : "#0a0c10" };
}

const CHIPS = [{ id: "labels", label: "Province names", layers: ["prov-lbl"] },
               { id: "jd", label: "Boundary line", layers: ["jd-line"] }];

/* Module-level, so the shell re-entering the tab (or a theme toggle, which re-inits the map) keeps
   the chosen metric and layer toggles. The controls are therefore rendered FROM this state, never
   with a hardcoded default, or the chips would lie about what is drawn. */
const state = { map: null, metric: null, metrics: [], areas: null, prov: null, lines: null,
                labels: null, lo: null, hi: null, attached: false,
                on: new Set(CHIPS.map(c => c.id)), _ro: null };

const num = v => v == null || v === "" || isNaN(v) ? null : +v;
const fmtv = v => typeof v === "number"
  ? v.toLocaleString(undefined, { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : 2 }) : String(v);

async function j(url) {
  try { const r = await fetch(url); if (!r.ok) return null; return await r.json(); }
  catch { return null; }
}

/* Browsers cap live WebGL contexts (~16); past the cap a new map silently never loads its style and
   the pane goes blank. Always tear the previous one down first. */
export function destroyMap() {
  if (state._ro) { try { state._ro.disconnect(); } catch { /* gone */ } state._ro = null; }
  if (state.map) { try { state.map.remove(); } catch { /* already gone */ } }
  state.map = null;
  state.attached = false;
}

export async function initMap(host) {
  destroyMap();
  host.innerHTML = `
    <div class="ctl">
      <select id="cnMetric"><option value="">Colour: none</option></select>
      ${CHIPS.map(c => `<span class="chip ${state.on.has(c.id) ? "on" : ""}" data-layer="${c.id}">${c.label}</span>`).join("")}
      <span style="flex:1"></span>
      <span class="badge" id="cnStat">loading…</span>
    </div>
    <div class="maprow">
      <div id="map"></div>
      <div>
        <div class="card"><h3 id="cnTitle">Provinces</h3>
          <div class="note" id="cnNote">Pick a metric to colour the 34 province-level units, then click any
            one for its numbers.</div>
          <div class="mlegend" id="cnLegend"></div></div>
        <div class="card" style="margin-top:12px"><h3>Selected</h3>
          <div id="cnSel" class="note">— nothing selected —</div></div>
        <div class="card" style="margin-top:12px"><h3>Boundaries</h3>
          <div class="note" id="cnCaveat">${CAVEAT}</div></div>
        <div class="card" style="margin-top:12px"><h3>Layers loaded</h3>
          <div id="cnFiles" class="note dim">checking…</div></div>
      </div>
    </div>`;

  // ---------- 1. data, entirely independent of the GL context
  const [prov, lines, met] = await Promise.all([
    j(GEO + "provinces.geojson"), j(GEO + "boundary_lines.geojson"), j(METRICS + "?v=" + Date.now()),
  ]);
  state.prov = prov; state.lines = lines;
  state.areas = met?.areas || null;
  state.metrics = Array.isArray(met?.metrics) ? met.metrics : [];
  state.labels = prov ? labelPoints(prov) : null;

  const files = [["Provinces", prov?.features?.length ?? null], ["Boundary line", lines?.features?.length ?? null],
                 ["Province metrics", state.areas ? Object.keys(state.areas).length : null]];
  document.getElementById("cnFiles").innerHTML = files.map(([n, c]) =>
    `<div>${n} <span class="${c == null ? "miss" : "dim"}">· ${c == null ? "not built yet" : c.toLocaleString() + (n === "Province metrics" ? " units" : " features")}</span></div>`).join("");
  document.getElementById("cnStat").textContent = prov
    ? `${prov.features.length} province-level units` : "geo pending";
  if (!prov) document.getElementById("cnNote").innerHTML =
    `<span class="miss">provinces.geojson not downloaded yet — run
     <code>SGNT_COUNTRY=cn python3 pipeline/cn/sources/cn_geo.py</code>.</span>`;

  // ---------- 2. controls, wired before the map exists
  const sel = document.getElementById("cnMetric");
  sel.innerHTML = `<option value="">Colour: none</option>` +
    state.metrics.map(m => `<option value="${m.key}">${m.label}</option>`).join("");
  if (state.metric && !state.metrics.some(m => m.key === state.metric)) state.metric = null;
  sel.value = state.metric || "";
  if (!state.metrics.length) {
    sel.disabled = true;
    if (prov) document.getElementById("cnNote").innerHTML =
      `<span class="miss">No province metrics yet — run the provinces builder
       (<code>data/cn/provinces.json</code>). The map draws without it.</span>`;
  }
  sel.addEventListener("change", () => {
    state.metric = sel.value || null;
    if (state.prov) { join(); state.map?.getSource("prov")?.setData(state.prov); }
    drawLegend();
  });
  host.querySelectorAll("[data-layer]").forEach(chip => chip.addEventListener("click", () => {
    const id = chip.dataset.layer, on = !state.on.has(id);
    on ? state.on.add(id) : state.on.delete(id);
    chip.classList.toggle("on", on);
    (CHIPS.find(c => c.id === id)?.layers || []).forEach(l => {
      if (state.map?.getLayer(l)) state.map.setLayoutProperty(l, "visibility", on ? "visible" : "none");
    });
  }));
  join();
  drawLegend();

  // ---------- 3. the map itself
  const P = palette();
  const map = new maplibregl.Map({
    container: "map",
    // background only: no raster tiles. Glyphs are a rendering asset, not a data source — without
    // them every symbol layer fails silently and no label ever draws.
    style: { version: 8, glyphs: GLYPHS, sources: {},
             layers: [{ id: "bg", type: "background", paint: { "background-color": P.sea } }] },
    center: [104, 36], zoom: 3.3, pitch: 0, bearing: 0,
    maxBounds: [[70, 15], [140, 56]], localIdeographFontFamily: CJK,
    attributionControl: { compact: true, customAttribution: "Boundaries: Alibaba DataV GeoAtlas — not an official publication" },
  });
  state.map = map;
  window.__cnmap = map; window.__cnstate = state;          // debug handles
  // The pane settles its width after the map is constructed and MapLibre sizes its canvas once;
  // without this the map draws into a sliver of the container.
  try {
    state._ro = new ResizeObserver(() => { try { map.resize(); } catch { /* removed */ } });
    state._ro.observe(document.getElementById("map"));
  } catch { /* no ResizeObserver */ }
  setTimeout(() => { try { map.resize(); } catch { /* removed */ } }, 250);
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

  // isStyleLoaded() also waits on source tiles, which never arrive while the pane is hidden, so it
  // is useless as a gate. Attempt the attach and retry while MapLibre says the style is not ready.
  const attach = () => {
    if (state.attached) return;
    try {
      addLayers(map);
      map.resize();
      map.fitBounds(FIT, { padding: 16, duration: 0 });
      state.attached = true;
    } catch (e) {
      if (!/not done loading/i.test(e.message || "")) {
        console.warn("cn map layers failed:", e.message);
        state.attached = true;                              // a real error — do not spin
      }
    }
  };
  map.on("load", attach);
  map.on("styledata", attach);
  map.on("idle", attach);
  const poll = setInterval(() => { attach(); if (state.attached) clearInterval(poll); }, 400);
  setTimeout(() => clearInterval(poll), 120000);
  attach();
}

/* Labels sit on DataV's published centroid rather than MapLibre's own polygon anchor, which for the
   coastal provinces (and anything with offshore islands) drifts into the sea. */
function labelPoints(prov) {
  return { type: "FeatureCollection", features: prov.features
    .filter(f => Array.isArray(f.properties.centroid))
    .map(f => ({ type: "Feature", properties: { name_en: f.properties.name_en, name_zh: f.properties.name_zh },
                 geometry: { type: "Point", coordinates: f.properties.centroid } })) };
}

function addLayers(map) {
  const P = palette();
  if (state.prov) {
    map.addSource("prov", { type: "geojson", data: state.prov });
    map.addLayer({ id: "prov-fill", type: "fill", source: "prov",
      paint: { "fill-color": ["case", ["has", "_c"], ["get", "_c"], P.land], "fill-opacity": 0.92 } });
    map.addLayer({ id: "prov-line", type: "line", source: "prov",
      paint: { "line-color": P.line, "line-width": ["interpolate", ["linear"], ["zoom"], 3, 0.5, 7, 1.3],
               "line-opacity": 0.9 } });
  }
  if (state.lines) {
    map.addSource("jd", { type: "geojson", data: state.lines });
    map.addLayer({ id: "jd-line", type: "line", source: "jd",
      layout: { visibility: state.on.has("jd") ? "visible" : "none" },
      paint: { "line-color": P.jd, "line-width": 1.1, "line-opacity": 0.85, "line-dasharray": [2, 2] } });
  }
  if (state.labels) {
    map.addSource("lbl", { type: "geojson", data: state.labels });
    map.addLayer({ id: "prov-lbl", type: "symbol", source: "lbl",
      layout: { visibility: state.on.has("labels") ? "visible" : "none",
                "text-field": ["format", ["get", "name_en"], {}, "\n", {}, ["get", "name_zh"], { "font-scale": 0.82 }],
                "text-font": ["Noto Sans Regular"], "text-size": ["interpolate", ["linear"], ["zoom"], 3, 9.5, 6, 13],
                "text-line-height": 1.15, "text-allow-overlap": false, "text-padding": 2 },
      paint: { "text-color": P.label, "text-halo-color": P.halo, "text-halo-width": 1.5 } });
  }

  if (state.prov) {
    const pop = new maplibregl.Popup({ closeButton: true, maxWidth: "330px" });
    map.on("click", "prov-fill", e => selectProvince(e.features[0], e.lngLat, pop));
    map.on("mouseenter", "prov-fill", () => map.getCanvas().style.cursor = "pointer");
    map.on("mouseleave", "prov-fill", () => map.getCanvas().style.cursor = "");
  }
}

/* ---------- metric join, scale, legend ---------- */
function join() {
  const prov = state.prov;
  if (!prov) return;
  const key = state.metric, vals = [];
  prov.features.forEach(f => {
    const row = state.areas?.[f.properties.key];
    const v = key && row ? num(row[key]) : null;
    f.properties._v = v;
    if (v != null) vals.push(v);
  });
  if (!vals.length) {
    prov.features.forEach(f => { delete f.properties._c; });
    state.lo = state.hi = null;
    return;
  }
  const lo = Math.min(...vals), hi = Math.max(...vals);
  state.lo = lo; state.hi = hi;
  prov.features.forEach(f => {
    const v = f.properties._v;
    if (v == null) { delete f.properties._c; return; }
    f.properties._c = ramp((v - lo) / (hi - lo || 1));
  });
}

/* the same perceptual-ish blue→amber→red ramp map.js uses, so the two countries read alike */
const STOPS = [[0, [26, 54, 93]], [0.25, [43, 108, 176]], [0.5, [56, 199, 147]], [0.75, [240, 168, 50]], [1, [239, 51, 64]]];
function ramp(t) {
  t = Math.max(0, Math.min(1, t));
  for (let i = 1; i < STOPS.length; i++) {
    if (t <= STOPS[i][0]) {
      const [t0, c0] = STOPS[i - 1], [t1, c1] = STOPS[i], f = (t - t0) / (t1 - t0 || 1);
      return "#" + c0.map((c, k) => Math.round(c + (c1[k] - c) * f).toString(16).padStart(2, "0")).join("");
    }
  }
  return "#ef3340";
}

function drawLegend() {
  const box = document.getElementById("cnLegend"), title = document.getElementById("cnTitle");
  if (!box) return;
  const m = state.metrics.find(x => x.key === state.metric);
  if (title) title.textContent = m ? m.label : "Provinces";
  if (!m) {
    box.innerHTML = state.metrics.length
      ? `<span class="dim">Outline only. Choose a metric above to colour the units.</span>`
      : `<span class="dim">No metrics published yet — run the provinces builder.</span>`;
    return;
  }
  if (state.lo == null) { box.innerHTML = `<span class="dim">${m.label}: no values joined.</span>`; return; }
  const covered = state.prov.features.filter(f => f.properties._v != null).length;
  box.innerHTML = `<div style="color:var(--text);margin-bottom:4px">${m.label}${m.unit ? ` <span class="dim">(${m.unit})</span>` : ""}</div>` +
    [0, 0.25, 0.5, 0.75, 1].map(t =>
      `<div class="row"><span class="sw" style="background:${ramp(t)}"></span>${fmtv(state.lo + (state.hi - state.lo) * t)}</div>`).join("") +
    `<div class="row dim" style="margin-top:4px"><span class="sw" style="background:${palette().land}"></span>no value · ${state.prov.features.length - covered} of ${state.prov.features.length} units</div>`;
}

/* ---------- selection ---------- */
function selectProvince(f, lngLat, pop) {
  const p = f.properties, row = state.areas?.[p.key] || null;
  const rows = state.metrics.filter(m => row && num(row[m.key]) != null)
    .map(m => `<div><span>${m.label}</span><span>${fmtv(num(row[m.key]))}${m.unit ? " " + m.unit : ""}</span></div>`).join("");
  const note = rows ? "" : `<div><span class="dim">${+p.adcode >= 700000
    ? "outside the NBS statistical universe" : "no indicators joined yet"}</span><span></span></div>`;
  const html = `<div class="pop"><b>${p.name_en} · ${p.name_zh}</b>` +
    `<div><span>Type</span><span>${p.type || "—"}</span></div>` +
    `<div><span>adcode</span><span>${p.adcode}</span></div>` + rows + note + `</div>`;
  pop.setLngLat(lngLat).setHTML(html).addTo(state.map);
  const box = document.getElementById("cnSel");
  if (box) box.innerHTML = html;
}
