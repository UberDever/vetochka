"""One supplied whole parameter and an inline body. Run python3 -B link.py."""
from pathlib import Path
import sys
import inspect
import textwrap

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261225-123818"))
from triage import Deferred, cons
import cesk

# Use the same reader for all comparisons, with ordinary propagation for lambdas.
s = textwrap.dedent(inspect.getsource(cesk.Machine.read))
guard = ' and tag != b".lambda"'
skip = '            if marked and use == "result":\n                continue\n'
assert s.count(guard) == s.count(skip) == 1
ns = {}
exec(s.replace(guard, '').replace(skip, ''), vars(cesk), ns)


class Probe(Deferred):
    read = ns["read"]

    def __init__(self, early):
        super().__init__()
        self.early = early
        self.links = {}

    def step(self, t, E=0, K=()):
        if self.early and self.tag(t, E) == b".lambda":
            # Remember the declaration site, without changing the environment
            # of the header or reading the body. The tree is an ordinary fork.
            _, meta, hdr, body = self.spine(t, E)
            if meta[0] == cons([0]):
                key, = self.params(hdr)
                token = str(len(self.links)).encode()
                self.links[token] = (key, E)
                t = cons([b".lambda", cons([token]), hdr[0], body[0]])
            return self.deliver(self.close(t, E), K)
        return super().step(t, E, K)

    def apply(self, f, a, K):
        if not self.early:
            return super().apply(f, a, K)
        g, G = self.read(*f)
        _, meta, _, (body, site) = self.spine(g, G)
        key, base = self.links[meta[0][0]]
        # Materialize the link at its original position, only for this call.
        later = []
        while site != base:
            site, block = self.S[site]
            later.append(block)
        call = self.extend(base, {key: self.close(*a)})
        for block in reversed(later):
            call = self.extend(call, block)
        return self.result(self.close(body, call), 0, K)


def run(early, pair, before=False, arg=b".arg"):
    m = Probe(early)
    p, x, f, g, y, c = [m.issue(bytes([z])) for z in b"pxfgyc"]
    def bind(clause, body):
        return cons([b".binder", cons([0]), clause, body])
    lam = cons([b".lambda", cons([0]), p, (x, y) if pair else x])
    term = bind((g, f), cons([b".$", g, arg]))
    if pair:
        term = bind(c, term)
    if before:
        term = bind(p, bind((f, lam), term))
    else:
        term = bind((f, lam), bind(p, term))
    if pair:
        term = bind((c, (y, b".free")), term)
    term = bind((p, cons([x])), term)
    t, E = m.read(m.run(term), 0)
    if pair:
        return tuple(m.read(*part)[0] for part in m.parts(t, E))
    return t


for before in (False, True):
    for early in (False, True):
        for arg in (b".arg", b".other"):
            x = arg if early and not before else 0
            scalar = run(early, False, before, arg)
            pair = run(early, True, before, arg)
            assert scalar == x and pair == (x, b".free")
            print("binder first" if before else "lambda first", "link early" if early else "link late", arg, scalar, pair)
