"""Lane F fetcher -- strat_port: MPA maritime statistics.

Container throughput (TEU), total cargo tonnage, vessel arrivals (count + GT),
bunker sales volume (tonnes), ships on the Singapore Registry (count + GT), and
Singapore's world ranking as a container port / bunkering hub.

Sources: data.gov.sg file-datasets published by MPA (CSV via the poll-download
flow -- these are v2/"d_xxx" datasets, not old-style datastore resources, so
dgs_poll_download is the right helper, not dgs_datastore) + two MPA media-centre
press releases for the qualitative world-ranking facts (not a downloadable
series -- there is no data.gov.sg dataset for "world rank", so these are
recorded as sourced, dated quotes rather than invented numbers).

All five MPA CSV datasets report volumes in THOUSANDS (confirmed by
cross-checking the raw 2025 rows against MPA's own press-release figures:
registered_vessels_annual 2025 gross_tonnage=137460 vs MPA's stated
"137.46 million GT"; container_annual 2025 container_throughput=44663.7 vs
MPA's stated "44.66 million TEUs"). Every *_teu / *_tonnes / *_gross_tonnage
series below is converted to full (non-thousands) units before saving.
"""
import sys, os, csv, io, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import (get_json, get_text, get_csv, fetch, dgs_datastore, dgs_poll_download,
                    singstat_search, singstat_table, save_raw, raw_data, num, ser, ckpt_mark, DgsOpenStop)

# data.gov.sg dataset ids (MPA, confirmed via dgs_metadata -- all format=CSV,
# coverage 1995-01 to 2025-01, i.e. FY1995-FY2025: 31 years, well past the 20y floor)
DATASETS = {
    "container_annual":                "d_085682b824700b4e88d946529f503da0",  # Container Throughput, Annual
    "cargo_breakdown_annual":          "d_a30479ad55e045bcaffacf587d05966c",  # Cargo Throughput Breakdown, Annual
    "vessel_arrivals_breakdown_annual":"d_b0c64c019b252698a9f1a222dcf9e0a6",  # Vessel Arrivals (>75GT) Breakdown, Annual
    "bunker_breakdown_annual":         "d_0a76d48f3754aafd08f98629324a54c6",  # Bunker Sales Breakdown, Annual
    "registered_vessels_annual":       "d_0c586210d33756a56ef6213078e749aa",  # Registered Vessels and Shipping Tonnage, Annual
}


def _poll_download_robust(dataset_id: str, *, tries: int = 14, base_sleep: float = 20.0,
                           ttl: int = 86400) -> bytes:
    """dgs_poll_download with a long backoff on 429s. The data.gov.sg download
    host enforces ~5 req/min unauthenticated -- a SHARED quota across every
    lane agent hitting it concurrently in this session (Lane C's geo_util.py
    hit the same wall), so common.fetch's generic 3x short retry isn't enough."""
    last = None
    for i in range(tries):
        try:
            return dgs_poll_download(dataset_id, ttl=ttl)
        except DgsOpenStop:                                      # 429 / bot challenge: stop, do not retry
            raise
        except Exception as e:                                   # noqa: BLE001
            last = e
            wait = base_sleep if "429" in str(e) else 8.0
            print(f"  [strat_port] retry {dataset_id} ({i+1}/{tries}) in {wait:.0f}s :: {str(e)[:140]}",
                  file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"download failed after {tries} tries: {dataset_id} :: {last}")


def _csv_rows(dataset_id: str, ttl: int = 86400) -> list[dict]:
    raw = _poll_download_robust(dataset_id, ttl=ttl)
    txt = raw.decode("utf-8-sig", "replace")
    return list(csv.DictReader(io.StringIO(txt)))


def fetch_all() -> dict:
    rows = {}
    for i, (name, did) in enumerate(DATASETS.items()):
        if i:
            time.sleep(25)  # data.gov.sg download host enforces ~5 req/min unauthenticated (shared quota)
        rows[name] = _csv_rows(did)
        print(f"  [strat_port] {name}: {len(rows[name])} rows", file=sys.stderr)
    return rows


def _sum_by_year(rows: list[dict], value_col: str) -> dict:
    out: dict[str, float] = {}
    for r in rows:
        y = r.get("year")
        v = num(r.get(value_col))
        if y and v is not None:
            out[y] = out.get(y, 0.0) + v
    return out


def build() -> None:
    raw = fetch_all()

    # --- container throughput ('000 TEU -> TEU) ---------------------------
    container_teu = ser((r["year"], num(r["container_throughput"]) * 1000)
                         for r in raw["container_annual"] if num(r.get("container_throughput")) is not None)

    # --- total cargo throughput: sum(General Cargo Containerised/Non-Cont'd,
    # Bulk Cargo Oil/Non-Oil) per year, '000 tonnes -> tonnes -------------
    cargo_sum = _sum_by_year(raw["cargo_breakdown_annual"], "cargo_throughput")
    cargo_tonnes = ser((y, v * 1000) for y, v in cargo_sum.items())

    # --- vessel arrivals: sum across vessel_type per year, '000 GT -> GT --
    va_count = _sum_by_year(raw["vessel_arrivals_breakdown_annual"], "number_of_vessels")
    va_gt = _sum_by_year(raw["vessel_arrivals_breakdown_annual"], "gross_tonnage")
    vessel_arrivals_count = ser(va_count.items())
    vessel_arrivals_gt = ser((y, v * 1000) for y, v in va_gt.items())

    # --- bunker sales: sum across bunker_type per year, '000 tonnes -> tonnes
    bunker_sum = _sum_by_year(raw["bunker_breakdown_annual"], "bunker_sales")
    bunker_tonnes = ser((y, v * 1000) for y, v in bunker_sum.items())
    # sanity cross-check vs MPA's stated 2025 = 56.77 million tonnes (press release, see sources)
    y2025 = bunker_sum.get("2025")
    if y2025 is not None:
        print(f"  [strat_port] sanity: bunker 2025 sum = {y2025*1000/1e6:.2f}M tonnes "
              f"(MPA press release states 56.77M tonnes)", file=sys.stderr)

    # --- ships on the Singapore Registry: count + GT ('000 GT -> GT) ------
    srs_count = ser((r["year"], num(r["number_of_vessels"])) for r in raw["registered_vessels_annual"]
                     if num(r.get("number_of_vessels")) is not None)
    srs_gt = ser((r["year"], num(r["gross_tonnage"]) * 1000) for r in raw["registered_vessels_annual"]
                 if num(r.get("gross_tonnage")) is not None)

    # --- world ranking: not a data.gov.sg series -- MPA does not publish a
    # "rank" number series. These are sourced, dated, verbatim-backed facts
    # from MPA's own media-centre press releases (mpa.gov.sg is the primary
    # publisher of its own port-performance releases). -------------------
    world_ranking = [
        {"year": 2025, "category": "container port", "claim":
         "Singapore named the world's leading container port (per DNV-Menon report, cited by MPA)",
         "publisher": "MPA", "date": "2026-01-13",
         "source_url": "https://www.mpa.gov.sg/media-centre/details/singapore-posts-record-port-performance-in-2025-and-develops-future-readiness-through-industry-collaborations-for-2026"},
        {"year": 2024, "category": "bunkering hub", "claim":
         "World's largest bunkering port, having supplied 54.92 million tonnes of marine fuel in 2024",
         "publisher": "MPA", "date": "2025-07-11",
         "source_url": "https://www.mpa.gov.sg/media-centre/details/strong-growth-momentum-for-maritime-singapore"},
        {"year": 2025, "category": "international maritime centre", "claim":
         "World's Top Maritime Centre for the 12th consecutive year (Xinhua-Baltic International Shipping "
         "Centre Development Index), retaining top position among 43 maritime cities and regions",
         "publisher": "MPA", "date": "2025-07-11",
         "source_url": "https://www.mpa.gov.sg/media-centre/details/strong-growth-momentum-for-maritime-singapore"},
    ]

    payload = {
        "series": {
            "container_throughput_teu": container_teu,
            "cargo_throughput_tonnes": cargo_tonnes,
            "vessel_arrivals_count": vessel_arrivals_count,
            "vessel_arrivals_gross_tonnage": vessel_arrivals_gt,
            "bunker_sales_tonnes": bunker_tonnes,
            "ships_registered_count": srs_count,
            "ships_registered_gross_tonnage": srs_gt,
        },
        "world_ranking": world_ranking,
    }

    sources = [
        {"name": "Container Throughput, Annual", "publisher": "MPA (via data.gov.sg)",
         "url": "https://data.gov.sg/datasets/d_085682b824700b4e88d946529f503da0/view"},
        {"name": "Cargo Throughput Breakdown, Annual", "publisher": "MPA (via data.gov.sg)",
         "url": "https://data.gov.sg/datasets/d_a30479ad55e045bcaffacf587d05966c/view"},
        {"name": "Vessel Arrivals (>75GT) Breakdown, Annual", "publisher": "MPA (via data.gov.sg)",
         "url": "https://data.gov.sg/datasets/d_b0c64c019b252698a9f1a222dcf9e0a6/view"},
        {"name": "Bunker Sales Breakdown, Annual", "publisher": "MPA (via data.gov.sg)",
         "url": "https://data.gov.sg/datasets/d_0a76d48f3754aafd08f98629324a54c6/view"},
        {"name": "Registered Vessels and Shipping Tonnage, Annual", "publisher": "MPA (via data.gov.sg)",
         "url": "https://data.gov.sg/datasets/d_0c586210d33756a56ef6213078e749aa/view"},
        {"name": "Singapore Posts Record Port Performance in 2025 (media release)", "publisher": "MPA",
         "url": "https://www.mpa.gov.sg/media-centre/details/singapore-posts-record-port-performance-in-2025-and-develops-future-readiness-through-industry-collaborations-for-2026"},
        {"name": "Strong growth momentum for Maritime Singapore (media release)", "publisher": "MPA",
         "url": "https://www.mpa.gov.sg/media-centre/details/strong-growth-momentum-for-maritime-singapore"},
    ]
    notes = [
        "All MPA data.gov.sg CSVs report volumes in thousands; converted to full units here "
        "(confirmed against MPA press-release headline figures for 2025).",
        "cargo_throughput_tonnes = sum of General Cargo (Containerised + Non-Containerised) + "
        "Bulk Cargo (Oil + Non-Oil) per year -- the 4 mutually-exclusive categories MPA publishes.",
        "vessel_arrivals_* = sum across vessel_type (Container/Tanker/Bulk/Miscellaneous/...) per year.",
        "world_ranking is qualitative sourced facts, not a data.gov.sg series -- MPA does not publish "
        "a numeric 'rank' time series for container-port or bunkering position.",
    ]

    p = save_raw("strat_port", payload, sources=sources, notes=notes)
    n_rows = sum(len(v) for v in payload["series"].values()) + len(world_ranking)
    ckpt_mark("strat_port", ok=n_rows > 0, rows=n_rows)
    print(f"  [strat_port] TOTAL rows across all series: {n_rows}  -> {p}", file=sys.stderr)


if __name__ == "__main__":
    build()
