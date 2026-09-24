/* charts.js — dependency-free SVG chart primitives for the SG Nation Tracker.
   Every chart is a pure function (container, data, opts) -> void. Theme via CSS vars. */
const NS = "http://www.w3.org/2000/svg";
const PAL = ["#ef3340","#39a0ed","#f0a832","#38c793","#a78bfa","#f472b6","#22d3ee","#facc15","#94a3b8","#fb7185","#4ade80","#818cf8"];

/* The categorical palette is tuned for a dark ground. On a light ground the same hues sit too pale
   against white, so every series colour is darkened at draw time. Builders keep passing one hex and
   both themes stay legible. */
let _light = null, _lightAt = -1e9;
function isLight() {
  const t = performance.now();
  if (_light === null || t - _lightAt > 400) {
    _light = getComputedStyle(document.documentElement).getPropertyValue("--is-light").trim() === "1";
    _lightAt = t;
  }
  return _light;
}
export function themeChanged() { _light = null; }
export function tint(c) {
  if (!isLight() || typeof c !== "string" || c[0] !== "#") return c;
  let h = c.slice(1);
  if (h.length === 3) h = [...h].map(x => x + x).join("");
  if (h.length !== 6) return c;
  const f = 0.74;
  return "#" + [0, 2, 4].map(i => Math.round(parseInt(h.slice(i, i + 2), 16) * f)
    .toString(16).padStart(2, "0")).join("");
}

export const fmt = {
  n(v, d = 1) { if (v == null || v === "") return "—";
    if (typeof v === "string" && isNaN(v)) return v;   // published qualifiers like "<10" survive
    if (isNaN(v)) return "—"; v = +v; const a = Math.abs(v);
    if (a >= 1e12) return (v / 1e12).toFixed(d) + "T"; if (a >= 1e9) return (v / 1e9).toFixed(d) + "B";
    if (a >= 1e6) return (v / 1e6).toFixed(d) + "M"; if (a >= 1e3) return (v / 1e3).toFixed(d) + "k";
    return a >= 100 ? v.toFixed(0) : v.toFixed(d); },
  money(v, d = 1, sym = "S$") { return v == null || isNaN(v) ? "—" : (v < 0 ? "−" + sym : sym) + fmt.n(Math.abs(v), d); },
  sgd(v, d = 1) { return fmt.money(v, d, "S$"); },
  pct(v, d = 1) { return v == null || isNaN(v) ? "—" : v.toFixed(d) + "%"; },
  int(v) { if (v == null || v === "") return "—";
    if (typeof v === "string" && isNaN(v)) return v;
    return isNaN(v) ? "—" : Math.round(+v).toLocaleString(); },
  sign(v, d = 1) { return v == null || isNaN(v) ? "—" : (v > 0 ? "+" : "") + v.toFixed(d); },
};
export const pal = i => tint(PAL[i % PAL.length]);

function el(tag, attrs = {}, parent = null) {
  const e = document.createElementNS(NS, tag);
  for (const k in attrs) if (attrs[k] != null) e.setAttribute(k, attrs[k]);
  if (parent) parent.appendChild(e);
  return e;
}
function svgRoot(c, w, h) {
  c.innerHTML = "";
  const s = el("svg", { viewBox: `0 0 ${w} ${h}`, class: "chart", preserveAspectRatio: "xMidYMid meet" }, c);
  return s;
}
function niceTicks(min, max, n = 5) {
  if (min === max) { min -= 1; max += 1; }
  const span = max - min, step0 = span / n, mag = Math.pow(10, Math.floor(Math.log10(step0)));
  const norm = step0 / mag, step = mag * (norm >= 5 ? 10 : norm >= 2 ? 5 : norm >= 1 ? 2 : 1);
  const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step, out = [];
  for (let v = lo; v <= hi + step / 2; v += step) out.push(+v.toFixed(10));
  return out;
}
/* Axis ticks must read as distinct numbers: 0.3 / 0.4 / 0.5 / 0.5 is what a one-decimal formatter
   makes of a 0.45 step. Each formatter takes an optional decimals argument; raise it until unique. */
function tickFmt(ticks, f) {
  const uniq = g => new Set(ticks.map(v => g(v))).size === ticks.length;
  if (uniq(f)) return f;
  for (let d = 1; d <= 3; d++) { const g = v => f(v, d); if (uniq(g)) return g; }
  return f;
}
function tip(container) {
  let t = container.querySelector(".ctip");
  if (!t) { t = document.createElement("div"); t.className = "ctip"; container.appendChild(t); }
  return t;
}

/* ---------- line / area (multi-series, categorical x) ---------- */
export function lineChart(container, opts) {
  const { labels = [], series = [], height = 260, yFmt = fmt.n, area = false,
          yLabel = "", zeroLine = true, xEvery = null } = opts;
  const W = 900, H = height, m = { t: 14, r: 14, b: 26, l: 54 };
  const s = svgRoot(container, W, H);
  const vals = series.flatMap(d => d.values).filter(v => v != null && !isNaN(v));
  if (!vals.length || !labels.length) { el("text", { x: W / 2, y: H / 2, class: "c-empty", "text-anchor": "middle" }, s).textContent = "no data"; return; }
  let min = Math.min(...vals), max = Math.max(...vals);
  if (zeroLine && min > 0) min = 0; if (zeroLine && max < 0) max = 0;
  const ticks = niceTicks(min, max, 5); min = ticks[0]; max = ticks[ticks.length - 1];
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const X = i => m.l + (labels.length === 1 ? iw / 2 : (i / (labels.length - 1)) * iw);
  const Y = v => m.t + ih - ((v - min) / (max - min || 1)) * ih;
  const yf = tickFmt(ticks, yFmt);
  ticks.forEach(v => {
    el("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), class: v === 0 ? "c-zero" : "c-grid" }, s);
    el("text", { x: m.l - 7, y: Y(v) + 3.5, class: "c-ax", "text-anchor": "end" }, s).textContent = yf(v);
  });
  const step = xEvery || Math.max(1, Math.ceil(labels.length / 12));
  labels.forEach((L, i) => { if (i % step === 0 || i === labels.length - 1)
    el("text", { x: X(i), y: H - 8, class: "c-ax", "text-anchor": "middle" }, s).textContent = L; });
  series.forEach((d, si) => {
    const col = tint(d.color) || pal(si);
    const pts = d.values.map((v, i) => v == null || isNaN(v) ? null : [X(i), Y(v)]);
    let path = "", started = false;
    pts.forEach(p => { if (!p) { started = false; return; } path += (started ? "L" : "M") + p[0].toFixed(1) + " " + p[1].toFixed(1) + " "; started = true; });
    if (area) {
      const fp = pts.filter(Boolean);
      if (fp.length) el("path", { d: `M${fp[0][0]} ${Y(Math.max(min,0))} ` + fp.map(p => `L${p[0]} ${p[1]}`).join(" ") + ` L${fp[fp.length-1][0]} ${Y(Math.max(min,0))} Z`, fill: col, opacity: isLight() ? 0.12 : 0.14 }, s);
    }
    el("path", { d: path, fill: "none", stroke: col, "stroke-width": d.width || 2, "stroke-linejoin": "round", "stroke-linecap": "round", "stroke-dasharray": d.dash || null }, s);
    const last = pts.filter(Boolean).pop();
    if (last) el("circle", { cx: last[0], cy: last[1], r: 3, fill: col }, s);
  });
  if (yLabel) el("text", { x: m.l, y: 10, class: "c-ax" }, s).textContent = yLabel;
  // hover
  const t = tip(container), hl = el("line", { class: "c-hl", y1: m.t, y2: m.t + ih, opacity: 0 }, s);
  s.addEventListener("mousemove", ev => {
    const r = s.getBoundingClientRect(), px = (ev.clientX - r.left) / r.width * W;
    let i = Math.round((px - m.l) / (iw / Math.max(1, labels.length - 1)));
    i = Math.max(0, Math.min(labels.length - 1, i));
    hl.setAttribute("x1", X(i)); hl.setAttribute("x2", X(i)); hl.setAttribute("opacity", 1);
    t.style.display = "block"; t.style.left = Math.min(container.clientWidth - 180, ev.offsetX + 14) + "px"; t.style.top = (ev.offsetY - 8) + "px";
    t.innerHTML = `<b>${labels[i]}</b>` + series.map((d, si) =>
      `<div><i style="background:${tint(d.color) || pal(si)}"></i>${d.name}<span>${yFmt(d.values[i])}</span></div>`).join("");
  });
  s.addEventListener("mouseleave", () => { t.style.display = "none"; hl.setAttribute("opacity", 0); });
  if (series.length > 1) legend(container, series.map((d, i) => ({ name: d.name, color: tint(d.color) || pal(i) })));
}

/* ---------- stacked / grouped bars ---------- */
export function barChart(container, opts) {
  const { labels = [], series = [], height = 280, yFmt = fmt.n, stacked = true, xEvery = null } = opts;
  const W = 900, H = height, m = { t: 14, r: 14, b: 30, l: 56 };
  const s = svgRoot(container, W, H);
  if (!labels.length || !series.length) { el("text", { x: W/2, y: H/2, class: "c-empty", "text-anchor": "middle" }, s).textContent = "no data"; return; }
  let max = 0, min = 0;
  labels.forEach((_, i) => { let pos = 0, neg = 0;
    series.forEach(d => { const v = d.values[i] || 0; if (stacked) { v >= 0 ? pos += v : neg += v; } else { max = Math.max(max, v); min = Math.min(min, v); } });
    if (stacked) { max = Math.max(max, pos); min = Math.min(min, neg); } });
  const ticks = niceTicks(min, max, 5); min = ticks[0]; max = ticks[ticks.length - 1];
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const bw = iw / labels.length, Y = v => m.t + ih - ((v - min) / (max - min || 1)) * ih;
  const yf = tickFmt(ticks, yFmt);
  ticks.forEach(v => { el("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), class: v === 0 ? "c-zero" : "c-grid" }, s);
    el("text", { x: m.l - 7, y: Y(v) + 3.5, class: "c-ax", "text-anchor": "end" }, s).textContent = yf(v); });
  const t = tip(container);
  labels.forEach((L, i) => {
    let pos = 0, neg = 0;
    const gx = m.l + i * bw, inner = bw * 0.72, x0 = gx + bw * 0.14;
    series.forEach((d, si) => {
      const v = d.values[i]; if (v == null || isNaN(v)) return;
      const col = tint(d.color) || pal(si);
      let x, w, y, h;
      if (stacked) { x = x0; w = inner; const base = v >= 0 ? pos : neg; y = Y(Math.max(base + v, base)); h = Math.abs(Y(base + v) - Y(base)); v >= 0 ? pos += v : neg += v; }
      else { w = inner / series.length; x = x0 + si * w; y = Y(Math.max(v, 0)); h = Math.abs(Y(v) - Y(0)); }
      const r = el("rect", { x: x.toFixed(1), y: y.toFixed(1), width: Math.max(0.5, w - (stacked ? 0 : 1)).toFixed(1), height: Math.max(0.4, h).toFixed(1), fill: col, class: "c-bar" }, s);
      r.addEventListener("mousemove", ev => { t.style.display = "block"; t.style.left = Math.min(container.clientWidth - 190, ev.offsetX + 14) + "px"; t.style.top = (ev.offsetY - 8) + "px";
        t.innerHTML = `<b>${L}</b><div><i style="background:${col}"></i>${d.name}<span>${yFmt(v)}</span></div>`; });
      r.addEventListener("mouseleave", () => t.style.display = "none");
    });
    const step = xEvery || Math.max(1, Math.ceil(labels.length / 14));
    if (i % step === 0 || i === labels.length - 1)
      el("text", { x: gx + bw / 2, y: H - 9, class: "c-ax", "text-anchor": "middle" }, s).textContent = L;
  });
  if (series.length > 1) legend(container, series.map((d, i) => ({ name: d.name, color: tint(d.color) || pal(i) })));
}

/* ---------- waterfall (bridge) ---------- */
export function waterfall(container, items, opts = {}) {
  const { height = 300, yFmt = fmt.n } = opts;
  const W = 900, H = height, m = { t: 16, r: 14, b: 46, l: 60 };
  const s = svgRoot(container, W, H);
  if (!items.length) return;
  let run = 0, min = 0, max = 0; const steps = [];
  items.forEach(it => { if (it.total) { steps.push({ ...it, from: 0, to: it.value }); run = it.value; }
    else { steps.push({ ...it, from: run, to: run + it.value }); run += it.value; }
    min = Math.min(min, run); max = Math.max(max, run); });
  const ticks = niceTicks(min, max, 5); const lo = ticks[0], hi = ticks[ticks.length - 1];
  const iw = W - m.l - m.r, ih = H - m.t - m.b, bw = iw / steps.length;
  const Y = v => m.t + ih - ((v - lo) / (hi - lo || 1)) * ih;
  const yf = tickFmt(ticks, yFmt);
  ticks.forEach(v => { el("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), class: v === 0 ? "c-zero" : "c-grid" }, s);
    el("text", { x: m.l - 7, y: Y(v) + 3.5, class: "c-ax", "text-anchor": "end" }, s).textContent = yf(v); });
  steps.forEach((st, i) => {
    const x = m.l + i * bw + bw * 0.18, w = bw * 0.64;
    const col = st.total ? "var(--accent)" : tint((st.to - st.from) >= 0 ? "#38c793" : "#e5484d");
    el("rect", { x: x.toFixed(1), y: Y(Math.max(st.from, st.to)).toFixed(1), width: w.toFixed(1),
      height: Math.max(1, Math.abs(Y(st.to) - Y(st.from))).toFixed(1), fill: col, opacity: 0.9 }, s);
    el("text", { x: x + w / 2, y: Y(Math.max(st.from, st.to)) - 5, class: "c-val", "text-anchor": "middle" }, s)
      .textContent = (st.total ? "" : (st.value >= 0 ? "+" : "")) + yFmt(st.value);
    const lab = el("text", { x: x + w / 2, y: H - 26, class: "c-ax", "text-anchor": "middle" }, s);
    String(st.label).split(" ").slice(0, 3).forEach((word, k) =>
      el("tspan", { x: x + w / 2, dy: k ? 11 : 0 }, lab).textContent = word);
  });
}

/* ---------- donut ---------- */
export function donut(container, items, opts = {}) {
  const { height = 240, valFmt = fmt.n } = opts;
  const W = 260, H = height, R = 92, r0 = 56, cx = W / 2, cy = H / 2;
  const s = svgRoot(container, W, H);
  const tot = items.reduce((a, b) => a + (b.value || 0), 0) || 1;
  let a0 = -Math.PI / 2; const t = tip(container);
  items.forEach((it, i) => {
    const a1 = a0 + (it.value / tot) * Math.PI * 2, big = (a1 - a0) > Math.PI ? 1 : 0;
    const p = (r, a) => [cx + r * Math.cos(a), cy + r * Math.sin(a)];
    const [x0, y0] = p(R, a0), [x1, y1] = p(R, a1), [x2, y2] = p(r0, a1), [x3, y3] = p(r0, a0);
    const path = el("path", { d: `M${x0} ${y0} A${R} ${R} 0 ${big} 1 ${x1} ${y1} L${x2} ${y2} A${r0} ${r0} 0 ${big} 0 ${x3} ${y3} Z`,
      fill: tint(it.color) || pal(i), class: "c-arc" }, s);
    path.addEventListener("mousemove", ev => { t.style.display = "block"; t.style.left = (ev.offsetX + 12) + "px"; t.style.top = (ev.offsetY - 6) + "px";
      t.innerHTML = `<b>${it.name}</b><div><span>${valFmt(it.value)} · ${(it.value / tot * 100).toFixed(1)}%</span></div>`; });
    path.addEventListener("mouseleave", () => t.style.display = "none");
    a0 = a1;
  });
  if (opts.center) { el("text", { x: cx, y: cy - 2, class: "c-donut-v", "text-anchor": "middle" }, s).textContent = opts.center;
    if (opts.centerSub) el("text", { x: cx, y: cy + 16, class: "c-ax", "text-anchor": "middle" }, s).textContent = opts.centerSub; }
}

/* ---------- sparkline (returns an SVG string for tables) ---------- */
export function spark(values, w = 76, h = 20, color = "#39a0ed") {
  const v = values.filter(x => x != null && !isNaN(x)); if (v.length < 2) return "";
  const mn = Math.min(...v), mx = Math.max(...v), sp = (mx - mn) || 1;
  const pts = v.map((x, i) => `${(i / (v.length - 1) * (w - 2) + 1).toFixed(1)},${(h - 1 - (x - mn) / sp * (h - 2)).toFixed(1)}`).join(" ");
  const up = v[v.length - 1] >= v[0];
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}"><polyline points="${pts}" fill="none" stroke="${tint(up ? "#38c793" : "#e5484d")}" stroke-width="1.4"/></svg>`;
}

export function legend(container, items) {
  const d = document.createElement("div"); d.className = "legend";
  d.innerHTML = items.map(i => `<span><i style="background:${i.color}"></i>${i.name}</span>`).join("");
  container.appendChild(d);
}

/* ---------- horizontal ranked bars ---------- */
export function rankBars(container, items, opts = {}) {
  const { valFmt = fmt.n, height = null, colorBy = null } = opts;
  const max = Math.max(...items.map(i => Math.abs(i.value || 0)), 1);
  const d = document.createElement("div"); d.className = "rankbars";
  d.innerHTML = items.map((i, k) => {
    const w = Math.abs(i.value || 0) / max * 100, col = tint(i.color) || (colorBy ? colorBy(i) : pal(k));
    return `<div class="rb" title="${i.name}"><span class="rb-n">${i.name}</span>
      <span class="rb-t"><span class="rb-f" style="width:${w}%;background:${col}"></span></span>
      <span class="rb-v">${valFmt(i.value)}</span></div>`;
  }).join("");
  if (height) d.style.maxHeight = height + "px";
  container.innerHTML = ""; container.appendChild(d);
}

/* ---------- scatter (numeric x and y, one or more groups, optional OLS fit) ----------
   series: [{name, color, points:[{x, y, label}]}]. A fit line is drawn per series when opts.fit
   is true and the series has 3+ points; the legend then carries Pearson r and n so the reader
   sees how much of the cloud the line explains. */
export function scatterChart(container, opts) {
  const { series = [], height = 300, xFmt = fmt.n, yFmt = fmt.n, xLabel = "", yLabel = "", fit = false,
          xZero = false, yZero = false } = opts;
  const W = 900, H = height, m = { t: 16, r: 16, b: 34, l: 56 };
  const s = svgRoot(container, W, H);
  const all = series.flatMap(d => d.points || []).filter(p => p && p.x != null && p.y != null && !isNaN(p.x) && !isNaN(p.y));
  if (!all.length) { el("text", { x: W / 2, y: H / 2, class: "c-empty", "text-anchor": "middle" }, s).textContent = "no data"; return; }
  let xmin = Math.min(...all.map(p => p.x)), xmax = Math.max(...all.map(p => p.x));
  let ymin = Math.min(...all.map(p => p.y)), ymax = Math.max(...all.map(p => p.y));
  if (xZero && xmin > 0) xmin = 0; if (yZero && ymin > 0) ymin = 0;
  const xt = niceTicks(xmin, xmax, 6), yt = niceTicks(ymin, ymax, 5);
  xmin = xt[0]; xmax = xt[xt.length - 1]; ymin = yt[0]; ymax = yt[yt.length - 1];
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const X = v => m.l + ((v - xmin) / (xmax - xmin || 1)) * iw;
  const Y = v => m.t + ih - ((v - ymin) / (ymax - ymin || 1)) * ih;
  const yf = tickFmt(yt, yFmt), xf = tickFmt(xt, xFmt);
  yt.forEach(v => { el("line", { x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v), class: "c-grid" }, s);
    el("text", { x: m.l - 7, y: Y(v) + 3.5, class: "c-ax", "text-anchor": "end" }, s).textContent = yf(v); });
  xt.forEach(v => { el("line", { y1: m.t, y2: m.t + ih, x1: X(v), x2: X(v), class: "c-grid" }, s);
    el("text", { x: X(v), y: H - 16, class: "c-ax", "text-anchor": "middle" }, s).textContent = xf(v); });
  if (xLabel) el("text", { x: W - m.r, y: H - 3, class: "c-ax", "text-anchor": "end" }, s).textContent = xLabel;
  if (yLabel) el("text", { x: m.l, y: 10, class: "c-ax" }, s).textContent = yLabel;
  const stats = [];
  series.forEach((d, si) => {
    const col = tint(d.color) || pal(si);
    const pts = (d.points || []).filter(p => p && p.x != null && p.y != null && !isNaN(p.x) && !isNaN(p.y));
    let r = null;
    if (fit && pts.length >= 3) {
      const n = pts.length, mx = pts.reduce((a, p) => a + p.x, 0) / n, my = pts.reduce((a, p) => a + p.y, 0) / n;
      let sxy = 0, sxx = 0, syy = 0;
      pts.forEach(p => { sxy += (p.x - mx) * (p.y - my); sxx += (p.x - mx) ** 2; syy += (p.y - my) ** 2; });
      if (sxx > 0 && syy > 0) {
        r = sxy / Math.sqrt(sxx * syy); const b = sxy / sxx, a = my - b * mx;
        const x0 = Math.min(...pts.map(p => p.x)), x1 = Math.max(...pts.map(p => p.x));
        el("line", { x1: X(x0), y1: Y(a + b * x0), x2: X(x1), y2: Y(a + b * x1), stroke: col, "stroke-width": 1.5,
                     "stroke-dasharray": "5 4", opacity: 0.8 }, s);
      }
    }
    stats.push({ name: d.name + (r == null ? "" : `  (r = ${r.toFixed(2)}, n = ${pts.length})`), color: col });
    pts.forEach(p => {
      const c = el("circle", { cx: X(p.x), cy: Y(p.y), r: 4.5, fill: col, opacity: 0.85, stroke: "var(--bg)", "stroke-width": 1 }, s);
      c.style.cursor = "default";
      c.addEventListener("mouseenter", ev => { const t = tip(container); t.style.display = "block";
        t.style.left = Math.min(container.clientWidth - 200, ev.offsetX + 14) + "px"; t.style.top = (ev.offsetY - 8) + "px";
        t.innerHTML = `<b>${p.label || d.name}</b><div><i style="background:${col}"></i>${xLabel || "x"}<span>${xFmt(p.x)}</span></div>` +
                      `<div><i style="background:${col}"></i>${yLabel || "y"}<span>${yFmt(p.y)}</span></div>`; });
      c.addEventListener("mouseleave", () => { tip(container).style.display = "none"; });
    });
  });
  if (series.length > 1 || fit) legend(container, stats);
}
