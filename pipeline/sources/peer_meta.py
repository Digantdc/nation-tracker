"""Lane J (peer_*) -- provenance index over the other 5 peer_*.json raw files.

Not a fetcher in its own right (no network calls): reads the already-landed
peer_fiscal / peer_economy / peer_external / peer_social / peer_state raw JSON
and rolls each World Bank indicator up into one lookup table -- code, exact
official name, unit, which raw slug carries it, and the latest year on file
per country -- so a future builder/UI can cite provenance precisely and show
exactly where each country's series ends (World Bank series are frequently
1-3 years stale for some countries and NOT all peers update in lockstep).

MUST run after the other 5 peer_*.py fetchers.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import save_raw, raw_data, ckpt_mark                        # noqa: E402
from peer_util import PEERS, WB_NOTE                                    # noqa: E402

SOURCE_SLUGS = ["peer_fiscal", "peer_economy", "peer_external", "peer_social", "peer_state"]


def main():
    indicators = {}
    missing_slugs = []
    for slug in SOURCE_SLUGS:
        d = raw_data(slug)
        if d is None:
            missing_slugs.append(slug)
            continue
        series = d.get("series", {})
        names = d.get("indicator_names", {})
        units = d.get("unit", {})
        for code, by_iso3 in series.items():
            latest = {iso3: pts[-1]["t"] for iso3, pts in by_iso3.items() if pts}
            indicators[code] = {
                "name": names.get(code, code),
                "unit": units.get(code, ""),
                "lane_slug": slug,
                "latest_year": latest,
                "n_countries": len(by_iso3),
                "n_points": sum(len(v) for v in by_iso3.values()),
            }

    if missing_slugs:
        raise RuntimeError(
            f"peer_meta: missing raw file(s) for {missing_slugs} -- run those peer_*.py "
            "fetchers first, peer_meta only aggregates, it does not fetch."
        )

    n_rows = len(indicators)
    save_raw(
        "peer_meta",
        {"indicators": indicators, "country_names": PEERS, "peer_slugs": SOURCE_SLUGS,
         "shape": "indicators[indicator_code] = {name, unit, lane_slug, latest_year:{ISO3:year}, "
                  "n_countries, n_points}"},
        sources=[{"name": "World Bank Indicators API metadata (derived from the 5 peer_*.json raw files)",
                  "url": "https://api.worldbank.org/v2/indicator", "publisher": "World Bank Indicators API"}],
        notes=[WB_NOTE,
               "This file adds no new observations -- it is a provenance/coverage index over "
               "peer_fiscal, peer_economy, peer_external, peer_social and peer_state, generated "
               "by reading their already-saved raw JSON, not by re-hitting the World Bank API."],
    )
    print(f"  peer_meta: {n_rows} indicators indexed across {len(SOURCE_SLUGS)} raw files x {len(PEERS)} countries")
    ckpt_mark("peer_meta", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
