"""pipeline/common.fetch -- bot-challenge handling -- hermetic tests: a local HTTP server stands in for the source host.

Covers: a challenge answered as a 2xx (HTTP 202 + a "...-waf-action" header, or HTTP 202 with an empty body) raises
BotChallenge at once (one request, no retry) and is never cached; an empty 200 body is returned but not cached; an empty
cache file left by an older run counts as a miss; a normal page is cached and served from the cache.
Run:  python3 -m pytest -q tests/test_fetch_challenge.py   (from the repo root)
"""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "pipeline"))

import common  # noqa: E402

PAGE = b"<html><body><table><tr><td>ok</td></tr></table></body></html>"


class Handler(BaseHTTPRequestHandler):
    hits = {}

    def do_GET(self):  # noqa: N802
        Handler.hits[self.path] = Handler.hits.get(self.path, 0) + 1
        if self.path == "/waf":
            self.send_response(202)
            self.send_header("x-example-waf-action", "challenge")
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/empty202":
            self.send_response(202)
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif self.path == "/empty200":
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(PAGE)))
            self.end_headers()
            self.wfile.write(PAGE)

    def log_message(self, *a):
        pass


class FetchChallengeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        Handler.hits.clear()
        self.tmp = tempfile.mkdtemp()
        self._cache = common.HTTP_CACHE
        common.HTTP_CACHE = self.tmp

    def tearDown(self):
        common.HTTP_CACHE = self._cache
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _cached(self, path):
        return os.path.exists(common._cache_path(self.base + path, None))

    def test_waf_header_raises_once_and_is_not_cached(self):
        with self.assertRaises(common.BotChallenge) as cm:
            common.fetch(self.base + "/waf", verbose=False)
        self.assertIn("challenge", str(cm.exception))
        self.assertEqual(Handler.hits["/waf"], 1)
        self.assertFalse(self._cached("/waf"))

    def test_empty_202_raises(self):
        with self.assertRaises(common.BotChallenge):
            common.fetch(self.base + "/empty202", verbose=False)
        self.assertEqual(Handler.hits["/empty202"], 1)
        self.assertFalse(self._cached("/empty202"))

    def test_challenge_is_a_runtime_error(self):
        with self.assertRaises(RuntimeError):
            common.get_text(self.base + "/waf", verbose=False)

    def test_empty_200_returned_not_cached(self):
        self.assertEqual(common.fetch(self.base + "/empty200", verbose=False), b"")
        self.assertFalse(self._cached("/empty200"))

    def test_empty_cache_file_is_a_miss(self):
        with open(common._cache_path(self.base + "/page", None), "wb"):
            pass
        self.assertEqual(common.fetch(self.base + "/page", verbose=False), PAGE)
        self.assertEqual(Handler.hits["/page"], 1)

    def test_page_cached_and_reused(self):
        self.assertEqual(common.fetch(self.base + "/page", verbose=False), PAGE)
        self.assertEqual(common.fetch(self.base + "/page", verbose=False), PAGE)
        self.assertEqual(Handler.hits["/page"], 1)


if __name__ == "__main__":
    unittest.main()
