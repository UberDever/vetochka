import unittest
from unittest.mock import patch

import v0
from run import HERE, bundle, load, render
from terms import parse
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


class Programs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.machine = Machine()
        cls.compiler = load(cls.machine, "compile")
        cls.interpreter = load(cls.machine, "interpret")

    def compiled(self, tree):
        code = self.machine.invoke(self.compiler, tree)
        self.assertEqual(kind(code), "lambda")
        return code

    def both(self, src, want):
        tree = Value(parse(src))
        self.assertEqual(render(self.machine.invoke(self.interpreter, tree)), want)
        self.assertEqual(render(self.machine.invoke(self.compiled(tree), Value(None))), want)

    def test_examples(self):
        expected = {
            "accessor": "[.read; .admin; .missing]",
            "closures": "[[.a; .one]; [.b; .two]; [.a; .three]]",
            "map": "[[.before; .a]; [.before; .b]; [.before; .after]]",
            "nested": ".42", "sequence": ".7",
        }
        for example, want in expected.items():
            with self.subTest(example=example):
                self.both((HERE / "examples" / (example + ".ml")).read_text(), want)

    def test_lexical_and_structural(self):
        for src, want in [
            ("let x = .a in let x = x in x", ".a"),
            ("let x = .a in let xx = .b in [x; xx]", "[.a; .b]"),
            ("let xx = .b in let x = .a in [xx; x]", "[.b; .a]"),
            ("let мир = .ok in let мира = .no in мир", ".ok"),
            ("(fun f -> f .ok) (fun x -> x)", ".ok"),
            ("(fun x -> fun x -> x) .left .right", ".right"),
            ("match [] with [] -> .ok | h :: t -> .bad .call", ".ok"),
            ("match .a :: .b with [] -> .bad .call | a :: b -> [b; a]", "[.b; .a]"),
            ("let rec f a = match a with [] -> .ok | h :: t -> f t in f [.x]", ".ok"),
            ("let rec f f = f in f .arg", ".arg"),
            ("let rec loop x = loop x in match [] with [] -> .ok | a :: b -> loop b", ".ok"),
        ]:
            with self.subTest(src=src):
                self.both(src, want)

    def test_generated_lexical_projections(self):
        # Expected values follow from which source slot was selected.
        for n in range(1, 7):
            names = "abcdef"[:n]
            for i, wanted in enumerate(names):
                with self.subTest(n=n, i=i):
                    fn = "".join(f"fun {a} -> " for a in names) + wanted
                    operands = " ".join(f".{j}" for j in range(n))
                    self.both(f"({fn}) {operands}", f".{i}")

    def test_unbound_inside_uncalled_function(self):
        tree = Value(parse("fun x -> absent"))
        self.assertEqual(render(self.machine.invoke(self.interpreter, tree)), "<fn>")
        with self.assertRaisesRegex(Fault, "unbound"):
            self.compiled(tree)

    def test_errors(self):
        for text, error in [
            ("let x = x in x", "unbound"),
            ("let f = fun x -> x in f y", "unbound"),
            ("let x = .a .b in .unused", "notFunction"),
            ("match .a with [] -> [] | h :: t -> h", "notList"),
            ("match (fun x -> x) with [] -> [] | h :: t -> t", "notList"),
            ("[.item] .a", "notFunction"),
        ]:
            tree = Value(parse(text))
            with self.subTest(text=text):
                with self.assertRaisesRegex(Fault, error):
                    self.machine.invoke(self.interpreter, tree)
                if error == "unbound":
                    with self.assertRaisesRegex(Fault, error):
                        self.compiled(tree)
                else:
                    code = self.compiled(tree)
                    with self.assertRaisesRegex(Fault, error):
                        self.machine.invoke(code, Value(None))

    def test_no_source_fork_reads_after_compiling(self):
        tree = Value(parse((HERE / "examples/accessor.ml").read_text()))
        code = self.compiled(tree)
        source = set()

        def collect(t):
            if isinstance(t, tuple):
                source.add(id(t))
                collect(t[1])
                collect(t[2])

        collect(tree.term)
        close = v0.close

        def guarded(t, env):
            val = close(t, env)
            if id(val.term) in source:
                raise RuntimeError("read an input fork")
            return val

        with patch.object(v0, "close", guarded):
            # Positive control. The direct evaluator must read a source fork.
            with self.assertRaisesRegex(RuntimeError, "input fork"):
                self.machine.invoke(self.interpreter, tree)
            for _ in range(2):
                result = self.machine.invoke(code, Value(None))
                self.assertEqual(render(result), "[.read; .admin; .missing]")

    def test_run_one_compiled_function_on_independent_arguments(self):
        code = self.compiled(Value(parse("let x = .saved in fun y -> [x; y]")))
        wrapped = self.machine.invoke(code, Value(None))
        _, fn = split(wrapped)
        for arg in (".a", ".b"):
            self.assertEqual(render(self.machine.invoke(fn, Value(arg.encode()))),
                             f"[.saved; {arg}]")

    def test_vf_client_without_ml_reader(self):
        src = ("=[compiler, " + (HERE / "common.vf").read_text()
               + (HERE / "compile.vf").read_text() + "]"
               + (HERE / "examples/client.vf").read_text())
        result = self.machine.run(Value(Reader(src).read()))
        self.assertEqual(v0.show(result), "~(.left, .right)")

    def test_closed_vf_bundles(self):
        for mode in ("interpret", "compile"):
            text = bundle(mode, parse((HERE / "examples/map.ml").read_text()))
            program = Reader(text).read()
            self.assertEqual(render(self.machine.run(Value(program))),
                             "[[.before; .a]; [.before; .b]; [.before; .after]]")

    def test_numeric_and_unicode_fruits_in_bundle(self):
        text = bundle("compile", parse("[.42; .мир]"))
        result = self.machine.run(Value(Reader(text).read()))
        self.assertEqual(render(result), "[.42; .мир]")

    def test_parse_errors(self):
        for text in ("let x = .ok", "fun -> .ok", "[.a;]", ".x .", "match x with [] -> .a"):
            with self.subTest(text=text), self.assertRaises(SyntaxError):
                parse(text)


if __name__ == "__main__":
    unittest.main()
