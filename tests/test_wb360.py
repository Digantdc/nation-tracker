"""World Bank questions put to the older address are answered from Data360 in the older shape -- offline: no request leaves.

Run:  python3 -m pytest -q tests/test_wb360.py   (from the repo root)
"""
import json
import os
import sys
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pipeline"))

import common  # noqa: E402
import wb360   # noqa: E402

URL = "https://api.worldbank.org/v2/country/{}/indicator/{}?format=json&per_page=20000"


def row(area, year, value):
    return {"REF_AREA": area, "TIME_PERIOD": year, "OBS_VALUE": value}


class Answer(unittest.TestCase):
    def ask(self, url, pages):
        self.asked = []

        def get(u):
            self.asked.append({k: v[0] for k, v in parse_qs(urlsplit(u).query).items()})
            return pages[len(self.asked) - 1]
        return wb360.answer(url, get)

    def test_same_shape_as_the_older_api(self):
        got = json.loads(self.ask(URL.format("CHN;SGP", "NY.GDP.MKTP.CD"), [
            {"count": 3, "value": [row("SGP", "2024", "547.39"), row("CHN", "2024", "18.0"), row("CHN", "2025", "19.5")]}]))
        head, rows = got
        self.assertEqual(head["pages"], 1)
        self.assertEqual([(r["countryiso3code"], r["date"], r["value"]) for r in rows],
                         [("CHN", "2025", 19.5), ("CHN", "2024", 18), ("SGP", "2024", 547.39)])   # as asked, newest first
        self.assertEqual(rows[0]["indicator"], {"id": "NY.GDP.MKTP.CD", "value": "GDP (current US$)"})
        self.assertEqual(self.asked[0]["INDICATOR"], "WB_WDI_NY_GDP_MKTP_CD")
        self.assertEqual(self.asked[0]["REF_AREA"], "CHN,SGP")

    def test_date_range_and_every_page_are_read(self):
        got = json.loads(self.ask(URL.format("CHN", "SP.POP.TOTL") + "&date=2006:2025&page=1", [
            {"count": 3, "value": [row("CHN", "2023", "1"), row("CHN", "2024", "2")]}, {"count": 3, "value": [row("CHN", "2025", "3")]}]))
        self.assertEqual(len(got[1]), 3)
        self.assertEqual((self.asked[0]["timePeriodFrom"], self.asked[0]["timePeriodTo"]), ("2006", "2025"))
        self.assertEqual([a["skip"] for a in self.asked], ["0", "2"])

    def test_missing_values_are_left_out_and_nothing_at_all_is_none(self):
        got = json.loads(self.ask(URL.format("CHN", "SP.POP.TOTL"), [{"count": 2, "value": [row("CHN", "2024", None), row("CHN", "2023", "5")]}]))
        self.assertEqual([r["date"] for r in got[1]], ["2023"])
        self.assertIsNone(self.ask(URL.format("CHN", "GC.DOD.TOTL.GD.ZS"), [{"count": 0, "value": []}]))

    def test_every_code_a_fetcher_asks_for_has_its_official_name(self):
        import glob
        import re
        root = os.path.join(os.path.dirname(HERE), "pipeline")
        used = set()
        for f in glob.glob(os.path.join(root, "sources", "peer_*.py")) + glob.glob(os.path.join(root, "cn", "sources", "cn_*.py")):
            with open(f, encoding="utf-8") as fh:
                used |= set(re.findall(r'"([A-Z]{2}(?:\.[A-Z0-9]+){2,6})"', fh.read()))
        self.assertGreater(len(used), 100)
        self.assertEqual(sorted(used - set(wb360.NAMES)), [])


class FetchHook(unittest.TestCase):
    def test_fetch_answers_from_data360_and_never_calls_the_older_address(self):
        real, calls = common.fetch, []

        def fake(url, **kw):
            calls.append(url)
            return json.dumps({"count": 1, "value": [row("CHN", "2025", "7")]}).encode()
        with mock.patch.object(common, "fetch", side_effect=fake):
            got = json.loads(real(URL.format("CHN", "SP.POP.TOTL"), ttl=0))
        self.assertEqual(got[1][0]["value"], 7)
        self.assertEqual([urlsplit(u).netloc for u in calls], ["data360api.worldbank.org"])

    def test_when_data360_has_nothing_the_older_address_is_tried_once(self):
        real, opened = common.fetch, []

        def no_net(req, timeout=None, context=None):
            opened.append((req.full_url, timeout))
            raise OSError("offline")
        with mock.patch.object(common, "fetch", side_effect=lambda u, **k: b'{"count": 0, "value": []}'), \
                mock.patch.object(common.urllib.request, "urlopen", side_effect=no_net), mock.patch.object(common.time, "sleep"):
            with self.assertRaises(RuntimeError):
                real(URL.format("CHN", "GC.DOD.TOTL.GD.ZS"), ttl=0, verbose=False)
        self.assertEqual(len(opened), 1)
        self.assertIn("api.worldbank.org/v2/", opened[0][0])
        self.assertLessEqual(opened[0][1], 20)

    def test_other_hosts_are_untouched(self):
        self.assertFalse(wb360.asks("https://tablebuilder.singstat.gov.sg/api/table/tabledata/M1"))
        self.assertFalse(wb360.asks("https://api.worldbank.org/v2/indicator"))


if __name__ == "__main__":
    unittest.main()
