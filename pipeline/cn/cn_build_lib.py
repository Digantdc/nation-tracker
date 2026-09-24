"""cn_build_lib -- helpers shared by the China builders: World Bank series access from cn_macro,
year axes, unit conversion (NBS 万人 / 亿元 -> people / CN¥ million), and a source aggregator."""
import sys, os, json
_PIPE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, _PIPE)
sys.path.insert(0, os.path.join(_PIPE, "build"))
from common import RAW, raw_data, load_raw, num   # noqa: E402  (SGNT_COUNTRY=cn makes RAW = data/cn/raw)

def wb(indicator, start=None, end=None):
    """cn_macro points for one WDI indicator -> [{t, v}] sorted, filtered to [start, end]."""
    d = raw_data("cn_macro", {}) or {}
    s = d.get(indicator) or {}
    pts = [p for p in (s.get("points") or []) if p.get("v") is not None]
    pts = sorted(pts, key=lambda p: str(p["t"]))
    if start: pts = [p for p in pts if int(str(p["t"])[:4]) >= int(start)]
    if end: pts = [p for p in pts if int(str(p["t"])[:4]) <= int(end)]
    return pts

def wb_label(indicator):
    d = raw_data("cn_macro", {}) or {}
    return (d.get(indicator) or {}).get("label") or indicator

def years(*series, start=2000, end=None):
    ys = {int(str(p["t"])[:4]) for s in series for p in s}
    if not ys: return []
    hi = end or max(ys)
    return [str(y) for y in range(start, hi + 1)]

def align(pts, labels):
    """Values aligned to an axis. Annual axes ("2025") match on the year; sub-annual axes
    ("2026-08", "2026-08-20", "2025-Q4") match on the full period key, so a monthly or daily
    series is never silently blanked by the year-only lookup."""
    full = {str(p["t"]): p["v"] for p in pts}
    year = {}
    for p in pts:                                  # last point of the year wins for an annual axis
        year[str(p["t"])[:4]] = p["v"]
    return [full.get(str(l)) if len(str(l)) > 4 else year.get(str(l)) for l in labels]

def last(pts):
    return (pts[-1]["v"], str(pts[-1]["t"])) if pts else (None, None)

def yoy(pts):
    if len(pts) < 2 or not pts[-2]["v"]: return None
    return (pts[-1]["v"] / pts[-2]["v"] - 1) * 100

# NBS units: 万人 (10 thousand persons), 亿元 (100 million yuan)
WAN = 1e4
YI = 1e8
def yi_to_m(v):        # 亿元 -> CN¥ million
    return None if v is None else v * 100.0
def wan_to_people(v):
    return None if v is None else v * WAN

def sources(*slugs):
    out, seen = [], set()
    for sl in slugs:
        doc = load_raw(sl) or {}
        for s in (doc.get("_meta") or {}).get("sources") or []:
            k = s.get("url") or s.get("name")
            if k in seen: continue
            seen.add(k); out.append(s)
    return out

def notes(*slugs):
    out = []
    for sl in slugs:
        doc = load_raw(sl) or {}
        out += (doc.get("_meta") or {}).get("notes") or []
    return out

# ---------------------------------------------------------------- NBS communiqué series
# The communiqué prints each figure in its own unit (亿元, 万亿元, 万人, 亿人次, 亿吨, 万辆, 万张 ...).
# cq_series() converts to one base unit per family so a builder can chart a field without
# thinking about the printed unit, and returns the display unit the chart should carry.
CQ_UNITS = {
    "亿元": (100.0, "CN¥m"), "万亿元": (1e6, "CN¥m"), "元": (1.0, "CN¥"), "亿美元": (100.0, "US$m"),
    "万人": (1e4, "people"), "亿人": (1e8, "people"), "人": (1.0, "people"),
    "亿人次": (1e8, "trips"), "万人次": (1e4, "trips"),
    "亿吨": (1e8, "tonnes"), "万吨": (1e4, "tonnes"), "亿吨标准煤": (1e8, "tce"), "万吨标准煤": (1e4, "tce"),
    "万吨/年": (1e4, "tonnes/yr"), "万标准箱": (1e4, "TEU"),
    "万辆": (1e4, "vehicles"), "万张": (1e4, "beds"), "万个": (1e4, "count"), "个": (1.0, "count"),
    "万件": (1e4, "count"), "亿件": (1e8, "count"), "万户": (1e4, "subscriptions"),
    "亿千瓦时": (1e8, "kWh"), "万千瓦": (1e4, "kW"), "万平方米": (1e4, "m²"), "亿立方米": (1e8, "m³"),
    "公里": (1.0, "km"), "%": (1.0, "%"), "‰": (1.0, "per 1,000"),
}

def cq_years():
    y = (raw_data("cn_communique", {}) or {}).get("years") or {}
    return sorted(k for k in y if str(k).isdigit())

def cq_raw(field, year):
    """The printed {value, unit, quote} for one field-year, or None."""
    y = (raw_data("cn_communique", {}) or {}).get("years") or {}
    return ((y.get(str(year)) or {}).get("fields") or {}).get(field)

def cq_series(field, *, scale=None):
    """-> ([{t, v}], display_unit). Values converted with CQ_UNITS (or `scale` = (factor, unit))."""
    y = (raw_data("cn_communique", {}) or {}).get("years") or {}
    pts, unit = [], None
    for yr in sorted(k for k in y if str(k).isdigit()):
        f = (y[yr].get("fields") or {}).get(field)
        if not f or f.get("value") is None: continue
        fac, u = scale or CQ_UNITS.get(f.get("unit") or "", (1.0, f.get("unit") or ""))
        pts.append({"t": str(yr), "v": f["value"] * fac}); unit = u
    return pts, unit

def cq_quote(field, year=None):
    """The exact sentence a figure came from (latest year if none given)."""
    y = (raw_data("cn_communique", {}) or {}).get("years") or {}
    yrs = [year] if year else sorted((k for k in y if str(k).isdigit()), reverse=True)
    for yr in yrs:
        f = (y.get(str(yr)) or {}).get("fields", {}).get(field)
        if f and f.get("quote"): return f["quote"]
    return None
