/* Small helpers shared by the twin modules (lane V1). */
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
export const deg = r => r * 180 / Math.PI;
export const rad = d => d * Math.PI / 180;

export function throttle(fn, ms) {
  let last = 0, timer = null, lastArgs = null;
  return function (...args) {
    const now = performance.now(); lastArgs = args;
    if (now - last >= ms) { last = now; fn.apply(this, args); }
    else if (!timer) timer = setTimeout(() => { timer = null; last = performance.now(); fn.apply(this, lastArgs); }, ms - (now - last));
  };
}
export function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

export function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
export function fmtNum(v, dp = 0) {
  if (v === null || v === undefined || v === "" || Number.isNaN(+v)) return null;
  return (+v).toLocaleString("en-SG", { maximumFractionDigits: dp, minimumFractionDigits: dp });
}
export const fmtM = v => v == null ? null : `${fmtNum(v, v < 10 ? 1 : 0)} m`;

/* Title-case an upper-case official name ("DOWNTOWN CORE" → "Downtown Core"), keeping short words lower-case. */
export function title(s) {
  if (!s) return s;
  return String(s).toLowerCase().replace(/\b([a-z])/g, m => m.toUpperCase())
    .replace(/\b(And|Of|The|At|With|In)\b/g, m => m.toLowerCase()).replace(/\bHdb\b/g, "HDB").replace(/\bMrt\b/g, "MRT")
    .replace(/\bLrt\b/g, "LRT").replace(/\bCbd\b/g, "CBD").replace(/\bNus\b/g, "NUS").replace(/\bNtu\b/g, "NTU");
}

/* Bounding box + centroid of a GeoJSON geometry's rings ([lon,lat] pairs). */
export function ringsOf(geom) {
  if (!geom) return [];
  if (geom.type === "Polygon") return geom.coordinates;
  if (geom.type === "MultiPolygon") return geom.coordinates.flat();
  if (geom.type === "LineString") return [geom.coordinates];
  if (geom.type === "MultiLineString") return geom.coordinates;
  return [];
}
export function bboxOf(pts) {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
  for (const p of pts) { if (p[0] < w) w = p[0]; if (p[0] > e) e = p[0]; if (p[1] < s) s = p[1]; if (p[1] > n) n = p[1]; }
  return [w, s, e, n];
}
/* Area-weighted centroid of a ring (shoelace); falls back to the vertex mean. */
export function ringCentroid(ring) {
  let a = 0, cx = 0, cy = 0;
  for (let i = 0, n = ring.length - 1; i < n; i++) {
    const [x0, y0] = ring[i], [x1, y1] = ring[i + 1]; const f = x0 * y1 - x1 * y0;
    a += f; cx += (x0 + x1) * f; cy += (y0 + y1) * f;
  }
  if (Math.abs(a) < 1e-14) { let sx = 0, sy = 0; for (const p of ring) { sx += p[0]; sy += p[1]; } return [sx / ring.length, sy / ring.length]; }
  a *= 3; return [cx / a, cy / a];
}
/* Point in ring (ray casting). */
export function pointInRing(x, y, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const xi = ring[i][0], yi = ring[i][1], xj = ring[j][0], yj = ring[j][1];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / ((yj - yi) || 1e-12) + xi) inside = !inside;
  }
  return inside;
}
/* Metres between two lon/lat points (haversine). */
export function distM(lon1, lat1, lon2, lat2) {
  const R = 6371000, dLat = rad(lat2 - lat1), dLon = rad(lon2 - lon1);
  const a = Math.sin(dLat / 2) ** 2 + Math.cos(rad(lat1)) * Math.cos(rad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}
/* Bearing in degrees from point 1 to point 2. */
export function bearing(lon1, lat1, lon2, lat2) {
  const φ1 = rad(lat1), φ2 = rad(lat2), Δλ = rad(lon2 - lon1);
  const y = Math.sin(Δλ) * Math.cos(φ2), x = Math.cos(φ1) * Math.sin(φ2) - Math.sin(φ1) * Math.cos(φ2) * Math.cos(Δλ);
  return (deg(Math.atan2(y, x)) + 360) % 360;
}
/* Move a lon/lat point by metres along a bearing. */
export function offsetM(lon, lat, bearingDeg, metres) {
  const R = 6371000, δ = metres / R, θ = rad(bearingDeg), φ1 = rad(lat), λ1 = rad(lon);
  const φ2 = Math.asin(Math.sin(φ1) * Math.cos(δ) + Math.cos(φ1) * Math.sin(δ) * Math.cos(θ));
  const λ2 = λ1 + Math.atan2(Math.sin(θ) * Math.sin(δ) * Math.cos(φ1), Math.cos(δ) - Math.sin(φ1) * Math.sin(φ2));
  return [deg(λ2), deg(φ2)];
}

/* Tiny LRU keyed map. */
export class LRU {
  constructor(max) { this.max = max; this.map = new Map(); }
  get(k) { if (!this.map.has(k)) return undefined; const v = this.map.get(k); this.map.delete(k); this.map.set(k, v); return v; }
  set(k, v) { if (this.map.has(k)) this.map.delete(k); this.map.set(k, v); }
  has(k) { return this.map.has(k); }
  delete(k) { return this.map.delete(k); }
  get size() { return this.map.size; }
  oldest() { return this.map.keys().next().value; }
  keys() { return this.map.keys(); }
  values() { return this.map.values(); }
}

/* Colour helpers: "#rrggbb" → Cesium.Color with alpha. */
export function cssColor(hex, alpha = 1) {
  const C = window.Cesium; const c = C.Color.fromCssColorString(hex); return alpha === 1 ? c : c.withAlpha(alpha);
}
export function hexFromRgb01(r, g, b) {
  const h = v => Math.round(clamp(v, 0, 1) * 255).toString(16).padStart(2, "0"); return `#${h(r)}${h(g)}${h(b)}`;
}
