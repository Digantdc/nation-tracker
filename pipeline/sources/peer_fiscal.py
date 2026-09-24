"""Lane J (peer_*) -- general government fiscal position, Singapore vs peer sovereigns.

CROSS-CHECK LANE (see docs/AGENT_BRIEF.md scope exception + peer_util.WB_NOTE): World
Bank Indicators API, common cross-country GFS-style definitions. NOT Singapore
official statistics -- MOF's own fiscal figures are landed separately by Lane A
(fiscal_*.py, docs/SOURCES_FISCAL.md) and are not touched here.

Indicators (World Bank Government Finance Statistics series):
  GC.REV.XGRT.GD.ZS  Revenue, excluding grants (% of GDP)
  GC.XPN.TOTL.GD.ZS  Expense (% of GDP)
  GC.TAX.TOTL.GD.ZS  Tax revenue (% of GDP)
  GC.NLD.TOTL.GD.ZS  Net lending (+) / net borrowing (-) (% of GDP)
  GC.DOD.TOTL.GD.ZS  Central government debt, total (% of GDP)

Coverage is patchy by design of the source: WB's GFS series depends on each
country's own reporting to the IMF and is often a handful of scattered years
per country, not a clean 20-year run -- landed as-is, never interpolated.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark                                  # noqa: E402
from peer_util import build_payload, PEERS, WB_NOTE, CODES               # noqa: E402

INDICATORS = [
    "GC.REV.XGRT.GD.ZS",
    "GC.XPN.TOTL.GD.ZS",
    "GC.TAX.TOTL.GD.ZS",
    "GC.NLD.TOTL.GD.ZS",
    "GC.DOD.TOTL.GD.ZS",
]


def main():
    print("  peer_fiscal: fetching World Bank GFS-style series ...")
    series, names, units, latest = build_payload(INDICATORS)
    n_rows = sum(len(pts) for by_iso3 in series.values() for pts in by_iso3.values())
    save_raw(
        "peer_fiscal",
        {"series": series, "indicator_names": names, "unit": units, "latest_year": latest,
         "country_names": PEERS,
         "shape": "series[indicator_code][ISO3] = [{t: year_str, v: value}, ...]"},
        sources=[{"name": names[c],
                  "url": f"https://api.worldbank.org/v2/country/{CODES}/indicator/{c}?format=json&per_page=20000",
                  "publisher": "World Bank Indicators API"} for c in INDICATORS],
        notes=[WB_NOTE,
               "GC.REV/GC.XPN/GC.TAX/GC.NLD are current to 2023-2024 for all 10 countries that "
               "have them (all but HKG, which has none of the 5 GFS series -- see NOT AVAILABLE). "
               "GC.DOD.TOTL.GD.ZS (central government debt) is the exception: it is current "
               "(2024) for only 4 of its 9 covered countries (SGP, CHE, KOR, NZL) -- ARE's latest "
               "point is 2013, and DNK/NLD/NOR/ISR have not reported this exact series past "
               "1994-1999 (likely superseded domestically by Maastricht/ESA general-government-"
               "debt reporting to Eurostat, which is a different indicator not requested here). "
               "IRL has none of this one series at all. See peer_meta.latest_year for the precise "
               "per-country cutoff on every indicator. Landed exactly as published; no gaps filled "
               "or interpolated."],
    )
    print(f"  peer_fiscal: {n_rows} points across {len(INDICATORS)} indicators x {len(PEERS)} countries")
    ckpt_mark("peer_fiscal", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
