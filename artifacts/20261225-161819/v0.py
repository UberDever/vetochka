"""Small executable subset of the lexical v0 proposal. No guest-language rules."""
from resolve import META, Linked, read, spine
from dataclasses import dataclass


class Fault(Exception):
    pass


class Reader:
    def __init__(self, source):
        self.source = source

    def read(self):
        return read(self.source, strict=True)


@dataclass(frozen=True, slots=True, eq=False)
class Value:
    term: object
    env: tuple = ()


def close(t, env):
    if t is None or isinstance(t, bytes):
        return Value(t)
    if isinstance(t, Linked) and t.instruction[0] == "ref":
        _, index, key = t.instruction
        if index < len(env) and env[index][0] is key:
            return env[index][1]
        # Inspection can skip one or more declarations (e.g. an uncalled
        # lambda). The capture then sits closer than its lexical offset.
        # Use the declaration identity, never the spelling, to find it.
        for declaration, value in env:
            if declaration is key:
                return value
        # The declaration itself has not received a value.
        return Value(tuple(t))
    return Value(t, env)


def split(value):
    t, e = value.term, value.env
    if not isinstance(t, tuple) or t[0] != "pair":
        raise Fault("expected a fork")
    return close(t[1], e), close(t[2], e)


def shape(v):
    t = v.term
    if t is None:
        return "leaf"
    return "fruit" if isinstance(t, bytes) else t[0]


def kind(v):
    if isinstance(v.term, Linked):
        return v.term.instruction[0]
    return shape(v)


DRIVER = read(r"\(fn) \(x) =[job, fn(x)] =[answer, job] answer", strict=True)
TERMINATE = spine([b".intrinsic", META, b".terminate"])
TERM_PARSE = spine([b".intrinsic", META, b".term_parse"])
FRUIT_EQ = spine([b".intrinsic", META, b".fruit_eq"])


class Machine:
    def __init__(self, limit=2_000_000):
        self.limit = limit
        self.steps = self.depth = 0

    def call(self, callee, arg):
        if callee.term == TERM_PARSE:
            if kind(arg) != "fruit":
                raise Fault("term_parse expects VF source bytes")
            try:
                return Value(read(arg.term.decode("utf-8")))
            except (UnicodeError, SyntaxError) as err:
                raise Fault(f"term_parse: {err}") from err
        if callee.term == FRUIT_EQ:
            a, b = split(arg)
            if kind(a) != "fruit" or kind(b) != "fruit":
                raise Fault("fruit_eq expects two fruits")
            return Value(None if a.term == b.term else b".no")
        if callee.term == TERMINATE:
            raise Fault(arg.term.decode() if kind(arg) == "fruit" else "terminate")
        split_arg = False
        if kind(callee) == "triage":
            root = shape(arg)
            branch = {"leaf": 1, "pair": 2, "fruit": 3}.get(root)
            if not branch:
                raise Fault("this subset only inspects data")
            callee = close(callee.term.instruction[branch], callee.env)
            split_arg = root == "pair"
        if kind(callee) != "lambda":
            raise Fault("cannot call " + (callee.term.decode() if kind(callee) == "fruit"
                                         else kind(callee)))
        _, keys, body = callee.term.instruction
        count = len(keys)
        if count == 2 and not split_arg:
            raise Fault("split outside fork branch")
        actuals = split(arg) if count == 2 else (arg,)
        # Return the closed body, even if it is another operation.
        return close(body, tuple(zip(keys, actuals)) + callee.env)

    def run(self, expression):
        self.steps = self.depth = 0
        stack = []
        current = expression
        while True:
            self.steps += 1
            if self.steps > self.limit:
                raise Fault("v0 step limit")
            t, e = current.term, current.env
            if isinstance(t, Linked):
                t = t.instruction
            op = kind(current)
            if op == "bind":
                stack.append((t[2], e, t[3]))
                self.depth = max(self.depth, len(stack))
                current = close(t[1], e)
                continue
            if op == "call":
                result = self.call(close(t[1], e), close(t[2], e))
            elif op == "ref":
                result = close(current.term, e)
            else:
                result = current
            if not stack:
                return result
            body, outer, key = stack.pop()
            # A bare identifier in result position returns its target.
            # Only a binder RHS requests the next operation of a saved term.
            current = Value(body, ((key, result),) + outer)

    def invoke(self, fn, x):
        """External equivalent of =[job, fn(x)] =[answer, job] answer."""
        return self.run(self.call(self.call(Value(DRIVER), fn), x))


def fruit(data):
    try:
        text = data.decode()
    except UnicodeError:
        return "~{" + data.hex() + "}"
    if text.startswith(".") and text[1:].replace("$", "_").isidentifier():
        return text
    if "{" in text or "}" in text or not text.isprintable():
        return "~{" + data.hex() + "}"
    return "{" + text + "}"


def show(value):
    """Render ordinary VF terms without entering suspended operations."""
    k = shape(value)
    if k == "leaf":
        return "~"
    if k == "fruit":
        return fruit(value.term)
    if k == "pair":
        items = []
        while shape(value) == "pair":
            a, value = split(value)
            items.append(show(a))
        if shape(value) == "leaf":
            return "[" + ", ".join(items) + "]"
        tail = show(value)
        for item in reversed(items):
            tail = f"~({item}, {tail})"
        return tail
    return "<" + k + ">"


if __name__ == "__main__":
    import sys

    try:
        program = Reader(sys.stdin.read()).read()
        print(show(Machine().run(Value(program))))
    except (SyntaxError, Fault, RecursionError) as err:
        sys.exit(str(err))
