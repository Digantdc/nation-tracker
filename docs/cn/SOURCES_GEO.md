# Lane D (cn_geo) — source log

Fetcher: `pipeline/cn/sources/cn_geo.py` · run `SGNT_COUNTRY=cn python3 pipeline/cn/sources/cn_geo.py`
Web module: `web/map_cn.js` (`initMap(host)` / `destroyMap()`), served from `web/data/cn/geo → data/cn/geo`.

| slug (output file) | publisher | endpoint URL | cadence | coverage / vintage | rows |
|---|---|---|---|---|---|
| `data/cn/geo/provinces.geojson` | **Alibaba DataV GeoAtlas — not an official publication** | https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json | Irregular (GeoAtlas `areas_v3` revision) | Retrieved 2026-09-17; 34 province-level units at 2026 administrative divisions | 34 polygon features |
| `data/cn/geo/boundary_lines.geojson` | Alibaba DataV GeoAtlas (same file, `adcode` `100000_JD`) | https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json | Irregular | Retrieved 2026-09-17 | 1 feature, 10 dash segments |
| `data/cn/raw/cn_geo.json` | (provenance + per-unit index for the two files above) | n/a | Each run | — | 34 units, 7 KB |

Source file: 582,522 bytes, 35 features — 34 polygon units carrying `adcode` / `name` / `center` /
`centroid`, plus one `100000_JD` feature. `100000_JD` ships as a **MultiPolygon** of ten hairline
slivers (the dashes drawn in the South China Sea), so the fetcher re-casts it as a MultiLineString —
a line file a line layer can draw directly — and simplifies it ten times more gently than the
polygons so the short dashes survive.

## Geometry caveat — must travel with the map

**The boundaries are Alibaba DataV GeoAtlas, not an official Chinese government publication.** They
are used because no official vector province boundary file is reachable (see NOT AVAILABLE below):
the Ministry of Natural Resources' standard map service publishes *approved map images*, and the
national tile service is keyed. Every surface that draws these polygons carries the caveat:

> Boundaries: Alibaba DataV GeoAtlas (not an official publication); statistics cover the 31 mainland
> units; Hong Kong, Macao and Taiwan are drawn but carry no NBS data.

In `web/map_cn.js` that text is a permanent side card *and* the MapLibre attribution string, so it
cannot be scrolled away or lost when the pane is narrow. Boundary depiction here is a rendering
input, not a datum, and nothing in this tracker treats it as a statement about any territorial claim.

## Processing and properties

Geometry is EPSG:4326 as published. Polygons are simplified with `shapely` `simplify(0.01,
preserve_topology=True)` (~1.1 km, sized for a national map at zoom ~3.3) and rounded to 4 decimal
places (~11 m), with duplicate vertices dropped. A unit whose simplified geometry came back invalid
or empty would fall back to a gentler tolerance and then to the raw geometry — a province is never
silently dropped. Result: **410.6 KB** for 34 features (target was < 600 KB), 3.0 KB for the lines.

Each province feature carries: `adcode`, `name_zh` (the official long name from `cn_lib.PROVINCES`,
keyed by adcode, not DataV's spelling), `key` (`cn_lib.prov_key()` — the join key every China lane
uses), `name_en` (`cn_lib.prov_en()`), `type` (province / municipality / autonomous region / special
administrative region / "not covered by NBS statistics"), and `centroid` (DataV's published
centroid; a `representative_point()` fallback exists but was not needed).

## Verification (printed by the fetcher, stored in `data/cn/raw/cn_geo.json` `_meta.notes`)

- features downloaded: 35 → 34 polygon units + 1 boundary-line feature
- polygon units: 34, register has 34 → **OK**
- every unit keyed by `cn_lib.prov_key`: **OK** (0 unmatched)
- register units missing from the file: **none**
- duplicate keys: **none**
- mainland units present (the 31 NBS reports on): **31/31**
- coordinate bbox 73.5°E–135.1°E, 3.8°N–53.6°N (the 3.8°N floor is Hainan's South China Sea extent)

The run exits non-zero if any of the first four checks fails, so a silent regression in DataV's
`areas_v3` (a renamed unit, a dropped province) breaks the run rather than shipping a hole.

## What the shell must call

`web/map_cn.js` is an ES module with the same contract as `web/map.js`:

- `initMap(host)` — renders controls + map into `host` (it sets `host.innerHTML` itself)
- `destroyMap()` — frees the WebGL context and the ResizeObserver; call it on the way out of the tab
- imports nothing from `map.js` or `charts.js`; `maplibregl` must already be global (index.html)
- reads `data/cn/geo/provinces.geojson`, `data/cn/geo/boundary_lines.geojson` and (optionally)
  `data/cn/provinces.json` — all relative to the web root, so `web/data/cn/geo` must stay a symlink
  to `data/cn/geo` (it was created pointing at itself; fixed in this lane)
- `data/cn/provinces.json` is another lane's file, shaped like Singapore's `regions.json`:
  `{ "metrics": [{key,label,unit}], "areas": { "<cn_lib key>": {metric: value, …} } }`. Keys are the
  short Chinese names (`北京`, `内蒙古`, …). When the file is absent the map still draws, the metric
  select is disabled and the note says to run the provinces builder.

## NOT AVAILABLE

- **Official vector province boundaries.** The Ministry of Natural Resources' standard map service
  (`bzdt.ch.mnr.gov.cn`) publishes *approved standard map images* (JPG/PDF) for download, not
  downloadable vector boundary files — and from this network the host does not even resolve in DNS
  (probed 2026-09-17: `curl: (6) Could not resolve host`). No official GeoJSON/Shapefile province
  boundary endpoint was found. The map therefore uses Alibaba DataV GeoAtlas and says so on its face.
- **An official basemap under the map.** The national tile service Tianditu (天地图) needs a
  registered developer key: a keyless WMTS tile request to `t0.tianditu.gov.cn/vec_w/wmts` returned
  **HTTP 418** (its missing-key response), and `www.tianditu.gov.cn` itself timed out from this
  network after 25 s (probed 2026-09-17). There is no official Chinese raster basemap usable without
  a key, so `web/map_cn.js` draws **no basemap at all** — a background colour plus our own vector
  layers. The provinces are the map.
- **Prefecture and county boundaries.** DataV publishes them (`areas_v3/bound/<adcode>_full.json`,
  one request per parent unit — 34 requests for all prefectures, ~350 for all counties), but they
  were not fetched: no China lane publishes prefecture- or county-level statistics, so the geometry
  would have nothing to join to. Reachable on demand; same non-official caveat would apply.
- **Hong Kong, Macao and Taiwan statistics.** These three units are drawn (they are in the DataV
  file and in `cn_lib.PROVINCES`) but NBS does not report them in its provincial tables, so they
  carry no metric values. The map colours them as "no value" and a click says "outside the NBS
  statistical universe" rather than implying a missing fetch. Their own statistical offices
  (C&SD Hong Kong, DSEC Macao, DGBAS Taiwan) were not fetched by this lane.
- **The southern reach of the boundary line.** `web/map_cn.js` sets `maxBounds` `[[70,15],[140,56]]`,
  so the `100000_JD` dashes below 15°N cannot be panned to. The dashes near Taiwan and east of Hainan
  are visible at the default view; the rest are outside the map's allowed extent by design.
