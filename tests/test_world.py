"""The 30-country lane: rules (pure), the built files, and the topic cards cut from the Singapore and China pages. Offline.

Run:  python3 -m pytest -q tests/test_world.py   (from the repo root)
"""
import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "pipeline"), os.path.join(ROOT, "pipeline", "world"), os.path.join(ROOT, "pipeline", "world", "build")]
WEB = os.path.join(ROOT, "web", "data")

import rules  # noqa: E402
import spec   # noqa: E402


def load(*p):
    with open(os.path.join(WEB, *p), encoding="utf-8") as f:
        return json.load(f)


class Rules(unittest.TestCase):
    def test_bands_have_no_gaps_and_known_words(self):
        for k, bands in rules.CUTS.items():
            self.assertIn(k, spec.METRICS)
            self.assertIsNone(bands[0][0], k)
            self.assertIsNone(bands[-1][1], k)
            for a, b in zip(bands, bands[1:]):
                self.assertEqual(a[1], b[0], k)
            self.assertLessEqual({w for *_, w in bands}, set(rules.BEST_FIRST), k)

    def test_status(self):
        for k, v, want in (("budget", -3.1, "watch"), ("budget", -3, "good"), ("budget", -6.5, "bad"), ("cpi", 2, "good"), ("cpi", -0.1, "bad"),
                           ("cpi", 5.4, "bad"), ("debt", 60, "good"), ("debt", 101, "bad"), ("energy", -700, "good"), ("tfr", 0.7, "bad"), ("gini", 40, None), ("cpi", None, None)):
            self.assertEqual(rules.status(k, v), want, (k, v))

    def test_debt_drift(self):
        # owes 100, gap 3, economy grows 5% in money terms: +3 borrowed, −100 × 0.05 / 1.05 worn away
        self.assertAlmostEqual(rules.drift(100, -3, 3, 2), 3 - 100 * 0.05 / 1.05, places=9)

    def test_crossed(self):
        self.assertEqual(rules.crossed("debt", 99.4, 102.1), (100, "Government debt passed 100% of GDP", "worse"))
        self.assertEqual(rules.crossed("budget", -3.2, -2.4)[2], "better")
        self.assertEqual(rules.crossed("cpi", 0.3, 3.2)[0], 3)             # passed 1% and 3%: the nearer line is the news
        self.assertIsNone(rules.crossed("cpi", 2.9, 3.1))                  # a wobble across the line
        self.assertIsNone(rules.crossed("cpi", 3.5, 3.9))
        self.assertIsNone(rules.crossed("cpi", None, 3.9))

    def test_ten_year_average_needs_eight_years(self):
        self.assertIsNone(rules.pct_a_year({str(y): 2 for y in range(2019, 2026)}))
        self.assertAlmostEqual(rules.pct_a_year({str(y): 2 for y in range(2010, 2026)}), 2)

    def test_every_measure_named_anywhere_is_defined(self):
        for q in spec.QUESTIONS:
            for k in [q["lead"], q["home"], *q["more"], *q["pic"]]:
                self.assertIn(k, spec.METRICS, q["k"])
        for k in [r[0] for r in rules.PRESSURE + rules.STRENGTH] + [r[0] for r in rules.LINES] + [c[0] for c in rules.COUNTS.values()] + spec.MOVE_ORDER:
            self.assertIn(k, spec.METRICS)
        self.assertEqual({r[0] for r in rules.LINES}, set(spec.MOVE_ORDER))
        self.assertEqual(set(rules.COUNTS), {q["k"] for q in spec.QUESTIONS})


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w, cls.h = load("world", "world.json"), load("world", "hist.json")

    def test_thirty_countries_each_with_a_verdict_and_two_sides(self):
        self.assertEqual(len(self.w["countries"]), 30)
        for c in self.w["countries"]:
            self.assertRegex(c["line"], r"^[A-Z].{20,160}\.$", c["id"])
            self.assertGreaterEqual(len(c["weak"]), 1, c["id"])
            self.assertGreaterEqual(len(c["strong"]), 1, c["id"])
            self.assertTrue(c["kind"], c["id"])

    def test_no_broken_words(self):
        for c in self.w["countries"]:
            for p in c["strong"] + c["weak"]:
                self.assertNotRegex(p["so"], r"None|nan|\{|\}|  |lambda", (c["id"], p["k"]))
            for n in c["note"].values():
                self.assertNotRegex(n["t"], r"[{}]", c["id"])
                self.assertTrue(n["url"].startswith(("https://", "#")), n["url"])

    def test_numbers_sit_inside_their_bands_and_ranks_inside_the_count(self):
        n = {k: m["n"] for k, m in self.w["metrics"].items()}
        for c in self.w["countries"]:
            for k, r in c["rk"].items():
                self.assertTrue(1 <= r <= n[k], (c["id"], k, r))
            for k, s in c["st"].items():
                self.assertEqual(s, rules.status(k, c["m"][k][0]), (c["id"], k))

    def test_a_number_the_yardstick_misreads_gets_a_note_not_a_verdict(self):
        by = {c["id"]: c for c in self.w["countries"]}
        for cid, k in spec.MUTED:
            self.assertNotIn(k, by[cid]["st"], (cid, k))
            self.assertIn(k, by[cid]["mute"])
        self.assertIn("invested", by["sg"]["note"]["debt"]["t"])

    def test_counts_and_headline_agree_with_the_rows(self):
        have = [c["m"]["tfr"][0] for c in self.w["countries"] if c["m"].get("tfr")]
        q = {x["k"]: x["count"] for x in self.w["questions"]}
        self.assertEqual((q["people"]["n"], q["people"]["of"]), (sum(v < 2.1 for v in have), len(have)))
        self.assertTrue(self.w["meta"]["headline"].startswith(f"{q['people']['n']} of 30 countries"))

    def test_moves_really_crossed_their_line(self):
        self.assertGreater(len(self.w["moves"]), 5)
        for m in self.w["moves"]:
            self.assertLess((m["was"] - m["line"]) * (m["to"] - m["line"]), 0, m)
        keys = [(m["id"], m["k"]) for m in self.w["moves"]]
        self.assertEqual(len(keys), len(set(keys)))

    def test_history_lines_up_with_the_years(self):
        for k, by in self.h["s"].items():
            self.assertIn(k, self.w["metrics"])
            for cid, s in by.items():
                self.assertEqual(len(s), len(self.h["years"]), (k, cid))

    def test_china_notes_quote_this_sites_own_pages(self):
        cn = next(c for c in self.w["countries"] if c["id"] == "cn")
        page = next(b for b in load("cn", "balance.json")["blocks"] if b["type"] == "verdict")["text"]
        own = float(re.search(r"<b>([\d.]+)% of GDP</b>", page)[1])
        note = float(re.search(r"about (\d+)% of GDP", cn["note"]["debt"]["t"])[1])
        self.assertLessEqual(abs(own - note), 1.0)

    def test_nothing_the_owner_ruled_out(self):
        text = json.dumps(self.w["metrics"]).lower()
        for word in ("fair value", "upside", "consensus", "score of scores"):
            self.assertNotIn(word, text)

    def test_light_enough_to_open_fast(self):
        size = {f: os.path.getsize(os.path.join(WEB, "world", f)) for f in ("world.json", "hist.json", "chapters.json")}
        self.assertLess(size["world.json"], 150_000)
        self.assertLess(size["hist.json"], 110_000)
        self.assertLess(size["chapters.json"], 140_000)


class Chapters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import zz_build_chapters as z
        cls.z, cls.d = z, load("world", "chapters.json")

    def test_every_old_page_has_exactly_one_card(self):
        with open(os.path.join(ROOT, "web", "app.js"), encoding="utf-8") as f:
            sg = re.findall(r'\{ id: "([a-z]+)",\s+label:', f.read())
        cn = [t["id"] for t in load("cn", "_tabs.json")["tabs"]]
        for cc, tabs in (("sg", sg), ("cn", cn)):
            ids = [c["id"] for c in self.d["cards"][cc]]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(set(ids), set(tabs) - {"home"}, cc)

    def test_every_pick_still_matches_its_page(self):
        notes = []
        for cc, base, specs in (("sg", WEB, self.z.SG), ("cn", os.path.join(WEB, "cn"), self.z.CN)):
            for s in specs:
                self.z.card(cc, base, s, notes)
        self.z.maps(notes)
        self.assertEqual(notes, [])

    def test_cards_carry_numbers_and_a_drawable_chart(self):
        for cc, cards in self.d["cards"].items():
            for c in cards:
                if c["id"] == "map":
                    continue
                self.assertGreaterEqual(len(c["k"]), 3, (cc, c["id"]))
                self.assertFalse([k for k in c["k"] if k["v"] in ("None", "", "nan")], (cc, c["id"]))
                ch = c.get("c")
                if ch and ch["how"] != "rank":
                    self.assertTrue(all(len(s["v"]) == len(ch["x"]) for s in ch["s"]), (cc, c["id"]))
                    self.assertLessEqual(len(ch["x"]), 67)

    def test_maps_draw_every_region_that_has_people(self):
        self.assertEqual(len(self.d["maps"]["cn"]["shapes"]), 31)
        self.assertGreaterEqual(len(self.d["maps"]["sg"]["shapes"]), 50)


if __name__ == "__main__":
    unittest.main()
