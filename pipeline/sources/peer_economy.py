"""Lane J (peer_*) -- headline economy size/growth, Singapore vs peer sovereigns.

CROSS-CHECK LANE (see docs/AGENT_BRIEF.md scope exception + peer_util.WB_NOTE): World
Bank Indicators API. NOT Singapore official statistics -- SingStat's own GDP tables
are landed separately by Lane D (money_gdp.py, docs/SOURCES_D.md) and are not touched
here; this file exists only to give a common cross-country yardstick.

Indicators:
  NY.GDP.MKTP.CD     GDP (current US$)
  NY.GDP.MKTP.PP.CD  GDP, PPP (current international $)
  NY.GDP.PCAP.CD     GDP per capita (current US$)
  NY.GDP.PCAP.PP.CD  GDP per capita, PPP (current international $)
  NY.GDP.MKTP.KD.ZG  GDP growth (annual %)
  SL.GDP.PCAP.EM.KD  GDP per person employed (constant 2021 PPP $)
  NE.GDI.FTOT.ZS     Gross fixed capital formation (% of GDP)
  FP.CPI.TOTL.ZG     Inflation, consumer prices (annual %)
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark                                  # noqa: E402
from peer_util import build_payload, PEERS, WB_NOTE, CODES              # noqa: E402

INDICATORS = [
    "NY.GDP.MKTP.CD",
    "NY.GDP.MKTP.PP.CD",
    "NY.GDP.PCAP.CD",
    "NY.GDP.PCAP.PP.CD",
    "NY.GDP.MKTP.KD.ZG",
    "SL.GDP.PCAP.EM.KD",
    "NE.GDI.FTOT.ZS",
    "FP.CPI.TOTL.ZG",
]


def main():
    print("  peer_economy: fetching World Bank series ...")
    series, names, units, latest = build_payload(INDICATORS)
    n_rows = sum(len(pts) for by_iso3 in series.values() for pts in by_iso3.values())
    save_raw(
        "peer_economy",
        {"series": series, "indicator_names": names, "unit": units, "latest_year": latest,
         "country_names": PEERS,
         "shape": "series[indicator_code][ISO3] = [{t: year_str, v: value}, ...]"},
        sources=[{"name": names[c],
                  "url": f"https://api.worldbank.org/v2/country/{CODES}/indicator/{c}?format=json&per_page=20000",
                  "publisher": "World Bank Indicators API"} for c in INDICATORS],
        notes=[WB_NOTE],
    )
    print(f"  peer_economy: {n_rows} points across {len(INDICATORS)} indicators x {len(PEERS)} countries")
    ckpt_mark("peer_economy", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
