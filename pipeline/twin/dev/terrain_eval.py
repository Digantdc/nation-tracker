#!/usr/bin/env python3
"""terrain_eval.py - score every terrain grid of the Singapore twin against published heights and artefact checks.

Usage: python3 -I pipeline/twin/dev/terrain_eval.py [--no-images]
Reads  : data/twin/terrain/legacy_srtm_2026-12-26/{heights,heights_surface}.bin (the srtm_* baseline; the served folder only when that is missing), data/twin/terrain/candidates/<id>/heights_f32.npy,
         state/twin/TERRAIN_TRUTH_2026-12-26.json, data/twin/bld, data/geo/subzones.geojson, data/twin/raw/osm/{aero,water}.ndjson
Writes : state/twin/TERRAIN_EVAL_2026-12-26.{json,md} and PNGs under data/twin/captures/terrain_eval/ . Never changes a grid.

Variants: python3 -I pipeline/twin/dev/terrain_eval.py --variants [name ...] [--benchmarks FILE] [--no-images]
Scores built variants (data/twin/terrain/variants2/<name>/{heights.bin,terrain.json}; no name = VARIANTS) against the old SRTM grid and applies the
pre-registered pick rule (pick_rule). Writes state/twin/TERRAIN_VARIANTS_2026-12-26.{json,md}; the first scoring is kept as *_round1.{json,md}.
The wide-ring check measures every grid against ONE open-ground surface (raw Copernicus); the old own-ground reading is reported beside it.
The first pass on the rebuilt grids (2026-12-27) keeps the scores of the pass before it in J["before_rebuild"]; later runs carry that block forward, so
the comparison "what moved with the rebuild" survives re-runs. Zones that got land from the OpenStreetMap coastline are counted in J["zone_check"].
"""
import hashlib, importlib.util, json, math, sys, time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parents[3]
_s = importlib.util.spec_from_file_location("build_terrain", REPO / "pipeline/twin/build_terrain.py")
bt = importlib.util.module_from_spec(_s); sys.modules["build_terrain"] = bt; _s.loader.exec_module(bt)

DAY = "2026-12-26"
TER, ST, IMG = REPO / "data/twin/terrain", REPO / "state/twin", REPO / "data/twin/captures/terrain_eval"
TRUTH, OSM = ST / f"TERRAIN_TRUTH_{DAY}.json", REPO / "data/twin/raw/osm"
LEGACY = TER / "legacy_srtm_2026-12-26"                  # the grid served until 2026-12-27; the served folder holds a Copernicus variant since then
CANDS = ["deltadtm_v1_1", "gedtm30_v1_2", "copdem_glo30", "diluviumdem_v1"]
GRIDS = ["srtm_bare", "srtm_surface"] + CANDS
# licence reading of state/twin/TERRAIN_CANDIDATES_2026-12-26.md (srtm: pipeline/twin/build_terrain.py header)
LICENCE = {"srtm_bare": "yes - AWS Terrain Tiles / SRTM, attribution (not in the candidate record)",
           "srtm_surface": "yes - AWS Terrain Tiles / SRTM, attribution (not in the candidate record)",
           "deltadtm_v1_1": "yes - CC BY 4.0", "gedtm30_v1_2": "yes - CC BY 4.0 (publisher: 'Use for testing purposes only')",
           "copdem_glo30": "yes - Copernicus WorldDEM-30 free licence, notices required", "diluviumdem_v1": "yes - CC BY 4.0"}
EXCLUDE = {"Bukit Puaka (Pulau Ubin)"}                  # the truth set itself says: quarried, exclude from scoring
FOREIGN = ("(Indonesia)", "(Malaysia)")
# "beats it clearly" (task rule) and what this script counts as "losing elsewhere" (this script's own tolerances)
GAIN_MAE, GAIN_RES = 1.5, 3.0
# A clear MAE gain must hold in every one of these groups, not only when crowd-sourced OSM spots are pooled in. Residue is read at the 90th
# percentile, because the median cannot separate a surface model from bare ground. Both were tightened after a review of the first run.
GATE = ("all", "high_confidence", "non_osm")
GROUP_LABEL = {"all": "All", "high_confidence": "High confidence", "runway_ends": "of which runway ends", "high_summits": "of which summits", "non_osm": "All but OSM spots",
               "osm_spots": "OSM spots only", "under_30m": "Under 30 m", "under_30m_peak": "Under 30 m, spots as 5x5 max", "from_30m": "30 m and over"}
LOSS = {"mae": 0.5, "residue": 1.0, "below1_pts": 2.0, "stdev": 0.5, "nodata_land_pct": 1.0}


def r(v, n=2):
    return None if v is None or not np.isfinite(v) else round(float(v), n)


def load(gid, g):
    if gid in ("srtm_bare", "srtm_surface"):
        d = LEGACY if LEGACY.is_dir() else TER
        if d is TER:
            print(f"WARNING: {LEGACY.relative_to(REPO)} is missing: {gid} is read from the served folder, which may not hold the SRTM grid")
        p = d / ("heights.bin" if gid == "srtm_bare" else "heights_surface.bin")
        a = np.fromfile(p, "<u2").reshape(g.h, g.w).astype(np.float64) * 0.05 - 50.0
        return np.round(a, 2).astype(np.float32)
    a = np.load(TER / "candidates" / gid / "heights_f32.npy", allow_pickle=False)
    assert a.shape == (g.h, g.w), (gid, a.shape)
    return a


def bilinear(g, a, lon, lat):
    """Grid.sample's convention; NaN only when a neighbour with non-zero weight is NaN."""
    x, y = g.xy(lon, lat); x -= .5; y -= .5
    x0, y0 = math.floor(x), math.floor(y); s = 0.0
    for dy, wy in ((0, 1 - (y - y0)), (1, y - y0)):
        for dx, wx in ((0, 1 - (x - x0)), (1, x - x0)):
            if wx * wy > 0:
                s += wx * wy * float(a[min(max(y0 + dy, 0), g.h - 1), min(max(x0 + dx, 0), g.w - 1)])
    return s


def win5(g, a, lon, lat):
    """5x5 maximum; NaN if any cell is void (a capped source hides exactly the high cells, so a partial maximum is false)."""
    i, j = g.cell(lon, lat); w = a[max(i - 2, 0):i + 3, max(j - 2, 0):j + 3]
    return float("nan") if np.isnan(w).any() else float(w.max())


def max600(g, a, lon, lat):
    i, j = g.cell(lon, lat); n = int(600 / g.px_m) + 1
    w = a[max(i - n, 0):i + n + 1, max(j - n, 0):j + n + 1]
    yy, xx = np.mgrid[max(i - n, 0) - i:min(i + n + 1, g.h) - i, max(j - n, 0) - j:min(j + n + 1, g.w) - j]
    v = w[np.hypot(yy, xx) * g.px_m <= 600]; v = v[np.isfinite(v)]
    return float(v.max()) if v.size else float("nan")


def stats(e, tol=None):
    e = np.asarray(e, float); ok = np.isfinite(e); v = e[ok]
    if not v.size:
        return {"n": 0, "n_nan": int(e.size), "mae": None, "rmse": None, "bias": None, "max_abs": None, "median_abs": None, "within_tol_pct": None}
    o = {"n": int(v.size), "n_nan": int((~ok).sum()), "mae": r(np.abs(v).mean()), "rmse": r(math.sqrt((v ** 2).mean())),
         "bias": r(v.mean()), "max_abs": r(np.abs(v).max()), "median_abs": r(np.median(np.abs(v)))}
    if tol is not None:
        o["within_tol_pct"] = r(100 * (np.abs(v) <= np.asarray(tol, float)[ok]).mean(), 1)
    return o


def polys_of(geom):
    return [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"] if geom["type"] == "MultiPolygon" else []


def raster(g, geoms):
    im = Image.new("L", (g.w, g.h), 0)
    for geom in geoms:
        for poly in polys_of(geom):
            m = Image.new("L", (g.w, g.h), 0) if len(poly) > 1 else im; d = ImageDraw.Draw(m)
            for k, ring in enumerate(poly):
                d.polygon([v for c in ring for v in g.xy(c[0], c[1])], fill=0 if k else 1)
            if m is not im:
                im = Image.fromarray(np.maximum(np.asarray(im), np.asarray(m)))
    return np.asarray(im) > 0


def bbox_mask(g, b):
    x0, y0 = g.xy(b[0], b[3]); x1, y1 = g.xy(b[2], b[1])               # pixel centres inside the box
    m = np.zeros((g.h, g.w), bool); m[max(math.ceil(y0 - .5), 0):math.floor(y1 - .5) + 1, max(math.ceil(x0 - .5), 0):math.floor(x1 - .5) + 1] = True
    return m


def zone_clip(g, z, osm):
    """OSM shape of a flat zone: runway = 30 m either side of the way, reservoir/park = polygon less a one-cell shore. None if absent."""
    oid = "/".join(z.get("source_url", "").split("/")[-2:]); key = {"way": "w", "relation": "r"}.get(oid.split("/")[0], "?") + oid.split("/")[-1]
    geom = osm.get(key)
    if geom is None:
        return None
    if geom["type"] == "LineString":
        yy, xx = np.nonzero(bbox_mask(g, [z["bbox"][0] - .001, z["bbox"][1] - .001, z["bbox"][2] + .001, z["bbox"][3] + .001]))
        p = np.array([g.xy(*c[:2]) for c in geom["coordinates"]]); best = np.full(yy.size, np.inf)
        q = np.stack([xx + .5, yy + .5], 1)
        for a, b in zip(p[:-1], p[1:]):
            ab = b - a; t = np.clip(((q - a) @ ab) / max(ab @ ab, 1e-9), 0, 1)
            best = np.minimum(best, np.hypot(*(q - a - t[:, None] * ab).T))
        m = np.zeros((g.h, g.w), bool); k = best * g.px_m <= 30; m[yy[k], xx[k]] = True
        return m
    m = raster(g, [geom])
    return ndi.binary_erosion(m, np.ones((3, 3))) if z["kind"] == "reservoir" else m


def footprints(bld):
    for p in sorted(bld.glob("*_*.json")):
        doc = json.loads(p.read_text()); ox, oy = doc["o"][:2]
        for b in doc.get("b") or []:
            ring = (b.get("p") or [[]])[0]
            if len(ring) >= 6:
                yield float(b.get("h") or 0), b.get("he") == 0, bool(b.get("x")), np.array(ring[:len(ring) // 2 * 2], float).reshape(-1, 2) * 1e-6 + (ox, oy)


def building_residue(g, grids, raw=None):
    """Footprints > 400 m2 and > 20 m: mean ground inside minus mean ground 20-60 m outside, on a 4x sub-grid (about 4.8 m)."""
    S = 4; sub = g.px_m / S
    im = Image.new("L", (g.w * S, g.h * S), 0); d = ImageDraw.Draw(im); pick = []
    for h, measured, foreign, ll in footprints(REPO / "data/twin/bld"):
        x, y = g.xy(ll[:, 0], ll[:, 1]); xy = np.stack([x, y], 1) * S
        d.polygon(xy.ravel().tolist(), fill=1)
        X, Y = xy[:, 0] * sub, xy[:, 1] * sub
        if h > 20 and .5 * abs(np.dot(X, np.roll(Y, 1)) - np.dot(Y, np.roll(X, 1))) > 400:
            pick.append((h, measured, foreign, xy))
    anyb = np.asarray(im) > 0; pad = int(60 / sub) + 2; H, W = anyb.shape
    out = {k: [] for k in grids}; meta = []
    for h, measured, foreign, xy in pick:
        x0, y0 = np.floor(xy.min(0)).astype(int) - pad; x1, y1 = np.ceil(xy.max(0)).astype(int) + pad
        if x0 < 0 or y0 < 0 or x1 >= W or y1 >= H:
            continue
        m = Image.new("L", (x1 - x0, y1 - y0), 0); ImageDraw.Draw(m).polygon((xy - (x0, y0)).ravel().tolist(), fill=1)
        ins = np.asarray(m) > 0; dist = ndi.distance_transform_edt(~ins) * sub
        ring = (dist >= 20) & (dist <= 60) & ~anyb[y0:y1, x0:x1]
        if ins.sum() < 4 or ring.sum() < 20:
            continue
        iy, ix = np.nonzero(ins); ry, rx = np.nonzero(ring)
        iy, ix, ry, rx = (iy + y0) // S, (ix + x0) // S, (ry + y0) // S, (rx + x0) // S
        meta.append((h, measured, foreign))
        for k, a in grids.items():
            vi, vr = a[iy, ix], a[ry, rx]; fi, fr = np.isfinite(vi), np.isfinite(vr)
            out[k].append(vi[fi].mean() - vr[fr].mean() if fi.mean() >= .5 and fr.mean() >= .5 else np.nan)
    M = np.array(meta, float); A = {k: np.array(v, float) for k, v in out.items()}
    if raw is not None:
        raw.update(A)
    common = np.all([np.isfinite(v) for v in A.values()], 0); res = {}

    def q(v):
        v = v[np.isfinite(v)]
        return {"n": int(v.size), "median": r(np.median(v)), "p90": r(np.percentile(v, 90)), "mean": r(v.mean())} if v.size else {"n": 0}
    for k, v in A.items():
        res[k] = {**q(v), "n_nan": int(np.isnan(v).sum()), "common": q(v[common]), "over_60m_tall": q(v[M[:, 0] > 60]),
                  "measured_height_only": q(v[M[:, 1] > 0]), "singapore_only": q(v[M[:, 2] == 0])}
    return res, len(pick), len(meta)


def paired(e, b, m):
    """MAE and gain over the serving grid on the points of mask m that both grids cover."""
    k = m & np.isfinite(e) & np.isfinite(b); x, y = np.abs(e[k]), np.abs(b[k])
    return {"n": int(k.sum()), "mae": r(x.mean()), "srtm_bare_mae": r(y.mean()), "gain": r(y.mean() - x.mean())} if k.any() else {"n": 0, "mae": None, "srtm_bare_mae": None, "gain": None}


def cleaned(g, a):
    """Clean-up variants of a candidate, in memory only. Settings fixed beforehand (build_terrain.py's own, or one-cell margin); none tuned on the truth points."""
    quiet = lambda *x: None; bld = REPO / "data/twin/bld"
    s = np.nan_to_num(a, nan=0.0).astype(np.float32); s[s < bt.SEA_CLAMP] = 0
    mask = bt.dilate(bt.rasterise_buildings(g, bld, quiet)[0] > 0, 1) & (s > 0)
    fill, dist = bt.onion_fill(s, ~mask, bt.ONION_MAX_ITER); fill = bt.relax(fill, ~mask | (dist < 0), bt.RELAX_ITERS)
    return {"sea fill only": s, "full pass": bt.bare_earth(s, g, bld, REPO / "data/twin/nature", quiet)[0],
            "full pass, no forest step": bt.bare_earth(s, g, bld, REPO / "data/twin/no_such_folder", quiet)[0],
            "footprints + 1 cell only": np.where(mask, np.minimum(s, fill), s).astype(np.float32)}


def hillshade(a, px):
    gy, gx = np.gradient(a, px); z = 4.0
    n = np.sqrt((z * gx) ** 2 + (z * gy) ** 2 + 1); az, al = math.radians(315), math.radians(45)
    return np.clip((-z * gx * math.sin(az) * math.cos(al) + z * gy * math.cos(az) * math.cos(al) + math.sin(al)) / n, 0, 1)


def images(g, grids, diffs=None):
    IMG.mkdir(parents=True, exist_ok=True); out = []; ext = [g.W, g.E, g.S, g.N]

    def save(fig, name):
        p = IMG / name; fig.savefig(p, dpi=100, bbox_inches="tight"); plt.close(fig)
        assert p.stat().st_size < 1.5e6, p
        out.append(str(p.relative_to(REPO)))
    thumb = lambda a: a[:g.h // 3 * 3, :g.w // 3 * 3].reshape(g.h // 3, 3, g.w // 3, 3).mean((1, 3))
    T = {k: thumb(a) for k, a in grids.items()}
    grey = plt.get_cmap("gray").copy(); grey.set_bad("#7fb2d9"); div = plt.get_cmap("RdBu_r").copy(); div.set_bad("#bdbdbd")
    for k, a in T.items():
        fig, ax = plt.subplots(figsize=(9, 6.8)); ax.imshow(hillshade(a, g.px_m * 3), cmap=grey, vmin=0, vmax=1, extent=ext)
        ax.set_title(f"{k}: hillshade, heights x4 (blue = no data)"); save(fig, f"hillshade_{k}.png")
    for k in CANDS if diffs is None else diffs:
        fig, ax = plt.subplots(figsize=(9.6, 6.8)); m = ax.imshow(T[k] - T["srtm_bare"], cmap=div, vmin=-20, vmax=20, extent=ext)
        fig.colorbar(m, ax=ax, shrink=.7, extend="both", label="metres"); ax.set_title(f"{k} minus srtm_bare (red = candidate higher, grey = no data)"); save(fig, f"diff_{k}_minus_srtm_bare.png")
    return out


def main():
    t0 = time.time(); tj = json.loads((TER / "terrain.json").read_text()); g = bt.Grid(tj["bbox"], tj["w"], tj["h"])
    truth = json.loads(TRUTH.read_text()); pts = truth["points"]; grids = {k: load(k, g) for k in GRIDS}
    J = {"built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "script": str(Path(__file__).resolve().relative_to(REPO)), "grids": {k: {"licence_ok": LICENCE[k]} for k in GRIDS}}
    # 1 ---- truth points
    val = {k: [] for k in GRIDS}; table = []; hi = {k: [] for k in GRIDS}; pk = {k: [] for k in GRIDS}
    for p in pts:
        row = {x: p.get(x) for x in ("name", "kind", "confidence", "lon", "lat", "height_m", "tolerance_m")}
        row["scored"] = p["name"] not in EXCLUDE; row["values"], row["errors"], row["max600"] = {}, {}, {}
        for k, a in grids.items():
            v5, vb = win5(g, a, p["lon"], p["lat"]), bilinear(g, a, p["lon"], p["lat"])
            v = v5 if p["kind"] == "summit" else vb
            e = v - p["height_m"]; row["values"][k], row["errors"][k] = r(v), r(e)
            if p["kind"] == "aerodrome":
                m = max600(g, a, p["lon"], p["lat"]); row["max600"][k] = r(m)
            else:
                m = np.nan
            hi[k].append(m - p["height_m"]); val[k].append(e); pk[k].append((v5 if p["kind"] in ("summit", "spot") else vb) - p["height_m"])
        table.append(row)
    E = {k: np.array(v, float) for k, v in val.items()}
    K = np.array([p["kind"] for p in pts]); sc = np.array([p["name"] not in EXCLUDE for p in pts]); tol = np.array([p["tolerance_m"] for p in pts], float)
    conf = np.array([p["confidence"] for p in pts]); names = np.array([p["name"] for p in pts]); H = np.array([p["height_m"] for p in pts], float)
    common = sc & np.all([np.isfinite(e) for e in E.values()], 0); full = [k for k in GRIDS if np.isfinite(E[k][sc]).mean() > .95]
    common_full = sc & np.all([np.isfinite(E[k]) for k in full], 0)
    arp = np.array(["ARP" in n or "Air Base" in n for n in names]); foreign = np.array([n.endswith(FOREIGN) for n in names])
    J["common_points_all_grids"] = int(common.sum()); J["near_complete_grids"] = full
    for k in GRIDS:
        o, e = J["grids"][k], E[k]; o["points"] = stats(e[sc], tol[sc])
        o["by_kind"] = {q: stats(e[sc & (K == q)], tol[sc & (K == q)]) for q in ("summit", "aerodrome", "spot")}
        pair = sc & np.isfinite(e) & np.isfinite(E["srtm_bare"])
        o["paired_with_srtm_bare"] = {"n": int(pair.sum()), "mae": r(np.abs(e[pair]).mean()), "srtm_bare_mae": r(np.abs(E["srtm_bare"][pair]).mean())}
        o["points_common_all"] = stats(e[common]); o["points_common_near_complete"] = stats(e[common_full]) if k in full else None
        o["aerodrome_max600"] = stats(np.array(hi[k])[sc & (K == "aerodrome")])
        o["sensitivity"] = {"high_confidence_only": stats(e[sc & (conf == "high")]), "runway_thresholds_only": stats(e[sc & (K == "aerodrome") & ~arp]),
                            "without_bukit_timah": stats(e[sc & (names != "Bukit Timah Hill")]), "singapore_only": stats(e[sc & ~foreign]),
                            "spots_as_5x5_max": stats(np.array(pk[k])[sc]), "truth_under_30m": stats(e[sc & (H < 30)]), "truth_30m_and_over": stats(e[sc & (H >= 30)])}
    # points every near-complete grid misses by more than 15 m in the same direction: the published height or position is suspect, not the grids
    F = np.stack([E[k] for k in full]); odd = sc & ((F > 15).all(0) | (F < -15).all(0)); J["suspect_truth_points"] = names[odd].tolist()
    rng = np.random.default_rng(20261226); ix = rng.integers(0, int(sc.sum()), (5000, int(sc.sum())))
    for k in GRIDS:
        J["grids"][k]["sensitivity"]["without_suspect_points"] = stats(E[k][sc & ~odd])
        if k in full and k != "srtm_bare":
            d = (np.abs(E["srtm_bare"]) - np.abs(E[k]))[sc]; J["grids"][k]["mae_gain_vs_bare_95pct"] = [r(v) for v in np.percentile(d[ix].mean(1), [2.5, 97.5])]
    ids = [int(p["source_url"].rsplit("/", 1)[-1]) for p in pts if p["kind"] == "spot" and "/node/" in p.get("source_url", "")]
    J["osm_spots"] = {"n": int((sc & (K == "spot")).sum()), "with_node_link": len(ids), "node_id_14_billion_or_more": sum(i >= 14_000_000_000 for i in ids)}
    high, osm_spot = conf == "high", K == "spot"
    groups = {"all": sc, "high_confidence": sc & high, "runway_ends": sc & high & (K == "aerodrome"), "high_summits": sc & high & (K == "summit"), "non_osm": sc & ~osm_spot,
              "osm_spots": sc & osm_spot, "under_30m": sc & (H < 30), "under_30m_peak": sc & (H < 30), "from_30m": sc & (H >= 30)}
    PK = {k: np.array(v, float) for k, v in pk.items()}

    def by_group(e, peak):
        o = {n: paired(peak if n.endswith("_peak") else e, PK["srtm_bare"] if n.endswith("_peak") else E["srtm_bare"], m) for n, m in groups.items()}
        for n in GATE:
            q = np.flatnonzero(groups[n] & np.isfinite(e)); d = np.abs(E["srtm_bare"][q]) - np.abs(e[q])
            o[n]["gain_95pct"] = [r(v) for v in np.percentile(d[rng.integers(0, q.size, (5000, q.size))].mean(1), [2.5, 97.5])]
        return o
    for k in GRIDS:
        J["grids"][k]["evidence_groups"] = by_group(E[k], PK[k])
    J["points"] = table; print("points", round(time.time() - t0)); sys.stdout.flush()
    # 2 ---- building residue
    res, n_pick, n_used = building_residue(g, grids); J["building_test"] = {"footprints_over_400m2_and_20m": n_pick, "with_usable_ring": n_used}
    for k in GRIDS:
        J["grids"][k]["building_residue"] = res[k]
    print("residue", n_pick, n_used, round(time.time() - t0)); sys.stdout.flush()
    # 2b --- wider control: tall-building cells minus the mean of open cells (40 m or more from any footprint) within about 290 m
    sub = json.loads((REPO / "data/geo/subzones.geojson").read_text()); land = raster(g, [f["geometry"] for f in sub["features"]])
    hr = bt.rasterise_buildings(g, REPO / "data/twin/bld", print)[0]; okv = land & np.all([np.isfinite(a) for a in grids.values()], 0)
    opn = (ndi.distance_transform_edt(hr == 0) * g.px_m >= 40) & okv & (grids["copdem_glo30"] > .5) & (grids["srtm_surface"] > .5)
    cnt = bt.box_sum(opn.astype(np.float32), 15); use = (hr > 20) & okv & (cnt >= 30); J["building_test"]["wide_ring_cells"] = int(use.sum())
    cbd = bbox_mask(g, next(z["bbox"] for z in truth["flat_zones"] if z["kind"] == "cbd"))
    wide = lambda a: (np.nan_to_num(a) - bt.box_sum(np.where(opn, a, 0), 15) / np.maximum(cnt, 1))[use]
    for k, a in grids.items():
        v = wide(a); c = a[cbd]; c = c[np.isfinite(c)]
        J["grids"][k]["building_wide_ring"] = {"median": r(np.median(v)), "mean": r(v.mean()), "p90": r(np.percentile(v, 90))}
        J["grids"][k]["downtown_core"] = {"median": r(np.median(c)), "p90": r(np.percentile(c, 90)), "max": r(c.max()), "stdev": r(c.std()), "nodata_pct": r(100 * (1 - c.size / cbd.sum()), 1)}
    # 3 ---- flatness, box as given and clipped to the OSM shape
    want = {"/".join(z.get("source_url", "").split("/")[-1:]) for z in truth["flat_zones"]}; osm = {}
    for f in ("aero.ndjson", "water.ndjson", "woods.ndjson"):
        for line in open(OSM / f):
            i = line[7:line.index('"', 7)]
            if i[1:] in want:
                osm[i] = json.loads(line)["g"]
    J["flat_zones"] = []; clip = []
    for z in truth["flat_zones"]:
        row = {"name": z["name"], "kind": z["kind"], "limit_m": z["expected_stdev_max_m"], "expected_height_m": z.get("expected_height_m"), "bbox": {}, "clipped": {}}
        for tag, m in (("bbox", bbox_mask(g, z["bbox"])), ("clipped", zone_clip(g, z, osm))):
            if m is None:
                row[tag] = None; continue
            if tag == "clipped" and all(np.isfinite(a[m]).sum() >= 10 for a in grids.values()):
                clip.append(m)
            for k, a in grids.items():
                v = a[m]; f = np.isfinite(v); row[tag][k] = {"stdev": r(v[f].std()), "median": r(np.median(v[f])), "nan_pct": r(100 * (~f).mean(), 1)} if f.sum() >= 10 else {"stdev": None, "median": None, "nan_pct": r(100 * (~f).mean(), 1)}
        J["flat_zones"].append(row)
    for k in GRIDS:
        o = J["grids"][k]["flatness"] = {}
        for tag in ("bbox", "clipped"):
            zs = [z for z in J["flat_zones"] if z[tag]]; got = [(z[tag][k]["stdev"], z["limit_m"]) for z in zs if z[tag][k]["stdev"] is not None]
            both = [z[tag][k]["stdev"] for z in zs if all(z[tag][q]["stdev"] is not None for q in GRIDS)]
            o[tag] = {"zones": len(got), "pass_pct": r(100 * np.mean([s <= l for s, l in got]), 1), "mean_stdev": r(np.mean([s for s, _ in got])), "zones_in_all_grids": len(both), "mean_stdev_zones_in_all_grids": r(np.mean(both))}
            ry = [z[tag][k]["stdev"] for z in zs if z["kind"] == "runway" and z[tag][k]["stdev"] is not None]; o[tag]["runway_mean_stdev"] = r(np.mean(ry))
    # 4, 5, 6 ---- land below sea, nodata, roughness
    rz = [(z["name"], bbox_mask(g, z["bbox"])) for z in truth["reclaimed_zones"]]
    fall = grids["srtm_surface"] > .5
    for _, m in rz:
        fall = fall | m
    J["land_proxies"] = {"headline": "data/geo/subzones.geojson (332 URA subzones, Singapore only; the folders data/twin/subzones and data/twin/areas do not exist)", "headline_px": int(land.sum()),
                         "fallback": "srtm_surface > 0.5 m plus every reclaimed-zone box (includes Johor and Batam, and open sea inside the boxes)", "fallback_px": int(fall.sum())}

    def below(a, m):
        v = a[m]; f = np.isfinite(v); w = v[f]
        return {"px": int(v.size), "nodata_pct": r(100 * (~f).mean()), "below_0_pct": r(100 * (w < 0).mean()) if w.size else None,
                "at_or_below_0_pct": r(100 * (w <= 0).mean()) if w.size else None, "below_1_pct": r(100 * (w < 1).mean()) if w.size else None, "median_m": r(np.median(w)) if w.size else None}
    slope = {}
    for k, a in grids.items():
        gy, gx = np.gradient(a); slope[k] = np.hypot(gx, gy)
    ok = land & np.all([np.isfinite(s) for s in slope.values()], 0); J["roughness_common_px"] = int(ok.sum())
    for k, a in grids.items():
        o = J["grids"][k]; o["land"] = below(a, land); o["land_fallback_proxy"] = below(a, fall); s = slope[k][land]
        o["roughness"] = {"land_mean_gradient_m_per_px": r(np.nanmean(s), 3), "on_cells_valid_in_all_grids": r(slope[k][ok].mean(), 3)}
    J["reclaimed_zones"] = [{"name": n, "land_px": int((m & land).sum()), "grids": {k: below(a, m & land) for k, a in grids.items()}, "grids_whole_box": {k: below(a, m) for k, a in grids.items()}} for n, m in rz]
    print("land", round(time.time() - t0)); sys.stdout.flush()
    # 6b --- clean-up variants of the two candidates that cover the whole island, scored the same way before anything is recommended
    var = {}; J["cleanup_tests"] = []
    for k in ("gedtm30_v1_2", "copdem_glo30"):
        for n, a in cleaned(g, grids[k]).items():
            var[(k, n)] = a
    vres = building_residue(g, var)[0]; print("variants", round(time.time() - t0)); sys.stdout.flush()
    for (k, n), a in var.items():
        e = np.array([(win5 if p["kind"] == "summit" else bilinear)(g, a, p["lon"], p["lat"]) - p["height_m"] for p in pts])
        q = np.array([(win5 if p["kind"] in ("summit", "spot") else bilinear)(g, a, p["lon"], p["lat"]) - p["height_m"] for p in pts])
        J["cleanup_tests"].append({"grid": k, "variant": n, "evidence_groups": by_group(e, q), "residue": vres[(k, n)], "wide_ring_p90": r(np.percentile(wide(a), 90)),
                                   "land": below(a, land), "clipped_stdev": r(np.mean([a[m].std() for m in clip]))})
    # verdict ---- the task's rule, on paired points, with explicit tolerances
    b = J["grids"]["srtm_bare"]; bstd = b["flatness"]["clipped"]["mean_stdev_zones_in_all_grids"]
    J["rule"] = {"gain_mae_m": GAIN_MAE, "gain_residue_m": GAIN_RES, "mae_gain_needed_in": list(GATE), "residue_statistic": "90th percentile", "loss_tolerances": LOSS, "decisions": {}}

    def decide(eg, res, lnd, std, lic):
        d = {"mae_gain": {n: eg[n]["gain"] for n in GATE}, "residue_p90_gain": r(b["building_residue"]["p90"] - res["p90"]), "residue_median_gain_not_in_rule": r(abs(b["building_residue"]["median"]) - abs(res["median"])),
             "below1_loss_pts": r(lnd["below_1_pct"] - b["land"]["below_1_pct"]), "nodata_land_pct": lnd["nodata_pct"], "stdev_loss": r(std - bstd)}
        lose = [n for n, bad in (("mae", min(d["mae_gain"].values()) < -LOSS["mae"]), ("residue p90", d["residue_p90_gain"] < -LOSS["residue"]), ("land below 1 m", d["below1_loss_pts"] > LOSS["below1_pts"]),
                                 ("flatness", d["stdev_loss"] > LOSS["stdev"]), ("holes over land", d["nodata_land_pct"] > LOSS["nodata_land_pct"])) if bad]
        gain = [n for n, good in (("mae", min(d["mae_gain"].values()) >= GAIN_MAE), ("residue p90", d["residue_p90_gain"] >= GAIN_RES)) if good]
        d.update(mae_gain_only_when_osm_spots_pooled=bool(d["mae_gain"]["all"] >= GAIN_MAE and "mae" not in gain), clear_gains=gain, losses=lose, licence_ok=lic, eligible=bool(gain and not lose and lic))
        return d
    for k in CANDS:
        o = J["grids"][k]; J["rule"]["decisions"][k] = decide(o["evidence_groups"], o["building_residue"], o["land"], o["flatness"]["clipped"]["mean_stdev_zones_in_all_grids"], o["licence_ok"].startswith("yes"))
    for t in J["cleanup_tests"]:
        t["decision"] = decide(t["evidence_groups"], t["residue"], t["land"], t["clipped_stdev"], J["grids"][t["grid"]]["licence_ok"].startswith("yes"))
    el = [k for k in CANDS if J["rule"]["decisions"][k]["eligible"]]
    J["recommendation"] = min(el, key=lambda k: (J["grids"][k]["points"]["mae"], J["grids"][k]["building_residue"]["p90"])) if el else "srtm_bare"
    J["rule_result"] = f"{J['recommendation']} passes" if el else "not established: no candidate shows a clear gain in every evidence group without losing elsewhere"
    old = ST / f"TERRAIN_EVAL_{DAY}.json"
    J["images"] = json.loads(old.read_text()).get("images", []) if "--no-images" in sys.argv and old.exists() else images(g, grids)
    J["scoreboard"] = [board(k, J) for k in GRIDS]
    write_md(J)
    J["seconds"] = round(time.time() - t0, 1)
    old.write_text(json.dumps(J, indent=1, ensure_ascii=False, allow_nan=False)); print("recommend", J["recommendation"], "|", J["rule_result"], J["seconds"], "s")


def write_md(J):
    G, D = J["grids"], J["rule"]["decisions"]; L = []; c = lambda v: "-" if v is None else str(v)
    row = lambda *a: L.append("| " + " | ".join(c(x) for x in a) + " |")

    def head(*a):
        row(*a); L.append("|" + "---|" * len(a))
    ge, ba, co = G["gedtm30_v1_2"], G["srtm_bare"], G["copdem_glo30"]; win = J["recommendation"]; EG = ge["evidence_groups"]; T = J["cleanup_tests"]
    tst = lambda k, n: next(t for t in T if t["grid"] == k and t["variant"] == n)
    L += [f"# Singapore terrain grids: scores against published heights ({DAY})", "",
          f"**Recommendation: `{win}`. Rule result: {J['rule_result']}.** Written by `pipeline/twin/dev/terrain_eval.py`; all numbers are in `TERRAIN_EVAL_{DAY}.json`. Heights in metres; error = grid minus published height.", ""]
    if win == "srtm_bare":
        ok_pooled = [t for t in T if t["decision"]["mae_gain"]["all"] >= GAIN_MAE and not t["decision"]["losses"]]
        full, os_ = tst("gedtm30_v1_2", "full pass"), J["osm_spots"]
        L += ["## Recommendation", "",
              "- **Keep today's grid (`srtm_bare`). Do not adopt any candidate on this evidence.**",
              f"- GEDTM30 v1.2 clears the {GAIN_MAE} bar only when {os_['n']} crowd-sourced OpenStreetMap spots are pooled in: gain {EG['all']['gain']} on all {EG['all']['n']} points, but {EG['high_confidence']['gain']} on the {EG['high_confidence']['n']} high-confidence points (95 % range {EG['high_confidence']['gain_95pct'][0]} to {EG['high_confidence']['gain_95pct'][1]}) and {EG['non_osm']['gain']} on all {EG['non_osm']['n']} points that are not OSM spots. The truth set says to score high-confidence points first.",
              f"- {os_['node_id_14_billion_or_more']} of the {os_['with_node_link']} OSM spots with a node link have ids above 14 billion, so they look recently added. Where their heights came from is not known.",
              f"- GEDTM30 also leaves more building bumps: residue at the 90th percentile {ba['building_residue']['p90']} to {ge['building_residue']['p90']}, wide ring {ba['building_wide_ring']['p90']} to {ge['building_wide_ring']['p90']}.",
              f"- **Do not run the `build_terrain.py` clean-up on GEDTM30.** The earlier version of this report advised it untested. Tested now, it makes the average error {full['evidence_groups']['all']['mae']}, against {ba['points']['mae']} today.",
              f"- What the candidates do better: runway ends (GEDTM30 {EG['runway_ends']['mae']} against {EG['runway_ends']['srtm_bare_mae']}, but {EG['runway_ends']['n']} points at two airports) and land shown as sea (under 1 m: {ba['land']['below_1_pct']} % to {ge['land']['below_1_pct']} %).",
              "- **What would settle it:** surveyed points across hills and built-up low ground (SLA vertical control is the lead in the candidate record), or the owner deciding that OSM spots count.",
              f"- **If OSM spots were counted:** the raw candidates would still fail on residue, but {len(ok_pooled)} of the {len(T)} clean-up variants below would pass: " + "; ".join(f"{t['grid']} with {t['variant']} (gain {t['evidence_groups']['all']['gain']}, residue {t['residue']['p90']})" for t in ok_pooled) + ". They are leads to re-test on new points, not options to serve: several variants were scored on the same points, so the best one is flattered.", ""]
    L += ["## Scoreboard", ""]
    head("Grid", "Points", "MAE", "RMSE", "Bias", "Max error", "Summit MAE", "Aerodrome MAE", "Spot MAE", "Within tolerance %", "No-data points")
    for k in GRIDS:
        o, p, q = G[k], G[k]["points"], G[k]["by_kind"]; row(k, p["n"], p["mae"], p["rmse"], p["bias"], p["max_abs"], q["summit"]["mae"], q["aerodrome"]["mae"], q["spot"]["mae"], p["within_tol_pct"], p["n_nan"])
    L += ["", "## Does the gain hold in each kind of evidence?", "",
          f"Average error, with the gain over today's grid on the same points in brackets. The rule needs {GAIN_MAE} in the All, High confidence and All-but-OSM columns. n = points today's grid covers.", ""]
    head("Grid", *[f"{v} (n {ba['evidence_groups'][n]['n']})" for n, v in GROUP_LABEL.items()])
    for k in GRIDS:
        q = G[k]["evidence_groups"]; row(k, *["-" if not q[n]["n"] else f"{q[n]['mae']} ({q[n]['gain']:+})" + ("" if q[n]["n"] == ba["evidence_groups"][n]["n"] else f" n {q[n]['n']}") for n in GROUP_LABEL])
    L += ["", f"Hill peaks dominate the headline: {EG['from_30m']['n']} of {EG['all']['n']} points are at 30 m or more, while most of the twin is low ground. Under 30 m the GEDTM30 gain is {EG['under_30m']['gain']}, and {EG['under_30m_peak']['gain']} if spots are read as a 5x5 maximum. On the {J['common_points_all_grids']} points every grid covers, MAE is " + ", ".join(f"{k} {G[k]['points_common_all']['mae']}" for k in GRIDS) + f". Every near-complete grid misses {', '.join(J['suspect_truth_points'])} by over 15 m the same way; without them GEDTM30 scores {ge['sensitivity']['without_suspect_points']['mae']} against {ba['sensitivity']['without_suspect_points']['mae']}.", "",
          "## Clean-up tests (in memory, nothing saved)", ""]
    head("Base", "Clean-up", "MAE all (gain)", "High confidence (gain)", "All but OSM (gain)", "Residue 90th", "Wide ring 90th", "Land < 1 m %", "Loses on", "Passes rule")
    for t in T:
        q = t["evidence_groups"]; row(t["grid"], t["variant"], *[f"{q[n]['mae']} ({q[n]['gain']:+})" for n in GATE], t["residue"]["p90"], t["wide_ring_p90"], t["land"]["below_1_pct"], ", ".join(t["decision"]["losses"]) or "none", "yes" if t["decision"]["eligible"] else "no")
    L += ["", "The full pass was tuned for SRTM: it also takes up to 15 m off forest. GEDTM30 is already a terrain model, so forest is lowered twice; leaving that step out brings its error back to " + str(tst("gedtm30_v1_2", "full pass, no forest step")["evidence_groups"]["all"]["mae"]) + ". No setting was tuned on the truth points. Any clean-up removes the same footprints the residue test measures, so a low residue is partly by construction.", ""]
    L.pop()
    L += ["", "## Building residue (0 = no trace of buildings)", ""]
    head("Grid", "Median", "90th pct", "Wide ring median", "Wide ring 90th", "Downtown median", "Downtown 90th", "Downtown max", "Max within 600 m of aerodrome points, bias")
    for k in GRIDS:
        o, w, d = G[k]["building_residue"], G[k]["building_wide_ring"], G[k]["downtown_core"]; row(k, o["median"], o["p90"], w["median"], w["p90"], d["median"], d["p90"], d["max"], G[k]["aerodrome_max600"]["bias"])
    L += ["", f"{J['building_test']['with_usable_ring']:,} footprints over 400 m2 and 20 m tall (most heights are estimates). The rule reads the 90th percentile. The median cannot tell the grids apart: the two known surface models also score near 0, because a 30 m pixel spreads a tower into the 20-60 m ring. The wide ring uses open ground within about 290 m. Today's grid was built by removing these same footprints, so its low score is partly by construction.", "",
          "## Flatness, land below sea, holes, roughness", ""]
    head("Grid", "Zone stdev (box)", "Pass %", "Zone stdev (clipped, zones all grids cover)", "Pass % (clipped)", "Land < 0 m %", "Land <= 0 m %", "Land < 1 m %", "< 1 m %, wider proxy", "No data %", "Roughness", "Roughness, shared cells")
    for k in GRIDS:
        o, f = G[k], G[k]["flatness"]; row(k, f["bbox"]["mean_stdev"], f["bbox"]["pass_pct"], f["clipped"]["mean_stdev_zones_in_all_grids"], f["clipped"]["pass_pct"], o["land"]["below_0_pct"], o["land"]["at_or_below_0_pct"], o["land"]["below_1_pct"], o["land_fallback_proxy"]["below_1_pct"], o["land"]["nodata_pct"], o["roughness"]["land_mean_gradient_m_per_px"], o["roughness"]["on_cells_valid_in_all_grids"])
    L += ["", "The boxes include land beside runways and reservoirs, so the clipped column (30 m either side of the runway line; water polygons) is the fair one. Land = `data/geo/subzones.geojson`; the folders named in the brief do not exist. The wider proxy is srtm_surface > 0.5 m plus the reclaimed boxes. Today's grid sets sea to exactly 0, so it can never score below 0 m.", "", "Land under 1 m inside each reclaimed zone, % (DeltaDTM: of the cells it has):", ""]
    head("Grid", *[z["name"] for z in J["reclaimed_zones"]])
    for k in GRIDS:
        row(k, *[z["grids"][k]["below_1_pct"] for z in J["reclaimed_zones"]])
    row("DeltaDTM no data %", *[z["grids"]["deltadtm_v1_1"]["nodata_pct"] for z in J["reclaimed_zones"]])
    L += ["", "## Why not the others", "",
          f"- **DeltaDTM**: cleanest ground (runway ends within {G['deltadtm_v1_1']['sensitivity']['runway_thresholds_only']['mae']} on average) but {G['deltadtm_v1_1']['land']['nodata_pct']} % of land is empty and hills are flattened: Mount Faber reads 24 against 105, and the source tile says the same. Useful only as a low-ground patch.",
          f"- **Copernicus GLO-30**: a surface model. Gain {D['copdem_glo30']['mae_gain']['all']} on all points, {D['copdem_glo30']['mae_gain']['high_confidence']} on high-confidence and {D['copdem_glo30']['mae_gain']['non_osm']} without OSM spots; it reads high on wooded hills (summit bias {co['by_kind']['summit']['bias']}).",
          f"- **DiluviumDEM**: gain only {D['diluviumdem_v1']['mae_gain']['all']} overall, and empty on ground of 80 m or more. Its high-confidence gain ({D['diluviumdem_v1']['mae_gain']['high_confidence']}) rests on runway ends alone.", "",
          "## Caveats", "",
          "- Today's grid is SRTM-type (nominally EGM96); the candidates use EGM2008; published heights use the Singapore datum. The offsets are a few decimetres and were not corrected.",
          "- Bukit Timah was used to tune today's grid, so that point flatters it. Bukit Puaka is listed but not scored (quarried). There are no reservoir heights in the truth set.",
          "- A 5x5 summit window with any empty cell is skipped: a partial maximum would be false. Air-base points are the landing area's high point, not the ground at that spot.",
          "- Tuas Port and the Tekong polder were reclaimed after every source was flown (about 2000 to 2015), so every grid shows most or all of them as sea or empty.",
          "- The evidence groups and the 90th-percentile residue were added to the rule after the first run was reviewed, so they were chosen with the scores known. On the first version (pooled MAE, median residue) GEDTM30 and Copernicus passed.",
          "- The groups are small (13 and 25 points) and their ranges are wide: this fails to confirm a gain, it does not show there is none.",
          "- \"Losing elsewhere\" was given no numbers. This script used: " + ", ".join(f"{a} {b}" for a, b in LOSS.items()) + ".", "",
          "## Images (`data/twin/captures/terrain_eval/`)", "", ", ".join(Path(p).name for p in J["images"]), "", "## Every point: grid value (error)", ""]
    L += ["Three points per row, to keep the file short; the grid order repeats.", ""]
    H2 = ["Point", "Kind", "Published", *GRIDS]; head(*H2, *H2, *H2)
    cell = lambda p: [p["name"] + ("" if p["scored"] else " (not scored)"), p["kind"], p["height_m"], *[("-" if p["values"][k] is None else f"{p['values'][k]:.1f} ({p['errors'][k]:+.1f})") for k in GRIDS]]
    P = [cell(p) for p in J["points"]]
    for i in range(0, len(P), 3):
        row(*sum((P[i:i + 3] + [[""] * len(H2)] * 2)[:3], []))
    assert len(L) <= 160, len(L)
    (ST / f"TERRAIN_EVAL_{DAY}.md").write_text("\n".join(L) + "\n"); print("md lines", len(L))


def board(k, J):
    o = J["grids"][k]; p = o["points"]; q = o["paired_with_srtm_bare"]; f = o["flatness"]
    d = {"grid": k, "n_points": p["n"], "mae_m": p["mae"], "rmse_m": p["rmse"], "bias_m": p["bias"], "max_abs_err_m": p["max_abs"], "summit_mae_m": o["by_kind"]["summit"]["mae"],
         "aerodrome_mae_m": o["by_kind"]["aerodrome"]["mae"], "building_residue_m": o["building_residue"]["p90"], "flat_zone_stdev_m": f["bbox"]["mean_stdev"],
         "land_below_0_pct": o["land"]["below_0_pct"], "land_below_1_pct": o["land"]["below_1_pct"], "nodata_land_pct": o["land"]["nodata_pct"],
         "roughness": o["roughness"]["land_mean_gradient_m_per_px"], "licence_ok": o["licence_ok"],
         "notes": f"{p['n_nan']} points skipped (no data); MAE gain over srtm_bare on shared points: all {o['evidence_groups']['all']['gain']}, high-confidence {o['evidence_groups']['high_confidence']['gain']} (n {o['evidence_groups']['high_confidence']['n']}), non-OSM {o['evidence_groups']['non_osm']['gain']} (n {o['evidence_groups']['non_osm']['n']}), under 30 m {o['evidence_groups']['under_30m']['gain']} (n {o['evidence_groups']['under_30m']['n']}); "
                  f"building_residue_m is the 90th percentile (median {o['building_residue']['median']}, wide-ring p90 {o['building_wide_ring']['p90']}); "
                  f"flat-zone stdev clipped to OSM shapes {f['clipped']['mean_stdev']}; within tolerance {p['within_tol_pct']} %"}
    return {a: v for a, v in d.items() if v is not None}


# ================================================================ round 2: built variants and the pre-registered pick rule ================================
VDIR = TER / "variants2"
VARIANTS = ["cop_raw", "cop_fp1", "cop_fp1_c5", "cop_fp1_c10", "cop_fp1_c15", "cop_full_nf", "cop_full_c5", "cop_full_c10", "cop_full_c15", "ged_fp1"]
SWEEPS = {"cop_fp1": ["cop_fp1", "cop_fp1_c5", "cop_fp1_c10", "cop_fp1_c15"], "cop_full": ["cop_full_nf", "cop_full_c5", "cop_full_c10", "cop_full_c15"]}
WIDE_GATE = "common_cop"                                # the reading of the wide-ring check that the rule uses; the others are information
WIDE_LABEL = {"common_cop": "one reference: raw Copernicus open ground (gate)", "own": "each grid's own open ground (round 1)", "common_srtm": "one reference: raw SRTM open ground",
              "common_cop_no_forest": "one reference: raw Copernicus open ground, forest cells left out"}
BASE = "srtm_bare"
RES_SLACK, GED_MARGIN, GAIN_30, GAIN_SECONDARY, N_BENCH, BENCH_TOL, N_BOOT = 0.3, 1.0, 0.5, 1.0, 30, 2.0, 2000
PROBES = {"Bukit Timah summit": (103.7764, 1.3545), "Raffles Place": (103.8514, 1.2840), "Dhoby Ghaut": (103.8457, 1.2994), "Ang Mo Kio Ave 3": (103.8458, 1.3686),
          "Changi Airport": (103.9915, 1.3644), "Marina Bay (samples point)": (103.8546, 1.2766), "Marina Bay (probe point)": (103.8600, 1.2820), "Tuas Port probe": (103.6200, 1.2600)}
PROBES.update({k: bt.PROBES[k] for k in ("marina_reservoir_centre", "tuas_phase1", "tekong_polder", "tekong_polder_inside", "macritchie_centre", "jurong_lake", "changi_east_runway")})


def load_variant(d):
    """(grid in metres, meta) of one variant folder; scale and offset come from its own terrain.json."""
    t = json.loads((d / "terrain.json").read_text()); assert t["dtype"] == "uint16-le" and (d / t["bin"]).stat().st_size == t["w"] * t["h"] * 2, d
    a = np.fromfile(d / t["bin"], "<u2").reshape(t["h"], t["w"]); v = np.round(a.astype(np.float64) * t["scale"] + t["offset"], 2).astype(np.float32)
    if t.get("nodata") is not None:
        v[a == t["nodata"]] = np.nan
    return v, t


def load_benchmarks(path, g):
    """Surveyed benchmarks inside the grid as points of kind 'benchmark'. Accepts {"points": [...]} or a list with lon, lat, height_m."""
    if not path or not Path(path).exists():
        return []
    doc = json.loads(Path(path).read_text()); rows = doc["points"] if isinstance(doc, dict) else doc
    return [{"name": str(p.get("name") or p.get("id") or i), "kind": "benchmark", "lon": float(p["lon"]), "lat": float(p["lat"]), "height_m": float(p["height_m"]), "tolerance_m": BENCH_TOL,
             "confidence": "high", "source_url": p.get("source_url", str(path))} for i, p in enumerate(rows)
            if p.get("height_m") is not None and g.W <= float(p["lon"]) <= g.E and g.S <= float(p["lat"]) <= g.N]


def gain_ci(b, e, seed=20261226):
    """Gain in mean absolute error over the baseline on paired points, with a 90 % bootstrap interval (2,000 resamples of the points)."""
    d = np.abs(b) - np.abs(e)
    if not d.size:
        return {"n": 0, "mae": None, "baseline_mae": None, "gain": None, "gain_ci90": None}
    ix = np.random.default_rng(seed).integers(0, d.size, (N_BOOT, d.size))
    return {"n": int(d.size), "mae": r(np.abs(e).mean(), 3), "baseline_mae": r(np.abs(b).mean(), 3), "gain": r(d.mean(), 3), "gain_ci90": [r(v, 3) for v in np.percentile(d[ix].mean(1), [5, 95])]}


def pick_rule(M, n_primary, say, sweep=True):
    """The pre-registered rule. M[grid] holds unrounded numbers; say(line) prints the trace. Returns the decisions."""
    b = M[BASE]; f = lambda v: f"{v:.3f}"; out = {"eligible": {}, "reasons": {}}
    say(f"1 Baseline {BASE}: primary MAE {f(b['primary'])} (n {n_primary}), secondary {f(b['secondary'])}, residue p90 {f(b['res'])}, wide ring p90 {f(b['wide'])}, flat-zone stdev {f(b['flat'])}.")
    for k in [k for k in M if k != BASE]:
        m = M[k]
        why = [t for bad, t in ((not m["licence"], "licence"), (m["nodata"] > 0, f"no data on {m['nodata']:.4f} % of land"), (m["below0"] > 0, f"{m['below0']:.4f} % of land below 0 m"),
                                (m["res"] > b["res"] + RES_SLACK, f"residue p90 {f(m['res'])} > {f(b['res'] + RES_SLACK)}"), (m["wide"] > b["wide"] + RES_SLACK, f"wide ring p90 {f(m['wide'])} > {f(b['wide'] + RES_SLACK)}"),
                                (m["flat"] > b["flat"], f"flat-zone stdev {f(m['flat'])} > {f(b['flat'])}")) if bad]
        out["eligible"][k], out["reasons"][k] = not why, "; ".join(why); say(f"2 {k}: " + ("eligible" if not why else "OUT - " + "; ".join(why)) + ".")
    el = [k for k, v in out["eligible"].items() if v]; key = lambda k: (M[k]["primary"], M[k]["secondary"], -M[k]["within"], M[k]["flat"]); out["ranking_before_sweep"] = sorted(el, key=key); out["sweeps"] = {}
    if el:
        say("3 Ranking before the canopy sweep (primary MAE): " + ", ".join(f"{k} {f(M[k]['primary'])}" for k in sorted(el, key=key)) + ".")
    while sweep and el:                                  # sweep the family of the leader; if that puts another unswept family in front, sweep it too
        lead = min(el, key=key); fam = next((n for n, v in SWEEPS.items() if lead in v and n not in out["sweeps"]), None)
        if fam is None:
            break
        sw = [k for k in SWEEPS[fam] if k in el]; w = min(sw, key=lambda k: M[k]["surveyed"]); out["sweeps"][fam] = w; el = [k for k in el if k not in sw or k == w]
        say(f"4 Canopy sweep in the {fam} family (led by {lead}), surveyed-summit MAE (OSM-summit holdout): " + ", ".join(f"{k} {f(M[k]['surveyed'])} ({f(M[k]['osm_summit'])})" for k in sw) + f". Winner {w}; the rest of the family leaves the ranking.")
    out["ranking"] = rank = sorted(el, key=key); out["pick"] = BASE; out["top"] = None
    if not rank:
        say(f"5 No variant is eligible, so there is nothing to rank or adopt. PICK = {BASE}."); return out
    say("5 Ranking (primary MAE, then secondary, within tolerance, flat zones): " + ", ".join(f"{k} {f(M[k]['primary'])}" for k in rank) + ".")
    ged, cop = [k for k in rank if M[k]["base"].startswith("gedtm30")], [k for k in rank if not M[k]["base"].startswith("gedtm30")]; top = rank[0]
    if ged and cop:
        d = M[cop[0]]["primary"] - M[ged[0]]["primary"]; top = ged[0] if d >= GED_MARGIN else cop[0]; say(f"6 GEDTM30 must beat the best Copernicus variant by {GED_MARGIN} m: {ged[0]} is {f(d)} lower than {cop[0]}, so the top is {top}.")
    else:
        say(f"6 GEDTM30 margin not needed (only one family is eligible); the top is {top}.")
    g1, g2 = b["primary"] - M[top]["primary"], b["secondary"] - M[top]["secondary"]; out["top"] = top
    if n_primary >= N_BENCH:
        ok = g1 >= GAIN_30; say(f"7 Adoption, {n_primary} primary points (30 or more): needs primary gain >= {GAIN_30}; got {f(g1)}: {'met' if ok else 'not met'}.")
    else:
        ok = g1 > 0 and g2 >= GAIN_SECONDARY; say(f"7 Adoption, {n_primary} primary points (fewer than 30): needs primary gain > 0 and secondary gain >= {GAIN_SECONDARY}; got {f(g1)} and {f(g2)}: {'met' if ok else 'not met'}.")
    out["pick"] = top if ok else BASE; say(f"8 PICK = {out['pick']}."); return out


SERVED_BEFORE = "c71fef7f2819643ad2ce72cddeb3b512"       # heights.bin served since 2026-12-27 01:18: cop_full_c5 before the land-outline rebuild
CHECK_ZONES = ("Pulau Tekong north-west polder", "Tuas Port Phase 1", "Tuas Port Phase 2", "Pasir Panjang Terminal")
POLDER, TEKONG_WAY = "Pulau Tekong north-west polder", "w1316463335"     # truth-zone name; the OSM coastline way that runs round the polder


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


def tekong_coast(g):
    """(way ids, cells inside the mapped Tekong coast, OSM water cells). The ring is chained from OSM coastline ways (each starts where the last ends)."""
    ways = {}
    for line in open(OSM / "coastline.ndjson"):
        d = json.loads(line); c = [tuple(p[:2]) for p in d["g"]["coordinates"]]; ways[c[0]] = (d["id"], c)
    ids, ring = next([i, list(c)] for i, c in ways.values() if i == TEKONG_WAY); ids = [ids]
    while ring[-1] != ring[0]:
        i, c = ways[ring[-1]]; assert i not in ids, "coastline does not close"; ids.append(i); ring += c[1:]
    return ids, raster(g, [{"type": "Polygon", "coordinates": [ring]}]), raster(g, [q for q in (json.loads(x)["g"] for x in open(OSM / "water.ndjson")) if "Polygon" in q["type"]])


def zone_check(g, a, was, src, lw, truth, water, levels):
    """Land of the platform zones, counted on the build's own land mask: the grid served before the rebuild (was) against the rebuilt one (a)."""
    n = lambda m: int(m.sum()); out = {}; rnd = lambda x: np.round(x, 2)
    for z in truth["reclaimed_zones"]:
        lvl = levels.get(z["name"])                      # the floor the build recorded for the zone
        if z["name"] not in CHECK_ZONES:
            continue
        m = bbox_mask(g, z["bbox"]) & lw["land"]; low = m & (rnd(a) < lvl)
        out[z["name"]] = {"bbox": z["bbox"], "platform_m": lvl, "land_cells": n(m), "from_osm": n(m & lw["osm_added"]), "from_official": n(m & ~lw["osm_added"]),
                          "before": {"under_1_m": n(m & (was < 1)), "below_platform": n(m & (rnd(was) < lvl)), "median": r(np.median(was[m]))},
                          "after": {"under_1_m": n(m & (rnd(a) < 1)), "at_zero": n(m & (a == 0)), "below_platform": n(low), "at_platform": n(m & (rnd(a) == lvl)), "median": r(np.median(a[m])),
                                    "below_platform_source_1_m_or_more": n(low & (src >= bt.YOUNG_LAND_M)), "below_platform_levelled_water": n(low & (src < bt.YOUNG_LAND_M) & lw["water"]), "below_platform_other": n(low & (src < bt.YOUNG_LAND_M) & ~lw["water"])},
                          "osm_water_in_box": n(bbox_mask(g, z["bbox"]) & water & ~lw["land"])}
    return out


def variants_main(names, bench_path):
    t0 = time.time(); tj = json.loads((TER / "terrain.json").read_text()); g = bt.Grid(tj["bbox"], tj["w"], tj["h"]); truth = json.loads(TRUTH.read_text())
    grids, meta = {BASE: load(BASE, g)}, {}
    for k in names:
        grids[k], meta[k] = load_variant(VDIR / k); assert meta[k]["bbox"] == tj["bbox"] and grids[k].shape == (g.h, g.w), k
    lw = bt.land_and_water(g, bt.WATER_OFFICIAL, lambda *x: None); official = lw["land"] & ~lw["osm_added"]   # build mask = SLA outline + OSM coastline
    bench = load_benchmarks(bench_path, g); pts = bench + [p for p in truth["points"] if p["name"] not in EXCLUDE]; col = lambda f: np.array([f(p) for p in pts])
    K, H, tol = col(lambda p: p["kind"]), col(lambda p: float(p["height_m"])), col(lambda p: float(p["tolerance_m"])); high = col(lambda p: p["confidence"] == "high")
    osm_src = col(lambda p: "openstreetmap" in p["source_url"]); B, spot, summit = K == "benchmark", K == "spot", K == "summit"; T = ~B; peak = spot & ~col(lambda p: p["name"].startswith("OSM aerodrome"))
    nonosm = T & ~spot; use_bench = int(B.sum()) >= N_BENCH; primary = B if use_bench else ~spot
    G = {"primary": primary, "secondary": T, "holdout_osm_spots": spot, "benchmarks": B, "non_osm_truth": nonosm, "strict_non_osm_or_high": T & (high | ~osm_src), "high_confidence": T & high,
         "runway_ends": T & high & (K == "aerodrome"), "all_aerodrome": K == "aerodrome", "surveyed_summits": summit & (high | ~osm_src), "surveyed_summits_no_bukit_timah": summit & ~osm_src,
         "all_12_truth_summits": summit, "osm_summits": peak, "under_30m": T & (H < 30), "from_30m": T & (H >= 30), "non_osm_under_30m": nonosm & (H < 30), "non_osm_from_30m": nonosm & (H >= 30)}
    val = {k: np.array([(win5 if p["kind"] == "summit" else bilinear)(g, a, p["lon"], p["lat"]) for p in pts]) for k, a in grids.items()}
    v5 = {k: np.array([win5(g, a, p["lon"], p["lat"]) for p in pts]) for k, a in grids.items()}; E = {k: v - H for k, v in val.items()}; mae = lambda e, m: float(np.abs(e[m]).mean())
    assert all(np.isfinite(e).all() for e in E.values())
    J = {"built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "scored_local_date": time.strftime("%Y-%m-%d"), "script": str(Path(__file__).resolve().relative_to(REPO)), "benchmarks_used": len(bench), "primary_set": f"{int(primary.sum())} " + ("SLA benchmarks" if use_bench else "truth points that are not OSM spots"),
         "groups": {n: {"n": int(m.sum()), "names": [p["name"] for p, x in zip(pts, m) if x] if m.sum() < 30 else None} for n, m in G.items()}, "grids": {k: {} for k in grids}}
    J["points"] = [{**{x: p.get(x) for x in ("name", "kind", "confidence", "lon", "lat", "height_m", "tolerance_m", "source_url")}, "groups": [n for n, m in G.items() if m[i]],
                    "values": {k: r(val[k][i]) for k in grids}, "errors": {k: r(E[k][i]) for k in grids}, "max5x5": {k: r(v5[k][i]) for k in grids}} for i, p in enumerate(pts)]
    arr = [i for i in np.flatnonzero(K == "aerodrome")]
    for k, a in grids.items():
        o = J["grids"][k]; e = E[k]; o["all"] = stats(e[T], tol[T]); o["primary"] = stats(e[primary], tol[primary]); o["by_kind"] = {q: stats(e[K == q], tol[K == q]) for q in ("benchmark", "summit", "aerodrome", "spot")}
        o["groups"] = {n: {**gain_ci(E[BASE][m], e[m]), "bias": r(e[m].mean()) if m.any() else None} for n, m in G.items()}
        o["osm_summits_5x5_mae"] = r(mae(v5[k] - H, peak)); o["aerodrome_max600"] = stats(np.array([max600(g, a, pts[i]["lon"], pts[i]["lat"]) - H[i] for i in arr]))
        o["probes"] = {n: r(bilinear(g, a, *ll)) for n, ll in PROBES.items()}
    # ---- artefact checks, as in round 1
    M = {k: {"primary": mae(E[k], primary), "secondary": mae(E[k], T), "within": float((np.abs(E[k][T]) <= tol[T]).mean()), "surveyed": mae(E[k], G["surveyed_summits"]), "osm_summit": mae(E[k], peak),
             "licence": True, "base": "srtm" if k == BASE else meta[k]["variant"]["base"]} for k in grids}
    raw = {}
    res, n_pick, n_used = building_residue(g, grids, raw); J["building_test"] = {"footprints_over_400m2_and_20m": n_pick, "with_usable_ring": n_used}
    land = raster(g, [f["geometry"] for f in json.loads((REPO / "data/geo/subzones.geojson").read_text())["features"]]); hr = bt.rasterise_buildings(g, REPO / "data/twin/bld", print)[0]
    ref = {k: load(k, g) for k in ["srtm_surface"] + CANDS}; far = ndi.distance_transform_edt(hr == 0) * g.px_m >= 40; cbd = bbox_mask(g, next(z["bbox"] for z in truth["flat_zones"] if z["kind"] == "cbd"))
    fin = np.all([np.isfinite(a) for a in grids.values()], 0); W = {k: {} for k in grids}; forest = bt.rasterise_forest(g, REPO / "data/twin/nature", print)[0]; cop, srt = np.nan_to_num(ref["copdem_glo30"]), ref["srtm_surface"]
    ring = lambda opn, a, n: bt.box_sum(np.where(opn, a, 0), 15) / np.maximum(n, 1); J["wide_ring"] = {"gate": WIDE_GATE, "readings": WIDE_LABEL, "p90": {}, "median": {}}
    # One mask for every grid: land, 40 m or more from any footprint, dry in both raw surfaces. The reading says whose heights stand for "open ground" on it.
    for tag, okv in (("building_wide_ring", land & fin), ("building_wide_ring_round1_cells", land & fin & np.all([np.isfinite(a) for a in ref.values()], 0))):
        opn = far & okv & (cop > .5) & (srt > .5); cnt = bt.box_sum(opn.astype(np.float32), 15); use = (hr > 20) & okv & (cnt >= 30); J["building_test"][tag + "_cells"] = int(use.sum())
        nof = opn & ~forest; cnf = bt.box_sum(nof.astype(np.float32), 15); both = use & (cnf >= 30)
        fixed = {"common_cop": (ring(opn, cop, cnt), use), "common_srtm": (ring(opn, srt, cnt), use), "common_cop_no_forest": (ring(nof, cop, cnf), both)}
        for k, a in grids.items():
            h0 = np.nan_to_num(a); o = J["grids"][k][tag] = {}
            for n, (gr, m) in {"own": (ring(opn, a, cnt), use), **fixed}.items():
                v = (h0 - gr)[m]; p90 = float(np.percentile(v, 90)); o[n] = {"median": r(np.median(v)), "mean": r(v.mean()), "p90": r(p90, 3)}
                if tag == "building_wide_ring":
                    W[k][n] = p90
            if tag == "building_wide_ring":
                M[k]["wide"] = W[k][WIDE_GATE]; d = (a - cop)[opn]; J["grids"][k]["open_ground_vs_raw_cop"] = {"cells": int(opn.sum()), "moved_over_half_metre": int((np.abs(d) > .5).sum()), "median": r(np.median(d)), "mean": r(d.mean())}
        if tag == "building_wide_ring":
            J["building_test"]["wide_ring_cells_no_forest_reading"] = int(both.sum()); J["building_test"]["open_cells"] = int(opn.sum()); J["building_test"]["open_cells_in_forest"] = int((opn & forest).sum())
    want = {z.get("source_url", "").split("/")[-1] for z in truth["flat_zones"]}; osm = {}
    for f in ("aero.ndjson", "water.ndjson", "woods.ndjson"):
        for line in open(OSM / f):
            i = line[7:line.index('"', 7)]
            if i[1:] in want:
                osm[i] = json.loads(line)["g"]
    J["flat_zones"] = []; std = {k: [] for k in grids}; lim = []; rawstd = {k: [] for k in grids}; dry = {k: [] for k in grids}
    pk_ = [f["geometry"] for f in json.loads((REPO / "data/twin/nature/parks.json").read_text())["features"] if str(f["properties"].get("name", "")).startswith("East Coast Park")]; assert pk_; ecp = raster(g, pk_)
    for z in truth["flat_zones"]:
        c, bx = zone_clip(g, z, osm), bbox_mask(g, z["bbox"]); lim.append(z["expected_stdev_max_m"]); row = {"name": z["name"], "kind": z["kind"], "limit_m": lim[-1], "clipped_px": int(c.sum()) if c is not None else 0, "bbox": {}, "clipped": {}}
        ok = c is not None and c.sum() >= 10
        for k, a in grids.items():
            sb = float(np.nanstd(a[bx], dtype=np.float64)); rawstd[k].append(sb); row["bbox"][k] = r(sb)
            if ok:
                s = float(np.std(a[c], dtype=np.float64)); std[k].append(s); row["clipped"][k] = {"stdev": r(s), "median": r(np.median(a[c]))}
        if z["kind"] != "reservoir":                     # round-2 clarification: water is level by construction, so only dry zones decide
            m = c if ok else ecp if z["name"] == "East Coast Park" else bx; row["gate_shape"] = "clipped shape" if ok else "NParks park polygon" if z["name"] == "East Coast Park" else "box"; row["gate_px"] = int(m.sum())
            row["gate"] = {k: {"stdev": r(np.std(a[m], dtype=np.float64)), "median": r(np.median(a[m]))} for k, a in grids.items()}
            for k, a in grids.items():
                dry[k].append(float(np.std(a[m], dtype=np.float64)))
        J["flat_zones"].append(row)
    rz = [(z["name"], bbox_mask(g, z["bbox"]) & land) for z in truth["reclaimed_zones"]]; J["land_px"] = int(land.sum()); J["reclaimed_zones_below_1_pct"] = {n: {k: r(100 * (a[m] < 1).mean()) for k, a in grids.items()} for n, m in rz}
    wet = raster(g, [q for q in (json.loads(x)["g"] for x in open(OSM / "water.ndjson")) if "Polygon" in q["type"]]); J["below_1_pct_without_mapped_water"] = {n: {k: r(100 * (a[m & ~wet] < 1).mean()) for k, a in grids.items()} for n, m in [("All land", land)] + rz}
    level = np.zeros((g.h, g.w), bool)
    for _, (i, j, m) in lw["flat"]:
        level[i, j] |= m
    J["land_px_official_outline"] = int(official.sum()); J["probe_in_levelled_water"] = {n: bool(level[g.cell(*ll)]) for n, ll in PROBES.items()}
    J["water_levels"] = {k: [{q: b.get(q) for q in ("name", "cells", "median_before_m", "ring_p10_m", "level_m")} for b in m["checks"]["water_flatten"]["per_body"]] for k, m in meta.items() if m["checks"].get("water_flatten")}
    for k, a in grids.items():
        o, w = J["grids"][k], a[land]; ok = np.isfinite(w); gy, gx = np.gradient(a); c = a[cbd]
        M[k].update(res=float(np.percentile(raw[k][np.isfinite(raw[k])], 90)), flat=float(np.mean(dry[k])), nodata=float(100 * (~ok).mean()), below0=float(100 * (w[ok] < 0).mean()))
        o["building_residue"] = res[k]; o["flatness"] = {"bbox_mean_stdev": r(np.mean(rawstd[k]), 3), "bbox_zones": len(rawstd[k]), "gate_mean_stdev": r(M[k]["flat"], 3), "gate_zones": len(dry[k]), "clipped_mean_stdev": r(np.mean(std[k]), 3), "clipped_zones": len(std[k]), "bbox_pass_pct": r(100 * np.mean(np.array(rawstd[k]) <= lim), 1)}
        o["land"] = {"nodata_pct": r(M[k]["nodata"], 4), "below_0_pct": r(M[k]["below0"], 4), "at_or_below_0_pct": r(100 * (w[ok] <= 0).mean()), "below_1_pct": r(100 * (w[ok] < 1).mean())}
        u = a[official]; o["land_build_mask_below_1_pct"] = r(100 * (a[lw["land"]] < 1).mean()); o["land_official_outline"] = {"nodata_pct": r(100 * (~np.isfinite(u)).mean(), 4), "below_0_pct": r(100 * (u < 0).mean(), 4), "below_1_pct": r(100 * (u < 1).mean())}
        o["roughness"] = r(np.nanmean(np.hypot(gx, gy)[land]), 3); o["downtown_core"] = {"median": r(np.median(c)), "p90": r(np.percentile(c, 90)), "max": r(c.max())}
        if k != BASE:
            o["base"], o["steps"], o["licence"] = meta[k]["variant"]["base"], meta[k]["variant"]["steps"], meta[k]["licence"]
    trace = []; np_ = int(primary.sum())

    def say(x):
        trace.append(x)
        print(x)
    D = pick_rule(M, np_, say); J["rule"] = {**D, "trace": trace, "inputs_unrounded": M, "wide_ring_unrounded": W}; J["pick"] = D["pick"]
    # ---- what moved with the rebuild: the scores of the pass before it, kept in the JSON
    old = ST / f"TERRAIN_VARIANTS_{DAY}.json"; pv = json.loads(old.read_text()) if old.exists() else {}; key = lambda p: f"{p['name']}|{p['lon']}"
    bf = pv.get("before_rebuild") or {"built_utc": pv["built_utc"], "pick": pv["pick"], "eligible": pv["rule"]["eligible"], "ranking": pv["rule"]["ranking"], "inputs_unrounded": pv["rule"]["inputs_unrounded"], "wide_ring_unrounded": pv["rule"]["wide_ring_unrounded"],
                                      "values": {key(p): p["values"] for p in pv["points"]}, "max5x5": {key(p): p["max5x5"] for p in pv["points"]}, "zones_below_1_pct": pv["reclaimed_zones_below_1_pct"],
                                      "all_land_below_1_pct": {k: q["land"]["below_1_pct"] for k, q in pv["grids"].items()}, "roughness": {k: q["roughness"] for k, q in pv["grids"].items()},
                                      "flat_gate_zones": {z["name"]: z["gate"] for z in pv["flat_zones"] if "gate" in z}, "other_readings": {n: q["pick"] for n, q in pv["rule_alternative_readings"].items()}, "tekong_polder": {k: v for k, v in pv["tekong_polder"].items() if k in ("cells", "per_grid", "point_inside")}}
    J["before_rebuild"] = bf; same = [k for k in grids if k in bf["inputs_unrounded"]]; assert len(bf["values"]) == len(J["points"])
    mv = {k: [(abs(p["values"][k] - bf["values"][key(p)][k]), abs(p["max5x5"][k] - bf["max5x5"][key(p)][k]), p["name"]) for p in J["points"]] for k in same}
    J["rebuild_effect"] = {"grids_compared": len(same), "points_compared": len(J["points"]), "largest_point_move_m": max(x[0] for v in mv.values() for x in v), "largest_5x5_move_m": max(x[1] for v in mv.values() for x in v),
                           "points_moved": sorted({x[2] for v in mv.values() for x in v if max(x[:2]) > 0}), "eligibility_same": bf["eligible"] == D["eligible"], "ranking_same": bf["ranking"] == D["ranking"], "pick_same": bf["pick"] == D["pick"],
                           "rule_input_moves": {f"{k}.{q}": [bf["inputs_unrounded"][k][q], v] for k in same for q, v in M[k].items() if isinstance(v, float) and v != bf["inputs_unrounded"][k][q]},
                           "wide_ring_reading_moves": {f"{k}.{q}": [bf["wide_ring_unrounded"][k][q], v] for k in same for q, v in W[k].items() if v != bf["wide_ring_unrounded"][k][q]}}
    J["rebuild_effect"]["flat_zones_moved"] = [z["name"] for z in J["flat_zones"] if "gate" in z and any(z["gate"][k] != bf["flat_gate_zones"][z["name"]][k] for k in same)]
    J["heights_md5"] = {BASE: md5((LEGACY if LEGACY.is_dir() else TER) / "heights.bin"), "served_folder_at_scoring": md5(TER / "heights.bin"), **{k: md5(VDIR / k / "heights.bin") for k in names}}
    # ---- the zones the rebuild was about, against the grid served before it (counted while that grid is still in the served folder, then carried forward)
    if J["heights_md5"]["served_folder_at_scoring"] == SERVED_BEFORE and "cop_full_c5" in grids:
        ids, isl, water = tekong_coast(g); was = np.round(np.fromfile(TER / "heights.bin", "<u2").reshape(g.h, g.w) * 0.05 - 50.0, 2); a = np.round(grids["cop_full_c5"].astype(np.float64), 2); bx = bbox_mask(g, next(z["bbox"] for z in truth["reclaimed_zones"] if z["name"] == POLDER))
        n_ = lambda m: int(m.sum()); ch = np.abs(a - was) > .001; far_ = ndi.distance_transform_edt(~ch) * g.px_m; dist = sorted((float(far_[g.cell(p["lon"], p["lat"])]), p["name"]) for p in pts); lab, _ = ndi.label(lw["osm_added"], np.ones((3, 3)))
        inside = np.bincount(lab[bx & lw["osm_added"]]); inside[0] = 0; pc = g.cell(*PROBES["tekong_polder"]); xx = np.arange(g.w)[None, :] >= np.nonzero(bx.any(0))[0].max() + 1; yy = bx.any(1)[:, None]; east = (lab == inside.argmax()) & xx & yy
        zb = np.any([bbox_mask(g, z["bbox"]) for z in truth["reclaimed_zones"]], 0)
        J["zone_check"] = {"grid": "cop_full_c5", "against": SERVED_BEFORE, "zones": zone_check(g, a, was, cop, lw, truth, water, {z["zone"]: z["platform_m"] for z in meta["cop_full_c5"]["checks"]["platform_floor"] if z["applied"]}),
                           "polder": {"coast_way_ids": ids, "extract_utc": json.loads((OSM / "_meta.json").read_text())["osm_timestamp"], "box_cells": n_(bx), "outside_mapped_coast": n_(bx & ~isl), "raised": n_(bx & lw["land"] & (a > was)), "official_cells": n_(bx & official),
                                      "osm_added_cells": n_(bx & lw["osm_added"]), "osm_water_not_land": n_(bx & isl & water & ~lw["land"]), "osm_water_at_zero": n_(bx & isl & water & ~lw["land"] & (a == 0)),
                                      "tekong_polder_probe_outside_coast_m": r(float(ndi.distance_transform_edt(~isl)[pc] * g.px_m), 0), "east_of_box_cells": n_(east), "east_of_box_p5_p50_p95": [r(v) for v in np.percentile(a[east], [5, 50, 95])] if east.any() else None},
                           "land_mask": {"land_cells": n_(lw["land"]), "official": n_(official), "osm_added": n_(lw["osm_added"]), "osm_added_under_1_m": n_(lw["osm_added"] & (a < 1)), "osm_added_at_zero": n_(lw["osm_added"] & (a == 0)), "osm_added_at_half_metre": n_(lw["osm_added"] & (a == 0.5)), "all_tekong_osm_added": n_(isl & lw["osm_added"]), "all_tekong_osm_added_under_1_m": n_(isl & lw["osm_added"] & (a < 1))},
                           "cells_changed": n_(ch), "raised": n_(ch & (a > was)), "lowered": n_(ch & (a < was)), "max_change_m": r((a - was).max()), "largest_drop_m": r((a - was).min()), "changed_outside_all_zone_boxes": n_(ch & ~zb), "changed_not_osm_added": n_(ch & ~lw["osm_added"]),
                           "nearest_truth_points_to_a_changed_cell_m": [{"name": n, "distance_m": r(d, 0)} for d, n in dist[:5]]}
    else:
        J["zone_check"] = pv["zone_check"]; print("zone_check carried forward: the served folder no longer holds the grid from before the rebuild")
    # ---- readings of the wording that could matter: the pick must be shown under each
    J["rule_alternative_readings"] = {}; sv0 = G["surveyed_summits"]; allflat = {k: float(np.mean(std[k])) for k in grids}

    def reading(tag, m=primary, sv=sv0, sweep=True, swap=None):
        N = {k: {**M[k], "primary": mae(E[k], m), "surveyed": mae(E[k], sv), **({a: b[k] for a, b in swap.items()} if swap else {})} for k in M}; tr = []; d = pick_rule(N, int(m.sum()), tr.append, sweep)
        J["rule_alternative_readings"][tag] = {"n_primary": int(m.sum()), "eligible": [k for k, v in d["eligible"].items() if v], "pick": d["pick"], "top": d["top"], "sweeps": d["sweeps"], "ranking": d["ranking"], "trace": tr}; print("reading:", tag, "->", d["pick"])
    for n in WIDE_LABEL:
        if n != WIDE_GATE:
            reading("wide ring, " + WIDE_LABEL[n], swap={"wide": {k: W[k][n] for k in W}})
    reading("flat zones as in round 1 (runways and reservoirs, shapes only)", swap={"flat": allflat})
    reading("no canopy sweep: primary MAE alone decides", sweep=False)
    reading("strict primary: OSM-sourced summits Bukit Brown and Mount Sinai left out", G["strict_non_osm_or_high"]); reading("high-confidence points only", G["high_confidence"])
    reading("canopy sweep without Bukit Timah", sv=G["surveyed_summits_no_bukit_timah"]); reading("canopy sweep on all 12 truth summits", sv=summit)
    J["leave_one_out"] = []
    for i in np.flatnonzero(primary):                    # drop one primary point at a time everywhere it is used, and run the whole rule again
        kp = np.arange(len(pts)) != i; d = pick_rule({k: {**M[k], "primary": mae(E[k], primary & kp), "secondary": mae(E[k], T & kp), "surveyed": mae(E[k], sv0 & kp)} for k in M}, np_ - 1, lambda x: None)
        J["leave_one_out"].append({"dropped": pts[i]["name"], "pick": d["pick"]})
    if D["top"]:
        J["top_against_others"] = {k: {n: gain_ci(E[k][m], E[D["top"]][m]) for n, m in (("primary", primary), ("high_confidence", G["high_confidence"]), ("surveyed_summits", sv0), ("all_12_truth_summits", summit), ("osm_summits", peak), ("secondary", T))} for k in names if k != D["top"]}
        for k, q in J["top_against_others"].items():
            q["osm_summits_5x5"] = gain_ci((v5[k] - H)[peak], (v5[D["top"]] - H)[peak])
    J["adoption_test_ignoring_eligibility"] = {k: {"primary_gain": r(M[BASE]["primary"] - M[k]["primary"], 3), "secondary_gain": r(M[BASE]["secondary"] - M[k]["secondary"], 3)} for k in names}
    r1 = ST / f"TERRAIN_VARIANTS_{DAY}_round1.json"; J["round1"] = {}
    if r1.exists():                                      # how far each grid's point values moved since round 1
        q = json.loads(r1.read_text()); was = {p["name"] + str(p["lon"]): p for p in q["points"]}
        for k in q["grids"]:
            if k in grids:
                d = [(abs(p["values"][k] - was[p["name"] + str(p["lon"])]["values"][k]), "primary" in p["groups"]) for p in J["points"]]; o = q["grids"][k]
                J["round1"][k] = {"mae_primary": o["groups"]["primary"]["mae"], "mae_secondary": o["groups"]["secondary"]["mae"], "wide_ring_p90_own": o["building_wide_ring"]["p90"], "residue_p90": o["building_residue"]["p90"],
                                  "max_primary_point_move_m": r(max(x for x, y in d if y)), "max_point_move_m": r(max(x for x, _ in d)), "points_moved": sum(x > .01 for x, _ in d)}
    J["images"] = [] if "--no-images" in sys.argv else images(g, grids, names); J["scoreboard"] = [vboard(k, J, D) for k in grids]; J["seconds"] = round(time.time() - t0, 1)
    old.write_text(json.dumps(J, indent=1, ensure_ascii=False, allow_nan=False)); write_variants_md(J); print("pick", J["pick"], J["seconds"], "s")


def vboard(k, J, D):
    o = J["grids"][k]; q = o["groups"]; p = q["primary"]; base = k == BASE
    d = {"grid": k, "eligible": True if base else D["eligible"][k], "primary_set": J["primary_set"], "n_primary": p["n"], "mae_primary_m": p["mae"], "gain_primary_m": p["gain"], "gain_primary_ci90": f"{p['gain_ci90'][0]} to {p['gain_ci90'][1]}",
         "mae_all_m": q["secondary"]["mae"], "gain_all_m": q["secondary"]["gain"], "within_tol_pct": o["all"]["within_tol_pct"], "mae_surveyed_summits_m": q["surveyed_summits"]["mae"], "mae_osm_summits_m": q["osm_summits"]["mae"],
         "residue_p90_m": o["building_residue"]["p90"], "residue_wide_p90_m": o["building_wide_ring"][WIDE_GATE]["p90"], "flat_stdev_m": o["flatness"]["gate_mean_stdev"], "land_below_0_pct": o["land"]["below_0_pct"], "land_below_1_pct": o["land"]["below_1_pct"],
         "nodata_land_pct": o["land"]["nodata_pct"], "roughness": o["roughness"]}
    if not base:
        d["ineligible_reason"] = D["reasons"][k]
    d["notes"] = "Baseline (the old SRTM grid, served until 2026-12-27)" if base else f"holdout (OSM spots) gain {q['holdout_osm_spots']['gain']}, high-confidence gain {q['high_confidence']['gain']} (n {q['high_confidence']['n']})"
    d["notes"] += f"; wide ring against own open ground {o['building_wide_ring']['own']['p90']}; under 1 m on the official land outline {o['land_official_outline']['below_1_pct']} %"
    return d


def write_variants_md(J):
    G, D, L = J["grids"], J["rule"], []; ks = list(G); kk = ks[1:]; c = lambda v: "-" if v is None else str(v); row = lambda *a: L.append("| " + " | ".join(c(x) for x in a) + " |"); b, pick = G[BASE], J["pick"]
    ci = lambda q: "-" if not q["n"] else f"{q['gain']:+.2f} ({q['gain_ci90'][0]:.2f} to {q['gain_ci90'][1]:.2f})"; U, W = D["inputs_unrounded"], D["wide_ring_unrounded"]

    def head(*a):
        row(*a); L.append("|" + "---|" * len(a))

    def multi(heads, rows, n=2):                         # n records side by side, to keep the file short
        head(*heads * n); rows = rows + [[""] * len(heads)] * (-len(rows) % n)
        for i in range(0, len(rows), n):
            row(*sum(rows[i:i + n], []))
    top = D["top"] or pick; w = G[top]; q = w["groups"]; pr = q["primary"]; dryw = J["below_1_pct_without_mapped_water"]; zones = J["reclaimed_zones_below_1_pct"]; Z = J["zone_check"]; ZP = Z["polder"]; pz = Z["zones"][POLDER]; RE = J["rebuild_effect"]; BF = J["before_rebuild"]; old_t = BF["tekong_polder"]["per_grid"]["cop_full_c5"]; A = J["rule_alternative_readings"]; V = J.get("top_against_others", {}); R1 = J["round1"]
    npr = [p for p in J["points"] if "primary" in p["groups"]]; worse = sorted((p for p in J["points"] if abs(p["errors"][top]) - abs(p["errors"][BASE]) > 3), key=lambda p: abs(p["errors"][BASE]) - abs(p["errors"][top]))
    better = sum(abs(p["errors"][top]) < abs(p["errors"][BASE]) for p in npr); flips = [x for x in J["leave_one_out"] if x["pick"] != pick]; other = [n for n, a in A.items() if a["pick"] != pick]
    split = [p['name'] for p in npr if len({p['values'][k] for k in SWEEPS['cop_full']}) > 1]
    second = next((k for k in D["ranking_before_sweep"] if k != top), None); PK = {n: a["pick"] for n, a in A.items()}; zone = lambda n, k: next((z.get("gate") or z["clipped"])[k] for z in J["flat_zones"] if z["name"].startswith(n))
    L += [f"# Singapore twin terrain, round 2, final pass: rebuilt variants scored and pick rule applied ({DAY}, re-scored {J['scored_local_date']})", "", f"**Pick: `{pick}`.** " + ("It is the top eligible variant and meets the adoption test." if pick != BASE else "No eligible variant meets the adoption test, so the old SRTM grid would be the choice."),
          f"Written by `pipeline/twin/dev/terrain_eval.py --variants`; all numbers and point values are in `state/twin/TERRAIN_VARIANTS_{DAY}.json`. Round 1 is kept in the `_round1` files. Heights in metres. Error = grid minus published height. MAE = average size of the error. Gain = baseline MAE minus variant MAE, so positive is better. The baseline `srtm_bare` is the old SRTM grid (`data/twin/terrain/legacy_srtm_2026-12-26/`), served until 2026-12-27.", "", "## Why", ""]
    if top != BASE:
        L += [f"- On the {pr['n']} primary points the average error falls from {pr['baseline_mae']:.2f} to {pr['mae']:.2f}: gain {pr['gain']:.2f}, 90 % interval {pr['gain_ci90'][0]:.2f} to {pr['gain_ci90'][1]:.2f}. {better} of the {len(npr)} points improve.",
              f"- On all {q['secondary']['n']} points it falls from {q['secondary']['baseline_mae']:.2f} to {q['secondary']['mae']:.2f}: gain {ci(q['secondary'])}. With fewer than {N_BENCH} primary points the rule needs a primary gain above 0 and an all-points gain of at least {GAIN_SECONDARY}.",
              f"- The gain over the old grid is clear on hills, less so on low ground (under 30 m: {ci(q['under_30m'])}).",
              f"- **The canopy height is near-tied:** `{second}` is as good a choice on this evidence. See the 5 m against 10 m table below.",
              f"- Dropping one primary point at a time gives the same pick in {len(npr) - len(flips)} of {len(npr)} runs." + (" The pick changes without " + ", ".join(f"{x['dropped']} (to `{x['pick']}`)" for x in flips) + "." if flips else "") + " There is no surveyed benchmark (the SLA file has no heights), so this rests on published summit and airport heights."]
    L += ["", "## What moved with the rebuild", "",
          f"- **The build changed; the scores {'did not' if not RE['rule_input_moves'] and not RE['points_moved'] else 'moved a little'}.** The land outline is now the official (SLA) one plus the OpenStreetMap coastline, and the two Tuas Port boxes are wider. All {RE['grids_compared']} grids were compared with the pass before (`before_rebuild` in the JSON).",
          (f"- **Point values:** none of the {RE['points_compared']} points moved in any grid (values to 0.01 m), at the point or as a 5x5 maximum." if not RE["points_moved"] else f"- **Point values:** largest move {RE['largest_point_move_m']:.2f} m at the point, {RE['largest_5x5_move_m']:.2f} m as a 5x5 maximum; moved: {', '.join(RE['points_moved'])}.") + f" The truth point nearest to a changed cell is {Z['nearest_truth_points_to_a_changed_cell_m'][0]['name']}, {Z['nearest_truth_points_to_a_changed_cell_m'][0]['distance_m']:.0f} m away.",
          "- **Rule inputs:** " + ("none moved, to the last digit. " if not RE["rule_input_moves"] else "only these moved: " + "; ".join(f"{t} in {len(d)} grid{'s' * (len(d) > 1)}, by at most {max(d):.5f}" for t, d in ((t, [abs(a - b_) for k, (a, b_) in RE["rule_input_moves"].items() if k.endswith("." + q_)]) for q_, t in (("primary", "primary MAE"), ("secondary", "all-points MAE"), ("surveyed", "surveyed-summit MAE"), ("osm_summit", "OSM-summit MAE"), ("within", "share within tolerance"), ("res", "residue p90"), ("wide", "wide ring p90"), ("flat", "flat-zone stdev"), ("nodata", "no-data share"), ("below0", "share below 0 m"))) if d) + (f" (from {', '.join(RE['flat_zones_moved'])})" if RE["flat_zones_moved"] else "") + ". ") + ("Eligibility, ranking and pick are the same." if RE["eligibility_same"] and RE["ranking_same"] and RE["pick_same"] else f"Eligibility same: {RE['eligibility_same']}; ranking same: {RE['ranking_same']}; pick same: {RE['pick_same']} (was `{BF['pick']}`)."),
          f"- **Cells:** {Z['cells_changed']:,} differ from the `cop_full_c5` served since 2026-12-27 01:18 ({Z['raised']:,} up, {Z['lowered']:,} down; largest change {Z['max_change_m']:+.2f} m). {Z['changed_outside_all_zone_boxes']:,} of them lie outside every reclaimed zone and have no published height to check them.",
          f"- **Not yet served:** the served folder held md5 `{J['heights_md5']['served_folder_at_scoring']}` when this was scored; the rebuilt pick is `{J['heights_md5'][top]}`." if J["heights_md5"]["served_folder_at_scoring"] != J["heights_md5"][top] else f"- The served folder holds the rebuilt pick (md5 `{J['heights_md5'][top]}`).",
          "", "## Tekong polder and Tuas Port in the rebuilt `cop_full_c5`", "",
          f"- **The polder gap is closed in the build.** Its box now has {pz['land_cells']:,} land cells ({ZP['official_cells']:,} official plus {ZP['osm_added_cells']:,} from OpenStreetMap). {pz['before']['under_1_m']:,} of them read under 1 m before; now {pz['after']['under_1_m']:,} do and {pz['after']['at_zero']:,} read 0. {pz['after']['at_platform']:,} sit at exactly {pz['platform_m']:g} m; {ZP['raised']:,} were raised.",
          f"- **What still reads 0 there is not land:** {ZP['outside_mapped_coast']:,} of the box's {ZP['box_cells']:,} cells lie outside Tekong's mapped coast (sea or Johor), and {ZP['osm_water_not_land']:,} are mapped water ({ZP['osm_water_at_zero']:,} at 0).",
          f"- **The polder runs on past the east edge of its box** (104.03): {ZP['east_of_box_cells']:,} added cells joined to it there got the neighbour fill instead of the floor, median {ZP['east_of_box_p5_p50_p95'][1]:.2f} m (5th to 95th percentile {ZP['east_of_box_p5_p50_p95'][0]:.2f} to {ZP['east_of_box_p5_p50_p95'][2]:.2f}).",
          f"- The levels are assumed floors ({', '.join(f'{z}: {v}' for z, v in (('polder', '1 m'), ('Tuas Port', '5 m'), ('Pasir Panjang', '4 m')))}), not measurements. Outline: OpenStreetMap, ODbL, extract of {ZP['extract_utc'][:10]}.", ""]
    head("Zone (box as built)", "Floor m", "Land cells", "Of which from OSM", "Median before", "Median now", "Under 1 m before", "Under 1 m now", "Below floor before", "Below floor now", "Of which measured (source 1 m or more)")
    for n, z in Z["zones"].items():
        row(n, f"{z['platform_m']:g}", f"{z['land_cells']:,}", f"{z['from_osm']:,}", z["before"]["median"], z["after"]["median"], *[f"{z[s_][k]:,}" for k in ("under_1_m", "below_platform") for s_ in ("before", "after")], f"{z['after']['below_platform_source_1_m_or_more']:,}")
    L += ["", "Both columns use the same boxes and the rebuilt land outline. The floor raises only land the source shows under 1 m, so measured land below it stays.", "", "## The variants", "",
          "Every variant fills pits and sea-on-land. All except `cop_raw` also get the platform floor and level water. The flat-zone check uses dry zones only, because reservoirs are level by construction.", ""]
    L += ["- `srtm_bare`: the old grid, SRTM-type tiles; full building pass, 15 m forest canopy taken off. `cop_raw`: Copernicus surface, buildings and trees left in.",
          "- `cop_fp1`: Copernicus, footprints plus 1 cell interpolated. `_c5`, `_c10`, `_c15`: that many metres of canopy also taken off forest.",
          "- `cop_full_nf`: Copernicus, full height-based building pass, no forest step. `cop_full_c5`, `_c10`, `_c15`: the same with the canopy step.", "- `ged_fp1`: GEDTM30, footprints plus 1 cell, no forest step."]
    L += ["", "## Scoreboard", ""]
    head("Grid", "Eligible", "Primary MAE", "Primary gain (90 %)", "All-points MAE", "All-points gain (90 %)", "Within tolerance %", "Residue p90", "Wide ring p90", "Flat-zone stdev", "Land < 0 m %", "Land < 1 m %", "No data %", "Roughness")
    for k in ks:
        o, u = G[k], G[k]["groups"]; row(k, "baseline" if k == BASE else "yes" if D["eligible"][k] else "no", u["primary"]["mae"], ci(u["primary"]), u["secondary"]["mae"], ci(u["secondary"]), o["all"]["within_tol_pct"], o["building_residue"]["p90"], o["building_wide_ring"][WIDE_GATE]["p90"], o["flatness"]["gate_mean_stdev"], o["land"]["below_0_pct"], o["land"]["below_1_pct"], o["land"]["nodata_pct"], o["roughness"])
    L += ["", f"Limits: residue p90 {U[BASE]['res'] + RES_SLACK:.3f}, wide ring p90 {U[BASE]['wide'] + RES_SLACK:.3f}, flat-zone stdev {U[BASE]['flat']:.3f}. The rule uses unrounded numbers. The sea is clamped to exactly 0 in every grid, so \"below 0 m\" cannot fail.", "", "## Rule trace", "", "- " + D["trace"][0], "- 2 Eligible: " + ", ".join(k for k, v in D["eligible"].items() if v) + "."] + ["- " + t for t in D["trace"][1:] if not t.endswith(": eligible.")]
    L += ["", "## Wide-ring check, all readings (p90, metres)", "", "Ground at tall buildings against open ground within about 290 m. Round 1 used each grid's own open ground, which the clean-up also edits; the gate now uses raw Copernicus for every grid. That was fixed after the round 1 scores were known, but both readings give the same pick.", ""]; head("Grid", *WIDE_LABEL.values(), "Open cells moved > 0.5 m from raw Copernicus")
    for k in ks:
        row(k, *[f"{W[k][n]:.2f}" + ("" if k == BASE else " pass" if W[k][n] <= W[BASE][n] + RES_SLACK else " fail") for n in WIDE_LABEL], "different source" if k in (BASE, "ged_fp1") else f"{G[k]['open_ground_vs_raw_cop']['moved_over_half_metre']:,}")
    og = b["open_ground_vs_raw_cop"]; ge = G["ged_fp1"]["open_ground_vs_raw_cop"]
    L += ["", f"Each column's limit is its own baseline value plus {RES_SLACK}. There are {og['cells']:,} open cells. With one reference, a grid that sits lower everywhere scores lower: `ged_fp1` open ground is {-ge['median']:.1f} m below raw Copernicus (median), which flatters it here. The common check is also looser, because the baseline itself scores worse on it.", "",
          "## The pick under other readings", ""]; head("Reading", "Primary points", "Eligible", "Pick")
    for n, a in A.items():
        row(n, a["n_primary"], len(a["eligible"]), a["pick"])
    L += ["", f"{len(A) - len(other)} of {len(A)} readings give `{pick}`" + (f"; the others are: {'; '.join(f'{n} (`{PK[n]}`)' for n in other)}." if other else "."), "", "## Canopy: 5 m against 10 m is near-tied", ""]
    vs = V[second]; head("Points", "n", top, second, f"{top} better by (90 %)")
    for n, t in (("primary", "Primary"), ("high_confidence", "High confidence"), ("surveyed_summits", "Surveyed summits (the sweep decides here)"), ("all_12_truth_summits", "All 12 truth summits"), ("secondary", "All points"), ("osm_summits", "OSM summits (holdout)"), ("osm_summits_5x5", "OSM summits read as 5x5 maximum")):
        row(t, vs[n]["n"], vs[n]["mae"], vs[n]["baseline_mae"], ci(vs[n]))
    L += ["", f"The rule gives `{top}` through the sweep on {vs['surveyed_summits']['n']} surveyed summits, where the interval includes 0. By average error `{second}` is slightly better on the primary, high-confidence and all-12-summit rows, `{top}` on the OSM rows, whose heights are lower quality; only the all-points and OSM-summit intervals exclude 0. Treat the choice as a rule decision between near-equals, not as a measured canopy height. The whole sweep:", ""]
    gs = b["groups"]; head("Grid", f"Surveyed summits MAE (n {gs['surveyed_summits']['n']})", f"Without Bukit Timah (n {gs['surveyed_summits_no_bukit_timah']['n']})", f"Holdout: OSM summits MAE (n {gs['osm_summits']['n']})", "Holdout read as 5x5 max")
    for k in SWEEPS["cop_full"]:
        u = G[k]["groups"]; row(k, u["surveyed_summits"]["mae"], u["surveyed_summits_no_bukit_timah"]["mae"], u["osm_summits"]["mae"], G[k]["osm_summits_5x5_mae"])
    L += ["", f"The sweep runs in the `cop_full` family because it leads; the `cop_fp1` numbers are in the JSON. The four grids differ on only {len(split)} of the {len(npr)} primary points: {', '.join(split)}.", "", "## Gain by group (information, not gates)", "", "Each cell: MAE, then gain with its 90 % bootstrap interval (2,000 resamples).", ""]
    show = [("primary", "Primary"), ("holdout_osm_spots", "Holdout: OSM spots"), ("high_confidence", "High confidence"), ("runway_ends", "Runway ends"), ("surveyed_summits", "Surveyed summits"), ("osm_summits", "OSM summits"), ("under_30m", "Under 30 m"), ("non_osm_under_30m", "Under 30 m, primary (all 13 aerodrome points)"), ("from_30m", "30 m and over")]
    head("Group", "n", BASE, *kk)
    for n, t in show:
        row(t, b["groups"][n]["n"], b["groups"][n]["mae"], *[f"{G[k]['groups'][n]['mae']:.2f}; {ci(G[k]['groups'][n])}" for k in kk])
    L += ["", f"## Primary points: error of the baseline and of `{top}`", ""]
    multi(["Point", "Published", BASE, top], [[p["name"], p["height_m"], f"{p['errors'][BASE]:+.2f}", f"{p['errors'][top]:+.2f}"] for p in npr], 4)
    L += ["", f"**Worse than the old grid by more than 3 m:** {len(worse)} of {len(J['points'])} points, {sum('primary' in p['groups'] for p in worse)} of them primary. " + ", ".join(f"{p['name']} ({p['errors'][BASE]:+.1f} to {p['errors'][top]:+.1f}{'' if 'primary' in p['groups'] else ', OSM'})" for p in worse) + ".", "", "## Probe points", ""]
    tri = (BASE, top, "ged_fp1"); multi(["Place", *tri, "On levelled water"], [[n, *[G[k]["probes"][n] for k in tri], "yes" if J["probe_in_levelled_water"][n] else "no"] for n in PROBES], 3)
    L += ["", "Bilinear values; the other grids are in the JSON. **`marina_reservoir_centre` and `jurong_lake` do not fall on levelled water**, so they do not show the reservoir level; the table below does. " + f"`tekong_polder` reads 0 because that point is in the sea, {ZP['tekong_polder_probe_outside_coast_m']:.0f} m outside the mapped coast. `tekong_polder_inside` ({PROBES['tekong_polder_inside'][0]}, {PROBES['tekong_polder_inside'][1]}) is on the polder: {BF['tekong_polder']['point_inside']['values']['cop_full_c5']:.2f} m before the rebuild, {w['probes']['tekong_polder_inside']:.2f} m now.", "",
          "## Reservoirs (information, not a gate)", ""]; multi(["Reservoir", *tri], [[z["name"], *[f"{z['clipped'][k]['median']} ({z['clipped'][k]['stdev']})" for k in tri]] for z in J["flat_zones"] if z["kind"] == "reservoir"], 4)
    L += ["", f"Each cell: median (stdev). In the variants the median is the level the reservoir was given. Levels are the builder's estimate; no published level was available. All {len(J['water_levels'][top])} levelled bodies are in the JSON.", "", "## Dry flat zones (the gate): stdev", ""]
    dz = [z for z in J["flat_zones"] if "gate" in z]; head("Grid", *[z["name"].split(" (R")[0] for z in dz], "Mean")
    for k in (BASE, "cop_full_nf", top, second, "ged_fp1"):
        row(k, *[z["gate"][k]["stdev"] for z in dz], G[k]["flatness"]["gate_mean_stdev"])
    L += ["", f"Runways are 30 m either side of the centre line; Downtown Core is its box. The East Coast Park shape in the truth set was not in the downloaded map data, so {next(z['gate_px'] for z in dz if z['kind'] == 'park'):,} cells of the NParks polygons (areas A, A3, F, G and H only) stand in.", "", "## Land under 1 m, %", ""]
    multi(["Zone", *tri], [[n, *[z[k] for k in tri]] for n, z in zones.items()] + [["All land (subzones outline)", *[G[k]["land"]["below_1_pct"] for k in tri]], ["All land (outline the build uses, SLA + OSM)", *[G[k]["land_build_mask_below_1_pct"] for k in tri]], ["All land without mapped water", *[dryw["All land"][k] for k in tri]], ["All land (official SLA outline)", *[G[k]["land_official_outline"]["below_1_pct"] for k in tri]]], 4)
    ec, bt_ = zone("East Coast", top)["stdev"], next(p for p in npr if p["name"] == "Bukit Timah Hill")["errors"]
    L += ["", "## Caveats", "",
          f"- **The pick leaves forested hills high.** Bukit Timah's top reads {bt_[top]:+.1f} m, against {bt_[BASE]:+.1f} m in the old grid. That summit was used to tune the old grid, so it flatters the baseline.",
          f"- **East Coast Park is rougher in the pick** (stdev {zone('East Coast', BASE)['stdev']} to {ec}). The gate uses the mean over all dry zones, which falls.",
          f"- **The zone table above uses the planning (subzones) outline,** which includes planned land that is still sea. That is why the polder shows {zones[POLDER][top]} % under 1 m there ({BF['zones_below_1_pct'][POLDER]['cop_full_c5']} % before), but only {pz['after']['under_1_m']:,} of {pz['land_cells']:,} cells on the outline the build uses.",
          f"- **OpenStreetMap land has not been checked on the ground.** {Z['land_mask']['osm_added']:,} cells come from it alone; outside the platform zones their height is a fill from nearby land. {Z['land_mask']['osm_added_under_1_m']:,} of them still read under 1 m ({Z['land_mask']['osm_added_at_half_metre']:,} at the 0.5 m minimum, {Z['land_mask']['osm_added_at_zero']:,} at 0), {Z['land_mask']['all_tekong_osm_added_under_1_m']:,} of those on Tekong.",
          f"- **Marina South and Marina East show more ground under 1 m than the old grid** ({zones['Marina South and Gardens by the Bay'][top]} against {zones['Marina South and Gardens by the Bay'][BASE]} %, {zones['Marina East'][top]} against {zones['Marina East'][BASE]} %). Marina Reservoir is now level at 0 m; without mapped water Marina South falls to {dryw['Marina South and Gardens by the Bay'][top]} % from {dryw['Marina South and Gardens by the Bay'][BASE]} %.",
          "- **Primary set:** all variants were scored on the same few points, which flatters the best one somewhat. The set is the 25 truth points that are not OSM spots, as in round 1. Bukit Brown and Mount Sinai also take their heights from OSM; a reading above leaves them out.",
          "- **Datums differ by a few decimetres** (SRTM nominally EGM96, Copernicus and GEDTM30 EGM2008, published heights Singapore datum). Nothing was converted.",
          "- The building checks measure the same footprints the clean-up removes, so low residue is partly by construction. Most building heights are estimates. Air-base points are the landing area's high point, not the ground at that spot, so grids tend to read low there.",
          "- Licences were taken as cleared, not re-read. The Copernicus notice in the variant's `terrain.json` must be shown while it is served.",
          "", "This pass changed no grid and served nothing. " + (f"Images: `data/twin/captures/terrain_eval/`, {len(J['images'])} files." if J["images"] else "No new images were drawn; those in `data/twin/captures/terrain_eval/` show the round 1 grids.")]
    L = [x for i, x in enumerate(L) if x or (not L[i - 1].startswith("## ") and not (i + 1 < len(L) and L[i + 1].startswith("## ")))]; assert len(L) <= 190, len(L); assert "/" + "Users/" not in "\n".join(L)
    (ST / f"TERRAIN_VARIANTS_{DAY}.md").write_text("\n".join(L) + "\n"); print("md lines", len(L))


if __name__ == "__main__":
    if "--variants" in sys.argv:
        av = sys.argv[sys.argv.index("--variants") + 1:]; bp = av[av.index("--benchmarks") + 1] if "--benchmarks" in av else None
        variants_main([x for x in av if not x.startswith("--") and x != bp] or VARIANTS, bp)
    else:
        main()
