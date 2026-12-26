# Singapore twin terrain, round 2, final pass: rebuilt variants scored and pick rule applied (2026-12-26, re-scored 2026-12-27)

**Pick: `cop_full_c5`.** It is the top eligible variant and meets the adoption test.
Written by `pipeline/twin/dev/terrain_eval.py --variants`; all numbers and point values are in `state/twin/TERRAIN_VARIANTS_2026-12-26.json`. Round 1 is kept in the `_round1` files. Heights in metres. Error = grid minus published height. MAE = average size of the error. Gain = baseline MAE minus variant MAE, so positive is better. The baseline `srtm_bare` is the old SRTM grid (`data/twin/terrain/legacy_srtm_2026-12-26/`), served until 2026-12-27.
## Why
- On the 25 primary points the average error falls from 3.98 to 2.71: gain 1.27, 90 % interval 0.17 to 2.44. 15 of the 25 points improve.
- On all 91 points it falls from 8.95 to 6.00: gain +2.95 (1.99 to 3.96). With fewer than 30 primary points the rule needs a primary gain above 0 and an all-points gain of at least 1.0.
- The gain over the old grid is clear on hills, less so on low ground (under 30 m: +0.48 (-0.68 to 1.64)).
- **The canopy height is near-tied:** `cop_full_c10` is as good a choice on this evidence. See the 5 m against 10 m table below.
- Dropping one primary point at a time gives the same pick in 24 of 25 runs. The pick changes without Mount Serapong (to `cop_full_c10`). There is no surveyed benchmark (the SLA file has no heights), so this rests on published summit and airport heights.
## What moved with the rebuild
- **The build changed; the scores moved a little.** The land outline is now the official (SLA) one plus the OpenStreetMap coastline, and the two Tuas Port boxes are wider. All 11 grids were compared with the pass before (`before_rebuild` in the JSON).
- **Point values:** none of the 91 points moved in any grid (values to 0.01 m), at the point or as a 5x5 maximum. The truth point nearest to a changed cell is P. Biola, 27 m away.
- **Rule inputs:** only these moved: residue p90 in 1 grid, by at most 0.00002; flat-zone stdev in 10 grids, by at most 0.00118 (from East Coast Park). Eligibility, ranking and pick are the same.
- **Cells:** 58,437 differ from the `cop_full_c5` served since 2026-12-27 01:18 (56,486 up, 1,951 down; largest change +8.90 m). 23,657 of them lie outside every reclaimed zone and have no published height to check them.
- **Served since 2026-12-27 02:04:** the rebuilt pick `fa1977677d51facbe9abc758e48982d4` replaced `c71fef7f2819643ad2ce72cddeb3b512` (the served folder still held the older build when this was scored).
- **Zone boxes widened 02:22 (main session):** the polder box now reaches 104.045 E and the Tuas Port Phase 2 box 103.645 E / 1.275 N (bbox_note in the truth file). Rebuilt `cop_full_c5` = `9989ef1e2c1441a57f90e4a2bb126411`, served since 02:22: 6,608 cells changed against the earlier build (polder east strip 1,746 cells to 1.0 m, Tuas north-east block 1,503 cells to 5.0 m, 332 polder cells lowered from neighbour-fill guesses of 2–5 m to the 1.0 m platform); no water level moved and no truth point lies within 40 m of a changed cell, so every number in this report stands.
## Tekong polder and Tuas Port in the rebuilt `cop_full_c5`
- **The polder gap is closed in the build.** Its box now has 11,967 land cells (5,776 official plus 6,191 from OpenStreetMap). 5,942 of them read under 1 m before; now 23 do and 0 read 0. 6,097 sit at exactly 1 m; 6,097 were raised.
- **What still reads 0 there is not land:** 28,158 of the box's 40,775 cells lie outside Tekong's mapped coast (sea or Johor), and 710 are mapped water (708 at 0).
- **The polder runs on past the east edge of its box** (104.03): 3,530 added cells joined to it there got the neighbour fill instead of the floor, median 1.10 m (5th to 95th percentile 0.75 to 2.85).
- The levels are assumed floors (polder: 1 m, Tuas Port: 5 m, Pasir Panjang: 4 m), not measurements. Outline: OpenStreetMap, ODbL, extract of 2026-12-22.

| Zone (box as built) | Floor m | Land cells | Of which from OSM | Median before | Median now | Under 1 m before | Under 1 m now | Below floor before | Below floor now | Of which measured (source 1 m or more) |
|---|---|---|---|---|---|---|---|---|---|---|
| Pulau Tekong north-west polder | 1 | 11,967 | 6,191 | 1.0 | 1.0 | 5,942 | 23 | 5,942 | 23 | 17 |
| Tuas Port Phase 1 | 5 | 25,707 | 5,466 | 5.0 | 5.0 | 5,858 | 0 | 10,460 | 629 | 629 |
| Tuas Port Phase 2 | 5 | 21,555 | 1,716 | 5.0 | 5.0 | 2,129 | 35 | 9,274 | 4,178 | 4,178 |
| Pasir Panjang Terminal | 4 | 22,802 | 107 | 5.5 | 5.5 | 79 | 0 | 4,671 | 4,591 | 4,591 |

Both columns use the same boxes and the rebuilt land outline. The floor raises only land the source shows under 1 m, so measured land below it stays.
## The variants
Every variant fills pits and sea-on-land. All except `cop_raw` also get the platform floor and level water. The flat-zone check uses dry zones only, because reservoirs are level by construction.

- `srtm_bare`: the old grid, SRTM-type tiles; full building pass, 15 m forest canopy taken off. `cop_raw`: Copernicus surface, buildings and trees left in.
- `cop_fp1`: Copernicus, footprints plus 1 cell interpolated. `_c5`, `_c10`, `_c15`: that many metres of canopy also taken off forest.
- `cop_full_nf`: Copernicus, full height-based building pass, no forest step. `cop_full_c5`, `_c10`, `_c15`: the same with the canopy step.
- `ged_fp1`: GEDTM30, footprints plus 1 cell, no forest step.
## Scoreboard
| Grid | Eligible | Primary MAE | Primary gain (90 %) | All-points MAE | All-points gain (90 %) | Within tolerance % | Residue p90 | Wide ring p90 | Flat-zone stdev | Land < 0 m % | Land < 1 m % | No data % | Roughness |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| srtm_bare | baseline | 3.981 | +0.00 (0.00 to 0.00) | 8.947 | +0.00 (0.00 to 0.00) | 19.8 | 1.23 | 5.183 | 4.028 | 0.0 | 14.97 | 0.0 | 1.109 |
| cop_raw | no | 4.171 | -0.19 (-1.60 to 1.10) | 6.685 | +2.26 (0.81 to 3.64) | 34.1 | 3.79 | 8.915 | 2.679 | 0.0 | 6.87 | 0.0 | 1.597 |
| cop_fp1 | yes | 3.519 | +0.46 (-0.79 to 1.64) | 6.465 | +2.48 (1.14 to 3.81) | 38.5 | 0.89 | 3.289 | 2.422 | 0.0 | 5.86 | 0.0 | 1.292 |
| cop_fp1_c5 | yes | 2.855 | +1.13 (0.09 to 2.24) | 6.071 | +2.88 (1.89 to 3.92) | 37.4 | 0.86 | 3.169 | 2.349 | 0.0 | 5.91 | 0.0 | 1.144 |
| cop_fp1_c10 | yes | 2.812 | +1.17 (0.24 to 2.18) | 6.913 | +2.03 (1.32 to 2.73) | 31.9 | 0.87 | 3.166 | 2.326 | 0.0 | 5.95 | 0.0 | 1.073 |
| cop_fp1_c15 | yes | 3.188 | +0.79 (-0.14 to 1.75) | 8.246 | +0.70 (0.09 to 1.25) | 28.6 | 0.87 | 3.165 | 2.325 | 0.0 | 5.98 | 0.0 | 1.035 |
| cop_full_nf | yes | 3.443 | +0.54 (-0.73 to 1.73) | 6.61 | +2.34 (1.00 to 3.69) | 38.5 | 1.13 | 1.429 | 2.293 | 0.0 | 5.92 | 0.0 | 1.237 |
| cop_full_c5 | yes | 2.713 | +1.27 (0.17 to 2.44) | 5.997 | +2.95 (1.99 to 3.96) | 36.3 | 1.05 | 1.277 | 2.227 | 0.0 | 5.97 | 0.0 | 1.089 |
| cop_full_c10 | yes | 2.648 | +1.33 (0.35 to 2.35) | 6.841 | +2.11 (1.42 to 2.79) | 31.9 | 1.05 | 1.268 | 2.21 | 0.0 | 6.0 | 0.0 | 1.019 |
| cop_full_c15 | yes | 3.036 | +0.94 (-0.04 to 1.92) | 8.203 | +0.74 (0.17 to 1.31) | 28.6 | 1.05 | 1.26 | 2.208 | 0.0 | 6.04 | 0.0 | 0.981 |
| ged_fp1 | yes | 3.34 | +0.64 (-0.80 to 2.22) | 7.018 | +1.93 (1.00 to 2.85) | 26.4 | 0.74 | 1.709 | 2.059 | 0.0 | 4.81 | 0.0 | 0.989 |

Limits: residue p90 1.532, wide ring p90 5.483, flat-zone stdev 4.028. The rule uses unrounded numbers. The sea is clamped to exactly 0 in every grid, so "below 0 m" cannot fail.
## Rule trace
- 1 Baseline srtm_bare: primary MAE 3.981 (n 25), secondary 8.947, residue p90 1.232, wide ring p90 5.183, flat-zone stdev 4.028.
- 2 Eligible: cop_fp1, cop_fp1_c5, cop_fp1_c10, cop_fp1_c15, cop_full_nf, cop_full_c5, cop_full_c10, cop_full_c15, ged_fp1.
- 2 cop_raw: OUT - residue p90 3.794 > 1.532; wide ring p90 8.915 > 5.483.
- 3 Ranking before the canopy sweep (primary MAE): cop_full_c10 2.648, cop_full_c5 2.713, cop_fp1_c10 2.812, cop_fp1_c5 2.855, cop_full_c15 3.036, cop_fp1_c15 3.188, ged_fp1 3.340, cop_full_nf 3.443, cop_fp1 3.519.
- 4 Canopy sweep in the cop_full family (led by cop_full_c10), surveyed-summit MAE (OSM-summit holdout): cop_full_nf 4.936 (7.443), cop_full_c5 3.656 (7.053), cop_full_c10 3.993 (8.478), cop_full_c15 4.554 (10.428). Winner cop_full_c5; the rest of the family leaves the ranking.
- 5 Ranking (primary MAE, then secondary, within tolerance, flat zones): cop_full_c5 2.713, cop_fp1_c10 2.812, cop_fp1_c5 2.855, cop_fp1_c15 3.188, ged_fp1 3.340, cop_fp1 3.519.
- 6 GEDTM30 must beat the best Copernicus variant by 1.0 m: ged_fp1 is -0.627 lower than cop_full_c5, so the top is cop_full_c5.
- 7 Adoption, 25 primary points (fewer than 30): needs primary gain > 0 and secondary gain >= 1.0; got 1.268 and 2.950: met.
- 8 PICK = cop_full_c5.
## Wide-ring check, all readings (p90, metres)
Ground at tall buildings against open ground within about 290 m. Round 1 used each grid's own open ground, which the clean-up also edits; the gate now uses raw Copernicus for every grid. That was fixed after the round 1 scores were known, but both readings give the same pick.

| Grid | one reference: raw Copernicus open ground (gate) | each grid's own open ground (round 1) | one reference: raw SRTM open ground | one reference: raw Copernicus open ground, forest cells left out | Open cells moved > 0.5 m from raw Copernicus |
|---|---|---|---|---|---|
| srtm_bare | 5.18 | 2.78 | 1.82 | 5.69 | different source |
| cop_raw | 8.92 fail | 8.91 fail | 6.43 fail | 9.68 fail | 0 |
| cop_fp1 | 3.29 pass | 3.31 fail | 1.16 pass | 3.79 pass | 18,659 |
| cop_fp1_c5 | 3.17 pass | 3.29 fail | 1.01 pass | 3.64 pass | 326,504 |
| cop_fp1_c10 | 3.17 pass | 3.35 fail | 1.01 pass | 3.63 pass | 328,178 |
| cop_fp1_c15 | 3.16 pass | 3.38 fail | 1.01 pass | 3.63 pass | 328,285 |
| cop_full_nf | 1.43 pass | 2.02 pass | -0.22 pass | 2.02 pass | 39,716 |
| cop_full_c5 | 1.28 pass | 1.95 pass | -0.39 pass | 1.74 pass | 344,876 |
| cop_full_c10 | 1.27 pass | 2.02 pass | -0.40 pass | 1.73 pass | 346,586 |
| cop_full_c15 | 1.26 pass | 2.06 pass | -0.41 pass | 1.72 pass | 346,697 |
| ged_fp1 | 1.71 pass | 3.38 fail | -0.53 pass | 2.14 pass | different source |

Each column's limit is its own baseline value plus 0.3. There are 926,013 open cells. With one reference, a grid that sits lower everywhere scores lower: `ged_fp1` open ground is 3.1 m below raw Copernicus (median), which flatters it here. The common check is also looser, because the baseline itself scores worse on it.
## The pick under other readings
| Reading | Primary points | Eligible | Pick |
|---|---|---|---|
| wide ring, each grid's own open ground (round 1) | 25 | 4 | cop_full_c5 |
| wide ring, one reference: raw SRTM open ground | 25 | 9 | cop_full_c5 |
| wide ring, one reference: raw Copernicus open ground, forest cells left out | 25 | 9 | cop_full_c5 |
| flat zones as in round 1 (runways and reservoirs, shapes only) | 25 | 9 | cop_full_c5 |
| no canopy sweep: primary MAE alone decides | 25 | 9 | cop_full_c10 |
| strict primary: OSM-sourced summits Bukit Brown and Mount Sinai left out | 23 | 9 | cop_full_c5 |
| high-confidence points only | 13 | 9 | cop_full_c5 |
| canopy sweep without Bukit Timah | 25 | 9 | cop_full_c5 |
| canopy sweep on all 12 truth summits | 25 | 9 | cop_full_c10 |

7 of 9 readings give `cop_full_c5`; the others are: no canopy sweep: primary MAE alone decides (`cop_full_c10`); canopy sweep on all 12 truth summits (`cop_full_c10`).
## Canopy: 5 m against 10 m is near-tied
| Points | n | cop_full_c5 | cop_full_c10 | cop_full_c5 better by (90 %) |
|---|---|---|---|---|
| Primary | 25 | 2.713 | 2.648 | -0.07 (-0.66 to 0.47) |
| High confidence | 13 | 1.57 | 1.224 | -0.35 (-1.11 to 0.08) |
| Surveyed summits (the sweep decides here) | 10 | 3.656 | 3.993 | +0.34 (-0.87 to 1.38) |
| All 12 truth summits | 12 | 3.897 | 3.761 | -0.14 (-1.28 to 0.97) |
| All points | 91 | 5.997 | 6.841 | +0.84 (0.32 to 1.36) |
| OSM summits (holdout) | 62 | 7.053 | 8.478 | +1.43 (0.75 to 2.07) |
| OSM summits read as 5x5 maximum | 62 | 7.094 | 7.552 | +0.46 (-0.24 to 1.14) |

The rule gives `cop_full_c5` through the sweep on 10 surveyed summits, where the interval includes 0. By average error `cop_full_c10` is slightly better on the primary, high-confidence and all-12-summit rows, `cop_full_c5` on the OSM rows, whose heights are lower quality; only the all-points and OSM-summit intervals exclude 0. Treat the choice as a rule decision between near-equals, not as a measured canopy height. The whole sweep:

| Grid | Surveyed summits MAE (n 10) | Without Bukit Timah (n 9) | Holdout: OSM summits MAE (n 62) | Holdout read as 5x5 max |
|---|---|---|---|---|
| cop_full_nf | 4.936 | 4.143 | 7.443 | 8.72 |
| cop_full_c5 | 3.656 | 3.282 | 7.053 | 7.09 |
| cop_full_c10 | 3.993 | 4.212 | 8.478 | 7.55 |
| cop_full_c15 | 4.554 | 4.734 | 10.428 | 8.79 |

The sweep runs in the `cop_full` family because it leads; the `cop_fp1` numbers are in the JSON. The four grids differ on only 7 of the 25 primary points: Bukit Timah Hill, Bukit Panjang hill, Bukit Batok, Mount Serapong, Kent Ridge summit, Bukit Brown, Mount Sinai.
## Gain by group (information, not gates)
Each cell: MAE, then gain with its 90 % bootstrap interval (2,000 resamples).

| Group | n | srtm_bare | cop_raw | cop_fp1 | cop_fp1_c5 | cop_fp1_c10 | cop_fp1_c15 | cop_full_nf | cop_full_c5 | cop_full_c10 | cop_full_c15 | ged_fp1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Primary | 25 | 3.981 | 4.17; -0.19 (-1.60 to 1.10) | 3.52; +0.46 (-0.79 to 1.64) | 2.85; +1.13 (0.09 to 2.24) | 2.81; +1.17 (0.24 to 2.18) | 3.19; +0.79 (-0.14 to 1.75) | 3.44; +0.54 (-0.73 to 1.73) | 2.71; +1.27 (0.17 to 2.44) | 2.65; +1.33 (0.35 to 2.35) | 3.04; +0.94 (-0.04 to 1.92) | 3.34; +0.64 (-0.80 to 2.22) |
| Holdout: OSM spots | 66 | 10.828 | 7.64; +3.19 (1.31 to 5.11) | 7.58; +3.25 (1.46 to 4.97) | 7.29; +3.54 (2.26 to 4.86) | 8.47; +2.36 (1.46 to 3.25) | 10.16; +0.67 (-0.05 to 1.41) | 7.81; +3.02 (1.25 to 4.78) | 7.24; +3.59 (2.34 to 4.87) | 8.43; +2.40 (1.54 to 3.24) | 10.16; +0.67 (-0.03 to 1.35) | 8.41; +2.42 (1.30 to 3.54) |
| High confidence | 13 | 2.894 | 1.84; +1.05 (-0.66 to 2.55) | 1.84; +1.05 (-0.66 to 2.55) | 1.57; +1.32 (0.09 to 2.50) | 1.22; +1.67 (0.55 to 2.75) | 1.29; +1.60 (0.50 to 2.68) | 1.84; +1.05 (-0.66 to 2.55) | 1.57; +1.32 (0.09 to 2.50) | 1.22; +1.67 (0.55 to 2.75) | 1.29; +1.60 (0.50 to 2.68) | 2.39; +0.51 (-1.41 to 2.17) |
| Runway ends | 8 | 3.007 | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.47; +2.53 (1.50 to 3.69) | 0.68; +2.33 (1.33 to 3.55) |
| Surveyed summits | 10 | 5.878 | 6.54; -0.66 (-3.40 to 1.90) | 5.22; +0.66 (-1.58 to 2.82) | 4.13; +1.75 (-0.20 to 3.84) | 4.52; +1.35 (-0.22 to 2.96) | 5.05; +0.82 (-0.84 to 2.55) | 4.94; +0.94 (-1.30 to 3.06) | 3.66; +2.22 (0.26 to 4.25) | 3.99; +1.89 (0.30 to 3.40) | 4.55; +1.32 (-0.30 to 2.99) | 5.00; +0.88 (-2.38 to 4.10) |
| OSM summits | 62 | 11.148 | 7.26; +3.89 (2.03 to 5.70) | 7.20; +3.95 (2.26 to 5.59) | 7.10; +4.04 (2.77 to 5.35) | 8.52; +2.63 (1.71 to 3.54) | 10.43; +0.72 (-0.07 to 1.47) | 7.44; +3.71 (2.04 to 5.37) | 7.05; +4.09 (2.83 to 5.38) | 8.48; +2.67 (1.78 to 3.54) | 10.43; +0.72 (-0.02 to 1.46) | 8.49; +2.66 (1.48 to 3.87) |
| Under 30 m | 27 | 5.475 | 5.21; +0.27 (-1.65 to 2.14) | 4.77; +0.71 (-1.08 to 2.38) | 4.51; +0.96 (-0.17 to 2.10) | 4.50; +0.98 (0.14 to 1.82) | 4.43; +1.05 (0.26 to 1.85) | 5.15; +0.32 (-1.46 to 1.98) | 4.99; +0.48 (-0.68 to 1.64) | 4.98; +0.50 (-0.29 to 1.36) | 4.91; +0.56 (-0.19 to 1.36) | 4.86; +0.61 (-0.28 to 1.49) |
| Under 30 m, primary (all 13 aerodrome points) | 13 | 2.666 | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.70; +0.96 (-0.19 to 2.21) | 1.62; +1.04 (-0.14 to 2.30) | 1.62; +1.04 (-0.14 to 2.30) | 1.62; +1.04 (-0.14 to 2.30) | 1.62; +1.04 (-0.14 to 2.30) | 1.92; +0.75 (-0.50 to 2.06) |
| 30 m and over | 64 | 10.412 | 7.31; +3.10 (1.29 to 4.80) | 7.18; +3.23 (1.57 to 4.84) | 6.73; +3.69 (2.38 to 4.94) | 7.93; +2.48 (1.56 to 3.38) | 9.86; +0.56 (-0.19 to 1.30) | 7.22; +3.19 (1.53 to 4.82) | 6.42; +3.99 (2.74 to 5.23) | 7.63; +2.79 (1.87 to 3.65) | 9.59; +0.82 (0.08 to 1.56) | 7.93; +2.48 (1.29 to 3.69) |
## Primary points: error of the baseline and of `cop_full_c5`
| Point | Published | srtm_bare | cop_full_c5 | Point | Published | srtm_bare | cop_full_c5 | Point | Published | srtm_bare | cop_full_c5 | Point | Published | srtm_bare | cop_full_c5 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bukit Timah Hill | 163.63 | +4.32 | +7.02 | Bukit Gombak | 139 | -0.05 | +0.70 | Bukit Panjang hill | 112 | +5.95 | -3.65 | Mount Faber (Faber Point) | 105 | -3.25 | +1.35 |
| Telok Blangah Hill | 93 | +0.00 | +3.90 | Bukit Batok | 99.7 | +6.20 | -4.25 | Mount Serapong | 89.81 | -8.91 | +0.64 | Kent Ridge summit | 78 | -6.65 | -1.45 |
| Fort Canning Hill | 48 | +14.15 | +6.15 | Pearl's Hill | 47 | +9.30 | +7.45 | Bukit Brown | 48 | -5.05 | +5.10 | Mount Sinai | 36 | +1.05 | -5.10 |
| Changi WSSS ARP (control tower) | 6.66 | +2.67 | -0.47 | Changi THR 02L | 6.64 | +2.19 | -0.64 | Changi THR 20R (displaced) | 3.98 | -2.06 | +0.00 | Changi THR 02C | 4.8 | +6.98 | -0.30 |
| Changi THR 20C | 4.8 | +2.05 | -0.80 | Changi THR 02R | 4.77 | -3.21 | +0.42 | Changi THR 20L | 4.71 | +0.27 | -0.29 | Seletar WSSL ARP | 14 | -1.36 | -4.01 |
| Seletar THR 03 | 14 | -3.91 | -1.14 | Seletar THR 21 | 5 | +3.39 | -0.19 | Paya Lebar Air Base WSAP | 20 | -4.47 | -5.69 | Tengah Air Base WSAT | 15.24 | -1.24 | -2.78 |
| Sembawang Air Base WSAG | 25.82 | -0.86 | -4.33 |  |  |  |  |  |  |  |  |  |  |  |  |

**Worse than the old grid by more than 3 m:** 10 of 91 points, 3 of them primary. Farrer Road peak (-52.3 to -66.0, OSM), OSM peak 14181070513 (+2.8 to +11.8, OSM), OSM aerodrome Paya Lebar (+3.7 to +12.2, OSM), OSM aerodrome Sembawang (+0.9 to +8.1, OSM), Rifle Hill (-6.3 to +13.1, OSM), Mount Echo (-0.1 to -4.9, OSM), OSM peak 14209845338 (+6.9 to +11.5, OSM), Mount Sinai (+1.1 to -5.1), Telok Blangah Hill (+0.0 to +3.9), Sembawang Air Base WSAG (-0.9 to -4.3).
## Probe points
| Place | srtm_bare | cop_full_c5 | ged_fp1 | On levelled water | Place | srtm_bare | cop_full_c5 | ged_fp1 | On levelled water | Place | srtm_bare | cop_full_c5 | ged_fp1 | On levelled water |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bukit Timah summit | 161.8 | 168.33 | 156.98 | no | Raffles Place | 3.41 | 5.0 | 3.96 | no | Dhoby Ghaut | 5.38 | 3.87 | 2.92 | no |
| Ang Mo Kio Ave 3 | 26.78 | 18.55 | 15.37 | no | Changi Airport | 1.47 | 4.85 | 4.48 | no | Marina Bay (samples point) | 6.37 | 2.94 | 5.4 | no |
| Marina Bay (probe point) | 1.16 | 2.31 | 4.27 | no | Tuas Port probe | 0.0 | 2.0 | 6.0 | no | marina_reservoir_centre | 7.54 | 4.2 | 3.53 | no |
| tuas_phase1 | 0.0 | 5.0 | 5.0 | no | tekong_polder | 0.0 | 0.0 | 0.0 | no | tekong_polder_inside | 0.0 | 1.0 | 1.0 | no |
| macritchie_centre | 21.83 | 13.0 | 11.4 | yes | jurong_lake | 11.76 | 6.99 | 5.2 | no | changi_east_runway | 0.0 | 4.29 | 3.01 | no |

Bilinear values; the other grids are in the JSON. **`marina_reservoir_centre` and `jurong_lake` do not fall on levelled water**, so they do not show the reservoir level; the table below does. `tekong_polder` reads 0 because that point is in the sea, 413 m outside the mapped coast. `tekong_polder_inside` (104.02362, 1.42386) is on the polder: 0.00 m before the rebuild, 1.00 m now.
## Reservoirs (information, not a gate)
| Reservoir | srtm_bare | cop_full_c5 | ged_fp1 | Reservoir | srtm_bare | cop_full_c5 | ged_fp1 | Reservoir | srtm_bare | cop_full_c5 | ged_fp1 | Reservoir | srtm_bare | cop_full_c5 | ged_fp1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MacRitchie Reservoir | 20.15 (3.79) | 13.0 (0.0) | 11.4 (0.0) | Upper Peirce Reservoir | 42.45 (3.52) | 39.0 (0.06) | 34.75 (0.23) | Lower Peirce Reservoir | 22.0 (4.26) | 18.0 (0.0) | 13.05 (0.0) | Upper Seletar Reservoir | 30.45 (2.64) | 25.5 (0.07) | 22.3 (0.25) |
| Lower Seletar Reservoir | 0.0 (1.96) | 1.25 (0.0) | 1.0 (0.0) | Bedok Reservoir | 41.8 (31.42) | 9.5 (0.0) | 10.4 (0.0) | Marina Reservoir | 1.0 (4.15) | 0.0 (0.16) | 1.1 (0.23) | Pandan Reservoir | 0.0 (1.05) | 1.15 (0.0) | 1.0 (0.0) |
| Kranji Reservoir | 1.25 (2.78) | 1.0 (0.07) | 1.1 (0.03) | Jurong Lake | 3.4 (6.56) | 1.0 (0.0) | 1.1 (0.0) |  |  |  |  |  |  |  |  |

Each cell: median (stdev). In the variants the median is the level the reservoir was given. Levels are the builder's estimate; no published level was available. All 153 levelled bodies are in the JSON.
## Dry flat zones (the gate): stdev
| Grid | Changi runway 02L/20R | Changi runway 02C/20C | Changi runway 02R/20L | Changi East runway 03/21 | Seletar runway 03/21 | Paya Lebar runway 02/20 | Tengah runway 18/36 (east) | Tengah runway 18/36 (west) | Sembawang runway 04/22 | East Coast Park | Downtown Core | Mean |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| srtm_bare | 3.71 | 3.1 | 3.35 | 3.2 | 4.3 | 4.16 | 3.19 | 3.68 | 8.23 | 4.31 | 3.08 | 4.028 |
| cop_full_nf | 0.72 | 0.23 | 1.05 | 3.23 | 2.24 | 3.24 | 1.37 | 0.32 | 4.61 | 6.1 | 2.12 | 2.293 |
| cop_full_c5 | 0.72 | 0.23 | 1.05 | 3.23 | 2.24 | 3.24 | 1.37 | 0.32 | 4.61 | 5.36 | 2.12 | 2.227 |
| cop_full_c10 | 0.72 | 0.23 | 1.05 | 3.23 | 2.24 | 3.24 | 1.37 | 0.32 | 4.61 | 5.17 | 2.12 | 2.21 |
| ged_fp1 | 0.66 | 0.32 | 1.02 | 2.32 | 2.42 | 3.11 | 1.59 | 1.0 | 4.59 | 3.27 | 2.34 | 2.059 |

Runways are 30 m either side of the centre line; Downtown Core is its box. The East Coast Park shape in the truth set was not in the downloaded map data, so 2,316 cells of the NParks polygons (areas A, A3, F, G and H only) stand in.
## Land under 1 m, %
| Zone | srtm_bare | cop_full_c5 | ged_fp1 | Zone | srtm_bare | cop_full_c5 | ged_fp1 | Zone | srtm_bare | cop_full_c5 | ged_fp1 | Zone | srtm_bare | cop_full_c5 | ged_fp1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| East Coast (Great Reclamation) | 0.22 | 1.53 | 0.75 | Marina South and Gardens by the Bay | 22.84 | 30.96 | 6.72 | Marina East | 6.84 | 11.04 | 1.04 | Punggol foreshore | 15.47 | 11.25 | 8.68 |
| Pulau Tekong south and east | 29.61 | 11.32 | 9.63 | Pulau Tekong north-west polder | 78.94 | 13.93 | 13.46 | Tuas (JTC, earlier phases) | 51.37 | 11.9 | 12.56 | Tuas Port Phase 1 | 100.0 | 3.16 | 3.16 |
| Tuas Port Phase 2 | 100.0 | 8.46 | 8.23 | Jurong Island | 55.05 | 8.74 | 2.05 | Changi East (runway 3 and T5 land) | 46.92 | 1.09 | 0.93 | Changi Airport (first reclamation) | 18.23 | 0.01 | 0.01 |
| Pasir Panjang Terminal | 33.82 | 0.62 | 0.47 | All land (subzones outline) | 14.97 | 5.97 | 4.81 | All land (outline the build uses, SLA + OSM) | 13.37 | 2.93 | 2.36 | All land without mapped water | 13.21 | 4.35 | 3.74 |
| All land (official SLA outline) | 11.51 | 1.6 | 1.04 |  |  |  |  |  |  |  |  |  |  |  |  |
## Caveats
- **The pick leaves forested hills high.** Bukit Timah's top reads +7.0 m, against +4.3 m in the old grid. That summit was used to tune the old grid, so it flatters the baseline.
- **East Coast Park is rougher in the pick** (stdev 4.31 to 5.36). The gate uses the mean over all dry zones, which falls.
- **The zone table above uses the planning (subzones) outline,** which includes planned land that is still sea. That is why the polder shows 13.93 % under 1 m there (56.56 % before), but only 23 of 11,967 cells on the outline the build uses.
- **OpenStreetMap land has not been checked on the ground.** 48,441 cells come from it alone; outside the platform zones their height is a fill from nearby land. 28,567 of them still read under 1 m (12,008 at the 0.5 m minimum, 506 at 0), 15,833 of those on Tekong.
- **Marina South and Marina East show more ground under 1 m than the old grid** (30.96 against 22.84 %, 11.04 against 6.84 %). Marina Reservoir is now level at 0 m; without mapped water Marina South falls to 11.34 % from 15.9 %.
- **Primary set:** all variants were scored on the same few points, which flatters the best one somewhat. The set is the 25 truth points that are not OSM spots, as in round 1. Bukit Brown and Mount Sinai also take their heights from OSM; a reading above leaves them out.
- **Datums differ by a few decimetres** (SRTM nominally EGM96, Copernicus and GEDTM30 EGM2008, published heights Singapore datum). Nothing was converted.
- The building checks measure the same footprints the clean-up removes, so low residue is partly by construction. Most building heights are estimates. Air-base points are the landing area's high point, not the ground at that spot, so grids tend to read low there.
- Licences were taken as cleared, not re-read. The Copernicus notice in the variant's `terrain.json` must be shown while it is served.

This pass changed no grid and served nothing. No new images were drawn; those in `data/twin/captures/terrain_eval/` show the round 1 grids.
