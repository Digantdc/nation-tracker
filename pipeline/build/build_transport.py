"""Transport & Cars tab — the price of the right to own a car, the fleet it buys, and the rail
network being built to make it unnecessary."""
import sys, os, json, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark, GEO
import blocks as B

COE = u.all_series("society_coe")
VEH = u.all_series("society_vehicles")
VROWS = u.rows("society_vehicles")
LIFE = u.all_series("society_lifestyle")
EN = u.all_series("strat_energy_transport")
Y0 = 2005


def pick(store, *needles):
    for n in needles:
        nl = n.lower()
        for k, v in store.items():
            if nl in k.lower():
                return v
    return None


# LTA publishes a "prevailing" premium for some categories only; fall back to the 1st-bidding
# premium for the rest so every category is on the same chart.
CATS = [("Cat A · cars ≤1600cc / 97kW", "Cars Up To 1600cc And 97kW", "#ef3340"),
        ("Cat B · cars >1600cc / 97kW", "Cars Above 1600cc Or 97kW", "#f0a832"),
        ("Cat C · goods vehicles & buses", "Goods Vehicles & Buses", "#38c793"),
        ("Cat D · motorcycles", "Motorcycles", "#39a0ed"),
        ("Cat E · open", "Open Category", "#a78bfa")]
coe_series, coe_last = [], {}
base = None
for lbl, needle, col in CATS:
    cands = [pick(COE, f"{needle}, Prevailing Quota Premium"),
             pick(COE, f"{needle}, Quota Premium, 2nd Bidding"),
             pick(COE, f"{needle}, Quota Premium, 1st Bidding")]
    cands = [c for c in cands if c]
    # some vintages stop early; take whichever candidate runs furthest
    s = max(cands, key=lambda c: str(c[-1]["t"])) if cands else None
    if s:
        s = [p for p in s if u.yr(p["t"]) >= Y0]
        base = base or [str(p["t"]) for p in s]
        coe_series.append(B.s(lbl, u.align(s, base), col))
        coe_last[lbl] = s[-1]
COE_T = base or []

quota = pick(COE, "Total Quota, 1st Bidding")
bids = pick(COE, "Total Bids Received, 1st Bidding")
succ = pick(COE, "Total Successful Bids, 1st Bidding")
q_t = [str(p["t"]) for p in (quota or []) if u.yr(p["t"]) >= Y0]

VTYPES = [("Private & company cars", "Total > Private & Company Cars"), ("Private hire cars", "Private Hire Cars"),
          ("Motorcycles & scooters", "Motorcycles & Scooters"), ("Goods & other vehicles", "Goods"),
          ("Buses", "Total > Buses"), ("Taxis", "Total > Taxis")]
veh_series, veh_mix = [], []
veh_tot = pick(VEH, "by_type_annual / Total /")
VYRS = [str(y) for y in range(Y0, u.yr(veh_tot[-1]["t"]) + 1)] if veh_tot else []
for lbl, needle in VTYPES:
    s = pick(VEH, "by_type_annual / " + needle)
    if s:
        veh_series.append(B.s(lbl, u.align(s, VYRS)))
        veh_mix.append({"name": lbl, "value": s[-1]["v"]})

own = pick(LIFE, "car_ownership_rate_per_household")
ev = pick(EN, "electric")

# top makes, latest year
mk = collections.Counter()
ylatest = max((r["year"] for r in VROWS), default=None)
for r in VROWS:
    if r.get("year") == ylatest:
        mk[r["make"]] += u.num(r.get("number")) or 0
top_makes = [{"name": m.title(), "value": n} for m, n in mk.most_common(20)]

# rail pipeline straight off the map layer
future = []
try:
    g = json.load(open(os.path.join(GEO, "mrt_future.geojson")))
    seen = set()
    for f in g["features"]:
        p = f["properties"]
        key = (p.get("station"), p.get("line"))
        if p.get("station") and key not in seen:
            seen.add(key)
            future.append([p.get("line"), p.get("stage"), p.get("station"), p.get("local_code"),
                           p.get("target_year"), p.get("ground_level"), p.get("status")])
except Exception:
    pass
future.sort(key=lambda r: (str(r[0]), str(r[4]), str(r[2])))


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=0): return None if x is None else f"{x:,.{d}f}"


catA, catB = coe_last.get(CATS[0][0]), coe_last.get(CATS[1][0])
cars = pick(VEH, "by_type_annual / Total > Private & Company Cars")
verdict = (
    f"A certificate of entitlement to own a category-A car costs <b>S${catA['v']:,.0f}</b> ({catA['t']}) and a "
    f"category-B car <b>S${catB['v']:,.0f}</b> — before the car. That is the licence alone, valid ten years, and it "
    f"is <b>{catA['v']/coe_series[0]['values'][0]:.1f}×</b> what it cost in {COE_T[0]}. "
    f"There are <b>{L(veh_tot):,.0f}</b> vehicles on the road, of which <b>{L(cars):,.0f}</b> are private and "
    f"company cars — roughly <b>{L(own):.2f} cars per resident household</b>. "
    + (f"Electric vehicles number <b>{L(ev):,.0f}</b> ({T(ev)}). " if ev else "")
    + (f"<b>{len({r[2] for r in future})}</b> new rail stations are under construction or announced across "
       f"<b>{len({r[0] for r in future})}</b> lines." if future else "")
)

bl = [
    B.verdict(f"Getting around, {catA['t']}", verdict),
    B.kpis([
        B.kpi("COE Cat A", V(catA["v"]), unit="S$", asof=catA["t"]),
        B.kpi("COE Cat B", V(catB["v"]), unit="S$", asof=catB["t"]),
        B.kpi("COE Cat D · motorcycle", V(coe_last.get(CATS[3][0], {}).get("v")), unit="S$",
              asof=coe_last.get(CATS[3][0], {}).get("t", "")),
        B.kpi("COE Cat E · open", V(coe_last.get(CATS[4][0], {}).get("v")), unit="S$",
              asof=coe_last.get(CATS[4][0], {}).get("t", "")),
        B.kpi("Vehicles on the road", V(L(veh_tot)), asof=T(veh_tot)),
        B.kpi("Private & company cars", V(L(cars)), asof=T(cars)),
        B.kpi("Cars per household", V(L(own), 2), asof=T(own)),
        B.kpi("Electric vehicles", V(L(ev)), asof=T(ev)),
    ]),

    B.section("The Certificate of Entitlement",
              "Singapore does not tax car ownership so much as auction it. A fixed quota of certificates is bid for "
              "twice a month; the price clears wherever demand puts it, and it is the purest available measure of "
              "how tightly the state rations road space."),
    B.line("COE quota premium by category", COE_T, coe_series, unit="S$", width="g1", height=310),
]
if quota:
    bl.append(B.line("Quota, bids and successful bids", q_t,
                     [B.s("Quota", u.align(quota, q_t), "#39a0ed"),
                      B.s("Bids received", u.align(bids, q_t), "#ef3340"),
                      B.s("Successful bids", u.align(succ, q_t), "#38c793")],
                     unit="certificates", width="g1", height=280,
                     note="When bids received run far above quota the premium spikes. The quota itself is policy."))

bl += [
    B.section("The fleet"),
    B.bar("Vehicle population by type", VYRS, veh_series, unit="vehicles", width="g2", height=290),
    B.donut(f"Fleet mix, {T(veh_tot)}", veh_mix, unit="vehicles", width="g2", center=f"{L(veh_tot)/1000:,.0f}k"),
    B.line("Cars per resident household", [str(p["t"]) for p in own if u.yr(p["t"]) >= 1980],
           [B.s("Cars per household", [p["v"] for p in own if u.yr(p["t"]) >= 1980], "#f0a832")],
           unit="", width="g2", height=260, area=True,
           note="Derived from the car population and the resident household count."),
]
if ev:
    bl.append(B.line("Electric vehicle population", [str(p["t"]) for p in ev],
                     [B.s("Electric vehicles", [p["v"] for p in ev], "#38c793")],
                     unit="vehicles", width="g2", height=260, area=True))
if top_makes:
    bl.append(B.rank(f"Vehicle population by make, {ylatest}", top_makes, unit="vehicles", width="g1"))

if future:
    bl += [B.section("The rail network being built",
                     "Stations under construction or announced, from LTA's published rail plans. These are drawn on "
                     "the <a href='#map'>3D map</a> as the dashed green layer."),
           B.table("Rail pipeline", ["Line", "Stage", "Station", "Code", "Target", "Level", "Status"],
                   future, fmt=["s", "s", "s", "s", "s", "s", "s"], width="g1",
                   foot="Line-level facts (which lines, phases, target years) are LTA's. Station rosters for the "
                        "Jurong Region, Cross Island and Thomson-East Coast extensions were completed from "
                        "non-official references where LTA has not published a full list — flagged in "
                        "docs/SOURCES_GEO.md and treated as indicative.")]

write_web("transport", extra={"blocks": bl}, coverage={"start": COE_T[0] if COE_T else "", "end": catA["t"]},
          sources=u.sources("society_coe", "society_vehicles", "society_lifestyle", "strat_energy_transport"),
          notes=["COE figures are LTA bidding results as published on data.gov.sg; the prevailing quota premium is "
                 "the series shown where available.",
                 "Cars per household is derived here from the car population and SingStat's resident household count."])
ckpt_mark("build_transport", rows=len(COE_T))
