"""Immutable v0 cells and readers for the experiment's tree layouts.

Store supplies inspect, close and extract for crossing closure boundaries.
"""
from dataclasses import dataclass
from uuid import uuid4

Ref = int
NIL = 0
APPLICATIONS = (b".$", b"$")  # both spellings in the working draft


# Low bits of a machine reference (19.11.26, 4). The Python heap uses
# unbounded slot indices. Only the packed representation needs indirection.
KIND_BITS = 3
KIND_MASK = 0b111
LEAF, FORK, FRUIT, INDIRECT, INLINE_FRUIT, KNOWN_FRUIT, CLOSURE, LAMBDA = range(8)


def kind(ref: Ref) -> int:
    return ref & KIND_MASK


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


@dataclass(frozen=True)
class Lambda(Closure):
    """Runtime result of evaluating a lambda tree or partially applying a lambda."""


_KINDS = {type(None): LEAF, Fork: FORK, bytes: FRUIT, Closure: CLOSURE, Lambda: LAMBDA}


class Cells:
    def __init__(self):
        self.cells = [None]
        self.refs = {}
        self.issued = {}
        self.progress = {NIL: NIL}  # private fruit ref -> proper list ref
        self.run_id = uuid4().bytes

    def __getitem__(self, ref):
        if not isinstance(ref, int) or not 0 <= ref >> KIND_BITS < len(self.cells):
            raise Abort(f"unknown reference {ref!r}")
        cell = self.cells[ref >> KIND_BITS]
        if kind(ref) != _KINDS[type(cell)]:
            raise Abort(f"invalid cell tag on reference {ref}")
        return cell

    def put(self, cell):
        if cell is None:
            return NIL
        if cell not in self.refs:
            self.refs[cell] = (len(self.cells) << KIND_BITS) | _KINDS[type(cell)]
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

    def structure(self, ref, env, *, splice=False):
        """Read a structural position without walking its children as expressions."""
        ref, env = self.inspect(ref, env, follow=False)
        pair = self[ref]
        # A list suffix such as [.id, private] can itself start with
        # the tag when the spelling is ".id". An ID needs two fields.
        if isinstance(pair, Fork):
            tail = self[pair.right]
            if isinstance(tail, Closure) or (isinstance(tail, Fork) and tail.right != NIL):
                return self.inspect(ref, env, splice=splice)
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
        # A marker candidate can be a case row. Read its head without
        # probing its right child, which is an unevaluated body.
        for i in range(3, len(record), 2):
            marker, _ = self.inspect(record[i], env)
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

    def binder_tree(self, ref, site):
        head, fields = self.split(ref, site)
        if len(fields) != 2:
            raise Abort("expected clauses and body")
        # Retain a computed tag at its original site on resumption.
        if not isinstance(self[head[0]], bytes):
            head[0] = self.close(head[0], site)
        clauses, body = fields
        cursor, env = self.structure(clauses, site, splice=True)
        if cursor == NIL:
            return head, None, NIL, body

        spine = self[cursor]
        if not isinstance(spine, Fork):
            raise Abort("invalid binder list")
        clause, scope = self.structure(spine.left, env, splice=True)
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
            tree, env = self.structure(ref, env)
            if tree == NIL:
                return
            pair = self[tree]
            if not isinstance(pair, Fork):
                raise Abort("expected a list")
            yield pair.left, env
            ref = pair.right

    def issue(self, spelling):
        if not isinstance(spelling, bytes):
            raise Abort("expected name bytes")
        try:
            spelling.decode()
        except UnicodeDecodeError:
            raise Abort("invalid UTF-8 name") from None
        private = self.put(self.run_id + len(self.issued).to_bytes(8, "big"))
        self.issued[private] = spelling
        return self.record(b".id", self.put(spelling), private)

    def identity(self, value, env):
        value, env = self.inspect(value, env, follow=False)
        if self.tag(value, env) != b".id":
            raise Abort("expected an identifier")
        fields = self.fields(value, env)
        if len(fields) != 2:
            raise Abort("invalid identifier")
        spelling, private = (self.inspect(field, env)[0] for field in fields)
        if private not in self.issued or self.issued[private] != self[spelling]:
            raise Abort("invalid identifier spelling or private field")
        return private

    def declaration(self, item, env):
        # Authored parameters already have fresh identities from lowering.
        # Resolve every slot at its own site, including inline tree fields.
        value, scope = self.inspect(item, env, focused=True)
        return self.identity(value, scope)

    def save_progress(self, args):
        if not args:
            return NIL
        operands = self.seq(*args)
        private = self.put(self.run_id + b"p" + operands.to_bytes(8, "big"))
        self.progress[private] = operands
        return private

    def lambda_tree_fields(self, ref, env):
        if self.tag(ref, env) != b".lambda":
            raise Abort("callee is not a lambda")
        head, fields = self.split(ref, env)
        if len(fields) < 3:
            raise Abort("lambda tree needs a header and at least one row")
        private, header, *rows = fields
        positions = []
        for group, site in self.elements(header, env):
            names = [self.declaration(item, ctx)
                     for item, ctx in self.elements(group, site)]
            if len(names) not in (1, 2):
                raise Abort("expected one or two names per position")
            positions.append(names)

        private, _ = self.inspect(private, env)
        if private not in self.progress:
            raise Abort("invalid lambda progress")
        args = list(self.items(self.progress[private]))
        if len(args) >= len(positions):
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
        return b".fork", (self.extract(pair.left, env), self.extract(pair.right, env))
