"""Lane H (edu_) -- edu_spend_ministry
MOE operating vs development expenditure by FY, from the Budget books. Fast path: reuse Lane A's
already-fetched fiscal_expenditure.json raw file (MOF flat table + SingStat sector-hierarchy grand
totals) instead of re-pulling data.gov.sg, which several concurrently-running lane agents were
hammering hard enough to trip 429 Too Many Requests today (2026-09-04).

Three cuts:
  * by_type_fy -- MOE's own Operating/Development split per FY (MOF flat table), Actual/Revised/
    Estimated tagged, with MOF's own published pct_gdp (not recomputed here).
  * by_level_operating_fy -- SingStat's Operating-only breakdown BY EDUCATION LEVEL (Primary,
    Secondary & JC, ITE, Tertiary > Universities/NIE) -- a different cut MOF's flat table doesn't
    offer (by level, not Op/Dev).
  * pct_of_total_government_expenditure_derived -- DERIVED: Education's official SingStat
    sector-hierarchy subtotal ("1.1.1 Education") divided by the official grand total ("1 Total
    Operating/Development Expenditure") in the SAME SingStat table, per FY. No official series
    publishes this ratio directly -- MOE's SingStat table (M850011) has no %-of-total-government-
    expenditure row (checked: only Operating expenditure by level, no GDP or total-govt-expenditure
    columns) -- so this combines two already-official SingStat aggregates from the same source
    table Lane A landed, exactly like this project's other _derived fields (see docs/SOURCES_E.md
    "Notes on method").
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, raw_data, ckpt_mark
from edu_lib import src, count_rows

SINGSTAT_EDUEXP_ID = "M850011"  # Government Expenditure On Education, Annual (Operating, by level)


def main():
    payload, sources, notes = {}, [], []

    fx = raw_data("fiscal_expenditure")
    if not fx:
        # Cold-start fallback: pipeline/sources/*.py run in alphabetical glob order in run_all.sh,
        # so a from-scratch full run hits edu_spend_ministry (e...) before fiscal_expenditure
        # (f...) and the "fast path" file wouldn't exist yet. Rather than silently landing an
        # empty by_type_fy, invoke Lane A's own fetcher once here -- same data.gov.sg/SingStat
        # calls it would make anyway at its normal position, just triggered early; a no-op extra
        # cost since save_raw("fiscal_expenditure", ...) then makes Lane A's own later run a cache
        # hit. On every subsequent run (fiscal_expenditure.json already on disk) this branch never
        # executes and the fast path is exactly as the brief specified.
        try:
            sys.path.insert(0, os.path.dirname(__file__))
            import fiscal_expenditure  # noqa: E402
            fiscal_expenditure.run()
            fx = raw_data("fiscal_expenditure")
        except Exception as ex:  # noqa: BLE001
            notes.append(f"fiscal_expenditure.json missing and the cold-start fallback fetch also "
                         f"failed ({ex}) -- edu_spend_ministry's by_type_fy / "
                         f"pct_of_total_government_expenditure_derived are EMPTY this run.")
    if not fx:
        by_type_fy = []
        op_hier, dev_hier = {}, {}
    else:
        by_type_fy = [
            {"fy": r["fy"], "type": r["type"], "sgd_m": r["sgd_m"], "pct_gdp": r["pct_gdp"], "status": r["status"]}
            for r in fx["by_ministry"] if r.get("ministry") == "Education"
        ]
        sources.append(src("Government Total Expenditure (by ministry, Operating/Development, flat) "
                            "-- Education rows, reused via internal:fiscal_expenditure",
                            "https://data.gov.sg/datasets/d_00f95040967791729d51bd7cd6af2355/view",
                            "Ministry of Finance (MOF), via data.gov.sg (fetched by Lane A)"))
        op_hier = fx.get("sector_hierarchy_operating", {})
        dev_hier = fx.get("sector_hierarchy_development", {})
        sources.append(src("Government Operating/Development Expenditure By Sector, Annual "
                            "(M130581/M130591) -- grand totals + Education subtotal, reused via "
                            "internal:fiscal_expenditure",
                            "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130581",
                            "SingStat Table Builder / Accountant-General's Department (fetched by Lane A)"))
    payload["by_type_fy"] = by_type_fy

    # By education LEVEL (Operating only) -- a cut MOF's ministry table doesn't offer.
    by_level, meta = singstat_series(SINGSTAT_EDUEXP_ID)
    payload["by_level_operating_fy"] = {k: v["points"] for k, v in by_level.items()}
    sources.append(src(meta.get("title"), f"https://tablebuilder.singstat.gov.sg/api/table/tabledata/{SINGSTAT_EDUEXP_ID}",
                        "SingStat Table Builder / Ministry of Education"))
    notes.append("by_level_operating_fy is OPERATING expenditure only, split by education level "
                 "(Primary / Secondary & Junior Colleges / ITE / Tertiary > Universities & NIE) -- "
                 "SingStat's M850011 carries no Development-expenditure or %GDP/%total-government-"
                 "expenditure rows; use by_type_fy for the Operating-vs-Development split and "
                 "pct_gdp, and pct_of_total_government_expenditure_derived below for the total-"
                 "government-expenditure share.")

    def _fy_map(hier, key):
        return {p["t"]: p["v"] for p in hier.get(key, [])}

    pct_derived = []
    if op_hier and dev_hier:
        op_total, op_edu = _fy_map(op_hier, "1 Total Operating Expenditure"), _fy_map(op_hier, "1.1.1 Education")
        dev_total, dev_edu = _fy_map(dev_hier, "1 Total Development Expenditure"), _fy_map(dev_hier, "1.1.1 Education")
        for fy in sorted(set(op_total) | set(dev_total)):
            tot = (op_total.get(fy) or 0) + (dev_total.get(fy) or 0)
            edu = (op_edu.get(fy) or 0) + (dev_edu.get(fy) or 0)
            if tot:
                pct_derived.append({
                    "fy": fy,
                    "pct_of_total_operating_derived": round(op_edu[fy] / op_total[fy] * 100, 3) if fy in op_edu and fy in op_total and op_total[fy] else None,
                    "pct_of_total_development_derived": round(dev_edu[fy] / dev_total[fy] * 100, 3) if fy in dev_edu and fy in dev_total and dev_total[fy] else None,
                    "pct_of_total_govt_expenditure_derived": round(edu / tot * 100, 3),
                })
    payload["pct_of_total_government_expenditure_derived"] = pct_derived
    notes.append("pct_of_total_government_expenditure_derived: DERIVED (see module docstring) -- "
                 "Education / Total, from the same official SingStat sector-hierarchy table for "
                 "Operating and Development separately, per FY. Not an officially published ratio.")

    fys_op = sorted({r["fy"] for r in by_type_fy})
    save_raw(
        "edu_spend_ministry", payload,
        sources=sources,
        notes=notes + ([f"by_type_fy coverage: {fys_op[0]}..{fys_op[-1]} ({len(fys_op)} FYs)."] if fys_op else []),
    )
    rows = count_rows(payload)
    ckpt_mark("edu_spend_ministry", ok=rows > 0, rows=rows,
              note=f"{fys_op[0]}..{fys_op[-1]}" if fys_op else "no fiscal_expenditure fast-path")
    print(f"edu_spend_ministry OK: {list(payload.keys())}, ~{rows} data points, "
          f"by_type_fy {fys_op[0] if fys_op else '?'}..{fys_op[-1] if fys_op else '?'}")


if __name__ == "__main__":
    main()
