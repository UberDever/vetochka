"""Compile each result and exercise its public C ABI from probe.c."""

from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from emit import compile_term, emit_c
from vf import inject, run


def expect(tree, path):
    for bit in path:
        if not isinstance(tree, tuple):
            break
        if bit not in "01":
            return "-"
        tree = tree[int(bit)]
    return tree.hex() if isinstance(tree, bytes) else "-"


class ToC(unittest.TestCase):
    def check_c(self, code, tree, paths=("", "0", "1", "2")):
        with tempfile.TemporaryDirectory() as work:
            Path(work, "generated.c").write_text(code, encoding="ascii")
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-pedantic-errors", "-I", HERE, "generated.c",
                            HERE / "probe.c", "-o", "probe"], cwd=work, check=True)
            out = subprocess.check_output(["./probe", *paths], cwd=work, text=True)
        self.assertEqual(out.splitlines(), [expect(tree, p) for p in paths])

    def test_terminal_and_empty_blob(self):
        for source, value in [("~", None), ("{}", b""), ("{мир}", "мир".encode())]:
            with self.subTest(source=source):
                self.check_c(compile_term(source), value)

    def test_all_prefixes(self):
        source = "~[~[{go}, ~], ~[~[{stop}, {wait}], {}]]"
        tree = ((b"go", None), ((b"stop", b"wait"), b""))
        paths = ["".join(p) for n in range(5) for p in product("012", repeat=n)]
        self.check_c(compile_term(source), tree, paths)

    def test_embedded_bytes_stay_data(self):
        data = bytes(range(256)) + b'??/"\n#error bad\n'
        source = "~[~{" + data.hex() + "}, ~{00}]"
        self.check_c(compile_term(source), (data, b"\x00"))

    def test_export_of_computed_value(self):
        state = inject(r"=[x = {early}, f = \[v] ~[x,v], x = {late}] f(.ok)")
        self.check_c(emit_c(state.s, run(state)), (b"early", b".ok"))

    def test_application_tree_is_not_executed(self):
        source = "([.intrinsic, .unknown])({x})"
        tree = (b".$", ((b".intrinsic", (b".unknown", None)), (b"x", None)))
        self.check_c(compile_term(source), tree, ("0", "100", "1010", "110", "111"))


if __name__ == "__main__":
    unittest.main()
