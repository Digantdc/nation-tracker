"""Lane J (peer_*) -- state capacity spend (education/health/defence/R&D), vs peers.

CROSS-CHECK LANE (see docs/AGENT_BRIEF.md scope exception + peer_util.WB_NOTE): World
Bank Indicators API. NOT Singapore official statistics -- Singapore's own budget
figures for these functions are landed separately by Lane A (fiscal_expenditure.py)
and Lane F (strat_defence_budget.py, strat_security_budget.py) and are not touched
here; this file exists only to give a common cross-country yardstick.

Indicators:
  SE.XPD.TOTL.GD.ZS  Government expenditure on education, total (% of GDP)
  SH.XPD.CHEX.GD.ZS  Current health expenditure (% of GDP)
  MS.MIL.XPND.GD.ZS  Military expenditure (% of GDP)
  GB.XPD.RSDV.GD.ZS  Research and development expenditure (% of GDP)
  SP.POP.SCIE.RD.P6  Researchers in R&D (per million people)
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark                                  # noqa: E402
from peer_util import build_payload, PEERS, WB_NOTE, CODES              # noqa: E402

INDICATORS = [
    "SE.XPD.TOTL.GD.ZS",
    "SH.XPD.CHEX.GD.ZS",
    "MS.MIL.XPND.GD.ZS",
    "GB.XPD.RSDV.GD.ZS",
    "SP.POP.SCIE.RD.P6",
]


def main():
    print("  peer_state: fetching World Bank series ...")
    series, names, units, latest = build_payload(INDICATORS)
    n_rows = sum(len(pts) for by_iso3 in series.values() for pts in by_iso3.values())
    save_raw(
        "peer_state",
        {"series": series, "indicator_names": names, "unit": units, "latest_year": latest,
         "country_names": PEERS,
         "shape": "series[indicator_code][ISO3] = [{t: year_str, v: value}, ...]"},
        sources=[{"name": names[c],
                  "url": f"https://api.worldbank.org/v2/country/{CODES}/indicator/{c}?format=json&per_page=20000",
                  "publisher": "World Bank Indicators API"} for c in INDICATORS],
        notes=[WB_NOTE,
               "MS.MIL.XPND.GD.ZS (SIPRI-sourced via World Bank) is a labelled cross-check for "
               "Lane F's own MINDEF/Budget defence-spend figures -- expect it to diverge from "
               "strat_defence_budget.json, which uses Singapore's actual budget classification, "
               "not SIPRI's NATO-derivative definition of military expenditure."],
    )
    print(f"  peer_state: {n_rows} points across {len(INDICATORS)} indicators x {len(PEERS)} countries")
    ckpt_mark("peer_state", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
