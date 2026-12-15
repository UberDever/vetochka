"""Exhaust ordered two-position rows. The oracle is just a first-match scan."""
from itertools import product

import unary

OPERANDS = {".leaf": "~", ".fruit": ".f", ".fork": "~[.l,.r]"}


def example(rows):
    args = ",".join(f"~[l{i},r{i}]" for i in range(len(rows[0])))
    cases = " ".join(f"?[{','.join(row)}] .row{i}" for i, row in enumerate(rows))
    return f"\\[{args}] {cases}"


def observe(vm, rows):
    state = vm.inject(example(rows))
    s = state.s
    fn = vm.run(state)
    args = {key: vm.inject(expr, s).c for key, expr in OPERANDS.items()}

    def call(f, shape):
        tree = s.record(b".$", f, args[shape])
        return vm.run(unary.State(tree, unary.NIL, s))

    def visit(f, prefix):
        for shape in OPERANDS:
            path = prefix + (shape,)
            if len(path) < len(rows[0]):
                # Even an already impossible prefix must still give a lambda.
                p = call(f, shape)
                assert isinstance(s[p], unary.Lambda), (rows, path)
                yield from visit(p, path)
            else:
                try:
                    value = vm.display(s, call(f, shape))
                except unary.Abort as error:
                    if str(error) != "no matching row":
                        raise
                    value = None
                yield path, value
    return dict(visit(fn, ()))


def check():
    count = 0
    patterns = list(product((*OPERANDS, ".*"), repeat=2))
    tables = [(p,) for p in patterns] + list(product(patterns, repeat=2))
    tables += [((".leaf", ".*", ".fruit"), (".*", ".leaf", ".fork"),
                (".leaf", ".fork", ".*"), (".*", ".*", ".*"))]
    for rows in tables:
        expected = {}
        for path in product(OPERANDS, repeat=len(rows[0])):
            expected[path] = next((f".row{i}" for i, row in enumerate(rows)
                                   if all(p in (".*", a) for p, a in zip(row, path))), None)
        for vm in (unary.reference, unary):
            actual = observe(vm, rows)
            if actual != expected:
                raise AssertionError((vm.__name__, rows, actual, expected))
        count += len(expected)
    print(f"{count} inputs across {len(tables)} tables agree with first-match order in both machines")


if __name__ == "__main__":
    check()
