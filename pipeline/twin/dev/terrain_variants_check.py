#!/usr/bin/env python3
"""terrain_variants_check.py - independent re-check of the variant scoring (numpy only, own rasteriser, read-only).
Usage: python3 -I pipeline/twin/dev/terrain_variants_check.py [--round1] [--stages DIR]
Default = round 2 (variants2); DIR holds scratch builds of the pick without floor/water (nofloor/, nowater/) and a rebuild (full/)."""
import json, math
from pathlib import Path
import numpy as np

R = Path(__file__).resolve().parents[3]; T = R / "data/twin/terrain"
TJ = json.loads((T / "terrain.json").read_text()); W, S, E_, N = TJ["bbox"]; w, h = TJ["w"], TJ["h"]; PX = 40075016.686 * (E_ - W) / 360 / w
TRUTH = json.loads((R / "state/twin/TERRAIN_TRUTH_2026-12-26.json").read_text())
xy = lambda lon, lat: ((np.asarray(lon) - W) / (E_ - W) * w, (N - np.asarray(lat)) / (N - S) * h)

def load(d):
    t = json.loads((d / "terrain.json").read_text())
    return np.round(np.fromfile(d / t.get("bin", "heights.bin"), "<u2").reshape(t["h"], t["w"]) * float(t.get("scale", .05)) + float(t.get("offset", -50)), 2).astype(np.float32)

G = {"srtm_bare": load(T)}
for d in sorted((T / "variants").iterdir()):
    if d.name != "regress_srtm": G[d.name] = load(d)

# ---- rasteriser: cell centres inside (even-odd) plus, when edges=True, cells the outline passes through
def line(m, a, b, val=True):
    n = int(max(abs(b[0] - a[0]), abs(b[1] - a[1])) * 2) + 2; t = np.linspace(0, 1, n)
    x = np.floor(a[0] + (b[0] - a[0]) * t).astype(int); y = np.floor(a[1] + (b[1] - a[1]) * t).astype(int)
    k = (x >= 0) & (y >= 0) & (x < m.shape[1]) & (y < m.shape[0]); m[y[k], x[k]] = val

def fill(m, p, val=True, edges=True):
    x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0); x1 = min(int(np.ceil(p[:, 0].max())) + 1, m.shape[1]); y1 = min(int(np.ceil(p[:, 1].max())) + 1, m.shape[0])
    if x1 <= x0 or y1 <= y0: return
    q = np.roll(p, -1, 0); cy = np.arange(y0, y1)[:, None] + .5
    cross = (p[:, 1] <= cy) != (q[:, 1] <= cy)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = np.where(cross, p[:, 0] + (cy - p[:, 1]) * (q[:, 0] - p[:, 0]) / (q[:, 1] - p[:, 1]), np.inf)
    xi.sort(1); cx = np.arange(x0, x1) + .5
    for r, row in enumerate(xi):
        ins = np.searchsorted(row[np.isfinite(row)], cx) % 2 == 1
        m[y0 + r, x0:x1][ins] = val
    if edges:
        for a, b in zip(p, q): line(m, a, b, val)

def geo_mask(geoms, edges=False):
    m = np.zeros((h, w), bool)
    polys = []
    for g in geoms:
        polys += [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    for poly in sorted(polys, key=lambda p: -len(p)):
        for k, ring in enumerate(poly):
            c = np.array(ring, float)[:, :2]; fill(m, np.stack(xy(c[:, 0], c[:, 1]), 1), k == 0, edges)
    return m

def dil(m, r):
    for _ in range(r):
        o = m.copy(); o[1:] |= m[:-1]; o[:-1] |= m[1:]; n = o.copy(); n[:, 1:] |= o[:, :-1]; n[:, :-1] |= o[:, 1:]; m = n
    return m

def box_sum(a, r):
    p = np.pad(a.astype(np.float64), ((r + 1, r), (r + 1, r))).cumsum(0).cumsum(1); k = 2 * r + 1
    return p[k:, k:] - p[:-k, k:] - p[k:, :-k] + p[:-k, :-k]

land = geo_mask([f["geometry"] for f in json.loads((R / "data/geo/subzones.geojson").read_text())["features"]], edges=True)

blds = []
for f in sorted((R / "data/twin/bld").glob("*_*.json")):
    doc = json.loads(f.read_text()); ox, oy = doc["o"][:2]
    for b in doc.get("b") or []:
        ring = (b.get("p") or [[]])[0]
        if len(ring) >= 6:
            ll = np.array(ring[:len(ring) // 2 * 2], float).reshape(-1, 2) * 1e-6 + (ox, oy)
            blds.append((float(b.get("h") or 0), np.stack(xy(ll[:, 0], ll[:, 1]), 1)))
foot = np.zeros((h, w), bool); hr = np.zeros((h, w), np.float32); sub = np.zeros((h * 4, w * 4), bool); pick = []
for ht, p in sorted(blds, key=lambda t: t[0]):
    fill(foot, p); fill(hr, p, max(ht, 2.0)); s = p * 4; fill(sub, s)
    X, Y = s[:, 0] * PX / 4, s[:, 1] * PX / 4
    if ht > 20 and .5 * abs(X @ np.roll(Y, 1) - Y @ np.roll(X, 1)) > 400: pick.append(s)
print("footprints", len(blds), "cells", int(foot.sum()), "picked", len(pick), "land px", int(land.sum()))

# =============================== ROUND 2 (default) ===============================
import sys, re
def round2():
    PICK = "cop_full_c5"
    G = {"srtm_bare": load(T)}
    for d in sorted((T / "variants2").iterdir()):
        if d.name != "regress_srtm": G[d.name] = load(d)
    cop = np.load(T / "candidates/copdem_glo30/heights_f32.npy")
    srf = np.round(np.fromfile(T / "heights_surface.bin", "<u2").reshape(h, w) * .05 - 50, 2)
    src = np.where(cop < .5, 0, cop)
    # orientation: each grid's stored surface must match the source array with row 0 north (and not flipped)
    vs = np.round(np.fromfile(T / "variants2" / PICK / "heights_surface.bin", "<u2").reshape(h, w) * .05 - 50, 2)
    print("surface vs source: max|d|", round(float(np.abs(vs - src).max()), 3), "flipped mean|d|", round(float(np.abs(vs[::-1] - src).mean()), 2))
    pts = [p for p in TRUTH["points"] if not p["name"].startswith("Bukit Puaka")]
    def val(a, p):
        x, y = xy(p["lon"], p["lat"])
        if p["kind"] == "summit":
            i, j = int(y), int(x); return float(a[i-2:i+3, j-2:j+3].max())
        x -= .5; y -= .5; x0, y0 = int(math.floor(x)), int(math.floor(y)); fx, fy = x-x0, y-y0; q = a[y0:y0+2, x0:x0+2]
        return float((q[0,0]*(1-fx)+q[0,1]*fx)*(1-fy) + (q[1,0]*(1-fx)+q[1,1]*fx)*fy)
    E = {k: np.array([val(a, p) - p["height_m"] for p in pts]) for k, a in G.items()}
    prim = np.array([p["kind"] != "spot" for p in pts]); osm_s = np.array(["openstreetmap" in p["source_url"] for p in pts])
    summit = np.array([p["kind"] == "summit" for p in pts]); high = np.array([p["confidence"] == "high" for p in pts])
    surv = summit & (high | ~osm_s); tol = np.array([p["tolerance_m"] for p in pts], float)
    m = lambda k, s: float(np.abs(E[k][s]).mean())
    print("n all/primary/surveyed", len(pts), int(prim.sum()), int(surv.sum()))
    for k in G: print(f"{k:13s} prim {m(k,prim):.3f} sec {np.abs(E[k]).mean():.3f} within {100*(np.abs(E[k])<=tol).mean():.1f} surv {m(k,surv):.3f} summits12 {m(k,summit):.3f} strict23 {m(k,prim&~(summit&osm_s)):.3f} max_prim_err {np.abs(E[k][prim]).max():.1f}")
    d = np.abs(E["srtm_bare"][prim]) - np.abs(E[PICK][prim]); ix = np.random.default_rng(3).integers(0, d.size, (2000, d.size))
    print("pick gain", round(float(d.mean()), 3), "ci90", np.percentile(d[ix].mean(1), [5, 95]).round(2), "improved", int((d > 0).sum()), "worse", int((d < 0).sum()))
    for n, p_, a_, b_ in zip([p["name"] for p in pts], prim, E["cop_full_c5"], E["cop_full_c10"]):
        if p_ and abs(a_-b_) > .05: print(f"   c5/c10 differ {n}: {a_:+.2f} {b_:+.2f}")
    # ---- residue p90 (own: exact distance on a 4x sub-grid) and wide ring p90 against raw Copernicus open ground
    cell = PX/4; pad = int(60/cell)+2; H4, W4 = sub.shape; res = {k: [] for k in G}
    for s in pick:
        x0, y0 = np.floor(s.min(0)).astype(int)-pad; x1, y1 = np.ceil(s.max(0)).astype(int)+pad
        if x0 < 0 or y0 < 0 or x1 >= W4 or y1 >= H4: continue
        ins = np.zeros((y1-y0, x1-x0), bool); fill(ins, s-(x0, y0))
        if ins.sum() < 4: continue
        inner = ins.copy(); inner[1:] &= ins[:-1]; inner[:-1] &= ins[1:]; inner[:,1:] &= ins[:,:-1]; inner[:,:-1] &= ins[:,1:]
        by, bx = np.nonzero(ins & ~inner); cy, cx = np.nonzero(~ins & ~sub[y0:y1, x0:x1]); d2 = np.full(cy.size, np.inf)
        for c in range(0, by.size, 256):
            d2 = np.minimum(d2, ((cy[:,None]-by[c:c+256])**2 + (cx[:,None]-bx[c:c+256])**2).min(1))
        dist = np.sqrt(d2)*cell; ok = (dist >= 20) & (dist <= 60)
        if ok.sum() < 20: continue
        iy, ix_ = np.nonzero(ins); iy, ix_ = (iy+y0)//4, (ix_+x0)//4; ry, rx = (cy[ok]+y0)//4, (cx[ok]+x0)//4
        for k in G: res[k].append(G[k][iy, ix_].mean() - G[k][ry, rx].mean())
    RES = {k: float(np.percentile(v, 90)) for k, v in res.items()}
    print("residue n", len(res["srtm_bare"]), {k: round(v, 3) for k, v in RES.items()})
    r40 = 40/PX; near = np.zeros((h, w), bool); fp = np.pad(foot, 3)
    for a in range(-3, 4):
        for b in range(-3, 4):
            if math.hypot(a, b) < r40: near |= fp[3+a:3+a+h, 3+b:3+b+w]
    opn = ~near & land & (cop > .5) & (srf > .5); cnt = box_sum(opn, 15); use = (hr > 20) & land & (cnt >= 30)
    WIDE, OWN = {}, {}
    rr = box_sum(np.where(opn, cop, 0), 15)/np.maximum(cnt, 1)
    for k in G:
        WIDE[k] = float(np.percentile((G[k]-rr)[use], 90)); own = box_sum(np.where(opn, G[k], 0), 15)/np.maximum(cnt, 1); OWN[k] = float(np.percentile((G[k]-own)[use], 90))
    print("wide cells", int(use.sum()), "common", {k: round(v, 3) for k, v in WIDE.items()}); print("wide own", {k: round(v, 3) for k, v in OWN.items()})
    # ---- non-water flat zones
    want = {z.get("source_url", "x").split("/")[-1] for z in TRUTH["flat_zones"]}; osm = {}
    for f in ("aero.ndjson", "water.ndjson", "woods.ndjson"):
        for ln in open(R / "data/twin/raw/osm" / f):
            o = json.loads(ln)
            if o["id"][1:] in want: osm[o["id"]] = o["g"]
    def bbm(b):
        x0, y0 = xy(b[0], b[3]); x1, y1 = xy(b[2], b[1]); mk = np.zeros((h, w), bool); mk[math.ceil(y0-.5):math.floor(y1-.5)+1, math.ceil(x0-.5):math.floor(x1-.5)+1] = True; return mk
    ecp = geo_mask([f["geometry"] for f in json.loads((R/"data/twin/nature/parks.json").read_text())["features"] if str(f["properties"].get("name","")).startswith("East Coast Park")], edges=True)
    std = {k: [] for k in G}; alt = {k: [] for k in G}; names = []
    for z in TRUTH["flat_zones"]:
        if z["kind"] == "reservoir": continue
        part = z.get("source_url", "x/x").split("/")[-2:]; g = osm.get({"way": "w", "relation": "r"}.get(part[0], "?") + part[1])
        if g is not None and g["type"] == "LineString":
            yy, xx = np.nonzero(bbm([z["bbox"][0]-.001, z["bbox"][1]-.001, z["bbox"][2]+.001, z["bbox"][3]+.001])); c = np.array(g["coordinates"], float)[:, :2]; p = np.stack(xy(c[:,0], c[:,1]), 1); q = np.stack([xx+.5, yy+.5], 1); best = np.full(yy.size, np.inf)
            for a, b in zip(p[:-1], p[1:]):
                ab = b-a; t = np.clip((q-a)@ab/max(ab@ab, 1e-9), 0, 1); best = np.minimum(best, np.hypot(*(q-a-t[:,None]*ab).T))
            mk = np.zeros((h, w), bool); k_ = best*PX <= 30; mk[yy[k_], xx[k_]] = True
        elif z["name"] == "East Coast Park": mk = ecp
        else: mk = bbm(z["bbox"])
        names.append((z["name"], int(mk.sum())))
        for k in G:
            std[k].append(float(G[k][mk].std())); alt[k].append(float(G[k][bbm(z["bbox"]) if z["name"] == "East Coast Park" else mk].std()))
    FLAT = {k: float(np.mean(v)) for k, v in std.items()}
    print("flat zones", names); print("flat", {k: round(v, 3) for k, v in FLAT.items()}); print("flat ECP=box", {k: round(float(np.mean(v)), 3) for k, v in alt.items()})
    # ---- gates and rule, own implementation
    off = geo_land = None
    base = "srtm_bare"; el = []
    for k in G:
        if k == base: continue
        b0 = float(100*(G[k][land] < 0).mean()); nd = int(np.isnan(G[k][land]).sum())
        why = [n for n, bad in (("nodata", nd), ("below0", b0 > 0), ("res", RES[k] > RES[base]+.3), ("wide", WIDE[k] > WIDE[base]+.3), ("flat", FLAT[k] > FLAT[base])) if bad]
        print("gate", k, "eligible" if not why else why)
        if not why: el.append(k)
    key = lambda k: (m(k, prim), np.abs(E[k]).mean(), -(np.abs(E[k]) <= tol).mean(), FLAT[k])
    lead = min(el, key=key); fam = "cop_full" if lead.startswith("cop_full") else "cop_fp1"
    famk = [k for k in el if k.startswith(fam)]; win = min(famk, key=lambda k: m(k, surv)); rank = sorted([k for k in el if k not in famk or k == win], key=key); top = rank[0]
    cbest = next(k for k in rank if k.startswith("cop")); 
    if top.startswith("ged") and m(cbest, prim)-m(top, prim) < 1: top = cbest
    g1, g2 = m(base, prim)-m(top, prim), float(np.abs(E[base]).mean()-np.abs(E[top]).mean())
    print("lead", lead, "sweep winner", win, "rank", rank, "top", top, "gains", round(g1, 3), round(g2, 3), "PICK", top if g1 > 0 and g2 >= 1 else base)
    # ---- build checks on the pick
    a = G[PICK]; tj = json.loads((T/"variants2"/PICK/"terrain.json").read_text())
    print("pick land<0:", int((a[land] < 0).sum()), "grid min", float(a.min()))
    wat = json.loads((R/"data/twin/utilities/water_official.json").read_text())["features"]
    offl = geo_mask([f["geometry"] for f in wat if f["properties"].get("kind") in ("coastline","island") and not re.search("johor|malaysia", f["properties"].get("name") or "", re.I)])
    flatf = [f for f in wat if float(f["properties"].get("area_ha") or 0) >= .5 and (f["properties"].get("kind") in ("reservoir","lake","pond") or (f["properties"].get("kind")=="waterbody" and f["properties"].get("name") and not re.search(r"wharf|dock|creek|basin", f["properties"]["name"], re.I)))]
    wmask = geo_mask([f["geometry"] for f in flatf])
    zones = [z for z in TRUTH["reclaimed_zones"] if z["name"] in ("Pulau Tekong north-west polder","Tuas Port Phase 1","Tuas Port Phase 2","Pasir Panjang Terminal")]
    boxes = np.zeros((h, w), bool)
    for z in zones: boxes |= bbm(z["bbox"])
    st = None
    if "--stages" in sys.argv:
        D = Path(sys.argv[sys.argv.index("--stages")+1]); st = {n: load(D/n) for n in ("full","nofloor","nowater")}
        print("rebuild identical to variants2:", (D/"full/heights.bin").read_bytes() == (T/"variants2"/PICK/"heights.bin").read_bytes())
        fl = st["nowater"] - st["nofloor"]; fc = np.abs(fl) > .026
        # nowater vs nofloor differ only by the floor step (the floor switch also changes which sea cells the pit fill leaves alone)
        up = (fl > .026) & boxes
        print("floor-stage changed", int(fc.sum()), "raised in boxes", int(up.sum()), "changed outside boxes", int((fc & ~boxes).sum()), "max|d| outside", float(np.abs(fl)[fc & ~boxes].max()) if (fc & ~boxes).any() else 0)
    for z in zones:
        lvl = 1.0 if "Tekong" in z["name"] else float(z.get("min_platform_m") or 4); bm = bbm(z["bbox"])
        at = bm & (np.abs(a-lvl) < .03) & (a > srf*0 + cop + .06)
        L = bm & offl & ~wmask; sea = L & (cop < .5)
        print(f"{z['name']}: at platform & raised {int(at.sum())}; of these source>=1 {int((at&(cop>=1)).sum())}, source 0.5..1 {int((at&(cop>=.5)&(cop<1)).sum())}")
        print(f"    official dry land {int(L.sum())}, source sea {int(sea.sum())}: at {lvl} m {int((sea&(np.abs(a-lvl)<.03)).sum())}, other values pct {np.percentile(a[sea],[1,50,99]).round(2) if sea.any() else None}; bbox cells {int(bm.sum())}, pick<1m in bbox {int((bm&(a<1)).sum())}, at 0 {int((bm&(a==0)).sum())}, subzones land in bbox {int((bm&land).sum())} of which pick==0 {int((bm&land&(a==0)).sum())}")
    if st:
        floor_cells = ((st["nowater"] - st["nofloor"]) > .026) & boxes
        print("stage diff (includes smoothing side effects of the flag, not only floor writes) with source >= 1.0:", int((floor_cells&(cop>=1)).sum()), "of", int(floor_cells.sum()))
    # water
    seen = np.zeros((h, w), bool); comps = []
    for i, j in zip(*np.nonzero(wmask)):
        if seen[i, j]: continue
        stack = [(i, j)]; seen[i, j] = True; cells = []
        while stack:
            y, x = stack.pop(); cells.append((y, x))
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    yy_, xx_ = y+dy, x+dx
                    if 0 <= yy_ < h and 0 <= xx_ < w and wmask[yy_,xx_] and not seen[yy_,xx_]: seen[yy_,xx_] = True; stack.append((yy_,xx_))
        comps.append(tuple(np.array(cells).T))
    spread = [float(np.ptp(a[c])) for c in comps]
    print("own water components", len(comps), "cells", int(wmask.sum()), "non-flat (ptp>0.051)", sum(s > .051 for s in spread), "max ptp", round(max(spread), 2), [(len(c[0]), round(s,2)) for c, s in zip(comps, spread) if s > .051][:6])
    bod = tj["checks"]["water_flatten"]["per_body"]
    print("bodies", len(bod), "level<0", sum(b["level_m"] < 0 for b in bod), "level>median+.001", sum(b["level_m"] > b["median_before_m"]+.001 for b in bod))
    for c in comps:
        if len(c[0]) < 1500: continue
        cm = np.zeros((h, w), bool); cm[c] = True; y0, x0 = max(c[0].min()-4,0), max(c[1].min()-4,0); sl = (slice(y0, c[0].max()+5), slice(x0, c[1].max()+5))
        ring = dil(cm[sl], 2) & ~wmask[sl] & offl[sl]; rv = a[sl][ring]
        nm = [b for b in bod if abs((c[1].mean()+.5)/w*(E_-W)+W - b["lon"]) < .003 and abs(N-(c[0].mean()+.5)/h*(N-S) - b["lat"]) < .003]
        lv = float(np.median(a[c]))
        print(f"  {nm[0]['name'] if nm else '?'} n={len(c[0])} level {lv:.2f} ring(2 cells, dry land) p10/p50/p90 {np.percentile(rv,[10,50,90]).round(2)} land below level by>1m {int((rv < lv-1).sum())}/{rv.size}")
    # scope of changes against the source
    ch = np.abs(a - src) > .051
    neg = cop < 0; seafill = (cop <= .2) & (land | offl)
    jf = lambda f: json.loads((R/"data/twin/nature"/f).read_text())["features"]
    woods = [f["geometry"] for f in jf("woods.json") if f["properties"].get("kind") in ("wood","forest") or f["properties"].get("wetland") in ("mangrove","swamp")]
    parks = [f["geometry"] for f in jf("parks.json") if str(f["properties"].get("type") or f["properties"].get("kind") or "").lower() == "nature_reserve"]
    forest = geo_mask([g for g in woods+parks if g["type"] in ("Polygon","MultiPolygon")], edges=True)
    scopes = {"footprints+13 cells": dil(foot, 13), "forest(woods+reserves)+2": dil(forest, 2), "pits": neg, "sea-on-land": seafill, "reclaimed boxes": boxes, "water+1": dil(wmask, 1)}
    rest = ch.copy()
    for n, s in scopes.items(): rest &= ~s
    print("changed vs source", int(ch.sum()), "forest polys", len(woods), len(parks), "outside all scopes", int(rest.sum()), "max|d|", round(float(np.abs(a-src)[rest].max()),2) if rest.any() else 0, "on land", int((rest&land).sum()), "over 1 m", int((rest&(np.abs(a-src)>1)).sum()))
    tight = ch.copy()
    for n, sc in {**scopes, "footprints+13 cells": dil(foot, 2)}.items(): tight &= ~sc
    print("outside scopes with footprints+2 only:", int(tight.sum()), "(building pass also fills dense clusters and widens by height)")
    if rest.any():
        ii, jj = np.nonzero(rest); print("   examples lon/lat/src/pick", [(round(W+(j+.5)/w*(E_-W),4), round(N-(i+.5)/h*(N-S),4), round(float(src[i,j]),1), float(a[i,j])) for i,j in zip(ii[::max(len(ii)//6,1)], jj[::max(len(jj)//6,1)])])
    rz = bbm(next(z for z in TRUTH["reclaimed_zones"] if "polder" in z["name"])["bbox"])
    print("polder bbox: official land", int((rz&offl).sum()), "subzone land", int((rz&land).sum()), "source>=1", int((rz&(cop>=1)).sum()), "pick==0", int((rz&(a==0)).sum()), "pick~1m", int((rz&(np.abs(a-1)<.03)).sum()))

if "--round1" not in sys.argv:
    round2(); sys.exit(0)

# ---- 1 truth points
pts = [p for p in TRUTH["points"] if not p["name"].startswith("Bukit Puaka")]
def val(a, p):
    x, y = xy(p["lon"], p["lat"])
    if p["kind"] == "summit":
        i, j = int(y), int(x); return float(a[i - 2:i + 3, j - 2:j + 3].max())
    x -= .5; y -= .5; x0, y0 = int(math.floor(x)), int(math.floor(y)); fx, fy = x - x0, y - y0; q = a[y0:y0 + 2, x0:x0 + 2]
    return float((q[0, 0] * (1 - fx) + q[0, 1] * fx) * (1 - fy) + (q[1, 0] * (1 - fx) + q[1, 1] * fx) * fy)
Err = {k: np.array([val(a, p) - p["height_m"] for p in pts]) for k, a in G.items()}
prim = np.array([p["kind"] != "spot" for p in pts]); names = [p["name"] for p in pts]
print("n primary", int(prim.sum()), "n all", len(pts))
for k in G: print(f"{k:13s} primary {np.abs(Err[k][prim]).mean():.3f} all {np.abs(Err[k]).mean():.3f} bias_prim {Err[k][prim].mean():+.2f} min_land {G[k][land].min():.2f} below0 {int((G[k][land] < 0).sum())}")
d = np.abs(Err["srtm_bare"][prim]) - np.abs(Err["cop_full_c10"][prim]); ix = np.random.default_rng(1).integers(0, d.size, (2000, d.size))
print("gain", round(d.mean(), 3), "ci90 (other seed)", np.percentile(d[ix].mean(1), [5, 95]).round(2))

# ---- leave-k-out: which eligible variant tops, and does adoption hold
idx = np.flatnonzero(prim)
def top(keep):
    m = {k: np.abs(Err[k][keep]).mean() for k in ("cop_full_c10", "cop_full_nf")}; t = min(m, key=m.get)
    return t, np.abs(Err["srtm_bare"][keep]).mean() - m[t]
fl = [(names[i], *top(idx[idx != i])) for i in idx]; print("LOO flips of top:", [f for f in fl if f[1] != "cop_full_c10"], "min gain", round(min(f[2] for f in fl), 2))
two = [(names[i], names[j]) for a, i in enumerate(idx) for j in idx[a + 1:] if top(idx[(idx != i) & (idx != j)])[0] != "cop_full_c10"]
print("leave-2-out flips:", len(two), two[:6])
diff = np.abs(Err["cop_full_nf"][prim]) - np.abs(Err["cop_full_c10"][prim]); print("c10 vs nf primary gain", round(diff.mean(), 3), "ci90", np.percentile(diff[ix].mean(1), [5, 95]).round(2), "c10 better/worse/equal", int((diff > .01).sum()), int((diff < -.01).sum()), int((abs(diff) <= .01).sum()))

# ---- 2 gates: residue, wide ring
anyb = sub; H4, W4 = sub.shape; pad = int(60 / (PX / 4)) + 2
res = {k: [] for k in ("srtm_bare", "cop_full_c10", "cop_full_nf", "cop_fp1", "cop_fp1_c5")}
cell = PX / 4; off = np.arange(-int(60 / cell) - 1, int(60 / cell) + 2)
for s in pick:
    x0, y0 = np.floor(s.min(0)).astype(int) - pad; x1, y1 = np.ceil(s.max(0)).astype(int) + pad
    if x0 < 0 or y0 < 0 or x1 >= W4 or y1 >= H4: continue
    ins = np.zeros((y1 - y0, x1 - x0), bool); fill(ins, s - (x0, y0))
    if ins.sum() < 4: continue
    # exact distance to the nearest inside cell, from the boundary cells only
    inner = ins.copy(); inner[1:] &= ins[:-1]; inner[:-1] &= ins[1:]; inner[:, 1:] &= ins[:, :-1]; inner[:, :-1] &= ins[:, 1:]
    by, bx = np.nonzero(ins & ~inner); cy, cx = np.nonzero(~ins & ~anyb[y0:y1, x0:x1])
    d2 = np.full(cy.size, np.inf)
    for c in range(0, by.size, 256):
        d2 = np.minimum(d2, ((cy[:, None] - by[c:c + 256]) ** 2 + (cx[:, None] - bx[c:c + 256]) ** 2).min(1))
    dist = np.sqrt(d2) * cell; ok = (dist >= 20) & (dist <= 60)
    if ok.sum() < 20: continue
    iy, ix_ = np.nonzero(ins); iy, ix_ = (iy + y0) // 4, (ix_ + x0) // 4; ry, rx = (cy[ok] + y0) // 4, (cx[ok] + x0) // 4
    for k in res: res[k].append(G[k][iy, ix_].mean() - G[k][ry, rx].mean())
print("residue p90", {k: round(float(np.percentile(v, 90)), 3) for k, v in res.items()}, "n", len(res["srtm_bare"]))

cop = np.load(T / "candidates/copdem_glo30/heights_f32.npy"); srf = np.round(np.fromfile(T / "heights_surface.bin", "<u2").reshape(h, w) * .05 - 50, 2)
# distance >= 40 m from any footprint cell (Euclidean on cell centres)
r40 = 40 / PX; near = np.zeros((h, w), bool); fp = np.pad(foot, 3)
for a in range(-3, 4):
    for b in range(-3, 4):
        if math.hypot(a, b) < r40: near |= fp[3 + a:3 + a + h, 3 + b:3 + b + w]
opn = ~near & land & (np.nan_to_num(cop) > .5) & (srf > .5); cnt = box_sum(opn, 15); use = (hr > 20) & land & (cnt >= 30)
ref = {}
for k in res:
    ref[k] = box_sum(np.where(opn, G[k], 0), 15) / np.maximum(cnt, 1)
    print("wide p90", k, round(float(np.percentile((G[k] - ref[k])[use], 90)), 3), "open-ref mean", round(float(ref[k][use].mean()), 2))
print("wide cells", int(use.sum()))
for k in res:  # same, every grid judged against ONE reference (the raw surface's open ground)
    rr = box_sum(np.where(opn, G["cop_raw"], 0), 15) / np.maximum(cnt, 1)
    print("wide p90 vs raw-open-ground", k, round(float(np.percentile((G[k] - rr)[use], 90)), 3), "p10", round(float(np.percentile((G[k] - rr)[use], 10)), 2))
print("open cells changed vs cop_raw:", {k: int((np.abs(G[k] - G["cop_raw"])[opn] > .5).sum()) for k in res if k != "srtm_bare"}, "of", int(opn.sum()))

# ---- 3 flat zones
want = {z.get("source_url", "x").split("/")[-1] for z in TRUTH["flat_zones"]}; osm = {}
for f in ("aero.ndjson", "water.ndjson", "woods.ndjson"):
    for ln in open(R / "data/twin/raw/osm" / f):
        o = json.loads(ln)
        if o["id"][1:] in want: osm[o["id"]] = o["g"]
def bbm(b):
    x0, y0 = xy(b[0], b[3]); x1, y1 = xy(b[2], b[1]); m = np.zeros((h, w), bool); m[math.ceil(y0 - .5):math.floor(y1 - .5) + 1, math.ceil(x0 - .5):math.floor(x1 - .5) + 1] = True; return m
std = {k: [] for k in res}
for z in TRUTH["flat_zones"]:
    part = z.get("source_url", "x/x").split("/")[-2:]; key = {"way": "w", "relation": "r"}.get(part[0], "?") + part[1]; g = osm.get(key)
    if g is None: continue
    if g["type"] == "LineString":
        yy, xx = np.nonzero(bbm([z["bbox"][0] - .001, z["bbox"][1] - .001, z["bbox"][2] + .001, z["bbox"][3] + .001])); c = np.array(g["coordinates"], float)[:, :2]; p = np.stack(xy(c[:, 0], c[:, 1]), 1); q = np.stack([xx + .5, yy + .5], 1); best = np.full(yy.size, np.inf)
        for a, b in zip(p[:-1], p[1:]):
            ab = b - a; t = np.clip((q - a) @ ab / max(ab @ ab, 1e-9), 0, 1); best = np.minimum(best, np.hypot(*(q - a - t[:, None] * ab).T))
        m = np.zeros((h, w), bool); k_ = best * PX <= 30; m[yy[k_], xx[k_]] = True
    else:
        m = geo_mask([g], edges=True)
        if z["kind"] == "reservoir": m = ~dil(~m, 1)
    if m.sum() >= 10:
        for k in res: std[k].append(float(G[k][m].std()))
print("flat stdev", {k: (round(float(np.mean(v)), 3), len(v)) for k, v in std.items() if v})

# ---- 4 scope of changes
neg = cop < 0; boxes = np.zeros((h, w), bool); app = [z for z in TRUTH["reclaimed_zones"] if z["name"] in ("Pulau Tekong north-west polder", "Tuas Port Phase 1", "Tuas Port Phase 2", "Pasir Panjang Terminal")]
for z in app: boxes |= bbm(z["bbox"])
ch = np.abs(G["cop_fp1"] - G["cop_raw"]) > .051
for r_ in (1, 2):
    out = ch & ~dil(foot, r_) & ~neg & ~boxes
    print(f"fp1 vs raw changed {int(ch.sum())}; outside foot+{r_}/pits/boxes {int(out.sum())} (raised {int((out & (G['cop_fp1'] > G['cop_raw'])).sum())}, max |d| {float(np.abs(G['cop_fp1'] - G['cop_raw'])[out].max()) if out.any() else 0:.2f})")
up = (G["cop_fp1"] - G["cop_raw"] > .051)
print("fp1 raised over raw outside applied boxes and pits:", int((up & ~boxes & ~neg).sum()), "; raised in boxes off land proxy:", int((up & boxes & ~land & ~neg).sum()))

# ---- 5 platform floor, own count
road = np.zeros((h, w), bool)
for f in (R / "data/twin/roads").glob("[0-9]*_[0-9]*.json"):
    doc = json.loads(f.read_text()); o = doc.get("o")
    for r_ in (doc.get("r") or []) if o else []:
        q = r_.get("p") or []
        if len(q) >= 4:
            p = np.array(q[:len(q) // 2 * 2], float).reshape(-1, 2) * 1e-6 + o[:2]; p = np.stack(xy(p[:, 0], p[:, 1]), 1)
            for a, b in zip(p[:-1], p[1:]): line(road, a, b)
infra = foot | road; dy = 40075016.686 / 360 * (N - S) / h; near = np.zeros((h, w), bool); ip = np.pad(infra, 6)
for a in range(-6, 7):
    for b in range(-6, 7):
        if math.hypot(a * dy, b * PX) <= 100: near |= ip[6 + a:6 + a + h, 6 + b:6 + b + w]
for z in app:
    lvl = float(z.get("min_platform_m") or 4); m = bbm(z["bbox"]) & land; a = G["cop_full_c10"]; at = m & near & (np.abs(a - lvl) < .03)
    print(f"floor {z['name']}: at level & near infra {int(at.sum())}; of which source sea {int((at & (cop < .5)).sum())}; below level & near {int((m & near & (a < lvl - .03)).sum())}; land {int(m.sum())}; min_platform stated {z.get('min_platform_m')}")

# ---- 6 low ground
low = prim & np.array([p["height_m"] < 30 for p in pts])
print("primary under 30 m n", int(low.sum()), {k: (round(float(np.abs(Err[k][low]).mean()), 2), round(float(Err[k][low].mean()), 2)) for k in ("srtm_bare", "cop_full_c10", "cop_full_nf", "cop_fp1")})
ss = [i for i, p in enumerate(pts) if p["kind"] == "summit" and prim[i]]
print("summits surveyed-like n", len(ss), {k: round(float(np.abs(Err[k][ss]).mean()), 2) for k in G})

# ---- 7 floor on measured land (source >= 1 m), cluster bootstrap (one cluster per aerodrome), GEDTM30 voids on land
for z in app:
    lvl = float(z.get("min_platform_m") or 4); r_ = bbm(z["bbox"]) & (G["cop_fp1"] > G["cop_raw"] + .051) & (np.abs(G["cop_fp1"] - lvl) < .03)
    print(f"raised by floor {z['name']}: {int(r_.sum())}, source sea {int((r_ & (cop < .5)).sum())}, measured >= 1 m {int((r_ & (cop >= 1)).sum())}")
cl = [n.split()[0] if n.split()[0] in ("Changi", "Seletar") else n for n, p_ in zip(names, prim) if p_]; keys = sorted(set(cl)); rng = np.random.default_rng(7)
grp = {k: [i for i, c in enumerate(cl) if c == k] for k in keys}
for k in ("cop_full_c10", "cop_full_nf"):
    d = np.abs(Err["srtm_bare"][prim]) - np.abs(Err[k][prim]); bs = [d[np.concatenate([grp[keys[j]] for j in rng.integers(0, len(keys), len(keys))])].mean() for _ in range(2000)]
    print("cluster ci90", k, np.percentile(bs, [5, 95]).round(2), "clusters", len(keys))
ged = np.load(T / "candidates/gedtm30_v1_2/heights_f32.npy"); print("GEDTM30 NaN cells on land", int((np.isnan(ged) & land).sum()))
