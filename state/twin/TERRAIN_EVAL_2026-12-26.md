# Singapore terrain grids: scores against published heights (2026-12-26)

**Recommendation: `srtm_bare`. Rule result: not established: no candidate shows a clear gain in every evidence group without losing elsewhere.** Written by `pipeline/twin/dev/terrain_eval.py`; all numbers are in `TERRAIN_EVAL_2026-12-26.json`. Heights in metres; error = grid minus published height.

## Recommendation

- **Keep today's grid (`srtm_bare`). Do not adopt any candidate on this evidence.**
- GEDTM30 v1.2 clears the 1.5 bar only when 66 crowd-sourced OpenStreetMap spots are pooled in: gain 3.0 on all 91 points, but 0.53 on the 13 high-confidence points (95 % range -1.6 to 2.47) and 0.96 on all 25 points that are not OSM spots. The truth set says to score high-confidence points first.
- 43 of the 62 OSM spots with a node link have ids above 14 billion, so they look recently added. Where their heights came from is not known.
- GEDTM30 also leaves more building bumps: residue at the 90th percentile 1.23 to 3.37, wide ring 2.72 to 8.64.
- **Do not run the `build_terrain.py` clean-up on GEDTM30.** The earlier version of this report advised it untested. Tested now, it makes the average error 13.38, against 8.95 today.
- What the candidates do better: runway ends (GEDTM30 0.67 against 3.01, but 8 points at two airports) and land shown as sea (under 1 m: 14.97 % to 8.04 %).
- **What would settle it:** surveyed points across hills and built-up low ground (SLA vertical control is the lead in the candidate record), or the owner deciding that OSM spots count.
- **If OSM spots were counted:** the raw candidates would still fail on residue, but 3 of the 8 clean-up variants below would pass: gedtm30_v1_2 with footprints + 1 cell only (gain 1.91, residue 0.71); copdem_glo30 with full pass, no forest step (gain 2.33, residue 1.14); copdem_glo30 with footprints + 1 cell only (gain 2.47, residue 0.83). They are leads to re-test on new points, not options to serve: several variants were scored on the same points, so the best one is flattered.

## Scoreboard

| Grid | Points | MAE | RMSE | Bias | Max error | Summit MAE | Aerodrome MAE | Spot MAE | Within tolerance % | No-data points |
|---|---|---|---|---|---|---|---|---|---|---|
| srtm_bare | 91 | 8.95 | 11.74 | -6.44 | 52.26 | 5.41 | 2.67 | 10.83 | 19.8 | 0 |
| srtm_surface | 91 | 6.95 | 10.14 | 2.75 | 49.43 | 10.48 | 2.98 | 7.1 | 33.0 | 0 |
| deltadtm_v1_1 | 70 | 29.38 | 37.07 | -29.19 | 81.31 | 49.92 | 1.86 | 33.32 | 17.1 | 21 |
| gedtm30_v1_2 | 91 | 5.94 | 9.84 | -3.85 | 66.73 | 4.22 | 1.92 | 7.05 | 35.2 | 0 |
| copdem_glo30 | 91 | 6.7 | 10.51 | 2.67 | 66.02 | 6.84 | 1.7 | 7.65 | 35.2 | 0 |
| diluviumdem_v1 | 76 | 9.17 | 13.07 | -8.62 | 65.34 | 4.34 | 1.69 | 11.15 | 28.9 | 15 |

## Does the gain hold in each kind of evidence?

Average error, with the gain over today's grid on the same points in brackets. The rule needs 1.5 in the All, High confidence and All-but-OSM columns. n = points today's grid covers.

| Grid | All (n 91) | High confidence (n 13) | of which runway ends (n 8) | of which summits (n 5) | All but OSM spots (n 25) | OSM spots only (n 66) | Under 30 m (n 27) | Under 30 m, spots as 5x5 max (n 27) | 30 m and over (n 64) |
|---|---|---|---|---|---|---|---|---|---|
| srtm_bare | 8.95 (+0.0) | 2.89 (+0.0) | 3.01 (+0.0) | 2.71 (+0.0) | 3.98 (+0.0) | 10.83 (+0.0) | 5.47 (+0.0) | 5.03 (+0.0) | 10.41 (+0.0) |
| srtm_surface | 6.95 (+1.99) | 4.2 (-1.31) | 3.01 (+0.0) | 6.11 (-3.4) | 6.58 (-2.6) | 7.1 (+3.73) | 5.6 (-0.12) | 7.0 (-1.98) | 7.53 (+2.89) |
| deltadtm_v1_1 | 29.38 (-20.37) n 70 | 15.61 (-12.88) n 10 | 0.66 (+2.34) | 75.41 (-73.78) n 2 | 20.17 (-16.22) n 21 | 33.32 (-22.16) n 49 | 5.84 (-1.33) n 25 | 5.2 (-1.39) n 24 | 42.45 (-30.96) n 45 |
| gedtm30_v1_2 | 5.94 (+3.0) | 2.36 (+0.53) | 0.67 (+2.33) | 5.06 (-2.35) | 3.02 (+0.96) | 7.05 (+3.78) | 4.12 (+1.36) | 4.71 (+0.32) | 6.71 (+3.7) |
| copdem_glo30 | 6.7 (+2.25) | 1.83 (+1.06) | 0.47 (+2.53) | 4.01 (-1.3) | 4.17 (-0.19) | 7.65 (+3.18) | 5.24 (+0.23) | 6.51 (-1.48) | 7.31 (+3.1) |
| diluviumdem_v1 | 9.17 (+0.2) n 76 | 0.44 (+2.57) n 8 | 0.44 (+2.57) | - | 2.32 (+1.46) n 17 | 11.15 (-0.17) n 59 | 4.27 (+1.2) | 4.04 (+0.99) | 11.87 (-0.36) n 49 |

Hill peaks dominate the headline: 64 of 91 points are at 30 m or more, while most of the twin is low ground. Under 30 m the GEDTM30 gain is 1.36, and 0.32 if spots are read as a 5x5 maximum. On the 65 points every grid covers, MAE is srtm_bare 9.29, srtm_surface 7.03, deltadtm_v1_1 26.38, gedtm30_v1_2 6.03, copdem_glo30 6.6, diluviumdem_v1 8.78. Every near-complete grid misses P. Biola, Farrer Road peak by over 15 m the same way; without them GEDTM30 scores 5.08 against 8.31.

## Clean-up tests (in memory, nothing saved)

| Base | Clean-up | MAE all (gain) | High confidence (gain) | All but OSM (gain) | Residue 90th | Wide ring 90th | Land < 1 m % | Loses on | Passes rule |
|---|---|---|---|---|---|---|---|---|---|
| gedtm30_v1_2 | sea fill only | 5.94 (+3.0) | 2.36 (+0.53) | 3.02 (+0.96) | 3.37 | 8.64 | 8.07 | residue p90 | no |
| gedtm30_v1_2 | full pass | 13.38 (-4.43) | 3.97 (-1.07) | 5.77 (-1.79) | 0.86 | 1.79 | 8.23 | mae | no |
| gedtm30_v1_2 | full pass, no forest step | 7.53 (+1.42) | 2.39 (+0.5) | 3.56 (+0.42) | 0.89 | 1.76 | 8.18 | none | no |
| gedtm30_v1_2 | footprints + 1 cell only | 7.04 (+1.91) | 2.39 (+0.5) | 3.37 (+0.61) | 0.71 | 3.13 | 8.15 | none | no |
| copdem_glo30 | sea fill only | 6.7 (+2.25) | 1.83 (+1.06) | 4.17 (-0.19) | 3.8 | 8.68 | 9.48 | residue p90 | no |
| copdem_glo30 | full pass | 8.22 (+0.73) | 1.29 (+1.6) | 3.04 (+0.95) | 1.06 | 1.86 | 9.74 | none | no |
| copdem_glo30 | full pass, no forest step | 6.62 (+2.33) | 1.83 (+1.06) | 3.44 (+0.54) | 1.14 | 1.84 | 9.65 | none | no |
| copdem_glo30 | footprints + 1 cell only | 6.48 (+2.47) | 1.83 (+1.06) | 3.52 (+0.46) | 0.83 | 3.03 | 9.65 | none | no |

The full pass was tuned for SRTM: it also takes up to 15 m off forest. GEDTM30 is already a terrain model, so forest is lowered twice; leaving that step out brings its error back to 7.53. No setting was tuned on the truth points. Any clean-up removes the same footprints the residue test measures, so a low residue is partly by construction.

## Building residue (0 = no trace of buildings)

| Grid | Median | 90th pct | Wide ring median | Wide ring 90th | Downtown median | Downtown 90th | Downtown max | Max within 600 m of aerodrome points, bias |
|---|---|---|---|---|---|---|---|---|
| srtm_bare | 0.06 | 1.23 | -0.37 | 2.72 | 4.53 | 9.35 | 36.2 | 20.07 |
| srtm_surface | 0.43 | 4.97 | 2.05 | 12.74 | 10.9 | 40.95 | 111.85 | 21.28 |
| deltadtm_v1_1 | 0.04 | 0.74 | 0.22 | 2.14 | 3.54 | 4.59 | 5.28 | 4.04 |
| gedtm30_v1_2 | 0.11 | 3.37 | 0.9 | 8.64 | 4.01 | 13.32 | 27.48 | 17.98 |
| copdem_glo30 | -0.02 | 3.8 | 0.08 | 8.68 | 4.33 | 14.88 | 28.49 | 22.44 |
| diluviumdem_v1 | -0.05 | 1.52 | -0.08 | 4.49 | 4.28 | 9.75 | 16.23 | 11.49 |

17,539 footprints over 400 m2 and 20 m tall (most heights are estimates). The rule reads the 90th percentile. The median cannot tell the grids apart: the two known surface models also score near 0, because a 30 m pixel spreads a tower into the 20-60 m ring. The wide ring uses open ground within about 290 m. Today's grid was built by removing these same footprints, so its low score is partly by construction.

## Flatness, land below sea, holes, roughness

| Grid | Zone stdev (box) | Pass % | Zone stdev (clipped, zones all grids cover) | Pass % (clipped) | Land < 0 m % | Land <= 0 m % | Land < 1 m % | < 1 m %, wider proxy | No data % | Roughness | Roughness, shared cells |
|---|---|---|---|---|---|---|---|---|---|---|---|
| srtm_bare | 6.97 | 0.0 | 3.74 | 0.0 | 0.0 | 14.13 | 14.97 | 9.9 | 0.0 | 1.109 | 1.145 |
| srtm_surface | 9.0 | 0.0 | 3.91 | 0.0 | 0.0 | 14.13 | 14.8 | 9.82 | 0.0 | 1.782 | 1.901 |
| deltadtm_v1_1 | 2.26 | 28.6 | 1.59 | 50.0 | 0.18 | 0.18 | 0.37 | 0.71 | 16.4 | 0.481 | 0.481 |
| gedtm30_v1_2 | 5.47 | 4.8 | 1.41 | 68.4 | 0.15 | 7.25 | 8.04 | 10.21 | 0.03 | 1.282 | 1.359 |
| copdem_glo30 | 7.13 | 0.0 | 1.22 | 84.2 | 0.18 | 8.69 | 9.48 | 11.91 | 0.0 | 1.601 | 1.693 |
| diluviumdem_v1 | 4.5 | 4.8 | 1.29 | 78.9 | 0.18 | 8.72 | 10.0 | 13.09 | 0.39 | 0.966 | 1.031 |

The boxes include land beside runways and reservoirs, so the clipped column (30 m either side of the runway line; water polygons) is the fair one. Land = `data/geo/subzones.geojson`; the folders named in the brief do not exist. The wider proxy is srtm_surface > 0.5 m plus the reclaimed boxes. Today's grid sets sea to exactly 0, so it can never score below 0 m.

Land under 1 m inside each reclaimed zone, % (DeltaDTM: of the cells it has):

| Grid | East Coast (Great Reclamation) | Marina South and Gardens by the Bay | Marina East | Punggol foreshore | Pulau Tekong south and east | Pulau Tekong north-west polder | Tuas (JTC, earlier phases) | Tuas Port Phase 1 | Tuas Port Phase 2 | Jurong Island | Changi East (runway 3 and T5 land) | Changi Airport (first reclamation) | Pasir Panjang Terminal |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| srtm_bare | 0.22 | 22.84 | 6.84 | 15.47 | 29.61 | 78.94 | 51.37 | 100.0 | 100.0 | 55.05 | 46.92 | 18.23 | 33.82 |
| srtm_surface | 0.22 | 22.09 | 6.82 | 14.55 | 28.68 | 78.78 | 51.3 | 100.0 | 100.0 | 54.85 | 46.57 | 18.21 | 33.81 |
| deltadtm_v1_1 | 1.15 | 0.28 | 0.94 | 0.06 | 0.21 | 1.52 | 0.27 | 0.0 | 0.29 | 0.33 | 0.05 | 0.01 | 5.25 |
| gedtm30_v1_2 | 1.34 | 13.2 | 4.38 | 6.4 | 14.45 | 56.43 | 18.24 | 99.72 | 59.1 | 10.34 | 1.33 | 0.02 | 6.32 |
| copdem_glo30 | 2.42 | 29.47 | 10.91 | 9.55 | 16.96 | 57.84 | 19.01 | 99.7 | 60.2 | 12.95 | 1.56 | 0.01 | 8.22 |
| diluviumdem_v1 | 3.17 | 29.7 | 10.85 | 10.65 | 17.3 | 58.34 | 19.38 | 99.73 | 60.31 | 14.65 | 1.75 | 0.12 | 5.42 |
| DeltaDTM no data % | 2.09 | 29.71 | 11.14 | 10.71 | 19.98 | 58.3 | 19.38 | 99.74 | 62.0 | 13.32 | 2.11 | 0.76 | 2.21 |

## Why not the others

- **DeltaDTM**: cleanest ground (runway ends within 0.66 on average) but 16.4 % of land is empty and hills are flattened: Mount Faber reads 24 against 105, and the source tile says the same. Useful only as a low-ground patch.
- **Copernicus GLO-30**: a surface model. Gain 2.25 on all points, 1.06 on high-confidence and -0.19 without OSM spots; it reads high on wooded hills (summit bias 6.84).
- **DiluviumDEM**: gain only 0.2 overall, and empty on ground of 80 m or more. Its high-confidence gain (2.57) rests on runway ends alone.

## Caveats

- Today's grid is SRTM-type (nominally EGM96); the candidates use EGM2008; published heights use the Singapore datum. The offsets are a few decimetres and were not corrected.
- Bukit Timah was used to tune today's grid, so that point flatters it. Bukit Puaka is listed but not scored (quarried). There are no reservoir heights in the truth set.
- A 5x5 summit window with any empty cell is skipped: a partial maximum would be false. Air-base points are the landing area's high point, not the ground at that spot.
- Tuas Port and the Tekong polder were reclaimed after every source was flown (about 2000 to 2015), so every grid shows most or all of them as sea or empty.
- The evidence groups and the 90th-percentile residue were added to the rule after the first run was reviewed, so they were chosen with the scores known. On the first version (pooled MAE, median residue) GEDTM30 and Copernicus passed.
- The groups are small (13 and 25 points) and their ranges are wide: this fails to confirm a gain, it does not show there is none.
- "Losing elsewhere" was given no numbers. This script used: mae 0.5, residue 1.0, below1_pts 2.0, stdev 0.5, nodata_land_pct 1.0.

## Images (`data/twin/captures/terrain_eval/`)

hillshade_srtm_bare.png, hillshade_srtm_surface.png, hillshade_deltadtm_v1_1.png, hillshade_gedtm30_v1_2.png, hillshade_copdem_glo30.png, hillshade_diluviumdem_v1.png, diff_deltadtm_v1_1_minus_srtm_bare.png, diff_gedtm30_v1_2_minus_srtm_bare.png, diff_copdem_glo30_minus_srtm_bare.png, diff_diluviumdem_v1_minus_srtm_bare.png

## Every point: grid value (error)

Three points per row, to keep the file short; the grid order repeats.

| Point | Kind | Published | srtm_bare | srtm_surface | deltadtm_v1_1 | gedtm30_v1_2 | copdem_glo30 | diluviumdem_v1 | Point | Kind | Published | srtm_bare | srtm_surface | deltadtm_v1_1 | gedtm30_v1_2 | copdem_glo30 | diluviumdem_v1 | Point | Kind | Published | srtm_bare | srtm_surface | deltadtm_v1_1 | gedtm30_v1_2 | copdem_glo30 | diluviumdem_v1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Bukit Timah Hill | summit | 163.63 | 167.9 (+4.3) | 182.9 (+19.3) | - | 164.2 (+0.5) | 175.7 (+12.1) | - | Bukit Gombak | summit | 139 | 138.9 (-0.1) | 138.9 (-0.1) | - | 136.1 (-2.9) | 139.7 (+0.7) | - | Bukit Panjang hill | summit | 112 | 118.0 (+6.0) | 120.0 (+8.0) | - | 106.5 (-5.5) | 114.1 (+2.1) | - |
| Mount Faber (Faber Point) | summit | 105 | 101.8 (-3.2) | 101.8 (-3.2) | 23.7 (-81.3) | 96.0 (-9.0) | 106.3 (+1.3) | - | Telok Blangah Hill | summit | 93 | 93.0 (+0.0) | 93.0 (+0.0) | 23.5 (-69.5) | 85.5 (-7.5) | 96.9 (+3.9) | - | Bukit Batok | summit | 99.7 | 105.9 (+6.2) | 117.9 (+18.2) | - | 103.2 (+3.5) | 104.8 (+5.0) | - |
| Mount Serapong | summit | 89.81 | 80.9 (-8.9) | 95.9 (+6.1) | 11.1 (-78.7) | 85.7 (-4.2) | 99.5 (+9.7) | - | Kent Ridge summit | summit | 78 | 71.3 (-6.7) | 83.8 (+5.8) | 18.8 (-59.2) | 75.2 (-2.8) | 83.0 (+5.0) | - | Fort Canning Hill | summit | 48 | 62.1 (+14.2) | 62.1 (+14.2) | 7.4 (-40.6) | 49.4 (+1.4) | 54.2 (+6.2) | 48.7 (+0.7) |
| Pearl's Hill | summit | 47 | 56.3 (+9.3) | 66.0 (+18.9) | 12.2 (-34.8) | 54.4 (+7.4) | 66.3 (+19.3) | 53.3 (+6.3) | Bukit Brown | summit | 48 | 43.0 (-5.0) | 58.0 (+9.9) | 24.8 (-23.2) | 44.0 (-4.0) | 58.8 (+10.8) | 39.1 (-8.9) | Mount Sinai | summit | 36 | 37.0 (+1.1) | 58.0 (+22.1) | 23.9 (-12.1) | 38.1 (+2.1) | 42.0 (+6.0) | 37.4 (+1.4) |
| Bukit Puaka (Pulau Ubin) (not scored) | summit | 75 | 13.9 (-61.0) | 28.9 (-46.0) | 3.9 (-71.1) | 31.4 (-43.6) | 39.0 (-36.0) | 21.7 (-53.3) | Changi WSSS ARP (control tower) | aerodrome | 6.66 | 9.3 (+2.7) | 13.4 (+6.8) | 7.7 (+1.0) | 7.3 (+0.6) | 8.2 (+1.5) | 6.7 (+0.0) | Changi THR 02L | aerodrome | 6.64 | 8.8 (+2.2) | 8.8 (+2.2) | 6.4 (-0.2) | 5.6 (-1.0) | 6.0 (-0.6) | 7.0 (+0.3) |
| Changi THR 20R (displaced) | aerodrome | 3.98 | 1.9 (-2.1) | 1.9 (-2.1) | 4.4 (+0.4) | 4.0 (+0.1) | 4.0 (+0.0) | 3.7 (-0.3) | Changi THR 02C | aerodrome | 4.8 | 11.8 (+7.0) | 11.8 (+7.0) | 5.0 (+0.2) | 4.7 (-0.1) | 4.5 (-0.3) | 4.8 (+0.0) | Changi THR 20C | aerodrome | 4.8 | 6.8 (+2.0) | 6.8 (+2.0) | 4.4 (-0.4) | 4.2 (-0.6) | 4.0 (-0.8) | 4.9 (+0.1) |
| Changi THR 02R | aerodrome | 4.77 | 1.6 (-3.2) | 1.6 (-3.2) | 5.7 (+0.9) | 3.9 (-0.9) | 5.2 (+0.4) | 3.5 (-1.3) | Changi THR 20L | aerodrome | 4.71 | 5.0 (+0.3) | 5.0 (+0.3) | 4.8 (+0.1) | 4.5 (-0.2) | 4.4 (-0.3) | 4.3 (-0.5) | Seletar WSSL ARP | aerodrome | 14 | 12.6 (-1.4) | 12.6 (-1.4) | 7.9 (-6.1) | 9.1 (-4.9) | 10.0 (-4.0) | 9.3 (-4.7) |
| Seletar THR 03 | aerodrome | 14 | 10.1 (-3.9) | 10.1 (-3.9) | 11.0 (-3.0) | 12.4 (-1.6) | 12.9 (-1.1) | 13.3 (-0.7) | Seletar THR 21 | aerodrome | 5 | 8.4 (+3.4) | 8.4 (+3.4) | 5.1 (+0.1) | 4.1 (-0.9) | 4.8 (-0.2) | 4.8 (-0.2) | Paya Lebar Air Base WSAP | aerodrome | 20 | 15.5 (-4.5) | 15.5 (-4.5) | 14.7 (-5.3) | 14.3 (-5.7) | 14.3 (-5.7) | 13.7 (-6.3) |
| Tengah Air Base WSAT | aerodrome | 15.24 | 14.0 (-1.2) | 14.0 (-1.2) | 12.8 (-2.4) | 11.9 (-3.3) | 12.5 (-2.8) | 12.2 (-3.1) | Sembawang Air Base WSAG | aerodrome | 25.82 | 25.0 (-0.9) | 25.0 (-0.9) | 21.8 (-4.1) | 20.9 (-5.0) | 21.5 (-4.3) | 21.4 (-4.4) | OSM aerodrome Sembawang | spot | 26 | 26.9 (+0.9) | 41.2 (+15.2) | 28.9 (+2.9) | 30.0 (+4.0) | 42.1 (+16.1) | 27.4 (+1.4) |
| OSM aerodrome Changi | spot | 7 | 11.0 (+4.0) | 11.0 (+4.0) | 4.3 (-2.7) | 3.9 (-3.1) | 3.9 (-3.1) | 3.7 (-3.3) | OSM aerodrome Paya Lebar | spot | 20 | 23.7 (+3.7) | 37.9 (+17.9) | 16.4 (-3.6) | 24.2 (+4.2) | 37.6 (+17.6) | 24.5 (+4.5) | OSM aerodrome Hang Nadim (Indonesia) | spot | 38 | 23.0 (-15.0) | 23.0 (-15.0) | 21.4 (-16.6) | 20.5 (-17.5) | 20.8 (-17.2) | 20.2 (-17.8) |
| Peng Kang Hill | spot | 59 | 42.9 (-16.1) | 57.6 (-1.4) | 12.7 (-46.3) | 51.5 (-7.5) | 57.7 (-1.3) | 42.0 (-17.0) | Bukit Pengerang (Malaysia) | spot | 185 | 174.5 (-10.5) | 181.8 (-3.2) | - | 172.0 (-13.0) | 180.5 (-4.5) | - | Bukit Tajam (Malaysia) | spot | 44.1 | 43.7 (-0.4) | 43.7 (-0.4) | 3.2 (-40.9) | 33.8 (-10.3) | 45.0 (+0.9) | 31.4 (-12.7) |
| Kent Ridge Park | spot | 61 | 58.4 (-2.6) | 70.8 (+9.8) | 14.6 (-46.4) | 62.9 (+1.9) | 70.3 (+9.3) | 53.1 (-7.9) | Jurong Hill | spot | 60 | 54.0 (-6.0) | 60.4 (+0.4) | 7.8 (-52.2) | 56.3 (-3.7) | 66.5 (+6.5) | 47.0 (-13.0) | Marina Hill | spot | 50 | 54.0 (+4.0) | 65.7 (+15.7) | - | 65.5 (+15.4) | 64.2 (+14.2) | 51.0 (+1.0) |
| Bajau Hill | spot | 64 | 44.4 (-19.6) | 59.4 (-4.6) | 16.7 (-47.3) | 53.0 (-11.0) | 62.0 (-2.0) | 48.9 (-15.1) | OSM peak 11406975880 | spot | 76 | 60.0 (-16.0) | 75.0 (-1.0) | 24.4 (-51.6) | 67.8 (-8.2) | 76.0 (-0.1) | 57.1 (-18.9) | P. Salu | spot | 13 | 0.0 (-13.0) | 0.0 (-13.0) | - | 0.0 (-13.0) | 0.0 (-13.0) | 0.0 (-13.0) |
| P. Biola | spot | 22 | 0.0 (-22.0) | 0.0 (-22.0) | - | 0.0 (-22.0) | 0.0 (-22.0) | 0.0 (-22.0) | Pulau Subar Laut | spot | 22 | 11.2 (-10.8) | 22.3 (+0.3) | 3.8 (-18.2) | 16.7 (-5.3) | 25.6 (+3.6) | 8.4 (-13.6) | Pulau Subar Darat | spot | 25 | 9.7 (-15.3) | 24.5 (-0.5) | 3.9 (-21.1) | 12.6 (-12.4) | 23.0 (-2.0) | 9.2 (-15.8) |
| OSM peak 11673353763 | spot | 76 | 73.4 (-2.6) | 73.4 (-2.6) | - | 72.9 (-3.1) | 76.7 (+0.7) | 68.1 (-7.9) | Bukit Kallang | spot | 100 | 90.7 (-9.3) | 105.7 (+5.7) | - | 91.8 (-8.2) | 106.7 (+6.7) | - | Tanjong Tajam Hill | spot | 56 | 47.5 (-8.5) | 62.5 (+6.5) | 13.7 (-42.3) | 53.4 (-2.6) | 62.5 (+6.5) | 46.4 (-9.6) |
| Rambutan Hill | spot | 56 | 43.6 (-12.4) | 58.6 (+2.6) | 29.0 (-27.0) | 50.8 (-5.2) | 65.3 (+9.3) | 39.7 (-16.3) | FOFO Hill | spot | 56 | 40.7 (-15.3) | 55.7 (-0.3) | 7.7 (-48.3) | 44.4 (-11.6) | 56.8 (+0.8) | 35.4 (-20.6) | Elephant Hill | spot | 75 | 54.4 (-20.6) | 69.4 (-5.6) | 9.7 (-65.3) | 63.0 (-12.0) | 72.0 (-3.0) | 58.0 (-17.0) |
| Botak Hill (Tekong) | spot | 41 | 29.9 (-11.2) | 37.1 (-3.9) | 10.2 (-30.8) | 41.7 (+0.7) | 46.2 (+5.2) | 38.8 (-2.2) | OSM peak 14181070513 | spot | 72 | 74.8 (+2.8) | 89.8 (+17.8) | - | 76.0 (+4.0) | 90.1 (+18.1) | - | Bukit Peirce | spot | 87 | 74.0 (-13.0) | 88.9 (+1.9) | - | 83.5 (-3.5) | 94.3 (+7.3) | - |
| Bukit Saleh | spot | 66 | 61.2 (-4.8) | 76.2 (+10.2) | - | 64.4 (-1.6) | 75.8 (+9.8) | 52.1 (-13.9) | OSM peak 14205654943 | spot | 84 | 73.9 (-10.1) | 73.9 (-10.1) | 7.7 (-76.3) | 68.9 (-15.1) | 75.5 (-8.5) | 64.4 (-19.6) | OSM peak 14205654945 | spot | 77 | 46.8 (-30.2) | 61.8 (-15.2) | 12.6 (-64.4) | 61.8 (-15.2) | 67.1 (-9.9) | 54.2 (-22.8) |
| OSM peak 14205654946 | spot | 63 | 42.0 (-21.0) | 57.0 (-6.0) | 14.3 (-48.7) | 53.0 (-10.0) | 58.6 (-4.4) | 48.5 (-14.4) | OSM peak 14205654947 | spot | 61 | 40.7 (-20.3) | 55.7 (-5.3) | 8.8 (-52.2) | 49.7 (-11.3) | 59.4 (-1.6) | 35.7 (-25.3) | OSM peak 14205654948 | spot | 66 | 52.2 (-13.8) | 67.2 (+1.2) | - | 58.1 (-7.9) | 64.6 (-1.4) | 46.6 (-19.4) |
| OSM peak 14205654949 | spot | 68 | 51.9 (-16.1) | 66.9 (-1.1) | 8.8 (-59.2) | 55.7 (-12.3) | 70.4 (+2.4) | 50.2 (-17.8) | OSM peak 14205667502 | spot | 78 | 70.3 (-7.7) | 77.8 (-0.2) | 24.9 (-53.1) | 74.3 (-3.7) | 83.1 (+5.1) | - | Farrer Road peak | spot | 75 | 22.7 (-52.3) | 25.6 (-49.4) | 9.4 (-65.6) | 8.3 (-66.7) | 9.0 (-66.0) | 9.7 (-65.3) |
| Temple Hill | spot | 45 | 36.2 (-8.8) | 50.4 (+5.4) | 8.1 (-36.9) | 39.9 (-5.1) | 49.5 (+4.5) | 39.8 (-5.2) | Fairy Point Hill | spot | 28 | 24.9 (-3.1) | 34.1 (+6.1) | 4.3 (-23.7) | 31.8 (+3.8) | 34.1 (+6.1) | 26.1 (-1.9) | Mount Imbiah | spot | 62 | 47.1 (-14.9) | 62.0 (+0.0) | 8.8 (-53.1) | 58.9 (-3.1) | 66.7 (+4.7) | 49.3 (-12.7) |
| OSM peak 14209845337 | spot | 83 | 70.1 (-12.9) | 84.8 (+1.9) | - | 78.3 (-4.7) | 85.3 (+2.3) | - | OSM peak 14209845338 | spot | 46 | 52.9 (+6.9) | 52.9 (+6.9) | 21.6 (-24.4) | 42.6 (-3.4) | 57.5 (+11.5) | 39.4 (-6.6) | Morison Hill | spot | 15 | 7.2 (-7.8) | 11.7 (-3.3) | 5.3 (-9.7) | 17.2 (+2.2) | 16.6 (+1.6) | 12.5 (-2.5) |
| Bukit Chandu | spot | 48 | 38.0 (-10.0) | 51.3 (+3.3) | 9.6 (-38.4) | 51.5 (+3.5) | 55.5 (+7.5) | 41.6 (-6.4) | Cairn Hill | spot | 31 | 19.1 (-11.9) | 40.9 (+9.9) | 8.1 (-22.9) | 34.2 (+3.2) | 36.8 (+5.8) | 28.8 (-2.2) | Tanglin Hill | spot | 29 | 35.2 (+6.2) | 35.2 (+6.2) | 14.0 (-15.0) | 30.9 (+1.9) | 33.9 (+4.9) | 27.2 (-1.8) |
| Mount Echo | spot | 16 | 15.9 (-0.1) | 19.5 (+3.5) | 10.2 (-5.8) | 18.3 (+2.3) | 19.1 (+3.1) | 16.0 (+0.0) | Mount Victoria | spot | 29 | 13.0 (-16.0) | 39.0 (+10.1) | 20.5 (-8.5) | 32.0 (+3.0) | 34.3 (+5.3) | 23.8 (-5.2) | Mount Pleasant | spot | 36 | 41.7 (+5.7) | 45.5 (+9.5) | 8.9 (-27.1) | 35.0 (-0.9) | 40.1 (+4.1) | 34.6 (-1.4) |
| Military Hill | spot | 58 | 48.7 (-9.3) | 63.7 (+5.7) | 26.1 (-31.9) | 48.8 (-9.2) | 57.1 (-0.9) | 46.8 (-11.2) | Bungalow Hill | spot | 49 | 56.0 (+7.0) | 71.4 (+22.4) | 24.2 (-24.8) | 51.5 (+2.5) | 63.3 (+14.3) | 53.9 (+4.9) | Bukit Stinga | spot | 29 | 24.5 (-4.5) | 31.0 (+2.0) | 19.5 (-9.5) | 29.1 (+0.1) | 37.0 (+8.0) | 23.5 (-5.5) |
| Rifle Hill | spot | 33 | 26.7 (-6.3) | 41.7 (+8.7) | 13.7 (-19.3) | 39.2 (+6.2) | 51.6 (+18.6) | 28.9 (-4.1) | OSM peak 14269715630 | spot | 43 | 39.2 (-3.8) | 54.2 (+11.2) | 16.5 (-26.5) | 41.4 (-1.6) | 50.6 (+7.6) | 30.5 (-12.5) | OSM peak 14290582064 | spot | 73 | 56.5 (-16.4) | 71.5 (-1.6) | - | 71.4 (-1.6) | 74.9 (+1.9) | 60.1 (-12.9) |
| OSM peak 14290582065 | spot | 61 | 49.9 (-11.1) | 64.8 (+3.8) | - | 57.2 (-3.8) | 65.3 (+4.3) | 54.0 (-7.0) | OSM peak 14290582066 | spot | 62 | 58.8 (-3.2) | 73.8 (+11.8) | 27.4 (-34.6) | 62.2 (+0.2) | 72.4 (+10.4) | 54.3 (-7.7) | OSM peak 14290582067 | spot | 47 | 33.9 (-13.2) | 48.9 (+1.9) | 13.0 (-34.0) | 45.4 (-1.6) | 47.5 (+0.5) | 35.5 (-11.5) |
| OSM peak 14290582068 | spot | 42 | 35.1 (-6.9) | 45.8 (+3.8) | - | 39.6 (-2.4) | 53.4 (+11.4) | 33.3 (-8.7) | OSM peak 14295378488 | spot | 72 | 61.4 (-10.6) | 76.3 (+4.3) | - | 70.0 (-2.0) | 78.8 (+6.8) | - | OSM peak 14295378489 | spot | 62 | 51.9 (-10.2) | 65.6 (+3.6) | - | 58.9 (-3.1) | 68.0 (+6.0) | 52.7 (-9.3) |
| OSM peak 14295403537 | spot | 54 | 50.2 (-3.8) | 56.7 (+2.7) | - | 53.8 (-0.2) | 58.9 (+4.9) | 43.0 (-11.1) | Gunner Kop | spot | 44 | 47.0 (+3.0) | 59.6 (+15.6) | 15.8 (-28.2) | 50.7 (+6.7) | 55.0 (+11.0) | 43.3 (-0.7) | Bare Hill | spot | 62 | 50.0 (-12.0) | 61.1 (-0.9) | 21.9 (-40.1) | 57.6 (-4.4) | 69.0 (+7.0) | 47.5 (-14.5) |
| South Ridges | spot | 39 | 19.7 (-19.3) | 34.8 (-4.2) | 14.7 (-24.3) | 36.9 (-2.1) | 41.9 (+2.9) | 24.2 (-14.8) | Russell's Hill | spot | 18 | 12.2 (-5.8) | 26.4 (+8.4) | 19.0 (+1.0) | 27.0 (+9.0) | 31.0 (+13.0) | 15.2 (-2.8) | Grave Hill | spot | 30 | 41.6 (+11.6) | 41.6 (+11.6) | 7.3 (-22.7) | 35.0 (+5.0) | 41.6 (+11.6) | 25.1 (-4.9) |
| Mount Siloso | spot | 45 | 31.9 (-13.1) | 44.8 (-0.2) | 4.3 (-40.7) | 33.2 (-11.8) | 43.1 (-1.9) | 39.5 (-5.5) | Bukit Batok Hillside Park | spot | 67 | 59.0 (-8.0) | 75.1 (+8.1) | 20.3 (-46.7) | 59.6 (-7.4) | 67.4 (+0.4) | 54.0 (-13.0) |  |  |  |  |  |  |  |  |  |
