"""Provinces tab (China) -- every province-level unit side by side, plus the metrics/areas payload
web/map_cn.js colours the map with. Inputs: cn_provinces (yearbook tables: 2013 machine-readable,
2023 transcribed), cn_ethnic_2010 / cn_ethnic_2020 (minority share), cn_literacy (if landed)."""
import sys, os, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import sources, notes, raw_data, yi_to_m, wan_to_people
from cn_lib import prov_en, MAINLAND, PROVINCES, BY_SHORT
from common import write_web, ckpt_mark
import blocks as B

PV = raw_data("cn_provinces", {}) or {}
years = PV.get("years") or {}
yrs = sorted(y for y in years if str(y).isdigit())
YL = yrs[-1] if yrs else None                      # latest provincial vintage (2023 transcribed, if landed)
Y0 = yrs[0] if len(yrs) > 1 else None
E10 = raw_data("cn_ethnic_2010", {}) or {}
E20 = raw_data("cn_ethnic_2020", {}) or {}
LIT = raw_data("cn_literacy", {}) or {}
pct = lambda a, b: (a / b * 100) if a and b else None

areas = {k: {"name_zh": BY_SHORT[k][1], "name_en": prov_en(k), "type": BY_SHORT[k][4]} for k in MAINLAND}
metrics = []
def put(key, label, unit, values):
    n = 0
    for k, v in values.items():
        if k in areas and v is not None: areas[k][key] = round(v, 2) if isinstance(v, float) else v; n += 1
    if n: metrics.append({"key": key, "label": label, "unit": unit})
    return n

# ---- yearbook vintages
def vint(y, field):
    return {k: (years.get(y, {}).get(k) or {}).get(field) for k in MAINLAND}
if YL:
    put("pop", f"Population {YL}", "people", {k: wan_to_people(v) for k, v in vint(YL, "pop_10k").items()})
    put("urban_pct", f"Urban share {YL}", "%", vint(YL, "urban_pct"))
    put("grp", f"Gross regional product {YL}", "CN¥m", {k: yi_to_m(v) for k, v in vint(YL, "grp_100m").items()})
    put("grp_pc", f"GRP per head {YL}", "CN¥", vint(YL, "grp_pc_yuan"))
    put("fiscal_rev", f"Budget revenue {YL}", "CN¥m", {k: yi_to_m(v) for k, v in vint(YL, "fiscal_rev_100m").items()})
    put("fiscal_exp", f"Budget expenditure {YL}", "CN¥m", {k: yi_to_m(v) for k, v in vint(YL, "fiscal_exp_100m").items()})
    def first_year(field):          # earliest vintage where most provinces carry the field
        for y in yrs:
            if sum(1 for k in MAINLAND if (years[y].get(k) or {}).get(field) is not None) >= 25: return y
        return None
    def change(field, y0, y1, key, label):
        if not y0 or y0 == y1: return
        a, b = vint(y0, field), vint(y1, field)
        put(key, f"{label} {y0}→{y1}", "%", {k: pct(b[k] - a[k], a[k]) if a.get(k) and b.get(k) else None for k in MAINLAND})
    PY0, GY0, UY0 = first_year("pop_10k"), first_year("grp_100m"), first_year("urban_pct")
    change("pop_10k", PY0, YL, "pop_chg", "Population change")
    recent = next((y for y in yrs if int(y) >= int(YL) - 9 and y != YL), None)
    if recent and recent != PY0: change("pop_10k", recent, YL, "pop_chg_recent", "Population change")
    change("grp_100m", GY0, YL, "grp_chg", "GRP change, nominal,")
    if UY0: 
        a, b = vint(UY0, "urban_pct"), vint(YL, "urban_pct")
        put("urban_chg", f"Urban share change {UY0}→{YL}", "pp", {k: (b[k] - a[k]) if a.get(k) is not None and b.get(k) is not None else None for k in MAINLAND})
    fr, fe = vint(YL, "fiscal_rev_100m"), vint(YL, "fiscal_exp_100m")
    put("fiscal_cover", f"Budget revenue as % of expenditure {YL}", "%", {k: pct(fr[k], fe[k]) for k in MAINLAND})

# ---- ethnicity (2010 tabulation; 2020 transcription if it carries provinces)
RECOG = ({r["ethnic_zh"] for r in E20.get("national_ethnic", []) if r.get("recognised_nationality")} |
         {r["zh"] for r in E10.get("ethnic_register", []) if r.get("recognised_nationality")})
prov = collections.defaultdict(dict)
for r in E10.get("region_ethnic_sex", []):
    if r["residence"] == "total" and r["region_key"] != "全国": prov[r["region_key"]][r["ethnic_zh"]] = r
mshare = {}
for k, d in prov.items():
    t = d.get("合计", {}).get("total"); m = sum((r.get("total") or 0) for z, r in d.items() if z in RECOG and z != "汉族")
    if t: mshare[k] = pct(m, t)
put("minority_pct_2010", "Ethnic minority share, Census 2010", "%", mshare)
if E10:
    put("pop_2010", "Population, Census 2010", "people", {k: d.get("合计", {}).get("total") for k, d in prov.items()})
p20 = collections.defaultdict(dict)
for r in E20.get("region_ethnic", []):
    if r.get("region_key") != "全国": p20[r["region_key"]][r["ethnic_zh"]] = r.get("total")
m20 = {k: pct(sum((v or 0) for z, v in d.items() if z in RECOG and z != "汉族"), d.get("合计") or d.get("总计")) for k, d in p20.items()
       if (d.get("合计") or d.get("总计"))}
put("minority_pct_2020", "Ethnic minority share, Census 2020 (transcribed)", "%", m20)
if m20 and mshare:
    put("minority_chg", "Minority share change 2010→2020", "pp", {k: m20[k] - mshare[k] for k in m20 if k in mshare})
AA = raw_data("cn_autonomous_areas", {}) or {}
cbp = AA.get("counts_by_province") or {}
if isinstance(cbp, dict) and cbp:
    put("autonomous_areas", "Ethnic autonomous areas (count)", "areas", {k: (v.get("total") if isinstance(v, dict) else v) for k, v in cbp.items()})
# ---- literacy (illiteracy rate by region), if landed
from cn_lib import prov_key
_lk = lambda r: r.get("region_key") or r.get("key") or prov_key(r.get("region_zh") or r.get("name_zh") or r.get("region_en") or r.get("name_en"))
for key, lab, rows in (("illit_2020", "Illiteracy rate 15+, Census 2020 (transcribed)", LIT.get("by_region_2020") or []),
                       ("illit_2010", "Illiteracy rate 15+, Census 2010", (LIT.get("by_region_2010") or {}).get("total") or [])):
    put(key, lab, "%", {_lk(r): r.get("illiterate_pct_total") for r in rows if _lk(r) in areas})

# ---- table + ranks
cols = ["Province", "Type"] + [m["label"] for m in metrics]
rows = [[areas[k]["name_en"], areas[k]["type"]] + [areas[k].get(m["key"]) for m in metrics] for k in MAINLAND]
fmt = ["s", "s"] + [("int" if m["unit"] in ("people", "CN¥", "CN¥m") else "d1") for m in metrics]
def rank(key, title, unit, top=None, reverse=False):
    items = sorted([{"name": areas[k]["name_en"], "value": areas[k].get(key)} for k in MAINLAND if areas[k].get(key) is not None],
                   key=lambda i: i["value"], reverse=not reverse)
    return B.rank(title, items[:top] if top else items, unit=unit, width="g2", height=None if top else 560)
have = {m["key"] for m in metrics}
lead = []
if "pop" in have:
    big = max(MAINLAND, key=lambda k: areas[k].get("pop") or 0); rich = max(MAINLAND, key=lambda k: areas[k].get("grp_pc") or 0)
    poor = min([k for k in MAINLAND if areas[k].get("grp_pc")], key=lambda k: areas[k]["grp_pc"])
    lead.append(f"<b>{areas[big]['name_en']}</b> is the most populous province ({areas[big]['pop']/1e6:.0f}m, {YL}); "
                f"output per head runs from <b>CN¥{areas[rich]['grp_pc']:,.0f}</b> in {areas[rich]['name_en']} to "
                f"<b>CN¥{areas[poor]['grp_pc']:,.0f}</b> in {areas[poor]['name_en']}, a <b>{areas[rich]['grp_pc']/areas[poor]['grp_pc']:.1f}×</b> spread.")
if "fiscal_cover" in have:
    worst = sorted([k for k in MAINLAND if areas[k].get("fiscal_cover")], key=lambda k: areas[k]["fiscal_cover"])[:3]
    lead.append(f"Provincial budgets cover only part of their spending from their own revenue — as little as "
                f"<b>{areas[worst[0]]['fiscal_cover']:.0f}%</b> in {areas[worst[0]]['name_en']}, {areas[worst[1]]['fiscal_cover']:.0f}% in "
                f"{areas[worst[1]]['name_en']} and {areas[worst[2]]['fiscal_cover']:.0f}% in {areas[worst[2]]['name_en']}; the rest is central transfers.")
if mshare:
    top = sorted(mshare, key=lambda k: -mshare[k])[:3]
    lead.append(f"Ethnic minorities are <b>{mshare[top[0]]:.0f}%</b> of {areas[top[0]]['name_en']}, {mshare[top[1]]:.0f}% of "
                f"{areas[top[1]]['name_en']} and {mshare[top[2]]:.0f}% of {areas[top[2]]['name_en']} (2010 census).")
bl = [B.verdict("Thirty-one Chinas", " ".join(lead) or "Provincial tables not built yet — run the province fetchers."),
      B.kpis([B.kpi("Province-level units", "31", asof="mainland; HK, Macao, Taiwan outside NBS statistics"),
              B.kpi("Autonomous regions", "5", asof="Inner Mongolia, Guangxi, Tibet, Ningxia, Xinjiang"),
              B.kpi("Municipalities", "4", asof="Beijing, Tianjin, Shanghai, Chongqing")] +
             ([B.kpi("Most populous", areas[big]["name_en"], asof=f"{areas[big]['pop']/1e6:.0f}m, {YL}"),
               B.kpi("Richest per head", areas[rich]["name_en"], asof=f"CN¥{areas[rich]['grp_pc']:,.0f}, {YL}")] if "pop" in have else [])),
      B.section("Every province, side by side", "Colour the map with any of these on the Map tab. Yearbook figures are NBS "
                                                  "(the 2023 vintage transcribed from the published image tables, the 2013 vintage "
                                                  "from HTML tables); minority shares from the census tabulations.")]
if "pop" in have: bl += [rank("pop", f"Population, {YL}", "people"), rank("grp_pc", f"Output per head, {YL}", "CN¥")]
if "fiscal_cover" in have: bl.append(rank("fiscal_cover", f"Own revenue as a share of budget spending, {YL}", "%", reverse=True))
if "urban_pct" in have: bl.append(rank("urban_pct", f"Urban share, {YL}", "%"))
if mshare: bl.append(rank("minority_pct_2010", "Ethnic minority share, 2010", "%"))
if YL and len(yrs) > 5:
    big = sorted([k for k in MAINLAND if areas[k].get("pop")], key=lambda k: -areas[k]["pop"])[:8]
    bl += [B.section("Two decades by province", "Year-end population from the yearbook panels: 2000–2011 from HTML tables, "
                                                  "2014–2023 transcribed from the 2024 edition's image tables; 2012–2013 are not "
                                                  "machine-readable anywhere reachable and are left blank."),
           B.line("Population of the eight largest provinces", yrs,
                  [B.s(areas[k]["name_en"], [wan_to_people((years[y].get(k) or {}).get("pop_10k")) for y in yrs]) for k in big],
                  unit="people", width="g2", height=320, zero=False)]
    if "urban_chg" in have or any("urban_chg" == m["key"] for m in metrics):
        bl.append(rank("urban_chg", f"Urbanisation gain since {UY0}", "pp"))
susp = PV.get("suspect") or []
bl.append(B.table("Provinces", cols, rows, fmt=fmt, width="g1",
                  foot="Sortable. CN¥m = million yuan (NBS 亿元 × 100); population = NBS 万人 × 10,000."
                       + (f" Flagged by the reconciliation as implausible against the earlier vintage: {', '.join(str(x) for x in susp)[:200]}." if susp else "")))
write_web("provinces", extra={"blocks": bl, "metrics": metrics, "areas": areas},
          coverage={"start": Y0 or "2010", "end": YL or "2010"},
          sources=sources("cn_provinces", "cn_ethnic_2010", "cn_ethnic_2020", "cn_literacy", "cn_autonomous_areas"),
          notes=["Map boundaries are Alibaba DataV GeoAtlas geometry (not an official publication); statistics are NBS."] + notes("cn_provinces")[:2])
print(f"  provinces: {len(metrics)} map metrics {[m['key'] for m in metrics]}")
ckpt_mark("build_provinces", rows=len(metrics))
