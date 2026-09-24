"""build_basis (China) -- CPI index, population and nominal GDP tables for the basis engine
(web/data/cn/_basis.json), from cn_macro (World Bank republication of NBS series).
Shape must match Singapore's: {cpi:{year:index}, pop:{year:persons}, gdp:{year: CN¥ million},
resident_pop:{}, base_year, latest_common_year}."""
import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import wb
from common import WEB, ckpt_mark, now_sgt

cpi_g = wb("FP.CPI.TOTL.ZG")          # annual % change -> chain into an index
pop = wb("SP.POP.TOTL")
gdp = wb("NY.GDP.MKTP.CN")            # current LCU (yuan) -> CN¥ million
cpi = {}
if cpi_g:
    idx = 100.0
    first = str(cpi_g[0]["t"])
    cpi[first] = idx
    for p in cpi_g[1:]:
        idx *= (1 + (p["v"] or 0) / 100.0)
        cpi[str(p["t"])] = round(idx, 4)
popd = {str(p["t"]): p["v"] for p in pop}
gdpd = {str(p["t"]): p["v"] / 1e6 for p in gdp if p.get("v") is not None}
common = sorted(set(cpi) & set(popd) & set(gdpd))
base = common[-1] if common else None
if base:   # rebase CPI so the latest common year = 100
    b = cpi[base]
    cpi = {y: round(v / b * 100, 4) for y, v in cpi.items()}
doc = {"meta": {"tab": "_basis", "generated": now_sgt(), "country": "cn",
                "note": "CPI index chained from World Bank FP.CPI.TOTL.ZG (NBS CPI, annual % change) and rebased; "
                        "population SP.POP.TOTL; nominal GDP NY.GDP.MKTP.CN converted to CN¥ million."},
       "cpi": cpi, "pop": popd, "resident_pop": popd, "gdp": gdpd,
       "base_year": base, "latest_common_year": base}
os.makedirs(WEB, exist_ok=True)
with open(os.path.join(WEB, "_basis.json"), "w") as f:
    json.dump(doc, f)
print(f"  web/data/cn/_basis.json  base={base}  cpi={len(cpi)}y pop={len(popd)}y gdp={len(gdpd)}y")
ckpt_mark("build_basis", ok=bool(base), rows=len(common))
