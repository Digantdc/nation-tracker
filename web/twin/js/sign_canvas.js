/* Singapore twin — canvas sprites for signage and street furniture (lane U1). Pure drawing, no Cesium: every function
   returns an HTMLCanvasElement sized in pixels plus the metres it should span (`m` = [widthM, heightM]) so billboards can
   use sizeInMeters. Canvases are cached by key; callers keep the atlas small by reusing them. */
const cache = new Map();
const DPR = 2;                                  // crisp text when a sprite fills a few hundred device pixels
const FONT = '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif';

function cv(w, h, dpr = DPR) { const c = document.createElement("canvas"); c.width = Math.ceil(w * dpr); c.height = Math.ceil(h * dpr); const ctx = c.getContext("2d"); ctx.scale(dpr, dpr); return [c, ctx]; }
function rr(ctx, x, y, w, h, r) { ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); }
function fitFont(ctx, text, maxW, size, weight = 700) { let s = size; do { ctx.font = `${weight} ${s}px ${FONT}`; if (ctx.measureText(text).width <= maxW || s <= 7) break; s -= 1; } while (true); return s; }
function memo(key, fn) { if (cache.has(key)) return cache.get(key); const v = fn(); cache.set(key, v); return v; }
export const spriteCacheSize = () => cache.size;

/* Street-name blade sign: Singapore green board, white upper-case text, one row per road, on a 2.4 m pole.
   Metres: board 1.3 m wide, 0.26 m per row; pole 2.4 m. */
export function bladeSign(names) {
  const key = "blade:" + names.join("|");
  return memo(key, () => {
    const rows = names.slice(0, 4), rowH = 20, pad = 6, w = 120, boardH = rows.length * rowH + 5, poleH = 64, h = boardH + poleH;
    const [c, ctx] = cv(w, h, 1.5);
    // pole
    ctx.fillStyle = "#6b7280"; ctx.fillRect(w / 2 - 2.5, boardH - 2, 5, poleH + 2);
    // board
    rr(ctx, 1, 1, w - 2, boardH - 2, 4); ctx.fillStyle = "#0b6b3a"; ctx.fill(); ctx.lineWidth = 1.5; ctx.strokeStyle = "#ffffff"; ctx.stroke();
    ctx.fillStyle = "#ffffff"; ctx.textBaseline = "middle"; ctx.textAlign = "center";
    rows.forEach((n, i) => { const t = String(n).toUpperCase(); fitFont(ctx, t, w - pad * 2, 12, 700); ctx.fillText(t, w / 2, 3 + rowH * i + rowH / 2); });
    const mW = 1.3, mH = mW * h / w;              // keep the aspect; pole ≈ 2.4 m
    return { canvas: c, m: [mW, mH] };
  });
}

/* Expressway exit board (gantry): "EXIT 12" on the left, destinations stacked on the right; two legs below.
   Metres: board 6 m × 1.6 m, legs 6 m. */
export function exitBoard(ref, dests) {
  const key = "exit:" + ref + "|" + dests.join("|");
  return memo(key, () => {
    const lines = dests.slice(0, 3), w = 300, boardH = 80, legH = 150, h = boardH + legH;
    const [c, ctx] = cv(w, h, 1);
    ctx.fillStyle = "#4b5563"; ctx.fillRect(14, boardH - 4, 8, legH + 4); ctx.fillRect(w - 22, boardH - 4, 8, legH + 4); ctx.fillRect(14, boardH - 4, w - 28, 6);
    rr(ctx, 1, 1, w - 2, boardH - 2, 6); ctx.fillStyle = "#0a7a3b"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = "#ffffff"; ctx.stroke();
    ctx.fillStyle = "#ffffff"; ctx.textBaseline = "middle";
    const hasRef = ref != null && ref !== "";
    if (hasRef) {
      ctx.textAlign = "center"; ctx.font = `600 13px ${FONT}`; ctx.fillText("EXIT", 48, 26);
      ctx.font = `800 ${String(ref).length > 2 ? 30 : 36}px ${FONT}`; ctx.fillText(String(ref), 48, 60);
      ctx.fillRect(94, 10, 1.5, boardH - 20);
    }
    const x0 = hasRef ? 106 : 14, maxW = w - x0 - 12;
    ctx.textAlign = "left";
    if (!lines.length) { fitFont(ctx, "EXIT", maxW, 26, 700); ctx.fillText("EXIT", x0, boardH / 2); }
    else lines.forEach((t, i) => { const size = lines.length === 1 ? 26 : lines.length === 2 ? 22 : 18; fitFont(ctx, t, maxW, size, 700); ctx.fillText(t, x0, boardH / 2 + (i - (lines.length - 1) / 2) * (size + 6)); });
    const mW = 6, mH = mW * h / w;
    return { canvas: c, m: [mW, mH] };
  });
}

/* Official traffic sign face from a sign_codes.json definition {name, kind, shape, colour, text}. The E2 palette is
   #c8102e red (prohibitory/regulatory), #1c4fa0 blue (mandatory/info), #0b7a3b green (directional), #666666 grey (other).
   0.9 m face on a 2.2 m pole. */
function rgb(hex) { const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || ""); return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [102, 102, 102]; }
export function trafficSignFace(code, def) {
  const key = "sign:" + code;
  return memo(key, () => {
    const d = def || {}, kind = d.kind || "other", shape = d.shape || "rect", colour = d.colour || "#666666", [r0, g0, b0] = rgb(colour);
    const red = r0 > 150 && g0 < 90, blue = b0 > 110 && r0 < 90 && g0 < 120, green = g0 > 90 && r0 < 60, yellow = r0 > 200 && g0 > 160 && b0 < 90;
    const text = d.text || (d.name && d.name.length <= 16 ? d.name : null) || code;
    const S = 72, poleH = 84, w = S, h = S + poleH; const [c, ctx] = cv(w, h, 1.5);
    ctx.fillStyle = "#6b7280"; ctx.fillRect(S / 2 - 2, S - 3, 4, poleH + 3);
    const cx = S / 2, cy = S / 2, r = S / 2 - 3; ctx.lineJoin = "round";
    const paint = (fill, border, lw = 3) => { ctx.fillStyle = fill; ctx.fill(); ctx.lineWidth = lw; ctx.strokeStyle = border; ctx.stroke(); };
    let dark = false;
    if (shape === "octagon") { ctx.beginPath(); for (let i = 0; i < 8; i++) { const a = Math.PI / 8 + i * Math.PI / 4; ctx.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a)); } ctx.closePath(); paint("#c8102e", "#ffffff"); }
    else if (shape === "triangle") {
      const inv = /give way|yield/i.test(d.name || "") || kind === "regulatory";
      ctx.beginPath(); if (inv) { ctx.moveTo(cx - r, cy - r * 0.72); ctx.lineTo(cx + r, cy - r * 0.72); ctx.lineTo(cx, cy + r * 0.86); } else { ctx.moveTo(cx, cy - r * 0.86); ctx.lineTo(cx + r, cy + r * 0.72); ctx.lineTo(cx - r, cy + r * 0.72); }
      ctx.closePath(); paint("#ffffff", "#c8102e", 9); dark = true;
    }
    else if (shape === "circle") { ctx.beginPath(); ctx.arc(cx, cy, r, 0, Math.PI * 2); if (blue) paint("#1c4fa0", "#ffffff"); else if (green) paint("#0b7a3b", "#ffffff"); else { paint("#ffffff", "#c8102e", 9); dark = true; } }
    else if (shape === "square" && (yellow || kind === "warning")) { ctx.save(); ctx.translate(cx, cy); ctx.rotate(Math.PI / 4); const s = r * 1.36; ctx.beginPath(); ctx.rect(-s / 2, -s / 2, s, s); paint("#f5c518", "#111111"); ctx.restore(); dark = true; }
    else if (green || kind === "directional") { rr(ctx, 3, 14, S - 6, S - 28, 5); paint("#0b7a3b", "#ffffff"); }
    else if (blue || kind === "info") { rr(ctx, 3, 3, S - 6, S - 6, 6); paint("#1c4fa0", "#ffffff"); }
    else if (red) { rr(ctx, 3, 3, S - 6, S - 6, 6); paint("#ffffff", "#c8102e", 8); dark = true; }
    else { rr(ctx, 3, 3, S - 6, S - 6, 6); paint("#f8fafc", "#4b5563"); dark = true; }
    ctx.fillStyle = dark ? "#111111" : "#ffffff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    const words = String(text).split(/\s+/); const lines = words.length > 2 ? [words.slice(0, Math.ceil(words.length / 2)).join(" "), words.slice(Math.ceil(words.length / 2)).join(" ")] : [String(text)];
    lines.forEach((t, i) => { const size = lines.length === 1 ? (t.length <= 4 ? 20 : 12) : 10; fitFont(ctx, t, S - 20, size, 800); ctx.fillText(t, cx, cy + (i - (lines.length - 1) / 2) * (size + 3) + (shape === "triangle" ? 4 : 0)); });
    const mW = 0.9, mH = mW * h / w;
    return { canvas: c, m: [mW, mH] };
  });
}
/* Two-lamp pedestrian signal head (red man / green man) on a 2.6 m pole. state ∈ red | green | off. */
export function pedSignalHead(state) {
  return memo("ped:" + state, () => {
    const w = 40, headH = 78, poleH = 180, h = headH + poleH; const [c, ctx] = cv(w, h);
    ctx.fillStyle = "#4b5563"; ctx.fillRect(w / 2 - 3, headH - 6, 6, poleH + 6);
    rr(ctx, 2, 2, w - 4, headH - 4, 7); ctx.fillStyle = "#111827"; ctx.fill(); ctx.strokeStyle = "#374151"; ctx.lineWidth = 1.5; ctx.stroke();
    [["red", "#ef4444", "#3b0a0a", 20], ["green", "#22c55e", "#063b1b", 56]].forEach(([name, on, off, cy]) => { ctx.beginPath(); ctx.arc(w / 2, cy, 13, 0, Math.PI * 2); ctx.fillStyle = state === name ? on : off; ctx.fill(); });
    const mW = 0.5, mH = mW * h / w;
    return { canvas: c, m: [mW, mH] };
  });
}
/* Grey back of a sign on its pole (shown when the camera is behind the face). */
export function signBack() {
  return memo("sign:back", () => { const S = 72, poleH = 84, h = S + poleH; const [c, ctx] = cv(S, h, 1.5);
    ctx.fillStyle = "#6b7280"; ctx.fillRect(S / 2 - 2, S - 3, 4, poleH + 3); rr(ctx, 5, 5, S - 10, S - 10, 5); ctx.fillStyle = "#9ca3af"; ctx.fill(); ctx.strokeStyle = "#4b5563"; ctx.lineWidth = 2; ctx.stroke();
    return { canvas: c, m: [0.9, 0.9 * h / S] }; });
}

/* Three-lamp traffic signal head on a 5 m pole. state ∈ red | amber | green | off. Metres: 0.5 m wide, ≈ 5.9 m tall. */
export function signalHead(state) {
  return memo("signal:" + state, () => {
    const w = 40, headH = 110, poleH = 360, h = headH + poleH; const [c, ctx] = cv(w, h);
    ctx.fillStyle = "#4b5563"; ctx.fillRect(w / 2 - 3, headH - 6, 6, poleH + 6);
    rr(ctx, 2, 2, w - 4, headH - 4, 7); ctx.fillStyle = "#111827"; ctx.fill(); ctx.strokeStyle = "#374151"; ctx.lineWidth = 1.5; ctx.stroke();
    const lamps = [["red", "#ef4444", "#3b0a0a"], ["amber", "#f59e0b", "#3a2a05"], ["green", "#22c55e", "#063b1b"]];
    lamps.forEach(([name, on, off], i) => { const cy = 20 + i * 35; ctx.beginPath(); ctx.arc(w / 2, cy, 13, 0, Math.PI * 2); ctx.fillStyle = state === name ? on : off; ctx.fill();
      if (state === name) { const g = ctx.createRadialGradient(w / 2, cy, 6, w / 2, cy, 19); g.addColorStop(0, on + "aa"); g.addColorStop(1, on + "00"); ctx.beginPath(); ctx.arc(w / 2, cy, 19, 0, Math.PI * 2); ctx.fillStyle = g; ctx.fill(); } });
    const mW = 0.5, mH = mW * h / w;
    return { canvas: c, m: [mW, mH] };
  });
}

/* Lamp post: thin 9 m pole with an arm; at night a warm glow around the luminaire. Metres: 2.4 m wide, 9.6 m tall. */
export function lampPost(night) {
  return memo("lamp:" + (night ? "n" : "d"), () => {
    const w = 60, h = 240; const [c, ctx] = cv(w, h, 1);
    ctx.strokeStyle = night ? "#9ca3af" : "#6b7280"; ctx.lineWidth = 3; ctx.lineCap = "round";
    ctx.beginPath(); ctx.moveTo(12, h); ctx.lineTo(12, 22); ctx.quadraticCurveTo(14, 8, 34, 10); ctx.stroke();
    ctx.fillStyle = night ? "#fde68a" : "#d1d5db"; rr(ctx, 30, 6, 20, 7, 3); ctx.fill();
    if (night) { const g = ctx.createRadialGradient(40, 12, 2, 40, 12, 26); g.addColorStop(0, "rgba(255,214,120,0.95)"); g.addColorStop(0.4, "rgba(255,190,80,0.45)"); g.addColorStop(1, "rgba(255,170,60,0)"); ctx.fillStyle = g; ctx.beginPath(); ctx.arc(40, 12, 26, 0, Math.PI * 2); ctx.fill(); }
    const mW = 2.4, mH = mW * h / w;
    return { canvas: c, m: [mW, mH] };
  });
}

/* Round icon with a short glyph for facilities (utilities, airports, ports). 48 px, meant for pixel-sized billboards. */
export function icon(glyph, colour, opts = {}) {
  const key = `icon:${glyph}:${colour}:${opts.shape || "disc"}`;
  return memo(key, () => {
    const S = 44; const [c, ctx] = cv(S, S); const cx = S / 2, cy = S / 2;
    ctx.beginPath();
    if (opts.shape === "square") rr(ctx, 4, 4, S - 8, S - 8, 8); else if (opts.shape === "diamond") { ctx.moveTo(cx, 3); ctx.lineTo(S - 3, cy); ctx.lineTo(cx, S - 3); ctx.lineTo(3, cy); ctx.closePath(); } else ctx.arc(cx, cy, S / 2 - 3, 0, Math.PI * 2);
    ctx.fillStyle = colour; ctx.fill(); ctx.lineWidth = 2.5; ctx.strokeStyle = "rgba(255,255,255,0.92)"; ctx.stroke();
    ctx.fillStyle = opts.dark ? "#111827" : "#ffffff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    fitFont(ctx, glyph, S - 12, glyph.length <= 2 ? 19 : 12, 800); ctx.fillText(glyph, cx, cy + 1);
    return { canvas: c, m: [S, S] };
  });
}

/* Stripe texture for zebra crossings / anchorage hatching: transparent + colour bands. */
export function stripes(colour, bands = 6, vertical = false) {
  return memo(`stripes:${colour}:${bands}:${vertical}`, () => {
    const S = 128; const [c, ctx] = cv(S, S); const bw = S / bands;
    ctx.fillStyle = colour;
    for (let i = 0; i < bands; i += 2) { if (vertical) ctx.fillRect(i * bw, 0, bw, S); else ctx.fillRect(0, i * bw, S, bw); }
    return { canvas: c, m: [S, S] };
  });
}

/* Runway surface texture: dark asphalt, white centreline dashes, threshold piano keys at both ends, no designators. */
export function runwayTexture() {
  return memo("runway", () => {
    const W = 1024, H = 128; const [c, ctx] = cv(W / DPR, H / DPR);   // cv scales by DPR → draw in 512×64 logical px
    const w = W / DPR, h = H / DPR;
    ctx.fillStyle = "#3a3d42"; ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = "#e5e7eb";
    for (let x = 60; x < w - 60; x += 24) ctx.fillRect(x, h / 2 - 1, 12, 2);        // centreline
    const keys = 8, kw = 3.2, gap = (h - 8) / keys;
    for (let i = 0; i < keys; i++) { const y = 4 + i * gap + gap * 0.2; ctx.fillRect(14, y, 28, gap * 0.6); ctx.fillRect(w - 42, y, 28, gap * 0.6); }
    ctx.fillRect(4, 2, 4, h - 4); ctx.fillRect(w - 8, 2, 4, h - 4);                  // threshold bars
    return { canvas: c, m: [w, h] };
  });
}
