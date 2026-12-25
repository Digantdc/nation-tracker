/* world.js — the light front of the Nation Tracker: all countries, one page per country, compare, and the topic cards that lead
   into the older Singapore and China pages (those stay in app.js). Reads three small files under data/world/. Words come from
   those files or from the short tables below; nothing here is typed per country. */
import { esc, live, reset, wireHover, strip, tickrow, lines, scatter, columns, legend, bars, mix, gauge, outline } from "./world_charts.js?v=1";

/* ------------------------------------------------------------ data */
const J = {};
const get = f => (J[f] ??= fetch(`data/world/${f}.json`, { cache: "no-cache" }).then(r => { if (!r.ok) throw new Error(`${f}.json ${r.status}`); return r.json(); })
  .catch(e => { delete J[f]; throw e; }));
let W, H, K, BY, IDS;                                    // world, history, measures, country by id, ids in size order
async function base() {
  if (!W) { W = await get("world"); K = W.metrics; BY = Object.fromEntries(W.countries.map(c => [c.id, c])); IDS = W.countries.map(c => c.id); }
}
const mem = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem("sgnt-" + k)); localStorage.setItem("sgnt-" + k, JSON.stringify(v)); } catch { /* private window */ } return null; };

/* ------------------------------------------------------------ words and numbers */
const DIV = { gdp: 1e12, pop: 1e6, gdppc: 1e3, gdppc_usd: 1e3, output_worker: 1e3 };
const WORD = { good: "healthy", ok: "fine", watch: "watch", bad: "strain" };
const SRC = { tv: "TradingView", wdi: "World Bank", wgi: "World Bank governance indicators", calc: "worked out here from published figures" };
const MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const per = t => { const m = /^(\d{4})-(\d\d)/.exec(t || ""); return m ? `${MON[m[2] - 1]} ${m[1]}` : t || "latest"; };
const nth = n => n + (n % 100 > 10 && n % 100 < 14 ? "th" : ["th", "st", "nd", "rd"][n % 10] || "th");
/* the bare number, as a table prints it (dp: other decimals than the measure's own) */
function num(k, v, dp) {
  if (v == null) return "—";
  if (k === "energy" && v > 100) return "100+";
  const m = K[k], a = Math.abs(v / (DIV[k] || 1)), s = a.toFixed(dp ?? (m.d === 0 && a < 0.95 ? 1 : m.d)), nil = +s === 0;
  return (nil ? "" : v < 0 ? "−" : m.sign ? "+" : "") + s.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
}
/* the same with its currency sign and unit */
function txt(k, v, dp) {
  if (v == null) return "—";
  const m = K[k], s = num(k, v, dp);
  return s.replace(/^([−+]?)/, `$1${m.pre || ""}`).replace(/\+$/, "") + (k === "energy" && v > 100 ? "%+" : m.u);
}
/* one more decimal where rounding would hide which side of a line the number is on */
const exact = (k, v, line) => txt(k, v, v !== line && +num(k, v).replace(/[−+,]/g, "") === Math.abs(line) ? K[k].d + 1 : undefined);
const yard = (k, v) => txt(k, v).replace(/^\+/, "").replace(/\.0+(?!\d)/, "");             // a yardstick, without a needless ".0" or "+"
const v0 = (c, k) => c.m[k]?.[0] ?? null;
const vals = (k, set = W.countries) => set.map(c => v0(c, k)).filter(v => v != null).sort((a, b) => a - b);
const mid = a => a.length ? (a.length % 2 ? a[(a.length - 1) / 2] : (a[a.length / 2 - 1] + a[a.length / 2]) / 2) : null;
const rankTxt = (c, k) => c.rk[k] ? `${nth(c.rk[k])}${K[k].up ? "" : " highest"} of ${K[k].n}` : "";     // 1st = best where better is clear
/* a scale most countries fit on; the few beyond it sit on the edge */
function dom(k, wide = 2) {
  const a = vals(k), q = p => a[Math.round(p * (a.length - 1))], iqr = q(0.75) - q(0.25) || Math.abs(q(0.5)) || 1;
  let lo = Math.max(a[0], q(0.25) - wide * iqr), hi = Math.min(a.at(-1), q(0.75) + wide * iqr);
  for (const m of K[k].marks || []) { if (m.v > lo - iqr && m.v < hi + iqr) { lo = Math.min(lo, m.v); hi = Math.max(hi, m.v); } }
  const air = (hi - lo) * 0.03; return [lo - air, hi + air];
}
/* bands of a measure: public yardsticks where they exist, plain steps where they do not */
const NEUTRAL = {
  gdppc: () => { const u = v0(BY.us, "gdppc"); return [[null, u / 2, "under half the US"], [u / 2, u, "half to all of it"], [u, null, "above the US"]]; },
  catchup: () => { const u = v0(BY.us, "catchup"); return [[null, u, "slower than the US"], [u, null, "faster than the US"]]; },
  y10: () => [[null, 2], [2, 4], [4, 6], [6, null]], real10: () => [[null, 0, "below zero"], [0, 2], [2, null]],
  trade: () => [[null, 60], [60, 120], [120, null]], migr1000: () => [[null, 0, "people leave"], [0, 5], [5, null]],
};
function bands(k) {
  const edge = v => yard(k, v), cut = W.meta.cuts[k];
  const say = (lo, hi) => lo == null ? `under ${edge(hi)}` : hi == null ? `over ${edge(lo)}` : `${edge(lo).replace(/[^\d.]+$/, "")} to ${edge(hi)}`;
  return (cut || NEUTRAL[k]?.() || []).map(([lo, hi, w], i) => ({ lo, hi, st: cut ? w : "n" + i, w: cut ? WORD[w] : "", t: !cut && w ? w : say(lo, hi) }));
}
function bandOf(c, k) {
  const v = v0(c, k); if (v == null) return -1;
  const b = bands(k), fits = b.map((x, i) => i).filter(i => (b[i].lo == null || v >= b[i].lo) && (b[i].hi == null || v <= b[i].hi));
  return fits.find(i => b[i].st === c.st[k]) ?? fits.at(-1) ?? -1;
}
/* hover card for one number: "sg:debt" */
function tip(ref) {
  const [id, k] = ref.split(":"), c = BY[id], m = K[k]; if (!c || !m) return "";
  const cell = c.m[k]; if (!cell) return `<b>${c.flag} ${esc(c.name)}</b><div>${esc(m.l)}: not published</div>`;
  const src = id === "tw" && m.src === "wdi" ? "Taiwan's own statistics" : SRC[m.src] || "";
  return `<b>${c.flag} ${esc(c.name)}</b><div>${esc(m.l)}</div><div class="v">${esc(txt(k, cell[0]))}${c.st[k] ? ` <i class="k st-${c.st[k]}"></i>${WORD[c.st[k]]}` : ""}</div><div class="q">${esc(per(cell[1]))}${rankTxt(c, k) ? " · " + rankTxt(c, k) : ""}</div>${
    c.note[k] ? `<div class="nt">${esc(c.note[k].t)}</div>` : ""}<div class="q">Source: ${esc(src)}</div>`;
}
const flagged = c => `${c.flag} ${esc(c.short)}`;
const here = h => /^(localhost|127\.0\.0\.1)$/.test(location.hostname) ? { cockpit: "http://localhost:8799/", bonds: "http://localhost:8802/" }[h] : { cockpit: "/", bonds: "/bonds/" }[h];

/* ------------------------------------------------------------ the 30-country table: which measures, how they are headed */
const COLS = { income: ["gdppc", "catchup", "growth"], money: ["cpi", "y10", "real10"], state: ["debt", "budget", "drift"], world: ["ca", "trade", "fuelnet"], people: ["tfr", "age65", "migr1000"], staying: ["rnd", "law", "energy"] };
const HEAD = { gdppc: ["GDP / head", "$k"], catchup: ["10-yr gain", "% a yr"], growth: ["Growth now", "%"], cpi: ["Inflation", "%"], y10: ["10Y yield", "%"], real10: ["Real 10Y", "%"], debt: ["Debt", "% GDP"], budget: ["Budget", "% GDP"],
  drift: ["Debt drift", "pt a yr"], ca: ["Current account", "% GDP"], trade: ["Trade", "% GDP"], fuelnet: ["Net fuel", "% GDP"], tfr: ["Births", "/ woman"], age65: ["Aged 65+", "%"], migr1000: ["Migrants", "/ 1,000"], rnd: ["R&D", "% GDP"], law: ["Rule of law", "/ 100"], energy: ["Energy imports", "% use"] };
const DOWN = { income: -1, money: -1, state: 1, world: 1, people: 1, staying: -1 };      // the order that puts the counted countries first
const Q = k => W.questions.find(q => q.k === k);
const VIEWS = [["table", "Table"], ["picture", "Picture"], ["shock", "Shock test"], ["moves", "What changed"]];
const REGIONS = ["Asia-Pacific", "Europe", "Americas", "Middle East"];
const S = { q: "income", view: "table", sort: null, f: {}, region: null, kinds: [], pick: [] };

const picked = id => S.pick.includes(id);
function togglePick(id) {
  S.pick = picked(id) ? S.pick.filter(x => x !== id) : S.pick.length < 4 ? [...S.pick, id] : S.pick;
  mem("pick", S.pick);
}
const passes = c => (!S.region || c.region === S.region) && (!S.kinds.length || S.kinds.includes(c.kind.k)) &&
  Object.entries(S.f).every(([k, f]) => { const v = v0(c, k), d = DIV[k] || 1; return (!f.b?.length || f.b.includes(bandOf(c, k))) && (f.lo == null || (v != null && v / d >= f.lo)) && (f.hi == null || (v != null && v / d <= f.hi)); });
const shown = () => W.countries.filter(passes);
const order = (set, k, d) => set.slice().sort((a, b) => k === "name" ? d * a.name.localeCompare(b.name) : (v0(a, k) == null) - (v0(b, k) == null) || d * (v0(a, k) - v0(b, k)));
const counted = q => new Set(order(W.countries, Q(q).count.k, DOWN[q]).slice(0, Q(q).count.n).map(c => c.id));

/* ------------------------------------------------------------ ALL COUNTRIES */
let host = null;
function allPage(main, parts) {
  host = main;
  S.q = parts.find(p => COLS[p]) || S.q; S.view = parts.find(p => VIEWS.some(v => v[0] === p)) || "table";
  S.pick = (mem("pick") || []).filter(id => BY[id]).slice(0, 4);
  const bold = esc(W.meta.headline).replace(/\d+ of \d+|\d+(?= (?:run|import))/g, "<b>$&</b>");
  main.innerHTML = `<div class="w-top"><p class="w-head">${bold}</p><button class="w-i" data-guide type="button">ⓘ Guide</button></div>
    <div class="w-qs" id="w-qs"></div><div class="w-exs" id="w-ex"></div><div class="w-bar" id="w-bar"></div><div id="w-view"></div>`;
  drawAll();
}
function drawAll() { drawCards(); drawBar(); drawView(); }
const go = () => { history.replaceState(null, "", "#all/" + S.q + (S.view === "table" ? "" : "/" + S.view)); };

function drawCards() {
  const box = host.querySelector("#w-qs");
  box.innerHTML = W.questions.map(q => {
    const s = order(W.countries.filter(c => v0(c, q.count.k) != null), q.count.k, 1), a = s[0], z = s.at(-1);
    return `<button type="button" class="w-q${S.q === q.k ? " on" : ""}" data-q="${q.k}" aria-pressed="${S.q === q.k}"><span class="t">${esc(q.q)}</span>
      <span class="c"><b>${q.count.n}</b> of ${q.count.of} <em>${esc(q.count.t)}</em></span><span class="s"></span>
      <span class="e"><i>${a.flag} ${esc(txt(q.count.k, v0(a, q.count.k)))}</i><i>${esc(txt(q.count.k, v0(z, q.count.k)))} ${z.flag}</i></span></button>`;
  }).join("");
  box.querySelectorAll(".w-q").forEach(b => {
    const q = Q(b.dataset.q), k = q.count.k, hot = counted(q.k), us = v0(BY.us, "catchup");
    const pts = W.countries.filter(c => v0(c, k) != null).map(c => ({ id: c.id, v: v0(c, k), st: c.st[k] || (hot.has(c.id) ? "good" : "none"), t: tip(`${c.id}:${k}`) }));
    const marks = k === "catchup" ? [{ v: us, t: "US " + txt(k, us) }] : k === "energy" ? [{ v: 50, t: "half" }] : k === "cpi" ? [{ v: 3, t: "3%" }] : k === "ca" ? [{ v: 0, t: "balance" }] : K[k].marks;
    live(b.querySelector(".s"), w => strip(w, { pts, dom: dom(k), marks, pick: new Set(S.pick), r: 2.9, h: 58, label: K[k].l }));
  });
  drawExplain();
}

/* three info cards for the question in focus: what each measure says, and how many countries sit in each band (tap a band = filter) */
function drawExplain() {
  host.querySelector("#w-ex").innerHTML = COLS[S.q].map(k => {
    const b = bands(k), n = b.map((_, i) => W.countries.filter(c => bandOf(c, k) === i).length), m = K[k];
    return `<div class="w-ex"><p data-t="${esc(`<b>${esc(m.l)}</b><div>${esc(m.why || "")}</div>`)}"><b>${esc(m.l)}</b> ${esc(m.why || "")}</p><div class="w-bands">${b.map((x, i) => n[i] ? `<button type="button" class="st-${x.st}${S.f[k]?.b?.includes(i) ? " on" : ""}" style="flex:${n[i]} 1 0" data-band="${k}:${i}" aria-pressed="${!!S.f[k]?.b?.includes(i)}" data-t="${esc(`<b>${n[i]} countries · ${esc(x.t)}</b>${x.w ? `<div>${x.w}</div>` : ""}<div class="q">tap to show only these</div>`)}"><b>${n[i]}</b> ${esc(x.t)}</button>` : "").join("")}</div></div>`;
  }).join("");
}

function pills() {
  const out = Object.entries(S.f).flatMap(([k, f]) => {
    const b = bands(k), r = [];
    if (f.b?.length) r.push([k, "b", `${HEAD[k][0]}: ${f.b.map(i => b[i].t).join(" or ")}`]);
    if (f.lo != null || f.hi != null) r.push([k, "r", `${HEAD[k][0]}: ${f.lo ?? "…"} to ${f.hi ?? "…"} ${HEAD[k][1]}`]);
    return r;
  });
  if (S.kinds.length) out.push(["kind", "b", W.meta.kinds.filter(x => S.kinds.includes(x.k)).map(x => x.t).join(" or ")]);
  return out;
}
function drawBar() {
  const p = pills(), n = shown().length;
  host.querySelector("#w-bar").innerHTML = `<div class="w-chips">${VIEWS.map(([k, t]) => `<button type="button" class="chip${S.view === k ? " on" : ""}" data-view="${k}">${t}${k === "moves" ? ` <span class="q">${W.moves.length}</span>` : ""}</button>`).join("")}
    <span class="w-gap"></span>${REGIONS.map(r => `<button type="button" class="chip${S.region === r ? " on" : ""}" data-region="${r}">${r} <span class="q">${W.countries.filter(c => c.region === r).length}</span></button>`).join("")}
    <span class="w-gap"></span>${p.map(([k, w, t]) => `<button type="button" class="chip on" data-off="${k}:${w}" title="Remove this filter">${esc(t)} ✕</button>`).join("")}${p.length || S.region ? `<span class="w-n">${n} of ${W.countries.length}</span>` : ""}
    <span class="w-push"></span>${S.pick.length ? `<span class="w-n">${S.pick.map(id => BY[id].flag).join(" ")}</span>` : `<span class="w-n w-wide">Tick up to four countries to compare</span>`}
    ${S.pick.length > 1 ? `<a class="chip w-goc" href="#compare/${S.pick.join(",")}">Compare ${S.pick.length} →</a>` : ""}</div>`;
}
function drawView() {
  const box = host.querySelector("#w-view");
  ({ table: drawTable, picture: drawPicture, shock: drawShock, moves: drawMoves })[S.view](box);
}

function drawTable(box) {
  const base = Q(S.q).count.k, s = S.sort || { k: base, d: DOWN[S.q] }, rows = order(shown(), s.k, s.d), hot = s.k === base && s.d === DOWN[S.q] ? counted(S.q) : null;
  const D = Object.fromEntries(COLS[S.q].map(k => { const [a, b] = dom(k, 3); return [k, K[k].sign || a < 0 ? [Math.min(0, a), Math.max(0, b)] : [0, b]]; }));
  const last = hot ? rows.findLastIndex(c => hot.has(c.id)) : -1;
  const cell = (c, q, k, i) => {
    const v = v0(c, k), st = c.st[k], cls = `${i ? "" : "g "}${S.q === q ? "on " : ""}${st === "bad" || st === "good" ? "t-" + st : ""}`;
    let bar = "";
    if (S.q === q && v != null) { const [lo, hi] = D[k], X = x => (Math.min(hi, Math.max(lo, x)) - lo) / (hi - lo) * 100, z = X(0), x = X(v); bar = `<i class="b st-${st || "none"}" style="left:${Math.min(z, x).toFixed(1)}%;width:${Math.max(1.5, Math.abs(x - z)).toFixed(1)}%"></i>`; }
    return `<td class="${cls}" data-m="${c.id}:${k}">${num(k, v)}${c.note[k] ? "<sup>*</sup>" : ""}${bar}</td>`;
  };
  box.innerHTML = `<div class="w-tw"><table class="w-t"><thead><tr class="gh"><th class="nm" colspan="2"><span class="q">Sorted by ${esc(HEAD[s.k]?.[0].replace(/^(?=[A-Z][a-z])./, x => x.toLowerCase()) || { name: "name", gdp: "size of economy" }[s.k])}</span></th><th class="kd"></th>${W.questions.map(q => `<th colspan="3" class="g${S.q === q.k ? " on" : ""}"><button type="button" data-q="${q.k}">${esc(q.s)}</button></th>`).join("")}</tr>
    <tr class="ch"><th class="ck" title="Tick up to four to compare"></th><th class="nm"><button type="button" data-menu="name">Country <i>▾</i></button></th><th class="kd"><button type="button" data-menu="kind">Type <i>▾</i></button></th>${W.questions.flatMap(q => COLS[q.k].map((k, i) => `<th class="${i ? "" : "g "}${S.q === q.k ? "on" : ""}${s.k === k ? " so" : ""}"><button type="button" data-menu="${k}" title="${esc(K[k].l)} — sort or filter">${esc(HEAD[k][0])}<small>${HEAD[k][1]} <i>${s.k === k ? (s.d > 0 ? "▲" : "▼") : "▾"}</i></small></button></th>`)).join("")}</tr></thead>
    <tbody>${rows.map((c, i) => `<tr class="${picked(c.id) ? "pk " : ""}${i === last && i < rows.length - 1 ? "cut" : ""}"><td class="ck"><input type="checkbox" data-pick="${c.id}" aria-label="Compare ${esc(c.name)}"${picked(c.id) ? " checked" : S.pick.length > 3 ? " disabled" : ""}></td><td class="nm"><a href="#c/${c.id}">${flagged(c)}</a></td><td class="kd"><span class="w-kind" data-t="${esc(`<b>${esc(c.kind.t)}</b><div>${esc(c.kind.why)}</div>`)}">${esc(c.kind.t)}</span></td>${W.questions.map(q => COLS[q.k].map((k, j) => cell(c, q.k, k, j)).join("")).join("")}</tr>`).join("")
    || `<tr><td colspan="21" class="w-none">No country passes every filter. Remove one above.</td></tr>`}</tbody></table></div>
    <p class="w-foot"><i class="k st-good"></i>healthy <i class="k st-bad"></i>strain, against public yardsticks · the line marks where “${esc(Q(S.q).count.t)}” ends · click any column name to sort or filter · * has a note · figures ${per(W.meta.live_asof)}</p>`;
}

/* sort and filter, opened from a column name */
let pop = null;
function closeMenu() { pop?.remove(); pop = null; }
function openMenu(k, at) {
  const again = pop?.dataset.k === k; closeMenu(); if (again) return;
  pop = document.createElement("div"); pop.className = "w-menu"; pop.dataset.k = k;
  const row = (attr, on, dot, t, n) => `<label><input type="checkbox" ${attr}${on ? " checked" : ""}>${dot}<span>${esc(t)}</span><em>${n}</em></label>`;
  const sort = (a, b, kk) => `<div class="so"><button type="button" data-sort="${kk}:-1">${a}</button><button type="button" data-sort="${kk}:1">${b}</button></div>`;
  if (k === "name") pop.innerHTML = `<b>Country</b>${sort("Z → A", "A → Z", "name")}${sort("Biggest economy", "Smallest", "gdp")}`;
  else if (k === "kind") pop.innerHTML = `<b>Type of economy</b>${W.meta.kinds.map(x => row(`data-kind="${x.k}"`, S.kinds.includes(x.k), "", x.t, W.countries.filter(c => c.kind.k === x.k).length)).join("")}`;
  else {
    const f = S.f[k] || {};
    pop.innerHTML = `<b>${esc(K[k].l)}</b>${sort("High → low", "Low → high", k)}${bands(k).map((x, i) => row(`data-tick="${k}:${i}"`, f.b?.includes(i), `<i class="k st-${x.st}"></i>`, x.t, W.countries.filter(c => bandOf(c, k) === i).length)).join("")}
      <div class="mm"><input type="number" step="any" inputmode="decimal" placeholder="from" data-lo="${k}" value="${f.lo ?? ""}"><span>to</span><input type="number" step="any" inputmode="decimal" placeholder="to" data-hi="${k}" value="${f.hi ?? ""}"><span>${HEAD[k][1]}</span></div>`;
  }
  host.appendChild(pop);
  const a = at.getBoundingClientRect(), b = host.getBoundingClientRect(), w = pop.offsetWidth;
  pop.style.left = Math.max(4, Math.min(b.width - w - 4, a.left - b.left)) + "px"; pop.style.top = a.bottom - b.top + 4 + "px";
}
const setF = (k, part) => { const f = { ...S.f[k], ...part }; if (!f.b?.length) delete f.b; if (f.lo == null) delete f.lo; if (f.hi == null) delete f.hi; if (Object.keys(f).length) S.f[k] = f; else delete S.f[k]; };
const flip = (a = [], x) => a.includes(x) ? a.filter(y => y !== x) : [...a, x];

/* one picture per question: two measures, the public lines, and the groups they cut the world into */
const PIC = {
  income: { x: "gdppc", y: "catchup", mx: () => [{ v: v0(BY.us, "gdppc") / 2, t: "half the US" }], my: () => [{ v: v0(BY.us, "catchup"), t: "US pace" }],
    g: [["Lower income, catching up", "good", (x, y, u) => x < u.gdppc / 2 && y > u.catchup], ["Richer, and still growing faster than the US", "good", (x, y, u) => x >= u.gdppc / 2 && y > u.catchup], ["Richer, but growing no faster than the US", "watch", (x, y, u) => x >= u.gdppc / 2 && y <= u.catchup], ["Lower income, not catching up", "bad", (x, y, u) => x < u.gdppc / 2 && y <= u.catchup]] },
  money: { x: "cpi", y: "y10", diag: "yield = inflation", my: () => [], mx: () => [{ v: 3, t: "3%" }],
    g: [["Money is dear: over 2 points above inflation", "watch", (x, y) => y - x > 2], ["Lenders earn a little", "good", (x, y) => y - x <= 2 && y - x >= 0], ["Inflation eats the whole yield", "bad", (x, y) => y - x < 0]] },
  state: { x: "debt", y: "budget", mx: () => [{ v: 60, t: "60%" }, { v: 100, t: "100%" }], my: () => [{ v: -3, t: "EU limit −3%" }], bad: { x0: 60, y1: -3 },
    g: [["Owes a lot and still borrowing hard", "bad", (x, y) => x > 60 && y < -3], ["Owes a lot, gap under control", "watch", (x, y) => x > 60 && y >= -3], ["Owes little, but running it up", "watch", (x, y) => x <= 60 && y < -3], ["Owes little, gap small", "good", (x, y) => x <= 60 && y >= -3]] },
  world: { x: "fuelnet", y: "ca", mx: () => [{ v: 0, t: "fuel balance" }], my: () => [{ v: 0, t: "" }, { v: -4, t: "EU alert −4%" }], bad: { x1: 0, y1: 0 },
    g: [["Buys fuel and lives on foreign money", "bad", (x, y) => x < 0 && y < 0], ["Sells fuel, still spends more than it earns", "watch", (x, y) => x >= 0 && y < 0], ["Buys fuel, yet earns a surplus", "good", (x, y) => x < 0 && y >= 0], ["Sells fuel and earns a surplus", "good", (x, y) => x >= 0 && y >= 0]] },
  people: { x: "age65", y: "tfr", mx: () => [{ v: 14, t: "aged" }, { v: 20, t: "super-aged" }], my: () => [{ v: 2.1, t: "2.1 keeps size" }, { v: 1.3, t: "1.3" }], bad: { x0: 20, y1: 1.3 },
    g: [["Already old, and few births", "bad", (x, y) => x >= 20 && y < 1.3], ["Already old, births above 1.3", "watch", (x, y) => x >= 20 && y >= 1.3], ["Younger, but births under 1.3: next in line", "watch", (x, y) => x < 20 && y < 1.3], ["Younger, births above 1.3", "good", (x, y) => x < 20 && y >= 1.3]] },
  staying: { x: "law", y: "rnd", mx: () => [{ v: 60, t: "60" }], my: () => [{ v: 3, t: "EU aim 3%" }], bad: null,
    g: [["Firm rules and heavy research", "good", (x, y) => x >= 60 && y >= 3], ["Firm rules, light research", "watch", (x, y) => x >= 60 && y < 3], ["Weaker rules", "bad", (x, y) => x < 60]] },
};
function drawPicture(box) {
  const p = PIC[S.q], set = shown().filter(c => v0(c, p.x) != null && v0(c, p.y) != null), us = { gdppc: v0(BY.us, "gdppc"), catchup: v0(BY.us, "catchup") };
  const dx = dom(p.x, 1.8), dy = dom(p.y, 1.3), off = shown().length - set.length;
  const name = c => { const x = v0(c, p.x), y = v0(c, p.y), o = []; if (x > dx[1] || x < dx[0]) o.push(txt(p.x, x) + (x > dx[1] ? " →" : " ←")); if (y > dy[1] || y < dy[0]) o.push(txt(p.y, y) + (y > dy[1] ? " ↑" : " ↓")); return c.short + (o.length ? " " + o.join(" ") : ""); };
  const pts = set.map(c => ({ id: c.id, x: v0(c, p.x), y: v0(c, p.y), flag: c.flag, n: name(c), t: `<b>${c.flag} ${esc(c.name)}</b><span>${esc(K[p.x].s)}<em>${esc(txt(p.x, v0(c, p.x)))}</em></span><span>${esc(K[p.y].s)}<em>${esc(txt(p.y, v0(c, p.y)))}</em></span>` }));
  box.innerHTML = `<div class="w-pic"><div class="card"><h3>${esc(Q(S.q).q)}</h3><div class="w-plot"></div></div><div class="w-groups">${p.g.map(([t, st, f]) => {
    const g = set.filter(c => f(v0(c, p.x), v0(c, p.y), us)); return `<div class="card w-g st-${st}"><h3><i class="k st-${st}"></i>${esc(t)}<em>${g.length}</em></h3><p>${g.map(c => `<a href="#c/${c.id}">${flagged(c)}</a>`).join("")}</p></div>`; }).join("")}</div></div>
    <p class="w-foot">Shaded corner: both measures under strain · arrows mark a country that sits beyond the edge of the chart${off ? ` · ${off} left out: figure not published` : ""} · tap a flag for its page</p>`;
  live(box.querySelector(".w-plot"), w => scatter(w, { pts, dx, dy, fx: v => txt(p.x, v), fy: v => txt(p.y, v), tx: K[p.x].l, ty: K[p.y].l, mx: p.mx(), my: p.my(), diag: p.diag, bad: p.bad, h: Math.max(360, Math.min(450, w * 0.62)), pick: new Set(S.pick) }));
}

/* three simple sums: what one push does to each country */
const SHOCKS = [
  { k: "rate", t: "Borrowing costs rise 1 point", s: "Extra interest a year, share of GDP, once all debt rolls over", how: "debt × 1%", need: "debt", f: c => -v0(c, "debt") / 100, u: v => `−${Math.abs(v).toFixed(1)}%` },
  { k: "oil", t: "Oil and gas rise 10%", s: "Gain or loss on the trade bill, share of GDP", how: "net fuel trade × 10%", need: "fuelnet", f: c => v0(c, "fuelnet") / 10, u: v => (v > 0 ? "+" : "−") + Math.abs(v).toFixed(2) + "%" },
  { k: "births", t: "One generation at today's births", s: "Next generation against this one, before migration", how: "births ÷ 2.1", need: "tfr", f: c => (v0(c, "tfr") / 2.1 - 1) * 100, u: v => (v > 0 ? "+" : "−") + Math.abs(v).toFixed(0) + "%" },
];
const shockRows = (s, set) => set.filter(c => v0(c, s.need) != null).map(c => ({ c, v: s.f(c) })).sort((a, b) => a.v - b.v);
function drawShock(box) {
  box.innerHTML = `<div class="w-three">${SHOCKS.map(s => {
    const r = shockRows(s, shown()), two = r.some(x => x.v > 0);
    return `<div class="card"><h3>${esc(s.t)}</h3><p class="w-cap">${esc(s.s)} = ${esc(s.how)}</p>${bars(r.map(({ c, v }) => ({ k: flagged(c) + (c.note[s.need] ? "<sup>*</sup>" : ""), v, lab: s.u(v), href: "#c/" + c.id, me: picked(c.id), cls: v < 0 ? "neg" : "pos", t: `<b>${c.flag} ${esc(c.name)}</b>${s.u(v)}${c.note[s.need] ? `<div class="nt">${esc(c.note[s.need].t)}</div>` : ""}` })), { two })}</div>`;
  }).join("")}</div><p class="w-foot">First-round sums, all else equal: they rank who is most exposed, they do not forecast · * has a note</p>`;
}

/* lines crossed since the year before the latest reading; one more decimal where rounding would hide the crossing */
const near = (m, v) => exact(m.k, v, m.line);
function drawMoves(box) {
  const set = new Set(shown().map(c => c.id)), side = s => W.moves.filter(m => m.side === s && set.has(m.id));
  box.innerHTML = `<div class="w-two">${[["worse", "Crossed a line the wrong way", "bad"], ["better", "Crossed back to the right side", "good"]].map(([s, t, st]) => `<div class="card"><h3><i class="k st-${st}"></i>${t}<em>${side(s).length}</em></h3>${side(s).map(m => { const c = BY[m.id]; return `<a class="w-mv" href="#c/${m.id}" data-m="${m.id}:${m.k}"><span class="n">${flagged(c)}</span><span class="t">${esc(m.t)}</span><span class="v"><s>${esc(near(m, m.was))}</s> → <b>${esc(near(m, m.to))}</b></span></a>`; }).join("") || `<p class="w-none">None here</p>`}</div>`).join("")}</div>
    <p class="w-foot">Latest reading against the year before it · only public yardsticks and only moves too big to be a wobble</p>`;
}

/* ------------------------------------------------------------ the guide */
function guide(on) {
  document.querySelector(".w-drawer")?.remove(); if (!on) return;
  const d = document.createElement("aside"); d.className = "w-drawer"; d.setAttribute("role", "dialog"); d.setAttribute("aria-label", "Guide");
  d.innerHTML = `<div class="in"><button type="button" class="x" data-x aria-label="Close">✕</button><h2>How to read this</h2>
    <p>Six questions, the same for every country. Colour compares a number with a public yardstick, never with an opinion: <i class="k st-good"></i>healthy <i class="k st-ok"></i>fine <i class="k st-watch"></i>watch <i class="k st-bad"></i>strain. Measures with no public yardstick stay uncoloured. There is no overall score, because the six answers do not add up.</p>
    ${W.questions.map(q => `<h3>${esc(q.q)}</h3>${Object.keys(K).filter(k => K[k].q === q.k && (K[k].why || W.meta.cuts[k])).map(k => `<div class="g"><b>${esc(K[k].l)}</b>${K[k].why ? `<p>${esc(K[k].why)}</p>` : ""}${K[k].how ? `<p class="how">${esc(K[k].how)}</p>` : ""}${W.meta.cuts[k] ? `<div class="w-bands sm">${bands(k).map(b => `<span class="st-${b.st}">${esc(b.t)}</span>`).join("")}</div>` : ""}${K[k].ref ? `<a href="${esc(K[k].ref.url)}" target="_blank" rel="noopener">${esc(K[k].ref.name)}</a>` : ""}</div>`).join("")}`).join("")}
    <h3>Types of economy</h3><p>Reading down, the first type that fits is the one shown.</p>${W.meta.kinds.map(x => `<div class="g"><b>${esc(x.t)}</b><p>${esc(x.why)}.</p></div>`).join("")}
    <h3>Sources</h3><p>${W.meta.sources.map(s => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.name)}</a>`).join(" · ")}</p></div>`;
  document.body.appendChild(d);
  d.addEventListener("click", e => { if (e.target === d || e.target.closest("[data-x]")) guide(false); });
  d.querySelector(".x").focus();
}

/* ------------------------------------------------------------ history helpers */
const LIVE_K = new Set(["growth", "cpi", "y10", "real10", "room"]);                       // measured monthly or quarterly: the line ends on today's reading
function hist(k, id) {
  if (k !== "room") return H.s[k]?.[id] || H.years.map(() => null);
  const [g, p, y] = ["growth", "cpi", "y10"].map(x => H.s[x]?.[id] || []);
  return H.years.map((_, i) => [g[i], p[i], y[i]].some(v => v == null) ? null : g[i] + p[i] - y[i]);
}
const MED = {};
function middle(k) {
  return MED[k] ??= H.years.map((_, i) => { const a = IDS.map(id => hist(k, id)[i]).filter(v => v != null).sort((x, y) => x - y); return a.length >= 15 ? mid(a) : null; });
}
const xs = k => LIVE_K.has(k) ? [...H.years, "now"] : H.years;
function line(k, id) {
  const h = hist(k, id), now = v0(BY[id], k); if (LIVE_K.has(k)) return [...h, now];
  if (now == null || h.some(v => v != null)) return h;                                    // only the latest value on file: one dot in its own year
  const i = H.years.indexOf(/\d{4}/.exec(BY[id].m[k][1])?.[0]); return h.map((v, j) => j === (i < 0 ? h.length - 1 : i) ? now : null);
}
const midline = k => LIVE_K.has(k) ? [...middle(k), mid(vals(k))] : middle(k);

/* ------------------------------------------------------------ ONE COUNTRY */
const TILES = ["gdppc", "growth", "cpi", "y10", "debt", "budget", "ca", "tfr"];
const TOPICS = [["", "Overview"], ["money", "Money"], ["economy", "Economy"], ["people", "People"], ["power", "Power"], ["places", "Places"]];
const deep = id => id === "sg" || id === "cn";
/* three countries to hold beside this one: same type first, then the nearest income */
function alike(id) {
  const me = BY[id], far = c => Math.abs(Math.log((v0(c, "gdppc") || 1) / (v0(me, "gdppc") || 1))) + (c.kind.k === me.kind.k ? 0 : 1.2) + (c.region === me.region ? 0 : 0.35);
  return W.countries.filter(c => c.id !== id).sort((a, b) => far(a) - far(b)).slice(0, 3).map(c => c.id);
}
function head(c, topic = "") {
  const sim = alike(c.id);
  return `<div class="w-chead"><span class="fl">${c.flag}</span><div class="tt"><h1>${esc(c.name)} <span class="w-kind" data-t="${esc(`<b>${esc(c.kind.t)}</b><div>${esc(c.kind.why)}</div>`)}">${esc(c.kind.t)}</span></h1><p>${esc(c.line)}</p></div>
    <a class="chip" href="#compare/${[c.id, ...sim].join(",")}">Compare with ${sim.map(i => BY[i].flag).join(" ")} →</a><button class="w-i" data-guide type="button">ⓘ Guide</button></div>
    ${deep(c.id) ? `<div class="w-chips w-sub">${TOPICS.map(([k, t]) => `<a class="chip${k === topic ? " on" : ""}" href="#c/${c.id}${k ? "/" + k : ""}">${t}</a>`).join("")}<span class="w-push"></span><a class="w-quiet" href="#${c.id}/sources">Sources &amp; gaps</a></div>` : ""}`;
}
function side(c, list, st, t) {
  return `<div class="card w-side st-${st}"><h3><i class="k st-${st}"></i>${t}</h3>${list.map(p => `<details><summary><span class="t">${esc(p.t)}</span><span class="v">${esc(txt(p.k, v0(c, p.k)))}</span><span class="s" data-tick="${p.k}"></span></summary><p>${esc(p.so)}${c.note[p.k] ? ` <span class="q">${esc(c.note[p.k].t)}</span>` : ""}</p></details>`).join("") || `<p class="w-none">Nothing stands out</p>`}</div>`;
}
/* the lines this country is nearest to crossing, measured in ordinary years: how far away the line is ÷ how much a normal year moves it */
function wires(c) {
  const out = [];
  for (const k of [...new Set(W.meta.lines.map(l => l.k))]) {
    if (c.mute.includes(k) || v0(c, k) == null) continue;
    const s = hist(k, c.id), now = v0(c, k), step = [];
    for (let i = Math.max(1, s.length - 11); i < s.length; i++) if (s[i] != null && s[i - 1] != null) step.push(Math.abs(s[i] - s[i - 1]));
    const move = mid(step.sort((a, b) => a - b)); if (!move) continue;
    const l = W.meta.lines.filter(x => x.k === k).sort((a, b) => Math.abs(a.v - now) - Math.abs(b.v - now))[0];
    const yr = String(+String(c.m[k][1] || H.years.at(-1)).slice(0, 4) - 1), was = s[H.years.indexOf(yr)] ?? null;
    out.push({ k, now, was, move, l, far: Math.abs(l.v - now) / move, past: (now - l.v) * l.worse > 0 });
  }
  return out.sort((a, b) => a.far - b.far).slice(0, 6);
}
const reach = t => `${t.past ? "past" : "clear of"} ${yard(t.k, t.l.v)} · ${t.far <= 1 ? "within one normal year" : t.far <= 9 ? `about ${Math.max(2, Math.round(t.far))} normal years off` : "far off"}`;

function countryPage(main, id) {
  const c = BY[id], tw = wires(c);
  main.innerHTML = `${head(c)}
    <div class="w-tiles">${TILES.map(k => { const s = c.st[k]; return `<div class="w-tile" data-m="${id}:${k}"><span class="k">${esc(K[k].s)}${c.note[k] ? "<sup>*</sup>" : ""}</span><span class="v">${esc(txt(k, v0(c, k)))}${s ? `<i class="k st-${s}" title="${WORD[s]}"></i>` : ""}</span><span class="s" data-tick="${k}"></span><span class="q">${rankTxt(c, k) || (v0(c, k) == null ? "not published" : esc(per(c.m[k]?.[1])))}</span></div>`; }).join("")}</div>
    <div class="w-three w-sides"><div class="w-col">${side(c, c.strong, "good", "What is strong")}${living(c)}</div><div class="w-col">${side(c, c.weak, "bad", "Where the pressure is")}${pushes(c)}</div>
      <div class="w-col"><div class="card w-side w-wires"><h3>Lines it is closest to crossing</h3>${tw.map((t, i) => `<details><summary><span class="t">${esc(K[t.k].s)} <small class="${t.far <= 1 ? "near" : ""}">${esc(reach(t))}</small></span><span class="v">${esc(exact(t.k, t.now, t.l.v))}</span><span class="s" data-wire="${i}"></span></summary><p>A normal year moves this by ${esc(txt(t.k, t.move).replace(/^\+/, ""))} (the bar around the dot). The shaded side of the line is the strained one; the ring is the year before.</p></details>`).join("") || `<p class="w-none">Not enough history</p>`}</div></div></div>
    ${next(c)}
    <div class="w-three w-six">${W.questions.map(q => { const k = q.lead, s = c.st[k]; return `<div class="card"><h3>${esc(q.q)}</h3><div class="w-lead" data-m="${id}:${k}"><b>${esc(txt(k, v0(c, k)))}</b><span>${esc(K[k].l)}</span>${s ? `<em><i class="k st-${s}"></i>${WORD[s]}</em>` : ""}</div>${c.note[k] ? `<p class="w-cap w-note">${esc(c.note[k].t)}</p>` : ""}<div class="w-plot" data-line-k="${k}"></div>
      <div class="w-more">${q.more.map(m => `<div data-m="${id}:${m}"><span>${esc(K[m].s)}</span><b>${esc(txt(m, v0(c, m)))}${c.st[m] ? `<i class="k st-${c.st[m]}"></i>` : ""}</b><small>${rankTxt(c, m)}</small></div>`).join("")}</div>
      <details class="w-why"><summary>What these mean</summary>${[k, ...q.more].filter(m => K[m].why || c.note[m]).map(m => `<p><b>${esc(K[m].s)}</b> ${esc(K[m].why || "")}${K[m].how ? ` <span class="q">${esc(K[m].how)}</span>` : ""}${c.note[m] ? ` <span class="q">${esc(c.note[m].t)} <a href="${esc(c.note[m].url)}"${/^http/.test(c.note[m].url) ? ' target="_blank" rel="noopener"' : ""}>${esc(c.note[m].src)}</a></span>` : ""}</p>`).join("")}</details></div>`; }).join("")}</div>
    <p class="w-foot">Blue: ${esc(c.short)} · orange dashes: the middle of the 30 countries · ticks: all 30 · tap a line for the reason · figures ${per(W.meta.live_asof)}</p>`;
  main.querySelectorAll("[data-tick]").forEach(el => { const k = el.dataset.tick, a = vals(k); live(el, w => tickrow(w, { vals: a, me: v0(c, k), med: mid(a), dom: dom(k, 3), label: `${K[k].l}: ${rankTxt(c, k)}` })); });
  main.querySelectorAll("[data-shock]").forEach(el => { const s = SHOCKS.find(x => x.k === el.dataset.shock), a = shockRows(s, W.countries).map(x => x.v), lo = a[Math.floor(a.length * 0.04)], hi = a[Math.ceil(a.length * 0.96) - 1]; live(el, w => tickrow(w, { vals: a, me: s.f(c), med: mid(a), dom: [lo, Math.max(hi, 0)], label: s.t })); });
  main.querySelectorAll("[data-wire]").forEach(el => { const t = tw[+el.dataset.wire]; live(el, w => gauge(w, { now: t.now, was: t.was, line: t.l.v, worse: t.l.worse, move: t.move, f: v => yard(t.k, v) })); });
  main.querySelectorAll("[data-line-k]").forEach(el => { const k = el.dataset.lineK; live(el, w => lines(w, { x: xs(k), h: 128, f: v => txt(k, v), marks: K[k].marks || [], label: K[k].l, series: [{ n: c.short, v: line(k, id), c: "s1" }, { n: "middle", v: midline(k), c: "ref" }] })); });
}
const pc = v => `${Math.abs(v) < 1 ? v.toFixed(1) : v.toFixed(0)}%`;
function living(c) {
  const g = k => v0(c, k), make = g("services") == null ? [] : [{ k: "Services", v: g("services"), c: "s1" }, { k: "Factories", v: g("manuf") || 0, c: "s2" }, { k: "Building, mining, power", v: Math.max(0, (g("industry") || 0) - (g("manuf") || 0)), c: "s3" }, { k: "Farming", v: g("agri") || 0, c: "s4" }];
  const net = g("exports") == null || g("imports") == null ? null : g("exports") - g("imports");
  const buy = g("cons") == null ? [] : [{ k: "Households", v: g("cons"), c: "s1" }, { k: "Government", v: g("gov") || 0, c: "s2" }, { k: "Investment", v: g("invest") || 0, c: "s3" }, { k: "Sold abroad, net", v: Math.max(0, net || 0), c: "s4" }];
  return `<div class="card w-liv"><h3>How it earns its living</h3>${make.length ? `<p class="w-cap">What it makes, share of GDP</p>${mix(make, pc)}` : ""}${buy.length ? `<p class="w-cap">Who buys it, share of GDP</p>${mix(buy, pc)}${net < 0 ? `<p class="w-cap">It also buys ${pc(-net)} of GDP more from abroad than it sells.</p>` : ""}` : ""}${make.length || buy.length ? "" : `<p class="w-none">Not published</p>`}</div>`;
}
function pushes(c) {
  return `<div class="card w-psh"><h3>If something gives <small>first-round sums, all else equal</small></h3>${SHOCKS.map(s => {
    const all = shockRows(s, W.countries), i = all.findIndex(x => x.c.id === c.id); if (i < 0) return `<div class="w-push1"><span class="t">${esc(s.t)}</span><b>—</b><small>not published</small></div>`;
    const v = all[i].v; return `<div class="w-push1" data-t="${esc(`<b>${esc(s.t)}</b><div>${esc(s.s)}</div><div class="q">${esc(s.how)}</div>${c.note[s.need] ? `<div class="nt">${esc(c.note[s.need].t)}</div>` : ""}`)}"><span class="t">${esc(s.t)}${c.note[s.need] ? "<sup>*</sup>" : ""}</span><b class="${v < 0 ? "dn" : "up"}">${s.u(v)}</b><span class="s" data-shock="${s.k}"></span><small>${v < 0 ? `${i ? nth(i + 1) + " " : ""}hardest hit of ${all.length}` : `gains, ${nth(all.length - i)} most of ${all.length}`}</small></div>`;
  }).join("")}</div>`;
}
function next(c) {
  const r = [], pe = c.pe, b = c.bond;
  if (pe) r.push([here("cockpit") + "#macro/indexval", `${esc(pe.name)}: P/E ${pe.pe}`, pe.pct == null ? "against its own ten years" : pe.pct >= 60 ? `dearer than ${pe.pct}% of its own last ten years` : pe.pct <= 40 ? `cheaper than ${100 - pe.pct}% of its own last ten years` : "middle of its own ten-year range"]);
  if (b) r.push([here("bonds") + `#tab=invest&c=${b.c}`, "Its bonds: yields and spreads", b.r ? `rated ${esc(b.r)}, ${esc(String(b.o || "").toLowerCase())} (${esc(b.by)})` : "government and company bonds"]);
  r.push([here("bonds") + `#tab=sovereign&p=country&c=${c.iso3}`, "Who holds its debt", "owners, maturities, interest"]);
  r.push([here("cockpit") + "#macro/countries", "Its economy, month by month", "macro board on the Cockpit"]);
  r.push([`#compare/${[c.id, ...alike(c.id)].join(",")}`, `Beside ${alike(c.id).map(i => BY[i].short).join(", ")}`, "the most alike: type, income, region"]);
  return `<div class="w-nexts" role="navigation" aria-label="Where to look next">${r.map(([u, t, s]) => `<a class="w-next" href="${esc(u)}"${u[0] === "#" ? "" : ' target="_blank" rel="noopener"'}><b>${t}</b><small>${s}</small><i>→</i></a>`).join("")}</div>`;
}

/* ------------------------------------------------------------ topic cards: the older pages, one card each */
function unitFmt(u) {
  const s = String(u || ""), cur = (s.match(/S\$|CN¥|US\$|¥|€|£/) || [])[0] || "", rest = s.replace(cur, "").trim().toLowerCase();
  const mul = !cur ? 1 : /^(tn|trillion)/.test(rest) ? 1e12 : /^(b|bn|billion)\b/.test(rest) ? 1e9 : /^(m|mn|million)\b/.test(rest) ? 1e6 : 1, pct = !cur && /%/.test(s);
  return v => {
    if (v == null) return "—";
    const x = v * mul, a = Math.abs(x), [q, t] = a >= 1e12 ? [1e12, "tn"] : a >= 1e9 ? [1e9, "bn"] : a >= 1e6 ? [1e6, "m"] : a >= 1e4 ? [1e3, "k"] : [1, ""], y = a / q;
    return (x < 0 ? "−" : "") + cur + (y >= 100 || (Number.isInteger(y) && y >= 10) ? Math.round(y).toLocaleString("en") : y.toFixed(y < 10 && a < 10 && !pct ? 2 : 1).replace(/\.0+$/, "")) + t + (pct ? "%" : "");
  };
}
function topicPage(main, id, topic, D) {
  const c = BY[id], t = D.topics.find(x => x.k === topic), cards = D.cards[id].filter(x => x.topic === topic), M = D.maps[id];
  const card = (k, i) => `<div class="card w-ch"><h3><a href="${esc(k.href)}">${esc(k.q)}</a></h3><p class="w-cap">${esc(k.name)}</p>${
    k.note ? `<p class="w-cap">${esc(k.note)}</p>` : `<div class="w-more">${k.k.slice(0, 3).map(n => `<div><span title="${esc(n.l)}">${esc(n.l)}</span><b${/\d/.test(n.v) ? "" : ' class="w"'}>${esc(n.v)}<u>${esc(n.u)}</u></b><small>${esc(n.t)}</small></div>`).join("")}</div>`}
    ${k.c ? `<p class="w-cap w-ct">${esc(k.c.t)}</p><div data-card="${i}"></div>${k.c.how === "cols" ? legend(k.c.s) : ""}` : k.note ? "" : `<div class="w-chips sm">${M.m.map((m, j) => `<button type="button" class="chip${j ? "" : " on"}" data-shade="${j}">${esc(m)}</button>`).join("")}</div><div data-map></div>`}
    <a class="w-open" href="${esc(k.href)}">Open the full page →</a></div>`;
  const at = cards.findIndex(k => !k.c && !k.note), rest = cards.map((k, i) => i === at ? "" : card(k, i)).join("") + twin(id, topic);
  main.innerHTML = `${head(c, topic)}<h2 class="sec">${esc(t.q)}</h2>${at < 0 ? `<div class="w-three">${rest}</div>` : `<div class="w-places">${card(cards[at], at)}<div class="w-col"><div class="card" data-top></div>${rest}</div></div>`}`;
  cards.forEach((k, i) => {
    const el = main.querySelector(`[data-card="${i}"]`); if (!el) return;
    const f = unitFmt(k.c.u);
    if (k.c.how === "rank") el.innerHTML = bars(k.c.rows.map(r => ({ k: esc(r.n), v: r.v, lab: f(r.v), t: `<b>${esc(r.n)}</b>${esc(f(r.v))}` })), { cls: k.c.rows.some(r => r.n.length > 30) ? "stack" : "slim" }) + (k.c.of > k.c.rows.length ? `<p class="w-cap">top ${k.c.rows.length} of ${k.c.of}</p>` : "");
    else if (k.c.how === "cols") live(el, w => columns(w, { x: k.c.x, series: k.c.s, f, label: k.c.t }));
    else { live(el, w => lines(w, { x: k.c.x, h: 150, f, label: k.c.t, named: false, series: k.c.s.map((s, j) => ({ ...s, c: "s" + (j + 1) })) })); el.insertAdjacentHTML("afterend", legend(k.c.s)); }
  });
  const box = main.querySelector("[data-map]");
  if (box) {
    const paint = j => {
      const f = mapFmt(M.m[j]), by = M.shapes.filter(s => s.v[j] != null).sort((a, b) => b.v[j] - a.v[j]), row = s => ({ k: esc(s.n), v: s.v[j], lab: f(s.v[j]) }), two = by.at(-1).v[j] < 0;
      live(box, w => outline(w, { map: M, i: j, f, name: M.m[j] }));
      main.querySelector("[data-top]").innerHTML = `<h3>Highest and lowest</h3><p class="w-cap">${esc(M.m[j])}</p>${bars([...by.slice(0, 7), ...by.slice(-4)].map(row), { cls: "slim gap7", two })}<p class="w-cap">${by.length} places</p>`;
    };
    paint(0);
    main.querySelectorAll("[data-shade]").forEach(b => b.addEventListener("click", () => { main.querySelectorAll("[data-shade]").forEach(x => x.classList.toggle("on", x === b)); paint(+b.dataset.shade); }));
  }
}
const mapFmt = m => { const u = /,\s*([^,]+)$/.exec(m)?.[1] || ""; return u === "%" ? v => (v < 0 ? "−" : "") + Math.abs(v).toFixed(1) + "%" : v => (/\$|¥/.test(u) ? u : "") + Math.round(v).toLocaleString("en"); };
/* the 3D twin is another project's page: shown on this machine until its owner publishes it */
const twin = (id, topic) => id === "sg" && topic === "places" && /^(localhost|127\.0\.0\.1)$/.test(location.hostname)
  ? `<div class="card w-ch"><h3><a href="twin/" title="Singapore 3D twin — buildings, roads, MRT above and below ground, utilities, live taxis/flights">Twin 3D</a></h3><p class="w-cap">Buildings, roads, MRT above and below ground, utilities, live taxis and flights. On this machine only for now.</p><a class="w-open" href="twin/">Open the twin →</a></div>` : "";

/* on an older page: where it sits, and the pages beside it */
export async function crumbs(el, cc, id) {
  await base(); const D = await get("chapters"), c = BY[cc], card = D.cards[cc].find(x => x.id === id), t = card && D.topics.find(x => x.k === card.topic);
  el.innerHTML = `<a href="#c/${cc}">${flagged(c)}</a><span>›</span>${t ? `<a href="#c/${cc}/${t.k}">${esc(t.t)}</a><span>›</span>${D.cards[cc].filter(x => x.topic === t.k).map(x => `<a class="chip${x.id === id ? " on" : ""}" href="${esc(x.href)}">${esc(x.name)}</a>`).join("")}${id === "map" && twin(cc, "places") ? `<a class="chip" href="twin/">Twin 3D</a>` : ""}` : `<b>Sources &amp; gaps</b>`}`;
}

/* ------------------------------------------------------------ COMPARE */
const SETS = [["City hubs", "sg,hk,ch,ie"], ["Big four", "us,cn,jp,de"], ["Asia's factories", "cn,kr,tw,vn"], ["Next in line", "in,id,vn,br"], ["Oil and gas", "ae,no,ru,au"], ["Heavy debts", "jp,it,us,fr"]];
function comparePage(main, ids) {
  host = main;
  const set = (ids.length ? ids : S.pick.length > 1 ? S.pick : ["sg", "hk", "ch", "ie"]).filter(i => BY[i]).slice(0, 4), cs = set.map(i => BY[i]), url = a => "#compare/" + a.join(",");
  history.replaceState(null, "", url(set));
  const apart = Object.values(COLS).flat().filter(k => cs.every(c => v0(c, k) != null) && !cs.some(c => c.mute.includes(k))).map(k => { const a = vals(k), iqr = a[Math.round(0.75 * (a.length - 1))] - a[Math.round(0.25 * (a.length - 1))] || 1, s = order(cs, k, 1); return { k, lo: s[0], hi: s.at(-1), gap: (v0(s.at(-1), k) - v0(s[0], k)) / iqr }; }).sort((a, b) => b.gap - a.gap).slice(0, 3);
  main.innerHTML = `<div class="w-top"><p class="w-head">${cs.length > 1 ? `What sets them apart: ${apart.map(a => `<b>${esc(K[a.k].s.toLowerCase().replace(/^gdp/, "GDP").replace(/r&d/, "R&D").replace(/10y/, "10Y"))}</b> (${a.hi.flag} ${esc(txt(a.k, v0(a.hi, a.k)))} against ${a.lo.flag} ${esc(txt(a.k, v0(a.lo, a.k)))})`).join(", ")}.` : "Add a second country to compare."}</p><button class="w-i" data-guide type="button">ⓘ Guide</button></div>
    <div class="w-chips">${cs.map((c, i) => `<a class="chip w-who s${i + 1}" href="${url(set.filter(x => x !== c.id))}" title="Remove ${esc(c.name)}"><i class="k s${i + 1}"></i>${flagged(c)} ✕</a>`).join("")}${set.length < 4 ? `<select class="countrysel" data-add aria-label="Add a country"><option value="">+ Add a country</option>${W.countries.filter(c => !set.includes(c.id)).sort((a, b) => a.name.localeCompare(b.name)).map(c => `<option value="${c.id}">${c.flag} ${esc(c.name)}</option>`).join("")}</select>` : ""}
      <span class="w-push"></span>${SETS.map(([t, v]) => `<a class="chip${v === set.join(",") ? " on" : ""}" href="#compare/${v}">${esc(t)}</a>`).join("")}</div>
    <div class="w-cmp"><div class="card w-cmpt"><table><thead><tr><th></th>${cs.map((c, i) => `<th><a href="#c/${c.id}"><i class="k s${i + 1}"></i>${c.flag} <span class="lg">${esc(c.short)}</span><span class="sm">${c.iso3}</span></a><small>${esc(c.kind.t)}</small></th>`).join("")}</tr></thead><tbody>${W.questions.map(q => `<tr class="gr"><td colspan="${cs.length + 1}">${esc(q.q)}</td></tr>${[...new Set([...COLS[q.k], q.lead, ...q.more])].map(k => {
      const [a, b] = dom(k, 3), D = K[k].sign || a < 0 ? [Math.min(0, a), Math.max(0, b)] : [0, b], X = x => (Math.min(D[1], Math.max(D[0], x)) - D[0]) / (D[1] - D[0]) * 100, z = X(0);
      const fair = cs.filter(c => v0(c, k) != null && !c.mute.includes(k)), best = K[k].up && fair.length > 1 ? order(fair, k, -K[k].up)[0] : null;
      return `<tr><td data-t="${esc(`<b>${esc(K[k].l)}</b><div>${esc(K[k].why || "")}</div>`)}">${esc(K[k].s)}</td>${cs.map((c, i) => { const v = v0(c, k), x = v == null ? 0 : X(v); return `<td data-m="${c.id}:${k}" class="${best === c ? "best" : ""}"><span class="n">${esc(txt(k, v))}${c.note[k] ? "<sup>*</sup>" : ""}</span><span class="r">${c.rk[k] ? nth(c.rk[k]) : ""}</span>${v == null ? "" : `<i class="b s${i + 1}" style="left:${Math.min(z, x).toFixed(1)}%;width:${Math.max(1.5, Math.abs(x - z)).toFixed(1)}%"></i>`}</td>`; }).join("")}</tr>`; }).join("")}`).join("")}</tbody></table></div>
      <div class="w-cmpc">${W.questions.map(q => `<div class="card"><h3>${esc(K[q.lead].l)}</h3><div class="w-plot" data-cmp="${q.lead}"></div></div>`).join("")}</div></div>
    <p class="w-foot">Bold: best of these on that line · small number: rank of 30 · * has a note · figures ${per(W.meta.live_asof)}</p>`;
  main.querySelectorAll("[data-cmp]").forEach(el => { const k = el.dataset.cmp; live(el, w => lines(w, { x: xs(k), h: 158, f: v => txt(k, v), marks: K[k].marks || [], named: true, label: K[k].l, series: cs.map((c, i) => ({ n: c.short.length > 11 ? c.iso3 : c.short, v: line(k, c.id), c: "s" + (i + 1) })) })); });
}

/* ------------------------------------------------------------ routes and clicks */
export const LITE = /^(?:|home|all(?:\/[a-z/]*)?|compare(?:\/[a-z,]*)?|c\/[a-z]{2}(?:\/[a-z]*)?|(?:sg|cn)(?:\/(?:home)?)?)$/;
let turn = 0;                                            // files load first; if the reader has moved on by then, nothing is drawn
/** Draw the page for a light address. Returns {title, tag, id, nav} for the page frame. */
export async function show(main, h) {
  const mine = ++turn, m = /^(?:c\/([a-z]{2})(?:\/([a-z]*))?|(sg|cn)(?:\/(?:home)?)?)$/.exec(h), cmp = h.startsWith("compare");
  await base();
  const id = m && BY[m[1] || m[3]] ? m[1] || m[3] : null, topic = id && deep(id) && TOPICS.some(t => t[0] && t[0] === m[2]) ? m[2] : "";
  const D = topic ? await get("chapters") : null; if ((id && !topic) || cmp) H ??= await get("hist");
  if (mine !== turn) return null;
  reset(); closeMenu(); guide(false);
  main.onclick = click; main.onchange = change;
  if (!main._w) { main._w = 1; wireHover(main, tip); document.addEventListener("click", e => { if (pop && !e.target.closest(".w-menu,[data-menu]")) closeMenu(); }); document.addEventListener("keydown", e => { if (e.key === "Escape") { closeMenu(); guide(false); } }); }
  if (id) {
    if (topic) topicPage(main, id, topic, D); else countryPage(main, id);
    return { title: BY[id].name, id, nav: "c/" + id };
  }
  if (cmp) { comparePage(main, (h.split("/")[1] || "").split(",").filter(Boolean)); return { title: "Compare", id: "", nav: "compare" }; }
  allPage(main, h.split("/").slice(1));
  return { title: "All countries", id: "", nav: "all" };
}
/** Leaving for an older page: let go of observers and open panels. */
export function leave(main) { turn++; reset(); closeMenu(); guide(false); main.onclick = main.onchange = null; }
/** Every country for the picker in the header, by region. */
export async function countries() { await base(); return { list: W.countries.map(c => ({ id: c.id, flag: c.flag, name: c.name, region: c.region })), asof: W.meta.live_asof, measures: Object.keys(K).length, regions: REGIONS }; }

function click(e) {
  const t = e.target.closest("[data-q],[data-view],[data-region],[data-band],[data-off],[data-menu],[data-sort],[data-guide],.w-pt"); if (!t) return;
  const d = t.dataset;
  if ("guide" in d) return guide(true);
  if (t.classList.contains("w-pt")) { location.hash = "#c/" + d.id; return; }
  if (d.menu) return openMenu(d.menu, t);
  if (d.q) { S.q = d.q; S.sort = null; go(); drawAll(); return; }
  if (d.view) { S.view = d.view; go(); drawBar(); drawView(); return; }
  if (d.region) S.region = S.region === d.region ? null : d.region;
  else if (d.band) { const [k, i] = d.band.split(":"); setF(k, { b: flip(S.f[k]?.b, +i) }); }
  else if (d.off) { const [k, w] = d.off.split(":"); if (k === "kind") S.kinds = []; else setF(k, w === "b" ? { b: [] } : { lo: null, hi: null }); }
  else if (d.sort) { const [k, s] = d.sort.split(":"); S.sort = { k, d: +s }; closeMenu(); }
  drawExplain(); drawBar(); drawView();
}
function change(e) {
  const d = e.target.dataset;
  if ("add" in d) { if (e.target.value) location.hash = location.hash.replace(/\/?$/, m => (location.hash.split("/")[1] ? "," : "/")) + e.target.value; return; }
  if (d.pick) { togglePick(d.pick); drawCards(); }
  else if (d.kind) S.kinds = flip(S.kinds, d.kind);
  else if (d.tick) { const [k, i] = d.tick.split(":"); setF(k, { b: flip(S.f[k]?.b, +i) }); drawExplain(); }
  else if (d.lo || d.hi) setF(d.lo || d.hi, { [d.lo ? "lo" : "hi"]: e.target.value === "" ? null : +e.target.value });
  else return;
  drawBar(); drawView();
}
