"""Home tab (China) + the tab manifest (_tabs.json) the shell reads. Runs last."""
import sys, os, json, glob, re
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from cn_build_lib import _PIPE
from common import write_web, WEB, ROOT, ckpt_mark, now_sgt
import blocks as B

# Parity with the Singapore tracker: same tab family, same order. A tab appears only once its
# builder has written web/data/cn/<id>.json; "fiscal" is the pre-parity budget tab and is dropped
# from the manifest when pnl.json exists (its content moved into P&L / Balance Sheet / Ministries).
LABEL = {"pnl": "P&L", "balance": "Balance Sheet", "ministries": "Ministries", "capex": "Capex",
         "politics": "Politics", "people": "People", "ethnicity": "Ethnicity", "languages": "Languages",
         "health": "Health", "education": "Education", "income": "Income", "housing": "Housing",
         "transport": "Transport", "portair": "Port & Air", "defence": "Defence", "money": "PBOC & Money",
         "economy": "Economy", "resilience": "Resilience", "targets": "Targets", "provinces": "Provinces",
         "peers": "Peers", "fiscal": "Fiscal"}
ORDER = ["home", "pnl", "balance", "ministries", "capex", "map", "politics", "people", "ethnicity", "languages",
         "health", "education", "income", "housing", "transport", "portair", "defence", "money", "economy",
         "resilience", "targets", "provinces", "peers", "fiscal"]
tabs = {}
for p in glob.glob(os.path.join(WEB, "*.json")):
    b = os.path.basename(p)[:-5]
    if b.startswith("_") or b == "home": continue
    try: tabs[b] = json.load(open(p))
    except Exception: continue
have_map = os.path.exists(os.path.join(ROOT, "data", "cn", "geo", "provinces.geojson"))
manifest = [{"id": "home", "label": "Home"}]
for t in ORDER[1:]:
    if t == "map" and have_map: manifest.append({"id": "map", "label": "Map 3D", "special": "map"})
    elif t == "fiscal" and "pnl" in tabs: continue
    elif t in tabs: manifest.append({"id": t, "label": LABEL.get(t, t.title())})
with open(os.path.join(WEB, "_tabs.json"), "w") as f:
    json.dump({"generated": now_sgt(), "tabs": manifest}, f)

# tiles: the first kpis block of each tab, renamed with the tab as context
tiles, allsrc = [], {}
PICK = {"pnl": 3, "balance": 2, "people": 3, "economy": 3, "fiscal": 2, "ethnicity": 2, "languages": 1, "provinces": 1,
        "health": 1, "education": 1, "income": 1, "money": 1, "defence": 1, "politics": 1}
for t in ORDER:
    d = tabs.get(t)
    if not d: continue
    for s in d.get("meta", {}).get("sources", []): allsrc[s.get("url") or s.get("name")] = s
    k = next((b for b in d.get("blocks", []) if b.get("type") == "kpis"), None)
    if k:
        seen = {(x.get("value"), x.get("unit")) for x in tiles}     # the same figure must not appear twice
        for x in k["items"]:
            if len([y for y in tiles if y.get("_tab") == t]) >= PICK.get(t, 2): break
            if (x.get("value"), x.get("unit")) in seen: continue
            tiles.append({**x, "_tab": t}); seen.add((x.get("value"), x.get("unit")))
# named gaps from the lanes' registers
gaps = []
for f in sorted(glob.glob(os.path.join(ROOT, "docs", "cn", "SOURCES*.md"))):
    txt = open(f, errors="ignore").read()
    m = re.search(r"##\s*NOT AVAILABLE(.*?)(?=\n##\s|\Z)", txt, re.S | re.I)
    if not m: continue
    lane = os.path.basename(f).replace("SOURCES_", "").replace(".md", "").upper()
    entries, cur = [], ""
    for line in m.group(1).splitlines():
        raw = line.rstrip()
        if not raw.strip() or raw.lstrip().startswith("#") or "---" in raw:
            if cur: entries.append(cur); cur = ""
            continue
        if re.match(r"^\s*([-*+]|\d+\.|\|)\s", raw):
            if cur: entries.append(cur)
            cur = re.sub(r"^\s*([-*+]|\d+\.|\|)\s+", "", raw.strip())
        else: cur += " " + raw.strip()
    if cur: entries.append(cur)
    for e in entries:
        e = re.sub(r"\s+", " ", re.sub(r"\*\*|`", "", e)).strip(" |")
        if len(e) > 30: gaps.append([lane, e[:400]])
rows = [[d["meta"].get("tab", t), LABEL.get(t, t), f"{d['meta'].get('coverage', {}).get('start', '')} → {d['meta'].get('coverage', {}).get('end', '')}",
         len(d["meta"].get("sources", [])), len(d.get("blocks", [])), str(d["meta"].get("generated", ""))[:16].replace("T", " ")]
        for t, d in sorted(tabs.items())]
people = tabs.get("people"); econ = tabs.get("economy")
def kv(d, label):
    if not d: return None
    for b in d.get("blocks", []):
        if b.get("type") == "kpis":
            for i in b["items"]:
                if i["label"] == label: return i
    return None
P, G, GR, UR = kv(people, "Population"), kv(econ, "GDP"), kv(econ, "GDP per head"), kv(people, "Urban share")
verdict = ("China, read as a company: " +
           (f"<b>{P['value']} billion</b> people, " if P else "") +
           (f"an economy of <b>CN¥{float(G['value'].replace(',', ''))/1e3:,.1f} trillion</b>" if G else "") +
           (f" (<b>{G['delta']:.1f}%</b> real growth)" if G and G.get("delta") is not None else "") +
           (f", <b>CN¥{GR['value']}</b> a head" if GR else "") +
           (f", <b>{UR['value']}%</b> urban" if UR else "") +
           ". The NBS data portal blocks this network and recent census and yearbook tables are scanned images, so the "
           "tabs draw on the statistical communiqués, MOF budget reports, PBOC and SAFE tables, the census tabulations and "
           "World Bank republications — and every tab says which, and which figures were transcribed from official images.")
bl = [B.verdict("China, read as a company", verdict), B.kpis([{k: v for k, v in x.items() if k != "_tab"} for x in tiles[:16]]),
      B.section("What the platform holds", "One row per tab: the years covered, distinct official sources, blocks built."),
      B.table("Tabs built", ["Tab", "Label", "Coverage", "Sources", "Blocks", "Built"], rows, fmt=["s", "s", "s", "int", "int", "s"], width="g1")]
if gaps:
    bl += [B.section("Named gaps", "Things asked for that no official Chinese source publishes, or that could not be reached "
                                   "or read from here. Recorded rather than filled."),
           B.table("No official series exists", ["Lane", "Gap"], gaps, fmt=["s", "s"], width="g1")]
write_web("home", extra={"blocks": bl, "stats": f"{len(tabs)} tabs · {len(allsrc)} sources"},
          coverage={"start": now_sgt()[:10], "end": now_sgt()[:10]},
          sources=sorted(allsrc.values(), key=lambda s: s.get("name", ""))[:40],
          notes=[f"{len(tabs)} tabs, {len(allsrc)} distinct sources, {len(gaps)} named gaps; 40 sources shown here."])
p = os.path.join(WEB, "home.json"); d = json.load(open(p)); d["meta"]["stats"] = f"{len(tabs)} tabs · {len(allsrc)} sources"; json.dump(d, open(p, "w"))
print(f"  cn home: {len(tabs)} tabs, {len(allsrc)} sources, {len(tiles)} tiles, {len(gaps)} named gaps; manifest {[t['id'] for t in manifest]}")
ckpt_mark("zz_build_home", rows=len(tabs))
