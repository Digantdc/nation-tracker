"""China lane A -- national macro time series, 1960 -> latest.

CROSS-PUBLISHER NOTE (rule 1 of docs/cn/CN_BRIEF.md): every figure here is a **World Bank
republication of Chinese official statistics**. The World Bank World Development Indicators
compile China's national accounts, population, fiscal and price series from the National
Bureau of Statistics of China (NBS) -- plus NBS data routed through the UN Statistics
Division, IMF GFS/IFS and the UN Population Division -- and restate them on common
international definitions. They are used here only because the NBS's own machine-readable
portal (data.stats.gov.cn) answers 403 from this network (see docs/cn/SOURCES_MACRO.md,
NOT AVAILABLE). Where NBS's own published numbers are landed directly they live in
`cn_communique` (annual Statistical Communique) and `cn_provinces` (Statistical Yearbook);
nothing here overwrites or "corrects" those.

Endpoint: https://api.worldbank.org/v2/country/CHN/indicator/<ID>?format=json&per_page=20000
Output  : {indicator_id: {"label", "unit", "source", "points": [{"t": "2023", "v": ...}, ...]}}
          -- null observations dropped, points sorted ascending by year.

Peer set: the Home tab will later want the same indicators for a peer basket (IND, USA, JPN,
KOR, VNM, IDN, BRA, DEU ...). Deliberately NOT fetched yet -- this slug stays CHN-only so the
peer pull can be added as its own slug without re-shaping this one. See PEERS_DEFERRED below.
"""
import sys, os, json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt, num                        # noqa: E402
from cn_lib import src                                                             # noqa: E402

API = "https://api.worldbank.org/v2"
COUNTRY = "CHN"

# Indicator -> fallback unit, used only when the WDI indicator name carries no parenthetical.
INDICATORS = [
    # --- population & demography
    ("SP.POP.TOTL",        "persons"),
    ("SP.POP.GROW",        "annual %"),
    ("SP.URB.TOTL.IN.ZS",  "% of total population"),
    ("SP.DYN.CBRT.IN",     "per 1,000 people"),
    ("SP.DYN.CDRT.IN",     "per 1,000 people"),
    ("SP.DYN.TFRT.IN",     "births per woman"),
    ("SP.DYN.LE00.IN",     "years"),
    ("SP.POP.65UP.TO.ZS",  "% of total population"),
    ("SP.POP.0014.TO.ZS",  "% of total population"),
    ("SP.POP.1564.TO.ZS",  "% of total population"),
    # --- output & income
    ("NY.GDP.MKTP.CN",     "current LCU (yuan)"),
    ("NY.GDP.MKTP.CD",     "current US$"),
    ("NY.GDP.MKTP.KD.ZG",  "annual %"),
    ("NY.GDP.PCAP.CN",     "current LCU (yuan)"),
    ("NY.GDP.PCAP.CD",     "current US$"),
    ("NY.GDP.PCAP.PP.CD",  "current international $"),
    # --- structure of output
    ("NV.AGR.TOTL.ZS",     "% of GDP"),
    ("NV.IND.TOTL.ZS",     "% of GDP"),
    ("NV.SRV.TOTL.ZS",     "% of GDP"),
    # --- demand side / external
    ("NE.EXP.GNFS.ZS",     "% of GDP"),
    ("NE.IMP.GNFS.ZS",     "% of GDP"),
    ("NE.GDI.TOTL.ZS",     "% of GDP"),
    ("NY.GNS.ICTR.ZS",     "% of GDP"),
    # --- prices & public finance
    ("FP.CPI.TOTL.ZG",     "annual %"),
    ("GC.REV.XGRT.GD.ZS",  "% of GDP"),
    ("GC.XPN.TOTL.GD.ZS",  "% of GDP"),
    ("GC.DOD.TOTL.GD.ZS",  "% of GDP"),
    ("GC.TAX.TOTL.GD.ZS",  "% of GDP"),
    # --- labour, human capital
    ("SL.UEM.TOTL.ZS",     "% of total labor force"),
    ("SE.ADT.LITR.ZS",     "% of people ages 15 and above"),
    ("SE.XPD.TOTL.GD.ZS",  "% of GDP"),
    ("SH.XPD.CHEX.GD.ZS",  "% of GDP"),
    ("MS.MIL.XPND.GD.ZS",  "% of GDP"),
    # --- capital flows, reserves, FX, emissions
    ("BX.KLT.DINV.CD.WD",  "current US$ (BoP)"),
    ("FI.RES.TOTL.CD",     "current US$"),
    ("BN.CAB.XOKA.GD.ZS",  "% of GDP"),
    ("PA.NUS.FCRF",        "LCU per US$, period average"),
    ("EN.GHG.CO2.PC.CE.AR5", "t CO2e per capita"),
]

PEERS_DEFERRED = ["IND", "USA", "JPN", "KOR", "VNM", "IDN", "BRA", "DEU", "RUS", "MEX"]

WB_NOTE = ("World Bank World Development Indicators, republishing China's official statistics "
           "(National Bureau of Statistics of China, routed via UNSD/IMF/UN Population Division and "
           "restated on international definitions). Used because data.stats.gov.cn -- the NBS's own "
           "machine-readable portal -- returns HTTP 403 (WAF UrlACL) from this network. Labelled "
           "republication, not a primary NBS release.")


def _unit_from_name(name: str, fallback: str) -> str:
    """'GDP (current US$)' -> 'current US$'; 'Population, total' -> fallback."""
    if name and name.rstrip().endswith(")") and "(" in name:
        cand = name.rstrip()[name.rstrip().rindex("(") + 1:-1].strip()
        if cand:
            return cand
    return fallback


def _series(ind: str):
    """Return (label, points) or (None, None) if the WDI has no such indicator (404 / error msg)."""
    url = f"{API}/country/{COUNTRY}/indicator/{ind}?format=json&per_page=20000"
    try:
        body = fetch(url, headers={"Accept": "application/json"}, verbose=False)
    except Exception as e:                                                     # noqa: BLE001
        print(f"    {ind:24s} SKIP (fetch failed: {str(e)[:70]})")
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
    rows = js[1]
    label = ""
    pts = []
    for r in rows:
        label = label or ((r.get("indicator") or {}).get("value") or "")
        v = r.get("value")
        if v is None:                                       # drop null observations
            continue
        v = num(v)
        if v is None:
            continue
        pts.append({"t": str(r.get("date")), "v": v})
    pts.sort(key=lambda d: d["t"])
    return label, pts


def main():
    print(f"  cn_macro: World Bank WDI for {COUNTRY}, {len(INDICATORS)} indicators ...")
    out, skipped, total = {}, {}, 0
    for ind, fb_unit in INDICATORS:
        label, pts = _series(ind)
        if label is None:
            skipped[ind] = "indicator not served for CHN (404 / error payload)"
            continue
        if not pts:
            skipped[ind] = "WDI serves the indicator for CHN but every observation is null"
            print(f"    {ind:24s} SKIP (all observations null)")
            continue
        out[ind] = {"label": label,
                    "unit": _unit_from_name(label, fb_unit),
                    "source": "World Bank WDI (republished NBS China data)",
                    "points": pts}
        total += len(pts)
        print(f"    {ind:24s} {len(pts):3d} pts  {pts[0]['t']}-{pts[-1]['t']}  {label[:52]}")

    notes = [WB_NOTE,
             f"Indicators requested: {len(INDICATORS)}; landed: {len(out)}; skipped: "
             + ("; ".join(f"{k} - {v}" for k, v in skipped.items()) if skipped else "none") + ".",
             "Null observations dropped; points sorted ascending by year; year is the 't' key.",
             f"Peer basket deliberately NOT fetched yet (CHN only). Planned peers for the Home tab: "
             f"{', '.join(PEERS_DEFERRED)}.",
             "Units are taken from the WDI indicator name's trailing parenthetical where present, "
             "else from an explicit per-indicator fallback in this file."]
    save_raw("cn_macro", out,
             sources=[src(f"{ind} - {out[ind]['label']}",
                          f"{API}/country/{COUNTRY}/indicator/{ind}?format=json&per_page=20000",
                          "World Bank World Development Indicators (republishing NBS China)",
                          retrieved=now_sgt(), method="json-api",
                          note="Labelled republication of NBS data, not a primary NBS release.")
                      for ind in out],
             notes=notes)
    yrs = [p["t"] for s in out.values() for p in s["points"]]
    print(f"  cn_macro: {len(out)}/{len(INDICATORS)} indicators, {total} points, "
          f"{min(yrs) if yrs else '-'}-{max(yrs) if yrs else '-'}; skipped {list(skipped) or 'none'}")
    ckpt_mark("cn_macro", ok=len(out) > 0, rows=total,
              note=f"{len(out)} indicators; skipped {len(skipped)}")


if __name__ == "__main__":
    main()
