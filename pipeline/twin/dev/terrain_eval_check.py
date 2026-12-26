#!/usr/bin/env python3
"""terrain_eval_check.py - independent re-computation of parts of terrain_eval.py (numpy only, writes nothing).
Usage: python3 -I pipeline/twin/dev/terrain_eval_check.py"""
import json, math
from pathlib import Path
import numpy as np

R = Path(__file__).resolve().parents[3]
T = json.loads((R / "data/twin/terrain/terrain.json").read_text())
W, S, Ea, N = T["bbox"]; w, h = T["w"], T["h"]; dlon, dlat = (Ea - W) / w, (N - S) / h
px_m = 40075016.686 * (Ea - W) / 360 / w
u16 = lambda n: np.fromfile(R / "data/twin/terrain" / n, "<u2").reshape(h, w) * 0.05 - 50.0
G = {"srtm_bare": u16("heights.bin"), "srtm_surface": u16("heights_surface.bin")}
for k in ("deltadtm_v1_1", "gedtm30_v1_2", "copdem_glo30", "diluviumdem_v1"):
    G[k] = np.load(R / "data/twin/terrain/candidates" / k / "heights_f32.npy").astype(float)
P = json.loads((R / "state/twin/TERRAIN_TRUTH_2026-12-26.json").read_text())["points"]
SC = [p for p in P if p["name"] != "Bukit Puaka (Pulau Ubin)"]

def cont(lon, lat): return (lon - W) / dlon, (N - lat) / dlat
def bil(a, lon, lat):
    x, y = cont(lon, lat); x -= .5; y -= .5; j, i = int(x // 1), int(y // 1); fx, fy = x - j, y - i
    return sum(wt * a[i + di, j + dj] for di, dj, wt in ((0, 0, (1-fx)*(1-fy)), (0, 1, fx*(1-fy)), (1, 0, (1-fx)*fy), (1, 1, fx*fy)) if wt > 0)
def box5(a, lon, lat):
    x, y = cont(lon, lat); j, i = int(x), int(y); return a[i-2:i+3, j-2:j+3]
def val(a, p, mode="rule"):
    if mode == "5x5all" and p["kind"] in ("summit", "spot") or mode == "rule" and p["kind"] == "summit":
        return float(box5(a, p["lon"], p["lat"]).max())      # NaN propagates
    return float(bil(a, p["lon"], p["lat"]))
def err(k, pts, mode="rule"): return np.array([val(G[k], p, mode) - p["height_m"] for p in pts])
def mae(e): e = e[np.isfinite(e)]; return round(float(np.abs(e).mean()), 3), int(e.size)

print("== MAE (value, n)")
for k in G: print(f"  {k:16s} {mae(err(k, SC))}")

def dist(a, b): return math.hypot((a["lon"]-b["lon"])*111320, (a["lat"]-b["lat"])*110570)
dup = [(a["name"], b["name"], round(dist(a, b))) for n, a in enumerate(SC) for b in SC[n+1:] if dist(a, b) < 250]
print("== scored pairs closer than 250 m:", dup)

print("== paired gain over srtm_bare (positive = candidate better) on subsets")
foreign = lambda p: p["name"].endswith(("(Indonesia)", "(Malaysia)"))
subs = {"all": SC, "no OSM spots": [p for p in SC if p["kind"] != "spot"], "spots only": [p for p in SC if p["kind"] == "spot"],
        "summit+spot": [p for p in SC if p["kind"] != "aerodrome"], "truth<30m": [p for p in SC if p["height_m"] < 30],
        "truth>=30m": [p for p in SC if p["height_m"] >= 30], "SG, no islet/Farrer": [p for p in SC if not foreign(p) and p["name"] not in ("P. Biola", "P. Salu", "Farrer Road peak")]}
for name, pts in subs.items():
    b = np.abs(err("srtm_bare", pts))
    for k in ("gedtm30_v1_2", "copdem_glo30"):
        for mode in ("rule", "5x5all"):
            bb = np.abs(err("srtm_bare", pts, mode)); c = np.abs(err(k, pts, mode))
            print(f"  {name:22s} {k:14s} {mode:7s} n={len(pts):3d} bare {bb.mean():5.2f} cand {c.mean():5.2f} gain {bb.mean()-c.mean():5.2f}")

print("== srtm_surface local maximum near summits (offset from truth pixel, +-8 px search)")
for p in [p for p in P if p["kind"] == "summit"]:
    for k in ("srtm_surface", "copdem_glo30"):
        x, y = cont(p["lon"], p["lat"]); j, i = int(x), int(y); a = G[k][i-8:i+9, j-8:j+9]
        m = np.unravel_index(np.nanargmax(a), a.shape)
        print(f"  {p['name'][:26]:26s} {k[:8]} published {p['height_m']:7.2f} 5x5max {box5(G[k],p['lon'],p['lat']).max():7.1f} 17x17max {a[m]:7.1f} at dy,dx=({m[0]-8},{m[1]-8})")

print("== land masks (URA subzones, even-odd scanline at pixel centres)")
land = np.zeros((h, w), bool)
for f in json.loads((R / "data/geo/subzones.geojson").read_text())["features"]:
    g = f["geometry"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    for poly in polys:
        E = []
        for ring in poly:
            q = np.array([cont(c[0], c[1]) for c in ring]); E.append(np.hstack([q, np.roll(q, -1, 0)]))
        E = np.vstack(E); x1, y1, x2, y2 = E.T
        for i in range(max(int(E[:, 1].min()), 0), min(int(E[:, 1].max()) + 1, h)):
            yc = i + .5; hit = (y1 <= yc) != (y2 <= yc)
            xs = np.sort(x1[hit] + (yc - y1[hit]) / (y2[hit] - y1[hit]) * (x2[hit] - x1[hit]))
            for a, b in zip(xs[::2], xs[1::2]):
                land[i, max(math.ceil(a - .5), 0):math.floor(b - .5) + 1] = True
print("  land px", int(land.sum()))
for k, a in G.items():
    v = a[land]; f = v[np.isfinite(v)]
    print(f"  {k:16s} <0 {100*(f<0).mean():.3f}%  ==0 {100*(f==0).mean():.2f}%  <1 {100*(f<1).mean():.2f}%  nodata {100*(1-f.size/v.size):.3f}%  min {f.min():.1f}")
ge = G["gedtm30_v1_2"]; nan = np.isnan(ge)
print("== gedtm nodata: % of grid", round(100*nan.mean(), 2), "| cells with srtm_surface>0.5 that are NaN", int((nan & (G["srtm_surface"] > .5)).sum()),
      "| cells with copdem>0.5 that are NaN", int((nan & (G["copdem_glo30"] > .5)).sum()), "| copdem>5", int((nan & (G["copdem_glo30"] > 5)).sum()))

print("== registration: shift (grid px, +x east +y south) of candidate that best matches copdem over relief")
ref = G["copdem_glo30"]; m = land & (ref > 8)
ii, jj = np.nonzero(m); ii, jj = ii[::7], jj[::7]
def shifted(a, sx, sy):
    x0, y0 = math.floor(sx), math.floor(sy); fx, fy = sx - x0, sy - y0
    return sum(wt * a[ii + y0 + di, jj + x0 + dj] for di, dj, wt in ((0, 0, (1-fx)*(1-fy)), (0, 1, fx*(1-fy)), (1, 0, (1-fx)*fy), (1, 1, fx*fy)))
S_ = np.arange(-2.0, 2.01, .25)
for k, a in G.items():
    res = []
    for sx in S_:
        for sy in S_:
            d = shifted(a, sx, sy) - ref[ii, jj]; d = d[np.isfinite(d)]; res.append((float(d.std()), float(sx), float(sy)))
    b = min(res); print(f"  {k:16s} best sx={b[1]:+.2f} sy={b[2]:+.2f} std {b[0]:.2f} (unshifted {[r for r in res if r[1]==0 and r[2]==0][0][0]:.2f})")

print("== building residue (4x sub-grid, ring 20-60 m, brute-force distance)")
def poly_mask(q, x0, y0, nx, ny):
    xc = x0 + np.arange(nx) + .5; yc = y0 + np.arange(ny) + .5
    a = q; b = np.roll(q, -1, 0); inside = np.zeros((ny, nx), bool)
    for (x1, y1), (x2, y2) in zip(a, b):
        if y1 == y2: continue
        hit = (y1 <= yc) != (y2 <= yc)
        xs = x1 + (yc - y1) / (y2 - y1) * (x2 - x1)
        inside ^= hit[:, None] & (xc[None, :] < xs[:, None])
    return inside
S4 = 4; sub = px_m / S4; anyb = np.zeros((h*S4, w*S4), bool); pick = []
for f in sorted((R / "data/twin/bld").glob("*_*.json")):
    d = json.loads(f.read_text()); ox, oy = d["o"][:2]
    for b in d.get("b") or []:
        ring = (b.get("p") or [[]])[0]
        if len(ring) < 6: continue
        ll = np.array(ring[:len(ring)//2*2], float).reshape(-1, 2) * 1e-6 + (ox, oy)
        q = np.stack(cont(ll[:, 0], ll[:, 1]), 1) * S4
        x0, y0 = np.floor(q.min(0)).astype(int); x1, y1 = np.ceil(q.max(0)).astype(int)
        if x0 >= 0 and y0 >= 0 and x1 < w*S4 and y1 < h*S4 and x1 > x0 and y1 > y0:
            anyb[y0:y1, x0:x1] |= poly_mask(q, x0, y0, x1-x0, y1-y0)
        X, Y = q[:, 0]*sub, q[:, 1]*sub
        if float(b.get("h") or 0) > 20 and .5*abs(np.dot(X, np.roll(Y, 1)) - np.dot(Y, np.roll(X, 1))) > 400: pick.append(q)
pad = int(60/sub) + 2; out = {"srtm_bare": [], "gedtm30_v1_2": []}
for q in pick:
    x0, y0 = np.floor(q.min(0)).astype(int) - pad; x1, y1 = np.ceil(q.max(0)).astype(int) + pad
    if x0 < 0 or y0 < 0 or x1 >= w*S4 or y1 >= h*S4: continue
    ins = poly_mask(q, x0, y0, x1-x0, y1-y0)
    iy, ix = np.nonzero(ins); ry, rx = np.nonzero(~ins & ~anyb[y0:y1, x0:x1])
    if iy.size < 4: continue
    near = (ry >= iy.min()-pad) & (ry <= iy.max()+pad); ry, rx = ry[near], rx[near]
    d2 = np.full(ry.size, np.inf)
    for c in range(0, iy.size, 400):
        d2 = np.minimum(d2, ((ry[:, None]-iy[None, c:c+400])**2 + (rx[:, None]-ix[None, c:c+400])**2).min(1))
    dm = np.sqrt(d2)*sub; k_ = (dm >= 20) & (dm <= 60); ry, rx = ry[k_], rx[k_]
    if ry.size < 20: continue
    for k in out:
        vi = G[k][(iy+y0)//S4, (ix+x0)//S4]; vr = G[k][(ry+y0)//S4, (rx+x0)//S4]
        fi, fr = np.isfinite(vi), np.isfinite(vr)
        if fi.mean() >= .5 and fr.mean() >= .5: out[k].append(vi[fi].mean() - vr[fr].mean())
for k, v in out.items():
    print(f"  {k:16s} n={len(v)} median {np.median(v):.3f} p90 {np.percentile(v, 90):.3f}")
