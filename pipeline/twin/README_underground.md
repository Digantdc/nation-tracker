# Underground compile — unified data contract for the twin's underground view (v1 + v2 research merge + v3 clearance)

`python3 -I pipeline/twin/underground_compile.py [--out DIR] [--quiet]` (stdlib only, ~3 s, idempotent, atomic writes).
Default output folder: `data/twin/underground/` (gitignored). Prints a one-line JSON summary; `structures_manifest.json`
holds the full counts, per-kind depth-source tallies, defaults, merged items, notes, the research merge log
(`research`), every relation check (`relation_checks`), the disagreements (`relation_conflicts`), the clearance pass
(`clearance`: every move and everything left as drawn, with the reason) and the station-box-meets-tunnel check
(`station_tunnel_check`). When the output folder is the default one, the run also rewrites the three generated blocks of
this README (relation state, clearance state, counts) from the manifest, so the two never drift.

## Inputs (read only)
- `data/twin/rail/lines.json` (MP2025 rail-line layer: alignment truth, per-segment UNDERGROUND flag) · `rail/stations.json` ·
  `rail/future.json` (reserved sites: alignments AND station footprints) · `bld/names.json` + tiles (depot footprints).
- `data/twin/underground/known.json` (R2 research items) · `stations_depth.json` · `depths_research.json` (R2b: per-line
  station depths with `measure`, structure facts, published vertical relations) · `road_tunnels.json` · `pedestrian.json`.
- `data/twin/utilities/pipelines.json` · `water.json` (culverts) · `power.json` (cables).

## Outputs (contract v1)
- `structures.json` — `{v, built, sources, defaults, notes, structures[]}`; every structure carries the contract fields (id, kind,
  name, operator, line, bore, status, opened, geometry, coords `[lon, lat, depth_m]`, diameter/width/height, depth_source,
  confidence, approx, sources, notes) plus additive hints: `klass` major|minor (LOD), `sub`, `surface`, `status_detail`,
  `depth_range_m`, `diameter_range_m`, `length_m`, `levels`, `cavern_length_m`, `cavern_count`, `whole_length_m` (OSM part of a
  longer tunnel), `route`, `chainage_m`, `stations`, `interchange`, `stacked`, `ref`, `osm_ways`, `official_layer`,
  `inherited_from`, and on station boxes `future: true` (not yet open), `level_basis: "derived"` + `derived_from` (`relNN`, or
  `route <key> at <chainage> m` for a box read off the passing tunnel). v3 adds: `nominal: true` (a default figure no source
  states), `research_depth: true` (the depth is a research point figure), `anchors[]` (station levels a future tunnel's profile was
  threaded through) and `depth_adjustments[]` (local clearance dips / humps: where, against which structure, offset, direction,
  reason `clearance` | `relNN: …`; a `continues` entry is the fade carried into the neighbouring piece of a cut-up alignment).
  `depth_source` keeps the four contract values: published | interpolated | default | osm_layer.
- `crossings.json` — `{v, crossings[], relations[], published_relations[]}`; `type` crossing|parallel (< 15 m apart for ≥ 200 m),
  `above`, `separation_m`, `lines`, `published` (nearest research relation: id + `agrees_with_model` + `above` = the side the
  relation puts on top), `adjusted: true` where a structure of the pair carries a clearance adjustment within 150 m.
  `known_order` true|false + `order_basis` on every row (2026-12-25): false when both depths are defaults (line/kind default or
  OSM layer) and no published relation orders the pair, when the two sit within 0.3 m, or when a clearance conflict stayed
  unresolved — 418 of 991 rows in the 2026-12-25 build; consumers show these as an unknown order, never as a 0 m gap.
  `clearance_unresolved: true` + `clearance_note` mark the pairs the clearance pass left as drawn (10; the same list as
  structures_manifest `clearance.unresolved`). One record per pair per 150 m: the closest-in-depth point
  (its position and depths together). `relations[]` = every depths_research relation as `{id, a, b, relation, kind,
  separation_m, a_level, b_level, where, places, lon, lat, source, confidence, statement, matched_structures,
  matched_crossings, computed, agrees, independent, check}` (see "Relation cross-check"). `published_relations[]` = the raw rows,
  kept for v1 readers.
- `profiles.json` — one entry per service (NSL, EWL, EWL-CG, NEL, CCL, DTL, TEL, BPLRT, SKLRT-E/W, PGLRT-E/W): stations with
  chainage/depth/depth_source and samples every 50 m `[chainage, depth, lon, lat, ground_level]` over the full alignment.
  Underground samples read the drawn upper bore (so clearance adjustments show in the profile); others the plan alignment.
- `index.json` — 0.005° grid of structure ids from origin `[103.55, 1.10]`.

## How depths are set (honesty rules)
- Depth ≤ 0 = metres below LOCAL ground; positive values appear only on viaduct samples in profiles. Nothing is a survey.
- Station figures (depths_research rows first, then stations_depth): a `track` figure is the track level as is; `platform`,
  unspecified and excavation figures sit 1.5 m above the track; `concourse` figures are skipped (they say nothing about the
  track); two figures for one (station, line) closer than 3 m are one level (better confidence wins, sources pooled), further
  apart they are stacked levels. Published beats default; source + confidence travel with the box. A figure given for
  "TEL/DTL" is the lower platform; a published ordering puts the other line one level up (`multi_line_upper`).
- Station-wide figures (a row or stations_depth entry with no line, at an interchange: Stevens −34.2, HarbourFront −18.5, City
  Hall −22 …) belong to ONE line — the NSL/EWL cross-platform pair shares it; else the line a `stacked` relation names; else
  the line that opened first (tie: the deeper default). The other lines get a derived level one tube + clearance away
  (`LEVEL_M` = 6.5 m, below unless the owner is the stacked / lower line), never the same figure — so two lines' tubes no
  longer sit inside each other at Stevens or HarbourFront.
- Levels without a figure: a published ordering at the interchange (relations of kind `station_levels`) sets the unknown line
  from the known one — that station's own metres per basement level when both basement numbers are published (clamped
  4.5–8 m/level: Bugis DTL B5 at 26 m → 5.2 m/level → EWL B2 ≈ −10.4 m), else the published separation, else basement-level
  count × `LEVEL_M`, else one level (`LEVEL_M` = 6.5 m = one 5.8 m tube + clearance; v2 used 5 m, which put CCL/DTL tubes
  0.8 m into each other at every default interchange). When both lines are at defaults that break a published ordering, or sit
  closer than the published separation, the lower line is pushed down. A station of one line sitting over/under the other
  line's running tunnel (pass 2) follows that tunnel's depth; a station with no figure at all whose footprint another line's
  tunnel runs through at the same level (pass 3, e.g. CCL6 Keppel beside the NEL tunnels) takes one tube + 1 m below it.
  All of these are `depth_source: default`, confidence low, `level_basis: derived`, `derived_from: relNN | geometry`, with
  the rule spelled out in the notes. Tunnel-clearance relations never set a station level.
- Else `default` = nearest R2 tunnel depth of that line within 600 m, else the table (actual values printed in
  `defaults.rail_line_depth_m`: NSL −15, EWL −18, NEL −25, CCL −25, DTL −30, TEL −30, CRL −30, RTS −28).
- Tunnels: linear interpolation between stations with a figure (`interpolated`), inside one underground run only; section
  facts naming two stations (TEL Tanjong Rhu–Katong Park −3 m, DTL Fort Canning–Bencoolen −43 m) add a control vertex;
  150 m ramps at portals. Two bores ±5.5 m, 5.8 m diameter; stacked where the research says so (TEL Marina Bay / Napier /
  Katong Park / Tanjong Rhu, DTL Stevens, NSL/EWL City Hall–Raffles Place; a relation naming "Woodlands-bound" trains no
  longer stacks Woodlands); other shared alignments drawn 18 m apart (`SHARED_SHIFT_M` ≥ 2 × 5.5 + 5.8 + 1, so twin bores clear).
- Stations in the official layer but not in a service list (not yet open on an open line: Bukit Brown, Mount Pleasant,
  Marina South, Founders' Memorial …) read their level off the tunnel passing them (track + 1.5 m): `depth_source`
  interpolated or default as the tunnel there, `level_basis: derived`, `derived_from: route …` — so box and tube agree.
- Stations not yet open (v2): underground MP2025 reserved-site footprints (Sungei Bedok, Xilin, Bedok South, 14 CRL stations)
  and CRL platforms under existing stations (CR/CP codes or a research CRL depth: Bright Hill, Clementi, Hougang, King Albert
  Park, Pasir Ris, Punggol) are `rail_station` boxes with `status: construction`, `future: true`; level = a figure published for
  THAT line (Sungei Bedok DTL −27, Elias −40, Hougang −45, King Albert Park −50; a station-wide figure such as Bright Hill −20
  belongs to the open TEL platforms and is not inherited), else derived, else the line default there. These levels are
  decided once (`compute_future_levels`) and shared by the boxes and the tunnels.
- Future tunnels (v3): every structure inheriting a known rail item (reserved-site parts, off-route official segments, the
  schematic polyline itself) is threaded through the station levels of its line — track = platform − 1.5 m at each anchor
  within 300 m of the alignment (or within 1 km of a schematic polyline's end), linear between anchors, easing into the
  item's own profile / figure over 1 km beyond the last one. A published deepest point in the item notes ("as deep as 70 m",
  CRL Bright Hill–Turf City) is honoured midway between the outer anchors; the Turf City and Bright Hill CRL boxes stay at the
  CRL default (−28.5) because 70 m is the published maximum under the nature reserve, not a station depth. `anchors[]` names
  the levels used; `depth_source` becomes interpolated when a published level or deepest point is among them, else stays
  default. Validation: every rail_station box must meet its own line's tunnel (platform − 1.5 m within 2 m of the track depth
  there, + 3 % of the plan offset); boxes with no same-line tunnel within 300 m are listed, not failed.
- Nominal figures (v3): a depth carried as `published` must be stated by a source. `is_nominal` demotes to `default` (with
  `nominal: true` and a "nominal figure" note) any known / inherited / road / depot figure whose notes or research note say
  schematic, assumed, placeholder, nominal, typical, approximate or "not disclosed", whose research row gives only a range, or
  whose notes do not state the figure at all; a depot range midpoint is `default` and keeps `depth_range_m`. Validation fails
  the build if a structure with such wording still carries `published` without a research point figure.
- Clearance pass (v3, F1/F4): after the structures are drawn, every computed crossing or parallel run between major structures
  whose envelopes overlap (axis gap < rA + rB + 0.5 m; parallels also closer in plan than rA + rB; a station box occupies
  platform − 1.5 m to + 7.5 m), or whose drawn order contradicts the matched published relation, is resolved locally. A
  published figure or a station box never moves; the lower rank moves (default < osm_layer < derived < interpolated <
  published; route tunnels + 5), ties go to the younger structure (built around the older one), then to the deeper one; when
  the preferred member is pinned the other is tried. Direction: a matched relation decides (DTL 1 m over NEL → 6.8 m axis
  gap, TEL 0.37 m over KPE → KPE lowered to about −24, NSC over CCL per rel11), its `separation_m` is the clearance, else 1 m;
  otherwise the smaller move wins (the drawn order is kept), a neighbouring adjustment of the same structure within 250 m is
  followed unless that costs > 3 m more (no zig-zags), and a roof is never lifted within 2 m of the ground. The move is a dip /
  hump easing back over at least 100 m either side and never steeper than 3.5 % (rail), 6 % (road), 20 % (utilities); within
  120 m of a station of the same line only moves ≤ 2 m are allowed and the last 15 m before the station never move, so boxes
  keep meeting their tunnels; a rail tunnel ending within 200 m of a station box is that station's own (terminus, lead) and
  is not a conflict; twin bores move together; cut-up alignments carry the fade into the neighbouring piece. Up to six rounds,
  crossings recomputed after each; the station-box check runs again afterwards. Everything is recorded in
  `depth_adjustments` and in the manifest (`clearance.moves`, `clearance.unresolved` with the reason).
- Road tunnels: OSM geometry, 12 × 6 m, `osm_layer` or default −12 m; known road items still under construction (North-South
  Corridor) are never merged into OSM parts and stay their own structure; pedestrian links −8 m default; culverts/pipes −3 m,
  cables −2 m (all `approx`, confidence low).

## Research structure facts → structures (v2)
- Each `depths_research.structures` row reaches known.json items through the alias table `RESEARCH_TO_KNOWN`, else by
  normalised-name token match (kind-compatible item sharing ≥ 2 tokens, best score ≥ 0.5). Depot facts are consumed by the
  depot footprints (by name), section facts (line code + two stations) by the section control; anything else is logged in
  `manifest.research.structures.unmatched` (currently none: 15 matched, 4 consumed).
- Override policy (logged in `manifest.research.structures.overrides`): a published RANGE that brackets R2's figure corroborates
  it (`published` + `research_depth` only when R2's figure is itself stated, else `default` with the range on the card;
  confidence at most medium — a range brackets, it does not state; a low-confidence range changes nothing); a single
  published depth replaces R2's when its confidence is not lower or R2's figure was a placeholder (a research note that
  itself says "assumed" keeps the result `default`, e.g. the Johor–Jurong water tunnel); a weaker figure is noted only
  ("drawn at R2's …"); "not disclosed" demotes the depth to `default` (Mandai UAF). Diameter is filled when R2 has none (max
  of a range, range kept); `length_km`/`length_m` → `length_m` on whole items; `levels`, width, height and cavern facts pass
  through. Merged OSM road parts get `levels` and `whole_length_m` from the matching fact.

## Relation cross-check (v2)
- Every relation gets a statement and a check, in this order: (1) computed crossings / parallel runs between the two sides
  within 450 m of the station(s) named in the text (corridor between two names; anywhere when none — rel11 names no station,
  so it is tested at every NSC × CCL crossing), orientation decided by majority vote, `independent: true`; (2) the two station
  boxes at a single named interchange — `independent: false` when one box level was derived from this very relation
  (consistency, not a check); (3) for `stacked`, the drawn bore gap at the named station (≥ 2 m). `beside` relations list
  their matches but carry no verdict. Station names are matched as whole words: "Fort Canning-Bencoolen" names both stations,
  "Woodlands-bound" names none.
- Separation: compared only when neither depth is a default. A tunnel clearance is turned into an axis distance by adding the
  5.8 m bore and compared with the closest crossing of the pair (stacked bores: the lower one is the one the figure is about);
  a mismatch > max(5 m, 50 %) is listed as `issue: separation`. An order disagreement is `issue: order`;
  `default_depth_involved` says whether a placeholder depth is on one side.
- Current state — generated by the compiler from `structures_manifest.json` on every default-folder run:

<!-- generated:relations -->
Current state (39 relations, generated by the compiler from structures_manifest.json): 37 checked, 37 agree, 0 disagree, 2 unchecked (no crossing, box pair or bore gap to test them against).

Open conflicts: none.

Computed crossings carrying a published relation: 175; crossings whose drawn order still contradicts their relation: 1 (these are listed under clearance.unresolved with the reason).

Checks by basis: crossings 13, station boxes 19, bore gap at the named station 7; independent checks 16, consistency-only 21.
<!-- /generated:relations -->

## Clearance pass state (v3)
Generated by the compiler from `structures_manifest.json` (`clearance`) on every default-folder run:

<!-- generated:clearance -->
Last run: 466 crossing / parallel pairs of major structures checked per round, 6 round(s); 122 conflicts at the start (envelopes through each other, or order against a published relation), 15 in the last round; 100 local adjustments on 62 structures (known 39, rail 37, road 22, future 2); by reason: clearance 32, rel11 8, rel02 1, clearance (small move inside the station zone) 9, clearance (same way as the neighbouring adjustment) 20, rel05 3, rel07 2, rel06 4, rel01 3, rel23 1, rel31 1, rel14 3, rel08 8, rel09 4, rel12 1; 45 cleared by an earlier move; 10 left as drawn; crossings marked adjusted: 193.

Left as drawn, by reason: within 120 m of Dhoby Ghaut station · North East Line (4); rel11 (3); within 120 m of City Hall station · North South Line (2); within 120 m of Bayfront station · Circle Line (1).
<!-- /generated:clearance -->

What is still left as drawn, and why (see `clearance.unresolved` for the exact pairs):
- NSL × NEL on the Dhoby Ghaut approach: the NSL level there is derived from a published 5 m floor-to-floor over the NEL
  (rel: NEL under NSL at Dhoby Ghaut), which is less than a 5.8 m tube, and both tunnels end at the station within the 120 m
  no-move zone — the published figure stands, the tubes overlap by up to 0.8 m for ~100 m.
- NSL × EWL on the City Hall approach: the two lines swap levels between City Hall and Raffles Place (published: two stacked
  double-track tunnels, each level carrying one NSL and one EWL track); drawn per line, the swap appears as a 0.3 m crossing
  inside the station zone where levels are published and pinned.
- CCL × DTL bore b at Bayfront: both levels published, 5.1 m apart on the approach — a 1.8 m move would need > 3.5 % inside
  the station zone.
- NSC × CCL at Caldecott and Promenade station boxes (rel11 "NSC over CCL"): putting the −20 m placeholder road box over a
  station whose platform is −16 m / −14 m would bring its roof within 2 m of the ground; the running-tunnel crossings of the
  same relation are honoured (NSC raised over the CCL tunnels at Marymount–Caldecott and Promenade–Nicoll Highway). A
  published NSC depth would settle it.
- Two relations on one tunnel are honoured in order: DTL 1 m over NEL (rel01, high confidence, the DTL humps 6.7 m over the
  NEL between Fort Canning and Bencoolen) first, then DTL 8 m under NSL (rel03) as far as the NSL level there (derived from
  Dhoby Ghaut) allows; the separation check in the generated block above reports a mismatch whenever the closest NSL/DTL pair
  ends up outside max(5 m, 50 %) of the published figure.

## Route building (why it is not a straight read of lines.json)
The rail-line layer is unchained and labels many tunnels with a neighbouring line's code (NEL tunnels as PGLRT/SKLRT, DTL as
BPLRT, CRL/TEL5 as EWL/NSL). Routes are therefore walked per service on a label-aware graph: own-label edges preferred, loose
ends bridged (Kruskal + 300 m shortcuts + 500 m station anchors + 250 m hole closing), corridor-restricted shortest paths,
alternative station snaps, and a straight bridge when no geometry exists (`gaps_bridged` in the manifest). NEL/CCL/DTL/TEL are
treated as fully underground; LRT never. Official segments no route used become depot leads, R2-matched items or
"Unidentified" single bores (listed in manifest notes).

## Counts
Generated by the compiler from `structures_manifest.json` on every default-folder run:

<!-- generated:counts -->
Last run (2026-12-25, 3.8 s): 3,762 structures — water_tunnel 1,512, pedestrian_link 1,238, road_tunnel 308, rail_tunnel 276, rail_station 159, future_rail 113, other 78, cable_tunnel 43, cavern 14, utility_tunnel 7, sewer_tunnel 5, gas 4, rail_depot 3, shaft 2; 965 crossings + 26 parallel runs; 12 profiles; station boxes {'default': 76, 'published': 37, 'derived': 22} + not-yet-open {'published': 4, 'derived': 1, 'default': 19}; depth_source over all structures: osm_layer 2,597, default 907, interpolated 207, published 51.
<!-- /generated:counts -->

## Known gaps
- No official DTL geometry Fort Canning–Bencoolen (straight bridge, −43 m control) and no NSL geometry Yew Tee–Kranji.
- Most NEL/CCL/DTL/TEL open station boxes are still at line defaults; Bayfront CCL/DTL order unpublished (drawn side by side);
  derived interchange levels are orderings with assumed metres, never measurements; the Dhoby Ghaut NSL level (−23, from a
  published 5 m gap over the NEL at −28) is probably too deep for a B2 platform — a published NSL figure there would also fix
  the NSL × NEL overlap above.
- Where official reserved-site pieces replaced a schematic known item, the official layer has holes: the TEL5 segments stop
  about 1 km short of Sungei Bedok (its TEL box is the one entry in `station_tunnel_check.no_tunnel`: no TEL tunnel within
  300 m), and eight CRL station boxes (Serangoon North, Maju, Turf City, Changi Terminal 5, Bright Hill, Clementi, Pasir Ris,
  Punggol) have their nearest CRL piece 150–300 m away (checked against it, levels agree). Reserved-site alignment pieces
  without a matching known item stay
  "line not identified" at the −30 m nominal default (Changi Terminal 5 / Aviation Park area) and are excluded from the
  clearance check as the CRL's own tunnels entering those boxes.
- Clearance adjustments are schematic (the weaker-founded member moved by the smallest plausible amount); they say "these two
  cannot occupy the same soil", not where the real tunnel is. Every one is listed in `depth_adjustments` / `clearance.moves`.
- NEL Buangkok–Punggol follows LRT-viaduct geometry (its tunnels are mislabelled in the layer) — alignment ±150 m.
- Sources: MP2025/OneMap (SLA Open Data), OSM (ODbL), Wikipedia (CC BY-SA 4.0), Wikidata (CC0), LTA/PUB/SP/MOT published facts,
  landtransportguru.net and tucss.org.sg engineer papers (facts only; terms pages not yet checked — see depths_research.json
  `source_notes`).
