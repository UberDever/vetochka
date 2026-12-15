"""Observations at the v0 interface and negative controls for smaller encodings."""
from pathlib import Path
import sys
import unittest

# check.py creates these siblings. The two-layer variants share a reader.
HERE = Path(sys.argv[1])
sys.path[:0] = ["extended", "original"]
from original import unary as ref
from compact import unary as slim
from extended import unary as ext
from cells import Fork
from cesk import HOLE, LINKED
from layers import CALL, Deferred, LOCAL, Uniform


def variants(packed):
    base = ref.PackedStore if packed else ref.Store
    store = slim.PackedStore if packed else slim.Store

    class Late(Deferred, store):
        pass

    class Both(Uniform, store):
        pass

    return [("original", ref, base), ("compact", slim, store), ("late", slim, Late),
            ("uniform", slim, Both)]


def execute(vm, store, src):
    st = vm.inject(src, store)
    result = vm.run(st)
    return vm.display(store, result).replace(" ", "")


def example(name):
    return (HERE / "examples" / (name + ".v0")).read_text()


TRACE = "[.binder,~[p,[.$,[.lambda,[x],~[.*,[.lambda,[y],~[.*,~[x,y]]]]],.a]],[.$,p,.b]]"
MISSING = "[.$,[.lambda,~[l,x],~[.leaf,x]],~]"
PROJECT = "[.binder,~[z,[.$,[.lambda,~[l,r],~[.leaf,~[.marker,r]]],~]],[.$,[.lambda,~[a,b],~[.fork,b]],z]]"
CALL_PAIR = "[.binder,~[p,~[y,.z]],[.$,[.lambda,[y],~[.*,p]],.b]]"
LET_PAIR = "[.binder,~[p,~[y,.z]],[.binder,~[y,.b],p]]"
U = "[.intrinsic,.under]"


class Probes(unittest.TestCase):
    def test_uniform_lookup_stack(self):
        # Step 8 of the machine trace. Reading the head of the pair also
        # looks up y. That nested read must leave the outer y block alone.
        for packed in (False, True):
            _, vm, cls = variants(packed)[-1]
            s = cls()
            src = "[.binder,~[f,[.lambda,[p],~[.*,[.binder,~[y,.b],p]]]],[.$,f,~[y,.z]]]"
            states = []
            answer = vm.run(vm.inject(src, s), states.append)
            self.assertEqual(len(states), 8)
            self.assertEqual(vm.display(s, answer), "~[.b, .z]")
            last = states[-1]
            self.assertEqual(last.k, ())
            pending = []
            saved = s.lookup(last.e, s.identity(last.c, last.e), pending)
            self.assertEqual(pending, [(s[last.e].right, False)])
            self.assertEqual(vm.display(s, saved), "~[y, .z]")
            self.assertEqual(s[answer].value, s[saved].value)
            view = s[s[answer].env].left
            self.assertEqual(s[view], Fork(s[saved].env, s[last.e].right))
            self.assertEqual(s._top, 0)

    def test_lookup_reuse_after_abort(self):
        for packed in (False, True):
            _, _, cls = variants(packed)[-1]
            s = cls()
            p, x = s.issue(b"p"), s.issue(b"x")
            ip, ix = s.identity(p, 0), s.identity(x, 0)
            linked = s.close(x, s.reserve(0, [ix]))
            env = s.local(0, [(ip, linked)])
            for _ in range(32):
                env = s.local(env, [(ix, 0)])
            with self.assertRaisesRegex(ref.Abort, "unbound identifier x"):
                s.inspect(p, env, focused=True)
            self.assertEqual(s._top, 0)
            self.assertEqual(s.inspect(x, 0, focused=True), (x, 0))
            slots = tuple(s._blocks)
            self.assertGreaterEqual(len(slots), 33)
            self.assertEqual(s.lookup(env, ip), linked)
            self.assertEqual(s.inspect(p, env), (x, s[linked].env))
            self.assertEqual(len(s._blocks), len(slots))
            for old, current in zip(slots, s._blocks):
                self.assertIs(old, current)
            self.assertEqual(s._top, 0)

    def test_alias_retry_order(self):
        for packed in (False, True):
            _, _, cls = variants(packed)[-1]
            s = cls()
            p, x = s.issue(b"p"), s.issue(b"x")
            ip, ix = s.identity(p, 0), s.identity(x, 0)
            env = s.local(0, [(ip, s.close(x, 0))])
            # The first block after p wins. Reference zero is a value.
            env = s.local(env, [(ix, 0)])
            env = s.local(env, [(ix, s.put(b".later"))])
            self.assertEqual(s.inspect(p, env, focused=True), (0, 0))
            self.assertEqual(s._top, 0)

    def test_intervening_blocks_across_extraction(self):
        for packed in (False, True):
            _, _, cls = variants(packed)[-1]
            s = cls()
            p, y = s.issue(b"p"), s.issue(b"y")
            ip, iy = s.identity(p, 0), s.identity(y, 0)
            pair = s.put(Fork(y, s.put(b".z")))
            old, new = s.close(s.put(b".old"), 0), s.close(s.put(b".new"), 0)
            env = s.local(0, [(ip, s.close(pair, 0))])
            env = s.local(env, [(iy, old)])
            env = s[s.extract(pair, env)].env
            env = s.local(env, [(iy, new)])
            # Only a supplied clause keeps the older, extracted binding.
            for mode, expected in (({"focused": True}, new), ({"splice": True}, old)):
                raw, site = s.inspect(p, env, **mode)
                self.assertEqual(raw, pair)
                self.assertEqual(s.lookup(site, iy), expected)
            self.assertEqual(s.inspect(p, env), (pair, 0))

    def check_cases(self, vm, cls, cases):
        for src, expected in cases:
            with self.subTest(machine=vm.__name__, store=cls.__name__, source=src):
                if expected.startswith("abort "):
                    with self.assertRaisesRegex(ref.Abort, expected[6:]):
                        execute(vm, cls(), src)
                else:
                    self.assertEqual(execute(vm, cls(), src), expected)

    def test_existing_forms(self):
        for packed in (False, True):
            for variant, vm, cls in variants(packed):
                self.check_cases(vm, cls, [
                    ("x", "x"),
                    (MISSING, "abort unbound identifier x"),
                    ("[.$,[.lambda,[x],~[.*,x]],~]", "~"),
                    ("[.$,[.lambda,~[l,r],~[.fruit,r]],.a]", "abort unbound identifier r"),
                    ("[.$,[.lambda,~[l,r],~[.leaf,[.$,[.lambda,~[a,b],~[.fork,.ok]],r]]],~]", ".ok"),
                    (PROJECT, "r"),
                    (CALL_PAIR, "~[.b,.z]"),
                    (LET_PAIR, "~[.b,.z]" if variant == "uniform" else "~[y,.z]"),
                    (CALL_PAIR.replace("~[y,.z]", "y"), ".b"),
                    (LET_PAIR.replace("~[y,.z]", "y"), ".b"),
                    (TRACE.replace(".a]", "y]"), "~[.b,.b]"),
                    (example("clause"), "~[.a,~[.a,.b]]"),
                    (example("function"), "~[~[.a,.b],x]"),
                ])

    def test_clauses_repeat_rhs(self):
        for _, vm, cls in variants(False):
            for shared in (False, True):
                rhs = "saved" if shared else "[.$,[.intrinsic,.unique],{k}]"
                src = ("[.binder,~[b,~[x," + rhs + "]],"
                       "[.binder,~[u,[.binder,b,x]],[.binder,~[v,[.binder,b,x]],~[u,v]]]]")
                if shared:
                    src = "[.binder,~[saved,[.$,[.intrinsic,.unique],{k}]]," + src + "]"
                s = cls()
                value = vm.run(vm.inject(src, s))
                left, right = s.shape(value)[1]
                identity = lambda v: s.identity(*s.inspect(v, 0))
                self.assertEqual(identity(left) == identity(right), shared)

    def test_private_before_call_and_public_after_extraction(self):
        for packed in (False, True):
            for variant, vm, cls in variants(packed):
                s = cls()
                f = vm.run(vm.inject("[.lambda,[x],~[.*,x]]", s))
                param, row = s.fields(s[f].value)
                key = s.identity(s[param].left, 0)
                body = s[row].right
                expected = HOLE if variant == "late" else LINKED
                self.assertIs(s.lookup(s[body].env, key), expected)
                public = s.shape(row)[1][1]
                self.assertIs(s.lookup(s[public].env, key), HOLE)
                for answer in (".a", ".b"):
                    app = s.record(b".$", f, s.put(answer.encode()))
                    refnum = vm.run(vm.State(app, 0, s))
                    self.assertEqual(vm.display(s, refnum), answer)
                    self.assertIs(s.lookup(s[public].env, key), HOLE)

    def test_negative_controls(self):
        class OnlyLocal(slim.Store):
            def layer(self, parent, mode, pairs):
                return super().layer(parent, LOCAL, pairs)

        class NoProjection(slim.Store):
            extract = slim.Store.close

        class DropMissing(slim.Store):
            def supply(self, prepared, keys, values):
                return self.layer(self[prepared].left, CALL, zip(keys, values))

        self.check_cases(slim, OnlyLocal, [(CALL_PAIR, "~[y,.z]")])
        self.check_cases(slim, NoProjection, [(PROJECT, "abort unbound identifier r")])
        self.check_cases(slim, DropMissing, [(MISSING, "x")])

    def test_shadow_is_not_extend(self):
        s = ref.Store()
        key = s.identity(s.issue(b"x"), 0)
        a, b = [s.close(s.put(tag), 0) for tag in (b".a", b".b")]
        parent = s.close(0, s.seq(s.record(b".bind", key, a)))
        for op, value in ((b".extend", a), (b".shadow", b)):
            env = s.seq(s.record(op, parent), s.record(b".bind", key, b))
            self.assertEqual(s.lookup(env, key), value)

    def test_experimental_environments(self):
        for cls in (ext.Store, ext.PackedStore):
            cases = [
                (example("under"), "~[.a,.a]"),
                (example("compose"), "~[.b,~[y,y]]"),
                ("[.$,U,~[~,x]]", "x"),
                ("[.binder,~[e,[~[x,.a]]],[.$,[.lambda,[p],~[.*,[.$,U,~[p,x]]]],e]]", ".a"),
                ("[.binder,~[e,[.binder,~[z,.old],[~[x,z]]]],[.binder,~[z,.new],[.$,U,~[e,~[x,z]]]]]",
                 "~[.old,.new]"),
                ("[.binder,~[f,[.lambda,[x],~[.*,x]]],[.$,U,~[[~[x,.a]],[.$,f,.b]]]]", ".b"),
                ("[.binder,~[e,[~[r,.a]]],[.$,[.lambda,~[l,r],~[.leaf,[.$,U,~[e,~[r,.z]]]]],~]]",
                 "~[r,.z]"),
                ("[.$,U,~[[~[x,~]],x]]", "~"),
                ("[.$,U,~[[~[x,.a],~[x,.b]],x]]", "abort duplicate environment"),
                ("[.$,U,~[[~[x,.a]],[.lambda,[x],~[.*,x]]]]", "abort expected an identifier"),
                ("[.binder,~[e,[~[r,.a]]],[.$,[.lambda,~[l,r],~[.leaf,[.$,U,~[e,r]]]],~]]",
                 "abort unbound identifier r"),
                ("[.binder,~[e,[~[x,.a]]],[.binder,~[x,.b],[.$,U,~[e,x]]]]", ".b"),
                ("[.binder,~[e,[~[x,.a]]],[.binder,~[f,[.$,U,~[e,[.lambda,[y],~[.*,~[x,y]]]]]],[.$,f,.b]]]",
                 "~[.a,.b]"),
                ("[.binder,~[e,[~[x,.a]]],[.binder,~[f,~[~[y,.b],e]],[.$,U,~[f,~[x,y]]]]]",
                 "~[.a,.b]"),
                ("[.binder,~[e,[~[x,.a]]],[.binder,~[f,[.lambda,[y],~[.*,x]]],"
                 "[.binder,~[g,[.$,U,~[e,f]]],[.$,g,.b]]]]", "x"),
            ]
            self.check_cases(ext, cls, [(src.replace("U", U), result) for src, result in cases])
            # Stored code stays inert. An explicitly selected application executes.
            s = cls()
            code = "[.$,[.lambda,[x],~[.*,x]],.ok]"
            expr = f"[.$,{U},~[[~[p,{code}]],p]]"
            refnum = ext.run(ext.inject(expr, s))
            self.assertEqual(s.tag(*s.inspect(refnum, 0)), b".$")
            self.assertEqual(ext.display(s, ext.run(ext.State(refnum, 0, s))), ".ok")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
