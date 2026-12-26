"""Run python3 -B holes.py to check the lowered example and controls."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261225-123818"))
from triage import Prepared, cons
from cesk import NIL, Lambda


def check(boxed):
    m = Prepared("--trace" in sys.argv)
    p, x, c, f = [m.issue(bytes([z])) for z in b"pxcf"]
    key = m.identity(x, 0)
    def bind(pair, body):
        return cons([b".binder", cons([0]), pair, body])
    lam = cons([b".lambda", cons([0]), p, x])
    call = cons([b".$", f, b".arg"])
    term = bind((p, cons([x])), bind((c, (x, p if boxed else b".old")),
                bind(c, bind((f, lam), call))))
    state = term, 0, ()
    for _ in range(8):
        state = m.step(*state)
    op, site, stack = state
    assert op == call and not stack
    fn = m.lookup(m.identity(f, 0), site, [])
    assert isinstance(fn, Lambda)
    _, hdr, (template, _) = m.fields(*m.S[fn])
    body, base = m.S[template]
    assert m.params(hdr) == [key] and body == x
    saved = m.lookup(key, site, [])
    assert m.lookup(key, base, []) == saved
    if boxed:
        # Inspect the body in its template context, without splitting it.
        pair, env = m.read(body, base, "result")
        assert pair == cons([x]) and m.lookup(key, env, []) == NIL
    for arg in (b".arg", b".other"):
        v = m.step(cons([b".$", f, arg]), site)
        result, env = m.read(v, 0)
        if boxed:
            left, right = m.parts(result, env)
            assert m.read(*left)[0] == arg and m.read(*right)[0] == 0
            assert m.S[saved] == (cons([x]), 0)
            assert m.lookup(key, 0, []) is None
            print("x bound to [x]:", [arg])
        else:
            assert result == b".old"
            print("x bound to .old:", result)


check(True)
check(False)
