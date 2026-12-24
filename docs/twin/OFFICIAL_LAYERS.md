# OFFICIAL_LAYERS — official Singapore geodata for the twin (lane R3, 2026-12-23)

Scope: every data.gov.sg / LTA DataMall / OneMap / NParks source the twin needs beyond what the Nation Tracker already
fetched (planning areas, subzones, regions, MP2025 rail lines + stations, HDB blocks + property info, MP2019 land use,
electoral boundaries, MP2025 landmark buildings — see `docs/SOURCES_GEO.md`). Everything here was probed on 2026-12-23
with `curl -sS -m 30` and small reads only; no file larger than 9 MB was downloaded, nothing was stored under data/.

## 0. How the catalogue was searched (reproducible)
- `https://api-production.data.gov.sg/v2/public/api/datasets?page=N` — 563 pages × 10 rows = **5,627 datasets**
  (page size is fixed; `limit`, `pageSize`, `name`, `query`, `search` params are ignored). Crawled once at 1 req/1.2 s
  (~20 min) and filtered locally by name regex; no server-side search exists on this API.
- `…/datasets/{id}/metadata` returns `format`, `datasetSize` (bytes), `lastUpdatedAt`, `managedBy`, and the attribute
  names (`geoJsonMetadata.properties[].attribute` for GeoJSON, `columnMetadata.map` for CSV) — so field names below come
  from metadata, **not** from downloads. Sizes below are the served file size (KB/MB), not feature counts.
- Download = `pipeline/dgs_open.py` (initiate/poll-download on `api-open.data.gov.sg/v1`, shared 20-s spacing across all
  processes, cached 24 h). Confirmed live for Fire Stations: `poll-download` → signed S3 URL on `blobs.data.gov.sg`
  (`{id}.geojson`), the GeoJSON is WGS84 with the attributes named below. The signed URL itself is object storage and is
  not rate-limited — fetch it with `curl -r` ranges when only a sample is needed. Sampled first records: SLA National Map
  Line/Polygon, LTA Traffic Sign, LTA Lamp Post, MOE schools CSV, HDB Carpark CSV, LTA MRT Station Exit, SPF Establishments.
- Verdicts: **USE** = free, downloadable, Singapore Open Data Licence · **NEEDS KEY** = DataMall AccountKey / OneMap token
  / URA access key (owner creates; agents never register) · **NOT AVAILABLE** = nothing official found (what was checked).

## 1. Terms read before use (quote · URL · verdict)
| Source | Quote (verbatim) | URL | Verdict |
|---|---|---|---|
| data.gov.sg Open Data Licence | "The Agency grants you a worldwide, perpetual, royalty-free, non-exclusive licence to Use the datasets … You can use, access, download, copy, distribute, transmit, modify and adapt the datasets, or any derived analyses or applications, whether commercially or non-commercially" | https://data.gov.sg/open-data-licence | USE; attribution strip already says "data.gov.sg (Singapore Open Data Licence)" (CONTRACT §5) |
| LTA DataMall — Singapore Open Data Licence v1.0 | same licence text ("…worldwide, perpetual, royalty-free, non-exclusive licence to Use the datasets…") | https://datamall.lta.gov.sg/content/datamall/en/SingaporeOpenDataLicence.html | USE once a key exists; static ZIP/CSV downloads on the Static Datasets page need no key, every API call needs `AccountKey` header (API guide: "Enter your AccountKey under Headers") |
| LTA DataMall API User Guide v6.11 (30 Oct 2026), §2.22 + Annex E | "Geospatial Whole Island … Returns the SHP files of the requested geospatial layer" · Frequency: Quarterly | https://datamall.lta.gov.sg/content/dam/datamall/datasets/LTA_DataMall_API_User_Guide.pdf | NEEDS KEY; 34 layer IDs listed in §4 |
| OneMap Terms of Use (SLA) | "If you are interested in the material on the Site and you wish to use or start building your own Web Application(s) using the API and the Data, then you will need to complete the online registration process and as part of that process click to accept the terms of the Developer Agreement." | https://www.onemap.gov.sg/legal/termsofuse.html | API = NEEDS KEY (owner token). Verified 2026-12-23: `themesvc/getAllThemesInfo` and `themesvc/retrieveTheme` → 401 Unauthorized without token; `/api/common/elastic/search` → **401 as well** (it was keyless when `roads.geojson` was built on 2026-09-03 — the Nation Tracker's keyless geocoding path is gone); `staticmap/getStaticImage` → 200 image/png without token; raster tiles work keyless as in `web/map.js` with attribution "OneMap © SLA". No public OneMap 3D API exists: onemap3d.gov.sg redirects to onemap.gov.sg, `/3d` → 404, the apidocs SPA lists no 3D product. SLA's 3D national model (Virtual Singapore) has no open download (SLA page probed → 404). |
| NParks website Terms of use | "You are prohibited from copying, reproducing, modifying, distributing, displaying, performing or transmitting any of the Contents on the Website for any purposes without prior written consent of the National Parks Board." | https://www.nparks.gov.sg/terms-of-use | governs Trees.SG (see §2 trees row): NOT an open licence |
| Trees.SG hub (ArcGIS Hub, NParks) | robots.txt: `Crawl-delay: 60`; item `licenseInfo` and service `copyrightText` are **empty** (no licence stated) | https://treessg.nparks.gov.sg/ · https://www.arcgis.com/sharing/rest/content/items/99c6dc8d43634507ab4599e4de416b3e?f=json | public endpoint, no open licence → not fetched (owner decision needed) |
| URA Maps API (car parks etc.) | "URA publishes URA related data for public use and is available for download for the creation, development and testing of innovative applications by third party. You can register for an account here. After activation of your account…" | https://eservice.ura.gov.sg/maps/api/ | NEEDS KEY (owner); the static URA parking layers are on data.gov.sg keyless (§2) |

## 2. Verdict table (grouped as in the brief; `size` = served file; fields = attributes worth keeping)
Legend for fields: **KML-style** = only `Name` + `Description`, the real attributes sit inside an HTML `<table>` in
`Description` (parse `<th>/<td>` pairs). `LANDX/LANDYADDRESSPOINT`, HDB `x_coord/y_coord` are SVY21 (EPSG:3414) → pyproj.

### Parks, nature, trees (NParks / URA)
| Layer | id | publisher | fmt · size · updated | fields to keep | Verdict |
|---|---|---|---|---|---|
| NParks Parks and Nature Reserves (polygons) | d_77d7ec97be83d44f61b85454f844382f | NParks | GEOJSON · 1.35 MB · 2026-12-22 | NAME, L_CODE, N_RESERVE | USE — the park polygon truth for `nature/parks.json` |
| Parks (points) | d_0542d48f0991541706b58059381a6eca | NParks | GEOJSON · 37 KB · 2026-12-22 | NAME, X, Y | USE (labels/search) |
| Park Facilities | d_14d807e20158338fd578c2913953516e | NParks | GEOJSON · 5.5 MB · 2026-12-22 | NAME, CLASS, ADDITIONAL_INFO | USE (toilets, shelters, playgrounds… as POI sub-cats) |
| NParks Tracks_New (trails) | d_306cc1018cb733346681883ee6d73054 | NParks | GEOJSON · 24.7 MB · 2025-08-27 | PARK, TYPE, PARK_TYPE, PATH_WIDTH, ALLOW_WALKING/CYCLING/WHEELING/PMD | USE (walk mode paths inside parks) |
| MP2019 SDCP Park Connector Line | d_3e902a9be74243ad68998e66b7dd4970 | URA | GEOJSON · 3.7 MB · 2025-04-01 | PRP_STATUS | USE — Park Connector Network (official); unofficial alt: NParks ArcGIS `Park_Connector_Trails_WFL1` (10 named loops, public, no licence stated) |
| MP2025 SDCP Park layer NEW | d_3fad8acbb848e6a3aad053cc438815da | URA | GEOJSON · 10.7 MB · 2026-05-20 | PRP_STATUS, CLASSIFCTN | USE (planned + existing parks) |
| MP2025 Nature Reserve and National Park Boundary | d_2adb77a24a0bf1a51f026ba6633e2480 | URA | GEOJSON · 231 KB · 2025-12-29 | CLASSIFCTN | USE |
| Heritage Trees | d_644ff187b6d14d6316f47284a4a6c81f | NParks | GEOJSON · 146 KB · 2025-10-21 | NAME (species), DESCRIPTION, HT (height), HYPERLINK | USE — the only open per-tree layer (≈260 trees) |
| Tree Conservation Area | d_52b9eabe398353bd6acd9aee15b13f72 | NParks | GEOJSON · 145 KB · 2016-09-14 | NAME, REGION, MORE_INFO | USE |
| Heritage Road Green Buffers | d_9233bdb05de067c3b3db21b836467a6a | NParks | GEOJSON · 248 KB · 2026-01-30 | ROAD_NM, DESCRIPT | USE (tree-lined heritage roads) |
| Community in Bloom (community gardens) | d_f91a8b057cfb2bebf2e531ad8061e1c1 | NParks | GEOJSON · 993 KB · 2026-05-08 | GARDEN_NAME, CATEGORY, CDC, DESCRIPTION, LATITUDE/LONGITUDE | USE |
| Allotment / Therapeutic / Nature Playgardens | d_251dd19e6325447cf7478577eecf3cea · d_1fcf196c4f9f64155774a0cc6b368716 · d_0bb9834ae2256f7840bd6cb5129d1113 | NParks | GEOJSON · 24/42/21 KB · 2026-05 | NAME, DESCRIPTION, CDC (+ STREETNAME/POSTALCODE on therapeutic) | USE |
| Skyrise greenery | d_acea213d30ae77866e42365777bc0291 (MP2025 SDCP Landscaped Rooftop) · d_395d9326fab657514f2c964e2321ee1e (MP2019) | URA | GEOJSON · 42 / 24 KB | REMARK / PRP_STATUS | USE as proxy only — no NParks "Skyrise Greenery" dataset exists (searched) |
| Coastal and Marine Habitat Map 2018 · Shoreline Typology 2018 | d_18bcfe0a1b8c77f9b4493cef72ffd717 · d_1c8da29731b8d11a29ec5dfaff88c0f7 | NParks | GEOJSON · 69 MB / 608 KB | HABITAT_CODE, HABITAT_TYPE / Feature | USE (optional sea-side rendering) |
| NParks Buildings · NParks Car Park Lots | d_68cdadbcc2ada9dcc99cce632105144b · d_d5594e4c43e838380155f05f53f58567 | NParks | GEOJSON · 810 KB / 6.4 MB · 2026-12-14 | TAG_NUMBER, SUBTYPE | USE (park buildings; unnamed) |
| Central Nature Reserve hiking / biking / amenities · Prohibited drone areas | d_84e6db6c43ffb8b17803334ec2b5c95d · d_147e0d9d2f38453d2aa58d52716b78f1 · d_19a87bbb86b2c14601a1745076812438 · d_15457a8f67905fb6ed890fca2ebac5f7 | NParks | GEOJSON · 0.1–1 MB · 2026 | TRAIL_NAME, TRAIL_TYPE / BUILD_TYPE, BUILD_NAME / PARK_NAME, REASON | USE |
| **Trees (all ~877k)** | ArcGIS FeatureServer `services6.arcgis.com/s5gdswleLl0QthYa/arcgis/rest/services/TreesSG_TreeInformation_Trees/FeatureServer/0` (layer `TreeInformation`, **876,774 points**, SR 3857, hasZ, maxRecordCount 2000, capabilities Query); sister layers `_HeritageTrees` (252), `TreesSG_TreesSummary` (100,815 species-count points), `TreesSG_TreeSpecies`, `TreesSG_TreeConservationAreas_New`, `TreesSG_HeritageRoads_New` | NParks (Trees.SG = ArcGIS Hub, org s5gdswleLl0QthYa) | API (JSON/GeoJSON pages) | SPCS_CD, COMMON_NM, SPSC_NM, GRTH_SIZE, HEIGHT, Girth, AGE, Type, Hert_age, DatePlanted, PLN_AREA_C, REGION_C — **never store Name/Email/UserKeywords (personal data of user-plotted trees)** | **NOT AVAILABLE as open data**: no licence stated on the item/service, NParks terms forbid copying without written consent, data.gov.sg has no all-trees dataset (5,627 names searched: only Heritage Trees + Tree Conservation Area), OneMap has no trees theme I could verify (token). Honest options for the owner: (a) ask NParks for permission / a bulk export, (b) viewport-limited live queries to the public endpoint at display time with "Source: NParks Trees.SG" and no storage (still outside an explicit licence), (c) phase 1 = OSM `natural=tree` (lane E1) + Heritage Trees. Default = (c). |

### Reservoirs, waterbodies, drainage (PUB / URA / SLA)
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| MP2025 SDCP Waterbody (polygons) | d_7e2ac2f82f751cea2402c1e3e775f702 | URA | GEOJSON · 6.0 MB · 2026-10-21 | PRP_STATUS only (no names) | USE — geometry truth; names from the next row |
| **SLA National Map Polygon** | d_29f066d67df3eae91df8a42f443863c8 | SLA | GEOJSON · 9.1 MB · 2026-12-16 · 1,585 polygons | NAME, FOLDERPATH, SYMBOLID. Folders: Hydrographic 899 (named: KALLANG RIVER, SINGAPORE RIVER, ROCHOR CANAL, ALEXANDRA CANAL, STAMFORD CANAL, UPPER PEIRCE / PUNGGOL / MURAI / POYAN / TENGEH / CHANGI CREEK RESERVOIR, JURONG LAKE, ponds, marsh, DRAIN…), Parks_NaturalReserve 568, Coastal_Outlines 105 (islands incl. PULAU TEKONG, JOHOR (MALAYSIA)), Airport_Runway 3, Central_Business_District 1 | USE — **named** rivers/canals/reservoirs + coastline + runways in one small file |
| SLA National Map Line | d_10480c0b59e65663dfae1028ff4aa8bb | SLA | GEOJSON · **311 MB** · 2026-12-22 | NAME, FOLDERPATH, SYMBOLID; first 6 MB = `Layers/Contour_250K` (contours labelled 0/20/40/60 m) + International_bdy; rest of the folders unknown (not downloaded) | USE later (stream-parse once, keep only wanted folders); contours too coarse for building `z` — keep the Copernicus GLO-30 terrain plan |
| ABC Waters Completed / Construction / Sites | d_b5f239cc954bb7920245a7b8ad95dde8 · d_e45aa3ec4053d81046060bab03579281 · d_b76264072198a51af7f7a8b8e1005591 | PUB | GEOJSON · 340 KB / 2 KB / 175 KB · 2026-12-16 | PROJECT_TITLE, PROJECT_DESC, PUB_WEBSITE_HYPERLINK / CONTRACTNO… / KML-style | USE |
| PUB Water Level Sensors · PUB CCTV | d_31333fa5cf0834f012d840365b336610 · d_1de1c45043183bec57e762d01c636eee | PUB | XLSX · 37 / 15 KB · 2026-04 | Name, Description | USE (sensor/camera points; lane L1 may pair with Flood Alerts API d_f1404e08587ce555b9ea3f565e2eb9a3) |
| Drainage / canal network as lines | — | PUB | — | — | NOT AVAILABLE as a dedicated layer: canals appear as polygons in National Map (Hydrographic) and MP2025 Waterbody; `Flood Prone Areas` d_c4aed98f1533eb3a66f65dbb1a30da46 is Year/Hectares only. OSM `waterway=*` (lane E1) fills the gap |

### Emergency services (SPF / SCDF)
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| Singapore Police Force Establishments | d_c69e6d27d72f765fabfbeea362299378 | SPF | GEOJSON · 85 KB · 2026-07-28 | DEPARTMENT (name), TYPE (division), STREET_NAME, HSE_BLK_NO, UNIT, BUILDING_NAME, POSTAL_CODE, OPERATING_HOURS, TELEPHONE | USE — NPCs, NPPs, HQs |
| SPF NPC Boundary | d_89b44df21fccc4f51390eaff16aa1fe8 | SPF | GEOJSON · 6.5 MB · 2026-06-30 | NPC_NAME, DIVISION, DIV | USE |
| SPF cameras: Red Light · Fixed Speed · Mobile Speed · Speed Laser · Digital Red Light | d_5f140c79c9dbee0bbb07c753afd788d8 · d_5fdeb9dccf757dbdf698240fed29f441 · d_e411f01a5ac504f88434d7a02388c9ce · d_763b60398a7749f793f1eae2fe97c775 · d_0b7ddc0979dfc183e8b0e056878b14af | SPF | GEOJSON · 6–112 KB · 2016–17 | ID, ROAD_NAME, DIRECTION, LATITUDE, LONGITUDE, DESCP | USE (signs layer: camera warning signs) |
| Fire Stations · SCDF HQs and Training Establishments | d_5d3d2c4f3556edb5d8c995f42e603b24 · d_f17d44fa778b45f260162a4be8edfe89 | SCDF | GEOJSON · 9 / 4 KB · 2017 / 2014 | NAME, ADDRESS, POSTALCODE, DESCRIPTION (phone) | USE (sample verified: "Jurong Fire Station", 22 Jurong West St 26) |
| Fire Posts · Civil Defence Public Shelters · AED Locations | d_9d7aaaaad7cf2646e82689ab87d1c1a1 · d_291795a678b8cf82f108780a6235ce18 · d_e8934d28896a1eceecfe86f42dd3c077 | SCDF | CSV · 2 / 49 / 731 KB · 2024-12 | NAME, ADDRESS, POSTALCODE / Postal_Code, Building_Name | USE — CSV without coordinates → geocode by postal code (see §3 geocoding) |
| Public Access AEDs (geo) | d_4e6b82c58a8a832f6f1fee5dfa6d47ea | SCDF | GEOJSON · 7.1 MB · 2020-02-10 | AED_ID, ROAD_NAME, BUILDING_NAME, POSTAL_CODE, FLOOR_LEVEL, LATITUDE, LONGITUDE | USE |

### Health (MOH / HSA / HPB)
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| Hospitals | — | MOH | — | — | **NOT AVAILABLE** on data.gov.sg (all 25 MOH datasets are statistics; "Health Facilities and Beds" d_74ee2734189f4124fefbf01c3fe48bec = counts). Use OSM `amenity=hospital` (E1 osm_pois) now; OneMap theme (token) later |
| Polyclinics | d_b22489c7dc4065b6e7e45f177fdb33be (Vaccination_Polyclinics) | MOH | GEOJSON · 7 KB · 2024-01-23 | NAME, ADDRESS, POSTALCODE, CONTACTNUMBER | USE (likely the full polyclinic list; verify count ≈ 26 on fetch) |
| CHAS Clinics | d_548c33ea2d99e29ec63a7cc9edcccedc | MOH | GEOJSON · 1.6 MB · 2024-06-06 | KML-style (HTML table: clinic name, address, programmes) | USE (GP clinics) |
| Eldercare Services (incl. nursing homes, day care) | d_f0fd1b3643ed8bd34bd403dedd7c1533 | MOH | GEOJSON · 172 KB · 2024-06-06 | KML-style | USE |
| Retail pharmacy locations | d_bb92615f43de22933e4479558b1f6c36 | HSA | GEOJSON · 121 KB · 2026-12-02 | PHARMACY_NAME, ROAD_NAME, HOUSE_BLK_NO, BUILDING_NAME, UNIT_NO, POSTAL_CODE | USE |
| HPB: Gyms@SG · SportsFields@SG · WaterActivities@SG · Healthier Eateries | d_b3ae090692ecf632116c9885cfbd3424 · d_f71b449b4b43a69b5ecfe411b440d249 · d_3db7e1a18c685a2a61ced5a0deb83dae · d_2925c2ccf75d1c135c2d469e0de3cee6 | HPB | GEOJSON · 0.04–1.4 MB · 2024 | KML-style / ADDRESS* + LANDX/Y | USE (optional) |

### Education (MOE / ECDA / MSF)
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| General information of schools (MOE directory) | d_688b934f82c1059ed0a6993d2a829089 | MOE | CSV · 133 KB · 2026-04-17 | school_name, address, postal_code, url_address, mrt_desc, bus_desc, dgp_code, zone_code, type_code, nature_code, mainlevel_code, sap_ind… (sample: ADMIRALTY PRIMARY SCHOOL, 11 WOODLANDS CIRCLE, 738907) | USE — **no coordinates**: geocode via postal code (§3) or match OSM `amenity=school` polygons by name |
| LTA School Zone (polygons) | d_abf023b38d9bc451484e3d67b562bc5c | LTA | GEOJSON · 211 KB · 2024-06-06 | KML-style | USE (school-zone signage + 40 km/h) |
| Pre-Schools Location (ECDA) | d_61eefab99958fd70e6aab17320a71f1c | ECDA | GEOJSON · 1.3 MB · 2024-06-06 | KML-style (centre name, address, level) | USE |
| Student Care Services | d_77e6e0d58ce4743dab1f26dfcbbeb6f4 | MSF | GEOJSON · 314 KB · 2026-09-23 | NAME_OF_STUDENT_CARE_CENTRE, SCC_ADDRESS, SCC_POSTAL_CODE | USE |
| Universities / polytechnics / ITE | (in MP2025 Building layer as HIGHER EDUCATIONAL INSTITUTION, already in `web/geo/buildings_all.geojson`) | URA | — | BLDG_TYPE | USE (existing) |
| Kindergartens · Child Care Services | d_7fe9a72b1afff18e48111772c8d0fd39 · d_5d668e3f544335f8028f546827b773b4 | ECDA | GEOJSON · 2021 · **DEPRECATED** | — | skip (superseded by Pre-Schools Location) |

### Libraries, community, hawker, sport, worship
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| Libraries | d_27b8dae65d9ca1539e14d09578b17cbf | NLB | GEOJSON · 41 KB · 2024-06-06 | KML-style | USE |
| Community Club / PAssion WaVe Outlet | d_9de02d3fb33d96da1855f4fbef549a0f | PA | GEOJSON · 92 KB · 2026-12-02 | ADDRESS* fields, DESCRIPTION, HYPERLINK, LANDX/Y | USE (newer than `Community Clubs` d_f706de1427279e61fe41e89e24d440fa, 2024, KML-style) |
| Residents' Committee / Residents' Network Centre · Constituency Offices · Community Devt Councils · PA Headquarters · PA Holiday Facilities | d_9ae25d6b3fefdd15983c4e46ecc7fcbd · d_487a56abf8c30b50dae3826d3973dfb3 · d_8e5abb957e8988af63b6bafcac6880c6 · d_8b88f80fa3cb9e15dc7f3071609a7202 · d_7d4e8bd0029578bdefcc7f7849cab1c4 | PA | GEOJSON · 1–516 KB | ADDRESS* fields | USE |
| Hawker Centres | d_4a086da0a5553be1d89383cd90d07ecd | NEA | GEOJSON · 137 KB · 2026-12-16 | NAME, ADDRESSBUILDINGNAME, ADDRESSSTREETNAME, ADDRESSPOSTALCODE, STATUS, DESCRIPTION, PHOTOURL | USE |
| NEA Market and Food Centre (stall counts) | d_a57a245b3cf3ec76ad36d55393a16e97 | NEA | GEOJSON · 61 KB · 2014-12-26 | NAME_OF_CENTRE, TOTAL_STALLS, MP_STALLS, CF_STALLS, OWNER, TYPE | USE (join to hawker centres by name) |
| SportSG Sport Facilities · DUS Sport Facilities | d_9b87bab59d036a60fad2a91530e10773 · d_7ff555dfb7104533494b23a60188a044 | SportSG | GEOJSON · 22 / 287 KB · 2025 / 2024 | VENUE, ADDRESS*, POSTAL_CODE, DETAILS / KML-style | USE |
| Places of worship | — | — | — | — | **NOT AVAILABLE** as a point layer (0 of 5,627 names match mosque/church/temple/worship). Fallback: MP2025 Land Use parcels `LU_DESC = PLACE OF WORSHIP` (footprint truth) + OSM `amenity=place_of_worship` names (E1) |

### Government, civic, embassies, heritage, tourism
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| Government buildings / ministries / statutory boards | — | — | — | — | **NOT AVAILABLE** as one layer. Partial official points: Social Service Offices d_22cfe2aed0bf20a679ab59bcaf0f8248, Social Service Agencies d_736e30b5a0111242dfde98d7b32cfda2, NEA Offices d_5ff6c8be30ee24f83975ffae670c6246, CPF Service Centres d_fa1eb7f19d247f7fe660ac446a6ce6ec, HDB Branches d_3535361f967e8005dc44b4ce4d2c5276, SPF/SCDF above, MP2025 Civic District Boundary d_4a8a0fd00158e007bd097670fa927e06; footprint class from MP2025 Land Use `CIVIC & COMMUNITY INSTITUTION`; names from OSM `office=government` (E1) |
| Embassies | — | MFA | — | — | **NOT AVAILABLE** (no dataset; MFA publishes an HTML list only). Use OSM `office=diplomatic` (E1) |
| Historic Sites (NHB) | d_31e16b12809e66673e90d8b04fdee1b2 | NHB | GEOJSON · 111 KB · 2026-04-14 | NAME, DESCRIPTION, PHOTOURL, HYPERLINK, ADDRESS* | USE — history text for building cards |
| MP2025 Monument Building and Site Layer (national monuments) | d_4b1c160040f9c9309be12b2fed5e6395 (+ amendment d_f539afa81d8f84664f5f7e6ba3db1fc0) | URA | GEOJSON · 437 KB · 2025-12-29 | NAME, MONU_NUM | USE |
| MP2025 SDCP Conservation Area · Conserved Building · UNESCO Heritage Site · Street Block | d_71dde3cffb001759a26674bbde7d888b · d_a328030a7344573a34fd92808cb5713c · d_7a36470accc937bd7752ba6f829b74c1 · d_386e331f79c9fb331f32081fc5647439 | URA | GEOJSON · 1.0 / 5.8 / 0.07 / 0.5 MB · 2025–26 | NAME (+ CLASSIFCTN) | USE — conserved shophouses by area (phase-3 history depth) |
| Heritage trails | — | NHB | — | — | NOT AVAILABLE on data.gov.sg (roots.gov.sg only); Historic Sites + Conservation Areas cover it |
| Tourist Attractions (STB) | d_0f2f47515425404e6c9d2a040dd87354 | STB | GEOJSON · 140 KB · 2018-06-19 | PAGETITLE, OVERVIEW, ADDRESS, POSTALCODE, LATITUDE, LONGTITUDE(sic), IMAGE_PATH, URL_PATH | USE (dated 2018) |
| Hotels (licensed) | d_654e22f14e5bb817423f0e0c9ac4f632 | Hotels Licensing Board | GEOJSON · 218 KB · 2025-07-11 | NAME, TOTALROOMS, POSTALCODE, KEEPERNAME, HYPERLINK | USE (hotel cards: rooms) |
| Street and Places (street-name origins) | d_9606da8c76387bf74627b3e7797f781d | NLB | GEOJSON · 526 KB · 2024-06-06 | KML-style (Description = history text) | USE — phase-3 "street-name origins" straight from NLB |
| Privately Owned Public Spaces (POPS) · Community Use Sites | d_414bfe55301b86a1715ff4f58dafb50e · d_1f35a697b1a83fc771fa528cf76bcea4 | SLA | GEOJSON · 36 / 456 KB · 2025–26 | BUILDINGNAME, PUBLICSPACESIZE, AMENITIES, OWNER / NAME, DESCRIPTION | USE (optional) |

### Transport fixtures (LTA / SLA) — the "signs at every junction" tier
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| **LTA Traffic Sign** | d_bbf0132c7290d6838f82003972d933d5 | LTA | GEOJSON · 58 MB · 2026-12-13 | TYP_CD = sign name + code (sample "Pass Either Side [5011]"), TYP_NAM = code, **BEARG_NUM = bearing°**, UNIQUE_ID | USE — every road sign with facing, keyless |
| **LTA Traffic Signal Aspect** (traffic-light heads) | d_44cc2bba6131f9057fb92f367eba69ed | LTA | GEOJSON · 16 MB · 2026-10-04 | TYP_NAM, BEARG_NUM, UNIQUE_ID | USE — signal heads with bearing (replaces OSM `highway=traffic_signals` nodes for rendering; keep OSM for the graph) |
| **LTA Lamp Post** | d_ca109de3e83efdd9a10bc5f3dda70a98 | LTA | GEOJSON · 41 MB · 2026-10-04 | LAMPPOST_NUM, UNIQUE_ID | USE (+ SLA Lamp Post d_1ad7921e25264140dc361e193c095c52, 89 KB, LAMPPOST_NUMBER + STREET_NAME, State-land posts) |
| LTA Word Marking · Arrow Marking · Lane Marking | d_dfd0b6e8d5e82643d8278690e576a523 · d_2771fb949ceea676dd3eecade3830c5b · d_fa71cc0c433275f4d2b0133358cc4fbf | LTA | GEOJSON · 10 / 41 / **283 MB** · 2026-10-04 | DESC_TXT, DESC_CD, BEARG_NUM / TYP_CD, TYP_NAM, BEARG_NUM / TYP_CD, TYP_NAM | USE (word+arrow now; lane marking = phase 2, 283 MB) |
| LTA Kerb Line · Guardrail · Retaining Wall | d_45d62178079823aea49a2a7d3d7803c7 · d_b4d95c3f6955fa8ddbd81682049512e2 · d_d0682093ceacbbddca72e787dfcc3fc4 | LTA | GEOJSON · **243 MB** (2024) / 8.5 MB / 1.3 MB | KML-style / UNIQUE_ID | USE later (kerb lines = true carriageway edges for drive mode; phase 2) |
| LTA Vehicular Bridge/Underpass/Flyover | d_97268dd70d5634bbed12c7845852ec4b | LTA | GEOJSON · 1.2 MB · 2026-10-04 | STRUCTURE_NAME, TYP_CD | USE — named flyovers/underpasses → elev/depth hints for roads |
| LTA Bus Stop | d_3f172c6feb3f4f92a2f47d93eed2908a | LTA | GEOJSON · 1.8 MB · 2026-10-04 | BUS_STOP_NUM (code), BUS_ROOF_NUM — **no names** | USE; names from E1 `roads/bus_stops_osm.json` by code, or DataMall BusStops (key) |
| Bus routes / services | — | LTA | — | — | **NEEDS KEY** — only DataMall `BusRoutes`/`BusServices`/`BusStops` (JSON API, AccountKey); data.gov.sg has no route geometry (Bus Stop Chinese Names d_54592963dbd23464b875379a21c2cfe9 CSV is names only) |
| LTA MRT Station Exit | d_b39d3a0871985372d7e1637193335da5 | LTA | GEOJSON · 212 KB · 2026-12-16 | STATION_NA, EXIT_CODE (sample "ANG MO KIO MRT STATION", "Exit C") | USE → `rail/stations.json` exits |
| Cycling Path Network | d_8f468b25193f64be8a16fa7d8f60f553 (+ MP2025 SDCP Cycling Network d_8fd4e04e7058ee19521d123caf28a855, planned) | LTA / URA | GEOJSON · 4.8 MB · 2026-07-12 / 11.9 MB | CYL_PATH, AGENCY_MAINT / PRP_STATUS | USE |
| LTA Taxi Stop · Bicycle Rack · Gantry (ERP) · Road Camera · MCE KPE Speed Camera | d_fa1896e73ded89dd513788d501d45033 · d_937424cca6d1617288a82a7aeb89f76d · d_753090823cc9920ac41efaa6530c5893 · d_147f4906651f5b32925dfe6560296161 · d_6e33866de96454529f98b5d99d21a5db | LTA | GEOJSON · 6–235 KB | TYPE_CD, TYPE_CD_DE / KML-style | USE |
| LTA Parking Standards Zone · Silver Zone · School Zone | d_e36b7c1dfe770ef8ebcd3ace81eb9402 · d_dc343c021aa470fc71da90d31e552a9a · d_abf023b38d9bc451484e3d67b562bc5c | LTA | GEOJSON · 2.0 MB / 172 KB / 211 KB | PARKING_ZONE, STATION_NAME / KML-style | USE |
| Speed limits | — | LTA | — | — | **NOT AVAILABLE** anywhere (DataMall has no speed-limit layer either). Keep OSM `maxspeed` + class defaults (CONTRACT §3.2); School/Silver Zones imply 40 km/h |
| Road network centrelines with names | d_95a29fbb10cf94a3c263d33861d7b6c6 MP2019 Road Graphic (5.8 MB, TYPE only) + d_93f8f9b3a463fc491b25d9a49f1dc654 Road Name text (11.5 MB, TEXTSTRING/ANGLE labels) (+ amendments d_fc51c8e2af0691c60a8fb3359a7d6a25, d_05c01c4d790989db80a58c4a24378c04) | URA | GEOJSON | TYPE / TEXTSTRING | USE for geometry only — names are label fragments (see `docs/SOURCES_GEO.md`); OSM stays the road-name truth. DataMall `RoadSectionLine` (key) is the official named centreline |
| DataMall Geospatial Whole Island layers **not** mirrored on data.gov.sg | IDs: RoadSectionLine, Footpath, CoveredLinkWay, RoadCrossing, RoadHump, SpeedRegulatingStrip, Bollard, Railing, ControlBox, DetectorLoop, ConvexMirror, PassengerPickupBay, PedestrainOverheadbridge_UnderPass, RailConstruction, StreetPaint, TrainStation (16 of 34) | LTA | SHP via `GeospatialWholeIsland?ID=` | — | **NEEDS KEY** (owner's `LTA_ACCOUNT_KEY`, phase 2). The other 18 IDs are the keyless data.gov.sg layers above |

### Parking, EV
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| HDB Carpark Information | d_23f946fa557947f93a8043bbef41dd09 | HDB | CSV · 299 KB · 2026-12-01 | car_park_no, address, x_coord, y_coord (SVY21), car_park_type, type_of_parking_system, short_term_parking, free_parking, night_parking, car_park_decks, gantry_height, car_park_basement | USE (+ keyless realtime `Carpark Availability` API d_ca933a644e55d34fe21f28b8052fac63 for lane L1) |
| HDB Car Parks Outlines · URA Parking Lot · Capacity of URA Parking Places · NParks Car Park Lots · JTC Carpark Information | d_7e8ecc485c30c0f22eb323f02b9075f1 · d_d959102fa76d58f2de276bfbb7e8f68e · d_9bf8620ecfdc8a5f8f77e3f02160af5c · d_d5594e4c43e838380155f05f53f58567 · d_3b0c377cde41041c93f893d0a92e9fe7 | HDB / URA / NParks / JTC | GEOJSON 45 MB / 27 MB / 311 KB / 6.4 MB · CSV 3 KB | ENTITYID / TYPE, LOT_NO, PP_CODE, PARKING_PL / PP_CODE, NO_CAR, NO_H_VEHIC, NO_MCYCLE / TAG_NUMBER / same as HDB CSV | USE (per-lot polygons for URA street parking!) |
| EV chargers | — | LTA | — | — | **NEEDS KEY / unverified**: not on data.gov.sg (searched); DataMall Static Datasets page lists "Electric Vehicle Charging Points Information" (download link not probed) — check format when the owner's key exists |

### Buildings, land, cadastre, utilities, borders
| Layer | id | publisher | fmt · size · updated | fields | Verdict |
|---|---|---|---|---|---|
| **MP2025 Land Use Layer** (parcels) | d_a8c3546b26712e35021f3a681d0353ae (+ amendment d_7a03324bed531cdff76a16239b0e84e1, 2026-12-07) | URA | GEOJSON · **185 MB** each · 2026-03-25 | LU_DESC, LU_TEXT, GPR, WHI_Q_MX, GPR_B_MN | USE — parcel-level class for every building (`bld.lu`): PLACE OF WORSHIP, CIVIC & COMMUNITY INSTITUTION, HEALTH & MEDICAL CARE, EDUCATIONAL INSTITUTION, UTILITY, PORT / AIRPORT, SPECIAL USE (military), TRANSPORT FACILITIES, CEMETERY… (URA vocabulary — confirm on fetch). The existing `web/geo/landuse.geojson` is MP2019 dissolved to 33 classes, too coarse for per-building tagging |
| MP2025 Building Layer (+ amendment) | d_255551acbbce32df735e14d62e067e4f · d_15dd877587e74558f4ca31e7b3fdcc09 | URA | GEOJSON · 58 MB each · 2025-12-29 / 2026-10-21 | BLDG_TYPE | USE (already partly in `web/geo/buildings_all.geojson`; the amendment is newer) |
| MP2025 SDCP Building Height Control (+ Text, Relaxation) | d_0720d955bce304046d173d9e2a309652 · d_3820c6a8079729a29298aca1a31fbe41 · d_589ccebd916d98b7dbadb61d351a1dd4 | URA | GEOJSON · 4.3 MB · 2026-09-02 | HT_CTL_TXT (storeys / m AMSL), HT_CTL_TYP | USE — cap for estimated heights (`he`=1 buildings must not exceed the control) |
| HDB Existing Building · Under Construction Buildings · Buildings Lines Details · Closed Buildings | d_16b157c52ed637edd6ba1232e026258d · d_e4aaf26891bfe398666f7a96fe81a972 · d_b713993fbf0d147ad4a009a1c1db3bd6 · d_fa7159e32843947846e4d756d1aa4d7f | HDB | GEOJSON · 56 / 4.8 / 0.8 MB · 2026-11-06 | BLK_NO, ST_COD, ENTITYID, POSTAL_COD | USE (existing already fetched; under-construction = new) |
| JTC Building · Estate Name Boundary · Business Park Land · Road Kerb Line | d_db12567505086c5319ba8b95ff195ba2 · d_0e6c5a63613b812b7240612c5d837a82 · d_7555d52fb87e75da7397bd65d4f107dd · d_d37a5c5615eb1d03f2ce8876522414fc | JTC | GEOJSON · 3.8 / 1.5 / 0.4 / 8.0 MB | KML-style / ESTATE_NAME / LANDUSE, GPR, GFA | USE (industrial estates incl. Jurong Island buildings) |
| SLA Dwelling Information | d_e4495201ba4f77fa2ef9855bad6d2cd1 | SLA | GEOJSON · 597 KB · 2026-12-13 | POSTAL_CODE, HOUSE_BLK_NO, STREET_NAME, D_TYPE, NO_OF_UNITS | USE — residential postal-code → point geocoder (partial; see §3) |
| SLA Cadastral Land Parcel · Airspace Parcel · State Reserve · Vacant State land · Land Survey District | d_e7395d743076a2bcc487b0d12b9bf33b (141 MB) · d_4522da5e03b0051cd3f5b0f1ab9557e3 · d_0436cc1b096c5da4aa2362f90bcaf935 · d_408e0ce796d119ea87b93b2d3402e134 · d_96d733f5e505749107ebd836d04875fe | SLA | GEOJSON | LOT_KEY / ASSET_DESC, CATEGORY, DGP_DESC | USE (optional; lot boundaries for phase 3) |
| SLA street / postal boundaries | — | SLA | — | — | NOT AVAILABLE (no postal-sector or street polygon layer; MP2025 Street Block d_386e331f79c9fb331f32081fc5647439 is the nearest) |
| Pulau Ubin / Tekong restricted areas · military camps | — | MINDEF / SLA | — | — | NOT AVAILABLE (MINDEF publishes only FCC d_263beaeee450c77eb95c949df5bd274c, SAFRA d_b0c7a065104744ecfbc21e93c226ee5c, IPPT d_2d3e941d7be6c7ede34b9d13d5ef2544). Fallback: MP2025 Land Use `SPECIAL USE` parcels (unnamed) + National Map coastline polygons (PULAU TEKONG) + OSM `landuse=military` (E1) |
| Airports / airbases | — | CAAS | — | — | NOT AVAILABLE (no CAAS geodata). Fallback: National Map Polygon `Layers/Airport_Runway` (3 polygons) + MP2025 Land Use `PORT / AIRPORT` + OSM aeroway (E1 `aero/aero.json`) |
| Ports, anchorages, fairways, port limits | — | MPA | — | — | NOT AVAILABLE (0 MPA geodatasets on data.gov.sg; MPA port-limit/anchorage charts are PDF notices). Fallback: OSM seamarks (E1 `ports/ports.json`); live ships need the owner's aisstream key (lane L1) |
| Electrical substations · pipelines · gas · sewer · telecom exchanges | — | EMA / SP / PUB / IMDA | — | — | NOT AVAILABLE (EMA publishes consumption statistics only; PUB no DTSS geometry; IMDA only `Wireless HotSpots` d_d8644084f8b54f851a1acbb2f04d5089, 1.6 MB, KML-style). Fallback: MP2025 Land Use `UTILITY` parcels + OSM `power=*`/`man_made=pipeline` (E1) + lane R2's researched alignments (`underground/known.json`) |
| Other small civic layers found (optional POIs) | Licensed premises for petroleum products (petrol stations) d_f5db74053e49ce79039f1b13549d1efb · Funeral Parlours d_054b67adc211306beaf5c005be8f5381 · Active Cemeteries d_4a9b83ee745c10c3aa5829fb80e09d9c · Crematoria d_7c7c57950ceda95e8efa6cec46029b5d · Dedicated Columbaria d_9b0752e9d3f1f9d957d5d8be2b58dfff · Waste Disposal Site d_4b6f69760d43000af97708ca7367c334 · Waste Treatment d_b494a1190d9968608705f4fdd66a7fbf | Customs / NEA | GEOJSON · 2–114 KB | NAME, ADDRESS* / KML-style | USE |

### OneMap (SLA) — recorded for completeness
| Item | Status 2026-12-23 |
|---|---|
| Themes API (`/api/public/themesvc/getAllThemesInfo`, `retrieveTheme?queryName=`) | NEEDS KEY — 401 without token; theme list therefore unverified (hospitals, mosques, etc. are known OneMap themes but not confirmed here) |
| Search / geocode (`/api/common/elastic/search`) | NEEDS KEY — 401 without token (was keyless 2026-09-03) |
| Static map (`/api/staticmap/getStaticImage`) | keyless, 200 image/png (64×64 test) |
| Raster tiles (`/maps/tiles/{style}/{z}/{x}/{y}.png`) | keyless, in use by `web/map.js` with "OneMap © SLA" |
| 3D | none public (onemap3d.gov.sg → onemap.gov.sg; `/3d` 404) |

## 3. Fetch plan for lane E2 (ordered by value to the twin; all keyless unless marked)
Budget: ~2.1 GB served bytes across the 161 probed datasets; the plan below fetches ≈ 560 MB in tiers 1–4 (fits the 2 GB raw
cap with E1's OSM extract if intermediates are deleted). Use `dgs_open.download_bytes(id)` (20-s spacing → ~35 files = 12 min)
and delete each raw file once tiled. Join rule: official point/polygon → nearest building footprint within 25 m → `bld` key
(`pois[].bld`), else standalone POI. SVY21 fields → `pyproj.Transformer.from_crs(3414, 4326)`.
1. **Signage & street furniture (≈170 MB)** — LTA Traffic Sign (58 MB), Traffic Signal Aspect (16), Lamp Post (41), Word
   Marking (10), Arrow Marking (41), Vehicular Bridge/Flyover (1.2), Taxi Stop, Gantry, Road Camera, School/Silver/Parking
   zones → `js/signs.js` input: per tile `[dx,dy,bearing,code,text]`; signal heads replace OSM nodes for rendering.
2. **Land-use parcel class (185 MB, one pass)** — MP2025 Land Use Layer → point-in-polygon every `bld` centroid → `lu`
   (worship, civic, health, education, utility, port/airport, special use, cemetery…); also fills the NOT AVAILABLE rows
   (worship, government, military, airports, utilities) with footprints. Keep a 2 MB dissolved copy for the areas module.
3. **POIs (≈12 MB total)** — SPF Establishments + NPC Boundary; Fire Stations, SCDF HQs, Fire Posts/Shelters/AEDs (CSV →
   geocode); CHAS Clinics, Polyclinics, Eldercare, Pharmacies; MOE schools (CSV → geocode) + Pre-Schools + Student Care;
   Libraries; CC/RC/CDC/Constituency Offices; Hawker Centres + Market stall counts; Sport facilities + HPB layers; Social
   Service Offices/Agencies, NEA Offices, CPF, HDB Branches; Historic Sites, Monuments, Conservation Areas, Conserved
   Buildings, UNESCO; Tourist Attractions, Hotels; petrol stations, after-death facilities, waste sites; Wireless hotspots.
   → `pois/pois.json` cats per CONTRACT §3.7 (`src` = "<agency> via data.gov.sg"); parse KML-style `Description` tables.
4. **Transport (≈8 MB)** — LTA Bus Stop (codes; names via E1 OSM by code), MRT Station Exit → `rail/stations.json.exits`,
   Cycling Path Network → `roads` class `cycleway` with `src` official.
5. **Nature (≈50 MB)** — NParks Parks & Nature Reserves, Park Facilities, Tracks, MP2019 PCN line, MP2025 Park + Nature
   Reserve boundary, Heritage Trees (→ `nature/trees` with `coverage: "heritage"`), Tree Conservation Areas, Heritage Road
   buffers, CIB/allotment/therapeutic gardens, landscaped rooftops.
6. **Water (≈16 MB)** — MP2025 Waterbody polygons + SLA National Map Polygon (names: join by overlap) + ABC Waters + PUB
   sensors/CCTV → `utilities/water.json` (`kind` from NAME: RESERVOIR/CANAL/RIVER/POND/LAKE/MARSH/DRAIN).
7. **Buildings extras (≈130 MB)** — MP2025 Building amendment (58), Building Height Control (4.3) as a cap on `he`=1
   heights, HDB Under Construction (4.8), JTC Building (3.8) + Estate names, SLA Dwelling Information (postal → units).
8. **Parking (≈80 MB)** — HDB Carpark CSV + Outlines, URA Parking Lot + Capacity, NParks lots, JTC.
9. Phase 2 (big or keyed): LTA Kerb Line (243 MB), Lane Marking (283 MB), SLA National Map Line (311 MB, stream + keep
   wanted folders), Cadastral parcels (141 MB), Coastal habitat map (69 MB); DataMall RoadSectionLine/Footpath/
   CoveredLinkWay/RoadCrossing/RoadHump/SpeedRegulatingStrip/TrainStation + BusRoutes + EV chargers (owner key); OneMap
   themes for hospitals/worship (owner token); Trees.SG only after an owner decision (§2).
Geocoding CSVs without coordinates (MOE schools, Fire Posts, Shelters, AED CSV): OneMap search now needs a token, so
phase 1 = postal-code join against HDB Property Info + SLA Dwelling Information + OSM `addr:postcode` (E1), then name match
to OSM school polygons; unmatched rows are listed in the ETL log, never guessed.

## 4. LTA DataMall Geospatial Whole Island — Annex E (guide v6.11, 30 Oct 2026), all 34 IDs
ArrowMarking*, Bollard, BusStopLocation*, ControlBox, ConvexMirror, CoveredLinkWay, CyclingPath*, DetectorLoop, ERPGantry*,
Footpath, GuardRail*, KerbLine*, LampPost*, LaneMarking*, ParkingStandardsZone*, PassengerPickupBay,
PedestrainOverheadbridge_UnderPass, RailConstruction, Railing, RetainingWall*, RoadCrossing, RoadHump, RoadSectionLine,
SchoolZone*, SilverZone*, SpeedRegulatingStrip, StreetPaint, TaxiStand*, TrafficLight*, TrafficSign*, TrainStation,
TrainStationExit*, VehicularBridge_Flyover_Underpass*, WordMarking*. (* = also published keyless on data.gov.sg, §2.)
Call: `GET https://datamall2.mytransport.sg/ltaodataservice/GeospatialWholeIsland?ID=<ID>` with header `AccountKey`;
answer = a time-limited link to a SHP zip; cadence quarterly.

## 5. Honest gaps and what was checked
- No official all-trees open dataset; no hospitals, places of worship, embassies, government-building, military, airport,
  port/anchorage, substation/pipeline/telecom or speed-limit geodata on data.gov.sg (5,627 names searched, regex per topic).
- Many SLA-converted layers (KML origin) carry only `Name` + `Description` (HTML table) — attributes exist but need parsing.
- Sizes are served-file bytes from the metadata API; feature counts were not measured except where a sample or the
  ArcGIS count endpoint gave one.
- Not probed: DataMall static EV-charger file (no key needed but URL not captured), OneMap theme list (token), the folders
  beyond the first 6 MB of SLA National Map Line.
