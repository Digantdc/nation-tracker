#!/usr/bin/env python3
"""Candidate terrain: Copernicus DEM GLO-30 Public (a SURFACE model) resampled onto the Singapore twin grid.

Run:  data/twin/raw/.venv_terrain/bin/python -I pipeline/twin/dev/terrain_fetch_copdem_glo30.py [--offline]
Raw tiles  -> data/twin/raw/terrain_candidates/copdem_glo30/   (+ downloads.json: url, bytes, sha256, utc)
Grid, meta -> data/twin/terrain/candidates/copdem_glo30/       (heights_f32.npy, meta.json)
No sea clamp, no bare-earth logic, no datum shift. Idempotent: a tile matching downloads.json is not fetched again.
"""
import argparse, hashlib, json, math, os, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import rasterio

ID = "copdem_glo30"
ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data/twin/raw/terrain_candidates" / ID
OUT = ROOT / "data/twin/terrain/candidates" / ID
BASE = "https://copernicus-dem-30m.s3.amazonaws.com"
TILES = [f"Copernicus_DSM_COG_10_N01_00_{e}_00_DEM" for e in ("E103", "E104")]   # west to east
MARGIN = 0.01
PROBES = {"bukit_timah": (103.7765, 1.3545), "raffles_place": (103.8514, 1.2840), "changi_runway": (103.9915, 1.3644),
          "marina_bay_water": (103.8600, 1.2820), "amk_ave3": (103.8480, 1.3700), "tuas_port": (103.6200, 1.2600)}


def utcnow():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_json(p, obj):
    t = p.with_suffix(".tmp"); t.write_text(json.dumps(obj, indent=1, ensure_ascii=False)); os.replace(t, p)


def fetch(offline):
    RAW.mkdir(parents=True, exist_ok=True)
    log = RAW / "downloads.json"
    known = {r["url"]: r for r in json.loads(log.read_text())} if log.exists() else {}
    recs = []
    for t in TILES:
        url, p = f"{BASE}/{t}/{t}.tif", RAW / f"{t}.tif"
        r = known.get(url)
        if not (r and p.exists() and sha256(p) == r["sha256"]):
            if offline:
                sys.exit(f"--offline: {p} is missing or does not match downloads.json")
            part = p.with_suffix(".part")
            subprocess.run(["curl", "--fail", "--location", "--retry", "3", "-sS", "-o", str(part), url], check=True)
            os.replace(part, p)
            r = {"url": url, "bytes": p.stat().st_size, "sha256": sha256(p), "utc": utcnow()}
            known[url] = r; write_json(log, list(known.values()))
        recs.append(r)
    return recs


def load_mosaic():
    """Both tiles side by side as float64 (NaN = nodata) with the GDAL transform of the west tile.

    The files are tagged AREA_OR_POINT=Point; GDAL has already moved the origin half a pixel, so in this transform
    the centre of source pixel (r, c) lies at (c + 0.5, r + 0.5), and that centre is the posted height."""
    arrs, info, first = [], [], None
    for t in TILES:
        with rasterio.open(RAW / f"{t}.tif") as ds:
            a = ds.read(1).astype(np.float64)
            if ds.nodata is not None:
                a[a == ds.nodata] = np.nan
            a[~np.isfinite(a) | (a < -500) | (a > 9000)] = np.nan
            info.append({"file": f"{t}.tif", "crs": str(ds.crs), "transform": list(ds.transform)[:6], "shape": list(ds.shape),
                         "nodata": ds.nodata, "area_or_point": ds.tags().get("AREA_OR_POINT"), "dtype": ds.dtypes[0]})
            if first is None:
                first = ds.transform
            else:
                exp_c = first.c + first.a * sum(x.shape[1] for x in arrs)
                assert abs(ds.transform.c - exp_c) < 1e-7 and abs(ds.transform.f - first.f) < 1e-9 \
                    and abs(ds.transform.a - first.a) < 1e-12 and abs(ds.transform.e - first.e) < 1e-12, "tiles do not abut"
            arrs.append(a)
    return np.hstack(arrs), first, info


def bilinear(src, tr, lon, lat):
    """lon (n,), lat (m,) -> (m, n). NaN if a contributing (non-zero weight) source pixel is NaN or outside."""
    H, W = src.shape
    px, py = (lon - tr.c) / tr.a - 0.5, (lat - tr.f) / tr.e - 0.5
    x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int)
    fx, fy = px - x0, (py - y0)[:, None]
    out = np.zeros((lat.size, lon.size))
    for dy, wy in ((0, 1 - fy), (1, fy)):
        for dx, wx in ((0, 1 - fx), (1, fx)):
            y, x = y0 + dy, x0 + dx
            v = src[np.ix_(np.clip(y, 0, H - 1), np.clip(x, 0, W - 1))]
            v[(y < 0) | (y >= H), :] = np.nan
            v[:, (x < 0) | (x >= W)] = np.nan
            w = wy * wx
            out += np.where(w == 0, 0.0, w * v)
    return out


def grid_sample(arr, bbox, lon, lat):
    """Same convention as Grid.sample in pipeline/twin/build_terrain.py: pixel centres, edge-clamped."""
    W, S, E, N = bbox; h, w = arr.shape
    px, py = (lon - W) / (E - W) * w - 0.5, (N - lat) / (N - S) * h - 0.5
    x0, y0 = math.floor(px), math.floor(py); fx, fy = px - x0, py - y0
    at = lambda y, x: float(arr[min(max(y, 0), h - 1), min(max(x, 0), w - 1)])
    return (at(y0, x0) * (1 - fx) + at(y0, x0 + 1) * fx) * (1 - fy) + (at(y0 + 1, x0) * (1 - fx) + at(y0 + 1, x0 + 1) * fx) * fy


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true")
    files = fetch(ap.parse_args().offline)
    T = json.loads((ROOT / "data/twin/terrain/terrain.json").read_text())
    bbox, w, h = T["bbox"], T["w"], T["h"]
    assert (h, w) == (2560, 3584)
    W, S, E, N = bbox
    src, tr, info = load_mosaic()
    sW, sN = tr.c, tr.f; sE, sS = sW + tr.a * src.shape[1], sN + tr.e * src.shape[0]
    assert sW <= W - MARGIN and sE >= E + MARGIN and sN >= N + MARGIN and sS <= S - MARGIN, "source does not cover bbox"

    lon = W + (np.arange(w) + 0.5) * (E - W) / w          # Grid: pixel j covers [j, j+1), value at the centre
    lat = N - (np.arange(h) + 0.5) * (N - S) / h
    g = bilinear(src, tr, lon, lat).astype(np.float32)

    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "heights_f32.tmp"
    with open(tmp, "wb") as f:
        np.save(f, g)
    os.replace(tmp, OUT / "heights_f32.npy")

    probes = {k: round(grid_sample(g, bbox, *p), 2) for k, p in PROBES.items()}
    direct = {k: round(float(bilinear(src, tr, np.array([p[0]]), np.array([p[1]]))[0, 0]), 2) for k, p in PROBES.items()}
    stats = {"min_m": round(float(np.nanmin(g)), 2), "max_m": round(float(np.nanmax(g)), 2),
             "nan_pct_raw": round(float(np.isnan(g).mean() * 100), 4), "exact_zero_pct": round(float((g == 0).mean() * 100), 2),
             "land_proxy": "no land proxy (data/twin/subzones and data/twin/areas are absent)"}
    write_json(OUT / "meta.json", {
        "id": ID, "name": "Copernicus DEM GLO-30 Public", "version": "GLO-30 Public (bucket objects dated 2022-05-09)",
        "producer": "ESA / Airbus / DLR", "type": "DSM", "licence": "Copernicus WorldDEM-30 licence (COP-DEM-GLO-30-F, free and open)",
        "licence_url": "https://dataspace.copernicus.eu/sites/default/files/media/files/2025-06/copernicus_contributing_mission_data_access_v2_cop_dem_licenses.pdf",
        "attribution_text": "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 "
                            "provided under COPERNICUS by the European Union and ESA; all rights reserved. The organisations in charge of the "
                            "Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.",
        "vertical_datum": "EGM2008 (EPSG:3855)", "native_res_m": 30, "files": files, "source_rasters": info,
        "resampling": "bilinear between source pixel centres, evaluated at twin pixel centres (class Grid, build_terrain.py)",
        "nodata_rule": "source declares no nodata value; non-finite, < -500 m, > 9000 m and out-of-coverage become NaN. "
                       "Sea is a real 0-ish height in the source and is kept, not NaN.",
        "coverage_note": "Tiles N01E103 + N01E104 cover the whole twin bbox plus 0.01 degree. Surface model: includes buildings and canopy; "
                         "acquired 2011-2015, so later reclamation is absent.",
        "grid": {"bbox": bbox, "w": w, "h": h, "dtype": "float32", "row0": "north"},
        "probes_m": probes, "probes_direct_from_source_m": direct, "stats": stats,
        "built_utc": utcnow(), "built_by": str(Path(__file__).resolve().relative_to(ROOT))})
    print(json.dumps({"probes": probes, "direct": direct, "stats": stats, "files": files, "src": info}, indent=1))


if __name__ == "__main__":
    main()
