"""Run python3 -B -m unittest here. Each example uses a fresh store."""
from pathlib import Path
from runpy import run_path
import unittest

from machine import Abort, Cells, Closure, Fork, Lambda, Machine, PackedStore, parse


class MachineTests(unittest.TestCase):
    store = Cells

    def setUp(self):
        self.s = self.store()
        self.m = Machine(self.s)
        self.steps = []

    def run_term(self, source):
        self.steps.clear()
        return self.m.run(self.m.parse(source), trace=self.steps.append)

    def advance(self, saved, tag):
        self.assertIs(type(self.s[saved]), Closure)
        self.assertEqual(self.m.fields(saved)[0], tag)
        return self.m.run(saved, trace=self.steps.append)

    def fruit(self, result):
        return self.s[self.m.read(result, 0)[0]]

    def test_fork_and_leaf_call(self):
        self.assertEqual(parse("~(x, y)")[1][0][0], "nyad")
        self.assertEqual(parse("(~)(x, y)")[1][0][0], "call")
        self.assertEqual(self.m.parse("~(.a, ~)"), self.m.parse("[.a]"))

    def test_inline_binder_resolves_rhs_before_declaring(self):
        m, s = self.m, self.s
        t = m.parse("[.binder,~[x,.outer],[.binder,~[x,x],x]]")
        _, (first, _), (inner, _) = m.fields(t)
        _, (second, _), (body, _) = m.fields(inner)
        self.assertNotEqual(s[first].left, s[second].left)
        self.assertEqual(s[second], Fork(body, s[first].left))
        self.assertEqual(self.fruit(m.run(t)), b".outer")
        self.assertEqual(self.fruit(self.run_term(
            "[.binder,~[x,.outer],[.binder,~[x,.inner],x]]")), b".inner")

    def test_inline_parameters_are_local_to_all_bodies(self):
        for header, operand, name, want in (("[x]", ".in", "x", b".in"),
                                           ("~[x,y]", "~[.l,.r]", "y", b".r")):
            with self.subTest(header=header):
                fn = f"[.lambda,.source-id,{{f}},.term,{header},~[.leaf,{name}],~[.*,{name}]]"
                expr = f"[.binder,~[{name},.outer],[.$,{fn},{operand}]]"
                self.assertEqual(self.fruit(self.run_term(expr)), want)
        term = "[.binder,~[x,.fruit],[.$,[.lambda,[x],~[x,x]],.inner]]"
        self.assertEqual(self.fruit(self.run_term(term)), b".inner")

    def test_expanded_lists_declare_the_same_way(self):
        binder = "[.binder,~(x,.outer),~(.binder,[~(x,.in),x])]"
        call = "[.binder,~(x,.outer),[.$,~(.lambda,~([x],[~(.*,x)])),.in]]"
        for term in (binder, call):
            with self.subTest(term=term):
                self.assertEqual(self.fruit(self.run_term(term)), b".in")

    def test_supplied_declarations_read_their_saved_names(self):
        for body in ("[.binder,~[c,[x]],[.lambda,c,~[.*,x]]]",
                     "[.binder,~[c,~[x,.value]],[.binder,c,x]]"):
            with self.subTest(body=body), self.assertRaises(Abort):
                self.run_term(f"[.binder,~[x,.outer],{body}]")

    def test_supplied_header_can_bind_a_generated_identity(self):
        fresh = "[.$,[.intrinsic,.unique],{x}]"
        for header, operand, want in (("[k]", ".a", b".a"),
                                      ("~(l,k)", "~(.a,.b)", b".b")):
            with self.subTest(header=header):
                fn = "[.lambda,c,~(.*,q)]"
                expr = (f"[.binder,~(k,{fresh}),[.binder,~(q,k),"
                        f"[.binder,~(c,{header}),[.$,{fn},{operand}]]]]")
                self.assertEqual(self.fruit(self.run_term(expr)), want)

    def test_inline_k_cannot_bind_the_identity_held_by_outer_k(self):
        prefix = "[.binder,~(k,[.$,[.intrinsic,.unique],{x}]),[.binder,~(q,k),"
        for body in ("[.binder,~(k,.inner),q]", "[.$,[.lambda,[k],~(.*,q)],.inner]"):
            with self.subTest(body=body):
                result = self.run_term(prefix + body + "]]")
                key, = self.m.slots(self.s[self.steps[2][1]].right).values()
                self.assertEqual(result, key)

    def test_fields(self):
        m, s = self.m, self.s
        tree = m.parse("[.$,[.lambda,[x],~[.*,x]],.a]")
        _, fn, arg = s.items(tree)
        _, header, row = s.items(fn)
        self.assertEqual(m.fields(tree, 0), (b".$", (fn, 0), (arg, 0)))
        self.assertEqual(m.fields(fn, 0), (b".lambda", (header, 0), (row, 0)))
        self.assertNotIn(Closure(arg, 0), s.refs)

    def test_fields_cross_a_tail_without_reading_the_operand(self):
        m, s = self.m, self.s
        op, end, x = (s.issue(name) for name in (b"op", b"tail", b"x"))
        site = m.extend(0, [(m.identity(x, 0), m.undefined)])
        outer = m.extend(0, [(m.identity(op, 0), m.close(s.put(b".$"), 0)),
                             (m.identity(end, 0), m.close(s.seq(x), site))])
        fn = m.parse("[.lambda,[a],~[.*,.safe]]")
        tree = s.put(Fork(op, s.put(Fork(fn, end))))
        self.assertEqual(m.fields(tree, outer), (b".$", (fn, outer), (x, site)))
        with self.assertRaisesRegex(Abort, "undefined x"):
            m.step(tree, outer, ())

    def test_metadata_values_and_list_children_stay_unread(self):
        body = "[.lambda,.source-id,r,.term,[x],~[.*,x]]"
        result = self.run_term(f"[.$,[.lambda,~[l,r],~[.fruit,{body}]],.b]")
        self.assertIsInstance(self.s[self.advance(result, b".lambda")], Lambda)
        for arg in ("[r]", "[r,.a]", "[r,.a,.b]"):
            body = f"[.$,[.lambda,[x],~[.*,.safe]],{arg}]"
            term = f"[.$,[.lambda,~[l,r],~[.fruit,{body}]],.b]"
            self.assertEqual(self.fruit(self.advance(self.run_term(term), b".$")), b".safe")

    def test_reading_an_undefined_tag_or_declaration_aborts(self):
        m, s = self.m, self.s
        x = s.issue(b"x")
        env = m.extend(0, [(m.identity(x, 0), m.undefined)])
        tree = s.seq(x, s.put(b".a"), s.put(b".b"))
        with self.assertRaisesRegex(Abort, "undefined x"):
            m.fields(tree, env)
        with self.assertRaisesRegex(Abort, "undefined x"):
            m.run(s.record(b".binder", s.put(Fork(x, 0)), 0), env)
        with self.assertRaisesRegex(Abort, "undefined x"):
            m.run(s.record(b".$", x, 0), env)

    def test_computed_lambda_fields_remain_at_their_sites(self):
        m, s = self.m, self.s
        tag, key, end, header, pat, x, tail = (
            s.issue(name) for name in (b"tag", b"key", b"end", b"h", b"pat", b"x", b"tail"))

        def env(*entries):
            return m.extend(0, [(m.identity(i, 0), m.close(v, 0)) for i, v in entries])

        inside = env((key, s.put(b".source-id")), (end, s.put(b".term")),
                     (header, s.seq(x)), (pat, s.put(b".fruit")))
        meta = (key, s.put(b"source"), end)
        row = s.put(Fork(pat, x))
        suffix = m.close(s.seq(*meta, header, row), inside)
        outer = env((tag, s.put(b".lambda")), (tail, suffix),
                    (header, 0), (pat, s.put(b".leaf")))
        tree = s.put(Fork(tag, tail))
        self.assertEqual(m.fields(tree, outer), (b".lambda", (header, inside), (row, inside)))
        fn = m.run(tree, outer)
        self.assertEqual(s[fn].env, outer)
        rebuilt = s[s[fn].value]
        self.assertEqual(rebuilt.left, tag)
        saved = s[rebuilt.right]
        self.assertEqual(saved.env, inside)
        *prefix, case = s.items(saved.value)
        self.assertEqual(prefix, [*meta, header])
        self.assertEqual(s[case].left, pat)
        self.assertEqual(s[s[case].right].value, x)
        for arg in (b".first", b".second"):
            self.assertEqual(self.fruit(m.run(s.record(b".$", fn, s.put(arg)))), arg)
        self.assertEqual(m.lookup(m.identity(x, 0), s[s[case].right].env)[0], m.nil)

    def test_computed_identity(self):
        m, s = self.m, self.s
        fresh = "[.$,[.intrinsic,.unique],{x}]"
        a, b = self.run_term(fresh), self.run_term(fresh)
        self.assertNotEqual(m.identity(*m.read(a, 0)), m.identity(*m.read(b, 0)))
        self.assertEqual(s[a].env, 0)
        term = ("[.binder,~[kind,.id],[.binder,~[i," + fresh + "],"
                "[.binder,~[tail,[.$,[.lambda,~[l,r],~[.fork,r]],i]],"
                "[.binder,~(c,~(i,.ok)),[.binder,c,~(kind,tail)]]]]]")
        self.assertEqual(self.fruit(self.run_term(term)), b".ok")

    def test_fields_reject_bad_inputs(self):
        for tree in ("~", ".x", "[.id,{x}]", "[.$,f]", "[.$,f,.a,.b]",
                     "[.$,.source-id,.p,.term,f,.a]", "[.lambda,[x]]",
                     "[.binder,~[x,.a]]", "[.intrinsic,.unique,.extra]"):
            with self.subTest(tree=tree), self.assertRaises(Abort):
                self.m.fields(self.m.parse(tree))

    def test_abort(self):
        for tree in ("[.id,{x},{fake}]", "[.lambda,[~],~[.*,.unused]]",
                     "[.lambda,~[x,x],~[.*,.unused]]", "[.lambda,[x],~[.fork,x]]",
                     "[.lambda,[x],~[.*,x],~[.bad,x]]", "[.$,missing,~]",
                     "[.$,[.lambda,[x],~[.leaf,x]],.a]", "[.$,f,[.$,g,.a]]",
                     "[.$,[.lambda,[x],~[.*,x]],[.binder,~[a,.a],a]]",
                     "[.$,[.intrinsic,.unique],~{ff}]"):
            with self.subTest(tree=tree), self.assertRaises(Abort):
                self.run_term(tree)

    def test_binder_uses_supplied_clause_then_resumes_in_its_own_environment(self):
        source = ("[.binder,~(y,[.$,[.intrinsic,.unique],{y}]),"
                  "[.binder,~(c,~(x,y)),[.binder,~(d,~(y,.ok)),[.binder,d,[.binder,c,x]]]]]")
        self.assertEqual(self.fruit(self.run_term(source)), b".ok")

    def test_only_a_clause_carries_marked_values(self):
        m, s = self.m, self.s
        p, x, y = (s.issue(name) for name in (b"p", b"x", b"y"))
        ip, ix, iy = (m.identity(i, 0) for i in (p, x, y))
        pair = s.put(Fork(x, y))
        base = m.extend(0, [(ip, m.close(pair, 0))])
        value = m.close(s.put(b".y"), 0)
        inner = m.extend(base, [(ix, m.nil), (iy, value)])
        env = m.extend(inner, [])
        self.assertEqual(m.read(p, env, "field"), (pair, 0))
        self.assertEqual(m.read(p, env, "result"), (pair, 0))
        self.assertEqual(m.read(p, env, "clause"), (pair, m.extend(0, [(iy, value)])))

    def test_closure_over_code_is_an_operand(self):
        m, s = self.m, self.s
        code = m.close(m.parse("[.$,[.lambda,[x],~[.*,x]],.ok]"), 0)
        fn = m.parse("[.lambda,[t],~[.*,t]]")
        self.assertEqual(m.run(s.record(b".$", fn, code)), code)
        self.assertEqual(self.fruit(m.run(code)), b".ok")

    def test_substitution_returns_the_binder_tree(self):
        call = "[.$,[.lambda,~(c,t),~(.fork,[.binder,c,t])],~(~(x,.ok),[x])]"
        first = "[.lambda,~(l,r),~(.fork,l)]"
        result = self.run_term(call)
        self.assertEqual(self.m.fields(result)[0], b".binder")
        self.assertEqual(len(self.steps), 1)
        inspect = f"[.binder,~(p,{call}),[.$,{first},p]]"
        self.assertEqual(self.fruit(self.run_term(inspect)), b".binder")
        self.assertEqual([len(k) for _, _, k in self.steps], [0, 1, 0])
        advance = f"[.binder,~(p,{call}),[.binder,~(q,p),[.$,{first},q]]]"
        self.assertEqual(self.fruit(self.run_term(advance)), b".ok")
        self.assertEqual([len(k) for _, _, k in self.steps], [0, 1, 0, 1, 2, 1, 0])

    def test_each_binding_advances_one_saved_call(self):
        # The third call needs the argument from the first call's environment.
        last = "[.$,[.lambda,[b],~(.*,x)],~]"
        middle = f"[.$,[.lambda,[a],~(.*,{last})],~]"
        start = f"[.$,[.lambda,[x],~(.*,{middle})],.ok]"
        for body in ("p", "[.binder,~(q,p),q]"):
            result = self.run_term(f"[.binder,~(p,{start}),{body}]")
            self.assertEqual(self.m.fields(result)[0], b".$")
        term = f"[.binder,~(p,{start}),[.binder,~(q,p),[.binder,~(r,q),r]]]"
        self.assertEqual(self.fruit(self.run_term(term)), b".ok")

    def test_saved_application_requires_a_request(self):
        # Extraction returns a call which the first binder stores, as is.
        call = "[.$,[.lambda,~(h,t),~(.fork,h)],[[.$,[.lambda,[x],~(.*,x)],.ok]]]"
        result = self.run_term(f"[.binder,~(p,{call}),p]")
        self.assertEqual(self.m.fields(result)[0], b".$")
        self.assertEqual(self.fruit(self.run_term(
            f"[.binder,~(p,{call}),[.binder,~(q,p),q]]")), b".ok")

    def test_returning_a_lambda_tree_does_not_prepare_its_header(self):
        source = "[.$,[.lambda,[p],~(.*,[.lambda,[x],~(.bad,x)])],~]"
        tree = self.run_term(source)
        self.assertIs(type(self.s[tree]), Closure)
        self.assertEqual(self.m.fields(tree)[0], b".lambda")
        with self.assertRaisesRegex(Abort, "pattern"):
            self.run_term(f"[.binder,~(p,{source}),[.binder,~(q,p),q]]")

    def test_main_trace(self):
        m, s = self.m, self.s
        # This machine-level fixture deliberately shares one y across the two sites.
        f, p, y = (s.issue(name) for name in (b"f", b"p", b"y"))
        body = s.record(b".binder", s.put(Fork(y, s.put(b".b"))), p)
        fn = s.record(b".lambda", s.seq(p), s.put(Fork(s.put(b".*"), body)))
        app = s.record(b".$", f, s.put(Fork(y, s.put(b".z"))))
        term = s.record(b".binder", s.put(Fork(f, fn)), app)
        saved = m.run(term, trace=self.steps.append)
        self.assertEqual(s[saved].value, body)
        result = self.advance(saved, b".binder")
        (t, _, _), (tree, _, _), (a, e2, _), install, (b, e3, _), _, (p, e4, _) = self.steps
        self.assertEqual(install, (saved, 0, ()))
        self.assertEqual([k for _, _, k in self.steps],
                         [(), (m.close(t, 0),), (), (), (), (saved,), ()])
        _, (header, _), (case, _) = m.fields(tree, 0)
        self.assertEqual((s[header].left, s[case].right), (p, b))
        _, (f, _), (pair, _) = m.fields(a, e2)
        fn, _ = m.read(f, e2)
        self.assertIsInstance(s[fn], Lambda)
        original, _ = m.lookup(m.identity(p, e3), e3)
        self.assertEqual(s[original], Closure(pair, e2))
        self.assertEqual(s[result].value, pair)
        self.assertEqual(s[s[result].env], Fork(e2, s[e4].right))
        y = s[pair].left
        self.assertEqual(m.read(y, e2)[0], y)
        self.assertEqual(s[m.read(y, s[result].env)[0]], b".b")

    def test_1_shape_before_wildcard(self):
        for rows, expected in (("~[.*,.safe],~[.fruit,.other]", b".safe"),
                               ("~[.fruit,.other],~[.*,.safe]", b".other")):
            def term(arg):
                return f"[.$,[.lambda,~[l,r],~[.fruit,[.$,[.lambda,[x],{rows}],{arg}]]],.b]"
            saved = self.run_term(term("r"))
            with self.assertRaisesRegex(Abort, "undefined r"):
                self.advance(saved, b".$")
            self.assertEqual(len(self.steps), 3)
            self.assertEqual(self.fruit(self.advance(self.run_term(term("l")), b".$")), expected)
            for operand in ("~[r,.safe]", "~[.safe,r]", "z", "~"):
                saved = self.run_term(term(operand))
                self.assertEqual(self.fruit(self.advance(saved, b".$")), b".safe")

    def test_2_missing_child(self):
        prefix = "[.binder,~[p,[.$,[.lambda,~[l,r],~[.leaf,~[.safe,r]]],~]],"
        def term(child):
            return prefix + f"[.$,[.lambda,~[a,b],~[.fork,{child}]],p]]"
        self.assertEqual(self.fruit(self.run_term(term("a"))), b".safe")
        with self.assertRaisesRegex(Abort, "undefined r"):
            self.run_term(term("b"))
        self.assertEqual(len(self.steps), 3)

    def test_3_returning_an_application(self):
        code = "[.$,[.lambda,[x],~[.*,x]],.ok]"
        result = self.run_term(f"[.$,[.lambda,~[h,t],~[.fork,h]],[{code}]]")
        self.assertEqual(len(self.steps), 1)
        self.assertEqual(self.fruit(self.advance(result, b".$")), b".ok")
        self.assertEqual(len(self.steps), 3)

    def test_4_definition_and_caller(self):
        term = ("[.binder,~[f,[.binder,~[x,.def],[.lambda,[p],~[.*,~[x,p]]]]],"
                "[.binder,~[x,.arg],[.$,f,x]]]")
        answer = self.run_term(term)
        pair, env = self.m.read(answer, 0)
        self.assertEqual([self.s[self.m.read(t, env)[0]]
                          for t in (self.s[pair].left, self.s[pair].right)], [b".def", b".arg"])
        self.assertEqual([len(k) for _, _, k in self.steps], [0, 1, 2, 1, 0, 1, 0])

    def test_5_free_x_keeps_its_identity(self):
        prefix = "[.binder,~[f,[.lambda,[p],~[.*,[.binder,~[x,.callee],p]]]],[.binder,~[q,x],"
        for tail, count in (("[.binder,~[x,.caller],[.$,f,q]]]]", 7), ("[.$,f,q]]]", 5)):
            with self.subTest(tail=tail):
                saved = self.run_term(prefix + tail)
                self.assertEqual(len(self.steps), count)
                result = self.advance(saved, b".binder")
                self.assertEqual(len(self.steps), count + 4)
                x, site, _ = self.steps[3]
                self.assertEqual(self.s[result], Closure(x, site))
                ix = self.m.identity(x, site)
                self.assertIsNone(self.m.lookup(ix, site)[0])

    def test_5_choose_the_declaration_with_unique(self):
        fresh = "[.$,[.intrinsic,.unique],{x}]"
        for side in ("caller", "callee"):
            with self.subTest(side=side):
                b = "[.binder,~(x,.callee),p]"
                v = "[.binder,~(x,.caller),[.$,f,q]]"
                if side == "caller":
                    v = "[.binder,~(c,~(k,.caller)),[.binder,c,[.$,f,q]]]"
                else:
                    b = "[.binder,~(c,~(k,.callee)),[.binder,c,p]]"
                expr = (f"[.binder,~(k,{fresh}),[.binder,~(f,[.lambda,[p],~(.*,{b})]),"
                        f"[.binder,~(q,k),{v}]]]")
                saved_body = self.run_term(expr)
                call_step = 11 if side == "caller" else 9
                self.assertEqual(len(self.steps), call_step)
                answer = self.advance(saved_body, b".binder")
                self.assertEqual(self.fruit(answer), b"." + side.encode())
                self.assertEqual(len(self.steps), 15)
                clause_step = 8 if side == "caller" else 12
                _, clause_env, _ = self.steps[clause_step - 1]
                binder, saved_env, _ = self.steps[clause_step]
                _, rhs_env, (saved,) = self.steps[clause_step + 1]
                self.assertEqual(self.s[saved], Closure(binder, saved_env))
                self.assertEqual(rhs_env, clause_env)
                body_env = self.steps[clause_step + 2][1]
                self.assertEqual(self.s[body_env].left, saved_env)
                q_value, = self.m.slots(self.s[self.steps[6][1]].right).values()
                ix = self.m.identity(*self.m.read(q_value, 0))
                caller = self.steps[call_step - 1][1]
                callee = self.steps[-1][1]
                self.assertEqual(self.m.lookup(ix, caller)[0], answer if side == "caller" else None)
                self.assertEqual(self.m.lookup(ix, callee)[0], answer if side == "callee" else None)

    def test_6_extraction(self):
        m, s = self.m, self.s
        fn = m.parse("[.lambda,~[h,t],~[.fork,[.binder,~[x,.new],t]]]")
        _, _, (row, _) = m.fields(fn)
        _, (clause, _), _ = m.fields(s[row].right)
        x = s[clause].left

        def split(slot):
            env = m.extend(0, [(m.identity(x, 0), slot)])
            case = s.put(Fork(s.put(b".*"), m.close(x, env)))
            saved = m.run(s.record(b".$", fn, case))
            return self.advance(saved, b".binder")

        self.assertEqual(self.fruit(split(m.nil)), b".new")
        with self.assertRaisesRegex(Abort, "undefined x"):
            split(m.undefined)
        self.assertEqual(self.fruit(split(m.close(s.put(b".old"), 0))), b".old")


class PackedTests(MachineTests):
    store = PackedStore


class StandaloneExamples(unittest.TestCase):
    def test_examples(self):
        demo = run_path(str(Path(__file__).resolve().parents[1] / "20261218-141148" / "cesk.py"))
        for number, expected in (("1", b".binder"), ("2", b".ok")):
            m = demo["Machine"]()
            answer = m.run(demo["EXAMPLES"][number])
            self.assertEqual(m.S[answer][0], expected)
        with self.assertRaisesRegex(demo["Abort"], "undefined r"):
            demo["Machine"]().run(demo["EXAMPLES"]["3"])


if __name__ == "__main__":
    unittest.main()
