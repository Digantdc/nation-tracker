"""run_all.sh builds build_basis.py before every other builder (they read the _basis.json it writes), once.

Run:  python3 -m pytest -q tests/test_run_all_order.py   (from the repo root)
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Order(unittest.TestCase):
    def test_shared_file_first_then_the_rest_in_order(self):
        d = tempfile.mkdtemp(prefix="nt_order_")
        self.addCleanup(shutil.rmtree, d, True)
        shutil.copy(os.path.join(ROOT, "run_all.sh"), d)
        for lane in ("build", os.path.join("cn", "build")):
            os.makedirs(os.path.join(d, "pipeline", lane))
            for n in ("build_balance", "build_basis", "build_pnl", "zz_build_home", "_util"):
                with open(os.path.join(d, "pipeline", lane, n + ".py"), "w") as f:
                    f.write("print('ran')\n")
        os.makedirs(os.path.join(d, "logs"))
        for args in ([], ["--country", "cn"]):
            p = subprocess.run(["/bin/zsh", os.path.join(d, "run_all.sh"), "--build-only", *args], capture_output=True, text=True, timeout=60)
            self.assertEqual(re.findall(r"▸ (\S+)", p.stdout), ["build_basis", "build_balance", "build_pnl", "zz_build_home"], p.stdout + p.stderr)

    def test_only_still_picks_one(self):
        with open(os.path.join(ROOT, "run_all.sh"), encoding="utf-8") as f:
            body = f.read()
        self.assertEqual(body.count('[[ -n "$ONLY" && "$b" != *"$ONLY"* ]] && continue'), 2)


if __name__ == "__main__":
    unittest.main()
