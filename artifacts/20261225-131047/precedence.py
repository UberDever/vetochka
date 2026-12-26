"""One whole parameter. Compare three policies in the previous probe's subset."""
from pathlib import Path
import runpy

# Load the probe without its top-level demo loop.
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    prev = runpy.run_path(str(Path(__file__).parents[1] / "20261225-130104/link.py"))
Probe, cons = prev["Probe"], prev["cons"]


class Shadow(Probe):
    def apply(self, f, a, K):
        g, G = self.read(*f)
        _, header, (body, site) = self.fields(g, G)
        key, = self.params(header)
        operand = self.close(*a)
        # For this flat, inline body only, put the argument first in lookup
        # order. The operand retains its original site. No global mutation.
        layers = []
        while site:
            site, block = self.S[site]
            layers.append(block)
        call = self.extend(0, {key: operand})
        for block in reversed(layers):
            call = self.extend(call, block)
        return self.result(self.close(body, call), 0, K)


def test(mode, order, body_kind, use_x=False):
    m = Shadow(False) if mode == "shadow" else Probe(mode == "early")
    p, x, f, g, c = [m.issue(bytes([z])) for z in b"pxfgc"]
    def bind(clause, body):
        return cons([b".binder", cons([0]), clause, body])
    body = {"x": x, "literal": b".old", "pair": (x, b".old")}[body_kind]
    lam = cons([b".lambda", cons([0]), p, body])
    term = bind((g, f), cons([b".$", g, x if use_x else b".arg"]))
    if order == "before":
        term = bind(c, bind((f, lam), term))
    else:
        term = bind((f, lam), bind(c, term))
    term = bind((p, cons([x])), bind((c, (x, b".old")), term))
    t, E = m.read(m.run(term), 0)
    if body_kind == "pair":
        return tuple(m.read(*part)[0] for part in m.parts(t, E))
    return t


for order in ("before", "after"):
    for mode in ("early", "late", "shadow"):
        expected = b".arg" if mode == "shadow" or (mode == "early" and order == "after") else b".old"
        assert test(mode, order, "x") == expected
        assert test(mode, order, "literal") == b".old"
        assert test(mode, order, "pair") == (expected, b".old")
        assert test(mode, order, "x", use_x=True) == b".old"
        print(order, mode, expected)
