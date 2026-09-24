"""Income & Households tab — what Singaporeans earn, own, owe and spend, and how unequally."""
import sys, os, re, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _util as u
from common import write_web, ckpt_mark
import blocks as B

INC = u.raw_data("society_income", {}) or {}
S = u.all_series("society_income")
H = u.all_series("society_households")
HR = u.raw_data("society_households", {}) or {}
EMP = u.raw_data("society_employment", {}) or {}
HH = u.all_series("money_household")
Y0 = 2005


def pick(store, *needles, exclude=()):
    for n in needles:
        nl = n.lower()
        for k, v in store.items():
            kl = k.lower()
            if nl in kl and not any(x.lower() in kl for x in exclude):
                return v
    return None


med = pick(S, "Median Monthly Household Employment Income Including Employer CPF")
med_pm = pick(S, "Median Monthly Household Employment Income Per Household Member (I")
med_real = pick(S, "Real Change In Median Monthly Household Employment Income Includin")
mkt = pick(S, "Median Monthly Household Market Income /")
mkt_gov = pick(S, "Median Monthly Household Market Income (Including Regular Governme", exclude=("per household",))
YRS = [str(y) for y in range(Y0, u.yr(med[-1]["t"]) + 1)]
A = lambda s: u.align(s, YRS)

# --------------------------------------------------------------- deciles
dec_rows = INC.get("household_income_deciles_excl_cpf") or []
by_dec = collections.defaultdict(dict)
for r in dec_rows:
    by_dec[str(r.get("decile"))][str(r.get("t"))] = r.get("value")
def _dnum(d):
    m = re.match(r"(\d+)", d)
    return int(m.group(1)) if m else 99

DEC_ORDER = sorted((d for d in by_dec if d != "Total"), key=_dnum)
dec_series = [B.s(d, [by_dec[d].get(y) for y in YRS]) for d in DEC_ORDER]
d1, d10 = (DEC_ORDER[0], DEC_ORDER[-1]) if len(DEC_ORDER) > 1 else (None, None)
ratio = None
if d1 and d10:
    ratio = [None if not (by_dec[d1].get(y) and by_dec[d10].get(y)) else by_dec[d10][y] / by_dec[d1][y]
             for y in YRS]

# ------------------------------------------------------------------ gini
gini_rows = INC.get("gini_all_resident_households") or []
gini = collections.defaultdict(dict)
for r in gini_rows:
    gini[str(r.get("series"))][str(r.get("t"))] = r.get("value")
# Only the three comparable Gini measures; the other rows in that table are impact metrics on
# a different scale and would be nonsense on the same axis.
GINI_KEYS = [("Market income", "Household Market Income", "#ef3340"),
             ("+ regular government contributions", "Including Regular Government", "#f0a832"),
             ("After transfers and taxes", "After Government Transfers", "#38c793")]
def gkey(needle):
    return next((k for k in gini if needle.lower() in k.lower()), None)

gini_series = []
for lbl, needle, col in GINI_KEYS:
    k = gkey(needle)
    if k:
        gini_series.append(B.s(lbl, [gini[k].get(y) for y in YRS], col))
g_mkt_k = next((k for k in gini if k.strip() == "Household Market Income"), None)
g_net_k = gkey("After Government Transfers")
redist = gkey("Redistributive Impact")

# ------------------------------------------------------------- households
hh_tot = pick(H, "households_by_dwelling_type / Resident Households /")
own_rate = pick(H, "Proportion Of Owner-Occupied Resident Households /")
owned = pick(H, "Resident Households > Owner-Occupied")
rented = pick(H, "Resident Households > Rented")
hh_size = pick(H, "avg_household_size_derived")
DWELL = [("HDB 1-2 room", "HDB 1- And 2-Room"), ("HDB 3-room", "HDB 3-Room"), ("HDB 4-room", "HDB 4-Room"),
         ("HDB 5-room & executive", "HDB 5-Room And Executive"),
         ("Condominium & apartments", "Condominiums And Other Apartments"),
         ("Landed", "Landed Properties"), ("Other", "Other Types Of Dwelling")]
dwell_series, dwell_mix = [], []
for lbl, needle in DWELL:
    s = pick(H, "households_by_dwelling_type / " + needle) or pick(H, needle)
    if s:
        dwell_series.append(B.s(lbl, A(s)))
        dwell_mix.append({"name": lbl, "value": s[-1]["v"]})

# ------------------------------------------------------------- expenditure
exp_rows = HR.get("household_expenditure_by_category") or []
exp_by = collections.defaultdict(dict)
for r in exp_rows:
    exp_by[str(r.get("series"))][str(r.get("t"))] = r.get("v", r.get("value"))
exp_years = sorted({t for d in exp_by.values() for t in d})
exp_latest = exp_years[-1] if exp_years else None
exp_mix = sorted(([{"name": k, "value": v.get(exp_latest)} for k, v in exp_by.items()
                   if k != "Total" and v.get(exp_latest)]), key=lambda d: -d["value"])[:12]

# ------------------------------------------------------- household balance sheet
nw = pick(HH, "Household Net Worth")
liab = pick(HH, "balance_sheet / Liabilities", "Total Liabilities")


def L(s): return None if not s else s[-1]["v"]
def T(s): return "" if not s else str(s[-1]["t"])
def V(x, d=1): return None if x is None else f"{x:,.{d}f}"


g_mkt, g_net = g_mkt_k, g_net_k
dwell_mix.sort(key=lambda d: -d["value"])
verdict = (
    f"Median household employment income is <b>S${L(med):,.0f} a month</b> including employer CPF ({T(med)}), "
    f"<b>S${L(med_pm):,.0f}</b> per household member, and rose <b>{L(med_real):.1f}% in real terms</b> last year. "
    + (f"The top income decile earns <b>{ratio[-1]:.1f}×</b> the bottom decile "
       f"(S${by_dec[d10].get(YRS[-1]):,.0f} against S${by_dec[d1].get(YRS[-1]):,.0f} a month, excluding employer CPF). "
       if ratio and ratio[-1] else "")
    + (f"The Gini coefficient is <b>{gini[g_mkt].get(YRS[-1]):.3f}</b> on market income and "
       f"<b>{gini[g_net].get(YRS[-1]):.3f}</b> after government transfers and taxes — transfers cut measured "
       f"inequality by <b>{(1-gini[g_net][YRS[-1]]/gini[g_mkt][YRS[-1]])*100:.0f}%</b>. "
       if g_mkt and g_net and gini[g_mkt].get(YRS[-1]) and gini[g_net].get(YRS[-1]) else "")
    + f"<b>{L(hh_tot)/1000:,.0f}k</b> resident households average <b>{L(hh_size):.2f}</b> people, "
    f"<b>{L(own_rate):.1f}%</b> of them own the home they live in — one of the highest home-ownership rates "
    f"anywhere — and <b>{dwell_mix[0]['value']/L(hh_tot)*100:.0f}%</b> of households sit in the largest single "
    f"dwelling class ({dwell_mix[0]['name'].lower()})." if dwell_mix else ""
)

bl = [
    B.verdict(f"Income and households, {T(med)}", verdict),
    B.kpis([
        B.kpi("Median household income", V(L(med), 0), unit="S$/mth", asof=T(med),
              delta=L(med_real), delta_note="real YoY"),
        B.kpi("Per household member", V(L(med_pm), 0), unit="S$/mth", asof=T(med_pm)),
        B.kpi("Gini, market income", V(gini[g_mkt].get(YRS[-1]), 3) if g_mkt else None, asof=YRS[-1], invert=True),
        B.kpi("Gini, after transfers", V(gini[g_net].get(YRS[-1]), 3) if g_net else None, asof=YRS[-1], invert=True),
        B.kpi("Top / bottom decile", V(ratio[-1]) if ratio and ratio[-1] else None, unit="×", asof=YRS[-1], invert=True),
        B.kpi("Resident households", V(L(hh_tot)/1000, 0), unit="k", asof=T(hh_tot)),
        B.kpi("Home ownership", V(L(own_rate)), unit="%", asof=T(own_rate)),
        B.kpi("Average household size", V(L(hh_size), 2), asof=T(hh_size)),
    ]),

    B.section("What households earn",
              "Employment income includes employer CPF contributions; market income adds rent, dividends and interest "
              "but not government transfers. Both are published; they answer different questions."),
    B.line("Median monthly household income", YRS,
           [B.s("Employment income (incl. employer CPF)", A(med), "#ef3340"),
            B.s("Market income", A(mkt), "#39a0ed"),
            B.s("Market income incl. government transfers", A(mkt_gov), "#38c793")],
           unit="S$", width="g2", height=280),
    B.line("Real income growth", YRS, [B.s("Median household, real % change", A(med_real), "#f0a832")],
           unit="%", width="g2", height=280,
           note="Deflated by CPI. Negative years are real pay cuts across the middle of the distribution."),
]

if dec_series:
    bl += [B.section("The distribution", "Household income by decile, excluding employer CPF, as SingStat publishes it."),
           B.line("Household income by decile", YRS, dec_series, unit="S$", width="g2", height=300),
           B.line("Top decile ÷ bottom decile", YRS, [B.s("Ratio", ratio, "#ef3340")], unit="×",
                  width="g2", height=280, zero=False, area=True,
                  note="A widening ratio means the top pulled away; a narrowing one means the bottom caught up.")]
if gini_series:
    bl.append(B.line("Gini coefficient", YRS, gini_series, unit="", width="g2", height=270, zero=False,
                     note="The distance between the two lines is what taxes and transfers actually do."))

bl += [
    B.section("How they live"),
    B.bar("Resident households by dwelling type", YRS, dwell_series, unit="households", width="g2", height=290),
    B.donut(f"Dwelling mix, {T(hh_tot)}", dwell_mix, unit="households", width="g2",
            center=f"{L(hh_tot)/1000:,.0f}k"),
    B.line("Home ownership and tenancy", YRS,
           [B.s("Owner-occupied", A(owned), "#38c793"), B.s("Rented", A(rented), "#ef3340")],
           unit="households", width="g2", height=270),
    B.line("Average household size", YRS, [B.s("Persons per household", A(hh_size), "#a78bfa")],
           unit="persons", width="g2", height=270, zero=False,
           note="Shrinking households are the quiet driver of housing demand: more homes needed for the same population."),
]
if exp_mix:
    bl += [B.section("What they spend it on",
                     f"Household Expenditure Survey, {exp_latest}. The survey runs roughly every five years."),
           B.rank(f"Average monthly household expenditure by category, {exp_latest}", exp_mix,
                  unit="S$", width="g2"),
           B.donut("Expenditure mix", exp_mix[:8], unit="S$", width="g2")]
if nw:
    bl += [B.section("What they own and owe",
                     "The household balance sheet in full is on the <a href='#money'>MAS &amp; Money</a> tab."),
           B.line("Household net worth and liabilities", [str(p["t"]) for p in nw],
                  [B.s("Net worth", [p["v"] for p in nw], "#38c793"),
                   B.s("Liabilities", u.align(liab, [str(p["t"]) for p in nw]), "#ef3340")],
                  unit="S$m", width="g2", height=270)]

write_web("income", extra={"blocks": bl}, coverage={"start": YRS[0], "end": YRS[-1]},
          sources=u.sources("society_income", "society_households", "society_employment", "money_household"),
          notes=["Household income figures cover resident employed households and are published by SingStat "
                 "in its Key Household Income Trends release.",
                 "SingStat publishes no income series by planning area; dwelling type is the closest official "
                 "geographic proxy and is shown on the Regions tab."])
ckpt_mark("build_income", rows=len(YRS))
