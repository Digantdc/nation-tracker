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
                                              [--surface-npy P --source-meta M] [--canopy-m X | --no-forest] [--footprint-dilate N] [--pit-fill]
                                              [--platform-floor TRUTH_JSON --source-years A-B] [--water-flatten [WATER_JSON]] [--variant-name NAME]
  (default)        download / mosaic the tiles (cached; skipped when heights.bin exists unless --force), then the bare pass
  --from-existing  skip the download: read heights_surface.bin (or heights.bin when no surface file exists) and run the bare pass
  --no-bare        old behaviour: heights.bin = the raw surface, terrain.json "model": "surface"
  --probe          print mask / distance / fill diagnostics at the six sample points

Other surfaces and a configurable clean-up (2026-12-26; without these flags nothing changes). Any of them makes terrain.json "model":
"bare-earth estimate v2" ("surface" with --no-bare) with a "variant" block {name, base, steps, flags, …}:
  --surface-npy P --source-meta M   use a float32 (2560, 3584) grid as the surface instead of the tiles (NaN → 0, counted; sea clamp as
                   usual); source, licence, attribution, datum, years and file hashes come from the meta file. Copernicus data must carry
                   the licence's own notice for modified data (COP_NOTICE) and, in a legal notice, its liability sentence (COP_LIABILITY)
  --canopy-m X     forest canopy offset (default 15) · --no-forest  skip the forest step (forest cells count as open ground)
  --footprint-dilate N   the plain 'footprints + N cells' clean-up: mask = every footprint dilated by N cells, filled by the inward
                   interpolation + relaxation, never above the surface. The parts of today's pass that exist for smeared towers (height-based
                   dilation, dense clusters, 400 m low-ground blend, drop limit, open-cell guard, smoothing of building cells) are off
  LAND mask (used by the next three; no flag): the UNION of (a) the Singapore coastline / island polygons of
                   data/twin/utilities/water_official.json (SLA National Map; the Johor outlines are left out) and (b) the land inside the
                   OpenStreetMap coastline (data/twin/nature/coastline.json, ODbL), which has newer reclamation such as the Tekong polder:
                   ways chained into closed rings (land on the left), Singapore's only (see osm_land), minus OSM water polygons
                   (data/twin/utilities/water.json: lagoons, ponds, reservoirs behind barrages). Official water that is not flattened (sea
                   basins, docks, rivers, canals, drains, marsh) is taken out of both. terrain.json "land_mask" records sources and counts.
                   Coastline file missing: (a) alone; water_official.json missing: the URA subzones, which include planned outlines - both logged
  --pit-fill       two kinds of unknown cells, which anchor nothing in the pass and are filled afterwards from the known land around them
                   (never from the sea; ≥ 0.5 m): (a) pits = land cells below 0 m in the source (land mask, or not connected to the sea);
                   (b) sea-on-land = land-mask cells ≤ 0.2 m in the source that no applied platform zone covers. Other sea stays 0
  --platform-floor TRUTH_JSON --source-years A-B   after the fills: in each reclaimed_zones bbox whose last stated reclamation year is later
                   than A, land-mask cells whose SOURCE value is below 1.0 m (sea or fresh fill when the source was flown) are raised to the
                   platform level: PLATFORM_OVERRIDE_M, else min_platform_m, else 3 m (finished before 2011) or 4 m. A source value of 1.0 m
                   or more is a measurement and is never touched. 'onwards' = still open; a bare 'from 1979' counts as 1979
  --water-flatten [WATER_JSON]   last step: every reservoir, lake, pond ≥ 0.5 ha and named inland waterbody becomes one level = 10th percentile
                   of the dry cells in the 1-cell ring around it, within [0, median before]. Overlapping or touching polygons are one body.
                   Rivers, canals, drains, marsh, sea, docks and creeks are never flattened
  --variant-name NAME    name in the variant block (default: the --out folder name)
Every such run prints one line 'RESULT {json}' (probes, checks, limit failures), also when validation refuses to write.
"""
from __future__ import annotations
import argparse, io, json, math, os, re, sys, time, urllib.request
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
MODEL_BARE_V2 = "bare-earth estimate v2"   # any run with the surface / clean-up flags of 2026-12-26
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

# ---- other surfaces + clean-up flags (2026-12-26) ----
# licence of COP-DEM-GLO-30-F, "(b) Where the Copernicus WorldDEM-30 data have been adapted or modified" — wording read in the PDF at meta licence_url
COP_NOTICE = ("produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS "
              "by the European Union and ESA; all rights reserved")
COP_LIABILITY = ("The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the "
                 "Copernicus WorldDEM-30")                                 # "(c)": must stand in a licence, legal warning or notice
SOURCE_ATTRIBUTION = {"copdem_glo30": "Terrain: " + COP_NOTICE, "gedtm30_v1_2": "GEDTM30 v1.2 (OpenGeoHub, CC BY 4.0)"}
SUBZONES = REPO / "data/geo/subzones.geojson"                               # last-resort land mask: URA subzones, planned reclamation included
WATER_OFFICIAL = REPO / "data/twin/utilities/water_official.json"           # SLA National Map + URA MP2025 polygons: land outlines and water
TRUTH = REPO / "state/twin/TERRAIN_TRUTH_2026-12-26.json"                    # only to say which filled cells lie in a reclaimed bbox
COASTLINE_OSM = REPO / "data/twin/nature/coastline.json"                    # OSM natural=coastline ways, clipped to the extract's box
WATER_OSM = REPO / "data/twin/utilities/water.json"                         # OSM water features: taken out of the land the OSM coastline adds
OSM_WATER_KINDS = {"water", "pond", "lake", "reservoir", "basin", "lagoon", "river", "stream", "canal", "drain", "dock", "cove", "aquaculture", "reflecting_pool", "wastewater"}
OSM_SG_REACH_M = 1000.0                                                     # an OSM island off the official outline counts as Singapore's only within this distance
LAND_KINDS, FOREIGN_LAND = {"coastline", "island"}, re.compile(r"johor|malaysia", re.I)
FLAT_KINDS, FLAT_MIN_HA = {"reservoir", "lake", "pond"}, 0.5               # still water: one level per body
WET_KINDS = {"river", "canal", "drain", "marsh", "sea"}                     # never flattened, never filled or raised as land
TIDAL_NAME = re.compile(r"wharf|dock|creek|basin", re.I)                    # named 'waterbody' features that are open to the sea
WATER_PCT, SEA_ON_LAND_M = 10.0, 0.2
PLATFORM_PRE2011_M, PLATFORM_DEFAULT_M, PLATFORM_REACH_M = 3.0, 4.0, 100.0  # truth file platform_level_rules; reach = only for the planned-outline warning
YOUNG_LAND_M = 1.0                                                          # a source value ≥ 1 m is a real measurement: the platform floor leaves it alone
PLATFORM_OVERRIDE_M = {"Pulau Tekong north-west polder": 1.0}               # a polder is reclaimed below the conventional level; its dike is not modelled
PROBES = {"bukit_timah": (103.7765, 1.3545), "raffles_place": (103.8514, 1.2840), "changi_runway": (103.9915, 1.3644),
          "marina_bay_water": (103.8600, 1.2820), "amk_ave3": (103.8480, 1.3700), "tuas_port": (103.6200, 1.2600),
          "marina_reservoir_centre": (103.8640, 1.2900), "tuas_phase1": (103.6350, 1.2350), "tekong_polder": (104.0100, 1.4300),
          "tekong_polder_inside": (104.02362, 1.42386),
          "macritchie_centre": (103.8240, 1.3450), "jurong_lake": (103.7280, 1.3350), "changi_east_runway": (104.0190, 1.3300)}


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


def onion_fill(vals, known, max_iter, domain=None):
    """Inward interpolation: pass k gives every unfilled cell with a filled 8-neighbour the mean of those neighbours, so the
    boundary values walk inward ring by ring (distance-weighted by construction). Returns (filled grid, pass index per cell:
    0 = known, k = filled in pass k, -1 = never reached). domain: cells the walk may enter (default all). Each pass works on the bounding box of what is still unfilled."""
    H, W = vals.shape
    v = np.where(known, vals, 0.0).astype(np.float32); k = known.copy()
    dist = np.where(known, 0, -1).astype(np.int16)
    for it in range(1, max_iter + 1):
        un = ~k if domain is None else domain & ~k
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
        if domain is not None:
            new &= domain[r0:r1, c0:c1]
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
def bare_earth(surface: np.ndarray, grid: Grid, bld_dir: Path, nature_dir: Path, log, probe=None, *, canopy_m=None, forest=True,
               footprint_dilate=None, pits=None, keep=None):
    """surface (float32 metres, sea = 0) → (bare float32, info dict). See the module docstring for the method. canopy_m / forest /
    footprint_dilate: the clean-up flags; pits: cells that must not anchor the fill; keep: dict that receives the footprint mask."""
    t0 = time.time(); px_m = grid.px_m
    canopy_m = CANOPY_M if canopy_m is None else float(canopy_m); fixed = footprint_dilate is not None
    land = surface > 0.0                                                     # sea-clamped cells can not be lowered → never masked
    # 1. masks
    hr, n_bld, n_tiles, bad_tiles = rasterise_buildings(grid, bld_dir, log)
    foot = hr > 0
    log(f"  buildings: {n_bld:,} footprints from {n_tiles} tiles → {int(foot.sum()):,} cells ({time.time()-t0:.0f}s)")
    if keep is not None:
        keep["foot"] = foot
    if fixed:
        bmask = dilate(foot, footprint_dilate); dense = np.zeros_like(foot)
    else:
        bmask = hr >= (TALL_MAX_CELLS - 1) * TALL_M_PER_CELL                  # ∪_r dilate({h ≥ (r-1)·20 m}, r) in 12 single-step passes
        for r in range(TALL_MAX_CELLS - 1, 0, -1):
            bmask = dilate(bmask, 1) | (hr >= max((r - 1) * TALL_M_PER_CELL, 0.5))
        bmask = dilate(bmask, 1)
        dense = box_mean(foot.astype(np.float32), DENSE_RADIUS) >= DENSE_COVER
    bmask = (bmask | dense) & land
    if forest:
        forest_raw, nf = rasterise_forest(grid, nature_dir, log)
    else:
        forest_raw, nf = np.zeros(land.shape, bool), {"woods": 0, "reserves": 0, "rings": 0, "holes": 0}
    flat = (window_max(surface, FLAT_RADIUS) - window_min(surface, FLAT_RADIUS)) <= FLAT_RANGE_M
    water_kept = int((forest_raw & flat & land).sum())
    fmask = forest_raw & land & ~flat
    bmask &= ~fmask                                                          # forest wins: a summit hut must not pull the summit down
    masked = bmask | fmask
    sea, inland_zero = sea_split(surface, SEA_BLOCK)
    reliable = ~masked & ~inland_zero                                        # open ground + sea anchor the fill; inland zero pits do not
    if pits is not None:
        reliable &= ~pits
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
    if fixed:                                                                # plain 'footprints + N cells': interpolation only
        w_tall = np.zeros_like(w_tall); wgt = np.zeros_like(wgt)
    floor = box_mean(np.where(have_p, p_low, interp), 3)                     # the 95 m-block percentile, smoothed over ±3 cells
    fill_b = (1.0 - wgt) * interp + wgt * floor
    fill_b = np.where(unreached, surface, fill_b)
    edge = fmask & ~erode(fmask, 1)
    f_sub = surface - canopy_m * np.where(edge, 0.5, 1.0)
    near = (~unreached) & (d_m <= FILL_RADIUS_M)
    fill_f = np.where(near, np.maximum(interp, f_sub), f_sub)
    fill = np.where(fmask, fill_f, fill_b).astype(np.float32)
    log(f"  percentile window ±{rad_blocks} blocks of {P_BLOCK} cells ≈ ±{rad_blocks*P_BLOCK*px_m:.0f} m; "
        f"{int((have_p & masked).sum()):,} masked cells have one; {int((masked & (w_tall >= 0.5)).sum()):,} masked cells sit by ≥ "
        f"{(TALL_FLOOR_FROM_M + TALL_FLOOR_TO_M) / 2:.0f} m towers ({time.time()-t0:.0f}s)")
    # 3. guards + smoothing
    allowed = np.maximum(DROP_FLOOR_M, DROP_TALL_FACTOR * hmax_local).astype(np.float32)   # ≤ MAX_DROP_M wherever the tallest building is < 100 m
    if fixed:
        allowed[bmask] = np.inf
    guard = window_min(np.where(reliable, surface, np.inf).astype(np.float32), GUARD_RADIUS)
    gm = bmask & np.isfinite(guard) & (w_tall < 0.5)                         # beside skyscrapers the visible ground is smeared too: no floor from it
    if fixed:
        gm = np.zeros_like(gm)
    smooth = fmask if fixed else masked

    def clamp(b):
        return np.maximum(np.maximum(np.minimum(b, surface), surface - allowed), MIN_FILL_M)

    bare = surface.copy()
    bare[masked] = clamp(fill)[masked]
    bare[gm] = np.minimum(surface[gm], np.maximum(bare[gm], guard[gm]))
    sm = box_mean(bare, 1)
    bare[smooth] = clamp(sm)[smooth]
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
        "canopy_offset_m": canopy_m if forest else None,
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
    if fixed or not forest or canopy_m != CANOPY_M or pits is not None:      # clean-up flags in use: say what really ran
        info["method"] = "; ".join(variant_steps(True, canopy_m if forest else None, footprint_dilate, pits is not None))
        if not forest or canopy_m != CANOPY_M:
            info["canopy_calibration"] = None
        if fixed:
            info["params"] = {"footprint_dilate_cells": footprint_dilate, "min_fill_m": MIN_FILL_M, "sea_block_cells": SEA_BLOCK, "relax_iters": RELAX_ITERS}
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


# ---------------------------------------------------------------- clean-up steps outside the pass ----------------------------------------------------------------
def variant_steps(bare, canopy_m, footprint_dilate, pit_fill, platform=None, water=False):
    """What a run did, one line per step, in order (canopy_m None = no forest step; platform = (min year, zone count) or None)."""
    st = [f"surface: values < {SEA_CLAMP} m set to 0"]
    if bare and footprint_dilate is not None:
        st.append(f"footprints dilated by {footprint_dilate} cell(s), filled by inward interpolation + {RELAX_ITERS} relaxation sweeps, never above the surface, ≥ {MIN_FILL_M} m")
    elif bare:
        st.append("building pass: footprints dilated by ceil(h/20 m) cells 1-12 + dense clusters, interpolation blended into the 400 m low ground, drop limit, open-cell guard, 3×3 smoothing")
    if bare:
        st.append("no forest step" if canopy_m is None else f"forest: max(interpolation, surface − {canopy_m:g} m canopy, half on the edge cell), 3×3 smoothing")
    if pit_fill:
        st.append(f"pit fill: land cells below 0 m in the source, and land cells ≤ {SEA_ON_LAND_M} m (sea in the source) outside the platform zones, refilled from the known land around them, ≥ {MIN_FILL_M} m")
    if platform:
        st.append(f"platform floor: {platform[1]} reclaimed zone(s) finished after {platform[0]}, land cells below {YOUNG_LAND_M:g} m in the source raised to the platform level")
    if water:
        st.append(f"water flattening: reservoirs, lakes, ponds and named inland waterbodies set to one level, the {WATER_PCT:.0f}th percentile of the dry ring around them")
    return st


def rasterise_land(grid: Grid, path: Path = SUBZONES):
    """Last-resort land mask: union of the subzone polygons (holes cut; a subzone lying inside another's hole is land)."""
    img = Image.new("L", (grid.w, grid.h), 0); draw = ImageDraw.Draw(img); polys = []
    for f in json.loads(path.read_text())["features"]:
        g = f.get("geometry") or {}; cs = g.get("coordinates") or []
        polys += [cs] if g.get("type") == "Polygon" else cs if g.get("type") == "MultiPolygon" else []
    polys.sort(key=lambda p: -len(p))                                        # polygons with holes first, so their holes never cut another subzone
    for poly in polys:
        for k, ring in enumerate(poly):
            draw.polygon([v for c in ring for v in grid.xy(float(c[0]), float(c[1]))], fill=0 if k else 255)
    return np.asarray(img) > 0


def rasterise_roads(grid: Grid, road_dir: Path, log):
    """Cells touched by a road centre line: roads/<tx>_<ty>.json rows r[].p = [dx,dy,…] integers, lon = o[0] + dx·1e-6 (as buildings)."""
    img = Image.new("L", (grid.w, grid.h), 0); draw = ImageDraw.Draw(img); n = 0
    for p in sorted(road_dir.glob("[0-9]*_[0-9]*.json")):                    # tiles only, not the whole-island extracts beside them
        try:
            doc = json.loads(p.read_text())
        except Exception as e:
            log(f"  ! roads {p.name}: {e}"); continue
        o = doc.get("o")
        if not o:
            continue
        for r in doc.get("r") or []:
            q = r.get("p") or []
            if len(q) >= 4:
                draw.line([v for i in range(0, len(q) - 1, 2) for v in grid.xy(o[0] + q[i] * 1e-6, o[1] + q[i + 1] * 1e-6)], fill=255); n += 1
    log(f"  roads: {n:,} lines")
    return np.asarray(img) > 0


def polygon_parts(geom):
    """GeoJSON geometry → list of polygons (each a list of rings)."""
    g = geom or {}; cs = g.get("coordinates") or []
    return [cs] if g.get("type") == "Polygon" else cs if g.get("type") == "MultiPolygon" else []


def cells_inside(grid: Grid, geom):
    """(row slice, column slice, bool block) of the cells whose CENTRE lies in the geometry (even-odd scan lines per polygon, holes cut), or
    None. PIL also paints every cell its outline touches, which would make neighbouring water bodies overlap."""
    parts = []
    for poly in polygon_parts(geom):
        A, B = [], []
        for ring in poly:
            q = np.array([grid.xy(float(c[0]), float(c[1])) for c in ring]) - 0.5         # cell (i, j) has its centre at (j, i)
            if len(q) >= 3:
                A.append(q); B.append(np.roll(q, -1, axis=0))
        if A:
            parts.append((np.concatenate(A), np.concatenate(B)))
    if not parts:
        return None
    lo = np.min([p[0].min(0) for p in parts], axis=0); hi = np.max([p[0].max(0) for p in parts], axis=0)
    j0, i0 = max(int(math.ceil(lo[0])), 0), max(int(math.ceil(lo[1])), 0); j1, i1 = min(int(math.floor(hi[0])), grid.w - 1), min(int(math.floor(hi[1])), grid.h - 1)
    if j1 < j0 or i1 < i0:
        return None
    m = np.zeros((i1 - i0 + 1, j1 - j0 + 1), bool)
    for a, b in parts:
        for i in range(i0, i1 + 1):
            c = (a[:, 1] <= i) != (b[:, 1] <= i)
            if c.any():
                x = np.sort(a[c, 0] + (i - a[c, 1]) * (b[c, 0] - a[c, 0]) / (b[c, 1] - a[c, 1]))
                for x0, x1 in zip(x[0::2], x[1::2]):
                    f, l = max(int(math.ceil(x0)), j0), min(int(math.ceil(x1)), j1 + 1)
                    if l > f:
                        m[i - i0, f - j0:l - j0] = True
    return slice(i0, i1 + 1), slice(j0, j1 + 1), m


def flattened(p):
    """Is this official water feature a still-water body that gets one level?"""
    k, name = p.get("kind"), p.get("name") or ""
    return float(p.get("area_ha") or 0) >= FLAT_MIN_HA and (k in FLAT_KINDS or (k == "waterbody" and bool(name) and not TIDAL_NAME.search(name)))


def coast_rings(path: Path):
    """OSM coastline ways chained end to start → (closed rings, open chains). Open chains are coasts cut by the edge of the extract."""
    st, rings, chains = {}, [], []
    for f in json.loads(path.read_text())["features"]:
        g = f.get("geometry") or {}; cs = g.get("coordinates") or []
        for c in [cs] if g.get("type") == "LineString" else cs if g.get("type") == "MultiLineString" else []:
            c = [(float(p[0]), float(p[1])) for p in c]
            if len(c) >= 2:
                rings.append(c) if c[0] == c[-1] else st.setdefault(c[0], []).append(c)
    ends = {c[-1] for v in st.values() for c in v}
    for first in [k for k in st if k not in ends] + list(st):                # chains with a loose start first, then the loops
        while st.get(first):
            c = list(st[first].pop())
            while c[-1] != c[0] and st.get(c[-1]):
                c += st[c[-1]].pop()[1:]
            (rings if c[0] == c[-1] else chains).append(c)
    return rings, chains


def osm_land(grid: Grid, official, foreign, log, path: Path = COASTLINE_OSM):
    """Singapore land inside the OSM coastline (land lies left of a way: anticlockwise ring = island, clockwise = sea enclosed by land) → (mask, report)
    or (None, report). Whole grid. A ring is Singapore's when it overlaps the official outline, or lies within OSM_SG_REACH_M of it and nearer to it
    than to the official Johor outlines; the rest, and the open chains (the Johor mainland, cut by the extract's edge), are left out."""
    if not path.exists():
        log(f"  ! {path.name} missing: land mask = official outline only (no OpenStreetMap coastline)")
        return None, {"used": False}
    rings, chains = coast_rings(path); out = np.zeros(official.shape, bool); cut = out.copy(); kept = left = left_cells = 0; offshore = []

    def edge_points(m):
        return np.argwhere(m & ~erode(m, 1)).astype(np.float32)
    eo, ef = edge_points(official), edge_points(foreign)

    def reach_m(ring, pts):                                                  # nearest distance from the ring's vertices to an outline
        if not len(pts):
            return math.inf
        q = np.array([grid.xy(*c)[::-1] for c in ring], np.float32) - 0.5
        return math.sqrt(min(float(((pts - v) ** 2).sum(1).min()) for v in q)) * grid.px_m
    for ring in rings:
        c = cells_inside(grid, {"type": "Polygon", "coordinates": [ring]})
        if c is None or not c[2].any():
            continue
        i, j, m = c; a = np.array(ring)
        if float((a[:-1, 0] * a[1:, 1] - a[1:, 0] * a[:-1, 1]).sum()) < 0:
            cut[i, j] |= m; continue
        n, mine, theirs = int(m.sum()), int((m & official[i, j]).sum()), int((m & foreign[i, j]).sum()); d = None
        if not mine and not theirs:
            d = reach_m(ring, eo)
        if mine > theirs or (d is not None and d <= OSM_SG_REACH_M and d < reach_m(ring, ef)):
            out[i, j] |= m; kept += 1
            if d is not None and n >= 100:
                offshore.append({"cells": n, "lon": round(float(a[:-1, 0].mean()), 4), "lat": round(float(a[:-1, 1].mean()), 4)})
        else:
            left += 1; left_cells += n
    out &= ~cut & ~foreign
    if chains:
        log(f"  osm coastline: {len(chains)} open chain(s) cut by the extract's edge left out: " + ", ".join(f"({c[0][0]:.3f},{c[0][1]:.3f})→({c[-1][0]:.3f},{c[-1][1]:.3f})" for c in chains))
    if (official & out).sum() < 0.9 * official.sum():
        log("  ! WARNING the OSM coastline covers less than 90 % of the official outline: is a ring broken?")
    return out, {"used": True, "file": path.relative_to(REPO).as_posix() if path.is_relative_to(REPO) else path.name, "rings_kept": kept, "rings_left_out_foreign": left, "ring_cells_left_out_foreign": left_cells,
                 "open_chains_left_out": len(chains), "outline_cells": int(out.sum()), "new_islands_over_100_cells": offshore}


def osm_water(grid: Grid, log, path: Path = WATER_OSM):
    """Cells inside OSM water polygons, or None when the file is missing."""
    if not path.exists():
        log(f"  ! {path.name} missing: water inside the OSM coastline can not be told from land"); return None
    m = np.zeros((grid.h, grid.w), bool)
    for f in json.loads(path.read_text())["features"]:
        p = f.get("properties") or {}
        if p.get("natural") == "water" or p.get("kind") in OSM_WATER_KINDS:
            c = cells_inside(grid, f.get("geometry"))
            if c:
                m[c[0], c[1]] |= c[2]
    return m


def land_mask_record(lw, raw, zones, grid: Grid):
    """terrain.json "land_mask": where the land outline comes from and how many cells each source gave, in all and per reclaimed zone."""
    rep, add, land = lw["report"], lw.get("osm_added"), lw["land"]
    if add is None:
        return {"sources": [rep["land_mask"]], "land_cells": rep["land_cells"]}

    def cnt(s):
        a, y = add[s], add[s] & (raw[s] < YOUNG_LAND_M)
        return {"official_cells": int((land[s] & ~a).sum()), "osm_added_cells": int(a.sum()), "osm_added_source_below_1m": int(y.sum())}
    every = (slice(None), slice(None))
    return {"sources": ["SLA National Map coastline + island polygons (data/twin/utilities/water_official.json)",
                        "OpenStreetMap natural=coastline (data/twin/nature/coastline.json), © OpenStreetMap contributors, ODbL 1.0"],
            "note": "The land outline mixes SLA National Map polygons and the OpenStreetMap coastline (union); OpenStreetMap water is taken out of the land OpenStreetMap adds, official rivers, canals, docks, marsh and sea basins out of all of it.",
            "land_cells": int(land.sum()), **cnt(every), "osm_water_cells_not_added": rep["osm"]["water_cells_not_added"], "osm": rep["osm"],
            "per_reclaimed_zone": {z["name"]: cnt(z["at"]) for z in zones}, "osm_added_largest_patches": top_patches(add, grid)}


def land_and_water(grid: Grid, water_json: Path, log):
    """Official polygons + OSM coastline → dict: land (Singapore outlines, official ∪ OSM, minus wet), wet (water that is never flattened), water (any
    official water), flat [(properties, cells)] for the still bodies, osm_added (land only OSM has), and a report. Falls back to the subzones when the
    official file is missing."""
    sub = rasterise_land(grid); wj = Path(water_json)
    if not wj.exists():
        log(f"  ! {wj} missing: land mask = URA subzones (planned reclamation included), no official water")
        no = np.zeros_like(sub)
        return {"land": sub, "wet": no, "water": no.copy(), "flat": [], "report": {"land_mask": "URA subzones (last resort)", "land_cells": int(sub.sum())}}
    land = np.zeros((grid.h, grid.w), bool); wet = land.copy(); water = land.copy(); flat = []; foreign = n_land = 0; johor = land.copy()
    doc = json.loads(wj.read_text())
    for f in doc["features"]:
        p = f.get("properties") or {}; k = p.get("kind")
        if k in LAND_KINDS and FOREIGN_LAND.search(p.get("name") or ""):
            foreign += 1; c = cells_inside(grid, f.get("geometry"))
            if c:
                johor[c[0], c[1]] |= c[2]
            continue
        if k not in LAND_KINDS | FLAT_KINDS | WET_KINDS | {"waterbody"}:
            continue
        c = cells_inside(grid, f.get("geometry"))
        if c is None:
            continue
        i, j, m = c
        if k in LAND_KINDS:
            land[i, j] |= m; n_land += 1; continue
        water[i, j] |= m
        if flattened(p):
            flat.append((p, c))
        elif k in WET_KINDS or TIDAL_NAME.search(p.get("name") or ""):
            wet[i, j] |= m
    for _, (i, j, m) in flat:
        wet[i, j] &= ~m
    rep = {"land_mask": "official coastline + island polygons", "source": doc.get("src"), "polygons": n_land, "foreign_outlines_left_out": foreign,
           "outline_cells": int(land.sum()), "subzones_cells": int(sub.sum()), "in_both": int((land & sub).sum()), "official_only": int((land & ~sub).sum()),
           "subzones_only": int((sub & ~land).sum()), "wet_cells_taken_out": int((land & wet).sum())}
    land &= ~wet; rep["official_land_cells"] = int(land.sum()); extra, rep["osm"] = osm_land(grid, land, johor, log); added = None
    if extra is not None:
        ow = osm_water(grid, log); added = extra & ~land & ~wet; n = int(added.sum())
        if ow is not None:
            added &= ~ow
        rep["land_mask"] = "official coastline + island polygons, union OpenStreetMap coastline"; rep["osm"]["water_cells_not_added"] = n - int(added.sum()); rep["osm"]["added_cells"] = int(added.sum())
        land |= added
    rep["land_cells"] = int(land.sum())
    log(f"  land mask: {rep}")
    return {"land": land, "wet": wet, "water": water, "flat": flat, "osm_added": added, "report": rep}


def find_unknown(raw, surface, land, covered):
    """→ (pits, sea_on_land, negative cells left as sea). Pits: source < 0 m on land, or (Johor, Batam, river beds: no land mask)
    not connected to the sea. Sea-on-land: land-mask cells ≤ 0.2 m in the source that no applied platform zone covers."""
    neg = raw < 0.0; _, inland = sea_split(surface, SEA_BLOCK)
    pits = neg & (land | inland)
    return pits, land & (raw <= SEA_ON_LAND_M) & ~pits & ~covered, int((neg & ~pits).sum())


def top_patches(mask, grid: Grid, n=5):
    """The n largest 8-connected patches of a mask: cells and mean position."""
    lab, sizes = label8(mask); out = []
    for k in np.argsort(-sizes)[:n]:
        ii, jj = np.nonzero(lab == k + 1)
        out.append({"cells": int(sizes[k]), "lon": round(float(grid.W + (jj.mean() + 0.5) / grid.w * (grid.E - grid.W)), 5), "lat": round(float(grid.N - (ii.mean() + 0.5) / grid.h * (grid.N - grid.S)), 5)})
    return out


def label8(mask):
    """8-connected labels (1 … n, 0 = outside) and the size per label, numpy only: union-find over the horizontal runs."""
    lab = np.zeros(mask.shape, np.int32); parent = []; runs = []; prev = []

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    last = -2
    for i in np.flatnonzero(mask.any(1)):
        d = np.diff(np.concatenate(([0], mask[i].view(np.int8), [0]))); cur = []; p = 0
        if i != last + 1:
            prev = []
        for a, b in zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()):       # run = [a, b)
            r = len(parent); parent.append(r); runs.append((i, a, b)); cur.append((a, b, r))
            while p < len(prev) and prev[p][1] < a:
                p += 1
            q = p
            while q < len(prev) and prev[q][0] <= b:
                parent[find(prev[q][2])] = find(r); q += 1
        prev = cur; last = i
    root = {}; sizes = []
    for r, (i, a, b) in enumerate(runs):
        k = root.setdefault(find(r), len(root))
        if k == len(sizes):
            sizes.append(0)
        lab[i, a:b] = k + 1; sizes[k] += b - a
    return lab, np.array(sizes, int)


def fill_unknown(h, raw, pits, sea_land, young, level, zone_boxes, land, neg_sea, grid, log):
    """Fill pits and sea-on-land cells from the known land around them: the sea and inland zero cells anchor nothing, and the walk does not cross
    them. Young cells inside a platform zone (still 0 here, the platform floor sets them next) anchor with that platform level, so new land that
    runs on past a zone's bbox does not drop to the floor at its edge. Patches without any land neighbour get the 0.5 m floor."""
    todo = pits | sea_land; known = ((h > 0.0) | young) & ~todo
    v, dist = onion_fill(np.where(young, level, h), known, ONION_MAX_ITER, domain=todo)
    got = todo & (dist > 0); valid = known | got; ii, jj = np.nonzero(got)
    if ii.size:                                                              # relaxation as in the pass, but the mean only counts valid cells
        r0, r1, c0, c1 = max(ii.min() - 1, 0), ii.max() + 2, max(jj.min() - 1, 0), jj.max() + 2
        sub, ok, g = v[r0:r1, c0:c1], valid[r0:r1, c0:c1].astype(np.float32), got[r0:r1, c0:c1]
        gi, gj = np.nonzero(g); vp = np.pad(np.where(ok > 0, sub, 0), 1).astype(np.float32); op = np.pad(ok, 1); offs = [(a, b) for a in (0, 1, 2) for b in (0, 1, 2)]
        cnt = sum(op[gi + a, gj + b] for a, b in offs)
        for _ in range(RELAX_ITERS):
            vp[gi + 1, gj + 1] = sum(vp[gi + a, gj + b] for a, b in offs) / cnt
        sub[gi, gj] = vp[gi + 1, gj + 1]
    out = h.copy(); out[got] = np.maximum(v[got], MIN_FILL_M); out[todo & ~got] = MIN_FILL_M

    def rng(m, a):
        return [round(float(a[m].min()), 2), round(float(np.median(a[m])), 2), round(float(a[m].max()), 2)] if m.any() else None
    rep = {"pit_cells": int(pits.sum()), "pits_in_land_mask": int((pits & land).sum()), "pit_deepest_before_m": round(float(raw[pits].min()), 2) if pits.any() else None,
           "pit_after_min_median_max_m": rng(pits, out), "negative_cells_left_as_sea": neg_sea,
           "sea_on_land_cells": int(sea_land.sum()), "sea_on_land_in_reclaimed_bbox": int((sea_land & zone_boxes).sum()), "sea_on_land_elsewhere": int((sea_land & ~zone_boxes).sum()),
           "sea_on_land_after_min_median_max_m": rng(sea_land, out), "without_land_neighbour_set_to_floor": int((todo & ~got).sum()), "left_to_platform_floor": int(young.sum()),
           "land_cells_0p2_to_0p5_m_still_0": int((land & (raw > SEA_ON_LAND_M) & (out <= 0) & ~young).sum()), "sea_on_land_largest_patches": top_patches(sea_land, grid)}
    log(f"  pit + sea-on-land fill: {rep}")
    return out.astype(np.float32), rep


def reclaim_end(text):
    """Last year a reclaimed_years text states: 9999 for 'onwards'; '1980s' = 1989; None without a year."""
    if re.search(r"onwards|ongoing|present", text or "", re.I):
        return 9999
    ys = [int(y) + (9 if s else 0) for y, s in re.findall(r"\b((?:19|20)\d\d)(s?)\b", text or "")]
    return max(ys) if ys else None


def bbox_slices(grid: Grid, bbox):
    """Row and column slices of the cells whose centre lies inside a lon/lat bbox."""
    w, s, e, n = bbox
    lon = grid.W + (np.arange(grid.w) + 0.5) / grid.w * (grid.E - grid.W); lat = grid.N - (np.arange(grid.h) + 0.5) / grid.h * (grid.N - grid.S)
    jj = np.flatnonzero((lon >= w) & (lon <= e)); ii = np.flatnonzero((lat >= s) & (lat <= n))
    return slice(int(ii[0]), int(ii[-1]) + 1), slice(int(jj[0]), int(jj[-1]) + 1)


def platform_zones(truth: Path, years, grid: Grid):
    """The truth file's reclaimed zones with slices, last year, applicability (finished after the source's first year) and platform level."""
    out = []
    for z in json.loads(truth.read_text())["reclaimed_zones"]:
        end = reclaim_end(z.get("reclaimed_years")); name = z["name"]
        if name in PLATFORM_OVERRIDE_M:
            lvl, why = PLATFORM_OVERRIDE_M[name], "override (polder)"
        elif z.get("min_platform_m") is not None:
            lvl, why = float(z["min_platform_m"]), "stated for the zone"
        else:
            lvl, why = (PLATFORM_PRE2011_M, "rule: before 2011") if end and end < 2011 else (PLATFORM_DEFAULT_M, "rule: from 2011")
        out.append({"name": name, "years": z.get("reclaimed_years"), "end": end, "applied": bool(years and end and end > years[0]), "level": lvl, "why": why, "at": bbox_slices(grid, z["bbox"])})
    return out


def platform_floor(h, raw, grid: Grid, land, infra, zones, log):
    """Raise land that is younger than the source (source value < 1 m) to the platform level of its zone; measured land is never touched."""
    out = h.copy(); rows = []; dy = 40075016.686 / 360.0 * (grid.N - grid.S) / grid.h; k = int(math.ceil(PLATFORM_REACH_M / min(dy, grid.px_m)))
    offs = [(a, b) for a in range(-k, k + 1) for b in range(-k, k + 1) if math.hypot(a * dy, b * grid.px_m) <= PLATFORM_REACH_M]
    for z in zones:
        row = {"zone": z["name"], "reclaimed_years": z["years"], "end_year": z["end"], "applied": z["applied"], "cells_raised": 0}; rows.append(row)
        if not z["applied"]:
            continue
        (si, sj), lvl = z["at"], z["level"]; i0, i1, j0, j1 = si.start, si.stop, sj.start, sj.stop
        pad = np.pad(infra, k)[i0:i1 + 2 * k, j0:j1 + 2 * k]; near = np.zeros((i1 - i0, j1 - j0), bool)
        for a, b in offs:
            near |= pad[k + a:k + a + i1 - i0, k + b:k + b + j1 - j0]
        sub, ld, src = out[si, sj], land[si, sj], raw[si, sj]
        up = ld & (src < YOUNG_LAND_M) & (sub < lvl); real = ld & (src >= YOUNG_LAND_M); lift = lvl - sub[up]; n_ld, n_near = int(ld.sum()), int((ld & near).sum())
        warn = n_ld > 3 * n_near
        row.update({"platform_m": lvl, "platform_from": z["why"], "land_cells": n_ld, "land_cells_within_100m_of_osm": n_near, "planned_outline_suspected": warn,
                    "cells_raised": int(up.sum()), "cells_skipped_source_ge_1m": int(real.sum()), "of_which_below_platform": int((real & (sub < lvl)).sum()),
                    "mean_lift_m": round(float(lift.mean()), 2) if lift.size else 0.0, "max_lift_m": round(float(lift.max()), 2) if lift.size else 0.0})
        sub[up] = lvl
        log(f"  platform floor: {z['name']} (to {z['end'] if z['end'] < 9999 else 'open'}) → {lvl:g} m ({z['why']}): raised {row['cells_raised']:,} of {n_ld:,} land cells; "
            f"{row['cells_skipped_source_ge_1m']:,} skipped (source ≥ {YOUNG_LAND_M:g} m, {row['of_which_below_platform']:,} of them below the platform)")
        if warn:
            log(f"  ! WARNING {z['name']}: {n_ld:,} land cells but only {n_near:,} within {PLATFORM_REACH_M:.0f} m of OSM roads / buildings: planned outline suspected (rule applied anyway)")
    log("  platform floor skipped (finished before the source years): " + ", ".join(f"{r['zone']} ({r['end_year']})" for r in rows if not r["applied"]))
    return out, rows


def flatten_water(h, grid: Grid, lw, log):
    """One level per still-water body = 10th percentile of the dry 1-cell ring, within [0, median before]. Polygons that overlap or touch
    (the SLA and URA versions of one reservoir, or its parts) are one body."""
    union = np.zeros(h.shape, bool)
    for _, (i, j, m) in lw["flat"]:
        union[i, j] |= m
    lab, sizes = label8(union); parent = list(range(sizes.size + 1)); feats = []

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for p, (i, j, m) in lw["flat"]:
        ls = np.unique(lab[i, j][m])
        if ls.size == 0:
            continue
        for l in ls[1:]:
            parent[find(int(l))] = find(int(ls[0]))
        feats.append((p, int(ls[0])))
    comp = np.array([find(x) for x in range(len(parent))], np.int32); lab = comp[lab]; groups = {}
    for p, l in feats:
        groups.setdefault(find(l), []).append(p)
    out = h.copy(); rows = []
    order = np.argsort(lab.ravel(), kind="stable"); srt = lab.ravel()[order]
    for l, ps in groups.items():
        idx = order[np.searchsorted(srt, l):np.searchsorted(srt, l, side="right")]; ii, jj = np.unravel_index(idx, h.shape)
        i0, i1, j0, j1 = max(ii.min() - 1, 0), min(ii.max() + 2, grid.h), max(jj.min() - 1, 0), min(jj.max() + 2, grid.w)
        me = lab[i0:i1, j0:j1] == l; ring = dilate(me, 1) & ~me & ~lw["water"][i0:i1, j0:j1]; rv = h[i0:i1, j0:j1][ring]; rv = rv[rv > 0]        # 0 = sea
        v = h[ii, jj]; med = float(np.median(v)); p10 = float(np.percentile(rv, WATER_PCT)) if rv.size else med
        lvl = float(min(max(p10, 0.0), med)); lvl = 0.0 if lvl < SEA_CLAMP else round(math.floor((lvl - OFFSET) / SCALE + 1e-4) * SCALE + OFFSET, 2)      # rounded down: never above the median
        out[ii, jj] = lvl
        by = sorted(ps, key=lambda p: -float(p["area_ha"])); names = list(dict.fromkeys(p["name"] for p in by if p.get("name")))
        good = [n for n in names if n.lower() not in ("pond", "lake", "reservoir")]
        rows.append({"name": (good or names or ["unnamed"])[0], "also": [n for n in names if n != (good or names)[0]], "kind": by[0]["kind"], "ids": [p["id"] for p in by], "cells": int(idx.size),
                     "median_before_m": round(med, 2), "stdev_before_m": round(float(v.std()), 2), "min_before_m": round(float(v.min()), 2), "max_before_m": round(float(v.max()), 2),
                     "ring_cells": int(rv.size), "ring_p10_m": round(p10, 2), "level_m": lvl, "held_at_median": bool(rv.size and p10 > med),
                     "lon": round(grid.W + (jj.mean() + 0.5) / grid.w * (grid.E - grid.W), 5), "lat": round(grid.N - (ii.mean() + 0.5) / grid.h * (grid.N - grid.S), 5)})
    rows.sort(key=lambda r: -r["cells"])
    must = re.compile(r"marina res|marina bay|jurong lake|pandan|bedok|macritchie|kranji", re.I)
    log(f"  water flattening: {len(rows)} bodies from {len(lw['flat'])} polygons, {int(union.sum()):,} cells")
    log("    name | kind | cells | median before | ring p10 | level after")
    for n, r in enumerate(rows):
        if n < 20 or any(must.search(x) for x in [r["name"], *r["also"]]):
            log(f"    {r['name']}{' + ' + ', '.join(r['also']) if r['also'] else ''} | {r['kind']} | {r['cells']:,} | {r['median_before_m']} | {r['ring_p10_m']} | {r['level_m']}")
    return out, {"bodies": len(rows), "polygons": len(lw["flat"]), "cells": int(union.sum()), "cells_raised": int((out > h + 1e-3).sum()), "cells_lowered": int((out < h - 1e-3).sum()), "per_body": rows}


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
    elif meta.get("model", MODEL_SURFACE) in (MODEL_BARE, MODEL_BARE_V2):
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


def load_npy(npy: Path, meta_path: Path, years, log):
    """A float32 (2560, 3584) surface on the twin grid + its meta.json → (surface, raw with NaN = 0, terrain.json fields)."""
    m = json.loads(meta_path.read_text()); a = np.load(npy, allow_pickle=False)
    g = m.get("grid") or {}
    if a.shape != (2560, 3584) or a.dtype != np.float32:
        log(f"[build_terrain] {npy}: {a.dtype} {a.shape}, need float32 (2560, 3584)"); sys.exit(2)
    if g.get("row0", "north") != "north":
        log(f"[build_terrain] {meta_path}: row0 must be north"); sys.exit(2)
    nan = np.isnan(a); n_nan = int(nan.sum()); raw = np.where(nan, 0.0, a).astype(np.float32)
    surface = raw.copy(); surface[surface < SEA_CLAMP] = 0.0
    cop = str(m.get("id", "")).startswith("copdem"); files = m.get("files") or []
    if years is None:                                                        # the meta files state the years only in their coverage note
        y = re.search(r"\b((?:19|20)\d\d)-((?:19|20)\d\d)\b", m.get("coverage_note") or ""); years = (int(y[1]), int(y[2])) if y else None
    meta = {"bbox": g.get("bbox") or [103.535156, 1.098565, 104.150391, 1.537901], "w": 3584, "h": 2560, "scale": SCALE, "offset": OFFSET, "bin": "heights.bin", "dtype": "uint16-le",
            "nodata": None, "projection": "equirectangular (rows linear in latitude)", "sea_clamp_m": SEA_CLAMP, "px_m": 19.1,
            "source": f"{m.get('name')} ({m.get('type')}, {m.get('producer')})", "source_id": m.get("id"), "source_version": m.get("version"),
            "source_url": files[0]["url"] if files else None, "attribution": SOURCE_ATTRIBUTION.get(m.get("id")) or "Terrain: " + str(m.get("attribution_text")),
            "licence": m.get("licence"), "licence_url": m.get("licence_url"), "licence_notice": COP_LIABILITY + "." if cop else m.get("attribution_text"),
            "vertical_datum": m.get("vertical_datum"), "source_years": f"{years[0]}-{years[1]}" if years else None,
            "source_files": [{k: f[k] for k in ("url", "bytes", "sha256", "note") if k in f} for f in files],
            "resampling": m.get("resampling"), "nan_cells_set_to_0": n_nan}
    log(f"[build_terrain] surface from {npy}: {meta['source']}; NaN → 0: {n_nan:,} cells; < 0 m: {int((raw < 0).sum()):,}; clamped to 0: {int(((raw < SEA_CLAMP) & (raw != 0)).sum()):,}")
    return surface, raw, meta, years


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
    ap.add_argument("--surface-npy", help="float32 (2560, 3584) surface on the twin grid, instead of the tiles")
    ap.add_argument("--source-meta", help="meta.json of --surface-npy (source, licence, datum, files)")
    ap.add_argument("--canopy-m", type=float, default=CANOPY_M, help="forest canopy offset in metres (default %(default)s)")
    ap.add_argument("--no-forest", action="store_true", help="skip the forest step")
    ap.add_argument("--footprint-dilate", type=int, metavar="N", help="plain 'footprints + N cells' clean-up instead of today's height-based building pass")
    ap.add_argument("--pit-fill", action="store_true", help="refill land cells that are below 0 m, or sea, in the source from the land around them")
    ap.add_argument("--platform-floor", metavar="TRUTH_JSON", help="raise land younger than the source (source value < 1 m) in the reclaimed zones to the platform level")
    ap.add_argument("--water-flatten", metavar="WATER_JSON", nargs="?", const=str(WATER_OFFICIAL), help="one level per reservoir, lake, pond and named waterbody (default file: data/twin/utilities/water_official.json)")
    ap.add_argument("--source-years", metavar="A-B", help="acquisition years of the surface (default: from the meta file)")
    ap.add_argument("--roads", default=str(REPO / "data/twin/roads"), help="road tiles folder (only for the planned-outline warning of --platform-floor)")
    ap.add_argument("--variant-name", help="name in the variant block (default: the --out folder name)")
    args = ap.parse_args()
    if bool(args.surface_npy) != bool(args.source_meta):
        ap.error("--surface-npy and --source-meta go together")
    if args.surface_npy and args.from_existing:
        ap.error("--surface-npy and --from-existing exclude each other")
    if args.footprint_dilate is not None and args.footprint_dilate < 0:
        ap.error("--footprint-dilate must be ≥ 0")
    years = None
    if args.source_years:
        y = re.fullmatch(r"(\d{4})-(\d{4})", args.source_years)
        if not y or y[1] > y[2]:
            ap.error("--source-years must be A-B, e.g. 2011-2015")
        years = (int(y[1]), int(y[2]))
    v2 = bool(args.surface_npy or args.no_forest or args.footprint_dilate is not None or args.pit_fill or args.platform_floor or args.water_flatten or args.canopy_m != CANOPY_M)
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    log = lambda s: print(s, flush=True)
    t0 = time.time()
    raw = None
    if args.from_existing:
        surface, meta = load_existing(out, log)
    elif args.surface_npy:
        if (out / "heights.bin").exists() and not args.force:
            log(f"[build_terrain] {out/'heights.bin'} exists: use --force to replace it"); sys.exit(2)
        surface, raw, meta, years = load_npy(Path(args.surface_npy), Path(args.source_meta), years, log)
    else:
        if (out / "heights.bin").exists() and (out / "terrain.json").exists() and not args.force:
            m = json.loads((out / "terrain.json").read_text())
            log(f"[build_terrain] exists: {m['w']}x{m['h']} px, bbox {m['bbox']}, model {m.get('model', MODEL_SURFACE)}, built {m.get('built')} — "
                f"use --force to rebuild, or --from-existing to run the bare-earth pass on it")
            return
        surface, meta = build_surface(args, out, log)
    grid = Grid(meta["bbox"], meta["w"], meta["h"])
    meta.update({"bin": "heights.bin", "dtype": "uint16-le", "scale": SCALE, "offset": OFFSET, "sea_clamp_m": SEA_CLAMP,
                 "attribution": meta["attribution"] if meta.get("source_id") else ATTRIBUTION})
    if v2 or meta.get("source_id"):
        return run_variant(args, out, surface, raw, meta, grid, years, log, t0)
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


def run_variant(args, out: Path, surface, raw, meta, grid: Grid, years, log, t0):
    """The configurable run: optional bare pass → pit + sea-on-land fill → platform floor → water flattening → sea clamp → checks → write (nothing is written when validate() refuses)."""
    if args.platform_floor and years is None:
        log("[build_terrain] --platform-floor needs --source-years A-B"); sys.exit(2)
    if args.pit_fill and raw is None:
        log("[build_terrain] --pit-fill needs --surface-npy: a stored surface has its values below 0.5 m already clamped to 0"); sys.exit(2)
    name = args.variant_name or out.resolve().name; canopy = None if args.no_forest else args.canopy_m
    lw = land_and_water(grid, Path(args.water_flatten or WATER_OFFICIAL), log) if args.pit_fill or args.platform_floor or args.water_flatten else None
    if args.water_flatten and not lw["flat"]:
        log(f"[build_terrain] --water-flatten: no water polygons in {args.water_flatten}"); sys.exit(2)
    land = lw["land"] if lw else None; src = surface if raw is None else raw
    zones = platform_zones(Path(args.platform_floor), years, grid) if args.platform_floor else []
    boxes = np.zeros(surface.shape, bool); covered = boxes.copy(); level = np.zeros(surface.shape, np.float32)   # every reclaimed bbox (for the report) · the applied ones, their level
    for z in zones or (platform_zones(TRUTH, years, grid) if args.pit_fill and TRUTH.exists() else []):
        boxes[z["at"]] = True
        if zones and z["applied"]:
            covered[z["at"]] = True; level[z["at"]] = np.maximum(level[z["at"]], z["level"])
    pits = unknown = None; keep = {}; checks = {}
    if lw:
        checks["land_mask"] = lw["report"]
        meta["land_mask"] = land_mask_record(lw, src, zones or (platform_zones(TRUTH, years, grid) if TRUTH.exists() else []), grid)
        log("  land mask, official + OSM: " + json.dumps(meta["land_mask"], ensure_ascii=False))
    if args.pit_fill:
        pits, sea_land, neg_sea = find_unknown(raw, surface, land, covered)
        young = covered & land & (surface <= 0) & ~pits; unknown = pits | sea_land | young
    if args.bare:
        h, info = bare_earth(surface, grid, Path(args.bld), Path(args.nature), log, probe=args.probe, canopy_m=args.canopy_m, forest=not args.no_forest,
                             footprint_dilate=args.footprint_dilate, pits=unknown, keep=keep)
        checks.update(info["checks"])
    else:
        h, info = surface.copy(), None
    if args.pit_fill:
        h, checks["pit_fill"] = fill_unknown(h, raw, pits, sea_land, young, level, boxes, land, neg_sea, grid, log)
    if args.platform_floor:
        foot = keep["foot"] if "foot" in keep else rasterise_buildings(grid, Path(args.bld), log)[0] > 0
        h, checks["platform_floor"] = platform_floor(h, src, grid, land, foot | rasterise_roads(grid, Path(args.roads), log), zones, log)
    if args.water_flatten:
        h, checks["water_flatten"] = flatten_water(h, grid, lw, log)
    h[h < SEA_CLAMP] = 0.0
    zones = [z for z in zones if z["applied"]]
    checks["raised_cells"] = int((h > surface + 1e-3).sum()); checks["nan_cells"] = int(np.isnan(h).sum())
    checks["cells_raised_from_sea_outside_land_mask"] = int(((h > 0) & (surface <= 0) & ~land & ~lw["water"] & ~(pits if pits is not None else False)).sum()) if lw else 0
    checks.update(legacy_checks(h, grid)); checks["probes"] = {k: round(grid.sample(h, *ll), 2) for k, ll in PROBES.items()}
    samples = {k: [round(grid.sample(surface, *ll), 1), round(grid.sample(h, *ll), 1)] for k, ll in SAMPLES.items()}
    fails = validate(samples, h); checks["limits_failed"] = fails
    rng = [round(float(h.min()), 1), round(float(h.max()), 1)]
    flags = {"surface_npy": Path(args.surface_npy).resolve().relative_to(REPO).as_posix() if args.surface_npy and Path(args.surface_npy).resolve().is_relative_to(REPO) else args.surface_npy and Path(args.surface_npy).name,
             "bare": args.bare, "forest": args.bare and not args.no_forest, "canopy_m": canopy if args.bare else None, "footprint_dilate": args.footprint_dilate, "pit_fill": args.pit_fill,
             "platform_floor": Path(args.platform_floor).name if args.platform_floor else None, "water_flatten": Path(args.water_flatten).name if args.water_flatten else None,
             "source_years": f"{years[0]}-{years[1]}" if years else None}
    variant = {"name": name, "base": meta.get("source_id") or meta.get("source"),
               "steps": variant_steps(args.bare, canopy, args.footprint_dilate, args.pit_fill, (years[0], len(zones)) if args.platform_floor else None, bool(args.water_flatten)), "flags": flags}
    secs = round(time.time() - t0, 1); refused = bool(fails) and args.bare      # a raw surface is a reference: its limits are reported, not enforced (as before)
    log("RESULT " + json.dumps({"variant": variant, "seconds": secs, "written": not refused, "samples_before_after": samples, "checks": checks, "height_range_m": rng}, ensure_ascii=False))
    if refused:
        log("[build_terrain] REFUSED to write: " + "; ".join(fails)); sys.exit(2)
    built = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    for k in ("bare", "checks", "note"):
        meta.pop(k, None)
    if info is not None:
        info["samples"] = samples; info["built"] = built; meta["bare"] = info
        note = ("BARE-EARTH ESTIMATE derived from " + str(meta["source"]) + " (kept as heights_surface.bin). An estimate, not a surveyed DTM. Steps: ")
    else:
        note = "SURFACE as published by " + str(meta["source"]) + ": buildings and tree canopy are still in it. Steps: "
    meta.update({"model": MODEL_BARE_V2 if args.bare else MODEL_SURFACE, "surface_bin": SURFACE_BIN, "variant": variant, "height_range_m": rng,
                 "surface_height_range_m": [round(float(surface.min()), 1), round(float(surface.max()), 1)], "samples": samples, "checks": checks,
                 "note": note + "; ".join(variant["steps"]) + ".", "built": built, "seconds": secs})
    write_bin(out / SURFACE_BIN, surface); write_bin(out / "heights.bin", h); write_json(out / "terrain.json", meta)
    log(f"[build_terrain] wrote {out/'heights.bin'} ({meta['model']}, variant {name}); {rng[0]}…{rng[1]} m; {secs:.0f}s")


if __name__ == "__main__":
    main()
