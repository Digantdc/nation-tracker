/* nation_views.js — secondary chart views for the Nation Tracker's time-series blocks (lane w1-bonds-nation, 2026-10-23/24).
   Owner rule (2026-10-23): the best view stays PRIMARY and unchanged; other views are one-click chips, one line of chrome,
   the reader's choice remembered per chart. Built on CVW (chart_views.js) + S3D (surface3d.js) — byte-identical copies of the
   Cockpit's files made by sp500-dashboard/pipeline/sync_cvw.sh; never edit those copies here.
   ONE global: NationViews. app.js renderBlocks calls NationViews.block(box, d, {country, tab, fmt}) right after it drew a
   block's chart into `box` (one hook line; a theme / skin / country switch re-renders the tab, so the chips come back with
   it); when the block qualifies, the drawn chart moves into the primary view untouched and chips are added.
   Views are offered only where they add information (inventory numbers from state/LAB3D_INVENTORY.md):
     #8  ordered grids — income by decile, resale price by flat type → Heat map · Curves (the cross-section: one line per
         chosen year across the deciles / flat types) · 3D (both axes ordered, so a surface between rows means something)
     #8  categorical grids — health inflation by component, COE premium by category → Heat map
     #10 Peers line blocks (one line per country)  → Heat map, rows ranked by the latest year (#1 = highest, own row ▸)
     #11 stacked bars over time with 3+ parts       → Curves (each part as its own line) · Heat map (each part's share, %)
     #23 other line blocks with 4+ lines            → Heat map
   No 3D where rows are unrelated categories (countries, components, parts): a surface between them would invent values.
   Heat-map colour goes on a log scale when the rows differ by more than 8× and every value is positive (cell numbers and
   tooltips stay plain values); a #23 block past 25× with zeros / negatives gets no heat map. Inflation / price-change grids
   never use the green / red diverging colours (a rise in prices is not "good").
   Monthly / quarterly series with more than 48 points are read as calendar-year averages in the secondary views (the tooltip
   says how many prints a year holds). Same numbers as the primary: the block arrives already restated to the chosen basis.
   Ship switch: nothing mounts unless CVW's switch is on (localhost always; the public site when PUBLIC_ON flips). */
(function () {
  'use strict';
  if (window.NationViews) return;
  const fin = v => typeof v === 'number' && isFinite(v);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const short = (s, n) => { s = String(s || ''); return s.length > n ? s.slice(0, n - 1).trim() + '…' : s; };
  const slug = s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 48);

  /* the ship switch: CVW.live() when it answers true/false; while chart_views.js's `live` key is shadowed by the
     renderer counter (it returns a number), read the same switch it would: PUBLIC_ON or a localhost page. */
  function gate() {
    const C = window.CVW;
    if (!C || typeof C.mount !== 'function') return false;
    const v = typeof C.live === 'function' ? C.live() : false;
    if (v === true || v === false) return v;
    return C.PUBLIC_ON === true || /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
  }

  /* #8: the four grids the inventory names (SG tabs); rows ordered (deciles, flat sizes) or categorical */
  const GRID_ORDERED = [/household income by decile/i, /resale price by flat type/i];
  const GRID_CAT = [/health inflation by component/i, /coe quota premium/i];
  const TIME = /^(?:FY\s?)?\d{4}(?:[-\s/]?(?:Q[1-4]|H[12]|\d{1,2}(?:-\d{1,2})?|[A-Za-z]{3}))?$/;
  const timeLike = L => L.length >= 3 && L.every(l => TIME.test(String(l).trim()));

  function kindOf(d, ctx) {
    const S = (d.series || []).filter(s => Array.isArray(s.values)), L = d.labels || [];
    if (S.length < 2 || L.length < 3) return null;
    const t = d.title || '';
    if (d.type === 'line') {
      if (ctx.tab === 'peers' && S.length >= 5) return 'peers';
      if (GRID_ORDERED.some(r => r.test(t))) return 'grid3d';
      if (GRID_CAT.some(r => r.test(t))) return 'grid';
      return S.length >= 4 ? 'multi' : null;
    }
    if (d.type === 'bar' && d.stacked !== false && S.length >= 3 && timeLike(L)) return 'stack';
    return null;
  }

  /* columns: labels as they are, or calendar years when a long monthly / quarterly series */
  function columns(L) {
    const per = L.map(l => { const m = String(l).match(/^(\d{4})(?:[-\s/]?(?:Q[1-4]|\d{1,2}|[A-Za-z]{3}))$/); return m ? +m[1] : null; });
    if (L.length > 48 && per.every(fin)) {
      const years = [...new Set(per)];
      return { yearly: true, x: years, of: per, label: i => String(years[i]) };
    }
    const nums = L.map(l => (/^\d{4}$/.test(String(l)) ? +l : null));
    if (nums.every(fin) && nums.every((v, i) => !i || v > nums[i - 1])) return { yearly: false, x: nums, label: i => String(L[i]), years: true };
    return { yearly: false, x: L.map((_, i) => i), label: i => String(L[i]), annual: L.every(l => /^(?:FY\s?)?\d{4}$/.test(String(l).trim())) };
  }
  function rowsOf(S, C) {
    return S.map(s => {
      const vals = s.values.map(v => (v == null || v === '' || isNaN(v) ? null : +v));
      if (!C.yearly) return { name: s.name, z: vals, n: vals.map(v => (fin(v) ? 1 : 0)) };
      const sum = C.x.map(() => 0), cnt = C.x.map(() => 0);
      vals.forEach((v, i) => { if (fin(v)) { const k = C.x.indexOf(C.of[i]); sum[k] += v; cnt[k] += 1; } });
      return { name: s.name, z: sum.map((t, k) => (cnt[k] ? t / cnt[k] : null)), n: cnt };
    }).filter(r => r.z.some(fin));
  }
  function shortNames(names, n) {
    const cut = names.map(s => short(s, n));
    if (new Set(cut).size === cut.length) return cut;
    const h = Math.floor((n - 1) / 2);
    return names.map(s => { s = String(s || ''); return s.length > n ? s.slice(0, h).trim() + '…' + s.slice(s.length - (n - 1 - h)).trim() : s; });
  }
  const lastIdx = z => { for (let i = z.length - 1; i >= 0; i--) if (fin(z[i])) return i; return -1; };

  function model(d, ctx, kind) {
    const C = columns(d.labels), fmt = ctx.fmt || (v => String(v));
    let R = rowsOf(d.series, C);
    if (R.length < 2) return null;
    let ranked = false;
    if (kind === 'peers') {
      // rank-sorted: highest value in the latest column that at least 70% of the rows share → top
      const col = (() => { for (let k = C.x.length - 1; k >= 0; k--) if (R.filter(r => fin(r.z[k])).length >= Math.ceil(R.length * 0.7)) return k; return lastIdx(R[0].z); })();
      R = R.slice().sort((a, b) => (fin(b.z[col]) ? b.z[col] : -1e300) - (fin(a.z[col]) ? a.z[col] : -1e300));
      R.forEach((r, i) => { r.rank = fin(r.z[col]) ? i + 1 : null; });
      R.rankCol = col; ranked = true;
    }
    const cells = [].concat(...R.map(r => r.z)).filter(fin);
    const neg = cells.filter(v => v < 0).length, pos = cells.filter(v => v > 0).length;
    const diverging = neg >= cells.length * 0.1 && pos >= cells.length * 0.1;
    const self = R.findIndex(r => r.name === ctx.selfName);
    const SN = shortNames(R.map(r => r.name), ranked ? 16 : 22);
    const ylab = i => {
      const r = R[i]; if (!r) return '';
      return (i === self && ranked ? '▸ ' : '') + (ranked && r.rank ? r.rank + ' ' : '') + SN[i];
    };
    const xFmt = C.years || C.yearly ? (v => String(Math.round(v))) : (i => C.label(Math.round(i)));
    // Rows of very different size (top vs bottom decile, crime types, a rich vs a poor peer): one linear colour scale
    // shows only the biggest row, so a heat map's colour goes on a log scale when every value is positive. A #23 block
    // whose rows differ by more than 25× and that holds zeros or negatives gets no heat map (it would add nothing).
    // The Curves and 3D views keep plain values.
    let logc = false;
    if (kind !== 'stack') {
      const med = R.map(r => { const v = r.z.filter(fin).map(Math.abs).sort((a, b) => a - b); return v.length ? v[v.length >> 1] : 0; }).filter(m => m > 0);
      const spread = med.length ? Math.max(...med) / Math.min(...med) : 1, allPos = cells.length > 0 && cells.every(v => v > 0);
      if (spread > 8 && allPos) logc = true;
      else if (spread > 25 && kind === 'multi') return null;
    }
    const t = d.title || '';
    // price changes are not "good" when positive: inflation stays on the sequential ramp, never green / red
    const div = diverging && !logc && !/inflation|yoy|price/i.test(t + ' ' + (d.unit || ''));
    const rowNoun = /decile/i.test(t) ? 'decile' : /flat type/i.test(t) ? 'flat type' : /component/i.test(t) ? 'component'
      : /category/i.test(t) ? 'category' : kind === 'stack' ? 'part' : kind === 'peers' ? 'country' : 'series';
    const grid = {
      x: C.x, y: R.map((_, i) => i), z: R.map(r => r.z), diverging: div,
      xLabel: C.yearly ? 'year (average)' : (C.years || C.annual ? 'year' : ''), yLabel: kind === 'peers' ? 'rank' : rowNoun,
      zLabel: d.unit || 'value', xFmt, yFmt: ylab, zFmt: v => fmt(v),
    };
    const hgrid = logc ? Object.assign({}, grid, {
      z: R.map(r => r.z.map(v => (fin(v) ? Math.log10(v) : null))), diverging: false,
      zLabel: (d.unit || 'value') + ' (log colour)', zFmt: v => fmt(Math.pow(10, v)),
    }) : grid;
    return { C, R, fmt, kind, ranked, self, diverging: div, rowNoun, logc, grid, hgrid };
  }
  function tip(M, d, share) {
    const ix = M.C.x.indexOf(d.x), r = M.R[Math.round(d.y)]; if (!r || ix < 0) return '';
    const n = r.n[ix], v = r.z[ix];
    return `<b>${esc(r.name)}</b>${M.ranked && r.rank ? ` <span style="opacity:.7">#${r.rank} in ${esc(M.C.label(M.R.rankCol))}</span>` : ''}<br>` +
      `${esc(M.C.label(ix))}: <b>${esc(share != null ? share.toFixed(1) + '% of the total' : M.fmt(v))}</b>` +
      (share != null ? `<br>${esc(M.fmt(v))}` : '') + (M.C.yearly && n ? `<br><span style="opacity:.7">average of ${n} ${n === 1 ? 'print' : 'prints'}</span>` : '');
  }
  /* the latest column that at least two rows share */
  const lastShared = M => { for (let i = M.C.x.length - 1; i >= 0; i--) if (M.R.filter(r => fin(r.z[i])).length >= 2) return i; return -1; };
  /* one plain-English line with a worked number from the latest column */
  function worked(M) {
    const k = lastShared(M);
    if (k < 0) return '';
    const on = M.R.filter(r => fin(r.z[k])), hi = on.reduce((a, b) => (b.z[k] > a.z[k] ? b : a)), lo = on.reduce((a, b) => (b.z[k] < a.z[k] ? b : a));
    const pctUnit = /%/.test(M.grid.zLabel), ratio = !pctUnit && lo.z[k] > 0 && hi.z[k] / lo.z[k] >= 1.15;
    const rr = hi.z[k] / lo.z[k], dd = Math.abs(hi.z[k] - lo.z[k]);
    const gap = ratio ? `${rr >= 10 ? rr.toFixed(0) : rr.toFixed(1)}× apart` : pctUnit ? `${dd >= 10 ? dd.toFixed(0) : dd.toFixed(1)} percentage points apart` : `${M.fmt(dd)} apart`;
    return ` In ${M.C.label(k)}${M.C.yearly ? ' (average so far)' : ''}: highest ${hi.name} ${M.fmt(hi.z[k])}, lowest ${lo.name} ${M.fmt(lo.z[k])} — ${gap}.`;
  }
  function note(M, key) {
    const avg = M.C.yearly ? ' Monthly prints are averaged by calendar year here.' : '';
    const col = M.diverging ? 'green above zero, red below' : 'brighter = higher';
    const per = M.C.yearly || M.C.years || M.C.annual ? 'year' : 'period';
    if (key === 'heat' && M.kind === 'peers' && M.logc) {
      const s = M.self >= 0 ? M.R[M.self] : null;
      const me = s && s.rank ? ` ${s.name} (▸) ranks #${s.rank} of ${M.R.filter(r => r.rank).length} in ${M.C.label(M.R.rankCol)} (${M.fmt(s.z[M.R.rankCol])}).` : '';
      return `Countries ranked by ${M.C.label(M.R.rankCol)} (#1 = highest), one row each; brighter = higher, on a log colour scale (each step = ×10) so the smaller economies' paths show too. Read across a row for one country's path, down a column for that year's league table.${me}`;
    }
    if (key === 'heat' && M.kind === 'peers') {
      const s = M.self >= 0 ? M.R[M.self] : null;
      const me = s && s.rank ? ` ${s.name} (▸) ranks #${s.rank} of ${M.R.filter(r => r.rank).length} in ${M.C.label(M.R.rankCol)} (${M.fmt(s.z[M.R.rankCol])}).` : '';
      return `Countries ranked by ${M.C.label(M.R.rankCol)} (#1 = highest), one row each; ${col}. Read across a row for one country's path, down a column for that year's league table.${me}`;
    }
    const lc = M.logc ? ' Colour is on a log scale (each step = ×10), so a small row shows its changes as clearly as a big one.' : '';
    if (key === 'heat') return `One row per line of the chart, one column per ${per}; ${col}.${lc}${avg}${worked(M)}`;
    if (key === '3d') return `The same ${M.rowNoun}s × ${per}s as a surface; height and colour = value. Drag to rotate, double-click to reset; exact values are in Heat map.${avg}`;
    return '';
  }
  function shell(box, txt) {
    box.innerHTML = `<div class="nv-plot"></div>${txt ? `<p class="nv-note">${esc(txt)}</p>` : ''}`;
    return box.querySelector('.nv-plot');
  }
  const rowH = n => (n <= 8 ? 24 : n <= 12 ? 20 : 16);
  function heatView(M) {
    return box => window.CVW.heat(shell(box, note(M, 'heat')), M.hgrid, { rowHeight: rowH(M.R.length), tip: d => tip(M, d) });
  }
  /* axis ticks for the ordered rows: name without its "(Lowest)" note, at most 10 characters */
  const tickName = (M, n) => i => short(String((M.R[Math.round(i)] || {}).name || '').replace(/\s*\(.*\)\s*$/, ''), n || 10);
  /* compact axis numbers for the 3D frame (12k, 1.2M): the unit sits in the axis title, full values in the tooltip */
  const compact = v => { const a = Math.abs(v); return !fin(v) ? '' : a >= 1e6 ? +(v / 1e6).toFixed(1) + 'M' : a >= 1e3 ? +(v / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'k' : String(+v.toFixed(a >= 10 ? 0 : 1)); };
  function view3d(M) {
    return (box, ctx) => {
      const narrow = (box.clientWidth || 600) < 480, n = M.R.length;
      const yTicks = n > 12 ? null : M.R.map((_, i) => i).filter(i => !narrow || n <= 6 || (n - 1 - i) % 2 === 0);   // narrow: every other row, the last one kept
      return window.CVW.surface(shell(box, note(M, '3d')), M.grid, {
        camera: ctx.camera, mesh: M.C.x.length <= 40, yTicks, height: 320, tip: d => tip(M, d),
        yFmt: tickName(M, narrow ? 8 : 10), zFmt: compact,   // short labels: long ones run under the colour bar / off the frame at 375 px
      });
    };
  }
  /* #8 ordered grids: the cross-section — one line per chosen year across the ordered rows (the shape of the
     distribution and how it moved), which neither the time lines nor the heat map show directly */
  function crossView(M) {
    const ok = M.C.x.map((_, k) => M.R.filter(r => fin(r.z[k])).length >= Math.max(2, Math.ceil(M.R.length / 2)));
    const valid = M.C.x.map((_, k) => k).filter(k => ok[k]);
    if (valid.length < 2) return null;
    const want = valid.length <= 5 ? valid : [0, 0.25, 0.5, 0.75, 1].map(f => valid[Math.round(f * (valid.length - 1))]);
    const ks = [...new Set(want)];
    const name = k => M.C.label(k) + (M.C.yearly && k === M.C.x.length - 1 ? ' (so far)' : '');
    const ends = k => { const on = M.R.map((r, i) => ({ r, i })).filter(o => fin(o.r.z[k])); return on.length >= 2 ? [on[0], on[on.length - 1]] : null; };
    const k0 = ks[0], k1 = ks[ks.length - 1], e1 = ends(k1), e0 = ends(k0);
    let txt = `One line per year across the ${M.rowNoun}s in order (${M.R[0].name} → ${M.R[M.R.length - 1].name}): the shape of the spread and how it moved.`;
    if (e1 && e1[0].r.z[k1] > 0) {
      const r1 = e1[1].r.z[k1] / e1[0].r.z[k1];
      const r0 = e0 && e0[0].r === e1[0].r && e0[1].r === e1[1].r && e0[0].r.z[k0] > 0 ? e0[1].r.z[k0] / e0[0].r.z[k0] : null;
      txt += ` In ${name(k1)}: ${e1[1].r.name} ${M.fmt(e1[1].r.z[k1])} vs ${e1[0].r.name} ${M.fmt(e1[0].r.z[k1])} — ${r1.toFixed(1)}×` +
        (r0 ? ` (${r0.toFixed(1)}× in ${name(k0)}).` : '.');
    }
    if (M.C.yearly) txt += ' Monthly prints are averaged by calendar year.';
    return box => window.CVW.curves(shell(box, txt), M.grid, {
      by: 'col', lines: ks.map(k => M.C.x[k]), height: 260, labels: false, hTicks: M.R.map((_, i) => i),
      hFmt: tickName(M), lineName: v => name(M.C.x.indexOf(v)),
      tip: d => tip(M, d),
    });
  }
  /* #11 stacked bars: each part as a line; each part's share of the column total */
  function stackViews(M) {
    const tot = M.C.x.map((_, k) => M.R.reduce((a, r) => a + (fin(r.z[k]) ? r.z[k] : 0), 0));
    const anyNeg = M.R.some(r => r.z.some(v => fin(v) && v < 0));
    const curves = box => {
      const big = M.R.map((r, i) => ({ r, i, v: r.z[lastIdx(r.z)] })).filter(o => fin(o.v)).sort((a, b) => b.v - a.v)[0];
      const k = big ? lastIdx(big.r.z) : -1;
      const txt = `Each part of the stacked bar as its own line, so a part that grows or shrinks is easy to follow.` +
        (big && tot[k] > 0 && !anyNeg ? ` Largest in ${M.C.label(k)}: ${big.r.name}, ${M.fmt(big.v)} — ${(big.v / tot[k] * 100).toFixed(0)}% of the total.` : '');
      const hT = M.C.years || M.C.yearly ? null : M.C.x.filter((_, i) => i % Math.max(1, Math.ceil(M.C.x.length / 8)) === 0);
      return window.CVW.curves(shell(box, txt), M.grid, {
        height: 250, labels: false, lineName: i => M.R[i] ? M.R[i].name : '', hTicks: hT || undefined, hFmt: M.grid.xFmt, tip: d => tip(M, { x: d.x, y: d.y }),
      });
    };
    if (anyNeg) return [{ key: 'curves', label: 'Curves', tip: 'one line per part', draw: curves },
      { key: 'heat', label: 'Heat map', tip: 'part × period, coloured by value', draw: heatView(M) }];
    const share = M.R.map(r => r.z.map((v, k) => (fin(v) && tot[k] > 0 ? v / tot[k] * 100 : null)));
    const SG = Object.assign({}, M.grid, { z: share, diverging: false, zLabel: 'share of the total, %', zFmt: v => v.toFixed(1) + '%' });
    const heatShare = box => {
      const k0 = M.C.x.findIndex((_, k) => tot[k] > 0), k1 = (() => { for (let k = M.C.x.length - 1; k >= 0; k--) if (tot[k] > 0) return k; return -1; })();
      let mv = null;
      if (k0 >= 0 && k1 > k0) M.R.forEach((r, i) => { const a = share[i][k0], b = share[i][k1]; if (fin(a) && fin(b) && (!mv || Math.abs(b - a) > Math.abs(mv.b - mv.a))) mv = { r, a, b }; });
      const txt = `Each column adds to 100%: every part's share of that ${M.C.yearly ? 'year' : 'period'}'s total; brighter = bigger share.` +
        (mv ? ` Biggest shift: ${mv.r.name}, ${mv.a.toFixed(1)}% in ${M.C.label(k0)} → ${mv.b.toFixed(1)}% in ${M.C.label(k1)}.` : '');
      return window.CVW.heat(shell(box, txt), SG, { rowHeight: rowH(M.R.length), tip: d => tip(M, d, (share[Math.round(d.y)] || [])[M.C.x.indexOf(d.x)]) });
    };
    return [{ key: 'curves', label: 'Curves', tip: 'one line per part', draw: curves },
      { key: 'heat', label: 'Heat map', tip: "each part's share of the total", draw: heatShare }];
  }

  function block(box, d, ctx) {
    let frag = null;
    try {
      if (!box || !d || !gate()) return false;
      ctx = ctx || {};
      const kind = kindOf(d, ctx);
      if (!kind || !box.firstChild) return false;
      const M = model(d, Object.assign({ selfName: ctx.country === 'cn' ? 'China' : 'Singapore' }, ctx), kind);
      if (!M) return false;
      let views;
      if (kind === 'stack') views = stackViews(M);
      else if (kind === 'peers') views = [{ key: 'heat', label: 'Heat map', tip: 'countries ranked by the latest year, coloured by value', draw: heatView(M) }];
      else {
        views = [{ key: 'heat', label: 'Heat map', tip: 'row × period, coloured by value', draw: heatView(M) }];
        if (kind === 'grid3d') {
          const cross = crossView(M);
          if (cross) views.push({ key: 'curves', label: 'Curves', tip: 'one line per chosen year across the rows, in order', draw: cross });
          if (window.S3D && window.S3D.surface) views.push({ key: '3d', label: '3D', tip: 'the grid as a surface — drag to rotate', draw: view3d(M) });
        }
      }
      frag = document.createDocumentFragment();
      while (box.firstChild) frag.appendChild(box.firstChild);          // the chart app.js just drew = the primary view
      const prim = { key: 'chart', label: d.type === 'bar' ? 'Bars' : 'Lines', tip: 'the chart as published', draw: b => { b.appendChild(frag); } };
      const m = window.CVW.mount(box, { id: `nation.${ctx.country || 'sg'}.${ctx.tab || ''}.${slug(d.title)}`, primary: 'chart', views: [prim].concat(views) });
      if (!m) { box.appendChild(frag); return false; }
      return true;
    } catch (e) {
      console.error('NationViews', e);
      if (frag && frag.firstChild && box) { box.innerHTML = ''; box.appendChild(frag); }   // never lose the primary chart
      return false;
    }
  }

  window.NationViews = { block, gate, _kindOf: kindOf, _model: model };   // _* = for tests
})();
