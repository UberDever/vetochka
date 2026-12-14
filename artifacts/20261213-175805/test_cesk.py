import unittest

from cesk import (Abort, Closure, HOLE, LINKED, NIL, State, Store, close,
                  inspect, lookup, run, shape, step)
from vf import display, inject


class MachineTests(unittest.TestCase):
    def result(self, source, **bindings):
        s = Store()
        entries = []
        for name, expr in bindings.items():
            value = close(s, inject(expr, s).c, NIL)
            entries.append(s.record(b".bind", s.put(name.encode()), value))
        result = run(inject(source, s, s.seq(*entries)))
        return display(s, result)

    def test_identity_stack_and_return_reference(self):
        state = inject(r"(\[x] x)(5)")
        s = state.s
        _, arg = s.fields(state.c)
        trace = []
        result = run(state, trace.append)
        self.assertEqual(len(trace), 4)
        self.assertEqual(trace[1].k, (close(s, state.c, NIL),))
        self.assertEqual(trace[2].k, ())
        self.assertEqual(s[trace[2].c], Closure(trace[3].c, trace[3].e))
        self.assertEqual(result, close(s, arg, NIL))

    def test_december_trace(self):
        self.assertEqual(self.result(r"(\[x] x(a))(\[x] x)", a="5"), "5")

    def test_mask_and_site(self):
        self.assertEqual(self.result(r"(\[a] (\[x] x)(a))(7)", a="5"), "7")

    def test_lexical_capture(self):
        expr = r"(\[x] =[f = \[u] x, x = .inner] f(~))(.outer)"
        self.assertEqual(self.result(expr), ".outer")

    def test_ordered_relations(self):
        s = Store()
        x = s.put(b"x")
        five, seven = s.put(b"5"), s.put(b"7")
        d = s.record(b".declare", x)
        b = s.record(b".bind", x, five)
        other = close(s, NIL, s.seq(s.record(b".bind", x, seven)))
        extend, shadow = s.record(b".extend", other), s.record(b".shadow", other)
        for entries, expected in [
            ([], HOLE), ([d], LINKED), ([d, extend], seven), ([extend, d], LINKED),
            ([b, extend], five), ([b, shadow], seven), ([shadow, b], five),
            ([s.record(b".bind", x, NIL)], NIL),
        ]:
            self.assertEqual(lookup(s, s.seq(*entries), b"x"), expected)

    def test_hole_and_linked(self):
        self.assertEqual(self.result(r"(\[x] z)(~)"), "z")
        with self.assertRaisesRegex(Abort, "unbound identifier r"):
            self.result(r"(\[~[l,r]] ?[.leaf] r)(~)")

    def test_inspection_of_hole_and_linked(self):
        triage = r"(\[~[a,b]] ?[.fork] .yes)"
        self.assertEqual(self.result(triage + "(x)"), ".yes")
        self.assertEqual(self.result(r"(\[~[l,r]] " + triage + "(r))(~)"), ".yes")

    def test_unused_linked_operand(self):
        self.assertEqual(self.result(r"(\[~[l,r]] (\[x] .ok)(r))(~)"), ".ok")

    def test_binder_prefix_escapes(self):
        expr = r"=[a = .first, f = \[u] ~[a,b], b = .last] f(~)"
        self.assertEqual(self.result(expr), "~[.first, b]")

    def test_binder_continuations_are_closure_refs(self):
        state = inject(r"=[f = \[x] x, a = f(.ok), b = f(a)] b")
        trace, s = [], state.s
        self.assertEqual(display(s, run(state, trace.append)), ".ok")
        self.assertTrue(all(isinstance(s[r], Closure) for st in trace for r in st.k))
        self.assertIn([b".$", b".binder"], [[s.tag(s[r].value) for r in st.k] for st in trace])

    def test_unentered_binder_and_empty_binder(self):
        s = Store()
        raw = inject("=[x = .inner] x", s).c
        value = close(s, raw, NIL)
        _, body = s.fields(raw)
        self.assertEqual(inspect(s, body, s[value].env), (body, NIL))
        self.assertEqual(display(s, run(State(value, NIL, s))), ".inner")
        self.assertEqual(self.result("=[] .ok"), ".ok")

    def test_returned_application_is_inert_even_through_binder(self):
        s = Store()
        tree = inject(r"(\[x] x)(.ok)", s).c
        app = close(s, tree, NIL)
        env = s.seq(s.record(b".bind", s.put(b"code"), app))
        for source in (r"(\[x] x)(code)", r"=[a = (\[x] x)(code)] a"):
            self.assertEqual(run(inject(source, s, env)), app)
        self.assertEqual(display(s, run(State(app, NIL, s))), ".ok")
        with self.assertRaises(Abort):
            run(inject("code(.x)", s, env))

    def test_partial_reuse_and_all_rows(self):
        source = r"""(\[x, ~[l,r]]
            ?[.*, .fork] ~[x,r]
            ?[.*, .leaf] x
            ?[.*, .fruit] l)(.first)"""
        state = inject(source)
        s = state.s
        partial = run(state)
        private, _, *rows = s.fields(s[partial].value)
        arg, = s.items(private)
        for row in rows:
            env = s[s[row].right].env
            self.assertEqual(lookup(s, env, b"x"), arg)
            self.assertIs(lookup(s, env, b"r"), LINKED)
        env = s.seq(s.record(b".bind", s.put(b"p"), partial))
        for operand, expected in (("~", ".first"), (".ok", ".ok"),
                                  ("~[.a,.b]", "~[.first, .b]"), ("~", ".first")):
            self.assertEqual(display(s, run(inject(f"p({operand})", s, env))), expected)

    def test_inspecting_partial_body_installs_its_environment(self):
        state = inject(r"=[y = .outer] (\[x,y] y)(.a)")
        s = state.s
        value = run(state)
        # Walk the partial lambda list down to its case pair using projection.
        for _ in range(3):
            _, (_, value) = shape(s, value)
        _, (arm, _) = shape(s, value)
        _, (_, body) = shape(s, arm)
        self.assertEqual(shape(s, body)[0], b".fork")
        with self.assertRaisesRegex(Abort, "unbound identifier y"):
            run(State(body, NIL, s))

    def test_first_matching_row(self):
        self.assertEqual(self.result(r"(\[x] ?[.*] .first ?[.leaf] .second)(~)"), ".first")

    def test_written_and_supplied_headers(self):
        inline = r"=[build = \[p] [.lambda, ~, [[p]], ~[[.*], p]], f = build(.bogus)] f(.ok)"
        self.assertEqual(self.result(inline), ".ok")
        supplied = r"""=[build = \[p] =[h = [[p]]] [.lambda, ~, h, ~[[.*], p]],
                         f = build(.bogus)] f(.ok)"""
        with self.assertRaisesRegex(Abort, "expected an identifier"):
            self.result(supplied)

    def test_generated_parameter_and_its_occurrences(self):
        expr = r"""=[build = \[p] =[h = [[p]]] [.lambda, ~, h, ~[[.*], ~[p,x]]],
                     f = build(x), x = .caller] f(.ok)"""
        self.assertEqual(self.result(expr), "~[.ok, .ok]")

    def test_spliced_parameter_preserves_unrelated_binding(self):
        expr = """=[p = x, header = [[p]], p = .other,
                    f = [.lambda, ~, header, ~[[.*], ~[p,x]]]] f(.ok)"""
        self.assertEqual(self.result(expr), "~[.other, .ok]")

    def test_generated_parameter_in_reused_partial(self):
        expr = r"""=[build = \[p] =[h = [[p],[q]]] [.lambda, ~, h, ~[[.*,.*], ~[x,q]]],
                     f = build(x), g = f(.first), a = g(.a), b = g(.b)] ~[a,b]"""
        self.assertEqual(self.result(expr), "~[~[.first, .a], ~[.first, .b]]")

    def test_written_and_supplied_clauses(self):
        self.assertEqual(self.result("=[p = .bogus, p = .ok] p"), ".ok")
        with self.assertRaisesRegex(Abort, "expected an identifier"):
            self.result("=[p = .bogus, cs = [~[p, .ok]]] [.binder, cs, p]")
        expr = "=[p = x, cs = [~[a, .a], ~[p, .ok]]] [.binder, cs, ~[a,x]]"
        self.assertEqual(self.result(expr), "~[.a, .ok]")

    def test_supplied_clauses_see_the_prefix_and_their_lexical_site(self):
        expr = """=[i = x, a = .early, cs = [~[i, .ok], ~[b, ~[i,a]]],
                    a = .late] [.binder, cs, b]"""
        self.assertEqual(self.result(expr), "~[.ok, .early]")

    def test_same_identifier_through_different_builder_parameters(self):
        for body, use in [
            ("=[h = [[d]]] [.lambda, ~, h, ~[[.*], b]]", "f(.ok)"),
            ("=[cs = [~[d, .ok]]] [.binder, cs, b]", "f"),
        ]:
            expr = r"=[i = x, mk = \[d,b] " + body + ", m = mk(i), f = m(i)] " + use
            with self.subTest(body=body):
                self.assertEqual(self.result(expr), ".ok")

    def test_fix_length(self):
        expr = r"""=[fix = \[f] =[w = \[x,v] =[self = x(x), fs = f(self), r = fs(v)] r,
                                  g = w(w)] g,
                     len = \[rec, ~[h,t]] ?[.*, .leaf] ~
                                          ?[.*, .fork] =[n = rec(t)] ~[.s, n],
                     length = fix(len)] length([.a,.b,.c])"""
        self.assertEqual(self.result(expr), "~[.s, ~[.s, ~[.s, ~]]]")

    def test_dynamic_identifier(self):
        prefix = r"=[build = \[name] [.lambda, ~, [[[.id, name]]], ~[[.*], [.id, name]]], "
        self.assertEqual(self.result(prefix + "f = build({имя})] f({hello})"), "{hello}")
        # The header reads name in the builder. The body reads the new parameter.
        expr = prefix + "f = build({name})] f({hello})"
        self.assertEqual(self.result(expr), "hello")  # a hole named hello
        self.assertEqual(self.result(expr, hello=".resolved"), ".resolved")

    def test_computed_name_uses_current_case(self):
        expr = r"=[name = {x}, x = .outer, y = .inner] (\[name] [.id, name])({y})"
        self.assertEqual(self.result(expr), ".inner")

    def test_closed_payload_supplies_only_the_spelling(self):
        s = Store()
        builder = s.seq(s.record(b".bind", s.put(b"name"), s.put(b"name")))
        payload = close(s, inject("name", s).c, builder)
        occurrence = s.record(b".id", payload)
        case = s.seq(s.record(b".bind", s.put(b"name"), s.put(b"hello")))
        result = run(State(occurrence, case, s))
        self.assertEqual(display(s, result), "{hello}")

    def test_unused_computed_name_is_lazy(self):
        self.assertEqual(self.result(r"(\[x] .ok)([.id, missing])"), ".ok")

    def test_metadata(self):
        expr = r"[.$, .source-id, {f}, .term, \[x] x, .ok]"
        self.assertEqual(self.result(expr), ".ok")
        expr = r"=[end = .term] [.$, .source-id, {f}, end, \[x] x, .ok]"
        self.assertEqual(self.result(expr), ".ok")

    def test_dynamic_binder(self):
        expr = r"=[clauses = [~[x, .ok]]] [.binder, clauses, x]"
        self.assertEqual(self.result(expr), ".ok")

    def test_contextual_header_and_row(self):
        expr = r"""=[build = \[header,row] [.lambda, ~, header, row],
                     p = build([[x]]), f = p(~[[.*], x])] f(.payload)"""
        self.assertEqual(self.result(expr), ".payload")

    def test_lambda_tag_in_defining_environment(self):
        expr = "=[tag = .lambda, f = [tag, ~, [[x]], ~[[.*], x]]] f(.ok)"
        self.assertEqual(self.result(expr), ".ok")
        shadowed = "=[tag = .lambda, f = [tag, ~, [[x]], ~[[.*], x]], tag = .other] f(.ok)"
        self.assertEqual(self.result(shadowed), ".ok")

    def test_lambda_spine_from_binding(self):
        expr = "=[tail = [~, [[x]], ~[[.*], x]], f = ~[.lambda, tail]] f(.ok)"
        self.assertEqual(self.result(expr), ".ok")
        indirect = """=[kind = .id, tail = [~, [[x]], ~[[.*], x]],
                       f = ~[.lambda, [kind, {tail}]]] f(.ok)"""
        self.assertEqual(self.result(indirect), ".ok")

    def test_last_list_element_can_be_the_id_symbol(self):
        self.assertEqual(self.result(r"(\[x] x)(.id)"), ".id")
        self.assertEqual(self.result("=[x = .id, x = .ok] x"), ".ok")

    def test_partial_keeps_spliced_header_context(self):
        expr = """=[header = [[x], [y]], tail = [~, header, ~[[.*, .*], ~[x,y]]],
                    header = ~, tag = .lambda, f = ~[tag, tail],
                    tag = .other, p = f(.first)] p(.second)"""
        self.assertEqual(self.result(expr), "~[.first, .second]")

    def test_application_uses_argument_site_from_spine(self):
        expr = r"=[f = \[x] x, a = .early, args = [f, a], a = .late, op = {.$}] ~[op, args]"
        self.assertEqual(self.result(expr), ".early")

    def test_dynamic_binder_tag_survives_resume(self):
        expr = "=[tag = .binder] [tag, [~[tag, .other], ~[x, .ok]], x]"
        self.assertEqual(self.result(expr), ".ok")

    def test_dynamic_identifier_tag_and_spine(self):
        expr = "=[kind = .id, fields = [{x}], x = .ok] ~[kind, fields]"
        self.assertEqual(self.result(expr), ".ok")

    def test_two_position_triage(self):
        expr = r"""=[p = (\[~[h,t], ~[a,b]]
                           ?[.fork, .fruit] ~[t,a]
                           ?[.*, .*] .bad)(~[.left,.right])] p(.ok)"""
        self.assertEqual(self.result(expr), "~[.right, .ok]")

    def test_abort(self):
        for expr in (r"(\[x] ?[.leaf] .bad)(.arg)", r"(\[x] ?[.fork] .bad)(~)",
                     r"(\[x,y] ?[.*] .bad)(~)", "missing(.arg)", "=[x = missing(~)] .bad",
                     r"(\[x] x)(f(.nested))", r"f(.a)(.b)", "[.$, .a]", "[.id, ~]"):
            with self.subTest(expr=expr), self.assertRaises(Abort):
                self.result(expr)

    def test_pure_step(self):
        self.assertEqual(step(inject(".ok"))[0], NIL)

    def test_tail_loop_bounded_k(self):
        trace = []
        with self.assertRaises(TimeoutError):
            run(inject(r"(\[self] self(self))(\[self] self(self))"), trace.append, limit=120)
        self.assertEqual(max(len(st.k) for st in trace), 1)


if __name__ == "__main__":
    unittest.main()
