"""Private reference tags and their observable effects in CESK."""
import unittest
from io import StringIO
from unittest.mock import patch

from cells import Abort, Lambda, Closure, Fork, NIL
from cesk import State, Store, apply, run
from vf import display, inject, trace


class RuntimeTags(unittest.TestCase):
    def test_trace_distinguishes_source_trees_from_runtime_lambda(self):
        state = inject(r"=[f = \[x] x] f")
        with patch("sys.stdout", new_callable=StringIO) as output:
            fn = run(state, trace)
            trace(State(fn, NIL, state.s))
        labels = output.getvalue()
        self.assertIn(" binder tree ", labels)
        self.assertIn(" lambda tree ", labels)
        self.assertIn(" Lambda(", labels)
        self.assertEqual(display(state.s, fn).split()[0], "<.lambda")

    def test_cell_kinds(self):
        s = Store()
        fruit = s.put(b".lambda")
        tree = s.put(Fork(fruit, NIL))
        closed = s.close(tree, NIL)
        fn = s.put(Lambda(tree, NIL))
        refs = [NIL, tree, fruit, closed, fn]
        self.assertEqual([r & 7 for r in refs], [0, 1, 2, 6, 7])
        for r in refs:
            self.assertEqual(s.put(s[r]), r)
        self.assertIs(type(s[closed]), Closure)
        self.assertIs(type(s[fn]), Lambda)
        self.assertEqual(s.shape(closed), s.shape(fn))
        with self.assertRaises(Abort):
            s[closed ^ 1]

    def test_lookup_and_return_preserve_lambda_without_evaluation(self):
        state = inject(r"=[outer = .captured] \[x,y] ~[outer,~[x,y]]")
        s = state.s
        fn = run(state)
        identity = run(inject(r"\[v] v", s))
        # Returning a lambda through aliases must preserve its links.
        with patch.object(s, "evaluate_lambda_tree", side_effect=AssertionError("evaluated twice")):
            saved = run(inject("=[a = f] identity(a)", s, bindings={"f": fn, "identity": identity}))
            self.assertEqual(saved, fn)
            partial = run(inject("f(.x)", s, bindings={"f": saved}))
            self.assertEqual(partial & 7, 7)
            self.assertEqual(run(State(partial, NIL, s)), partial)
            for arg in (".a", ".b"):
                ans = run(inject(f"p({arg})", s, bindings={"p": partial}))
                self.assertEqual(display(s, ans), f"~[.captured, ~[.x, {arg}]]")

    def test_lambda_as_a_case_body_keeps_its_identity(self):
        s = Store()
        fn = run(inject(r"\[y] y", s))
        raw = inject(r"\[x] x", s).c
        _, header, row = s.fields(raw)
        arm = s.put(Fork(s[row].left, fn))
        outer = run(State(s.record(b".lambda", NIL, header, arm), NIL, s))
        self.assertEqual(run(inject("f(.x)", s, bindings={"f": outer})), fn)

    def test_private_arguments_alone_cannot_mark_a_partial(self):
        state = inject(r"\[x,y] x")
        s = state.s
        _, header, row = s.fields(state.c)
        progress = s.seq(s.close(s.put(b".x"), NIL))
        fake = s.record(b".lambda", progress, header, row)
        with self.assertRaisesRegex(Abort, "invalid lambda progress"):
            run(State(fake, NIL, s))

    def test_copied_progress_must_match_case_bindings(self):
        state = inject(r"(\[x,y] x)(.a)")
        s = state.s
        partial = s[run(state)]
        _, header, row = s.fields(partial.value)
        progress = s.save_progress([s.close(s.put(b".b"), NIL)])
        fake = s.record(b".lambda", progress, header, row)
        with self.assertRaisesRegex(Abort, "invalid lambda progress"):
            run(State(fake, NIL, s))

    def test_apply_requires_runtime_tag_even_with_prepared_rows(self):
        state = inject(r"\[x] x")
        s = state.s
        fn = run(state)
        raw = s.close(s[fn].value, s[fn].env)
        arg = s.close(s.put(b".ok"), NIL)
        with self.assertRaisesRegex(Abort, "callee is not a lambda"):
            apply(s, raw, arg, ())
        # Normal execution can evaluate that same tree and apply it.
        self.assertEqual(display(s, run(inject("f(.ok)", s, bindings={"f": raw}))), ".ok")


if __name__ == "__main__":
    unittest.main()
