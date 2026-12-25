# Nation Tracker consolidation (24-25 Dec 2026)

Owner: "nation tracker has become too heavy … do a consolidation … more actionable to understand different countries … good UI charts,
info cards". 44 tabs for two countries became one verdict-first site for 30. Nothing was deleted: the old pages sit behind topic cards.

**State (25 Dec, 15:20 SGT):** merged into main and pushed; running on localhost:8800. A publish by hand waits for the owner's yes. The
Cockpit's weekday 21:00 run publishes this folder in any case unless a deploy hold is set.

| | Before | After |
|---|---|---|
| Countries on one screen | 1 | 30 |
| Front page | 23 files, 2.6 MB | 22 files, 0.7 MB |
| Singapore P&L page | 3,536 px tall | 1,500 px (sections folded) |

**Checked:** text overlap on all 30 country pages and the 10 topic pages (desktop), a sample of both on tablet and phone; ten pages in all
38 looks for hard-to-read text (none); header height at 281 widths in three skins; 108 own tests; the Cockpit's contract tests except two in
`test_sibling_skins.py`, which fail on an unfinished skins edit from other work, with or without this one.

## Left
1. After the yes: `bash deploy_public.sh` in the Cockpit repo, then check /nation/ live on desktop and phone (use `?t=`).
2. `twin/` stays out of the public build until `web/twin/PUBLIC` exists. Its link is a card under Singapore > Places and a chip on the map
   page, on localhost only.

## Facts worth keeping
- World Bank data comes through Data360 (`pipeline/wb360.py`); the older address hangs.
- China's "% of GDP" went blank on 19 Dec because its base file was built last; `build_basis.py` now builds first.
- TradingView's scanner answers from several machines and some run weeks behind, so `live.py` reads it several times and keeps the newest.
