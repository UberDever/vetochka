"""Small cross-checks against the unmodified Python v0 machine."""
import csv
import subprocess
import sys
import unittest

from bench import HERE, Reference, load, prepare, samples, v0


def records(lines):
    rows = {}
    for mode, gen, name, phase, steps, depth in list(csv.reader(lines))[1:]:
        key = mode, int(gen), name, phase
        if key in rows:
            raise ValueError(f'duplicate record {key}')
        rows[key] = int(steps), int(depth)
    return rows


class Bootstrap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = records((HERE / 'results.csv').read_text().splitlines())

    def test_reference(self):
        # The original VM runs the same cases without the accelerated runner.
        output = subprocess.check_output(
            [sys.executable, '-B', str(HERE / 'bench.py'), '--mode', 'rebuild',
             '--generations', '1'], text=True)
        for key, counts in records(output.splitlines()).items():
            self.assertEqual(self.rows[key], counts, key)

    def test_fixed_target(self):
        for name in samples:
            for g in range(1, 5):
                self.assertEqual(self.rows['fixed', g, name, 'run'],
                                 self.rows['fixed', 1, name, 'run'])
                if g >= 2:
                    self.assertEqual(self.rows['fixed', g, name, 'compile'],
                                     self.rows['fixed', 2, name, 'compile'])
        self.assertEqual(self.rows['fixed', 2, 'compiler', 'compile'],
                         self.rows['fixed', 3, 'compiler', 'compile'])

    def test_rebuild(self):
        for name in samples:
            self.assertEqual(self.rows['rebuild', 1, name, 'run'],
                             self.rows['fixed', 1, name, 'run'])
            for g in range(1, 5):
                for phase in ('compile', 'run'):
                    prev = 'common' if phase == 'compile' and g == 1 else 'rebuild'
                    self.assertGreater(self.rows['rebuild', g, name, phase][0],
                                       self.rows[prev, g-1, name, phase][0])

    def test_scope_and_strictness(self):
        # Use the actual vmeta compiler and ordinary VF input, including
        # branches the benchmark does not take.
        programs = {n: (HERE / (n+'.vf')).read_bytes() for n in ('compiler', 'target')}
        _, nil, fruit, same, fail, _, code, _, target = prepare(programs, lambda *r: None)
        vm = Reference()
        invoke = vm.machine.invoke
        entry = invoke(code, nil)
        for arg in (fruit, same, fail, invoke(target, nil)):
            entry = invoke(vm.fn(entry), arg)
        compiler = vm.fn(entry)
        parse = load(vm.machine, 'parse')
        from bench import unpack
        interface = v0.Reader((HERE / 'interface.vf').read_text()).read()
        wrap = next(unpack(vm.machine.run(v0.Value(interface))))

        def compile_text(text):
            raw = invoke(parse, v0.Value(text.encode()))
            return vm.fn(invoke(compiler, invoke(wrap, raw)))

        with self.assertRaisesRegex(v0.Fault, 'unbound'):
            compile_text('fn[x, missing]')
        with self.assertRaisesRegex(v0.Fault, 'unbound'):
            compile_text('let[x, x, x]')
        with self.assertRaisesRegex(v0.Fault, 'arity'):
            compile_text('fn[x,x,x]')
        with self.assertRaisesRegex(v0.Fault, 'notFunction'):
            invoke(compile_text('let[unused,.bad(.arg),.ok]'), nil)
        for text, expected in (
                ('match[[], .ok, h, t, .bad(.arg)]', '.ok'),
                ('let[x,.outer,let[x,x,x]]', '.outer'),
                ('match[~(.a,.b),[],x,y,[x,y]]', '[.a, .b]'),
                ('fn[x,x]({42})', '{42}')):
            self.assertEqual(vm.result(invoke(compile_text(text), nil)), expected)


if __name__ == '__main__':
    unittest.main()
