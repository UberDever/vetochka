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

    def structure(self, ref, env):
        """Read a structural position without walking its children as expressions."""
        ref, env = self.inspect(ref, env, follow=False)
        pair = self[ref]
        # An identifier needs a payload slot. In particular, [operand] is
        # the last cons of a list, even if operand itself denotes .id.
        if isinstance(pair, Fork) and isinstance(self[pair.right], (Fork, Closure)):
            return self.inspect(ref, env)
        return ref, env

    def tag(self, ref, env=NIL):
        pair = self[ref]
        if isinstance(pair, Fork):
            head, _ = self.structure(pair.left, env)
            return self[head]
        return None

    def split(self, ref, env=NIL):
        """Keep the original head when constructing a partial or binder suffix."""
        pair = self[ref]
        record = [pair.left]
        for field, site in self.elements(pair.right, env):
            record.append(field if site == env else self.close(field, site))
        for i in range(3, len(record), 2):
            marker, _ = self.structure(record[i], env)
            if self[marker] == b".term":
                return record[:i + 1], record[i + 1:]
        return record[:1], record[1:]

    def fields(self, ref, env=NIL):
        return self.split(ref, env)[1]

    def application(self, ref, env=NIL):
        fields = self.fields(ref, env)
        if len(fields) != 2:
            raise Abort("expected a unary application")
        callee, operand = fields
        # A closed application is valid data in an operand position.
        raw, site = self.inspect(callee, env, follow=False)
        for field, scope in ((raw, site), (operand, env)):
            if self.tag(field, scope) in (*APPLICATIONS, b".binder"):
                raise Abort("expected ANF fields")
        return callee, operand

    def binder(self, ref, site):
        head, fields = self.split(ref, site)
        if len(fields) != 2:
            raise Abort("expected clauses and body")
        # A new binding may shadow the name used for the binder's own tag.
        if not isinstance(self[head[0]], bytes):
            head[0] = self.close(head[0], site)
        clauses, body = fields
        cursor, env = self.structure(clauses, site)
        if cursor == NIL:
            return head, None, NIL, body

        spine = self[cursor]
        if not isinstance(spine, Fork):
            raise Abort("invalid binder list")
        clause, scope = self.structure(spine.left, env)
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

    def elements(self, ref, env, *, capture=False):
        supplied = False
        while True:
            tree, env = self.structure(ref, env)
            supplied = supplied or tree != ref
            if tree == NIL:
                return
            pair = self[tree]
            if not isinstance(pair, Fork):
                raise Abort("expected a list")
            item = self.close(pair.left, env) if capture and supplied else pair.left
            yield item, env
            ref = pair.right

    def name_of(self, value, env):
        value, env = self.inspect(value, env, follow=False)
        if self.tag(value, env) != b".id":
            raise Abort("expected an identifier")
        fields = self.fields(value, env)
        if len(fields) != 1:
            raise Abort("invalid identifier")
        payload, _ = self.inspect(fields[0], env)
        name = self[payload]
        if not isinstance(name, bytes):
            raise Abort("expected name bytes")
        try:
            name.decode()
        except UnicodeDecodeError:
            raise Abort("invalid UTF-8 name") from None
        return name

    def declaration(self, item, env):
        # A written slot declares its name. A supplied slot carries the
        # environment in which the header or clause list was assembled.
        if not isinstance(self[item], Closure):
            return self.name_of(item, env)
        value, scope = self.inspect(item, env, focused=True)
        self.name_of(value, scope)  # Reject a supplied non-identifier.
        return Closure(value, scope)

    def lambda_fields(self, ref, env):
        if self.tag(ref, env) != b".lambda":
            raise Abort("callee is not a lambda")
        head, fields = self.split(ref, env)
        if len(fields) < 3:
            raise Abort("lambda needs a header and at least one row")
        private, header, *rows = fields
        positions = []
        for group, site in self.elements(header, env, capture=True):
            names = [self.declaration(item, ctx)
                     for item, ctx in self.elements(group, site, capture=True)]
            if len(names) not in (1, 2):
                raise Abort("expected one or two names per position")
            positions.append(names)

        # Provisional private encoding. List length gives the supplied count.
        args = [arg for arg, _ in self.elements(private, env)]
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
