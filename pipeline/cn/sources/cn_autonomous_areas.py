"""cn_autonomous_areas -- the register of China's ethnic autonomous areas (民族自治地方).

Publisher: National Ethnic Affairs Commission (国家民族事务委员会 / NEAC)
  https://www.neac.gov.cn/seac/ztzl/mzzzdf/index.shtml

One page, three headed lists: 自治区 (autonomous regions, 5), 自治州 (autonomous prefectures, 30)
and 自治县、旗 (autonomous counties and banners, 120). The first two print province prefix + local
name (吉林延边朝鲜族自治州); the third groups entries under a province <h5> and prints the local name
alone. This lane normalises both into province + local name so rows join the province register on
`cn_lib.prov_key()`, and tags each entry with the titular ethnic groups named in its own name
(matched against the census register in cn_ethnic_2010.ETHNIC_EN, so the tags use the same verbatim
Chinese names). The page's footer navigation lives inside the same container, so entries are
accepted on their own name suffix rather than on position.
"""
import sys, os, re

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, save_raw, ckpt_mark, today                                       # noqa: E402
from cn_lib import PROVINCES, prov_key, prov_en, src                                       # noqa: E402
from cn_ethnic_2010 import ETHNIC_EN, RECOGNISED                                           # noqa: E402

URL = "https://www.neac.gov.cn/seac/ztzl/mzzzdf/index.shtml"
PUB = "National Ethnic Affairs Commission of the PRC (国家民族事务委员会)"
# heading -> (English level, published count, the suffix every entry under it must end in).
# The suffix is what bounds the last section: the page's footer navigation sits inside the same
# container with no further <h4>, so entries are accepted on their own name, not on position.
LEVELS = {"自治区": ("autonomous region", 5, ("自治区",)),
          "自治州": ("autonomous prefecture", 30, ("自治州",)),
          "自治县、旗": ("autonomous county / banner", 120, ("自治县", "自治旗"))}
# The titular group appears in an area's name without the 族 suffix (维吾尔自治区, 哈萨克自治州 ...),
# so match on the stem. Longest stem first so 柯尔克孜 is not shadowed by a shorter stem.
STEMS = sorted(((z[:-1], z) for z in RECOGNISED if z != "汉族"), key=lambda t: -len(t[0]))
# provinces whose own name contains an autonomy suffix, longest first
PROV_PREFIXES = sorted(((p[2], p[2]) for p in PROVINCES), key=lambda t: -len(t[0]))

CHECKS: list[dict] = []


def _chk(name, ok, detail):
    CHECKS.append({"check": name, "ok": bool(ok), "detail": detail})
    print(("  OK   " if ok else "  FAIL ") + name + " :: " + detail)


def titular(name: str) -> list[dict]:
    """Ethnic groups named in the area's own name, in the order they appear."""
    found = []
    for stem, zh in STEMS:
        i = name.find(stem)
        if i >= 0 and not any(i >= s and i < e for s, e, _ in found):
            found.append((i, i + len(stem), zh))
    return [{"zh": z, "en": ETHNIC_EN[z]} for _s, _e, z in sorted(found)]


def main():
    print("cn_autonomous_areas :: NEAC 民族自治地方")
    html = fetch(URL, ttl=86400).decode("utf8", "replace")
    body = html[html.find("mzzzdf_list"):]

    def items(block):
        out = [re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", x)) for x in
               re.findall(r"<li>(.*?)</li>", block, re.S)]
        return [x for x in out if x]

    # the page's own section headings, in page order
    heads = [(m.start(), re.sub(r"\s+", "", m.group(1))) for m in re.finditer(r"<h4>(.*?)</h4>", body, re.S)]
    heads.append((len(body), None))
    areas, counts = [], {}
    for (s, head), (e, _) in zip(heads, heads[1:]):
        if head not in LEVELS:
            continue
        sect = body[s:e]
        level_en, _expected, suffixes = LEVELS[head]
        keep = lambda xs: [x for x in xs if x.endswith(suffixes)]
        rows = []
        if "<h5>" in sect:
            # 自治县、旗: grouped under a province <h5>, names printed WITHOUT the province prefix
            for m in re.finditer(r"<h5>(.*?)</h5>(.*?)(?=<h5>|$)", sect, re.S):
                prov = prov_key(re.sub(r"\s+", "", re.sub(r"<[^>]+>", "", m.group(1))))
                if prov is None:
                    continue
                rows += [(prov, x, prov + x) for x in keep(items(m.group(2)))]
        else:
            # 自治区 / 自治州: the province prefix is part of the printed name
            for full in keep(items(sect)):
                if head == "自治区":                    # the region IS the province
                    rows.append((prov_key(full), full, full))
                    continue
                prov, local = None, full
                for pre, _ in PROV_PREFIXES:
                    if full.startswith(pre):
                        prov, local = pre, full[len(pre):]
                        break
                rows.append((prov, local, full))
        counts[head] = len(rows)
        for prov, local, full in rows:
            areas.append({"name_zh": full, "local_name_zh": local, "level_zh": head,
                          "level_en": level_en,
                          "is_banner": local.endswith("自治旗"),
                          "province_key": prov,
                          "province_en": prov_en(prov) if prov else None,
                          "titular_groups": titular(local)})
    for head, (level_en, expected, _sfx) in LEVELS.items():
        _chk(f"{head} count matches the published number of {level_en}s",
             counts.get(head) == expected, f"page lists {counts.get(head)}, expected {expected}")
    noprov = [a["name_zh"] for a in areas if not a["province_key"]]
    _chk("every area resolves to a province in cn_lib.PROVINCES", not noprov,
         f"{len(areas)} areas, unresolved: {noprov or 'none'}")
    notit = [a["name_zh"] for a in areas if not a["titular_groups"]]
    _chk("every area names a titular ethnic group, except the 各族 (multi-ethnic) ones",
         all("各族" in n for n in notit),
         f"{len(areas)} areas; {len(notit)} name no single group: {notit or 'none'}")
    banners = [a["name_zh"] for a in areas if a["is_banner"]]
    _chk("the three autonomous banners (自治旗) are present and all in Inner Mongolia",
         len(banners) == 3 and all(a["province_key"] == "内蒙古" for a in areas if a["is_banner"]),
         f"{len(banners)}: {', '.join(banners)}")

    by_prov = {}
    for a in areas:
        by_prov[a["province_key"]] = by_prov.get(a["province_key"], 0) + 1
    payload = {"areas": areas,
               "counts_by_level": {k: counts.get(k) for k in LEVELS},
               "counts_by_province": by_prov,
               "total": len(areas), "checks": CHECKS}
    notes = [
        "Method: html-list. The NEAC page prints names only -- no codes, no population, no "
        "establishment date; province and titular-group columns here are DERIVED by splitting the "
        "printed name, not published as separate fields.",
        "自治县 as NEAC lists it includes Inner Mongolia's three 自治旗 (autonomous banners); "
        "`is_banner` separates them.",
        "The page carries no 'as at' date; treat it as the standing list, not a dated snapshot.",
    ] + [f"CHECK {'PASS' if c['ok'] else 'FAIL'}: {c['check']} -- {c['detail']}" for c in CHECKS]
    if any(not c["ok"] for c in CHECKS):
        payload["suspect"] = True
        notes.insert(0, "SUSPECT: one or more checks failed; rows kept unmodified.")
    save_raw("cn_autonomous_areas", payload,
             sources=[src("民族自治地方 (ethnic autonomous areas)", URL, PUB,
                          retrieved=today(), method="html-list")],
             notes=notes)
    ckpt_mark("cn_autonomous_areas", ok=all(c["ok"] for c in CHECKS), rows=len(areas),
              note=f"{sum(c['ok'] for c in CHECKS)}/{len(CHECKS)} checks pass")
    print(f"done: {len(areas)} areas, {sum(c['ok'] for c in CHECKS)}/{len(CHECKS)} checks pass")


if __name__ == "__main__":
    main()
