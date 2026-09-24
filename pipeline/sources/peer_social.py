"""Lane J (peer_*) -- population / demographics / living standards, Singapore vs peers.

CROSS-CHECK LANE (see docs/AGENT_BRIEF.md scope exception + peer_util.WB_NOTE): World
Bank Indicators API. NOT Singapore official statistics -- SingStat's own population
tables are landed separately by Lane E (society_population*.py, docs/SOURCES_E.md)
and are not touched here; this file exists only to give a common cross-country
yardstick.

Indicators:
  SP.POP.TOTL       Population, total
  EN.POP.DNST       Population density (people per sq. km of land area)
  SP.DYN.LE00.IN    Life expectancy at birth, total (years)
  SP.DYN.TFRT.IN    Fertility rate, total (births per woman)
  SP.POP.DPND.OL    Age dependency ratio, old (% of working-age population)
  SP.URB.TOTL.IN.ZS Urban population (% of total population)
  SI.POV.GINI       Gini index

Gini is genuinely absent from the World Bank for Singapore, Hong Kong and New
Zealand (checked: 0 records returned for those three ISO3 codes across all years,
vs. real data for the other eight) -- landed as-is; the gap is real, not a fetch
error. See docs/SOURCES_PEER.md NOT AVAILABLE.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, ckpt_mark                                  # noqa: E402
from peer_util import build_payload, PEERS, WB_NOTE, CODES              # noqa: E402

INDICATORS = [
    "SP.POP.TOTL",
    "EN.POP.DNST",
    "SP.DYN.LE00.IN",
    "SP.DYN.TFRT.IN",
    "SP.POP.DPND.OL",
    "SP.URB.TOTL.IN.ZS",
    "SI.POV.GINI",
]


def main():
    print("  peer_social: fetching World Bank series ...")
    series, names, units, latest = build_payload(INDICATORS)
    n_rows = sum(len(pts) for by_iso3 in series.values() for pts in by_iso3.values())
    gini_countries = sorted(series.get("SI.POV.GINI", {}).keys())
    save_raw(
        "peer_social",
        {"series": series, "indicator_names": names, "unit": units, "latest_year": latest,
         "country_names": PEERS,
         "shape": "series[indicator_code][ISO3] = [{t: year_str, v: value}, ...]"},
        sources=[{"name": names[c],
                  "url": f"https://api.worldbank.org/v2/country/{CODES}/indicator/{c}?format=json&per_page=20000",
                  "publisher": "World Bank Indicators API"} for c in INDICATORS],
        notes=[WB_NOTE,
               f"SI.POV.GINI (Gini index) has real World Bank data for only {len(gini_countries)}/"
               f"{len(PEERS)} peers: {', '.join(gini_countries)}. Missing for SGP, HKG, NZL -- "
               "confirmed by direct query (0 records across all years for those three), not a "
               "fetch failure. Left absent rather than substituted."],
    )
    print(f"  peer_social: {n_rows} points across {len(INDICATORS)} indicators x {len(PEERS)} countries "
          f"(Gini covers {len(gini_countries)}/{len(PEERS)})")
    ckpt_mark("peer_social", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
