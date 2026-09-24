"""Lane F (strat_) -- Changi/CAAS air traffic statistics.

Produces:
  strat_aviation_annual        SingStat M650601, annual, 1976-2025 (start year varies by series)
  strat_aviation_monthly       data.gov.sg CAAS datastore (d_744e62...), monthly, 2015-01 to latest
  strat_aviation_monthly_long  SingStat M650031, monthly, 1980-2026 (bonus: longer history than the
                                data.gov.sg datastore covers; same underlying CAAS metrics)
  strat_aviation_network       Airlines / destinations network-size snapshots, extracted straight
                                out of Changi Airport Group's year-in-review press releases

Terminal 5 project facts are a separate fetcher/slug: strat_aviation_t5.py.

Both SingStat tables are published by CAAS via the SingStat Table Builder API. Two API quirks
found while probing (documented here so a re-run doesn't have to rediscover them):
  * `timeFilter` takes a literal comma-separated list of period keys, not a "from,to" range --
    passing "2005,2026" returns only the (at most two) columns that literally match "2005" or
    "2026". Omitting timeFilter entirely returns the table's full available history instead.
  * `limit` is a server-side cap on total (row x column) cells returned across the WHOLE response,
    not per row, and appears hard-capped at 5000 regardless of what's requested. On the monthly
    table (13 series x ~559 months) this silently truncates later rows -- here it starved the
    "Total Mail" row down to 1980-1990 only. Fixed by re-querying that one row alone via
    `series_no="7"`, which gives it the full 5000-cell budget to itself.
"""
import sys, os, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import (get_json, get_text, get_csv, fetch, dgs_datastore, dgs_poll_download,
                    singstat_search, singstat_table, save_raw, raw_data, num, ser, ckpt_mark)

SINGSTAT_ANNUAL = "M650601"    # Civil Aircraft Arrivals And Departures, Passengers, Air Cargo
                                # Tonnage And Mail - Changi Airport, Annual
SINGSTAT_MONTHLY = "M650031"   # ... same series, Monthly
DGS_MONTHLY_ID = "d_744e62bfb1c524508bce0a64a2488243"   # Air Traffic Movements | CAAS (data.gov.sg)


def _slug_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


_MONTHS = {m: f"{i+1:02d}" for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def _month_key(k: str) -> str:
    """SingStat monthly column keys look like '1980 Jan' -> normalise to '1980-01'."""
    parts = k.split()
    if len(parts) == 2 and parts[1] in _MONTHS:
        return f"{parts[0]}-{_MONTHS[parts[1]]}"
    return k


# --------------------------------------------------------------- annual (1976/1989/1991-2025)
def fetch_annual() -> int:
    js = singstat_table(SINGSTAT_ANNUAL, limit=5000)
    d = js["Data"]
    series, units = {}, {}
    for row in d["row"]:
        key = _slug_key(row["rowText"])
        series[key] = ser((c["key"], num(c["value"])) for c in row["columns"])
        units[key] = row["uoM"]
    payload = {"series": series, "unit": units}
    n = sum(len(v) for v in series.values())
    save_raw("strat_aviation_annual", payload, sources=[{
        "name": "Civil Aircraft Arrivals And Departures, Passengers, Air Cargo Tonnage And Mail "
                "- Changi Airport, Annual",
        "url": f"https://tablebuilder.singstat.gov.sg/table/TS/{SINGSTAT_ANNUAL}",
        "publisher": "Singapore Department of Statistics (SingStat Table Builder), data sourced from CAAS",
    }], notes=[f"data_last_updated={d.get('dataLastUpdated')}",
               f"series_coverage=" + "; ".join(
                   f"{k}:{v[0]['t']}-{v[-1]['t']}" for k, v in series.items() if v)])
    return n


# --------------------------------------------------------- monthly, recent (2015-01 -> latest)
def fetch_monthly_recent() -> int:
    rows = dgs_datastore(DGS_MONTHLY_ID, limit=10000)
    out = []
    for r in rows:
        out.append({
            "t": r.get("Month"),
            "aircraft_arrival": num(r.get("Aircraft_Arrival")),
            "aircraft_departure": num(r.get("Aircraft_Departure")),
            "aircraft_total": num(r.get("Aircraft_Total")),
            "passenger_arrival": num(r.get("Passenger_Arrival")),
            "passenger_departure": num(r.get("Passenger_Departures")),
            "passenger_transit": num(r.get("Passenger_Transit")),
            "passenger_total": num(r.get("Passenger_Total")),
            "airmail_incoming_tonnes": num(r.get("AirMail_Incoming")),
            "airmail_outgoing_tonnes": num(r.get("AirMail_Outgoing")),
            "airmail_total_tonnes": num(r.get("AirMail_Total")),
            "cargo_import_tonnes": num(r.get("Cargo_Total_Import")),
            "cargo_export_tonnes": num(r.get("Cargo_Total_Export")),
            "cargo_total_tonnes": num(r.get("Cargo_Total")),
        })
    out = [r for r in out if r["t"]]
    out.sort(key=lambda x: x["t"])
    save_raw("strat_aviation_monthly", out, sources=[{
        "name": "Air Traffic Movements (CAAS, monthly)",
        "url": "https://data.gov.sg/datasets/d_744e62bfb1c524508bce0a64a2488243/view",
        "publisher": "Civil Aviation Authority of Singapore (CAAS), via data.gov.sg",
    }])
    return len(out)


# ------------------------------------------------------------- monthly, long (1980-01 -> latest)
def fetch_monthly_long() -> int:
    js = singstat_table(SINGSTAT_MONTHLY, limit=10000)
    rows = list(js["Data"]["row"])
    # "Total Mail" (seriesNo 7) gets starved by the shared 5000-cell cap -- refetch it alone.
    js7 = singstat_table(SINGSTAT_MONTHLY, limit=5000, series_no="7")
    rows = [r for r in rows if r["seriesNo"] != "7"] + list(js7["Data"]["row"])
    series, units = {}, {}
    for row in rows:
        key = _slug_key(row["rowText"])
        series[key] = ser((_month_key(c["key"]), num(c["value"])) for c in row["columns"])
        units[key] = row["uoM"]
    payload = {"series": series, "unit": units}
    n = sum(len(v) for v in series.values())
    save_raw("strat_aviation_monthly_long", payload, sources=[{
        "name": "Civil Aircraft Arrivals And Departures, Passengers, Air Cargo Tonnage And Mail "
                "- Changi Airport, Monthly",
        "url": f"https://tablebuilder.singstat.gov.sg/table/TS/{SINGSTAT_MONTHLY}",
        "publisher": "Singapore Department of Statistics (SingStat Table Builder), data sourced from CAAS",
    }], notes=["Supplementary to strat_aviation_monthly: same CAAS metrics at monthly grain but "
               "with much longer back-history (from 1980 for aircraft/passengers/mail, 2000 for "
               "cargo) than the data.gov.sg datastore (2015+) covers."])
    return n


# --------------------------------- network-size snapshots (airlines / destinations), from press releases
NET_RE = re.compile(
    r"As (?:of|at) ([A-Za-z]+ \d{4})[,\s]+(?:some |close to )?(\d+)\s*airlines operate "
    r"(?:more than |over )?([\d,]+)\s*weekly scheduled flights at Changi Airport, "
    r"connecting Singapore to (?:over |some |close to )?(\d+)\s*cities in (\d+)\s*countries")
NEWLINKS_RE = re.compile(r"(\d+)\s*(?:new )?(?:passenger )?city links")
NEWAIR_RE = re.compile(r"welcomed (\w+) new (?:passenger )?airlines")
WORD2NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}

# Only years for which CAG published this exact "year in review" press release format were found
# (WebSearch budget for this session ran out before older years -- e.g. 2019-2023 -- could be
# located; those years may exist as press releases too but are NOT confirmed, so are omitted
# rather than guessed. See NOT AVAILABLE in the fragment file.)
NETWORK_SOURCES = [
    ("https://www.changiairport.com/en/corporate/our-media-hub/newsroom/"
     "press-releases.2025-operating-indicators.2026.all.html", 2025),
    ("https://www.changiairport.com/en/corporate/our-media-hub/newsroom/"
     "press-releases.2024-year-in-review.2025.all.html", 2024),
]


def fetch_network() -> int:
    out, srcs = [], []
    for url, yr in NETWORK_SOURCES:
        html = get_text(url, ttl=86400)
        m = NET_RE.search(html)
        if not m:
            print(f"  [warn] network sentence not found for {yr} ({url})", file=sys.stderr)
            continue
        as_of, airlines, weekly_flights, cities, countries = m.groups()
        nl = NEWLINKS_RE.search(html)
        na = NEWAIR_RE.search(html)
        out.append({
            "as_of": as_of,                 # e.g. "January 2026" -- reported shortly after year-end
            "year_reviewed": yr,
            "airlines": int(airlines),
            "weekly_scheduled_flights": int(weekly_flights.replace(",", "")),
            "cities_served": int(cities),
            "countries_territories": int(countries),
            "new_city_links_in_year": int(nl.group(1)) if nl else None,
            "new_airlines_in_year": WORD2NUM.get(na.group(1).lower()) if na else None,
            "url": url,
        })
        srcs.append({"name": f"Changi Airport {yr} traffic year-in-review press release",
                     "url": url, "publisher": "Changi Airport Group (CAG)"})
    out.sort(key=lambda x: x["year_reviewed"])
    save_raw("strat_aviation_network", out, sources=srcs, notes=[
        "Airlines/destinations counts are point-in-time figures stated in CAG's annual "
        "year-in-review press releases (as at Jan of the year after the one reviewed), extracted "
        "by regex from the live page, not a continuous published time series. Only the two most "
        "recent years were located this session -- see NOT AVAILABLE for what an older-year sweep "
        "would need."])
    return len(out)


if __name__ == "__main__":
    n1 = fetch_annual()
    print(f"  strat_aviation_annual: {n1} data points across 13 series")
    ckpt_mark("strat_aviation_annual", rows=n1, ok=n1 > 0)

    n2 = fetch_monthly_recent()
    print(f"  strat_aviation_monthly: {n2} months")
    ckpt_mark("strat_aviation_monthly", rows=n2, ok=n2 > 0)

    n3 = fetch_monthly_long()
    print(f"  strat_aviation_monthly_long: {n3} data points across series")
    ckpt_mark("strat_aviation_monthly_long", rows=n3, ok=n3 > 0)

    n4 = fetch_network()
    print(f"  strat_aviation_network: {n4} snapshot years")
    ckpt_mark("strat_aviation_network", rows=n4, ok=n4 > 0)
