# TERRAIN_SOURCES: bare-earth terrain and open tree data for the Singapore twin (lane T-research, 2026-12-25)

Public pages only, nothing downloaded. Marks: VERIFIED = read on the page today (short quote);
SEARCH = seen only in a search excerpt, treat as unverified; UNVERIFIED = not confirmed.
Verdicts: USE · USE WITH CARE · NO. Not legal advice.

## 1. Answer

- **Yes, there is one:** FABDEM V1-2 (forests and buildings removed). It is **non-commercial and share-alike**.
- **Recommendation for v3:** adopt FABDEM V1-2 while the twin stays non-commercial, after comparing it with today's grid at the six sample points in `terrain.json` and on the hills. Keep today's grid as the fallback.
- **Permissive alternative:** GEDTM30 (CC BY 4.0) is worth the same side-by-side test, but its record carries a testing-only disclaimer.
- **Today's grid:** call it **"bare-earth estimate (filtered from SRTM surface data)"**. Do not call it a DTM, survey or LiDAR ground. Badge APPROX.
- **Trees:** no open all-trees dataset was found. Only NParks Heritage Trees is open.

## 2. Terrain sources

| Source | Verdict | Licence: commercial / credit / share-alike | Type, resolution | Vertical accuracy | Singapore, incl. 164 m hill | Download route and login |
|---|---|---|---|---|---|---|
| FABDEM V1-2 (Univ. of Bristol) | USE WITH CARE | CC BY-NC-SA 4.0: no / yes / yes | Bare-earth estimate, 1 arc-second (about 30 m) | SEARCH: MAE 1.12 m urban, 2.88 m forest (global test sites, quoted second-hand) | Global land, so expected. Hill values not checked | Zip `N00E100-N10E110_FABDEM_V1-2.zip` on data.bris; take tiles N01E103 and N01E104. Login need and zip size UNVERIFIED |
| DeltaDTM v1.1 (Deltares / TU Delft) | NO for v3 (coast cross-check only) | CC BY 4.0: yes / yes / no | Coastal bare-earth, about 30 m (SEARCH) | SEARCH: MAE 0.45 m, coastal cells only | **Coastal only, 10 m + MSL cut-off** (SEARCH). Cannot represent the hills | data.4tu.nl `Asia.zip`, 17.3 GB, plus `mask_tiles.zip` 0.43 GB. No restriction stated. Tile names are in `deltadtm_tiles.gpkg` |
| Copernicus GLO-30 (ESA) | USE WITH CARE (surface input) | Free licence with fixed DLR/Airbus notice; commercial use allowed per SOURCES_TWIN row 8a | **Surface model**, 30 m | VERIFIED: under 4 m absolute, 90 % linear error | Yes (tiles checked 12-23) | AWS `copernicus-dem-30m`, `..._N01_00_E103_00_DEM` and `..._E104_00_DEM`, 44 MB, keyless |
| ESA DTM companion | NO (none found) | n/a | The COP-DEM page lists no DTM product | n/a | n/a | n/a |
| NASADEM HGT v001 (NASA) | NO for this job | SEARCH: openly shared without restriction; cite DOI 10.5067/MEASURES/NASADEM/NASADEM_HGT.001. CC0 UNVERIFIED | Reprocessed SRTM, 1 arc-second; surface behaviour UNVERIFIED on page | UNVERIFIED | Yes (60N to 56S) | `n01e103`, `n01e104`; SEARCH: free Earthdata Login required |
| ALOS AW3D30 (JAXA) | NO for this job | Free, commercial allowed; credit JAXA; JAXA's research-data policy asks for prior notice of commercial use | **Surface model**, about 30 m | UNVERIFIED | Global | JAXA EORC; registration need UNVERIFIED. No official DTM variant found (UNVERIFIED that none exists) |
| AWS terrarium tiles (tilezen/joerd), in use now | USE (input to the estimate) | Attribution required | Over Singapore at z13: SRTM on land, ETOPO1 on water | UNVERIFIED | Yes | `elevation-tiles-prod/terrarium/{z}/{x}/{y}.png`, keyless |
| GEDTM30 v1.2 (OpenLandMap) | USE WITH CARE (test candidate) | CC BY 4.0: yes / yes / no | Global DTM, 30 m | SEARCH: RMSE 10.69 m against GNSS stations (global) | Global except Antarctica | Zenodo 18887460 links 30 m COG on s3.opengeohub.org; exact file URL and size UNVERIFIED. A newer version exists |
| FathomDEM v1.0 | NO | CC BY-NC-SA 4.0 | Bare-earth, 30 m | UNVERIFIED | Covers Asia | Zenodo 14511570 files are restricted; request needs an academic email |
| data.gov.sg / SLA / OneMap elevation | NO (none found) | n/a | No open DTM or LiDAR found. SLA National Map Line holds contours (OFFICIAL_LAYERS.md) at 1:250k | n/a | n/a | SLA has built a national DTM; no open download found |

### Evidence

| Claim | Mark | URL | Quote |
|---|---|---|---|
| FABDEM licence | VERIFIED | https://data.bris.ac.uk/datasets/s5hqmjcdj8yo2ibzi9b4ew3sn/readme.txt | "CC BY-NC-SA 4.0" |
| FABDEM licence label conflict | SEARCH | https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn | "Non-Commercial Government Licence" (platform field; both are non-commercial) |
| FABDEM accuracy | SEARCH | https://arxiv.org/pdf/2611.09854 | no quote captured |
| DeltaDTM licence | VERIFIED | https://data.4tu.nl/datasets/1da2e70f-6c4d-4b03-86bd-b53e789cc629 | "CC BY 4.0" |
| DeltaDTM coastal scope | VERIFIED | same | "below 10 m +Mean Sea Level (MSL)" (abstract) |
| DeltaDTM clipping at 10 m | SEARCH | https://www.nature.com/articles/s41597-024-03091-9 (503 on fetch) | "clipped at 10 m + MSL" |
| GLO-30 is a surface model | VERIFIED | https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM | "Copernicus DEM is a Digital Surface Model (DSM)" |
| GLO-30 free | VERIFIED | same | "available worldwide with a free license" |
| AW3D30 commercial use | VERIFIED | https://earth.jaxa.jp/en/data/2552/index.html | "Commercial Use Allowed (Free of charge)" |
| JAXA notice and credit | VERIFIED (paraphrase) | https://earth.jaxa.jp/en/data/policy/ | no quote captured |
| Terrarium sources | VERIFIED | https://raw.githubusercontent.com/tilezen/joerd/master/docs/data-sources.md | "SRTM globally except high latitudes" |
| Terrarium keyless | VERIFIED | https://registry.opendata.aws/terrain-tiles/ | "No AWS account required" |
| GEDTM30 licence and caveat | VERIFIED | https://zenodo.org/records/18887460 | "Use for testing purposes only" |
| FathomDEM restricted | VERIFIED | https://zenodo.org/records/14511570 | "Attribution Non Commercial Share Alike 4.0" |
| No open Singapore LiDAR | VERIFIED (third party: NUS lab guide) | https://ual.sg/project/open-urban-data-singapore/ | "remains unavailable" |

The terrarium correction: the task brief and older notes say "SRTM/GMTED-derived". Per the joerd table, GMTED is used
at z4 to z6 (and above 60 degrees at z7 to z9), so the z13 grid over Singapore is SRTM on land.

## 3. If FABDEM is adopted: conditions

1. No commercial use of the terrain: no ads, fees or sponsorship around it.
2. The derived `heights.bin` (resampled, merged) is an adaptation: publish it under CC BY-NC-SA 4.0 and say it was changed.
3. Keep it a separate, separately labelled file; do not describe the whole site as under that licence.
4. Show the credit in the attribution strip. Commercial enquiries go to fabdem@fathom.global.
5. Keep the raw zip out of the repo; check free disk before fetching (about 4.4 GB free on 12-23).

## 4. Attribution strings

- **Today's estimate:** `Terrain: bare-earth estimate made from Mapzen / AWS Terrain Tiles — United States 3DEP (formerly NED) and global GMTED2010 and SRTM terrain data courtesy of the U.S. Geological Survey. Building and forest masks © OpenStreetMap contributors (ODbL).`
  (The OSM sentence applies if the masks come from OSM. If sea cells keep ETOPO1 values, add `Global ETOPO1 terrain data U.S. National Oceanic and Atmospheric Administration`.)
- **FABDEM v3:** `Terrain: FABDEM V1-2 (Hawker et al. 2022), University of Bristol / Fathom, CC BY-NC-SA 4.0, resampled. FABDEM is produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved.`
  Link https://creativecommons.org/licenses/by-nc-sa/4.0/ . Check the ending against the dataset readme before shipping.
- **GEDTM30:** `Terrain: GEDTM30 (Ho et al. 2025, PeerJ 13:e19673), OpenLandMap, CC BY 4.0, resampled.`
- **DeltaDTM:** `DeltaDTM v1.1 (Pronk et al. 2024), 4TU.ResearchData, CC BY 4.0.`

## 5. Open tree data

| Source | Verdict | Terms | What it holds | Evidence |
|---|---|---|---|---|
| data.gov.sg Heritage Trees `d_644ff187b6d14d6316f47284a4a6c81f` (NParks) | USE | Singapore Open Data Licence v1.0 | Individual heritage trees only (about 260, per OFFICIAL_LAYERS.md) | VERIFIED https://data.gov.sg/datasets/d_644ff187b6d14d6316f47284a4a6c81f/view "Free forever for personal or commercial use" |
| data.gov.sg Heritage Road Green Buffers, Tree Conservation Area, Parks | USE (areas, not trees) | same | Lines and polygons | SEARCH https://data.gov.sg/collections/1480/view |
| data.gov.sg all individual trees | none found | n/a | No "all trees" or street-tree layer surfaced in search | UNVERIFIED that none exists |
| Trees.SG (NParks) | NO (do not fetch or scrape) | Website terms prohibit copying and reproduction without written consent; no open licence | Very large tree map; NUS guide says it cannot be downloaded | VERIFIED https://ual.sg/project/open-urban-data-singapore/ "cannot be downloaded". NParks terms quote is from OFFICIAL_LAYERS.md (12-23); both NParks pages returned 403 today |
| ExploreTrees.SG and the `sgtreesdata` scrape | NO | Derived from Trees.SG data; no licence from NParks found | Scraped copies | Named by the NUS guide above |

ODL v1.0 (VERIFIED https://data.gov.sg/open-data-licence): use "whether commercially or non-commercially", with
"a conspicuous notice acknowledging the source of the datasets" and a link to the licence.
Credit: `Contains information from data.gov.sg (NParks Heritage Trees) made available under the Singapore Open Data Licence v1.0`.

To get more trees lawfully: ask NParks for written permission, or keep OSM `natural=tree` (ODbL) plus canopy
scattered inside OSM wood polygons, badged SIM or APPROX.

## 6. Block to append to SOURCES_TWIN.md (not yet appended)

```markdown
## 5. Terrain and trees, bare-earth research (2026-12-25, lane T-research)
Full detail: docs/twin/TERRAIN_SOURCES.md.
- FABDEM V1-2: CC BY-NC-SA 4.0, bare-earth 30 m. USE WITH CARE (non-commercial, share-alike); proposed for terrain v3.
- GEDTM30 v1.2: CC BY 4.0, 30 m DTM, "testing purposes only" caveat. Test candidate.
- DeltaDTM: CC BY 4.0, coastal only (10 m cut-off). NO for v3.
- GLO-30, AW3D30, NASADEM: surface or SRTM-type data, not the answer. FathomDEM: files restricted.
- No open Singapore DTM or LiDAR found. Today's grid = "bare-earth estimate" (APPROX).
- Trees: only NParks Heritage Trees is open. Trees.SG: do not fetch or scrape.
```

## 7. Not confirmed

- FABDEM: zip size, whether a login is needed (data.bris reset the connection 3 times), accuracy from the original paper.
- DeltaDTM paper (Nature 503, PMC bot check): cut-off and accuracy rest on search excerpts.
- NASADEM and JAXA product pages were partly unreachable (403, 503, redirects).
- No source was checked against real Singapore ground heights.
