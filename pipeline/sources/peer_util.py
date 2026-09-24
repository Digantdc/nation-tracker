"""Shared helpers for Lane J (peer_*) fetchers. Not itself a fetcher (no slug).

SCOPE EXCEPTION (see docs/AGENT_BRIEF.md): every other lane in this pipeline is
restricted to official Singapore publishers. This lane is the one deliberate
relaxation of that rule -- comparing Singapore to other sovereigns needs a
common definition, which only a multilateral agency publishes. Every peer_*
raw file therefore carries WB_NOTE in its `notes` and must never be used to
overwrite or "correct" a Singapore figure landed by another lane.

Source: World Bank Indicators API -- free, no key.
  https://api.worldbank.org/v2/country/{iso3;iso3;...}/indicator/{code}?format=json&per_page=20000
"""
import sys, os, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import get_json, num                                        # noqa: E402

WB = "https://api.worldbank.org/v2"

# Peer set per the Lane J task. ISO3 -> World Bank's official short name (as
# returned by the API itself, captured 2026-09-04).
# Taiwan is EXCLUDED: World Bank does not carry Taiwan as a member country --
# confirmed empirically, `country/TWN/indicator/...` returns total:0/null for
# every indicator tried. Recorded under NOT AVAILABLE in docs/SOURCES_PEER.md,
# not silently dropped.
PEERS = {
    "SGP": "Singapore",
    "HKG": "Hong Kong SAR, China",
    "CHE": "Switzerland",
    "IRL": "Ireland",
    "ARE": "United Arab Emirates",
    "DNK": "Denmark",
    "ISR": "Israel",
    "KOR": "Korea, Rep.",
    "NLD": "Netherlands",
    "NOR": "Norway",
    "NZL": "New Zealand",
}
CODES = ";".join(PEERS)

WB_NOTE = (
    "CROSS-CHECK LANE, NOT SINGAPORE OFFICIAL STATISTICS. These are multilateral "
    "estimates from the World Bank Indicators API, built on a common cross-country "
    "definition so Singapore can be compared to peer sovereigns on the same basis. "
    "They are not Singapore's own published figures. Singapore's own statistics "
    "elsewhere on this platform (SingStat / MOF / MAS / other official sources) may "
    "use different definitions, fiscal-year conventions, revisions or vintages, and "
    "can diverge from the values in this file -- sometimes by a wide margin (e.g. "
    "government debt, where MOF does not publish a debt-to-GDP ratio at all because "
    "Singapore's gross explicit debt funds CPF backing and capital-market development "
    "rather than budget deficits, while the World Bank/IMF GFS-style series here "
    "computes one anyway). Do not overwrite or treat this file as a correction to any "
    "Singapore figure landed by another lane; treat it strictly as a labelled peer "
    "cross-check."
)

# Units are not a machine-readable field on the World Bank API -- most official
# indicator names carry the unit as a trailing "(...)" clause (e.g. "GDP per
# capita (current US$)"), which _unit_from_name() extracts. The handful of
# indicators whose name has no such clause are hand-documented here.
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


def wb_series(indicator: str, *, countries: str = CODES, per_page: int = 20000) -> tuple[dict, str, str]:
    """Fetch one World Bank indicator for `countries`, all available years.

    Returns (by_iso3, official_name, unit) where by_iso3 is
    {"<ISO3>": [{"t":"2005","v":...}, ...], ...}, sorted by t, values only
    (years with no observation are simply absent -- never invented).
    """
    out: dict[str, list] = {}
    name = None
    page, total_pages = 1, 1
    while page <= total_pages:
        url = f"{WB}/country/{countries}/indicator/{indicator}?format=json&per_page={per_page}&page={page}"
        js = get_json(url, ttl=86400)
        if isinstance(js, list) and len(js) == 1 and isinstance(js[0], dict) and "message" in js[0]:
            raise RuntimeError(f"World Bank API error for {indicator}: {js[0]['message']}")
        meta, rows = js
        total_pages = meta.get("pages") or 1
        for r in (rows or []):
            v = num(r.get("value"))
            if v is None:               # WB uses null for no observation -- drop, never invent
                continue
            iso3 = r.get("countryiso3code")
            if not iso3:
                continue
            name = name or (r.get("indicator") or {}).get("value") or indicator
            out.setdefault(iso3, []).append({"t": r.get("date"), "v": v})
        page += 1
    for iso3 in out:
        out[iso3].sort(key=lambda d: d["t"])
    name = name or indicator
    return out, name, _unit_from_name(indicator, name)


def build_payload(indicator_codes: list[str]) -> tuple[dict, dict, dict, dict]:
    """Fetch a list of WB indicator codes for the full peer set.

    Returns (series, indicator_names, unit, latest_year) matching the shape
    documented in every peer_*.py fetcher's save_raw() notes:
      series          {code: {iso3: [{t,v},...]}}
      indicator_names {code: official WB name}
      unit            {code: unit string}
      latest_year     {code: {iso3: last year with data}}  -- convenience for peer_meta
    """
    series, names, units, latest = {}, {}, {}, {}
    for code in indicator_codes:
        by_iso3, name, unit = wb_series(code)
        series[code] = by_iso3
        names[code] = name
        units[code] = unit
        latest[code] = {iso3: pts[-1]["t"] for iso3, pts in by_iso3.items() if pts}
        n_countries = len(by_iso3)
        n_points = sum(len(v) for v in by_iso3.values())
        print(f"    {code:22s} {name[:55]:55s} {n_countries:2d} countries, {n_points:4d} points")
    return series, names, units, latest
