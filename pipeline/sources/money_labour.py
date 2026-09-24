"""Lane D (money_*) - Unemployment, employment by industry, LFPR, median/mean income, retrenchments. 20y.

Source: SingStat (MOM).
  M182341  Unemployment Rate (End Of Period), Quarterly            1992-2026 (total/resident/citizen)
  M182331  Labour Force Aged 15+, End June, Annual                 1970-2026 (labour force/employed/unemployed
                                                                       levels + total & resident unemployment rate)
  M182201  Resident Labour Force Participation Rate, Annual        1990-2025 (by age band x sex -- 51 rows;
                                                                       age-band leaf labels e.g. "15 - 19 Years"
                                                                       repeat identically under Total/Male/Female,
                                                                       needs singstat_series's path-keying)
  M182131  Employed Residents By Industry And Age Group, Annual    2000-2025 (193 rows, same age-band-repeats-
                                                                       under-every-industry issue)
  M920131  Median Gross Monthly Income From Employment (incl.
           Employer CPF) Of Full-Time Employed Residents, By
           Occupation And Sex, Annual                              2001-2024 (no single all-occupations headline
                                                                       median found on SingStat -- searched
                                                                       "median income", "median gross monthly
                                                                       income" with 0/occupation-only hits)
  M184101  Mean Gross Monthly Income (incl. Employer CPF, excl.
           Bonus) Of Employed Residents, Quarterly                 2021-2026
  M183911  Retrenched Employees By Industry And Occupational
           Group, Quarterly                                       (permanent + term-contract combined)
  M183881  Retrenched PERMANENT Employees By Industry/Occ, Qtrly
  M183921  Retrenched TERM-CONTRACT Employees By Industry/Occ, Qtrly

real_median_income_growth_pct / real_mean_income_growth_pct are DERIVED here: nominal income
deflated by CPI All Items (SingStat M213801, annual), YoY % change. SingStat has no separate
"real income growth" series -- flagged in notes below.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, ckpt_mark

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor, not truncating to it


def _real_growth(nominal_points: list, cpi_by_t: dict) -> list:
    """YoY % change of nominal_points deflated by CPI (matched on t, annual keys)."""
    real = [{"t": p["t"], "v": p["v"] / cpi_by_t[p["t"]]} for p in nominal_points if p["t"] in cpi_by_t]
    real.sort(key=lambda x: x["t"])
    out = []
    for i in range(1, len(real)):
        prev, cur = real[i - 1]["v"], real[i]["v"]
        if prev:
            out.append({"t": real[i]["t"], "v": round((cur / prev - 1) * 100, 3)})
    return out


def main():
    unemp_q, du = singstat_series("M182341", start_year=FY_START)
    labour_a, dl = singstat_series("M182331", start_year=FY_START)
    lfpr, df = singstat_series("M182201", start_year=FY_START)
    emp_industry, de = singstat_series("M182131", start_year=FY_START)
    median_income, dm = singstat_series("M920131", start_year=FY_START)
    mean_income, dme = singstat_series("M184101", start_year=FY_START)
    retrench_all, dr1 = singstat_series("M183911", start_year=FY_START)
    retrench_perm, dr2 = singstat_series("M183881", start_year=FY_START)
    retrench_term, dr3 = singstat_series("M183921", start_year=FY_START)

    # annual CPI (all items) to deflate income -- self-contained fetch, not imported from money_prices.py
    cpi_annual, _ = singstat_series("M213801", start_year=FY_START)
    cpi_by_t = {p["t"]: p["v"] for p in cpi_annual.get("All Items", {}).get("points", [])}

    real_growth_by_occupation = {label: _real_growth(s["points"], cpi_by_t) for label, s in median_income.items()}
    mean_key = next((k for k in mean_income if "Mean Gross Monthly Income" in k), None)
    real_mean_growth = _real_growth(mean_income.get(mean_key, {}).get("points", []), cpi_by_t) if mean_key else []

    tables = {
        "unemployment_rate_quarterly": unemp_q,
        "labour_force_annual": labour_a,
        "labour_force_participation_rate_annual": lfpr,
        "employed_residents_by_industry_annual": emp_industry,
        "median_income_by_occupation_sex_annual": median_income,
        "mean_income_quarterly": mean_income,
        "retrenched_all_by_industry_occupation_quarterly": retrench_all,
        "retrenched_permanent_by_industry_occupation_quarterly": retrench_perm,
        "retrenched_termcontract_by_industry_occupation_quarterly": retrench_term,
    }
    n_rows = sum(len(v["points"]) for t in tables.values() for v in t.values())
    n_rows += sum(len(v) for v in real_growth_by_occupation.values()) + len(real_mean_growth)
    save_raw("money_labour", {
        **tables,
        "real_median_income_growth_pct_by_occupation": real_growth_by_occupation,
        "real_mean_income_growth_pct": real_mean_growth,
    }, sources=[
        {"name": du.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M182341", "publisher": "SingStat (source: MOM)"},
        {"name": dl.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M182331", "publisher": "SingStat (source: MOM)"},
        {"name": df.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M182201", "publisher": "SingStat (source: MOM)"},
        {"name": de.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M182131", "publisher": "SingStat (source: MOM)"},
        {"name": dm.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M920131", "publisher": "SingStat (source: MOM)"},
        {"name": dme.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M184101", "publisher": "SingStat (source: MOM)"},
        {"name": dr1.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M183911", "publisher": "SingStat (source: MOM)"},
        {"name": dr2.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M183881", "publisher": "SingStat (source: MOM)"},
        {"name": dr3.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M183921", "publisher": "SingStat (source: MOM)"},
        {"name": "Consumer Price Index (CPI), Annual (deflator)", "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M213801", "publisher": "SingStat"},
    ], notes=["No single 'all-occupations' headline median income series found on SingStat -- median_income "
              "is by occupation x sex only (16 series). real_*_growth_pct series are DERIVED (nominal / CPI "
              "All Items, YoY %chg) -- not an official SingStat line item.",
              "mean_income_quarterly real coverage starts 2021 Q2 on SingStat (real start, recorded per hard rule).",
              "lfpr/emp_industry/retrenchment keys are '>'-joined ancestry paths (singstat_series) since "
              "SingStat repeats leaf labels like age bands or occupation groups under every industry/sex parent."])
    print(f"money_labour: {n_rows} points. " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()))
    ckpt_mark("money_labour", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
