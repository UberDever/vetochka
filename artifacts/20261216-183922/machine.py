"""The unary v0 machine. Run python3 -B machine.py '[.$,[.lambda,[x],~[.*,x]],.a]'.

    >>> m = Machine()
    >>> tree = m.parse("[.$,[.lambda,[x],~[.*,x]],.a]")
    >>> tag, (f, F), (a, E) = m.fields(tree, 0)
    >>> tag, F, E
    (b'.$', 0, 0)
    >>> tag, header, *cases = m.fields(f, F)
    >>> tag, len(cases)
    (b'.lambda', 1)
    >>> body, env, stack = m.step(tree, 0, ())
    >>> m.s[m.step(body, env, stack)] == Closure(a, E)
    True

A step returns (control, environment, continuation) or a final value ref.
The store belongs to the machine. The pure effect is implicit.
"""
from pathlib import Path
import sys

# Reuse only parsing and cell operations from the earlier experiment.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261213-175805"))
try:
    from cells import Abort, Cells, Closure, Fork, Lambda
    from packed import PackedStore
    from syntax import parse, ParseError
finally:
    sys.path.pop(0)


class Machine:
    def __init__(self, store=None):
        self.s = s = Cells() if store is None else store
        # Private slot markers. A supplied value is always a closure or lambda.
        self.nil = s.put(s.run_id + b"nil")
        self.undefined = s.put(s.run_id + b"undefined")

    def parse(self, source):
        """Read one v0 trace term. Repeated names abbreviate the same issued ID."""
        s, names = self.s, {}

        def tree(node):
            match node:
                case ("leaf",): return 0
                case ("str" | "symbol", text): return s.put(text.encode())
                case ("bytes", text): return s.put(bytes.fromhex(text))
                case ("id", name):
                    if name not in names:
                        names[name] = s.issue(name.encode())
                    return names[name]
                case ("list", items): return s.seq(*map(tree, items))
                case ("nyad", [l, r]): return s.put(Fork(tree(l), tree(r)))
                case _: raise Abort("expected a v0 tree")

        _, forms = parse(source)
        if len(forms) != 1:
            raise Abort("expected one tree")
        return tree(forms[0])

    # 1-2. Only a closure changes the site of an ordinary subtree.
    def close(self, t, E):
        return t if isinstance(self.s[t], Closure) else self.s.put(Closure(t, E))

    def move(self, t, site, dest):
        return t if site == dest else self.close(t, site)

    def open(self, t, E):
        match self.s[t]:
            case Lambda(_, D): return t, D
            case Closure(u, D): return u, D
            case _: return t, E

    def parts(self, t, E):
        cell = self.s[t]
        if isinstance(cell, Lambda):
            cell, E = self.s[cell.value], cell.env
        if not isinstance(cell, Fork):
            raise Abort("expected a fork")
        return (cell.left, E), (cell.right, E)

    def tag(self, t, E):
        """Does this fork have a literal or computed fruit tag?"""
        pair = self.s[t]
        if not isinstance(pair, Fork) or isinstance(self.s[pair.right], bytes):
            return None
        # A missing child cannot supply a computed tag. A required tag is
        # read explicitly by fields, which aborts on an undefined identifier.
        head, _ = self.walk(pair.left, E, "field")
        if head is not None and isinstance(self.s[head], bytes):
            return self.s[head]
        return None

    def spine(self, t, E):
        """Yield the raw elements of a proper list at their individual sites."""
        while t:
            (head, E), (tail, _) = self.parts(t, E)
            yield head, E
            t, E = self.open(tail, E)
            # A suffix can itself be an identifier supplying the rest of the list.
            # A two-element suffix such as [.id,private] is too short to be one.
            if isinstance(self.s[t], Fork):
                rest = self.s[self.s[t].right]
                if isinstance(rest, Closure) or (isinstance(rest, Fork) and rest.right):
                    t, E = self.read(t, E)

    def fields(self, tree, E=0):
        """Return (tag, (field, site), ...). Payloads stay as references."""
        if isinstance(cell := self.s[tree], Closure):
            tree, E = cell.value, cell.env
        if not tree:
            raise Abort("expected a nonempty tagged list")
        elements = self.spine(tree, E)
        head, site = next(elements)
        tag_ref, _ = self.read(head, site)
        tag = self.s[tag_ref]
        if not isinstance(tag, bytes):
            raise Abort("expected a tagged list")
        payload = list(elements)
        if tag != b".$":
            # Metadata comes in key/value pairs followed by .term.
            minimum = 1 if tag == b".intrinsic" else 2
            for n in range(2, len(payload) - minimum, 2):
                key, _ = self.read(*payload[n - 2])
                if not isinstance(self.s[key], bytes):
                    break
                end, _ = self.read(*payload[n])
                if self.s[end] == b".term":
                    payload = payload[n + 1:]
                    break
        arity = {b".$": 2, b".binder": 2, b".id": 2, b".intrinsic": 1}
        if tag in arity and len(payload) != arity[tag]:
            raise Abort(f"invalid {tag!r} fields")
        if tag == b".lambda" and len(payload) < 2:
            raise Abort("lambda needs a parameter and at least one case")
        return tag, *payload

    # 3. E = ~[parent, [[identity, slot], ...]]
    def extend(self, E, slots):
        block = self.s.seq(*(self.s.seq(i, v) for i, v in slots))
        return self.s.put(Fork(E, block))

    def slots(self, block, marked=False):
        entries = dict(tuple(self.s.items(pair)) for pair in self.s.items(block))
        if marked:
            return {i: v for i, v in entries.items() if v != self.nil}
        return entries

    # 4. Evaluate a lambda tree. Only the body gets the reservation block.
    def identity(self, t, E):
        tag, *payload = self.fields(t, E)
        if tag != b".id":
            raise Abort("expected an identifier")
        name, private = (self.read(*field)[0] for field in payload)
        if private not in self.s.issued or self.s.issued[private] != self.s[name]:
            raise Abort("invalid identifier")
        return private

    def parameters(self, header):
        left, right = self.parts(*self.read(*header))
        i = self.identity(*self.read(*left))
        y, D = self.read(*right)
        if y == 0:
            return [i]
        j = self.identity(y, D)
        if i == j:
            raise Abort("duplicate parameter")
        return [i, j]

    def case(self, row):
        pattern, body = self.parts(*self.read(*row))
        p, _ = self.read(*pattern)
        return self.s[p], pattern, body

    def evaluate(self, tree, E):
        s = self.s
        _, header, *cases = self.fields(tree, E)
        ids = self.parameters(header)
        reserved = [(i, self.nil) for i in ids]
        fields = list(self.spine(tree, E))[:-len(cases)]
        for row, site in cases:
            kind, (pattern, R), body = self.case((row, site))
            if kind not in (b".*", b".leaf", b".fruit", b".fork"):
                raise Abort("invalid case pattern")
            if kind == b".fork" and len(ids) != 2:
                raise Abort(".fork requires a split")
            t, base = self.open(*body)
            template = s.put(Closure(t, self.extend(base, reserved)))
            pair = s.put(Fork(pattern, template))
            fields.append((self.move(pair, R, site), site))

        # Keep the original tag, metadata and header. Move each changed tail once.
        tail, D = 0, fields[-1][1]
        for field, site in reversed(fields):
            tail = s.put(Fork(field, self.move(tail, D, site)))
            D = site
        return s.put(Lambda(tail, E))

    # 5. Apply. Inspect the root before matching, even for .* and [x].
    def apply(self, callee, operand, K):
        s = self.s
        for field in (callee, operand):
            if self.tag(*field) in (b".$", b".binder"):
                raise Abort("expected atomic fields")
        A = self.close(*operand)
        g, G = self.read(*callee)
        tag = self.tag(g, G)
        if tag == b".intrinsic":
            _, op = self.fields(g, G)
            if s[self.read(*op)[0]] != b".unique":
                raise Abort("unknown intrinsic")
            name, _ = self.read(A, 0)
            return self.deliver(self.close(s.issue(s[name]), 0), K)
        if tag == b".lambda":
            g = self.evaluate(g, G)
        fn = s[g]
        if not isinstance(fn, Lambda):
            raise Abort("expected a lambda or intrinsic")

        _, _, *cases = self.fields(fn.value, fn.env)
        root, D = self.read(A, 0)
        match s[root]:
            case None: kind = b".leaf"
            case bytes(): kind = b".fruit"
            case _: kind = b".fork"
        for row in cases:
            pattern, _, (template, _) = self.case(row)
            if pattern in (b".*", kind):
                break
        else:
            raise Abort("no matching case")

        body = s[template]
        T = s[body.env]
        ids = self.slots(T.right).keys()
        if len(ids) == 1:
            args = [A]
        elif kind == b".leaf":
            args = [self.undefined, self.undefined]
        elif kind == b".fruit":
            args = [A, self.undefined]
        else:
            args = [self.extract(self.close(*child)) for child in self.parts(root, D)]
        env = self.extend(T.left, zip(ids, args))
        case = s.put(Closure(body.value, env))
        return s[case].value, s[case].env, K

    # 6, 11. Only binders wait for a result. Resume the saved binder at its body.
    def deliver(self, V, K):
        if not K:
            return V
        saved = self.s[K[-1]]
        E = saved.env
        _, clause, (body, site) = self.fields(saved.value, E)
        name, _ = self.parts(*self.read(*clause, "clause"))
        i = self.identity(*self.read(*name))
        return self.move(body, site, E), self.extend(E, [(i, V)]), K[:-1]

    # 7. P ends just below the block that supplied the value.
    def lookup(self, i, E, P=()):
        path, marked = list(P), False
        while E:
            node = self.s[E]
            path.append((node.right, marked))
            marked = marked or node.right == 0
            E = node.left

        slot, cut = None, len(P)
        for n in range(len(path) - 1, len(P) - 1, -1):
            block, _ = path[n]
            if slot is None:
                slot, cut = self.slots(block).get(i), n
            elif slot == self.nil:
                slot, cut = (self.nil if block else None), n
            elif not block and slot != self.undefined:
                slot = self.extract(slot)
        return slot, tuple(path[:cut])

    # 8-9. A field starts a fresh read. Only following a binding retains P.
    def read(self, t, E, use="field"):
        ref, site = self.walk(t, E, use)
        if ref is None:
            raise Abort("undefined " + self.s.issued[site].decode())
        return ref, site

    def walk(self, t, E, use):
        """Return (ref, site) or (None, identity) for an undefined slot."""
        P = ()
        while True:
            t, E = self.open(t, E)
            if not isinstance(self.s[t], Fork):
                return t, E
            tag = self.tag(t, E)
            if tag != b".id":
                if use != "field" and tag != b".lambda":
                    for block, marked in reversed(P):
                        if marked and use == "result":
                            continue
                        slots = self.slots(block, marked)
                        if slots:
                            E = self.extend(E, slots.items())
                return t, E

            i = self.identity(t, E)
            slot, P = self.lookup(i, E, P)
            while slot is None and P:
                block, marked = P[-1]
                P = P[:-1]
                slot = self.slots(block, marked).get(i)
                if slot == self.nil:
                    return t, self.s.put(Fork(E, block))
            if slot == self.undefined:
                return None, i
            if slot is None or slot == self.nil:
                return t, E
            t, E = slot, 0

    # 10. Only splitting starts extraction. An empty block propagates it.
    def extract(self, V):
        cell = self.s[V]
        if isinstance(cell, Lambda) or not cell.env or not self.s[cell.env].right:
            return V
        return self.close(cell.value, self.extend(cell.env, []))

    def step(self, t, E=0, K=()):
        cell = self.s[t]
        if type(cell) is Closure:
            return cell.value, cell.env, K
        tag = self.tag(t, E)
        if tag == b".$":
            _, callee, operand = self.fields(t, E)
            return self.apply(callee, operand, K)
        if tag == b".binder":
            _, clause, _ = self.fields(t, E)
            saved = self.close(t, E)
            _, (rhs, D) = self.parts(*self.read(*clause, "clause"))
            return rhs, D, K + (saved,)

        # 11. Code reached through an identifier is returned as data.
        u, D = self.read(t, E, "result")
        V = self.evaluate(u, D) if self.tag(u, D) == b".lambda" else self.close(u, D)
        return self.deliver(V, K)

    def run(self, tree, E=0, trace=None):
        state = (tree, E, ())
        while isinstance(state, tuple):
            if trace:
                trace(state)
            state = self.step(*state)
        return state


if __name__ == "__main__":
    def trace(state):
        control, env, stack = state
        print(f">r{env}, >r{control}  K={list(stack)}")

    m = Machine()
    try:
        tree = m.parse(sys.argv[1] if len(sys.argv) > 1 else "[.$,[.lambda,[x],~[.*,x]],.a]")
        answer = m.run(tree, trace=trace)
        value = m.s[answer]
        print(f"r{answer} = {value}", m.s[value.value])
    except (Abort, ParseError) as error:
        sys.exit(f"abort: {error}")
