# Lane C (geo_) — source log

| slug (output file) | publisher | endpoint URL | cadence | coverage / vintage | rows |
|---|---|---|---|---|---|
| planning_areas.geojson | Urban Redevelopment Authority, via data.gov.sg | https://data.gov.sg/datasets/d_4765db0e87b9c86336792efe8a1f7a66/view | Irregular (master plan revision) | Master Plan 2019 (gazetted 2019-12-23) | 55 planning areas |
| subzones.geojson | Urban Redevelopment Authority, via data.gov.sg | https://data.gov.sg/datasets/d_8594ae9ff96d0c708bc2af633048edfb/view | Irregular (master plan revision) | Master Plan 2019 | 332 subzones |
| regions.geojson | Urban Redevelopment Authority, via data.gov.sg | https://data.gov.sg/datasets/d_bf4d24df9129d5a8ff8cf82e20959ee0/view | Irregular (master plan revision) | Master Plan 2019 | 5 development regions |
| mrt_lines.geojson | Urban Redevelopment Authority, via data.gov.sg | https://data.gov.sg/datasets/d_1c6365f0cad13a77bd79bdbb499131bf/view | Irregular (master plan revision) | Master Plan 2025 (frozen ~2025-12-29), existing corridors only | 1,203 line segments |
| mrt_stations.geojson | Urban Redevelopment Authority, via data.gov.sg | https://data.gov.sg/datasets/d_2c06c9fe8ae724b5d33efa1f203e2c38/view | Irregular (master plan revision) | Master Plan 2025, existing stations only (CCL6 included — opened 2026-07-12) | 234 station footprints, 196 unique names |
| mrt_future.geojson | Land Transport Authority (news release) | https://www.lta.gov.sg/content/ltagov/en/newsroom/2026/3/news-releases/next-phase-of-rail-development.html | Irregular (LTA announcement) | Published 2026-03; stages targeted 2H2026–late-2030s | 41 future stations (38 with MP2025 reserved-site geometry) + 194 future line segments |
| mrt_future.geojson (station names/codes only, cross-check) | Wikipedia (Jurong Region Line / Cross Island MRT line / Thomson–East Coast MRT line / Downtown MRT line articles) — **not an official SG publisher, used only where LTA's own factsheet didn't spell out exact station names/codes; see note below** | https://en.wikipedia.org/wiki/Jurong_Region_Line , https://en.wikipedia.org/wiki/Cross_Island_MRT_line , https://en.wikipedia.org/wiki/Thomson%E2%80%93East_Coast_MRT_line , https://en.wikipedia.org/wiki/Downtown_MRT_line | n/a | Fetched 2026-09-03 | station names/codes for 25 JRL + 27 CRL + 2 TEL5 + 2 DTL3e stations |
| roads.geojson | Singapore Land Authority (OneMap search index) | https://www.onemap.gov.sg/api/common/elastic/search | Continuous (OneMap index) | Snapshot 2026-09-03 | 10 expressways (PIE/AYE/ECP/CTE/KPE/SLE/TPE/BKE/KJE/MCE) |
| electoral_boundaries.geojson | Elections Department Singapore, via data.gov.sg | https://data.gov.sg/datasets/d_7ddf956dfc1c59080bf95bba1c58a5d2/view | Per General Election | GE2025 | 33 divisions |
| electoral_boundaries.geojson | Elections Department Singapore, via data.gov.sg | https://data.gov.sg/datasets/d_6077aa5ab73d447b32f451ea224221b6/view | Per General Election | GE2020 | 31 divisions |
| hdb_blocks.geojson | Housing & Development Board, via data.gov.sg | https://data.gov.sg/datasets/d_16b157c52ed637edd6ba1232e026258d/view | Irregular (HDB update) | Footprint layer, `FMEL_UPD_D` up to ~2013 vintage per record | 13,436 building footprints |
| hdb_blocks.geojson (attributes) / data/raw/geo_hdb_property_info.json | Housing & Development Board, via data.gov.sg | https://data.gov.sg/datasets/d_17f5382f26140b1fdae0ba2ef6239d2f/view | Irregular (HDB update) | Current registry snapshot, 2026-09-03 | 13,357 blocks (11,635 = 86.6% joined onto a footprint, see note) |
| landuse.geojson | Urban Redevelopment Authority, via data.gov.sg | https://data.gov.sg/datasets/d_90d86daa5bfaa371668b84fa5f01424f/view | Irregular (master plan revision) | Master Plan 2019 | 113,212 source parcels dissolved to 33 top-level LU_DESC classes |
| buildings_all.geojson (bonus, non-HDB) | Urban Redevelopment Authority, via data.gov.sg | https://data.gov.sg/datasets/d_255551acbbce32df735e14d62e067e4f/view | Irregular (master plan revision) | Master Plan 2025 | 1,565 buildings (LANDMARK / HIGHER EDUCATIONAL INSTITUTION / H&MC only — HDB rows dropped as redundant, see note) |
| data/raw/geo_manifest.json | (index of the 11 files above) | n/a | Generated each pipeline run | — | 11 entries |

All geometry reprojected to EPSG:4326 (WGS84) and written to `data/geo/`; every file passed a post-reprojection
bounding-box sanity check (>=95% of sampled vertices inside a generous Singapore bbox). Every source file this
lane touched shipped **already in EPSG:4326** as of 2026-09-03 (verified per-file via the `crs` GeoJSON member
where present, else a coordinate-magnitude heuristic) — the brief's SVY21 warning didn't materialise for any of
these particular datasets, but `geo_util.reproject_to_wgs84()` runs unconditionally on every fetch and will
reproject from EPSG:3414 automatically if a future re-run of these fetchers hits a file that has reverted to it.

## Notes

- **Shared infra bug fixed in `pipeline/common.py`**: `dgs_poll_download` was pointed at
  `api-production.data.gov.sg/v2/...initiate-download`, which 404s — the correct host/path (confirmed against
  https://guide.data.gov.sg/developer-guide/dataset-apis/download-dataset and a live curl test 2026-09-03) is
  `api-open.data.gov.sg/v1/public/api/...`. Fixed centrally since every lane needing a file (not datastore)
  download was affected, not just this one. (Found this already fixed mid-session by a concurrent lane's
  agent; my own `geo_util.robust_download` bypasses `dgs_poll_download` entirely — it calls `poll-download`
  directly per the dev guide's note that non-CSV formats may skip `initiate-download`, halving the spend
  against the shared unauthenticated 5-req/min quota on that host.)
- **Rail vintage**: mrt_lines/mrt_stations deliberately use Master Plan **2025** geometry, not MP2019 as the
  planning-area/subzone/region layers do — MP2019 (2019-12) predates the entire Thomson-East Coast Line,
  Punggol Coast, and Founders' Memorial, so it would misrepresent the "existing" network. MP2025 is itself a
  *planning* layer, not an as-built one: it already carries reserved-site polygons for stations that have not
  opened yet (Sungei Bedok, Xilin, Bedok South, and essentially the full Jurong Region Line / Cross Island Line
  rosters are already present as named polygons with no status field to distinguish them). Existing-vs-future
  station classification is therefore done here by an explicit name list built from the LTA factsheet +
  Wikipedia cross-check (see table above), not from the geometry file alone — see `geo_rail.py`'s module
  docstring for the full reasoning and the exact exclude-list. mrt_lines.geojson has no per-segment identity
  attribute at all, so existing/future line-segment classification uses a nearest-station heuristic, labelled
  as such in a would-be `classification_method` field (kept out of the final properties to save bytes since
  the split between the two files already encodes it).
- **line_code/colour** on `mrt_stations.geojson` is hand-built reference data (LTA's own, stable line-colour
  scheme), matched to each station name — not a field present in any source file. 196 unique existing station
  names were checked; 183 (93%) matched at least one line. The 13 unmatched are mostly the separate Sentosa
  Express monorail (Beach/Imbiah/Resorts World, not part of the national MRT/LRT network) plus a handful
  (Cove, Layar, Marina South, Meridian, River Valley, Sengkang Central, Tongkang, and two placeholder-coded
  rows "DE1"/"DE2"/"NS6") left unmatched rather than guessed — not confidently identifiable from the roster
  built for this task.
- **roads.geojson methodology**: URA's MP19 "Road Graphic" layer has real centerline geometry but no name
  attribute at all; the companion "Road Name" layer is cartographic label text, and for 6 of the 10
  expressways it is split into ambiguous spaced-out fragments ("PAN ISLAND" / "EXPRESSWAY" as separate
  features) that could not be reliably reassembled or joined back to specific segments (verified by manual
  inspection). Instead, each expressway's route was reconstructed from OneMap's search index, which carries
  individually-geocoded kilometre-post points ("PIE 13KM") and, for the two newer tunnel/gantry expressways
  that predate km-post signage (KPE, MCE), numbered exit points ("KPE EXIT 3"). This gives correctly-named,
  accurately-positioned routes using only real geocoded coordinates, but coverage is **partial** wherever
  OneMap's index has a gap (see `range_low`/`range_high`, and `n_parts` > 1 where a large gap was split
  rather than bridged with a straight line) — this is expressway route geometry only, not a general road
  network; local/arterial roads are not covered.
- **hdb_blocks.geojson join**: the footprint file (`HDB Existing Building`) and the attribute registry (`HDB
  Property Information`) share no exact key — footprints carry an undocumented internal `ST_COD` street code,
  the registry carries no postal code. The join used here computes each footprint's planning area by real
  point-in-polygon against `planning_areas.geojson`, decodes the registry's `bldg_contract_town` code (a
  stable, documented 27-town HDB scheme) to its URA planning-area equivalent, and joins on
  (block-number, planning-area) **only where that key is unique on both sides** — 11,635/13,436 footprints
  (86.6%) got a confident match; the rest keep their real geometry with `street`/`storeys`/`units`/`year`/
  `town` left `null` rather than guessed. `planning_area` and `postal` are populated on every footprint
  regardless of the attribute join (postal is native to the source; planning_area is an exact spatial join).
- **landuse.geojson**: raw download is ~174MB / 113,212 individual parcels, over the brief's ~25MB budget, so
  parcels were simplified (~3m tolerance — the dominant size lever; a web map doesn't need survey-grade
  vertex density) and dissolved to one feature per top-level `LU_DESC` class per the brief's explicit
  fallback instruction. `area_sqkm` uses a flat deg→metre conversion at Singapore's latitude — fine for a
  KPI/legend, not survey-grade.
- **Coordinate precision**: every output is rounded to 6 decimal degrees (~11cm at this latitude) at write
  time — source files routinely ship 12–13 decimals (sub-nanometre), which bloats file size for zero visual
  gain on a map.
- Ran `pip install --user pyproj shapely` into the shared Python 3.13 (neither was present); both used for
  CRS handling and all geometry simplification/dissolve/point-in-polygon work.

## NOT AVAILABLE

- **A further North East Line extension** (the brief listed this as a possible future item alongside
  TEL/JRL/CRL/DTL3e/CCL6). Checked: LTA's "Factsheet: The Next Phase of Rail Development" (Mar 2026) and its
  rail-expansion newsroom page, 2026-09-03 — no NEL extension beyond Punggol Coast (which already opened
  Jan 2024 and is in `mrt_stations.geojson` as existing) is mentioned. The "Cross Island Line - Punggol
  Extension" in `mrt_future.geojson` is a *Cross Island Line* branch reaching Punggol, not a North East Line
  extension — labelled accordingly, not folded into NEL.
- **A comprehensive island-wide building-footprint dataset** (the brief's "also grab any official
  building-footprint dataset you find"). URA's Master Plan 2025 "Building" layer looks like this by name but
  is not one in practice — 13,827 of its 15,392 features are HDB blocks again (redundant with
  `hdb_blocks.geojson`, with strictly fewer attributes), leaving only 1,565 non-HDB rows (landmarks, higher-ed
  institutions, healthcare facilities), landed as `buildings_all.geojson`. No broader open dataset covering
  ordinary private condos/landed housing/commercial buildings individually was found on data.gov.sg as of
  2026-09-03 (checked dataset names containing "building" across the full 4,624-dataset catalog).
- **A per-line-segment code/colour on `mrt_lines.geojson`** (only stations carry `lines`/colour). The source
  rail-line geometry (MP2019 and MP2025 alike) has no line-identity attribute at all (only `RAIL_TYPE`
  MRT/LRT and `GRND_LEVEL`), and attributing ~1,200 individual polyline segments to one of 10 lines without a
  reliable source key was judged too error-prone to fabricate — see the roads.geojson note above for the same
  problem encountered (and solved differently, via OneMap) on the expressway network.

## Rail line accuracy (rebuilt 2026-09-03, pipeline/build/geo_rail_lines.py)
The Master Plan rail-line layer has no line identity and includes reserved corridors. `mrt_lines.geojson`
is now rebuilt from it: each alignment segment is snapped to the line shared by the operating stations
nearest its ends (station line codes and colours are official), corridors nearer an unbuilt station are
dropped, and parallel up/down tracks are collapsed. Validation against LTA's published line lengths is
written to `data/geo/mrt_lines_validation.json` on every run. The untouched source is kept as
`mrt_lines_mp2025_raw.geojson`.

## Roads (rebuilt 2026-09-03)
The km-marker expressway reconstruction was both crude and truncated (AYE 13 km of 26, MCE 1 km of 5).
URA's "Major Road Name" layer turned out to be label placements, not centrelines. The map now draws the
**ROAD land-use reserve polygons** from the Master Plan land-use layer (`road_reserve.geojson`, 844 parts,
83.5 km²) — official road footprints — and uses the old polylines only to place expressway names.
No official expressway centreline dataset is published without an LTA DataMall key.
