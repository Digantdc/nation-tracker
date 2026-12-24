/* Singapore twin — live flights module (lane L1). Reads data/live/flights.json, written every 10 s by
   pipeline/twin/live_feed.py from adsb.fi open data (adsb.lol only while adsb.fi fails). Aircraft = tinted plane
   billboards rotated by track, coloured by altitude band, sized by distance, dead-reckoned between polls from
   speed/track/vertical rate (capped at 30 s), fading trails (last 20 fixes), labels near the camera, cards with
   Follow / Stop. Neither ADS-B aggregator sends CORS headers, so there is no browser fallback: without the daemon the
   row says "no feed". Terms (docs/twin/SOURCES_TWIN.md §1 rows 3a/3b): adsb.fi "personal, non-commercial use only"
   — fits localhost; re-read before any public publish. adsb.lol: ODbL. */
import cfg from "./config.js?v=1";
import { esc, fmtNum, offsetM } from "./util.js?v=1";

const C = window.Cesium;
const EVERY_S = 10, STALE_S = 3 * EVERY_S, DR_CAP_S = 30, LABEL_KM = 45;
const ATTR_FI = "Flights: adsb.fi open data (personal, non-commercial)", ATTR_LOL = "Flights: adsb.lol (ODbL)";
/* [upper bound m, colour, legend label] — index 0 is "on ground" */
const BANDS = [[0, "#b8c0c8", "on ground"], [1000, "#ffd166", "below 1 km"], [3000, "#f59e0b", "1–3 km"], [7000, "#4ade80", "3–7 km"],
               [11000, "#38bdf8", "7–11 km"], [Infinity, "#a78bfa", "above 11 km"]];
const bandOf = (alt, ground) => { if (ground) return BANDS[0]; for (let i = 1; i < BANDS.length; i++) if ((alt ?? 0) < BANDS[i][0]) return BANDS[i]; return BANDS[BANDS.length - 1]; };
const colorCache = new Map();
const colorOf = hex => { let c = colorCache.get(hex); if (!c) { c = C.Color.fromCssColorString(hex); colorCache.set(hex, c); } return c; };
const rad = d => d * Math.PI / 180;
const hhmmss = ms => Number.isFinite(ms) ? new Date(ms).toLocaleTimeString("en-GB", { timeZone: "Asia/Singapore", hour12: false }) : "—";
const ageS = ms => Number.isFinite(ms) ? Math.max(0, Math.round((Date.now() - ms) / 1000)) : null;

let T, scene, root, bb, labels, trailPrim = null, visible = true, timer = null, PLANE = null, NORTH = null, acc = 0, rowAcc = 0;
const ac = new Map();         // hex → state {hex, d, fixMs, lon, lat, alt, ground, gz, trail, bill, lab, cur:{lon,lat,h}}
let feed = { t: null, src: null, n: 0, airborne: 0, ground: 0 }, feedMs = NaN, lastErr = null, fetching = false, followHex = null, metaEl = null;

/* ---------- glyph: white plane silhouette, nose up, tinted per aircraft via billboard.color ---------- */
function planeImage() {
  const cv = document.createElement("canvas"); cv.width = cv.height = 64; const g = cv.getContext("2d");
  g.translate(32, 32); g.fillStyle = "#fff"; g.strokeStyle = "rgba(0,0,0,.6)"; g.lineWidth = 2; g.lineJoin = "round";
  g.beginPath();
  g.moveTo(0, -29); g.lineTo(4, -23); g.lineTo(4, -9); g.lineTo(29, 6); g.lineTo(29, 11); g.lineTo(4, 4); g.lineTo(3, 18); g.lineTo(11, 24); g.lineTo(11, 28); g.lineTo(0, 25);
  g.lineTo(-11, 28); g.lineTo(-11, 24); g.lineTo(-3, 18); g.lineTo(-4, 4); g.lineTo(-29, 11); g.lineTo(-29, 6); g.lineTo(-4, -9); g.lineTo(-4, -23); g.closePath();
  g.fill(); g.stroke(); return cv;
}
function localNorth() {
  const enu = C.Transforms.eastNorthUpToFixedFrame(C.Cartesian3.fromDegrees(103.85, 1.33, 0));
  const c4 = C.Matrix4.getColumn(enu, 1, new C.Cartesian4());
  return C.Cartesian3.normalize(new C.Cartesian3(c4.x, c4.y, c4.z), new C.Cartesian3());
}

/* ---------- feed ---------- */
async function fetchFeed() {
  if (!visible || fetching) return; fetching = true;
  try {
    const r = await fetch(T.data.url(`${cfg.paths.live}/flights.json`), { cache: "no-store" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    apply(await r.json()); lastErr = null;
  } catch (e) { lastErr = e.message || String(e); }
  finally { fetching = false; updateRow(); }
}
function apply(d) {
  feed = { t: d.t, src: d.src || "adsb.fi", n: d.n ?? (d.ac || []).length, airborne: d.airborne ?? 0, ground: d.ground ?? 0 };
  feedMs = Date.parse(d.t) || Date.now();
  const seen = new Set();
  for (const a of d.ac || []) {
    if (a.lon == null || a.lat == null || !a.hex) continue; seen.add(a.hex);
    let s = ac.get(a.hex); if (!s) { s = { hex: a.hex, bill: null, lab: null, gz: 0, cur: null, pos: new C.Cartesian3() }; ac.set(a.hex, s); }
    s.d = a; s.fixMs = a.pos_t ? a.pos_t * 1000 : feedMs - (a.seen_s || 0) * 1000;
    s.lon = a.lon; s.lat = a.lat; s.alt = a.alt_m ?? 0; s.ground = !!a.ground;
    s.gz = (s.ground || s.alt < 600) ? T.geo.groundHeight(a.lon, a.lat) : 0;       // apron / low approach follow the terrain
    s.trail = Array.isArray(a.trail) ? a.trail : [];
    ensureGraphics(s); styleGraphics(s);
  }
  for (const [hex, s] of ac) if (!seen.has(hex)) { removeGraphics(s); ac.delete(hex); if (followHex === hex) stopFollow(); }
  place(Date.now()); rebuildTrails();
  if (feed.src === "adsb.lol") ensureAttrib([ATTR_LOL]);
  T.emit("live", { source: "flights", data: feed });
}
function ensureGraphics(s) {
  const id = { module: "flights", key: s.hex, tip: "" };
  if (!s.bill) {
    s.bill = bb.add({ position: C.Cartesian3.fromDegrees(s.lon, s.lat, s.gz + s.alt), alignedAxis: NORTH, scale: 0.42, verticalOrigin: C.VerticalOrigin.CENTER,
                      scaleByDistance: new C.NearFarScalar(1500, 1.15, 250000, 0.3), id });
    s.bill.setImage("twin-plane", PLANE);
  }
  if (!s.lab) {
    s.lab = labels.add({ position: s.bill.position, text: "", font: "11px system-ui, -apple-system, sans-serif", fillColor: C.Color.WHITE,
                         outlineColor: C.Color.fromCssColorString("#0b1020"), outlineWidth: 3, style: C.LabelStyle.FILL_AND_OUTLINE,
                         pixelOffset: new C.Cartesian2(0, -15), verticalOrigin: C.VerticalOrigin.BOTTOM, scale: 0.92,
                         distanceDisplayCondition: new C.DistanceDisplayCondition(0, LABEL_KM * 1000), id });
  }
  s.id = id;
}
function removeGraphics(s) { if (s.bill) bb.remove(s.bill); if (s.lab) labels.remove(s.lab); s.bill = s.lab = null; }
function styleGraphics(s) {
  const a = s.d, band = bandOf(s.alt, s.ground);
  s.bill.color = colorOf(band[1]); s.bill.rotation = -rad(a.trk ?? 0);
  const name = a.call || a.hex.toUpperCase();
  s.lab.text = `${name} · ${s.ground ? "ground" : fmtNum(s.alt) + " m"}`;
  s.lab.show = T.state.labels !== false;
  s.id.tip = [name, a.airline, a.type, s.ground ? "on ground" : `${fmtNum(s.alt)} m`].filter(Boolean).join(" · ");
}
/* dead reckoning: advance each fix along its track by gs × age (age capped), climb by vr × age */
function place(nowMs) {
  for (const s of ac.values()) {
    const a = s.d, age = Math.min(Math.max(0, (nowMs - s.fixMs) / 1000), DR_CAP_S);
    let lon = s.lon, lat = s.lat, alt = s.alt;
    if (!s.ground && a.gs_ms > 0.5 && a.trk != null) { [lon, lat] = offsetM(s.lon, s.lat, a.trk, a.gs_ms * age); alt = Math.max(0, s.alt + (a.vr_ms || 0) * age); }
    const h = s.gz + alt + (s.ground ? 3 : 0);
    s.cur = { lon, lat, h };
    C.Cartesian3.fromDegrees(lon, lat, h, undefined, s.pos);
    if (s.bill) s.bill.position = s.pos; if (s.lab) s.lab.position = s.pos;
  }
}
function rebuildTrails() {
  if (trailPrim) { root.remove(trailPrim); trailPrim = null; }
  const instances = [];
  for (const s of ac.values()) {
    const tr = s.trail; if (!tr || tr.length < 2) continue;
    const positions = [], colors = []; let plon = null, plat = null;
    for (let i = 0; i < tr.length; i++) {
      const p = tr[i]; if (p[0] === plon && p[1] === plat) continue; plon = p[0]; plat = p[1];
      positions.push(C.Cartesian3.fromDegrees(p[0], p[1], s.gz + Math.max(0, p[2] || 0) + (s.ground ? 2 : 0)));
      const band = bandOf(p[2], s.ground && i === tr.length - 1), c = colorOf(band[1]);
      colors.push(new C.Color(c.red, c.green, c.blue, 0.08 + 0.72 * (i / (tr.length - 1))));
    }
    if (positions.length < 2) continue;
    instances.push(new C.GeometryInstance({ geometry: new C.PolylineGeometry({ positions, width: 2.5, colors, colorsPerVertex: true, vertexFormat: C.PolylineColorAppearance.VERTEX_FORMAT }), id: s.id }));
  }
  if (!instances.length) return;
  try { trailPrim = root.add(new C.Primitive({ geometryInstances: instances, appearance: new C.PolylineColorAppearance({ translucent: true }), asynchronous: false, allowPicking: false })); }
  catch (e) { console.warn("[twin] flights trails", e); trailPrim = null; }
}

/* ---------- card ---------- */
const srcLabel = () => feed.src === "adsb.lol" ? "ADS-B: adsb.lol (ODbL) — fallback while adsb.fi fails" : "ADS-B: adsb.fi (personal, non-commercial)";
function cardFor(s) {
  const a = s.d, band = bandOf(s.alt, s.ground), name = a.call || a.hex.toUpperCase();
  const rows = [
    ["Airline", a.airline || (a.call ? "unknown prefix" : null)], ["Registration", a.reg], ["Type", a.type ? `${a.type}${a.desc ? " · " + a.desc : ""}` : a.desc], ["Operator", a.op],
    ["Altitude", s.ground ? "on ground" : a.alt_m != null ? `${fmtNum(a.alt_m)} m (${fmtNum(a.alt_m / 0.3048)} ft) · ${band[2]}` : null],
    ["Ground speed", a.gs_ms != null ? `${fmtNum(a.gs_ms, 1)} m/s · ${fmtNum(a.gs_ms * 3.6)} km/h · ${fmtNum(a.gs_ms / 0.514444)} kt` : null],
    ["Vertical rate", a.vr_ms != null ? `${a.vr_ms > 0 ? "+" : ""}${fmtNum(a.vr_ms, 1)} m/s (${fmtNum(a.vr_ms / 0.00508)} ft/min)` : null],
    ["Heading / track", a.trk != null ? `${fmtNum(a.trk)}°` : null], ["Squawk", a.squawk], ["Category", a.cat],
    ["Seen", a.seen_s != null ? `${fmtNum(a.seen_s, 1)} s before the feed stamp` : null], ["Feed stamp", `${hhmmss(feedMs)} SGT · ${ageS(feedMs)} s ago`],
    ["ICAO hex", a.hex], ["Route", "unavailable (no free route lookup)"], ["Source", srcLabel()],
  ];
  return {
    title: name, subtitle: [a.airline, a.desc || a.type].filter(Boolean).join(" · ") || "Aircraft", key: `flt:${s.hex}`,
    badges: [{ text: "live", kind: "live" }, feed.src === "adsb.lol" ? { text: "fallback", kind: "approx", title: "adsb.lol while adsb.fi fails" } : null].filter(Boolean),
    rows,
    actions: [
      { label: followHex === s.hex ? "Following" : "Follow", title: "Camera follows this aircraft", run: () => follow(s.hex) },
      { label: "Stop", title: "Stop following", run: stopFollow },
      { label: "Look at", title: "Fly above this aircraft", run: () => T.camera.flyTo({ lon: s.cur.lon, lat: s.cur.lat, height: s.cur.h + 2500, heading: 0, pitch: -62, duration: 1.4 }) },
    ],
    source: `Live ADS-B positions; motion between 10 s polls is dead-reckoned from speed, track and vertical rate (capped 30 s). ${srcLabel()}`,
  };
}
function follow(hex) {
  followHex = hex;
  T.camera.follow(() => { const s = ac.get(hex); if (!s?.cur) return null; return { lon: s.cur.lon, lat: s.cur.lat, height: s.cur.h, heading: s.d.trk ?? 0 }; }, { offsetBack: 700, offsetUp: 220 });
  T.ui.toast(`Following ${ac.get(hex)?.d.call || hex} — Stop on the card ends it`);
}
function stopFollow() { if (!followHex) return; followHex = null; T.camera.follow(null); }

/* ---------- row meta + attribution ---------- */
function ensureAttrib(list) {
  const el = document.querySelector("#attrib"); if (!el) return;
  const have = new Set([...el.querySelectorAll("span")].map(s => s.textContent.trim()));
  for (const s of list) if (!have.has(s)) el.insertAdjacentHTML("beforeend", `<span>${esc(s)}</span>`);
}
function updateRow() {
  if (!metaEl) return;
  const age = ageS(feedMs);
  let txt, cls = "";
  if (!Number.isFinite(feedMs)) { txt = lastErr ? `no feed (${lastErr}) — start pipeline/twin/live_feed.sh` : "waiting for feed…"; cls = "bad"; }
  else {
    const stale = age > STALE_S;
    txt = `${fmtNum(ac.size)} aircraft · ${fmtNum(feed.airborne)} airborne · ${fmtNum(feed.ground)} on ground · ${feed.src} · ${hhmmss(feedMs)}${stale ? ` · STALE ${age} s` : ""}`;
    cls = stale ? "stale" : "ok";
  }
  metaEl.textContent = txt; metaEl.dataset.state = cls;
  metaEl.style.color = cls === "ok" ? "var(--muted)" : "var(--amber, #f59e0b)";
}

/* ---------- module ---------- */
const mod = {
  id: "flights", label: "Flights", group: "Live", defaultOn: true, live: true, simulated: false,
  provenance: "ADS-B positions via adsb.fi open data (adsb.lol while adsb.fi fails), polled every 10 s by live_feed.py; airline from a local callsign table",
  legend: BANDS.map(b => [b[1], b[2]]),
  attribution: [ATTR_FI],
  async init(_T) {
    T = _T; scene = T.scene; PLANE = planeImage(); NORTH = localNorth();
    root = scene.primitives.add(new C.PrimitiveCollection());
    bb = root.add(new C.BillboardCollection({ scene })); labels = root.add(new C.LabelCollection({ scene }));
    if (mod._row) { metaEl = document.createElement("div"); metaEl.className = "prov tw-live-meta"; metaEl.style.cssText = "font-variant-numeric:tabular-nums"; metaEl.textContent = "waiting for feed…"; mod._row.appendChild(metaEl); }
    ensureAttrib(mod.attribution);
    T.on("labels", on => { for (const s of ac.values()) if (s.lab) s.lab.show = !!on; });
    T.on("card", card => { if (card?.key?.startsWith("flt:")) return; /* keep following even when the card closes */ });
    fetchFeed(); timer = setInterval(fetchFeed, EVERY_S * 1000);
  },
  setVisible(on) { visible = on; if (root) root.show = on; if (metaEl) metaEl.style.display = on ? "" : "none"; if (on) fetchFeed(); else stopFollow(); },
  tick(dt) {
    acc += dt; rowAcc += dt;
    if (acc >= 0.1) { acc = 0; place(Date.now()); }
    if (rowAcc >= 2) { rowAcc = 0; updateRow(); }
  },
  pick(picked) {
    const id = picked?.id; if (!id || id.module !== "flights") return;
    const s = ac.get(id.key); if (!s) return; return cardFor(s);
  },
  search(q) {
    const s = q.toUpperCase(), out = [];
    for (const st of ac.values()) { const name = st.d.call || st.hex.toUpperCase(); const hay = `${name} ${st.d.reg || ""} ${st.d.airline || ""}`.toUpperCase(); const i = hay.indexOf(s); if (i < 0) continue;
      out.push({ label: name, sub: [st.d.airline, st.d.type, st.ground ? "on ground" : `${fmtNum(st.alt)} m`].filter(Boolean).join(" · "), lon: st.cur?.lon ?? st.lon, lat: st.cur?.lat ?? st.lat, height: (st.cur?.h ?? st.alt) + 2500, id: st.hex, module: "flights", score: i }); }
    out.sort((a, b) => a.score - b.score); return out.slice(0, 8);
  },
  stats() {
    let airborne = 0, ground = 0; for (const s of ac.values()) s.ground ? ground++ : airborne++;
    return { aircraft: ac.size, airborne, on_ground: ground, feed_age_s: ageS(feedMs) ?? -1, source: feed.src || "none", following: followHex ? 1 : 0, trails: trailPrim ? 1 : 0 };
  },
  destroy() { if (timer) clearInterval(timer); stopFollow(); scene.primitives.remove(root); ac.clear(); },
};
export default mod;
