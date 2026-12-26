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

## 6. Block for SOURCES_TWIN.md (rewritten for the decision in section 8; appended there 2026-12-27)

```markdown
## 5. Terrain decision (2026-12-26, served from 2026-12-27)
Full detail: docs/twin/TERRAIN_SOURCES.md section 8.
- Serving: bare-earth ESTIMATE v2 (`cop_full_c5`) made by this project from Copernicus GLO-30 (row 8a). Not a surveyed DTM; badge APPROX.
- FABDEM V1-2: REJECTED on licence (CC BY-NC-SA 4.0: non-commercial, share-alike).
- GEDTM30, DeltaDTM, DiluviumDEM (rows 8c-8e): evaluated, not serving. The SRTM-type grid (row 8b) is the legacy fallback.
- SLA Vertical Control (row 8f): positions only, no heights, not used. No open Singapore DTM or LiDAR found.
- Trees: only NParks Heritage Trees is open. Trees.SG: do not fetch or scrape.
```

## 7. Not confirmed

- FABDEM: zip size, whether a login is needed (data.bris reset the connection 3 times), accuracy from the original paper.
- DeltaDTM paper (Nature 503, PMC bot check): cut-off and accuracy rest on search excerpts.
- NASADEM and JAXA product pages were partly unreachable (403, 503, redirects).
- No source was checked against real Singapore ground heights.

## 8. Decision 2026-12-26: estimate v2 on Copernicus GLO-30

**Serving: variant `cop_full_c5`, terrain.json model "bare-earth estimate v2".** It is still an estimate, not a survey. This replaces the FABDEM
recommendation in sections 1 and 3. heights.bin md5 `9989ef1e2c1441a57f90e4a2bb126411`; put in place 2026-12-27. It replaced the first v2 build of
the same day (01:18, md5 `c71fef7f2819643ad2ce72cddeb3b512`): same variant and flags, wider land outline. 58,437 cells differ; none of the 91 scored points moved.

### What was compared
- **Source round** (state/twin/TERRAIN_EVAL_2026-12-26.md): today's SRTM-type grid, GLO-30, GEDTM30 v1.2, DeltaDTM v1.1 and DiluviumDEM v1.0 as
  downloaded. No raw source was a clear gain, so nothing was adopted.
- **Variant round 1** (state/twin/TERRAIN_VARIANTS_2026-12-26_round1.md): clean-up variants on GLO-30 and GEDTM30. Pick: `cop_full_c10`.
- **Variant round 2** (state/twin/TERRAIN_VARIANTS_2026-12-26.md): 10 rebuilt variants, one fixed building check, and a canopy sweep of 5, 10 and 15 m. Pick: `cop_full_c5`.

### Scoreboard in brief
MAE = average size of the error against published heights, metres. Primary = 25 points that are not OSM spots; all = 91 points.

| Grid | Primary MAE | All-points MAE | Surveyed-summit MAE (n 10) | Land under 1 m % | Result |
|---|---|---|---|---|---|
| old grid (`srtm_bare`) | 3.981 | 8.947 | 5.878 | 14.97 | baseline |
| `cop_raw` (no clean-up) | 4.171 | 6.685 | 6.54 | 6.87 | out: building bumps |
| **`cop_full_c5`** | **2.713** | **5.997** | **3.656** | **5.97** | **serving** |
| `cop_full_c10` | 2.648 | 6.841 | 3.993 | 6.00 | lost the canopy sweep |
| `cop_fp1_c10` | 2.812 | 6.913 | 4.52 | 5.95 | second |
| `ged_fp1` (GEDTM30) | 3.340 | 7.018 | 5.00 | 4.81 | had to win by 1.0 m, did not |

Gain over the old grid: +1.268 m on the primary points (90 % interval 0.169 to 2.436), +2.950 m on all points. The rule for fewer than 30 primary
points asks for a primary gain above 0 and an all-points gain of at least 1.0 m: met.

### Why FABDEM was rejected
CC BY-NC-SA 4.0 bars commercial use and would put the derived grid under the same share-alike terms. The site must stay free to be used
commercially, so it was not downloaded or scored.

### Clean-up steps now in pipeline/twin/build_terrain.py
1. **Buildings:** footprints widened by height (ceil(h / 20 m) cells, 1 to 12) plus dense clusters, filled from the open ground around them.
2. **Forest:** the higher of that fill and the surface minus a **5 m** canopy (half on the edge cell), then 3x3 smoothing.
3. **Pits and sea on land:** land cells below 0 m, or read as sea (0.2 m or less), refilled from known land around them, at least 0.5 m.
4. **Platform floor:** only in reclaimed zones finished after the source was flown (2011-2015), and only where the source reads under 1 m.
   Levels: Tuas Port 5 m, Pasir Panjang 4 m, Tekong polder 1 m. These are floor values, not measurements.
5. **Water:** each reservoir, lake, pond and named waterbody gets one level, the 10th percentile of the dry ring around it.

**Land outline (what counts as land in steps 3 and 4):** the SLA outline plus the OpenStreetMap coastline (data/twin/nature/coastline.json, extract
2026-12-22, ODbL). It is the default of every v2 build, with no flag. OpenStreetMap adds 48,441 cells to the 2,038,650 official ones.
- Mapped water is taken out of what OpenStreetMap adds (34,388 cells: lagoons, Marina Reservoir, the polder basin).
- Only Singapore outlines are used: 15 foreign rings (32,741 cells) and 5 open chains cut by the extract edge are left out.
- terrain.json `land_mask` records the sources and the counts, in all and per reclaimed zone.

### Known limits
- **Tekong polder: gap closed.** Before, the official outline missed most of it and it was drawn as sea. The land mask now adds the
  OpenStreetMap coastline, and the zone box was widened east to 104.045 (`bbox_note` in the truth file) so the whole mapped polder is covered:
  step 4 raised 8,086 cells to the assumed 1 m level; the dike is not modelled. Cells the source measured at 1 m or more (older Tekong land inside
  the box) are left as measured.
- **Tuas Port:** the boxes of Phase 1 and Phase 2 in the truth file were widened to cover the port land, Phase 2 as far as 103.645 E / 1.275 N
  (`bbox_note` there). Step 4 raised 25,066 and 15,531 cells to the assumed 5 m. 633 and 7,811 land cells stay below 5 m because the source
  measured them at 1 m or more.
- **OpenStreetMap land is not checked on the ground.** Outside the floored zones its height is a fill from nearby land; 28,567 of the 48,441 added
  cells still read under 1 m.
- Forested hills read high: Bukit Timah +7.0 m, against +4.3 m before. East Coast Park is rougher (stdev 4.31 to 5.36).
- Low ground is less certain: under 30 m the gain is +0.48 m (90 % interval -0.68 to 1.64). 10 of 91 points are worse than before by more than 3 m.
- `cop_full_c5` and `cop_full_c10` are close (0.065 m on the primary points). No surveyed benchmark with heights was available.
- **Re-scoring:** terrain_eval.py reads its `srtm_bare` / `srtm_surface` baseline from legacy_srtm_2026-12-26/. Keep that folder: without it the
  script falls back to the served folder, which holds v2, and the baseline is wrong.

### Licence obligations (Copernicus GLO-30, free and open)
1. Show the notice: `produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved`
2. Show the liability sentence with it: `The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.`
3. Licence: https://spacedata.copernicus.eu/en/web/guest/collections/copernicus-digital-elevation-model/#Licencing (text read for section COP-DEM-GLO-30-F: the PDF in terrain.json `licence_url`).
4. **Passing the grid on** (publishing heights.bin counts) must pass the same obligations to the receiver. Do not suggest endorsement.

terrain.json carries both texts (`attribution`, `licence_notice`); web/twin/js/main.js puts both in the attribution strip. The building and forest
masks and part of the land outline come from OpenStreetMap (ODbL), which the strip credits separately.

### Rebuild
`bash pipeline/twin/dev/terrain_rebuild_v2.sh` builds into data/twin/terrain/rebuild_v2/ and compares md5; it never writes the served files.
Its two steps, from the repo root:
```bash
data/twin/raw/.venv_terrain/bin/python -I pipeline/twin/dev/terrain_fetch_copdem_glo30.py --offline   # drop --offline if the raw tiles are missing
python3 -I pipeline/twin/build_terrain.py \
  --surface-npy data/twin/terrain/candidates/copdem_glo30/heights_f32.npy --source-meta data/twin/terrain/candidates/copdem_glo30/meta.json \
  --source-years 2011-2015 --canopy-m 5 --pit-fill --platform-floor state/twin/TERRAIN_TRUTH_2026-12-26.json --water-flatten \
  --variant-name cop_full_c5 --out data/twin/terrain/rebuild_v2
```
Checked 2026-12-27: step 2 gives md5 `9989ef1e2c1441a57f90e4a2bb126411`, the same as the served file. The land outline needs no flag, but it needs
data/twin/nature/coastline.json and data/twin/utilities/{water_official,water}.json; a newer copy of any of them changes the md5.
`pipeline/twin/build_twin.sh --terrain` runs the same script and leaves an existing served grid alone.
**Do not use `--terrain-legacy`:** it runs the old AWS-tile build and overwrites the served grid.

### Rollback
The old files are in data/twin/terrain/legacy_srtm_2026-12-26/ (heights.bin md5 `e943d34de7099c802b3f8431ae831005`). From the repo root:
```bash
cp -p data/twin/terrain/legacy_srtm_2026-12-26/{heights.bin,heights_surface.bin,terrain.json} data/twin/terrain/
```
Then reload the page. The strip goes back to the USGS / Mapzen credit by itself. To return to v2, copy the same three files from
data/twin/terrain/variants2/cop_full_c5/. The first v2 build (before the wider land outline) is kept in data/twin/terrain/previous_v2_2026-12-26/.
