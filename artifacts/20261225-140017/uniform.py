"""Run python3 -B uniform.py. Use --trace to inspect the saved sites."""
from pathlib import Path
import sys
import inspect
import textwrap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261225-123818"))
from triage import Prepared, Deferred, cons
import cesk

# Carry on field reads too. Compare preserving and removing the separate raw lambda exception.
src = textwrap.dedent(inspect.getsource(cesk.Machine.read))
guard = ' and tag != b".lambda"'
assert src.count(guard) == 1
def reader(carry):
    uses = 'use in ("clause", "result")'
    assert src.count(uses) == 1
    s = src.replace(uses, 'use in ("field", "clause", "result")')
    ns = {}
    exec(s.replace(guard, "") if carry else s, vars(cesk), ns)
    return ns["read"]

def run(base, carry, case):
    class Probe(base):
        read = reader(carry)

        def apply(self, f, a, K):
            if self.tag(*f) == b".intrinsic":
                return cesk.Machine.apply(self, f, a, K)
            return super().apply(f, a, K)

    m = Probe("--trace" in sys.argv)
    k, c, f, g = [m.issue(bytes([z])) for z in b"kcfg"]
    def bind(pair, body):
        return cons([b".binder", cons([0]), pair, body])
    def call(op):
        return cons([b".$", op, b".arg"])
    unique = cons([b".$", cons([b".intrinsic", b".unique"]), b"x"])
    lam = cons([b".lambda", cons([0]), k if case == "original" else cons([k]), k])
    if case == "original":
        term = bind((c, (k, cons([k]))), bind(c, bind((f, lam), call(f))))
    else:
        body = call(f) if case == "direct" else bind((g, f), call(g))
        term = bind((c, (k, b".late")), bind((f, lam), bind(c, body)))
    try:
        v = m.run(bind((k, unique), term))
    except cesk.Abort as e:
        return str(e)
    root, site = m.read(v, 0)
    if case == "original":
        left, right = m.parts(root, site)
        assert m.read(*left)[0] == b".arg" and m.read(*right)[0] == 0
        return "[.arg]"
    return m.show(root)

for case in ("original", "direct", "via g"):
    for carry in (False, True):
        pair = [run(base, carry, case) for base in (Prepared, Deferred)]
        print(case, "carry", carry, pair)
        expected = ["[.arg]" if case == "original" else ".arg"] * 2
        if case != "original" and carry:
            expected[1] = "expected identifier"
        assert pair == expected
