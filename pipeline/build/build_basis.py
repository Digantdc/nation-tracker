"""Emit web/data/_basis.json — the deflator, population and GDP series the front end needs to
restate any money series in real terms, per head, or as a share of GDP.

Why this exists: every chart on the platform was nominal, which conflates real growth with
inflation and population growth. Health spending "up 1,054% since FY2005" is really +427% per
head in constant dollars, and Education's "+149%" is +14%. The distinction is the whole point of
a twenty-year series, so the basis travels with the data rather than being baked into each builder.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import WEB, ckpt_mark, now_sgt

PR = u.all_series("money_prices")
POP = u.all_series("society_population")
GDP = u.all_series("fiscal_gdp")

cpi_m = PR.get("cpi_index / All Items / points")
cpi = {p["t"]: p["v"] for p in u.to_annual(cpi_m, "mean", 1990)} if cpi_m else {}
pop = {str(p["t"]): p["v"] for p in (POP.get("core_indicators / Total Population / points") or [])}
res = {str(p["t"]): p["v"] for p in (POP.get("core_indicators / Resident Population / points") or [])}
gdp = {str(u.yr(p["t"])): p["v"] for p in (GDP.get("annual / 1 GDP At Current Market Prices") or [])}

# Base year = the latest COMPLETE calendar year of CPI. The current part-year is kept in the
# deflator table so this year's figures can still be restated, but it must not define the base:
# a seven-month average is not an annual average.
_full = u.complete_years(cpi_m, 1990) if cpi_m else set()
BASE = str(max(_full)) if _full else (max(cpi) if cpi else None)
partial = sorted(y for y in cpi if int(y) > int(BASE)) if BASE else []
# Latest year for which CPI, population AND GDP all exist. The budget year runs ahead of the
# statistics, so a FY2026 cross-section has no 2026 denominator; it is restated on this year
# instead, and the UI says so rather than silently dropping the newest year.
COMMON = max((y for y in cpi if y in pop and y in gdp), default=BASE)

doc = {
    "generated": now_sgt(),
    "base_year": BASE,
    "latest_common_year": COMMON,
    "cpi": cpi,          # annual average CPI, all items
    "pop": pop,          # total population (persons)
    "resident_pop": res,
    "gdp": gdp,          # nominal GDP, S$ million, calendar year
    "notes": [
        f"Real terms are CPI-deflated to {BASE} dollars using the annual average all-items CPI.",
        "Per capita uses total population (residents plus non-residents), the denominator SingStat "
        "uses for GDP per capita.",
        "A financial year FYxxxx is matched to the calendar year it opens in, which is how the "
        "government's own % of GDP ratios are struck.",
        "Any year without a published CPI, population or GDP value renders as a gap rather than "
        "being interpolated.",
    ] + ([f"{', '.join(partial)} is a part-year CPI average and is usable for deflating but is not the base."]
         if partial else []) + [
    ],
}
p = os.path.join(WEB, "_basis.json")
json.dump(doc, open(p, "w"), separators=(",", ":"))
print(f"  web/data/_basis.json  base={BASE}  common={COMMON}  cpi={len(cpi)}y pop={len(pop)}y gdp={len(gdp)}y")
ckpt_mark("build_basis", rows=len(cpi))
