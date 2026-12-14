"""Run every experiment, including the cases that intentionally reproduce gaps."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from demo import HERE, build, display, emit_c


class Pipeline(unittest.TestCase):
    def test_build_specialize_and_link(self):
        store, table = build(HERE / "routes.vf")
        self.assertEqual(display(store, table), "~[~[{GET}, ~], ~[{GET}, {POST}]]")
        code = emit_c(store, table)
        self.assertEqual(code, (HERE / "generated/routes.c").read_text(encoding="ascii"))
        with tempfile.TemporaryDirectory() as work:
            Path(work, "generated.c").write_text(code, encoding="ascii")
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-pedantic-errors", "-I", HERE / "to_c", "generated.c",
                            HERE / "to_c/probe.c", "-o", "probe"], cwd=work, check=True)
            out = subprocess.check_output(["./probe", "", "0", "00", "01", "10", "11"],
                                          text=True, cwd=work)
        self.assertEqual(out.splitlines(), ["-", "-", "474554", "-", "474554", "504f5354"])


if __name__ == "__main__":
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(Pipeline)
    for folder in sorted({p.parent for p in HERE.glob("*/test_*.py")}):
        tests.addTests(unittest.TestLoader().discover(str(folder)))
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    print("The test_gap_ checks pass when the documented discrepancies reproduce.",
          file=sys.stderr)
    sys.exit(0 if result.wasSuccessful() else 1)
