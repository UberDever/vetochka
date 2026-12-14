"""The Python helpers write guest syntax and observe answers. VF runs the guest."""
import sys
import unittest
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "20261213-175805"))
from vf import Abort, NIL, display, inject, run


# Quotation builders for the terms in exec_scratchpad.py and tagging_scratchpad.py.
LEAF = "~"


def stem(p):
    return f"~[~, {p}]"


def fork(p, q):
    return f"~[.fork, ~[{p}, {q}]]"


def call(f, x):
    return f"~[~[.app, ~], ~[{f}, {x}]]"


def spread(f, g):
    return fork(stem(f), g)


def triage(w, v, q):
    return fork(fork(w, v), q)


K = stem(LEAF)
I = spread(K, K)
DUP = spread(I, I)
OMEGA = call(DUP, DUP)


class InterpreterTests(unittest.TestCase):
    def setUp(self):
        state = inject((HERE / "exec.vf").read_text(encoding="utf-8"))
        self.s = state.s
        self.execute = run(state)

    def evaluate(self, term, limit=10_000):
        state = inject(f"execute({term})", self.s, bindings={"execute": self.execute})
        return run(state, limit=limit)

    def test_october_checks(self):
        choose = triage(K, LEAF, LEAF)
        cases = [
            ("leaf", LEAF, LEAF),
            ("0a", call(LEAF, K), stem(K)),
            ("0b", call(stem(K), I), fork(K, I)),
            ("1 discards divergence", call(fork(LEAF, K), OMEGA), K),
            ("2 preserves raw copies", call(spread(LEAF, LEAF), OMEGA),
             fork(OMEGA, call(LEAF, OMEGA))),
            ("3a", call(choose, LEAF), K),
            ("3b", call(choose, stem(I)), stem(I)),
            ("3c", call(choose, fork(K, I)), fork(K, I)),
            ("3 demands operand root", call(choose, call(LEAF, OMEGA)), stem(OMEGA)),
            ("constructor", stem(OMEGA), stem(OMEGA)),
            ("computed discriminator", call(fork(call(fork(LEAF, LEAF), OMEGA), K), OMEGA), K),
        ]
        for name, term, expected in cases:
            with self.subTest(rule=name):
                quoted = run(inject(r"(\[code] code)(" + term + ")", self.s))
                self.assertEqual(display(self.s, quoted), term)
                self.assertEqual(display(self.s, self.evaluate(term)), expected)

    def test_all_guest_terms_through_seven_nodes(self):
        # The archived interpreter provides an independent oracle. It never
        # contributes a value, binding or callback to the VF interpreter.
        sys.path.insert(0, str(HERE.parents[1] / "20260926-091318"))
        try:
            import exec_scratchpad as october
        finally:
            sys.path.pop(0)

        def quote(t):
            if isinstance(t, october.A):
                return call(quote(t.f), quote(t.x))
            if not t.children:
                return LEAF
            build = stem if len(t.children) == 1 else fork
            return build(*(quote(x) for x in t.children))

        by_size = [[], [october.leaf]]
        for size in range(2, 8):
            terms = [october.n(t) for t in by_size[size - 1]]
            for left in range(1, size - 1):
                for a, b in product(by_size[left], by_size[size - left - 1]):
                    terms.extend((october.n(a, b), october.A(a, b)))
            by_size.append(terms)
        self.assertEqual(sum(map(len, by_size)), 285)
        for terms in by_size:
            for t in terms:
                with self.subTest(term=t):
                    got = display(self.s, self.evaluate(quote(t)))
                    self.assertEqual(got, quote(october.interpret(t)))

    def test_demanded_omega_exhausts_fuel(self):
        with self.assertRaisesRegex(TimeoutError, "step limit reached"):
            self.evaluate(OMEGA, limit=1_000)

    def test_reenter_a_returned_call(self):
        # Rule 0a returns a stem whose only child is still guest code.
        pending = call(I, K)
        result = self.evaluate(call(LEAF, pending))
        self.assertEqual(display(self.s, result), stem(pending))
        state = inject(r"(\[~[tag,child]] execute(child))(saved)", self.s,
                       bindings={"saved": result, "execute": self.execute})
        self.assertEqual(display(self.s, run(state)), K)

    def test_untaken_cases_are_lazy(self):
        choose = triage(OMEGA, I, OMEGA)
        self.assertEqual(display(self.s, self.evaluate(call(choose, stem(K)))), K)

    def test_unmatched_guest_shape(self):
        with self.assertRaisesRegex(Abort, "no matching row"):
            self.evaluate(".bad")

    def test_transparent_tag(self):
        # Reuse the October forwarding and projection combinators as guest code.
        right = triage(LEAF, LEAF, fork(LEAF, I))
        get_tag = triage(LEAF, LEAF, fork(LEAF, right))
        read_inner = triage(LEAF, right, LEAF)
        untag = triage(LEAF, LEAF, spread(fork(LEAF, K), read_inner))
        tag, fn, arg = K, I, fork(K, I)
        wrapped = spread(spread(fork(LEAF, K), fn), fork(LEAF, tag))
        for term, expected in [
            (call(get_tag, wrapped), tag),
            (call(untag, wrapped), fn),
            (call(wrapped, arg), arg),
        ]:
            with self.subTest(expected=expected):
                self.assertEqual(display(self.s, self.evaluate(term)), expected)


class DriverTests(unittest.TestCase):
    def setUp(self):
        state = inject((HERE / "drive.vf").read_text(encoding="utf-8"))
        self.s = state.s
        self.drive = run(state)

    def prepare(self, source):
        return inject(source, self.s, bindings={"drive": self.drive})

    def test_return_a_call_or_enter_it(self):
        source = r"=[tick = \[u] =[token = unique({x})] ~[~, token]] "
        saved = self.prepare(source + "drive(~[~, tick(~)])")
        before = len(self.s.issued)
        raw, env = self.s.inspect(run(saved), NIL)
        self.assertEqual(self.s.tag(raw, env), b".$")
        self.assertEqual(len(self.s.issued), before)

        entered = self.prepare(source + "drive(~[.step, tick(~)])")
        before = len(self.s.issued)
        self.assertEqual(display(self.s, run(entered)), "x")
        self.assertEqual(len(self.s.issued), before + 1)

    def test_delayed_closure_keeps_its_bindings(self):
        expr = r"""=[build = \[x] ~[.step, (\[u] ~[~,x])(~)],
                     saved = build(.early), x = .late] drive(saved)"""
        self.assertEqual(display(self.s, run(self.prepare(expr))), ".early")

    def test_driver_bounds_the_continuation(self):
        # Each list element requests one more application.
        for n in (1, 128):
            items = "[" + ", ".join(["~"] * n) + "]"
            expr = r"""=[tick = \[self,~[x,xs]]
                           ?[.*, .leaf] ~[~, .done]
                           ?[.*, .fork] =[next = self(self)] ~[.step, next(xs)],
                         start = tick(tick)] drive(~[.step, start(""" + items + ")])"
            trace = []
            result = run(self.prepare(expr), trace.append)
            self.assertEqual(display(self.s, result), ".done")
            self.assertLessEqual(max(len(state.k) for state in trace), 3)

    def test_bad_request_aborts(self):
        for request in ("~[.step, missing(.x)]", "~[.step, [.$, f, x, extra]]"):
            with self.subTest(request=request), self.assertRaises(Abort):
                run(self.prepare("drive(" + request + ")"))


if __name__ == "__main__":
    unittest.main()
