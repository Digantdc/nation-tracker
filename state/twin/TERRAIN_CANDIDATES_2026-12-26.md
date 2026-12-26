# Singapore bare-earth terrain: licence check of candidate sources (2026-12-26)

Area: lon 103.53 to 104.15, lat 1.10 to 1.54. Research only, nothing downloaded to the repo. Nothing here has been tested on Singapore heights yet.

## Verdict

- No open official Singapore DTM was found.
- Do not replace the current estimate yet. Fetch DeltaDTM v1.1, GEDTM30 v1.2 and Copernicus GLO-30, score them against the estimate and ground points, then adopt the winner.
- Likely winner (a judgement, not a measurement): DeltaDTM v1.1 below its 30 m clip, GEDTM30 or our own pass above it.

| Pri | Source | Type | Licence | Commercial | Account | Singapore | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | DeltaDTM v1.1 | coastal DTM | CC BY 4.0 | yes | no | partial (up to 30 m) | fetch |
| 2 | GEDTM30 v1.2 | DTM | CC BY 4.0 | yes | no | full | fetch |
| 3 | Copernicus GLO-30 | DSM | Copernicus WorldDEM-30 free licence | yes | no | full | fetch |
| 4 | DiluviumDEM | coastal DEM | CC BY 4.0 | yes | no | partial (up to 80 m) | fetch |
| - | FABDEM V1-2 | DTM | CC BY-NC-SA 4.0 | **no** | not verified | full | skip |
| - | MERIT DEM | DTM-like, 90 m | CC BY-NC 4.0 or ODbL | only under ODbL (share-alike) | form + password | full | skip |
| - | TanDEM-X 30 m EDEM | DSM | DLR licence | **no** | yes | full | skip |
| - | ALOS AW3D30 | DSM | JAXA terms | yes, notify first | not verified | full | skip |
| - | NASADEM | DSM | NASA open data | yes | Earthdata (not verified) | full | skip |
| - | SLA National Map Line | contours | SG Open Data Licence | yes | no | partial | skip (too coarse) |
| - | SLA Vertical Control | points | SG Open Data Licence | yes | no | partial | check as ground truth |

## Licence quotes

| Source | Quote (15 words or fewer) | Page read | Status |
|---|---|---|---|
| DeltaDTM | "DeltaDTM is licensed as CC-BY 4.0." | [4TU record](https://data.4tu.nl/datasets/1da2e70f-6c4d-4b03-86bd-b53e789cc629), README | VERIFIED |
| GEDTM30 | "released under fully open license CC-BY 4.0" | [Codeberg](https://codeberg.org/openlandmap/GEDTM30); [Zenodo](https://zenodo.org/api/records/18887460) says cc-by-4.0 | VERIFIED |
| GLO-30 | "adaptation, modification and combination with other data and information" (a granted right) | [Licence PDF](https://dataspace.copernicus.eu/sites/default/files/media/files/2025-06/copernicus_contributing_mission_data_access_v2_cop_dem_licenses.pdf), section "COP-DEM-GLO-30-F" | VERIFIED |
| DiluviumDEM | licence id "cc-by-4.0" | [Zenodo 8384665](https://zenodo.org/api/records/8329293) | VERIFIED |
| FABDEM | "licensed under a Creative Commons \"CC BY-NC-SA 4.0\" license" | [GEE community catalog](https://gee-community-catalog.org/projects/fabdem/) (third party; Bristol page timed out) | VERIFIED secondhand |
| MERIT | "Users may choose the license appropriate for their intended use." | [Author page](https://global-hydrodynamics.github.io/MERIT_DEM/) | VERIFIED |
| TanDEM-X EDEM | "This license does not grant any commercial use" | [DLR licence](https://geoservice.dlr.de/resources/licenses/tdm30-edited/License_for_the_Utilization_of_TanDEM-X_30m-EDEM_DCM_for_Scientific_Use.pdf) | VERIFIED |
| AW3D30 | "needs to notify JAXA thereof in advance" | [JAXA policy](https://earth.jaxa.jp/en/data/policy/) | VERIFIED |
| NASADEM | "openly shared, without restriction" | [Earthdata catalog](https://www.earthdata.nasa.gov/data/catalog/lpcloud-nasadem-hgt-001), search snippet only (page gave 403) | UNVERIFIED |
| SG Open Data Licence | "whether commercially or non-commercially" | [URA copy of the licence](https://www.ura.gov.sg/eservices-info/maps/acceptance-grant-licence/); data.gov.sg page gave 403 | VERIFIED on URA copy |

## Access details

### 1. DeltaDTM v1.1 (TU Delft / Deltares, published 2024-12-12, DOI 10.4121/21997565.v4)
- Tiles: `DeltaDTM_v1_1_N01E103.tif`, `DeltaDTM_v1_1_N01E104.tif` (listed in the VRT). COG, ZSTD, Float32, 3600 x 3600, block 512, nodata -9999, EPSG:9518 (WGS84 + EGM2008).
- Tiles sit inside `Asia.zip`, 17,279,481,550 bytes, md5 80c229def4abf74e0ca6ed2e0961b42c: https://data.4tu.nl/file/1da2e70f-6c4d-4b03-86bd-b53e789cc629/672eba4c-1334-44c6-8119-8879ded25912
- Over the 400 MB cap: read only the two members by HTTP range on the zip's central directory. **Whether 4TU honours Range requests is UNVERIFIED.**
- Masks: `mask_tiles.zip` (428,178,062 bytes) https://data.4tu.nl/file/1da2e70f-6c4d-4b03-86bd-b53e789cc629/bfe0fbc1-fdf3-40d0-a62c-adc58bfd9478 (255 = clipped).
- Also: VRT `.../1892b825-3e68-4337-9b8c-03fcffe4588b`, tile index `.../60a69899-2e67-4f9f-8761-3b57094acd12`.
- **Coverage rule:** CONTRADICTS the brief's "about 10 m". The v1.1 README and CHANGELOG say the clip is 30 m above EGM2008. The record abstract and the 2024 paper still say 10 m (v1.0).
- Paper: MAE 0.43 m overall for v1.1. Its urban figures for v1.0 disagree between text and table, so do not quote them.

### 2. GEDTM30 v1.2 (OpenGeoHub, 2026-03-06)
- Elevation: https://s3.opengeohub.org/global/dtm/v1.2/gedtm_rf_m_30m_s_20060101_20151231_go_epsg.4326.3855_v1.2.tif
- Uncertainty: https://s3.opengeohub.org/global/dtm/v1.2/gedtm_rf_std_30m_s_20060101_20151231_go_epsg.4326.3855_v1.2.tif
- Mask: https://s3.opengeohub.org/global/dtm/v1.2/gedtm_mask_c_30m_s_20060101_20151231_go_epsg.4326.3855_v1.2.tif
- Index: https://codeberg.org/openlandmap/GEDTM30/raw/branch/main/metadata/cog_list.csv
- Float32 metres, scale 1, nodata 3.4e38. (v1.1 was Int32 with scale 10: do not mix them up.)
- Vertical datum: EGM2008, inferred from "3855" in the file name; not stated in words.
- Global COG only for 30 m: windowed read. Estimate about 30 MB for Singapore including the file index (not measured). Compression not stated. No file size published.
- Caveat: the Zenodo record says "Use for testing purposes only." The licence is still CC BY 4.0.
- No STAC endpoint was confirmed.

### 3. Copernicus DEM GLO-30 (DSM; TanDEM-X 2011 to 2015; EGM2008 / EPSG:3855)
- https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N01_00_E103_00_DEM/Copernicus_DSM_COG_10_N01_00_E103_00_DEM.tif (31,871,871 bytes)
- https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N01_00_E104_00_DEM/Copernicus_DSM_COG_10_N01_00_E104_00_DEM.tif (12,044,289 bytes)
- Required notice when adapted: "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved"
- Also required (Art. 6c): "The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30". No suggestion of endorsement; pass the same duties to onward users.
- The same PDF holds stricter licences for restricted products. Only the "GLO-30-F Full, Free & Open" section applies to the public bucket.

### 4. DiluviumDEM v1.0 (Woodwell, 2023)
- 5-degree zips: https://zenodo.org/api/records/8384665/files/N00E100.zip/content (525,869,512 bytes, md5 e259908922ea52e4b4aa1ed4464e6f27)
- That N00E100 is the cell holding Singapore is inferred from the naming; check `five_deg_grid.zip`.
- Over the 400 MB cap: range read of the zip, or raise the cap for this one file.
- LightGBM correction of GLO-30; pixels above 80 m are masked; water masked. Format inside the zips and nodata value not verified.
- The authors say it struggles where buildings are dense, so it is a comparison, not the lead. [Paper](https://vliz.be/imisdocs/publications/392808.pdf)

## Official Singapore data
- [National Map Line](https://data.gov.sg/datasets/d_10480c0b59e65663dfae1028ff4aa8bb/view): contour lines; a "Contour_250K" path suggests 1:250,000 (inferred from a search snippet). Too coarse for a 30 m DTM.
- [SLA Vertical Control](https://data.gov.sg/datasets/d_c1f2b991f3932fb69b48edcceef54d13/view): keyless download answered at `https://api-open.data.gov.sg/v1/public/api/datasets/d_c1f2b991f3932fb69b48edcceef54d13/poll-download` (returns a one-hour link to `SLAVerticalControl.geojson`). Whether it carries heights is UNVERIFIED. If it does, it is the best free check on every candidate (datum is likely SHD, not EGM2008: confirm the offset).
- No open LiDAR DTM found from SLA, PUB, URA or NParks. OneMap 3D is view-only per a third-party guide. This is "not found", not proof of absence.

## Suggested test before adopting
1. Put all grids on one datum (EGM2008).
2. Score each against SLA control points if they have heights; otherwise flat known areas and water edges.
3. Compare hills (Bukit Timah) and dense blocks (CBD, HDB towns) against the current estimate.
4. Adopt per zone only where a source beats the estimate; keep the estimate elsewhere.
5. Credit: the source's own citation plus the two Copernicus notices above (DeltaDTM, DiluviumDEM and, we assume, GEDTM30 derive from Copernicus).

## Limits of this check
- Used about 13 searches and about 50 fetch calls, over the "about 30 pages" budget (several failed with 403, 503 or timeout).
- Bristol (FABDEM), PeerJ (GEDTM30 paper) and data.gov.sg pages did not load.
- MERIT and FABDEM account and resolution details that are not quoted above are not verified.
