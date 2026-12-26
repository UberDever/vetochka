"""Run python3 -B replay.py, optionally with --trace. See README.md for scope."""
import sys
from cesk import Machine, Closure, Lambda, NIL, cons, Abort

# First check the checkpoint as written, with its one wildcard row.
class Delay:
    def step(self, t, E=0, K=()):
        if type(t) is not Closure and self.tag(t, E) == b".lambda":
            return self.deliver(self.close(t, E), K)
        return super().step(t, E, K)


class Late(Delay, Machine):
    pass


# Second check: one body, no case rows. Only the valid calls used in
# the witness are needed. Keep the checkpoint's lookup, carry, extraction,
# saved sites, binder and return. Strip the inert [~] metadata on field read.
class Unary(Machine):
    def fields(self, t, E=0):
        tree, site = self.open(t, E)
        if self.tag(tree, site) not in (b".lambda", b".binder"):
            return super().fields(t, E)
        tag, meta, a, b = self.spine(tree, site)
        assert meta[0] == cons([0])
        return tag[0], a, b

    def params(self, hdr):
        l, r = self.parts(*self.read(*hdr))
        i = self.identity(*self.read(*l))
        right, site = self.read(*r)
        if not right:
            return [i]
        j = self.identity(right, site)
        if i == j:
            raise Abort("duplicate parameter")
        return [i, j]

    def evaluate(self, t, E):
        _, hdr, body = self.fields(t, E)
        ids = self.params(hdr)
        u, site = self.open(*body)
        reserved = self.extend(site, dict.fromkeys(ids, NIL))
        template = self.save(u, reserved)
        return self.save(cons([b".lambda", cons([0]), hdr[0], template]), E, Lambda)

    def call_site(self, g, G):
        fn = g if isinstance(g, Lambda) else self.evaluate(g, G)
        _, _, (template, _) = self.fields(*self.S[fn])
        u, reserve = self.S[template]
        site, slots = self.S[reserve]
        return u, site, list(slots)

    def apply(self, f, a, K):
        u, site, ids = self.call_site(*self.read(*f))
        arg = self.close(*a)
        if len(ids) == 1:
            args = [arg]
        else:
            children = self.parts(*self.read(arg, 0))
            args = [self.extract(self.close(*child)) for child in children]
        return self.result(self.save(u, self.extend(site, dict(zip(ids, args)))), 0, K)


class Direct(Delay, Unary):
    def call_site(self, g, G):
        _, hdr, body = self.fields(g, G)
        u, site = self.open(*body)
        return u, site, self.params(hdr)  # no template, no reservations


class ProtectAll(Direct):
    def extract(self, v):
        if self.tag(*self.S[v]) == b".lambda":
            return v
        return super().extract(v)


def program(m, split, returned):
    # Build lowered terms with issued identifiers. No private fields are copied.
    x, p, f, h, g, q, u, l, r, t, c = [m.issue(bytes([i])) for i in b"xpfhgqulrtc"]
    def record(tag, a, b):
        if isinstance(m, Unary):
            return cons([tag, cons([0]), a, b])
        return cons([tag, a, b])
    def fn(param, body):
        return record(b".lambda", param, body if isinstance(m, Unary) else (b".*", body))
    def call(callee, arg):
        return cons([b".$", callee, arg])
    def bind(name, value, body):
        return record(b".binder", (name, value), body)

    code = fn(cons([u]), p)
    rhs = call(fn(cons([t]), t), code) if returned else code
    term = bind(q, call(g, 0), call(h, q))
    term = bind(g, call(h, cons([f])) if split else f, term)
    term = bind(h, fn((l, r), l), term)
    term = bind(f, rhs, term)
    term = record(b".binder", c, term)
    term = bind(c, (x, b".a"), term)
    term = bind(p, cons([x]), term)
    return term, x


def test(cls, split, returned, trace=False):
    m = cls(trace)
    term, x = program(m, split, returned)
    v = m.run(term)
    result, site = m.read(*m.S[v])
    if result == b".a":
        return ".a"
    assert result == x and m.lookup(m.identity(x, site), site, []) is None
    return "hole"


if __name__ == "__main__":
    print("model      direct  split  returned-direct  returned-split")
    for cls in [Machine, Late, Unary, Direct, ProtectAll]:
        row = [test(cls, split, returned, "--trace" in sys.argv)
               for returned in (False, True) for split in (False, True)]
        print(f"{cls.__name__:10}", *row)
        split_evaluated = "hole" if cls in (Late, Direct) else ".a"
        split_returned = ".a" if cls is ProtectAll else "hole"
        assert row == [".a", split_evaluated, ".a", split_returned]

    # The checkpoint's own source reader issues the same free x in both data
    # positions, while the binder receives its declaration pair through c.
    src = """[.binder,~(p,[x]),
             [.binder,~(c,~(x,.a)),
             [.binder,c,
             [.binder,~(f,[.lambda,[u],~(.*,p)]),
             [.binder,~(h,[.lambda,~(l,r),~(.*,l)]),
             [.binder,~(g,[.$,h,[f]]),
             [.binder,~(q,[.$,g,~]),[.$,h,q]]]]]]]]"""
    for cls in [Machine, Late]:
        m = cls()
        v = m.run(src)
        assert m.show(m.S[v][0]) == (".a" if cls is Machine else "x")
    print("Checkpoint source reader: .a vs x")

    # Separately test when malformed dynamically supplied parameters fail.
    for cls in [Machine, Late, Unary, Direct]:
        m = cls()
        meta = [cons([0])] if isinstance(m, Unary) else []
        body = 0 if meta else (b".*", 0)
        bad = cons([b".lambda", *meta, cons([b".bad"]), body])
        term = cons([b".binder", *meta, (m.issue(b"f"), bad), b".ok"])
        try:
            v = m.run(term)
        except Abort as e:
            assert cls in (Machine, Unary) and str(e) == "expected identifier"
        else:
            assert cls in (Late, Direct) and m.S[v][0] == b".ok"
    print("Unused malformed lambda: abort vs .ok")
