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
    prepared_param, prepared_row = s.fields(s[fn].value, s[fn].env)
    assert prepared_param == param and s[prepared_row].left == s[row].left
    assert u.Closure(s[row].left, 0) not in s.refs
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


def lambda_fields(u, s):
    def bind(*entries):
        return s.local(0, [(s.identity(x, 0), s.close(v, 0)) for x, v in entries])

    def call(fn, arg):
        return u.display(s, u.run(u.State(s.record(b".$", fn, arg), 0, s)))

    tag, key, value, end, header, pat, p, tail = (
        s.issue(name) for name in (b"tag", b"key", b"value", b"end", b"h", b"pat", b"p", b"tail"))
    scope = bind((tag, s.put(b".lambda")), (key, s.put(b".source-id")),
                 (value, s.put(b"source")), (end, s.put(b".term")),
                 (header, s.seq(p)), (pat, s.put(b".fruit")))
    row = s.put(u.Fork(pat, p))
    other = s.put(u.Fork(s.put(b".*"), s.put(b".other")))
    fields = [tag, key, value, end, header, row, other]
    tree = s.seq(*fields)
    fn = u.run(u.State(tree, scope, s))
    assert s[fn].env == scope
    rebuilt = list(s.items(s[fn].value))
    assert rebuilt[:5] == fields[:5]
    for old, new in zip(fields[5:], rebuilt[5:]):
        assert s[new].left == s[old].left, "a local pattern acquired a closure"
        assert s[s[new].right].value == s[old].right
    assert call(fn, s.put(b".ok")) == ".ok" and call(fn, 0) == ".other"

    # A computed suffix owns the whole list from the metadata key onwards.
    # The outer bindings would invalidate the header and change the selected row.
    suffix = s.close(s.seq(*fields[1:]), scope)
    outer = bind((tag, s.put(b".lambda")), (tail, suffix),
                 (header, s.put(b".wrong")), (pat, s.put(b".leaf")))
    fn = u.run(u.State(s.put(u.Fork(tag, tail)), outer, s))
    assert s[fn].env == outer and s[s[fn].value].left == tag
    saved = s[s[s[fn].value].right]
    assert isinstance(saved, u.Closure) and saved.env == scope, "lost the suffix environment"
    assert list(s.items(saved.value))[:4] == fields[1:5]
    assert call(fn, s.put(b".ok")) == ".ok" and call(fn, 0) == ".other"
    # Structural inspection of the rebuilt tree must see the original metadata.
    _, rest = s.shape(fn)[1]
    for expected in (b".source-id", b"source", b".term"):
        field, rest = s.shape(rest)[1]
        assert s[s.inspect(field, 0)[0]] == expected
    # A closed body already supplying the parameter identity keeps that value.
    captured = bind((p, s.put(b".old")))
    case = s.put(u.Fork(s.put(b".*"), s.close(p, captured)))
    tree = s.record(b".lambda", s.seq(p), case)
    fn = u.run(u.State(tree, 0, s))
    assert call(fn, s.put(b".new")) == ".old"
    print(type(s).__name__, "shared environment, computed fields, captured tail and body")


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
        check.apply(uniform.parent, HERE / "direct.patch")
        sys.path.insert(0, str(uniform))
        import unary
        for cls in (unary.Store, unary.PackedStore):
            trace(unary, cls())
            paths(unary, cls())
            lambda_fields(unary, cls())
            later_binding(unary, cls())
        if "--full" in sys.argv:
            check.run(uniform, "-m", "unittest")
            check.run(uniform, "triage.py")
            check.run(uniform, "replay.py")
