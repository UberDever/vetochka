"""Bounded differential check and reproducible store counts. See check.py."""
import sys

from probes import HERE, TRACE, ref, variants
from cesk import HOLE, LINKED
from layers import CALL
from cells import Closure, Fork, NIL


class Worlds:
    """Build matching small scopes directly, including collisions omitted by source tests."""
    actions = ("alias", "pair", "local", "zero", "call", "missing", "split", "capture", "extract")

    def __init__(self, store):
        s = self.s = store
        self.x, self.y = s.issue(b"x"), s.issue(b"y")
        self.i, self.j = s.identity(self.x, 0), s.identity(self.y, 0)
        self.alias = s.close(self.y, 0)
        self.pair = s.close(s.put(Fork(self.y, s.put(b".z"))), 0)
        self.a, self.b = s.close(s.put(b".a"), 0), s.close(s.put(b".b"), 0)

    def push(self, parent, op):
        s, i, j = self.s, self.i, self.j
        if op == "extract":
            return s[s.extract(NIL, parent)].env
        if op == "capture":
            slots = [(i, s.close(self.y, parent))]
        else:
            slots = {
                "alias": [(i, self.alias)],
                "pair": [(i, self.pair)],
                "local": [(j, self.a)],
                "zero": [(j, NIL)],
                "call": [(j, self.b)],
                "missing": [(j, LINKED)],
                "split": [(i, self.b), (j, LINKED)],
            }[op]
        call = op in ("call", "missing", "split")
        if hasattr(s, "layer"):
            return s.layer(parent, CALL, slots) if call else s.local(parent, slots)
        entries = [s.record(b".extend", s.close(0, parent))]
        if call:
            entries += [s.record(b".declare", key) for key, _ in slots]
        entries += [s.record(b".bind", key, v) for key, v in slots if v is not LINKED]
        return s.seq(*entries)

    def observe(self, env):
        s = self.s
        for key, occurrence in ((self.i, self.x), (self.j, self.y)):
            hit = s.lookup(env, key)
            yield hit if hit in (HOLE, LINKED) else "value"
            for mode in ({}, {"focused": True}, {"splice": True}):
                try:
                    v, e = s.inspect(occurrence, env, **mode)
                    yield ref.display(s, v, e)
                except ref.Abort as error:
                    yield str(error)


def compare(depth):
    stores = {name: Worlds(cls()) for name, _, cls in variants(False) if name != "late"}
    a, b, c = stores["original"], stores["compact"], stores["uniform"]
    differences = []

    def visit(left, right, uniform, path):
        old, new = tuple(a.observe(left)), tuple(b.observe(right))
        assert old == new, (path, old, new)
        if tuple(c.observe(uniform)) != old:
            differences.append(path)
        count = 1
        if len(path) < depth:
            for op in a.actions:
                count += visit(a.push(left, op), b.push(right, op), c.push(uniform, op),
                               path + (op,))
        return count

    total = visit(NIL, NIL, NIL, ())
    assert ("pair", "local") in differences
    for world in (a, b):
        missing = world.push(NIL, "missing")
        project = lambda e: world.push(e, "extract")
        bind = lambda e: world.push(e, "local")
        assert world.s.lookup(project(bind(missing)), world.j) is HOLE
        assert world.s.lookup(project(bind(project(missing))), world.j) == world.a
    print(f"{total} histories agree on lookup, focus, inspection and clause insertion")
    print(f"Uniform differs on {len(differences)} histories. Shortest: {min(differences, key=len)}")


def check_trace(s, states, answer):
    assert [len(st.k) for st in states] == [0, 1, 2, 1, 1, 0, 1, 0, 0]
    t = states[0].c
    clause, b = s.fields(t)
    a = s[clause].right
    l, _ = s.fields(a)
    m = s[s.fields(l)[1]].right
    r = s[s.fields(m)[1]].right
    p, _ = s.fields(b)
    cx, cy = states[3].c, states[7].c
    ex, ep, ey = s[cx].env, states[5].e, s[cy].env
    assert [st.c for st in states] == [t, a, l, cx, m, b, p, cy, r]
    assert [st.e for st in states] == [0, 0, 0, 0, ex, ep, ep, ex, ey]
    pt, pa, pb = Closure(t, 0), Closure(a, 0), Closure(b, ep)
    assert [[s[v] for v in st.k] for st in states] == [
        [], [pt], [pa, pt], [pt], [pt], [], [pb], [], []]
    assert ref.display(s, answer) == "~[.a, .b]"


def measure(src, packed, trace=False):
    expected = None
    for name, vm, cls in variants(packed):
        class Count(cls):
            reads = 0

            def __getitem__(self, ref):
                self.reads += 1
                return super().__getitem__(ref)

        s = Count()
        st = vm.inject(src, s)
        size = lambda: s.end - 4 if packed else len(s.cells) - 1
        start = size()
        before = len(s.cells)
        states = []
        s.reads = 0
        answer = vm.run(st, states.append)
        total, allocated, reads = size(), len(s.cells) - before, s.reads
        if trace:
            check_trace(s, states, answer)
        got = (vm.display(s, answer), len(states), max(len(t.k) for t in states))
        if expected is None:
            expected = got
        assert got == expected, (name, got, expected)
        print(f"{name:10} {total:6} {total-start:6} {allocated:6} {reads:8} {got[1]:5} {got[2]:3}")


if __name__ == "__main__":
    compare(int(sys.argv[2]))
    print("Nine-step trace, packed bytes")
    print("machine     total    run  cells    reads steps   K")
    measure(TRACE, True, trace=True)
    print("Same trace, ordinary cells")
    measure(TRACE, False, trace=True)
    print("Recursive client, ordinary cells")
    measure((HERE.parent / "20261214-083124/reflection/arithmetic.vf").read_text(), False)
