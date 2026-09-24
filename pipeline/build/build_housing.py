"""Housing tab — the HDB market that houses 8 in 10 residents, and the private market beside it."""
import sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

HS = u.raw_data("society_hdb_stock", {}) or {}
PP = u.all_series("society_private_property")
PPR = u.raw_data("society_private_property", {}) or {}
RES = u.rows("society_hdb_resale_agg")
HH = u.all_series("society_households")
Y0 = 2005


def pick(store, *needles):
    for n in needles:
        nl = n.lower()
        for k, v in store.items():
            if nl in k.lower():
                return v
    return None


def qnorm(t):
    """'19881Q' and '1988-Q1' both mean 1988Q1."""
    t = str(t)
    m = re.match(r"^(\d{4})[-\s]?Q?(\d)Q?$", t)
    return f"{m.group(1)}-Q{m.group(2)}" if m else t


def qser(pts, start=Y0):
    out = [{"t": qnorm(p["t"]), "v": p["v"]} for p in (pts or [])]
    out = [p for p in out if u.yr(p["t"]) and u.yr(p["t"]) >= start]
    out.sort(key=lambda p: p["t"])
    return out


# ------------------------------------------------------------- HDB RPI
rpi = qser([{"t": r["quarter"], "v": u.num(r["index"])} for r in HS.get("resale_price_index_quarterly", [])])
QT = [p["t"] for p in rpi]

# ------------------------------------------------- private price indices
def flat_index(rows, type_key="property_type", want=None, extra=None):
    """URA's index tables are long-format rows, not nested series."""
    out = []
    for r in rows or []:
        if want and str(r.get(type_key)) != want:
            continue
        if extra and any(str(r.get(k)) != v for k, v in extra.items()):
            continue
        v = u.num(r.get("index"))
        if v is not None and r.get("quarter"):
            out.append({"t": str(r["quarter"]), "v": v})
    out.sort(key=lambda p: p["t"])
    return out


PPI_ROWS = PPR.get("ppi_overall_landed_nonlanded") or []
RENT_ROWS = PPR.get("rental_index_by_type_and_region") or []
ppi_all = qser(flat_index(PPI_ROWS, want="All Residential"))
ppi_land = qser(flat_index(PPI_ROWS, want="Landed"))
ppi_non = qser(flat_index(PPI_ROWS, want="Non-Landed"))
ccr = qser(pick(PP, "Core Central Region"))
rcr = qser(pick(PP, "Rest Of Central Region"))
ocr = qser(pick(PP, "Outside Central Region"))
rent = qser(flat_index(RENT_ROWS, want="All Residential", extra={"locality": "Whole Island"}))
vac = qser(pick(PP, "vacancy_rate_pct_derived"))
supply = qser(pick(PP, "supply_pipeline_national"))
PQ = [p["t"] for p in (ppi_all or ccr)]

# --------------------------------------------------------- HDB stock by town
stock = collections.defaultdict(lambda: collections.defaultdict(float))
years = set()
for r in HS.get("dwelling_units_by_town_flat_type", []):
    fy, town, ft = str(r.get("financial_year")), r.get("town_or_estate"), r.get("flat_type")
    n = u.num(r.get("no_of_dwelling_units")) or 0
    if not town or town.lower() in ("total", ""):
        continue
    years.add(fy)
    stock[town][fy] += n
LATEST_FY = max(years) if years else None
town_rank = sorted(((t, stock[t].get(LATEST_FY, 0)) for t in stock), key=lambda kv: -kv[1])

flat_mix = collections.Counter()
for r in HS.get("dwelling_units_by_town_flat_type", []):
    if str(r.get("financial_year")) == LATEST_FY:
        flat_mix[r.get("flat_type")] += u.num(r.get("no_of_dwelling_units")) or 0

bto = qser([{"t": r["financial_year"], "v": u.num(r["no_of_units"])} for r in HS.get("bto_sbf_bookings_by_year", [])],
           start=2008)
cum = [{"t": str(r["financial_year"]), "v": u.num(r["no_of_units"])}
       for r in HS.get("cumulative_units_completed", []) if r.get("dwelling_type") == "HDB"]

bto_price = []
for r in HS.get("bto_sbf_price_range_by_town", []):
    if str(r.get("financial_year")) == max((str(x.get("financial_year")) for x in HS.get("bto_sbf_price_range_by_town", [])), default=""):
        bto_price.append([r.get("town"), r.get("room_type"), u.num(r.get("min_selling_price")),
                          u.num(r.get("max_selling_price")), u.num(r.get("min_selling_price_less_ahg_shg")),
                          u.num(r.get("max_selling_price_less_ahg_shg"))])

hdb_hh = pick(HH, "households_by_dwelling_type / Resident Households > Total HDB")
all_hh = pick(HH, "households_by_dwelling_type / Resident Households /")


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


hdb_share = L(hdb_hh) / L(all_hh) * 100 if hdb_hh and all_hh else None
rpi_10y = next((p["v"] for p in rpi if p["t"].startswith(str(u.yr(QT[-1]) - 10))), None)
verdict = (
    f"The HDB Resale Price Index stands at <b>{L(rpi):.1f}</b> ({T(rpi)})"
    + (f", up <b>{(L(rpi)/rpi_10y-1)*100:.0f}%</b> over ten years" if rpi_10y else "") + ". "
    + (f"The private residential price index is <b>{L(ppi_all):.1f}</b>, and within it the "
       f"<b>Outside Central Region</b> index ({L(ocr):.1f}) has run far ahead of the <b>Core Central Region</b> "
       f"({L(ccr):.1f}) — the suburbs, not the prime districts, have been the price story. " if ppi_all and ocr and ccr else "")
    + (f"<b>{hdb_share:.0f}%</b> of resident households live in an HDB flat, " if hdb_share else "")
    + (f"across <b>{sum(v for _, v in town_rank):,.0f}</b> dwelling units managed in "
       f"<b>{len(town_rank)}</b> towns and estates, the largest being <b>{town_rank[0][0]}</b> "
       f"({town_rank[0][1]:,.0f} units)." if town_rank else "")
)

bl = [
    B.verdict(f"Housing, {T(rpi)}", verdict),
    B.kpis([
        B.kpi("HDB Resale Price Index", V(L(rpi)), asof=T(rpi),
              delta=(L(rpi)/rpi[-5]["v"]-1)*100 if len(rpi) > 5 else None, delta_note="YoY"),
        B.kpi("Private residential PPI", V(L(ppi_all)), asof=T(ppi_all)),
        B.kpi("Core Central Region", V(L(ccr)), asof=T(ccr)),
        B.kpi("Rest of Central Region", V(L(rcr)), asof=T(rcr)),
        B.kpi("Outside Central Region", V(L(ocr)), asof=T(ocr)),
        B.kpi("Private vacancy rate", V(L(vac)), unit="%", asof=T(vac), invert=True),
        B.kpi("HDB dwelling units", V(sum(v for _, v in town_rank)/1000, 0) if town_rank else None,
              unit="k", asof=f"FY{LATEST_FY}" if LATEST_FY else ""),
        B.kpi("Households in HDB", V(hdb_share, 0), unit="%", asof=T(hdb_hh)),
    ]),

    B.section("Prices",
              "Two indices, two markets. Around eight in ten resident households live in the public market; the "
              "private market is where the international money is."),
    B.line("HDB Resale Price Index", QT, [B.s("HDB RPI", [p["v"] for p in rpi], "#ef3340")],
           unit="index", width="g2", height=280, area=True, zero=False,
           note="Quarterly, rebased periodically by HDB."),
]
if ppi_all or ccr:
    bl.append(B.line("Private residential price index", PQ,
                     ([B.s("All residential", u.align(ppi_all, PQ), "#39a0ed")] if ppi_all else []) +
                     ([B.s("Landed", u.align(ppi_land, PQ), "#38c793")] if ppi_land else []) +
                     ([B.s("Non-landed", u.align(ppi_non, PQ), "#a78bfa")] if ppi_non else []),
                     unit="index", width="g2", height=280, zero=False))
if ccr:
    bl.append(B.line("Non-landed prices by region", PQ,
                     [B.s("Core Central Region", u.align(ccr, PQ), "#ef3340"),
                      B.s("Rest of Central Region", u.align(rcr, PQ), "#f0a832"),
                      B.s("Outside Central Region", u.align(ocr, PQ), "#38c793")],
                     unit="index", width="g2", height=280, zero=False,
                     note="CCR is the prime districts, RCR the city fringe, OCR the suburbs."))
if rent:
    bl.append(B.line("Private rental index", PQ, [B.s("Rental index", u.align(rent, PQ), "#22d3ee")],
                     unit="index", width="g2", height=260, zero=False))
if vac:
    bl.append(B.line("Vacancy rate and supply pipeline", PQ,
                     [B.s("Vacancy rate %", u.align(vac, PQ), "#f0a832")]
                     + ([B.s("Supply pipeline, units", u.align(supply, PQ), "#5f6b7c")] if supply else []),
                     unit="", width="g2", height=260,
                     note="Vacancy is derived here from available and vacant stock, not published directly."))

if town_rank:
    bl += [B.section("The public housing stock, town by town",
                     "HDB manages this stock directly; the same towns are the units on the "
                     "<a href='#map'>3D map</a> and the <a href='#regions'>Regions</a> tab."),
           B.rank(f"HDB dwelling units by town, FY{LATEST_FY}",
                  [{"name": t, "value": v} for t, v in town_rank[:30]], unit="units", width="g2",
                  note="Two different HDB measures, and the sources do not state how they relate: this is “Dwelling Units under HDB’s Management, by Town and Flat Type”, while the “Cumulative HDB units completed” chart below is “Cumulative Dwelling Units Completed Since 1960”. The two differ by roughly a tenth and are not interchangeable."),
           B.donut(f"Flat-type mix, FY{LATEST_FY}",
                   [{"name": k, "value": v} for k, v in sorted(flat_mix.items(), key=lambda kv: -kv[1]) if k],
                   unit="units", width="g2")]
if bto:
    bl.append(B.bar("BTO / SBF flats booked", [p["t"] for p in bto],
                    [B.s("Units booked", [p["v"] for p in bto], "#38c793")],
                    unit="units", width="g2", height=260, stacked=False))
if cum:
    bl.append(B.line("Cumulative HDB units completed", [p["t"] for p in cum],
                     [B.s("Units", [p["v"] for p in cum], "#39a0ed")], unit="units", width="g2",
                     height=260, area=True, zero=False,
                     note="HDB\u2019s \u201cCumulative Dwelling Units Completed Since 1960\u201d, by financial "
                          "year \u2014 a different measure from the units-under-management count in the "
                          "\u201cHDB dwelling units\u201d tile and town ranking above, which is smaller."))
if bto_price:
    bl.append(B.table("BTO / SBF selling price ranges by town, latest year published",
                      ["Town", "Flat type", "Min S$", "Max S$", "Min after grants", "Max after grants"],
                      sorted(bto_price, key=lambda r: (r[0] or "", r[1] or "")),
                      fmt=["s", "s", "int", "int", "int", "int"], width="g1"))

gls = PPR.get("gls_sites")
if isinstance(gls, list) and gls:
    def d8(x):
        x = str(x or "")
        return f"{x[:4]}-{x[4:6]}-{x[6:8]}" if len(x) == 8 and x.isdigit() else (x or None)
    dated = sorted((g for g in gls if len(str(g.get("DATE_LNCH", ""))) == 8
                    and str(g.get("DATE_LNCH")).isdigit()),
                   key=lambda g: str(g.get("DATE_LNCH")), reverse=True)
    # Newest first, then cut at a rolling window rather than an arbitrary row count: 150 rows ran
    # back to 2012 and buried the live programme. The foot says what was cut and over what span.
    GLS_MONTHS = 36
    newest = str(dated[0]["DATE_LNCH"]) if dated else ""
    _y, _m = int(newest[:4]), int(newest[4:6])
    _m -= GLS_MONTHS
    cutoff = f"{_y + (_m - 1) // 12:04d}{((_m - 1) % 12) + 1:02d}01"
    recent = [g for g in dated if str(g["DATE_LNCH"]) >= cutoff]
    older = len(dated) - len(recent)
    undated = len(gls) - len(dated)
    bl += [B.section("Government Land Sales",
                     "The state owns most of the land and releases it on 99-year leases through the GLS "
                     "programme — the supply tap for the private market."),
           B.table("GLS sites, most recently launched",
                   ["Location", "Use", "Launched", "Closed", "Awarded", "Site area m²", "GPR", "Lease yrs", "Housing units"],
                   [[g.get("LOCATION"), g.get("DEVT_CODE") or g.get("DEVT_ALLOW"), d8(g.get("DATE_LNCH")),
                     d8(g.get("DATE_CLOSG")), d8(g.get("DATE_AWARD")), u.num(g.get("SA_SQM")),
                     u.num(g.get("GPR")), u.num(g.get("LEASE_YR")), u.num(g.get("HOUSING_UN"))]
                    for g in recent],
                   fmt=["s", "s", "s", "s", "s", "int", "d2", "int", "int"], width="g1",
                   foot=f"The {len(recent)} sites launched in the last {GLS_MONTHS} months "
                        f"({d8(cutoff)} to {d8(newest)}). URA's register carries {len(dated):,} dated sites in "
                        f"all, back to {d8(str(dated[-1]['DATE_LNCH']))} — the other {older:,} are older than "
                        f"this window and are not listed here"
                        + (f"; a further {undated:,} carry no usable launch date." if undated else "."))]

# ---------------------------------------------------- resale market, by town
if RES:
    by_town_month = collections.defaultdict(dict)     # town -> month -> (weighted median proxy)
    town_month_n = collections.defaultdict(dict)
    ft_month = collections.defaultdict(dict)
    nat_month = collections.defaultdict(lambda: [0.0, 0.0])
    psm_town = collections.defaultdict(dict)
    for r in RES:
        m, town, ft = str(r.get("month")), str(r.get("town")), str(r.get("flat_type"))
        n, med, psm = r.get("n") or 0, r.get("median_resale_price"), r.get("median_price_psm")
        if med is None:
            continue
        # volume-weighted mean of the per-flat-type medians is the honest town-level summary:
        # the source publishes medians per (town, flat type), not a single town median.
        a = by_town_month[town].setdefault(m, [0.0, 0.0]); a[0] += med * n; a[1] += n
        if psm:
            b = psm_town[town].setdefault(m, [0.0, 0.0]); b[0] += psm * n; b[1] += n
        c = ft_month[ft].setdefault(m, [0.0, 0.0]); c[0] += med * n; c[1] += n
        nat_month[m][0] += med * n; nat_month[m][1] += n

    months = sorted(m for m in nat_month if u.yr(m) and u.yr(m) >= Y0)
    nat = [{"t": m, "v": nat_month[m][0] / nat_month[m][1]} for m in months if nat_month[m][1]]
    FT_ORDER = ["2 ROOM", "3 ROOM", "4 ROOM", "5 ROOM", "EXECUTIVE", "MULTI-GENERATION"]
    ft_series = [B.s(f.title(), [ft_month[f][m][0] / ft_month[f][m][1] if ft_month[f].get(m) and ft_month[f][m][1] else None
                                for m in months]) for f in FT_ORDER if f in ft_month]
    # A single month is thin in a small town — one atypical flat moves it 30%. Use a trailing
    # twelve-month window for every town-level figure, and the same window five years earlier.
    WIN, MINN = 12, 20
    win_now = months[-WIN:]
    win_5y = months[max(0, len(months) - WIN - 60):max(1, len(months) - 60)]

    def window(d, win):
        num = den = 0.0
        for m in win:
            if d.get(m):
                num += d[m][0]; den += d[m][1]
        return (num / den, den) if den >= MINN else (None, den)

    last_m = f"{win_now[0]} → {win_now[-1]}"
    town_now, town_5y, town_n = {}, {}, {}
    for t, d in by_town_month.items():
        v, n = window(d, win_now)
        if v is not None:
            town_now[t] = v; town_n[t] = n
        v5, _ = window(d, win_5y)
        if v5 is not None:
            town_5y[t] = v5
    town_psm = {}
    for t, d in psm_town.items():
        v, _ = window(d, win_now)
        if v is not None:
            town_psm[t] = v
    ranked = sorted(town_now, key=lambda t: -town_now[t])
    growth = sorted(((t, town_now[t] / town_5y[t] - 1) * 1 for t in town_now if town_5y.get(t)),
                    key=lambda kv: -kv[1]) if town_5y else []

    bl += [B.section("The resale market, town by town",
                     f"Built from {len(RES):,} published (month × town × flat-type) median groups covering "
                     f"{sum(r.get('n') or 0 for r in RES):,.0f} transactions since 1990. Town figures are the "
                     "volume-weighted mean of the flat-type medians HDB publishes — HDB does not publish a single "
                     "median per town — computed over a rolling twelve months so a thin month cannot swing a town."),
           B.line("Resale price, all towns", months, [B.s("Volume-weighted median", [p["v"] for p in nat], "#ef3340")],
                  unit="S$", width="g2", height=280, area=True, zero=False),
           B.line("Resale price by flat type", months, ft_series, unit="S$", width="g2", height=280, zero=False),
           B.rank(f"Resale price by town, 12 months to {win_now[-1]}",
                  [{"name": t.title(), "value": town_now[t]} for t in ranked], unit="S$", width="g2"),
           B.rank(f"Price per m² by town, 12 months to {win_now[-1]}",
                  [{"name": t.title(), "value": town_psm[t]} for t in sorted(town_psm, key=lambda t: -town_psm[t])],
                  unit="S$/m²", width="g2",
                  note="Per-square-metre strips out flat size and is the fairer cross-town comparison."),
           B.table(f"Towns, 12 months to {win_now[-1]}",
                   ["Town", "Resale price S$", "S$ per m²", "5-year change", "Transactions"],
                   [[t.title(), round(town_now[t]), round(town_psm.get(t)) if town_psm.get(t) else None,
                     (town_now[t] / town_5y[t] - 1) * 100 if town_5y.get(t) else None, round(town_n[t])]
                    for t in ranked],
                   fmt=["s", "int", "int", "signpct", "int"], width="g1",
                   foot=f"Volume-weighted across the flat-type medians HDB publishes, over a rolling twelve months; "
                        f"towns with fewer than {MINN} transactions in the window are omitted.")]

RESALE_EXPORT = {}
if RES:
    for t in town_now:
        RESALE_EXPORT[t.upper()] = {"resale": round(town_now[t]),
                                    "resale_psm": round(town_psm[t]) if town_psm.get(t) else None,
                                    "resale_5y": round((town_now[t] / town_5y[t] - 1) * 100, 1) if town_5y.get(t) else None}
    import json as _json
    _json.dump(RESALE_EXPORT, open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                "..", "data", "raw", "_resale_by_town.json"), "w"))

write_web("housing", extra={"blocks": bl}, coverage={"start": QT[0] if QT else "", "end": T(rpi)},
          sources=u.sources("society_hdb_stock", "society_private_property", "society_households"),
          notes=["The “HDB dwelling units” tile and the town ranking are HDB’s “Dwelling Units under HDB’s Management, by Town and Flat Type” (last published FY2021); the “Cumulative HDB units completed” chart is HDB’s “Cumulative Dwelling Units Completed Since 1960”. They are two different measures on two different datasets, differing by roughly a tenth, and neither source states how they reconcile — so nothing here adds or nets them.","HDB and URA publish separate price indices on different bases; they are not directly comparable "
                 "in level, only in shape.",
                 "Vacancy rate is derived from URA's available and vacant stock series."])
ckpt_mark("build_housing", rows=len(QT))
