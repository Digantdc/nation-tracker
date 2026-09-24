"""Healthcare inflation — the CPI health-care branch against headline CPI.

Lane D pulled the CPI tree with a `search=` filter that did not include health, and SingStat's
tabledata endpoint silently returns only a default subset of a large table, so the health branch
never landed. It is central to the ageing story (whether health spending is growing because of
volume or because of price), so it is fetched here on its own.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw

CPI_LEVEL = "M213751"      # CPI, 2024 = 100, monthly
CPI_YOY = "M213781"        # % change over corresponding period of previous year, monthly
TERMS = ["Health", "Medical", "Hospital", "Dental", "Outpatient", "Medicines", "All Items"]

out, names = {}, {}
for rid, tag in ((CPI_LEVEL, "index"), (CPI_YOY, "yoy")):
    series, meta = singstat_series(rid, searches=TERMS, start_year=2000)
    for k, v in series.items():
        out[f"{tag} / {k}"] = v
    names.update(meta or {})
    print(f"  {rid} ({tag}): {len(series)} series")

save_raw("health_prices", {"series": out},
         sources=[{"name": "Consumer Price Index (CPI), 2024 As Base Year, Monthly",
                   "url": f"https://tablebuilder.singstat.gov.sg/table/tabledata/{CPI_LEVEL}", "publisher": "SingStat"},
                  {"name": "Percent Change In CPI Over Corresponding Period Of Previous Year, Monthly",
                   "url": f"https://tablebuilder.singstat.gov.sg/table/tabledata/{CPI_YOY}", "publisher": "SingStat"}],
         notes=["shape: {'series': {'index|yoy / <row text>': [{t:'YYYY-MM', v}]}}. Health-care branch of the "
                "CPI plus All Items for comparison. Pulled with an explicit search filter because SingStat's "
                "tabledata endpoint returns only a default subset of this table otherwise."])
