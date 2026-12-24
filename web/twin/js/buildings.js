/* Singapore twin — buildings module (lane V1). Streams bld/{tx}_{ty}.json (CONTRACT §3.1) for the tiles in view, one
   Cesium Primitive per tile, per-instance colour by class, hover highlight, cards with HDB facts and encyclopaedia history.
   External sources (terms read 2026-12-23, see docs/twin/SOURCES_TWIN.md — recorded by this lane's report):
   · Wikipedia REST API (en.wikipedia.org/api/rest_v1): "Limit your clients to no more than 200 requests/s … content accessed via this
     API is licensed under the CC-BY-SA 3.0 and GFDL licenses" → one interactive request per card: OK, attributed in the strip.
   · MediaWiki action API (geosearch, wbgetentities), origin=* CORS, "Set an informative User-Agent string" → Api-User-Agent header set.
   · Wikidata: "All that data is licensed CC0" (wikidata.org/wiki/Wikidata:Data_access) → OK. */
import cfg, { DEV } from "./config.js?v=1";
import { esc, fmtNum, title, ringCentroid, distM, offsetM, bearing, deg, pointInRing } from "./util.js?v=1";

const C = window.Cesium;
const WP_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/";
const WP_API = "https://en.wikipedia.org/w/api.php";
const WD_API = "https://www.wikidata.org/w/api.php";
const UA = "sg-nation-tracker-twin/0.1 (https://markets.digantdc.com/nation/)";

let T, scene, prims, index = null, names = null, namesPromise = null, indexTimer = null;
const tiles = new Map();      // key → { primitive, feats: Map(i → feature), n, drawn }
const loading = new Map();    // key → AbortController
let queue = [], inflight = 0, visible = true, lastCam = null, pendingSelect = null;
let hover = null, selected = null;   // { attr, prev }
const histCache = new Map(), colorCache = new Map();

const colorOf = b => {
  const hex = cfg.classColors[b.c] || cfg.classColors.other;
  // tiny deterministic shade variation so a block of equal buildings does not read as one slab
  let hsh = 0; for (const ch of String(b.i)) hsh = (hsh * 31 + ch.charCodeAt(0)) >>> 0;
  const k = `${hex}:${hsh % 5}`; if (colorCache.has(k)) return colorCache.get(k);
  const c = C.Color.fromCssColorString(hex); const f = 0.92 + (hsh % 5) * 0.04;
  const out = new C.Color(Math.min(1, c.red * f), Math.min(1, c.green * f), Math.min(1, c.blue * f), 1); colorCache.set(k, out); return out;
};
const HI = C.Color.fromCssColorString("#ffd166"), SEL = C.Color.fromCssColorString("#ef3340");
const label = b => cfg.classLabels[b.c] || title(b.c || "building");

/* ---------- tiles ---------- */
function buildTile(key, doc) {
  const o = doc.o, [tx, ty] = key.split("_").map(Number), rect = T.geo.tileRect(tx, ty);
  const instances = [], feats = new Map();
  for (const b of doc.b || []) {
    if (!b.p?.length || b.p[0].length < 6) continue;
    const outer = T.geo.decode(o, b.p[0]); const ring = [];
    for (let i = 0; i < outer.length; i += 2) ring.push([outer[i], outer[i + 1]]);
    if (ring[0][0] !== ring[ring.length - 1][0] || ring[0][1] !== ring[ring.length - 1][1]) ring.push(ring[0]);
    const [cx, cy] = ringCentroid(ring);
    if (!(cx >= rect[0] && cx < rect[2] && cy >= rect[1] && cy < rect[3])) continue;   // drawn by the tile that holds the centroid
    const h = Math.max(2, +b.h || 10), z = +b.z || 0, mh = Math.max(0, +b.mh || 0);
    let hierarchy;
    try {
      const holes = b.p.slice(1).filter(r => r.length >= 6).map(r => new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(T.geo.decode(o, r))));
      hierarchy = new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(outer), holes);
    } catch { continue; }
    const id = { module: "buildings", key: b.i, tile: key, tip: b.n || b.a || label(b) };
    instances.push(new C.GeometryInstance({
      geometry: new C.PolygonGeometry({ polygonHierarchy: hierarchy, height: z + mh, extrudedHeight: z + h, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
      attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(colorOf(b)) }, id }));
    feats.set(b.i, Object.assign(b, { _c: [cx, cy], _id: id }));   // ring + radius are recomputed on demand (keeps ~160k features light)
  }
  let primitive = null;
  if (instances.length) {
    primitive = new C.Primitive({ geometryInstances: instances, appearance: new C.PerInstanceColorAppearance({ translucent: false, closed: true }),
      asynchronous: true, allowPicking: true, releaseGeometryInstances: true, show: visible });
    prims.add(primitive);
  }
  tiles.set(key, { primitive, feats, n: (doc.b || []).length, drawn: instances.length, src: doc.src, o });
  if (pendingSelect && pendingSelect.tile === key) { const b = feats.get(pendingSelect.id); pendingSelect = null; if (b) openCard(b); }
  updateStatus();
}
function unload(key) {
  const t = tiles.get(key); if (!t) return;
  if (t.primitive) { if (hover && t.feats.has(hover.key)) hover = null; if (selected && t.feats.has(selected.key)) selected = null; prims.remove(t.primitive); }
  tiles.delete(key);
}
const failed = new Map();   // key → attempts (the local dev server resets connections under load; retry with backoff)
async function fetchTile(k, ctl) {
  for (let attempt = 0; ; attempt++) {
    try { const r = await fetch(T.data.url(`${cfg.paths.bld}/${k}.json`), { signal: ctl.signal }); if (r.status === 404) return null; if (!r.ok) throw new Error(`HTTP ${r.status}`); return await r.json(); }
    catch (e) { if (e.name === "AbortError" || attempt >= 3) throw e; await new Promise(res => setTimeout(res, 250 * (attempt + 1) + Math.random() * 200)); }
  }
}
function pump() {
  while (inflight < cfg.maxConcurrentFetch && queue.length) {
    const k = queue.shift(); if (tiles.has(k) || loading.has(k)) continue;
    const ctl = new AbortController(); loading.set(k, ctl); inflight++;
    fetchTile(k, ctl)
      .then(doc => { if (doc && loading.get(k) === ctl && visible) buildTile(k, doc); failed.delete(k); })
      .catch(e => { if (e.name !== "AbortError") { failed.set(k, (failed.get(k) || 0) + 1); console.warn("[buildings] tile", k, e.message); } })
      .finally(() => { if (loading.get(k) === ctl) loading.delete(k); inflight--; updateStatus(); pump(); });
  }
}
function updateStatus() {
  let drawn = 0; for (const t of tiles.values()) drawn += t.drawn;
  T.status.set("bld", `bld ${drawn.toLocaleString("en-SG")} · ${tiles.size} tiles${loading.size ? ` +${loading.size}…` : ""}`);
}
async function loadIndex() {
  try { index = await T.data.json(`${cfg.paths.bld}/index.json`, { fresh: true }); if (indexTimer) { clearInterval(indexTimer); indexTimer = null; } console.info(`[buildings] index: ${Object.keys(index.tiles || {}).length} tiles`); if (lastCam) mod.onCamera(lastCam); }
  catch (e) { index = null; T.status.set("bld", "bld: no tiles yet", "stale"); if (!indexTimer) indexTimer = setInterval(loadIndex, 60000); }
}

/* ---------- names / search ---------- */
function loadNames() {
  if (names) return Promise.resolve(names);
  if (!namesPromise) namesPromise = T.data.json(`${cfg.paths.bld}/names.json`).then(n => (names = Array.isArray(n) ? n : [])).catch(e => { console.info("[buildings] names.json not available:", e.message); names = []; return names; });
  return namesPromise;
}

/* ---------- highlight ---------- */
function paint(entry, color) { try { entry.attr.color = C.ColorGeometryInstanceAttribute.toValue(color, entry.attr.color); } catch {} }
function restore(entry) { if (entry) try { entry.attr.color = entry.prev; } catch {} }
function attrFor(id) { const t = tiles.get(id.tile); if (!t?.primitive?.ready) return null; try { return t.primitive.getGeometryInstanceAttributes(id); } catch { return null; } }
function setHover(picked) {
  const id = picked?.id; const key = id?.module === "buildings" ? id.key : null;
  if (hover && hover.key === key) return;
  if (hover) { if (!selected || selected.key !== hover.key) restore(hover); hover = null; }
  if (!key || (selected && selected.key === key)) return;
  const attr = attrFor(id); if (!attr) return;
  hover = { key, attr, prev: attr.color.slice() }; paint(hover, HI);
}
function setSelected(b) {
  if (selected) { restore(selected); selected = null; }
  if (!b) return; const attr = attrFor(b._id); if (!attr) return;
  const prev = hover && hover.key === b.i ? hover.prev : attr.color.slice();
  selected = { key: b.i, attr, prev }; paint(selected, SEL);
}

/* Footprint radius (m) around the centroid, computed from the stored integer ring. */
function radiusOf(b) {
  if (b._r != null) return b._r;
  const t = tiles.get(b._id?.tile); if (!t?.o || !b.p?.[0]) return (b._r = 12);
  const f = T.geo.decode(t.o, b.p[0]); let r = 0;
  for (let i = 0; i < f.length; i += 2) r = Math.max(r, distM(b._c[0], b._c[1], f[i], f[i + 1]));
  return (b._r = r);
}

/* Which loaded footprint covers lon/lat (null if open ground). Cheap: centroid-distance prefilter, then point-in-ring. */
function featureAt(lon, lat) {
  const [tx, ty] = T.geo.tileOf(lon, lat);
  for (const dx of [0, -1, 1]) for (const dy of [0, -1, 1]) {
    const t = tiles.get(`${tx + dx}_${ty + dy}`); if (!t) continue;
    for (const b of t.feats.values()) {
      if (Math.abs(b._c[0] - lon) > 0.004 || Math.abs(b._c[1] - lat) > 0.004) continue;
      if (distM(lon, lat, b._c[0], b._c[1]) > radiusOf(b)) continue;
      const f = T.geo.decode(t.o, b.p[0]); const ring = []; for (let i = 0; i < f.length; i += 2) ring.push([f[i], f[i + 1]]);
      if (pointInRing(lon, lat, ring)) return b;
    }
  }
  return null;
}
/* Nearest point not covered by a building, so walk mode never starts inside a wall. */
function nearestOpen(lon, lat) {
  if (!featureAt(lon, lat)) return [lon, lat];
  for (let d = 6; d <= 120; d += 6) for (let a = 0; a < 360; a += 45) { const [x, y] = offsetM(lon, lat, a, d); if (!featureAt(x, y)) return [x, y]; }
  return [lon, lat];
}

/* ---------- card ---------- */
function openCard(b) { const card = cardFor(b); T.ui.card(card); setSelected(b); return card; }
function cardFor(b) {
  const badges = [];
  if (DEV) badges.push({ text: "dev data", kind: "dev", title: "temporary tiles built from official footprints" });
  if (/^[wr]\d/.test(b.i)) badges.push({ text: "OSM", kind: "osm", title: "OpenStreetMap (ODbL)" });
  if (b.hdb || b.i.startsWith("hdb")) badges.push({ text: "official", kind: "official", title: "HDB via data.gov.sg" });
  if (b.he) badges.push({ text: "est. height", kind: "approx" });
  const floors = b.l ?? b.hdb?.storeys ?? null, year = b.y ?? b.hdb?.year ?? null;
  const rows = [
    ["Height", b.h != null ? `${fmtNum(b.h, 1)} m${b.he ? " (est.)" : ""}` : null],
    ["Floors", floors], ["Built", year],
    ["Type", b.t && b.t !== "yes" ? title(String(b.t).replace(/_/g, " ")) : null],
    ["Land use", b.lu ? title(b.lu) : null],
    ["Operator", b.op || null],
    ["Ground level", b.z ? `${fmtNum(b.z, 1)} m` : null],
    ["ID", b.i],
  ];
  const sub = [b.a, [b.pa ? title(b.pa) : null, b.sz ? title(b.sz.replace(/ SUBZONE$/i, "")) : null].filter(Boolean).join(" › ")].filter(Boolean).join(" · ");
  const card = { key: `bld:${b.i}`, title: b.n || `${label(b)}`, subtitle: sub, badges, rows, sections: [],
    actions: [
      { label: "Stand here", title: "Walk mode at the building's front, looking at it", run: () => standHere(b) },
      { label: "Look from the roof", title: "Free camera 2 m above the roof", run: () => roof(b) },
      { label: "Fly around", run: () => { T.camera.mode("orbit"); T.camera.lookAtTarget(b._c[0], b._c[1], (+b.z || 0) + (+b.h || 10) / 2, { distance: Math.max(140, (+b.h || 10) * 2.6 + radiusOf(b) * 2), heading: (T.camera.info().heading + 35) % 360, pitch: -26 }); } },
    ],
    source: (DEV ? "DEV tiles: HDB footprints + official building outlines (data.gov.sg); heights estimated from storeys. " : "Footprints and tags © OpenStreetMap contributors (ODbL); HDB attributes: data.gov.sg. ") + "History: Wikipedia (CC BY-SA 3.0) · Wikidata (CC0)." };
  if (b.hdb) card.sections.push({ id: "hdb", title: "HDB block", badge: { text: "official", kind: "official" }, rows: [
    ["Town", b.hdb.town ? title(b.hdb.town) : null], ["Block", b.hdb.blk], ["Street", b.hdb.street], ["Storeys", b.hdb.storeys], ["Units", b.hdb.units != null ? fmtNum(b.hdb.units) : null],
    ["Completed", b.hdb.year], ["Postal code", b.hdb.postal]] });
  card.sections.push({ id: "hist", title: "History", html: `<p class="muted">Looking up Wikipedia…</p>` });
  loadHistory(b, card);
  return card;
}
function standHere(b) {
  const cam = T.camera.info(); const [cx, cy] = b._c;
  const brg = distM(cx, cy, cam.lon, cam.lat) > 5 ? bearing(cx, cy, cam.lon, cam.lat) : 180;
  const d = radiusOf(b) + 14; const [lon, lat] = nearestOpen(...offsetM(cx, cy, brg, d));
  T.camera.mode("walk"); const h = +b.h || 10;
  T.camera.lookAt(lon, lat, cfg.walk.eye, bearing(lon, lat, cx, cy), Math.min(25, deg(Math.atan2(h * 0.35, d))));
  T.ui.toast(`Standing ${Math.round(d)} m from ${b.n || label(b).toLowerCase()} — W A S D to walk`, 3500);
}
function roof(b) {
  const [cx, cy] = b._c; T.camera.mode("fly");
  const h = (+b.z || 0) + (+b.h || 10) + 2;
  scene.camera.setView({ destination: C.Cartesian3.fromDegrees(cx, cy, h), orientation: { heading: scene.camera.heading, pitch: C.Math.toRadians(-12), roll: 0 } });
  T.ui.toast(`On the roof, ${fmtNum(h, 0)} m up — drag to look around`, 3000);
}

/* ---------- history (Wikidata / Wikipedia) ---------- */
async function getJSON(url, ua = false) {
  const r = await fetch(url, ua ? { headers: { "Api-User-Agent": UA } } : undefined);
  if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json();
}
async function loadHistory(b, card) {
  const key = b.w || `geo:${b._c[0].toFixed(5)},${b._c[1].toFixed(5)}`;
  try {
    let p = histCache.get(key); if (!p) { p = b.w ? fromWikidata(b) : fromGeosearch(b); histCache.set(key, p); p.catch(() => histCache.delete(key)); }
    const sec = await p; T.ui.cardSection(card, { id: "hist", title: "History", badge: sec.badge, html: sec.html });
  } catch (e) { T.ui.cardSection(card, { id: "hist", title: "History", html: `<p class="muted">Encyclopaedia lookup failed (${esc(e.message || e)}).</p>` }); }
}
const wdTime = v => { if (!v?.time) return null; const t = v.time.replace(/^\+/, ""); return v.precision >= 11 ? t.slice(0, 10) : v.precision === 10 ? t.slice(0, 7) : t.slice(0, 4); };
function summaryHtml(sum, caption) {
  if (!sum) return "";
  const img = sum.thumbnail?.source ? `<img src="${esc(sum.thumbnail.source)}" alt="" style="width:100%;max-height:180px;object-fit:cover;border-radius:6px;margin:4px 0">` : "";
  const url = sum.content_urls?.desktop?.page || `https://en.wikipedia.org/wiki/${encodeURIComponent(sum.title || "")}`;
  return `${caption || ""}${img}<p><b>${esc(sum.title || "")}</b>${sum.description ? ` <span class="muted">— ${esc(sum.description)}</span>` : ""}</p><p>${esc(sum.extract || "")}</p><p><a href="${esc(url)}" target="_blank" rel="noopener">Read on Wikipedia →</a></p>`;
}
async function fromWikidata(b) {
  const q = b.w;
  const ent = (await getJSON(`${WD_API}?action=wbgetentities&ids=${encodeURIComponent(q)}&props=claims|sitelinks|labels|descriptions&languages=en&sitefilter=enwiki&format=json&origin=*`, true)).entities?.[q];
  if (!ent || ent.missing !== undefined) throw new Error("Wikidata item not found");
  const cl = ent.claims || {}, first = p => cl[p]?.find(c => c.mainsnak?.snaktype === "value")?.mainsnak.datavalue?.value;
  const items = p => (cl[p] || []).map(c => c.mainsnak?.datavalue?.value?.id).filter(Boolean);
  const refs = [...new Set([...items("P84"), ...items("P149"), ...items("P127"), ...items("P466"), ...items("P193")])].slice(0, 12);
  let labels = {};
  if (refs.length) { try { const L = (await getJSON(`${WD_API}?action=wbgetentities&ids=${refs.join("|")}&props=labels&languages=en&format=json&origin=*`, true)).entities || {}; for (const [k, v] of Object.entries(L)) labels[k] = v.labels?.en?.value || k; } catch {} }
  const names = p => items(p).map(id => labels[id] || id).join(", ") || null;
  const qty = p => { const v = first(p); return v?.amount ? fmtNum(+v.amount.replace("+", ""), 1) : null; };
  const rows = [
    ["Inception", wdTime(first("P571"))], ["Opened", wdTime(first("P1619"))], ["Architect", names("P84")], ["Architectural style", names("P149")],
    ["Main builder", names("P193")], ["Owner", names("P127")], ["Occupant", names("P466")],
    ["Height (Wikidata)", qty("P2048") ? `${qty("P2048")} m` : null], ["Floors above ground", qty("P1101")],
    ["Official website", first("P856") ? `<a href="${esc(first("P856"))}" target="_blank" rel="noopener">${esc(String(first("P856")).replace(/^https?:\/\//, "").replace(/\/$/, ""))}</a>` : null, { html: true }],
    ["Wikidata", `<a href="https://www.wikidata.org/wiki/${esc(q)}" target="_blank" rel="noopener">${esc(q)}</a>`, { html: true }],
  ];
  // the item's own enwiki sitelink first (an OSM wikipedia tag can point at a disambiguation page)
  const candidates = [...new Set([ent.sitelinks?.enwiki?.title, b.wp].filter(Boolean))];
  let sum = null;
  for (const tt of candidates) { try { const x = await getJSON(`${WP_SUMMARY}${encodeURIComponent(tt.replace(/ /g, "_"))}`, true); if (x.type === "disambiguation") continue; sum = x; break; } catch (e) { console.info("[buildings] summary", tt, e.message); } }
  const desc = ent.descriptions?.en?.value;
  return { badge: { text: "Wikipedia · Wikidata", kind: "" }, html: `${desc && !sum ? `<p class="muted">${esc(desc)}</p>` : ""}${T.ui.rows(rows)}${summaryHtml(sum)}${!sum ? `<p class="muted">No English Wikipedia article linked.</p>` : ""}` };
}
async function fromGeosearch(b) {
  const [lon, lat] = b._c;
  const r = await getJSON(`${WP_API}?action=query&list=geosearch&gscoord=${lat.toFixed(6)}|${lon.toFixed(6)}&gsradius=60&gslimit=3&format=json&origin=*`, true);
  const hits = r.query?.geosearch || [];
  if (!hits.length) return { html: `<p class="muted">No encyclopaedia entry found within 60 m.</p>` };
  let h = hits[0], sum = null;
  for (const cand of hits) { try { const x = await getJSON(`${WP_SUMMARY}${encodeURIComponent(cand.title.replace(/ /g, "_"))}`, true); if (x.type === "disambiguation") continue; sum = x; h = cand; break; } catch {} }
  const near = Math.round(h.dist) <= 25 ? "" : `<p class="muted">Nearest Wikipedia article, ${Math.round(h.dist)} m from this footprint — it may describe a neighbour.</p>`;
  const others = hits.slice(1).map(x => `<a href="https://en.wikipedia.org/wiki/${encodeURIComponent(x.title.replace(/ /g, "_"))}" target="_blank" rel="noopener">${esc(x.title)}</a> (${Math.round(x.dist)} m)`).join(" · ");
  return { badge: { text: "Wikipedia", kind: "" }, html: `${summaryHtml(sum, near) || `${near}<p><a href="https://en.wikipedia.org/wiki/${encodeURIComponent(h.title.replace(/ /g, "_"))}" target="_blank" rel="noopener">${esc(h.title)}</a></p>`}${others ? `<p class="muted">Also nearby: ${others}</p>` : ""}` };
}

/* ---------- module ---------- */
const legendClasses = ["hdb", "condo", "commercial", "hotel", "industrial", "civic", "education", "health", "religious", "transport", "other"];
const mod = {
  id: "buildings", label: "Buildings", group: "City", defaultOn: true,
  provenance: DEV ? "DEV tiles: HDB block footprints + official building outlines (data.gov.sg); heights estimated" : "OpenStreetMap buildings (ODbL) + HDB blocks (data.gov.sg); heights from OSM tags or estimated",
  legend: legendClasses.map(c => [cfg.classColors[c], cfg.classLabels[c]]),
  async init(_T) {
    T = _T; scene = T.scene; prims = new C.PrimitiveCollection(); scene.primitives.add(prims);
    T.on("hover", ({ picked }) => setHover(picked));
    T.on("card", card => { if (!card || !String(card.key || "").startsWith("bld:")) setSelected(null); });
    T.on("search:focus", () => loadNames());
    T.on("search:select", r => { if (r.module !== "buildings" || !r.id) return; const t = tiles.get(r.tile); const b = t?.feats.get(r.id); if (b) openCard(b); else pendingSelect = { id: r.id, tile: r.tile }; });
    await loadIndex();
  },
  setVisible(on) {
    visible = on; for (const t of tiles.values()) if (t.primitive) t.primitive.show = on;
    if (!on) { for (const ctl of loading.values()) ctl.abort(); loading.clear(); queue = []; } else if (lastCam) mod.onCamera(lastCam);
  },
  onCamera(cam) {
    lastCam = cam; if (!visible || !index) return;
    const want = cam.tiles.filter(k => index.tiles[k]);
    queue = want.filter(k => !tiles.has(k) && !loading.has(k));
    for (const [k, ctl] of loading) if (!want.includes(k)) { ctl.abort(); loading.delete(k); }
    const [cx, cy] = cam.tile.split("_").map(Number);
    const keep = (cam.radius ?? cfg.tileRadius) + (cfg.unloadMargin ?? 2);
    for (const k of [...tiles.keys()]) { const [tx, ty] = k.split("_").map(Number); if (Math.max(Math.abs(tx - cx), Math.abs(ty - cy)) > keep) unload(k); }
    while (tiles.size > cfg.maxTilesLoaded) { const k = tiles.keys().next().value; if (want.includes(k)) break; unload(k); }
    pump(); updateStatus();
  },
  pick(picked) {
    const id = picked?.id; if (!id || id.module !== "buildings") return;
    const b = tiles.get(id.tile)?.feats.get(id.key); if (!b) return;
    const card = cardFor(b); setSelected(b); return card;
  },
  async search(q) {
    const list = await loadNames(); const s = q.toLowerCase(); const out = [];
    for (const row of list) { const name = row[0]; if (!name || name[0] === "#") continue; const l = name.toLowerCase(), i = l.indexOf(s); if (i < 0) continue;
      out.push({ score: (i === 0 ? 0 : 1) + l.length / 200, label: name, sub: cfg.classLabels[row[5]] || row[5] || "building", lon: row[1], lat: row[2], height: 320, id: row[4], tile: row[3] }); if (out.length > 600) break; }
    out.sort((a, b) => a.score - b.score); return out.slice(0, 10);
  },
  featureAt, nearestOpen,
  stats() { let drawn = 0; for (const t of tiles.values()) drawn += t.drawn; return { tiles: tiles.size, drawn, loading: loading.size, index: index ? Object.keys(index.tiles).length : 0 }; },
  destroy() { for (const ctl of loading.values()) ctl.abort(); loading.clear(); if (indexTimer) clearInterval(indexTimer); scene.primitives.remove(prims); tiles.clear(); },
};
export default mod;
