# China lanes — shared brief (read first)

The Singapore Nation Tracker (this repository) is being extended to a
second country. One pipeline, one web shell, a country switch. Everything China lives under:
`pipeline/cn/sources/*.py` (fetchers) · `pipeline/cn/build/*.py` (builders) · `pipeline/cn/cn_lib.py`
(province register, shared helpers) · `data/cn/raw`, `data/cn/geo`, `state/cn`, `web/data/cn` ·
`docs/cn/SOURCES_*.md` (source registers). Run anything China with env `SGNT_COUNTRY=cn`, e.g.
`SGNT_COUNTRY=cn python3 pipeline/cn/sources/cn_macro.py`; `pipeline/common.py` reads the env and
points RAW/GEO/WEB/STATE at the China trees. Python: /Library/Frameworks/Python.framework/Versions/3.13/bin/python3
(pandas, lxml, bs4, openpyxl, shapely, PIL available; **no xlrd** — parse the HTML table pages, not .xls).

## Fetcher template
```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # pipeline/
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))         # pipeline/cn/
from common import fetch, get_json, get_text, save_raw, ckpt_mark, now_sgt   # fetch(url, headers=..., ttl=...) -> bytes, 24h cache
from cn_lib import PROVINCES, MAINLAND, prov_key, prov_en, src
...
save_raw("cn_<slug>", payload, sources=[src(...)], notes=[...])   # -> data/cn/raw/cn_<slug>.json {_meta, data}
ckpt_mark("cn_<slug>", ok=True, rows=N)
```
stats.gov.cn pages are GB2312/GB18030: decode with `bytes.decode("gb18030", errors="replace")`. Send a
browser User-Agent (common.fetch takes `headers=`). Be polite: sequential requests, cache is on.

## What is reachable (probed 2026-09-17)
- `data.stats.gov.cn` (NBS data portal + API): **403 WAF UrlACL from this network, browser or curl** — do not retry.
- China Statistical Yearbook `https://www.stats.gov.cn/sj/ndsj/<year>/indexeh.htm` (English) / `indexch.htm`:
  nav frame `left_.htm` lists tables. **2005–2014 editions: HTML tables** (`html/Z0205e.htm`-style, see the
  nav for exact ids); **2015+ editions: JPG images** (`html/E02-05.jpg` = table 2-5 in the 2024 edition).
- Census 2020 tabulation `https://www.stats.gov.cn/sj/pcsj/rkpc/7rp/zk/indexch.htm`: nav `left.htm`; every table is a
  **JPG** (`html/A0201.jpg` = vol.1 table 2-1 national population by ethnic group, 476×2127 px, legible;
  `html/A0104.jpg` = 1-4 population by region × sex × ethnic group, 15295×1455 px — crop into tiles).
- Census 2010 `https://www.stats.gov.cn/sj/pcsj/rkpc/6rp/indexch.htm`: nav `left.htm`; tables are **HTML**
  (`html/A0106a.htm`, parse with `pandas.read_html`) and `.xls` (needs xlrd — avoid).
- World Bank API `https://api.worldbank.org/v2/country/CHN/indicator/<ID>?format=json&per_page=100` works.
- Province boundaries: `https://geo.datav.aliyun.com/areas_v3/bound/100000_full.json` (Alibaba DataV GeoAtlas,
  **not an official publication** — label it as such wherever it is used).

## Rules (same spirit as the Singapore tracker)
1. Official Chinese publishers first: NBS (stats.gov.cn), census tabulations, MOF, MoE / State Language
   Commission, gov.cn, SCIO. World Bank / IMF / UN are accepted for macro time series **only as labelled
   republications of NBS data** (say so in the source note). Never use Wikipedia, Ethnologue, Baidu Baike
   or news sites as data; they may be named in a NOT AVAILABLE entry as "not used".
2. Every figure carries a source URL and retrieval date. A number read off an image is labelled
   `method: "transcribed-from-image"` with the image URL, and MUST be reconciled: provinces sum to the
   printed national total, shares sum to ~100, male + female = total. Record each check's result in the
   raw `_meta.notes`. If a check fails, keep the row but flag it `"suspect": true` — never silently fix.
3. Derived numbers are labelled derived. Never invent a number; a gap is recorded, not filled.
4. Provinces join on `cn_lib.prov_key()` (short Chinese name, e.g. "内蒙古"); store `key`, `name_zh`, `name_en`.
5. Each lane writes `docs/cn/SOURCES_<LANE>.md` with a register table (slug | publisher | URL | cadence |
   coverage | rows) and a `## NOT AVAILABLE` section — bullets there become the Home tab's named gaps.
6. Token discipline: never print whole tables; write scripts that print counts and 3-row samples;
   final report under 80 lines.

## Reachability, second probe (2026-09-18) — for the parity lanes
Answer from here: `www.mof.gov.cn` 200 (budget reports, monthly fiscal data), `www.gov.cn` 200 (NPC budget
reports, plan outlines, work reports), `www.npc.gov.cn` 301→https, `www.12371.cn` 200 and `cpc.people.com.cn`
200 (Party statistics communiqués), `www.mot.gov.cn` 200, `www.nea.gov.cn` 200, `www.safe.gov.cn` 200,
`www.mohrss.gov.cn` 200, `www.ndrc.gov.cn` 200, `www.chinabond.com.cn` 200 (slow), `www.mof.gov.cn` 200.
**Corrections after the lanes ran (2026-09-18):** `www.pbc.gov.cn` is a PRIMARY, fully reachable source —
one redirect to https, then plain server-rendered HTML (no JS challenge on ~450 pages): money supply monthly
2004+, loans/deposits 2000+, LPR fixings, benchmark rates, reserves 2002+, USD/CNY monthly. `www.safe.gov.cn`
likewise (BoP 1950+, IIP, external debt) — its `.xls` attachments need xlrd (not installed); the HTML tables
carry the same figures. `bgt.mof.gov.cn` and `yss.mof.gov.cn` answer intermittently (502s) — retry with
fallbacks. `npc.gov.cn` serves over http only (https fails at TLS). `gov.cn/guowuyuan/*` is 403 but
`gov.cn/gwyzzjg/` is 200. `chinamoney.com.cn` APIs 403. `www.mca.gov.cn` does not resolve.
Still blocked: `www.nhc.gov.cn` 412, `www.mohurd.gov.cn` timeout, `www.scio.gov.cn` 521 — use gov.cn copies of
white papers and the NBS communiqués instead. World Bank multi-country queries
(`country/CHN;IND;USA…`) work. Every fetcher re-checks its own URLs at run time and records failures in
`_meta.notes` rather than guessing.

## Parity target
The Singapore tracker's tabs are the template: P&L, Balance Sheet, Ministries (spending by function), Capex,
Politics, Population/People, Health, Education, Income, Housing, Transport, Port & Air, Defence, Money,
Economy, Resilience (food, energy, water, trade concentration), Targets (plan targets vs delivery),
Regions/Provinces, Peers. Read the matching `pipeline/build/build_<tab>.py` for the block structure a builder
will expect, and land raw fields that can feed those blocks.
