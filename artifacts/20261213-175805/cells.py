"""Immutable v0 cells and readers for the experiment's tree layouts.

Store supplies inspect and close for fields that cross closure boundaries.
"""
from dataclasses import dataclass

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


class Cells:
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


    def application(self, ref):
        fields = self.fields(ref)
        if len(fields) != 2:
            raise Abort("expected a unary application")
        callee, operand = fields
        # A closed application is valid data in an operand position.
        raw, _ = self.inspect(callee, NIL, follow=False)
        for field in (raw, operand):
            if self.tag(field) in (*APPLICATIONS, b".binder"):
                raise Abort("expected ANF fields")
        return callee, operand

    def binder(self, ref, site):
        head, fields = self.split(ref)
        if len(fields) != 2:
            raise Abort("expected clauses and body")
        clauses, body = fields
        cursor, env = self.inspect(clauses, site)
        if cursor == NIL:
            return head, None, NIL, body

        spine = self[cursor]
        if not isinstance(spine, Fork):
            raise Abort("invalid binder list")
        clause, scope = self.inspect(spine.left, env)
        pair = self[clause]
        if not isinstance(pair, Fork):
            raise Abort("invalid binder clause")

        # A raw tail will use the next prefix. Preserve any captured site.
        tail = spine.right
        if tail and (cursor != clauses or env != site):
            tail = self.close(tail, env)
        if clause != spine.left or scope != site or cursor != clauses:
            pair = Fork(self.close(pair.left, scope), self.close(pair.right, scope))
        return head, pair, tail, body

    def elements(self, ref, env):
        while True:
            ref, env = self.inspect(ref, env)
            if ref == NIL:
                return
            pair = self[ref]
            if not isinstance(pair, Fork):
                raise Abort("expected a list")
            yield pair.left, env
            ref = pair.right

    def name_of(self, value, env):
        value, env = self.inspect(value, env, follow=False)
        if self.tag(value) != b".id":
            raise Abort("expected an identifier")
        fields = self.fields(value)
        if len(fields) != 1:
            raise Abort("invalid identifier")
        payload = fields[0]
        if self.tag(payload) == b".id":
            payload = self.computed_name(payload, env)
        payload, _ = self.inspect(payload, env)
        name = self[payload]
        if not isinstance(name, bytes):
            raise Abort("expected name bytes")
        try:
            name.decode()
        except UnicodeDecodeError:
            raise Abort("invalid UTF-8 name") from None
        return name

    def computed_name(self, payload, env):
        """Provisional builder-first rule from the original experiment.

        This also prefers an outer spelling over a same-named local parameter.
        The two cases are tracked in the devlog for a separate scope decision.
        """
        if not env or self.tag(self[env].left) != b".extend":
            return payload
        parent, = self.fields(self[env].left)
        tree, defining = self.inspect(parent, NIL, follow=False)
        if self.tag(tree) != b".lambda":
            return payload
        spelling, _ = self.inspect(payload, defining)
        return spelling if isinstance(self[spelling], bytes) else payload

    def lambda_fields(self, ref, env):
        if self.tag(ref) != b".lambda":
            raise Abort("callee is not a lambda")
        head, fields = self.split(ref)
        if len(fields) < 3:
            raise Abort("lambda needs a header and at least one row")
        private, header, *rows = fields
        positions = []
        for group, site in self.elements(header, env):
            names = [self.name_of(item, ctx)
                     for item, ctx in self.elements(group, site)]
            if len(names) not in (1, 2):
                raise Abort("expected one or two names per position")
            positions.append(names)

        # Provisional private encoding. List length gives the supplied count.
        args = list(self.items(private))
        if len(args) >= len(positions) or any(not isinstance(self[a], Closure) for a in args):
            raise Abort("invalid lambda progress")
        return head, header, positions, args, rows

    def row(self, row, env, positions):
        arm, site = self.inspect(row, env)
        pair = self[arm]
        if not isinstance(pair, Fork):
            raise Abort("expected a case pair")
        patterns = []
        for ref, scope in self.elements(pair.left, site):
            pattern, _ = self.inspect(ref, scope)
            patterns.append(self[pattern])
        if len(patterns) != len(positions):
            raise Abort("row must cover every position")
        for pattern, group in zip(patterns, positions):
            if pattern not in (b".*", b".fork", b".fruit", b".leaf"):
                raise Abort("unknown shape")
            if pattern == b".fork" and len(group) != 2:
                raise Abort(".fork requires a two-name position")
        return patterns, pair, site

    def shape(self, arg):
        ref, env = self.inspect(arg, NIL)
        if ref == NIL:
            return b".leaf", ()
        if isinstance(self[ref], bytes):
            return b".fruit", (arg,)
        pair = self[ref]
        return b".fork", (self.close(pair.left, env), self.close(pair.right, env))
