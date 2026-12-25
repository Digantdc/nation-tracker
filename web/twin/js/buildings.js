/* Singapore twin — buildings module (lane V1 / V1b). Streams bld/{tx}_{ty}.json (CONTRACT §3.1) for the tiles in view, one
   Cesium Primitive per tile, per-instance colour by class, hover highlight, cards with HDB facts and encyclopaedia history.
   V1b: JB / Batam buildings (tile flag x:1) are not even built unless the "Neighbouring JB / Batam" sub-row is on (then 35 % alpha);
   footprints stand on the terrain grid the globe is rendered from (T.terrain.heightAt at the centroid, base sunk to the lowest ring
   vertex; the tile's baked z is ignored — it came from whichever grid the ETL saw, the surface model until 2026-12-25; TERRAIN CONTRACT:
   nothing here assumes the grid is surface or bare, T.terrain.bare only words the card) and are rebuilt in place when the core's "terrain"
   event announces a new grid; above the quality profile's lodHeight unnamed low buildings are skipped; the island view streams every
   Singapore tile (cam.tilesAll).
   External sources (terms read 2026-12-23, see docs/twin/SOURCES_TWIN.md — recorded by this lane's report):
   · Wikipedia REST API (en.wikipedia.org/api/rest_v1): "Limit your clients to no more than 200 requests/s … content accessed via this
     API is licensed under the CC-BY-SA 3.0 and GFDL licenses" → one interactive request per card: OK, attributed in the strip.
   · MediaWiki action API (geosearch, wbgetentities), origin=* CORS, "Set an informative User-Agent string" → Api-User-Agent header set.
   · Wikidata: "All that data is licensed CC0" (wikidata.org/wiki/Wikidata:Data_access) → OK. */
import cfg from "./config.js?v=5";
import { esc, fmtNum, title, ringCentroid, distM, offsetM, bearing, deg, pointInRing, LRU } from "./util.js?v=5";

const C = window.Cesium;
const WP_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/";
const WP_API = "https://en.wikipedia.org/w/api.php";
const WD_API = "https://www.wikidata.org/w/api.php";
const UA = "sg-nation-tracker-twin/0.1 (https://markets.digantdc.com/nation/)";

let T, scene, prims, index = null, names = null, namesPromise = null, indexTimer = null;
/* key → { primitive, midPrim, feats: Map(i → feature), nb: [raw x:1 features], nbPrim, nbFeats, n, drawn, mid, skipped, lod, xray, next }
   primitive = the buildings drawn at every height of the tile's LOD step; midPrim (island LOD only) = the extra "mid" set shown below
   cfg.lod.farH and hidden above it (a show toggle, never a rebuild); next = a replacement built for a lower LOD step / the x-ray,
   kept hidden until Cesium's workers report `ready`, then swapped in (perf review P3b: no blank cells on descent). */
const tiles = new Map();
const loading = new Map();    // key → AbortController
const docs = new LRU(60);     // key → parsed tile doc: a LOD drop rebuilds from memory instead of refetching (P3a); ~60 docs ≈ the CBD ring twice over
const todo = new Set();       // keys to (re)build from a cached doc — new tiles back in view, LOD drops, x-ray toggles; processed a few per frame
const swaps = new Set();      // keys with a `next` waiting for `ready`
let queue = [], inflight = 0, visible = true, lastCam = null, pendingSelect = null, curLod = 0, farHidden = false, statsDoc = null, wantNow = new Set();
let hover = null, selected = null;   // { attr, prev }
let terGen = 0, terRef = null, terOff = null;   // the terrain grid the tiles stand on (T.terrain.gen + identity); a tile built on another gen is rebuilt (needsRebuild)
const histCache = new Map(), colorCache = new Map();
let neighboursOn = false; try { neighboursOn = localStorage.getItem("sgtwin-bld-neighbours") === "1"; } catch {}
let xray = false;             // Underground mode: ghosted translucent buildings (cfg.underground.buildingAlpha) so tunnels show through the city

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
const prof = () => T?.quality || cfg.quality?.high || {};

/* ---------- geometry ---------- */
/* Ground for a footprint: the SERVED terrain grid at the centroid (T.terrain.heightAt — the bilinear read of the grid the globe is built
   from, so the base always meets the rendered ground; bare-earth estimate or surface model alike) when the page has terrain, else 0 (flat
   ellipsoid). The tile's baked `z` is never used: the ETL sampled whichever grid it saw (the SRTM-type surface model — rooftops / canopy —
   until the bare pass of 2026-12-25), so trusting it would stand the CBD on its old 90 m mesa over a bare globe. heightAt is 4 array reads,
   cheaper than the 8 ring samples already taken here. On terrain the base is sunk to the lowest ring vertex − 1 m so a footprint on a slope
   never floats. (T.geo.groundHeight — the rendered mesh — is not used per building: 190k globe.getHeight scans would stall the build, and
   the mesh is this very grid.) */
function groundFor(b, outer, cx, cy) {
  if (!T.terrain) return { base: 0, z: 0 };
  const z = T.terrain.heightAt(cx, cy);
  let lo = z; const n = outer.length / 2, step = Math.max(1, Math.floor(n / 8));
  for (let i = 0; i < n; i += step) { const h = T.terrain.heightAt(outer[2 * i], outer[2 * i + 1]); if (h < lo) lo = h; }
  return { base: Math.max(0, lo) - 1.0, z };
}
function instanceFor(b, o, key, alpha) {
  if (!b.p?.length || b.p[0].length < 6) return null;
  const outer = T.geo.decode(o, b.p[0]); const ring = [];
  for (let i = 0; i < outer.length; i += 2) ring.push([outer[i], outer[i + 1]]);
  if (ring[0][0] !== ring[ring.length - 1][0] || ring[0][1] !== ring[ring.length - 1][1]) ring.push(ring[0]);
  const [cx, cy] = ringCentroid(ring);
  const h = Math.max(2, +b.h || 10), mh = Math.max(0, +b.mh || 0);
  const { base, z } = groundFor(b, outer, cx, cy);
  let hierarchy;
  try {
    const holes = b.p.slice(1).filter(r => r.length >= 6).map(r => new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(T.geo.decode(o, r))));
    hierarchy = new C.PolygonHierarchy(C.Cartesian3.fromDegreesArray(outer), holes);
  } catch { return null; }
  const id = { module: "buildings", key: b.i, tile: key, tip: b.n || b.a || label(b), nb: alpha < 1 || undefined };
  const a = alpha < 1 ? alpha : (xray ? (cfg.underground?.buildingAlpha ?? 0.16) : 1);
  const color = a < 1 ? colorOf(b).withAlpha(a) : colorOf(b);
  const inst = new C.GeometryInstance({
    geometry: new C.PolygonGeometry({ polygonHierarchy: hierarchy, height: mh > 0 ? z + mh : base, extrudedHeight: z + h, vertexFormat: C.PerInstanceColorAppearance.VERTEX_FORMAT }),
    attributes: { color: C.ColorGeometryInstanceAttribute.fromColor(color) }, id });
  return { inst, cx, cy, id, z };
}

/* ---------- tiles ---------- */
/* Island rules (perf review P4; numbers = medium profile over the 130,704 Singapore buildings): a height only counts when it is KNOWN —
   an OSM height tag, or storeys (`l`) × 3.3 — because 98 % of heights are estimates and the `residential` class default (20 m) must
   not decide what the island shows. far (>= cfg.lod.farH): named · known h >= islandMinH · footprint >= islandMinExt m → 27 %.
   mid (islandHeight..farH): named · known h >= islandMidH · footprint >= islandMidExt → 36 % (the extra 9 % is a second primitive,
   toggled by height). district (lodHeight..islandHeight): named or h >= lodMinH → 74.5 %. */
function islandTier(b, p) {
  if (b.n) return 0;
  const h = +b.h || 10, known = !b.he || b.l != null, ext = extentM(b);
  if ((known && h >= (p.islandMinH ?? 22)) || ext >= (p.islandMinExt ?? 60)) return 0;
  if ((known && h >= (p.islandMidH ?? 15)) || ext >= (p.islandMidExt ?? 35)) return 1;
  return -1;
}
/* Build one tile's primitives from its doc. Pure: touches neither `tiles` nor the scene (buildTile adds / stages the result). */
function makeTile(key, doc) {
  const o = doc.o, [tx, ty] = key.split("_").map(Number), rect = T.geo.tileRect(tx, ty);
  const lod = curLod, p = prof(), minH = p.lodMinH ?? 9;
  const instances = [], midInst = [], feats = new Map(), nb = []; let skipped = 0;
  for (const b of doc.b || []) {
    if (!b.p?.length || b.p[0].length < 6) continue;
    if (b.x === 1) { nb.push(b); continue; }                                     // Johor Bahru / Batam: kept aside, built only on demand
    let tier = 0;
    if (lod === 1 && !b.n && (+b.h || 10) < minH) { skipped++; continue; }       // district view: unnamed low buildings are sub-pixel
    if (lod >= 2) { tier = islandTier(b, p); if (tier < 0) { skipped++; continue; } }
    const r = instanceFor(b, o, key, 1); if (!r) continue;
    if (!(r.cx >= rect[0] && r.cx < rect[2] && r.cy >= rect[1] && r.cy < rect[3])) continue;   // drawn by the tile that holds the centroid
    if (tier) { r.id.mid = true; midInst.push(r.inst); } else instances.push(r.inst);
    feats.set(b.i, Object.assign(b, { _c: [r.cx, r.cy], _id: r.id, _z: r.z }));   // ring + radius are recomputed on demand (keeps ~190k features light)
  }
  const mk = list => list.length ? new C.Primitive({ geometryInstances: list, appearance: new C.PerInstanceColorAppearance({ translucent: xray, closed: true }),
    asynchronous: true, allowPicking: true, releaseGeometryInstances: true, show: false }) : null;
  return { primitive: mk(instances), midPrim: mk(midInst), feats, nb, n: (doc.b || []).length, drawn: instances.length, mid: midInst.length, skipped, lod, xray, ter: terGen, src: doc.src, o, rect };
}
function applyShow(t) { if (t.primitive) t.primitive.show = visible; if (t.midPrim) t.midPrim.show = visible && !farHidden; }
function dropNext(t) { if (!t?.next) return; for (const p of [t.next.primitive, t.next.midPrim]) if (p) prims.remove(p); t.next = null; }
function buildTile(key, doc) {
  docs.set(key, doc); todo.delete(key);
  const built = makeTile(key, doc);
  const old = tiles.get(key);
  if (old) {                                      // rebuild: stage hidden, swap in pumpSwaps once the workers are done — the old primitives keep drawing meanwhile
    dropNext(old); old.next = built; for (const p of [built.primitive, built.midPrim]) if (p) prims.add(p);
    swaps.add(key); updateStatus(); return;
  }
  for (const p of [built.primitive, built.midPrim]) if (p) prims.add(p);
  const t = Object.assign(built, { nbPrim: null, nbFeats: new Map(), next: null }); applyShow(t);
  tiles.set(key, t);
  if (neighboursOn && t.nb.length) buildNeighbours(key, t);
  if (pendingSelect) { const b = findFeature(pendingSelect.id); if (b) { pendingSelect = null; openCard(b); } }
  updateStatus();
}
/* Per frame (scene.postRender): finish staged swaps whose geometry is ready, then build a few more tiles from the doc cache
   (time-boxed, so an island re-entry or a 300-tile x-ray toggle spreads over frames instead of freezing one). */
function pumpSwaps() {
  let changed = false;
  if (swaps.size) for (const key of [...swaps]) {
    const t = tiles.get(key); if (!t?.next) { swaps.delete(key); continue; }
    const n = t.next; if ((n.primitive && !n.primitive.ready) || (n.midPrim && !n.midPrim.ready)) continue;
    swaps.delete(key); changed = true;
    if (hover && t.feats.has(hover.key)) hover = null;                       // its colour attribute belonged to the primitive being removed
    const selKey = selected && t.feats.has(selected.key) ? selected.key : null; if (selKey) selected = null;
    if (t.primitive) prims.remove(t.primitive); if (t.midPrim) prims.remove(t.midPrim);
    Object.assign(t, { primitive: n.primitive, midPrim: n.midPrim, feats: n.feats, nb: n.nb, n: n.n, drawn: n.drawn, mid: n.mid, skipped: n.skipped, lod: n.lod, xray: n.xray, ter: n.ter, next: null });
    applyShow(t);
    if (selKey) { const b = t.feats.get(selKey); if (b) setSelected(b); }
    if (pendingSelect) { const b = findFeature(pendingSelect.id); if (b) { pendingSelect = null; openCard(b); } }
  }
  if (todo.size && visible) {
    const t0 = performance.now();
    for (const key of [...todo]) {
      if (performance.now() - t0 > 6) break;
      if (!wantNow.has(key)) { todo.delete(key); continue; }                       // the camera moved on before this tile was built
      const doc = docs.get(key); if (!doc) continue;                                // no doc in memory: pump() fetches it
      buildTile(key, doc); changed = true;
    }
  }
  if (changed) updateStatus();
}
/* A loaded tile needs new primitives when it was built reduced for a higher LOD step than the camera is at now, with the other
   x-ray state, or on an earlier terrain grid (its bases sit on heights the globe no longer renders) — unless the matching replacement
   is already staged. The terrain test also catches tiles kept in the unload margin while a grid swap happened: they rebuild when they
   come back into view. */
const needsRebuild = t => ((t.lod > curLod && t.skipped > 0) || t.xray !== xray || t.ter !== terGen) && !(t.next && t.next.lod === curLod && t.next.xray === xray && t.next.ter === terGen);
/* The core's "terrain" event (main.js): a (re)loaded grid is a new T.terrain object with a new gen. Every loaded tile in view is rebuilt
   in place through the normal path (todo → pumpSwaps → staged `next`, old primitives drawn until the new ones are ready — the setXray
   route), the rest as they return; the doc cache spares the refetch. A camera step also notices (needsRebuild) if the event was missed. */
function onTerrain() {
  const ter = T.terrain || null, gen = ter?.gen ?? 0;
  if (ter === terRef && gen === terGen) return;
  terRef = ter; terGen = gen;
  console.info(`[buildings] terrain grid ${ter ? `gen ${gen} · ${ter.model || "?"}${ter.bare === true ? " (bare-earth)" : ""}` : "gone (flat ellipsoid)"} — re-seating ${tiles.size} loaded tiles`);
  if (lastCam && visible && index) mod.onCamera(lastCam);
}
function buildNeighbours(key, t) {
  if (t.nbPrim || !t.nb.length) return;
  const instances = []; const alpha = cfg.neighbourAlpha ?? 0.35;
  for (const b of t.nb) {
    const r = instanceFor(b, t.o, key, alpha); if (!r) continue;
    if (!(r.cx >= t.rect[0] && r.cx < t.rect[2] && r.cy >= t.rect[1] && r.cy < t.rect[3])) continue;
    instances.push(r.inst); t.nbFeats.set(b.i, Object.assign(b, { _c: [r.cx, r.cy], _id: r.id, _z: r.z, _nb: true }));
  }
  if (!instances.length) return;
  t.nbPrim = new C.Primitive({ geometryInstances: instances, appearance: new C.PerInstanceColorAppearance({ translucent: true, closed: true }),
    asynchronous: true, allowPicking: true, releaseGeometryInstances: true, show: visible && neighboursOn });
  prims.add(t.nbPrim);
}
function dropNeighbours(t) { if (t.nbPrim) { prims.remove(t.nbPrim); t.nbPrim = null; } t.nbFeats.clear(); }
function setNeighbours(on) {
  neighboursOn = !!on; try { localStorage.setItem("sgtwin-bld-neighbours", neighboursOn ? "1" : "0"); } catch {}
  for (const [key, t] of tiles) { if (neighboursOn) buildNeighbours(key, t); else dropNeighbours(t); }
  if (hover?.nb) hover = null; if (selected?.nb && !neighboursOn) selected = null;
  T.ui.refreshControls?.(mod); updateStatus();
  T.ui.toast(neighboursOn ? "Johor Bahru / Batam buildings shown dimmed (OpenStreetMap, outside Singapore)" : "Neighbouring buildings hidden", 2600);
}
function unload(key) {
  const t = tiles.get(key); if (!t) return;
  if (hover && (t.feats.has(hover.key) || t.nbFeats.has(hover.key))) hover = null;
  if (selected && (t.feats.has(selected.key) || t.nbFeats.has(selected.key))) selected = null;
  if (t.primitive) prims.remove(t.primitive); if (t.midPrim) prims.remove(t.midPrim); dropNext(t); dropNeighbours(t);
  swaps.delete(key); todo.delete(key);
  tiles.delete(key);                                                           // the parsed doc stays in the LRU for a cheap return
}
function findFeature(id) {
  if (!id) return null;
  for (const t of tiles.values()) { const b = t.feats.get(id) || t.feats.get(`${id}_0`) || t.nbFeats.get(id) || t.nbFeats.get(`${id}_0`); if (b) return b; }
  return null;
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
    const k = queue.shift(); if ((tiles.has(k) && !todo.has(k)) || loading.has(k)) continue;
    if (docs.has(k)) { todo.add(k); continue; }                        // doc still in memory (back in view / LOD drop / x-ray): built in pumpSwaps, no network
    const ctl = new AbortController(); loading.set(k, ctl); inflight++;
    fetchTile(k, ctl)
      .then(doc => { if (doc && loading.get(k) === ctl && visible) buildTile(k, doc); failed.delete(k); })
      .catch(e => { if (e.name !== "AbortError") { failed.set(k, (failed.get(k) || 0) + 1); console.warn("[buildings] tile", k, e.message); } })
      .finally(() => { if (loading.get(k) === ctl) loading.delete(k); inflight--; updateStatus(); pump(); });
  }
}
function counts() {
  let drawn = 0, mid = 0, midHidden = 0, nbHidden = 0, nbDrawn = 0, skipped = 0;
  for (const t of tiles.values()) { drawn += t.drawn; skipped += t.skipped; if (farHidden) midHidden += t.mid; else mid += t.mid; if (t.nbPrim) nbDrawn += t.nbFeats.size; else nbHidden += t.nb.length; }
  return { drawn: drawn + mid, mid, midHidden, nbHidden, nbDrawn, skipped: skipped + midHidden };
}
function updateStatus() {
  const c = counts(), busy = loading.size + swaps.size + [...todo].filter(k => docs.has(k)).length;
  T.status.set("bld", `bld ${c.drawn.toLocaleString("en-SG")} · ${tiles.size} tiles${busy ? ` +${busy}…` : ""}${c.nbDrawn ? ` · +${c.nbDrawn.toLocaleString("en-SG")} JB/Batam` : ""}`);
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
function attrFor(id) {
  const t = tiles.get(id.tile); if (!t) return null;
  for (const p of id.nb ? [t.nbPrim] : id.mid ? [t.midPrim, t.primitive] : [t.primitive, t.midPrim]) {
    if (!p?.ready) continue; try { const a = p.getGeometryInstanceAttributes(id); if (a) return a; } catch {}
  }
  return null;
}
function setHover(picked) {
  const id = picked?.id; const key = id?.module === "buildings" ? id.key : null;
  if (hover && hover.key === key) return;
  if (hover) { if (!selected || selected.key !== hover.key) restore(hover); hover = null; }
  if (!key || (selected && selected.key === key)) return;
  const attr = attrFor(id); if (!attr) return;
  hover = { key, attr, prev: attr.color.slice(), nb: !!id.nb }; paint(hover, id.nb ? HI.withAlpha(cfg.neighbourAlpha ?? 0.35) : HI);
}
function setSelected(b) {
  if (selected) { restore(selected); selected = null; }
  if (!b) return; const attr = attrFor(b._id); if (!attr) return;
  const prev = hover && hover.key === b.i ? hover.prev : attr.color.slice();
  selected = { key: b.i, attr, prev, nb: !!b._nb }; paint(selected, b._nb ? SEL.withAlpha(0.6) : SEL);
}

/* Footprint extent (m) straight from the stored integer ring (1e-6 deg ~ 0.111 m near the equator): cheap enough for every building at tile-build time. */
function extentM(b) {
  const r = b.p[0]; let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (let i = 0; i < r.length; i += 2) { const x = r[i], y = r[i + 1]; if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  return Math.max(x1 - x0, y1 - y0) * 0.111;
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
  if (/^[wr]\d/.test(b.i)) badges.push({ text: "OSM", kind: "osm", title: "OpenStreetMap (ODbL)" });
  if (b.hdb || b.i.startsWith("hdb")) badges.push({ text: "official", kind: "official", title: "HDB via data.gov.sg" });
  if (b.he) badges.push({ text: "est. height", kind: "approx" });
  if (b.x === 1) badges.push({ text: "outside Singapore", kind: "", title: "Johor Bahru / Batam part of the OpenStreetMap extract — shown dimmed, no HDB / Master Plan joins" });
  const floors = b.l ?? b.hdb?.storeys ?? null, year = b.y ?? b.hdb?.year ?? null;
  const rows = [
    /* the class the map colours by, with its swatch — the Type row below is the raw OSM tag ("yes" on most buildings) */
    ["Class", `<i class="sw" style="background:${esc(cfg.classColors[b.c] || cfg.classColors.other)}"></i>${esc(label(b))}`, { html: true }],
    ["Height", b.h != null ? `${fmtNum(b.h, 1)} m${b.he ? " (est.)" : ""}` : null],
    ["Floors", floors], ["Built", year],
    ["Places here", placesHere(b)],
    ["Type", b.t && b.t !== "yes" ? title(String(b.t).replace(/_/g, " ")) : null],
    ["Land use", b.lu ? title(b.lu) : null],
    ["Operator", b.op || null],
    ["Architect", b.arch || null],
    /* the served grid's own word for itself (main.js T.terrain.bare / model) — an estimate either way, never a survey */
    ["Ground level", T.terrain && b._z != null ? `${fmtNum(b._z, 1)} m (${T.terrain.bare === true ? "terrain grid: bare-earth estimate" : `terrain grid: ${T.terrain.model || "surface model"}, est.`})` : null],
    ["ID", b.i],
  ];
  const sub = [b.a, [b.pa ? title(b.pa) : null, b.sz ? title(b.sz.replace(/ SUBZONE$/i, "")) : null].filter(Boolean).join(" › ")].filter(Boolean).join(" · ");
  const card = { key: `bld:${b.i}`, title: b.n || `${label(b)}`, subtitle: sub, badges, rows, sections: [],
    actions: [
      { label: "Stand here", title: "Walk mode at the building's front, looking at it", run: () => standHere(b) },
      { label: "Look from the roof", title: "Free camera 2 m above the roof", run: () => roof(b) },
      { label: "Fly around", run: () => { T.camera.mode("orbit"); T.camera.lookAtTarget(b._c[0], b._c[1], (+b._z || 0) + (+b.h || 10) / 2, { distance: Math.max(140, (+b.h || 10) * 2.6 + radiusOf(b) * 2), heading: (T.camera.info().heading + 35) % 360, pitch: -26 }); } },
    ],
    source: "Footprints and tags © OpenStreetMap contributors (ODbL); HDB attributes: data.gov.sg. History: Wikipedia (CC BY-SA 3.0) · Wikidata (CC0)." + (T.terrain ? ` Ground level: ${T.terrain.source || "DEM"}${T.terrain.model ? ` (${T.terrain.model})` : ""}.` : "") };
  if (b.d) card.html = `<p class="muted">${esc(b.d)}</p>`;
  if (b.hdb) {
    const hrows = [["Town", b.hdb.town ? title(b.hdb.town) : null], ["Block", b.hdb.blk], ["Street", b.hdb.street], ["Storeys", b.hdb.storeys ?? null], ["Units", b.hdb.units != null ? fmtNum(b.hdb.units) : null],
      ["Completed", b.hdb.year ?? null], ["Postal code", b.hdb.postal ?? null], ["Also blocks", Array.isArray(b.hdb.also) && b.hdb.also.length ? b.hdb.also.join(", ") : null]].filter(r => r[1] !== null && r[1] !== undefined && r[1] !== "");
    if (hrows.length) card.sections.push({ id: "hdb", title: "HDB block", badge: { text: "official", kind: "official" }, rows: hrows });
  }
  card.sections.push({ id: "hist", title: "History", html: `<p class="muted">Looking up Wikipedia…</p>` });
  loadHistory(b, card);
  return card;
}
/* Places (pois.js) inside this footprint — a police post or clinic inside an HDB block is otherwise invisible on the building card.
   Uses pois.inBuilding(id, lon, lat, radius) when the Places module offers it (police / fire / government first), else its countNear(). */
function placesHere(b) {
  const P = T.modules.get("pois"); if (!P?._ready || !b._c) return null;
  const r = Math.max(10, radiusOf(b));
  try {
    if (typeof P.inBuilding === "function") {
      const list = P.inBuilding(b.i, b._c[0], b._c[1], r); if (!Array.isArray(list) || !list.length) return null;
      const pri = x => /police|fire|scdf|government|civic|ministry/i.test(`${x.cat || ""} ${x.sub || ""}`) ? 0 : 1;
      const names = list.slice().sort((x, y) => pri(x) - pri(y)).map(x => x.n || x.name).filter(Boolean);
      return names.slice(0, 4).join(", ") + (names.length > 4 ? ` +${names.length - 4} more` : "");
    }
    if (typeof P.countNear === "function") { const n = P.countNear(b._c[0], b._c[1], r); return n ? `${n} within ${Math.round(r)} m (Places layer)` : null; }
  } catch {}
  return null;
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
  const h = (+b._z || 0) + (+b.h || 10) + 2;
  scene.camera.setView({ destination: C.Cartesian3.fromDegrees(cx, cy, h), orientation: { heading: scene.camera.heading, pitch: C.Math.toRadians(-12), roll: 0 } });
  T.ui.toast(`On the roof, ${fmtNum(+b.h || 10, 0)} m above the ground — drag to look around`, 3000);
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
const legendClasses = ["hdb", "condo", "commercial", "office", "hotel", "industrial", "civic", "education", "health", "religious", "transport", "other"];
/* bld/stats.json (written by the ETL): the honest numbers behind the "heights est." badge and the coverage board. */
async function loadStats() {
  try { statsDoc = await T.data.json(`${cfg.paths.bld}/stats.json`); } catch (e) { console.info("[buildings] stats.json not available:", e.message); return; }
  const share = statsDoc?.estimated_share, tagged = statsDoc?.with_height_tag, total = statsDoc?.total;
  if (Number.isFinite(+share)) {
    const pct = Math.round(+share * 100);
    mod.badges[2].text = `${pct} % heights est.`;
    mod.badges[2].title = `${pct} % of ${fmtNum(total)} heights are estimates (storeys × 3.3 m or a class default); only ${fmtNum(tagged)} buildings carry an OSM height tag — bld/stats.json estimated_share. Cards say "(est.)".`;
    const el = mod._row?.querySelector(":scope > .row .tw-b.approx"); if (el) { el.textContent = mod.badges[2].text; el.title = mod.badges[2].title; }
  }
  // classes the ETL writes but the static legend does not list yet (police / fire land here once build_tiles.py files them)
  const leg = mod._row?.querySelector(":scope > .leg"), by = statsDoc?.by_class || {};
  if (leg) for (const c of ["police", "fire"]) if (by[c] > 0 && cfg.classColors[c]) leg.insertAdjacentHTML("beforeend", `<span><i style="background:${esc(cfg.classColors[c])}"></i>${esc(cfg.classLabels[c] || c)}</span>`);
}
const mod = {
  id: "buildings", label: "Buildings", group: "City", defaultOn: true,
  provenance: "OpenStreetMap buildings (ODbL) + HDB blocks (data.gov.sg); heights from OSM tags on 1.6 % of buildings, otherwise estimated from storeys or the class (est.); ground = the served terrain grid (bare-earth estimate or surface model — each card says which; est.)",
  /* declared badges (CONTRACT §5): OSM footprints, official HDB attributes, and the APPROX badge for the heights — 98.4 % of the skyline
     is storeys × 3.3 or a class default (bld/stats.json; loadStats puts the exact share in the text and title) */
  badges: [{ text: "OSM", kind: "osm", title: "Footprints and tags: OpenStreetMap (ODbL)" }, { text: "official", kind: "official", title: "HDB block attributes: data.gov.sg (Singapore Open Data Licence)" },
           { text: "heights est.", kind: "approx", title: "Most heights are estimates from storeys or the building class (bld/stats.json estimated_share); cards say (est.)" }],
  legend: legendClasses.map(c => [cfg.classColors[c], cfg.classLabels[c]]),
  controls: [
    { label: "Neighbouring JB / Batam (dimmed)", kind: "toggle", badge: { text: "OSM", kind: "osm" }, title: "Buildings of Johor Bahru and Batam that sit inside the OpenStreetMap extract (tile flag x:1). Hidden by default; shown at 35 % opacity when on.",
      get: () => neighboursOn, set: v => setNeighbours(v) },
  ],
  async init(_T) {
    T = _T; scene = T.scene; prims = new C.PrimitiveCollection(); scene.primitives.add(prims);
    T.on("hover", ({ picked }) => setHover(picked));
    T.on("card", card => { if (!card || !String(card.key || "").startsWith("bld:")) setSelected(null); });
    T.on("search:focus", () => loadNames());
    /* search:select (names.json rows and pois.js "Show building"): ids of multipolygon buildings resolve to their first part (`r123_0`). */
    T.on("search:select", r => { if (r.module !== "buildings" || !r.id) return; const b = findFeature(r.id); if (b) openCard(b); else pendingSelect = { id: r.id, tile: r.tile }; });
    T.on("pick:building", r => { if (!r?.id) return; const b = findFeature(r.id); if (b) openCard(b); else pendingSelect = { id: r.id, tile: r.tile || null }; });
    T.on("quality", () => { if (lastCam) mod.onCamera(lastCam); });
    terRef = T.terrain || null; terGen = terRef?.gen ?? 0;                        // the grid the first tiles will stand on
    terOff = T.on("terrain", onTerrain);                                          // a (re)loaded grid: rebuild the loaded tiles once (needsRebuild)
    mod._swapOff = scene.postRender.addEventListener(() => { if (swaps.size || todo.size) pumpSwaps(); });
    loadStats();
    await loadIndex();
  },
  setVisible(on) {
    visible = on; for (const t of tiles.values()) { applyShow(t); if (t.nbPrim) t.nbPrim.show = on && neighboursOn; }
    if (!on) { for (const ctl of loading.values()) ctl.abort(); loading.clear(); queue = []; todo.clear(); } else if (lastCam) mod.onCamera(lastCam);
  },
  onCamera(cam) {
    lastCam = cam; if (!visible || !index) return;
    const p = prof();
    curLod = (cam.band === "island" || cam.height >= (p.islandHeight ?? 12000)) ? 2 : cam.height >= (p.lodHeight ?? 6000) ? 1 : 0;   // 2 = island, 1 = district, 0 = full
    if (xray && cam.band !== "street" && cam.height >= 2500) curLod = 2;   // x-ray (Underground mode): ghosted buildings are context only — towers, big footprints, named
    // island "mid" set: shown between islandHeight and cfg.lod.farH, hidden above — a show toggle, so 12 → 20 km never rebuilds or refetches
    const far = curLod === 2 && cam.height >= (cfg.lod?.farH ?? 20000);
    if (far !== farHidden) { farHidden = far; for (const t of tiles.values()) if (t.midPrim) t.midPrim.show = visible && !farHidden; }
    const list = cam.island && Array.isArray(cam.tilesAll) ? cam.tilesAll : cam.tiles;
    const want = list.filter(k => index.tiles[k]).slice(0, p.maxTilesInView ?? cfg.maxTilesLoaded);
    const wantSet = wantNow = new Set(want);
    for (const k of want) { const t = tiles.get(k); if (t && needsRebuild(t)) todo.add(k); }     // built reduced (or with the other x-ray state), now close: replace, keeping the old one drawn until the new one is ready
    queue = want.filter(k => (!tiles.has(k) || todo.has(k)) && !loading.has(k));
    for (const [k, ctl] of loading) if (!wantSet.has(k)) { ctl.abort(); loading.delete(k); }
    if (!cam.island) {
      const [cx, cy] = cam.tile.split("_").map(Number);
      const keep = (cam.radius ?? cfg.tileRadius) + (cfg.unloadMargin ?? 2);
      for (const k of [...tiles.keys()]) { const [tx, ty] = k.split("_").map(Number); if (Math.max(Math.abs(tx - cx), Math.abs(ty - cy)) > keep) unload(k); }
    }
    const maxLoaded = p.maxTilesLoaded ?? cfg.maxTilesLoaded;
    if (tiles.size > maxLoaded) for (const k of [...tiles.keys()]) { if (tiles.size <= maxLoaded) break; if (!wantSet.has(k)) unload(k); }
    pump(); updateStatus();
  },
  pick(picked) {
    const id = picked?.id; if (!id || id.module !== "buildings") return;
    const t = tiles.get(id.tile); const b = id.nb ? t?.nbFeats.get(id.key) : t?.feats.get(id.key); if (!b) return;
    const card = cardFor(b); setSelected(b); return card;
  },
  async search(q) {
    const list = await loadNames(); const s = q.toLowerCase(); const out = [];
    for (const row of list) { const name = row[0]; if (!name || name[0] === "#") continue; const l = name.toLowerCase(), i = l.indexOf(s); if (i < 0) continue;
      out.push({ score: (i === 0 ? 0 : 1) + l.length / 200, label: name, sub: cfg.classLabels[row[5]] || row[5] || "building", lon: row[1], lat: row[2], height: 320, id: row[4], tile: row[3] }); if (out.length > 600) break; }
    out.sort((a, b) => a.score - b.score); return out.slice(0, 10);
  },
  featureAt, nearestOpen, findFeature, setNeighbours,
  /* Underground x-ray: rebuild the loaded tiles ghosted (or solid again) — in place, from the doc cache where possible, old primitives
     drawn until the new ones are ready. Called by main.js on entering / leaving Underground mode. */
  setXray(on) { on = !!on; if (on === xray) return; xray = on; for (const k of tiles.keys()) todo.add(k); if (lastCam && visible) mod.onCamera(lastCam); },
  hasTile: (lon, lat) => tiles.has(T.geo.tileKey(lon, lat)),     // true once the footprints around lon/lat are loaded (featureAt is only meaningful then)
  stats() {
    const c = counts();
    const out = { tiles: tiles.size, drawn: c.drawn, mid_set: c.mid, mid_hidden_far: c.midHidden, loading: loading.size, rebuilding: swaps.size + todo.size, docs_cached: docs.size,
                  index: index ? Object.keys(index.tiles).length : 0, lod_skipped: c.skipped, neighbours_hidden: c.nbHidden, neighbours_drawn: c.nbDrawn, terrain: T?.terrain ? 1 : 0, lod: curLod, island: lastCam?.island ? 1 : 0,
                  ground: T?.terrain ? (T.terrain.bare === true ? "bare-earth est." : (T.terrain.model || "surface DEM, est.")) : "flat", tiles_on_old_grid: [...tiles.values()].filter(t => t.ter !== terGen).length };
    if (Number.isFinite(+statsDoc?.estimated_share)) { out.heights_estimated_pct = Math.round(+statsDoc.estimated_share * 100); out.heights_tagged = statsDoc.with_height_tag ?? null; }
    return out;
  },
  destroy() {
    for (const ctl of loading.values()) ctl.abort(); loading.clear(); if (indexTimer) clearInterval(indexTimer); if (mod._swapOff) { mod._swapOff(); mod._swapOff = null; }
    if (typeof terOff === "function") { terOff(); terOff = null; }
    scene.primitives.remove(prims); tiles.clear(); swaps.clear(); todo.clear(); queue = [];
  },
};
export default mod;
