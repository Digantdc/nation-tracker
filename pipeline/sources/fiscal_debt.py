"""Lane A (fiscal_) -- fiscal_debt
Government debt outstanding: SGS, Special SGS (SSGS), Treasury Bills, SINGA bonds; total
public debt. SingStat/MAS publish these AS AT END OF CALENDAR YEAR (not government FY) --
t-labels here are plain calendar years/quarters, not FY-prefixed, to avoid mislabelling.

No ready-made "% of GDP" series is published for government debt (unlike fiscal_position,
which does publish revenue/expenditure/balance as % of GDP). Singapore's gross explicit debt
is issued for market-development / CPF-backing / infrastructure-financing purposes, not to
fund budget deficits (the Constitution requires a balanced budget over each term of
government), so MOF does not headline a debt-to-GDP ratio the way most sovereigns do. Raw
debt levels (S$m) land here and raw GDP levels (S$m) land in fiscal_gdp -- a builder can
divide the two if a ratio is wanted; nothing is computed or invented in this fetcher.
"""
import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_table, save_raw, num, ckpt_mark

SINGSTAT_INSTRUMENT_ID = "M130071"   # Government Debt By Instrument (end of calendar year), Annual
SINGSTAT_MATURITY_ID = "M130191"     # Government Debt By Maturity (end of calendar year), Annual
SINGSTAT_QUARTERLY_ID = "M130181"    # Government Debt, End Of Period, Quarterly


def _t(key: str) -> str:
    key = key.strip()
    if " " in key:
        a, b = key.split(" ", 1)
        if b.endswith("Q"):
            return f"{a}Q{b[:-1]}"          # "1990 1Q" -> "1990Q1"
        return f"{a}{b}"
    return key                               # "1990" -> "1990" (calendar year, no FY prefix)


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
    by_instrument = singstat_series(singstat_table(SINGSTAT_INSTRUMENT_ID))
    by_maturity = singstat_series(singstat_table(SINGSTAT_MATURITY_ID))
    quarterly = singstat_series(singstat_table(SINGSTAT_QUARTERLY_ID))

    def span(d):
        allt = sorted({p["t"] for s in d.values() for p in s})
        return (allt[0], allt[-1]) if allt else (None, None)

    a0, a1 = span(by_instrument)
    q0, q1 = span(quarterly)
    payload = {
        "by_instrument_annual": by_instrument,
        "by_maturity_annual": by_maturity,
        "quarterly": quarterly,
    }

    save_raw(
        "fiscal_debt", payload,
        sources=[
            {"name": "Government Debt By Instrument (SGS, SSGS, T-bills, SINGA/Green SGS, "
                     "external debt, guarantees), As At End Of Calendar Year, Annual (M130071)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130071",
             "publisher": "SingStat Table Builder / Accountant-General's Department & MAS"},
            {"name": "Government Debt By Maturity, As At End Of Calendar Year, Annual (M130191)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130191",
             "publisher": "SingStat Table Builder / MAS"},
            {"name": "Government Debt, End Of Period, Quarterly (M130181)",
             "url": "https://tablebuilder.singstat.gov.sg/api/table/tabledata/M130181",
             "publisher": "SingStat Table Builder / Accountant-General's Department & MAS"},
        ],
        notes=[
            "shape: each block is {'<seriesNo> <rowText>': [{t,v}]}. t is a plain calendar year "
            "('1990') for the two _annual blocks or 'YYYYQn' for quarterly -- NOT government-FY "
            "prefixed, since these tables are explicitly 'as at end of calendar year'.",
            "by_instrument_annual row '1.1.6.1.1 Singapore Government Securities (Infrastructure)' "
            "and '...Green Singapore Government Securities (Infrastructure)' are the SINGA-Act "
            "bonds requested by the brief.",
            "NOT AVAILABLE: debt as % of GDP is not published as a ready-made MOF/SingStat series "
            "(see module docstring for why) -- derivable from this slug + fiscal_gdp by a builder, "
            "not computed here.",
            f"coverage: by_instrument/by_maturity {a0}..{a1}; quarterly {q0}..{q1}.",
        ],
    )
    n_series = len(by_instrument) + len(by_maturity) + len(quarterly)
    ckpt_mark("fiscal_debt", rows=n_series, note=f"{a0}..{a1} annual, {q0}..{q1} quarterly")
    print(f"fiscal_debt: {len(by_instrument)} by_instrument + {len(by_maturity)} by_maturity + "
          f"{len(quarterly)} quarterly series; annual {a0}..{a1}, quarterly {q0}..{q1}")


if __name__ == "__main__":
    run()
