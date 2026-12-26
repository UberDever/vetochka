"""Small executable subset of the lexical v0 proposal. No guest-language rules."""
import re
from dataclasses import dataclass


class Fault(Exception):
    pass


# Terms are None (leaf), bytes (fruit), or (opcode, ...operands).
# A lexical address counts outwards from the most recent binding.
def pair(a, b):
    return ("pair", a, b)


def spine(items):
    result = None
    for item in reversed(items):
        result = pair(item, result)
    return result


class Reader:
    tokens = re.compile(r"#[^\n]*|\.\w+|[^\W\d]\w*|\S")

    def __init__(self, source):
        self.items = [(m[0], source.count("\n", 0, m.start()) + 1)
                      for m in self.tokens.finditer(source) if not m[0].startswith("#")]
        self.items.append(("<end>", source.count("\n") + 1))
        self.i = 0

    def error(self, msg):
        tok, line = self.items[self.i]
        raise SyntaxError(f"vf line {line}: {msg}, got {tok}")

    def take(self, expected):
        if self.items[self.i][0] != expected:
            return False
        self.i += 1
        return True

    def need(self, token):
        if not self.take(token):
            self.error(f"expected {token}")

    def name(self):
        tok = self.items[self.i][0]
        if not tok.isidentifier():
            self.error("expected a name")
        self.i += 1
        return tok

    def expr(self, env):
        if self.take("="):
            self.need("[")
            x = self.name()
            self.need(",")
            rhs = self.expr(env)
            self.need("]")
            return ("bind", rhs, self.expr((x,) + env))
        if self.take("\\"):
            self.need("(")
            params = [self.name()]
            if self.take(","):
                params.append(self.name())
                if params[0] == params[1]:
                    self.error("duplicate parameter")
            self.need(")")
            return ("lambda", len(params), self.expr(tuple(params) + env))
        if self.take("?"):
            self.need("(")
            a = self.expr(env)
            self.need(",")
            b = self.expr(env)
            self.need(",")
            c = self.expr(env)
            self.need(")")
            value = ("triage", a, b, c)
        elif self.take("~"):
            if not self.take("("):
                return None
            a = self.expr(env)
            self.need(",")
            b = self.expr(env)
            self.need(")")
            return pair(a, b)
        elif self.take("["):
            xs = []
            if not self.take("]"):
                xs.append(self.expr(env))
                while self.take(","):
                    xs.append(self.expr(env))
                self.need("]")
            return spine(xs)
        elif self.items[self.i][0].startswith("."):
            value = self.items[self.i][0].encode()
            self.i += 1
        else:
            x = self.name()
            if x not in env:
                self.i -= 1
                self.error("undeclared identifier")
            value = ("ref", env.index(x))
        if self.take("("):
            operand = self.expr(env)
            self.need(")")
            return ("call", value, operand)
        return value

    def read(self):
        result = self.expr(())
        self.need("<end>")
        return result


@dataclass(frozen=True, slots=True, eq=False)
class Value:
    term: object
    env: tuple = ()


def close(t, env):
    if t is None or isinstance(t, bytes):
        return Value(t)
    if t[0] == "ref":
        return env[t[1]]
    return Value(t, env)


def split(value):
    t, e = value.term, value.env
    if not isinstance(t, tuple) or t[0] != "pair":
        raise Fault("expected a fork")
    return close(t[1], e), close(t[2], e)


def kind(v):
    t = v.term
    if t is None:
        return "leaf"
    return "fruit" if isinstance(t, bytes) else t[0]


TERMINATE = spine([b".intrinsic", spine([None]), b".terminate"])


class Machine:
    def __init__(self, limit=2_000_000):
        self.limit = limit
        self.steps = self.depth = 0

    def call(self, callee, arg):
        if callee.term == TERMINATE:
            raise Fault(arg.term.decode() if kind(arg) == "fruit" else "terminate")
        split_arg = False
        if kind(callee) == "triage":
            root = kind(arg)
            branch = {"leaf": 1, "pair": 2, "fruit": 3}.get(root)
            if not branch:
                raise Fault("this subset only inspects data")
            callee = close(callee.term[branch], callee.env)
            split_arg = root == "pair"
        if kind(callee) != "lambda":
            raise Fault("cannot call " + (callee.term.decode() if kind(callee) == "fruit"
                                         else kind(callee)))
        _, count, body = callee.term
        if count == 2 and not split_arg:
            raise Fault("split outside fork branch")
        actuals = split(arg) if count == 2 else (arg,)
        # Return the closed body, even if it is another operation.
        return close(body, actuals + callee.env)

    def run(self, expression):
        self.steps = self.depth = 0
        stack = []
        current = expression
        while True:
            self.steps += 1
            if self.steps > self.limit:
                raise Fault("v0 step limit")
            t, e = current.term, current.env
            op = kind(current)
            if op == "bind":
                stack.append((t[2], e))
                self.depth = max(self.depth, len(stack))
                current = close(t[1], e)
                continue
            if op == "call":
                result = self.call(close(t[1], e), close(t[2], e))
            elif op == "ref":
                result = close(t, e)
            else:
                result = current
            if not stack:
                return result
            body, outer = stack.pop()
            # A bare identifier in result position returns its target.
            # Only a binder RHS requests the next operation of a saved term.
            current = Value(body, (result,) + outer)

    def invoke(self, fn, x):
        """External equivalent of =[job, fn(x)] =[answer, job] answer."""
        expr = ("bind", ("call", ("ref", 0), ("ref", 1)),
                ("bind", ("ref", 0), ("ref", 0)))
        return self.run(Value(expr, (fn, x)))


def show(value):
    """Render plain v0 data without entering a suspended operation."""
    k = kind(value)
    if k == "leaf":
        return "~"
    if k == "fruit":
        return value.term.decode()
    if k == "pair":
        a, b = split(value)
        return f"~({show(a)}, {show(b)})"
    return "<" + k + ">"


if __name__ == "__main__":
    import sys

    try:
        program = Reader(sys.stdin.read()).read()
        print(show(Machine().run(Value(program))))
    except (SyntaxError, Fault, RecursionError) as err:
        sys.exit(str(err))
