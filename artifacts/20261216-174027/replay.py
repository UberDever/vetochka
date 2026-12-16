"""Run python3 -B replay.py [--full] in this directory. Uses a temporary copy of Uniform."""
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261215-105944"))
import check

TERM = "[.binder,~[f,[.lambda,[p],~[.*,[.binder,~[y,.b],p]]]],[.$,f,~[y,.z]]]"


def trace(u, s):
    states = []
    answer = u.run(u.inject(TERM, s), states.append)
    start, prepare, call, bind, fruit, result = states
    clause, application = s.fields(start.c)
    f, tree = s[clause].left, s[clause].right
    param, row = s.fields(tree)
    p, body = s[param].left, s[row].right
    local, last = s.fields(body)
    y, literal = s[local].left, s[local].right
    pair = s.fields(application)[1]
    assert p == last and y == s[pair].left
    assert [st.c for st in states] == [start.c, tree, application, body, literal, p]
    assert [st.k for st in states] == [
        (), (s.close(start.c, 0),), (), (), (s.close(body, bind.e),), ()]
    assert start.e == prepare.e == 0 and fruit.e == bind.e
    assert s[call.e].left == s[bind.e].left == 0 and s[result.e].left == bind.e
    fn = s.lookup(call.e, s.identity(f, 0))
    assert isinstance(s[fn], u.Lambda)
    original = s.lookup(bind.e, s.identity(p, 0))
    assert s[original] == u.Closure(pair, call.e)
    assert s[answer].value == pair
    outer = s[s[answer].env]
    assert outer.right == 0 and s[outer.left] == u.Fork(call.e, s[result.e].right)
    assert s._top == 0
    before, after = (u.display(s, v).replace(" ", "") for v in (original, answer))
    assert (before, after) == ("~[y,.z]", "~[.b,.z]")
    print(type(s).__name__, "six steps, K depths", [len(t.k) for t in states],
          "original", before, "result", after)


def paths(u, s):
    x = s.issue(b"x")
    key = s.identity(x, 0)

    def scope(value):
        return s.local(0, [(key, s.close(s.put(value), 0))])

    e1, e2, e3 = map(scope, (b".a", b".b", b".c"))
    pair = s.put(u.Fork(s.close(x, e3), x))
    value = s.close(pair, e2)
    assert s.inspect(value, e1) == (pair, e2)
    _, children = s.shape(s.close(value, e1))
    assert [s[s.inspect(v, 0)[0]] for v in children] == [b".c", b".b"]

    # A supplied case keeps its pattern's site and its body's separate site.
    name = s.issue(b"pattern")
    site = s.local(e2, [(s.identity(name, 0), s.close(s.put(b".fruit"), 0))])
    row = s.close(s.put(u.Fork(name, s.close(x, e3))), site)
    tree = s.record(b".lambda", s.seq(s.issue(b"p")), row)
    app = s.record(b".$", tree, s.put(b".arg"))
    assert u.display(s, u.run(u.State(app, e1, s))) == ".c"
    print(type(s).__name__, "fork children .c and .b, supplied case .c")


def later_binding(u, s):
    x, p = s.issue(b"x"), s.issue(b"p")
    ix, ip = s.identity(x, 0), s.identity(p, 0)
    saved = s.close(s.put(u.Fork(x, s.put(b".z"))), 0)
    e1 = s.local(0, [(ix, s.close(s.put(b".old"), 0))])
    e2 = s.local(e1, [(ip, saved)])
    e3 = s.local(e2, [(ix, s.close(s.put(b".new"), 0))])

    def read(value, env):
        return u.display(s, u.run(u.State(value, env, s))).replace(" ", "")

    assert read(x, e3) == ".old"
    assert read(p, e3) == "~[.new,.z]"
    assert read(p, e2) == "~[x,.z]"
    print(type(s).__name__, "direct .old, carried .new, original hole")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as work:
        uniform = check.setup(Path(work))[3]
        check.apply(uniform, HERE / "direct.patch")
        sys.path.insert(0, str(uniform))
        import unary
        for cls in (unary.Store, unary.PackedStore):
            trace(unary, cls())
            paths(unary, cls())
            later_binding(unary, cls())
        if "--full" in sys.argv:
            check.run(uniform, "-m", "unittest")
            check.run(uniform, "triage.py")
            check.run(uniform, "replay.py")
