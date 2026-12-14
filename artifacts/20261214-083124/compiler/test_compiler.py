"""Compile VF forms to callable code first, then enter that code separately."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "20261213-175805"))
from vf import Abort, NIL, Store, display, inject, run


class Compiler(unittest.TestCase):
    def setUp(self):
        self.s = Store()
        self.compiler = self.load("compile.vf")

    def load(self, filename):
        return run(inject((HERE / filename).read_text(encoding="utf-8"), self.s))

    def apply(self, function, arg):
        return run(inject("f(x)", self.s, bindings={"f": function, "x": arg}))

    def compile(self, expr):
        src = r"\[lit,ref,fn,call,let,seq,pair] [" + expr + "]"
        return self.apply(self.compiler, run(inject(src, self.s)))

    def enter(self, target):
        return run(inject("code(~)", self.s, bindings={"code": target}))

    def test_november_programs(self):
        for file, answer in [("nested.vf", "{42}"), ("sequence.vf", "{7}")]:
            code = self.apply(self.compiler, self.load(file))
            self.assertEqual(display(self.s, self.enter(code)), answer)

    def test_compile_once_run_with_two_arguments(self):
        code = self.compile("let[x,lit[.before],fn[y,pair[ref[x],ref[y]]]]")
        fn = self.enter(code)
        calls = [inject(f"fn({arg})", self.s, bindings={"fn": fn}) for arg in (".a", ".b")]
        issued = len(self.s.issued)
        values = [display(self.s, run(call)) for call in calls]
        self.assertEqual(values, ["~[.before, .a]", "~[.before, .b]"])
        self.assertEqual(len(self.s.issued), issued)

    def test_lexical_shadowing(self):
        code = self.compile("""let[x,lit[.first],let[f,fn[y,pair[ref[x],ref[y]]],
                              let[x,lit[.later],call[ref[f],ref[x]]]]]""")
        self.assertEqual(display(self.s, self.enter(code)), "~[.first, .later]")

    def test_twice_returns_a_function(self):
        code = self.compile("""let[twice,fn[f,fn[x,call[ref[f],call[ref[f],ref[x]]]]],
                             call[call[ref[twice],fn[y,pair[ref[y],ref[y]]]],lit[.a]]]""")
        self.assertEqual(display(self.s, self.enter(code)), "~[~[.a, .a], ~[.a, .a]]")

    def test_unbound_reference_rejected_during_compilation(self):
        with self.assertRaisesRegex(Abort, "no matching row"):
            self.compile("fn[x,ref[missing]]")

    def test_an_unused_call_still_runs_in_a_sequence(self):
        code = self.compile("seq[call[lit[.bad],lit[~]],lit[.ok]]")
        with self.assertRaisesRegex(Abort, "callee is not a lambda"):
            self.enter(code)

    def test_literal_call_remains_inert(self):
        value = self.enter(self.compile("lit[unbound(.x)]"))
        raw, site = self.s.inspect(value, NIL)
        self.assertEqual(self.s.tag(raw, site), b".$")
        _, arg = self.s.application(raw, site)
        self.assertEqual(display(self.s, arg, site), ".x")

    def test_gap_spliced_suffix_loses_the_prefix(self):
        f = self.load("splice.vf")
        self.assertEqual(display(self.s, self.enter(f)), "{42}")
        with self.assertRaisesRegex(Abort, "callee is not a lambda"):
            run(inject("f(.splice)", self.s, bindings={"f": f}))


if __name__ == "__main__":
    unittest.main()
