"""Private environment for the unary v0 experiment. No changes to cell kinds.

  environment   ~  |  ~[parent_env, block]
  block         ~  |  [.call, slot, ...]  |  [.local, slot, ...]
  slot          [identity]  |  [identity, value_ref]

The empty block projects an extracted environment. Slots are private: [i]
denotes a missing target. [i,~] contains a supplied leaf.
"""
from cells import Abort, Closure, Fork, LAMBDA, CLOSURE, NIL, kind
from cesk import HOLE, LINKED

CALL, LOCAL = b".call", b".local"


class Layers:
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
        # Oldest visible slot wins. Project only after preceding layers
        # have settled their conflicts. Newer layers can fill a resulting hole.
        path = []
        while env:
            pair = self[env]
            path.append(pair.right)
            env = pair.left
        result = HOLE
        for n in range(len(path) - 1, -1, -1):
            block = path[n]
            if block == NIL:
                if result is LINKED:
                    result = HOLE
                elif result is not HOLE and kind(result) == CLOSURE:
                    result = self.extract(result, NIL)
            elif result is HOLE:
                result = self.slot(block, identity)
                if result is not HOLE:
                    source = n

        # A binding's own layer cannot capture its operand. Save only
        # intervening layers, in the order needed by inspect's retry stack.
        if later is not None and result not in (HOLE, LINKED):
            projected = False
            for block in path[:source]:
                if block == NIL:
                    projected = True
                else:
                    later.append((block, projected))
        return result

    def attach(self, env, block, projected):
        if not projected:
            return self.put(Fork(env, block))
        # Extraction removes reservations and the call's power to link
        # inside a returned fork. A spliced clause still needs its values.
        pairs = (self[s] for s in self.slots(block))
        return self.local(env, ((p.left, self[p.right].left) for p in pairs if p.right))

    def inspect(self, value, env, *, follow=True, focused=False, splice=False):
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
                if isinstance(cell, Fork) and (splice or (focused and tag != b".lambda")):
                    for block, projected in reversed(later):
                        if splice or (not projected and self.propagates(block)):
                            env = self.attach(env, block, projected)
                return value, env

            key = self.identity(value, env)
            target = self.lookup(env, key, later)
            while target is HOLE and later:
                block, projected = later.pop()
                target = self.slot(block, key)
                if target is LINKED:
                    if projected:
                        target = HOLE
                    else:
                        env = self.attach(env, block, False)
            if target is LINKED and focused:
                raise Abort(f"unbound identifier {self.issued[key].decode()}")
            if target in (HOLE, LINKED):
                return value, env
            value = target


class Deferred(Layers):
    """The parameter pair represents the reservation until application."""
    def reserve(self, parent, keys):
        return parent

    def base(self, prepared):
        return prepared


class Uniform(Layers):
    """Semantic alternative. A binder can also fill holes inside a returned pair."""
    def pack(self, mode, slots):
        return self.seq(*slots)

    def slots(self, block):
        return self.items(block)

    def propagates(self, block):
        return True
