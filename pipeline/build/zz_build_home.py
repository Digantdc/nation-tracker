"""Home tab — the verdict-first national scorecard.

Runs last. It reads every other tab's built JSON rather than the raw data, so it always
reflects exactly what the site is showing, and it never needs updating when a tab changes.
"""
import sys, os, json, glob, re, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, WEB, ROOT, ckpt_mark, now_sgt
import blocks as B

TABS = {}
for p in glob.glob(os.path.join(WEB, "*.json")):
    name = os.path.basename(p)[:-5]
    if name.startswith("_") or name in ("home", "regions_geo"):
        continue
    try:
        TABS[name] = json.load(open(p))
    except Exception:
        pass

LABEL = {"pnl": "P&L", "balance": "Balance Sheet", "ministries": "Ministries", "capex": "Capex",
         "politics": "Politics", "population": "Population", "income": "Income", "housing": "Housing",
         "transport": "Transport", "portair": "Port & Air", "defence": "Defence", "money": "MAS & Money",
         "economy": "Economy", "targets": "Targets", "regions": "Regions", "peers": "Peers",
         "health": "Health", "education": "Education", "resilience": "Resilience"}


def kpi_of(tab, *label_bits):
    """Find a KPI tile in a built tab by label."""
    doc = TABS.get(tab)
    if not doc:
        return None
    for b in doc.get("blocks", []):
        if b.get("type") == "kpis":
            for k in b["items"]:
                lab = k["label"].lower()
                if all(bit.lower() in lab for bit in label_bits):
                    return k
    return None


def verdict_of(tab):
    doc = TABS.get(tab)
    for b in (doc or {}).get("blocks", []):
        if b.get("type") == "verdict":
            return b
    return None


PICK = [
    ("pnl", ("overall budget",), "Budget balance"),
    ("pnl", ("operating revenue",), "Revenue"),
    ("pnl", ("nirc",), "Investment returns"),
    ("balance", ("issued for spending",), "Debt that funds spending"),
    ("economy", ("nominal gdp",), "GDP"),
    ("economy", ("cpi inflation",), "Inflation"),
    ("economy", ("unemployment",), "Unemployment"),
    ("money", ("sgd per usd",), "SGD / USD"),
    ("money", ("10-year",), "10-year SGS"),
    ("money", ("household debt",), "Household debt / GDP"),
    ("population", ("total population",), "Population"),
    ("income", ("median household",), "Median household income"),
    ("housing", ("resale price index",), "HDB resale index"),
    ("transport", ("coe", "cat a"), "COE Cat A"),
    ("portair", ("container",), "Container throughput"),
    ("defence", ("defence budget",), "Defence budget"),
]
tiles = []
for tab, bits, rename in PICK:
    k = kpi_of(tab, *bits)
    if k:
        tiles.append({**k, "label": rename})

# ---- national narrative, stitched from the tabs that exist
def num_of(tab, *bits):
    k = kpi_of(tab, *bits)
    if not k:
        return None
    try:
        return float(str(k["value"]).replace(",", ""))
    except Exception:
        return None


bits = []
bal, rev, nirc = num_of("pnl", "overall budget"), num_of("pnl", "operating revenue"), num_of("pnl", "nirc")
if bal is not None:
    fy = (kpi_of("pnl", "overall budget") or {}).get("asof", "")
    bits.append(f"The {fy} budget runs a <b>{'surplus' if bal >= 0 else 'deficit'} of S${abs(bal):,.1f}b</b> on "
                f"revenue of <b>S${rev:,.1f}b</b>, with <b>S${nirc:,.1f}b</b> of that spending power coming from "
                f"returns on past reserves rather than from tax.")
g, cpi, un = num_of("economy", "nominal gdp"), num_of("economy", "cpi inflation"), num_of("economy", "unemployment")
if g is not None:
    bits.append(f"The economy behind it is <b>S${g:,.0f}b</b>, inflation <b>{cpi:.1f}%</b>, "
                f"unemployment <b>{un:.1f}%</b>.")
usd, y10, hh = num_of("money", "sgd per usd"), num_of("money", "10-year"), num_of("money", "household debt")
if usd is not None:
    bits.append(f"The currency sits at <b>S${usd:.3f}</b> to the dollar with the ten-year at <b>{y10:.2f}%</b>"
                + (f", and households carry debt worth <b>{hh:.0f}% of GDP</b>." if hh else "."))
pop = num_of("population", "total population")
if pop is not None:
    bits.append(f"<b>{pop:,.2f}m</b> people live here.")

built = sorted(TABS)
pending = [t for t in LABEL if t not in TABS]

# ---- freshness / provenance table
fr_rows = []
for t in sorted(TABS, key=lambda x: LABEL.get(x, x)):
    m = TABS[t].get("meta", {})
    cov = m.get("coverage") or {}
    fr_rows.append([LABEL.get(t, t),
                    f"{cov.get('start','—')} → {cov.get('end','—')}",
                    len(m.get("sources", [])),
                    len(TABS[t].get("blocks", [])),
                    str(m.get("generated", ""))[:16].replace("T", " ")])

# ---- named gaps, read straight out of the lanes' own source registers
gaps = []
for f in sorted(glob.glob(os.path.join(ROOT, "docs", "SOURCES*.md"))):
    txt = open(f, errors="ignore").read()
    m = re.search(r"##\s*NOT AVAILABLE(.*?)(?=\n##\s|\Z)", txt, re.S | re.I)
    if not m:
        continue
    lane = os.path.basename(f).replace("SOURCES_", "").replace(".md", "").upper()
    # Entries wrap across lines in these files; a new entry starts at a bullet or table row.
    entries, cur = [], ""
    for line in m.group(1).splitlines():
        raw = line.rstrip()
        if not raw.strip() or raw.lstrip().startswith("#") or "---" in raw:
            if cur: entries.append(cur); cur = ""
            continue
        if re.match(r"^\s*([-*+]|\d+\.|\|)\s", raw):
            if cur: entries.append(cur)
            # strip ONLY the bullet/table marker: a character-class lstrip also ate the
            # leading "3-" of entries like "3-month SGS Treasury Bill yield".
            cur = re.sub(r"^\s*([-*+]|\d+\.|\|)\s+", "", raw.strip()).strip()
        else:
            cur += " " + raw.strip()
    if cur: entries.append(cur)
    for e in entries:
        e = re.sub(r"\s+", " ", re.sub(r"\*\*|`", "", e)).strip(" |")
        if len(e) > 30:
            gaps.append([lane, e[:400]])

bl = [
    B.verdict("Singapore, read as a company",
              " ".join(bits) or "Run the pipeline to populate the scorecard."),
]
if tiles:
    bl.append(B.kpis(tiles))

bl += [
    B.section("The five questions this platform answers"),
    B.html("""<div class="grid g3">
      <div class="card"><h3>1 · How does it earn and spend?</h3><div class="note">Revenue by line, expenditure by
        ministry, the primary balance and the investment returns that close the gap.</div>
        <div class="legend"><a href="#pnl">P&amp;L</a> · <a href="#balance">Balance Sheet</a> · <a href="#ministries">Ministries</a></div></div>
      <div class="card"><h3>2 · Who decides, who is accountable?</h3><div class="note">Cabinet, every MP, every
        constituency, five general elections, town councils and the statutory boards.</div>
        <div class="legend"><a href="#politics">Politics</a> · <a href="#regions">Regions</a></div></div>
      <div class="card"><h3>3 · What is being built, and where?</h3><div class="note">The capital budget, the rail
        and port pipeline, and the map that shows which authority owns which ground.</div>
        <div class="legend"><a href="#capex">Capex</a> · <a href="#map">Map 3D</a> · <a href="#portair">Port &amp; Air</a> · <a href="#transport">Transport</a></div></div>
      <div class="card"><h3>4 · Promised versus delivered</h3><div class="note">Every published national target with
        its measured outcome, scored the way an earnings result is scored.</div>
        <div class="legend"><a href="#targets">Targets</a></div></div>
      <div class="card"><h3>5 · The state of the population</h3><div class="note">Who lives here, what they earn,
        what they own, what they owe, and how that differs by district.</div>
        <div class="legend"><a href="#population">Population</a> · <a href="#income">Income</a> · <a href="#housing">Housing</a> · <a href="#money">Money</a></div></div>
      <div class="card"><h3>Rules of the house</h3><div class="note">Official Singapore publishers only. Every figure
        carries its source and retrieval date. Derived numbers are labelled. Where no official series exists, the gap
        is named rather than filled.</div></div></div>"""),

    B.section("What the platform holds", "Coverage, provenance and build time for every tab."),
    B.table("Tabs built", ["Tab", "Coverage", "Sources", "Blocks", "Built"], fr_rows,
            fmt=["s", "s", "int", "int", "s"], width="g1",
            foot=("Pending: " + ", ".join(LABEL[t] for t in pending) + "." if pending else "All tabs built.")),
]

if gaps:
    bl += [B.section("Named gaps", "Things asked for that no official Singapore source publishes. Recorded rather "
                     "than estimated — this list is as much a part of the answer as the data."),
           B.table("No official series exists", ["Lane", "Gap"], gaps, fmt=["s", "s"], width="g1")]

allsrc = {}
for t in TABS.values():
    for s in t.get("meta", {}).get("sources", []):
        if s.get("url"):
            allsrc[s["url"]] = s

SRC_CAP = 40                       # the home footer lists a sample, not the register
src_sorted = sorted(allsrc.values(), key=lambda s: s.get("name", ""))
src_shown = min(SRC_CAP, len(src_sorted))
SRC_CLAIM = f"{src_shown} shown of {len(allsrc)}"

write_web("home", extra={"blocks": bl},
          coverage={"start": "FY1997 / 1960 (earliest series)", "end": datetime.date.today().isoformat()},
          sources=src_sorted[:SRC_CAP],
          notes=[f"{len(TABS)} tabs built from {len(allsrc)} distinct official endpoints.",
                 f"The source list on this tab is a sample: {SRC_CLAIM} endpoints, alphabetical by "
                 f"publisher name. Every tab carries its own complete source list."])

# header badge text
p = os.path.join(WEB, "home.json")
doc = json.load(open(p))
doc["meta"]["stats"] = f"{len(TABS)} tabs · {len(allsrc)} sources ({SRC_CLAIM} listed here)"
json.dump(doc, open(p, "w"), separators=(",", ":"), default=str)
ckpt_mark("build_home", rows=len(TABS))
print(f"  home: {len(TABS)} tabs, {len(allsrc)} sources ({SRC_CLAIM} listed), "
      f"{len(tiles)} tiles, {len(gaps)} named gaps")
