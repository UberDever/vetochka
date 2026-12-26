"""Run the v0 structural inspection regressions through the fast counter."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from bench import HERE, Fast, unpack, v0
import test_inspection


def raw(term):
    """Undo the interface's guest cons encoding for the reference assertions."""
    if term is None or isinstance(term, bytes):
        return term
    _, flag, (_, head, tail) = term
    assert flag is None
    return ('pair', raw(head), raw(tail))


@unittest.skipUnless(shutil.which('g++'), 'requires a C++17 compiler')
class RunnerInspection(test_inspection.Inspection):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.runner = Path(tmp.name) / 'runner'
        subprocess.run(['g++', '-std=c++17', HERE / 'runner.cpp', '-o', cls.runner],
                       check=True)
        interface = v0.Reader((HERE / 'interface.vf').read_text()).read()
        cls.wrap = next(unpack(v0.Machine().run(v0.Value(interface))))

    def check(self, source, expected):
        # The runner exports guest lists. Wrap the observed tree only after
        # the test program has finished, preserving any pending operation.
        text = (r'\(wrap) =[value, ' + test_inspection.PROJECTIONS + source +
                '] =[job, wrap(value)] =[data, job] data')
        proc = v0.Value(v0.Reader(text).read())
        machine = Fast(self.runner, [v0.Value(v0.DRIVER), proc, self.wrap])
        try:
            result, steps, depth, _ = machine.invoke(1, 2)
            observed = v0.show(v0.Value(raw(machine.data(result))))
        finally:
            machine.close()
        self.assertEqual(observed, expected)
        reference = v0.Machine()
        reference.invoke(proc, self.wrap)
        self.assertEqual((steps, depth), (reference.steps, reference.depth))


if __name__ == '__main__':
    unittest.main()
