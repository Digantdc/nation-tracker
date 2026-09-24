# Lane H (edu_) — source log

All fetchers live at `pipeline/sources/edu_*.py`, importing shared helpers from `pipeline/edu_lib.py`
(data.gov.sg retry-with-backoff, flat-row numeric coercion, one-level indent-hierarchy wide-CSV
reshaping) on top of `pipeline/common.py`. `edu_spend_ministry` reuses Lane A's already-fetched
`fiscal_expenditure.json` as a fast path per the brief, rather than re-pulling data.gov.sg.

`data.gov.sg`'s `datastore_search` endpoint was under heavy `429 Too Many Requests` contention for
most of this run (shared load from other lane agents fetching concurrently, same issue Lane E
documented) — `edu_lib.datastore_retry()` wraps every data.gov.sg call with a long backoff (up to
8 tries) on top of `common.py`'s own retry. SingStat's Table Builder API was not affected.

| slug: payload key | publisher | endpoint | cadence | coverage | rows |
|---|---|---|---|---|---|
| edu_enrolment: by_institution_type_headline (Total > Primary/Secondary/JC/ITE/Arts/Polytechnics/NIE/Universities) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M850251 | Annual | 1983 – 2024 | 9 series |
| edu_enrolment: primary_by_level_sex_age | SingStat | .../M850411 | Annual | 1987 – 2025 | 13 series |
| edu_enrolment: secondary_jc_by_level_sex_age | SingStat | .../M850241 | Annual | 1983 – 2025 | 15 series |
| edu_enrolment: polytechnic_ft_by_sex | SingStat | .../M850741 | Annual | 2010 – 2024 | 3 series |
| edu_enrolment: university_ft_by_field_sex | SingStat | .../M850771 | Annual | 2011 – 2024 | 36 series |
| edu_enrolment: higher_degree_by_field | SingStat | .../M850531 | Annual | 1993 – 2024 | 13 series |
| edu_enrolment: arts_institution_by_course_level (NAFA/LASALLE) | SingStat | .../M850611 | Annual | 2005 – 2024 | 33 series |
| edu_enrolment: students_by_school_level_region_sex — **region-sliceable (planning region)** | SingStat | .../M850801 | Annual | 2023 – 2025 only (new table) | 90 series |
| edu_enrolment: gross_enrolment_ratio_by_level | SingStat | .../M850681 | Annual | 1990 – 2024 | 15 series |
| edu_enrolment: gender_parity_index_enrolment | SingStat | .../M850821 | Annual | 2015 – 2023 | 5 series |
| edu_enrolment: ite_intake_enrolment_graduates_by_course (intake/enrolment/graduates, by course, by sex) | Ministry of Education (data.gov.sg) | data.gov.sg/datasets/d_24b8751abfc87a4f054f61186c2fe1ba | Annual | 2009 – 2024 | 188 rows |
| edu_enrolment: polytechnic_intake_enrolment_graduates_by_course | Ministry of Education (data.gov.sg) | data.gov.sg/datasets/d_78a8224856234eafbbc44d3d3edacd19 | Annual | 2005 – 2024 | 480 rows |
| edu_enrolment: preu_enrolment_by_course_level — **JC vs Millennia Institute split** (level = 'Junior College 1/2' vs 'Pre-University 1/2/3') | Ministry of Education (data.gov.sg) | data.gov.sg/datasets/d_a27483941350c79947ebac7803df48d7 | Annual | 1980 – 2025 | 1,348 rows |
| edu_enrolment: private_schools_enrolment_teaching_staff | Ministry of Education (data.gov.sg) | data.gov.sg/datasets/d_af80eed3517888b8e4140400d4bb01d1 | Annual | 2000 – 2024 | 258 rows |
| edu_enrolment: moe_kindergarten_enrolment | Ministry of Education (data.gov.sg) | data.gov.sg/datasets/d_4eb4afea3120e24369bcd20669a1a1cd | Annual | 2014 – 2026 | 13 rows |
| edu_attainment: hqa_profile_pct_25plus (% of resident pop 25+ by highest qualification) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M850701 | Annual | 2000 – 2025 | 6 series |
| edu_attainment: hqa_by_sex_age_group — **includes the 25-34 cut** (5y age bands 25-29/30-34/...) | SingStat | .../M850581 | Annual | 1990 – 2025 | 142 series |
| edu_attainment: mean_years_of_schooling | SingStat | .../M850591 | Annual | 1980 – 2025 | 3 series |
| edu_attainment: literacy_rate (15+ and 15-24, by sex) | SingStat | .../M850001 | Annual | 1960 – 2025 | 6 series |
| edu_attainment: completion_rate_by_level_sex | SingStat | .../M850861 | Annual | 2000 – 2025 | 9 series |
| edu_attainment: university_graduates_by_field_sex | SingStat | .../M850511 | Annual | 1993 – 2024 | 17 series |
| edu_attainment: polytechnic_diploma_graduates_by_field_sex | SingStat | .../M850501 | Annual | 1993 – 2024 | 18 series |
| edu_attainment: polytechnic_adv_diploma_graduates_by_field | SingStat | .../M850541 | Annual | 1993 – 2024 | 11 series |
| edu_resources: teachers_by_level_type_sex | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M850641 | Annual | 2003 – 2024 | 27 series |
| edu_resources: teachers_by_level_region_sex — **region-sliceable**, single-year snapshot | SingStat | .../M850901 | Annual | 2024 only | 90 series |
| edu_resources: schools_by_level_type | SingStat | .../M850631 | Annual | 1999 – 2025 | 19 series |
| edu_resources: schools_by_level_type_region — **region-sliceable** | SingStat | .../M850791 | Annual | 2023 – 2025 only | 60 series |
| edu_resources: net_enrolment_gpi_pupil_teacher_ratio (Primary/Secondary, incl. JC-inclusive PTR) | SingStat | .../M850691 | Annual | 2016 – 2024 | 18 series |
| edu_resources: schools_access_to_basic_services (electricity/internet/computer, by level) | SingStat | .../M850831 | Annual | 2015 – 2024 | 35 series |
| edu_resources: teachers_min_organised_training_pct | SingStat | .../M850841 | Annual | 2015/2016 – 2024 | 3 series |
| edu_resources: govt_expenditure_on_education_by_level (Operating only, by Primary/Secondary&JC/ITE/Tertiary) | SingStat | .../M850011 | Annual | 1960 – 2026 | 8 series |
| edu_resources: govt_recurrent_opex_per_student_by_level (Primary/Secondary/JC/ITE/Poly-diploma/Uni-degree, S$) | SingStat | .../M850291 | Annual | 1986 – 2026 | 6 series |
| edu_resources: pupil_teacher_ratio_primary_moe | Ministry of Education (data.gov.sg) | data.gov.sg/datasets/d_bc5a1a10afedf7d25128dae1342c9556 | Annual | 1981 – 2024 | 44 rows |
| edu_resources: pupil_teacher_ratio_secondary_moe | Ministry of Education (data.gov.sg) | data.gov.sg/datasets/d_90c36efa54bc29bc7c2e946003889f53 | Annual | 1981 – 2024 | 44 rows |
| edu_resources: spend as % of GDP / % of total govt expenditure — **see edu_spend_ministry** (not duplicated here) | — | internal:edu_spend_ministry | Annual (FY) | FY1997 – FY2026 | — |
| edu_outcomes: (P1-cohort, PSLE/O-Level/N-Level/A-Level, School Life Expectancy, Graduate Employment Survey clusters) | Ministry of Education / SingStat (data.gov.sg) | — | Annual | — | — |
| edu_lifelong: training_places_skills_cae_programmes (by NITEC/ISC track, sex) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M850571 | Annual | 2010 – 2023 | 37 series |
| edu_lifelong: participation_rate_education_training_youth_adults (formal+non-formal, ages 16+) | SingStat | .../M850871 | Ad-hoc survey | 2015, 2023 only | 5 series |
| edu_lifelong: wsq_trainees_by_age_hqa_sex | SingStat | .../M183091 | Annual | 2011 – 2025 | 21 series |
| edu_lifelong: wsq_trainees_by_wsq_level | SingStat | .../M183101 | Annual | 2011 – 2025 | 8 series |
| edu_lifelong: ite_cet_training_places_by_course | Institute of Technical Education (data.gov.sg) | data.gov.sg/datasets/d_d1fbb24161f78e72bed494bd2ba9d091 | Annual | 2010 – 2025 | 288 rows |
| edu_lifelong: ite_cet_completion_by_course | Institute of Technical Education (data.gov.sg) | data.gov.sg/datasets/d_12f286e0ae3a84389b545888de250e4b | Annual | 2010 – 2025 | 288 rows |
| edu_lifelong: ft_institutional_training_traineeship_intake (SkillsFuture full-time WSQ traineeship, intake+completion) | Singapore Dept of Statistics (data.gov.sg) | data.gov.sg/datasets/d_136b811b75d82bcdc54f2e4cbe56d83a | Annual | 2011 – 2023 | 72 rows → 2,376 pts |
| edu_spend_ministry: by_type_fy (Operating vs Development, MOE) | Ministry of Finance (MOF), via data.gov.sg — reused from Lane A's fiscal_expenditure | data.gov.sg/datasets/d_00f95040967791729d51bd7cd6af2355 | Annual (FY) | FY1997 – FY2026 | 60 rows |
| edu_spend_ministry: by_level_operating_fy (Primary/Secondary&JC/ITE/Tertiary) | SingStat | tablebuilder.singstat.gov.sg/table/tabledata/M850011 | Annual (FY) | 1960 – 2026 | 8 series |
| edu_spend_ministry: pct_of_total_government_expenditure_derived — **DERIVED** (Education ÷ Total, same SingStat sector-hierarchy table Lane A landed, Operating & Development) | SingStat, via internal:fiscal_expenditure | tablebuilder.singstat.gov.sg/table/tabledata/M130581 (+ M130591) | Annual (FY) | FY1997 – FY2026 | 30 rows |

Notes on method:
- `pipeline/edu_lib.py` (new, this lane) holds `datastore_retry`, `singstat_table_retry`, `src`,
  `count_rows`, `flat_rows` (numeric-coerce named columns on otherwise-tidy data.gov.sg rows) and
  `wide_indent_to_long` (ancestry-path a one-level indented `DataSeries` wide CSV, same technique
  as Lane E's `society_lib.hierarchical_wide_to_long`, reimplemented locally rather than
  cross-imported so this lane doesn't depend on a file another concurrently-running agent may edit).
- MOE's own data.gov.sg-published tables (as opposed to SingStat mirrors) are consistently tidy —
  one fact per row (`year` + a few dimension columns + one or two named value columns) — so no
  reshaping was needed beyond `flat_rows`' numeric coercion; field names for the value column are
  **not** consistent across MOE's own datasets even within one topic (e.g. `percentage` on most
  P1-cohort/PSLE/O-Level/N-Level/A-Level tables, but `percentage_progress_postsec` on the O-Level
  race-cross-tab table and `percentage_prog_postsec` on the N-Level one) — every field name below
  was confirmed against a live 2-3 row probe before being coded, never assumed from the pattern.
- `edu_spend_ministry` and `edu_resources` both draw on `M850011`/MOF's ministry table for
  education spend; `edu_resources`' note on "spend as % of GDP / % of total government
  expenditure" points to `edu_spend_ministry` rather than recomputing — MOF's own published
  `pct_gdp` is official and not rederived; the %-of-total-government-expenditure figure has no
  official published source (see `edu_spend_ministry.py`'s docstring) and is computed once, there.
- 20-year floor: every series above meets or exceeds FY2005/2005 except where the publisher's own
  table starts later (recorded per row) — `govt_expenditure_on_education_by_level` (1960),
  `literacy_rate` (1960), `mean_years_of_schooling` (1980), `by_institution_type_headline` (1983)
  and several MOE-direct tables (1980s) comfortably exceed it; the newest tables
  (`teachers_by_level_region_sex`, `schools_by_level_type_region`,
  `students_by_school_level_region_sex`, `participation_rate_education_training_youth_adults`) are
  recent SingStat/MOE additions with genuinely short history — landed as-is per the brief ("record
  the real start"), not padded.

## NOT AVAILABLE

- **Cohort participation rate in publicly-funded degree programmes** (edu_attainment ask). Checked
  SingStat title search ("cohort participation", "publicly funded degree", "COPE") and data.gov.sg
  dataset-name search — 0 hits both. This is a well-known MOE policy metric (raised repeatedly in
  Budget speeches, e.g. targets of "40%" then "50%+" of a cohort in publicly-funded degree
  programmes) but appears to be published only as a narrative figure in Budget/MOE speeches and
  press releases, never as a structured open dataset or SingStat time series. Not fetched.
- **Local vs. international student enrolment split, by institution** (edu_enrolment ask). Checked
  every enrolment table landed (M850251, M850741, M850771, and the MOE-direct ITE/Polytechnic/
  Pre-University/University intake-enrolment-graduates datasets) — none carries a citizenship or
  residency dimension. MOE does not publish a by-institution local/international breakdown as open
  data; only aggregate resident-vs-non-resident population totals exist (Lane E's
  `society_population`), which are not institution-specific. Not fetched.
- **ITE and Polytechnic Graduate Employment Survey** (employment rate + median starting salary, by
  institution and field) — edu_outcomes ask. Checked data.gov.sg's full dataset catalogue
  (agencies: Institute of Technical Education, Ngee Ann/Singapore/Temasek/Republic/Nanyang
  Polytechnic, SkillsFuture Singapore) and title search for "employment survey" / "graduate
  employment" / "starting salary" — only `Graduate Employment Survey - NTU, NUS, SIT, SMU, SUSS &
  SUTD` (the six autonomous universities) exists as a structured dataset (landed in
  `edu_outcomes.graduate_employment_survey_universities`). Each polytechnic and ITE does publish
  its own annual GES results, but not as an open/downloadable dataset on data.gov.sg or SingStat —
  only the university-level survey is. Not fetched for ITE/Polytechnic.
- **SkillsFuture Credit claims and utilisation** (edu_lifelong ask). Checked SingStat title search
  ("skillsfuture", "credit") and data.gov.sg (SkillsFuture Singapore's own dataset listing: only
  `MySkillsFuture Course Directory`/`Course Run` — course catalogues, not usage statistics; a
  catalogue-wide "credit" keyword search surfaced only unrelated bank-card/CPF/moneylending
  datasets) — 0 hits for a claims/utilisation dataset either place. WebSearch located exactly one
  official figure: a 2021 MOE Parliamentary Reply stating ~23.5% of eligible Singaporeans had used
  their SkillsFuture Credit as of end-August 2020 (with a ~16% figure for ages 60+ as of end-2019)
  — https://www.moe.gov.sg/news/parliamentary-replies/20210104-skillsfuture-credits-utilisation —
  a single point-in-time press figure, not a structured time series; not landed as fake structured
  data (would misrepresent a one-off number as a trend-worthy series).
- **Training participation rate of the resident workforce**, in MOM's specific sense (resident
  labour force aged 15-64, job-related structured training over the past 12 months, from MOM's
  Comprehensive Labour Force Survey) — edu_lifelong ask. Checked SingStat ("training
  participation", "CET participation", "lifelong learning", "labour force survey") and data.gov.sg
  (MOM agency, keyword "train") — 0 hits either place. WebFetch of MOM's own Labour Force
  summary-table page (stats.mom.gov.sg/Pages/labour-force-summary-table.aspx) confirmed it links
  only to PDF reports (`Labour Force in Singapore`, annual) with no CSV/XLS download. MOM's PDF
  reports themselves state a training participation rate of 36% (resident labour force 15-64,
  2014) and an employer-sponsored training rate of 82.5% (employed resident trainees 15-64, 2024)
  — cited for context, not landed as structured data since no downloadable series exists.
  `edu_lifelong.participation_rate_education_training_youth_adults` (SingStat M850871) is the
  closest official STRUCTURED cross-check landed instead — a different survey (formal + non-formal
  education/training, ages 16+, not MOM's resident-labour-force-specific definition), and Ad-Hoc
  frequency (2015 and 2023 only).
- **PISA / TIMSS international benchmark scores** — out of scope by the brief's own instruction:
  these are OECD (PISA) / IEA (TIMSS) publications, not Singapore government data, so the
  official-sources-only rule excludes them from a `save_raw` fetch here. A labelled cross-check
  (clearly tagged as OECD/IEA, not Singapore-government) could be added later as its own
  non-`edu_`-prefixed slug or a builder-side annotation if the platform wants an international
  comparison view — not attempted in this lane run.
