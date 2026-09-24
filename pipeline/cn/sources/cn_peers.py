"""China lane G -- peer basket, China against ten comparator sovereigns on one definition.

LABELLED INTERNATIONAL COMPARISON, **NOT CHINESE OFFICIAL DATA** (rule 1 of docs/cn/CN_BRIEF.md).
Every number in this file is a World Bank World Development Indicators estimate, restated on a
common cross-country definition. That restatement is the entire point -- China's NBS, India's MoSPI
and the US BEA do not define "government expenditure" or "trade" the same way, and a comparison
across eleven national definitions is not a comparison at all. It is also exactly why these figures
will NOT tie to the NBS communique numbers landed by `cn_communique`, or to the SAFE balance-of-
payments figures landed by `cn_external`. Nothing here may be used to overwrite or "correct" a
Chinese official figure landed by another lane; treat it strictly as a labelled peer cross-check.

Shape deliberately MIRRORS the Singapore peer lane (pipeline/sources/peer_util.build_payload), so
pipeline/build/build_peers.py logic can be reused verbatim against this one slug:
    {"series": {indicator: {ISO3: [{"t": "2015", "v": ...}, ...]}},
     "indicator_names": {indicator: official WB name},
     "unit":            {indicator: unit string},
     "latest_year":     {indicator: {ISO3: last year with an observation}},
     "country_names":   {ISO3: WB short name},
     "shape": "..."}
The Singapore lane splits the same payload across five slugs (peer_economy / peer_external /
peer_fiscal / peer_social / peer_state) plus a peer_meta index; China needs one basket, not five
files, so the indicator groups are kept as `groups` metadata inside the single slug instead.

Endpoint (multi-country form): https://api.worldbank.org/v2/country/CHN;IND;USA;.../indicator/<ID>
"""
import sys, os, json, re

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, now_sgt, num                        # noqa: E402
from cn_lib import src                                                             # noqa: E402

API = "https://api.worldbank.org/v2"

# The basket per the Lane G task. ISO3 -> World Bank official short name.
PEERS = {
    "CHN": "China",
    "IND": "India",
    "USA": "United States",
    "JPN": "Japan",
    "KOR": "Korea, Rep.",
    "DEU": "Germany",
    "BRA": "Brazil",
    "IDN": "Indonesia",
    "VNM": "Viet Nam",
    "RUS": "Russian Federation",
    "SGP": "Singapore",
}
CODES = ";".join(PEERS)

# Latest 20 years. WB `date=` is inclusive on both ends.
Y0, Y1 = 2006, 2026

# Indicator groups. The first five groups are EXACTLY the indicator sets the Singapore peers tab
# uses (read off pipeline/sources/peer_economy|external|fiscal|social|state.py, 2026-09-18) so the
# two countries' peer tabs answer the same questions; "Lane G additions" are the extra series the
# China task asks for on top.
GROUPS = [
    ("Economy", [                       # = peer_economy.py
        "NY.GDP.MKTP.CD", "NY.GDP.MKTP.PP.CD", "NY.GDP.PCAP.CD", "NY.GDP.PCAP.PP.CD",
        "NY.GDP.MKTP.KD.ZG", "SL.GDP.PCAP.EM.KD", "NE.GDI.FTOT.ZS", "FP.CPI.TOTL.ZG"]),
    ("Openness", [                      # = peer_external.py
        "NE.TRD.GNFS.ZS", "NE.EXP.GNFS.ZS", "NE.IMP.GNFS.ZS", "BN.CAB.XOKA.GD.ZS",
        "BX.KLT.DINV.WD.GD.ZS", "FI.RES.TOTL.MO"]),
    ("The state", [                     # = peer_fiscal.py
        "GC.REV.XGRT.GD.ZS", "GC.XPN.TOTL.GD.ZS", "GC.TAX.TOTL.GD.ZS", "GC.NLD.TOTL.GD.ZS",
        "GC.DOD.TOTL.GD.ZS"]),
    ("Society", [                       # = peer_social.py
        "SP.POP.TOTL", "EN.POP.DNST", "SP.DYN.LE00.IN", "SP.DYN.TFRT.IN", "SP.POP.DPND.OL",
        "SP.URB.TOTL.IN.ZS", "SI.POV.GINI"]),
    ("What the state buys", [           # = peer_state.py
        "SE.XPD.TOTL.GD.ZS", "SH.XPD.CHEX.GD.ZS", "MS.MIL.XPND.GD.ZS", "GB.XPD.RSDV.GD.ZS",
        "SP.POP.SCIE.RD.P6"]),
    ("Lane G additions", [              # asked for by the China task on top of the SG set
        "SL.UEM.TOTL.ZS",               # unemployment
        "FI.RES.TOTL.CD",               # reserves, US$ level (SG lane carries months-of-imports only)
        "BN.CAB.XOKA.CD",               # current account, US$ level
        "SH.XPD.GHED.GD.ZS",            # government health spend (SG lane carries total only)
        "SE.XPD.TOTL.GB.ZS",            # education as a share of government spend
        "IT.NET.USER.ZS",               # internet users
        "EN.GHG.CO2.PC.CE.AR5",         # CO2 per head
        "SP.POP.65UP.TO.ZS",            # ageing, the peer-visible side of China's demography
        "NV.IND.MANF.ZS",               # manufacturing share -- the whole China argument
        "GC.DOD.TOTL.CN"]),             # gross central government debt, LCU level
]
INDICATORS = [c for _, codes in GROUPS for c in codes]

WB_NOTE = (
    "LABELLED INTERNATIONAL COMPARISON -- NOT CHINESE OFFICIAL STATISTICS. Every figure here is a "
    "World Bank World Development Indicators estimate for eleven countries, restated on one common "
    "cross-country definition. That is what makes the comparison possible and also why these numbers "
    "will not tie to China's own published statistics: the NBS Statistical Communique (landed by "
    "cn_communique), the PBOC monetary tables (cn_money) and the SAFE balance of payments "
    "(cn_external) use Chinese national definitions, fiscal conventions and vintages. Expect "
    "divergence, sometimes wide -- government expenditure is the worst offender, because the WB/IMF "
    "GFS concept of central government excludes the local-government and government-fund budgets "
    "that dominate Chinese public spending. Do NOT use this file to overwrite or correct any Chinese "
    "official figure landed by another lane."
)
TWN_NOTE = ("Taiwan is absent from this basket because the World Bank does not carry it as a "
            "reporting economy (confirmed for the Singapore lane, peer_util.PEERS). Hong Kong and "
            "Macao are carried by the WB as separate economies but are deliberately NOT in this "
            "basket: they are inside China's own province register (cn_lib.PROVINCES) and would "
            "double-count against CHN on any China-vs-peers reading.")

_UNIT_OVERRIDES = {
    "SP.POP.TOTL": "persons",
    "SI.POV.GINI": "Gini index, 0 (perfect equality) - 100 (perfect inequality)",
    "FI.RES.TOTL.MO": "months of imports",
}


def _unit_from_name(code: str, name: str) -> str:
    if code in _UNIT_OVERRIDES:
        return _UNIT_OVERRIDES[code]
    m = re.search(r"\(([^()]+)\)\s*$", name or "")
    return m.group(1) if m else ""


def _url(ind: str, page: int = 1) -> str:
    return (f"{API}/country/{CODES}/indicator/{ind}"
            f"?format=json&per_page=20000&date={Y0}:{Y1}&page={page}")


def _series(ind: str):
    """(by_iso3, official_name) for one indicator across the basket, or (None, None) if unserved."""
    out, name, page, pages = {}, None, 1, 1
    while page <= pages:
        try:
            body = fetch(_url(ind, page), headers={"Accept": "application/json"}, verbose=False)
            js = json.loads(body.decode("utf8", "replace"))
        except Exception as e:                                                     # noqa: BLE001
            print(f"    {ind:24s} SKIP (fetch/parse failed: {str(e)[:60]})")
            return None, None
        if not isinstance(js, list) or len(js) < 2 or not isinstance(js[1], list):
            msg = ""
            if isinstance(js, list) and js and isinstance(js[0], dict):
                msg = str((js[0].get("message") or [{}])[0].get("key", ""))
            print(f"    {ind:24s} SKIP (no series: {msg or 'empty payload'})")
            return None, None
        meta, rows = js[0], js[1]
        pages = meta.get("pages") or 1
        for r in (rows or []):
            v = num(r.get("value"))
            if v is None:                          # WB null = no observation; never invented
                continue
            iso3 = r.get("countryiso3code")
            if not iso3:
                continue
            name = name or (r.get("indicator") or {}).get("value") or ind
            out.setdefault(iso3, []).append({"t": str(r.get("date")), "v": v})
        page += 1
    for iso3 in out:
        out[iso3].sort(key=lambda d: d["t"])
    return out, (name or ind)


def main():
    print(f"  cn_peers: World Bank WDI, {len(INDICATORS)} indicators x {len(PEERS)} countries, "
          f"{Y0}-{Y1} ...")
    series, names, units, latest, skipped = {}, {}, {}, {}, {}
    for ind in INDICATORS:
        by_iso3, name = _series(ind)
        if by_iso3 is None:
            skipped[ind] = "indicator not served by the WDI (404 / error payload)"
            continue
        if not by_iso3:
            skipped[ind] = f"served, but every observation is null for all 11 peers over {Y0}-{Y1}"
            print(f"    {ind:24s} SKIP (all observations null)")
            continue
        series[ind] = by_iso3
        names[ind] = name
        units[ind] = _unit_from_name(ind, name)
        latest[ind] = {iso3: pts[-1]["t"] for iso3, pts in by_iso3.items() if pts}
        n_pts = sum(len(v) for v in by_iso3.values())
        missing = [c for c in PEERS if c not in by_iso3]
        print(f"    {ind:24s} {len(by_iso3):2d}/{len(PEERS)} countries, {n_pts:4d} pts"
              + (f"   missing: {','.join(missing)}" if missing else "")
              + f"   {name[:40]}")

    total = sum(len(p) for by in series.values() for p in by.values())
    # coverage audit -- which peers the WB simply does not carry, per indicator
    gaps = {ind: sorted(c for c in PEERS if c not in series[ind]) for ind in series
            if any(c not in series[ind] for c in PEERS)}
    chn_missing = sorted(ind for ind in series if "CHN" not in series[ind])

    notes = [WB_NOTE, TWN_NOTE,
             f"Basket: {', '.join(f'{k} ({v})' for k, v in PEERS.items())}.",
             f"Window {Y0}-{Y1} (the latest 20 years), requested via the WB API's date= parameter; "
             f"years with no observation are simply absent, never interpolated.",
             f"Indicators requested {len(INDICATORS)}; landed {len(series)}; skipped "
             + ("; ".join(f"{k} - {v}" for k, v in skipped.items()) if skipped else "none") + ".",
             ("Indicators the WDI does not carry for CHN itself: "
              + (", ".join(chn_missing) if chn_missing else "none -- China is covered on every "
                 "landed indicator")) + ".",
             ("Per-indicator peer gaps (the World Bank's, not this platform's -- a rank computed "
              "over fewer countries is a weaker rank): "
              + ("; ".join(f"{k}: {','.join(v)}" for k, v in sorted(gaps.items())) if gaps
                 else "none, all 11 peers report every landed indicator")) + ".",
             "Shape mirrors the Singapore peer lane (pipeline/sources/peer_util.build_payload) so "
             "pipeline/build/build_peers.py logic can be reused; the SG lane's five slugs are "
             "collapsed into this one file with the indicator groups kept under `groups`."]

    save_raw("cn_peers",
             {"series": series, "indicator_names": names, "unit": units, "latest_year": latest,
              "country_names": PEERS,
              "groups": [{"name": g, "indicators": [c for c in codes if c in series]}
                         for g, codes in GROUPS],
              "window": {"start": str(Y0), "end": str(Y1)},
              "peer_gaps": gaps,
              "shape": "series[indicator_code][ISO3] = [{t: year_str, v: value}, ...]"},
             sources=[src(f"{ind} - {names[ind]}", _url(ind),
                          "World Bank World Development Indicators",
                          retrieved=now_sgt(), method="json-api",
                          note="Labelled international comparison on common WB definitions; "
                               "NOT Chinese official statistics.")
                      for ind in series],
             notes=notes)
    print(f"  cn_peers: {len(series)}/{len(INDICATORS)} indicators, {len(PEERS)} countries, "
          f"{total} points; skipped {list(skipped) or 'none'}")
    ckpt_mark("cn_peers", ok=len(series) > 0, rows=total,
              note=f"{len(series)} indicators x {len(PEERS)} countries")


if __name__ == "__main__":
    main()
