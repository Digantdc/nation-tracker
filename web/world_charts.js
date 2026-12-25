/* world_charts.js — small pictures for the 30-country pages.
   Drawn at the real pixel width of their box, so text keeps its size on a phone and on a wide screen. Every function returns an
   SVG or HTML string; colours are CSS classes (world.css), so a theme or skin change needs no redraw. */

export const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const n1 = x => Math.round(x * 10) / 10;
const clamp = (v, [a, b]) => Math.min(b, Math.max(a, v));

/* ------------------------------------------------------------ drawing at width, and one shared hover card */
const RO = new ResizeObserver(es => { for (const e of es) paint(e.target); });
const JOBS = new Map();
function paint(el) {
  const job = JOBS.get(el), w = Math.floor(el.clientWidth);
  if (!job || !w || job.w === w) return;
  job.w = w; el.innerHTML = job.draw(w);
}
/** Draw into `el` now and again whenever its width changes. draw(width) returns markup. */
export function live(el, draw) {
  if (!el) return;
  for (const k of JOBS.keys()) if (!k.isConnected) { RO.unobserve(k); JOBS.delete(k); }       // parts of the page redrawn since
  JOBS.set(el, { draw, w: 0 }); paint(el); RO.observe(el);
}
/** Forget every drawing of the page being left. */
export function reset() { RO.disconnect(); JOBS.clear(); hide(); }

let tipEl = null;
const hide = () => { if (tipEl) tipEl.hidden = true; };
function showTip(html, x, y) {
  if (!tipEl) { tipEl = document.createElement("div"); tipEl.className = "w-tip"; tipEl.setAttribute("role", "status"); document.body.appendChild(tipEl); }
  tipEl.innerHTML = html; tipEl.hidden = false;
  const r = tipEl.getBoundingClientRect(), W = document.documentElement.clientWidth, H = window.innerHeight;
  tipEl.style.left = Math.max(6, Math.min(W - r.width - 6, x + 14)) + "px";
  tipEl.style.top = (y + 18 + r.height > H ? Math.max(6, y - r.height - 12) : y + 18) + "px";
}
/* any element with data-t shows it on hover; a chart with data-x answers for the nearest year */
export function wireHover(root, lookup) {
  const over = e => {
    const svg = e.target.closest?.("svg[data-line]");
    if (svg) return lineTip(svg, e);
    const t = e.target.closest?.("[data-t],[data-m]"), html = t && (t.dataset.t ?? lookup?.(t.dataset.m));
    if (html) showTip(html, e.clientX, e.clientY); else hide();
  };
  root.addEventListener("pointermove", over);
  root.addEventListener("pointerdown", over);
  root.addEventListener("pointerleave", () => { hide(); root.querySelectorAll(".w-cross").forEach(c => c.setAttribute("visibility", "hidden")); });
  window.addEventListener("scroll", hide, { passive: true });
}

/* ------------------------------------------------------------ scales */
export function ticks(lo, hi, n = 4) {
  if (!(hi > lo)) return [lo];
  const raw = (hi - lo) / n, mag = 10 ** Math.floor(Math.log10(raw)), f = raw / mag;
  const step = mag * (f >= 7 ? 10 : f >= 3.5 ? 5 : f >= 1.5 ? 2 : 1), out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
  return out;
}

/* ------------------------------------------------------------ 30 dots on one line, with the yardstick marked */
/** pts: [{id, v, st, t}] · dom: [lo, hi], beyond it a dot sits on the edge · marks: [{v, t}] · me / pick: ids drawn large */
export function strip(w, { pts, dom, marks = [], me = null, pick = null, r = 3.6, h = 54, label = "" }) {
  const pad = r + 5, X = v => pad + (clamp(v, dom) - dom[0]) / (dom[1] - dom[0]) * (w - 2 * pad);
  const mid = (h - (marks.length ? 13 : 0)) / 2, gap = 2 * r + 0.9, most = Math.max(1, Math.floor((mid - 1) / gap)), put = [];
  for (const p of pts.slice().sort((a, b) => a.v - b.v)) {
    const x = X(p.v); let k = 0, lv = 0;
    for (; k <= 2 * most; k++) { lv = k % 2 ? (k + 1) / 2 : -k / 2; if (!put.some(q => q.lv === lv && Math.abs(q.x - x) < gap)) break; }
    put.push({ ...p, x, lv });
  }
  const big = p => p.id === me || pick?.has(p.id);
  const dot = p => `<circle class="w-d st-${p.st || "none"}${big(p) ? " me" : ""}" cx="${n1(p.x)}" cy="${n1(mid + p.lv * gap)}" r="${big(p) ? r + 2 : r}" data-t="${esc(p.t)}"${p.id ? ` data-id="${p.id}"` : ""}/>`;
  const seen = [];
  const mk = marks.filter(m => m.v >= dom[0] && m.v <= dom[1]).map(m => {
    const x = X(m.v), half = (m.t || "").length * 2.9 + 2, cx = Math.min(w - half, Math.max(half, x));
    const free = !seen.some(s => Math.abs(s.cx - cx) < s.half + half); if (free) seen.push({ cx, half });
    return `<line class="w-mark" x1="${n1(x)}" x2="${n1(x)}" y1="1" y2="${h - 13}"/>` + (free && m.t ? `<text class="w-marktx" x="${n1(cx)}" y="${h - 2}" text-anchor="middle">${esc(m.t)}</text>` : "");
  }).join("");
  return `<svg class="w-svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}"><line class="w-axis" x1="0" x2="${w}" y1="${n1(mid)}" y2="${n1(mid)}"/>${mk}${put.filter(p => !big(p)).map(dot).join("")}${put.filter(big).map(dot).join("")}</svg>`;
}

/* 30 thin ticks: where one country stands among all, with the middle country in orange */
export function tickrow(w, { vals, me, med, dom, h = 16, label = "" }) {
  const X = v => 3 + (clamp(v, dom) - dom[0]) / (dom[1] - dom[0]) * (w - 6);
  return `<svg class="w-svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}"><line class="w-axis" x1="0" x2="${w}" y1="${h - 1}" y2="${h - 1}"/>${vals.map(v => `<line class="w-tk" x1="${n1(X(v))}" x2="${n1(X(v))}" y1="${h - 9}" y2="${h - 1}"/>`).join("")}${med == null ? "" : `<line class="w-tk med" x1="${n1(X(med))}" x2="${n1(X(med))}" y1="${h - 12}" y2="${h - 1}"/>`}${me == null ? "" : `<rect class="w-tkme" x="${n1(X(me) - 2)}" y="0" width="4" height="${h - 1}" rx="2"/>`}</svg>`;
}

/* ------------------------------------------------------------ lines over time */
/** x: labels · series: [{n, v, c}] (c = colour class s1..s4, "ref" = the orange comparison line) · f: value → text */
/* axis numbers share their decimals: "2.0% 4.0%" reads "2% 4%", "1.50 2.00" stays */
const even = a => a.some(t => /\.\d*[1-9]/.test(t)) ? a : a.map(t => t.replace(/\.0+(?!\d)/, ""));
export function lines(w, { x, series, f, h = 150, marks = [], bands = null, zero = false, end = true, label = "", named = null }) {
  const S = series.filter(s => s.v.some(v => v != null));
  if (!S.length) return `<div class="w-none">No history on file</div>`;
  let i0 = Infinity, i1 = -1;
  for (const s of S) s.v.forEach((v, i) => { if (v != null) { i0 = Math.min(i0, i); i1 = Math.max(i1, i); } });
  const all = S.flatMap(s => s.v.filter(v => v != null)); let lo = Math.min(...all), hi = Math.max(...all);
  const span = hi - lo || Math.abs(hi) || 1;
  for (const m of marks) if (m.v > lo - span * 0.6 && m.v < hi + span * 0.6) { lo = Math.min(lo, m.v); hi = Math.max(hi, m.v); }
  if (zero) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
  const air = (hi - lo || 1) * 0.08; if (!(zero && lo === 0)) lo -= air; hi += air;
  const tk = ticks(lo, hi, h < 110 ? 2 : 3), lab = even(tk.map(v => f(v))), L = Math.max(...lab.map(t => t.length)) * 6 + 8;
  const nm = named ?? series.length > 1, ends = S.map(s => { let i = s.v.length - 1; while (s.v[i] == null) i--; return { s, i, v: s.v[i] }; });
  const rw = end ? Math.max(...ends.map(e => (f(e.v) + (nm && e.s.n ? " " + e.s.n : "")).length)) * 6.1 + 12 : 8;
  const T = 8, B = 18, X = i => L + (i1 === i0 ? 0.5 : (i - i0) / (i1 - i0)) * (w - L - rw), Y = v => T + (hi - v) / (hi - lo) * (h - T - B);
  const shade = (bands || []).filter(b => b[2] === "bad").map(([a, b]) => { const y1 = Y(Math.min(hi, b ?? hi)), y2 = Y(Math.max(lo, a ?? lo)); return y2 - y1 > 1 ? `<rect class="w-badband" x="${L}" y="${n1(y1)}" width="${n1(w - L - rw)}" height="${n1(y2 - y1)}"/>` : ""; }).join("");
  const grid = tk.map((v, i) => `<line class="w-grid${v === 0 ? " zero" : ""}" x1="${L}" x2="${n1(w - rw)}" y1="${n1(Y(v))}" y2="${n1(Y(v))}"/><text class="w-ax" x="${L - 5}" y="${n1(Y(v) + 3.5)}" text-anchor="end">${esc(lab[i])}</text>`).join("");
  // a yardstick's name goes where the lines leave most room: left, middle or right, above its line or below it
  const room = (x0, x1, y) => {
    let hit = 0, gap = 60;
    for (const s of S) s.v.forEach((v, i) => { const p = s.v[i - 1]; if (v == null || X(i) < x0 - 8 || X(i - (p == null ? 0 : 1)) > x1 + 8) return; const a = Y(v), b = p == null ? a : Y(p); if (y > Math.min(a, b) - 8 && y < Math.max(a, b) + 8) hit++; else gap = Math.min(gap, Math.abs(a - y), Math.abs(b - y)); });
    return hit ? -10 * hit : gap;
  };
  const names = [], mk = marks.filter(m => m.v >= lo && m.v <= hi).map(m => {
    const y = Y(m.v), wt = m.t.length * 5.4, R = w - rw, spots = [L + 3, R - wt - 3, (L + R - wt) / 2].flatMap(x0 => [[x0, y - 3], [x0, y + 11]]).filter(p => p[1] > 9 && p[1] < h - B - 1);
    const [bx, by] = spots.map((p, i) => [...p, room(p[0], p[0] + wt, p[1] - 3.5) - i * 0.6]).sort((a, b) => b[2] - a[2])[0] || [L + 3, y - 3];
    names.push(`<text class="w-marktx" x="${n1(bx)}" y="${n1(by)}">${esc(m.t)}</text>`);
    return `<line class="w-mark dash" x1="${L}" x2="${n1(R)}" y1="${n1(y)}" y2="${n1(y)}"/>`;
  }).join("");
  const path = s => { let d = "", pen = false; s.v.forEach((v, i) => { if (v == null) { pen = false; return; } d += (pen ? "L" : "M") + n1(X(i)) + " " + n1(Y(v)); pen = true; }); return d; };
  // a missing year is bridged by dots, never by a drawn value
  const holes = s => { let d = "", p = -1; s.v.forEach((v, i) => { if (v == null) return; if (p >= 0 && i - p > 1) d += `M${n1(X(p))} ${n1(Y(s.v[p]))}L${n1(X(i))} ${n1(Y(v))}`; p = i; }); return d ? `<path class="w-line hole ${s.c}" d="${d}"/>` : ""; };
  const lone = s => s.v.map((v, i) => v != null && s.v[i - 1] == null && s.v[i + 1] == null ? `<circle class="w-dot ${s.c}" cx="${n1(X(i))}" cy="${n1(Y(v))}" r="2.4"/>` : "").join("");
  const body = S.map(s => `${holes(s)}<path class="w-line ${s.c}" d="${path(s)}"/>${lone(s)}`).join("");
  // end labels: pushed apart so they never print over each other
  const put = ends.map(e => ({ ...e, y: Y(e.v), ly: Y(e.v) })).sort((a, b) => a.ly - b.ly);
  for (let i = 1; i < put.length; i++) put[i].ly = Math.max(put[i].ly, put[i - 1].ly + 12);
  const over = put.length ? put.at(-1).ly - (h - B + 2) : 0; if (over > 0) for (let i = put.length - 1, top = h - B + 2; i >= 0; i--) { put[i].ly = Math.min(put[i].ly, top); top = put[i].ly - 12; }
  const tail = put.map(e => `<circle class="w-dot ${e.s.c}" cx="${n1(X(e.i))}" cy="${n1(e.y)}" r="3.2"/>` + (end ? `<text class="w-end" x="${n1(w - rw + 7)}" y="${n1(e.ly + 3.5)}"><tspan class="b">${esc(f(e.v))}</tspan>${nm && e.s.n ? ` <tspan class="q">${esc(e.s.n)}</tspan>` : ""}</text>` : "")).join("");
  const xs = [i0, Math.round((i0 + i1) / 2), i1].filter((v, i, a) => a.indexOf(v) === i && (i === 0 || w > 210 || i === a.length - 1));
  const xl = xs.map((i, k) => `<text class="w-ax" x="${n1(X(i))}" y="${h - 4}" text-anchor="${k === 0 && xs.length > 1 ? "start" : k === xs.length - 1 && xs.length > 1 ? "end" : "middle"}">${esc(short(x[i]))}</text>`).join("");
  const thin = series.filter(s => s.n && s.v.filter(v => v != null).length < 2).map(s => s.n), blank = thin.length ? `<text class="w-marktx" x="${L + 3}" y="${h - B - 6}">no earlier years for ${esc(thin.join(", "))}</text>` : "";
  const data = esc(JSON.stringify({ x: x.slice(i0, i1 + 1), i0, L, W: w - L - rw, s: S.map(s => ({ n: s.n, c: s.c, v: s.v.slice(i0, i1 + 1).map(v => v == null ? null : f(v)) })) }));
  return `<svg class="w-svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" data-line="${data}" role="img" aria-label="${esc(label)}">${shade}${grid}${mk}<line class="w-cross" y1="${T}" y2="${h - B}" visibility="hidden"/>${body}${names.join("")}${blank}${tail}${xl}</svg>`;
}
const short = t => { const s = String(t), m = s.match(/^(\d{4})-(\d\d)/); return m ? ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][m[2] - 1] + " " + m[1] : s; };
function lineTip(svg, e) {
  const d = svg._d ??= JSON.parse(svg.dataset.line), r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * (svg.width.baseVal.value / r.width), n = d.x.length;
  const i = Math.max(0, Math.min(n - 1, Math.round((px - d.L) / d.W * (n - 1)))), c = svg.querySelector(".w-cross"), gx = d.L + (n === 1 ? 0.5 : i / (n - 1)) * d.W;
  c.setAttribute("x1", gx); c.setAttribute("x2", gx); c.setAttribute("visibility", "visible");
  showTip(`<b>${esc(short(d.x[i]))}</b>` + d.s.map(s => `<span><i class="k ${s.c}"></i>${esc(s.n || "")}<em>${s.v[i] == null ? "—" : esc(s.v[i])}</em></span>`).join(""), e.clientX, e.clientY);
}

/* ------------------------------------------------------------ two measures against each other, flags as marks */
/** pts: [{id, x, y, flag, n, t, st}] · dx/dy: domains · zones: [{x, y, t}] corner captions ("tl" "tr" "bl" "br") · diag: text along x = y */
export function scatter(w, { pts, dx, dy, fx, fy, tx, ty, mx = [], my = [], diag = null, h = 470, pick = null, bad = null }) {
  const L = 46, R = 14, T = 26, B = 40, X = v => L + (clamp(v, dx) - dx[0]) / (dx[1] - dx[0]) * (w - L - R), Y = v => T + (dy[1] - clamp(v, dy)) / (dy[1] - dy[0]) * (h - T - B);
  const gx = ticks(dx[0], dx[1], w < 520 ? 3 : 6), gy = ticks(dy[0], dy[1], 5), lx = even(gx.map(v => fx(v))), ly = even(gy.map(v => fy(v)));
  const grid = gx.map((v, i) => `<line class="w-grid" x1="${n1(X(v))}" x2="${n1(X(v))}" y1="${T}" y2="${h - B}"/><text class="w-ax" x="${n1(X(v))}" y="${h - B + 15}" text-anchor="middle">${esc(lx[i])}</text>`).join("")
    + gy.map((v, i) => `<line class="w-grid" x1="${L}" x2="${w - R}" y1="${n1(Y(v))}" y2="${n1(Y(v))}"/><text class="w-ax" x="${L - 6}" y="${n1(Y(v) + 3.5)}" text-anchor="end">${esc(ly[i])}</text>`).join("");
  const zone = bad ? `<rect class="w-badband" x="${n1(X(bad.x0 ?? dx[0]))}" y="${n1(Y(bad.y1 ?? dy[1]))}" width="${n1(X(bad.x1 ?? dx[1]) - X(bad.x0 ?? dx[0]))}" height="${n1(Y(bad.y0 ?? dy[0]) - Y(bad.y1 ?? dy[1]))}"/>` : "";
  // flags first (one pushed to an edge stays inside the frame), then the line labels, then names: each takes the first free spot that crosses the fewest lines
  const off = (v, d) => v < d[0] || v > d[1];
  const P = pts.map(p => ({ ...p, px: off(p.x, dx) ? clamp(X(p.x), [L + 12, w - R - 12]) : X(p.x), py: off(p.y, dy) ? clamp(Y(p.y), [T + 12, h - B - 12]) : Y(p.y) }));
  const box = [...P.map(p => [p.px - 10.5, p.py - 10, p.px + 10.5, p.py + 10]), [0, 0, ty.length * 5.7 + 18, 17]], vx = mx.map(m => X(m.v)), hy = my.map(m => Y(m.v));
  const hit = b => box.some(o => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]) || b[0] < L || b[2] > w - 2 || b[1] < 0 || b[3] > h - B;
  const cuts = b => vx.filter(x => b[0] < x && b[2] > x).length + hy.filter(y => b[1] + 2 < y && b[3] - 2 > y).length;
  const put = (t, cw, spots) => {
    let best = null, least = 9;
    for (const [x, y, a] of spots) {
      const tw = t.length * cw + 2, x0 = a === "start" ? x : a === "end" ? x - tw : x - tw / 2, b = [x0, y - 10, x0 + tw, y + 2], c = hit([b[0] - (a === "start" ? 0 : 3), b[1], b[2] + (a === "end" ? 0 : 3), b[3]]) ? 9 : cuts(b);
      if (c < least) { best = { x, y, a, b }; least = c; }
    }
    if (best) box.push(best.b);
    return best;
  };
  const words = (cls, t, s) => s ? `<text class="${cls}" x="${n1(s.x)}" y="${n1(s.y)}" text-anchor="${s.a}">${esc(t)}</text>` : "";
  const mk = mx.map((m, i) => `<line class="w-mark" x1="${n1(vx[i])}" x2="${n1(vx[i])}" y1="${T}" y2="${h - B}"/>` + words("w-marktx", m.t, put(m.t, 5.3, [[vx[i] + 4, h - B - 5, "start"], [vx[i] - 4, h - B - 5, "end"], [vx[i] + 4, T + 11, "start"], [vx[i] - 4, T + 11, "end"]]))).join("")
    + my.map((m, i) => `<line class="w-mark" x1="${L}" x2="${w - R}" y1="${n1(hy[i])}" y2="${n1(hy[i])}"/>` + words("w-marktx", m.t, put(m.t, 5.3, [[w - R - 4, hy[i] - 4, "end"], [L + 4, hy[i] - 4, "start"], [w - R - 4, hy[i] + 12, "end"], [L + 4, hy[i] + 12, "start"]]))).join("");
  let dg = "";
  if (diag) { const a = Math.max(dx[0], dy[0]), b = Math.min(dx[1], dy[1]); dg = `<line class="w-mark" x1="${n1(X(a))}" y1="${n1(Y(a))}" x2="${n1(X(b))}" y2="${n1(Y(b))}"/>` + words("w-marktx", diag, put(diag, 5.3, [[X(b) - 6, Y(b) + 14, "end"], [X(a) + 26, Y(a) - 6, "start"]])); }
  const lab = P.slice().sort((a, b) => (pick?.has(b.id) ? 1 : 0) - (pick?.has(a.id) ? 1 : 0)).map(p => words("w-nm" + (pick?.has(p.id) ? " me" : ""), p.n, put(p.n, 5.9, [
    [p.px + 11, p.py + 4, "start"], [p.px - 11, p.py + 4, "end"], [p.px, p.py - 11, "middle"], [p.px, p.py + 20, "middle"], [p.px + 5, p.py + 20, "start"], [p.px - 5, p.py + 20, "end"], [p.px + 5, p.py - 11, "start"], [p.px - 5, p.py - 11, "end"],
    [p.px + 11, p.py + 12, "start"], [p.px + 11, p.py - 4, "start"], [p.px - 11, p.py + 12, "end"], [p.px - 11, p.py - 4, "end"]])));
  const marks = P.map(p => `<g class="w-pt${pick?.has(p.id) ? " me" : ""}" data-id="${p.id}" data-t="${esc(p.t)}"><circle cx="${n1(p.px)}" cy="${n1(p.py)}" r="11"/><text x="${n1(p.px)}" y="${n1(p.py + 5.5)}" text-anchor="middle">${p.flag}</text></g>`).join("");
  return `<svg class="w-svg w-scatter" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(ty + " against " + tx)}">${zone}${grid}${mk}${dg}${lab.join("")}${marks}
    <text class="w-axt" x="${w - R}" y="${h - 6}" text-anchor="end">${esc(tx)} →</text><text class="w-axt" x="4" y="13">↑ ${esc(ty)}</text></svg>`;
}

/* ------------------------------------------------------------ columns (one series, or up to four stacked) */
export function columns(w, { x, series, f, h = 150, label = "" }) {
  const n = x.length, pos = x.map((_, i) => series.reduce((a, s) => a + Math.max(0, s.v[i] || 0), 0)), neg = x.map((_, i) => series.reduce((a, s) => a + Math.min(0, s.v[i] || 0), 0));
  const hi = Math.max(0, ...pos) * 1.06 || 1, lo = Math.min(0, ...neg) * 1.12, tk = ticks(lo, hi, 3), lab = even(tk.map(v => f(v))), L = Math.max(...lab.map(t => t.length)) * 6 + 8, T = 6, B = 18;
  const bw = (w - L - 4) / n, Y = v => T + (hi - v) / (hi - lo) * (h - T - B), gap = bw > 7 ? 2 : bw > 4 ? 1 : 0.4;
  const grid = tk.map((v, i) => `<line class="w-grid${v === 0 ? " zero" : ""}" x1="${L}" x2="${w}" y1="${n1(Y(v))}" y2="${n1(Y(v))}"/><text class="w-ax" x="${L - 5}" y="${n1(Y(v) + 3.5)}" text-anchor="end">${esc(lab[i])}</text>`).join("");
  let bars = "";
  for (let i = 0; i < n; i++) {
    let up = 0, dn = 0;
    const t = `<b>${esc(short(x[i]))}</b>` + series.map((s, k) => `<span><i class="k s${k + 1}"></i>${esc(s.n)}<em>${s.v[i] == null ? "—" : esc(f(s.v[i]))}</em></span>`).join("");
    series.forEach((s, k) => {
      const v = s.v[i]; if (!v) return;
      const y0 = v > 0 ? up : dn, y1 = y0 + v; if (v > 0) up = y1; else dn = y1;
      const top = Y(Math.max(y0, y1)), ht = Math.max(0.6, Y(Math.min(y0, y1)) - top - (series.length > 1 ? 1 : 0));
      bars += `<rect class="w-col s${k + 1}" x="${n1(L + i * bw + gap / 2)}" y="${n1(top)}" width="${n1(Math.max(0.8, bw - gap))}" height="${n1(ht)}" rx="${bw > 8 && series.length === 1 ? 2 : 0}"/>`;
    });
    bars += `<rect class="w-hit" x="${n1(L + i * bw)}" y="${T}" width="${n1(bw)}" height="${h - T - B}" data-t="${esc(t)}"/>`;
  }
  const xs = [0, Math.floor((n - 1) / 2), n - 1].filter((v, i, a) => a.indexOf(v) === i);
  const xl = xs.map((i, k) => `<text class="w-ax" x="${n1(k === 0 ? L : k === xs.length - 1 ? w : L + (i + 0.5) * bw)}" y="${h - 4}" text-anchor="${k === 0 ? "start" : k === xs.length - 1 ? "end" : "middle"}">${esc(short(x[i]))}</text>`).join("");
  return `<svg class="w-svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(label)}">${grid}${bars}${xl}</svg>`;
}
export const legend = series => series.length < 2 ? "" : `<div class="w-lg">${series.map((s, k) => `<span><i class="k s${k + 1}"></i>${esc(s.n)}</span>`).join("")}</div>`;

/* ------------------------------------------------------------ ranked and two-sided bars (HTML, so names never clip a drawing) */
/** rows: [{k, v, lab, t, href, cls}] · two = bars leave a middle line both ways */
export function bars(rows, { two = false, cls = "" } = {}) {
  const top = Math.max(...rows.map(r => Math.abs(r.v ?? 0)), 1e-9);
  return `<div class="w-bars ${two ? "two" : ""} ${cls}">${rows.map(r => {
    const p = Math.abs(r.v ?? 0) / top * 100, tag = r.href ? "a" : "div";
    const fill = r.v == null ? "" : `<i class="${r.cls || (two ? (r.v < 0 ? "neg" : "pos") : "s1")}" style="${two ? (r.v < 0 ? `right:50%;width:${n1(p / 2)}%` : `left:50%;width:${n1(p / 2)}%`) : `left:0;width:${n1(p)}%`}"></i>`;
    return `<${tag} class="w-br${r.me ? " me" : ""}"${r.href ? ` href="${r.href}"` : ""}${r.t ? ` data-t="${esc(r.t)}"` : ""}><span class="n">${r.k}</span><span class="tr">${fill}</span><span class="v">${esc(r.lab)}</span></${tag}>`;
  }).join("")}</div>`;
}

/* one bar cut into shares: [{k, v, c, t}] */
export function mix(parts, f) {
  const tot = parts.reduce((a, p) => a + Math.max(0, p.v), 0) || 1;
  return `<div class="w-mix">${parts.filter(p => p.v >= 0.05).map(p => `<i class="${p.c}" style="flex:${n1(p.v / tot * 1000)} 1 0" data-t="<b>${esc(p.k)}</b>${esc(f(p.v))}"></i>`).join("")}</div>
    <div class="w-lg">${parts.filter(p => p.v >= 0.05).map(p => `<span><i class="k ${p.c}"></i>${esc(p.k)} <b>${esc(f(p.v))}</b></span>`).join("")}</div>`;
}

/* where a reading sits against its line: now (filled), a year ago (ring), a normal year's move (whisker), the bad side shaded */
export function gauge(w, { now, was, line, worse, move, f, h = 30 }) {
  const span = Math.max(Math.abs(now - line), Math.abs((was ?? now) - line), move || 0) * 1.25 || 1, lo = line - span, hi = line + span, X = v => 6 + (clamp(v, [lo, hi]) - lo) / (hi - lo) * (w - 12), y = 11;
  const bad = worse > 0 ? [X(line), w - 1] : [1, X(line)], side = (now - line) * worse > 0;
  return `<svg class="w-svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><rect class="w-track" x="1" y="${y - 3}" width="${w - 2}" height="6" rx="3"/><rect class="w-badtrack" x="${n1(bad[0])}" y="${y - 3}" width="${n1(Math.max(0, bad[1] - bad[0]))}" height="6" rx="3"/>
    ${move ? `<line class="w-whisk" x1="${n1(X(now - move))}" x2="${n1(X(now + move))}" y1="${y}" y2="${y}"/>` : ""}<line class="w-mark" x1="${n1(X(line))}" x2="${n1(X(line))}" y1="2" y2="${y + 8}"/><text class="w-marktx" x="${n1(X(line))}" y="${h - 1}" text-anchor="middle">${esc(f(line))}</text>
    ${was == null ? "" : `<circle class="w-ring" cx="${n1(X(was))}" cy="${y}" r="4"/>`}<circle class="w-d st-${side ? "bad" : "good"} me" cx="${n1(X(now))}" cy="${y}" r="5.4"/></svg>`;
}

/* a country cut into its regions, shaded in five steps */
export function outline(w, { map, i, f, name }) {
  const v = map.shapes.map(s => s.v[i]).filter(x => x != null).sort((a, b) => a - b), q = p => v[Math.min(v.length - 1, Math.floor(p * v.length))], cut = [q(0.2), q(0.4), q(0.6), q(0.8)];
  const h = Math.round(Math.min(w * map.h / map.w, 470)), step = x => x == null ? "x" : cut.filter(c => x >= c).length;
  return `<svg class="w-svg w-map" width="${w}" height="${h}" viewBox="0 0 ${map.w} ${map.h}" role="img" aria-label="${esc(name)}">${map.shapes.map(s => `<path class="q${step(s.v[i])}" d="${s.d}" data-t="<b>${esc(s.n)}</b>${s.v[i] == null ? "too few residents" : esc(f(s.v[i]))}"/>`).join("")}</svg>
    <div class="w-ramp"><span>${esc(f(v[0]))}</span>${[0, 1, 2, 3, 4].map(k => `<i class="q${k}"></i>`).join("")}<span>${esc(f(v.at(-1)))}</span></div>`;
}
