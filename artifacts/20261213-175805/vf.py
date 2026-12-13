"""VF front end and CLI. syntax.py is the parser from Vetochka PR #18."""
import argparse
import syntax
from cesk import Abort, Closure, Fork, NIL, State, Store, inspect, name_of, run


def lower(s, node):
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
            return s.record(b".id", s.put(name.encode()))
        case ("list", items):
            return s.seq(*(lower(s, item) for item in items))
        case ("nyad", children):
            left, *right = children
            return s.put(Fork(lower(s, left), lower(s, right[0]) if right else NIL))
        case ("call", callee, args):
            if len(args) > 1:
                raise Abort("unary ANF only, bind intermediate calls explicitly")
            return s.record(b".$", lower(s, callee), lower(s, args[0]) if args else NIL)
        case ("apply-list", callee, items):
            return s.record(b".$", lower(s, callee), lower(s, ("list", items)))
        case ("binder", clauses, body):
            pairs = []
            for clause in clauses:
                match clause:
                    case ("infix", ["="], [("id", _) as name, rhs]):
                        pairs.append(s.put(Fork(lower(s, name), lower(s, rhs))))
                    case _:
                        raise Abort("expected name = expression")
            return s.record(b".binder", s.seq(*pairs), lower(s, body))
        case ("lambda", params, body):
            positions = []
            for param in params:
                group = param[1] if param[0] == "nyad" else [param]
                if any(name[0] != "id" for name in group):
                    raise Abort("expected parameter names")
                positions.append(s.seq(*(lower(s, name) for name in group)))
            if body[0] == "rows":
                rows = body[1]
            else:
                rows = [("row", [("symbol", ".*")] * len(params), body)]
            arms = [s.put(Fork(lower(s, ("list", patterns)), lower(s, expr)))
                    for _, patterns, expr in rows]
            return s.record(b".lambda", NIL, s.seq(*positions), *arms)
        case _:
            raise Abort(f"outside the v0 fragment: {node[0]}")


def inject(source, store=None, env=NIL):
    s = Store() if store is None else store
    _, forms = syntax.parse(source)
    if len(forms) != 1:
        raise Abort("expected one expression")
    return State(lower(s, forms[0]), env, s)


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
        return name_of(s, ref, env).decode()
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
        label = f"Closure(r{cell.value}, r{cell.env})"
    elif isinstance(tag := s.tag(c, e), bytes):
        label = tag.decode(errors="replace")
    else:
        label = repr(cell)
    stack = ", ".join(f"r{x}" for x in k)
    print(f">r{e}  r{c} {label}  S={len(s.cells)}  K=[{stack}]")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expression", nargs="?", default=r"(\[x] x)(5)")
    parser.add_argument("--trace", action="store_true")
    options = parser.parse_args()
    try:
        initial = inject(options.expression)
        result = run(initial, trace if options.trace else None)
        print(f"r{result} = {display(initial.s, result)}")
    except (Abort, syntax.ParseError, TimeoutError) as error:
        parser.exit(1, f"abort: {error}\n")
