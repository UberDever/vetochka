"""Experimental v0 execution with contextual links and an explicit program counter."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping

import syntax


class Abort(Exception):
    """The active execution has ended in an error."""


@dataclass(frozen=True)
class Fork:
    left: Tree
    right: Tree


@dataclass(frozen=True)
class Linked:
    """A declaration referring to itself until supplied with an argument."""


LINKED = Linked()


@dataclass(frozen=True, eq=False)
class Scope:
    entries: Mapping[bytes, Value | Linked]

    def __post_init__(self):
        object.__setattr__(self, 'entries', MappingProxyType(dict(self.entries)))

    def ext(self, incoming: Scope) -> Scope:
        additions = {
            name: value for name, value in incoming.entries.items()
            if self.entries.get(name, LINKED) is LINKED
        }
        return self.shad(additions)

    def shad(self, incoming: Mapping[bytes, Value | Linked]) -> Scope:
        return Scope(dict(self.entries) | incoming)


EMPTY = Scope({})


@dataclass(frozen=True)
class Term:
    tree: Tree
    scope: Scope = EMPTY


@dataclass(frozen=True)
class Case:
    shapes: tuple[bytes, ...]
    body: Term


@dataclass(frozen=True)
class Lambda:
    source: Term
    positions: tuple[tuple[bytes, ...], ...]
    cases: tuple[Case, ...]
    arguments: tuple[Value, ...] = ()


Tree = None | bytes | Fork | Term | Lambda
Value = Term | Lambda

IDENTIFIER = b':id'
APPLICATION = b'$'
LAMBDA = b':lambda'
I64 = b':i64'
ANY, LEAF, FORK, FRUIT = b'.*', b'.leaf', b'.fork', b'.fruit'
SHAPES = (ANY, LEAF, FORK, FRUIT)


def as_list(items) -> Tree:
    result = None
    for item in reversed(tuple(items)):
        result = Fork(item, result)
    return result


def tagged(kind: bytes, *fields: Tree) -> Tree:
    return as_list((as_list((kind,)), *fields))


def identifier(name: bytes) -> Tree:
    return tagged(IDENTIFIER, name)


def application(callee: Tree, operand: Tree) -> Tree:
    return tagged(APPLICATION, callee, operand)


def at(node: Tree, scope: Scope) -> Value:
    if isinstance(node, (Term, Lambda)):
        return node
    return Term(node, scope)


def kind(tree: Tree) -> bytes | None:
    if isinstance(tree, Fork) and isinstance(tree.left, Fork):
        if tree.left.right is None and isinstance(tree.left.left, bytes):
            return tree.left.left
    return None


def identifier_name(value: Term) -> bytes | None:
    if kind(value.tree) != IDENTIFIER:
        return None
    fields = value.tree.right
    if not isinstance(fields, Fork) or fields.right is not None:
        raise Abort('identifier requires a UTF-8 byte name')
    name = follow(at(fields.left, value.scope))
    if not isinstance(name, Term) or not isinstance(name.tree, bytes):
        raise Abort('identifier requires a UTF-8 byte name')
    try:
        name.tree.decode('utf-8')
    except UnicodeDecodeError as error:
        raise Abort('identifier requires a UTF-8 byte name') from error
    return name.tree


def lower(node) -> Tree:
    """Lower syntax structurally. No declaration or scope is opened in this pass."""
    form, *parts = node
    match form:
        case 'leaf':
            return None
        case 'symbol' | 'str':
            return parts[0].encode('utf-8')
        case 'bytes':
            return bytes.fromhex(parts[0])
        case 'id':
            return identifier(parts[0].encode('utf-8'))
        case 'int':
            try:
                return tagged(I64, parts[0].to_bytes(8, 'little', signed=True))
            except OverflowError as error:
                raise Abort('integer does not fit in i64') from error
        case 'list':
            return as_list(map(lower, parts[0]))
        case 'nyad':
            left, *right = map(lower, parts[0])
            return Fork(left, right[0] if right else None)
        case 'call' | 'apply-list':
            callee, arguments = parts
            operands = list(map(lower, arguments))
            if form == 'apply-list':
                operands = [as_list(operands)]
            result = lower(callee)
            for operand in operands or [None]:
                result = application(result, operand)
            return result
        case 'lambda':
            header, body = parts
            positions = []
            for position in header:
                if position[0] == 'nyad' and len(position[1]) == 2:
                    names = position[1]
                else:
                    names = [position]
                if any(name[0] != 'id' for name in names):
                    raise Abort('a parameter position takes a name or a pair of names')
                positions.append(as_list(map(lower, names)))
            if body[0] == 'rows':
                cases = [Fork(as_list(map(lower, row)), lower(expr)) for _, row, expr in body[1]]
            else:
                cases = [Fork(as_list([ANY] * len(positions)), lower(body))]
            return tagged(LAMBDA, None, as_list(positions), *cases)
        case 'prefix':
            operator, operand = parts
            return application(b'.' + operator.encode(), lower(operand))
        case 'infix':
            raise Abort(f'infix terms have no selected v0 lowering: {" ".join(parts[0])}')
        case 'block':
            return tagged(b':block', *map(lower, parts[0]))
        case _:
            raise Abort(f'{form} is outside this evaluator')


def parse(source: str) -> Tree:
    _, expressions = syntax.parse(source)
    if len(expressions) != 1:
        raise Abort('expected one source term')
    return lower(expressions[0])


def binding(value: Value) -> Value | Linked | None:
    if isinstance(value, Term):
        name = identifier_name(value)
        if name is not None:
            return value.scope.entries.get(name)
    return None


def follow(value: Value) -> Value:
    """Read an occurrence through its own relations. Leave application closures intact."""
    seen = set()
    while True:
        target = binding(value)
        if target is None or target is LINKED:
            return value
        key = (id(value.tree), id(value.scope))
        if key in seen:
            raise Abort('cyclic identifier link')
        seen.add(key)
        value = target


def items(value: Value):
    """Read a contextual list spine while leaving its entries in their contexts."""
    current = follow(value)
    while isinstance(current, Term) and isinstance(current.tree, Fork):
        yield at(current.tree.left, current.scope)
        current = follow(at(current.tree.right, current.scope))
    if not isinstance(current, Term) or current.tree is not None:
        raise Abort('expected a proper list')


def shape(value: Value) -> bytes | None:
    value = follow(value)
    if isinstance(value, Lambda):
        return FORK
    if identifier_name(value) is not None:
        return None
    if value.tree is None:
        return LEAF
    return FRUIT if isinstance(value.tree, bytes) else FORK


def parts_of(value: Value) -> tuple[Value, Value]:
    value = follow(value)
    if isinstance(value, Lambda):
        value = value.source
    if not isinstance(value.tree, Fork):
        raise Abort('expected a fork')
    return at(value.tree.left, value.scope), at(value.tree.right, value.scope)


def declaration(value: Value) -> bytes:
    # Authored declarations are already names. A reflected tree may supply a
    # contextual identifier node as a declaration at runtime.
    if isinstance(value, Term):
        if (name := identifier_name(value)) is not None:
            return name
    raise Abort('a declaration must be an identifier')


def open_lambda(source: Term) -> Lambda:
    fields = tuple(items(source))
    if len(fields) < 4:
        raise Abort('a lambda needs a header and at least one case')
    _, progress, header, *rows = fields
    progress = follow(progress)
    if not isinstance(progress, Term) or progress.tree is not None:
        raise Abort('an unopened lambda must have empty private state')

    positions = tuple(tuple(map(declaration, items(position))) for position in items(header))
    if not positions or any(len(position) not in (1, 2) for position in positions):
        raise Abort('each lambda position needs one or two names')
    names = tuple(name for position in positions for name in position)
    if len(set(names)) != len(names):
        raise Abort('duplicate declaration in lambda header')
    links = {name: LINKED for name in names}
    cases = []
    for row in rows:
        pattern, body = parts_of(row)
        shapes = tuple(follow(entry) for entry in items(pattern))
        if len(shapes) != len(positions):
            raise Abort('case row must cover every parameter position')
        if any(not isinstance(entry, Term) or entry.tree not in SHAPES for entry in shapes):
            raise Abort('unknown case shape')
        pattern_bytes = tuple(entry.tree for entry in shapes)
        if any(p == FORK and len(names) == 1 for p, names in zip(pattern_bytes, positions)):
            raise Abort('.fork requires a two-name position')
        if isinstance(body, Lambda):
            raise Abort('case body must be an expression')
        scope = body.scope.ext(source.scope).shad(links)
        cases.append(Case(pattern_bytes, Term(body.tree, scope)))
    return Lambda(source, positions, tuple(cases))


def argument_links(position: tuple[bytes, ...], operand: Value) -> dict[bytes, Value]:
    if len(position) == 1:
        return {position[0]: operand}
    actual = shape(operand)
    if actual == FORK:
        return dict(zip(position, parts_of(operand)))
    if actual == FRUIT:
        return {position[0]: operand}
    return {}


def supply(callee: Value, operand: Value) -> tuple[Value, bool]:
    """Bind one argument in all case closures, then select at saturation."""
    if isinstance(callee, Term):
        if kind(callee.tree) != LAMBDA:
            raise Abort('the selected callee is not a lambda')
        callee = open_lambda(callee)
    index = len(callee.arguments)
    if index >= len(callee.positions):
        raise Abort('cannot apply a saturated lambda closure')
    links = argument_links(callee.positions[index], operand)
    cases = tuple(
        Case(case.shapes, Term(case.body.tree, case.body.scope.shad(links)))
        for case in callee.cases
    )
    arguments = (*callee.arguments, operand)
    if len(arguments) < len(callee.positions):
        return Lambda(callee.source, callee.positions, cases, arguments), False
    for case in cases:
        if all(pattern == ANY or pattern == shape(arg) for pattern, arg in zip(case.shapes, arguments)):
            return case.body, True
    raise Abort('no case matches')


@dataclass(frozen=True)
class Focus:
    value: Value
    operands: tuple[Value, ...] = ()
    enter: bool = True
    seen: frozenset[tuple[int, int]] = frozenset()


@dataclass(frozen=True)
class Result:
    value: Value


def step(focus: Focus) -> Focus | Result:
    value = focus.value
    if focus.enter and isinstance(value, Term) and kind(value.tree) == APPLICATION:
        fields = tuple(items(value))
        if len(fields) != 3:
            raise Abort('an application takes one callee and one operand')
        _, callee, operand = fields
        # at() retained the existing operand context or attached this application site.
        return Focus(callee, (*focus.operands, operand))
    target = binding(value)
    if target is not None and target is not LINKED:
        key = (id(value.tree), id(value.scope))
        if key in focus.seen:
            raise Abort('cyclic identifier link')
        return Focus(target, focus.operands, enter=False, seen=focus.seen | {key})
    if target is LINKED:
        name = identifier_name(value).decode('utf-8')
        raise Abort(f'unbound identifier {name}')
    if focus.operands:
        result, enter = supply(value, focus.operands[-1])
        return Focus(result, focus.operands[:-1], enter)
    return Result(value)


def execute(value: Value, *, step_limit: int | None = None) -> Value:
    """Install the supplied term at the program counter and run its transitions."""
    state = Focus(value)
    count = 0
    while isinstance(state, Focus):
        if step_limit is not None and count >= step_limit:
            raise TimeoutError('experiment step limit reached')
        state = step(state)
        count += 1
    return state.value


def display(value: Tree, *, contextual: bool = True) -> str:
    """Display bytes and tree structure, with optional observation of links."""
    term = at(value, EMPTY)
    if contextual:
        term = follow(term)
    if isinstance(term, Lambda):
        return f'<lambda {len(term.arguments)}/{len(term.positions)} supplied>'
    tree = term.tree
    if isinstance(tree, (Term, Lambda)):
        return display(tree, contextual=contextual)
    if tree is None:
        return '~'
    if isinstance(tree, bytes):
        try:
            text = tree.decode('utf-8')
        except UnicodeDecodeError:
            text = ''
        if text and text.isprintable() and '{' not in text and '}' not in text:
            return '{' + text + '}'
        return '~{' + tree.hex(' ') + '}'
    if kind(tree) == IDENTIFIER:
        fields = tree.right
        literal = isinstance(fields, Fork) and fields.right is None and isinstance(fields.left, bytes)
        if contextual or literal:
            return identifier_name(term).decode('utf-8')
    if kind(tree) == I64:
        fields = tree.right
        if isinstance(fields, Fork) and isinstance(fields.left, bytes) and fields.right is None:
            if len(fields.left) == 8:
                return str(int.from_bytes(fields.left, 'little', signed=True))
    left = display(at(tree.left, term.scope), contextual=contextual)
    right = display(at(tree.right, term.scope), contextual=contextual)
    return f'~[{left}, {right}]'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--execute', action='store_true', help='install the source term at the program counter')
    args = parser.parse_args()
    try:
        term = Term(parse(args.source.read_text(encoding='utf-8')))
        print(display(execute(term) if args.execute else term, contextual=args.execute))
    except (Abort, syntax.ParseError) as error:
        parser.exit(1, f'abort: {error}\n')


if __name__ == '__main__':
    main()
