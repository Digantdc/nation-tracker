# Nation Tracker consolidation — resume here (24 Dec 2026, 08:50 SGT)

Goal: 44 tabs for two countries become one light, verdict-first site for 30 countries. Nothing deleted: old pages sit behind topics.
Branch `consolidation` (worktree `../wt-nation`). NOT merged, NOT published. The live site is still the old version.

## Built and checked in a browser
- All countries (table, picture, shock test, what changed), a page per country, Compare (four at most), Singapore/China topic
  cards, ranked maps, folded sections on the old pages, map engine loaded only on the map pages.
- Checked: desktop, tablet and phone widths, light and dark, filters, column menus, ticks, guide, Compare, Back, picker, old pages.
- Tests: test_world, test_wb360, test_run_all_order = 29 passed.

## Left, in order
1. Look at: tablet and map pictures (taken, not yet reviewed), Classic and 2-3 other skins. An unknown address shows All countries
   but keeps its text in the address bar.
2. Run the rest of `tests/` here, then from the cockpit repo `tests/`: test_w1_bonds_nation_views, test_tip_cards, test_ig_rollout,
   test_cvw_sync, test_best_angle, test_sibling_skins (they read this site's index.html).
3. Cockpit edits (shared files: snapshot, md5 check, anchored): `world_` keys in `cockpit/ops_status.py` `_group_nation`; one
   non-fatal nightly line after `fetch_country_macro.py` that runs `pipeline/world/sources/live.py` then
   `pipeline/world/build/build_world.py`; the "Singapore & China" wording in `pipeline/seo_public.py`.
4. Merge into main, push, run `./run_all.sh --country world` once there (its raw folder is git-ignored), rebuild.
5. Check `.deploy-hold` and other sessions' unfinished files, then `bash deploy_public.sh` in the cockpit repo; check /nation/ live.
6. Clean up: remove the temporary `nation-next` entry (port 8810) from the workspace `.claude/launch.json`; remove the worktree;
   update README/PROJECT_STATE.
7. Tell the 3D-twin session: the public build now leaves out `twin/` until `web/twin/PUBLIC` exists; its link is a card under
   Singapore > Places and a chip on the map page, on localhost only.
8. Propose separately: the cockpit's TradingView economics read should take the freshest of several answers
   (`pipeline/tv_source.py`); it reads once, and 6 of 175 cells differed.

## Facts worth keeping
- World Bank data now comes through Data360 (`pipeline/wb360.py`); the older address hangs.
- China's blank "% of GDP" (since 19 Dec) is fixed on this branch by building `build_basis.py` first.
- Never commit the symlinks `data/raw`, `data/geo`, `data/cn/raw` in the worktree. `web/twin`, `data/twin`, `pipeline/twin`
  belong to another session.
