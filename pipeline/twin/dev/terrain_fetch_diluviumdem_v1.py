#!/usr/bin/env python3
"""DiluviumDEM 1.0 -> Singapore twin grid (candidate terrain; nothing served reads this).

  "<repo>/data/twin/raw/.venv_terrain/bin/python" -I pipeline/twin/dev/terrain_fetch_diluviumdem_v1.py [--offline]

Range-reads only the two 1-degree members it needs from the 526 MB Zenodo archive, checks size + CRC-32, then samples
them bilinearly at the twin pixel centres (class Grid of build_terrain.py: centre = j + 0.5, i + 0.5). Any NaN among the
four source cells with non-zero weight gives NaN. No sea clamp, no bare-earth logic, no datum shift.

Registration: the GeoTIFF tags place every value half a source pixel too far north-west. Compared with Copernicus GLO-30
(the parent product), the water mask matches cell for cell (0 mismatches in ~1.3 M cells on E103 and ~0.8 M on E104)
only when value [i, j] sits at left + (j + 1) px, top - (i + 1) px, instead of the declared + 0.5 px. SHIFT_PX applies it.
"""
import argparse, datetime, hashlib, json, os, struct, subprocess, zlib
from pathlib import Path

import numpy as np
import rasterio

REPO = Path(__file__).resolve().parents[3]
CID = "diluviumdem_v1"
RAW = REPO / "data/twin/raw/terrain_candidates" / CID
OUT = REPO / "data/twin/terrain/candidates" / CID
URL = "https://zenodo.org/api/records/8384665/files/N00E100.zip/content"
# name, local-header offset, compressed size, size, crc32 (read from the archive's central directory)
MEMBERS = [("DiluviumDEM_N01_00_E103_00.tif", 260243655, 29745238, 31317400, 0xC50B1C9F),
           ("DiluviumDEM_N01_00_E104_00.tif", 289988953, 11860607, 12607866, 0xF6273F98)]
PX = 1 / 3600
SHIFT_PX = 0.5          # east and south, in source pixels
PROBES = {"bukit_timah": (103.7765, 1.3545), "raffles_place": (103.8514, 1.2840), "changi_runway": (103.9915, 1.3644),
          "marina_bay_water": (103.8600, 1.2820), "amk_ave3": (103.8480, 1.3700), "tuas_port": (103.6200, 1.2600)}


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(offline):
    """Raw tiles + provenance (files.json). A tile already on disk with the right size and CRC is reused."""
    RAW.mkdir(parents=True, exist_ok=True)
    fj = RAW / "files.json"
    old = {f["file"]: f for f in json.loads(fj.read_text())} if fj.exists() else {}
    recs = []
    for name, off, csize, size, crc in MEMBERS:
        p = RAW / name
        if p.exists() and name in old and p.stat().st_size == size and zlib.crc32(p.read_bytes()) == crc:
            recs.append(old[name]); continue
        if offline:
            raise SystemExit(f"--offline but {p} is missing, unrecorded or damaged")
        end = off + 30 + 1024 + csize
        b = subprocess.run(["curl", "-sS", "--fail", "--location", "--retry", "3", "-r", f"{off}-{end}", URL],
                           check=True, capture_output=True).stdout
        if b[:4] != b"PK\x03\x04" or len(b) != end - off + 1:
            raise SystemExit(f"{name}: unexpected range reply ({len(b)} bytes)")
        n, x = struct.unpack("<HH", b[26:30])
        if b[30:30 + n].decode() != name:
            raise SystemExit(f"archive layout changed: {b[30:30 + n]!r}")
        d = zlib.decompress(b[30 + n + x:30 + n + x + csize], -15)
        if len(d) != size or zlib.crc32(d) != crc:
            raise SystemExit(f"{name}: size or CRC mismatch")
        tmp = p.with_suffix(".tmp"); tmp.write_bytes(d); os.replace(tmp, p)
        recs.append({"file": name, "url": URL, "zip_member": name, "http_range": f"bytes={off}-{end}", "transferred_bytes": len(b),
                     "bytes": size, "sha256": hashlib.sha256(d).hexdigest(), "utc": utc()})
        fj.write_text(json.dumps(recs, indent=1))
    fj.write_text(json.dumps(recs, indent=1))
    return recs


def mosaic(west, south, east, north):
    """Both tiles on their shared 1/3600-degree lattice. Returns array, declared left, declared top."""
    c0, r0 = int(np.floor(west / PX)), int(np.floor(-north / PX))
    W, H = int(np.ceil(east / PX)) - c0, int(np.ceil(-south / PX)) - r0
    m = np.full((H, W), np.nan, "f8")
    for name, *_ in MEMBERS:
        with rasterio.open(RAW / name) as s:
            t = s.transform
            assert s.crs.to_epsg() == 4326 and abs(t.a - PX) < 1e-12 and abs(t.e + PX) < 1e-12
            fc, fr = t.c / PX - c0, -t.f / PX - r0
            oc, orow = round(fc), round(fr)
            assert abs(fc - oc) < 1e-3 and abs(fr - orow) < 1e-3
            a = s.read(1).astype("f8")
        r1, r2, c1, c2 = max(orow, 0), min(orow + a.shape[0], H), max(oc, 0), min(oc + a.shape[1], W)
        part, dst = a[r1 - orow:r2 - orow, c1 - oc:c2 - oc], m[r1:r2, c1:c2]
        both = np.isfinite(part) & np.isfinite(dst)
        assert np.array_equal(part[both], dst[both]), "tiles disagree where they overlap"
        dst[:] = np.where(np.isfinite(dst), dst, part)
    return m, c0 * PX, -r0 * PX


def bilinear(m, fx, fy):
    """Sample at fractional indices (0 = centre of first cell). NaN if any contributing cell is NaN or outside."""
    H, W = m.shape
    x0, y0 = np.floor(fx).astype(int), np.floor(fy).astype(int)
    tx, ty = fx - x0, fy - y0
    out = np.zeros(np.broadcast(fx, fy).shape)
    for dy, wy in ((0, 1 - ty), (1, ty)):
        for dx, wx in ((0, 1 - tx), (1, tx)):
            y, x, w = y0 + dy, x0 + dx, wy * wx
            ok = (y >= 0) & (y < H) & (x >= 0) & (x < W)
            v = np.where(ok, m[np.clip(y, 0, H - 1), np.clip(x, 0, W - 1)], np.nan)
            out += np.where(w > 1e-9, w * v, 0.0)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true")
    files = fetch(ap.parse_args().offline)
    t = json.loads((REPO / "data/twin/terrain/terrain.json").read_text())
    (W, S, E, N), w, h = t["bbox"], t["w"], t["h"]
    assert (h, w) == (2560, 3584)
    m, left, top = mosaic(W - .01, S - .01, E + .01, N + .01)

    def src(lon, lat):
        return bilinear(m, (lon - left) / PX - 0.5 - SHIFT_PX, (top - lat) / PX - 0.5 - SHIFT_PX)
    lon = W + (np.arange(w) + .5) * (E - W) / w
    lat = N - (np.arange(h) + .5) * (N - S) / h
    g = np.vstack([src(lon[None, :], la[:, None]) for la in np.array_split(lat, 16)]).astype("<f4")
    assert g.shape == (h, w)
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "heights_f32.tmp.npy"; np.save(tmp, g); os.replace(tmp, OUT / "heights_f32.npy")

    val = lambda v: round(float(v), 2) if np.isfinite(v) else None
    # probes on the finished grid, same formula as Grid.sample; and straight from the source as a cross-check
    grid = {k: val(bilinear(g.astype("f8"), np.array([(x - W) / (E - W) * w - .5]), np.array([(N - y) / (N - S) * h - .5]))[0])
            for k, (x, y) in PROBES.items()}
    direct = {k: val(src(np.array([x]), np.array([y]))[0]) for k, (x, y) in PROBES.items()}
    surf = np.fromfile(REPO / "data/twin/terrain/heights_surface.bin", "<u2").reshape(h, w) * .05 - 50
    nan, fin = np.isnan(g), g[np.isfinite(g)]
    stats = {"min_m": val(fin.min()), "max_m": val(fin.max()), "nan_pct_whole_grid": round(100 * nan.mean(), 4), "nan_pct_land": None,
             "land_proxy": "no land proxy (no data/twin/subzones or data/twin/areas)",
             "nan_pct_where_current_surface_gt_2m": round(100 * nan[surf > 2].mean(), 4),
             "exact_zero_pct_whole_grid": round(100 * float((g == 0).mean()), 2), "cells_below_minus5m": int((fin < -5).sum())}
    meta = {
        "id": CID, "name": "DiluviumDEM", "version": "1.0", "producer": "Woodwell Climate Research Center (Dusseau et al.)",
        "type": "coastal-DTM", "licence": "CC BY 4.0", "licence_url": "https://zenodo.org/records/8384665",
        "attribution_text": "DiluviumDEM, Dusseau, Zobel & Schwalm (2023), doi:10.5281/zenodo.8384665, CC BY 4.0; produced using "
                            "Copernicus WorldDEM-30 (c) DLR e.V. 2010-2014 and (c) Airbus Defence and Space GmbH 2014-2018 provided "
                            "under COPERNICUS by the European Union and ESA; all rights reserved.",
        "vertical_datum": "EGM2008 (inherited from Copernicus GLO-30 per the candidate record; not stated in the file; no shift applied)",
        "native_res_m": 30, "files": files,
        "resampling": "bilinear at twin pixel centres; source is pixel-is-area by tag, but registered +0.5 source pixel east and south "
                      "of its tags, because its water mask matches Copernicus GLO-30 cell for cell only there",
        "registration_shift_source_px": {"east": SHIFT_PX, "south": SHIFT_PX},
        "nodata_rule": "file declares no nodata; NaN in the file (ground at 80 m or higher in the parent DEM) stays NaN; any NaN among the "
                       "contributing cells gives NaN; exact 0.0 is the parent's water value and is kept as 0, not turned into NaN",
        "coverage_note": "Tiles N01E103 + N01E104 cover the whole twin box. Hills at 80 m or higher (Bukit Timah) are NaN. "
                         "Low outliers present in the source are kept.",
        "shape": [h, w], "bbox": [W, S, E, N], "probes_grid_m": grid, "probes_source_m": direct, "stats": stats,
        "built_utc": utc(), "built_by": str(Path(__file__).resolve())}
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps({"probes_grid": grid, "probes_source": direct, "stats": stats, "files": files}, indent=1))


if __name__ == "__main__":
    main()
