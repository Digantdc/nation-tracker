# Official layers ETL (lane E2) — `pipeline/twin/etl_official.py`

Official Singapore geodata (data.gov.sg, Singapore Open Data Licence) → `data/twin/*` for the 3D twin. Companion to the OSM
ETL in `README.md`. Everything here is reproducible from the public download API; nothing needs an account or a key.

```
python3 pipeline/twin/etl_official.py fetch [slug ...]   # sequential downloads through pipeline/dgs_open.py (≤3 requests/min, shared)
python3 pipeline/twin/etl_official.py build all          # rail · signs · pois · transport · nature · water · markings
python3 pipeline/twin/etl_official.py purge              # delete the big raw downloads once tiled
python3 pipeline/twin/etl_official.py status             # one line per dataset from data/twin/official_manifest.json
pipeline/twin/official/resume_after_cooldown.sh [slug ...]   # waits out a portal cool-down, then fetch + build + purge (detached)
```
Modules: `official/common.py` (grid §2, bbox, manifest, download wrapper, KML `Description` tables, SVY21→WGS84), `datasets.py`
(registry: ids, agency, tier), `fetch.py`, `rail.py`, `signs.py`, `pois.py`, `transport.py`, `nature.py`, `water.py`.
`data/twin/official_manifest.json` is rewritten after every dataset (`datasets.<slug>: {dataset_id, agency, rows, bytes, fetched,
licence, status ok|failed|skipped, outputs[], built, note}`) so concurrent lanes can read what exists.

## Download etiquette (what happened on 2026-12-24)
`dgs_open.py` spaces requests 20 s apart across all processes and stops on a second HTTP 429 (2-h cool-down). The first 22
datasets came through; the 23rd request hit the second 429 (the portal's limit is tighter than "~5 a minute" during busy hours).
The remaining 17 were fetched by `resume_after_cooldown.sh` at a 40-s spacing (`NT_DGS_MIN_INTERVAL=40`). Never bypass the
cool-down; never run two fetch queues.

**Purge only at the very end.** `purge` deletes the ≥5 MB raw files; a later `build` of a step whose raw file is gone silently
writes nothing for that dataset (manifest → `skipped`). On 2026-12-24 a rebuild after an early purge emptied parks.json of its
NParks/PCN layers until the raw files were fetched again (8 extra requests). Rule: fetch → build everything → validate → purge.

## Terms read before use
| Source | Quote | URL | Verdict |
|---|---|---|---|
| data.gov.sg Open Data Licence (all datasets below) | "…worldwide, perpetual, royalty-free, non-exclusive licence to Use the datasets … use, access, download, copy, distribute, transmit, modify and adapt the datasets" | https://data.gov.sg/open-data-licence | USE (quoted in docs/twin/OFFICIAL_LAYERS.md §1) |
| Wikidata (station opening dates, one SPARQL query) | "All structured data from the main, Property, Lexeme, and EntitySchema namespaces is available under the Creative Commons CC0 License" | https://www.wikidata.org/wiki/Wikidata:Copyright (SOURCES_TWIN.md row 9c) | USE — one request, cached in data/twin/raw/official/wikidata_stations.json |
| OpenStreetMap (osm_rail hints, osm_pois merge, building join, bus-stop names) | ODbL, see README.md | https://www.openstreetmap.org/copyright | USE (already attributed) |

## Datasets used (id · licence · rows written)
Licence = Singapore Open Data Licence v1.0 for every row. Rows = records written to the twin (after bbox clipping / dedupe).
| slug | dataset id | agency | rows | output |
|---|---|---|---|---|
| mrt_exits | d_b39d3a0871985372d7e1637193335da5 | LTA | 624 exits → 613 attached to 186 stations (+3 future) | rail/stations.json `exits`, transport/mrt_exits.json |
| rail (lines/stations/future) | ../data/geo/mrt_lines.geojson + mrt_stations.geojson + mrt_future.geojson (URA MP2025 via the Nation Tracker) | URA | 341 segments · 196 stations · 232 future features | rail/lines.json, stations.json, future.json |
| traffic_signs | d_bbf0132c7290d6838f82003972d933d5 | LTA | 143,733 signs · 858 codes · 160 tiles | signs/traffic_signs/, signs/sign_codes.json |
| signal_aspects | d_44cc2bba6131f9057fb92f367eba69ed | LTA | 44,507 heads · 133 tiles | signs/signal_aspects/ |
| lampposts | d_ca109de3e83efdd9a10bc5f3dda70a98 | LTA | 126,120 · 160 tiles | signs/lampposts/ |
| spf | d_c69e6d27d72f765fabfbeea362299378 | SPF | 128 | pois (police) |
| fire_stations · scdf_hq | d_5d3d2c4f3556edb5d8c995f42e603b24 · d_f17d44fa778b45f260162a4be8edfe89 | SCDF | 21 · 9 | pois (fire) |
| polyclinics | d_b22489c7dc4065b6e7e45f177fdb33be | MOH | 8 (vaccination polyclinics only; OSM fills the other polyclinics) | pois (polyclinic) |
| chas_clinics | d_548c33ea2d99e29ec63a7cc9edcccedc | MOH | 1,192 | pois (clinic) |
| moe_schools | d_688b934f82c1059ed0a6993d2a829089 | MOE | 335 / 337 geocoded | pois (school) |
| preschools | d_61eefab99958fd70e6aab17320a71f1c | ECDA | 2,290 rows → 1,950 places (a centre repeats per service) | pois (preschool) |
| libraries | d_27b8dae65d9ca1539e14d09578b17cbf | NLB | 27 | pois (library) |
| community_clubs | d_9de02d3fb33d96da1855f4fbef549a0f | PA | 129 | pois (community_club) |
| hawker_centres | d_4a086da0a5553be1d89383cd90d07ecd | NEA | 129 | pois (hawker) |
| sportsg · dus_sport | d_9b87bab59d036a60fad2a91530e10773 · d_7ff555dfb7104533494b23a60188a044 | SportSG | 45 · 183 | pois (sports) |
| historic_sites | d_31e16b12809e66673e90d8b04fdee1b2 | NHB | 100 | heritage/sites.json |
| monuments | d_4b1c160040f9c9309be12b2fed5e6395 | URA | 171 polygons → 85 monuments | heritage/sites.json (every polygon) + pois (one point per monument) |
| unesco | d_7a36470accc937bd7752ba6f829b74c1 | URA | 2 | heritage/sites.json |
| conservation_areas | d_71dde3cffb001759a26674bbde7d888b | URA | 297 | heritage/conservation_areas.json |
| attractions | d_0f2f47515425404e6c9d2a040dd87354 | STB | 109 (2018 vintage) | pois (attraction) |
| hotels | d_654e22f14e5bb817423f0e0c9ac4f632 | Hotels Licensing Board | 468 | pois (hotel) |
| social_service_offices · nea_offices · cpf_centres · hdb_branches | d_22cfe2aed0bf20a679ab59bcaf0f8248 · d_5ff6c8be30ee24f83975ffae670c6246 · d_fa1eb7f19d247f7fe660ac446a6ce6ec · d_3535361f967e8005dc44b4ce4d2c5276 | MSF · NEA · CPF · HDB | 24 · 12 · 5 · 21 | pois (government) |
| bus_stops | d_3f172c6feb3f4f92a2f47d93eed2908a | LTA | 5,205 (5,190 named via OSM codes) | transport/bus_stops.json |
| cycling_paths | d_8f468b25193f64be8a16fa7d8f60f553 | LTA | 8,523 lines (`kind` = town network name) | transport/cycling_paths.json |
| hdb_carparks | d_23f946fa557947f93a8043bbef41dd09 | HDB | 2,276 (SVY21 → WGS84; `lots` null) | transport/carparks.json |
| nparks_parks · mp2025_parks · mp2025_nature_reserves · park_connectors | d_77d7ec97be83d44f61b85454f844382f · d_3fad8acbb848e6a3aad053cc438815da · d_2adb77a24a0bf1a51f026ba6633e2480 · d_3e902a9be74243ad68998e66b7dd4970 | NParks · URA | 105 NParks polygons (98 park + 7 reserve) · 1,784 MP2025 park polygons not covered by NParks (of 1,970) · 8 reserve boundaries · 1,277 PCN lines = 3,174 features | nature/parks.json |
| heritage_trees · tree_conservation | d_644ff187b6d14d6316f47284a4a6c81f · d_52b9eabe398353bd6acd9aee15b13f72 | NParks | 255 trees (species + common name + NParks id/url; the layer has no girth/height) · 2 areas (Changi, Central) | nature/heritage_trees.json · nature/tree_conservation.json |
| sla_national_map_polygon · mp2025_waterbody | d_29f066d67df3eae91df8a42f443863c8 · d_7e2ac2f82f751cea2402c1e3e775f702 | SLA · URA | 1,000 SLA polygons (Hydrographic 897 + Coastal_Outlines 105 + runways 3, clipped to the grid; 5 Johor/open-sea dropped) + 1,020 MP2025 waterbodies (named by SLA overlap) = 2,020; 21 reservoir names incl. Pulau Tekong Reservoir | utilities/water_official.json |
| word_markings · arrow_markings | d_dfd0b6e8d5e82643d8278690e576a523 · d_2771fb949ceea676dd3eecade3830c5b | LTA | 27,498 word + 107,952 arrow markings · 157 tiles | signs/markings/ |

## Method notes
- **Rail.** Official MP2025 geometry is the truth. Segment depth = mean of research depths (`underground/stations_depth.json`,
  33 known) of same-line stations within 400 m, else −20 m default (`approx:true`); viaduct `elev_m` 12 where ≥50 % of the
  segment's vertices lie within 25 m of an OSM rail way tagged `bridge=yes` (114 of 119 above-ground segments). Stations are
  grouped by name (interchanges = one record); codes/wikidata from OSM station nodes (name, else within 150 m); opened year from
  OSM `start_date` (25) else Wikidata P1619/P571 (one SPARQL query, 159 more); exits from LTA by station name or code. The MP2025
  layer still calls DT20 "River Valley" (its working name) and misspells three stations — fixed via `ALIASES`, official spelling
  kept in `name_official`. 7 stations have no code (Sentosa Express Beach/Imbiah/Resorts World; placeholders De1/De2/Ns6 at
  Sungei Kadut; Brickland) → `status: "unverified"`. OSM stations for planned JRL/CRL/TEL5 stations are NOT added (they are in
  future.json from the official layer).
- **Signs.** `TYP_CD` = "Name [code]"; the catalogue is built from the data itself; kind/shape/colour are inferred (code family +
  name rules) and flagged `inferred:true`; the 128 codes of the 7xxx/9xxx families (0.3 % of signs) stay kind `other`.
- **POIs.** KML-style `Description` tables parsed into attributes; addresses assembled from ADDRESS* fields; SVY21 X/Y used only
  when a geometry is missing. Building join: OSM footprint containing the point, else nearest within 25 m (5,191 of 5,244).
  OSM merge (`data/twin/osm_pois.json`, re-read at merge time): an OSM item within 60 m of an official record of the same cat is
  absorbed (its id kept in `props.osm_id`); the rest are appended with `src: OpenStreetMap`. OSM kindergartens count as `preschool`.
  Official duplicates are merged BEFORE that pass (2026-12-25): records of one cat whose normalised name repeats within 60 m are
  one place — the first id stays, the others sit in `props.also`, a missing address/building is filled from them and differing
  tel / hci_code / centre_code / facilities / hours are joined with " · " (ECDA repeats a centre per service: 340 merged; two
  CHAS licences of one clinic: 3; two DUS rows per school: 2; two STB pages for one attraction: 2). National monuments (the URA
  layer has one polygon per gazetted building/site) are one point per monument name — the largest polygon's point, with
  `props.area_m2` (171 rows → 85). Result: 5,306 → 4,873 official rows, 433 merged; categories.json carries `n_merged` and
  `dedupe_rule`. `build pois_remerge` repeats dedupe + OSM merge from pois.json's official rows + osm_pois.json (+ sites.json
  polygon areas) with no download — for when the raw files have left the cache; `build pois` does the same from the raw data.
- **MOE school geocoding** (CSV has no coordinates): exact normalised name vs OSM school/university names (317), OSM building
  with the same postal code (6), same-campus loose match (8: "CHIJ (Kellock)" vs "CHIJ (Kellock) Primary School"), bracket-free
  unambiguous name (4). Unmatched and NOT guessed: CHIJ Primary (Toa Payoh) 319765, Northoaks Primary School 757622.
- **Nature / water.** NParks polygons first; MP2025 park polygons ≥60 % covered by an NParks park are skipped; PCN lines are
  `type: park_connector`. Water: SLA National Map Polygon Hydrographic + Coastal_Outlines + Airport_Runway folders (named),
  then MP2025 Waterbody polygons named by SLA overlap (≥20 % of the smaller area).
- **Skipped.** Tier 2 (MP2025 Land Use, 185 MB) and tiers 7–9 of OFFICIAL_LAYERS §3; SPF cameras, AEDs, pharmacies, eldercare,
  HPB layers, NParks facilities/tracks, ABC Waters, PUB sensors (all USE-able, not fetched this round).
