"""cn_literacy -- illiteracy (文盲人口) by region from the 2010 and 2020 population censuses, plus
the national illiteracy rate from the 7th census Communiqué No. 6.

The census does not ask what language a person speaks; the nearest thing it publishes is literacy —
文盲人口 is defined as persons aged 15 and over who cannot read (15岁及以上不识字的人).

  * 2010 (6th census), tabulation table 1-9 各地区分性别的15岁及以上文盲人口 — published as HTML,
    parsed with pandas.read_html. The city / town / rural companions (1-9a/b/c) are parsed too.
  * 2020 (7th census), tabulation table 1-7 各地区分性别的15岁及以上文盲人口 — published only as a
    JPG (856x1453 px, legible), transcribed by hand and reconciled: the 31 provinces sum exactly to
    the printed national totals, male + female = total on every row, and every printed percentage
    reproduces from its own numerator and denominator. The city / town / rural companions
    (1-7a/b/c) are NOT transcribed.
  * 第七次全国人口普查公报（第六号）—— 人口受教育情况, for the headline 文盲率 of 2.67%.

Watch the two different denominators: the tabulation's 文盲人口占15岁及以上人口比重 is 3.26% for 2020,
while the Communiqué's 文盲率 of 2.67% is illiterates over the WHOLE population. Both are recorded,
each with the definition the publisher printed.

Run: SGNT_COUNTRY=cn python3 pipeline/cn/sources/cn_literacy.py
"""
import sys, os, re, io, html as _html

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, today, num                                  # noqa: E402
from cn_lib import prov_key, prov_en, MAINLAND                                             # noqa: E402

NBS = "National Bureau of Statistics (国家统计局)"
C6 = "https://www.stats.gov.cn/sj/pcsj/rkpc/6rp"
C7 = "https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk"
COMMUNIQUE6 = "https://www.stats.gov.cn/sj/tjgb/rkpcgb/qgrkpcgb/202302/t20230206_1902006.html"

C2010_TABLES = [
    ("total", "A0109a", "1-9 各地区分性别的15岁及以上文盲人口"),
    ("city", "A0109b", "1-9a 各地区分性别的15岁及以上文盲人口(城市)"),
    ("town", "A0109c", "1-9b 各地区分性别的15岁及以上文盲人口(镇)"),
    ("rural", "A0109d", "1-9c 各地区分性别的15岁及以上文盲人口(乡村)"),
]
C2020_IMAGE = f"{C7}/html/A0107.jpg"
C2020_TITLE = "1-7 各地区分性别的15岁及以上文盲人口"
C2020_NOT_TRANSCRIBED = [("city", f"{C7}/html/A0107a.jpg", "1-7a ...(城市)"),
                         ("town", f"{C7}/html/A0107b.jpg", "1-7b ...(镇)"),
                         ("rural", f"{C7}/html/A0107c.jpg", "1-7c ...(乡村)")]

# 2020 census, table 1-7, transcribed from A0107.jpg.
# (area, pop15+ total, male, female, illiterate total, male, female, pct total, pct male, pct female)
C2020_ROWS = [
    ("全国", 1156394786, 586822815, 569571971, 37704017, 9499681, 28204336, 3.26, 1.62, 4.95),
    ("北京", 19301588, 9847962, 9453626, 172141, 38227, 133914, 0.89, 0.39, 1.42),
    ("天津", 11997953, 6162151, 5835802, 169807, 41581, 128226, 1.42, 0.67, 2.20),
    ("河北", 59521267, 29691311, 29829956, 1127792, 260624, 867168, 1.89, 0.88, 2.91),
    ("山西", 29205721, 14857263, 14348458, 422024, 123585, 298439, 1.45, 0.83, 2.08),
    ("内蒙古", 20671482, 10519559, 10151923, 792204, 216205, 575999, 3.83, 2.06, 5.67),
    ("辽宁", 37853468, 18801024, 19052444, 381928, 105570, 276358, 1.01, 0.56, 1.45),
    ("吉林", 21254730, 10556023, 10698707, 320865, 95838, 225027, 1.51, 0.91, 2.10),
    ("黑龙江", 28563622, 14253881, 14309741, 436127, 131375, 304752, 1.53, 0.92, 2.13),
    ("上海", 22434599, 11600663, 10833936, 401232, 80974, 320258, 1.79, 0.70, 2.96),
    ("江苏", 71856068, 36156582, 35699486, 2210138, 460255, 1749883, 3.08, 1.27, 4.90),
    ("浙江", 55885807, 29069882, 26815925, 1753644, 437643, 1316001, 3.14, 1.51, 4.91),
    ("安徽", 49284489, 24775087, 24509402, 2731931, 665356, 2066575, 5.54, 2.69, 8.43),
    ("福建", 33514861, 17115416, 16399445, 969613, 174329, 795284, 2.89, 1.02, 4.85),
    ("江西", 35266271, 17908471, 17357800, 875063, 178545, 696518, 2.48, 1.00, 4.01),
    ("山东", 82464815, 41142117, 41322698, 3306469, 734437, 2572032, 4.01, 1.79, 6.22),
    ("河南", 76376565, 37582340, 38794225, 2225359, 542902, 1682457, 2.91, 1.44, 4.34),
    ("湖北", 48332080, 24601435, 23730645, 1339445, 293761, 1045684, 2.77, 1.19, 4.41),
    ("湖南", 53475342, 27071624, 26403718, 1134692, 286274, 848418, 2.12, 1.06, 3.21),
    ("广东", 102262628, 54125030, 48137598, 1825257, 393622, 1431635, 1.78, 0.73, 2.97),
    ("广西", 38284303, 19595172, 18689131, 1186492, 248225, 938267, 3.10, 1.27, 5.02),
    ("海南", 8067507, 4244519, 3822988, 326988, 77798, 249190, 4.05, 1.83, 6.52),
    ("重庆", 26955796, 13541057, 13414739, 520698, 138679, 382019, 1.93, 1.02, 2.85),
    ("四川", 70203754, 35298112, 34905642, 3326403, 952948, 2373455, 4.74, 2.70, 6.80),
    ("贵州", 29320110, 14772958, 14547152, 2570789, 602982, 1967807, 8.77, 4.08, 13.53),
    ("云南", 37971803, 19601151, 18370652, 2191341, 641120, 1550221, 5.77, 3.27, 8.44),
    ("西藏", 2753235, 1457393, 1295842, 773184, 297847, 475337, 28.08, 20.44, 36.68),
    ("陕西", 32676794, 16632837, 16043957, 1087779, 312607, 775172, 3.33, 1.88, 4.83),
    ("甘肃", 20166288, 10168955, 9997333, 1677613, 473738, 1203875, 8.32, 4.66, 12.04),
    ("青海", 4691001, 2398640, 2292361, 469499, 147262, 322237, 10.01, 6.14, 14.06),
    ("宁夏", 5734650, 2906355, 2828295, 290889, 76950, 213939, 5.07, 2.65, 7.56),
    ("新疆", 20046189, 10367845, 9678344, 686611, 268422, 418189, 3.43, 2.59, 4.32),
]
COLS = ("pop15_total", "pop15_male", "pop15_female", "illiterate_total", "illiterate_male",
        "illiterate_female", "illiterate_pct_total", "illiterate_pct_male", "illiterate_pct_female")


def _gb_text(url: str) -> str:
    return fetch(url, ttl=86400).decode("gb18030", "replace")


def _plain(url: str) -> str:
    raw = fetch(url, ttl=86400)
    head = raw[:2000].decode("latin1", "ignore").lower()
    t = raw.decode("gb18030" if ("gb2312" in head or "gb18030" in head) else "utf-8", "replace")
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
    t = re.sub(r"(?is)<br\s*/?>|</p>|</div>|</tr>", "\n", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = _html.unescape(t)
    t = re.sub(r"[ \t\xa0　]+", " ", t)
    return "\n".join(l.strip() for l in t.split("\n") if l.strip())


def parse_2010(table_id: str) -> tuple[list[dict], dict]:
    """Parse one 2010 census HTML table into rows keyed on cn_lib.prov_key()."""
    import pandas as pd
    url = f"{C6}/html/{table_id}.htm"
    df = max(pd.read_html(io.StringIO(_gb_text(url)), flavor="lxml"), key=lambda d: d.size)
    rows, national = [], {}
    for _, r in df.iterrows():
        label = str(r.iloc[0]).replace(" ", "").replace("　", "").strip()
        vals = [num(r.iloc[i + 1]) for i in range(9)]
        if any(v is None for v in vals):
            continue
        rec = dict(zip(COLS, vals))
        if label in ("全国", "全 国"):
            national = rec | {"area_zh": "全国", "area_en": "China", "key": None, "url": url}
            continue
        k = prov_key(label)
        if not k:
            continue
        rows.append(rec | {"key": k, "name_zh": k, "name_en": prov_en(k), "url": url})
    return rows, national


def checks(tag: str, rows: list[dict], national: dict) -> list[str]:
    out = []
    if not national:
        return [f"CHECK {tag}: national row NOT FOUND — every sum check skipped."]
    for col in ("pop15_total", "illiterate_total"):
        s = sum(r[col] for r in rows)
        d = s - national[col]
        out.append(f"CHECK {tag} sum({col}) over {len(rows)} provinces = {s:,.0f} vs national "
                   f"{national[col]:,.0f} -> diff {d:,.0f} {'OK' if abs(d) < 1 else 'MISMATCH'}")
    bad_mf = [r.get("name_zh", "全国") for r in rows + [national]
              if abs(r["pop15_male"] + r["pop15_female"] - r["pop15_total"]) > 0.5
              or abs(r["illiterate_male"] + r["illiterate_female"] - r["illiterate_total"]) > 0.5]
    out.append(f"CHECK {tag} male+female==total: {'OK' if not bad_mf else 'FAILS ' + ','.join(bad_mf)}")
    bad_pct = []
    for r in rows + [national]:
        for n_, d_, p_ in (("illiterate_total", "pop15_total", "illiterate_pct_total"),
                           ("illiterate_male", "pop15_male", "illiterate_pct_male"),
                           ("illiterate_female", "pop15_female", "illiterate_pct_female")):
            if r[d_] and abs(r[n_] / r[d_] * 100 - r[p_]) > 0.011:
                bad_pct.append(f"{r.get('name_zh', '全国')}:{p_}")
    out.append(f"CHECK {tag} printed % reproduces from its own numerator/denominator: "
               f"{'OK' if not bad_pct else 'FAILS ' + ','.join(bad_pct[:8])}")
    missing = [k for k in MAINLAND if k not in {r["key"] for r in rows}]
    out.append(f"CHECK {tag} province coverage {len(rows)}/31"
               + (f" — missing {','.join(missing)}" if missing else " OK"))
    return out


def main() -> None:
    notes, data2010, nat2010 = [], {}, {}
    for cut, tid, title in C2010_TABLES:
        try:
            rows, national = parse_2010(tid)
        except Exception as e:                                        # noqa: BLE001
            notes.append(f"2010 {cut} ({tid}) FAILED: {str(e)[:140]}")
            continue
        for r in rows:
            r["year"], r["cut"], r["table"], r["method"] = 2010, cut, title, "html-table"
        if national:
            national |= {"year": 2010, "cut": cut, "table": title, "method": "html-table"}
        data2010[cut] = rows
        nat2010[cut] = national
        notes += checks(f"2010/{cut}", rows, national)

    rows2020, nat2020 = [], {}
    for rec in C2020_ROWS:
        label, vals = rec[0], rec[1:]
        d = dict(zip(COLS, vals)) | {"year": 2020, "cut": "total", "table": C2020_TITLE,
                                     "method": "transcribed-from-image", "url": C2020_IMAGE}
        if label == "全国":
            nat2020 = d | {"area_zh": "全国", "area_en": "China", "key": None}
        else:
            k = prov_key(label)
            rows2020.append(d | {"key": k, "name_zh": k, "name_en": prov_en(k)})
    notes += checks("2020/total", rows2020, nat2020)
    notes.append(f"2020 city/town/rural companions exist but are NOT transcribed: "
                 + "; ".join(f"{c} {u}" for c, u, _ in C2020_NOT_TRANSCRIBED))

    # --------------------------------------------------- 7th census Communiqué No. 6
    ct = _plain(COMMUNIQUE6)
    q = next((l for l in ct.split("\n") if "文盲率" in l and "2.67" in l), "")
    q_def = next((l for l in ct.split("\n") if l.startswith("[4]") or "文盲率是指" in l), "")
    q_avg = next((l for l in ct.split("\n") if "平均受教育年限由" in l), "")
    national_rate = {
        "year": 2020, "illiterate_population": 37750200, "illiterate_rate_pct": 2.67,
        "illiterate_rate_pct_2010": 4.08, "change_pp": -1.41,
        "definition_zh": "文盲人口（15岁及以上不识字的人）",
        "denominator_note": "文盲率 here is illiterates over the TOTAL population of the 31 mainland "
                            "provinces plus servicemen — NOT over the 15+ population. The census "
                            "tabulation's own ratio on the same table (illiterates / 15+ population) "
                            "is 3.26%.",
        "quote": q or "（quote not re-found on the live page）",
        "definition_quote": q_def, "mean_years_schooling_quote": q_avg,
        "source_url": COMMUNIQUE6, "publisher": NBS, "retrieved": today(),
        "method": "quoted-from-official-page", "verified": bool(q),
    }
    if not q:
        national_rate["suspect"] = True
    notes.append(f"CHECK Communiqué No. 6 quote re-found on the live page: "
                 f"{'OK' if q else 'NOT FOUND — row flagged suspect'}")
    # the two denominators, made explicit
    if nat2020:
        tab_pct = round(nat2020["illiterate_total"] / nat2020["pop15_total"] * 100, 2)
        notes.append(f"CHECK denominators: tabulation 1-7 prints {nat2020['illiterate_pct_total']}% "
                     f"(illiterates {nat2020['illiterate_total']:,} / 15+ population "
                     f"{nat2020['pop15_total']:,} = {tab_pct}%), while Communiqué No. 6 prints 2.67% "
                     f"on the whole population. Different measures, both kept.")
        d = 37750200 - nat2020["illiterate_total"]
        notes.append(f"CHECK Communiqué illiterate population 37,750,200 vs tabulation 1-7 "
                     f"{nat2020['illiterate_total']:,} -> difference {d:,} (the communiqué total "
                     f"includes servicemen and persons whose usual residence could not be "
                     f"determined, which the by-region tabulation excludes). Not reconciled away.")
    if nat2010.get("total"):
        d10 = 54656573 - nat2010["total"]["illiterate_total"]
        notes.append(f"CHECK 2010: Communiqué No. 6 implies a 2010 illiterate population of "
                     f"54,656,573 (37,750,200 + 16,906,373) vs tabulation 1-9 "
                     f"{nat2010['total']['illiterate_total']:,.0f} -> difference {d10:,} — same "
                     f"servicemen/undetermined-residence gap. Not reconciled away.")
    notes.append("The census asks NO language question. 文盲/识字 is the closest published proxy and "
                 "is about reading, not about which language a person speaks.")

    payload = {
        "by_region_2010": data2010, "national_2010": nat2010,
        "by_region_2020": rows2020, "national_2020": nat2020,
        "national_rate_communique": national_rate,
        "not_transcribed": [{"cut": c, "url": u, "table": t} for c, u, t in C2020_NOT_TRANSCRIBED],
    }
    sources = [{"name": t, "publisher": NBS, "url": f"{C6}/html/{tid}.htm", "retrieved": today(),
                "method": "html-table"} for _, tid, t in C2010_TABLES]
    sources.append({"name": C2020_TITLE, "publisher": NBS, "url": C2020_IMAGE,
                    "retrieved": today(), "method": "transcribed-from-image",
                    "note": "7th census tabulation, published only as a JPG; reconciled against its "
                            "own printed national totals and percentages"})
    sources.append({"name": "第七次全国人口普查公报（第六号）——人口受教育情况", "publisher": NBS,
                    "url": COMMUNIQUE6, "retrieved": today(), "method": "quoted-from-official-page"})
    save_raw("cn_literacy", payload, sources=sources, notes=notes)
    n = sum(len(v) for v in data2010.values()) + len(rows2020) + 1
    ckpt_mark("cn_literacy", ok=True, rows=n,
              note=f"2010 {'/'.join(f'{k}:{len(v)}' for k, v in data2010.items())}; 2020 total:{len(rows2020)}")
    for ln in notes:
        print("  -", ln)


if __name__ == "__main__":
    main()
