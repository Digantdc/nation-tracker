"""Lane D (money_*) - CPF: interest rates by account, member balances/counts, contribution/withdrawal history.

Source: SingStat (source: CPF Board) for the historical series:
  M700301  CPF Contributions/Interest Credited/Withdrawals By Type, Monthly   2002-2026 (interest credited
                                                                                 $ from 2002; contributions/
                                                                                 withdrawals net totals from 2014;
                                                                                 by-type withdrawal breakdown
                                                                                 (housing/age55/leaving-SG/death/
                                                                                 medisave/etc) back to 1971-1990)
  M700291  Contributions And Withdrawals Of CPF, Annual
  M700991  Withdrawals Of CPF By Type, Annual
  M180241  CPF Members By Age Group, Annual                       1965-2026 (member COUNTS, not $ balances)
  M180221  Active CPF Members By Age Group, Annual
  M700981  Household Sector Balance Sheet, Quarterly -- just the "CPF" row, as the best available
           proxy for total CPF members' $ balances (SingStat/MAS have no dedicated "total CPF balances"
           table -- searched "cpf balances", "members balances", "total balance cpf" with 0 hits)

CPF interest rates BY ACCOUNT: MAS's eservices datastore (the historical source) is down for
maintenance. cpf.gov.sg is up and serves the CURRENT quarter's rates on a plain page (fetched
directly below), but the full 20y history lives behind a JS-rendered (Salesforce Experience
Cloud) page that a plain HTTP fetch cannot render -- see docs/SOURCES_D.md NOT AVAILABLE. What
we can get here is real and dated (current-quarter OA/SA/MA/RA rates + the rate-setting formula),
just not a 20y series.
"""
import sys, os, re
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import singstat_series, save_raw, get_text, ckpt_mark

FY_START = 1900  # keep full available history; brief only requires clearing a 2005 floor, not truncating to it
CPF_UA_HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"}


def _current_cpf_rates() -> dict:
    url = "https://www.cpf.gov.sg/member/growing-your-savings/earning-higher-returns/earning-attractive-interest"
    try:
        html = get_text(url, headers=CPF_UA_HEADERS, ttl=86400)
    except Exception as e:
        return {"error": str(e)}
    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text)
    out = {"fetched_from": url}
    m = re.search(r"Ordinary Account interest rate Interest rate from ([^:]+): ([\d.]+)% per annum", text)
    if m:
        out["OA"] = {"period": m.group(1).strip(), "rate_pct": float(m.group(2))}
    m = re.search(r"Special, MediSave and Retirement Account interest rates Interest rate from ([^:]+): ([\d.]+)% per annum", text)
    if m:
        out["SA_MA_RA"] = {"period": m.group(1).strip(), "rate_pct": float(m.group(2))}
    return out


def main():
    contrib, dc = singstat_series("M700301", start_year=FY_START)
    contrib_a, dca = singstat_series("M700291", start_year=FY_START)
    withdraw_a, dwa = singstat_series("M700991", start_year=FY_START)
    members, dm = singstat_series("M180241", start_year=FY_START)
    active_members, dam = singstat_series("M180221", start_year=FY_START)

    bal, dbal = singstat_series("M700981", start_year=FY_START)
    cpf_balance_key = next((k for k in bal if k.strip() == "Central Provident Fund (CPF)" or k.endswith("> Central Provident Fund (CPF)")), None)
    cpf_balance = bal.get(cpf_balance_key, {}) if cpf_balance_key else {}

    current_rates = _current_cpf_rates()

    tables = {
        "contributions_withdrawals_interest_monthly": contrib,
        "contributions_withdrawals_annual": contrib_a,
        "withdrawals_by_type_annual": withdraw_a,
        "members_by_age_annual": members,
        "active_members_by_age_annual": active_members,
    }
    n_rows = sum(len(v["points"]) for t in tables.values() for v in t.values()) + len(cpf_balance.get("points", []))
    save_raw("money_cpf", {
        **tables,
        "household_cpf_balance_proxy_quarterly": cpf_balance,
        "current_interest_rates_by_account": current_rates,
    }, sources=[
        {"name": dc.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700301", "publisher": "SingStat (source: CPF Board)"},
        {"name": dca.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700291", "publisher": "SingStat (source: CPF Board)"},
        {"name": dwa.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700991", "publisher": "SingStat (source: CPF Board)"},
        {"name": dm.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M180241", "publisher": "SingStat (source: CPF Board)"},
        {"name": dam.get("title"), "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M180221", "publisher": "SingStat (source: CPF Board)"},
        {"name": "Household Sector Balance Sheet (CPF row)", "url": "https://tablebuilder.singstat.gov.sg/table/tabledata/M700981", "publisher": "SingStat (source: MAS)"},
        {"name": "Earning Attractive Interest (current CPF rates)", "url": "https://www.cpf.gov.sg/member/growing-your-savings/earning-higher-returns/earning-attractive-interest", "publisher": "CPF Board"},
    ], notes=["members_by_age_annual/active_members_by_age_annual are MEMBER COUNTS, not $ balances -- "
              "SingStat/MAS have no dedicated 'total CPF members balances' $ series (searched). "
              "household_cpf_balance_proxy_quarterly (the CPF line item inside the household balance "
              "sheet) is the closest official $ proxy for aggregate CPF balances.",
              "current_interest_rates_by_account is a POINT-IN-TIME snapshot (current quarter only), not "
              "a 20y series -- the historical CPF interest-rate table lives behind a JS-rendered CPF "
              "Board page (Salesforce Experience Cloud) that a plain HTTP fetch cannot read. See "
              "docs/SOURCES_D.md NOT AVAILABLE for what was checked."])
    print(f"money_cpf: {n_rows} points. " + ", ".join(f"{k}={len(v)}" for k, v in tables.items()) +
          f", cpf_balance_proxy={len(cpf_balance.get('points', []))}, current_rates={current_rates}")
    ckpt_mark("money_cpf", ok=n_rows > 0, rows=n_rows)


if __name__ == "__main__":
    main()
