"""v0 CESK machine. A step emits ~ and a new state or an answer ref.

Control is a value reference. K holds closure references, top first.
Might's apply-proc and apply-kont correspond to apply and resume here.
https://matt.might.net/articles/cesk-machines/
"""
from __future__ import annotations

from enum import Enum
from typing import NamedTuple

from cells import (APPLICATIONS, LAMBDA, CLOSURE, NIL, Abort, Lambda,
                   Cells, Closure, Fork, Ref, kind)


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
    if kind(c) == LAMBDA:
        return NIL, resume(c, s, k)
    if kind(c) == CLOSURE:
        return NIL, State(cell.value, cell.env, s, k)

    tag = s.tag(c, e)
    if tag in APPLICATIONS:
        callee, _ = s.application(c, e)
        return NIL, State(callee, e, s, (s.close(c, e), *k))
    if tag == b".binder":
        _, clause, _, body = s.binder_tree(c, e)
        if clause is None:
            return NIL, State(body, e, s, k)
        return NIL, State(clause.right, e, s, (s.close(c, e), *k))

    value, site = s.inspect(c, e, focused=True)
    if kind(value) == LAMBDA:
        return NIL, resume(value, s, k)
    if tag == b".id":
        tag = s.tag(value, site)
    if tag == b".lambda":
        result = s.evaluate_lambda_tree(value, site)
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
        head, clause, tail, body = s.binder_tree(tree, site)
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

    if kind(function) != LAMBDA:
        raise Abort("callee is not a lambda")
    head, header, positions, args, rows = s.lambda_tree_fields(raw, definition)
    bindings = s.bind_position(positions[len(args)], operand)

    cases = []
    for row in rows:
        patterns, pair, site = s.row(row, definition, positions)
        saved = s[pair.right]
        if kind(pair.right) != CLOSURE:
            raise Abort("missing case closure")
        env = s.seq(*s.items(saved.env), *bindings)
        updated = s.put(Closure(saved.value, env))
        cases.append((patterns, s.close(pair.left, site), updated))

    args.append(operand)
    if len(args) < len(positions):
        arms = [s.put(Fork(patterns, body)) for _, patterns, body in cases]
        partial = s.seq(*head, s.save_progress(args), header, *arms)
        return resume(s.put(Lambda(partial, definition)), s, k)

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
    def bind_position(self, keys, operand):
        targets = (operand,) if len(keys) == 1 else self.shape(operand)[1]
        return [self.record(b".bind", key, target) for key, target in zip(keys, targets)]

    def evaluate_lambda_tree(self, raw: Ref, definition: Ref) -> Ref:
        """Evaluate a lambda tree. Only a tagged Lambda can skip this step."""
        head, header, positions, args, rows = self.lambda_tree_fields(raw, definition)
        identities = [key for group in positions for key in group]
        if len(set(identities)) != len(identities):
            raise Abort("duplicate declaration identity in lambda header")
        declarations = [self.record(b".declare", key) for key in identities]
        # Check a copied partial against its actual case environments.
        # Its private argument list alone cannot certify a lambda.
        for keys, arg in zip(positions, args):
            declarations.extend(self.bind_position(keys, arg))
        arms = []
        for row in rows:
            _, pair, site = self.row(row, definition, positions)
            # A row taken from a lambda may already
            # wrap its body. Keep its bindings and link under the new header.
            body = pair.right
            if args:
                body = self.partial_body(body, site, declarations)
                arms.append(self.put(Fork(self.close(pair.left, site), body)))
                continue
            if kind(body) == LAMBDA:
                parent = body  # A case can return an existing lambda.
            elif kind(body) == CLOSURE or site != definition:
                parent = self.extract(body, site)
                body = self[parent].value
            else:
                parent = self.close(raw, definition)
            env = self.seq(self.record(b".extend", parent), *declarations)
            saved = self.put(Closure(body, env))
            arms.append(self.put(Fork(self.close(pair.left, site), saved)))
        tree = self.seq(*head, self.save_progress(args), header, *arms)
        return self.put(Lambda(tree, definition))

    def partial_body(self, body, site, declarations):
        """Recover the case through a copied row without entering the body."""
        while True:
            if kind(body) == CLOSURE:
                saved = self[body]
                entries = list(self.items(saved.env))
                if entries:
                    op, target, *_ = self.items(entries[0])
                    if self[op] == b".extract":
                        body = target
                        continue
                    if self[op] == b".extend" and entries[1:] == declarations:
                        # Replaying this layer would let the lambda capture its operand.
                        return body
                body, site = saved.value, saved.env
            if self.tag(body, site) != b".id":
                raise Abort("invalid lambda progress")
            body = self.lookup(site, self.identity(body, site))
            if body in (HOLE, LINKED):
                raise Abort("missing partial body")

    def extract(self, value: Ref, env: Ref) -> Ref:
        """A lazy view of a subtree. Ignore unfilled links at lookup time."""
        original = self.close(value, env)
        cell = self[original]
        if kind(original) == LAMBDA or cell.env == NIL:
            return original
        first = self[cell.env].left
        if self[self[first].left] == b".extract":
            return original
        view = self.seq(self.record(b".extract", original))
        return self.close(cell.value, view)

    def close(self, value: Ref, env: Ref) -> Ref:
        if kind(value) in (CLOSURE, LAMBDA):
            return value
        return self.put(Closure(value, env))

    def inspect(self, value: Ref, env: Ref, *, follow=True, focused=False,
                splice=False) -> tuple[Ref, Ref]:
        """Only a hole at the end of an alias chain can acquire a new link."""
        later = []
        while True:
            cell = self[value]
            if focused and kind(value) == LAMBDA:
                return value, NIL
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
                    elif result is not HOLE and kind(result) == CLOSURE:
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
