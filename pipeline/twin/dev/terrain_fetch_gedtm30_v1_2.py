#!/usr/bin/env python3
"""GEDTM30 v1.2 (OpenGeoHub, CC BY 4.0) -> Singapore twin grid. Candidate only: nothing here is served.

  <venv>/bin/python -I pipeline/twin/dev/terrain_fetch_gedtm30_v1_2.py [--offline] [--force]

Reads the bbox window (+0.01 deg) of the global COGs, saves it as GeoTIFFs (raw/terrain_candidates/<id>/), then samples
the terrain layer bilinearly at the twin's pixel CENTRES (build_terrain.Grid convention).
--offline: use the saved windows only.  --force: read the windows again.

SCALE: the COGs carry an embedded scale tag of 0.1, left over from v1.1. The stored Float32 values are already metres
(publisher's cog_list.csv: scale 1, metre; Bukit Timah reads 162 raw), so the tag is deliberately NOT applied.
"""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_bounds as grid_transform
from rasterio.windows import Window, from_bounds

ID = "gedtm30_v1_2"
ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data/twin/raw/terrain_candidates" / ID
OUT = ROOT / "data/twin/terrain/candidates" / ID
SUBZONES = ROOT / "data/geo/subzones.geojson"
URL = "https://s3.opengeohub.org/global/dtm/v1.2/gedtm_%s_30m_s_20060101_20151231_go_epsg.4326.3855_v1.2.tif"
LAYERS = {"rf_m": "terrain height, m", "rf_std": "prediction standard deviation, m", "mask_c": "global/local model mask"}
MARGIN = 0.01
PROBES = {"bukit_timah": (103.7765, 1.3545), "raffles_place": (103.8514, 1.2840), "changi_runway": (103.9915, 1.3644),
          "marina_bay_water": (103.8600, 1.2820), "amk_ave3": (103.8480, 1.3700), "tuas_port": (103.6200, 1.2600)}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(p, obj):
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False))
    os.replace(tmp, p)


def fetch(layer, bbox, offline, force):
    """Save the source window untouched (values, nodata, pixel edges); return its provenance record."""
    dst = RAW / f"{layer}_window.tif"
    side = dst.with_suffix(".json")
    if dst.exists() and side.exists() and not force:
        rec = json.loads(side.read_text())
        if hashlib.sha256(dst.read_bytes()).hexdigest() != rec["sha256"]:
            raise SystemExit(f"{dst} does not match its recorded sha256")
        return rec
    if offline:
        raise SystemExit(f"--offline: {dst} or its record is missing")
    W, S, E, N = bbox
    url = URL % layer
    with rasterio.open("/vsicurl/" + url) as src:
        w = from_bounds(W - MARGIN, S - MARGIN, E + MARGIN, N + MARGIN, src.transform)
        c0, r0 = int(np.floor(w.col_off)), int(np.floor(w.row_off))
        c1, r1 = int(np.ceil(w.col_off + w.width)), int(np.ceil(w.row_off + w.height))
        win = Window(c0, r0, c1 - c0, r1 - r0)
        a = src.read(1, window=win, boundless=True, fill_value=src.nodata)
        prof = dict(driver="GTiff", dtype=src.dtypes[0], nodata=src.nodata, width=win.width, height=win.height, count=1,
                    crs=src.crs, transform=src.window_transform(win), compress="deflate", tiled=True)
        info = dict(source_window=[c0, r0, win.width, win.height], source_scale_tag=src.scales[0], source_tags=src.tags())
    tmp = dst.with_name(dst.stem + ".tmp.tif")
    with rasterio.open(tmp, "w", **prof) as d:
        d.write(a, 1)
    os.replace(tmp, dst)
    b = dst.read_bytes()
    rec = dict(url=url, file=str(dst.relative_to(ROOT)), layer=LAYERS[layer], bytes=len(b),
               sha256=hashlib.sha256(b).hexdigest(), utc=now(),
               note="bytes and sha256 are of the saved window, not of the global source file", **info)
    write_json(side, rec)
    return rec


def bilinear(a, px, py):
    """Bilinear at source pixel centres (px, py = centre-based indices); NaN if any contributing cell is NaN or outside."""
    h, w = a.shape
    x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int)
    fx, fy = px - x0, py - y0
    out = np.zeros(np.broadcast(px, py).shape)
    for dy, wy in ((0, 1 - fy), (1, fy)):
        for dx, wx in ((0, 1 - fx), (1, fx)):
            yy, xx = y0 + dy, x0 + dx
            ok = (yy >= 0) & (yy < h) & (xx >= 0) & (xx < w)
            v = np.where(ok, a[np.clip(yy, 0, h - 1), np.clip(xx, 0, w - 1)], np.nan)
            wt = wy * wx
            out += np.where(wt > 0, v * wt, 0.0)          # a zero-weight neighbour cannot spread its NaN
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if args.offline and args.force:
        ap.error("--offline and --force exclude each other")
    T = json.loads((ROOT / "data/twin/terrain/terrain.json").read_text())
    W, S, E, N = T["bbox"]
    w, h = T["w"], T["h"]
    assert (w, h) == (3584, 2560), "twin grid changed"
    RAW.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    files = [fetch(k, T["bbox"], args.offline, args.force) for k in LAYERS]

    with rasterio.open(RAW / "rf_m_window.tif") as s:
        src, t, nd = s.read(1).astype(np.float64), s.transform, s.nodata
    src[~np.isfinite(src) | (src >= nd * 0.99) | (np.abs(src) > 9000)] = np.nan

    def at(lon, lat):                                     # source is pixel-is-area: centre of cell j sits at j + 0.5
        return bilinear(src, (lon - t.c) / t.a - 0.5, (lat - t.f) / t.e - 0.5)

    lon = W + (np.arange(w) + 0.5) * (E - W) / w          # Grid: pixel j covers [j, j+1), value at its centre
    lat = N - (np.arange(h) + 0.5) * (N - S) / h
    g = np.empty((h, w), np.float32)
    for i in range(0, h, 256):
        g[i:i + 256] = at(lon[None, :], lat[i:i + 256, None])
    tmp = OUT / "heights_f32.tmp.npy"
    np.save(tmp, g)
    os.replace(tmp, OUT / "heights_f32.npy")

    probes = {}
    for k, (x, y) in PROBES.items():
        v = float(at(np.array(x), np.array(y)))
        probes[k] = None if np.isnan(v) else round(v, 2)
    nan = np.isnan(g)
    stats = dict(min_m=round(float(np.nanmin(g)), 2), max_m=round(float(np.nanmax(g)), 2),
                 nan_pct_grid=round(float(nan.mean() * 100), 3), nodata_land_pct=None, land_proxy="no land proxy")
    if SUBZONES.exists():
        gj = json.loads(SUBZONES.read_text())
        land = rasterize([f["geometry"] for f in gj["features"] if f.get("geometry")], out_shape=(h, w),
                         transform=grid_transform(W, S, E, N, w, h)).astype(bool)
        stats.update(nodata_land_pct=round(float(nan[land].mean() * 100), 3), land_proxy_cells=int(land.sum()),
                     land_proxy="union of data/geo/subzones.geojson (Singapore only)")
    write_json(OUT / "meta.json", dict(
        id=ID, name="GEDTM30 v1.2", version="1.2", producer="OpenGeoHub / OpenLandMap", type="DTM", licence="CC BY 4.0",
        licence_url="https://zenodo.org/records/18887460",
        attribution_text="GEDTM30 v1.2, OpenGeoHub (Ho et al.), doi:10.5281/zenodo.18887460, CC BY 4.0. Also show the "
                         "Copernicus WorldDEM-30 notice (assumed upstream input).",
        vertical_datum="EGM2008 height (EPSG:3855), from the source file's VERTICAL_DATUM tag; no datum shift applied",
        native_res_m=30, files=files,
        resampling="bilinear between source pixel centres (pixel-is-area), sampled at twin pixel centres "
                   "(build_terrain.Grid: lon = W + (j+0.5)*dlon, lat = N - (i+0.5)*dlat)",
        nodata_rule="source nodata 3.4028235e38 and out-of-coverage -> NaN; a cell is NaN if any source pixel with "
                    "non-zero weight is NaN; no sea clamp, no bare-earth logic",
        scale_rule="stored values used as metres; the embedded scale tag 0.1 is stale and not applied (publisher's "
                   "cog_list.csv says scale 1, metre)",
        coverage_note="Window covers the twin bbox plus 0.01 deg; model period 2006-2015, so later reclamation is not reliable. "
                      "Publisher's disclaimer: 'Use for testing purposes only.'",
        probes=probes, stats=stats, shape=[h, w], dtype="float32",
        built_utc=now(), built_by="pipeline/twin/dev/terrain_fetch_gedtm30_v1_2.py"))
    print(json.dumps(dict(probes=probes, stats=stats, files=files), indent=1))


if __name__ == "__main__":
    main()
