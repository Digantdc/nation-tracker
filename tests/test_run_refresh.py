"""run_refresh.sh — hermetic tests (no network, no real fetchers).

The wrapper is copied into a sandbox next to a stub run_all.sh and three fake fetchers
(a = reads a data.gov.sg dataset, b and c = do not), so every scenario runs in a
temp dir.  The RawGuard class unit-tests pipeline/raw_guard.py (the thin-raw-file rules) directly.
Run:  python3 -m pytest -q tests/test_run_refresh.py   (from the repo root)
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WRAPPER = os.path.join(os.path.dirname(HERE), "run_refresh.sh")

# Mimics run_all.sh's transcript: "=== SOURCES ===", "▸ <name>  ok|FAIL — see <log>", "=== BUILDERS ===",
# "=== FRESHNESS ===".  STUB_FAIL=<name> fails that SG fetcher; STUB_FAIL_TIMES=<n> fails it n times, then passes.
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
# STUB_RAW=<file>: fetcher b rewrites it; the first STUB_RAW_BAD_TIMES writes are STUB_RAW_BAD_BYTES long (default 100), later ones 5200
if [[ -n "${STUB_RAW:-}" && $build -eq 0 && "$cc" == "sg" ]]; then
  if [[ -z "$only" || "b" == *"$only"* ]]; then
    rc=$(cat "$STUB_STATE/raw.n" 2>/dev/null || echo 0); echo $((rc+1)) > "$STUB_STATE/raw.n"
    if [[ $rc -lt ${STUB_RAW_BAD_TIMES:-99} ]]; then n=${STUB_RAW_BAD_BYTES:-100}; else n=5200; fi
    head -c $n /dev/zero | tr '\0' x > "$STUB_RAW"
  fi
fi
if [[ $build -eq 0 ]]; then
  echo "\n=== SOURCES ==="
  for b in a b c; do
    [[ -n "$only" && "$b" != *"$only"* ]] && continue
    if [[ "$cc" == "sg" && "$b" == "${STUB_FAIL:-}" ]]; then
      cnt=$(cat "$STUB_STATE/$b.n" 2>/dev/null || echo 0); echo $((cnt+1)) > "$STUB_STATE/$b.n"
      [[ -n "${STUB_TRIP_FILE:-}" ]] && printf '{"cooldown_until": 9999999999, "reason": "bot challenge"}' > "$STUB_TRIP_FILE"
      if [[ $cnt -lt ${STUB_FAIL_TIMES:-99} ]]; then printf "\n▸ %-28s FAIL — see x.log\n" "$b"; continue; fi
    fi
    printf "\n▸ %-28s ok  (0s)\n" "$b"
  done
fi
if [[ $fetch -eq 0 ]]; then
  echo "\n=== BUILDERS ==="
  printf "\n▸ %-28s ok  (0s)\n" "build_x"
fi
echo "\n=== FRESHNESS ==="
echo "  tab  built"
"""


class RunRefresh(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="ntrefresh_test_")
        shutil.copy(WRAPPER, os.path.join(self.d, "run_refresh.sh"))
        os.makedirs(os.path.join(self.d, "pipeline", "sources"))
        for mod in ("raw_guard.py", "dgs_open.py"):
            shutil.copy(os.path.join(os.path.dirname(HERE), "pipeline", mod), os.path.join(self.d, "pipeline", mod))
        self.state_file = os.path.join(self.d, "data", "raw", "_http", "dgs_open_state.json")
        for name, body in (("a", "x = dgs_datastore('d_1')\n"), ("b", "x = singstat_table('M1')\n"),
                           ("c", "x = get_json('https://example.invalid')\n")):
            with open(os.path.join(self.d, "pipeline", "sources", f"{name}.py"), "w") as f:
                f.write(body)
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
        p = subprocess.run(["/bin/zsh", os.path.join(self.d, "run_refresh.sh"), *args],
                           capture_output=True, text=True, env=e, timeout=60)
        return p

    def call_lines(self):
        if not os.path.exists(self.calls):
            return []
        return [ln.rstrip("\n")[5:].strip() for ln in open(self.calls) if ln.startswith("CALL ")]

    def status(self):
        return json.load(open(os.path.join(self.d, "logs", "refresh_last.json")))

    def test_clean_run_is_one_pass_per_lane(self):
        p = self.run_wrapper()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        calls = self.call_lines()
        self.assertEqual(calls, ["", "--country cn", "--country world"])       # SG, CN, then the 30 countries: one pass each, nothing else
        self.assertNotIn("--fresh", " ".join(calls))
        st = self.status()
        self.assertTrue(st["ok"])
        self.assertEqual({k: st[k] for k in st if k.count("_")},
                         {f"{lane}_{what}": "" for lane in ("sg", "cn", "world") for what in ("failed", "skipped", "restored")})

    def test_failed_fetcher_is_retried_alone_then_tabs_rebuilt(self):
        p = self.run_wrapper(STUB_FAIL="b", STUB_FAIL_TIMES="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        calls = self.call_lines()
        self.assertIn("--only b --fetch-only", calls)
        self.assertIn("--build-only", calls)
        self.assertLess(calls.index("--only b --fetch-only"), calls.index("--build-only"))
        self.assertEqual(calls[-2:], ["--country cn", "--country world"])  # the other lanes still ran after SG's retry
        self.assertTrue(self.status()["ok"])

    def test_persistent_failure_sets_exit_1_and_names_the_fetcher(self):
        p = self.run_wrapper(STUB_FAIL="b")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        st = self.status()
        self.assertFalse(st["ok"])
        self.assertEqual(st["sg_failed"], "b")
        self.assertEqual(st["cn_failed"], "")
        self.assertIn("REFRESH PARTIAL", p.stdout)

    def write_cooldown(self, seconds=3600):
        os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
        with open(self.state_file, "w") as f:
            json.dump({"cooldown_until": time.time() + seconds, "reason": "bot challenge from api-open"}, f)

    def test_no_cooldown_means_the_data_gov_sg_fetchers_run_with_everything_else(self):
        p = self.run_wrapper(NT_DGS_BLOCKED="auto")                  # the real client reads its (absent) state file
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.call_lines(), ["", "--country cn", "--country world"])    # one full pass: nothing skipped
        self.assertEqual(self.status()["sg_skipped"], "")

    def test_an_active_cooldown_skips_exactly_the_data_gov_sg_fetchers(self):
        self.write_cooldown()
        p = self.run_wrapper(NT_DGS_BLOCKED="auto")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        calls = self.call_lines()
        self.assertNotIn("--only a --fetch-only", calls)
        self.assertIn("--only b --fetch-only", calls)
        self.assertEqual(self.status()["sg_skipped"], "a")
        self.assertIn("cool-down", p.stdout)
        self.assertIn("Not bypassing", p.stdout)

    def test_an_expired_cooldown_is_ignored(self):
        self.write_cooldown(-5)
        p = self.run_wrapper(NT_DGS_BLOCKED="auto")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.call_lines(), ["", "--country cn", "--country world"])

    def test_a_stop_in_the_middle_of_the_pass_is_skipped_not_retried(self):
        p = self.run_wrapper(NT_DGS_BLOCKED="auto", STUB_FAIL="a", STUB_TRIP_FILE=self.state_file)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)       # skipped = partial
        calls = self.call_lines()
        self.assertEqual(calls[0], "")                               # it started as a full pass
        self.assertNotIn("--only a --fetch-only", calls)             # a is not retried during the cool-down
        st = self.status()
        self.assertEqual((st["sg_skipped"], st["sg_failed"]), ("a", ""))
        self.assertIn("not retrying: a", p.stdout)

    def test_a_failure_that_is_not_a_data_gov_sg_fetcher_is_still_retried_during_a_cooldown(self):
        self.write_cooldown()
        p = self.run_wrapper(NT_DGS_BLOCKED="auto", STUB_FAIL="b", STUB_FAIL_TIMES="1")
        calls = self.call_lines()
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)       # a skipped, b healed on its retry
        self.assertEqual(calls.count("--only b --fetch-only"), 2)
        st = self.status()
        self.assertEqual((st["sg_skipped"], st["sg_failed"]), ("a", ""))

    def test_blocked_host_skips_only_the_datastore_fetchers(self):
        p = self.run_wrapper(NT_DGS_BLOCKED="yes")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)       # skips make the refresh partial
        calls = self.call_lines()
        self.assertIn("--only b --fetch-only", calls)
        self.assertIn("--only c --fetch-only", calls)
        self.assertNotIn("--only a --fetch-only", calls)             # a needs the blocked API
        self.assertIn("--build-only", calls)
        self.assertTrue(any(c.startswith("--country cn") for c in calls))   # CN has no such dependency
        st = self.status()
        self.assertEqual(st["sg_skipped"], "a")
        self.assertEqual(st["sg_failed"], "")
        self.assertIn("Not bypassing", p.stdout)

    def test_name_inside_a_blocked_fetchers_name_is_skipped_too(self):
        # run_all.sh --only matches substrings: running "b" would also run the blocked "bx"
        with open(os.path.join(self.d, "pipeline", "sources", "bx.py"), "w") as f:
            f.write("x = datastore_retry('d_2')\n")
        p = self.run_wrapper(NT_DGS_BLOCKED="yes")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        calls = self.call_lines()
        self.assertIn("--only c --fetch-only", calls)
        for bad in ("--only a --fetch-only", "--only b --fetch-only", "--only bx --fetch-only"):
            self.assertNotIn(bad, calls)
        self.assertEqual(set(self.status()["sg_skipped"].split()), {"a", "bx", "b"})

    def make_raw(self, name="b", size=5000):
        d = os.path.join(self.d, "data", "raw")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, f"{name}.json")
        with open(path, "w") as f:
            f.write("x" * size)
        return path

    def test_thin_raw_is_retried_and_put_back_when_it_stays_thin(self):
        raw = self.make_raw()
        p = self.run_wrapper(STUB_RAW=raw)                           # every write of b.json is 100 bytes
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        calls = self.call_lines()
        self.assertIn("--only b --fetch-only", calls)                # retried although the stage said ok
        self.assertIn("--build-only", calls)
        self.assertEqual(os.path.getsize(raw), 5000)                 # previous copy restored
        st = self.status()
        self.assertEqual(st["sg_restored"], "b")
        self.assertFalse(st["ok"])
        self.assertIn("previous copy restored", p.stdout)

    def test_thin_raw_that_recovers_on_the_retry_is_kept(self):
        raw = self.make_raw()
        p = self.run_wrapper(STUB_RAW=raw, STUB_RAW_BAD_TIMES="1")   # thin once, healthy on the retry
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(os.path.getsize(raw), 5200)
        st = self.status()
        self.assertEqual((st["sg_restored"], st["sg_failed"]), ("", ""))
        self.assertIn("--only b --fetch-only", self.call_lines())

    def test_a_small_shrink_earns_a_retry_but_is_never_restored_or_a_failure(self):
        raw = self.make_raw()
        p = self.run_wrapper(STUB_RAW=raw, STUB_RAW_BAD_BYTES="4500")  # 90 % of the old size, on every write
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(os.path.getsize(raw), 4500)                 # kept: above the 80 % restore line
        self.assertIn("--only b --fetch-only", self.call_lines())    # but the fetcher got a second try
        st = self.status()
        self.assertEqual((st["sg_restored"], st["sg_failed"], st["ok"]), ("", "", True))

    def test_a_tiny_shrink_that_heals_on_the_retry(self):
        raw = self.make_raw()
        p = self.run_wrapper(STUB_RAW=raw, STUB_RAW_BAD_BYTES="4950", STUB_RAW_BAD_TIMES="1")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(os.path.getsize(raw), 5200)
        self.assertIn("--only b --fetch-only", self.call_lines())

    def test_a_file_that_grows_is_left_alone(self):
        raw = self.make_raw()
        p = self.run_wrapper(STUB_RAW=raw, STUB_RAW_BAD_TIMES="0")   # every write is 5200 bytes, up from 5000
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.call_lines(), ["", "--country cn", "--country world"])

    def test_dropped_block_with_small_byte_change_is_caught_by_the_value_count(self):
        d = os.path.join(self.d, "data", "raw")
        os.makedirs(d, exist_ok=True)
        full = {"_meta": {}, "data": {"main": list(range(3000)), "cross_check": {str(i): i for i in range(150)}}}
        path = os.path.join(d, "b.json")
        with open(path, "w") as f:
            json.dump(full, f)
        old_size = os.path.getsize(path)
        thin = {"_meta": {}, "data": {"main": list(range(3000)), "cross_check": None}}
        thin_text = json.dumps(thin)
        self.assertGreater(len(thin_text), 0.8 * old_size)              # the byte rule alone would not fire
        stub_body = f"printf '%s' '{thin_text}' > \"$STUB_RAW\"\n"
        with open(self.stub, "a") as f:                                  # b's fetch drops the cross-check block
            f.write("if [[ $build -eq 0 && \"$cc\" == sg && ( -z \"$only\" || b == *\"$only\"* ) ]]; then " + stub_body + "fi\n")
        p = self.run_wrapper(STUB_RAW=path, STUB_RAW_BAD_TIMES="0")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(self.status()["sg_restored"], "b")
        self.assertEqual(os.path.getsize(path), old_size)

    def test_offline_mac_stops_before_running_anything(self):
        p = self.run_wrapper(NT_SKIP_NET_CHECK="0", NT_CURL="/usr/bin/false")     # curl cannot connect
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertEqual(self.call_lines(), [])
        st = self.status()
        self.assertFalse(st["ok"])
        self.assertEqual(st["error"], "network unreachable")

    def test_reachable_network_lets_the_refresh_run(self):
        p = self.run_wrapper(NT_SKIP_NET_CHECK="0", NT_CURL="/usr/bin/true")      # curl gets an answer
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.call_lines(), ["", "--country cn", "--country world"])

    def test_second_refresh_is_refused_while_one_runs(self):
        lock = os.path.join(self.d, "logs", ".refresh.lock")
        os.makedirs(lock)
        with open(os.path.join(lock, "pid"), "w") as f:
            f.write(str(os.getpid()))                                # a live pid holds the lock
        p = self.run_wrapper()
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertEqual(self.call_lines(), [])

    def test_stale_lock_is_cleared(self):
        lock = os.path.join(self.d, "logs", ".refresh.lock")
        os.makedirs(lock)
        with open(os.path.join(lock, "pid"), "w") as f:
            f.write("999999")                                        # no such process
        p = self.run_wrapper()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_dry_run_runs_nothing(self):
        p = self.run_wrapper("--dry-run")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(self.call_lines(), [])
        self.assertNotIn("--fresh", p.stdout)

    def test_single_lane(self):
        p = self.run_wrapper("--lane", "cn")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        calls = self.call_lines()
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0].startswith("--country cn"))

    def test_single_lane_world(self):
        p = self.run_wrapper("--lane", "world")
        self.assertEqual((p.returncode, self.call_lines()), (0, ["--country world"]), p.stdout + p.stderr)

    def test_unknown_lane_is_refused(self):
        self.assertEqual(self.run_wrapper("--lane", "xx").returncode, 64)
        self.assertEqual(self.call_lines(), [])


class RawGuard(unittest.TestCase):
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "raw_guard", os.path.join(os.path.dirname(HERE), "pipeline", "raw_guard.py"))
        self.rg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.rg)
        self.before, self.after = tempfile.mkdtemp(prefix="rg_b_"), tempfile.mkdtemp(prefix="rg_a_")

    def tearDown(self):
        shutil.rmtree(self.before, ignore_errors=True)
        shutil.rmtree(self.after, ignore_errors=True)

    def put(self, where, name, data):
        with open(os.path.join(where, name + ".json"), "w") as f:
            json.dump({"_meta": {"retrieved": "x"}, "data": data}, f)

    def thin(self):
        return self.rg.thin_slugs(self.before, self.after)

    def test_leaf_count_ignores_nulls_and_nesting(self):
        self.assertEqual(self.rg.leaves({"a": [1, None, {"b": "x", "c": None}], "d": 0}), 3)

    def test_small_files_are_ignored(self):
        self.put(self.before, "tiny", {"a": 1})
        self.put(self.after, "tiny", {})
        self.assertEqual(self.thin(), [])

    def test_growth_and_small_shrink_are_fine(self):
        base = list(range(2000))
        self.put(self.before, "grew", base)
        self.put(self.after, "grew", base + list(range(100)))
        self.put(self.before, "trim", base)
        self.put(self.after, "trim", base[:1990])                       # 0.5 % fewer values: a normal revision
        self.assertEqual(self.thin(), [])

    def test_byte_shrink_is_thin(self):
        self.put(self.before, "macro", list(range(3000)))
        self.put(self.after, "macro", list(range(300)))
        self.assertEqual(self.thin(), ["macro"])

    def test_dropped_block_is_thin_by_values_even_when_bytes_barely_move(self):
        self.put(self.before, "debt", {"main": list(range(3000)), "x": {str(i): i for i in range(150)}})
        self.put(self.after, "debt", {"main": list(range(3000)), "x": None})
        self.assertEqual(self.thin(), ["debt"])

    def test_corrupt_new_file_is_thin_and_unreadable_old_file_falls_back_to_bytes(self):
        self.put(self.before, "bad", list(range(3000)))
        with open(os.path.join(self.after, "bad.json"), "w") as f:
            f.write("{" + " " * 20000)                                   # as long as before, not JSON
        with open(os.path.join(self.before, "junk.json"), "w") as f:
            f.write("x" * 5000)
        with open(os.path.join(self.after, "junk.json"), "w") as f:
            f.write("x" * 5000)
        self.assertEqual(self.thin(), ["bad"])

    def test_missing_new_file_is_thin(self):
        self.put(self.before, "gone", list(range(3000)))
        self.assertEqual(self.thin(), ["gone"])


if __name__ == "__main__":
    unittest.main()
