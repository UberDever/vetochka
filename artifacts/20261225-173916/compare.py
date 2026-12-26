"""Use the previous bootstrap harness with a fixed target written in v0."""
import argparse
import csv
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / '20261225-172908'
sys.path.insert(0, str(BASE))
from bench import Fast, Reference, measure, prepare, samples, v0


def run(generations, runner, report):
    programs = {'compiler': (BASE / 'compiler.vf').read_bytes()}
    programs.update((key, src) for key, (src, _) in samples.items())
    roots = prepare(programs, report)
    # Each input normally has a tree and seed code. Supply the executable
    # directly for target, whose input tree is never needed in fixed mode.
    target = v0.Value(v0.Reader((HERE / 'target.vf').read_text()).read())
    roots.extend([v0.Value(None), target])
    names = [*programs, 'target']
    vm = Fast(runner.resolve(), roots) if runner else Reference()
    try:
        handles = list(range(len(roots))) if runner else roots
        measure(vm, handles, names, 'direct', generations, report)
    finally:
        vm.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', type=Path)
    parser.add_argument('--generations', type=int, default=4)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['mode', 'generation', 'program', 'phase', 'steps', 'peak_frames'])
    run(args.generations, args.runner, lambda *row: writer.writerow(row))
