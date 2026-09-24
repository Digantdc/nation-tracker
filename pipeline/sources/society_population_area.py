"""society_population_area -- resident population BY PLANNING AREA (and subzone), age structure
by planning area, from Census of Population / General Household Survey snapshots (SingStat).
Planning-area-LEVEL name strings (e.g. "Ang Mo Kio - Total") are preserved verbatim from the
source so the map/web layer can join on them; subzone rows are qualified "Parent - Total >
Subzone" (ancestry-joined via the source's dotted rowNo) because subzone names are NOT globally
unique pre-2010 (a bare rowText collided at least twice in the 2000/2010 vintages).

No annual small-area population estimate is published (Singapore's mid-year population estimate
is national-level only); these Census/GHS snapshots (2000, 2010, 2015, 2020, 2025) are the only
official planning-area-level population series and land roughly every 5 years, not annually --
see society_population.py's residents_by_planning_region_age_sex for an annual but coarser
(5-region, not 55-area) cross-check.

Density is NOT computed here: it needs planning-area land area, which is Lane C's (geo_*)
Master Plan boundary geometry, not a population-lane number. A builder stage should divide this
file's population totals by Lane C's area once both land. (Noted in docs/SOURCES_E.md.)
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, ckpt_mark
from society_lib import src, singstat_snapshot_flatten, singstat_meta, count_rows

SS_URL = "https://tablebuilder.singstat.gov.sg/api/table/tabledata/{}"

# (year, resource_id, dim_names) -- dim order matches the confirmed nesting: age tables are
# sex > age_band; ethnic tables are ethnic > sex; dwelling tables are a single dwelling_type level.
AGE_SEX = [("2025", "C020123"), ("2020", "17560"), ("2015", "8182")]
AGE_ONLY = [("2010", "8621"), ("2000", "9010")]  # no sex cross published for these years
ETHNIC_SEX = [("2025", "C020124"), ("2020", "17561"), ("2015", "8185"), ("2010", "8622"), ("2000", "10141")]
DWELLING = [("2025", "C020125"), ("2020", "17562"), ("2015", "8186")]


def _fetch(rid, dim_names):
    js = singstat_table(rid, limit=1000)
    # ancestry=True: pre-2010 subzone names are NOT guaranteed unique across different parent
    # planning areas (e.g. "Marymount" collided as both its own area and a reused subzone name in
    # the 2000/2010 vintages) -- qualify subzone rows as "Parent - Total > Subzone" via their
    # dotted rowNo. Top-level planning-area rows have no dot in rowNo, so their rowText (e.g.
    # "Ang Mo Kio - Total") is returned UNCHANGED -- the map-join contract on area names holds.
    return singstat_snapshot_flatten(js, row_label="area", dim_names=dim_names, ancestry=True), singstat_meta(js)


def main():
    payload, sources, notes = {}, [], []

    payload["age_sex_by_area"] = {}
    for year, rid in AGE_SEX:
        rows, meta = _fetch(rid, ["sex", "age_band"])
        payload["age_sex_by_area"][year] = rows
        sources.append(src(f"{meta.get('title')} ({meta.get('tableType')})", SS_URL.format(rid), "SingStat"))

    payload["age_only_by_area"] = {}
    for year, rid in AGE_ONLY:
        # These tables have a "Total" leaf alongside an "Age Group (Years)" WRAPPER node (not a
        # real dimension value) that nests the actual age bands -- 2 dim_names entries covers
        # both: group="Total"/age_band=None for the leaf, group="Age Group (Years)"/age_band=<band>
        # for the breakdown.
        rows, meta = _fetch(rid, ["group", "age_band"])
        payload["age_only_by_area"][year] = rows
        sources.append(src(f"{meta.get('title')} ({meta.get('tableType')})", SS_URL.format(rid), "SingStat"))
    notes.append("2000 (DGP Zone/Subzone, resource 9010) and 2010 (resource 8621) publish age "
                 "structure by area WITHOUT a sex cross -- age_sex_by_area (with sex) is only "
                 "available for 2015/2020/2025. In age_only_by_area, filter group=='Age Group "
                 "(Years)' for the per-band rows (group=='Total' is the area's grand total, "
                 "age_band=None on that row). area names for 2000 use the pre-2010 'DGP Zone' "
                 "scheme, not Master Plan planning areas -- may not join cleanly to later years.")

    payload["ethnic_sex_by_area"] = {}
    for year, rid in ETHNIC_SEX:
        rows, meta = _fetch(rid, ["ethnic", "sex"])
        payload["ethnic_sex_by_area"][year] = rows
        sources.append(src(f"{meta.get('title')} ({meta.get('tableType')})", SS_URL.format(rid), "SingStat"))

    payload["dwelling_type_by_area"] = {}
    for year, rid in DWELLING:
        # "HDB Dwellings" nests a 2nd level (1-2/3/4/5-room & exec flats) that the other
        # dwelling-type categories (Condos/Landed/Others) don't -- 2 dim_names entries handles
        # both depths (zip() pairs only as many as each leaf actually has).
        rows, meta = _fetch(rid, ["dwelling_type", "hdb_room_type"])
        payload["dwelling_type_by_area"][year] = rows
        sources.append(src(f"{meta.get('title')} ({meta.get('tableType')})", SS_URL.format(rid), "SingStat"))
    notes.append("dwelling_type_by_area has no 2010/2000 vintage located (searched SingStat "
                 "'Resident Population by Planning Area' + 'Type of Dwelling' -- only 2015/2020/2025 "
                 "found; a related but distinct HOUSEHOLDS-by-dwelling-type-by-area 2010 table "
                 "exists on data.gov.sg (d_96958152e0dd18b503f5c351eac5232e) if needed later).")

    notes.append("Population DENSITY per planning area is NOT included -- requires Lane C's "
                 "(geo_*) Master Plan planning-area land area to divide population by; compute "
                 "in a builder once data/raw/geo_* lands, as total/dwelling_type_by_area area "
                 "population divided by Lane C's area_sqkm.")
    notes.append("Planning-area rowText strings are verbatim from SingStat (e.g. 'Ang Mo Kio - "
                 "Total' for the area total, 'Ang Mo Kio Town Centre' for a subzone under it) -- "
                 "not renamed, so the web map can join on them directly against URA Master Plan "
                 "names; a small number of areas were renamed/merged across Master Plan revisions "
                 "(e.g. DGP-era 2000 names differ more than 2010-2025).")

    save_raw("society_population_area", payload, sources=sources, notes=notes)
    rows = count_rows(payload)
    ckpt_mark("society_population_area", ok=rows > 0, rows=rows)
    print(f"society_population_area OK: {list(payload.keys())}, ~{rows} data points")


if __name__ == "__main__":
    main()
