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
      return { label: txt(k.querySelector('.k')), v: val.trim(), u: txt(u), asof: txt(k.querySelector('.asof')) };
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
})();
