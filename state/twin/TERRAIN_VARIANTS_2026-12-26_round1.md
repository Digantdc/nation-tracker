# Singapore twin terrain: variants scored and pick rule applied (2026-12-26)

**Pick: `cop_full_c10`.** It is the top eligible variant and meets the adoption test.
Written by `pipeline/twin/dev/terrain_eval.py --variants`; every number and point value is in `TERRAIN_VARIANTS_2026-12-26.json`. Heights in metres. Error = grid minus published height. MAE = average size of the error. Gain = baseline MAE minus variant MAE, so positive is better.

## Why

- On the 25 primary points the average error falls from 3.98 to 2.65: gain 1.33, 90 % interval 0.35 to 2.35. 16 of the 25 points improve.
- On all 91 points it falls from 8.95 to 6.85: gain 2.10. The rule needs a primary gain above 0 and an all-points gain of at least 1.0 when there are fewer than 30 primary points.
- Building bumps are no worse: residue p90 1.23 to 1.05, wide ring p90 2.78 to 1.99. Runways and reservoirs are flatter: stdev 5.21 to 1.05.
- Land shown under 1 m falls from 14.97 % to 8.95 %.
- No surveyed benchmark was available (the SLA file has no heights), so this rests on published summit and airport heights. All variants were scored on the same few points, so the best one's gain is somewhat flattered.

## The variants

| Variant | Base | Steps |
|---|---|---|
| srtm_bare | SRTM-type tiles | the served grid: full building pass, forest step with 15 m canopy |
| cop_raw | copdem_glo30 | surface; pit fill |
| cop_fp1 | copdem_glo30 | surface; footprints + 1 cell interpolated; no forest step; pit fill; platform floor |
| cop_fp1_c5 | copdem_glo30 | surface; footprints + 1 cell interpolated; forest: max(interpolation, surface − 5 m canopy, half on the edge cell), 3×3 smoothing; pit fill; platform floor |
| cop_fp1_c10 | copdem_glo30 | surface; footprints + 1 cell interpolated; forest: max(interpolation, surface − 10 m canopy, half on the edge cell), 3×3 smoothing; pit fill; platform floor |
| cop_fp1_c15 | copdem_glo30 | surface; footprints + 1 cell interpolated; forest: max(interpolation, surface − 15 m canopy, half on the edge cell), 3×3 smoothing; pit fill; platform floor |
| cop_full_nf | copdem_glo30 | surface; building pass; no forest step; pit fill; platform floor |
| cop_full_c10 | copdem_glo30 | surface; building pass; forest: max(interpolation, surface − 10 m canopy, half on the edge cell), 3×3 smoothing; pit fill; platform floor |
| ged_fp1 | gedtm30_v1_2 | surface; footprints + 1 cell interpolated; no forest step; pit fill; platform floor |

"Platform floor" raises land near buildings or roads to 4 or 5 m in zones reclaimed after the source was flown.

## Scoreboard

| Grid | Eligible | Primary MAE | Primary gain (90 %) | All-points MAE | All-points gain (90 %) | Within tolerance % | Residue p90 | Wide ring p90 | Flat-zone stdev | Land < 0 m % | Land < 1 m % | No data % | Roughness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| srtm_bare | baseline | 3.981 | +0.00 (0.00 to 0.00) | 8.947 | +0.00 (0.00 to 0.00) | 19.8 | 1.23 | 2.778 | 5.213 | 0.0 | 14.97 | 0.0 | 1.109 |
| cop_raw | no | 4.171 | -0.19 (-1.60 to 1.10) | 6.696 | +2.25 (0.80 to 3.63) | 34.1 | 3.79 | 8.914 | 1.065 | 0.0 | 9.35 | 0.0 | 1.596 |
| cop_fp1 | no | 3.519 | +0.46 (-0.79 to 1.64) | 6.476 | +2.47 (1.13 to 3.80) | 38.5 | 0.88 | 3.289 | 1.065 | 0.0 | 8.84 | 0.0 | 1.282 |
| cop_fp1_c5 | no | 2.855 | +1.13 (0.09 to 2.24) | 6.082 | +2.87 (1.88 to 3.91) | 37.4 | 0.86 | 3.274 | 1.047 | 0.0 | 8.88 | 0.0 | 1.135 |
| cop_fp1_c10 | no | 2.812 | +1.17 (0.24 to 2.18) | 6.924 | +2.02 (1.31 to 2.71) | 31.9 | 0.86 | 3.329 | 1.053 | 0.0 | 8.91 | 0.0 | 1.065 |
| cop_fp1_c15 | no | 3.188 | +0.79 (-0.14 to 1.75) | 8.257 | +0.69 (0.08 to 1.24) | 28.6 | 0.87 | 3.358 | 1.067 | 0.0 | 8.93 | 0.0 | 1.027 |
| cop_full_nf | yes | 3.443 | +0.54 (-0.73 to 1.73) | 6.621 | +2.33 (0.99 to 3.68) | 38.5 | 1.13 | 1.997 | 1.063 | 0.0 | 8.88 | 0.0 | 1.226 |
| cop_full_c10 | yes | 2.648 | +1.33 (0.35 to 2.35) | 6.852 | +2.10 (1.40 to 2.78) | 31.9 | 1.05 | 1.994 | 1.051 | 0.0 | 8.95 | 0.0 | 1.01 |
| ged_fp1 | no | 3.364 | +0.62 (-0.81 to 2.17) | 7.04 | +1.91 (0.97 to 2.83) | 26.4 | 0.74 | 3.368 | 1.386 | 0.0 | 7.24 | 0.0 | 0.98 |

Eligibility limits: residue p90 1.532, wide ring p90 3.078, flat-zone stdev 5.213. The rule uses unrounded numbers. Every grid clamps the sea to exactly 0, so "below 0 m" cannot fail; land under 1 m is the informative column.

## Rule trace

- 1 Baseline srtm_bare: primary MAE 3.981 (n 25), secondary 8.947, residue p90 1.232, wide ring p90 2.778, flat-zone stdev 5.213.
- 2 cop_raw: OUT - residue p90 3.795 > 1.532; wide ring p90 8.914 > 3.078.
- 2 cop_fp1: OUT - wide ring p90 3.289 > 3.078.
- 2 cop_fp1_c5: OUT - wide ring p90 3.274 > 3.078.
- 2 cop_fp1_c10: OUT - wide ring p90 3.329 > 3.078.
- 2 cop_fp1_c15: OUT - wide ring p90 3.358 > 3.078.
- 2 cop_full_nf: eligible.
- 2 cop_full_c10: eligible.
- 2 ged_fp1: OUT - wide ring p90 3.368 > 3.078.
- 3 Canopy sweep, surveyed-summit MAE (OSM-summit holdout): cop_fp1 5.221 (7.216), cop_fp1_c5 4.131 (7.120), cop_fp1_c10 4.523 (8.535), cop_fp1_c15 5.054 (10.446). Lowest of all four: cop_fp1_c5; eligible: none.
- 4 Ranking (primary MAE, then secondary, within tolerance, flat zones): cop_full_c10 2.648, cop_full_nf 3.443.
- 5 GEDTM30 margin not needed (only one family is eligible); the top is cop_full_c10.
- 6 Adoption, 25 primary points (fewer than 30): needs primary gain > 0 and secondary gain >= 1.0; got 1.333 and 2.096: met.
- 7 PICK = cop_full_c10.

The pick under other readings of the wording:

| Reading | Primary points | Top | Pick |
|---|---|---|---|
| strict primary: OSM-sourced summits Bukit Brown and Mount Sinai left out | 23 | cop_full_c10 | cop_full_c10 |
| high-confidence points only | 13 | cop_full_c10 | cop_full_c10 |
| canopy sweep without Bukit Timah | 25 | cop_full_c10 | cop_full_c10 |
| canopy sweep on all 12 truth summits | 25 | cop_full_c10 | cop_full_c10 |

## Gain by group (information, not gates)

Each cell: MAE, then gain with its 90 % bootstrap interval (2,000 resamples).

| Group | n | srtm_bare | cop_raw | cop_fp1 | cop_fp1_c5 | cop_fp1_c10 | cop_fp1_c15 | cop_full_nf | cop_full_c10 | ged_fp1 |
|---|---|---|---|---|---|---|---|---|---|---|
| Primary | 25 | 3.981 | 4.17; -0.19 (-1.60 to 1.10) | 3.52; +0.46 (-0.79 to 1.64) | 2.85; +1.13 (0.09 to 2.24) | 2.81; +1.17 (0.24 to 2.18) | 3.19; +0.79 (-0.14 to 1.75) | 3.44; +0.54 (-0.73 to 1.73) | 2.65; +1.33 (0.35 to 2.35) | 3.36; +0.62 (-0.81 to 2.17) |
| Holdout: OSM spots | 66 | 10.828 | 7.65; +3.17 (1.30 to 5.09) | 7.60; +3.23 (1.44 to 4.95) | 7.30; +3.52 (2.24 to 4.84) | 8.48; +2.35 (1.45 to 3.23) | 10.18; +0.65 (-0.06 to 1.39) | 7.83; +3.00 (1.23 to 4.77) | 8.44; +2.38 (1.52 to 3.22) | 8.43; +2.40 (1.28 to 3.52) |
| High confidence | 13 | 2.894 | 1.84; +1.05 (-0.66 to 2.55) | 1.84; +1.05 (-0.66 to 2.55) | 1.57; +1.32 (0.09 to 2.50) | 1.22; +1.67 (0.55 to 2.75) | 1.29; +1.60 (0.50 to 2.68) | 1.84; +1.05 (-0.66 to 2.55) | 1.22; +1.67 (0.55 to 2.75) | 2.39; +0.51 (-1.41 to 2.17) |
| Runway ends | 8 | 3.007 | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.68; +2.33 (1.33 to 3.55) |
| All aerodrome points | 13 | 2.666 | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.62; +1.04 (-0.14 to 2.30) | 1.62; +1.04 (-0.14 to 2.30) | 1.92; +0.75 (-0.50 to 2.06) |
| Surveyed summits | 10 | 5.878 | 6.54; -0.66 (-3.40 to 1.90) | 5.22; +0.66 (-1.58 to 2.82) | 4.13; +1.75 (-0.20 to 3.84) | 4.52; +1.35 (-0.22 to 2.96) | 5.05; +0.82 (-0.84 to 2.55) | 4.94; +0.94 (-1.30 to 3.06) | 3.99; +1.89 (0.30 to 3.40) | 5.06; +0.81 (-2.40 to 3.95) |
| OSM summits (holdout) | 62 | 11.148 | 7.28; +3.87 (2.00 to 5.69) | 7.22; +3.93 (2.23 to 5.58) | 7.12; +4.03 (2.74 to 5.33) | 8.54; +2.61 (1.69 to 3.53) | 10.45; +0.70 (-0.08 to 1.45) | 7.46; +3.69 (2.02 to 5.35) | 8.49; +2.65 (1.76 to 3.53) | 8.51; +2.64 (1.46 to 3.83) |
| Under 30 m | 27 | 5.475 | 5.24; +0.23 (-1.68 to 2.11) | 4.80; +0.67 (-1.09 to 2.37) | 4.55; +0.92 (-0.22 to 2.07) | 4.53; +0.94 (0.11 to 1.79) | 4.46; +1.01 (0.23 to 1.83) | 5.19; +0.29 (-1.50 to 1.94) | 5.01; +0.46 (-0.33 to 1.34) | 4.91; +0.56 (-0.34 to 1.45) |
| 30 m and over | 64 | 10.412 | 7.31; +3.10 (1.29 to 4.80) | 7.18; +3.23 (1.57 to 4.84) | 6.73; +3.69 (2.38 to 4.94) | 7.93; +2.48 (1.56 to 3.38) | 9.86; +0.56 (-0.19 to 1.30) | 7.22; +3.19 (1.53 to 4.82) | 7.63; +2.79 (1.87 to 3.65) | 7.94; +2.48 (1.28 to 3.68) |

## Canopy sweep

| Canopy taken off forest | Grid | Surveyed summits MAE (n 10) | Without Bukit Timah (n 9) | Holdout: OSM summits MAE (n 62) | Same, read as 5x5 max |
|---|---|---|---|---|---|
| none | cop_fp1 | 5.221 | 4.46 | 7.216 | 8.6 |
| 5 m | cop_fp1_c5 | 4.131 | 3.81 | 7.12 | 6.89 |
| 10 m | cop_fp1_c10 | 4.523 | 4.801 | 8.535 | 7.38 |
| 15 m | cop_fp1_c15 | 5.054 | 5.29 | 10.446 | 8.62 |
| none (full building pass) | cop_full_nf | 4.936 | 4.143 | 7.459 | 8.74 |
| 10 m (full building pass) | cop_full_c10 | 3.993 | 4.212 | 8.494 | 7.57 |

Surveyed summits favour `cop_fp1_c5`, and the holdout agrees. All four sweep members fail the wide-ring limit, so the sweep chooses nothing that can be adopted. **No full-building-pass variant with a 5 m canopy was built**, so 5 m against 10 m is untested for the family that won.

## Probe points

| Place | srtm_bare | cop_raw | cop_fp1 | cop_fp1_c5 | cop_fp1_c10 | cop_fp1_c15 | cop_full_nf | cop_full_c10 | ged_fp1 |
|---|---|---|---|---|---|---|---|---|---|
| Bukit Timah summit | 161.8 | 173.88 | 169.89 | 168.33 | 163.33 | 158.88 | 169.89 | 163.33 | 156.98 |
| Raffles Place | 3.41 | 6.91 | 4.6 | 4.6 | 4.6 | 4.6 | 5.0 | 5.0 | 3.96 |
| Dhoby Ghaut | 5.38 | 3.87 | 3.87 | 3.87 | 3.87 | 3.87 | 3.87 | 3.87 | 2.92 |
| Ang Mo Kio Ave 3 | 26.78 | 18.55 | 18.55 | 18.55 | 18.55 | 18.55 | 18.55 | 18.55 | 15.37 |
| Changi Airport | 1.47 | 5.0 | 5.0 | 5.0 | 5.0 | 5.0 | 4.85 | 4.85 | 4.48 |
| Marina Bay (samples point) | 6.37 | 6.94 | 6.94 | 6.94 | 6.94 | 6.94 | 2.94 | 2.94 | 5.4 |
| Marina Bay (probe point) | 1.16 | 6.59 | 5.4 | 5.4 | 5.4 | 5.4 | 2.31 | 2.31 | 4.27 |
| Tuas Port probe | 0.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 6.0 |

The Bukit Timah probe is a bilinear value (published summit 163.63); the other probes have no published height to check against.

## Land under 1 m in reclaimed zones, %

All = every land cell; dry = without water mapped in OpenStreetMap.

| Zone | srtm_bare, all | cop_full_c10, all | ged_fp1, all | srtm_bare, dry | cop_full_c10, dry | ged_fp1, dry |
|---|---|---|---|---|---|---|
| East Coast (Great Reclamation) | 0.22 | 1.83 | 0.81 | 0.12 | 1.52 | 0.82 |
| Marina South and Gardens by the Bay | 22.84 | 30.26 | 13.17 | 15.9 | 11.11 | 9.19 |
| Marina East | 6.84 | 10.78 | 3.99 | 1.41 | 1.81 | 1.11 |
| Punggol foreshore | 15.47 | 12.1 | 6.53 | 10.19 | 5.14 | 1.71 |
| Pulau Tekong south and east | 29.61 | 16.31 | 13.83 | 27.45 | 14.47 | 12.67 |
| Pulau Tekong north-west polder | 78.94 | 20.88 | 20.8 | 77.19 | 20.3 | 20.23 |
| Tuas (JTC, earlier phases) | 51.37 | 17.84 | 17.07 | 51.71 | 18.06 | 17.28 |
| Tuas Port Phase 1 | 100.0 | 83.57 | 83.57 | 100.0 | 83.61 | 83.61 |
| Tuas Port Phase 2 | 100.0 | 31.21 | 31.19 | 100.0 | 31.1 | 31.07 |
| Jurong Island | 55.05 | 12.9 | 6.34 | 55.73 | 13.53 | 6.78 |
| Changi East (runway 3 and T5 land) | 46.92 | 1.52 | 1.32 | 47.91 | 1.5 | 1.35 |
| Changi Airport (first reclamation) | 18.23 | 0.01 | 0.01 | 18.54 | 0.01 | 0.01 |
| Pasir Panjang Terminal | 33.82 | 0.0 | 0.0 | 34.07 | 0.0 | 0.0 |
| All land | 14.97 | 8.95 | 7.24 | 13.21 | 6.91 | 6.06 |

## Primary points: error of each grid

| Point | Published | srtm_bare | cop_full_nf | cop_full_c10 | ged_fp1 | Point | Published | srtm_bare | cop_full_nf | cop_full_c10 | ged_fp1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Bukit Timah Hill | 163.63 | 4.32 | 12.07 | 2.02 | 0.52 | Bukit Gombak | 139 | -0.05 | 0.7 | 0.7 | -2.85 |
| Bukit Panjang hill | 112 | 5.95 | 2.1 | -4.15 | -5.45 | Mount Faber (Faber Point) | 105 | -3.25 | 1.35 | 1.35 | -8.95 |
| Telok Blangah Hill | 93 | 0.0 | 3.9 | 3.9 | -7.85 | Bukit Batok | 99.7 | 6.2 | -3.25 | -6.75 | -10.35 |
| Mount Serapong | 89.81 | -8.91 | 9.69 | -4.36 | -4.16 | Kent Ridge summit | 78 | -6.65 | 2.7 | -3.1 | -7.6 |
| Fort Canning Hill | 48 | 14.15 | 6.15 | 6.15 | 1.35 | Pearl's Hill | 47 | 9.3 | 7.45 | 7.45 | 1.55 |
| Bukit Brown | 48 | -5.05 | 10.8 | 0.1 | -4.0 | Mount Sinai | 36 | 1.05 | -4.85 | -5.1 | -4.55 |
| Changi WSSS ARP (control tower) | 6.66 | 2.67 | -0.47 | -0.47 | 0.63 | Changi THR 02L | 6.64 | 2.19 | -0.64 | -0.64 | -1.04 |
| Changi THR 20R (displaced) | 3.98 | -2.06 | 0.0 | 0.0 | 0.08 | Changi THR 02C | 4.8 | 6.98 | -0.3 | -0.3 | -0.1 |
| Changi THR 20C | 4.8 | 2.05 | -0.8 | -0.8 | -0.63 | Changi THR 02R | 4.77 | -3.21 | 0.42 | 0.42 | -0.9 |
| Changi THR 20L | 4.71 | 0.27 | -0.29 | -0.29 | -0.22 | Seletar WSSL ARP | 14 | -1.36 | -4.01 | -4.01 | -4.86 |
| Seletar THR 03 | 14 | -3.91 | -1.14 | -1.14 | -1.61 | Seletar THR 21 | 5 | 3.39 | -0.19 | -0.19 | -0.85 |
| Paya Lebar Air Base WSAP | 20 | -4.47 | -5.69 | -5.69 | -5.74 | Tengah Air Base WSAT | 15.24 | -1.24 | -2.78 | -2.78 | -3.33 |
| Sembawang Air Base WSAG | 25.82 | -0.86 | -4.33 | -4.33 | -4.94 |  |  |  |  |  |  |

## Caveats

- **What gets worse with `cop_full_c10`.** 8 of 91 points lose more than 3 m: Telok Blangah Hill (+0.0 to +3.9), Mount Sinai (+1.1 to -5.1), Sembawang Air Base WSAG (-0.9 to -4.3), OSM aerodrome Paya Lebar (+3.7 to +7.2), OSM peak 14181070513 (+2.8 to +6.8), Farrer Road peak (-52.3 to -66.0), OSM peak 14209845338 (+6.9 to +11.5), Mount Echo (-0.1 to -4.9). East Coast has slightly more dry land under 1 m.
- Low ground is less certain: under 30 m the gain is +0.46 (-0.33 to 1.34), so no gain is not ruled out. The pick reads low there on average (-4.18).
- **Primary set.** It is the truth points that are not OSM spots, as in round 1. Bukit Timah, Bukit Brown and Mount Sinai also cite OSM nodes; Bukit Timah is high confidence (NParks says 163 m) and counts as surveyed, the other two do not. The readings table shows the pick without them.
- **Bukit Timah tuned the baseline** (its 15 m canopy offset), so that point flatters the served grid.
- **Datums differ by a few decimetres** (SRTM nominally EGM96, Copernicus and GEDTM30 EGM2008, published heights Singapore datum). Nothing was converted; gains of that size mean little.
- **Tuas Port and the Tekong polder are younger than every source.** Their heights are the platform floor or sea, not measurements: Tuas Port Phase 1 still has 83.57 % of its land under 1 m, because the floor only reaches 100 m from a mapped building or road.
- The baseline's flat-zone stdev is inflated by Bedok Reservoir (31.42); without that zone it is 3.76, and the eligibility result is the same.
- The building checks measure the same footprints the clean-up removes, so low residue is partly by construction. Most building heights are estimates.
- Farrer Road peak and P. Biola are missed by over 20 m by every grid; the published point is suspect. They stay in, as the rule says all points.
- Air-base points are the landing area's high point, not the ground at that spot, so every grid tends to read low there.
- Licences were taken as cleared (Copernicus and GEDTM30 allow commercial use with attribution); the texts were not re-read here. The Copernicus notice in the variant's `terrain.json` must be shown if it is served.

Images (hillshades and differences from the baseline): `data/twin/captures/terrain_eval/`, 17 files. No grid was changed and nothing was served.
