"""Lane A (fiscal_) -- fiscal_gdp
Nominal GDP (S$m), annual + quarterly, at current market prices, so every fiscal_* line can
be expressed as % of GDP downstream. National-accounts series are calendar year/quarter (not
government FY) -- t-labels here are plain, not FY-prefixed.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, num, ckpt_mark

SINGSTAT_ANNUAL_ID = "M015021"      # Expenditure On GDP At Current Prices, Annual
SINGSTAT_QUARTERLY_ID = "M014871"   # Expenditure On GDP At Current Prices, Quarterly


def _t(key: str) -> str:
    key = key.strip()
    if " " in key:
        a, b = key.split(" ", 1)
        if b.endswith("Q"):
            return f"{a}Q{b[:-1]}"          # "1975 1Q" -> "1975Q1"
        return f"{a}{b}"
    return key                               # "1960" -> "1960" (calendar year)


def singstat_series(js: dict) -> dict:
    out = {}
    for r in js.get("Data", {}).get("row", []):
        label = f"{r['seriesNo']} {r['rowText']}"
        pts = []
        for c in r.get("columns", []):
            v = num(c.get("value"))
            if v is None:
                continue
            pts.append({"t": _t(c["key"]), "v": v})
        pts.sort(key=lambda d: d["t"])
        out[label] = pts
    return out


def run():
    annual = singstat_series(singstat_table(SINGSTAT_ANNUAL_ID))
    quarterly = singstat_series(singstat_table(SINGSTAT_QUARTERLY_ID))

    def span(d):
        allt = sorted({p["t"] for s in d.values() for p in s})
        return (allt[0], allt[-1]) if allt else (None, None)

    a0, a1 = span(annual)
    q0, q1 = span(quarterly)
    payload = {"annual": annual, "quarterly": quarterly}

    save_raw(
        "fiscal_gdp", payload,
        sources=[
            {"name": "Expenditure On Gross Domestic Product At Current Prices, Annual (M015021)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M015021",
             "publisher": "SingStat Table Builder / Singapore Department of Statistics"},
            {"name": "Expenditure On Gross Domestic Product At Current Prices, Quarterly (M014871)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M014871",
             "publisher": "SingStat Table Builder / Singapore Department of Statistics"},
        ],
        notes=[
            "shape: annual/quarterly={'<seriesNo> <rowText>': [{t,v}]}; row '1 GDP At Current "
            "Market Prices' is the headline nominal-GDP total (S$ million); other rows are its "
            "expenditure components (consumption, capital formation, net exports). t is a plain "
            "calendar year ('1960') or 'YYYYQn' -- these are national-accounts series, not "
            "government-FY aligned.",
            f"coverage: annual {a0}..{a1}; quarterly {q0}..{q1}.",
        ],
    )
    ckpt_mark("fiscal_gdp", rows=len(annual) + len(quarterly), note=f"{a0}..{a1} / {q0}..{q1}")
    print(f"fiscal_gdp: {len(annual)} annual series ({a0}..{a1}), {len(quarterly)} quarterly "
          f"series ({q0}..{q1})")


if __name__ == "__main__":
    run()
