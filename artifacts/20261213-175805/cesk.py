"""Reference machine for the pure v0 fragment. Python 3.10+.

Refs are list indices. Zero is ~, also the empty list and the pure effect.
The store grows by appending immutable cells. A step returns (effect, state)
or (effect, result_ref). Abort terminates the run. K's top is on the left.

Might's eval-atom, apply-proc, apply-kont and step* correspond to eval_atom,
apply, resume and run. The VF entry point is vf.inject. v0 saves the operand
as data and keeps suspended application and binder trees in the store.
https://matt.might.net/articles/cesk-machines/
"""
from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple

Ref = int
NIL = 0
APPLICATIONS = (b".$", b"$")  # both spellings in the working draft


class Abort(Exception):
    pass


@dataclass(frozen=True)
class Fork:
    left: Ref
    right: Ref


@dataclass(frozen=True)
class Closure:
    value: Ref
    env: Ref


class Missing(Enum):
    HOLE = "hole"
    LINKED = "linked"


HOLE, LINKED = Missing


class Store:
    def __init__(self):
        self.cells = [None]
        self.refs = {}

    def __getitem__(self, ref):
        if not isinstance(ref, int) or not 0 <= ref < len(self.cells):
            raise Abort(f"unknown reference {ref!r}")
        return self.cells[ref]

    def put(self, cell):
        if cell is None:
            return NIL
        if cell not in self.refs:
            self.refs[cell] = len(self.cells)
            self.cells.append(cell)
        return self.refs[cell]

    def seq(self, *refs):
        result = NIL
        for ref in reversed(refs):
            result = self.put(Fork(ref, result))
        return result

    def record(self, tag, *refs):
        return self.seq(self.put(tag), *refs)

    def items(self, ref):
        while ref != NIL:
            pair = self[ref]
            if not isinstance(pair, Fork):
                raise Abort("expected proper list")
            yield pair.left
            ref = pair.right

    def tag(self, ref):
        pair = self[ref]
        if isinstance(pair, Fork):
            return self[pair.left]
        return None

    def split(self, ref):
        """Keep the original head when constructing a partial or binder suffix."""
        record = list(self.items(ref))
        for i in range(3, len(record), 2):
            if self[record[i]] == b".term":
                return record[:i + 1], record[i + 1:]
        return record[:1], record[1:]

    def fields(self, ref):
        return self.split(ref)[1]


class State(NamedTuple):
    c: Ref
    e: Ref
    s: Store
    k: tuple[Ref, ...] = ()


def close(s: Store, value: Ref, env: Ref) -> Ref:
    if isinstance(s[value], Closure):
        return value
    return s.put(Closure(value, env))


def lookup(s: Store, env: Ref, name: bytes) -> Missing | Ref:
    """Fold one name over the ordered entries. The work list handles deep chains."""
    entries = iter(s.items(env))
    result = HOLE
    parents = []
    while True:
        for entry in entries:
            op, key, *args = s.items(entry)
            tag = s[op]
            if tag in (b".extend", b".shadow"):
                if tag == b".extend" and result not in (HOLE, LINKED):
                    continue
                parents.append((entries, result))
                entries = iter(s.items(s[key].env))
                result = HOLE
                break
            if s[key] == name:
                result = LINKED if tag == b".declare" else args[0]
        else:
            if not parents:
                return result
            entries, previous = parents.pop()
            if result is HOLE:
                result = previous


def unpack(s, value, env):
    while isinstance(s[value], Closure):
        value, env = s[value].value, s[value].env
    return value, env


def name_of(s, value, env):
    value, env = unpack(s, value, env)
    if s.tag(value) != b".id":
        raise Abort("expected an identifier")
    fields = s.fields(value)
    if len(fields) != 1:
        raise Abort("invalid identifier")
    payload = fields[0]
    # A generated identifier may get its spelling from the builder. Read
    # that inner identifier before the case's declarations can mask it.
    if s.tag(payload) == b".id" and env:
        first = s[env].left
        if s.tag(first) == b".extend":
            parent, = s.fields(first)
            tree, defining = unpack(s, parent, NIL)
            if s.tag(tree) == b".lambda":
                spelling, _ = inspect(s, payload, defining)
                if isinstance(s[spelling], bytes):
                    payload = spelling
    payload, _ = inspect(s, payload, env)
    name = s[payload]
    if not isinstance(name, bytes):
        raise Abort("expected name bytes")
    try:
        name.decode()
    except UnicodeDecodeError:
        raise Abort("invalid UTF-8 name") from None
    return name


def inspect(s: Store, value: Ref, env: Ref, *, focused=False) -> tuple[Ref, Ref]:
    """Follow links, installing captured environments. Never execute a target."""
    while True:
        value, env = unpack(s, value, env)
        if s.tag(value) != b".id":
            return value, env
        name = name_of(s, value, env)
        target = lookup(s, env, name)
        if target is LINKED and focused:
            raise Abort(f"unbound identifier {name.decode()}")
        if target in (HOLE, LINKED):
            return value, env
        value = target


def elements(s, value, env):
    """Read a contextual list spine. Each element keeps its own cursor."""
    while True:
        value, env = inspect(s, value, env)
        if value == NIL:
            return
        pair = s[value]
        if not isinstance(pair, Fork):
            raise Abort("expected a list")
        yield pair.left, env
        value = pair.right


def shape(s, arg):
    ref, env = inspect(s, arg, NIL)
    if ref == NIL:
        return b".leaf", ()
    if isinstance(s[ref], bytes):
        return b".fruit", (arg,)
    pair = s[ref]
    return b".fork", (close(s, pair.left, env), close(s, pair.right, env))


def apply(s: Store, function: Ref, operand: Ref, k: tuple[Ref, ...]) -> State | Ref:
    """Supply one argument. Deliver a partial or enter the selected body."""
    raw, definition = unpack(s, function, NIL)
    if s.tag(raw) != b".lambda":
        raise Abort("callee is not a lambda")
    head, fields = s.split(raw)
    if len(fields) < 3:
        raise Abort("lambda needs a header and at least one row")
    private, header, *rows = fields
    positions = []
    for group, env in elements(s, header, definition):
        names = [name_of(s, item, ctx) for item, ctx in elements(s, group, env)]
        if len(names) not in (1, 2):
            raise Abort("expected one or two names per position")
        positions.append(names)

    # Provisional private encoding: a proper list of saved operand closures.
    # Its length is the number of supplied arguments.
    args = list(s.items(private))
    if len(args) >= len(positions) or any(not isinstance(s[a], Closure) for a in args):
        raise Abort("invalid lambda progress")
    if not args:
        declarations = [s.record(b".declare", s.put(name))
                        for group in positions for name in group]
        initial = s.seq(s.record(b".extend", function), *declarations)

    names = positions[len(args)]
    targets = (operand,) if len(names) == 1 else shape(s, operand)[1]
    bindings = [s.record(b".bind", s.put(name), target)
                for name, target in zip(names, targets)]
    args.append(operand)
    cases = []
    for row in rows:
        arm, row_env = inspect(s, row, definition)
        pair = s[arm]
        if not isinstance(pair, Fork):
            raise Abort("expected a case pair")
        patterns = [s[inspect(s, p, e)[0]] for p, e in elements(s, pair.left, row_env)]
        if len(patterns) != len(positions):
            raise Abort("row must cover every position")
        for pattern, group in zip(patterns, positions):
            if pattern not in (b".*", b".fork", b".fruit", b".leaf"):
                raise Abort("unknown shape")
            if pattern == b".fork" and len(group) != 2:
                raise Abort(".fork requires a two-name position")

        if private == NIL:
            body, prefix = pair.right, initial
        else:
            saved = s[pair.right]
            if not isinstance(saved, Closure):
                raise Abort("missing partial body")
            body, prefix = saved.value, saved.env
        env = s.seq(*s.items(prefix), *bindings)
        updated = s.put(Closure(body, env))
        cases.append((patterns, close(s, pair.left, row_env), updated))

    if len(args) < len(positions):
        arms = [s.put(Fork(patterns, body)) for _, patterns, body in cases]
        partial = s.seq(*head, s.seq(*args), header, *arms)
        return resume(close(s, partial, definition), s, k)

    for patterns, _, body in cases:
        if all(p == b".*" or p == shape(s, a)[0] for p, a in zip(patterns, args)):
            return State(body, definition, s, k)
    raise Abort("no matching row")


def application(s, ref):
    fields = s.fields(ref)
    if len(fields) != 2:
        raise Abort("expected a unary application")
    callee, operand = fields
    # A closed application is valid data in an operand position.
    raw, _ = unpack(s, callee, NIL)
    for field in (raw, operand):
        if s.tag(field) in (*APPLICATIONS, b".binder"):
            raise Abort("expected ANF fields")
    return callee, operand


def binder(s, ref, site):
    fields = s.fields(ref)
    if len(fields) != 2:
        raise Abort("expected clauses and body")
    clauses, body = fields
    cursor, env = inspect(s, clauses, site)
    if cursor == NIL:
        return None, NIL, body
    spine = s[cursor]
    if not isinstance(spine, Fork):
        raise Abort("invalid binder list")
    clause, scope = inspect(s, spine.left, env)
    pair = s[clause]
    if not isinstance(pair, Fork):
        raise Abort("invalid binder clause")
    # Raw fields use the next prefix. A captured field retains its own site.
    tail = spine.right
    if tail and (cursor != clauses or env != site):
        tail = close(s, tail, env)
    if clause != spine.left or scope != site or cursor != clauses:
        pair = Fork(close(s, pair.left, scope), close(s, pair.right, scope))
    return pair, tail, body


def resume(value: Ref, s: Store, k: tuple[Ref, ...]) -> State | Ref:
    """Apply the continuation. An empty stack yields the answer reference."""
    if not k:
        return value
    pending, k = k[0], k[1:]
    tree, site = unpack(s, pending, NIL)
    if s.tag(tree) == b".binder":
        head, _ = s.split(tree)
        clause, tail, body = binder(s, tree, site)
        name = name_of(s, clause.left, site)
        prefix = s.seq(s.record(b".extend", pending),
                       s.record(b".bind", s.put(name), value))
        next_tree = s.seq(*head, tail, body) if tail else body
        return State(next_tree, prefix, s, k)

    if s.tag(tree) not in APPLICATIONS:
        raise Abort("invalid suspended computation")
    _, arg = s.fields(tree)
    return apply(s, value, close(s, arg, site), k)


def eval_atom(s: Store, ref: Ref, env: Ref) -> Ref:
    value, site = inspect(s, ref, env, focused=True)
    return close(s, value, site)


def step(state: State) -> tuple[Ref, State | Ref]:
    c, e, s, k = state
    cell = s[c]
    if isinstance(cell, Closure):
        return NIL, State(cell.value, cell.env, s, k)

    tag = s.tag(c)
    if tag in APPLICATIONS:
        callee, _ = application(s, c)
        return NIL, State(callee, e, s, (close(s, c, e), *k))
    if tag == b".binder":
        clause, _, body = binder(s, c, e)
        if clause is None:
            return NIL, State(body, e, s, k)
        return NIL, State(clause.right, e, s, (close(s, c, e), *k))
    if tag == b".intrinsic":
        raise Abort("intrinsic protocol unspecified")

    return NIL, resume(eval_atom(s, c, e), s, k)


def run(state, trace=None, limit=10000):
    for _ in range(limit):
        if trace:
            trace(state)
        _, result = step(state)
        if isinstance(result, int):
            return result
        state = result
    raise TimeoutError("step limit reached")
