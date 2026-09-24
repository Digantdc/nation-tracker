/* map.js — 2D/3D Singapore map: planning areas, subzones, rail, roads, electoral divisions,
   3D built form. Basemap = OneMap (SLA official) raster tiles; all overlays are official GeoJSON.

   Data loading and the control panel are deliberately independent of the GL map: MapLibre only
   finishes loading its style once it has composited a frame, which never happens while the
   browser pane is hidden, so layer attachment is deferred rather than awaited. */
const GEO = "geo/";
const ONEMAP_ATTR = '<a href="https://www.onemap.gov.sg/" target="_blank">OneMap</a> © SLA';

/* OneMap publishes the same basemap in a night and a grey style, so the map follows the page theme
   instead of dropping a black rectangle into a light layout. */
const isLight = () => getComputedStyle(document.documentElement).getPropertyValue("--is-light").trim() === "1";
function palette() {
  const L = isLight();
  return { basemap: L ? "Grey" : "Night_HD", raster: L ? 1 : 0.9,
           ground: L ? "#e9edf2" : "#0d1116", halo: L ? "#ffffff" : "#0a0c10",
           label: L ? "#2b3440" : "#c8d3e0", stationLabel: L ? "#333c48" : "#dbe4ee",
           paLine: L ? "#98a3b1" : "#5c6b7e", noData: L ? "#dfe4ea" : "#1c2530",
           noData3d: L ? "#d3d9e0" : "#243040", station: L ? "#20262e" : "#e7eef7" };
}

const LAYERS = [
  { id: "landuse",    file: "landuse.geojson",              label: "Land use",      kind: "categorical", lazy: true },
  { id: "subzones",   file: "subzones.geojson",             label: "Subzones",      kind: "outline", color: "#3d4a5c" },
  { id: "electoral",  file: "electoral_boundaries.geojson", label: "GRC / SMC",     kind: "electoral", color: "#a78bfa", width: 1.8 },
  { id: "roadres",    file: "road_reserve.geojson",         label: "Road network",  kind: "reserve", color: "#8a97a8", lazy: true },
  { id: "roads",      file: "roads.geojson",                label: "Expressway names", kind: "roadlabel", color: "#f0a832" },
  { id: "mrt",        file: "mrt_lines.geojson",            label: "Rail network",  kind: "line",    color: "#39a0ed", width: 2.6, on: true },
  { id: "mrtfuture",  file: "mrt_future.geojson",           label: "Rail u/c",      kind: "future",  color: "#38c793", on: true },
  { id: "stations",   file: "mrt_stations.geojson",         label: "Stations",      kind: "points",  color: null, on: true },
  { id: "hdb3d",      file: "hdb_blocks.geojson",           label: "HDB blocks 3D", kind: "extrude", lazy: true },
  { id: "buildings",  file: "buildings_all.geojson",        label: "Other buildings", kind: "fill",  color: "#6b7a8f", lazy: true },
];

/* Master Plan land-use classes, coloured the way a planner would read them. */
const LU = { "RESIDENTIAL": "#f0a832", "COMMERCIAL": "#ef3340", "COMMERCIAL & RESIDENTIAL": "#f0716f",
  "RESIDENTIAL WITH COMMERCIAL AT 1ST STOREY": "#fbbf24", "BUSINESS 1": "#a78bfa", "BUSINESS 2": "#8b5cf6",
  "BUSINESS PARK": "#c4b5fd", "BUSINESS 1 - WHITE": "#a78bfa", "BUSINESS 2 - WHITE": "#8b5cf6",
  "WHITE": "#e2e8f0", "PORT / AIRPORT": "#22d3ee", "TRANSPORT FACILITIES": "#0ea5e9",
  "ROAD": "#475569", "RAPID TRANSIT": "#38bdf8", "UTILITY": "#64748b",
  "OPEN SPACE": "#22c55e", "PARK": "#16a34a", "BEACH AREA": "#fde68a", "WATERBODY": "#1d4ed8",
  "RESERVE SITE": "#334155", "SPECIAL USE": "#f472b6", "AGRICULTURE": "#84cc16",
  "CEMETERY": "#57534e", "EDUCATIONAL INSTITUTION": "#2dd4bf", "HEALTH & MEDICAL CARE": "#fb7185",
  "PLACE OF WORSHIP": "#e879f9", "CIVIC & COMMUNITY INSTITUTION": "#f97316",
  "SPORTS & RECREATION": "#4ade80", "RESIDENTIAL / INSTITUTION": "#fcd34d" };
const luColor = c => LU[String(c || "").toUpperCase()] || "#3f4a58";

/* Polygon layers we want to read as points (stations are published as footprints). */
function toPoints(fc) {
  return { type: "FeatureCollection", features: fc.features.map(f => {
    const g = f.geometry; let xs = 0, ys = 0, n = 0;
    const rings = g.type === "Polygon" ? g.coordinates : g.type === "MultiPolygon" ? g.coordinates.flat()
                : g.type === "LineString" ? [g.coordinates] : [];
    for (const r of rings) for (const [x, y] of r) { xs += x; ys += y; n++; }
    const p = { ...f.properties };
    if (Array.isArray(p.lines) && p.lines.length) {
      p.colour = p.lines[0].colour; p.line_codes = p.lines.map(l => l.code).join(" · ");
    }
    return { type: "Feature", properties: p,
             geometry: { type: "Point", coordinates: n ? [xs / n, ys / n] : (g.coordinates || [0, 0]) } };
  }).filter(f => f.geometry.coordinates[0]) };
}

const state = { map: null, metric: null, extrude: true, on: new Set(["mrt", "mrtfuture", "stations"]),
                regions: null, metrics: [], attached: false, lo: null, hi: null,
                // electoral overlay: results per constituency (web/data/_electoral.json), chosen year and metric
                elect: null, eAll: null, eyear: null, emetric: null, elo: null, ehi: null };
const enorm = s => String(s || "").toUpperCase().replace(/[^A-Z0-9]/g, "");
const PARTY_FALLBACK = "#94a3b8";

async function j(path) {
  try { const r = await fetch(GEO + path); if (!r.ok) return null; return await r.json(); }
  catch { return null; }
}

/* Every visit to the map tab used to build a new GL map without freeing the old one. Browsers cap
   live WebGL contexts (~16); past the cap the new map silently never loads its style and the pane
   goes blank. Always tear the previous one down first. */
export function destroyMap() {
  if (state._ro) { try { state._ro.disconnect(); } catch {} state._ro = null; }
  if (state.map) {
    try { state.map.remove(); } catch { /* already gone */ }
  }
  state.map = null;
  state.attached = false;
  state.overlays = {};
}

export async function initMap(host) {
  destroyMap();
  host.innerHTML = `
    <div class="ctl">
      <select id="mMetric"><option value="">Colour: none</option></select>
      <select id="mElect"><option value="">Constituencies: outline only</option></select>
      <select id="mEYear" title="General election"></select>
      <span class="chip on" id="m3d">3D extrude</span>
      ${LAYERS.map(l => `<span class="chip ${l.on ? "on" : ""}" data-layer="${l.id}">${l.label}</span>`).join("")}
      <span style="flex:1"></span>
      <span class="badge" id="mStat">loading…</span>
    </div>
    <div class="maprow">
      <div id="map"></div>
      <div>
        <div class="card"><h3 id="mTitle">Planning areas</h3>
          <div class="note" id="mNote">Pick a metric to colour and extrude the 55 planning areas, then click any
            area for its detail. Basemap is OneMap, the Singapore Land Authority's own.</div>
          <div class="mlegend" id="mLegend"></div></div>
        <div class="card" style="margin-top:12px"><h3 id="mETitle">Constituencies</h3>
          <div class="note" id="mENote">Pick a result or census measure to colour the electoral divisions; click one for its
            numbers. Results are the Elections Department's; census measures are residents apportioned into the boundaries.</div>
          <div class="mlegend" id="mELegend"></div></div>
        <div class="card" style="margin-top:12px"><h3>Rail lines</h3><div class="mlegend" id="mRail"><span class="dim">—</span></div></div>
        <div class="card" style="margin-top:12px"><h3>Selected</h3><div id="mSel" class="note">— nothing selected —</div></div>
        <div class="card" style="margin-top:12px"><h3>Layers loaded</h3><div id="mFiles" class="note dim">checking…</div></div>
      </div>
    </div>`;

  // ---------- 1. data, entirely independent of the GL context
  try {
    const rr = await fetch("data/regions.json");
    state.regions = rr.ok ? await rr.json() : null;
  } catch { state.regions = null; }
  if (state.regions?.metrics) state.metrics = state.regions.metrics;
  try {
    const er = await fetch("data/_electoral.json?v=" + Date.now());
    state.elect = er.ok ? await er.json() : null;
  } catch { state.elect = null; }

  const pa = await j("planning_areas.geojson");
  const overlays = {};
  const files = [];
  for (const L of LAYERS) {
    if (L.lazy) { files.push([L.label, null]); continue; }   // fetched on first toggle
    const g = await j(L.file);
    if (!g?.features?.length) continue;
    g.features = g.features.filter(f => f.geometry && f.geometry.coordinates);
    if (L.id === "electoral") {
      // the file carries two elections; drawing both doubles every boundary — keep all, show one year
      state.eAll = g.features.slice();
      const yrs = [...new Set(g.features.map(f => +f.properties.election_year).filter(Boolean))].sort((a, b) => b - a);
      state.eyear = yrs[0];
      g.features = g.features.filter(f => +f.properties.election_year === state.eyear);
      L.label = `GRC / SMC ${state.eyear}`;
      const chip = host.querySelector('[data-layer="electoral"]'); if (chip) chip.textContent = L.label;
      const ys = host.querySelector("#mEYear");
      if (ys) ys.innerHTML = yrs.map(y => `<option value="${y}">GE${y}</option>`).join("");
      joinElectoralData(g);
    }
    overlays[L.id] = g; files.push([L.label, g.features.length]);
  }
  state.overlays = overlays;
  if (pa) { joinRegionData(pa); files.unshift(["Planning areas", pa.features.length]); }
  if (overlays.mrt) {
    const seen = new Map();
    overlays.mrt.features.forEach(f => { const p = f.properties; if (p.line_code && !seen.has(p.line_code)) seen.set(p.line_code, p); });
    const box = document.getElementById("mRail");
    if (box && seen.size) box.innerHTML = [...seen.values()].sort((a, b) => a.line_code.localeCompare(b.line_code))
      .map(p => `<div class="row"><span class="sw" style="background:${p.colour}"></span>${p.line_name} <span class="dim">${p.line_code}</span></div>`).join("")
      + `<div class="row"><span class="sw" style="background:#38c793;border:1px dashed #7ef3c4"></span>Under construction / announced</div>`;
  }

  document.getElementById("mFiles").innerHTML = files.length
    ? files.map(([n, c]) => `<div>${n} <span class="dim">· ${c == null ? "loads on demand" : c.toLocaleString() + " features"}</span></div>`).join("")
      + (Object.keys(overlays).length < LAYERS.length
         ? `<div class="miss" style="margin-top:6px">${LAYERS.filter(l => !overlays[l.id]).map(l => l.label).join(", ")} not downloaded yet</div>` : "")
    : `<span class="miss">no geo files yet — run the geo stage of the pipeline</span>`;
  document.getElementById("mStat").textContent = pa ? `${pa.features.length} planning areas` : "geo pending";
  if (!pa) document.getElementById("mNote").innerHTML =
    `<span class="miss">planning_areas.geojson not downloaded yet — run the geo stage of the pipeline.</span>`;

  // ---------- 2. controls, wired before the map exists
  const sel = document.getElementById("mMetric");
  sel.innerHTML = `<option value="">Colour: none</option>` +
    state.metrics.map(m => `<option value="${m.key}">${m.label}</option>`).join("");
  sel.addEventListener("change", () => {
    state.metric = sel.value || null;
    if (pa) {
      joinRegionData(pa);
      state.map?.getSource("pa")?.setData(pa);   // no-op if the style is not up yet
    }
    applyExtrusion();                            // the 3D layer is metric-gated, so re-evaluate it
    drawLegend();
  });
  // electoral overlay controls
  const esel = document.getElementById("mElect"), eys = document.getElementById("mEYear");
  const emetrics = state.elect?.metrics || [];
  esel.innerHTML = `<option value="">Constituencies: outline only</option>` +
    emetrics.map(m => `<option value="${m.key}">${m.label}</option>`).join("");
  if (!emetrics.length) esel.disabled = true;
  const refreshElectoral = () => {
    const g = state.overlays?.electoral; if (!g) return;
    g.features = (state.eAll || []).filter(f => +f.properties.election_year === state.eyear);
    joinElectoralData(g);
    state.map?.getSource("s_electoral")?.setData(g);
    const L = LAYERS.find(l => l.id === "electoral"); L.label = `GRC / SMC ${state.eyear}`;
    const chip = host.querySelector('[data-layer="electoral"]'); if (chip) chip.textContent = L.label;
    if (state.emetric && !state.on.has("electoral")) {           // colouring implies showing
      state.on.add("electoral"); chip?.classList.add("on");
      ["", "-lbl", "-fill", "-line"].forEach(sfx => { if (state.map?.getLayer("electoral" + sfx)) state.map.setLayoutProperty("electoral" + sfx, "visibility", "visible"); });
    }
    drawELegend();
  };
  esel.addEventListener("change", () => {
    state.emetric = esel.value || null; refreshElectoral();
    // a tilted choropleth is hard to read: go flat while a constituency measure is shown and no
    // planning-area metric is extruded; restore the chip's pitch when it is cleared
    if (state.map && !state.metric) state.map.easeTo({ pitch: state.emetric ? 0 : (state.extrude ? 48 : 0), duration: 500 });
  });
  eys.addEventListener("change", () => { state.eyear = +eys.value; refreshElectoral(); });
  document.getElementById("m3d").addEventListener("click", e => {
    state.extrude = !state.extrude;
    e.target.classList.toggle("on", state.extrude);
    applyExtrusion();
    state.map?.easeTo({ pitch: state.extrude ? 48 : 0, duration: 600 });
  });
  host.querySelectorAll("[data-layer]").forEach(chip => chip.addEventListener("click", async () => {
    const id = chip.dataset.layer, on = !state.on.has(id);
    on ? state.on.add(id) : state.on.delete(id);
    chip.classList.toggle("on", on);
    const L = LAYERS.find(l => l.id === id);
    if (on && L?.lazy && !state.overlays[id]) {
      chip.textContent = L.label + " …";
      const g = await j(L.file);
      chip.textContent = L.label;
      if (!g?.features?.length) { chip.classList.remove("on"); state.on.delete(id); return; }
      state.overlays[id] = g;
      if (state.attached) {
        try { addOverlay(state.map, L, g); } catch (e) { console.warn("lazy layer failed", id, e.message); }
      }
      return;
    }
    ["", "-lbl", "-fill", "-line"].forEach(sfx => {
      if (state.map?.getLayer(id + sfx)) state.map.setLayoutProperty(id + sfx, "visibility", on ? "visible" : "none");
    });
  }));
  drawLegend();
  drawELegend();

  // ---------- 3. the map itself
  const P = palette();
  const style = {
    version: 8,
    // Font glyphs only — a rendering asset, not a data source. Without this every symbol layer
    // fails silently and no label ever draws.
    glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
    sources: { onemap: { type: "raster", tiles: [`https://www.onemap.gov.sg/maps/tiles/${P.basemap}/{z}/{x}/{y}.png`],
                         tileSize: 256, attribution: ONEMAP_ATTR, minzoom: 6, maxzoom: 18 } },
    layers: [{ id: "bg", type: "background", paint: { "background-color": P.ground } },
             { id: "onemap", type: "raster", source: "onemap", paint: { "raster-opacity": P.raster } }],
  };
  const map = new maplibregl.Map({
    container: "map", style, center: [103.83, 1.325], zoom: 10.3, pitch: 48, bearing: 0,
    maxBounds: [[103.45, 1.06], [104.25, 1.60]], attributionControl: { compact: true },
  });
  state.map = map;
  window.__sgmap = map;          // debug handle
  // The pane settles its width after the map is constructed, and MapLibre sizes its canvas once.
  // Without this the map draws into a sliver of the container.
  try {
    state._ro = new ResizeObserver(() => { try { map.resize(); } catch { /* removed */ } });
    state._ro.observe(document.getElementById("map"));
  } catch { /* no ResizeObserver */ }
  setTimeout(() => { try { map.resize(); } catch {} }, 250);
  window.__sgstate = state;
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");

  // isStyleLoaded() also waits on source tiles, which never arrive while the pane is hidden, so it
  // is useless as a gate. Just attempt the attach and retry while MapLibre says the style is not ready.
  const attach = () => {
    if (state.attached) return;
    try {
      addLayers(map, pa, overlays);
      if (pa) map.getSource("pa")?.setData(pa);
      applyExtrusion();
      // Frame the whole island whatever the pane size is; a fixed zoom crops on a narrow pane.
      map.resize();
      map.fitBounds([[103.605, 1.155], [104.095, 1.475]], { padding: 18, duration: 0 });
      map.setPitch(state.extrude ? 48 : 0);
      map.setBearing(0);
      state.attached = true;
    } catch (e) {
      if (!/style is not done loading|not done loading/i.test(e.message || "")) {
        console.warn("map layers failed:", e.message);
        state.attached = true;                  // a real error — do not spin
      }
    }
  };
  // The pane can be hidden when the map is created, in which case MapLibre never composites and
  // "load"/"styledata" fire (or don't) before the style is usable. Retry until it is.
  map.on("load", attach);
  map.on("styledata", attach);
  map.on("idle", attach);
  const poll = setInterval(() => { attach(); if (state.attached) clearInterval(poll); }, 400);
  setTimeout(() => clearInterval(poll), 120000);
  attach();
}

function addLayers(map, pa, overlays) {
  const P = palette();
  if (pa) {
    map.addSource("pa", { type: "geojson", data: pa });
    map.addLayer({ id: "pa-fill", type: "fill", source: "pa",
      paint: { "fill-color": ["case", ["has", "_c"], ["get", "_c"], P.noData], "fill-opacity": 0.55 } });
    map.addLayer({ id: "pa-3d", type: "fill-extrusion", source: "pa",
      paint: { "fill-extrusion-color": ["case", ["has", "_c"], ["get", "_c"], P.noData3d],
               "fill-extrusion-height": ["coalesce", ["get", "_h"], 0],
               "fill-extrusion-opacity": 0.85, "fill-extrusion-base": 0 },
      layout: { visibility: "none" } });
    map.addLayer({ id: "pa-line", type: "line", source: "pa",
      paint: { "line-color": P.paLine, "line-width": 0.8, "line-opacity": 0.9 } });
    map.addLayer({ id: "pa-lbl", type: "symbol", source: "pa", minzoom: 11.4,
      layout: { "text-field": ["get", "name"], "text-font": ["Noto Sans Regular"], "text-size": 10,
                "text-transform": "uppercase", "text-letter-spacing": 0.06 },
      paint: { "text-color": P.label, "text-halo-color": P.halo, "text-halo-width": 1.4 } });

    const pop = new maplibregl.Popup({ closeButton: true, maxWidth: "320px" });
    ["pa-fill", "pa-3d"].forEach(id => {
      map.on("click", id, e => {
        if (state.emetric && state.on.has("electoral") && map.getLayer("electoral-fill") &&
            map.queryRenderedFeatures(e.point, { layers: ["electoral-fill"] }).length) return;
        selectArea(e.features[0], e.lngLat, pop);
      });
      map.on("mouseenter", id, () => map.getCanvas().style.cursor = "pointer");
      map.on("mouseleave", id, () => map.getCanvas().style.cursor = "");
    });
  }

  for (const L of LAYERS) {
    const g = overlays[L.id];
    if (!g) continue;
    try { addOverlay(map, L, g); } catch (e) { console.warn("layer failed", L.id, e.message); }
  }
  applyExtrusion();
}

function addOverlay(map, L, g) {
  const P = palette();
  const vis = state.on.has(L.id) ? "visible" : "none";
  const src = "s_" + L.id;
  if (!map.getSource(src)) map.addSource(src, { type: "geojson", data: L.kind === "points" ? toPoints(g) : g });
  if (map.getLayer(L.id)) return;
  {
    {
      if (L.kind === "reserve") {
        // URA road-reserve footprints: the real road network as land, not a reconstruction
        map.addLayer({ id: L.id, type: "fill", source: src, layout: { visibility: vis },
          paint: { "fill-color": L.color, "fill-opacity": ["interpolate", ["linear"], ["zoom"], 10, 0.45, 14, 0.7] } },
          map.getLayer("pa-line") ? "pa-line" : undefined);
      } else if (L.kind === "roadlabel") {
        // the km-marker polylines are only good enough to place a name on, so that is all they do
        map.addLayer({ id: L.id, type: "line", source: src, layout: { visibility: vis },
          paint: { "line-color": L.color, "line-width": 0.6, "line-opacity": 0.35, "line-dasharray": [1, 3] } });
        map.addLayer({ id: L.id + "-lbl", type: "symbol", source: src, minzoom: 10.5,
          layout: { visibility: vis, "symbol-placement": "line-center", "text-field": ["get", "code"],
                    "text-font": ["Noto Sans Regular"], "text-size": 10.5, "text-letter-spacing": 0.08 },
          paint: { "text-color": "#f8c66a", "text-halo-color": "#0a0c10", "text-halo-width": 1.5 } });
      } else if (L.kind === "electoral") {
        // constituencies: a fill coloured by the chosen result / census measure, an outline, a label
        map.addLayer({ id: L.id + "-fill", type: "fill", source: src, layout: { visibility: vis },
          paint: { "fill-color": ["case", ["has", "_c"], ["get", "_c"], "rgba(0,0,0,0)"],
                   "fill-opacity": ["case", ["has", "_c"], 0.58, 0] } }, map.getLayer("pa-line") ? "pa-line" : undefined);
        map.addLayer({ id: L.id, type: "line", source: src, layout: { visibility: vis },
          paint: { "line-color": L.color, "line-width": L.width || 0.7, "line-opacity": 0.85 } });
        map.addLayer({ id: L.id + "-lbl", type: "symbol", source: src, minzoom: 11,
          layout: { visibility: vis, "text-field": ["get", "name"], "text-font": ["Noto Sans Regular"], "text-size": 9.5,
                    "text-letter-spacing": 0.04, "text-offset": [0, 1.2] },
          paint: { "text-color": isLight() ? "#5b3fb5" : "#d6c8ff", "text-halo-color": P.halo, "text-halo-width": 1.3 } });
        const epop = new maplibregl.Popup({ closeButton: true, maxWidth: "340px" });
        map.on("click", L.id + "-fill", e => selectDivision(e.features[0], e.lngLat, epop));
        map.on("mouseenter", L.id + "-fill", () => { if (state.emetric) map.getCanvas().style.cursor = "pointer"; });
        map.on("mouseleave", L.id + "-fill", () => map.getCanvas().style.cursor = "");
      } else if (L.kind === "outline") {
        map.addLayer({ id: L.id, type: "line", source: src, layout: { visibility: vis },
          paint: { "line-color": L.color, "line-width": L.width || 0.7, "line-opacity": 0.85 } });
      } else if (L.kind === "line") {
        map.addLayer({ id: L.id, type: "line", source: src,
          layout: { visibility: vis, "line-cap": "round", "line-join": "round" },
          paint: { "line-color": ["coalesce", ["get", "colour"], ["get", "color"], L.color],
                   "line-width": L.width || 2, "line-opacity": 0.95 } });
      } else if (L.kind === "future") {
        map.addLayer({ id: L.id + "-line", type: "line", source: src, layout: { visibility: vis, "line-cap": "round" },
          filter: ["==", ["geometry-type"], "LineString"],
          paint: { "line-color": L.color, "line-width": 2, "line-opacity": 0.9, "line-dasharray": [2, 2] } });
        map.addLayer({ id: L.id, type: "fill", source: src, layout: { visibility: vis },
          filter: ["==", ["geometry-type"], "Polygon"],
          paint: { "fill-color": L.color, "fill-opacity": 0.6, "fill-outline-color": "#7ef3c4" } });
        map.addLayer({ id: L.id + "-lbl", type: "symbol", source: src, minzoom: 12.4,
          layout: { visibility: vis, "text-field": ["concat", ["coalesce", ["get", "station"], ""], " ",
                                                    ["coalesce", ["get", "target_year"], ""]],
                    "text-font": ["Noto Sans Regular"], "text-size": 9.5, "text-offset": [0, 0.8], "text-anchor": "top" },
          paint: { "text-color": isLight() ? "#0d7a53" : "#8ef0c6", "text-halo-color": P.halo, "text-halo-width": 1.3 } });
      } else if (L.kind === "points") {
        map.addLayer({ id: L.id, type: "circle", source: src, layout: { visibility: vis },
          paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 2.2, 15, 5.5],
                   "circle-color": ["coalesce", ["get", "colour"], L.color || P.station],
                   "circle-stroke-color": P.halo, "circle-stroke-width": 1, "circle-opacity": 0.95 } });
        map.addLayer({ id: L.id + "-lbl", type: "symbol", source: src, minzoom: 13,
          layout: { visibility: vis, "text-field": ["coalesce", ["get", "name"], ["get", "station"]],
                    "text-font": ["Noto Sans Regular"], "text-size": 9.5, "text-offset": [0, 0.9], "text-anchor": "top" },
          paint: { "text-color": P.stationLabel, "text-halo-color": P.halo, "text-halo-width": 1.3 } });
      } else if (L.kind === "categorical") {
        map.addLayer({ id: L.id, type: "fill", source: src, layout: { visibility: vis },
          paint: { "fill-color": ["get", "_c"], "fill-opacity": 0.5 } }, "pa-line");
        g.features.forEach(f => { f.properties._c = luColor(f.properties.land_use); });
        map.getSource(src).setData(g);
      } else if (L.kind === "fill") {
        map.addLayer({ id: L.id, type: "fill-extrusion", source: src, layout: { visibility: vis },
          paint: { "fill-extrusion-color": L.color, "fill-extrusion-height": 18,
                   "fill-extrusion-opacity": 0.8 } });
      } else if (L.kind === "extrude") {
        // real building footprints, extruded by published storey count (~3 m per storey)
        map.addLayer({ id: L.id, type: "fill-extrusion", source: src, layout: { visibility: vis },
          paint: { "fill-extrusion-height": ["*", ["coalesce", ["get", "storeys"], 6], 3.1],
                   "fill-extrusion-base": 0, "fill-extrusion-opacity": 0.92,
                   "fill-extrusion-color": ["interpolate", ["linear"], ["coalesce", ["get", "storeys"], 6],
                                            3, "#2b6cb0", 12, "#38c793", 20, "#f0a832", 40, "#ef3340"] } });
        const pop = new maplibregl.Popup({ closeButton: true });
        map.on("click", L.id, e => {
          const p = e.features[0].properties;
          pop.setLngLat(e.lngLat).setHTML(`<div class="pop"><b>Blk ${p.blk} ${p.street || ""}</b>
            <div><span>Town</span><span>${p.town || "—"}</span></div>
            <div><span>Storeys</span><span>${p.storeys ?? "—"}</span></div>
            <div><span>Units</span><span>${p.units ?? "—"}</span></div>
            <div><span>Completed</span><span>${p.year ?? "—"}</span></div></div>`).addTo(map);
        });
      }
    }
  }
}

function applyExtrusion() {
  const m = state.map;
  if (!m?.getLayer("pa-3d")) return;
  const on = state.extrude && !!state.metric;
  m.setLayoutProperty("pa-3d", "visibility", on ? "visible" : "none");
  m.setPaintProperty("pa-fill", "fill-opacity", on ? 0.15 : 0.55);
}

function areaKey(f) {
  const p = f.properties || {};
  return String(p.name || p.PLN_AREA_N || p.pln_area_n || p.Name || p.SUBZONE_N || "").toUpperCase().trim();
}

function joinRegionData(pa) {
  const R = state.regions;
  if (R?.metrics) state.metrics = R.metrics;
  const key = state.metric;
  const vals = [];
  pa.features.forEach(f => {
    const k = areaKey(f);
    f.properties.name = f.properties.name || k;
    const row = R?.areas?.[k];
    f.properties._v = key && row ? row[key] : null;
    if (f.properties._v != null && !isNaN(f.properties._v)) vals.push(f.properties._v);
  });
  if (!vals.length) { pa.features.forEach(f => { delete f.properties._c; f.properties._h = 0; }); state.hi = state.lo = null; return; }
  const lo = Math.min(...vals), hi = Math.max(...vals);
  state.lo = lo; state.hi = hi;
  pa.features.forEach(f => {
    const v = f.properties._v;
    if (v == null || isNaN(v)) { delete f.properties._c; f.properties._h = 0; return; }
    const t = (v - lo) / (hi - lo || 1);
    f.properties._c = ramp(t);
    f.properties._h = 120 + t * 1750;
  });
  applyExtrusion();
}

/* perceptual-ish blue→amber→red ramp that reads on a dark basemap */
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
  const box = document.getElementById("mLegend");
  if (!box) return;
  if (!state.metric || state.lo == null) {
    box.innerHTML = `<span class="dim">Pick a metric to colour and extrude the 55 planning areas.</span>`; return;
  }
  const m = state.metrics.find(x => x.key === state.metric) || {};
  const steps = [0, 0.25, 0.5, 0.75, 1];
  box.innerHTML = `<div style="color:var(--text);margin-bottom:4px">${m.label || state.metric}${m.unit ? ` <span class="dim">(${m.unit})</span>` : ""}</div>` +
    steps.map(t => `<div class="row"><span class="sw" style="background:${ramp(t)}"></span>${
      (state.lo + (state.hi - state.lo) * t).toLocaleString(undefined, { maximumFractionDigits: 1 })}</div>`).join("");
}

/* ---------- electoral overlay: results and census mix per constituency ---------- */
function electRow(f) {
  const y = String(state.eyear || state.elect?.latest || "");
  return state.elect?.years?.[y]?.divisions?.[enorm(f.properties.name)] || null;
}
function partyColour(p) {
  const c = state.elect?.party_colours || {};
  return p ? (c[p] || PARTY_FALLBACK) : PARTY_FALLBACK;
}
function joinElectoralData(g) {
  const key = state.emetric, m = (state.elect?.metrics || []).find(x => x.key === key);
  const vals = [];
  g.features.forEach(f => {
    const row = electRow(f);
    delete f.properties._c; f.properties._v = null;
    if (!key || !row) return;
    if (m?.kind === "party") { if (row.won_by) f.properties._c = partyColour(row.won_by); return; }
    const v = row[key];
    if (v == null || isNaN(v)) return;
    f.properties._v = +v; vals.push(+v);
  });
  state.elo = state.ehi = null;
  if (!key || m?.kind === "party" || !vals.length) return;
  const lo = Math.min(...vals), hi = Math.max(...vals);
  state.elo = lo; state.ehi = hi;
  g.features.forEach(f => { if (f.properties._v != null) f.properties._c = ramp((f.properties._v - lo) / (hi - lo || 1)); });
}
function drawELegend() {
  const box = document.getElementById("mELegend"), title = document.getElementById("mETitle");
  if (!box) return;
  const y = state.eyear ? ` ${state.eyear}` : "";
  if (title) title.textContent = `Constituencies${y}`;
  if (!state.elect) { box.innerHTML = `<span class="dim">no results file — run the politics builder</span>`; return; }
  const m = (state.elect.metrics || []).find(x => x.key === state.emetric);
  if (!m) { box.innerHTML = `<span class="dim">Outline only. Choose a measure above to colour the divisions.</span>`; return; }
  const yr = String(state.eyear);
  const divs = Object.values(state.elect.years?.[yr]?.divisions || {});
  if (m.kind === "party") {
    const counts = {};
    divs.forEach(d => { const k = d.won_by || "uncontested"; counts[k] = (counts[k] || 0) + 1; });
    box.innerHTML = `<div style="color:var(--text);margin-bottom:4px">${m.label}, GE${yr}</div>` +
      Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([p, n]) =>
        `<div class="row"><span class="sw" style="background:${p === "uncontested" ? PARTY_FALLBACK : partyColour(p)}"></span>${p} <span class="dim">· ${n} ${n === 1 ? "constituency" : "constituencies"}</span></div>`).join("");
    return;
  }
  if (state.elo == null) { box.innerHTML = `<span class="dim">${m.label}: no values for GE${yr}.</span>`; return; }
  const steps = [0, 0.25, 0.5, 0.75, 1];
  box.innerHTML = `<div style="color:var(--text);margin-bottom:4px">${m.label}, GE${yr}${m.unit ? ` <span class="dim">(${m.unit})</span>` : ""}</div>` +
    steps.map(t => `<div class="row"><span class="sw" style="background:${ramp(t)}"></span>${
      (state.elo + (state.ehi - state.elo) * t).toLocaleString(undefined, { maximumFractionDigits: 1 })}</div>`).join("");
}
function selectDivision(f, lngLat, pop) {
  const row = electRow(f), p = f.properties;
  const fmtv = (v, u) => v == null ? "—" : (typeof v === "number" ? v.toLocaleString(undefined, { maximumFractionDigits: 1 }) : v) + (u ? " " + u : "");
  const res = row ? [["Won by", row.won_by || "uncontested"], ["PAP vote share", fmtv(row.pap_pct, "%")],
    ["Winning margin", fmtv(row.margin, "pp")], ["Turnout", fmtv(row.turnout, "%")], ["Registered electors", fmtv(row.electors)],
    ["Residents (Census, est.)", row.residents == null ? "—" : Math.round(row.residents).toLocaleString()], ["Chinese / Malay / Indian", row.Chinese == null ? "—" :
      `${row.Chinese.toFixed(1)} / ${row.Malays.toFixed(1)} / ${row.Indians.toFixed(1)} %`],
    ["In HDB flats", fmtv(row.hdb, "%")], ["Aged 65+ / under 20", row.age65 == null ? "—" : `${row.age65.toFixed(1)} / ${row.under20.toFixed(1)} %`]]
    : [["Result", "no row in the ELD file (uncontested)"]];
  const html = `<div class="pop"><b>${p.full_name || p.name} · GE${state.eyear}</b>` +
    res.map(([k, v]) => `<div><span>${k}</span><span>${v}</span></div>`).join("") + `</div>`;
  pop.setLngLat(lngLat).setHTML(html).addTo(state.map);
  const sel = document.getElementById("mSel");
  if (sel) sel.innerHTML = html;
}

function selectArea(f, lngLat, pop) {
  const k = areaKey(f), row = state.regions?.areas?.[k] || {};
  const rows = state.metrics.filter(m => row[m.key] != null)
    .map(m => `<div><span>${m.label}</span><span>${Number(row[m.key]).toLocaleString(undefined, { maximumFractionDigits: 1 })}${m.unit ? " " + m.unit : ""}</span></div>`).join("");
  const html = `<div class="pop"><b>${k}</b>${rows || '<div><span class="dim">no indicators joined yet</span></div>'}</div>`;
  pop.setLngLat(lngLat).setHTML(html).addTo(state.map);
  const sel = document.getElementById("mSel");
  if (sel) sel.innerHTML = html;
}
