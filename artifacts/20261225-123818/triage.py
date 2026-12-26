"""A lowered, single-body test with a triage selector. Run python3 -B triage.py."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261225-121949"))
from replay import Unary, Direct, ProtectAll, Abort, cons


class WithTriage:
    def apply(self, f, a, K):
        callee = self.read(*f)
        if self.tag(*callee) == b".triage":
            _, meta, leaf, fork, fruit = self.spine(*callee)
            assert meta[0] == cons([0])
            root, site = self.read(*a)
            branch = leaf if root == 0 else fruit if isinstance(root, bytes) else fork
            u, base, keys = self.call_site(*self.read(*branch))
            if len(keys) == 2 and branch is fork:
                args = [self.extract(self.close(*part)) for part in self.parts(root, site)]
            elif len(keys) == 1:
                args = [self.close(*a)]
            else:
                raise Abort("unsupported branch in probe")
        else:
            u, base, keys = self.call_site(*callee)
            if len(keys) != 1:
                raise Abort("bare split")
            args = [self.close(*a)]
        return self.result(self.save(u, self.extend(base, dict(zip(keys, args)))), 0, K)


class Prepared(WithTriage, Unary): pass
class Deferred(WithTriage, Direct): pass
class Protected(WithTriage, ProtectAll): pass


def run(cls, split=True, identity=False, bare=False):
    m = cls()
    p, x, f, h, g, q, u, l, r, a, b, t = map(lambda i: m.issue(bytes([i])), b"pxfhgqulrabt")
    def record(tag, *args): return cons([tag, cons([0]), *args])
    def bind(i, v, body): return record(b".binder", (i, v), body)
    def fn(header, body): return record(b".lambda", header, body)
    def call(op, arg): return cons([b".$", op, arg])

    selector = fn((l, r), l)
    if not bare:
        selector = record(b".triage", fn(cons([a]), 0), selector, fn(cons([b]), 0))
    code = fn(cons([u]), p)
    if identity:
        code = call(fn(cons([t]), t), code)
    term = bind(q, call(g, 0), call(h, q))
    term = bind(g, call(h, cons([f])) if split else f, term)
    term = bind(f, code, term)
    term = record(b".binder", p, term)
    term = bind(p, (x, b".a"), term)
    term = bind(h, selector, term)
    v = m.run(term)
    result, site = m.read(*m.S[v])
    if result == b".a":
        return ".a"
    assert result == x and m.lookup(m.identity(x, site), site, []) is None
    return "hole"


if __name__ == "__main__":
    for cls in [Prepared, Deferred, Protected]:
        row = [run(cls, split, identity) for identity in (False, True) for split in (False, True)]
        print(cls.__name__, row)
        assert row == [".a", "hole" if cls is Deferred else ".a",
                       ".a", ".a" if cls is Protected else "hole"]
        try:
            run(cls, bare=True)
        except Abort as e:
            assert str(e) == "bare split"
        else:
            raise AssertionError("bare split accepted")
