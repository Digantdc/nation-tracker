# Lane B (politics_*) — source register

All fetchers: `pipeline/sources/politics_elections.py`, `politics_constituencies.py`,
`politics_mps.py`, `politics_cabinet.py`, `politics_towncouncils.py`,
`politics_statboards.py`, `politics_crime.py`, `politics_parliament.py`. Each was run and
confirmed to land real rows in `data/raw/`; none returned 0 rows.

| slug | publisher | endpoint URL | cadence | coverage | rows |
|---|---|---|---|---|---|
| politics_elections | Elections Department (ELD) via data.gov.sg | https://data.gov.sg/datasets/d_581a30bee57fa7d8383d6bc94739ad00/view | ad-hoc (per GE) | 1955-2025 | 1609 |
| politics_elections_turnout | ELD via data.gov.sg | https://data.gov.sg/datasets/d_fdfb854fcb7428b29734d2e0c0674220/view | ad-hoc (per GE) | 1955-2025 | 753 |
| politics_elections_dates | ELD via data.gov.sg | https://data.gov.sg/datasets/d_00d89e5d100a612e36432d91493785bd/view | ad-hoc (per GE) | 1955-2025 | 17 |
| politics_parties | ELD via data.gov.sg | https://data.gov.sg/datasets/d_ef163fd9ebc3c2f21032c29da3bd3f77/view | ad-hoc | registered as of retrieval | 41 |
| politics_elections_presidential | ELD via data.gov.sg | https://data.gov.sg/datasets/d_c7f1fb58083c1c44bb8418eb4d909fd5/view | ad-hoc (per PE) | 1993-2023 | 11 |
| politics_elections_presidential_turnout | ELD via data.gov.sg | https://data.gov.sg/datasets/d_f6ac3c09e5eaf6a1d33fda03f397e619/view | ad-hoc (per PE) | 1993-2023 | 5 |
| politics_elections_presidential_dates | ELD via data.gov.sg | https://data.gov.sg/datasets/d_417c05185b5b72b82f69373a088da1ce/view | ad-hoc (per PE) | 1993-2023 | 6 |
| politics_elections_byelections | ELD via data.gov.sg | https://data.gov.sg/datasets/d_ba8da764a37ca36b34e4e5ad866294f8/view | ad-hoc | 1957-2016 | 70 |
| politics_elections_byelections_turnout | ELD via data.gov.sg | https://data.gov.sg/datasets/d_f237c2349833df4247d2f93102e714d5/view | ad-hoc | 1957-2016 | 36 |
| politics_elections_byelections_dates | ELD via data.gov.sg | https://data.gov.sg/datasets/d_3ae9116b99b4bc1e64883f0d75aee967/view | ad-hoc | 1957-2016 | 36 |
| politics_constituencies_current | Parliament of Singapore | https://www.parliament.gov.sg/mps/list-of-current-mps | continuous, snapshot as-fetched | current (15th Parliament) | 33 |
| politics_constituencies_historical | ELD via data.gov.sg (derived, see notes) | https://data.gov.sg/datasets/d_581a30bee57fa7d8383d6bc94739ad00/view | ad-hoc (per GE) | 1955-2025 (17 GEs) | 753 |
| politics_mps | Parliament of Singapore | https://www.parliament.gov.sg/mps/list-of-current-mps | continuous, snapshot as-fetched | current (15th Parliament) | 107 |
| politics_mps_annual | Parliament of Singapore, via SingStat Table Builder (M891031) | https://tablebuilder.singstat.gov.sg/table/TS/M891031 | annual | 2012-2025 | 18 series |
| politics_cabinet | Prime Minister's Office | https://www.pmo.gov.sg/about-us/the-cabinet/ | continuous, snapshot as-fetched ("as of 27 July 2026" per the live page) | current | 21 |
| politics_cabinet_officeholders | Parliament of Singapore (derived, see notes) | https://www.parliament.gov.sg/mps/list-of-current-mps | continuous, snapshot as-fetched | current | 43 |
| politics_cabinet_annual | Parliament of Singapore, via SingStat Table Builder (M920261) | https://tablebuilder.singstat.gov.sg/table/TS/M920261 | annual | 1999-2025 | 3 series |
| politics_towncouncils | Ministry of National Development | https://www.mnd.gov.sg/our-work/regulating-town-councils/about-town-councils | continuous, snapshot as-fetched (current 2025 boundary review) | current (19 Town Councils) | 19 |
| politics_statboards | Attorney-General's Chambers (Singapore Statutes Online), Public Sector (Governance) Act 2018 First/Second/Third Schedules | https://sso.agc.gov.sg/Act/PSGA2018 | as amended (this copy: in force from 1/8/2026) | current | 64 (61 active, 3 deleted/repealed kept for the record) |
| politics_ministries | Prime Minister's Office (derived from politics_cabinet) | https://www.pmo.gov.sg/about-us/the-cabinet/ | continuous, snapshot as-fetched | current | 15 |
| politics_crime | Singapore Police Force, via SingStat Table Builder (M891481) | https://tablebuilder.singstat.gov.sg/table/TS/M891481 | annual | 2020-2025 | 18 series |
| politics_crime_major_offences | Singapore Police Force, via SingStat Table Builder (M890891) | https://tablebuilder.singstat.gov.sg/table/TS/M890891 | annual | 2011-2025 | 11 series |
| politics_crime_rate_per_100k | Singapore Police Force, via SingStat Table Builder (M891771) | https://tablebuilder.singstat.gov.sg/table/TS/M891771 | annual | 2005-2023 | 10 series |
| politics_crime_by_npc | Singapore Police Force, via SingStat Table Builder (M890931) | https://tablebuilder.singstat.gov.sg/table/TS/M890931 | annual | 2011-2025 | 342 series |
| politics_crime_arrests | Singapore Police Force, via SingStat Table Builder (M890901) | https://tablebuilder.singstat.gov.sg/table/TS/M890901 | annual | 2011-2025 | 131 series |
| politics_crime_arrests_all | Singapore Police Force, via SingStat Table Builder (M890881) | https://tablebuilder.singstat.gov.sg/table/TS/M890881 | annual | 2011-2025 | 26 series |
| politics_crime_victims | Singapore Police Force, via SingStat Table Builder (M890911) | https://tablebuilder.singstat.gov.sg/table/TS/M890911 | annual | 2011-2025 | 135 series |
| politics_crime_moneylending | Singapore Police Force, via SingStat Table Builder (M890921) | https://tablebuilder.singstat.gov.sg/table/TS/M890921 | annual | 2011-2025 | 4 series |
| politics_crime_penal_population_age | Singapore Prison Service, via SingStat Table Builder (M891091) | https://tablebuilder.singstat.gov.sg/table/TS/M891091 | annual | 2012-2025 | 100 series |
| politics_crime_penal_population_education | Singapore Prison Service, via SingStat Table Builder (M891101) | https://tablebuilder.singstat.gov.sg/table/TS/M891101 | annual | 2012-2025 | 70 series |
| politics_crime_penal_population_gender | Singapore Prison Service, via SingStat Table Builder (M891081) | https://tablebuilder.singstat.gov.sg/table/TS/M891081 | annual | 2012-2025 | 30 series |
| politics_crime_remandees | Singapore Prison Service, via SingStat Table Builder (M891761) | https://tablebuilder.singstat.gov.sg/table/TS/M891761 | annual | 2016-2023 | 1 series |
| politics_parliament | ELD + Parliament of Singapore (derived, see notes) | https://data.gov.sg/datasets/d_581a30bee57fa7d8383d6bc94739ad00/view | ad-hoc (per GE) | 2006-2025 (11th-15th Parliaments) | 5 |

"Series" = a SingStat row (one indicator across all its years), not a single-year
observation; each row's own `columns` array carries the actual year-by-year values.

## What's derived, and from what

Several slugs are not a straight republish of one endpoint; each says so in its own
`_meta.sources[].notes` and in the fetcher script's docstring, summarised here:

- **politics_constituencies_historical / politics_parliament**: a constituency's seat
  count isn't a published column in ELD's by-candidate results (Singapore is
  plurality/GRC-block voting with no separate "seats" field) -- it's read off the
  winning team's candidate count per constituency-year. The winner is the lone team on a
  walkover (single row, `vote_percentage` published as "na") or the highest
  `vote_percentage` otherwise.
- **politics_constituencies_current**: grouped from politics_mps's already-resolved
  `constituency` field (parliament.gov.sg republishes each MP's constituency as a joined
  object, not a bare ID).
- **politics_towncouncils.managing_party_derived**: the 2025 GE winning party for the
  constituencies MND's table says that Town Council covers -- a Town Council is formed
  by the elected MP(s) for those constituencies, so this is a direct join of two
  official sources, not a poll or inference.
- **politics_cabinet / politics_cabinet_officeholders `portfolios_parsed`**: ministry
  names extracted from free-text titles ("Minister for X", "Ministry of X & Ministry of
  Y") against a whitelist of the 16 real current ministries (itself read off the
  Cabinet's own titles) -- see `parse_portfolios()` in `politics_cabinet.py`. A "Coordinating
  Minister for `<policy area>`" (e.g. National Security, Social Policies, Public
  Services) is a cross-ministry oversight role, not a ministry, and is deliberately left
  unparsed rather than turned into a fake ministry name.
- **politics_mps.mp_status**: "Elected" / "NCMP" / "NMP", read off each MP's
  `designation` field (parliament.gov.sg gives NCMPs/NMPs a placeholder, non-geographic
  "constituency" record instead of a real seat, which is excluded here rather than
  counted as a 34th/35th constituency).
- **politics_parliament**'s Parliament-number <-> GE-year mapping (11th=2006 ...
  15th=2025) is anchored on live evidence, not assumed: every current MP's
  `parliamentary_questions_link` in `raw/politics_mps.json` points at
  sprs.parl.gov.sg with `parlno=15` for the Parliament elected 3 May 2025, regardless of
  when that MP was first elected (checked against MPs first elected in 2001, 2011, and
  those with no constituency at all) -- confirming the sitting Parliament today is the
  15th, so each prior one is one GE back.

## Data quality note: 2025 GE results gap (Marine Parade-Braddell Heights GRC)

ELD's own "Parliamentary General Election Results by Candidate" dataset
(`d_581a30bee57fa7d8383d6bc94739ad00`, politics_elections slug) has **no rows at all for
"Marine Parade-Braddell Heights GRC" in 2025**, even though a constituency of that name
(or its pre-2025 name "Marine Parade") appears in every General Election from 1976
through 2020, and it is listed as a current constituency on MND's Town Council page
(politics_towncouncils.json). Cross-checks:

- politics_elections has 32 distinct constituencies for 2025; MND's table
  (politics_towncouncils.json) lists 33.
- Summing derived seats for 2025 gives 92 (politics_parliament.json, 15th Parliament
  row); SingStat's M891031 independently reports 97 elected MPs for 2025 -- a 5-seat gap,
  consistent with one missing 5-member GRC.
- parliament.gov.sg's own current-MP roster shows the same GRC's constituency record
  declaring 5 seats but only 4 MPs currently resolving to it
  (politics_constituencies_current.json carries a `data_quality_note` on that row).

This looks like a gap in ELD's own published export (or the seat is administratively
unresolved as of retrieval), not a parsing issue on this end -- every affected output
(politics_elections, politics_constituencies_historical, politics_parliament,
politics_towncouncils) carries an explicit note rather than a silently-wrong total, and
no seat/candidate/party was invented to fill the gap.

## NOT AVAILABLE

- **How Singapore-born, Malaysia-born, China-born or India-born citizens vote** — not published, and
  not even approachable ecologically: place of birth is published only nationally (Census, residents),
  never by planning area or subzone, so it cannot be read against constituency results the way ethnic
  mix can. The Politics tab shows the national place-of-birth mix within each ethnic group and the
  citizenship grants that add to the register (society_origin, society_citizenship).

- **How any nationality, ethnic group, age group or sex voted** — not published by any
  official source. The ballot is secret; the Elections Department publishes only
  constituency-level totals (votes by candidate/party, registered electors, rejected and spoilt
  ballots), there is no official exit poll, and no register of electors by ethnicity is
  released. Only Singapore citizens aged 21+ may vote, so "voting by nationality" reduces to
  the franchise itself (citizens vote; Permanent Residents and non-residents do not) — shown on
  the Politics tab from SingStat's residency series. The same tab's "Who lives there vs how
  they voted" section is an *ecological* cross-tabulation (Census/GHS ethnic mix of residents in
  each electoral division, spatially joined, against the division's result); it describes
  places, not voters, and is labelled as derived.

- **Statutory board -> parent ministry mapping.** politics_statboards.json is the
  legally definitive statutory board register (Public Sector (Governance) Act 2018
  Schedules, AGC/Singapore Statutes Online) but it groups boards by governance tier
  (Group 1A/1B/1C/2A/2B/3A/3B) and constitutional Act, not by ministry. Checked for a
  ministry-tagged version: (1) data.gov.sg's full dataset catalogue, paged in full
  (~4,600 datasets, 463 pages) -- no statutory-board registry dataset, only unrelated
  workforce/headcount statistics ("Government Employees In The Statutory Boards By Sex");
  (2) sgdi.gov.sg/statutory-boards and /ministries (Singapore Government Directory) --
  these render via a client-side app with no bulk listing reachable by a plain HTTP
  fetch (the underlying data calls could not be reached without heavier browser
  automation than this session's shared browser tooling could reliably support -- see
  below); (3) AGC's Act text itself, confirmed not to carry ministry information. What
  *is* landed: politics_ministries.json, the 16 current ministries (the clean "ministry
  side" of the mapping, read off politics_cabinet's own portfolio titles).
- **Managing party for Marine Parade-Braddell Heights Town Council** could only be
  derived from its one intact constituency (Mountbatten SMC, PAP) -- see the data
  quality note above; its own GRC's result is the gap, so this is a partial rather than
  fully-verified derivation and is flagged as such in politics_towncouncils.json.
- A single blended **all-crime rate per 100,000 population** is not published by SPF/
  SingStat as one number (only per-offence-type rates, landed as
  politics_crime_rate_per_100k) -- no such figure was computed here from case counts and
  a population estimate, since that would not be an officially published number.
- Full historical NCMP/NMP counts for the **11th Parliament (2006-2011)**: SingStat's
  M891031 ("Members Of Parliament, Annual") only goes back to 2012, so
  politics_parliament.json's 2006 row has no `total_mps`/`ncmps`/`nmps` fields -- only
  the elected-seats breakdown, which is derived from ELD results independently of that
  table's coverage.

## Environment note

This session's data.gov.sg download flow (`initiate-download`/`poll-download`) needed a
one-line fix in `pipeline/common.py`: those two endpoints only exist on
`https://api-open.data.gov.sg/v1/public/api`, not the `api-production.data.gov.sg/v2`
host `dgs_poll_download()` was pointed at (which 404s) -- confirmed against
https://guide.data.gov.sg/developer-guide/dataset-apis/download-dataset. Dataset listing
and metadata (`dgs_metadata`, the `/v2/public/api/datasets?page=N` pattern in
AGENT_BRIEF.md) are unaffected and still use the v2 host correctly. A concurrent lane
session appears to have independently patched the same bug around the same time (a
second, unused `DGS_DL` constant with the same value is now also in common.py) --
left as-is rather than fought over, since both fixes are functionally identical and
harmless. The data.gov.sg file-download quota (5 requests/minute, shared across
whatever else is hitting data.gov.sg concurrently) is why politics_elections.py and
politics_crime.py pace their requests and retry with backoff rather than firing all
calls at once.
