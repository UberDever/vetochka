"""VF sugar. Emit only one argument, one clause and one pattern at a time."""
from cells import Abort, Fork, NIL
from vf import lower as primitive


def bind(s, name, rhs, body):
    return s.record(b".binder", s.put(Fork(name, rhs)), body)


def abstraction(s, group, cases):
    rows = [s.put(Fork(s.put(pattern), body)) for pattern, body in cases]
    return s.record(b".lambda", s.seq(*group), *rows)


def curry(s, groups, rows):
    """Use nested lambdas for wildcard prefixes, even with many final cases."""
    for patterns, _ in rows:
        if len(patterns) != len(groups):
            raise Abort("row must cover every position")
        for pattern, group in zip(patterns, groups):
            if pattern not in (b".*", b".fork", b".leaf", b".fruit"):
                raise Abort("unknown shape")
            if pattern == b".fork" and len(group) != 2:
                raise Abort(".fork requires a split parameter")

    def prefix(params, tree):
        for group in reversed(params):
            tree = abstraction(s, group, [(b".*", tree)])
        return tree

    def final(candidates):
        return abstraction(s, groups[-1], [(p[-1], b) for p, b in candidates])

    early = [i for i in range(len(groups)-1) if any(p[i] != b".*" for p, _ in rows)]
    if not early:
        return prefix(groups[:-1], final(rows))

    # A split already observes shape. Filter the rows for one early split,
    # retaining source order and every overlapping wildcard in each branch.
    if len(early) == 1 and len(groups[early[0]]) == 2:
        i = early[0]
        cases = []
        for shape in (b".leaf", b".fruit", b".fork"):
            surviving = [(p, b) for p, b in rows if p[i] in (shape, b".*")]
            if surviving:
                cases.append((shape, prefix(groups[i+1:-1], final(surviving))))
        if len(cases) < 3:
            # Even an impossible prefix must consume the remaining inputs.
            # An ordinary failing match gives the same error at saturation.
            fail = abstraction(s, [s.issue(b"unused")], [(b".leaf", NIL)])
            miss = s.record(b".$", fail, s.put(b".miss"))
            cases.append((b".*", prefix(groups[i+1:], miss)))
        return prefix(groups[:i], abstraction(s, groups[i], cases))

    return delayed(s, groups, rows)


def delayed(s, groups, rows):
    # A previous split loses the original shape (leaf supplies no bindings).
    # Retain the whole operand under a fresh VF identifier when it is tested.
    subjects = [group[0] if len(group) == 1 else None for group in groups]
    for i, group in enumerate(groups):
        if len(group) == 2 and any(p[i] != b".*" for p, _ in rows):
            subjects[i] = s.issue(b"arg")

    # Each failure shares the next row by reference. Run tests only after
    # saturation, in source order. The last failing test has no default arm.
    fallback = None
    for patterns, body in reversed(rows):
        tree = body
        for pattern, arg in reversed(list(zip(patterns, subjects))):
            if pattern == b".*":
                continue
            cases = [(pattern, tree)]
            if fallback is not None:
                cases.append((b".*", fallback))
            test = abstraction(s, [s.issue(b"h"), s.issue(b"t")], cases)
            tree = s.record(b".$", test, arg)
        fallback = tree

    for group, arg in reversed(list(zip(groups, subjects))):
        tree = abstraction(s, group, [(b".*", tree)])
        if len(group) == 2 and arg is not None:
            # Split at the original call boundary while keeping the operand.
            tree = abstraction(s, [arg], [(b".*", s.record(b".$", tree, arg))])
    return tree


def lower(s, node, scope, free):
    def term(child):
        return lower(s, child, scope, free)

    def declare(name):
        scope[name] = s.issue(name.encode())
        return scope[name]

    match node:
        case ("list", items):
            return s.seq(*(term(item) for item in items))
        case ("nyad", children):
            left, *right = children
            return s.put(Fork(term(left), term(right[0]) if right else NIL))
        case ("apply-list", callee, items):
            return s.record(b".$", term(callee), term(("list", items)))
        case ("call", callee, args):
            fn = term(callee)
            prefix = []
            for arg in args[:-1]:
                tmp = s.issue(b"tmp")
                prefix.append((tmp, s.record(b".$", fn, term(arg))))
                fn = tmp
            tree = s.record(b".$", fn, term(args[-1]) if args else NIL)
            for name, rhs in reversed(prefix):
                tree = bind(s, name, rhs, tree)
            return tree
        case ("binder", clauses, body):
            scope = scope.copy()
            prefix = []
            for clause in clauses:
                match clause:
                    case ("infix", ["="], [("id", name), rhs]):
                        value = term(rhs)
                        prefix.append((declare(name), value))
                    case _:
                        raise Abort("expected name = expression")
            tree = term(body)
            for name, rhs in reversed(prefix):
                tree = bind(s, name, rhs, tree)
            return tree
        case ("lambda", params, body):
            scope = scope.copy()
            groups = []
            for param in params:
                group = param[1] if param[0] == "nyad" else [param]
                if any(v[0] != "id" for v in group):
                    raise Abort("expected parameter names")
                groups.append([declare(name) for _, name in group])
            if body[0] == "rows":
                rows = [([value.encode() for _, value in pats], term(expr))
                        for _, pats, expr in body[1]]
            else:
                rows = [([b".*"] * len(groups), term(body))]
            return curry(s, groups, rows)
        case ("leaf" | "str" | "symbol" | "bytes" | "int" | "id", *_):
            return primitive(s, node, scope, free)
        case _:
            raise Abort(f"outside the VF fragment: {node[0]}")
