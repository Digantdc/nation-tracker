#!/usr/bin/env python3
"""build_terrain.py — ground heights for the Singapore twin: an SRTM-type SURFACE mosaic from AWS Terrain Tiles (Mapzen
Terrarium PNGs) and, derived from it, the BARE-EARTH ESTIMATE the page renders (TERRAIN CONTRACT, 2026-12-25).

Source : https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png   (AWS Open Data, keyless, no CORS)
         height_m = R*256 + G + B/256 - 32768 ; z=13 ≈ 19 m per pixel at the equator ; SRTM/GMTED-derived in this region.
         Terms (docs/twin/SOURCES_TWIN.md row 8b, https://github.com/tilezen/joerd/blob/master/docs/attribution.md):
         attribution required — "United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy of
         the U.S. Geological Survey." (+ "Mapzen" for the hosted service). Written into terrain.json → the page's strip.
Output : data/twin/terrain/heights.bin          uint16 little-endian, row-major, north row first; h_m = v*scale + offset
                                                 = the BARE-EARTH ESTIMATE (default) or the raw surface (--no-bare)
         data/twin/terrain/heights_surface.bin  the surface mosaic the estimate was derived from (same format, size, scale)
         data/twin/terrain/terrain.json         {bbox:[w,s,e,n], w, h, scale, offset, bin, model, surface_bin, bare:{…}, checks, …}
         The grid is EQUIRECTANGULAR (rows evenly spaced in latitude): the Web-Mercator tile rows are re-sampled, so a
         consumer maps lon/lat → pixel linearly (CONTRACT §3.10 + Additions). Heights below 0.5 m are clamped to 0 (sea).
Raw tiles are cached in data/twin/raw/terrain/z{z}/ (≈7 MB) so re-runs are offline.

Why a bare-earth pass: the tiles are a SURFACE model. Over the CBD they read the towers (Raffles Place street ≈ 94 m where
the kerb is ≈ 5 m), over forest the canopy (Bukit Timah summit 179 m, surveyed 163.6 m) — everything the twin stands on the
ground (cars, trains, trees, pins, tunnels) sat under a mesa. The estimate works from the EXISTING grid (no re-download):
  1. masks at grid resolution — BUILDINGS from bld/<tx>_<ty>.json footprints (every ring, JB/Batam `x:1` included), dilated
     by ceil(h / 20 m) cells (1 … 12, i.e. 19 … 230 m: SRTM smears a tower outward by about its height) plus DENSE CLUSTERS
     (footprints covering ≥ 45 % of a 7×7-cell window — the streets between towers read high too); FOREST from
     nature/woods.json (kind wood | forest, wetland = mangrove | swamp; inner rings cut out) and nature/parks.json type
     nature_reserve. Forest wins where both apply (a summit hut must not pull the summit down). Cells already at sea level
     and flat water inside forest polygons (5×5-cell range ≤ 2.5 m) stay unmasked. Sea = zero cells connected to the grid
     border (300 m blocks); other zero cells are inland SRTM lows the clamp zeroed — kept as they are, but they anchor nothing.
  2. fill — every masked cell is interpolated inward from unmasked cells (iterative 8-neighbour mean, nearest ring first,
     then 60 relaxation sweeps so the fill is a smooth membrane hung from the open ground, not a patchwork of flat facets);
     where a masked region is wider than that (> 400 m from any unmasked cell, fully at 800 m) or sits beside skyscrapers
     (tallest footprint within 12 cells 100 → 160 m: the "open" cells next to a 200 m tower read 10-15 m high themselves)
     the fill blends into the 10th percentile of the unmasked cells within 400 m, which reaches the water and open ground
     around the CBD. FOREST cells instead take max(interpolation, surface − canopy offset): the offset is 15 m, calibrated at
     the Bukit Timah summit (178.9 → 163.9 m, surveyed 163.6 m) and halved on the outermost forest cell — hills keep their
     summits, small woods settle to their surroundings.
  3. guards — a filled cell never rises above the surface, never falls below 0.5 m, never drops more than max(15 m, 0.6 × the
     tallest building within 12 cells) — under 60 m wherever the tallest building is below 100 m; the CBD street has to come
     down 90 m — and a building cell keeps at least the lowest unmasked cell within 100 m (not beside skyscrapers, where that
     ground is smeared too); 3×3 smoothing on filled cells only; unmasked cells are untouched.
  4. validation — nothing is written when Raffles Place > 20 m, Bukit Timah summit < 150 m, Marina Bay > 8 m or any value
     is NaN. terrain.json records masks, filled share, the six sample points before/after and a checks block.
Honesty: an ESTIMATE ("model": "bare-earth estimate"), not a surveyed DTM. A residual lift of 5–15 m stays where no open
ground lies within 100 m (tight HDB precincts); a wide masked region on a slope settles to the low ground around it.

Usage: python3 pipeline/twin/build_terrain.py [--bbox 103.55,1.10,104.12,1.50] [--zoom 13] [--out data/twin/terrain] [--force]
                                              [--from-existing] [--no-bare] [--probe] [--bld data/twin/bld] [--nature data/twin/nature]
  (default)        download / mosaic the tiles (cached; skipped when heights.bin exists unless --force), then the bare pass
  --from-existing  skip the download: read heights_surface.bin (or heights.bin when no surface file exists) and run the bare pass
  --no-bare        old behaviour: heights.bin = the raw surface, terrain.json "model": "surface"
  --probe          print mask / distance / fill diagnostics at the six sample points
"""
from __future__ import annotations
import argparse, io, json, math, os, sys, time, urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
UA = "sg-nation-tracker-twin/1.0 (terrain build; contact via repository)"
SCALE, OFFSET = 0.05, -50.0           # uint16 → metres: h = v*0.05 - 50  (range -50 … +3226 m)
SEA_CLAMP = 0.5                       # metres: anything lower is sea → 0
ATTRIBUTION = "Terrain: Mapzen / AWS Terrain Tiles — United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy of the U.S. Geological Survey."

# ---- bare-earth estimate (TERRAIN CONTRACT 2026-12-25) ----
MODEL_BARE, MODEL_SURFACE = "bare-earth estimate", "surface"
SURFACE_BIN = "heights_surface.bin"
CANOPY_M = 15.0                       # SRTM canopy lift over tall forest: Bukit Timah summit reads 178.9 m, surveyed 163.6 m
FOREST_KINDS = {"wood", "forest"}     # nature/woods.json kinds with a tall canopy; low vegetation (scrub, grass …) reads near the ground
FOREST_WETLAND = {"mangrove", "swamp"}
TALL_M_PER_CELL, TALL_MAX_CELLS = 20.0, 12   # footprint dilation = ceil(h / 20 m) cells, 1 … 12 (a 245 m tower smears ≈ 230 m)
DENSE_RADIUS, DENSE_COVER = 3, 0.45   # 7×7 cells (133 m): footprints covering ≥ 45 % mask the whole window
FLAT_RADIUS, FLAT_RANGE_M = 2, 2.5    # 5×5 cells: water inside forest polygons is flat in SRTM → stays unmasked
FILL_RADIUS_M, BLEND_FROM_M, BLEND_TO_M = 400.0, 400.0, 800.0   # a cell > 400 m from open ground blends into the 400 m floor, fully at 800 m
P_LOW, P_BLOCK, P_BINS, P_BIN_M = 0.10, 5, 100, 2.0   # windowed percentile: 5-cell blocks (95 m), 2 m bins (0 … 200 m), ±4 blocks ≈ 400 m
TALL_FLOOR_FROM_M, TALL_FLOOR_TO_M = 100.0, 160.0   # near skyscrapers (tallest within 12 cells) the fill goes straight to the 400 m floor:
                                                      # the "open" cells beside a 200 m tower read 10-15 m high themselves (Marina Bay)
MIN_FILL_M, MAX_DROP_M, DROP_FLOOR_M, DROP_TALL_FACTOR = 0.5, 60.0, 15.0, 0.6   # drop ≤ max(15 m, 0.6 × tallest building within 12 cells), and
                                                      # ≤ 60 m unless that tallest building needs more (the CBD street has to come down 90 m)
RELAX_ITERS = 60                      # Jacobi sweeps that turn the onion fill's facets into a smooth membrane (≈ 140 m smoothing)
GUARD_RADIUS = 5                      # ±5 cells ≈ 100 m: a building cell keeps ≥ the lowest unmasked cell within it
SEA_BLOCK = 16                        # sea = zero cells connected (at 16-cell ≈ 300 m blocks, ≥ 50 % zero) to the grid border; other zero cells are
                                      # inland SRTM lows the sea clamp zeroed — they stay as they are but anchor nothing
ONION_MAX_ITER = 160                  # ≈ 3 km: the deepest interior of the widest masked region
SAMPLES = {"raffles_place": (103.8514, 1.2840), "dhoby_ghaut": (103.8457, 1.2994), "bukit_timah_summit": (103.7764, 1.3545),
           "ang_mo_kio_ave3": (103.8458, 1.3686), "marina_bay": (103.8546, 1.2766), "changi_airport": (103.9915, 1.3644)}
LIMITS = {"raffles_place": ("<=", 20.0), "bukit_timah_summit": (">=", 150.0), "marina_bay": ("<=", 8.0)}
SURFACE_NOTE = ("SRTM-derived SURFACE model: dense forest canopy and tall-building clusters read 10-90 m above the ground (Bukit Timah summit "
                "surveyed 163.6 m reads ~179 m; Raffles Place street ~94 m); reclaimed land near sea level is clamped to 0. Not a bare-earth DEM.")
BARE_NOTE = ("BARE-EARTH ESTIMATE derived from the SRTM-type surface mosaic (kept as heights_surface.bin): building footprints (dilated by "
             "height) and forest polygons were masked and filled from the open ground around them; forest keeps its relief minus a 15 m "
             "canopy offset calibrated at the Bukit Timah summit. An estimate, not a surveyed DTM: tight HDB precincts may keep a 5-15 m "
             "lift, wide masked areas on slopes settle to the low ground around them, sea stays 0. Method and checks under 'bare'.")


def lonlat_to_tile(lon, lat, z):
    n = 2 ** z
    x = (lon + 180.0) / 360.0 * n
    lr = math.radians(lat)
    y = (1.0 - math.log(math.tan(lr) + 1.0 / math.cos(lr)) / math.pi) / 2.0 * n
    return x, y


def tile_to_lat(y, z):
    n = 2 ** z
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))


def _ssl_context():
    """python.org builds on macOS ship without root certificates: use certifi when installed, else curl does the fetch."""
    try:
        import certifi, ssl
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None


_CTX = _ssl_context()


def _get(url: str) -> bytes:
    if _CTX is not None:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60, context=_CTX) as r:
            return r.read()
    import subprocess
    r = subprocess.run(["curl", "-sS", "-L", "--fail", "--max-time", "60", "-A", UA, url], capture_output=True, check=True)
    return r.stdout


def fetch(z, x, y, cache: Path, retries=4) -> Image.Image:
    p = cache / f"{x}_{y}.png"
    if p.exists() and p.stat().st_size > 0:
        return Image.open(p)
    url = URL.format(z=z, x=x, y=y)
    last = None
    for i in range(retries):
        try:
            data = _get(url)
            tmp = p.with_suffix(".png.tmp")
            tmp.write_bytes(data); os.replace(tmp, p)
            return Image.open(io.BytesIO(data))
        except Exception as e:  # pragma: no cover
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"terrain tile {z}/{x}/{y} failed: {last}")


# ---------------------------------------------------------------- grid geometry ----------------------------------------------------------------
class Grid:
    """Equirectangular grid: column j spans lon W + j·dlon … W + (j+1)·dlon, row i spans lat N − i·dlat … N − (i+1)·dlat."""

    def __init__(self, bbox, w, h):
        self.W, self.S, self.E, self.N = (float(v) for v in bbox); self.w, self.h = int(w), int(h)
        self.px_m = 40075016.686 * (self.E - self.W) / 360.0 / self.w          # metres per column (equator; 1° N is within 0.1 %)

    def xy(self, lon, lat):
        """Continuous pixel coordinates (pixel j covers [j, j+1)) — what PIL's rasteriser expects."""
        return (lon - self.W) / (self.E - self.W) * self.w, (self.N - lat) / (self.N - self.S) * self.h

    def sample(self, arr, lon, lat):
        """Bilinear sample at pixel centres (CONTRACT E1b: px = (lon-w)/(e-w)*W - 0.5), edge-clamped."""
        px, py = self.xy(lon, lat); px -= 0.5; py -= 0.5
        x0, y0 = int(math.floor(px)), int(math.floor(py)); fx, fy = px - x0, py - y0

        def at(y, x):
            return float(arr[min(max(y, 0), self.h - 1), min(max(x, 0), self.w - 1)])
        return (at(y0, x0) * (1 - fx) + at(y0, x0 + 1) * fx) * (1 - fy) + (at(y0 + 1, x0) * (1 - fx) + at(y0 + 1, x0 + 1) * fx) * fy

    def cell(self, lon, lat):
        px, py = self.xy(lon, lat)
        return min(max(int(py), 0), self.h - 1), min(max(int(px), 0), self.w - 1)


# ---------------------------------------------------------------- raster helpers (numpy only) ----------------------------------------------------
def dilate(m: np.ndarray, r: int) -> np.ndarray:
    """Binary dilation, Chebyshev radius r (r passes of a 3×3 OR)."""
    out = m
    for _ in range(r):
        p = np.pad(out, 1); h, w = out.shape; acc = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    acc |= p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        out = acc
    return out


def erode(m: np.ndarray, r: int) -> np.ndarray:
    """Binary erosion, Chebyshev radius r (the grid border counts as inside)."""
    out = m
    for _ in range(r):
        p = np.pad(out, 1, constant_values=True); h, w = out.shape; acc = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    acc &= p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
        out = acc
    return out


def _separable(arr, r, fn, fill):
    out = arr
    for axis in (0, 1):
        for _ in range(r):
            pad = [(1, 1) if a == axis else (0, 0) for a in (0, 1)]
            p = np.pad(out, pad, constant_values=fill)
            out = fn(fn(p[:-2], p[1:-1]), p[2:]) if axis == 0 else fn(fn(p[:, :-2], p[:, 1:-1]), p[:, 2:])
    return out


def window_min(arr, r):
    return _separable(arr, r, np.minimum, np.inf)


def window_max(arr, r):
    return _separable(arr, r, np.maximum, -np.inf)


def box_sum(arr, r):
    """Sum over the (2r+1)² window around every cell (zero outside the grid), via an integral image."""
    a = np.pad(arr.astype(np.float64), r)
    S = np.zeros((a.shape[0] + 1, a.shape[1] + 1)); S[1:, 1:] = a.cumsum(0).cumsum(1)
    k = 2 * r + 1
    return S[k:, k:] - S[:-k, k:] - S[k:, :-k] + S[:-k, :-k]


def box_mean(arr, r):
    cnt = box_sum(np.ones(arr.shape, np.float32), r)
    return (box_sum(arr, r) / cnt).astype(np.float32)


def onion_fill(vals, known, max_iter):
    """Inward interpolation: pass k gives every unfilled cell with a filled 8-neighbour the mean of those neighbours, so the
    boundary values walk inward ring by ring (distance-weighted by construction). Returns (filled grid, pass index per cell:
    0 = known, k = filled in pass k, -1 = never reached). Each pass works on the bounding box of what is still unfilled."""
    H, W = vals.shape
    v = np.where(known, vals, 0.0).astype(np.float32); k = known.copy()
    dist = np.where(known, 0, -1).astype(np.int16)
    for it in range(1, max_iter + 1):
        un = ~k
        rows = np.flatnonzero(un.any(1))
        if rows.size == 0:
            break
        cols = np.flatnonzero(un.any(0))
        r0, r1 = max(int(rows[0]) - 1, 0), min(int(rows[-1]) + 2, H); c0, c1 = max(int(cols[0]) - 1, 0), min(int(cols[-1]) + 2, W)
        vs, ks = v[r0:r1, c0:c1], k[r0:r1, c0:c1]
        hs, ws = vs.shape
        vp = np.pad(vs, 1); kp = np.pad(ks, 1).astype(np.float32)
        s = np.zeros((hs, ws), np.float32); c = np.zeros((hs, ws), np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    s += vp[1 + dy:1 + dy + hs, 1 + dx:1 + dx + ws]; c += kp[1 + dy:1 + dy + hs, 1 + dx:1 + dx + ws]
        new = (~ks) & (c > 0)
        if not new.any():
            break
        vs[new] = (s / np.maximum(c, 1.0))[new]; ks[new] = True
        dist[r0:r1, c0:c1][new] = it
    return v, dist


def sea_split(surface, block):
    """Zero cells → (sea, inland_zero). Sea = zero cells in or beside a block (block×block cells, ≥ 50 % zero) that connects to the
    grid border through such blocks (a flood fill on the block grid); the rest are inland lows the sea clamp zeroed."""
    zero = surface <= 0.0
    H, W = zero.shape; Hb, Wb = -(-H // block), -(-W // block)
    z = np.zeros((Hb * block, Wb * block), np.float32); z[:H, :W] = zero
    cand = z.reshape(Hb, block, Wb, block).mean(axis=(1, 3)) >= 0.5
    sea_b = np.zeros_like(cand); sea_b[[0, -1], :] = cand[[0, -1], :]; sea_b[:, [0, -1]] = cand[:, [0, -1]]
    for _ in range(Hb + Wb):
        nxt = dilate(sea_b, 1) & cand
        if np.array_equal(nxt, sea_b):
            break
        sea_b = nxt
    near_sea = np.repeat(np.repeat(dilate(sea_b, 1), block, 0), block, 1)[:H, :W]
    return zero & near_sea, zero & ~near_sea


def relax(vals, fixed, iters):
    """Jacobi relaxation: every non-fixed cell becomes the mean of its 3×3 neighbourhood, `iters` times, fixed cells never move.
    Started from the onion fill this turns its flat facets and seams into a smooth membrane hung from the open ground."""
    v = vals.astype(np.float32).copy(); free = ~fixed
    rows = np.flatnonzero(free.any(1)); cols = np.flatnonzero(free.any(0))
    if rows.size == 0:
        return v
    r0, r1 = max(int(rows[0]) - 1, 0), min(int(rows[-1]) + 2, v.shape[0]); c0, c1 = max(int(cols[0]) - 1, 0), min(int(cols[-1]) + 2, v.shape[1])
    sub, fs = v[r0:r1, c0:c1], free[r0:r1, c0:c1]
    for _ in range(iters):
        p = np.pad(sub, 1, mode="edge")
        m = p[:-2, :-2] + p[:-2, 1:-1] + p[:-2, 2:] + p[1:-1, :-2] + p[1:-1, 1:-1] + p[1:-1, 2:] + p[2:, :-2] + p[2:, 1:-1] + p[2:, 2:]
        sub[fs] = m[fs] * np.float32(1.0 / 9.0)
    return v


def _axis_interp(a, n, block, axis):
    nb = a.shape[axis]
    f = np.clip((np.arange(n) + 0.5) / block - 0.5, 0, nb - 1)
    i0 = np.floor(f).astype(int); i1 = np.minimum(i0 + 1, nb - 1); t = (f - i0).astype(np.float32)
    a0, a1 = np.take(a, i0, axis=axis), np.take(a, i1, axis=axis)
    shape = [1, 1]; shape[axis] = n; t = t.reshape(shape)
    n0, n1 = np.isnan(a0), np.isnan(a1)
    w0 = np.where(n0, 0.0, np.where(n1, 1.0, 1.0 - t)); w1 = np.where(n1, 0.0, np.where(n0, 1.0, t))
    s = w0 + w1
    out = (np.nan_to_num(a0) * w0 + np.nan_to_num(a1) * w1) / np.where(s > 0, s, 1.0)
    out[s == 0] = np.nan
    return out.astype(np.float32)


def window_percentile(vals, pool, q, block, rad, nbins, bin_m):
    """q-th percentile of `vals` over the pool cells within ±rad blocks of each block (block = `block` cells), bilinearly
    upsampled to the cell grid; NaN where the window holds no pool cell. Exact to one bin (bin_m) via per-block histograms
    and an integral image — no scipy."""
    H, W = vals.shape
    Hb, Wb = -(-H // block), -(-W // block)
    v = np.zeros((Hb * block, Wb * block), np.float32); v[:H, :W] = vals
    m = np.zeros(v.shape, bool); m[:H, :W] = pool
    b = np.clip((v / bin_m).astype(np.int32), 0, nbins - 1)
    bi = np.repeat(np.arange(Hb, dtype=np.int32), block)[:, None]; bj = np.repeat(np.arange(Wb, dtype=np.int32), block)[None, :]
    blk = bi * np.int32(Wb) + bj
    idx = blk[m].astype(np.int64) * nbins + b[m]
    hist = np.bincount(idx, minlength=Hb * Wb * nbins).reshape(Hb, Wb, nbins).astype(np.int32)
    del idx, b, v, m
    hp = np.pad(hist, ((rad, rad), (rad, rad), (0, 0)))
    S = np.zeros((hp.shape[0] + 1, hp.shape[1] + 1, nbins), np.int32); S[1:, 1:] = hp.cumsum(0).cumsum(1)
    del hp, hist
    k = 2 * rad + 1
    win = S[k:, k:] - S[:-k, k:] - S[k:, :-k] + S[:-k, :-k]
    del S
    tot = win.sum(-1)
    target = np.maximum(1, np.ceil(q * tot)).astype(np.int32)
    kk = (win.cumsum(-1) < target[..., None]).sum(-1)
    del win
    pq = (kk.astype(np.float32) + 0.5) * bin_m
    pq[tot == 0] = np.nan
    return _axis_interp(_axis_interp(pq, H, block, 0), W, block, 1)


# ---------------------------------------------------------------- masks ----------------------------------------------------------------
def rasterise_buildings(grid: Grid, bld_dir: Path, log):
    """Building heights raster (int32 metres, 0 = no footprint) from every bld/<tx>_<ty>.json ring (CONTRACT §3.1: p[0] = outer
    ring as [dx,dy,…] integers, lon = o[0] + dx·1e-6). Holes are ignored (SRTM reads the roof across a courtyard); taller wins."""
    img = Image.new("I", (grid.w, grid.h), 0); draw = ImageDraw.Draw(img)
    polys = []; n_tiles = 0; bad = 0
    for p in sorted(bld_dir.glob("*_*.json")) if bld_dir.exists() else []:
        try:
            doc = json.loads(p.read_text())
        except Exception as e:
            bad += 1; log(f"  ! {p.name}: {e}"); continue
        o = doc.get("o"); rows = doc.get("b") or []
        if not o or len(o) < 2:
            continue
        n_tiles += 1; ox, oy = float(o[0]), float(o[1])
        for b in rows:
            rings = b.get("p") or []
            if not rings or len(rings[0]) < 6:
                continue
            outer = rings[0]; pts = []
            for i in range(0, len(outer) - 1, 2):
                x, y = grid.xy(ox + outer[i] * 1e-6, oy + outer[i + 1] * 1e-6); pts.append(x); pts.append(y)
            polys.append((max(float(b.get("h") or 0.0), 2.0), pts))
    polys.sort(key=lambda t: t[0])
    for h, pts in polys:
        draw.polygon(pts, fill=int(round(h)))
    if not polys:
        log("  ! no building footprints found: the building mask is empty")
    return np.asarray(img, dtype=np.int32), len(polys), n_tiles, bad


def rasterise_forest(grid: Grid, nature_dir: Path, log):
    """Forest / tall-canopy mask: nature/woods.json features (kind wood|forest, or wetland=mangrove|swamp) and nature/parks.json
    type nature_reserve. Outer rings fill, inner rings (clearings, reservoirs) are cut out of the union."""
    outer = Image.new("L", (grid.w, grid.h), 0); holes = Image.new("L", (grid.w, grid.h), 0)
    do, dh = ImageDraw.Draw(outer), ImageDraw.Draw(holes)
    n = {"woods": 0, "reserves": 0, "rings": 0, "holes": 0}

    def draw_geom(geom):
        if not geom:
            return
        t = geom.get("type"); cs = geom.get("coordinates") or []
        polys = [cs] if t == "Polygon" else cs if t == "MultiPolygon" else []
        for poly in polys:
            for k, ring in enumerate(poly):
                if len(ring) < 3:
                    continue
                pts = []
                for c in ring:
                    x, y = grid.xy(float(c[0]), float(c[1])); pts.append(x); pts.append(y)
                (do if k == 0 else dh).polygon(pts, fill=255); n["rings" if k == 0 else "holes"] += 1

    woods = nature_dir / "woods.json"
    if woods.exists():
        for f in json.loads(woods.read_text()).get("features", []) or []:
            p = f.get("properties") or {}
            kind = str(p.get("kind") or p.get("natural") or p.get("landuse") or "").lower()
            if kind in FOREST_KINDS or (kind == "wetland" and str(p.get("wetland") or "").lower() in FOREST_WETLAND):
                draw_geom(f.get("geometry")); n["woods"] += 1
    else:
        log("  ! nature/woods.json missing: forest mask from nature reserves only")
    parks = nature_dir / "parks.json"
    if parks.exists():
        for f in json.loads(parks.read_text()).get("features", []) or []:
            p = f.get("properties") or {}
            if str(p.get("type") or p.get("kind") or "").lower() == "nature_reserve":
                draw_geom(f.get("geometry")); n["reserves"] += 1
    else:
        log("  ! nature/parks.json missing: no nature-reserve polygons in the forest mask")
    mask = (np.asarray(outer) > 0) & ~(np.asarray(holes) > 0)
    return mask, n


# ---------------------------------------------------------------- the bare-earth pass ----------------------------------------------------------------
def bare_earth(surface: np.ndarray, grid: Grid, bld_dir: Path, nature_dir: Path, log, probe=None):
    """surface (float32 metres, sea = 0) → (bare float32, info dict). See the module docstring for the method."""
    t0 = time.time(); px_m = grid.px_m
    land = surface > 0.0                                                     # sea-clamped cells can not be lowered → never masked
    # 1. masks
    hr, n_bld, n_tiles, bad_tiles = rasterise_buildings(grid, bld_dir, log)
    foot = hr > 0
    log(f"  buildings: {n_bld:,} footprints from {n_tiles} tiles → {int(foot.sum()):,} cells ({time.time()-t0:.0f}s)")
    bmask = hr >= (TALL_MAX_CELLS - 1) * TALL_M_PER_CELL                      # ∪_r dilate({h ≥ (r-1)·20 m}, r) in 12 single-step passes
    for r in range(TALL_MAX_CELLS - 1, 0, -1):
        bmask = dilate(bmask, 1) | (hr >= max((r - 1) * TALL_M_PER_CELL, 0.5))
    bmask = dilate(bmask, 1)
    dense = box_mean(foot.astype(np.float32), DENSE_RADIUS) >= DENSE_COVER
    bmask = (bmask | dense) & land
    forest_raw, nf = rasterise_forest(grid, nature_dir, log)
    flat = (window_max(surface, FLAT_RADIUS) - window_min(surface, FLAT_RADIUS)) <= FLAT_RANGE_M
    water_kept = int((forest_raw & flat & land).sum())
    fmask = forest_raw & land & ~flat
    bmask &= ~fmask                                                          # forest wins: a summit hut must not pull the summit down
    masked = bmask | fmask
    sea, inland_zero = sea_split(surface, SEA_BLOCK)
    reliable = ~masked & ~inland_zero                                        # open ground + sea anchor the fill; inland zero pits do not
    log(f"  masks: buildings {int(bmask.sum()):,} cells (dense-cluster {int((dense & land & ~fmask).sum()):,}), forest {int(fmask.sum()):,} cells "
        f"({nf['woods']} woods + {nf['reserves']} reserves, {nf['holes']} holes, {water_kept:,} flat-water cells kept), "
        f"masked {100.0*masked.sum()/masked.size:.1f} % of the grid, {100.0*masked.sum()/max(land.sum(),1):.1f} % of land; "
        f"sea {int(sea.sum()):,} cells, inland zero {int(inland_zero.sum()):,} cells ({time.time()-t0:.0f}s)")
    # 2. fill
    interp, dist = onion_fill(surface, reliable, ONION_MAX_ITER)
    d_m = dist.astype(np.float32) * px_m
    unreached = dist < 0
    interp = relax(interp, reliable | unreached, RELAX_ITERS)
    log(f"  inward fill: {int(dist.max())} passes, {int(unreached.sum()):,} cells unreached, {RELAX_ITERS} relaxation sweeps ({time.time()-t0:.0f}s)")
    rad_blocks = max(1, int(round(FILL_RADIUS_M / (P_BLOCK * px_m))))
    p_low = window_percentile(surface, reliable, P_LOW, P_BLOCK, rad_blocks, P_BINS, P_BIN_M)
    have_p = ~np.isnan(p_low)
    hmax_local = window_max(hr.astype(np.float32), TALL_MAX_CELLS)          # tallest footprint within 12 cells (230 m)
    w_tall = box_mean(np.clip((hmax_local - TALL_FLOOR_FROM_M) / (TALL_FLOOR_TO_M - TALL_FLOOR_FROM_M), 0.0, 1.0), TALL_MAX_CELLS // 2)   # ramps instead of the max filter's square plateaus
    wgt = np.maximum(np.clip((d_m - BLEND_FROM_M) / (BLEND_TO_M - BLEND_FROM_M), 0.0, 1.0), w_tall)
    floor = box_mean(np.where(have_p, p_low, interp), 3)                     # the 95 m-block percentile, smoothed over ±3 cells
    fill_b = (1.0 - wgt) * interp + wgt * floor
    fill_b = np.where(unreached, surface, fill_b)
    edge = fmask & ~erode(fmask, 1)
    f_sub = surface - CANOPY_M * np.where(edge, 0.5, 1.0)
    near = (~unreached) & (d_m <= FILL_RADIUS_M)
    fill_f = np.where(near, np.maximum(interp, f_sub), f_sub)
    fill = np.where(fmask, fill_f, fill_b).astype(np.float32)
    log(f"  percentile window ±{rad_blocks} blocks of {P_BLOCK} cells ≈ ±{rad_blocks*P_BLOCK*px_m:.0f} m; "
        f"{int((have_p & masked).sum()):,} masked cells have one; {int((masked & (w_tall >= 0.5)).sum()):,} masked cells sit by ≥ "
        f"{(TALL_FLOOR_FROM_M + TALL_FLOOR_TO_M) / 2:.0f} m towers ({time.time()-t0:.0f}s)")
    # 3. guards + smoothing
    allowed = np.maximum(DROP_FLOOR_M, DROP_TALL_FACTOR * hmax_local).astype(np.float32)   # ≤ MAX_DROP_M wherever the tallest building is < 100 m
    guard = window_min(np.where(reliable, surface, np.inf).astype(np.float32), GUARD_RADIUS)
    gm = bmask & np.isfinite(guard) & (w_tall < 0.5)                         # beside skyscrapers the visible ground is smeared too: no floor from it

    def clamp(b):
        return np.maximum(np.maximum(np.minimum(b, surface), surface - allowed), MIN_FILL_M)

    bare = surface.copy()
    bare[masked] = clamp(fill)[masked]
    bare[gm] = np.minimum(surface[gm], np.maximum(bare[gm], guard[gm]))
    sm = box_mean(bare, 1)
    bare[masked] = clamp(sm)[masked]
    bare[gm] = np.minimum(surface[gm], np.maximum(bare[gm], guard[gm]))
    bare = bare.astype(np.float32)
    # 4. diagnostics
    low = surface - bare
    rel_land = reliable & land
    sum7, cnt7 = box_sum(np.where(rel_land, surface, 0.0).astype(np.float32), 3), box_sum(rel_land.astype(np.float32), 3)
    ok = edge & (cnt7 >= 3)
    steps = surface[ok] - sum7[ok] / cnt7[ok]
    deep = masked & (wgt >= 1.0)
    info = {
        "method": "masks (building footprints dilated ceil(h/20 m) cells 1-12 + dense clusters ≥45 % of 7×7; forest = woods wood|forest|mangrove|swamp "
                  "+ nature reserves, flat water kept) → inward 8-neighbour interpolation from open ground + sea (inland zero pits anchor nothing) + 60 relaxation sweeps, "
                  "blended (400→800 m from open ground, or beside 100→160 m towers) into the 10th percentile of open ground within 400 m; "
                  "forest = max(interpolation, surface − 15 m canopy offset, half on the edge cell); guards: ≤ surface, ≥ 0.5 m, "
                  "drop ≤ max(15 m, 0.6 × tallest building within 12 cells), building cells ≥ lowest open cell within 100 m (not beside towers); "
                  "3×3 smoothing on filled cells; unmasked cells untouched",
        "canopy_offset_m": CANOPY_M,
        "canopy_calibration": "Bukit Timah summit: surface 178.9 m vs surveyed 163.6 m",
        "masks": {"buildings": int(bmask.sum()), "forest": int(fmask.sum()), "dense_cluster": int((dense & land & ~fmask).sum()),
                  "flat_water_kept": water_kept, "footprint_cells": int(foot.sum()), "footprints": n_bld, "bld_tiles": n_tiles,
                  "woods_polygons": nf["woods"], "reserve_polygons": nf["reserves"], "sea_cells": int(sea.sum()), "inland_zero_cells": int(inland_zero.sum())},
        "filled_pct": round(100.0 * float(masked.sum()) / masked.size, 2),
        "filled_pct_of_land": round(100.0 * float(masked.sum()) / max(float(land.sum()), 1.0), 2),
        "fill_passes": int(dist.max()), "unreached_cells": int(unreached.sum()), "floor_filled_cells": int(deep.sum()),
        "forest_edge_step_median_m": round(float(np.median(steps)), 1) if steps.size else None,
        "params": {"tall_m_per_cell": TALL_M_PER_CELL, "tall_max_cells": TALL_MAX_CELLS, "dense_window_cells": 2 * DENSE_RADIUS + 1, "dense_cover": DENSE_COVER,
                   "flat_window_cells": 2 * FLAT_RADIUS + 1, "flat_range_m": FLAT_RANGE_M, "fill_radius_m": FILL_RADIUS_M, "blend_m": [BLEND_FROM_M, BLEND_TO_M],
                   "tall_floor_m": [TALL_FLOOR_FROM_M, TALL_FLOOR_TO_M], "percentile": P_LOW, "min_fill_m": MIN_FILL_M, "max_drop_m": MAX_DROP_M,
                   "drop_floor_m": DROP_FLOOR_M, "drop_tall_factor": DROP_TALL_FACTOR, "guard_radius_cells": GUARD_RADIUS, "sea_block_cells": SEA_BLOCK,
                   "relax_iters": RELAX_ITERS},
        "sources": {"buildings": "bld/<tx>_<ty>.json footprints (OpenStreetMap + HDB)", "forest": "nature/woods.json (OpenStreetMap) + nature/parks.json nature_reserve (NParks)"},
        "checks": {"filled_pct": round(100.0 * float(masked.sum()) / masked.size, 2),
                   "lowered_gt_30m_cells": int((low > 30.0).sum()), "lowered_gt_10m_cells": int((low > 10.0).sum()),
                   "max_lowering_m": round(float(low.max()), 1), "mean_lowering_filled_m": round(float(low[masked].mean()), 2) if masked.any() else 0.0,
                   "raised_cells": int((bare > surface + 1e-3).sum()), "below_min_cells": int(((bare < MIN_FILL_M) & masked).sum()),
                   "nan_cells": int(np.isnan(bare).sum())},
        "seconds": round(time.time() - t0, 1),
        "bad_tiles": bad_tiles,
    }
    if probe:
        for name, (lon, lat) in SAMPLES.items():
            i, j = grid.cell(lon, lat)
            log(f"  probe {name:20s} cell ({i},{j}) surface {surface[i,j]:6.1f} bare {bare[i,j]:6.1f} | foot {int(foot[i,j])} bld {int(bmask[i,j])} dense {int(dense[i,j])} "
                f"forest {int(fmask[i,j])} edge {int(edge[i,j])} zero {int(inland_zero[i,j])} | dist {int(dist[i,j])} ({d_m[i,j]:.0f} m) interp {interp[i,j]:6.1f} "
                f"floor {floor[i,j]:6.1f} w {wgt[i,j]:.2f} (tall {w_tall[i,j]:.2f}) | allowed {allowed[i,j]:5.1f} "
                f"guard {guard[i,j] if gm[i,j] else float('nan'):6.1f} hmax {hmax_local[i,j]:5.0f}")
        ld = low[deep]
        log(f"  floor-filled cells {int(deep.sum()):,}: lowering ≤5 m {int((ld <= 5).sum()):,} · 5-10 {int(((ld > 5) & (ld <= 10)).sum()):,} · "
            f"10-20 {int(((ld > 10) & (ld <= 20)).sum()):,} · 20-40 {int(((ld > 20) & (ld <= 40)).sum()):,} · >40 {int((ld > 40).sum()):,}")
        for band, (lo_m, hi_m) in {"10-20 m": (10, 20), "20-40 m": (20, 40), ">40 m": (40, 1e9)}.items():
            sel = deep & (low > lo_m) & (low <= hi_m) & (hmax_local < 100)
            if sel.any():
                ii, jj = np.nonzero(sel); pick = np.linspace(0, ii.size - 1, min(4, ii.size)).astype(int)
                pts = ", ".join(f"({grid.W + (jj[p] + 0.5) / grid.w * (grid.E - grid.W):.4f},{grid.N - (ii[p] + 0.5) / grid.h * (grid.N - grid.S):.4f}) "
                                f"{surface[ii[p], jj[p]]:.0f}→{bare[ii[p], jj[p]]:.0f}" for p in pick)
                log(f"  floor-filled, lowered {band}, no tower ≥ 100 m near: {int(sel.sum()):,} cells, e.g. {pts}")
    return bare, info


def validate(samples, bare):
    fails = []
    for name, (op, lim) in LIMITS.items():
        after = samples[name][1]
        if (op == "<=" and after > lim) or (op == ">=" and after < lim):
            fails.append(f"{name} after {after:.1f} m must be {op} {lim:.0f} m")
    n_nan = int(np.isnan(bare).sum())
    if n_nan:
        fails.append(f"{n_nan} NaN cells")
    return fails


def legacy_checks(arr, grid: Grid):
    return {"bukit_timah_summit_m": round(grid.sample(arr, 103.7764, 1.3547), 1), "marina_bay_sea_m": round(grid.sample(arr, 103.862, 1.279), 1),
            "changi_runway_m": round(grid.sample(arr, 103.9915, 1.3644), 1), "pulau_tekong_m": round(grid.sample(arr, 104.05, 1.41), 1)}


def to_u16(arr):
    return np.clip(np.round((arr - OFFSET) / SCALE), 0, 65535).astype("<u2")


def write_bin(path: Path, arr):
    tmp = path.with_name(path.name + ".tmp"); to_u16(arr).tofile(tmp); os.replace(tmp, path)


def write_json(path: Path, obj):
    tmp = path.with_name(path.name + ".tmp"); tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False)); os.replace(tmp, path)


# ---------------------------------------------------------------- the surface mosaic (download step) ----------------------------------------------------------------
def build_surface(args, out: Path, log):
    w, s, e, n = (float(v) for v in args.bbox.split(","))
    z = args.zoom
    cache = Path(args.cache) / f"z{z}"; cache.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    x0, y1 = lonlat_to_tile(w, s, z); x1, y0 = lonlat_to_tile(e, n, z)
    tx0, tx1 = int(math.floor(x0)), int(math.floor(x1)); ty0, ty1 = int(math.floor(y0)), int(math.floor(y1))
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    log(f"[build_terrain] z{z} tiles x {tx0}..{tx1} y {ty0}..{ty1} = {nx}x{ny} = {nx*ny} tiles")
    merc = np.zeros((ny * 256, nx * 256), dtype=np.float32)
    fetched = cached = 0
    for j, ty in enumerate(range(ty0, ty1 + 1)):
        for i, tx in enumerate(range(tx0, tx1 + 1)):
            was = (cache / f"{tx}_{ty}.png").exists()
            im = fetch(z, tx, ty, cache)
            a = np.asarray(im.convert("RGB"), dtype=np.float32)
            h = a[:, :, 0] * 256.0 + a[:, :, 1] + a[:, :, 2] / 256.0 - 32768.0
            merc[j * 256:(j + 1) * 256, i * 256:(i + 1) * 256] = h
            cached += was; fetched += (not was)
        log(f"  … row {j+1}/{ny} ({fetched} fetched, {cached} cached) {time.time()-t0:.0f}s")
    # tile-aligned bbox of the mosaic
    W = tx0 / 2 ** z * 360.0 - 180.0
    E = (tx1 + 1) / 2 ** z * 360.0 - 180.0
    N = tile_to_lat(ty0, z)
    S = tile_to_lat(ty1 + 1, z)
    H, Wpx = merc.shape
    # resample Mercator rows → equirectangular rows (same pixel count); columns are already linear in longitude
    lat_rows = N - (np.arange(H) + 0.5) / H * (N - S)                    # target latitude per output row (centre)
    _, ysrc = np.vectorize(lambda la: lonlat_to_tile(W, la, z))(lat_rows)  # fractional Mercator tile y
    rows = (ysrc - ty0) * 256.0 - 0.5                                     # fractional source row index
    r0 = np.clip(np.floor(rows).astype(int), 0, H - 1); r1 = np.clip(r0 + 1, 0, H - 1); f = (rows - r0)[:, None].astype(np.float32)
    eq = merc[r0] * (1 - f) + merc[r1] * f
    eq[eq < SEA_CLAMP] = 0.0
    meta = {"bbox": [round(W, 6), round(S, 6), round(E, 6), round(N, 6)], "w": int(Wpx), "h": int(H), "scale": SCALE, "offset": OFFSET,
            "bin": "heights.bin", "dtype": "uint16-le", "nodata": None, "projection": "equirectangular (rows linear in latitude; Mercator rows resampled)",
            "sea_clamp_m": SEA_CLAMP, "px_m": round(40075016.686 / (2 ** z * 256), 1), "zoom": z, "tiles": {"x": [tx0, tx1], "y": [ty0, ty1], "n": nx * ny},
            "source": f"AWS Terrain Tiles (Mapzen Terrarium, z{z})", "source_url": URL, "attribution": ATTRIBUTION,
            "licence_url": "https://github.com/tilezen/joerd/blob/master/docs/attribution.md", "registry": "https://registry.opendata.aws/terrain-tiles/",
            "download": {"fetched": fetched, "cached": cached, "seconds": round(time.time() - t0, 1)}}
    return eq.astype(np.float32), meta


def load_existing(out: Path, log):
    """The surface grid already on disk: heights_surface.bin when a bare pass wrote one, else heights.bin (a surface build)."""
    mp = out / "terrain.json"
    if not mp.exists():
        log(f"[build_terrain] {mp} missing: run once without --from-existing to download the tiles"); sys.exit(2)
    meta = json.loads(mp.read_text())
    if not meta.get("bin"):
        log("[build_terrain] terrain.json has no 'bin' (PNG-only grid): rebuild with --force"); sys.exit(2)
    if meta.get("surface_bin") and (out / meta["surface_bin"]).exists():
        src = out / meta["surface_bin"]
    elif meta.get("model", MODEL_SURFACE) == MODEL_BARE:
        log(f"[build_terrain] heights.bin is already a {MODEL_BARE} and {meta.get('surface_bin') or SURFACE_BIN} is missing: refusing to derive bare from bare — rebuild with --force")
        sys.exit(2)
    else:
        src = out / meta["bin"]
    if not src.exists():
        log(f"[build_terrain] {src} missing: rebuild with --force"); sys.exit(2)
    raw = np.fromfile(src, dtype="<u2")
    if raw.size != int(meta["w"]) * int(meta["h"]):
        log(f"[build_terrain] {src.name} has {raw.size} samples, terrain.json says {meta['w']}×{meta['h']}: rebuild with --force"); sys.exit(2)
    surface = raw.reshape(int(meta["h"]), int(meta["w"])).astype(np.float32) * float(meta.get("scale", SCALE)) + float(meta.get("offset", OFFSET))
    surface[surface < SEA_CLAMP] = 0.0
    log(f"[build_terrain] surface from {src.name}: {meta['w']}x{meta['h']} px, bbox {meta['bbox']}, built {meta.get('built')}")
    return surface, meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", default="103.55,1.10,104.12,1.50")
    ap.add_argument("--zoom", type=int, default=13)
    ap.add_argument("--out", default=str(REPO / "data/twin/terrain"))
    ap.add_argument("--cache", default=str(REPO / "data/twin/raw/terrain"))
    ap.add_argument("--force", action="store_true", help="rebuild the surface mosaic even if heights.bin exists")
    ap.add_argument("--bare", action=argparse.BooleanOptionalAction, default=True, help="derive the bare-earth estimate (default); --no-bare keeps the raw surface")
    ap.add_argument("--from-existing", action="store_true", help="skip the download: run the bare pass on the grid already in --out")
    ap.add_argument("--bld", default=str(REPO / "data/twin/bld"), help="building tiles folder (CONTRACT §3.1)")
    ap.add_argument("--nature", default=str(REPO / "data/twin/nature"), help="folder with woods.json + parks.json")
    ap.add_argument("--probe", action="store_true", help="print mask / fill diagnostics at the six sample points")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    log = lambda s: print(s, flush=True)
    t0 = time.time()
    if args.from_existing:
        surface, meta = load_existing(out, log)
    else:
        if (out / "heights.bin").exists() and (out / "terrain.json").exists() and not args.force:
            m = json.loads((out / "terrain.json").read_text())
            log(f"[build_terrain] exists: {m['w']}x{m['h']} px, bbox {m['bbox']}, model {m.get('model', MODEL_SURFACE)}, built {m.get('built')} — "
                f"use --force to rebuild, or --from-existing to run the bare-earth pass on it")
            return
        surface, meta = build_surface(args, out, log)
    grid = Grid(meta["bbox"], meta["w"], meta["h"])
    meta.update({"bin": "heights.bin", "dtype": "uint16-le", "scale": SCALE, "offset": OFFSET, "sea_clamp_m": SEA_CLAMP, "attribution": ATTRIBUTION})
    smin, smax = float(surface.min()), float(surface.max())
    if not args.bare:
        for k in ("surface_bin", "bare", "surface_height_range_m"):
            meta.pop(k, None)
        meta.update({"model": MODEL_SURFACE, "height_range_m": [round(smin, 1), round(smax, 1)], "checks": legacy_checks(surface, grid), "note": SURFACE_NOTE,
                     "built": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seconds": round(time.time() - t0, 1)})
        write_bin(out / "heights.bin", surface); write_json(out / "terrain.json", meta)
        log(f"[build_terrain] wrote {out/'heights.bin'} (SURFACE model) {grid.w}x{grid.h} px; heights {smin:.1f}…{smax:.1f} m; checks {meta['checks']}; {time.time()-t0:.0f}s")
        return
    log(f"[build_terrain] bare-earth pass on {grid.w}x{grid.h} px ({grid.px_m:.1f} m/px) …")
    bare, info = bare_earth(surface, grid, Path(args.bld), Path(args.nature), log, probe=args.probe)
    samples = {k: [round(grid.sample(surface, *ll), 1), round(grid.sample(bare, *ll), 1)] for k, ll in SAMPLES.items()}
    fails = validate(samples, bare)
    log("  sample                 before    after   limit")
    for k, (b, a) in samples.items():
        op, lim = LIMITS.get(k, (None, None))
        verdict = "" if op is None else ("ok" if not any(f.startswith(k) for f in fails) else "FAIL")
        log(f"  {k:20s} {b:8.1f} {a:8.1f}   {('' if op is None else f'{op} {lim:.0f} m'):8s} {verdict}")
    c = info["checks"]
    log(f"  checks: filled {c['filled_pct']} % of grid ({info['filled_pct_of_land']} % of land) · lowered >30 m {c['lowered_gt_30m_cells']:,} cells · "
        f"max lowering {c['max_lowering_m']} m · mean lowering on filled cells {c['mean_lowering_filled_m']} m · raised {c['raised_cells']} · NaN {c['nan_cells']} · "
        f"forest edge step (data) {info['forest_edge_step_median_m']} m vs offset {CANOPY_M} m")
    if fails:
        log("[build_terrain] REFUSED to write: " + "; ".join(fails)); sys.exit(2)
    bmin, bmax = float(bare.min()), float(bare.max())
    info["samples"] = samples; info["built"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    checks = legacy_checks(bare, grid); checks.update(c)
    meta.update({"model": MODEL_BARE, "surface_bin": SURFACE_BIN, "bare": info, "height_range_m": [round(bmin, 1), round(bmax, 1)],
                 "surface_height_range_m": [round(smin, 1), round(smax, 1)], "checks": checks, "note": BARE_NOTE,
                 "built": info["built"], "seconds": round(time.time() - t0, 1)})
    write_bin(out / SURFACE_BIN, surface)
    write_bin(out / "heights.bin", bare)
    write_json(out / "terrain.json", meta)
    log(f"[build_terrain] wrote {out/'heights.bin'} ({MODEL_BARE}) + {SURFACE_BIN} + terrain.json; bare {bmin:.1f}…{bmax:.1f} m "
        f"(surface {smin:.1f}…{smax:.1f} m); {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
