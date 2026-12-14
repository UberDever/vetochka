import unittest
from unittest.mock import patch

from cesk import (Abort, Lambda, Closure, HOLE, LINKED, NIL, State, Store, close,
                  inspect, lookup, run, shape, step)
from vf import display, inject


class MachineTests(unittest.TestCase):
    def result(self, source, **bindings):
        s = Store()
        imports = {name: close(s, inject(expr, s).c, NIL) for name, expr in bindings.items()}
        result = run(inject(source, s, bindings=imports))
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
        x = s.identity(s.issue(b"x"), NIL)
        five, seven = s.put(b"5"), s.put(b"7")
        d = s.record(b".declare", x)
        b = s.record(b".bind", x, five)
        other = close(s, NIL, s.seq(s.record(b".bind", x, seven)))
        extend, shadow = s.record(b".extend", other), s.record(b".shadow", other)
        for entries, expected in [
            ([], HOLE), ([d], LINKED), ([d, extend], LINKED), ([extend, d], seven),
            ([b, extend], five), ([b, shadow], seven), ([shadow, b], five),
            ([s.record(b".bind", x, NIL)], NIL),
        ]:
            self.assertEqual(lookup(s, s.seq(*entries), x), expected)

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
        imports = {"code": app}
        for source in (r"(\[x] x)(code)", r"=[a = (\[x] x)(code)] a"):
            self.assertEqual(run(inject(source, s, bindings=imports)), app)
        self.assertEqual(display(s, run(State(app, NIL, s))), ".ok")
        with self.assertRaises(Abort):
            run(inject("code(.x)", s, bindings=imports))

    def test_evaluate_lambda_tree_before_call_without_visiting_bodies(self):
        state = inject(r"""\[x,~[l,r]]
                            ?[.*,.leaf] undeclared
                            ?[.*,.fork] [.id, {malformed}]""")
        s = state.s
        _, header, *arms = s.fields(state.c)
        keys = [s.identity(v, NIL) for group in s.items(header) for v in s.items(group)]
        count = len(s.issued)
        original = [s[arm].right for arm in arms]

        # Guard logical reads on either store, including the body root.
        read = type(s).__getitem__

        def guard(store, ref):
            if ref in original:
                raise AssertionError("read an unselected body")
            return read(store, ref)

        with patch.object(type(s), "__getitem__", guard):
            fn = run(state)
        _, _, *rows = s.fields(s[fn].value)
        for row, body in zip(rows, original, strict=True):
            saved = s[s[row].right]
            self.assertIsInstance(saved, Closure)
            self.assertEqual(saved.value, body)
            for key in keys:
                self.assertIs(s.lookup(saved.env, key), LINKED)
        self.assertEqual(len(s.issued), count)
        self.assertEqual(self.result(r"=[f = \[x] missing] f(.arg)"), "missing")

    def test_lambda_is_private_to_the_machine(self):
        state = inject(r"\[x,y] x")
        s = state.s
        raw = s.close(state.c, state.e)
        fn = run(state)
        partial = run(inject("f(.first)", s, bindings={"f": fn}))
        self.assertIs(type(s[raw]), Closure)
        for ref in (fn, partial):
            self.assertIsInstance(s[ref], Closure)
            self.assertIsInstance(s[ref], Lambda)
            self.assertEqual(run(State(ref, NIL, s)), ref)
        for ref in (raw, fn, partial):
            kind, (head, _) = s.shape(ref)
            self.assertEqual(kind, b".fork")
            self.assertEqual(display(s, head), ".lambda")

    def test_only_entered_lambdas_validate_the_header(self):
        bad = "[.lambda, ~, [[.bad]], ~[[.*], .ok]]"
        with self.assertRaisesRegex(Abort, "expected an identifier"):
            self.result(f"=[f = {bad}] .unused")
        self.assertEqual(self.result(r"(\[x] .unused)(" + bad + ")"), ".unused")
        self.assertEqual(self.result(r"(\[~[h,t]] ?[.fork] h)(" + bad + ")"), ".lambda")
        self.assertEqual(self.result(r"=[f = \[x] " + bad + "] .unused"), ".unused")

    def test_duplicate_declaration_identity_aborts_at_lambda_tree_evaluation(self):
        for header, patterns in (("[[i],[j]]", "[.*,.*]"), ("[[i,j]]", "[.fork]")):
            with self.subTest(header=header):
                prefix = "=[i = unique({x}), j = i] "
                tree = f"[.lambda, ~, {header}, ~[{patterns},i]]"
                with self.assertRaisesRegex(Abort, "duplicate declaration identity"):
                    self.result(prefix + tree)
                self.assertEqual(self.result(prefix + r"(\[v] .ok)(" + tree + ")"), ".ok")

    def test_independent_declarations_can_share_spelling(self):
        source = """=[i = unique({x}), j = unique({x}),
                      f = [.lambda, ~, [[i],[j]], ~[[.*,.*],~[i,j]]],
                      p = f(.a)] p(.b)"""
        self.assertEqual(self.result(source), "~[.a, .b]")

    def test_partial_reuse_and_all_rows(self):
        source = r"""(\[x, ~[l,r]]
            ?[.*, .fork] ~[x,r]
            ?[.*, .leaf] x
            ?[.*, .fruit] l)(.first)"""
        state = inject(source)
        s = state.s
        partial = run(state)
        private, header, *rows = s.fields(s[partial].value)
        a, b = s.items(header)
        x, = s.items(a)
        _, r = s.items(b)
        arg, = s.items(s.progress[private])
        for row in rows:
            env = s[s[row].right].env
            self.assertEqual(lookup(s, env, s.identity(x, NIL)), arg)
            self.assertIs(lookup(s, env, s.identity(r, NIL)), LINKED)
        for operand, expected in (("~", ".first"), (".ok", ".ok"),
                                  ("~[.a,.b]", "~[.first, .b]"), ("~", ".first")):
            call = inject(f"p({operand})", s, bindings={"p": partial})
            self.assertEqual(display(s, run(call)), expected)

    def test_rebuild_partial_with_copied_row(self):
        for row in ("row", "copy(row)", "~[patterns,body]"):
            with self.subTest(row=row):
                source = r"""=[
                    head = \[~[h,t]] ?[.fork] h, tail = \[~[h,t]] ?[.fork] t,
                    copy = \[~[h,t]] ?[.fork] ~[h,t],
                    f = \[x,y] ~[x,y], p = f(.a),
                    t1 = tail(p), progress = head(t1), t2 = tail(t1), header = head(t2),
                    rows = tail(t2), row = head(rows),
                    patterns = head(row), body = tail(row),
                    r = ROW, g = [.lambda,progress,header,r],
                    b = g(.b), c = g(.c), d = p(.d)
                ] ~[b,~[c,d]]""".replace("ROW", row)
                self.assertEqual(self.result(source), "~[~[.a, .b], ~[~[.a, .c], ~[.a, .d]]]")

    def test_copied_partial_row_does_not_capture_operand(self):
        source = r"""=[
            head = \[~[h,t]] ?[.fork] h, tail = \[~[h,t]] ?[.fork] t,
            copy = \[~[h,t]] ?[.fork] ~[h,t],
            f = \[x,y] ~[x,y],
            t1 = tail(f), t2 = tail(t1), header = head(t2),
            rest = tail(header), slot = head(rest), id = head(slot),
            p = f(id), a = tail(p), progress = head(a),
            b = tail(a), rows = tail(b), row = head(rows),
            r = copy(row), g = [.lambda,progress,header,r]
        ] g(.ok)"""
        self.assertEqual(self.result(source), "~[y, .ok]")

    def test_copied_rows_keep_progress_for_final_triage(self):
        source = r"""=[
            head = \[~[h,t]] ?[.fork] h, tail = \[~[h,t]] ?[.fork] t,
            copy = \[~[h,t]] ?[.fork] ~[h,t],
            f = \[~[l,r],x,y] ?[.leaf,.*,.*] ~[x,y] ?[.fork,.*,.*] ~[r,~[x,y]],
            a = f(ARG), p = a(.a), t1 = tail(p), progress = head(t1),
            t2 = tail(t1), header = head(t2), rows = tail(t2), row = head(rows),
            rest = tail(rows), other = head(rest), one = copy(row), two = copy(other),
            g = [.lambda,progress,header,one,two]
        ] g(.b)"""
        for arg, expected in (("~", "~[.a, .b]"), ("~[.l,.r]", "~[.r, ~[.a, .b]]")):
            self.assertEqual(self.result(source.replace("ARG", arg)), expected)

    def test_partial_progress_is_opaque_to_triage(self):
        source = r"""=[
            head = \[~[h,t]] ?[.fork] h, tail = \[~[h,t]] ?[.fork] t,
            f = \[x,y] x, p = f(.secret), t = tail(p), progress = head(t),
            probe = \[~[h,t]] ?[.fork] .exposed ?[.fruit] .private
        ] probe(progress)"""
        self.assertEqual(self.result(source), ".private")

    def test_extracting_partial_body_exposes_a_hole(self):
        state = inject(r"=[y = .outer] (\[x,y] y)(.a)")
        s = state.s
        value = run(state)
        _, _, row = s.fields(s[value].value)
        live = s[s[row].right]
        key = s.identity(live.value, live.env)
        self.assertIs(s.lookup(live.env, key), LINKED)
        # Walk the partial lambda list down to its case pair using projection.
        for _ in range(3):
            _, (_, value) = shape(s, value)
        _, (arm, _) = shape(s, value)
        _, (_, body) = shape(s, arm)
        self.assertEqual(shape(s, body)[0], b".fork")
        ref, env = inspect(s, body, NIL)
        self.assertEqual(s.identity(ref, env), key)
        self.assertIs(s.lookup(env, key), HOLE)
        self.assertEqual(display(s, run(State(body, NIL, s))), "y")
        self.assertIs(s.lookup(live.env, key), LINKED)

    def test_first_matching_row(self):
        self.assertEqual(self.result(r"(\[x] ?[.*] .first ?[.leaf] .second)(~)"), ".first")

    def test_written_and_supplied_headers(self):
        inline = r"=[build = \[p] [.lambda, ~, [[p]], ~[[.*], p]], f = build(.bogus)] f(.ok)"
        supplied = r"""=[build = \[p] =[h = [[p]]] [.lambda, ~, h, ~[[.*], p]],
                         f = build(.bogus)] f(.ok)"""
        for expr in (inline, supplied):
            with self.subTest(expr=expr), self.assertRaisesRegex(Abort, "expected an identifier"):
                self.result(expr)

    def test_inline_binder_declaration_resolves_its_value(self):
        with self.assertRaisesRegex(Abort, "expected an identifier"):
            self.result("=[p = .bogus] [.binder, [~[p, .ok]], p]")

    def test_returned_row_relinks_at_evaluation(self):
        # The second slot is declared but unsupplied in the original call.
        expr = r"""=[
            head = \[~[h,t]] h, tail = \[~[h,t]] t,
            make = \[~[l,r]] ?[.leaf] ~[[.fork],r],
            t1 = tail(make), t2 = tail(t1), header = head(t2),
            row = make(~), f = [.lambda, ~, header, row]
        ] f(~[.left,.right])"""
        self.assertEqual(self.result(expr), ".right")

    def test_whole_subtree_keeps_values_relinks_holes_and_preserves_free_ids(self):
        expr = r"""=[
            head = \[~[h,t]] ?[.fork] h, tail = \[~[h,t]] ?[.fork] t,
            make = \[~[l,r]] ?[.fruit] ~[[.fork],~[l,~[r,z]]],
            t1 = tail(make), t2 = tail(t1), header = head(t2),
            row = make(.old), f = [.lambda, ~, header, row],
            first = f(~[.ignored,.one]), second = f(~[.ignored,.two])
        ] ~[first,second]"""
        self.assertEqual(self.result(expr), "~[~[.old, ~[.one, z]], ~[.old, ~[.two, z]]]")

    def test_rebuilt_open_row_can_still_link(self):
        expr = r"""=[
            copy = \[~[h,t]] ?[.fork] ~[h,t],
            row = copy(~[[.*],x]),
            f = [.lambda, ~, [[x]], row]
        ] f(.new)"""
        self.assertEqual(self.result(expr), ".new")

    def test_rebuilt_row_links_holes_inside_a_pair(self):
        expr = r"""=[
            copy = \[~[h,t]] ?[.fork] ~[h,t],
            row = copy(~[[.*],~[x,y]]),
            f = [.lambda, ~, [[x]], row]
        ] f(.new)"""
        self.assertEqual(self.result(expr), "~[.new, y]")

    def test_reassembled_identifier_is_a_hole(self):
        expr = r"""=[copy = \[~[h,t]] ?[.fork] ~[h,t]]
                   (\[~[l,r]] ?[.leaf] copy(r))(~)"""
        self.assertEqual(self.result(expr), "r")

    def test_two_splices_keep_the_entire_prefix(self):
        expr = """=[end = [~[out, ~[a,b]]], rest = ~[~[b,.two],end]]
                  [.binder, ~[~[a,.one],rest], out]"""
        self.assertEqual(self.result(expr), "~[.one, .two]")

    def test_splice_only_fills_holes_in_saved_clauses(self):
        expr = """=[k = x, a = .old, saved = [~[r, ~[k,a]]],
                    cs = ~[~[k,.new],saved]] [.binder, cs,r]"""
        self.assertEqual(self.result(expr), "~[.new, .old]")

    def test_returning_a_function_does_not_capture_the_callers_parameters(self):
        expr = r"""=[
            f = \[x] x,
            head = \[~[h,t]] h, tail = \[~[h,t]] t,
            t1 = tail(f), t2 = tail(t1), header = head(t2),
            g = [.lambda, ~, header, ~[[.*],f]],
            returned = g(.first)
        ] returned(.second)"""
        self.assertEqual(self.result(expr), ".second")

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

    def test_authored_identity_and_shadowing(self):
        state = inject(r"\[x] ~[x,\[x] x]")
        s = state.s
        _, header, row = s.fields(state.c)
        outer = next(s.items(next(s.items(header))))
        pair = s[s[row].right]
        _, inner_header, inner_row = s.fields(pair.right)
        inner = next(s.items(next(s.items(inner_header))))
        self.assertEqual(pair.left, outer)
        self.assertEqual(s[inner_row].right, inner)
        self.assertNotEqual(outer, inner)
        self.assertEqual(self.result("=[x = .first, x = ~[x,.second]] x"), "~[.first, .second]")

    def test_free_identity_is_local_to_one_parse(self):
        state = inject("~[x,x]")
        pair = state.s[state.c]
        self.assertEqual(pair.left, pair.right)
        self.assertNotEqual(pair.left, inject("x", state.s).c)

    def test_unique_is_fresh_per_call(self):
        state = inject("unique({имя})")
        s = state.s
        first, second = run(state), run(state)
        self.assertEqual(display(s, first), "имя")
        self.assertNotEqual(first, second)
        self.assertNotEqual(first, run(inject("имя", s)))
        self.assertEqual(self.result(r"=[unique = \[x] x] unique(.ok)"), ".ok")
        self.assertEqual(self.result("=[u = unique, n = {x}] u(n)"), "x")
        for value in ("~", "~[.a,.b]", "~{ff}", "missing"):
            with self.subTest(value=value), self.assertRaises(Abort):
                self.result(f"unique({value})")

    def test_unique_generated_lambda_and_binder(self):
        expr = """=[i = unique({x}), j = unique({x}), h = [[i]],
                    f = [.lambda, ~, h, ~[[.*], ~[i,~[j,x]]]]] f(.ok)"""
        self.assertEqual(self.result(expr), "~[.ok, ~[x, x]]")
        expr = """=[i = unique({x}), j = unique({x}), cs = [~[i,.ok]]]
                  [.binder, cs, ~[i,j]]"""
        self.assertEqual(self.result(expr), "~[.ok, x]")

    def test_supplied_row_keeps_its_issued_identifiers(self):
        expr = r"""=[build = \[h,c] [.lambda, ~, h, c], i = unique({x}), j = unique({x}),
                     p = build([[i]]), f = p(~[[.*], ~[i,j]])] f(.ok)"""
        self.assertEqual(self.result(expr), "~[.ok, x]")

    def test_unique_accepts_tag_spelling(self):
        self.assertEqual(self.result("unique({.id})"), ".id")

    def test_recursive_call_forwards_the_same_parameter(self):
        expr = r"""=[f = \[self,flag,x]
                         ?[.*, .fruit, .*] =[g = self(self), h = g(~)] h(x)
                         ?[.*, .leaf, .*] x,
                     start = f(f), go = start(.again)] go(.ok)"""
        self.assertEqual(self.result(expr), ".ok")

    def test_reconstruct_identifier_through_triage(self):
        expr = r"""=[i = unique({x}), copy = \[~[tag,fields]] ?[.fork] ~[tag,fields],
                     j = copy(i), h = [[j]], f = [.lambda, ~, h, ~[[.*], i]]] f(.ok)"""
        self.assertEqual(self.result(expr), ".ok")

    def test_rebuild_from_private_field_and_reject_renaming(self):
        prefix = r"""=[i = unique({x}), head = \[~[h,t]] h, tail = \[~[h,t]] t,
                      fields = tail(i), rest = tail(fields), key = head(rest),
                      cs = [~[i,.ok]]] [.binder, cs, """
        self.assertEqual(self.result(prefix + "[.id,{x},key]]"), ".ok")
        with self.assertRaisesRegex(Abort, "invalid identifier"):
            self.result(prefix + "[.id,{y},key]]")

    def test_unique_is_only_issued_when_called(self):
        state = inject(r"=[f = \[x] unique(x)] f")
        count = len(state.s.issued)
        run(state)
        self.assertEqual(len(state.s.issued), count)
        expr = r"""=[x = .outer, make = \[n] unique(n), i = make({x}), j = make({x}),
                     h = [[i]], f = [.lambda, ~, h, ~[[.*], ~[x,~[i,j]]]]] f(.ok)"""
        self.assertEqual(self.result(expr), "~[.outer, ~[.ok, x]]")

    def test_linked_identifier_exposes_its_complete_tree(self):
        expr = r"""(\[~[l,r]] ?[.leaf]
                   (\[~[tag,fields]] ?[.fork] [~[tag,fields]])(r))(~)"""
        state = inject(expr)
        s = state.s
        callee, _ = s.application(state.c)
        _, header, _ = s.fields(callee)
        _, original = s.items(next(s.items(header)))
        # Projecting r keeps its private identity even outside the declaration.
        _, (copy, _) = shape(s, run(state))
        self.assertEqual(s.identity(copy, NIL), s.identity(original, NIL))

    def test_fabricated_identifier_cannot_resolve(self):
        for expr in (r"(\[x] [.id,{x}])(.secret)", "[.id,{x},{fake}]"):
            with self.subTest(expr=expr), self.assertRaisesRegex(Abort, "invalid identifier"):
                self.result(expr)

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
        indirect = r"""=[kind = .id, i = unique({tail}), get = \[~[t,f]] f,
                         fields = get(i), cs = [~[i, [~, [[x]], ~[[.*],x]]]]]
                       [.binder, cs, ~[.lambda, ~[kind, fields]](.ok)]"""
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
        expr = "=[tag = .binder] [tag, [~[a, .ok], ~[x, a]], x]"
        self.assertEqual(self.result(expr), ".ok")
        with self.assertRaisesRegex(Abort, "expected an identifier"):
            self.result("=[tag = .binder] [tag, [~[tag, .other], ~[x, .ok]], x]")

    def test_dynamic_identifier_tag_and_spine(self):
        expr = r"""=[kind = .id, i = unique({x}), get = \[~[t,f]] f,
                    fields = get(i), cs = [~[i, .ok]]] [.binder, cs, ~[kind, fields]]"""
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
