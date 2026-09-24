"""Targets tab — guidance versus delivery. Every published national target with its measured
outcome, scored the way an earnings result is scored."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

T = u.rows("strat_targets")
EN = {s: u.all_series(s) for s in ("strat_energy_power", "strat_energy_climate",
                                   "strat_energy_transport", "strat_energy_water")}
AREA_LABEL = {"green_plan": "Green Plan 2030", "transport": "Transport", "housing": "Housing",
              "population": "Population", "education": "Education", "rd": "Research & development",
              "healthcare": "Healthcare", "wages": "Wages", "digital": "Digital"}
STATUS_TAG = {"on-track": "track", "met": "met", "behind": "behind", "missed": "miss",
              "achieved": "met", "unknown": "unk", None: "unk", "": "unk"}


def progress(t):
    """Share of the way from a sensible baseline to the target, where both numbers exist."""
    tv, av = u.num(t.get("target_value")), u.num(t.get("actual_value"))
    if not tv or av is None:
        return None
    return av / tv * 100


rows = []
for t in sorted(T, key=lambda t: (t.get("area") or "", t.get("target_year") or 0)):
    rows.append([
        AREA_LABEL.get(t.get("area"), (t.get("area") or "").title()),
        t.get("target_name"),
        t.get("agency"),
        u.num(t.get("target_value")) if u.num(t.get("target_value")) is not None else t.get("target_value"),
        t.get("unit"),
        t.get("target_year"),
        u.num(t.get("actual_value")) if u.num(t.get("actual_value")) is not None else t.get("actual_value"),
        t.get("actual_year"),
        (t.get("status") or "unknown").replace("-", " "),
        t.get("source_url"),
    ])

counts = {}
for t in T:
    counts[(t.get("status") or "unknown")] = counts.get((t.get("status") or "unknown"), 0) + 1
scored = [t for t in T if t.get("actual_value") is not None]
areas = sorted({AREA_LABEL.get(t.get("area"), t.get("area")) for t in T})

verdict = (
    f"<b>{len(T)}</b> published national targets are tracked here across <b>{len(areas)}</b> policy areas, of which "
    f"<b>{len(scored)}</b> have an officially measured actual to score against. "
    + " · ".join(f"<b>{n}</b> {k.replace('-', ' ')}" for k, n in sorted(counts.items(), key=lambda kv: -kv[1])) + ". "
    "Every row carries the government's own published target value and its own published outcome — where a ministry "
    "has never put a number on an ambition, it is listed as unavailable below rather than scored."
)

bl = [
    B.verdict("Promised versus delivered", verdict),
    B.kpis([B.kpi("Targets tracked", str(len(T))),
            B.kpi("With a measured actual", str(len(scored))),
            B.kpi("Policy areas", str(len(areas)))]
           + [B.kpi(k.replace("-", " ").title(), str(n)) for k, n in sorted(counts.items(), key=lambda kv: -kv[1])]),

    B.section("The scorecard",
              "Target value and target year as published by the owning agency; actual value and actual year as "
              "published in official statistics. Status is the agency's or is left unknown."),
    B.table("National targets", ["Area", "Target", "Agency", "Target", "Unit", "By", "Actual", "As of", "Status", ""],
            rows, fmt=["s", "s", "s", "n", "s", "s", "n", "s", "tag", "url"], width="g1"),
]

# progress bars where the units line up
prog = [{"name": f"{t.get('target_name')[:52]} ({t.get('target_year')})", "value": progress(t)}
        for t in T if progress(t) is not None]
if prog:
    prog.sort(key=lambda d: -d["value"])
    bl.append(B.rank("Latest actual as a share of the target", prog, unit="%", width="g1",
                     note="Above 100% is not automatically good — for emissions or waste the target is a ceiling, "
                          "not a floor. Read each row against its unit in the table."))

# --------------------------------------------------- supporting energy series
def pick(store, *needles):
    for n in needles:
        nl = n.lower()
        for k, v in store.items():
            if nl in k.lower():
                return v
    return None


solar = pick(EN["strat_energy_power"], "solar")
ghg = pick(EN["strat_energy_climate"], "ghg", "emission")
ev = pick(EN["strat_energy_transport"], "electric")
newater = pick(EN["strat_energy_water"], "newater")
gen_mix = [(k.split("/")[-1].strip(), v) for k, v in EN["strat_energy_power"].items()
           if any(f in k.lower() for f in ("natural gas", "petroleum", "coal", "solar", "waste"))]

if solar or ghg or ev:
    bl.append(B.section("The measured series behind the targets",
                        "Where a target has a matching official time series, here is the actual path."))
if solar:
    bl.append(B.line("Solar capacity deployed", [str(p["t"]) for p in solar],
                     [B.s("Installed capacity", [p["v"] for p in solar], "#f0a832")],
                     unit="", width="g2", height=260, area=True))
if ghg:
    bl.append(B.line("Greenhouse gas emissions", [str(p["t"]) for p in ghg],
                     [B.s("Emissions", [p["v"] for p in ghg], "#ef3340")], unit="", width="g2", height=260))
if ev:
    bl.append(B.line("Electric vehicles", [str(p["t"]) for p in ev],
                     [B.s("Electric vehicle population", [p["v"] for p in ev], "#38c793")],
                     unit="vehicles", width="g2", height=260, area=True))
if gen_mix:
    yrs = [str(p["t"]) for p in gen_mix[0][1]]
    bl.append(B.bar("Electricity generation by fuel", yrs,
                    [B.s(n, u.align(v, yrs)) for n, v in gen_mix], unit="", width="g2", height=270))
if newater:
    bl.append(B.line("NEWater", [str(p["t"]) for p in newater],
                     [B.s("NEWater", [p["v"] for p in newater], "#22d3ee")], unit="", width="g2", height=250,
                     note="Derived share of water sales — PUB publishes only a qualitative 'up to X% of demand' claim."))

write_web("targets", extra={"blocks": bl},
          coverage={"start": str(int(min((u.num(t.get("actual_year")) or 9999) for t in T))),
                    "end": str(int(max((u.num(t.get("target_year")) or 0) for t in T)))},
          sources=u.sources("strat_targets", "strat_energy_power", "strat_energy_climate",
                            "strat_energy_transport", "strat_energy_water"),
          notes=["Targets with no published numeric value — Healthier SG enrolment, Smart Nation, and the wage "
                 "targets — are deliberately absent: the ministries concerned have not published a number and year, "
                 "and nothing is invented to fill the gap.",
                 "Status labels are the owning agency's own assessment where it has made one."])
ckpt_mark("build_targets", rows=len(T))
