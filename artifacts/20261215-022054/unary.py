"""Unary v0. Use the existing parser, cells, lexical reads and state type."""
import argparse
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1] / "20261213-175805"
sys.path.insert(0, str(BASE))
try:
    import vf as reference
    from vf import display, syntax, trace
    from cells import APPLICATIONS, LAMBDA, CLOSURE, NIL, Abort, Lambda, Closure, Fork, kind
    from cesk import HOLE, State, Store
    from packed import PackedStore
finally:
    sys.path.pop(0)


def binder(s, tree, site):
    fields = s.fields(tree, site)
    if len(fields) != 2:
        raise Abort("expected one clause and a body")
    ref, env = s.structure(fields[0], site, splice=True)
    pair = s[ref]
    if not isinstance(pair, Fork):
        raise Abort("expected a clause pair")
    return pair, env, fields[1]


def position(s, header, site):
    keys = [s.declaration(i, e) for i, e in s.elements(header, site)]
    if len(keys) not in (1, 2):
        raise Abort("expected one name or a split parameter")
    if len(keys) == 2 and keys[0] == keys[1]:
        raise Abort("duplicate declaration identity")
    return keys


def evaluate(s, tree, site):
    head, fields = s.split(tree, site)
    if len(fields) < 2:
        raise Abort("missing parameter or case")
    header, *rows = fields
    keys = position(s, header, site)
    declarations = [s.record(b".declare", key) for key in keys]
    cases = []
    for row in rows:
        arm, env = s.inspect(row, site)
        pair = s[arm]
        if not isinstance(pair, Fork):
            raise Abort("expected a case pair")
        pat, _ = s.inspect(pair.left, env)
        if s[pat] not in (b".*", b".leaf", b".fruit", b".fork"):
            raise Abort("invalid shape")
        if s[pat] == b".fork" and len(keys) != 2:
            raise Abort(".fork requires a split parameter")
        body = pair.right
        # The reference kind lets us keep the body unread.
        if kind(body) == LAMBDA:
            parent = body
        elif kind(body) == CLOSURE or env != site:
            parent = s.extract(body, env)
            body = s[parent].value
        else:
            parent = s.close(tree, site)
        scope = s.seq(s.record(b".extend", parent), *declarations)
        saved = s.put(Closure(body, scope))
        cases.append(s.put(Fork(s.close(pair.left, env), saved)))
    return s.put(Lambda(s.seq(*head, header, *cases), site))


def apply(s, fn, operand, k):
    cell = s[fn]
    if not isinstance(cell, Lambda):
        raw, site = s.inspect(fn, NIL, follow=False)
        if s.tag(raw, site) != b".intrinsic":
            raise Abort("callee is not a lambda")
        fields = s.fields(raw, site)
        if len(fields) != 1 or s[s.inspect(fields[0], site)[0]] != b".unique":
            raise Abort("unknown intrinsic")
        name, _ = s.inspect(operand, NIL, focused=True)
        return resume(s.close(s.issue(s[name]), NIL), s, k)

    header, *cases = s.fields(cell.value, cell.env)
    keys = position(s, header, cell.env)
    shape = None
    targets = (operand,)
    if len(keys) == 2:
        shape, targets = s.shape(operand)
    for case in cases:
        row = s[case]
        pattern = s[s.inspect(row.left, cell.env)[0]]
        if pattern != b".*":
            if shape is None:
                shape = s.shape(operand)[0]
            if shape != pattern:
                continue
        saved = s[row.right]
        bindings = [s.record(b".bind", i, v) for i, v in zip(keys, targets)]
        env = s.seq(*s.items(saved.env), *bindings)
        return State(s.put(Closure(saved.value, env)), cell.env, s, k)
    raise Abort("no matching row")


def resume(value, s, k):
    if not k:
        return value
    frame, k = k[0], k[1:]
    tree, site = s.inspect(frame, NIL, follow=False)
    tag = s.tag(tree, site)
    if tag == b".binder":
        clause, env, body = binder(s, tree, site)
        key = s.declaration(clause.left, env)
        prefix = s.seq(s.record(b".extend", frame), s.record(b".bind", key, value))
        return State(body, prefix, s, k)
    if tag not in APPLICATIONS:
        raise Abort("invalid continuation")
    _, arg = s.fields(tree, site)
    return apply(s, value, s.close(arg, site), k)


def step(state):
    c, e, s, k = state
    cell = s[c]
    if isinstance(cell, Lambda):
        return NIL, resume(c, s, k)
    if isinstance(cell, Closure):
        return NIL, State(cell.value, cell.env, s, k)
    tag = s.tag(c, e)
    if tag in APPLICATIONS:
        callee, _ = s.application(c, e)
        return NIL, State(callee, e, s, (s.close(c, e), *k))
    if tag == b".binder":
        clause, env, _ = binder(s, c, e)
        return NIL, State(clause.right, env, s, (s.close(c, e), *k))

    value, site = s.inspect(c, e, focused=True)
    if kind(value) == LAMBDA:
        return NIL, resume(value, s, k)
    if tag == b".id":
        tag = s.tag(value, site)
    if tag == b".lambda":
        result = evaluate(s, value, site)
    elif isinstance(s[value], Fork):
        result = s.extract(value, site)
    else:
        result = s.close(value, site)
    return NIL, resume(result, s, k)


def run(state, trace=None, limit=10000):
    for _ in range(limit):
        if trace:
            trace(state)
        _, state = step(state)
        if isinstance(state, int):
            return state
    raise TimeoutError("step limit reached")


def inject(source, store=None, env=NIL, *, bindings=None):
    from lower import lower
    s = Store() if store is None else store
    _, forms = syntax.parse(source)
    if len(forms) != 1:
        raise Abort("expected one expression")
    free = {}
    tree = lower(s, forms[0], {}, free)
    imports = dict(bindings or {})
    if "unique" in free and "unique" not in imports:
        imports["unique"] = s.close(s.record(b".intrinsic", s.put(b".unique")), NIL)
    entries = [s.record(b".bind", s.identity(free[name], NIL), value)
               for name, value in imports.items() if name in free]
    if entries:
        env = s.seq(*s.items(env), *entries)
    return State(tree, env, s)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("expression", nargs="?", default=r"(\[x,y] ~[x,y])(.a,.b)")
    cli.add_argument("--packed", action="store_true")
    cli.add_argument("--trace", action="store_true")
    args = cli.parse_args()
    try:
        s = PackedStore() if args.packed else Store()
        state = inject(args.expression, s)
        print(display(s, run(state, trace if args.trace else None)))
    except (Abort, syntax.ParseError, TimeoutError, OverflowError) as error:
        cli.error(str(error))
