/* app.js — router + generic block renderer.
   Two halves since 2026-12-24. The light front (all countries, one country, compare, topic cards) is world.js. The older pages on
   Singapore and China are drawn here: every tab JSON follows the envelope in SPEC.md §7 and describes its own layout in `blocks`,
   so adding a page means writing a builder and a card (pipeline/world/build/zz_build_chapters.py), not touching this file. */
import { lineChart, barChart, waterfall, donut, rankBars, spark, fmt, pal, themeChanged, scatterChart } from "./charts.js?v=45";
import * as world from "./world.js?v=1";

/* ---------------------------------------------------------------- countries
   The two countries with older, deeper pages. Each has its own data tree, page list, map module and
   currency. Singapore keeps the original paths; others live under data/<cc>/. Page lists for
   non-Singapore countries come from data/<cc>/_tabs.json, written by that country's home builder,
   so adding a page there still means writing a builder, not touching this file. */
const COUNTRIES = {
  sg: { name: "Singapore", flag: "🇸🇬", base: "data/", currency: "S$", map: "./map.js?v=45", tabs: null },
  cn: { name: "China", flag: "🇨🇳", base: "data/cn/", currency: "CN¥", map: "./map_cn.js?v=45", tabs: null },
};
let country = "sg";
const cur = () => COUNTRIES[country].currency;
const MAPS = {};                      // loaded map modules by country
let mapMod = null;                    // the module that owns the live map, if any

const TABS_SG = [
  { id: "home",       label: "Home" },
  { id: "pnl",        label: "P&L" },
  { id: "balance",    label: "Balance Sheet" },
  { id: "ministries", label: "Ministries" },
  { id: "capex",      label: "Capex" },
  { id: "map",        label: "Map 3D", special: "map" },
  { id: "politics",   label: "Politics" },
  { id: "population", label: "Population" },
  { id: "health",     label: "Health" },
  { id: "education",  label: "Education" },
  { id: "income",     label: "Income" },
  { id: "housing",    label: "Housing" },
  { id: "transport",  label: "Transport" },
  { id: "portair",    label: "Port & Air" },
  { id: "defence",    label: "Defence" },
  { id: "money",      label: "MAS & Money" },
  { id: "economy",    label: "Economy" },
  { id: "resilience", label: "Resilience" },
  { id: "targets",    label: "Targets" },
  { id: "regions",    label: "Regions" },
  { id: "peers",      label: "Peers" },
];
COUNTRIES.sg.tabs = TABS_SG;
let TABS = TABS_SG;

const cache = new Map();
let current = null;                   // the older page on screen, or null while the light front is up
let front = null;                     // the light address on screen, or null while an older page is up
const redraw = () => { if (current) show(current); else if (front != null) showFront(front); };

/* ---------------------------------------------------------------- theme */
const THEMES = ["auto", "light", "dark"];
const ICON = { auto: "◐", light: "☀", dark: "☾" };
function readTheme() {
  try { const t = localStorage.getItem("sgnt-theme"); return THEMES.includes(t) ? t : "auto"; }
  catch { return "auto"; }
}
function applyTheme(t) {
  if (t === "auto") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = t;
  try { localStorage.setItem("sgnt-theme", t); } catch { /* private window */ }
  const i = document.getElementById("themeIcon"), l = document.getElementById("themeLabel");
  if (i) i.textContent = ICON[t];
  if (l) l.textContent = t;
  themeChanged();
}
function cycleTheme() {
  const next = THEMES[(THEMES.indexOf(readTheme()) + 1) % THEMES.length];
  applyTheme(next);
  if (current) redraw();              // older charts + map carry their colours in the drawing; the light front follows the CSS
}

async function load(id, cc = country) {
  const key = `${cc}/${id}`;
  if (cache.has(key)) return cache.get(key);
  try {
    const r = await fetch(`${COUNTRIES[cc].base}${id}.json?v=${Date.now()}`);
    if (!r.ok) throw new Error(r.status);
    const j = await r.json();
    cache.set(key, j);
    return j;
  } catch (e) { cache.set(key, null); return null; }
}

/* ---------------------------------------------------------------- basis
   Every money series on the platform is published nominal. Restating it in constant dollars, per
   head, or as a share of GDP is what turns a twenty-year line into a statement about the country,
   so the transform lives here and applies to every chart rather than being baked into 16 builders. */
let BASIS = null;                       // deflator / population / GDP tables
const BASES = {
  nominal:  { label: "Nominal",              short: "nominal" },
  real:     { label: "Real (constant prices)", short: "real" },
  percap:   { label: "Per person",           short: "per person" },
  realpc:   { label: "Real, per person",     short: "real per person" },
  pctgdp:   { label: "% of GDP",             short: "% of GDP" },
};
function readBasis() {
  try { const b = localStorage.getItem("sgnt-basis"); return BASES[b] ? b : "nominal"; }
  catch { return "nominal"; }
}
const yearOf = t => { const m = String(t).match(/(19|20)\d{2}/); return m ? m[0] : null; };
/* Money is recognised by a currency token in the unit (S$, CN¥, US$, ¥, RMB, €, £); a bare "$" is
   not one, so "current international $" stays a plain number. The token found in a unit is the
   symbol used to format it, so one shell serves Singapore dollars and yuan alike. */
const CUR_RE = /(S\$|CN¥|US\$|HK\$|RMB|¥|€|£)/;
const symOf = unit => (String(unit || "").match(CUR_RE) || [])[1] || cur();
const isMoney = unit => CUR_RE.test(String(unit || ""));
const stripCur = unit => String(unit || "").trim().replace(CUR_RE, "").replace(/^\s+/, "");
/* A national aggregate (<sym>m / <sym>b) can be divided by population or GDP; a price, income or
   per-unit level cannot, though it can still be deflated. */
const isAgg = unit => isMoney(unit) && /^(m|mn|million|b|bn|billion)(\b|[^a-z]|$)/i.test(stripCur(unit));
/* Multiplier that turns a value in the block's unit into plain currency, so axis labels carry the
   right magnitude: 134,754 on a "S$m" chart is S$134.8 billion, not "S$134.8k". */
function moneyScale(unit) {
  if (!isMoney(unit)) return 0;
  const u = stripCur(unit).toLowerCase().replace(/\s+/g, "");
  if (/^(bn|b|billion)(\b|[^a-z]|$)/.test(u)) return 1e9;
  if (/^(mn|m|million)(\b|[^a-z]|$)/.test(u)) return 1e6;
  if (/^(k|thousand)(\b|[^a-z]|$)/.test(u)) return 1e3;
  return 1;
}
/* restate() expects millions; a <sym>b block is scaled in and, for constant prices, back out. */
function restateBlock(values, labels, mode, refYear, unit) {
  const k = /^(b|bn|billion)/i.test(stripCur(unit)) ? 1000 : 1;
  const r = restate(k === 1 ? values : values.map(v => v == null ? null : v * k), labels, mode, refYear);
  return (mode === "real" && k !== 1) ? r.map(v => v == null ? null : v / k) : r;
}
/* KPI tiles are pre-formatted strings, so restating them needs each tile's own year and unit. Only
   S$m / S$b aggregates are restated; a nominal YoY delta would mislead on a restated tile, so it is
   dropped. */
function restateKpis(items, mode, refYear) {
  if (mode === "nominal" || !BASIS) return { items, any: false };
  let any = false, fallback = false;
  const out = (items || []).map(k => {
    const m = isMoney(k.unit) ? stripCur(k.unit).match(/^(b|bn|m|mn)$/i) : null;
    const sym = symOf(k.unit);
    const v = parseFloat(String(k.value ?? "").replace(/,/g, ""));
    if (!m || isNaN(v)) return k;
    const inB = /^b/i.test(m[1]), inM = inB ? v * 1000 : v;
    // a tile dated FY2026 has no 2026 population or GDP yet; like a cross-section chart it uses the
    // latest year the basis tables cover, and the caption says so
    let y = yearOf(k.asof) || refYear;
    const covered = yy => BASIS.cpi?.[yy] && (mode === "real" || (BASIS.pop?.[yy] && BASIS.gdp?.[yy]));
    if (!covered(y) && covered(refYear)) { y = refYear; fallback = true; }
    const r = restate([inM], [y], mode, refYear)[0];
    if (r == null) return { ...k, delta: null, deltaNote: null };
    any = true;
    const base = { ...k, delta: null, deltaNote: null };
    if (mode === "pctgdp") return { ...base, value: r.toFixed(1), unit: "% of GDP" };
    if (mode === "percap" || mode === "realpc")
      return { ...base, value: Math.round(r).toLocaleString(), unit: `${sym}/person` + (mode === "realpc" ? ` (${BASIS.base_year} ${sym})` : "") };
    return { ...base, value: (inB ? r / 1000 : r).toFixed(1), unit: `${k.unit} (${BASIS.base_year} ${sym})` };
  });
  return { items: out, any, fallback };
}

/* S$ million in, restated series out. Returns null for any year the basis tables do not cover —
   a gap, never an interpolation. */
function restate(values, labels, mode, fallbackYear) {
  if (!BASIS || mode === "nominal") return values;
  const { cpi, pop, gdp, base_year: B } = BASIS;
  const cb = cpi[B];
  return values.map((v, i) => {
    if (v == null) return null;
    // a cross-section (x-axis = ministries, towns, flat types) carries no year in its labels, so
    // the tab's reference period stands in
    const y = yearOf(labels[i]) || fallbackYear;
    if (!y) return null;
    const c = cpi[y], p = pop[y], g = gdp[y];
    switch (mode) {
      case "real":   return c && cb ? v * cb / c : null;
      case "percap": return p ? v * 1e6 / p : null;
      case "realpc": return c && cb && p ? (v * cb / c) * 1e6 / p : null;
      case "pctgdp": return g ? v / g * 100 : null;
      default:       return v;
    }
  });
}
function restatedUnit(unit, mode) {
  if (mode === "nominal" || !BASIS) return unit;
  if (mode === "pctgdp") return "% of GDP";
  if (mode === "percap" || mode === "realpc") return `${symOf(unit)} per person`;
  return unit;                                   // real keeps S$m, just in constant dollars
}
function basisNote(mode, refYear, covYear) {
  if (mode === "nominal" || !BASIS) return "";
  const B = BASIS.base_year;
  const how = { real: `deflated to constant ${B} dollars by the all-items CPI`,
                percap: "divided by total population",
                realpc: `deflated to constant ${B} dollars and divided by total population`,
                pctgdp: "expressed as a share of nominal GDP" }[mode];
  const stale = refYear && covYear && refYear !== covYear && mode !== "real"
    ? ` Figures dated ${covYear} use ${refYear} population and GDP, the latest published.` : "";
  return `<span class="dim">Money series on this tab are ${how}.${stale} Derived here from official ` +
         `CPI, population and GDP series; years without all three are left blank.</span>`;
}

/* ------------------------------------------------------------ renderers */
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function fmtCell(v, kind) {
  if (v == null || v === "") return '<span class="dim">—</span>';
  switch (kind) {
    case "n":    return fmt.n(v);
    case "int":  return fmt.int(v);
    case "pct":  return fmt.pct(v);
    case "pct2": return fmt.pct(v, 2);
    case "sgd":  return fmt.sgd(v);
    case "d1":   return typeof v === "number" ? v.toFixed(1) : esc(v);
    case "d2":   return typeof v === "number" ? v.toFixed(2) : esc(v);
    case "signpct": return typeof v === "number"
      ? `<span class="${v >= 0 ? "pos" : "neg"}">${(v >= 0 ? "+" : "") + v.toFixed(1)}%</span>` : esc(v);
    case "sign": return typeof v === "number"
      ? `<span class="${v >= 0 ? "pos" : "neg"}">${(v >= 0 ? "+" : "") + fmt.n(v)}</span>` : esc(v);
    case "spark": return Array.isArray(v) ? spark(v) : "";
    case "tag":  return `<span class="tag ${esc(String(v).toLowerCase().replace(/[^a-z]/g, ""))}">${esc(v)}</span>`;
    case "html": return v;
    case "url":  return v ? `<a href="${esc(v)}" target="_blank" rel="noopener">src</a>` : "";
    default:     return esc(v);
  }
}

function tableHTML(b) {
  const kinds = b.fmt || b.cols.map(() => "s");
  // a column of long prose (named gaps, MAS decision text) must wrap, or the table scrolls sideways
  const wrapCol = b.cols.map((_, i) =>
    (kinds[i] === "s" || kinds[i] === "html") &&
    b.rows.some(r => typeof r[i] === "string" && r[i].length > 90));
  // a register of 150 rows buries whatever follows it: show the first 25 and offer the rest
  const LIM = 40, SHOW = 25, collapse = b.rows.length > LIM;
  const rows = b.rows.map((r, ri) => `<tr${collapse && ri >= SHOW ? ' class="hid"' : ""}>${r.map((c, i) =>
    `<td${wrapCol[i] ? ' class="wrap"' : ""}>${fmtCell(c, kinds[i])}</td>`).join("")}</tr>`).join("");
  return `<div class="tw"><table data-sortable><thead><tr>${
    b.cols.map((c, i) => `<th data-i="${i}" data-k="${kinds[i]}">${esc(c)}</th>`).join("")
  }</tr></thead><tbody>${rows}</tbody></table>${
    collapse ? `<button class="showall" type="button">Show all ${b.rows.length} rows</button>` : ""}</div>`;
}

function kpiHTML(items) {
  return `<div class="kpis">${items.map(k => {
    // A delta whose unit reads "% of X" is a share, not a change — no arrow, no up/down colour.
    const isShare = /\bof\b/.test(k.deltaUnit || "");
    // a change that rounds to zero is flat, not a fall
    const flat = !isShare && k.delta != null && Math.abs(k.delta) < Math.pow(10, -(k.deltaDp ?? 1)) / 2;
    const d = k.delta == null ? "" :
      `<div class="d ${isShare || flat ? "" : k.delta >= 0 ? (k.invert ? "dn" : "up") : (k.invert ? "up" : "dn")}">${
        (isShare ? "" : flat ? "→ " : k.delta >= 0 ? "▲ " : "▼ ") + Math.abs(k.delta).toFixed(k.deltaDp ?? 1) + (k.deltaUnit || "")}${
        k.deltaNote ? ` <span class="dim">${esc(k.deltaNote)}</span>` : ""}</div>`;
    // a long "as of" caption would run into the tile's label, so it drops below the value instead
    const longAsof = k.asof && (String(k.asof).length + String(k.label || "").length > 22);
    return `<div class="kpi">${k.asof && !longAsof ? `<span class="asof">${esc(k.asof)}</span>` : ""}
      <div class="k">${esc(k.label)}</div>
      <div class="v" ${k.color ? `style="color:${k.color}"` : ""}>${k.value == null ? "—" : esc(k.value)}${
        k.unit ? `<span style="font-size:12px;color:var(--muted)"> ${esc(k.unit)}</span>` : ""}</div>${d}${
        longAsof ? `<div class="asof long">${esc(k.asof)}</div>` : ""}</div>`;
  }).join("")}</div>`;
}

/* An older page opens on its verdict, its numbers and its first section. The other sections are one line each and are drawn when
   opened: the longest page held 27 charts, and most visits are for one of them. */
const openAll = v => { try { if (v === undefined) return localStorage.getItem("sgnt-sections") === "all"; localStorage.setItem("sgnt-sections", v ? "all" : "first"); } catch { /* private window */ } return false; };
const countOf = list => { const n = list.filter(b => b.type !== "table" && !["verdict", "kpis", "html"].includes(b.type)).length, t = list.filter(b => b.type === "table").length;
  return [n && `${n} chart${n > 1 ? "s" : ""}`, t && `${t} table${t > 1 ? "s" : ""}`].filter(Boolean).join(" · ") || "notes"; };
function section(host, b, list, open, draw) {
  const h = document.createElement("h2"), body = document.createElement("div"); h.className = "sec"; body.className = "w-body"; body.hidden = !open;
  h.innerHTML = `<button type="button" class="w-fold" aria-expanded="${open}" data-n="${countOf(list)}"><span class="car" aria-hidden="true">${open ? "▾" : "▸"}</span> ${esc(b.title)}</button>`;
  host.append(h, body);
  let drawn = false;
  const set = on => {
    body.hidden = !on; h.firstChild.setAttribute("aria-expanded", on); h.querySelector(".car").textContent = on ? "▾" : "▸";
    if (on && !drawn) { drawn = true; if (b.note) { const p = document.createElement("div"); p.className = "sub"; p.innerHTML = b.note; body.appendChild(p); } draw(body, list); wireSorting(body); }
  };
  if (open) set(true);
  h.firstChild.addEventListener("click", () => set(body.hidden));
  h._set = set;
}

function renderBlocks(host, doc) {
  host.innerHTML = "";
  const top = document.createElement("div"); top.className = "w-crumb"; host.appendChild(top);
  world.crumbs(top, country, current).then(() => {
    const folds = [...host.querySelectorAll("h2.sec")].filter(h => h._set); if (folds.length < 2) return;
    const b = document.createElement("button"), say = () => { b.textContent = openAll() ? "Fold sections" : `Open all ${folds.length} sections`; };
    b.type = "button"; b.className = "chip"; b.style.marginLeft = "auto"; say(); top.appendChild(b);
    b.addEventListener("click", () => { openAll(!openAll()); folds.forEach((h, i) => h._set(openAll() || i === 0)); say(); });
  }).catch(() => { top.remove(); });                     // the trail is a help, never a reason to lose the page
  const blocks = doc.blocks || [];
  // a cross-section's own year may run ahead of the statistics (FY2026 budget, 2025 population),
  // so fall back to the latest year the basis tables all cover
  const covYear = yearOf(doc.meta?.coverage?.end) || yearOf(doc.meta?.coverage?.start) || null;
  const refYear = (BASIS && covYear && BASIS.pop?.[covYear] && BASIS.gdp?.[covYear])
    ? covYear : (BASIS?.latest_common_year || covYear);
  // offer the basis control only where it means something: a tab with money time series
  const hasMoney = blocks.some(b => isMoney(b.unit) && ["line", "bar", "waterfall"].includes(b.type));
  if (hasMoney && BASIS) {
    const bar = document.createElement("div"); bar.className = "ctl basisbar";
    bar.innerHTML = `<span class="dim">Money series:</span>` + Object.entries(BASES)
      .map(([k, v]) => `<span class="chip ${readBasis() === k ? "on" : ""}" data-basis="${k}">${v.label}</span>`).join("")
      + `<span class="dim" style="margin-left:auto">constant prices are ${BASIS.base_year} ${cur()}</span>`;
    bar.addEventListener("click", e => {
      const c = e.target.closest("[data-basis]"); if (!c) return;
      try { localStorage.setItem("sgnt-basis", c.dataset.basis); } catch { /* private window */ }
      show(current);
    });
    host.appendChild(bar);
  }
  if (!blocks.length) { host.innerHTML = `<div class="err">No blocks in this dataset yet — run its builder.</div>`; return; }
  const cut = blocks.map((b, i) => b.type === "section" ? i : -1).filter(i => i >= 0);
  drawBlocks(host, blocks.slice(0, cut[0] ?? blocks.length));
  cut.forEach((at, n) => section(host, blocks[at], blocks.slice(at + 1, cut[n + 1] ?? blocks.length), n === 0 || openAll(), drawBlocks));

  function drawBlocks(host, list) {
  let grid = null;
  const flush = () => { grid = null; };
  for (const b of list) {
    if (b.type === "verdict") { flush(); const d = document.createElement("div"); d.className = "verdict";
      d.innerHTML = `<h1>${esc(b.title)}</h1><p>${b.text}</p>`; host.appendChild(d); continue; }
    if (b.type === "kpis") { flush();
      const km = readBasis(), rk = restateKpis(b.items, km, refYear);
      const d = document.createElement("div"); d.innerHTML = kpiHTML(rk.items); host.appendChild(d.firstElementChild);
      if (rk.any) { const c = document.createElement("div"); c.className = "basiscap";
        c.textContent = `Money tiles are shown ${BASES[km].short}` +
          (rk.fallback ? ` (tiles dated beyond ${refYear} use ${refYear} population and GDP, the latest published)` : "") +
          `; the verdict text stays nominal, and year-on-year deltas are hidden on restated tiles.`;
        host.appendChild(c); }
      continue; }
    if (b.type === "html") { flush(); const d = document.createElement("div"); d.className = b.class || ""; d.innerHTML = b.html; host.appendChild(d); continue; }

    // card-bearing blocks flow into a grid row
    const span = b.width || "g2";
    if (!grid || grid.dataset.w !== span) { grid = document.createElement("div"); grid.className = "grid " + span; grid.dataset.w = span; host.appendChild(grid); }
    const card = document.createElement("div"); card.className = "card"; grid.appendChild(card);
    if (b.title) card.insertAdjacentHTML("beforeend", `<h3>${esc(b.title)}</h3>`);
    if (b.note) card.insertAdjacentHTML("beforeend", `<div class="note">${b.note}</div>`);
    const box = document.createElement("div"); box.className = "chartbox"; card.appendChild(box);
    // restate money series if a basis other than nominal is selected
    let b2 = b, unit = b.unit;
    const picked = readBasis(), chartLike = ["line", "bar", "waterfall", "rank"].includes(b.type);
    // a S$ level (price, income, per-unit value) can be deflated but not divided by people or GDP
    const mode = picked === "nominal" || !isMoney(b.unit) ? "nominal"
               : isAgg(b.unit) ? picked
               : (picked === "real" || picked === "realpc") ? "real" : "nominal";
    const notRestated = chartLike && picked !== "nominal" && isMoney(b.unit) && mode !== picked;
    if (mode !== "nominal" && chartLike) {
      unit = restatedUnit(b.unit, mode);
      if (b.type === "rank") {
        const vals = restateBlock(b.items.map(it => it.value), b.items.map(it => it.name), mode, refYear, b.unit);
        b2 = vals.some(v => v != null)
          ? { ...b, unit, items: b.items.map((it, i) => ({ ...it, value: vals[i] })) }
          : b;
      } else if (b.type === "waterfall") {
        b2 = { ...b, unit };                       // a bridge is one period; only per-capita/GDP apply
        if (mode !== "real") {
          const yr = b.items.map(it => yearOf(it.label)).find(Boolean) || refYear;
          const vals = restateBlock(b.items.map(it => it.value), b.items.map(() => yr), mode, refYear, b.unit);
          if (vals.every(v => v != null)) b2.items = b.items.map((it, i) => ({ ...it, value: vals[i] }));
          else b2 = { ...b, unit: b.unit };
        }
      } else {
        b2 = { ...b, unit, series: b.series.map(sr => ({ ...sr, values: restateBlock(sr.values, b.labels, mode, refYear, b.unit) })) };
      }
    }
    const d = b2, restated = b2 !== b;
    try {
      switch (d.type) {
        case "line":  lineChart(box, { labels: d.labels, series: d.series, height: d.height || 250,
                        area: d.area, yFmt: pickFmt(d.unit), yLabel: d.unit, zeroLine: d.zero !== false, xEvery: d.xEvery }); break;
        case "bar":   barChart(box, { labels: d.labels, series: d.series, height: d.height || 260,
                        stacked: d.stacked !== false, yFmt: pickFmt(d.unit), xEvery: d.xEvery }); break;
        case "waterfall": waterfall(box, d.items, { height: d.height || 300, yFmt: pickFmt(d.unit) }); break;
        case "donut": { const wrap = document.createElement("div"); wrap.style.cssText = "display:flex;gap:14px;align-items:center;flex-wrap:wrap";
                        const dbox = document.createElement("div"); dbox.className = "chartbox"; wrap.appendChild(dbox);
                        const lg = document.createElement("div"); lg.style.cssText = "flex:1;min-width:150px"; wrap.appendChild(lg);
                        box.appendChild(wrap); donut(dbox, d.items, { height: d.height || 230, center: d.center, centerSub: d.centerSub, valFmt: pickFmt(d.unit) });
                        const tot = d.items.reduce((a, c) => a + (c.value || 0), 0) || 1;
                        lg.innerHTML = `<div class="legend" style="flex-direction:column;gap:4px">${d.items.map((it, i) =>
                          `<span><i style="background:${it.color || pal(i)}"></i>${esc(it.name)}<span style="margin-left:auto;padding-left:10px;font-family:var(--mono);color:var(--text)">${(it.value / tot * 100).toFixed(1)}%</span></span>`).join("")}</div>`;
                        break; }
        case "rank":  rankBars(box, d.items, { valFmt: pickFmt(d.unit), height: d.height }); break;
        case "scatter": scatterChart(box, { series: d.series, height: d.height || 300, fit: !!d.fit,
                        xLabel: d.xLabel, yLabel: d.yLabel, xFmt: pickFmt(d.xUnit), yFmt: pickFmt(d.yUnit),
                        xZero: !!d.xZero, yZero: !!d.yZero }); break;
        case "table": box.innerHTML = tableHTML(b); break;
        default:      box.innerHTML = `<div class="err">unknown block "${esc(d.type)}"</div>`;
      }
    } catch (e) { box.innerHTML = `<div class="err">render error: ${esc(e.message)}</div>`; }
    /* secondary views (Heat map · 3D · Curves, web/nation_views.js, 2026-10-23): the chart just drawn stays the primary view */
    if ((d.type === "line" || d.type === "bar") && !box.querySelector(".err")) window.NationViews?.block(box, d, { country, tab: current, fmt: pickFmt(d.unit) });
    const bn = restated ? basisNote(mode, refYear, covYear)
             : notRestated ? `<span class="dim">Not shown ${BASES[picked].short}: this series is a money level (a price, income or per-unit value), not a national aggregate${mode === "real" ? " — it is deflated only" : ""}.</span>` : "";
    if (b.foot || bn) card.insertAdjacentHTML("beforeend", `<div class="src">${b.foot || ""}${b.foot && bn ? " " : ""}${bn}</div>`);
  }
  }
  // provenance
  const m = doc.meta || {};
  if (m.sources?.length || m.notes?.length) {
    const d = document.createElement("div"); d.className = "src";
    d.innerHTML = (m.notes || []).map(n => `<div>${n}</div>`).join("") +
      `<div><b>Sources:</b> ` + (m.sources || []).map(s =>
        s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name || s.publisher || s.url)}</a>` : esc(s.name)).join(" · ") +
      (m.generated ? ` <span class="dim">· built ${esc(String(m.generated).slice(0, 16).replace("T", " "))} SGT</span>` : "") + `</div>`;
    host.appendChild(d);
  }
}

function pickFmt(unit) {
  if (!unit) return (v, d) => fmt.n(v, d ?? 1);
  const u = String(unit).toLowerCase();
  if (u.includes("%")) return (v, d) => fmt.pct(v, d ?? (Math.abs(v) < 10 ? 1 : 0));
  const sc = moneyScale(unit), sym = symOf(unit);
  if (sc) return (v, d) => fmt.money(v == null || isNaN(v) ? v : v * sc, d ?? 1, sym);
  return (v, d) => fmt.n(v, d ?? 1);
}

function wireSorting(host) {
  host.querySelectorAll(".showall").forEach(btn => btn.addEventListener("click", () => {
    btn.closest(".tw")?.querySelectorAll("tr.hid").forEach(r => r.classList.remove("hid")); btn.remove(); }));
  host.querySelectorAll("table[data-sortable] th").forEach(th => {
    th.addEventListener("click", () => {
      // sorting a collapsed table must not hide its top rows
      const tw = th.closest(".tw"); tw?.querySelectorAll("tr.hid").forEach(r => r.classList.remove("hid")); tw?.querySelector(".showall")?.remove();
      const tb = th.closest("table").tBodies[0], i = +th.dataset.i;
      const dir = th.dataset.dir === "asc" ? -1 : 1;
      th.closest("tr").querySelectorAll("th").forEach(o => delete o.dataset.dir);
      th.dataset.dir = dir === 1 ? "asc" : "desc";
      const rows = [...tb.rows];
      rows.sort((a, b) => {
        const A = a.cells[i]?.textContent.trim(), B = b.cells[i]?.textContent.trim();
        const na = parseFloat(A.replace(/[^0-9.\-]/g, "")), nb = parseFloat(B.replace(/[^0-9.\-]/g, ""));
        if (!isNaN(na) && !isNaN(nb)) return (na - nb) * dir;
        return A.localeCompare(B) * dir;
      });
      rows.forEach(r => tb.appendChild(r));
    });
  });
}

/* ------------------------------------------------------------ routing
   #all[/question][/view] · #c/<country>[/topic] · #compare/a,b,c        the light front (world.js)
   #pnl · #cn/pnl · #map                                                 older pages, addresses unchanged
   #sg/sources · #cn/sources                                             the older home pages: sources and known gaps
   nothing · #home                                                       all countries */
const hashFor = id => "#" + (id === "home" ? `${country}/sources` : country === "sg" ? id : `${country}/${id}`);
const hashText = () => { const h = location.hash.slice(1); try { return decodeURIComponent(h); } catch { return h; } };
function parseHash() {
  const h = hashText(), m = h.match(/^([a-z]{2})\/(.*)$/);
  let q = null;                       // also accept ?c=cn#tab, the form people type when they know the page but not the route
  try { q = new URLSearchParams(location.search).get("c"); } catch { /* no search */ }
  if (world.LITE.test(h)) return { light: h || (q ? `c/${q}` : "all") };
  const [cc, id] = m && COUNTRIES[m[1]] ? [m[1], m[2]] : [COUNTRIES[q] ? q : "sg", h];
  return { cc, id: id === "sources" ? "home" : id };
}
async function route() {
  const { light, cc, id } = parseHash();
  if (light != null) return showFront(light);
  if (!(await tabsFor(cc)).some(t => t.id === id)) return showFront("all");          // an address nobody knows
  if (cc !== country || current == null || !BASIS) await switchCountry(cc, id); else if (id !== current) await show(id);
}

/* the header around a page: tabs, picker, title, badge */
const NAV = [["all", "All countries"], ["compare", "Compare"], ["c/sg", "Singapore", "🇸🇬"], ["c/cn", "China", "🇨🇳"]];
function frame({ title, id = "", nav, badge }) {
  document.title = `Nation Tracker — ${title}`;
  const flag = id && document.querySelector(`#countrySel option[value="${id}"]`)?.dataset.flag;
  const tabs = id && !NAV.some(t => t[0] === "c/" + id) ? [...NAV, ["c/" + id, title, flag || ""]] : NAV;
  const n = document.getElementById("nav");
  n.innerHTML = tabs.map(([h, t, f]) => `<button type="button" data-go="#${h}" class="${h === nav ? "on" : ""}">${f ? `<span class="fl">${f}</span>` : ""}${esc(t)}</button>`).join("");
  n.dispatchEvent(new Event("scroll"));
  const cs = document.getElementById("countrySel"); if (cs) cs.value = id;
  const fb = document.getElementById("freshBadge"); if (fb && badge) { fb.textContent = badge; fb.className = "badge ok"; }
}
let asof = "";
async function showFront(h) {
  if (current === "map") destroyLiveMap();
  current = null; front = h;
  const main = document.getElementById("main");
  try { const p = await world.show(main, h); if (p) frame({ ...p, badge: asof }); }
  catch (e) { main.innerHTML = `<div class="err">Could not read the country files (${esc(e.message)}). Reload to try again.</div>`; }
}

/* the map engine weighs more than the rest of the site together, so it loads when a map opens and not before
   (deck.gl, 1.2 MB, loaded on every page until 2026-12-24 although no map used it: gone) */
const CDN = "https://unpkg.com/";
let engines = null;
function mapEngines() {
  if (window.maplibregl) return Promise.resolve();
  const script = src => new Promise((ok, no) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = () => no(new Error(`${src} did not load`)); document.head.appendChild(s); });
  if (!engines) {
    const css = document.createElement("link"); css.rel = "stylesheet"; css.href = CDN + "maplibre-gl@4.7.1/dist/maplibre-gl.css"; document.head.prepend(css);   // before styles.css, which restyles parts of it
    engines = script(CDN + "maplibre-gl@4.7.1/dist/maplibre-gl.js").catch(e => { engines = null; throw e; });
  }
  return engines;
}
async function mapModule() {
  await mapEngines();
  if (!MAPS[country]) MAPS[country] = await import(COUNTRIES[country].map);
  return MAPS[country];
}
function destroyLiveMap() { try { mapMod?.destroyMap(); } catch { /* already gone */ } mapMod = null; }

async function show(id) {
  if (current === "map" && id !== "map") destroyLiveMap();   // free the WebGL context on the way out
  current = id; front = null;
  const cc = country, main = document.getElementById("main"), gone = () => current !== id || country !== cc;   // the reader moved on while a file loaded
  world.leave(main);
  main.innerHTML = `<div class="loading">Loading ${esc(id)}…</div>`;
  history.replaceState(null, "", hashFor(id));

  const tab = TABS.find(t => t.id === id), page = { title: `${COUNTRIES[cc].name}: ${id === "home" ? "sources and gaps" : tab?.label || id}`, id: cc, nav: "c/" + cc };
  if (tab?.special === "map") {
    frame({ ...page, badge: asof });
    main.innerHTML = `<div class="w-crumb"></div><div id="w-map"><div class="loading">Loading the map engine…</div></div>`;
    world.crumbs(main.firstChild, cc, id).catch(() => {});
    const box = main.lastChild;
    try { const mod = await mapModule(); if (gone()) return; mapMod = mod; box.innerHTML = ""; await mod.initMap(box); }
    catch (e) { if (!gone()) box.innerHTML = `<div class="err">map module failed: ${esc(e.message)}</div>`; }
    return;
  }

  const doc = await load(id);
  if (gone()) return;
  frame({ ...page, badge: doc?.meta?.generated ? "built " + String(doc.meta.generated).slice(0, 10) : "" });
  if (!doc) {
    const c = COUNTRIES[country];
    main.innerHTML = `<div class="verdict"><h1>${esc(tab?.label || id)} — not built yet</h1>
      <p>No <code>web/${esc(c.base)}${esc(id)}.json</code> on disk. Run the pipeline stage that builds it:
      <code>./run_all.sh${country === "sg" ? "" : " --country " + country} --only ${esc(id)}</code>. This tab renders only from official sourced data — it never shows placeholders.</p></div>`;
    return;
  }
  renderBlocks(main, doc);
}

/* tabs for a country: Singapore's list is built in; others publish data/<cc>/_tabs.json */
async function tabsFor(cc) {
  if (COUNTRIES[cc].tabs) return COUNTRIES[cc].tabs;
  const t = await load("_tabs", cc);
  const list = Array.isArray(t?.tabs) ? t.tabs.filter(x => x && x.id && x.label) : [];
  if (!list.some(x => x.id === "home")) list.unshift({ id: "home", label: "Home" });
  COUNTRIES[cc].tabs = list;
  return list;
}

async function switchCountry(cc, id) {
  if (current === "map") destroyLiveMap();
  country = cc;
  document.documentElement.dataset.country = cc;
  TABS = await tabsFor(cc);
  BASIS = await load("_basis");
  current = null;
  await show(id);
}

async function boot() {
  applyTheme(readTheme());
  document.getElementById("themeBtn")?.addEventListener("click", cycleTheme);
  // follow the OS while in auto
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    if (readTheme() === "auto") { themeChanged(); if (current) redraw(); }
  });
  // a skin (skins.js, the button beside the theme button) re-tints the page: redraw as a theme switch does
  window.addEventListener("dash-skin-change", () => { themeChanged(); if (current) redraw(); });

  const nav = document.getElementById("nav");
  nav.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; if (location.hash === b.dataset.go) route(); else location.hash = b.dataset.go; });
  // the sticky table headings sit right under the page header, whatever its height
  const bar = document.querySelector("header"), measure = () => document.documentElement.style.setProperty("--hh", bar.offsetHeight + "px");
  if (bar) { measure(); new ResizeObserver(measure).observe(bar); }
  const cs = document.getElementById("countrySel");
  if (cs) cs.addEventListener("change", () => { location.hash = cs.value ? "#c/" + cs.value : "#all"; });
  try {
    const w = await world.countries();
    asof = "figures " + new Date(w.asof).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
    if (cs) cs.innerHTML = `<option value="">All countries</option>` + w.regions.map(r => `<optgroup label="${r}">${w.list.filter(c => c.region === r).map(c => `<option value="${c.id}" data-flag="${c.flag}">${c.flag} ${esc(c.name)}</option>`).join("")}</optgroup>`).join("");
    const sb = document.getElementById("srcBadge"); if (sb) sb.textContent = `${w.list.length} countries · ${w.measures} measures`;
  } catch { /* the older pages still open without the country files */ }
  // fade the right edge while more tabs sit off-screen (narrow viewports)
  const navMore = () => nav.classList.toggle("more", nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4);
  navMore(); window.addEventListener("resize", navMore); nav.addEventListener("scroll", navMore);

  await route();
}
window.addEventListener("hashchange", () => { route(); window.scrollTo(0, 0); });
boot();
