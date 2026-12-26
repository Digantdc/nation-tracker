#!/usr/bin/env python3
"""DeltaDTM v1.1 (CC BY 4.0) -> twin grid. Reads only two 1x1 degree tiles (and their masks) out of the big zips by HTTP range.

Run:  data/twin/raw/.venv_terrain/bin/python -I pipeline/twin/dev/terrain_fetch_deltadtm_v1_1.py [--offline]
Raw:  data/twin/raw/terrain_candidates/deltadtm_v1_1/     Out: data/twin/terrain/candidates/deltadtm_v1_1/{heights_f32.npy,meta.json}
TRAP: the source writes every height above 30 m as exactly 30.0 (not as nodata). Those pixels are "30 m or more", not heights, so they become NaN here.
Existing raw files are reused when size and CRC-32 match the zip's central directory (values pinned below).
"""
import datetime, hashlib, json, pathlib, struct, subprocess, sys, zlib

import numpy as np
import rasterio
from rasterio.features import rasterize
from rasterio.transform import from_bounds

ID = "deltadtm_v1_1"
ROOT = pathlib.Path(__file__).resolve().parents[3]
RAW = ROOT / "data/twin/raw/terrain_candidates" / ID
OUT = ROOT / "data/twin/terrain/candidates" / ID
BASE = "https://data.4tu.nl/file/1da2e70f-6c4d-4b03-86bd-b53e789cc629/"
ASIA, MASK = BASE + "672eba4c-1334-44c6-8119-8879ded25912", BASE + "bfe0fbc1-fdf3-40d0-a62c-adc58bfd9478"
# (local name, archive url, archive name, member, local-header offset, bytes, crc32): all members are STORED (uncompressed) in the zips
MEMBERS = [
    ("DeltaDTM_v1_1_N01E103.tif", ASIA, "Asia.zip", "DeltaDTM_v1_1_N01E103.tif", 2388027113, 21839978, 0xE025BD93),
    ("DeltaDTM_v1_1_N01E104.tif", ASIA, "Asia.zip", "DeltaDTM_v1_1_N01E104.tif", 2377641477, 10385553, 0xB91D06E4),
    ("mask_N01E103.tif", MASK, "mask_tiles.zip", "masks/DeltaDTM_v1_1_N01E103.tif", 3475841, 162677, 0x69C869EB),
    ("mask_N01E104.tif", MASK, "mask_tiles.zip", "masks/DeltaDTM_v1_1_N01E104.tif", 3638607, 92030, 0xBE208B45),
]
CAP = 30.0
PROBES = {"bukit_timah": (103.7765, 1.3545), "raffles_place": (103.8514, 1.2840), "changi_runway": (103.9915, 1.3644),
          "marina_bay_water": (103.8600, 1.2820), "amk_ave3": (103.8480, 1.3700), "tuas_port": (103.6200, 1.2600)}


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(offline):
    RAW.mkdir(parents=True, exist_ok=True)
    log = RAW / "downloads.json"
    old = {r["file"]: r for r in json.loads(log.read_text())} if log.exists() else {}
    recs = []
    for name, url, arch, member, off, size, crc in MEMBERS:
        p = RAW / name
        if not (p.exists() and name in old and p.stat().st_size == size and zlib.crc32(p.read_bytes()) == crc):
            if offline:
                raise SystemExit(f"--offline but {p} is missing or damaged")
            a, b = off, off + 30 + 1024 + size - 1                            # local header + name/extra allowance + data
            d = subprocess.run(["curl", "-sS", "--fail", "--location", "--retry", "3", "--max-filesize", str(b - a + 1), "-r", f"{a}-{b}", url],
                               capture_output=True, check=True).stdout
            sig, method, nlen, xlen = d[:4], struct.unpack("<H", d[8:10])[0], *struct.unpack("<HH", d[26:30])
            body = d[30 + nlen + xlen:][:size]
            if sig != b"PK\x03\x04" or method != 0 or d[30:30 + nlen].decode() != member or len(body) != size or zlib.crc32(body) != crc:
                raise SystemExit(f"{member}: the byte range does not hold the expected zip member")
            tmp = p.with_suffix(".part"); tmp.write_bytes(body); tmp.replace(p)
            old[name] = {"file": name, "url": url, "archive": arch, "member": member, "http_range": f"{a}-{b}", "bytes": size,
                         "sha256": hashlib.sha256(body).hexdigest(), "utc": now()}
        r = old[name]
        if hashlib.sha256(p.read_bytes()).hexdigest() != r["sha256"]:
            raise SystemExit(f"{p}: sha256 differs from downloads.json")
        recs.append(r)
    log.write_text(json.dumps(recs, indent=1))
    return recs


def mosaic(prefix, fill):
    """The E103 and E104 tiles side by side; returns array, lon/lat of the CENTRE of pixel (0,0), pixel steps, tags."""
    parts, info = [], []
    for e in (103, 104):
        with rasterio.open(RAW / f"{prefix}N01E{e}.tif") as ds:
            t = ds.transform; tags = ds.tags()
            assert ds.crs is not None and ds.crs.is_geographic and t.b == t.d == 0, "unexpected georeferencing"
            parts.append(ds.read(1))
            # GDAL's transform always refers to the pixel's outer corner; for PixelIsPoint files it has already applied the half-pixel shift.
            info.append(dict(x0=t.c, y0=t.f, dx=t.a, dy=t.e, nodata=ds.nodata, crs=ds.crs.to_string(), aop=tags.get("AREA_OR_POINT"), shape=ds.shape))
    a, b = info
    assert a["shape"][0] == b["shape"][0] and abs(a["y0"] - b["y0"]) < 1e-9 and abs(a["dx"] - b["dx"]) < 1e-12
    assert abs(a["x0"] + a["dx"] * a["shape"][1] - b["x0"]) < a["dx"] * 1e-3, "tiles do not abut"
    return np.hstack(parts), a, info


def bilinear(z, lon, lat, m, strict=False):
    """z: float with NaN = nodata. Footprint = nearest source pixel is valid; void neighbours drop out and the weights are renormalised.
    strict=True: NaN as soon as any neighbour with weight is void."""
    px = (lon - m["x0"]) / m["dx"] - 0.5; py = (lat - m["y0"]) / m["dy"] - 0.5
    H, W = z.shape
    inside = (px >= -0.5) & (px <= W - 0.5) & (py >= -0.5) & (py <= H - 0.5)
    x0, y0 = np.floor(px).astype(int), np.floor(py).astype(int); fx, fy = px - x0, py - y0
    num = np.zeros(np.broadcast(px, py).shape); den = np.zeros_like(num); near = np.zeros(num.shape, bool)
    for j, wy in ((0, 1 - fy), (1, fy)):
        for i, wx in ((0, 1 - fx), (1, fx)):
            v = z[np.clip(y0 + j, 0, H - 1), np.clip(x0 + i, 0, W - 1)]; w = wx * wy; ok = np.isfinite(v)
            num += np.where(ok, v, 0) * w; den += np.where(ok, w, 0)
            near |= ok & ((fx >= 0.5) == bool(i)) & ((fy >= 0.5) == bool(j))
    good = inside & ((den > 1 - 1e-9) if strict else near)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(good, num / den, np.nan)


def main():
    recs = fetch("--offline" in sys.argv)
    T = json.loads((ROOT / "data/twin/terrain/terrain.json").read_text())
    W, S, E, N = (float(v) for v in T["bbox"]); w, h = int(T["w"]), int(T["h"])
    assert (w, h) == (3584, 2560)
    z, m, info = mosaic("DeltaDTM_v1_1_", -9999)
    raw_nodata = (z == -9999) | ~np.isfinite(z)
    print("source max", z.max(), "pixels at the cap", int((z == CAP).sum()), "above it", int((z > CAP).sum()))
    capped_src = z >= CAP
    zc = np.where(raw_nodata, np.nan, z.astype("float64"))                     # as published, cap included (for the probe record only)
    z = np.where(raw_nodata | capped_src, np.nan, z.astype("float64"))
    print("source", info, "min/max", np.nanmin(z), np.nanmax(z))
    # grid pixel centres, as class Grid: pixel j covers [j, j+1), centre j + 0.5
    lon = W + (np.arange(w) + 0.5) * (E - W) / w; lat = N - (np.arange(h) + 0.5) * (N - S) / h
    lo, la = np.meshgrid(lon, lat)
    g = bilinear(z, lo, la, m).astype("float32"); strict = bilinear(z, lo, la, m, True)
    mk, mm, minfo = mosaic("mask_", None)
    ix = np.clip(np.floor((lo - mm["x0"]) / mm["dx"]).astype(int), 0, mk.shape[1] - 1); iy = np.clip(np.floor((la - mm["y0"]) / mm["dy"]).astype(int), 0, mk.shape[0] - 1)
    mg = mk[iy, ix]; cap_g = capped_src[iy, ix]                                # same tile grid as the heights
    assert mk.shape == capped_src.shape and abs(mm["x0"] - m["x0"]) < 1e-9 and abs(mm["y0"] - m["y0"]) < 1e-9
    geo = json.loads((ROOT / "data/geo/subzones.geojson").read_text())
    land = rasterize([f["geometry"] for f in geo["features"]], out_shape=(h, w), transform=from_bounds(W, S, E, N, w, h)).astype(bool)
    nan = np.isnan(g); n = land.sum()
    stats = {"min_m": float(np.nanmin(g)), "max_m": float(np.nanmax(g)), "nan_pct_all": 100 * float(nan.mean()),
             "land_proxy": "data/geo/subzones.geojson (union of URA subzones)", "land_px": int(n), "nan_pct_land": 100 * float((nan & land).sum() / n),
             "nan_pct_land_from_30m_cap": 100 * float((nan & land & cap_g).sum() / n),
             "nan_pct_land_from_source_nodata": 100 * float((nan & land & ~cap_g).sum() / n),
             "below_minus5m_land_px": int(((g < -5) & land).sum()), "below_0m_land_px": int(((g < 0) & land).sum()),
             "nan_pct_land_if_any_void_neighbour": 100 * float((np.isnan(strict) & land).sum() / n),
             "mask_values_land_pct": {str(int(v)): 100 * float(((mg == v) & land).sum() / n) for v in np.unique(mg[land])},
             "mask_values_of_land_voids_pct_of_land": {str(int(v)): 100 * float(((mg == v) & land & nan).sum() / n) for v in np.unique(mg[land & nan])}}
    def one(lo_, la_, src=z):
        v = float(bilinear(src, np.array([lo_]), np.array([la_]), m)[0]); return None if np.isnan(v) else round(v, 3)
    def mask_at(lo_, la_):
        return int(mk[int((la_ - mm["y0"]) / mm["dy"]), int((lo_ - mm["x0"]) / mm["dx"])])
    probes = {k: one(*v) for k, v in PROBES.items()}
    stats["probe_mask_values"] = {k: mask_at(*v) for k, v in PROBES.items()}
    stats["probes_m_as_published_cap_kept"] = {k: one(*v, zc) for k, v in PROBES.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "heights_f32.tmp.npy"; np.save(tmp, g); tmp.replace(OUT / "heights_f32.npy")
    meta = {
        "id": ID, "name": "DeltaDTM v1.1", "version": "1.1 (DOI 10.4121/21997565.v4)", "producer": "TU Delft / Deltares (Pronk et al.)",
        "type": "coastal-DTM", "licence": "CC BY 4.0", "licence_url": "https://data.4tu.nl/datasets/1da2e70f-6c4d-4b03-86bd-b53e789cc629",
        "attribution_text": "DeltaDTM v1.1, Pronk et al. (2024), doi:10.4121/21997565.v4, CC BY 4.0. DeltaDTM is produced using Copernicus WorldDEM-30 "
                            "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; "
                            "all rights reserved.",
        "vertical_datum": "EGM2008 (EPSG:9518 compound)", "source_crs": info[0]["crs"], "native_res_m": 30,
        "files": recs,
        "resampling": f"bilinear at twin pixel centres (class Grid: centre = j+0.5); source AREA_OR_POINT={info[0]['aop']}, GDAL transform used as pixel corners, "
                      "source samples at pixel centres; E103 and E104 joined before sampling",
        "nodata_rule": "source -9999, out of coverage, and source values at the 30.0 m cap (the source stores all higher ground as exactly 30.0) -> NaN. A grid pixel is NaN when its nearest source pixel is void; otherwise void neighbours are "
                       "left out and the bilinear weights renormalised. No sea clamp, no bare-earth logic, no datum shift.",
        "coverage_note": "Members N01E103 and N01E104 cover the whole bbox. Heights stop at 30 m EGM2008: hills are NaN here and must come from another source. Water is NaN. See stats for the void share on land.",
        "grid": {"bbox": [W, S, E, N], "w": w, "h": h, "row0": "north"}, "probes_m": probes, "stats": stats,
        "built_utc": now(), "built_by": str(pathlib.Path(__file__).resolve().relative_to(ROOT)),
    }
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    print(json.dumps({"probes": probes, "stats": stats, "mask_src": minfo, "files": recs}, indent=1, default=str))


if __name__ == "__main__":
    main()
