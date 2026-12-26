"""Lower shared VF syntax. Only v0 declaration positions introduce scope."""
import syntax


def pair(a, b):
    return ("pair", a, b)


def spine(items):
    result = None
    for item in reversed(items):
        result = pair(item, result)
    return result


META = spine([None])


def tagged(tag, *values):
    return spine([tag, META, *values])


class Linked(tuple):
    """The actual VF fork with its v0 instruction and lexical information."""
    def __new__(cls, tree, *instruction):
        t = super().__new__(cls, tree)
        t.instruction = instruction
        return t


def lower(node, env, strict):
    form, *p = node

    def child(t):
        return lower(t, env, strict)

    if form == "leaf":
        return None
    if form in ("symbol", "str"):
        return p[0].encode()
    if form == "bytes":
        return bytes.fromhex(p[0])
    if form == "int":
        return tagged(b".i64", p[0].to_bytes(8, "little", signed=True))
    if form == "id":
        tree = tagged(b".id", p[0].encode())
        for depth, (name, key) in enumerate(env):
            if name == p[0]:
                return Linked(tree, "ref", depth, key)
        if strict:
            raise SyntaxError("undeclared v0 identifier: " + p[0])
        return tree
    if form == "list":
        return spine([child(x) for x in p[0]])
    if form == "nyad":
        return pair(child(p[0][0]), child(p[0][1]) if len(p[0]) == 2 else None)
    if form in ("call", "apply-list"):
        f = child(p[0])
        args = [child(x) for x in p[1]]
        if form == "apply-list":
            args = [spine(args)]
        for a in args or [None]:
            f = Linked(spine([b".$", f, a]), "call", f, a)
        return f
    if form == "triage":
        arms = [child(x) for x in p[0]]
        return Linked(tagged(b".triage", *arms), "triage", *arms)
    if form in ("lambda", "binder"):
        items, body = p
        params = items[:1] if form == "binder" else items
        if any(x[0] != "id" for x in params):
            raise SyntaxError("expected a v0 declaration")
        names = tuple(x[1] for x in params)
        if len(set(names)) != len(names):
            raise SyntaxError("duplicate parameter")
        keys = tuple(object() for _ in names)
        declarations = [Linked(tagged(b".id", n.encode()), "decl", k)
                        for n, k in zip(names, keys)]
        local = tuple(zip(names, keys)) + env
        if form == "binder":
            rhs = child(items[1])  # the declaration cannot see its own value
            body = lower(body, local, strict)
            clause = pair(declarations[0], rhs)
            return Linked(tagged(b".binder", clause, body), "bind", rhs, body, keys[0])
        body = lower(body, local, strict)
        header = pair(declarations[0], declarations[1] if len(keys) == 2 else None)
        return Linked(tagged(b".lambda", header, body), "lambda", keys, body)
    if form == "block":
        return tagged(b".block", *map(child, p[0]))
    if form == "prefix":
        return tagged(b".prefix", p[0].encode(), child(p[1]))
    if form == "infix":
        return tagged(b".infix", spine([o.encode() for o in p[0]]),
                      spine([child(x) for x in p[1]]))
    raise SyntaxError("unsupported VF form: " + form)


def read(source, strict=False):
    try:
        _, terms = syntax.parse(source)
        if len(terms) == 1:
            return lower(terms[0], (), strict)
        if not strict:
            return lower(("block", terms), (), False)
        raise SyntaxError("expected one v0 expression")
    except (syntax.ParseError, OverflowError) as err:
        raise SyntaxError(str(err)) from err
