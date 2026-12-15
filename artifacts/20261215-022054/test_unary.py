"""Observations at the VF boundary and at the unary cell boundary."""
from pathlib import Path
import unittest
from unittest.mock import patch

import unary as u


def evaluate(src, store=None):
    state = u.inject(src, store)
    return u.display(state.s, u.run(state))


class UnaryTests(unittest.TestCase):
    def test_partial_is_the_inner_lambda(self):
        for cls in (u.Store, u.PackedStore):
            s = cls()
            state = u.inject(r"\[x,y] ~[x,y]", s)
            outer = u.run(state)
            header, row = s.fields(s[outer].value)
            self.assertEqual(len(list(s.items(header))), 1)
            inner = s[s[row].right].value
            self.assertEqual(s.tag(inner), b".lambda")
            slot, arm = s.fields(inner)
            (x,) = s.items(header)
            (y,) = s.items(slot)
            self.assertEqual(s[s[arm].right], u.Fork(x, y))
            with patch.object(s, "save_progress", side_effect=AssertionError):
                p = u.run(u.inject("f(.left)", s, bindings={"f": outer}))
                self.assertIs(type(s[p]), u.Lambda)
                right, body = s.fields(s[p].value)
                self.assertEqual(right, s.fields(inner)[0])
                self.assertEqual(s[s[body].right].value, s[s.fields(inner)[1]].right)
                for val in (".a", ".b"):
                    v = u.run(u.inject(f"p({val})", s, bindings={"p": p}))
                    self.assertEqual(u.display(s, v), f"~[.left, {val}]")

    def test_raw_trees_and_unique(self):
        self.assertEqual(evaluate("=[i = unique({x}), f = [.lambda,[i],~[.*,i]]] f(.ok)"), ".ok")
        self.assertEqual(evaluate("[.binder,~[x,.ok],x]"), ".ok")
        self.assertEqual(evaluate("=[op = .lambda, t = [[x],~[.*,x]], f = ~[op,t]] f(.ok)"), ".ok")
        for bad in ("[.lambda,~,[[x],[y]],~[[.*,.*],x]]",
                    "[.lambda,[x],~[[.*],x]]", "[.lambda,[x,x],~[.*,x]]",
                    "[.lambda,[x,y,z],~[.*,x]]", "[.lambda,[x],~[.fork,x]]",
                    "[.binder,[~[x,.one],~[y,.two]],y]", "[.$,f,.a,.b]"):
            with self.subTest(bad=bad), self.assertRaises(u.Abort):
                evaluate(bad)

    def test_one_binding_per_node_and_hygiene(self):
        state = u.inject("=[a = .one, b = a] b")
        s = state.s
        pair, suffix = s.fields(state.c)
        self.assertEqual(s.tag(suffix), b".binder")
        self.assertEqual(s.tag(s[pair].left), b".id")
        self.assertEqual(u.display(s, u.run(state)), ".one")
        self.assertEqual(evaluate(r"=[tmp = .free, f = \[x,y] ~[tmp,y]] f(.x,tmp)"),
                         "~[.free, .free]")
        self.assertEqual(evaluate(r"=[f = \[x,y] x] f(.ok,[.id,missing])"), ".ok")
        self.assertEqual(evaluate(r"(\[x] x)[.a,.b]"), "~[.a, ~[.b, ~]]")
        self.assertEqual(evaluate(r"=[a = .first, f = \[u] ~[a,b], b = .last] f(~)"),
                         "~[.first, b]")

    def test_no_payload_evaluation_or_reentering_returned_code(self):
        s = u.Store()
        raw = u.inject(r"(\[x] x)(.ok)", s).c
        code = s.close(raw, u.NIL)
        ans = u.run(u.inject(r"=[a = (\[x] x)(code)] a", s, bindings={"code": code}))
        self.assertEqual(ans, code)
        self.assertEqual(u.display(s, u.run(u.State(ans, u.NIL, s))), ".ok")
        self.assertEqual(evaluate(r"(\[x] \[y] x)(.saved)").split()[0], "<.lambda")
        self.assertEqual(evaluate(r"(\[x] .unused)([.lambda,[.bad],~[.*,x]])"), ".unused")

    def test_delayed_failure_and_reuse(self):
        src = r"=[f = \[~[h,t],x] ?[.leaf,.*] .yes, p = f(.miss)] "
        self.assertEqual(evaluate(src + ".unused"), ".unused")
        with self.assertRaisesRegex(u.Abort, "no matching row"):
            evaluate(src + "p(.now)")
        self.assertEqual(evaluate(r"""=[
          f = \[~[l,r],~[a,b]] ?[.fork,.leaf] r ?[.*,.fork] a ?[.*,.*] .miss,
          p = f(~[.left,.right]), x = p(~), y = p(~[.a,.b])
        ] ~[x,y]"""), "~[.right, .a]")

    def test_wildcard_does_not_read_an_unused_whole_operand(self):
        src = r"=[f = \[x,y] ?[.*,.leaf] .win ?[.fruit,.*] .lose, p = f([.id,missing])] "
        self.assertEqual(evaluate(src + "p(~)"), ".win")
        with self.assertRaisesRegex(u.Abort, "invalid identifier"):
            evaluate(src + "p(.inspect)")

    def test_unbound_split_and_inspection(self):
        src = r"=[f = \[~[l,r],x] ?[.leaf,.*] r] f(~,.ok)"
        with self.assertRaisesRegex(u.Abort, "unbound identifier r"):
            evaluate(src)
        self.assertEqual(evaluate(src.replace("] r]", r"] (\[~[h,t]] ?[.fork] .seen)(r)]")),
                         ".seen")

    def test_one_split_decision_needs_no_auxiliary_declarations(self):
        state = u.inject(r"""\[~[a,b],~[c,d]]
            ?[.leaf,.fork] c ?[.fork,.leaf] b ?[.*,.*] .other""")
        self.assertEqual(len(state.s.issued), 4)
        self.assertEqual(len(state.s.fields(state.c)), 4)  # header and three cases

    def test_reflection_distinguishes_grouping_from_nesting(self):
        def observe(vm, tree):
            st = vm.inject("=[i = unique({y}), f = " + tree + ", p = f(i)] p(.b)")
            return vm.display(st.s, vm.run(st))

        grouped = "[.lambda,~,[[x],[i]],~[[.*,.*],~[x,i]]]"
        nested = "[.lambda,~,[[x]],~[[.*],[.lambda,~,[[i]],~[[.*],~[x,i]]]]]"
        compact = "[.lambda,[x],~[.*,[.lambda,[i],~[.*,~[x,i]]]]]"
        self.assertEqual(observe(u.reference, grouped), "~[y, .b]")
        self.assertEqual(observe(u.reference, nested), "~[.b, .b]")
        self.assertEqual(observe(u, compact), "~[.b, .b]")

    def test_reflected_partial_and_copy(self):
        for path, expected in (
            ("examples/direct.vf", "~[l, ~[~[.left, .left], ~[.other, .other]]]"),
            ("ports/reflection/reflected.vf", "~[l, ~[~[l, .left], ~[l, .other]]]"),
        ):
            src = (Path(__file__).parent / path).read_text()
            for cls in (u.Store, u.PackedStore):
                with self.subTest(path=path, store=cls.__name__):
                    self.assertEqual(evaluate(src, cls()), expected)

    def test_tail_recursion(self):
        trace = []
        with self.assertRaises(TimeoutError):
            u.run(u.inject(r"(\[self] self(self))(\[self] self(self))"), trace.append, limit=120)
        self.assertEqual(max(len(st.k) for st in trace), 1)


if __name__ == "__main__":
    unittest.main()
