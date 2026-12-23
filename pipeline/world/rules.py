"""How numbers become words. Pure functions, no files: every label, verdict and pressure point on the site comes from here,
so the same number always says the same thing about every country. Nothing in this file names a country."""
import spec


# ---------------------------------------------------------------- derived measures
def pct_a_year(yearly, years=10, need=8):
    """Compound average of yearly growth rates over the last `years` years on file."""
    ys = sorted(yearly)[-years:]
    if len(ys) < need:
        return None
    x = 1.0
    for y in ys:
        x *= 1 + yearly[y] / 100
    return (x ** (1 / len(ys)) - 1) * 100


def drift(debt, budget, growth, cpi):
    """Points of GDP a year that the debt ratio moves at today's budget gap and growth in money terms (growth + inflation)."""
    g = (growth + cpi) / 100
    return -budget - debt * g / (1 + g)


def fuel_net(fx, fm, gx, gm, gdp):
    """Fuel exports less fuel imports, % of GDP. fx/fm = fuel share of goods exports/imports in %, the rest in dollars."""
    return (fx * gx - fm * gm) / gdp


# ---------------------------------------------------------------- where a number sits against its public yardstick
# Bands per measure: (from, to, word), None = open. The page tints cells, shades charts and writes its guide from this table.
CUTS = {
    "cpi": [(None, 0, "bad"), (0, 1, "watch"), (1, 3, "good"), (3, 5, "watch"), (5, None, "bad")],
    "debt": [(None, 60, "good"), (60, 100, "watch"), (100, None, "bad")],
    "budget": [(None, -6, "bad"), (-6, -3, "watch"), (-3, None, "good")],
    "drift": [(None, 0, "good"), (0, 1, "watch"), (1, None, "bad")],
    "room": [(None, 0, "bad"), (0, 1, "watch"), (1, None, "good")],
    "ca": [(None, -4, "bad"), (-4, 0, "watch"), (0, None, "good")],
    "growth": [(None, 0, "bad"), (0, 1, "watch"), (1, 3, "ok"), (3, None, "good")],
    "unemp": [(None, 5, "good"), (5, 7, "ok"), (7, 10, "watch"), (10, None, "bad")],
    "tfr": [(None, 1.3, "bad"), (1.3, 2.1, "watch"), (2.1, None, "good")],
    "age65": [(None, 14, "good"), (14, 20, "watch"), (20, None, "bad")],
    "fuelnet": [(None, -3, "bad"), (-3, 0, "watch"), (0, None, "good")],
    "energy": [(None, 0, "good"), (0, 40, "ok"), (40, 80, "watch"), (80, None, "bad")],
    "rnd": [(None, 1, "watch"), (1, 3, "ok"), (3, None, "good")],
    "law": [(None, 50, "bad"), (50, 60, "watch"), (60, 75, "ok"), (75, None, "good")],
    "stable": [(None, 50, "bad"), (50, 60, "watch"), (60, 75, "ok"), (75, None, "good")],
}
BEST_FIRST = ("good", "ok", "watch", "bad")


def status(k, v):
    """good · ok · watch · bad, or None where no public yardstick exists. On a boundary the kinder word wins."""
    if v is None or k not in CUTS:
        return None
    fits = {w for lo, hi, w in CUTS[k] if (lo is None or v >= lo) and (hi is None or v <= hi)}
    return next(w for w in BEST_FIRST if w in fits)


# ---------------------------------------------------------------- lines crossed since the year before
# measure · the line · what it means to have gone above it · to have dropped below it · which way is worse (1 up, -1 down) ·
# smallest move that counts (a wobble across a line is not news)
LINES = [
    ("debt", 100, "Government debt passed 100% of GDP", "Government debt fell back under 100% of GDP", 1, 0.5),
    ("debt", 60, "Government debt passed 60% of GDP", "Government debt fell back under 60% of GDP", 1, 0.5),
    ("budget", -3, "Budget gap back inside 3% of GDP", "Budget gap widened past 3% of GDP", -1, 0.3),
    ("ca", 0, "Now earns more abroad than it spends", "Now spends more abroad than it earns", -1, 0.3),
    ("ca", -4, "Gap with the world back inside 4% of GDP", "Gap with the world passed 4% of GDP", -1, 0.3),
    ("cpi", 3, "Inflation is above 3%", "Inflation is back under 3%", 1, 0.3),
    ("cpi", 1, "Inflation is back above 1%", "Inflation is under 1%", -1, 0.3),
    ("growth", 1, "Growth is back above 1%", "Growth has slipped under 1%", -1, 0.3),
    ("room", 0, "Growth has overtaken borrowing costs", "Borrowing costs have overtaken growth", -1, 0.3),
    ("tfr", 1.3, "Births back above 1.3 per woman", "Births fell under 1.3 per woman", -1, 0.01),
    ("age65", 20, "Now super-aged: a fifth are over 65", "No longer super-aged", 1, 0.1),
    ("age65", 14, "Now an aged society: 14% are over 65", "No longer an aged society", 1, 0.1),
]


def crossed(k, was, now):
    """(line, sentence, 'worse'|'better') for the last line of measure k passed between the two readings, or None."""
    hit = None
    for key, line, above, below, worse, least in LINES:
        if key != k or was is None or now is None or abs(now - was) < least or (was - line) * (now - line) >= 0:
            continue
        up = now > line
        if hit is None or abs(now - line) < abs(now - hit[0]):         # two lines passed at once: the nearer one is the news
            hit = (line, above if up else below, "worse" if (worse > 0) == up else "better")
    return hit


# ---------------------------------------------------------------- the count each question opens with
# question: (measure, test, "<n> of 30 ..." wording). us = the United States' own figure where the test needs it.
COUNTS = {
    "income": ("catchup", lambda v, us: v > us["catchup"], "raise income per head faster than the US"),
    "money": ("cpi", lambda v, us: v > 3, "have inflation above 3%"),
    "state": ("budget", lambda v, us: v < -3, "run a budget gap over 3% of GDP"),
    "world": ("ca", lambda v, us: v < 0, "spend more abroad than they earn"),
    "people": ("tfr", lambda v, us: v < 2.1, "have too few births to hold steady"),
    "staying": ("energy", lambda v, us: v > 50, "import over half of their energy"),
}


# ---------------------------------------------------------------- what kind of economy is it
TYPES = [
    ("hub", "Trading hub", "Trade is more than twice the size of the economy", lambda m: m("trade") > 200),
    ("energy", "Energy exporter", "Sells fuel worth over 2% of GDP more than it buys", lambda m: m("fuelnet") > 2),
    ("rising", "Catching up", "Income per head under half the US level, growing faster than the US", lambda m: m("gdppc") < 0.5 * m("us_gdppc") and m("catchup") > m("us_catchup")),
    ("factory", "Factory exporter", "Factories make over 16% of GDP and it earns a surplus with the world", lambda m: m("manuf") > 16 and m("ca") > 0),
    ("lender", "Net lender", "Earns at least 3% of GDP more from the world than it spends", lambda m: m("ca") >= 3),
    ("borrower", "Net borrower", "Spends at least 1% of GDP more abroad than it earns", lambda m: m("ca") <= -1),
    ("even", "Balanced", "Earns about what it spends abroad", lambda m: m("ca") is not None),
]


def kind(get):
    """First rule that fits, top to bottom. A rule whose inputs are missing is skipped."""
    for k, label, rule, test in TYPES:
        try:
            if test(get):
                return {"k": k, "t": label, "why": rule}
        except TypeError:                                              # a missing measure (None) cannot satisfy a rule
            continue
    return None


# ---------------------------------------------------------------- strengths and pressure points
def f1(v):
    return f"{abs(v):.1f}".rstrip("0").rstrip(".") if abs(v) < 10 else f"{abs(v):.0f}"


# key · when it counts · short phrase for the one-line verdict · title · the "so what", with worked numbers
PRESSURE = [
    ("tfr", lambda x: x["tfr"] < 1.6, "too few births", "Too few births",
     lambda x: f"At {x['tfr']:.2f} births per woman, each generation is about {x['tfr'] / 2.1 * 100:.0f}% the size of the one before."),
    ("age65", lambda x: x["age65"] >= 20, "an ageing workforce", "An old population",
     lambda x: f"{x['support']:.1f} people of working age for each person over 65" + (f", down from {x['support10']:.1f} ten years ago." if x.get("support10") else ".")),
    ("energy", lambda x: x["energy"] >= 60, "imported energy", "Energy comes from abroad",
     lambda x: f"Buys {'all' if x['energy'] >= 99.5 else f'{x['energy']:.0f}%'} of its energy abroad, so an oil or gas shock reaches prices and the currency first."),
    ("debt", lambda x: x["debt"] > 100 or (x["debt"] > 60 and x["drift"] > 0), "heavy public debt", "Heavy public debt",
     lambda x: f"Owes {x['debt']:.0f}% of GDP: one extra point of interest costs {f1(x['debt'] / 100)}% of GDP a year once it has all rolled over. "
               + (f"At today's gap and growth the ratio climbs {f1(x['drift'])} points a year." if x["drift"] >= 0.5 else
                  f"At today's gap and growth the ratio falls {f1(x['drift'])} points a year." if x["drift"] <= -0.5 else "At today's gap and growth the ratio holds steady.")),
    ("budget", lambda x: x["budget"] < -3, "a wide budget gap", "A wide budget gap",
     lambda x: f"The state spends {f1(x['budget'])}% of GDP more than it takes in; the EU's limit is 3%."),
    ("ca", lambda x: x["ca"] < -2.5, "reliance on foreign money", "Lives on foreign money",
     lambda x: f"Needs {f1(x['ca'])}% of GDP a year from abroad; if that slows, the currency takes the strain."),
    ("cpi", lambda x: x["cpi"] > 4 or x["cpi"] < 1, None, None, None),            # wording depends on the side: see INFLATION
    ("growth", lambda x: x["growth"] < 1, "a stalling economy", "Hardly growing",
     lambda x: f"Output is {'down' if x['growth'] < 0 else 'up only'} {f1(x['growth'])}% on a year ago."),
    ("catchup", lambda x: x["catchup"] < x["us_catchup"] / 2, "stalled incomes", "Incomes have stalled",
     lambda x: f"Output per person has {'shrunk' if x['catchup'] < 0 else 'grown only'} {f1(x['catchup'])}% a year over ten years; the US managed {f1(x['us_catchup'])}%."),
    ("unemp", lambda x: x["unemp"] >= 8, "high unemployment", "Too many out of work",
     lambda x: f"{x['unemp']:.1f}% of the workforce wants a job and has none; the EU's alert level is 10%."),
    ("law", lambda x: x["law"] < 55, "weak rule of law", "Weak rule of law",
     lambda x: f"Scores {x['law']:.0f} of 100 on courts, contracts and property rights, {x['rank_law']} of 30."),
    ("stable", lambda x: x["stable"] < 53, "political risk", "Political risk",
     lambda x: f"Scores {x['stable']:.0f} of 100 on political stability, {x['rank_stable']} of 30."),
    ("hh_debt", lambda x: x["hh_debt"] >= 90, "indebted households", "Households owe a lot",
     lambda x: f"Households owe {x['hh_debt']:.0f}% of GDP, so a rate rise bites quickly."),
    ("room", lambda x: x["room"] < 0, "borrowing costs above growth", "Borrowing costs more than growth brings",
     lambda x: f"The state borrows at {x['y10']:.1f}% while the economy grows {x['nominal']:.1f}% in money terms, so old debt snowballs."),
    ("rnd", lambda x: x["rnd"] < 1, "thin research spending", "Little spent on research",
     lambda x: f"{x['rnd']:.1f}% of GDP goes into research; the EU aims for 3%."),
]
INFLATION = {
    "hot": ("high inflation", "Prices are rising fast", lambda x: f"Inflation is {x['cpi']:.1f}%, so the central bank has little room to cut rates."),
    "cold": ("flat prices", "Prices are barely rising", lambda x: f"Inflation is {x['cpi']:.1f}%: demand at home is weak, and debts do not shrink on their own."),
}
STRENGTH = [
    ("gdppc", lambda x: x["gdppc"] >= 75000, "very high incomes", "Very high incomes",
     lambda x: f"${x['gdppc'] / 1000:.0f}k a head once prices are evened out, {x['rank_gdppc']} of 30."),
    ("catchup", lambda x: x["catchup"] >= 3, "fast-rising incomes", "Incomes rising fast",
     lambda x: f"Output per person has grown {x['catchup']:.1f}% a year for ten years; at that pace it doubles in {70 / x['catchup']:.0f}."),
    ("growth", lambda x: x["growth"] >= 4, "fast growth", "Growing fast now",
     lambda x: f"Output is up {f1(x['growth'])}% on a year ago, {x['rank_growth']} of 30."),
    ("debt", lambda x: x["debt"] < 40, "low public debt", "Low public debt",
     lambda x: f"The state owes {x['debt']:.0f}% of GDP, so it has room to borrow in a crisis."),
    ("budget", lambda x: x["budget"] > 0.5, "a budget in surplus", "Budget in surplus",
     lambda x: f"The state takes in {f1(x['budget'])}% of GDP more than it spends."),
    ("ca", lambda x: x["ca"] >= 4, "a surplus with the world", "Earns more than it spends abroad",
     lambda x: f"A current-account surplus of {f1(x['ca'])}% of GDP: it lends to the world instead of borrowing."),
    ("energy", lambda x: x["energy"] < 0, "energy to sell", "Energy to sell",
     lambda x: "Produces more energy than it uses" + (f"; oil and gas 10% dearer would add about {f1(x['fuelnet'] / 10)}% of GDP." if x.get("fuelnet", 0) >= 0.5 else ".")),
    ("rnd", lambda x: x["rnd"] >= 3, "heavy research spending", "Spends heavily on research",
     lambda x: f"{x['rnd']:.1f}% of GDP goes into research, {x['rank_rnd']} of 30."),
    ("law", lambda x: x["law"] >= 78, "strong rule of law", "Strong rule of law",
     lambda x: f"Scores {x['law']:.0f} of 100 on courts, contracts and property rights, {x['rank_law']} of 30."),
    ("age65", lambda x: x["age65"] < 11, "a young population", "A young population",
     lambda x: f"{x['support']:.0f} people of working age for each person over 65."),
    ("hitech", lambda x: x["hitech"] >= 28, "high-tech exports", "Sells high technology",
     lambda x: f"{x['hitech']:.0f}% of its factory exports are high-tech, {x['rank_hitech']} of 30."),
    ("migr1000", lambda x: x["migr1000"] >= 5, "steady arrivals", "People keep arriving",
     lambda x: f"Net arrivals of {f1(x['migr1000'])} per 1,000 people a year help make up for missing births."),
    ("room", lambda x: x["room"] >= 3, "growth well above borrowing costs", "Growth beats borrowing costs",
     lambda x: f"The economy grows {x['nominal']:.1f}% in money terms against a {x['y10']:.1f}% borrowing cost, so old debt melts."),
    ("unemp", lambda x: x["unemp"] < 3, "full employment", "Nearly everyone has work",
     lambda x: f"Unemployment is {x['unemp']:.1f}%, {x['rank_unemp']} lowest of 30."),
]


# When fewer than two rows of a table apply, the country's best (or worst) showing among the 30 is stated as just that: a rank.
RELATIVE = {
    "strong": {"life": "long lives", "gini": "evenly spread incomes", "unemp": "low unemployment", "hh_debt": "low household debt", "stable": "a stable society",
               "law": "solid rule of law", "growth": "better growth than most", "tfr": "more births than most", "rnd": "solid research spending",
               "gdppc": "good incomes", "output_worker": "productive workers", "energy": "less imported energy than most", "budget": "a tighter budget than most", "room": "growth above borrowing costs"},
    "weak": {"growth": "slower growth than most", "gini": "uneven incomes", "life": "shorter lives", "rnd": "thin research spending", "output_worker": "low output per worker",
             "stable": "a less settled society", "interest": "a large interest bill", "hh_debt": "indebted households", "energy": "imported energy", "catchup": "slow income growth"},
}


def points(table, x, extreme, muted=(), top=4):
    """The rows of `table` that apply to this country, most unusual among the 30 first. `extreme(k)` is how far out the
    country sits on that measure: 1 = the most extreme of the 30 in the direction this table is about."""
    out = []
    for k, test, phrase, title, so in table:
        if k in muted or x.get(k) is None:
            continue
        try:
            if not test(x):
                continue
            if k == "cpi":
                phrase, title, so = INFLATION["hot" if x["cpi"] > 4 else "cold"]
            out.append({"k": k, "p": phrase, "t": title, "so": so(x), "x": round(extreme(k), 3)})
        except (KeyError, TypeError):                                  # a sentence that needs a missing number is not written
            continue
    out.sort(key=lambda r: -r["x"])
    return out[:top]


def fill(rows, side, x, extreme, muted, label, taken=(), need=2):
    """Top `rows` up to `need` with the measures this country ranks furthest out on (upper third of the 30 only)."""
    used = {r["k"] for r in rows} | set(taken) | set(muted)
    more = sorted((k for k in RELATIVE[side] if k not in used and x.get(k) is not None and extreme(k) >= 0.67), key=lambda k: -extreme(k))
    for k in more[:max(0, need - len(rows))]:
        p = RELATIVE[side][k]
        rows.append({"k": k, "p": p, "t": p[:1].upper() + p[1:], "so": f"{label(k)}: {x['rank_' + k]} of 30.", "x": round(extreme(k), 3)})
    return rows


def sentence(strong, weak):
    """One line, from the two most unusual points on each side."""
    a, b = " and ".join(p["p"] for p in strong[:2]), " and ".join(p["p"] for p in weak[:2])
    line = f"{a}; held back by {b}" if a and b else a or (f"held back by {b}" if b else "no measure stands out either way")
    return line[:1].upper() + line[1:] + "."
