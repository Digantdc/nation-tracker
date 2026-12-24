# Underground research register (lane R2 — research-underground)

Owner lane: R2. Files this lane writes (and no others):

| File | What it is |
|---|---|
| `data/twin/underground/known.json` | 151 hand-researched underground / utility items, array per CONTRACT §3.4 (gitignored data) |
| `data/twin/underground/stations_depth.json` | `{station name as in data/geo/mrt_stations.geojson: {depth_m, source, note, confidence, ...}}` — 46 entries, 34 with a depth figure |
| `data/twin/underground/depths_research.json` | R2b (2026-12-24): 41 per-line station depth rows, 19 structure depth facts, 39 published vertical relations, `source_terms` host register (gitignored data) |
| `docs/twin/UNDERGROUND_SOURCES.md` | this register |

Geometry for road tunnels and pedestrian links is lane E1's (`data/twin/underground/road_tunnels.json`, `pedestrian.json`, OpenStreetMap);
`known.json` items carry `osm_name` where they were snapped to those OSM features so the renderer can join facts to geometry.

## Schema notes — please record under CONTRACT "Additions" (R2 may not edit CONTRACT.md)

- New `kind` values used in `known.json` beyond §3.4: `rail_tunnel` (MRT/RTS line sections, polyline through station centroids), `road_tunnel`
  (fact table + chained OSM carriageway), `substation`, `power_plant`, `reservoir`, `water_plant`, `gas_terminal`. Existing kinds used:
  `cable_tunnel`, `sewer_tunnel`, `cavern`, `water_pipeline`, `gas_pipeline`, `pedestrian_link`, `services_tunnel`.
- New fields on every item: `confidence` (`high` = official/OSM point or published figure; `medium` = published fact with digitised alignment;
  `low` = inferred alignment or uncited figure). Kind-specific extras: `line_code`, `mode`, `voltage_kv`, `capacity_mw`, `fuel`, `capacity_m3`,
  `plant_type`, `capacity_ml_d`, `cavern_type`, `ref`, `osm_name`.
- `depth_m` is 0 for surface facilities (plants, substations, reservoirs); negative for everything underground; nominal placeholders are flagged in `notes`.
- `stations_depth.json` extras: `confidence`, `line` (when the figure is for one line of an interchange), `crl_depth_m` / `rts_depth_m` for future
  platforms, and `depth_m: null` where no figure exists (use the line default from CONTRACT: MRT tunnel −20 m).
- Station-name quirks honoured: `Harbourfront`, `One North`, `Macpherson`, `Garden By The Bay`, `Founders' Memorial`, `River Valley` (= Fort Canning DT20).
  Future stations (CRL, TEL5, DTL3e, JRL) are referenced from `data/geo/mrt_future.geojson` (`station` property); `Elias` is the only future station with a depth.

## Coverage by kind (known.json)

rail_tunnel 16 · road_tunnel 11 · sewer_tunnel 10 · cable_tunnel 6 · substation 17 · power_plant 18 · reservoir 17 · water_plant 17 ·
water_pipeline 6 · gas_pipeline 6 · gas_terminal 3 · cavern 15 · services_tunnel 2 · pedestrian_link 7 — confidence: high 76 · medium 51 · low 24.

## Ten weakest items (lowest confidence — fix first when a better source appears)

1. `cable_id_planned` — Indonesia import cable landing: placeholder point south of Jurong Island; no landing point published.
2. `cable_ew` — SP East-West 400 kV tunnel: only the two end substations are exact; the 16.5 km alignment between them is inferred.
3. `gas_transmission_note` — PowerGas high-pressure corridors: schematic hint only, real corridors unpublished.
4. `dtss_spur` — DTSS Phase 1 Spur Tunnel: route from Commonwealth Ave via Farrer/Adam/Lornie Rd inferred from shaft labels on PUB's schematic.
5. `water_johor` — Johor River pipelines: Causeway crossing certain, onshore route beyond Woodlands Rd inferred; pipe count/diameters not found.
6. `cable_tuasbay` — Tuas Bay immersed cable tunnel: existence + 2.1 km from an ITA record (DNS failure, search snippet only); alignment/depth guessed.
7. `sub_jurongpier` — Jurong Pier substation: inferred from the power-station site; voltage unconfirmed.
8. `ww_woodleigh` — Woodleigh Waterworks: point approximate; not in OSM or Nominatim.
9. `gas_wnts` / `gas_ssumatra` / `gas_malaysia` — subsea gas pipeline approaches: only the last few km drawn, schematic.
10. `cav_labrador_tunnels` and `dtss_changi_outfall` — heritage tunnel location and outfall bearings are schematic.

Also low: `sub_mayroad`, `sub_gambas` (shaft sites located by road name only), `pp_keppel_sakra` (not in OSM), `rail_ecid`, `road_changi_t2t5`,
`water_murnane_fc`, `water_ji_newater_main`, `gas_senoko_gasworks`, `ped_raffles_place`.

## Source register — every URL used, what it supplied, where it went

| Source | Supplied | Used in |
|---|---|---|
| OpenStreetMap via Overpass (public instance `https://maps.mail.ru/osm/tools/overpass/api/interpreter`, 2 one-off queries; `overpass-api.de` was at capacity) | exact points for power plants, 400/230 kV substations, WRPs, waterworks, desalination/NEWater plants, service reservoirs, reservoirs, Sakra ORF, JRC, Marina Barrage, Battlebox, CityLink/Esplanade Xchange, Lornie Highway, Woodsville | all `approx:false` points |
| OSM Nominatim `https://nominatim.openstreetmap.org/search` (18 one-off queries, 1.2 s apart, identifying User-Agent, results cached in scratch) | May Road, Gambas Ave, Benoi Rd, Attap Valley Rd, Jurong Port, Bidadari Park, Kranji/Poyan Reservoir, Jurong Lake | shaft/ORF/FSRU/reservoir points marked `approx:true` |
| `data/twin/underground/road_tunnels.json`, `pedestrian.json` (lane E1, OSM) | tunnel carriageway geometry for KPE, MCE, CTE Chin Swee + Kampong Java, Fort Canning Link, Woodsville, Sentosa Gateway, Sime Underpass; CityLink Mall w460428756, Esplanade Xchange w460428767 | `road_tunnel`, `pedestrian_link` coords |
| `data/geo/mrt_stations.geojson`, `data/geo/mrt_future.geojson`, `data/geo/mrt_lines.geojson` (URA MP2025) | station names/centroids, ground_level per segment, future station sites | `rail_tunnel` polylines, `stations_depth.json` keys |
| `data/geo/roads.geojson` (official km-marker centrelines) | AYE and ECP centrelines | DTSS South / North tunnel alignment hints |
| https://biblioasia.nlb.gov.sg/vol-18/issue-2/jul-sep-2022/underground-space-singapore/ | MRT 30–40 m; CTE tunnels 0.7 + 1.7 km (1991); MCE 420 m under seabed; CST 5.7 km/20 m/2006; SP tunnels 60–80 m, 6–11 m dia; DTSS 55 m; UAF 2008; JRC 150 m/1.47 M m³; Battlebox 9 m; CityLink 2000; Marina Bay Link Mall 2010 | many |
| https://biblioasia.nlb.gov.sg/vol-20/issue-2/jul-sep-2024/singapore-malaysia-johor-causeway/ | Causeway 1,056 m (1924), 3.5 × 2.4 m pipe tunnel under the lock | `water_johor` |
| https://www.spgroup.com.sg/about-us/media-resources/energy-hub/reliability/planning-for-singapores-long-term-network-reliability | N–S 18.5 km Gambas→May Rd, E–W 16.5 km Ayer Rajah→Paya Lebar, Jurong Island–Pioneer 5 km, ~60 m deep, 2012–2018, 1,200 km cable capacity | `cable_*`, `sub_*` |
| https://www.spgroup.com.sg/about-us/media-resources/news-and-media-releases/SP-Group-marks-20-years-of-MarinaBay-district-cooling-network-operations-with-plans-for-expansion | DC network 5 km, 28 buildings, 75,500 RT by 2030, George St + Union Square plants | `dc_marinabay` |
| https://www.jtc.gov.sg/find-space/jurong-rock-caverns · https://en.wikipedia.org/wiki/Jurong_Rock_Caverns | 130 m under Banyan Basin, 5 caverns, 1.47 M m³, opened 2 Sep 2014, S$950 M | `gas_jrc` |
| PUB DTSS1 asset schematic PDF (`/-/media/PUB/Industry/.../DTSS1-Assets-simplifiedfor-GIC4.pdf`) | 48 km, 38 shafts, North/Spur tunnel shaft labels (Kranji Rd, Mandai Rd, Lentor Ave, AMK Ave 5/1, Braddell Rd, Kallang River, ECP, Lornie/Sime Rd, Commonwealth Ave) | `dtss_north`, `dtss_spur` |
| PUB DTSS2 factsheet 20 Nov 2017 (NAS `.../20171120003/2_DTSS2%20Factsheet_20Nov2017.pdf`) · PUB DTSS2 newsletter Dec 2025 (`/-/media/PUB/DTSS/PDF/DTSS2-Newsletter_Dec2025.pdf`) | South 28 km, Industrial 7 km, link sewers 60–63 km, 35–55 m deep, Tuas WRP 650,000 m³/d, 57% complete | `dtss_south`, `dtss_industrial`, `dtss_tuas_wrp` |
| https://aecom.com/projects/deep-tunnel-sewerage-system-phase-2 · https://www.arup.com/projects/singapore-deep-tunnel-sewerage-system-tuas-water/ | "largely under the AYE"; 1.6 km Jurong Island crossing >95 % under seabed | `dtss_south`, `water_ji_tunnel` |
| https://www.jacobs.com/projects/pub-singapores-water-agencys-new-subsea-tunnel-meet-singapores-growing-newater-demand | 1.6 km, 6 m dia, 2200 + 1200 mm pipes, S$116 M | `water_ji_tunnel` |
| https://www.herrenknecht.com/en/references/referencesdetail/1090/ | 28 km bored 2001–05, up to 50 m deep, 4.45–7.2 m | `dtss_north` |
| PUB construction pages (`app.pub.gov.sg/constructionprojects/...prjID=554, 1748, 1752, 1802`; DNS failed — facts from search snippets) | Murnane pipeline packages, T-07/T-08 tunnel stretches, Jurong Island mains | `water_murnane*`, `dtss_*`, `water_ji_newater_main` |
| NAS Murnane map (`nas.gov.sg/archivesonline/data/pdfdoc/20171122012/Map.pdf`) | 22 km route Murnane SR → Marina South, half under the Rail Corridor | `water_murnane` |
| PUB press releases: Tengah SR (2026/06), Bidadari underground SR (2024/06), Kranji WRP redevelopment (2023/03), NEWater Visitor Centre closure (2024/06), Changi WRP third expansion (2024/06), Jurong Island desalination (2022/04) | dates/capacities | `sr_*`, `nw_*`, `ds_ji`, `dtss_*_wrp` |
| https://www.mse.gov.sg/policies/water/ | 4 NEWater factories, 5 desal plants, 250 mgd Johor entitlement to 2061 | `water_johor`, `ds_*` |
| Wikipedia (CC BY-SA 4.0): Water supply and sanitation in Singapore; List of dams and reservoirs; Public Utilities Board; NEWater; Marina Barrage; Tengeh Reservoir; List of power stations; National Grid (Malaysia); KPE; MCE; CTE; Fort Canning Tunnel; Woodsville Interchange; List of underpasses and tunnels; North–South Corridor; Changi Airport T5; Changi Airport MRT; Woodlands North; King Albert Park; CityLink Mall; Marina Bay Link Mall; Esplanade; ION Orchard; UAF; line articles; every station article in `stations_depth.json` | capacities, dates, lengths, station depths (each cited to LTA/academic sources inside the article) | throughout |
| https://www.sgtrains.com/network-figures.html | Raffles Place 21.3 m, Newton 13 m cross-check | `stations_depth.json` (medium) |
| LTA: expressways page, road_tunnel_operations_safety page, NSC revised timeline (2026/9), Lornie Highway openings (2019/3/2), Cross Island Line, CRL Punggol Extension (2020/3; Elias contract 2023/1), TEL, JRL pages | NSC 21.5/8.8/12.3 km + 2029/2031; CRL stages; Elias 40 m / 50 m tunnels; TEL5 2026; JRL elevated | `road_nsc`, `rail_crl*`, `rail_tel5`, `rail_dtl3e` |
| https://www.mot.gov.sg/news-resources/newsroom/cross-island-line-to-run-70-metres-under-central-catchment-nature-reserve/ | 70 m under CCNR, typical 20–30 m | `rail_crl_ccnr` |
| EMA: interconnector upgrade (2022), Tuas cable tunnel repair (2020), Labrador underground substation feature (2025), regional power grids page · MTI two new interconnections release · MTI/METI written reply on natural gas | 1,000 MW interconnector; Tuas tunnel cracks; Labrador 230 kV underground; import approvals; gas network facts (EMA pages are JS-rendered — facts via search snippets) | `cable_my_ic`, `cable_tuasbay`, `sub_labrador_ug`, `cable_id_planned`, `gas_*` |
| https://www.gassupply.com.sg/what-we-do/useful-info/pipeline-network-map (404 now; facts from snippets) · EMA consultation PDF on Keppel Gas s.38 application | Sakra/Attap Valley ORFs, Network 1/2 pressures, PowerGas-owned ORF→Keppel pipeline | `gas_*` |
| https://www.sg101.gov.sg/resources/archives/challengeaccepted-asia-first-lng-terminal-in-jurong/ · SLNG S2T press release PDF (Oct 2024) | SLNG 2013, tanks, 11 mtpa; FSRU 5 mtpa at Jurong Port | `gas_slng`, `gas_fsru` |
| https://www.ura.gov.sg/guidelines/circulars/dc21-01/ · NCCS speech 3 Mar 2016 (Marina Bay DC commissioning) | CST Act in force 7 Jan 2021; "four kilometre-long" tunnel network; DC since 2006 | `cst_marinabay`, `dc_marinabay` |
| https://www.wsp.com/en-gl/projects/supporting-safe-construction-of-a-road-tunnel-to-ease-traffic-congestion · https://www.torque.com.sg/news/delayed-sentosa-gateway-tunnel-open-april-27/ | Sentosa Gateway Tunnel 1.3 km, opened 27 Apr 2017 | `road_sgt` |
| https://tunnelbuilder.com/News/Major-Tunnel-Milestone-Achieved-Tunnels-Linking-Future-Changi-Airport-T5-to-T2-Completed.aspx | T2–T5 three bored tunnels ~1.7 km | `road_changi_t2t5` |
| https://sg.news.yahoo.com/underground-science-city-spore-feasible-study-101129164--sector.html · https://surbanajurong.com/sector/underground-science-city | USC 2012 feasibility, 40 caverns, 4,200 workers; status = proposal | `cav_usc` |
| https://cases.ita-aites.org/search-the-database/project/214-tuas-bay-cable-tunnel (DNS failed; snippet) | immersed length 2.1 km | `cable_tuasbay` |

## Terms / licence register (read before use; verdicts)

| Source | Terms page | Quote | Verdict |
|---|---|---|---|
| OpenStreetMap | https://www.openstreetmap.org/copyright | ODbL: "You are free to copy, distribute, transmit and adapt our data, as long as you credit OpenStreetMap and its contributors." | OK — attribution strip "© OpenStreetMap contributors (ODbL)" required (CONTRACT §5) |
| Overpass API | https://wiki.openstreetmap.org/wiki/Overpass_API | public instances ask for fair use; overpass-api.de "is for use by the OSM community" and was at capacity | OK — 2 one-off queries on the VK Maps public instance listed on that wiki page |
| Nominatim | https://operations.osmfoundation.org/policies/nominatim/ | "absolute maximum of 1 request per second"; "a valid HTTP Referer or User-Agent identifying the application"; "Results must be cached" | OK — 18 queries at 1.2 s, custom UA, cached; data ODbL |
| Wikipedia | https://en.wikipedia.org/wiki/Wikipedia:Copyrights | text under CC BY-SA 4.0, "attribution ... by a hyperlink or URL to the article" | OK — facts only, article URL kept per item |
| LTA | https://www.lta.gov.sg/content/ltagov/en/terms-of-use.html | contents "shall not be reproduced, republished ... without the prior written permission of LTA" | facts/figures only, no text or images copied; cite URL |
| URA | URA Terms of Use (site footer) | "permitted to view, download and print the Materials for personal and non-commercial use" | facts only; CST protection-zone maps NOT copied |
| JTC | https://www.jtc.gov.sg/terms-of-use | "permitted to download and print the materials ... for personal, non-commercial use" | facts only |
| MSE | https://www.mse.gov.sg/terms-of-use | "personal, internal, non-commercial or informational purposes only" | facts only |
| MOT | https://www.mot.gov.sg/terms-of-use | contents "shall not be reproduced, republished ..." without consent | facts only |
| SP Group | https://www.spgroup.com.sg/terms-of-use | content "may not be reproduced, transmitted, published ..." without prior written consent | facts only |
| SGTrains | https://www.sgtrains.com/about-terms.html | "Reproduction of such materials must have permission sought and approved by us" | one number cross-check only, attributed, confidence medium |
| WSP | https://www.wsp.com/en-gl/terms-of-use | "You may only use or reproduce the information in the Content for your own personal, non-commercial or educational use." | two facts (length, opening date) only |
| Yahoo News SG | https://legal.yahoo.com/sg/en/yahoo/terms/otos/index.html | "Unless you have explicit written permission, you must not reproduce, modify, rent, lease, sell, trade ..." | facts only (2012 study figures) |
| Surbana Jurong | https://sjgroup.com/terms-of-use/ | "No material, graphic or image from this website may be appropriated or modified in any manner, or reproduced ... without the prior written permission of Surbana Jurong." | facts only (status of USC) |
| PUB, EMA, NLB BiblioAsia, NAS, NCCS, MTI, SG101 | gov.sg standard terms (PUB terms URL 404; EMA/NLB terms pages JS-rendered, empty) | same template as MSE/MOT above (personal, non-commercial; no reproduction without consent) — assumed, not individually retrieved | facts only, attributed; PDFs read with pdftotext, nothing reproduced |
| Herrenknecht, AECOM, Arup, Jacobs, Torque, tunnelbuilder, SLNG | terms pages not located (404; Torque 403) | — | single numeric facts only, attributed by URL; re-check before any quotation |

## Failures and gaps the next lane must know

- Unreachable: `info.pub.gov.sg`, `app.pub.gov.sg`, `pub.gov.sg` (no www), `cases.ita-aites.org` (DNS); EMA, SIEW, NLB Infopedia, MND speech, Changi Airport Group pages render via JavaScript (empty); several LTA (DTL3e, Lornie 2018/19, Annex B) and Wikipedia (DTSS, Lornie Highway, Sentosa Gateway, SLNG) URLs 404. Facts from those are search-snippet-derived and marked in `notes`.
- No published depth for ~60 underground stations (Havelock, Esplanade, Telok Ayer, Downtown, Tanjong Pagar, Bayfront, most NEL/CCL/DTL/TEL stations) — use the CONTRACT default (−20 m) or the line default in `rail_tunnel.depth_m`.
- Shaft/substation sites of the SP cable tunnels (Gambas, May Road, Jurong Pier) are located by road name only; the real E–W alignment is unpublished.
- DTSS link sewers (~60 km each phase) are not drawn — no public alignment.
- The official `data/geo/roads.geojson` is a sparse km-marker reconstruction (CTE has no points in either tunnel; MCE 3 points) — do not clip it for tunnel geometry; use E1's OSM file.
- CRL under-CCNR waypoints, Johor pipeline onshore route, gas corridors, Indonesia cable landing are schematic placeholders (`approx:true`, confidence low); render them with the APPROX badge.
- Circle Line 6 / TEL5 / DTL3e statuses say "2026" — confirm opening dates before labelling as open.

## R2b depth research (2026-12-24) — source + terms register for `depths_research.json`

Lane R2b added `data/twin/underground/depths_research.json` (41 per-line station depths with a `measure`, 19 structure depth facts, 39 published
vertical orderings) without extending this register (critic finding F5). Everything below was taken as **numbers and orderings only** — no text,
drawing or photo was copied — and `pipeline/twin/underground_compile.py` carries each row's `source` URL into `structures.json` `sources[]`
and `crossings.json` `relations[]`, so the cards' "Notes & sources" section shows the URL as a hostname link (underground.js `sourcesHtml`,
underground_tools.js `sourceItems`); Wikipedia rows keep the CC BY-SA 4.0 line and the attribution strip is unchanged. Terms were read on
2026-12-24 with plain fetches (no browser); quotes are one clause each. Hosts already in the register above (Wikipedia, LTA, MOT, SP Group, SGTrains,
BiblioAsia, NAS, Herrenknecht, Arup) keep their earlier verdicts. `source_terms` in the JSON mirrors this table for machine readers.

| Host | Taken (figures only) | Terms / licence · status | Verdict · attribution on the cards | `depths_research.json` rows |
|---|---|---|---|---|
| landtransportguru.net (fan site) | basement-level order of platforms at 13 interchanges (B-numbers = order, never metres) | **read** — https://landtransportguru.net/terms/ : service "provided on an AS IS and AS AVAILABLE basis"; footer "Copyright © 2026 Land Transport Guru. All rights reserved."; About page: photos reproducible with credit, non-commercial | facts only (orderings), confidence capped medium as set; hostname link. Compiler: orderings only ever yield **derived** levels (`depth_source default`, `level_basis derived`), never `published` | relations rel18–rel30 (Promenade, Dhoby Ghaut ×2, Outram Park, Chinatown, Little India, Newton, Botanic Gardens, Serangoon, MacPherson, Caldecott, Bugis, Marina Bay) → 9 station boxes (default) + 36 tunnel segments cite it |
| tucss.org.sg (Tunnelling and Underground Construction Society, Singapore; two engineer papers `hulme19_1.pdf`, `hulme19_2.pdf`) | Marina Bay TEL lower tunnel 40 m, upper 20 m; two readings off a cross-section (CCL box ≈ 2–9.6 m, NSL box ≈ 9.3–14.7 m, both **low**); six orderings (Outram Park TEL/EWL parallel 365 m, TEL/NEL; Marina Bay CCL-on-NSL, TEL under both, TEL stacked) | **read** — https://www.tucss.org.sg/terms-conditions : users may not "reproduce, duplicate, copy, sell, resell, or otherwise exploit for any commercial purposes, any portion of … the Site"; "Graphics and images on this Website are protected by copyright and may not be reproduced … without the written permission of TUCSS" | facts only; the cross-section is not copied and the two readings are badged low; hostname link. The two text figures are `depth_source published` (TEL high / medium) | stations: Marina Bay TEL −40, TEL −20, CCL −6, NSL −12; relations rel05, rel06, rel14–rel17 → 5 station boxes + 18 TEL tunnel segments cite it |
| taylorfrancis.com (two open-access chapters, CRC Press, *Connecting Communities Through Underground Infrastructure*, 2026) | West Jurong Channel subsea tunnel reached 56 m (low; identity with the Jacobs tunnel assumed); TEL stacked bored tunnels along Tanjong Rhu Road (low) | **read** — Crossref licence records https://api.crossref.org/works/10.1201/9781042001064-17 and …-615: `http://creativecommons.org/licenses/by-nc-nd/4.0` (version of record); the site's own /terms-and-conditions is the institutional e-book licence, not relevant | OK — CC BY-NC-ND 4.0: attribution by chapter URL (shown), no derivative of the text (none made), non-commercial | structures: West Jurong Channel subsea water tunnel; relation rel39 |
| mottmac.com (Mott MacDonald project page) | NSC 12.5 km two-level stacked tunnel; passes over the CCL at the south end of contract N101 | **read** — https://www.mottmac.com/en/about-us/governance-and-policies/legal-notices/website-terms/ : "You may view, download and print pages of the Site for your own personal, non-commercial use"; "Any other use of the Content without our prior written permission is strictly prohibited" | facts only; hostname link (the project URL answers 405 to HEAD, 200 in a browser) | structures: North-South Corridor; relation rel11 |
| mothership.sg (news report) | TEL cut-and-cover box 3 m below ground over the KPE; 0.37–2.6 m clearance | **not read** — /terms-of-use/, /terms-and-conditions/, /about/ answer 404; the homepage is script-rendered, no terms link in its HTML (2026-12-24) | two numeric facts, attributed by article URL (same rule as the Torque/tunnelbuilder row above); re-check before any quotation | structures: TEL Tanjong Rhu to Katong Park cut-and-cover (→ 2 tunnel segments `published`, medium); relation rel08 |
| researchgate.net (publication listing) | TEL passes 10.2 m under the live CCL, Upper Thomson → Caldecott (low) | **not read** — https://www.researchgate.net/terms-of-service answers 403 to non-browser clients (2026-12-24) | one numeric fact, attributed by listing URL (opens in a browser only); re-check before any quotation | relation rel07 (a `crossings.json` statement; sets no depth) |
| irbnet.de (Fraunhofer IRB ICONDA database; the PDF is a CIB conference paper) | Marina Bay CST: main box 13.7 m wide, branches 8.7 × 4.8 m, minor 4 × 4 m, 3–20 m deep (low) | **read** — https://irb.fraunhofer.de/de/impressum.html (irbnet.de redirects there): "Ein Download oder Ausdruck dieser Veröffentlichungen ist ausschließlich für den persönlichen Gebrauch gestattet" (download/print for personal use only; commercial use and distribution need written permission) | facts only; PDF URL link; the low-confidence range leaves R2's depth as set (`default`) | structures: Marina Bay Common Services Tunnel |

**Status 2026-12-24:** no host is pending. The finding proposed parking landtransportguru.net and tucss.org.sg as "pending" until the owner
clears them; their terms were read instead (rows above) and judged under the same facts-only rule as the LTA, SP Group and JTC rows, so their
figures stay live — a dry run of the recipe below (tucss parked, compiled to a scratch folder) puts Marina Bay's NSL box at −29.5 m (derived: one
assumed 6 m level under the CCL) and the CCL box at −23.5 m (line default) against the ≈ −12 / −6 m the papers show, and the TEL box falls back
to Wikipedia's −40 m, losing its 20 m upper level. The owner may still veto either host (one line to R2b or the main session).

**Parking recipe (owner veto, no compiler change):** add the host to `source_terms.pending_hosts`; for each of its station/structure rows move
`depth_m` → `depth_m_pending` (set `depth_m: null`); move its relation rows from `relations` to `relations_pending`; re-run
`python3 -I pipeline/twin/underground_compile.py`. The compiler ignores rows without a numeric `depth_m` and never reads `relations_pending`, so the
station falls back to `stations_depth.json` or the line default (`depth_source default`), and relation ids (`relNN`) renumber. A compiler-side gate
that reads `source_terms.hosts[host].status == "pending"` directly would belong to the data lane (`underground_compile.py`, not R2's file).

Still unverified from this lane: mothership.sg and researchgate.net terms (above); whether TUCSS treats numbers quoted from its hosted papers as
"use of the Contents for any other purpose" — if the owner reads it that way, park tucss.org.sg with the recipe.
