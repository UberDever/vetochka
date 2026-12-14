"""Run VF programs on the unmodified CESK. The last two tests pin observed gaps."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "20261213-175805"))

from cesk import Abort, HOLE, NIL, run
from vf import display, inject


def evaluate(file):
    state = inject((HERE / file).read_text(encoding="utf-8"))
    return state.s, run(state)


def call(store, function, operand):
    return inject(f"f({operand})", store, bindings={"f": function})


class Reflection(unittest.TestCase):
    def pair(self, store, value):
        shape, children = store.shape(value)
        self.assertEqual(shape, b".fork")
        return children

    def proper(self, store, value, count):
        elements = []
        for _ in range(count):
            head, value = self.pair(store, value)
            elements.append(head)
        self.assertEqual(store.shape(value)[0], b".leaf")
        return elements

    def test_rebuild_uses_both_slots_and_the_original_capture(self):
        store, result = evaluate("rebuild.vf")
        items = self.proper(store, result, 6)
        self.assertEqual([display(store, item) for item in items],
                         [f"~[.captured, .{arg}]" for arg in "abcdef"])

    def test_reflected_identity_stays_a_hole_across_calls(self):
        store, result = evaluate("reflected.vf")
        original, outputs = self.pair(store, result)
        identity = store.identity(*store.inspect(original, NIL))
        for output, expected in zip(self.pair(store, outputs), (".left", ".other")):
            saved, actual = self.pair(store, output)
            ref, env = store.inspect(saved, NIL)
            self.assertEqual(store.identity(ref, env), identity)
            self.assertIs(store.lookup(env, identity), HOLE)
            self.assertEqual(display(store, actual), expected)

    def test_focusing_unset_name_aborts_before_reentry(self):
        with self.assertRaisesRegex(Abort, "unbound identifier l"):
            evaluate("linked.vf")

    def test_binder_does_not_retroactively_capture_a_function(self):
        store, result = evaluate("captured.vf")
        self.assertEqual(display(store, result), "~[.nine, ~[x, .one]]")

    def test_mutual_tail_calls(self):
        store, parity = evaluate("parity.vf")
        for size in (0, 1, 2, 3, 300):
            with self.subTest(size=size):
                data = "[" + ",".join([".a"] * size) + "]"
                depths = []
                result = run(call(store, parity, data), lambda st: depths.append(len(st.k)))
                self.assertEqual(display(store, result), (".even", ".odd")[size % 2])
                self.assertLessEqual(max(depths), 2)

    def test_core_rows_over_empty_and_nonempty_payloads(self):
        store, measure = evaluate("size.vf")
        for tree, count, first in [("~", 0, "~"), ("{}", 1, "~"), ("~[~[~,~],~]", 2, "~[~, ~]"),
                                   ("~[{左}, ~[{},~]]", 4, "{左}")]:
            with self.subTest(tree=tree):
                value = run(call(store, measure, tree))
                size, head = self.pair(store, value)
                digits = self.proper(store, size, count)
                self.assertEqual([display(store, d) for d in digits], [".s"] * count)
                self.assertEqual(display(store, head), first)

    def test_factorial_and_fibonacci(self):
        store, result = evaluate("arithmetic.vf")
        factorial, fibonacci = self.pair(store, result)
        for numeral, count in ((factorial, 6), (fibonacci, 8)):
            digits = self.proper(store, numeral, count)
            self.assertEqual([display(store, digit) for digit in digits], [".s"] * count)

    # Characterization tests. Change these if the two paths become equivalent.
    def test_gap_split_changes_a_written_slot(self):
        store, choose = evaluate("split.vf")
        self.assertEqual(display(store, run(call(store, choose, "~"))), ".x")
        with self.assertRaisesRegex(Abort, "expected an identifier"):
            run(call(store, choose, ".copy"))

    def test_gap_split_changes_an_installed_row(self):
        store, result = evaluate("installed.vf")
        items = self.proper(store, result, 4)
        self.assertEqual([display(store, item) for item in items],
                         [".old", ".new", ".old", ".old"])


if __name__ == "__main__":
    unittest.main()
