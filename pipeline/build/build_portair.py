"""Port & Aviation tab — the two physical assets the whole economy is built on."""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B


# ---- prose rendering for the hand-curated fact files (strat_aviation_t5, strat_port_projects).
# Those lanes store some facts as nested dicts; printing str(dict) leaked a Python repr into a
# table cell. Nothing here invents a number: every figure and the total are read off the dict.
def _phrase(k):
    """'2016_topup' -> '2016 top-up'; 'cumulative_topups_sgd' -> 'cumulative top-ups sgd'."""
    s = str(k).replace("_", " ").strip()
    s = re.sub(r"\btopups\b", "top-ups", s, flags=re.I)
    return re.sub(r"\btopup\b", "top-up", s, flags=re.I)


def _label(k):
    """Row label: drop the currency suffix the cell already carries."""
    return re.sub(r"\s+sgd(\s+since\s+\d{4})?$", r"\1", _phrase(k), flags=re.I).strip()


def _money(n, field):
    """S$ when the field name says SGD, plain separated digits otherwise."""
    if re.search(r"(?<![a-z])sgd(?![a-z])", str(field), re.I):
        a = abs(n)
        if a >= 1e9:
            return f"S${n/1e9:,.1f}b"
        if a >= 1e6:
            return f"S${n/1e6:,.0f}m"
        return f"S${n:,.0f}"
    return f"{n:,.0f}" if float(n).is_integer() else f"{n:,}"


def cell(v, field=""):
    """Any raw value -> readable prose. A dict of amounts becomes an additive sentence whose
    total is summed from the dict itself (labelled as the derived figure it is)."""
    if isinstance(v, dict):
        parts, amounts = [], []
        for k2, v2 in v.items():
            n = u.num(v2)
            if n is None:
                parts.append(f"{_phrase(k2)}: {str(v2).strip()}")
            else:
                amounts.append(n)
                parts.append(f"{_money(n, field or k2)} ({_phrase(k2)})")
        if len(amounts) == len(v) and len(amounts) > 1:
            tail = "cumulative" if "cumulative" in str(field).lower() else "total"
            return " + ".join(parts) + f" = {_money(sum(amounts), field)} {tail}"
        return "; ".join(parts)
    if isinstance(v, (list, tuple)):
        return "; ".join(cell(x, field) for x in v)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return _money(float(v), field)
    return str(v).strip()


P = u.all_series("strat_port")
PR = u.raw_data("strat_port", {})
PJ = u.raw_data("strat_port_projects", {})
AV = u.all_series("strat_aviation_annual")
AN = u.rows("strat_aviation_network")
T5 = u.raw_data("strat_aviation_t5", {})
GD = u.all_series("money_gdp")
Y0 = 2005

teu = P.get("container_throughput_teu")
cargo = P.get("cargo_throughput_tonnes")
ves_n = P.get("vessel_arrivals_count")
ves_gt = P.get("vessel_arrivals_gross_tonnage")
bunk = P.get("bunker_sales_tonnes")
reg_n = P.get("ships_registered_count")
reg_gt = P.get("ships_registered_gross_tonnage")
YRS = [str(p["t"]) for p in teu if u.yr(p["t"]) >= Y0]
A = lambda s: u.align(s, YRS)

pax = AV.get("total_passengers")
atm = AV.get("total_aircraft_arrivals_and_departures")
frt = AV.get("total_air_cargo_tonnage")
AYRS = [str(p["t"]) for p in pax if u.yr(p["t"]) >= Y0]
B2 = lambda s: u.align(s, AYRS)


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


net = AN[0] if AN else {}
peak_pax = max(pax, key=lambda p: p["v"]) if pax else None
peak_teu = max(teu, key=lambda p: p["v"]) if teu else None

verdict = (
    f"The port moved <b>{L(teu)/1e6:,.1f} million TEU</b> and <b>{L(cargo)/1e6:,.0f} million tonnes</b> of cargo in "
    f"{T(teu)}, sold <b>{L(bunk)/1e6:,.1f} million tonnes</b> of bunker fuel — the largest bunkering port in the world "
    f"on MPA's own statement — and handled <b>{L(ves_n):,.0f}</b> vessel calls totalling "
    f"<b>{L(ves_gt)/1e9:,.2f} billion gross tonnes</b>. The Singapore Registry carries "
    f"<b>{L(reg_gt)/1e6:,.0f} million GT</b> across <b>{L(reg_n):,.0f}</b> ships. "
    f"Changi handled <b>{L(pax)/1e6:,.1f} million passengers</b> and <b>{L(frt)/1e6:,.2f} million tonnes</b> of "
    f"airfreight in {T(pax)} on <b>{L(atm):,.0f}</b> aircraft movements"
    + (f", connecting <b>{net.get('cities_served')}</b> cities in <b>{net.get('countries_territories')}</b> countries "
       f"through <b>{net.get('airlines')}</b> airlines." if net else ".")
)

bl = [
    B.verdict(f"The port and the airport, {T(teu)}", verdict),
    B.kpis([
        B.kpi("Container throughput", V(L(teu)/1e6), unit="m TEU", asof=T(teu),
              delta=(L(teu)/teu[-2]["v"]-1)*100 if len(teu) > 1 else None, delta_note="YoY"),
        B.kpi("Cargo throughput", V(L(cargo)/1e6, 0), unit="m tonnes", asof=T(cargo)),
        B.kpi("Bunker sales", V(L(bunk)/1e6), unit="m tonnes", asof=T(bunk),
              delta=(L(bunk)/bunk[-2]["v"]-1)*100 if len(bunk) > 1 else None, delta_note="YoY"),
        B.kpi("Vessel arrivals", V(L(ves_gt)/1e9, 2), unit="bn GT", asof=T(ves_gt)),
        B.kpi("Singapore Registry", V(L(reg_gt)/1e6, 0), unit="m GT", asof=T(reg_gt)),
        B.kpi("Changi passengers", V(L(pax)/1e6), unit="million", asof=T(pax),
              delta=(L(pax)/pax[-2]["v"]-1)*100 if len(pax) > 1 else None, delta_note="YoY"),
        B.kpi("Aircraft movements", V(L(atm)/1000, 0), unit="thousand", asof=T(atm)),
        B.kpi("Airfreight", V(L(frt)/1e6, 2), unit="m tonnes", asof=T(frt)),
    ]),

    B.section("The port", "MPA's operational statistics, 2005 onward."),
    B.line("Container throughput", YRS, [B.s("TEU", A(teu), "#39a0ed")], unit="TEU", width="g2", height=270, area=True,
           note=f"Peak: {peak_teu['v']/1e6:,.1f}m TEU in {peak_teu['t']}." if peak_teu else None),
    B.line("Cargo and bunker volumes", YRS,
           [B.s("Total cargo, tonnes", A(cargo), "#38c793"), B.s("Bunker sales, tonnes", A(bunk), "#f0a832")],
           unit="tonnes", width="g2", height=270),
    B.line("Vessel arrivals", YRS,
           [B.s("Gross tonnage", A(ves_gt), "#39a0ed")], unit="GT", width="g2", height=250, area=True),
    B.line("Singapore Registry of Ships", YRS,
           [B.s("Gross tonnage", A(reg_gt), "#a78bfa"), B.s("Ships (count)", A(reg_n), "#94a3b8")],
           unit="", width="g2", height=250),
]

phases = PJ.get("phases") or []
if phases:
    bl += [B.section("Tuas Port", "The consolidation of every container terminal onto one site — the single largest "
                     "infrastructure project in the country, and the reason Tanjong Pagar, Keppel and Brani are being "
                     "vacated for redevelopment."),
           B.table("Tuas Port phases",
                   ["Phase", "Berths", "Capacity TEU/yr", "Land (ha)", "Reclamation", "First berths", "Status"],
                   [[p.get("phase"), p.get("berths"), p.get("capacity_teu_per_year"), p.get("land_hectares"),
                     (p.get("reclamation_start") or "") + ("→" + p["reclamation_complete"] if p.get("reclamation_complete") else ""),
                     p.get("first_berths_operational"), (p.get("status_note") or "").strip()] for p in phases],
                   fmt=["s", "int", "int", "int", "s", "s", "s"], width="g1")]
cons = PJ.get("terminal_consolidation") or []
if cons:
    bl.append(B.table("Terminal consolidation", ["Terminal", "Moves to Tuas by", "Note"],
                      [[c.get("terminal"), c.get("moves_to_tuas_by"), (c.get("note") or "").strip()] for c in cons],
                      fmt=["s", "s", "s"], width="g1"))

rank = PR.get("world_ranking") or []
if rank:
    bl.append(B.table("World standing, as officially claimed", ["Year", "Category", "Claim", "Publisher", ""],
                      [[r.get("year"), r.get("category"), r.get("claim"), r.get("publisher"), r.get("source_url")]
                       for r in rank], fmt=["s", "s", "s", "s", "url"], width="g1",
                      note="MPA publishes no numeric world-rank time series — only these dated statements."))

bl += [
    B.section("Changi", "Air traffic from the airport's own published statistics."),
    B.line("Passenger movements", AYRS, [B.s("Passengers", B2(pax), "#ef3340")], unit="passengers",
           width="g2", height=270, area=True,
           note=f"Peak: {peak_pax['v']/1e6:,.1f}m in {peak_pax['t']}." if peak_pax else None),
    B.line("Aircraft movements and airfreight", AYRS,
           [B.s("Aircraft movements", B2(atm), "#39a0ed"), B.s("Airfreight, tonnes", B2(frt), "#38c793")],
           unit="", width="g2", height=270),
]
if net:
    bl.append(B.kpis([
        B.kpi("Airlines", f"{net.get('airlines')}", asof=net.get("as_of", "")),
        B.kpi("Cities served", f"{net.get('cities_served')}", asof=net.get("as_of", "")),
        B.kpi("Countries / territories", f"{net.get('countries_territories')}", asof=net.get("as_of", "")),
        B.kpi("Weekly scheduled flights", f"{net.get('weekly_scheduled_flights'):,}", asof=net.get("as_of", "")),
        B.kpi("New city links in year", f"{net.get('new_city_links_in_year')}", asof=net.get("as_of", "")),
    ]))
if T5:
    facts = []
    for k, v in T5.items():
        if k.startswith("_"):
            continue
        if isinstance(v, dict):
            for k2, v2 in v.items():
                facts.append([f"{_label(k).title()} — {_label(k2)}", cell(v2, k2)])
        elif isinstance(v, list):
            for it in v:
                facts.append([_label(k).title(), cell(it, k)])
        else:
            facts.append([_label(k).title(), cell(v, k)])
    bl.append(B.table("Changi Terminal 5, as announced", ["Item", "Official statement"], facts,
                      fmt=["s", "s"], width="g1",
                      note="Only figures the government or Changi Airport Group has published. Where a row lists "
                           "several dated amounts, the cumulative total at the end is summed here from those "
                           "published amounts — it is the only derived number in the table."))

write_web("portair", extra={"blocks": bl}, coverage={"start": YRS[0], "end": max(T(teu), T(pax))},
          sources=u.sources("strat_port", "strat_port_projects", "strat_aviation_annual",
                            "strat_aviation_network", "strat_aviation_t5"),
          notes=["Port figures are MPA's published operational statistics; airport figures are Changi Airport Group's."])
ckpt_mark("build_portair", rows=len(YRS))
