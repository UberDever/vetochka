"""Structural reads must preserve substitutions without running the subtree."""
import unittest
import v0

# Both lambda and binder store their body in the fourth field.
PROJECTIONS = r"""
=[tail, ?(\(u) ~, \(h,t) t, \(v) ~)]
=[head, ?(\(u) ~, \(h,t) h, \(v) ~)]
=[bodyOf, \(term)
    =[a, tail(term)]
    =[b, tail(a)]
    =[c, tail(b)]
    head(c)]
"""


def program(source):
    return v0.Value(v0.Reader(PROJECTIONS + source).read())


class Inspection(unittest.TestCase):
    def check(self, source, expected):
        self.assertEqual(v0.show(v0.Machine().run(program(source))), expected)

    def test_inspection_and_application(self):
        self.check(r"""
            =[make, \(x) \(y) [x,y]]
            =[f, make(.a)]
            =[work, bodyOf(f)]
            =[saved, work]
            =[answer, f(.b)]
            [saved, answer]
        """, '[[.a, [.id, [~], {y}]], [.a, .b]]')

    def test_shadowed_parameter_and_two_activations(self):
        self.check(r"""
            =[y, .outside]
            =[make, \(x) \(y) [x,y]]
            =[f, make(.a)] =[g, make(.b)]
            =[x, .later]
            =[work, bodyOf(f)] =[a, work]
            =[work, bodyOf(g)] =[b, work]
            [a,b]
        """, '[[.a, [.id, [~], {y}]], [.b, [.id, [~], {y}]]]')

    def test_extract_and_call_across_skipped_binders(self):
        self.check(r"""
            =[make, \(x) \(u,v) =[z, .unused] \(w) [x,w]]
            =[f, make(.captured)]
            =[work, bodyOf(f)] =[binder, work]
            =[work, bodyOf(binder)] =[inner, work]
            inner(.arg)
        """, '[.captured, .arg]')

    def test_extract_captured_function(self):
        self.check(r"""
            =[wrap, \(x) \(y) x]
            =[make, \(x) \(z) [x,z]]
            =[saved, make(.original)]
            =[f, wrap(saved)]
            =[work, bodyOf(f)] =[g, work]
            g(.new)
        """, '[.original, .new]')

    def test_inspect_pending_application(self):
        self.check(r"""
            =[make, \(x) \(y) x(y)]
            =[f, make(.notCallable)]
            =[work, bodyOf(f)] =[body, work]
            body
        """, '[.$, .notCallable, [.id, [~], {y}]]')


if __name__ == '__main__':
    unittest.main()
