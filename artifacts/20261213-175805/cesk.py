"""v0 CESK machine. A step emits ~ and a new state or an answer ref.

Control is a value reference. K holds closure references, top first.
Might's apply-proc and apply-kont correspond to apply and resume here.
https://matt.might.net/articles/cesk-machines/
"""
from __future__ import annotations

from enum import Enum
from typing import NamedTuple

from cells import APPLICATIONS, NIL, Abort, Callable, Cells, Closure, ClosureRef, Fork, Ref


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
    if isinstance(cell, Callable):
        return NIL, resume(c, s, k)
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
    if tag == b".id":
        tag = s.tag(value, site)
    if tag == b".lambda":
        result = s.construct(value, site)
    elif isinstance(s[value], Fork):
        result = s.extract(value, site)
    else:
        result = s.close(value, site)
    return NIL, resume(result, s, k)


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
    keys = positions[len(args)]
    targets = (operand,) if len(keys) == 1 else s.shape(operand)[1]
    bindings = [
        s.record(b".bind", key, target)
        for key, target in zip(keys, targets)
    ]

    cases = []
    for row in rows:
        patterns, pair, site = s.row(row, definition, positions)
        saved = s[pair.right]
        if not isinstance(saved, Closure):
            raise Abort("missing case closure")
        env = s.seq(*s.items(saved.env), *bindings)
        updated = s.put(Closure(saved.value, env))
        cases.append((patterns, s.close(pair.left, site), updated))

    args.append(operand)
    if len(args) < len(positions):
        arms = [s.put(Fork(patterns, body)) for _, patterns, body in cases]
        partial = s.seq(*head, s.seq(*args), header, *arms)
        return resume(s.put(Callable(partial, definition)), s, k)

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
    def __init__(self):
        super().__init__()
        self.constructed = {}

    def construct(self, raw: Ref, definition: Ref) -> ClosureRef:
        """Link every case when control first reaches this lambda."""
        key = (raw, definition)
        if key in self.constructed:
            return self.constructed[key]
        head, header, positions, args, rows = self.lambda_fields(raw, definition)
        if args:
            # Partial applications already carry their own case closures.
            return self.put(Callable(raw, definition))
        declarations = [self.record(b".declare", key)
                        for group in positions for key in group]
        arms = []
        for row in rows:
            _, pair, site = self.row(row, definition, positions)
            # A row taken from a previously constructed function may already
            # wrap its body. Keep its bindings and link under the new header.
            body = pair.right
            if isinstance(body, ClosureRef) or site != definition:
                parent = self.extract(body, site)
                body = self[parent].value
            else:
                parent = self.close(raw, definition)
            env = self.seq(self.record(b".extend", parent), *declarations)
            saved = self.put(Closure(body, env))
            arms.append(self.put(Fork(self.close(pair.left, site), saved)))
        tree = self.seq(*head, NIL, header, *arms)
        result = self.put(Callable(tree, definition))
        self.constructed[key] = self.constructed[tree, definition] = result
        return result

    def extract(self, value: Ref, env: Ref) -> ClosureRef:
        """A lazy view of a subtree. Ignore unfilled links at lookup time."""
        original = self.close(value, env)
        cell = self[original]
        if cell.env == NIL:
            return original
        first = self[cell.env].left
        if self[self[first].left] == b".extract":
            return original
        view = self.seq(self.record(b".extract", original))
        return self.close(cell.value, view)

    def close(self, value: Ref, env: Ref) -> ClosureRef:
        if isinstance(value, ClosureRef):
            return value
        return self.put(Closure(value, env))

    def inspect(self, value: Ref, env: Ref, *, follow=True, focused=False,
                splice=False) -> tuple[Ref, Ref]:
        """Only a hole at the end of an alias chain can acquire a new link."""
        later = []
        while True:
            cell = self[value]
            if isinstance(cell, Closure):
                value, env = cell.value, cell.env
                continue
            if not follow:
                return value, env
            tag = self.tag(value, env)
            if tag != b".id":
                # A saved clause list receives its completed prefix. A row
                # returning a pair can link its children to the parameters.
                # A returned function retains its own lexical environment.
                if later and isinstance(cell, Fork) and (splice or focused):
                    for layer in reversed(later):
                        first = self[layer].left
                        op = self[self[first].left]
                        if splice or (op == b".declare" and tag != b".lambda"):
                            parent = self.close(value, env)
                            env = self.put(Fork(self.record(b".extend", parent), layer))
                return value, env

            identity = self.identity(value, env)
            target = self.lookup(env, identity, later)
            while target is HOLE and later:
                layer = later.pop()
                target = self.lookup(layer, identity)
                if target is LINKED:
                    parent = self.close(value, env)
                    env = self.put(Fork(self.record(b".extend", parent), layer))
            if target is LINKED and focused:
                raise Abort(f"unbound identifier {self.issued[identity].decode()}")
            if target in (HOLE, LINKED):
                return value, env
            value = target

    def lookup(self, env: Ref, identity: Ref, later=None) -> Missing | Ref:
        """Keep inherited links and values. Only local links accept local bindings.

        If the target itself is a hole, inspect can retry the entries added
        after its binding. The list tails in later exclude the binding's own
        scope, so a call cannot capture its operand.
        """
        parents = []
        result = inherited = HOLE
        while True:
            if env == NIL:
                if not parents:
                    return result
                env, previous, tag = parents.pop()
                if tag == b".extract":
                    if result is LINKED:
                        result = HOLE
                    elif result is not HOLE and isinstance(result, ClosureRef):
                        result = self.extract(result, NIL)
                if result is HOLE:
                    result = previous
                inherited = HOLE if tag == b".shadow" else result
                continue

            entry = self[env]
            env = entry.right
            op, key, *args = self.items(entry.left)
            tag = self[op]
            if tag in (b".extend", b".shadow", b".extract"):
                if tag == b".extend" and result is not HOLE:
                    continue
                parents.append((env, result, tag))
                env = self[key].env
                result = inherited = HOLE
            elif key == identity and inherited is HOLE:
                if tag == b".declare":
                    result = LINKED
                else:
                    result = args[0]
                    if later is not None:
                        extracted = False
                        for tail, _, relation in parents:
                            if relation == b".extract":
                                extracted = True
                            # Case layers start with declarations. Across
                            # extraction only their binding suffix survives.
                            while tail and extracted:
                                first = self[tail].left
                                if self[self[first].left] != b".declare":
                                    break
                                tail = self[tail].right
                            if tail:
                                later.append(tail)


# The original experiment also calls these as functions with the store first.
close = Store.close
inspect = Store.inspect
lookup = Store.lookup
shape = Store.shape
