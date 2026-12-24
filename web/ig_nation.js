/* ◧ INFOGRAPHICS · Nation Tracker — pictures for the money-basis switch and the "% of GDP" method notes (rollout
   lane ig-sites, 2026-11-20). Passes on top of the kit in web/infographics.js, a byte-identical copy of the
   Cockpit's (sp500-dashboard/tests/test_ig_sites.py guards the copy). Hook-in only: reads what app.js and
   tip_cards.js already rendered, never edits them, fetches nothing. Provenance text is left as published.
   Remove the ig_nation script tag + css link in index.html to undo this file alone. */
(function () {
  'use strict';
  var IG = window.IG;
  if (!IG || !IG.pass) return;
  var esc = IG.esc, num = IG.num, flow = IG.flow, fig = IG.fig;
  var CUR = /(S\$|CN¥|US\$|HK\$|RMB|¥|€|£)/;

  function txt(el) { return el ? el.textContent.replace(/\s+/g, ' ').trim() : ''; }
  function fx(v, d) { return (v == null || !isFinite(v)) ? '—' : v.toFixed(d == null ? 1 : d); }
  function country() { var s = document.getElementById('countrySel'); return s ? s.value : ''; }
  function tab() { return (location.hash || '#home').split(/[?&]/)[0]; }
  /* a KPI tile as printed: label, the number, its unit and the period */
  function tiles(kp) {
    return [].slice.call(kp.querySelectorAll(':scope > .kpi')).map(function (k) {
      var v = k.querySelector('.v'), u = v && v.querySelector('span'), val = '';
      if (v) for (var n = v.firstChild; n; n = n.nextSibling) if (n.nodeType === 3) val += n.nodeValue;
      return { label: txt(k.querySelector('.k')), v: val.trim(), u: txt(u), asof: txt(k.querySelector('.asof')), d: txt(k.querySelector('.d')) };
    });
  }
  function keyOf(t) { return [country(), tab(), t.label, t.asof].join('|'); }
  /* "134.8" + "S$b" → "S$134.8b"; anything else stays "value unit" */
  function money(v, u) {
    var m = String(u || '').match(CUR);
    if (!m) return v + (u ? ' ' + u : '');
    var rest = u.replace(CUR, '').trim();
    return /^(b|bn|m|mn|tn|k)$/i.test(rest) ? m[1] + v + rest : v + ' ' + u;
  }
  var NOM = {};                                   // nominal tiles seen this session, by country|tab|label|period

  /* ═══ 1a · remember the nominal tiles whenever a tab renders in nominal ═══ */
  IG.pass('nation-tiles', '.kpis', function (kp) {
    var nx = kp.nextElementSibling;
    if (nx && nx.classList.contains('basiscap')) return true;          // a restated render: nothing nominal to keep
    tiles(kp).forEach(function (t) { if (CUR.test(t.u) && num(t.v) != null) NOM[keyOf(t)] = t; });
  });

  /* ═══ 1b · Money series switched off Nominal: the verdict stays nominal, the tiles move ═══
     A before → after pair with the tiles' own numbers (nominal remembered from this session's nominal render, or
     read off the verdict sentence that quotes it), then the first tile's conversion as one sum. */
  function fromVerdict(host, t) {
    var v = host.querySelector('.verdict'), vt = txt(v), lab = t.label.toLowerCase();
    if (!vt || lab.length < 4) return null;
    var i = vt.toLowerCase().indexOf(lab);
    if (i < 0) return null;
    var m = vt.slice(i + lab.length, i + lab.length + 48).match(/^[^.;]*?(S\$|CN¥|US\$|HK\$|RMB|¥|€|£)\s?(-?[\d,]+(?:\.\d+)?)\s?(b|bn|m|mn|tn)\b/);
    return m ? { label: t.label, v: m[2], u: m[1] + m[3], asof: t.asof, from: 'verdict' } : null;
  }
  IG.pass('nation-basis', '.basiscap', function (cap) {
    var kp = cap.previousElementSibling, host = cap.parentElement;
    if (!kp || !kp.classList.contains('kpis')) return true;
    var chip = document.querySelector('.basisbar .chip.on'), mode = chip ? chip.getAttribute('data-basis') : '';
    var modeLab = chip ? txt(chip) : 'restated';
    var rows = [];
    tiles(kp).forEach(function (t) {
      if (!/\(\d{4} |% of GDP|\/person/.test(t.u)) return;              // only tiles the switch restated
      var n = NOM[keyOf(t)] || fromVerdict(host, t);
      var nv = n ? num(n.v) : null, rv = num(t.v);
      if (nv == null || rv == null || nv === 0) return;
      if ((mode === 'real') && (rv / nv < 0.3 || rv / nv > 1.6)) return;   // a verdict number that is not this tile
      rows.push({ label: t.label, nom: money(n.v, n.u), res: t.v + ' ' + t.u, nv: nv, rv: rv, nu: n.u, asof: t.asof });
    });
    if (!rows.length) return true;
    rows = rows.slice(0, 4);
    function list(key) {
      return rows.map(function (r) { return '<div class="ign-r"><span>' + esc(r.label) + (r.asof ? ' <small>' + esc(r.asof) + '</small>' : '') + '</span><b>' + esc(r[key]) + '</b></div>'; }).join('');
    }
    var pr = IG.pair({ t: 'Nominal <small>— what the verdict text quotes</small>', b: list('nom') },
      { t: esc(modeLab) + ' <small>— what the tiles show now</small>', b: list('res') });
    var r0 = rows[0], per = r0.rv / r0.nv, scale = /b/i.test(r0.nu.replace(CUR, '')) ? 1e9 : /m/i.test(r0.nu.replace(CUR, '')) ? 1e6 : 1;
    var sym = (r0.nu.match(CUR) || [''])[0], strip = '';
    if (mode === 'real') {
      strip = flow([{ k: esc(r0.label) + ', nominal', v: esc(r0.nom) }, '×', { k: 'Price-level factor', v: fx(per, 3), s: 'base-year prices ÷ that year’s (CPI)' }, '=', { k: 'In constant dollars', v: esc(r0.res) }]);
    } else if (mode === 'pctgdp' && r0.rv) {
      var gdp = r0.nv / (r0.rv / 100);
      strip = flow([{ k: esc(r0.label), v: esc(r0.nom) }, '÷', { k: 'Nominal GDP', v: '≈ ' + esc(sym) + fx(gdp, 0) + (scale === 1e9 ? 'b' : scale === 1e6 ? 'm' : ''), s: 'the GDP this switch divides by' }, '=', { k: 'Share of GDP', v: esc(r0.res) }]);
    } else if (mode === 'percap' && r0.rv) {
      var ppl = r0.nv * scale / r0.rv;
      strip = flow([{ k: esc(r0.label), v: esc(r0.nom) }, '÷', { k: 'People', v: '≈ ' + fx(ppl / 1e6, 2) + 'm', s: 'total population' }, '=', { k: 'Per person', v: esc(r0.res) }]);
    }
    cap.insertAdjacentHTML('afterend', fig('Same money, two yardsticks: the verdict keeps <b>nominal</b> dollars (the money of each year); the tiles now show <b>' + esc(modeLab) + '</b>.', pr + strip, { cls: 'ign-fig ign-basis' }));
  });

  /* ═══ 2 · "% of GDP" method notes as one division ═══
     Where a provenance note says how this tab's GDP ratio is made, the verdict's own figure is worked through it:
     either the GDP the ministry's ratio implies (P&L, Defence), or debt ÷ the calendar-year GDP (Balance Sheet). The
     note itself stays as published. */
  var MONEY_PCT = /(S\$|CN¥|US\$|HK\$|RMB|¥|€|£)\s?(-?[\d,]+(?:\.\d+)?)\s?(b|bn|tn)\b([^.%]{0,48}?)(\d+(?:\.\d+)?)% of GDP/g;
  function labelBefore(vt, idx, title) {
    var w = vt.slice(Math.max(0, idx - 60), idx).replace(/[():,]/g, ' ').trim().split(/\s+/);
    var out = [];
    for (var i = w.length - 1; i >= 0 && out.length < 3; i--) {
      if (/^(is|was|of|at|the|a|an|on|in|runs|estimated|stands)$/i.test(w[i])) { if (out.length) break; else continue; }
      if (!/^[A-Za-z&-]+$/.test(w[i])) break;
      out.unshift(w[i]);
    }
    var l = out.join(' ');
    if (!l || /budget$/i.test(l)) l = title;                           // "the Singapore budget: S$24.9b" = this tab's line
    return l ? l.charAt(0).toUpperCase() + l.slice(1) : 'This figure';
  }
  IG.pass('nation-gdp', '.verdict', function (v) {
    var host = v.parentElement;
    if (!host || v.nextElementSibling && v.nextElementSibling.classList.contains('ign-gdp')) return true;
    var notes = [].slice.call(host.querySelectorAll('.src > div')).map(txt).join(' ');
    if (!notes) return true;
    var vt = txt(v.querySelector('p') || v), title = txt(v.querySelector('h1')).replace(/,\s*(FY)?\d{4}.*$/, '');
    var imp = notes.match(/about\s+(S\$|CN¥|US\$|HK\$|RMB|¥|€|£)\s?([\d,]+(?:\.\d+)?)\s?(b|bn|tn)\s+implied/i);
    var own = notes.match(/divided by [^.]*?nominal GDP for that same calendar year \((\d{4}):\s*(S\$|CN¥|US\$|HK\$|RMB|¥|€|£)\s?([\d,]+(?:\.\d+)?)\s?(b|bn|tn)\)/i);
    if (!imp && !own) return true;
    var m, hit = null;
    MONEY_PCT.lastIndex = 0;
    while ((m = MONEY_PCT.exec(vt))) {
      var x = num(m[2]), pc = +m[5];
      if (x == null || !pc) continue;
      if (imp && Math.abs(x / (pc / 100) - num(imp[2])) / num(imp[2]) < 0.03) { hit = { m: m, x: x, pc: pc, kind: 'imp' }; break; }
      if (own && Math.abs(x / num(own[3]) * 100 - pc) < 1) { hit = { m: m, x: x, pc: pc, kind: 'own' }; break; }
    }
    if (!hit) return true;
    var sym = hit.m[1], unit = hit.m[3], lab = labelBefore(vt, hit.m.index, title), xs = esc(sym + hit.m[2] + unit);
    var body, cap;
    if (hit.kind === 'imp') {
      var g = num(imp[2]);
      body = flow([{ k: esc(lab), v: xs }, '÷', { k: 'Its % of GDP', v: fx(hit.pc, 1) + '%', s: 'the ministry’s own published ratio' }, '=',
        { k: 'GDP that ratio rests on', v: '≈ ' + esc(imp[1] + imp[2] + imp[3]), s: 'a budget-time estimate' }]);
      cap = 'The % of GDP here is the ministry’s own ratio, so it rests on the GDP the ministry used (≈ ' + esc(imp[1] + fx(g, 0) + imp[3])
        + '). Other tabs divide by the statistics office’s outturn, so the same spending can read a little differently there.';
    } else {
      var gy = own[1], gv = esc(own[2] + own[3] + own[4]);
      body = flow([{ k: esc(lab), v: xs }, '÷', { k: 'Nominal GDP, ' + esc(gy), v: gv, s: 'same calendar year' }, '=', { k: 'Share of GDP', v: fx(hit.x / num(own[3]) * 100, 0) + '%' }]);
      cap = 'Computed on this tab: the end-of-year figure divided by that calendar year’s nominal GDP. Years with no published GDP stay blank.';
    }
    v.insertAdjacentHTML('afterend', '<div class="ign-gdp">' + IG.fold('◧ How this tab’s “% of GDP” is worked out', fig(cap, body, { cls: 'ign-fig' }), 'ign-gdp' + tab()) + '</div>');
  });

  /* ═══ 3 · Home: the money tiles as three pictures ═══
     (a) where the spending power comes from (SG: revenue + returns on reserves) or how spending is paid (CN: revenue
     + the raw gap), as a sum and a 100% bar; (b) every money tile per 100 of output; (c) what moved over the year,
     one bar per ▲/▼ tile. Reads only the printed tiles (GDP from its tile, else from the verdict sentence). Each sum
     is checked against a figure the page prints, and a part whose check fails is left out rather than drawn wrong.
     Nominal views only: a restated render puts .basiscap between the tiles and the heading, so this never matches. */
  var SCALE = { k: 1e3, m: 1e6, mn: 1e6, b: 1e9, bn: 1e9, tn: 1e12, billion: 1e9, trillion: 1e12 };
  function moneyOf(t) {
    var m = String(t.u || '').match(/^(S\$|CN¥|US\$|HK\$|RMB|¥|€|£)\s?(b|bn|m|mn|tn|k)$/i), v = num(t.v);
    return m && v != null ? { sym: m[1], unit: m[2], x: v * SCALE[m[2].toLowerCase()] } : null;
  }
  function dp(s) { return (String(s).split('.')[1] || '').length; }
  function amt(sym, x, unit, d) { var y = x / SCALE[unit.toLowerCase()]; return sym + fx(y, d != null ? d : Math.abs(y) >= 100 ? 0 : Math.abs(y) >= 10 ? 1 : 2) + unit; }
  function shown(t, m) { return m.sym + t.v + m.unit; }        // a tile's money exactly as printed
  function small(t) { return t.asof ? ' <small>' + esc(t.asof) + '</small>' : ''; }
  function gdpOf(list, host) {
    for (var i = 0; i < list.length; i++) {
      if (/^(\d{4}\s)?GDP$/i.test(list[i].label)) { var g = moneyOf(list[i]); if (g) { g.asof = list[i].asof; g.d = dp(list[i].v); return g; } }
    }
    var m = txt(host.querySelector('.verdict')).match(/economy of (S\$|CN¥|US\$|HK\$|RMB|¥|€|£)\s?([\d,]+(?:\.\d+)?)\s?(trillion|billion|tn|bn|b)\b/i);
    if (!m) return null;
    var u = m[3].toLowerCase(), unit = u === 'trillion' ? 'tn' : u === 'billion' || u === 'bn' ? 'b' : u;
    return { sym: m[1], unit: unit, x: num(m[2]) * SCALE[u], asof: '', d: dp(m[2]) };
  }
  function isHome() { return /^#[a-z]{2}\/sources$/.test(tab()); }      // the older home pages, since 2026-12-24

  IG.pass('nation-home', '#main > .kpis + h2', function (h2) {
    if (!isHome()) return true;
    var kp = h2.previousElementSibling, host = h2.parentElement, list = tiles(kp), parts = [];
    function find(re) { for (var i = 0; i < list.length; i++) if (re.test(list[i].label)) return list[i]; return null; }
    var gdp = gdpOf(list, host);

    /* (a) where the money comes from */
    var rev = find(/^revenue$/i), ir = find(/investment returns/i), ex = find(/^expenditure$/i), gap = find(/gap/i);
    var mr = rev && moneyOf(rev), mi = ir && moneyOf(ir), me = ex && moneyOf(ex), mg = gap && moneyOf(gap);
    var share = ir && ir.d.match(/(\d+(?:\.\d+)?)% of resources/);
    if (mr && mi && share && mr.sym === mi.sym && Math.abs(mi.x / (mr.x + mi.x) * 100 - +share[1]) < 0.6) {
      var sp = +share[1], tot = mr.x + mi.x, sym = mr.sym;
      parts.push(fig('The verdict’s <b>spending power</b> is two streams added up: what the year raises, plus what past reserves earn. For every '
        + esc(sym) + '100 the budget can spend, about <b>' + esc(sym) + fx(sp, 0) + '</b> comes from those returns, not from tax.',
        flow([{ k: 'Revenue' + small(rev), v: esc(shown(rev, mr)), s: 'taxes, fees and charges' }, '+',
          { k: 'Investment returns', v: esc(shown(ir, mi)), s: 'returns on past reserves', tone: 'acc' }, '=',
          { k: 'Spending power', v: '≈ ' + esc(amt(sym, tot, mr.unit, Math.max(dp(rev.v), dp(ir.v)))), tone: 'res' }])
        + IG.split([{ k: 'Each ' + esc(sym) + '100 of it', segs: [{ w: 100 - sp, lab: esc(sym) + fx(100 - sp, 0), tone: 'mid' }, { w: sp, lab: esc(sym) + fx(sp, 0), tone: 'acc' }], s: fx(sp, 1) + '% from reserves' }],
          { key: [{ tone: 'mid', label: 'revenue' }, { tone: 'acc', label: 'investment returns' }] }),
        { cls: 'ign-fig', title: 'Where the spending power comes from' }));
    } else if (mr && me && mg && mr.sym === me.sym && me.sym === mg.sym && Math.abs(me.x - mr.x - mg.x) <= 0.02 * Math.abs(mg.x) && me.x > 0) {
      var sym2 = me.sym, rs = mr.x / me.x * 100;
      parts.push(fig('Spending minus revenue is the <b>raw gap</b> the tile prints. For every ' + esc(sym2) + '100 spent, about <b>' + esc(sym2)
        + fx(rs, 0) + '</b> came from revenue and <b>' + esc(sym2) + fx(100 - rs, 0) + '</b> is the gap, covered by other means (see the budget tabs for how).',
        flow([{ k: 'Expenditure' + small(ex), v: esc(shown(ex, me)) }, '−', { k: 'Revenue' + small(rev), v: esc(shown(rev, mr)) }, '=',
          { k: 'Raw gap', v: esc(shown(gap, mg)), s: gap.d ? esc(gap.d) : '', tone: 'res' }])
        + IG.split([{ k: 'Each ' + esc(sym2) + '100 spent', segs: [{ w: rs, lab: esc(sym2) + fx(rs, 0), tone: 'mid' }, { w: 100 - rs, lab: esc(sym2) + fx(100 - rs, 0), tone: 'acc' }], s: fx(100 - rs, 1) + '% gap' }],
          { key: [{ tone: 'mid', label: 'paid from revenue' }, { tone: 'acc', label: 'raw gap' }] }),
        { cls: 'ign-fig', title: 'How the spending is paid' }));
    }

    /* (b) per 100 of output */
    if (gdp) {
      var rows = [];
      list.forEach(function (t) {
        if (/GDP$/i.test(t.label) && !/\//.test(t.label) || /^…/.test(t.label)) return;
        var m = moneyOf(t), said = (t.d || '').match(/(\d+(?:\.\d+)?)% of GDP/), v = null, how = '', lab = '';
        if (m && m.sym === gdp.sym) { v = said ? +said[1] : m.x / gdp.x * 100; how = said ? 'as printed' : '≈ worked here'; lab = said ? said[1] : ''; }
        else if (/\/\s?GDP$/i.test(t.label) && /%/.test(t.u) && num(t.v) != null) { v = num(t.v); how = 'as printed'; lab = t.v; }
        if (v == null || !isFinite(v) || v <= 0) return;
        rows.push({ k: esc(t.label.replace(/\s*\/\s*GDP$/i, '')) + small(t), v: v, lab: esc(lab || fx(v, v < 10 ? 1 : 0)), tag: how });
      });
      rows.sort(function (a, b) { return b.v - a.v; });
      if (rows.length >= 3) {
        var gs = esc(amt(gdp.sym, gdp.x, gdp.unit, gdp.d));
        parts.push(fig('Each money tile against the size of the economy (GDP ' + gs + (gdp.asof ? ', ' + esc(gdp.asof) : '') + '): the number is how many '
          + esc(gdp.sym) + ' out of every <b>' + esc(gdp.sym) + '100</b> the economy produced in a year. Ratios a tile prints are used as printed; the rest are worked here (≈) and mix years where the tiles do.',
          IG.bars(rows.slice(0, 8)), { cls: 'ign-fig', title: 'Per ' + esc(gdp.sym) + '100 of output' }));
      }
    }

    /* (c) what moved over the year */
    var mv = [];
    list.forEach(function (t) {
      var m = (t.d || '').match(/([▲▼])\s?(\d+(?:\.\d+)?)%\s*(real\s+)?YoY/i);
      if (!m) return;
      var v = (m[1] === '▼' ? -1 : 1) * +m[2], cur = (t.label.match(/^([A-Z]{3})\s?\/\s?USD$/) || [])[1];
      var note = m[3] ? 'after inflation' : cur ? (v < 0 ? 'fewer ' + cur + ' per US$: a stronger ' + cur : 'more ' + cur + ' per US$: a weaker ' + cur) : '';
      mv.push({ k: esc(t.label) + small(t), v: v, lab: IG.sg(v, dp(m[2]), '%'), tone: 'acc', s: note });
    });
    mv.sort(function (a, b) { return b.v - a.v; });
    if (mv.length >= 3) parts.push(fig('Every tile that carries a change on a year earlier, on one scale. Bars right of the orange line rose, bars left of it fell; the colour says nothing about good or bad.',
      IG.dbars(mv, { axis: ['fell', 'rose'] }), { cls: 'ign-fig', title: 'What moved over the year' }));

    if (!parts.length) return true;
    h2.insertAdjacentHTML('beforebegin', '<div class="ign-home">' + IG.fold('◧ These numbers as pictures — where the money comes from, per ' + esc(gdp ? gdp.sym : '') + '100 of output, what moved', parts.join(''), 'ign-home' + country()) + '</div>');
  });

})();
