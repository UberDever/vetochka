"""Run python3 -B same.py [--trace]. The checkpoint uses [.intrinsic,.unique]."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261225-123818"))
from triage import Prepared, cons
from cesk import Machine


class Probe(Prepared):
    def apply(self, f, a, K):
        if self.tag(*f) == b".intrinsic":
            return Machine.apply(self, f, a, K)
        return super().apply(f, a, K)


m = Probe("--trace" in sys.argv)
k, c, f = [m.issue(bytes([z])) for z in b"kcf"]

def bind(pair, body):
    return cons([b".binder", cons([0]), pair, body])

unique = cons([b".$", cons([b".intrinsic", b".unique"]), b"x"])
lam = cons([b".lambda", cons([0]), k, k])
call = cons([b".$", f, b".arg"])
term = bind((k, unique), bind((c, (k, cons([k]))), bind(c, bind((f, lam), call))))
v = m.run(term)
root, site = m.read(v, 0)
left, right = m.parts(root, site)
assert m.read(*left)[0] == b".arg" and m.read(*right)[0] == 0
print("[.arg]")
