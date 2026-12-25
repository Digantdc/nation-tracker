#!/usr/bin/env python3
"""build_terrain.py — ground heights for the Singapore twin from AWS Terrain Tiles (Mapzen Terrarium PNGs).

Source : https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png   (AWS Open Data, keyless, no CORS)
         height_m = R*256 + G + B/256 - 32768 ; z=13 ≈ 19 m per pixel at the equator ; SRTM/GMTED-derived in this region.
         Terms (docs/twin/SOURCES_TWIN.md row 8b, https://github.com/tilezen/joerd/blob/master/docs/attribution.md):
         attribution required — "United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy of
         the U.S. Geological Survey." (+ "Mapzen" for the hosted service). Written into terrain.json → the page's strip.
Output : data/twin/terrain/heights.bin   uint16 little-endian, row-major, north row first; h_m = v*scale + offset
         data/twin/terrain/terrain.json  {bbox:[w,s,e,n], w, h, scale, offset, bin, source, attribution, ...}  (CONTRACT §3.10 + Additions)
         The grid is EQUIRECTANGULAR (rows evenly spaced in latitude): the Web-Mercator tile rows are re-sampled, so a
         consumer maps lon/lat → pixel linearly. Heights below 0.5 m are clamped to 0 (sea).
Raw tiles are cached in data/twin/raw/terrain/z{z}/ (≈7 MB) so re-runs are offline.

Usage: python3 pipeline/twin/build_terrain.py [--bbox 103.55,1.10,104.12,1.50] [--zoom 13] [--out data/twin/terrain] [--force]
"""
from __future__ import annotations
import argparse, io, json, math, os, sys, time, urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
UA = "sg-nation-tracker-twin/1.0 (terrain build; contact via repository)"
SCALE, OFFSET = 0.05, -50.0           # uint16 → metres: h = v*0.05 - 50  (range -50 … +3226 m)
SEA_CLAMP = 0.5                       # metres: anything lower is sea → 0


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bbox", default="103.55,1.10,104.12,1.50")
    ap.add_argument("--zoom", type=int, default=13)
    ap.add_argument("--out", default=str(REPO / "data/twin/terrain"))
    ap.add_argument("--cache", default=str(REPO / "data/twin/raw/terrain"))
    ap.add_argument("--force", action="store_true", help="rebuild even if heights.bin exists")
    args = ap.parse_args()
    w, s, e, n = (float(v) for v in args.bbox.split(","))
    z = args.zoom
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    cache = Path(args.cache) / f"z{z}"; cache.mkdir(parents=True, exist_ok=True)
    if (out / "heights.bin").exists() and (out / "terrain.json").exists() and not args.force:
        m = json.loads((out / "terrain.json").read_text())
        print(f"[build_terrain] exists: {m['w']}x{m['h']} px, bbox {m['bbox']}, built {m.get('built')} — use --force to rebuild")
        return
    t0 = time.time()
    x0, y1 = lonlat_to_tile(w, s, z); x1, y0 = lonlat_to_tile(e, n, z)
    tx0, tx1 = int(math.floor(x0)), int(math.floor(x1)); ty0, ty1 = int(math.floor(y0)), int(math.floor(y1))
    nx, ny = tx1 - tx0 + 1, ty1 - ty0 + 1
    print(f"[build_terrain] z{z} tiles x {tx0}..{tx1} y {ty0}..{ty1} = {nx}x{ny} = {nx*ny} tiles", flush=True)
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
        print(f"  … row {j+1}/{ny} ({fetched} fetched, {cached} cached) {time.time()-t0:.0f}s", flush=True)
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
    hmin, hmax = float(eq.min()), float(eq.max())
    q = np.clip(np.round((eq - OFFSET) / SCALE), 0, 65535).astype("<u2")
    tmp = out / "heights.bin.tmp"
    q.tofile(tmp); os.replace(tmp, out / "heights.bin")
    # Bukit Timah summit check (103.7764, 1.3547 ≈ 163.6 m) + a sea sample
    def sample(lon, lat):
        px = int((lon - W) / (E - W) * Wpx); py = int((N - lat) / (N - S) * H)
        return float(eq[min(max(py, 0), H - 1), min(max(px, 0), Wpx - 1)])
    checks = {"bukit_timah_summit_m": round(sample(103.7764, 1.3547), 1), "marina_bay_sea_m": round(sample(103.862, 1.279), 1),
              "changi_runway_m": round(sample(103.9915, 1.3644), 1), "pulau_tekong_m": round(sample(104.05, 1.41), 1)}
    meta = {"bbox": [round(W, 6), round(S, 6), round(E, 6), round(N, 6)], "w": int(Wpx), "h": int(H), "scale": SCALE, "offset": OFFSET,
            "bin": "heights.bin", "dtype": "uint16-le", "nodata": None, "projection": "equirectangular (rows linear in latitude; Mercator rows resampled)",
            "sea_clamp_m": SEA_CLAMP, "px_m": round(40075016.686 / (2 ** z * 256), 1), "zoom": z, "tiles": {"x": [tx0, tx1], "y": [ty0, ty1], "n": nx * ny},
            "height_range_m": [round(hmin, 1), round(hmax, 1)], "checks": checks,
            "note": "SRTM-derived SURFACE model: dense forest canopy and tall-building clusters read 10-30 m above the ground (Bukit Timah summit "
                    "surveyed 163.6 m reads ~179 m); reclaimed land near sea level is clamped to 0. Good enough for ground z of buildings; not a bare-earth DEM.",
            "source": f"AWS Terrain Tiles (Mapzen Terrarium, z{z})", "source_url": URL,
            "attribution": "Terrain: Mapzen / AWS Terrain Tiles — United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy of the U.S. Geological Survey.",
            "licence_url": "https://github.com/tilezen/joerd/blob/master/docs/attribution.md", "registry": "https://registry.opendata.aws/terrain-tiles/",
            "built": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seconds": round(time.time() - t0, 1)}
    tmp = out / "terrain.json.tmp"
    tmp.write_text(json.dumps(meta, indent=1)); os.replace(tmp, out / "terrain.json")
    print(f"[build_terrain] wrote {out/'heights.bin'} {q.nbytes/1e6:.1f} MB {Wpx}x{H} px; heights {hmin:.1f}…{hmax:.1f} m; checks {checks}; "
          f"{fetched} tiles fetched, {cached} cached; {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
