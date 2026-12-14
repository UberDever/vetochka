"""VF front end and CLI. syntax.py is the parser from Vetochka PR #18."""
import argparse
import syntax
from cells import kind
from cesk import Abort, Closure, Fork, NIL, State, Store, inspect, run


def lower(s, node, scope, free):
    """Resolve authored declarations while lowering. Raw lists stay data."""
    def term(child):
        return lower(s, child, scope, free)

    def declare(name):
        scope[name] = s.issue(name.encode())
        return scope[name]

    match node:
        case ("leaf",):
            return NIL
        case ("str" | "symbol", text):
            return s.put(text.encode())
        case ("bytes", hex_text):
            return s.put(bytes.fromhex(hex_text))
        case ("int", n):
            return s.record(b".i64", s.put(n.to_bytes(8, "little", signed=True)))
        case ("id", name):
            if name in scope:
                return scope[name]
            if name not in free:
                free[name] = s.issue(name.encode())
            return free[name]
        case ("list", items):
            return s.seq(*(term(item) for item in items))
        case ("nyad", children):
            left, *right = children
            return s.put(Fork(term(left), term(right[0]) if right else NIL))
        case ("call", callee, args):
            if len(args) > 1:
                raise Abort("unary ANF only, bind intermediate calls explicitly")
            return s.record(b".$", term(callee), term(args[0]) if args else NIL)
        case ("apply-list", callee, items):
            return s.record(b".$", term(callee), term(("list", items)))
        case ("binder", clauses, body):
            scope = scope.copy()
            pairs = []
            for clause in clauses:
                match clause:
                    case ("infix", ["="], [("id", name), rhs]):
                        value = term(rhs)
                        pairs.append(s.put(Fork(declare(name), value)))
                    case _:
                        raise Abort("expected name = expression")
            return s.record(b".binder", s.seq(*pairs), term(body))
        case ("lambda", params, body):
            scope = scope.copy()
            positions = []
            for param in params:
                group = param[1] if param[0] == "nyad" else [param]
                if any(name[0] != "id" for name in group):
                    raise Abort("expected parameter names")
                positions.append(s.seq(*(declare(name) for _, name in group)))
            if body[0] == "rows":
                rows = body[1]
            else:
                rows = [("row", [("symbol", ".*")] * len(params), body)]
            arms = [s.put(Fork(term(("list", patterns)), term(expr)))
                    for _, patterns, expr in rows]
            return s.record(b".lambda", NIL, s.seq(*positions), *arms)
        case _:
            raise Abort(f"outside the v0 fragment: {node[0]}")


def inject(source, store=None, env=NIL, *, bindings=None):
    s = Store() if store is None else store
    _, forms = syntax.parse(source)
    if len(forms) != 1:
        raise Abort("expected one expression")
    free = {}
    control = lower(s, forms[0], {}, free)
    imports = dict(bindings or {})
    if "unique" in free and "unique" not in imports:
        imports["unique"] = s.close(s.record(b".intrinsic", s.put(b".unique")), NIL)
    entries = [s.record(b".bind", s.identity(free[name], NIL), value)
               for name, value in imports.items() if name in free]
    if entries:
        env = s.seq(*s.items(env), *entries)
    return State(control, env, s)


def display(s, value, env=NIL):
    ref, env = inspect(s, value, env)
    cell = s[ref]
    if ref == NIL:
        return "~"
    if isinstance(cell, bytes):
        try:
            text = cell.decode()
        except UnicodeDecodeError:
            return "~{" + cell.hex(" ") + "}"
        return text if text.startswith(".") else "{" + text + "}"
    tag = s.tag(ref, env)
    if tag == b".id":
        return s.issued[s.identity(ref, env)].decode()
    if tag == b".i64":
        payload, _ = inspect(s, s.fields(ref, env)[0], env)
        return str(int.from_bytes(s[payload], "little", signed=True))
    if tag in (b".lambda", b".binder", b".$", b"$"):
        return f"<{tag.decode()} r{ref} in r{env}>"
    return f"~[{display(s, cell.left, env)}, {display(s, cell.right, env)}]"


def trace(state):
    c, e, s, k = state
    cell = s[c]
    if isinstance(cell, Closure):
        label = f"{type(cell).__name__}(r{cell.value}, r{cell.env})"
    elif isinstance(tag := s.tag(c, e), bytes):
        if tag in (b".lambda", b".binder"):
            label = tag[1:].decode() + " tree"
        else:
            label = tag.decode(errors="replace")
    else:
        label = repr(cell)
    stack = ", ".join(f"r{x}" for x in k)
    print(f">r{e}  r{c} {label}  S={len(s.cells)}  K=[{stack}]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expression", nargs="?", default=r"(\[x] x)(5)")
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--packed", action="store_true", help="use one 8 KiB cell window")
    options = parser.parse_args()
    try:
        store = None
        if options.packed:
            from packed import PackedStore
            store = PackedStore()
        initial = inject(options.expression, store)
        result = run(initial, trace if options.trace else None)
        if options.trace:
            print(f"result r{result} {type(initial.s[result]).__name__} [{kind(result):03b}]")
        print(f"r{result} = {display(initial.s, result)}")
    except (Abort, syntax.ParseError, TimeoutError, OverflowError) as error:
        parser.exit(1, f"abort: {error}\n")
