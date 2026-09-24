"""Lane F (strat_) -- strat_security_scdf
SCDF (Singapore Civil Defence Force) emergency response & fire safety statistics, calendar-year.
All four series are officially published by SCDF, retrieved via SingStat Table Builder / data.gov.sg
(structured data -- no PDF-scraping needed; SCDF's own "Annual Statistics" media-room PDFs were checked
first but are graphic/infographic layouts with no extractable text layer, and SingStat/data.gov.sg carry
the same figures as clean tables going back further than the PDFs anyway):
  * fire_occurrences        -- Total fire calls responded to, w/ building/non-building breakdown (1968/1981 -> 2025)
  * fire_casualties         -- Fire injuries, fire fatalities, official fatality rate (2001 -> 2025)
  * ems_calls               -- Emergency Medical Services (ambulance) calls: total/emergency/non-emergency/false-alarm (2000 -> 2025)
  * fire_safety_enforcement -- Enforcement checks, FHANs & NFSOs issued, court prosecutions (2006 -> 2023)
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, dgs_poll_download, save_raw, num, ckpt_mark
import csv, io


def singstat_series(resource_id: str) -> tuple[dict, dict]:
    """Nested SingStat rows -> ({'<seriesNo> <rowText>': [{'t','v'}, ...]}, meta)."""
    js = singstat_table(resource_id)
    d = js.get("Data", {})
    out = {}
    for r in d.get("row", []):
        label = f"{r['seriesNo']} {r['rowText']}"
        pts = []
        for c in r.get("columns", []):
            v = num(c.get("value"))
            if v is None:
                continue
            pts.append({"t": c["key"].strip(), "v": v})
        pts.sort(key=lambda p: p["t"])
        out[label] = pts
    meta = {"title": d.get("title"), "datasource": d.get("datasource"), "footnote": d.get("footnote")}
    return out, meta


def run():
    fire_occ, fire_occ_meta = singstat_series("M890181")   # Fire Occurrences, Annual
    fire_cas, fire_cas_meta = singstat_series("M891341")   # Fire Injuries And Fire Fatalities, Annual
    ems, ems_meta = singstat_series("M890951")              # Emergency Medical Services, Annual

    # data.gov.sg file dataset: Number of Enforcement by Type, Annual (year, type, number_of_enforcement)
    raw_csv = dgs_poll_download("d_6bba2359d86f90dbf5ba4d7bb55eb0c7")
    txt = raw_csv.decode("utf-8-sig", "replace")
    enf_rows = list(csv.DictReader(io.StringIO(txt)))
    enforcement = [{
        "year": r.get("year"),
        "type": r.get("type"),
        "count": num(r.get("number_of_enforcement")),
    } for r in enf_rows]

    payload = {
        "fire_occurrences": fire_occ,
        "fire_casualties": fire_cas,
        "ems_calls": ems,
        "fire_safety_enforcement": enforcement,
        "_series_meta": {
            "fire_occurrences": fire_occ_meta,
            "fire_casualties": fire_cas_meta,
            "ems_calls": ems_meta,
        },
    }

    years_occ = sorted({p["t"] for p in fire_occ.get("1 Total Number Of Fire Occurrences", [])})
    years_ems = sorted({p["t"] for p in ems.get("1 Total Calls To Emergency Medical Services", [])})
    years_cas = sorted({p["t"] for p in fire_cas.get("2 Fire Fatalities", [])})
    years_enf = sorted({r["year"] for r in enforcement if r["year"]})

    save_raw(
        "strat_security_scdf", payload,
        sources=[
            {"name": "Fire Occurrences, Annual (M890181)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M890181",
             "publisher": "Singapore Civil Defence Force (SCDF), via SingStat Table Builder"},
            {"name": "Fire Injuries And Fire Fatalities, Annual (M891341)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M891341",
             "publisher": "Singapore Civil Defence Force (SCDF), via SingStat Table Builder"},
            {"name": "Emergency Medical Services, Annual (M890951)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M890951",
             "publisher": "Singapore Civil Defence Force (SCDF), via SingStat Table Builder"},
            {"name": "Number of Enforcement by Type, Annual",
             "url": "https://data.gov.sg/datasets/d_6bba2359d86f90dbf5ba4d7bb55eb0c7/view",
             "publisher": "Singapore Civil Defence Force (SCDF), via data.gov.sg"},
        ],
        notes=[
            "shape: fire_occurrences/fire_casualties/ems_calls = {'<seriesNo> <rowText>': [{t:'YYYY', v}]} "
            "nested SingStat breakdown (t is calendar year Jan-Dec, NOT government FY -- these are SCDF "
            "operational-year stats). fire_safety_enforcement = [{year, type, count}] flat rows from the "
            "data.gov.sg CSV (type in {Enforcement checks, FHANS issued, NFSOS issued, Court prosecution cases}).",
            "fire_occurrences: 'Total Number Of Fire Occurrences' spans 1968-2025 (58y, far exceeds the 20y "
            "floor); building/non-building breakdown spans 1981-2025. From 2019, minor fires (rubbish bins/"
            "chutes) are excluded from the count per SCDF -- pre/post-2019 figures are not directly comparable.",
            "ems_calls: total EMS/ambulance calls 2000-2025 (26y). From 2016 SCDF revised its Emergency/"
            "Non-Emergency/False-Alarm call classification -- pre/post-2016 breakdown is not directly comparable "
            "(SCDF's own footnote); the 'Total Calls' series itself is unaffected and comparable throughout.",
            "fire_casualties: fire injuries & fatalities 2001-2025 (25y), incl. SCDF's official fatality rate "
            "computed per UN SDG indicator 1.5.1/11.5.1/13.1.1 methodology.",
            "fire_safety_enforcement: 2006-2023 only -- this is data.gov.sg's published coverage window for "
            "this dataset (last updated 2024-12-26); no 2024/2025 rows exist there as of retrieval today.",
            f"coverage: fire_occurrences {years_occ[0]}..{years_occ[-1]} ({len(years_occ)}y); "
            f"fire_casualties {years_cas[0] if years_cas else '?'}..{years_cas[-1] if years_cas else '?'}; "
            f"ems_calls {years_ems[0]}..{years_ems[-1]} ({len(years_ems)}y); "
            f"fire_safety_enforcement {years_enf[0]}..{years_enf[-1]} ({len(years_enf)}y).",
        ],
    )
    total_rows = (sum(len(v) for v in fire_occ.values()) + sum(len(v) for v in fire_cas.values())
                  + sum(len(v) for v in ems.values()) + len(enforcement))
    ckpt_mark("strat_security_scdf", rows=total_rows,
              note=f"fire {years_occ[0]}..{years_occ[-1]}, ems {years_ems[0]}..{years_ems[-1]}")
    print(f"strat_security_scdf: fire_occurrences={len(fire_occ)} series ({years_occ[0]}-{years_occ[-1]}), "
          f"fire_casualties={len(fire_cas)} series, ems_calls={len(ems)} series ({years_ems[0]}-{years_ems[-1]}), "
          f"fire_safety_enforcement={len(enforcement)} rows ({years_enf[0]}-{years_enf[-1]})")


if __name__ == "__main__":
    run()
