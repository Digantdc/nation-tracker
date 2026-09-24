"""Block helpers — builders describe a tab's layout declaratively; web/app.js renders it.
Keeps every builder short and guarantees one consistent visual language across 17 tabs."""

def section(title, note=None):
    b = {"type": "section", "title": title}
    if note: b["note"] = note
    return b

def verdict(title, text):
    return {"type": "verdict", "title": title, "text": text}

def kpis(items):
    return {"type": "kpis", "items": items}

def kpi(label, value, *, unit=None, delta=None, delta_unit="%", asof=None, color=None,
        invert=False, delta_note=None, delta_dp=1):
    d = {"label": label, "value": value}
    for k, v in (("unit", unit), ("delta", delta), ("deltaUnit", delta_unit), ("asof", asof),
                 ("color", color), ("deltaNote", delta_note)):
        if v is not None: d[k] = v
    if invert: d["invert"] = True
    if delta_dp != 1: d["deltaDp"] = delta_dp
    return d

def line(title, labels, series, *, unit=None, note=None, width="g2", height=250, area=False,
         zero=True, foot=None, x_every=None):
    b = {"type": "line", "title": title, "labels": list(labels), "series": series,
         "width": width, "height": height, "area": area, "zero": zero}
    for k, v in (("unit", unit), ("note", note), ("foot", foot), ("xEvery", x_every)):
        if v is not None: b[k] = v
    return b

def bar(title, labels, series, *, unit=None, note=None, width="g2", height=260, stacked=True,
        foot=None, x_every=None):
    b = {"type": "bar", "title": title, "labels": list(labels), "series": series,
         "width": width, "height": height, "stacked": stacked}
    for k, v in (("unit", unit), ("note", note), ("foot", foot), ("xEvery", x_every)):
        if v is not None: b[k] = v
    return b

def waterfall(title, items, *, unit=None, note=None, width="g2", height=300):
    b = {"type": "waterfall", "title": title, "items": items, "width": width, "height": height}
    for k, v in (("unit", unit), ("note", note)):
        if v is not None: b[k] = v
    return b

def donut(title, items, *, unit=None, note=None, width="g2", center=None, center_sub=None, height=230):
    b = {"type": "donut", "title": title, "items": items, "width": width, "height": height}
    for k, v in (("unit", unit), ("note", note), ("center", center), ("centerSub", center_sub)):
        if v is not None: b[k] = v
    return b

def rank(title, items, *, unit=None, note=None, width="g2", height=None):
    b = {"type": "rank", "title": title, "items": items, "width": width}
    for k, v in (("unit", unit), ("note", note), ("height", height)):
        if v is not None: b[k] = v
    return b

def table(title, cols, rows, *, fmt=None, note=None, width="g1", foot=None):
    b = {"type": "table", "title": title, "cols": list(cols), "rows": rows, "width": width}
    for k, v in (("fmt", fmt), ("note", note), ("foot", foot)):
        if v is not None: b[k] = v
    return b

def html(markup, *, cls=None):
    b = {"type": "html", "html": markup}
    if cls: b["class"] = cls
    return b

def s(name, values, color=None):
    """series helper"""
    d = {"name": name, "values": [None if v is None else round(float(v), 4) for v in values]}
    if color: d["color"] = color
    return d

def scatter(title, series, *, x_label=None, y_label=None, x_unit=None, y_unit=None, fit=False,
            note=None, width="g2", height=300, foot=None, x_zero=False, y_zero=False):
    """series: [{name, color, points:[{x, y, label}]}]. fit=True draws an OLS line per series and
    reports Pearson r and n in the legend."""
    b = {"type": "scatter", "title": title, "series": series, "width": width, "height": height,
         "fit": bool(fit), "xZero": bool(x_zero), "yZero": bool(y_zero)}
    for k, v in (("xLabel", x_label), ("yLabel", y_label), ("xUnit", x_unit), ("yUnit", y_unit),
                 ("note", note), ("foot", foot)):
        if v is not None: b[k] = v
    return b

def sc(name, points, color=None):
    """scatter series helper; points = [(x, y, label), ...]"""
    d = {"name": name, "points": [{"x": None if x is None else round(float(x), 4),
                                   "y": None if y is None else round(float(y), 4), "label": lab}
                                  for x, y, lab in points]}
    if color: d["color"] = color
    return d
