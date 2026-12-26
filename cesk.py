"""python3 cesk.py [-s] [1|2|3|'v0 tree']   -s waits for Enter before each step.
Trees use Python references. 0 is the leaf, bytes a fruit, (l,r) a fork.
S[C] and S[F] hold (tree, E). S[E] holds (parent, block). K holds saved binders.
P lists pending blocks by their E labels. A star marks a block past extraction.
Numbers after # refer to the eleven rules. Start at Machine.step.
"""
import re
import sys
from os import urandom

class Abort(Exception): pass
class Closure(str): pass
class Lambda(Closure): pass
NIL, UNDEF = "nil", "undefined"       # None means a hole

def require(test, message):
    if not test:
        raise Abort(message)


class Machine:
    def __init__(self, trace=False):
        self.S, self.names, self.trace = {}, {}, trace
        self.refs = {Closure: {}, Lambda: {}, str: {}}

    def step(self, t, E=0, K=()):
        """Return the next (control, environment, stack) or a closed value."""
        if type(t) is Closure:                       # 2. Install
            return (*self.S[t], K)
        match self.tag(t, E):
            case b".$":
                _, f, a = self.fields(t, E)
                return self.apply(f, a, K)
            case b".binder":                         # 6. Save and enter the RHS
                saved = self.close(t, E)
                _, clause, _ = self.fields(t, E)
                _, rhs = self.parts(*self.read(*clause, "clause"))
                if self.trace: print(f"    push {saved}    # 6")
                return (*self.read(*rhs, "result"), K + (saved,))
            case b".lambda":
                return self.deliver(self.evaluate(t, E), K)
            case _:
                return self.result(t, E, K)

    def result(self, t, E, K):                       # 11. Follow an id, leave code as a tree
        return self.deliver(self.close(*self.read(t, E, "result")), K)

    def deliver(self, v, K):
        if not K:
            return v
        if self.trace: print(f"    pop {K[-1]}, receive {v}    # 11,6")
        t, E = self.S[K[-1]]
        _, clause, (body, site) = self.fields(t, E)
        name, _ = self.parts(*self.read(*clause, "clause"))
        i = self.identity(*self.read(*name))
        return self.move(body, site, E), self.extend(E, {i: v}), K[:-1]

    def evaluate(self, t, E):                        # 4. Prepare every case
        _, header, *rows = self.fields(t, E)
        left, right = self.parts(*self.read(*header))
        i = self.identity(*self.read(*left))
        y, D = self.read(*right)
        ids = [i] if not y else [i, self.identity(y, D)]
        require(len(set(ids)) == len(ids), "duplicate parameter")
        fields = list(self.spine(t, E))[:-len(rows)]
        for row, site in rows:
            (p, R), body = self.parts(*self.read(row, site))
            kind, _ = self.read(p, R)
            require(kind in (b".*", b".leaf", b".fruit", b".fork"), "bad pattern")
            require(kind != b".fork" or len(ids) == 2, ".fork needs a split")
            u, base = self.open(*body)
            template = self.save(u, self.extend(base, dict.fromkeys(ids, NIL)))
            fields.append((self.move((p, template), R, site), site))
        tail, D = 0, fields[-1][1]                   # Preserve each list cell's site
        for item, site in reversed(fields):
            tail, D = List((item, self.move(tail, D, site))), site
        return self.save(tail, E, Lambda)

    def apply(self, f, a, K):                        # 5. Inspect the root even for .*
        for field in (f, a):
            require(self.tag(*field) not in (b".$", b".binder"), "expected atomic fields")
        A = self.close(*a)
        g, G = self.read(*f)
        tag = self.tag(g, G)
        if tag == b".intrinsic":
            _, op = self.fields(g, G)
            require(self.read(*op)[0] == b".unique", "unknown intrinsic")
            name, _ = self.read(A, 0)
            return self.deliver(self.close(self.issue(name), 0), K)
        fn = self.evaluate(g, G) if tag == b".lambda" else g
        require(isinstance(fn, Lambda), "expected lambda")
        _, _, *rows = self.fields(*self.S[fn])
        root, D = self.read(A, 0)
        kind = b".leaf" if root == 0 else b".fruit" if isinstance(root, bytes) else b".fork"
        for row in rows:
            pattern, (template, _) = self.parts(*self.read(*row))
            if self.read(*pattern)[0] in (kind, b".*"):
                break
        else:
            raise Abort("no matching case")
        if self.trace: print(f"    {kind.decode()} -> {template}    # 5 select")
        body, T = self.S[template]
        parent, reserved = self.S[T]
        if len(reserved) == 1:
            args = [A]
        elif kind == b".fork":
            args = [self.extract(self.close(*child)) for child in self.parts(root, D)]
        else:
            args = [A if kind == b".fruit" else UNDEF, UNDEF]
        case = self.save(body, self.extend(parent, dict(zip(reserved, args))))
        if self.trace: print(f"    open {case} for return    # 5,2,11")
        return self.result(case, 0, K)

    def lookup(self, i, E, P):                       # 7. Push up, scan oldest first
        start, marked = len(P), False
        while E:
            P.append((E, marked))
            E, block = self.S[E]
            marked = marked or not block
        slot = None
        for ref, _ in reversed(P[start:]):
            block = self.S[ref][1]
            if slot in (None, NIL):
                P.pop()
                if slot is None or not block:
                    slot = block.get(i)
            elif not block and slot != UNDEF:
                slot = self.extract(slot)
        return slot

    def read(self, t, E, use="field"):               # 8. Follow a binding with P
        P = []
        while True:
            t, E = self.open(t, E)
            tag = self.tag(t, E)
            if tag != b".id":
                break
            i = self.identity(t, E)
            slot = self.lookup(i, E, P)
            while slot is None and P:
                block = self.visible(*P.pop())
                slot = block.get(i)
                if slot == NIL:
                    return t, self.extend(E, block)
            if self.trace and use != "probe":
                path = ",".join(e + ("*" if mark else "") for e, mark in P)
                print(f"    >{E}, >{self.label(i)} -> {slot or 'hole'}    P=[{path}]    # 7,8")
            if slot == UNDEF:
                if use == "probe": return None, E    # An unread child supplies no tag
                raise Abort("undefined " + self.names[i])
            if slot in (None, NIL):
                return t, E
            t, E = slot, 0

        if isinstance(t, tuple) and tag != b".lambda" and use in ("clause", "result"):
            while P:                                 # 9. Attach pending blocks
                ref, marked = P.pop()
                if marked and use == "result":
                    continue
                if block := self.visible(ref, marked):
                    if self.trace: print(f"    carry block of {ref} onto {E}    # 9")
                    E = self.extend(E, block)
        return t, E

    def visible(self, E, marked):
        return {i: v for i, v in self.S[E][1].items() if not marked or v != NIL}

    def extract(self, v):                            # 10. Empty block
        t, E = self.S[v]
        if isinstance(v, Lambda) or not E or not self.S[E][1]:
            return v
        if self.trace: print(f"    extract {v}    # 10")
        return self.close(t, self.extend(E, {}))

    def close(self, t, E):                           # 1. Keep a value's saved site
        return t if isinstance(t, Closure) else self.save(t, E)

    def save(self, t, E, kind=Closure):              # A template always needs its own E
        table = self.refs[kind]
        if (t, E) not in table:
            ref = table[t, E] = kind(("F" if kind is Lambda else "C") + str(len(table)))
            self.S[ref] = t, E
            if self.trace:
                print(f"    {ref}[{E}]{{{self.show(t)}}}    #", 4 if kind is Lambda else 1)
        return table[t, E]

    def extend(self, E, block):                      # 3. Persistent environment
        table, key = self.refs[str], (E, tuple(block.items()))
        if key not in table:
            ref = table[key] = "E" + str(len(table) + 1)
            self.S[ref] = E, block
            if self.trace:
                slots = ",".join(f"{self.label(i)}={v}" for i, v in block.items())
                print(f"    {ref}[{E}|{slots}]    # 3")
        return table[key]

    def open(self, t, E):                            # 2. Cross one boundary
        if isinstance(t, Lambda): return t, self.S[t][1]
        return self.S[t] if isinstance(t, Closure) else (t, E)

    def move(self, t, site, dest):
        return t if site == dest else self.close(t, site)

    def parts(self, t, E):
        if isinstance(t, Lambda): t, E = self.S[t]
        require(isinstance(t, tuple), "expected fork")
        return (t[0], E), (t[1], E)

    def tag(self, t, E):
        if isinstance(t, tuple) and not isinstance(t[1], bytes):
            return self.read(t[0], E, "probe")[0]

    def spine(self, t, E):
        while t:
            head, tail = self.parts(t, E)
            yield head
            t, E = self.open(*tail)
            if isinstance(t, tuple):                 # Only a long enough tail can be an id
                rest = t[1]
                if isinstance(rest, Closure) or (isinstance(rest, tuple) and rest[1]):
                    t, E = self.read(t, E)

    def fields(self, t, E=0):
        t, E = self.open(t, E)
        require(t, "empty record")
        head, *items = self.spine(t, E)
        tag, _ = self.read(*head)
        require(isinstance(tag, bytes), "expected tag")
        width = 1 if tag == b".intrinsic" else 2
        if tag != b".$":
            for n in range(2, len(items) - width, 2):
                if not isinstance(self.read(*items[n-2])[0], bytes): break
                if self.read(*items[n])[0] == b".term":
                    items = items[n+1:]
                    break
        require(len(items) >= width if tag == b".lambda" else len(items) == width, "bad arity")
        return tag, *items

    def issue(self, name):
        require(isinstance(name, bytes), "expected UTF-8 fruit")
        i = urandom(16)
        try:
            self.names[i] = name.decode()
        except UnicodeDecodeError:
            raise Abort("invalid UTF-8 name") from None
        return cons([b".id", name, i])

    def identity(self, t, E):
        require(self.tag(t, E) == b".id", "expected identifier")
        _, name, key = self.fields(t, E)
        i, _ = self.read(*key)
        require(i in self.names and self.names[i].encode() == self.read(*name)[0], "invalid id")
        return i

    # A name declares only in an inline header or clause. A supplied one is data.
    def parse(self, text):
        free = {}

        def name(x, table):
            if x not in table:
                table[x] = self.issue(x.encode())
            return table[x]

        def lower(t, scope):
            if isinstance(t, str): return name(t, scope if t in scope else free)
            if not isinstance(t, tuple): return t
            if t[0] not in (b".lambda", b".binder"):
                if isinstance(t, List):
                    return cons([lower(x, scope) for x in unpack(t)[0]])
                return lower(t[0], scope), lower(t[1], scope)
            items, tail = unpack(t)
            start = next((n+1 for n in range(3, len(items)-2, 2) if items[n] == b".term"), 1)
            out = [lower(x, scope) for x in items[:start]]
            local = {}

            def declare(x):
                return name(x, local) if isinstance(x, str) else lower(x, scope)

            if start < len(items) and isinstance(items[start], tuple):
                x, y = items[start]
                if t[0] == b".lambda":
                    x, y = declare(x), declare(y)
                else:
                    x, y = declare(x), lower(y, scope)
                out.append(cons([x]) if not y and isinstance(items[start], List) else (x, y))
                start += 1
            inner = scope | local
            for row in items[start:]:
                if t[0] == b".binder": out.append(lower(row, inner))
                elif isinstance(row, tuple): out.append((lower(row[0], scope), lower(row[1], inner)))
                else: out.append(lower(row, scope))
            r = cons(out, lower(tail, scope))
            return r

        tokens = re.findall(r'~?\{[^{}]*\}|~[([]|[][(),~]|[^\s~{}()[\],#]+|#[^\n]*|\S', text)
        tokens = [x for x in reversed(tokens) if not x.startswith("#")]

        def item():
            tok = tokens.pop()
            if tok in ("[", "~(", "~["):
                xs = []
                while tokens[-1] != (")" if tok == "~(" else "]"):
                    if xs: require(tokens.pop() == ",", "expected comma")
                    xs.append(item())
                tokens.pop()
                if tok == "[": return cons(xs)
                require(len(xs) == 2, "expected two children")
                return tuple(xs)
            if tok == "~": return 0
            if tok.startswith("~{"): return bytes.fromhex(tok[2:-1])
            if tok.startswith("{") and tok.endswith("}"): return tok[1:-1].encode()
            if tok.startswith("."): return tok.encode()
            require(tok[0].isalpha() or tok[0] in "_$", "expected a name")
            return tok

        try:
            tree = item()
        except (IndexError, ValueError):
            raise Abort("invalid tree") from None
        require(not tokens, "extra input")
        return lower(tree, {})

    def label(self, i):
        x = self.names[i]
        return x if list(self.names.values()).count(x) == 1 else f"[.id,{{{x}}},{self.show(i)}]"

    def show(self, t):                               # Print without resolving any children
        match t:
            case 0: return "~"
            case Closure(): return t
            case bytes() if t in self.names: return "i" + str(list(self.names).index(t))
            case bytes() if not t.isascii() or not t.decode().isprintable():
                return "~{" + t.hex() + "}"
            case bytes(): return t.decode() if t.startswith(b".") else "{" + t.decode() + "}"
            case (b".id", (_, (i, 0))) if i in self.names: return self.label(i)
        if isinstance(t, List):
            items, tail = unpack(t)
            if not tail: return "[" + ",".join(map(self.show, items)) + "]"
        return f"~({self.show(t[0])},{self.show(t[1])})"

    def run(self, source, pause=False):
        state = (self.parse(source) if type(source) is str else source), 0, ()
        n = 0
        while isinstance(state, tuple):
            if self.trace:
                t, E, K = state
                n += 1
                match t:
                    case (b".$", (f, (a, 0))): control = f"{self.show(f)} >$ {self.show(a)}"
                    case _: control = ">" + self.show(t)
                print(f"{n:2}  >{E}, {control}    K=[{','.join(K)}]")
                if pause: input()
            state = self.step(*state)
        return state

    def print_term(self, term, width=72, raw_ids=False):
        ids = {} if raw_ids else {
            key: f"i{n}" for n, key in enumerate(self.names)
        }

        def fmt(t, depth=0):
            if isinstance(t, bytes):
                if t in ids:
                    return ids[t]
                try:
                    return repr(t.decode())
                except UnicodeDecodeError:
                    return repr(t)[1:]

            if isinstance(t, Closure):
                return f"{type(t).__name__}({t!r})"

            if not isinstance(t, tuple):
                return repr(t)

            opening, items, closing = "~(", t, ")"

            if isinstance(t, List):
                xs, tail = [], t
                while isinstance(tail, List):
                    head, tail = tail
                    xs.append(head)
                if tail == 0:
                    opening, items, closing = "[", xs, "]"

            parts = [fmt(x, depth + 1) for x in items]
            inline = opening + ", ".join(parts) + closing

            if "\n" not in inline and len(inline) + depth * 2 <= width:
                return inline

            pad = "  " * depth
            sep = ",\n" + pad + "  "
            return f"{opening}\n{pad}  {sep.join(parts)}\n{pad}{closing}"

        print(fmt(term))


class List(tuple): pass                              # Remember [] for printing

def cons(items, tail=0):
    for x in reversed(items):
        tail = List((x, tail))
    return tail

def unpack(t):
    items = []
    while isinstance(t, tuple):
        x, t = t
        items.append(x)
    return items, t


EXAMPLES = {
    # Inspect the returned binder. Its left child is .binder.
    "1": """[.binder,
               ~(p,[.$,[.lambda,~(c,t),~(.fork,[.binder,c,t])],~(~(x,.ok),[x])]),
               [.$,[.lambda,~(l,r),~(.fork,l)],p]]""",
    # Request p once with q = p. Now the left child is .ok. All eleven rules.
    "2": """[.binder,
               ~(p,[.$,[.lambda,~(c,t),~(.fork,[.binder,c,t])],~(~(x,.ok),[x])]),
               [.binder,~(q,p),[.$,[.lambda,~(l,r),~(.fork,l)],q]]]""",
    # Only q = p runs the saved call. Triage then reads undefined r before .*.
    "3": """[.binder,
               ~(p,[.$,[.lambda,~(l,r),~(.fruit,[.$,[.lambda,[x],~(.*,.safe)],r])],.a]),
               [.binder,~(q,p),q]]""",
}

if __name__ == "__main__":
    m = Machine(trace=True)
    arg = next((a for a in sys.argv[1:] if a != "-s"), "1")
    try:
        v = m.run(EXAMPLES.get(arg, arg), "-s" in sys.argv)
        t, E = m.S[v]
        print(f"=> {v}[{E}]{{{m.show(t)}}}    # 11")
    except Abort as e:
        sys.stdout.flush()
        sys.exit(f"abort: {e}")
