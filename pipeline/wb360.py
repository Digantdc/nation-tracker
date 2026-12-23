"""World Bank indicators through the Bank's Data360 service, handed back in the older API's shape.

Since December 2026 the older address (api.worldbank.org/v2) answers only what its edge already holds and hangs on the rest:
on 2026-12-19 five peer fetchers failed and three China ones fell back to old files. common.fetch() passes those questions
here first, so the 14 fetchers that ask the older address did not have to change. When Data360 has no answer (a code it does
not carry, an outage) fetch() goes on to the older address as before.
Names: Data360 rows carry no indicator name, so wb_names.json holds the Bank's own names for the codes in use.
"""
import json
import os
import re
import urllib.parse

API = "https://data360api.worldbank.org/data360/data"
OLD = re.compile(r"^https?://api\.worldbank\.org/v2/country/([A-Za-z;]+)/indicator/([A-Z0-9.]+)\?(.*)$")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wb_names.json"), encoding="utf-8") as _f:
    NAMES = json.load(_f)


def asks(url: str) -> bool:
    """True for a question this module can put to Data360 (one indicator, named countries)."""
    return bool(OLD.match(url))


def answer(url: str, get) -> bytes | None:
    """The older API's JSON for `url`, or None when Data360 carries no value for it. `get(url)` returns parsed JSON."""
    m = OLD.match(url)
    areas, code, ask = m[1].upper().split(";"), m[2], dict(urllib.parse.parse_qsl(m[3]))
    lo, _, hi = (ask.get("date") or "1960:2100").partition(":")
    seen, skip = {}, 0
    while True:
        js = get(API + "?" + urllib.parse.urlencode({
            "DATABASE_ID": "WB_WDI", "INDICATOR": "WB_WDI_" + code.replace(".", "_"), "REF_AREA": ",".join(areas),
            "timePeriodFrom": lo, "timePeriodTo": hi or lo, "skip": skip}))
        rows = js.get("value") or []
        for r in rows:
            try:
                v = float(r["OBS_VALUE"])
            except (KeyError, TypeError, ValueError):            # no observation: left out, never invented
                continue
            seen[(r["REF_AREA"], str(r["TIME_PERIOD"])[:4])] = int(v) if v.is_integer() else v
        skip += len(rows)
        if not rows or skip >= (js.get("count") or 0):
            break
    if not seen:
        return None
    name = {"id": code, "value": NAMES.get(code, code)}
    out = [{"indicator": name, "country": {"id": iso3, "value": iso3}, "countryiso3code": iso3, "date": year, "value": v,
            "unit": "", "obs_status": "", "decimal": 0}
           for (iso3, year), v in sorted(seen.items(), key=lambda kv: (areas.index(kv[0][0]) if kv[0][0] in areas else 99, -int(kv[0][1])))]
    head = {"page": 1, "pages": 1, "per_page": len(out), "total": len(out), "sourceid": "2", "via": "data360"}
    return json.dumps([head, out]).encode()
