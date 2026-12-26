"""Bootstrap the vmeta compiler and compare the emitted closures."""
import argparse
import csv
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
SEED = HERE.parent / '20261225-161819'
sys.path.insert(0, str(SEED))
import v0
from run import render, load, source_for
from fast import Fast


samples = {
    'atom': (b'.ok', '.ok'),
    'identity': (b'let[id,fn[x,x],id(.ok)]', '.ok'),
    'shadow': (b'let[x,.outer,let[f,fn[y,[x,y]],let[x,.inner,f(x)]]]', '[.outer, .inner]'),
    'map': ((SEED/'examples/map.vf').read_bytes(), '[[.before, .a], [.before, .b], [.before, .after]]'),
    'closures': ((SEED/'examples/closures.vf').read_bytes(), '[[.a, .one], [.b, .two], [.a, .three]]'),
    'accessor': ((SEED/'examples/accessor.vf').read_bytes(), '[.read, .admin, .missing]'),
}


def unpack(xs):
    while xs.term is not None:
        x, xs = v0.split(xs)
        yield x


class Reference:
    """The original v0 machine, including the usual invoke driver."""
    def __init__(self):
        self.machine = v0.Machine(10**11)

    def invoke(self, f, x):
        start = time.perf_counter()
        v = self.machine.invoke(f, x)
        return v, self.machine.steps, self.machine.depth, time.perf_counter()-start

    def fn(self, v):
        tag, body = v0.split(v)
        assert tag.term == b'.fn' and v0.kind(body) == 'lambda'
        return body

    def result(self, v):
        return render(v)

    def close(self):
        pass


def prepare(programs, report):
    # Same input tree for every generation. The seed already accepts the raw
    # tree internally. Move its call to term_parse outside the timed region.
    m = v0.Machine()
    text = source_for('compile')
    suffix = '\\(source)\n    =[term, term_parse(source)]'
    assert text.count(suffix) == 1
    seed = m.run(v0.Value(v0.Reader(text.replace(suffix, r'\(term)')).read()))
    parse = load(m, 'parse')
    wrap, *lib = unpack(m.run(v0.Value(v0.Reader((HERE/'interface.vf').read_text()).read())))
    roots = [v0.Value(v0.DRIVER), v0.Value(None), *lib]
    for name, src in programs.items():
        raw = m.invoke(parse, v0.Value(src))
        roots.append(m.invoke(wrap, raw))
        code = m.invoke(seed, raw)
        report('common', 0, name, 'compile', m.steps, m.depth)
        roots.append(code)
    return roots


def measure(vm, handles, names, mode, limit, report):
    _, nil, *rest = handles
    lib = rest[:3]
    inputs = dict(zip(names, rest[3::2]))
    seed_code = dict(zip(names, rest[4::2]))

    def run(f, x, label, phase):
        v, n, d, _ = vm.invoke(f, x)
        report(mode, g, label, phase, n, d)
        return v

    def compile_program(label):
        if g == 0:
            return seed_code[label]
        return vm.fn(run(compiler, inputs[label], label, 'compile'))

    for g in range(limit+1):
        for label in names:
            if label not in samples:
                continue
            program = compile_program(label)
            value = run(program, nil, label, 'run')
            observed = vm.result(value)
            if observed != samples[label][1]:
                raise ValueError((mode, g, label, observed, samples[label][1]))
        if g == limit:
            break

        # Both modules are compiled by this generation. The control keeps
        # only the original executable target library across generations.
        code = compile_program('compiler')
        if not g or mode == 'rebuild':
            target = run(compile_program('target'), nil, 'target', 'start')
        entry = run(code, nil, 'compiler', 'start')
        for label, arg in zip(('fruit', 'same', 'fail', 'target'), [*lib, target]):
            entry = run(vm.fn(entry), arg, 'compiler', 'supply_'+label)
        compiler = vm.fn(entry)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', type=Path, help='optional compiled runner.cpp')
    parser.add_argument('--generations', type=int, default=1)
    parser.add_argument('--mode', choices=['rebuild', 'fixed', 'both'], default='both')
    parser.add_argument('--cases', nargs='+', choices=list(samples), default=list(samples))
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['mode', 'generation', 'program', 'phase', 'steps', 'peak_frames'])

    def report(*row):
        writer.writerow(row)
        sys.stdout.flush()

    programs = {n:(HERE/(n+'.vf')).read_bytes() for n in ('compiler', 'target')}
    programs.update((n, samples[n][0]) for n in args.cases)
    roots = prepare(programs, report)
    for mode in (['fixed', 'rebuild'] if args.mode == 'both' else [args.mode]):
        vm = Fast(args.runner.resolve(), roots) if args.runner else Reference()
        try:
            handles = list(range(len(roots))) if args.runner else roots
            measure(vm, handles, programs, mode, args.generations, report)
        finally:
            vm.close()

if __name__ == '__main__':
    main()
