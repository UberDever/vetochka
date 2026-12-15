"""Private environment for the unary v0 experiment. No changes to cell kinds.

  environment   ~  |  ~[parent_env, block]
  block         ~  |  [slot, ...]                      (Uniform)
                ~  |  [.call, slot, ...]  |  [.local, slot, ...]  (earlier variants)
  slot          [identity]  |  [identity, value_ref]

The empty block projects an extracted environment. Slots are private: [i]
denotes a missing target. [i,~] contains a supplied leaf.
"""
from dataclasses import dataclass

from cells import Abort, Closure, Fork, LAMBDA, CLOSURE, NIL, Ref, kind
from cesk import HOLE, LINKED

CALL, LOCAL = b".call", b".local"


@dataclass(slots=True)
class _BlockRef:
    ref: Ref
    projected: bool


class Layers:
    def __init__(self):
        super().__init__()
        # Scratch space shared by reads on this store. Only indices below
        # _top are live. Reuse the slots when the next read walks a parent.
        self._blocks: list[_BlockRef] = []
        self._top = 0

    def pack(self, mode, slots):
        return self.record(mode, *slots)

    def slots(self, block):
        return self.items(self[block].right)

    def propagates(self, block):
        return self[self[block].left] == CALL

    def layer(self, parent, mode, pairs):
        slots = [self.seq(i) if v is LINKED else self.seq(i, v) for i, v in pairs]
        if not slots:
            return parent
        return self.put(Fork(parent, self.pack(mode, slots)))

    def reserve(self, parent, keys):
        return self.layer(parent, CALL, ((i, LINKED) for i in keys))

    def base(self, prepared):
        return self[prepared].left

    def supply(self, prepared, keys, values):
        # Replace this case's whole block. Never edit the prepared lambda.
        parent = self.base(prepared)
        return self.layer(parent, CALL,
                          ((k, values[j] if j < len(values) else LINKED)
                           for j, k in enumerate(keys)))

    def local(self, parent, pairs):
        return self.layer(parent, LOCAL, pairs)

    def extract(self, value, env):
        ref = self.close(value, env)
        if kind(ref) == LAMBDA:
            return ref
        cell = self[ref]
        if not cell.env or not self[cell.env].right:
            return ref
        view = self.put(Fork(cell.env, NIL))
        return self.close(cell.value, view)

    def slot(self, block, key):
        for slot in self.slots(block):
            pair = self[slot]
            if pair.left == key:
                return self[pair.right].left if pair.right else LINKED
        return HOLE

    def lookup(self, env, identity, later=None):
        """Standalone lookup. Copy out pending refs only if explicitly requested."""
        base = self._top
        try:
            result = self._lookup(env, identity)
            if later is not None:
                for i in range(base, self._top):
                    entry = self._blocks[i]
                    if entry.ref != NIL:
                        later.append((entry.ref, entry.projected))
            return result
        finally:
            self._top = base

    def _lookup(self, env, identity):
        if env == NIL:
            return HOLE
        # The parent path doubles as the pending stack. Each lookup marks
        # extraction boundaries independently, even along an alias chain.
        base = self._top
        projected = False
        while env:
            pair = self[env]
            if self._top == len(self._blocks):
                self._blocks.append(_BlockRef(pair.right, projected))
            else:
                entry = self._blocks[self._top]
                entry.ref = pair.right
                entry.projected = projected
            self._top += 1
            if pair.right == NIL:
                projected = True
            env = pair.left

        # Oldest visible slot wins. Project only after preceding layers
        # have settled their conflicts. Newer layers can fill a resulting hole.
        result = HOLE
        keep = base
        for n in range(self._top - 1, base - 1, -1):
            block = self._blocks[n].ref
            if block == NIL:
                if result is LINKED:
                    result = HOLE
                elif result is not HOLE and kind(result) == CLOSURE:
                    result = self.extract(result, NIL)
            elif result is HOLE:
                result = self.slot(block, identity)
                if result is not HOLE and result is not LINKED:
                    keep = n

        # Discard the supplying block and its parents. A hole or link
        # contributes nothing to the enclosing read.
        self._top = keep
        return result

    def _pending(self, base):
        while self._top > base:
            self._top -= 1
            entry = self._blocks[self._top]
            if entry.ref != NIL:
                yield entry

    def attach(self, env, block, projected):
        if not projected:
            return self.put(Fork(env, block))
        # A spliced clause keeps values across extraction, but loses reservations.
        pairs = (self[s] for s in self.slots(block))
        return self.local(env, ((p.left, self[p.right].left) for p in pairs if p.right))

    def inspect(self, value, env, *, follow=True, focused=False, splice=False):
        # Reading a tag or identifier field can start a nested inspection.
        base = self._top
        try:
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
                    carry = splice or (focused and tag != b".lambda")
                    if carry and self._top > base and isinstance(cell, Fork):
                        for entry in self._pending(base):
                            block, projected = entry.ref, entry.projected
                            if splice or (not projected and self.propagates(block)):
                                env = self.attach(env, block, projected)
                    return value, env

                key = self.identity(value, env)
                target = self._lookup(env, key)
                if target is HOLE and self._top > base:
                    for entry in self._pending(base):
                        block, projected = entry.ref, entry.projected
                        target = self.slot(block, key)
                        if target is LINKED:
                            if projected:
                                target = HOLE
                                continue
                            env = self.attach(env, block, False)
                        if target is not HOLE:
                            break
                if target is LINKED and focused:
                    raise Abort(f"unbound identifier {self.issued[key].decode()}")
                if target in (HOLE, LINKED):
                    return value, env
                value = target
        finally:
            self._top = base


class Deferred(Layers):
    """The parameter pair represents the reservation until application."""
    def reserve(self, parent, keys):
        return parent

    def base(self, prepared):
        return prepared


class Uniform(Layers):
    """Calls and binders can both fill holes inside a returned pair."""
    def pack(self, mode, slots):
        return self.seq(*slots)

    def slots(self, block):
        return self.items(block)

    def propagates(self, block):
        return True
