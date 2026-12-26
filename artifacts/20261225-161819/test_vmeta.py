import unittest
from unittest.mock import patch

import v0
from run import HERE, bundle, load, render
from v0 import Fault, Machine, Reader, Value, kind, split


class LexicalV0(unittest.TestCase):
    def run_vf(self, source):
        return Machine().run(Value(Reader(source).read()))

    def test_free_reference_rejected_even_inside_lambda(self):
        for text in [r"\(x) y", "=[x, x] x"]:
            with self.assertRaisesRegex(SyntaxError, "undeclared"):
                Reader(text).read()

    def test_call_returns_binder(self):
        src = r"=[make, \(x) =[y, x] y] =[work, make(.a)] "
        self.assertEqual(kind(self.run_vf(src + "work")), "bind")
        self.assertEqual(self.run_vf(src + "=[result, work] result").term, b".a")

    def test_call_returns_call(self):
        src = r"=[id, \(x) x] =[f, \(x) id(x)] =[work, f(.a)] "
        self.assertEqual(kind(self.run_vf(src + "work")), "call")
        self.assertEqual(self.run_vf(src + "=[result, work] result").term, b".a")

    def test_return_function_in_list(self):
        value = self.run_vf(r"""
            =[first, ?(\(z) ~, \(h,t) h, \(a) ~)]
            =[make, \(x) [\(y) x]]
            =[xs, make(.a)]
            =[g, first(xs)]
            =[x, .b]
            g(.c)""")
        self.assertEqual(value.term, b".a")

    def test_split_requires_triage(self):
        with self.assertRaisesRegex(Fault, "split outside"):
            self.run_vf(r"=[f, \(x,y) x] f(~(.a,.b))")


class ParseContract(unittest.TestCase):
    def setUp(self):
        self.m = Machine()
        self.entry = load(self.m, "parse")

    def parse(self, s):
        return self.m.invoke(self.entry, Value(s.encode()))

    def test_scope_and_caller_isolation(self):
        program = (HERE / "examples/mixed.vf").read_text()
        result = self.m.run(Value(Reader(program).read()))
        self.assertEqual(v0.show(result), "[.ok, [.id, [~], {guest}]]")

    def test_local_references_and_shadowing(self):
        tree = self.parse(r"=[x, .a] =[x, [x, .b]] [x,y]")
        self.assertEqual(v0.show(self.m.run(tree)), "[[.a, .b], [.id, [~], {y}]]")
        tree = self.parse(r"=[x, x] x")
        self.assertEqual(v0.show(self.m.run(tree)), "[.id, [~], {x}]")

    def test_nested_captures_and_split(self):
        outer = self.parse(r"\(x) \(y) [x, y, z]")
        a = self.m.call(outer, Value(b".a"))
        b = self.m.call(outer, Value(b".b"))
        for fn, first in [(a, ".a"), (b, ".b"), (a, ".a")]:
            result = self.m.call(fn, Value(b".now"))
            self.assertEqual(v0.show(result), "[" + first + ", .now, [.id, [~], {z}]]")
        source = r"?(\(u) u, \(h,t) [t,h,k], \(u) u)(~(.h,.t))"
        self.assertEqual(v0.show(self.m.run(self.parse(source))),
                         "[.t, .h, [.id, [~], {k}]]")

    def test_parse_does_not_execute(self):
        t = self.parse(r"(\(x) x)(.ok)")
        self.assertEqual(kind(t), "call")
        self.assertEqual(self.m.run(t).term, b".ok")
        t = self.parse("fn[x,x]")
        self.assertEqual(v0.show(t), "[.$, [.id, [~], {fn}], [[.id, [~], {x}], [.id, [~], {x}]]]")
        _, args = split(t)
        op, rest = split(args)
        xs, _ = split(rest)
        first, rest = split(xs)
        last, _ = split(rest)
        for v in [op, first, last]:
            self.assertEqual(kind(v), "pair")
            self.assertFalse(isinstance(v.term, v0.Linked))

    def test_v0_binding_inside_ordinary_syntax(self):
        t = self.parse(r"\(x) fn[x,free]")
        call = self.m.call(t, Value(b".inner"))
        self.assertEqual(v0.show(call),
                         "[.$, [.id, [~], {fn}], [.inner, [.id, [~], {free}]]]")
        # An identifier-shaped list carries no link even inside a v0 scope.
        tree = self.parse(r"=[x,.actual] [[.id,[~],{x}],x]")
        self.assertEqual(v0.show(self.m.run(tree)), "[[.id, [~], {x}], .actual]")

    def test_vf_grammar(self):
        self.assertEqual(v0.show(self.parse("foo.bar(.x)")),
                         "[.$, [.$, [.id, [~], {foo}], .bar], .x]")
        self.assertEqual(v0.show(self.parse("~{ff 00}")), "~{ff00}")
        self.assertEqual(v0.show(self.parse("foo # comment\nbar")),
                         "[.block, [~], [.id, [~], {foo}], [.id, [~], {bar}]]")
        for s in ["(", "f (x)", "let x = .a in x", r"\(a,a) a", "=[x] x", "."]:
            with self.subTest(s=s), self.assertRaisesRegex(Fault, "term_parse"):
                self.parse(s)
        for data in [None, b"\xff"]:
            with self.assertRaisesRegex(Fault, "term_parse"):
                self.m.invoke(self.entry, Value(data))


class Programs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = Machine()
        cls.compiler = load(cls.m, "compile")
        cls.interpreter = load(cls.m, "interpret")

    def compile(self, src):
        code = self.m.invoke(self.compiler, Value(src.encode()))
        self.assertEqual(kind(code), "lambda")
        return code

    def both(self, src, want):
        a = self.m.invoke(self.interpreter, Value(src.encode()))
        self.assertEqual(render(a), want)
        b = self.m.invoke(self.compile(src), Value(None))
        self.assertEqual(render(b), want)

    def test_examples(self):
        cases = {"accessor": "[.read, .admin, .missing]",
                 "closures": "[[.a, .one], [.b, .two], [.a, .three]]",
                 "map": "[[.before, .a], [.before, .b], [.before, .after]]",
                 "nested": "{42}", "sequence": "{7}"}
        for name, result in cases.items():
            with self.subTest(example=name):
                self.both((HERE / "examples" / (name + ".vf")).read_text(), result)

    def test_scope_and_matching(self):
        for src, want in [
            ("let[x,.a,let[x,x,x]]", ".a"),
            ("let[x,.a,let[xx,.b,[x,xx]]]", "[.a, .b]"),
            ("let[xx,.b,let[x,.a,[xx,x]]]", "[.b, .a]"),
            ("let[мир,.ok,let[мира,.no,мир]]", ".ok"),
            ("fn[f,f(.ok)](fn[x,x])", ".ok"),
            ("fn[x,fn[x,x]](.left,.right)", ".right"),
            ("match[[],.ok,h,t,.bad(.call)]", ".ok"),
            ("match[~(.a,.b),.bad(.call),a,b,[b,a]]", "[.b, .a]"),
            ("rec[f,a,match[a,.ok,h,t,f(t)],f[.x]]", ".ok"),
            ("rec[f,f,f,f(.arg)]", ".arg"),
            ("rec[loop,x,loop(x),match[[],.ok,a,b,loop(b)]]", ".ok"),
            ("let[x-y,.a,#| comment |# x-y]", ".a"),
        ]:
            with self.subTest(src=src):
                self.both(src, want)

    def test_generated_lexical_projections(self):
        for n in range(1, 7):
            names = "abcdef"[:n]
            for i, wanted in enumerate(names):
                with self.subTest(n=n, i=i):
                    fn = "".join(f"fn[{a}," for a in names) + wanted + "]" * n
                    operands = "".join(f"(.v{j})" for j in range(n))
                    self.both(fn + operands, f".v{i}")

    def test_error_timing(self):
        src = "fn[x,absent]"
        self.assertEqual(render(self.m.invoke(self.interpreter, Value(src.encode()))), "<fn>")
        with self.assertRaisesRegex(Fault, "unbound"):
            self.compile(src)
        for text, error in [
            ("let[x,x,x]", "unbound"), ("fn[x,x](y)", "unbound"),
            ("let[x,.a(.b),.unused]", "notFunction"),
            ("match[.a,[],h,t,h]", "notList"),
            ("match[fn[x,x],[],h,t,t]", "notList"),
            ("[.item](.a)", "notFunction"),
            (r"\(x) x", "unsupported"), ("fn[x,x,x]", "badData"),
            ("let[.x,.a,x]", "expectedId"),
        ]:
            with self.subTest(src=text):
                with self.assertRaisesRegex(Fault, error):
                    self.m.invoke(self.interpreter, Value(text.encode()))
                if error in ("notFunction", "notList"):
                    code = self.compile(text)
                    with self.assertRaisesRegex(Fault, error):
                        self.m.invoke(code, Value(None))
                else:
                    with self.assertRaisesRegex(Fault, error):
                        self.compile(text)

    def test_v0_parses_once_and_generated_code_never_reads_source(self):
        src = (HERE / "examples/accessor.vf").read_bytes()
        original = v0.read
        parsed = []
        def capture(text, strict=False):
            tree = original(text, strict)
            parsed.append((text, tree))
            return tree

        close = v0.close
        def guarded(t, env):
            val = close(t, env)
            if id(val.term) in source:
                raise RuntimeError("read an input fork")
            return val

        def collect(t):
            if isinstance(t, tuple):
                source.add(id(t))
                collect(t[1])
                collect(t[2])

        with patch.object(v0, "read", capture):
            code = self.compile(src.decode())
            self.assertEqual(len(parsed), 1)
            self.assertEqual(parsed[0][0], src.decode())
            source = set()
            collect(parsed[0][1])
            with patch.object(v0, "close", guarded):
                # Replay the exact parse result for a positive control.
                with patch.object(v0, "read", return_value=parsed[0][1]):
                    with self.assertRaisesRegex(RuntimeError, "input fork"):
                        self.m.invoke(self.interpreter, Value(src))
                for _ in range(2):
                    value = self.m.invoke(code, Value(None))
                    self.assertEqual(render(value), "[.read, .admin, .missing]")
            self.assertEqual(len(parsed), 1)

    def test_compiled_function_reuse(self):
        code = self.compile("let[x,.saved,fn[y,[x,y]]]")
        _, fn = split(self.m.invoke(code, Value(None)))
        for arg in (".a", ".b"):
            self.assertEqual(render(self.m.invoke(fn, Value(arg.encode()))),
                             f"[.saved, {arg}]")

    def test_vf_client(self):
        src = ("=[compiler, " + (HERE / "common.vf").read_text()
               + (HERE / "compile.vf").read_text() + "]"
               + (HERE / "examples/client.vf").read_text())
        result = self.m.run(Value(Reader(src).read()))
        self.assertEqual(v0.show(result), "~(.left, .right)")

    def test_closed_vf_bundles(self):
        for mode in ("interpret", "compile"):
            text = bundle(mode, (HERE / "examples/map.vf").read_bytes())
            program = Reader(text).read()
            self.assertEqual(render(self.m.run(Value(program))),
                             "[[.before, .a], [.before, .b], [.before, .after]]")


if __name__ == "__main__":
    unittest.main()
