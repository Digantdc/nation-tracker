"""HTTP 401 = the host now wants credentials -- hermetic tests (no network: a local HTTP server, a patched fetch, a stub run_all).

Covers:
  * common.fetch raises HostBlocked on HTTP 401 after one request (no retry, nothing cached); other HTTP errors keep retrying.
  * pipeline/sources/geo_roads.py ends with a "HostBlocked: ..." line and writes nothing when OneMap answers 401.
  * run_refresh.sh reports a fetcher whose FAIL lines say "HostBlocked:" as skipped (host blocking): no retry, no rebuild,
    ok=false / exit 1; a plain failure next to it is still retried; the marker under an ok stage is ignored.
Run:  python3 -m pytest -q tests/test_host_blocked.py   (from the repo root)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PIPELINE = os.path.join(ROOT, "pipeline")
sys.path.insert(0, PIPELINE)

import common  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    hits = {}

    def do_GET(self):  # noqa: N802
        Handler.hits[self.path] = Handler.hits.get(self.path, 0) + 1
        code = 401 if self.path == "/401" else 500
        body = b'{"message":"Unauthorized"}' if code == 401 else b"oops"
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class FetchHostBlocked(unittest.TestCase):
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

    def test_401_raises_host_blocked_after_one_request_and_is_not_cached(self):
        with self.assertRaises(common.HostBlocked) as cm:
            common.get_json(self.base + "/401", ttl=0, retries=4, verbose=False)
        self.assertEqual(Handler.hits["/401"], 1)                     # asked once, not four times
        self.assertIn("HTTP 401", str(cm.exception))
        self.assertIn("127.0.0.1", str(cm.exception))                 # names the host
        self.assertFalse(os.path.exists(common._cache_path(self.base + "/401", None)))

    def test_host_blocked_is_a_runtime_error(self):                    # fetchers that catch RuntimeError keep working
        with self.assertRaises(RuntimeError):
            common.fetch(self.base + "/401", verbose=False)

    def test_other_http_errors_are_still_retried(self):
        with mock.patch.object(common.time, "sleep"):
            with self.assertRaises(RuntimeError) as cm:
                common.fetch(self.base + "/500", retries=2, verbose=False)
        self.assertNotIsInstance(cm.exception, common.HostBlocked)
        self.assertEqual(Handler.hits["/500"], 2)


class GeoRoadsExit(unittest.TestCase):
    """geo_roads.py run as a script with common.get_json answering like OneMap does now."""

    def test_ends_with_a_host_blocked_line_and_writes_nothing(self):
        prog = textwrap.dedent(f"""
            import sys, runpy
            sys.path[:0] = [{os.path.join(PIPELINE, "sources")!r}, {PIPELINE!r}]   # as `python sources/geo_roads.py` sees it
            import common, geo_util
            def refused(url, **kw):
                raise common.HostBlocked("www.onemap.gov.sg answered HTTP 401 Unauthorized (it now wants credentials)")
            def must_not_write(*a, **kw):
                raise AssertionError("write_geo called")
            common.get_json = refused
            geo_util.write_geo = must_not_write
            runpy.run_path({os.path.join(PIPELINE, "sources", "geo_roads.py")!r}, run_name="__main__")
        """)
        env = dict(os.environ, SGNT_COUNTRY="sg")
        p = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        last = p.stderr.strip().splitlines()[-1]
        self.assertTrue(last.startswith("HostBlocked: www.onemap.gov.sg answered HTTP 401"), p.stderr)
        self.assertNotIn("write_geo called", p.stderr)


# run_all.sh's transcript: "▸ <name>  ok|FAIL — see <log>", and under a FAIL the log's last 3 lines indented by 4 spaces.
# STUB_BLOCKED=<name>: that fetcher FAILs with a HostBlocked last line; STUB_FAIL=<name>: a plain FAIL (STUB_FAIL_TIMES=<n>
# times, then ok); STUB_CC=<sg|cn> = the lane they apply to (default sg); STUB_NOISE=1 prints a HostBlocked line under an ok.
STUB = r"""#!/bin/zsh
echo "CALL $*" >> "$STUB_CALLS"
only=""; fetch=0; build=0; cc=sg
while [[ $# -gt 0 ]]; do
  case "$1" in
    --country) cc="$2"; shift 2;; --only) only="$2"; shift 2;;
    --fetch-only) fetch=1; shift;; --build-only) build=1; shift;; *) shift;;
  esac
done
echo "Nation Tracker [$cc]"
if [[ $build -eq 0 ]]; then
  echo "\n=== SOURCES ==="
  for b in a b c; do
    [[ -n "$only" && "$b" != *"$only"* ]] && continue
    if [[ "$cc" == "${STUB_CC:-sg}" && "$b" == "${STUB_BLOCKED:-}" ]]; then
      printf "\n▸ %-28s FAIL — see x.log\n" "$b"
      echo "      File \"pipeline/sources/$b.py\", line 9, in <module>"
      echo "        main()"
      echo "    HostBlocked: www.onemap.gov.sg answered HTTP 401 Unauthorized (it now wants credentials this pipeline does not have)"
      continue
    fi
    if [[ "$cc" == "${STUB_CC:-sg}" && "$b" == "${STUB_FAIL:-}" ]]; then
      cnt=$(cat "$STUB_STATE/$b.n" 2>/dev/null || echo 0); echo $((cnt+1)) > "$STUB_STATE/$b.n"
      if [[ $cnt -lt ${STUB_FAIL_TIMES:-99} ]]; then
        printf "\n▸ %-28s FAIL — see x.log\n" "$b"
        echo "    RuntimeError: fetch failed: https://example.invalid :: timed out"
        continue
      fi
    fi
    printf "\n▸ %-28s ok  (0s)\n" "$b"
    [[ "${STUB_NOISE:-}" == 1 ]] && echo "    HostBlocked: printed under an ok stage"
  done
fi
if [[ $fetch -eq 0 ]]; then
  echo "\n=== BUILDERS ==="
  printf "\n▸ %-28s ok  (0s)\n" "build_x"
fi
echo "\n=== FRESHNESS ==="
echo "  tab  built"
"""


class RefreshHostBlocking(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="nthostblock_test_")
        shutil.copy(os.path.join(ROOT, "run_refresh.sh"), os.path.join(self.d, "run_refresh.sh"))
        for sub in (("pipeline", "sources"), ("pipeline", "cn", "sources")):
            os.makedirs(os.path.join(self.d, *sub))
        for mod in ("raw_guard.py", "dgs_open.py"):
            shutil.copy(os.path.join(PIPELINE, mod), os.path.join(self.d, "pipeline", mod))
        for sub in ("sources", os.path.join("cn", "sources")):
            for name in ("a", "b", "c"):
                with open(os.path.join(self.d, "pipeline", sub, f"{name}.py"), "w") as f:
                    f.write("x = get_json('https://example.invalid')\n")
        self.stub = os.path.join(self.d, "fake_run_all.sh")
        with open(self.stub, "w") as f:
            f.write(STUB)
        os.chmod(self.stub, 0o755)
        self.calls = os.path.join(self.d, "calls.txt")
        self.state = os.path.join(self.d, "stubstate")
        os.makedirs(self.state)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def run_wrapper(self, *args, **env):
        e = dict(os.environ, NT_RUN_ALL=self.stub, NT_RETRY_WAIT="0", NT_DGS_BLOCKED="no", NT_SKIP_NET_CHECK="1",
                 STUB_CALLS=self.calls, STUB_STATE=self.state)
        e.update(env)
        return subprocess.run(["/bin/zsh", os.path.join(self.d, "run_refresh.sh"), *args],
                              capture_output=True, text=True, env=e, timeout=60)

    def calls_made(self):
        if not os.path.exists(self.calls):
            return []
        return [ln.rstrip("\n")[5:].strip() for ln in open(self.calls) if ln.startswith("CALL ")]

    def status(self):
        return json.load(open(os.path.join(self.d, "logs", "refresh_last.json")))

    def test_host_blocked_fetcher_is_skipped_not_retried(self):
        p = self.run_wrapper(STUB_BLOCKED="c")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)          # still partial: nothing is hidden
        self.assertEqual(self.calls_made(), ["", "--country cn", "--country world"])   # no retry, no rebuild
        st = self.status()
        self.assertFalse(st["ok"])
        self.assertEqual((st["sg_skipped"], st["sg_failed"], st["cn_skipped"]), ("c", "", ""))
        self.assertIn("host refused the request", p.stdout)
        self.assertIn("skipped (host blocking): sg [c]", p.stdout)

    def test_a_plain_failure_next_to_it_is_still_retried(self):
        p = self.run_wrapper(STUB_BLOCKED="c", STUB_FAIL="b", STUB_FAIL_TIMES="1")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        calls = self.calls_made()
        self.assertIn("--only b --fetch-only", calls)                   # b retried (and heals)
        self.assertNotIn("--only c --fetch-only", calls)                # c not retried
        self.assertIn("--build-only", calls)
        st = self.status()
        self.assertEqual((st["sg_failed"], st["sg_skipped"]), ("", "c"))

    def test_a_plain_failure_alone_is_unchanged(self):
        p = self.run_wrapper(STUB_FAIL="b")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        st = self.status()
        self.assertEqual((st["sg_failed"], st["sg_skipped"]), ("b", ""))
        self.assertNotIn("host refused", p.stdout)

    def test_the_marker_under_an_ok_stage_is_ignored(self):
        p = self.run_wrapper(STUB_NOISE="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        st = self.status()
        self.assertTrue(st["ok"])
        self.assertEqual((st["sg_skipped"], st["cn_skipped"]), ("", ""))

    def test_the_china_lane_reports_it_the_same_way(self):
        p = self.run_wrapper(STUB_BLOCKED="a", STUB_CC="cn")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertNotIn("--country cn --only a --fetch-only", self.calls_made())
        st = self.status()
        self.assertEqual((st["cn_skipped"], st["cn_failed"], st["sg_skipped"]), ("a", "", ""))


if __name__ == "__main__":
    unittest.main()
