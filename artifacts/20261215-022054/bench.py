"""Fresh stores, same explicit ANF clients. Emit CSV to stdout."""
import argparse
import csv
import gc
from pathlib import Path
import statistics
import sys
import time

import unary

OLD = unary.reference
ENGINES = {"grouped": OLD, "nested": OLD, "unary": unary}


class Counter(unary.PackedStore):
    reads = 0

    def __getitem__(self, ref):
        self.reads += 1
        return super().__getitem__(ref)


def program(n, nested, mode):
    params = [f"x{i}" for i in range(1, n + 1)]
    fn = "\\" + "[" + ("] \\[" if nested else ",").join(params) + "] x1"
    if mode == "binders":
        return "=[" + ", ".join(f"x{i} = .a{i}" for i in range(1, n + 1)) + "] x1"
    if mode == "direct":
        return fn
    if mode == "guard":
        fn = r"\[x,y] ?[.*,.leaf] x ?[.fruit,.*] y"
        return f"=[f = {fn}, p = f(.a1)] p(~)"
    if mode == "sparse":
        fn = r"\[~[a,b],~[c,d]] ?[.fork,.leaf] b"
        return f"=[f = {fn}, p = f(~[.x,.a1])] p(~)"
    if mode == "joint":
        fn = r"""\[~[a,b],~[c,d]]
                  ?[.leaf,.fork] c
                  ?[.fork,.leaf] b
                  ?[.*,.*] .fallback"""
        return f"=[f = {fn}, p = f(~[.x,.a1])] p(~)"
    bindings = ["f = " + fn]
    prev = "f"
    for i in range(1, n):
        bindings.append(f"p{i} = {prev}(.a{i})")
        prev = f"p{i}"
    body = prev if mode == "last" else f"{prev}(.a{n})"
    return "=[" + ", ".join(bindings) + "] " + body


def prepare(vm, cls, src, n, mode):
    s = cls()
    state = vm.inject(src, s)
    args = ()
    if mode == "last":
        p = vm.run(state)
        state = vm.inject(f"p(.a{n})", s, bindings={"p": p})
    elif mode == "direct":
        args = tuple(s.put(f".a{i}".encode()) for i in range(1, n + 1))
    return state, args


def execute(vm, state, args, trace=None):
    value = vm.run(state, trace)
    s = state.s
    for operand in args:
        tree = s.record(b".$", value, operand)
        value = vm.run(unary.State(tree, unary.NIL, s), trace)
    return value


def counts(vm, src, n, mode):
    state, args = prepare(vm, Counter, src, n, mode)
    s = state.s
    base, cells, s.reads = s.end, s.cells.copy(), 0
    trace = []
    result = execute(vm, state, args, trace.append)
    reads = s.reads
    new = s.cells - cells
    lambdas = sum(isinstance(s[r], unary.Lambda) for r in new)
    assert vm.display(s, result) == ".a1"
    return (base - 4, s.end - base, s.end - 4, len(trace), max(len(t.k) for t in trace),
            reads, lambdas)


def sample(vm, src, n, mode, batch, expected):
    states = [prepare(vm, unary.Store, src, n, mode) for _ in range(batch)]
    start = time.process_time_ns()
    results = [execute(vm, st, args) for st, args in states]
    us = (time.process_time_ns() - start) / (batch * 1000)
    assert all(vm.display(st.s, r) == expected for (st, _), r in zip(states, results))
    return us


def recursion_counts(vm, src, expected):
    # The complete client exceeds the packed store's single window.
    state = vm.inject(src)
    s = state.s
    base = len(s.cells)
    trace = []
    result = vm.run(state, trace.append)
    total = len(s.cells)
    assert vm.display(s, result) == expected
    return base - 1, total - base, total - 1, len(trace), max(len(t.k) for t in trace)


def measure(n, mode, rounds):
    if mode == "arithmetic":
        variants = ("grouped", "unary")
        client = Path(__file__).resolve().parents[1] / "20261214-083124/reflection/arithmetic.vf"
        sources = dict.fromkeys(variants, client.read_text())
        def number(i):
            return "~[.s, " * i + "~" + "]" * i
        expected, batch = f"~[{number(6)}, {number(8)}]", 1
    else:
        simple = mode in ("joint", "sparse", "guard", "binders")
        variants = ("grouped", "unary") if simple else tuple(ENGINES)
        sources = {v: program(n, v == "nested", mode) for v in variants}
        expected = ".a1"
        batch = 30 if mode == "last" else max(5, 96 // n)
    samples = {v: [] for v in variants}
    if rounds:
        for i in range(rounds + 1):
            order = variants if i % 2 == 0 else variants[::-1]
            for v in order:
                us = sample(ENGINES[v], sources[v], n, mode, batch, expected)
                if i:
                    samples[v].append(us)
    for v in variants:
        if mode == "arithmetic":
            metrics = recursion_counts(ENGINES[v], sources[v], expected)
        else:
            metrics = counts(ENGINES[v], sources[v], n, mode)
        timing = ("", "", "")
        if rounds:
            ratios = [(b/a - 1) * 100 for a, b in zip(samples["grouped"], samples[v])]
            timing = tuple(round(q, 1) for q in statistics.quantiles(ratios))
        yield mode, n, v, *metrics, *timing


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--arithmetic", action="store_true", help="measure the recursive VF client in cells")
    cli.add_argument("--rounds", type=int, default=0, help="0 for counts or >= 4 for CPU time")
    flags = cli.parse_args()
    if flags.rounds != 0 and flags.rounds < 4:
        cli.error("need at least four timed batches")
    gc.disable()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    if flags.arithmetic:
        writer.writerow("mode n variant pre_cells run_cells total_cells steps peak_K cpu_q1_pct cpu_median_pct cpu_q3_pct".split())
        writer.writerows(measure("", "arithmetic", flags.rounds))
        sys.exit(0)
    writer.writerow("mode n variant pre_B run_B total_B steps peak_K reads lambdas cpu_q1_pct cpu_median_pct cpu_q3_pct".split())
    for mode in ("full", "direct", "last", "binders", "joint", "sparse", "guard"):
        for n in ((2,) if mode in ("joint", "sparse", "guard") else (2, 3, 4, 8)):
            writer.writerows(measure(n, mode, flags.rounds))
