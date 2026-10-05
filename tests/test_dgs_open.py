"""pipeline/dgs_open.py -- the data.gov.sg download client (api-open) -- hermetic tests: a local HTTP server stands in for
the API host and for the signed file URL, so nothing touches the network.

Covers: the record shape the datastore API used to return (so every fetcher is unchanged), the per-dataset cache,
initiate-download without / with a file URL (poll-download), request spacing, HTTP 429 (one polite retry, then stop with a
cool-down), a bot challenge (stop at once, never retried), and that the datastore_retry() wrappers do not retry a stop.
Run:  python3 -m pytest -q tests/test_dgs_open.py   (from the repo root)
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PIPE = os.path.join(os.path.dirname(HERE), "pipeline")
sys.path.insert(0, PIPE)

import dgs_open  # noqa: E402

CSV_A = "year,item,amount\r\n2020,Tax,1.5\r\n2021,Tax,2\r\n2022,\"Fees, other\",\r\n"
SECRET = "SECRETTOKEN123"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body=b"", ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        S = self.server.state
        S["calls"].append(self.path.split("?")[0])
        port = self.server.server_address[1]
        if self.path.startswith("/files/"):
            ds = self.path.split("?")[0].rsplit("/", 1)[1].rsplit(".", 1)[0]
            if S.get("file_404_first") and not S.get("file_served"):
                S["file_served"] = True
                return self._send(404, b"<Error>NoSuchKey</Error>", "application/xml")
            return self._send(200, S["csv"].get(ds, CSV_A).encode(), "text/csv", {"Last-Modified": "Fri, 20 Feb 2026 09:53:37 GMT"})
        m = re.match(r"^/v1/public/api/datasets/([^/]+)/(initiate-download|poll-download)$", self.path)
        if not m:
            return self._send(404, b"{}")
        ds, what = m.groups()
        mode = S["mode"]
        n = sum(1 for c in S["calls"] if c.endswith(what))
        url = f"http://127.0.0.1:{port}/files/{ds}.csv?X-Amz-Security-Token={SECRET}&X-Amz-Signature=abc"
        if mode == "challenge":
            return self._send(403, b"<html>Just a moment...</html>", "text/html", {"cf-mitigated": "challenge"})
        if mode == "429" or (mode == "429_once" and n == 1):
            return self._send(429, b'{"code":429}', extra={"Retry-After": "1"})
        if mode == "500_once" and n == 1:
            return self._send(500, b"{}")
        if mode == "poll":
            if what == "initiate-download":
                return self._send(201, json.dumps({"code": 0, "data": {"message": "initiated"}, "errorMsg": ""}).encode())
            if n == 1:
                return self._send(200, json.dumps({"code": 0, "data": {"status": "IN_PROGRESS"}, "errorMsg": ""}).encode())
        if mode == "poll_failed" and what == "poll-download":
            return self._send(200, json.dumps({"code": 0, "data": {"status": "DOWNLOAD_FAILED"}, "errorMsg": ""}).encode())
        if mode == "poll_failed":
            return self._send(201, json.dumps({"code": 0, "data": {"message": "initiated"}, "errorMsg": ""}).encode())
        if mode == "api_error":
            return self._send(200, json.dumps({"code": 1, "data": None, "errorMsg": "dataset not found"}).encode())
        self._send(201 if what == "initiate-download" else 200,
                   json.dumps({"code": 0, "data": {"status": "DOWNLOAD_SUCCESS", "url": url}, "errorMsg": ""}).encode())


class DgsOpenBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.srv.state = {}
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dgsopen_test_")
        self.srv.state.clear()
        self.srv.state.update({"calls": [], "mode": "ok", "csv": {}})
        self.env = {"NT_DGS_DIR": self.tmp, "NT_DGS_MIN_INTERVAL": "0",
                    "NT_DGS_OPEN_BASE": f"http://127.0.0.1:{self.port}/v1/public/api"}
        self._old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self._sleep = dgs_open.time.sleep
        self.sleeps = []
        dgs_open.time.sleep = lambda s: self.sleeps.append(s)        # no real waiting for backoffs

    def tearDown(self):
        dgs_open.time.sleep = self._sleep
        for k, v in self._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def api_calls(self):
        return [c for c in self.srv.state["calls"] if c.startswith("/v1/")]


class Records(DgsOpenBase):
    def test_records_have_the_datastore_shape(self):
        rows = dgs_open.records("d_aaaa1111")
        self.assertEqual(rows[0], {"_id": 1, "year": "2020", "item": "Tax", "amount": "1.5"})
        self.assertEqual(list(rows[0]), ["_id", "year", "item", "amount"])      # _id first, then the file's column order
        self.assertEqual([r["_id"] for r in rows], [1, 2, 3])
        self.assertEqual(rows[2]["item"], "Fees, other")                          # quoted comma kept
        self.assertIsNone(rows[2]["amount"])                                      # an empty cell is null, as in the datastore
        self.assertTrue(all(v is None or isinstance(v, str) for r in rows for k, v in r.items() if k != "_id"))
        self.assertEqual(dgs_open.parse_csv(CSV_A.encode())[2]["amount"], "")     # the raw parser keeps the text

    def test_wide_datastore_tables_keep_the_datastores_column_order(self):
        wide = "DataSeries,2025,2024,2023\nTotal,3,2,1\n  Male,1,1,0\n"            # SingStat shape: newest year first
        self.srv.state["csv"]["d_wide0001"] = wide
        rows = dgs_open.records("d_wide0001")
        self.assertEqual(list(rows[0]), ["_id", "2023", "2024", "2025", "DataSeries"])   # years ascending, label last
        self.assertEqual(rows[1], {"_id": 2, "2023": "0", "2024": "1", "2025": "1", "DataSeries": "  Male"})
        self.srv.state["csv"]["d_other001"] = "DataSeries,2025,note\nTotal,3,x\n"       # not purely years: file order kept
        self.assertEqual(list(dgs_open.records("d_other001")[0]), ["_id", "DataSeries", "2025", "note"])
        self.srv.state["csv"]["d_tidy0001"] = "year,DataSeries\n2020,a\n"               # label not first: file order kept
        self.assertEqual(list(dgs_open.records("d_tidy0001")[0]), ["_id", "year", "DataSeries"])

    def test_parse_csv_edge_cases(self):
        self.assertEqual(dgs_open.parse_csv("﻿a,b\n1,2\n\n3\n".encode("utf8")),
                         [{"a": "1", "b": "2"}, {"a": "3", "b": ""}])            # BOM, blank line, short row
        self.assertEqual(dgs_open.parse_csv(b""), [])
        self.assertEqual(dgs_open.parse_csv(b"a,b\n"), [])
        self.assertEqual(dgs_open.parse_csv(b'a\n"x\ny"\n'), [{"a": "x\ny"}])    # newline inside quotes

    def test_paging_window_matches_the_old_datastore_loop(self):
        self.srv.state["csv"]["d_big00001"] = "n\n" + "".join(f"{i}\n" for i in range(25))
        self.assertEqual(len(dgs_open.records("d_big00001", limit=10, max_rows=400000)), 25)
        self.assertEqual(len(dgs_open.records("d_big00001", limit=10, max_rows=20)), 20)   # two pages of 10
        self.assertEqual(len(dgs_open.records("d_big00001", limit=10, max_rows=15)), 20)   # whole pages, like the loop

    def test_filters_match_on_text_and_keep_the_original_row_id(self):
        rows = dgs_open.records("d_aaaa1111", filters={"year": ["2021", 2022]})
        self.assertEqual([(r["_id"], r["year"]) for r in rows], [(2, "2021"), (3, "2022")])
        self.assertEqual(dgs_open.records("d_aaaa1111", filters={"item": "Nope"}), [])

    def test_bad_dataset_id_is_refused_before_any_request(self):
        with self.assertRaises(dgs_open.DgsOpenError):
            dgs_open.download_bytes("../etc/passwd")
        self.assertEqual(self.srv.state["calls"], [])

    def test_common_dgs_datastore_goes_through_the_download_flow(self):
        import common
        rows = common.dgs_datastore("d_aaaa1111", limit=10000)
        self.assertEqual([r["year"] for r in rows], ["2020", "2021", "2022"])
        self.assertEqual(common.dgs_poll_download("d_aaaa1111"), CSV_A.encode())
        self.assertTrue(issubclass(common.DgsOpenStop, common.DgsOpenError))


class Flow(DgsOpenBase):
    def test_one_api_request_per_dataset_and_a_cache_hit_costs_none(self):
        dgs_open.download_bytes("d_aaaa1111")
        self.assertEqual(self.api_calls(), ["/v1/public/api/datasets/d_aaaa1111/initiate-download"])
        dgs_open.download_bytes("d_aaaa1111")
        dgs_open.records("d_aaaa1111")
        self.assertEqual(len(self.api_calls()), 1)                                  # served from the cache
        meta = json.load(open(os.path.join(self.tmp, "dgs_open", "d_aaaa1111.json")))
        self.assertEqual(meta["last_modified"], "Fri, 20 Feb 2026 09:53:37 GMT")
        self.assertEqual(meta["bytes"], len(CSV_A.encode()))

    def test_an_expired_cache_is_fetched_again(self):
        dgs_open.download_bytes("d_aaaa1111")
        p = os.path.join(self.tmp, "dgs_open", "d_aaaa1111.bin")
        old = time.time() - 90000
        os.utime(p, (old, old))
        dgs_open.download_bytes("d_aaaa1111", ttl=86400)
        self.assertEqual(len(self.api_calls()), 2)

    def test_initiate_without_a_file_url_polls_until_ready(self):
        self.srv.state["mode"] = "poll"
        self.assertEqual(dgs_open.download_bytes("d_bbbb2222"), CSV_A.encode())
        self.assertEqual([c.rsplit("/", 1)[1] for c in self.api_calls()],
                         ["initiate-download", "poll-download", "poll-download"])

    def test_file_not_ready_yet_falls_back_to_polling(self):
        self.srv.state["file_404_first"] = True
        self.assertEqual(dgs_open.download_bytes("d_cccc3333"), CSV_A.encode())
        self.assertEqual([c.rsplit("/", 1)[1] for c in self.api_calls()], ["initiate-download", "poll-download"])

    def test_a_failed_export_and_an_api_error_raise_ordinary_errors(self):
        self.srv.state["mode"] = "poll_failed"
        with self.assertRaises(dgs_open.DgsOpenError) as cm:
            dgs_open.download_bytes("d_dddd4444")
        self.assertNotIsInstance(cm.exception, dgs_open.DgsOpenStop)
        self.srv.state["mode"] = "api_error"
        with self.assertRaises(dgs_open.DgsOpenError) as cm:
            dgs_open.download_bytes("d_eeee5555")
        self.assertIn("dataset not found", str(cm.exception))

    def test_a_server_error_is_retried_with_a_backoff(self):
        self.srv.state["mode"] = "500_once"
        self.assertEqual(dgs_open.download_bytes("d_ffff6666"), CSV_A.encode())
        self.assertEqual(self.sleeps, [10])

    def test_requests_are_spaced(self):
        os.environ["NT_DGS_MIN_INTERVAL"] = "0.4"
        dgs_open.time.sleep = self._sleep                                          # real sleeps for this one
        t0 = time.time()
        for ds in ("d_gggg7777", "d_hhhh8888", "d_iiii9999"):
            dgs_open.download_bytes(ds)
        self.assertGreaterEqual(time.time() - t0, 0.75)                            # 3 requests -> two gaps of 0.4 s
        self.assertEqual(len(self.api_calls()), 3)

    def test_no_signed_url_or_token_reaches_the_log_or_an_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            dgs_open.download_bytes("d_aaaa1111")
        self.assertNotIn(SECRET, err.getvalue())
        self.assertNotIn("X-Amz", err.getvalue())


class StopRules(DgsOpenBase):
    def test_429_gets_one_polite_retry_then_stops_with_a_cooldown(self):
        self.srv.state["mode"] = "429"
        with self.assertRaises(dgs_open.DgsOpenStop):
            dgs_open.download_bytes("d_aaaa1111")
        self.assertEqual(len(self.api_calls()), 2)                                  # the request and its single retry
        self.assertEqual(self.sleeps, [1.0])                                        # Retry-After honoured
        st = dgs_open.status()
        self.assertTrue(st["blocked"])
        self.assertIn("429", st["reason"])
        self.assertGreater(st["seconds_left"], 7000)

    def test_a_second_429_within_15_minutes_stops_without_another_retry(self):
        self.srv.state["mode"] = "429_once"                                         # the first call: one 429, then served
        self.assertEqual(dgs_open.download_bytes("d_aaaa1111"), CSV_A.encode())
        self.srv.state["calls"].clear()
        self.srv.state["mode"] = "429"                                              # a later call, still inside the window
        with self.assertRaises(dgs_open.DgsOpenStop):
            dgs_open.download_bytes("d_bbbb2222")
        self.assertEqual(len(self.api_calls()), 1)                                  # stopped at once: no backoff, no retry
        self.assertTrue(dgs_open.status()["blocked"])

    def test_a_cooldown_stops_every_later_call_without_a_request(self):
        self.srv.state["mode"] = "429"
        with self.assertRaises(dgs_open.DgsOpenStop):
            dgs_open.download_bytes("d_aaaa1111")
        n = len(self.srv.state["calls"])
        self.srv.state["mode"] = "ok"                                               # even if the server recovers
        for ds in ("d_aaaa1111", "d_bbbb2222"):
            with self.assertRaises(dgs_open.DgsOpenStop):
                dgs_open.records(ds)
        self.assertEqual(len(self.srv.state["calls"]), n)                          # nothing was sent
        dgs_open.reset()
        self.assertFalse(dgs_open.status()["blocked"])
        self.assertEqual(len(dgs_open.records("d_aaaa1111")), 3)

    def test_one_429_that_clears_on_the_retry_is_not_a_stop(self):
        self.srv.state["mode"] = "429_once"
        self.assertEqual(dgs_open.download_bytes("d_aaaa1111"), CSV_A.encode())
        self.assertFalse(dgs_open.status()["blocked"])

    def test_a_bot_challenge_stops_at_once_and_is_never_retried(self):
        self.srv.state["mode"] = "challenge"
        with self.assertRaises(dgs_open.DgsOpenStop):
            dgs_open.download_bytes("d_aaaa1111")
        self.assertEqual(len(self.api_calls()), 1)
        self.assertEqual(self.sleeps, [])
        st = dgs_open.status()
        self.assertTrue(st["blocked"])
        self.assertIn("challenge", st["reason"])
        self.assertGreater(st["seconds_left"], 40000)

    def test_cli_blocked_exit_status(self):
        env = dict(os.environ)
        cli = [sys.executable, os.path.join(PIPE, "dgs_open.py")]
        self.assertEqual(subprocess.run(cli + ["blocked"], env=env).returncode, 1)
        self.srv.state["mode"] = "challenge"
        with self.assertRaises(dgs_open.DgsOpenStop):
            dgs_open.download_bytes("d_aaaa1111")
        self.assertEqual(subprocess.run(cli + ["blocked"], env=env).returncode, 0)
        out = subprocess.run(cli + ["status"], env=env, capture_output=True, text=True).stdout
        self.assertTrue(json.loads(out)["blocked"])

    def test_retry_wrappers_do_not_retry_a_stop(self):
        import edu_lib, health_lib, society_lib

        def stop(*a, **k):
            raise dgs_open.DgsOpenStop("stopped")
        for lib, fn, target in ((edu_lib, "datastore_retry", "dgs_datastore"), (health_lib, "datastore_retry", "dgs_datastore"),
                                (society_lib, "datastore_retry", "dgs_datastore"),
                                (society_lib, "poll_download_retry", "dgs_poll_download")):
            calls, real_sleep, real = [], lib.time.sleep, getattr(lib, target)
            lib.time.sleep = lambda s: calls.append(s)
            setattr(lib, target, stop)
            try:
                with self.assertRaises(dgs_open.DgsOpenStop):
                    getattr(lib, fn)("d_aaaa1111")
                self.assertEqual(calls, [], f"{lib.__name__}.{fn} slept before giving up")
            finally:
                lib.time.sleep = real_sleep
                setattr(lib, target, real)

    def test_ordinary_failures_are_still_retried_by_the_wrappers(self):
        import edu_lib
        seq = []

        def flaky(*a, **k):
            seq.append(1)
            if len(seq) < 3:
                raise dgs_open.DgsOpenError("HTTP 500")
            return [{"_id": 1}]
        real, real_sleep = edu_lib.dgs_datastore, edu_lib.time.sleep
        edu_lib.dgs_datastore, edu_lib.time.sleep = flaky, lambda s: None
        try:
            self.assertEqual(edu_lib.datastore_retry("d_aaaa1111"), [{"_id": 1}])
        finally:
            edu_lib.dgs_datastore, edu_lib.time.sleep = real, real_sleep
        self.assertEqual(len(seq), 3)


if __name__ == "__main__":
    unittest.main()
