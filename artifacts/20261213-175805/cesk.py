"""v0 CESK machine. A step emits ~ and a new state or an answer ref.

Control is a value reference. K holds closure references, top first.
Might's apply-proc and apply-kont correspond to apply and resume here.
https://matt.might.net/articles/cesk-machines/
"""
from __future__ import annotations

from enum import Enum
from typing import NamedTuple

from cells import APPLICATIONS, NIL, Abort, Cells, Closure, Fork, Ref


class State(NamedTuple):
    c: Ref
    e: Ref
    s: Store
    k: tuple[Ref, ...] = ()


class Missing(Enum):
    HOLE = "hole"
    LINKED = "linked"


HOLE, LINKED = Missing


def step(state: State) -> tuple[Ref, State | Ref]:
    c, e, s, k = state
    cell = s[c]
    if isinstance(cell, Closure):
        return NIL, State(cell.value, cell.env, s, k)

    tag = s.tag(c, e)
    if tag in APPLICATIONS:
        callee, _ = s.application(c, e)
        return NIL, State(callee, e, s, (s.close(c, e), *k))
    if tag == b".binder":
        _, clause, _, body = s.binder(c, e)
        if clause is None:
            return NIL, State(body, e, s, k)
        return NIL, State(clause.right, e, s, (s.close(c, e), *k))

    value, site = s.inspect(c, e, focused=True)
    return NIL, resume(s.close(value, site), s, k)


def resume(value: Ref, s: Store, k: tuple[Ref, ...]) -> State | Ref:
    """Apply the continuation. An empty stack yields the answer reference."""
    if not k:
        return value
    pending, k = k[0], k[1:]
    tree, site = s.inspect(pending, NIL, follow=False)
    tag = s.tag(tree, site)
    if tag == b".binder":
        head, clause, tail, body = s.binder(tree, site)
        key = s.declaration(clause.left, site)
        binding = s.record(b".bind", key, value)
        prefix = s.seq(s.record(b".extend", pending), binding)
        # A supplied clause list has its own site. Its suffix receives the
        # completed binding without taking on the caller's other names.
        if isinstance(s[tail], Closure):
            scope = s.seq(s.record(b".extend", tail), binding)
            tail = s.close(s[tail].value, scope)
        next_tree = s.seq(*head, tail, body) if tail else body
        return State(next_tree, prefix, s, k)

    if tag not in APPLICATIONS:
        raise Abort("invalid suspended computation")
    _, arg = s.fields(tree, site)
    return apply(s, value, s.close(arg, site), k)


def apply(s: Store, function: Ref, operand: Ref, k: tuple[Ref, ...]) -> State | Ref:
    """Apply unique or supply one argument to every lambda row."""
    raw, definition = s.inspect(function, NIL, follow=False)
    if s.tag(raw, definition) == b".intrinsic":
        fields = s.fields(raw, definition)
        if len(fields) != 1 or s[s.inspect(fields[0], definition)[0]] != b".unique":
            raise Abort("unknown intrinsic")
        spelling, _ = s.inspect(operand, NIL, focused=True)
        return resume(s.close(s.issue(s[spelling]), NIL), s, k)

    head, header, positions, args, rows = s.lambda_fields(raw, definition)
    if not args:
        declarations = [
            s.record(b".declare", key)
            for group in positions for key in group
        ]

    keys = positions[len(args)]
    targets = (operand,) if len(keys) == 1 else s.shape(operand)[1]
    bindings = [
        s.record(b".bind", key, target)
        for key, target in zip(keys, targets)
    ]

    cases = []
    for row in rows:
        patterns, pair, site = s.row(row, definition, positions)
        if args:
            saved = s[pair.right]
            if not isinstance(saved, Closure):
                raise Abort("missing partial body")
            body, prefix = saved.value, s.items(saved.env)
        else:
            body = pair.right
            # A supplied row closes over the site that built it.
            parent = function if site == definition else s.close(body, site)
            prefix = (s.record(b".extend", parent), *declarations)
        env = s.seq(*prefix, *bindings)
        updated = s.put(Closure(body, env))
        cases.append((patterns, s.close(pair.left, site), updated))

    args.append(operand)
    if len(args) < len(positions):
        arms = [s.put(Fork(patterns, body)) for _, patterns, body in cases]
        partial = s.seq(*head, s.seq(*args), header, *arms)
        return resume(s.close(partial, definition), s, k)

    for patterns, _, body in cases:
        if all(pattern == b".*" or pattern == s.shape(arg)[0]
               for pattern, arg in zip(patterns, args)):
            return State(body, definition, s, k)
    raise Abort("no matching row")


def run(state, trace=None, limit=10000):
    for _ in range(limit):
        if trace:
            trace(state)
        _, result = step(state)
        if isinstance(result, int):
            return result
        state = result
    raise TimeoutError("step limit reached")


class Store(Cells):
    def close(self, value: Ref, env: Ref) -> Ref:
        if isinstance(self[value], Closure):
            return value
        return self.put(Closure(value, env))

    def inspect(self, value: Ref, env: Ref, *, follow=True, focused=False) -> tuple[Ref, Ref]:
        """Cross closures. Follow bound names unless reading a declaration or raw field."""
        while True:
            cell = self[value]
            if isinstance(cell, Closure):
                value, env = cell.value, cell.env
                continue
            if not follow or self.tag(value, env) != b".id":
                return value, env

            identity = self.identity(value, env)
            target = self.lookup(env, identity)
            if target is LINKED and focused:
                raise Abort(f"unbound identifier {self.issued[identity].decode()}")
            if target in (HOLE, LINKED):
                return value, env
            value = target

    def lookup(self, env: Ref, identity: Ref) -> Missing | Ref:
        """Fold one identity over the ordered entries. The work list handles deep chains."""
        entries = iter(self.items(env))
        result = inherited = HOLE
        parents = []
        while True:
            for entry in entries:
                op, key, *args = self.items(entry)
                tag = self[op]
                if tag in (b".extend", b".shadow"):
                    if tag == b".extend" and result not in (HOLE, LINKED):
                        continue
                    parents.append((entries, result))
                    entries = iter(self.items(self[key].env))
                    result = inherited = HOLE
                    break
                declared = self[key]
                matches = key == identity
                if isinstance(declared, Closure):
                    # A different builder parameter can carry the same hole.
                    supplied = self.identity(key, NIL)
                    matches = supplied == identity
                    if not matches and inherited not in (HOLE, LINKED):
                        other, site = self.inspect(inherited, NIL)
                        matches = (self.tag(other, site) == b".id" and
                                   self.identity(other, site) == supplied)
                if matches:
                    result = LINKED if tag == b".declare" else args[0]
            else:
                if not parents:
                    return result
                entries, previous = parents.pop()
                if result is HOLE:
                    result = previous
                inherited = result


# The original experiment also calls these as functions with the store first.
close = Store.close
inspect = Store.inspect
lookup = Store.lookup
shape = Store.shape
