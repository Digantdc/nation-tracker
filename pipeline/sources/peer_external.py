"""Lane J (peer_*) -- external / trade / balance of payments, Singapore vs peer sovereigns.

CROSS-CHECK LANE (see docs/AGENT_BRIEF.md scope exception + peer_util.WB_NOTE): World
Bank Indicators API. NOT Singapore official statistics -- SingStat's own trade tables
are landed separately by Lane D (money_trade.py, docs/SOURCES_D.md) and are not touched
here; this file exists only to give a common cross-country yardstick.

Indicators:
  NE.TRD.GNFS.ZS      Trade (% of GDP)
  NE.EXP.GNFS.ZS      Exports of goods and services (% of GDP)
  NE.IMP.GNFS.ZS      Imports of goods and services (% of GDP)
  BN.CAB.XOKA.GD.ZS   Current account balance (% of GDP)
  BX.KLT.DINV.WD.GD.ZS  Foreign direct investment, net inflows (% of GDP)
  FI.RES.TOTL.MO      Total reserves in months of imports
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark                                  # noqa: E402
from peer_util import build_payload, PEERS, WB_NOTE, CODES              # noqa: E402

INDICATORS = [
    "NE.TRD.GNFS.ZS",
    "NE.EXP.GNFS.ZS",
    "NE.IMP.GNFS.ZS",
    "BN.CAB.XOKA.GD.ZS",
    "BX.KLT.DINV.WD.GD.ZS",
    "FI.RES.TOTL.MO",
]


def main():
    print("  peer_external: fetching World Bank series ...")
    series, names, units, latest = build_payload(INDICATORS)
    n_rows = sum(len(pts) for by_iso3 in series.values() for pts in by_iso3.values())
    save_raw(
        "peer_external",
        {"series": series, "indicator_names": names, "unit": units, "latest_year": latest,
         "country_names": PEERS,
         "shape": "series[indicator_code][ISO3] = [{t: year_str, v: value}, ...]"},
        sources=[{"name": names[c],
                  "url": f"https://api.worldbank.org/v2/country/{CODES}/indicator/{c}?format=json&per_page=20000",
                  "publisher": "World Bank Indicators API"} for c in INDICATORS],
        notes=[WB_NOTE],
    )
    print(f"  peer_external: {n_rows} points across {len(INDICATORS)} indicators x {len(PEERS)} countries")
    ckpt_mark("peer_external", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
