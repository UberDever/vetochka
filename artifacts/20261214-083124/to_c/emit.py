"""Feed a term to emit.vf and render its C fragments. Read VF from stdin by default."""

import argparse
from functools import cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "20261213-175805"))
from vf import Abort, NIL, inject, run, syntax


def literal(data):
    # Fixed-width octal avoids greedy hex escapes and C trigraphs.
    body = "".join(chr(b) if 32 <= b < 127 and b not in b'"?\\'
                   else f"\\{b:03o}" for b in data)
    return '"' + body + '"'


def emit_c(store, closed_ref):
    program = (HERE / "emit.vf").read_text(encoding="utf-8")
    machine = inject(program, store, bindings={"input": closed_ref})
    stack = [run(machine)]
    # The emitter shares indentation fragments. Memoize only closed refs
    # while walking this completed output.
    shape_of = cache(store.shape)
    inspect = cache(store.inspect)
    out = []
    while stack:
        item = stack.pop()
        shape, children = shape_of(item)
        if shape == b".fruit":
            ref, _ = inspect(item, NIL)
            out.append(store[ref].decode("ascii"))
        elif shape == b".fork":
            left, right = children
            if inspect(left, NIL)[0] == NIL:
                ref, _ = inspect(right, NIL)
                out.append(literal(store[ref]))
            else:
                stack.extend((right, left))
    return "".join(out)


def compile_term(source):
    state = inject(source)
    return emit_c(state.s, state.s.close(state.c, state.e))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("term", nargs="?")
    args = cli.parse_args()
    try:
        sys.stdout.write(compile_term(args.term if args.term is not None else sys.stdin.read()))
    except (Abort, syntax.ParseError, TimeoutError, ValueError) as error:
        cli.error(str(error))
