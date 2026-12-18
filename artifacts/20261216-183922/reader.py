"""Resolve lexical names while lowering unary v0 into cells."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261213-175805"))
try:
    from cells import Abort, Fork
    from syntax import Parser, ParseError, lex
finally:
    sys.path.pop(0)


class V0Parser(Parser):
    def primary(self, layout):
        # Recognize glued ~( before the shared parser turns it into a call.
        # The shared parser also accepts ~[l,r] from the archived traces.
        token = self.peek()
        if token.kind == "LEAF" and self.peek(1).kind == "LPAREN" and not self.peek(1).ws:
            self.next()
            self.next()
            children = self.comma_list("RPAREN")
            self.expect("RPAREN")
            if len(children) != 2:
                self.err("expected two fork children", token)
            return "nyad", children
        return super().primary(layout)


def parse(text):
    return V0Parser(lex(text)).source()


def fruit(node):
    match node:
        case ("str" | "symbol", text): return text.encode()
        case ("bytes", text): return bytes.fromhex(text)


def pair(node):
    """Split only a literal pair. A reference supplies its pair at runtime."""
    match node:
        case ("nyad", [left, right]): return left, right
        case ("list", [left, *rest]): return left, ("list", rest)


def lower(s, root):
    free = {}

    def tree(node, scope):
        if (literal := fruit(node)) is not None:
            return s.put(literal)
        match node:
            case ("leaf",): return 0
            case ("id", name):
                if name in scope:
                    return scope[name]
                if name not in free:
                    free[name] = s.issue(name.encode())
                return free[name]
            case ("nyad", [tag, tail]) if fruit(tag) in (b".binder", b".lambda"):
                # The same control list can be written out as forks.
                items = [tag]
                while tail[0] == "nyad" and len(tail[1]) == 2:
                    head, tail = tail[1]
                    items.append(head)
                if tail[0] == "list":
                    return s.seq(*control(items + tail[1], scope))
                rest = tree(tail, scope)
                for item in reversed(control(items, scope)):
                    rest = s.put(Fork(item, rest))
                return rest
            case ("nyad", [left, right]):
                return s.put(Fork(tree(left, scope), tree(right, scope)))
            case ("list", items):
                if items and fruit(items[0]) in (b".binder", b".lambda"):
                    return s.seq(*control(items, scope))
                return s.seq(*(tree(item, scope) for item in items))
            case _: raise Abort("expected a v0 tree")

    def control(items, outer):
        start = 1
        for n in range(3, len(items) - 2, 2):
            if fruit(items[n]) == b".term":
                start = n + 1
                break
        head = [tree(item, outer) for item in items[:start]]
        fields = items[start:]
        clause = pair(fields[0]) if fields else None
        if clause is None:
            # Supplied header or clause. Its contents already have identities.
            return head + [tree(item, outer) for item in fields]

        left, right = clause
        local = {}

        def declare(slot):
            if slot[0] != "id":
                return tree(slot, outer)
            name = slot[1]
            # Equal names in one split stay equal for the duplicate check.
            if name not in local:
                local[name] = s.issue(name.encode())
            return local[name]

        if fruit(items[0]) == b".binder":
            rhs = tree(right, outer)
            binding = s.put(Fork(declare(left), rhs))
            return head + [binding] + [tree(b, outer | local) for b in fields[1:]]

        header = s.put(Fork(declare(left), declare(right)))
        inner = outer | local
        rows = []
        for row in fields[1:]:
            if (arm := pair(row)) is None:
                rows.append(tree(row, outer))
            else:
                pattern, body = arm
                rows.append(s.put(Fork(tree(pattern, outer), tree(body, inner))))
        return head + [header] + rows

    return tree(root, {})
