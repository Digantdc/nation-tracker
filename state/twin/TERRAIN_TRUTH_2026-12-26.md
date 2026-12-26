# Singapore terrain truth set, 2026-12-26

Data: `TERRAIN_TRUTH_2026-12-26.json` (92 points). Score the high-confidence points first; treat OSM spots as a secondary check.

| Group | Count | Confidence | Source |
|---|---|---|---|
| Runway thresholds (Changi 6, Seletar 2) | 8 | high | CAAS eAIP, fetched |
| Aerodrome reference points | 5 | medium | AIP, search excerpts, Wikipedia |
| Named summits | 13 | 5 high, 7 medium, 1 low | sgbukits (cites MINDEF maps), OSM, Wikipedia |
| OSM spot heights | 66 | medium | OpenStreetMap, crowd-sourced |
| Flat zones | 21 | - | OSM geometry |
| Reclaimed zones | 13 | bboxes hand-drawn | BiblioAsia, MPA, Wikipedia |

| Point | m | Confidence |
|---|---|---|
| Bukit Timah | 163.63 | high |
| Bukit Gombak | 139 | high |
| Bukit Panjang | 112 | high |
| Mount Faber | 105 | high |
| Telok Blangah Hill | 93 | high |
| Bukit Batok | 99.7 | medium |
| Mount Serapong | 89.81 | medium |
| Kent Ridge | 78 | medium |
| Fort Canning / Bukit Brown | 48 / 48 | medium |
| Pearl's Hill / Mount Sinai | 47 / 36 | medium |
| Bukit Puaka | 75 | low (quarried; do not score) |
| Changi / Seletar aerodrome | 6.66 / 14 | ARP medium |
| Paya Lebar / Tengah / Sembawang | 20 / 15.24 / 25.82 | medium |

## Gaps
- No reservoir water level was citable.
- No elevation for Changi Air Base (East) from a source that could be attributed; no coordinate for the Tekong high point.
- 3 m to 4 m (2011) rule seen only as a search excerpt. Only Tuas Phase 1 at 5 m was confirmed on a fetched page.
- Runway and reservoir bboxes are envelopes: clip to the OSM geometry before computing spread.
- Malaysian and Indonesian OSM points inside the bbox are labelled; drop them if scoring Singapore only.
- WebFetch used about 45 pages against a budget of about 30.
