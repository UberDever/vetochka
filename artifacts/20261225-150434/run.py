"""Run a term with the v0 interpreter, the v0 compiler, or both."""
import argparse
import sys
from pathlib import Path

from terms import parse
from v0 import Fault, Machine, Reader, Value, kind, split

HERE = Path(__file__).resolve().parent


def source_for(mode):
    return (HERE / "common.vf").read_text() + (HERE / (mode + ".vf")).read_text()


def load(machine, mode):
    return machine.run(Value(Reader(source_for(mode)).read()))


def data_source(t):
    if t is None:
        return "~"
    if isinstance(t, bytes):
        return t.decode()
    _, a, b = t
    return "~(" + data_source(a) + "," + data_source(b) + ")"


def bundle(mode, tree):
    """Emit a closed VF example, including the input and the driver."""
    ending = ("=[work, result(~)]\n=[value, work] value" if mode == "compile"
              else "result")
    return ("=[entry,\n" + source_for(mode) + "]\n"
            + "=[tree, " + data_source(tree) + "]\n"
            + "=[job, entry(tree)]\n=[result, job]\n" + ending)


def render(value):
    """Observe guest results as data only. Functions stay opaque."""
    if kind(value) == "leaf":
        return "[]"
    if kind(value) == "fruit":
        return value.term.decode()
    parts = []
    while kind(value) == "pair":
        flag, payload = split(value)
        if flag.term == b".fn":
            if kind(payload) != "lambda":
                raise Fault("invalid guest function")
            return " :: ".join(parts + ["<fn>"])
        if flag.term is not None:
            raise Fault("invalid result tag")
        item, value = split(payload)
        parts.append(render(item))
    if kind(value) == "leaf":
        return "[" + "; ".join(parts) + "]"
    if kind(value) == "fruit" and parts:
        return " :: ".join(parts + [render(value)])
    raise Fault("invalid result: " + kind(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("file", nargs="?", type=Path)
    source.add_argument("-e", "--expr")
    parser.add_argument("--mode", choices=["interpret", "compile", "both"], default="both")
    parser.add_argument("--emit-vf", action="store_true",
                        help="print a standalone VF program for one mode")
    parser.add_argument("--stats", action="store_true")
    parser.add_argument("--limit", type=int, default=2_000_000, help="steps per phase")
    args = parser.parse_args()
    machine = Machine(args.limit)
    phase = "parse"
    try:
        tree = Value(parse(args.file.read_text() if args.file else args.expr))
        if args.emit_vf:
            if args.mode == "both":
                parser.error("--emit-vf needs --mode interpret or --mode compile")
            print(bundle(args.mode, tree.term))
            return
        observed = {}
        for mode in ("interpret", "compile"):
            if args.mode not in ("both", mode):
                continue
            phase = mode
            result = machine.invoke(load(machine, mode), tree)
            if args.stats:
                print(f"{phase:10} {machine.steps:8} steps, K max {machine.depth}", file=sys.stderr)
            if mode == "compile":
                phase = "execute"
                result = machine.invoke(result, Value(None))
                if args.stats:
                    print(f"{phase:10} {machine.steps:8} steps, K max {machine.depth}", file=sys.stderr)
            observed[mode] = render(result)
        if len(set(observed.values())) != 1:
            raise Fault(f"disagreement: {observed}")
        print(next(iter(observed.values())))
    except (SyntaxError, Fault, OSError, RecursionError) as err:
        parser.exit(1, f"{phase}: {err}\n")


if __name__ == "__main__":
    main()
