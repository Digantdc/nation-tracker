"""Lane I fetcher -- resil_energy: Singapore's energy-import dependency numbers.

Thesis: Singapore has no indigenous coal, oil or natural-gas production and imports essentially
all of its primary energy. This fetcher adds what strat_energy_power.json (Lane F, already on
disk -- fuel mix, generation/consumption GWh, solar capacity) does NOT already cover: natural-gas
imports split pipeline-vs-LNG (the two "taps" Singapore's gas security literally depends on), a
primary-energy-supply-by-product proxy, gas consumption by economic sector, and the electricity
import agreements/targets EMA has announced. It does not refetch fuel mix or solar -- see
docs/SOURCES_RESIL.md, which cites strat_energy_power.json directly for those.

Sources:
  data.gov.sg d_8e2493a4e294a33f90defc560037f7da  "Imports of Energy Products, 2005-2020" (EMA
                     administrative returns for Natural Gas/Other/biomass, Enterprise Singapore
                     trade stats for the rest; energy units ktoe, IEA product classification) --
                     this is the pipeline-vs-LNG split, and (because Singapore has ~zero domestic
                     extraction) doubles as a primary-energy-supply-by-product proxy.
  data.gov.sg d_8ffdcb4ec69ae1951f4a0d2701a16f4d  "Natural Gas Consumption by Sub-sector, 2005-2020"
                     -- TJ, by sector/sub-sector (Industrial/Manufacturing, Commerce & Services,
                     Households, Transport, Others).
  Both datasets are stamped dataLastUpdated 2024-06-06 but their own coverageEnd is 2020-12 -- same
  stale-CSV pattern strat_energy_power.py already documented for EMA's data.gov.sg uploads. Per that
  lane's precedent, ema.gov.sg itself is not attempted directly (Incapsula bot-detection, confirmed
  again this session via WebFetch on ema.gov.sg returning empty content) -- the hard rule against
  bypassing bot-detection means the real coverage end for these two series is 2020, recorded as-is.
  MTI / MOT / EDB web pages (point facts, verbatim, dated) for the electricity-import targets and
  the natural-gas electricity-generation dependency statement -- these ARE reachable directly
  (mti.gov.sg, ema.gov.sg's own OWN media-release pages were not fetchable, but the equivalent
  MTI-hosted page was).
"""
import sys, os, csv, io, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from common import dgs_poll_download, save_raw, num, ser, ckpt_mark

DATASETS = {
    "imports_energy_products": "d_8e2493a4e294a33f90defc560037f7da",
    "gas_consumption_by_subsector": "d_8ffdcb4ec69ae1951f4a0d2701a16f4d",
}


def _poll_download_robust(dataset_id: str, *, tries: int = 12, base_sleep: float = 20.0,
                           ttl: int = 86400) -> bytes:
    """Same shared-quota backoff strat_port.py uses -- data.gov.sg's download host enforces
    ~5 req/min unauthenticated, shared across every lane agent hitting it concurrently."""
    last = None
    for i in range(tries):
        try:
            return dgs_poll_download(dataset_id, ttl=ttl)
        except Exception as e:                                   # noqa: BLE001
            last = e
            wait = base_sleep if "429" in str(e) else 8.0
            print(f"  [resil_energy] retry {dataset_id} ({i+1}/{tries}) in {wait:.0f}s :: {str(e)[:120]}",
                  file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"download failed after {tries} tries: {dataset_id} :: {last}")


def _csv_rows(dataset_id: str) -> list[dict]:
    raw = _poll_download_robust(dataset_id)
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig", "replace"))))


def main():
    rows = {}
    for i, (name, did) in enumerate(DATASETS.items()):
        if i:
            time.sleep(25)
        rows[name] = _csv_rows(did)
        print(f"  [resil_energy] {name}: {len(rows[name])} rows", file=sys.stderr)

    # --- imports of energy products, ktoe, by product > sub-product -------
    imp = rows["imports_energy_products"]
    by_subproduct: dict[str, list] = {}
    for r in imp:
        key = f"{r['energy_products']} > {r['sub_products']}"
        by_subproduct.setdefault(key, []).append((r["year"], num(r["value_ktoe"])))
    energy_imports_ktoe_annual = {k: ser(v) for k, v in by_subproduct.items()}

    # derived: total natural gas imports = pipeline + LNG (both official rows, summed here)
    pipe = dict(by_subproduct.get("Natural Gas (NG) > Pipeline NG", []))
    lng = dict(by_subproduct.get("Natural Gas (NG) > Liquefied NG", []))
    ng_total = {y: (pipe.get(y) or 0) + (lng.get(y) or 0) for y in set(pipe) | set(lng)}
    energy_imports_ktoe_annual["Natural Gas (NG) > Total (derived: Pipeline + LNG)"] = ser(ng_total.items())

    # derived: total energy imports across all products (proxy for total primary energy supply,
    # since Singapore has ~zero indigenous coal/oil/gas production)
    grand: dict[str, float] = {}
    for r in imp:
        if r["sub_products"] in ("Pipeline NG", "Liquefied NG"):
            continue  # avoid double counting vs the NG total row already captured under energy_products
        y, v = r["year"], num(r["value_ktoe"])
        if v is not None:
            grand[y] = grand.get(y, 0.0) + v
    # add back the NG total (pipeline+LNG) once per year
    for y, v in ng_total.items():
        grand[y] = grand.get(y, 0.0) + v
    energy_imports_ktoe_annual["Total Energy Product Imports (derived, all products)"] = ser(grand.items())

    # --- natural gas consumption by sector, TJ -----------------------------
    gas = rows["gas_consumption_by_subsector"]
    by_sector: dict[str, list] = {}
    for r in gas:
        key = f"{r['sector']} > {r['sub_sector']}"
        by_sector.setdefault(key, []).append((r["year"], num(r["ng_consumption_tj"])))
    gas_consumption_tj_by_sector_annual = {k: ser(v) for k, v in by_sector.items()}

    facts = [
        {"topic": "electricity_from_imported_gas",
         "claim": "Around 95% of Singapore's electricity is generated using imported natural gas, "
                  "which is also the main feedstock for town gas production.",
         "publisher": "Ministry of Trade and Industry (MTI)", "date": "2026 (page as fetched)",
         "source_url": "https://www.mti.gov.sg/energy-and-carbon/energy-supply/natural-gas"},
        {"topic": "gas_import_routes",
         "claim": "Singapore imports natural gas both by pipeline (from Malaysia and Indonesia) and "
                  "as LNG (via the Singapore LNG terminal on Jurong Island, which can source from "
                  "anywhere in the world) -- the two supply routes broken out in "
                  "energy_imports_ktoe_annual's 'Natural Gas (NG) > Pipeline NG' / '> Liquefied NG' rows.",
         "publisher": "Energy Market Authority (EMA) / Ministry of Trade and Industry (MTI)",
         "date": "as described on mti.gov.sg/energy-and-carbon/energy-supply/natural-gas",
         "source_url": "https://www.mti.gov.sg/energy-and-carbon/energy-supply/natural-gas"},
        {"topic": "electricity_import_target_2035",
         "claim": "EMA's original target was to import 4 GW of low-carbon electricity by 2035 (about "
                  "30% of Singapore's electricity supply); Singapore has since signed agreements with "
                  "Indonesia, Cambodia and Vietnam covering about 5.6 GW, and EMA has also granted "
                  "conditional approvals/licences to projects from Australia -- current public "
                  "reporting puts the pipeline at roughly 6 GW by 2035.",
         "publisher": "Energy Market Authority (EMA)", "date": "targets as of 2023-2024 announcements",
         "source_url": "https://www.ema.gov.sg/resources/corporate-publications/annual-sustainability-report-2024-2025/four-switches-for-sg-energy-transition"},
        {"topic": "ltms_pip2",
         "claim": "The Lao PDR-Thailand-Malaysia-Singapore Power Integration Project (LTMS-PIP), "
                  "ASEAN's first multilateral cross-border electricity trade, began June 2022 "
                  "importing up to 100 MW of Lao hydropower to Singapore via Thailand and Malaysia's "
                  "grids. Phase 2 (announced 2024) doubles the ceiling to up to 200 MW and adds "
                  "multidirectional trade, with Malaysia also able to supply.",
         "publisher": "Energy Market Authority (EMA)", "date": "Phase 1: Jun 2022; Phase 2 announced 2024",
         "source_url": "https://www.ema.gov.sg/news-events/news/media-releases/2024/singapore-doubles-power-import-capacity-under-ltms-pip-phase-2"},
        {"topic": "no_indigenous_production",
         "claim": "These import series are used as this lane's primary-energy-supply proxy because "
                  "Singapore has no indigenous coal, crude oil or natural gas production -- EMA/MTI "
                  "publish electricity generation by fuel input (see strat_energy_power.json, Lane F) "
                  "but no separate 'Total Primary Energy Supply' series distinct from these import "
                  "figures was found; see NOT AVAILABLE in docs/SOURCES_RESIL.md.",
         "publisher": "n/a (methodology note, not a publisher quote)", "date": "",
         "source_url": ""},
    ]

    payload = {
        "energy_imports_ktoe_annual": energy_imports_ktoe_annual,
        "gas_consumption_tj_by_sector_annual": gas_consumption_tj_by_sector_annual,
        "facts": facts,
    }

    sources = [
        {"name": "Imports of Energy Products, 2005 to 2020", "publisher": "EMA / Enterprise Singapore (via data.gov.sg)",
         "url": "https://data.gov.sg/datasets/d_8e2493a4e294a33f90defc560037f7da/view"},
        {"name": "Natural Gas Consumption by Sub-sector, 2009 to 2020", "publisher": "EMA (via data.gov.sg)",
         "url": "https://data.gov.sg/datasets/d_8ffdcb4ec69ae1951f4a0d2701a16f4d/view"},
        {"name": "Natural Gas | Ministry of Trade and Industry", "publisher": "MTI",
         "url": "https://www.mti.gov.sg/energy-and-carbon/energy-supply/natural-gas"},
        {"name": "Four Switches for Singapore's Energy Transition", "publisher": "EMA",
         "url": "https://www.ema.gov.sg/resources/corporate-publications/annual-sustainability-report-2024-2025/four-switches-for-sg-energy-transition"},
        {"name": "Singapore Doubles Power Import Capacity Under LTMS-PIP Phase 2", "publisher": "EMA",
         "url": "https://www.ema.gov.sg/news-events/news/media-releases/2024/singapore-doubles-power-import-capacity-under-ltms-pip-phase-2"},
    ]
    notes = [
        "shape: energy_imports_ktoe_annual = {'<energy_products> > <sub_products>': [{t:'YYYY',v}]}, "
        "unit ktoe (kilotonnes of oil equivalent, IEA classification), source EMA/Enterprise Singapore "
        "administrative + trade returns. Real coverage 2005-2020 (16 yrs; the underlying data.gov.sg "
        "CSV is stamped dataLastUpdated 2024-06-06 but its own coverageEnd is 2020-12 -- not extended "
        "since, same stale-upload pattern strat_energy_power.py already found for EMA's data.gov.sg "
        "CSVs). Two rows are DERIVED by this fetcher and labelled as such in their key: "
        "'Natural Gas (NG) > Total (derived: Pipeline + LNG)' sums the two official NG import-route "
        "rows; 'Total Energy Product Imports (derived, all products)' sums every product row (Coal and "
        "Peat, Crude Oil, Natural Gas total, Petroleum Products, Other Energy Products) once per year "
        "as this lane's total-primary-energy-supply proxy -- see the 'no_indigenous_production' fact "
        "for why this proxy is used instead of an official TPES figure.",
        "shape: gas_consumption_tj_by_sector_annual = {'<sector> > <sub_sector>': [{t:'YYYY',v}]}, unit "
        "TJ. Real coverage 2009-2020 (12 yrs, same stale-CSV caveat as above). Sectors: "
        "Industrial-related (incl. Manufacturing), Commerce and Service-related, Households, "
        "Transport-related, Others.",
        "Electricity generation by fuel type (incl. natural gas's ~95% share of gross generation), "
        "GWh generation/consumption, and solar PV capacity are already on disk in strat_energy_power.json "
        "(Lane F) and are NOT refetched here -- see docs/SOURCES_RESIL.md, which cites that file directly "
        "for this lane's fuel-mix and solar figures.",
    ]

    p = save_raw("resil_energy", payload, sources=sources, notes=notes)
    n_rows = sum(len(v) for v in energy_imports_ktoe_annual.values()) + \
             sum(len(v) for v in gas_consumption_tj_by_sector_annual.values()) + len(facts)
    ckpt_mark("resil_energy", ok=n_rows > 0, rows=n_rows)
    print(f"resil_energy: {n_rows} total rows -> {p}")


if __name__ == "__main__":
    main()
