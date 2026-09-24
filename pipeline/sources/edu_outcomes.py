"""Lane H (edu_) -- edu_outcomes
Where officially published: P1/PSLE/O-Level/N-Level/A-Level cohort pass and progression rates
(MOE, data.gov.sg -- Singapore does not grade PSLE pass/fail as a single cohort number, so every
subject MOE tracks is landed rather than guessing at one headline figure), school life expectancy,
and the university Graduate Employment Survey (employment rate + median starting salary, by
institution and field). All MOE-direct data.gov.sg datasets except the two SingStat mirrors noted
inline; every value-column field name below was confirmed against a live probe first -- MOE's own
datasets are NOT consistently named even within one exam level (e.g. 'percentage' on most P1/PSLE
tables, but 'percentage_progress_postsec' / 'percentage_prog_postsec' on the two progression-by-
race tables, and a distinct 'percentage_pass_<subject>' pattern per O/N/A-Level subject table).

ITE and Polytechnic Graduate Employment Survey results (employment rate, median starting salary,
by institution and field) are NOT AVAILABLE as open structured data -- recorded in
docs/SOURCES_EDU.md with what was checked (only the six autonomous universities' GES is on
data.gov.sg; each polytechnic/ITE publishes its own GES but not as a downloadable dataset).
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark
from edu_lib import src, count_rows, datastore_retry, flat_rows

DGS_DS = "https://data.gov.sg/datasets/{}/view"

# (payload_key, dataset_id, [numeric value field(s)], label, publisher)
MOE = "Ministry of Education (data.gov.sg)"
DOS = "Singapore Department of Statistics (data.gov.sg)"

TABLES = [
    # -- P1 cohort progression cluster --
    ("p1_eligible_for_secondary_pct", "d_2e729235d0717030dfb4c3baf8c68e4c", ["percentage"],
     "Percentage of P1 Cohort Eligible for Secondary School", MOE),
    ("p1_progressed_to_postsecondary_pct", "d_d9c3dc47a770f8eb2f31432681558f36", ["percentage"],
     "Percentage of P1 Cohort who Progressed to Post-Secondary Education (by race)", MOE),
    ("p1_did_not_complete_secondary_pct", "d_eb818056f2f6b839256edfd2abb86d7c", ["percentage"],
     "Percentage of P1 Cohort who Did Not Complete Secondary Education", MOE),
    ("p1_achieved_n5_or_o3_threshold_pct", "d_c62b00bd6c4f73622ace5b5d7e26cfff", ["percentage"],
     "Percentage of P1 Cohort who Achieved Grade D/5+ in >=5 N-Level Subjects or C6+ in >=3 O-Level Subjects", MOE),
    ("p1_admitted_postsec_tertiary_by_course_type_pct", "d_77af1549353613193ae58aebe56a8e04", ["percentage"],
     "Percentage of P1 Cohort Admitted to Post-Secondary and Tertiary Education by Type of Course", MOE),

    # -- PSLE, old A*-C grading (1997-2020) --
    ("psle_english_pct_ac_1997_2020", "d_cd2cd1d40af4b1f8a533a575d87a4367", ["percentage_psle_eng"],
     "Percentage of PSLE students who scored A*-C in Standard English Language", MOE),
    ("psle_mathematics_pct_ac_1997_2020", "d_b860a6f506c921b8fd6cb3667f419db2", ["percentage_psle_math"],
     "Percentage of PSLE students who scored A*-C in Standard Mathematics", MOE),
    ("psle_mother_tongue_pct_ac_1997_2020", "d_4e0be8a8b4cb7fc3b43f2c82d9799fc2", ["percentage_psle_mtl"],
     "Percentage of PSLE students who scored A*-C in Standard Mother Tongue Language", MOE),
    ("psle_science_pct_ac_1997_2020", "d_af6f5cd97fd8f5497258f059cb044185", ["percentage_psle_science"],
     "Percentage of PSLE students who scored A*-C in Standard Science", MOE),
    # -- PSLE, new Achievement-Level grading (2021-2024) --
    ("psle_english_pct_al1_6_2021_2024", "d_17527c14ac471b7e9a2feea9581fcdeb", ["percentage_psle_eng"],
     "Percentage of PSLE Students who Scored AL 1-6 in Standard English Language", MOE),
    ("psle_mathematics_pct_al1_6_2021_2024", "d_960c70a482ce481802ab8fb0a0eca8b2", ["percentage_psle_math"],
     "Percentage of PSLE Students who Scored AL 1-6 in Standard Mathematics", MOE),
    ("psle_mother_tongue_pct_al1_6_2021_2024", "d_0787520bb7a9bed16d5a7b8e964805b1", ["percentage_psle_mtl"],
     "Percentage of PSLE Students who Scored AL 1-6 in Standard Mother Tongue Language", MOE),
    ("psle_science_pct_al1_6_2021_2024", "d_078f6d42ad39d1a80c505d0b3fc7c90f", ["percentage_psle_science"],
     "Percentage of PSLE Students who Scored AL 1-6 in Standard Science", MOE),

    # -- O-Level cluster --
    ("olevel_at_least_3_passes_c6_pct", "d_d3337f869a7134ee6b6c48907b44a270", ["percentage_3_olevel_passes"],
     "Percentage of O-Level Students with Grade C6 or better in At Least 3 O-Level Subjects", MOE),
    ("olevel_at_least_5_passes_c6_pct", "d_c06331d556cae0e7287547dc1ab239ef", ["percentage_5_olevel_passes"],
     "Percentage of O-Level Students with Grade C6 or better in At Least 5 O-Level Subjects", MOE),
    ("olevel_english_c6_pct", "d_ed654e88431da710ad04deced481646c", ["percentage_pass_eng"],
     "Percentage of GCE O-Level Students with Grade C6 or better in English Language", MOE),
    ("olevel_mathematics_c6_pct", "d_b6e98062ee2c0326f77ede733c16ed07", ["percentage_pass_math"],
     "Percentage of GCE O-Level Students with Grade C6 or better in Mathematics", MOE),
    ("olevel_mother_tongue_c6_pct", "d_9884697f516266457dbcea861464de6e", ["percentage_pass_mtl"],
     "Percentage of GCE O-Level Students with Grade C6 or better in Mother Tongue Language", MOE),
    ("olevel_progressed_to_postsecondary_pct", "d_69629447c1a0fd21d70b4c45f027b7e2", ["percentage_progress_postsec"],
     "Percentage of O-Level Students who Progressed to Post-Secondary Education (by race)", MOE),

    # -- N-Level cluster (Normal Academic / Normal Technical) --
    ("nlevel_progressed_to_postsecondary_pct", "d_c4163aedc16f317ee21cce9c5ea5561d", ["percentage_prog_postsec"],
     "Percentage of N-Level Students who Progressed to Post-Secondary Education (by race)", MOE),
    ("nt_progressed_to_ite_pct", "d_ab25523f766f4af41928224d72102382", ["percentage_progress_ite"],
     "Percentage of N(T)-Level Students who Progressed to ITE", MOE),
    ("nt_english_d_pct", "d_91e642c7daff698ef6762e9088669603", ["percentage_pass_eng"],
     "Percentage of N(T)-Level Students with Grade D or better in English Language", MOE),
    ("nt_mathematics_d_pct", "d_983fe04c9a3aaa8dfc3e795c1f0a0271", ["percentage_pass_math"],
     "Percentage of N(T)-Level Students with Grade D or better in Mathematics", MOE),
    ("nt_mother_tongue_d_pct", "d_931990fc1980c97c91e69f77b485d1f3", ["percentage_pass_mtl"],
     "Percentage of N(T)-Level Students with Grade D or better in Mother Tongue Language", MOE),
    ("na_english_c5_pct", "d_18b84ce97cc3b50468056400ecbbad90", ["percentage_pass_eng"],
     "Percentage of N(A)-Level Students with Grade C5 or better in English Language", MOE),
    ("na_mathematics_c5_pct", "d_a7b5088b384d569f34dbd89c63f03122", ["percentage_pass_math"],
     "Percentage of N(A)-Level Students with Grade C5 or better in Mathematics", MOE),
    ("na_mother_tongue_c5_pct", "d_09188d40fb70ce4fb9e68a80366e7e82", ["percentage_pass_mtl"],
     "Percentage of N(A)-Level Students with Grade C5 or better in Mother Tongue Language", MOE),

    # -- A-Level cluster --
    ("alevel_at_least_3_h2_plus_gpki_pct", "d_326c2c38bf2db18761039c3898880a39", ["percentage_pass"],
     "Percentage of A-Level Students with At Least 3 H2 Passes and a Pass in General Paper or Knowledge and Inquiry", MOE),
    ("alevel_gpki_pass_pct", "d_c1e796ba67550a8b3a5cf08f0b7778a1", ["percentage_pass_gpki"],
     "Percentage of A-Level Students with a Pass in General Paper or Knowledge and Inquiry", MOE),
    ("alevel_mother_tongue_h1_pass_pct", "d_5deca0e0e65e428e38b46cb4f0e2a0c4", ["percentage_pass_mtl"],
     "Percentage of A-Level Students with a Pass in Mother Tongue Language at H1 Level", MOE),

    # -- School life expectancy --
    ("school_life_expectancy_total", "d_5c13da0992fc9e234ebd9577ec761d44", ["school_life_expectancy"],
     "School Life Expectancy, Annual", MOE),
    ("school_life_expectancy_by_gender", "d_f08f294550aeb6af73c9222405c8ec3b", ["school_life_expectancy"],
     "School Life Expectancy by Gender Annual", MOE),
]


def main():
    payload, sources, notes = {}, [], []

    for key, ds_id, numeric_fields, label, publisher in TABLES:
        recs = datastore_retry(ds_id)
        payload[key] = flat_rows(recs, numeric_fields=numeric_fields)
        sources.append(src(label, DGS_DS.format(ds_id), publisher))
        time.sleep(0.5)  # be a reasonable citizen -- other lane agents share this same host today

    ges = datastore_retry("d_3c55210de27fcccda2ed0c63fdd2b352")
    payload["graduate_employment_survey_universities"] = flat_rows(
        ges, numeric_fields=["employment_rate_overall", "employment_rate_ft_perm",
                              "basic_monthly_mean", "basic_monthly_median",
                              "gross_monthly_mean", "gross_monthly_median",
                              "gross_mthly_25_percentile", "gross_mthly_75_percentile"])
    sources.append(src("Graduate Employment Survey - NTU, NUS, SIT, SMU, SUSS & SUTD "
                        "(employment rate + starting salary, by university/school/degree)",
                        DGS_DS.format("d_3c55210de27fcccda2ed0c63fdd2b352"), MOE))

    notes.append("PSLE has no single headline 'cohort pass rate' -- Singapore reports PSLE results "
                 "per subject, and changed grading scheme (A*-C bands -> Achievement Levels 1-8) for "
                 "the 2021 cohort onward. psle_*_pct_ac_1997_2020 (old scheme) and "
                 "psle_*_pct_al1_6_2021_2024 (new scheme, % scoring AL1-6 i.e. not the lowest band) "
                 "are landed as separate series per subject rather than spliced into one number.")
    notes.append("Every *_by_race-suffixed table above (p1_progressed_to_postsecondary_pct and "
                 "every PSLE/O-Level/N-Level/A-Level table) carries a race field (Chinese/Malay/"
                 "Indian/Others/All) -- landed as published, not aggregated away.")
    notes.append("NOT AVAILABLE (see docs/SOURCES_EDU.md): ITE and Polytechnic Graduate Employment "
                 "Survey (employment rate + median starting salary) -- only the six autonomous "
                 "universities' GES is published as an open dataset; each polytechnic/ITE runs its "
                 "own GES but does not publish it as structured data on data.gov.sg or SingStat.")

    save_raw("edu_outcomes", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("edu_outcomes", ok=rows > 0, rows=rows)
    print(f"edu_outcomes OK: {len(payload)} series/tables, ~{rows} data points")


if __name__ == "__main__":
    main()
