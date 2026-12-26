"""Run python3 -B capture.py. Input is lowered v0 with one shared issued x."""
import inspect
from pathlib import Path
import sys
import textwrap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261225-123818"))
from triage import Prepared, Deferred, cons
import cesk


def variant(base, allow_carry):
    # Work in a subclass. Preserve real bindings across extraction in both modes.
    source = textwrap.dedent(inspect.getsource(cesk.Machine.read))
    skip = '            if marked and use == "result":\n                continue\n'
    guard = ' and tag != b".lambda"'
    assert source.count(skip) == source.count(guard) == 1
    source = source.replace(skip, "")
    if allow_carry:
        source = source.replace(guard, "")
    ns = {}
    exec(source, vars(cesk), ns)
    return type("Variant", (base,), {"read": ns["read"]})


def run(base, order, allow_carry=False):
    m = variant(base, allow_carry)("--trace" in sys.argv)
    x, p, f, g = [m.issue(bytes([c])) for c in b"xpfg"]
    def bind(clause, body):
        return cons([b".binder", cons([0]), clause, body])
    def call(name):
        return cons([b".$", name, b".arg"])
    lam = cons([b".lambda", cons([0]), p, x])
    if order == "before":
        inner = bind(p, bind((f, lam), call(f)))
    elif order == "after":
        inner = bind((f, lam), bind(p, call(f)))
    else:
        inner = bind((f, lam), bind(p, bind((g, f), call(g))))
    term = bind((p, cons([x])), inner)
    v = m.run(term)
    result, _ = m.read(*m.S[v])
    return m.show(result)


for allow in (False, True):
    for order in ["before", "after", "after via g"]:
        pair = [run(cls, order, allow) for cls in (Prepared, Deferred)]
        print("carry into lambda:", allow, order, *pair)
        expected = ["~", "~"] if order == "before" else [".arg", ".arg"]
        if allow and order == "after via g":
            expected[1] = "~"
        assert pair == expected
