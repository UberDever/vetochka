"""Run python3 -B holes.py [--trace]. The checkpoint uses [.intrinsic,.unique]."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261225-123818"))
from triage import Prepared, cons
from cesk import NIL, Lambda, Machine


class Probe(Prepared):
    def apply(self, f, a, K):
        if self.tag(*f) == b".intrinsic":
            return Machine.apply(self, f, a, K)
        return super().apply(f, a, K)


def check(boxed, distinct=False):
    m = Probe("--trace" in sys.argv)
    k, p, c, f = [m.issue(bytes([z])) for z in b"kpcf"]
    def bind(pair, body):
        return cons([b".binder", cons([0]), pair, body])
    unique = cons([b".$", cons([b".intrinsic", b".unique"]), b"x"])
    header = m.issue(b"q") if distinct else p
    lam = cons([b".lambda", cons([0]), header, k])
    call = cons([b".$", f, b".arg"])
    term = bind((c, (k, p if boxed else b".old")), bind(c, bind((f, lam), call)))
    # Control: a second call with identical spelling supplies the header only.
    if distinct:
        j = m.issue(b"j")
        term = bind((j, unique), bind((header, cons([j])), term))
    term = bind((p, cons([k])), term)
    state = bind((k, unique), term), 0, ()
    for _ in range(15):
        if state[0] == call:
            break
        state = m.step(*state)
    op, site, stack = state
    assert op == call and not stack
    assert list(m.names.values()).count("x") == 1 + distinct
    key = m.identity(*m.S[m.lookup(m.identity(k, 0), site, [])])
    fn = m.lookup(m.identity(f, 0), site, [])
    assert isinstance(fn, Lambda)
    _, hdr, (template, _) = m.fields(*m.S[fn])
    body, base = m.S[template]
    param, = m.params(hdr)
    assert (param != key) == distinct and body == k
    saved = m.lookup(key, site, [])
    assert m.lookup(key, base, []) == saved
    if boxed:
        original, origin = m.S[saved]
        pair, env = m.read(body, base, "result")
        assert pair == original and m.lookup(param, env, []) == NIL
    for arg in (b".arg", b".other"):
        v = m.step(cons([b".$", f, arg]), site)
        result, env = m.read(v, 0)
        if boxed:
            left, right = m.parts(result, env)
            value, field_site = m.read(*left)
            if distinct:
                assert m.identity(value, field_site) == key and m.lookup(key, field_site, []) is None
            else:
                assert value == arg
            assert m.read(*right)[0] == 0
            assert m.lookup(param, origin, []) is None
            assert m.identity(*m.read(original[0], origin)) == key
            print("list", "distinct [hole]" if distinct else f"shared [{arg.decode()}]")
        else:
            assert result == b".old"
            print("atom", result)


check(True)
check(False)
check(True, distinct=True)
