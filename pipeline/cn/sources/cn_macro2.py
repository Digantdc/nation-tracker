"""China lane G -- second World Bank batch for CHN, feeding the social / infrastructure tabs.

Same publisher, same caveat and the SAME OUTPUT SHAPE as `cn_macro` (see that file's header):
every figure is a **World Bank republication of Chinese official statistics** -- NBS data routed
through UNSD / WHO / UNESCO-UIS / IEA / IRENA / FAO / ICAO / WIPO and restated on international
definitions -- used because the NBS's own machine-readable portal (data.stats.gov.cn) answers 403
from this network. It never overwrites or "corrects" a directly-landed NBS figure (`cn_communique`,
`cn_provinces`, the census lanes).

`cn_macro` deliberately stopped at the headline national-accounts / population / fiscal block so the
social tabs could be added without re-shaping it. This is that addition: health, education, science,
energy, environment, agriculture, water, transport, communications, inequality, labour structure and
demand composition -- the indicator families the Health / Education / Income / Transport / Port &
Air / Resilience tabs need.

Endpoint: https://api.worldbank.org/v2/country/CHN/indicator/<ID>?format=json&per_page=20000
Output  : {indicator_id: {"label", "unit", "source", "points": [{"t": "2023", "v": ...}, ...]}}
"""
import sys, os, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt, num                        # noqa: E402
from cn_lib import src                                                             # noqa: E402

API = "https://api.worldbank.org/v2"
COUNTRY = "CHN"

# (indicator, fallback unit, tab family). Fallback unit is used only when the WDI indicator name
# carries no trailing parenthetical.
INDICATORS = [
    # --- health system
    ("SH.MED.BEDS.ZS",       "per 1,000 people",          "Health"),
    ("SH.MED.PHYS.ZS",       "per 1,000 people",          "Health"),
    ("SH.MED.NUMW.P3",       "per 1,000 people",          "Health"),
    ("SP.DYN.IMRT.IN",       "per 1,000 live births",     "Health"),
    ("SH.DYN.MORT",          "per 1,000 live births",     "Health"),
    ("SH.DYN.NMRT",          "per 1,000 live births",     "Health"),
    ("SH.XPD.OOPC.CH.ZS",    "% of current health expenditure", "Health"),
    ("SH.XPD.GHED.GD.ZS",    "% of GDP",                  "Health"),
    ("SH.XPD.CHEX.PC.CD",    "current US$ per capita",    "Health"),
    ("SP.DYN.LE00.MA.IN",    "years",                     "Health"),
    ("SP.DYN.LE00.FE.IN",    "years",                     "Health"),
    # --- education
    ("SE.PRM.ENRR",          "% gross",                   "Education"),
    ("SE.SEC.ENRR",          "% gross",                   "Education"),
    ("SE.TER.ENRR",          "% gross",                   "Education"),
    ("SE.PRE.ENRR",          "% gross",                   "Education"),
    ("SE.SCH.LIFE",          "years",                     "Education"),
    ("SE.PRM.CMPT.ZS",       "% of relevant age group",   "Education"),
    ("SE.XPD.TOTL.GB.ZS",    "% of government expenditure", "Education"),
    ("SE.XPD.PRIM.PC.ZS",    "% of GDP per capita",       "Education"),
    ("SE.XPD.TERT.PC.ZS",    "% of GDP per capita",       "Education"),
    # --- science & innovation
    ("GB.XPD.RSDV.GD.ZS",    "% of GDP",                  "Science"),
    ("SP.POP.SCIE.RD.P6",    "per million people",        "Science"),
    ("IP.PAT.RESD",          "applications",              "Science"),
    # --- energy
    ("EG.USE.PCAP.KG.OE",    "kg of oil equivalent per capita", "Energy"),
    ("EG.USE.COMM.FO.ZS",    "% of total",                "Energy"),
    ("EG.FEC.RNEW.ZS",       "% of total final energy consumption", "Energy"),
    ("EG.ELC.ACCS.ZS",       "% of population",           "Energy"),
    ("EG.ELC.COAL.ZS",       "% of total",                "Energy"),
    ("EG.IMP.CONS.ZS",       "% of energy use",           "Energy"),
    # --- environment
    ("EN.ATM.PM25.MC.M3",    "micrograms per cubic metre", "Environment"),
    # --- food & land
    ("AG.PRD.FOOD.XD",       "index, 2014-2016 = 100",    "Resilience"),
    ("AG.LND.ARBL.HA.PC",    "hectares per person",       "Resilience"),
    ("AG.PRD.CREL.MT",       "metric tons",               "Resilience"),
    # --- water
    ("ER.H2O.FWTL.ZS",       "% of internal resources",   "Resilience"),
    ("ER.H2O.INTR.PC",       "cubic metres per capita",   "Resilience"),
    # --- transport, port & air
    ("IS.RRS.TOTL.KM",       "km",                        "Transport"),
    ("IS.AIR.PSGR",          "passengers carried",        "Port & Air"),
    ("IS.AIR.GOOD.MT.K1",    "million ton-km",            "Port & Air"),
    ("IS.SHP.GOOD.TU",       "TEU: 20 foot equivalent units", "Port & Air"),
    # --- communications
    ("IT.NET.USER.ZS",       "% of population",           "Communications"),
    ("IT.CEL.SETS.P2",       "per 100 people",            "Communications"),
    # --- income distribution
    ("SI.POV.GINI",          "Gini index",                "Income"),
    ("SI.DST.10TH.10",       "% of income held",          "Income"),
    ("SI.DST.FRST.10",       "% of income held",          "Income"),
    # --- labour structure
    ("SL.TLF.CACT.ZS",       "% of population ages 15+",  "Income"),
    ("SL.AGR.EMPL.ZS",       "% of total employment",     "Income"),
    ("SL.IND.EMPL.ZS",       "% of total employment",     "Income"),
    ("SL.SRV.EMPL.ZS",       "% of total employment",     "Income"),
    # --- demand composition & trade structure
    ("NE.CON.GOVT.ZS",       "% of GDP",                  "Economy"),
    ("NE.CON.PRVT.ZS",       "% of GDP",                  "Economy"),
    ("NV.IND.MANF.ZS",       "% of GDP",                  "Economy"),
    ("TX.VAL.TECH.MF.ZS",    "% of manufactured exports", "Economy"),
    ("TM.VAL.FUEL.ZS.UN",    "% of merchandise imports",  "Resilience"),
    ("BM.GSR.ROYL.CD",       "current US$ (BoP)",         "Science"),
    # --- urbanisation
    ("SP.URB.GROW",          "annual %",                  "People"),
]

WB_NOTE = ("World Bank World Development Indicators, republishing China's official statistics "
           "(National Bureau of Statistics of China, routed via UNSD / WHO / UNESCO Institute for "
           "Statistics / IEA / IRENA / FAO / ICAO / WIPO and restated on international definitions). "
           "Used because data.stats.gov.cn -- the NBS's own machine-readable portal -- returns HTTP "
           "403 (WAF UrlACL) from this network (docs/cn/SOURCES_MACRO.md, NOT AVAILABLE). Labelled "
           "republication, not a primary NBS release; it never overwrites a directly-landed NBS "
           "figure. Several of these families (health workforce, school enrolment, energy balances, "
           "patent counts) are compiled by the specialised agency named in the indicator's own WDI "
           "source note rather than by the World Bank itself, and lag by two to five years.")


def _unit_from_name(name: str, fallback: str) -> str:
    """'Hospital beds (per 1,000 people)' -> 'per 1,000 people'; no parenthetical -> fallback."""
    if name and name.rstrip().endswith(")") and "(" in name:
        cand = name.rstrip()[name.rstrip().rindex("(") + 1:-1].strip()
        if cand:
            return cand
    return fallback


def _series(ind: str):
    """(label, points) for CHN, or (None, None) if the WDI serves no such indicator."""
    url = f"{API}/country/{COUNTRY}/indicator/{ind}?format=json&per_page=20000"
    try:
        body = fetch(url, headers={"Accept": "application/json"}, verbose=False)
    except Exception as e:                                                     # noqa: BLE001
        print(f"    {ind:24s} SKIP (fetch failed: {str(e)[:60]})")
        return None, None
    try:
        js = json.loads(body.decode("utf8", "replace"))
    except Exception:                                                          # noqa: BLE001
        print(f"    {ind:24s} SKIP (non-JSON response)")
        return None, None
    if not isinstance(js, list) or len(js) < 2 or not isinstance(js[1], list):
        msg = ""
        if isinstance(js, list) and js and isinstance(js[0], dict):
            msg = str((js[0].get("message") or [{}])[0].get("key", ""))
        print(f"    {ind:24s} SKIP (no series: {msg or 'empty payload'})")
        return None, None
    label, pts = "", []
    for r in js[1]:
        label = label or ((r.get("indicator") or {}).get("value") or "")
        v = num(r.get("value"))
        if v is None:                               # null observation -- dropped, never invented
            continue
        pts.append({"t": str(r.get("date")), "v": v})
    pts.sort(key=lambda d: d["t"])
    return label, pts


def main():
    print(f"  cn_macro2: World Bank WDI for {COUNTRY}, {len(INDICATORS)} social/infra indicators ...")
    out, skipped, families, total = {}, {}, {}, 0
    for ind, fb_unit, fam in INDICATORS:
        label, pts = _series(ind)
        if label is None:
            skipped[ind] = "indicator not served for CHN (404 / error payload)"
            continue
        if not pts:
            skipped[ind] = "WDI serves the indicator for CHN but every observation is null"
            print(f"    {ind:24s} SKIP (all observations null)")
            continue
        out[ind] = {"label": label, "unit": _unit_from_name(label, fb_unit),
                    "family": fam, "source": "World Bank WDI (republished NBS China data)",
                    "points": pts}
        families.setdefault(fam, []).append(ind)
        total += len(pts)
        print(f"    {ind:24s} {len(pts):3d} pts  {pts[0]['t']}-{pts[-1]['t']}  {fam:14s} {label[:44]}")

    stale = sorted(((out[i]["points"][-1]["t"], i) for i in out), key=lambda kv: kv[0])[:8]
    notes = [WB_NOTE,
             f"Indicators requested: {len(INDICATORS)}; landed: {len(out)}; skipped: "
             + ("; ".join(f"{k} - {v}" for k, v in skipped.items()) if skipped else "none") + ".",
             "Null observations dropped; points sorted ascending by year; year is the 't' key. "
             "Each series carries a `family` naming the tab it was fetched for.",
             "Companion to cn_macro (headline national accounts / population / fiscal). Same shape, "
             "same publisher, same labelled-republication caveat; the two files do not overlap except "
             "on GB.XPD.RSDV.GD.ZS-adjacent concepts, and neither is authoritative over the NBS "
             "communique figures landed by cn_communique.",
             "Staleness matters on this batch far more than on cn_macro -- the agency-compiled "
             "families lag. Oldest last-observations landed: "
             + ", ".join(f"{i} ends {t}" for t, i in stale) + "."]
    save_raw("cn_macro2", out,
             sources=[src(f"{ind} - {out[ind]['label']}",
                          f"{API}/country/{COUNTRY}/indicator/{ind}?format=json&per_page=20000",
                          "World Bank World Development Indicators (republishing NBS China)",
                          retrieved=now_sgt(), method="json-api",
                          note="Labelled republication of NBS data, not a primary NBS release.")
                      for ind in out],
             notes=notes)
    yrs = [p["t"] for s in out.values() for p in s["points"]]
    print(f"  cn_macro2: {len(out)}/{len(INDICATORS)} indicators, {total} points, "
          f"{min(yrs) if yrs else '-'}-{max(yrs) if yrs else '-'}; "
          f"families {', '.join(f'{k}:{len(v)}' for k, v in sorted(families.items()))}; "
          f"skipped {list(skipped) or 'none'}")
    ckpt_mark("cn_macro2", ok=len(out) > 0, rows=total,
              note=f"{len(out)} indicators; skipped {len(skipped)}")


if __name__ == "__main__":
    main()
