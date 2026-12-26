"""Count actual seed variable reads and attribute the dispatch savings."""
import csv
from compare import HERE, prepare, samples, v0


class CountReads(v0.Machine):
    # Match the syntax of the variable projection in the original compile.vf.
    projection = v0.read(r'\(stack) =[read, pick(~(offset,stack))] =[v, read] v')

    def call(self, callee, arg):
        if callee.term == self.projection:
            self.reads += 1
            offset = callee.env[0][1]
            while offset.term is not None:
                self.skips += 1
                _, offset = v0.split(offset)
        return super().call(callee, arg)


def report():
    with (HERE / 'lookup.csv').open() as f:
        costs = list(csv.DictReader(f))

    def gap(row):
        return int(row['seed']) - int(row['v0_target'])

    base = gap(costs[0])
    extra = gap(costs[1]) - base
    assert all(gap(row) == base + extra * int(row['depth']) for row in costs)
    with (HERE / 'results.csv').open() as f:
        direct = {r['program']: int(r['steps']) for r in csv.DictReader(f)
                  if r['generation'] == '1' and r['phase'] == 'run'}

    programs = {key: src for key, (src, _) in samples.items()}
    roots = prepare(programs, lambda *args: None)
    machine = CountReads()
    for name, code in zip(programs, roots[6::2]):
        machine.reads = machine.skips = 0
        machine.invoke(code, v0.Value(None))
        saved = machine.steps - direct[name]
        lookup = base * machine.reads + extra * machine.skips
        yield [name, machine.reads, machine.skips, saved, lookup, saved - lookup]


if __name__ == '__main__':
    print('program,reads,skips,total_saving,lookup_saving,other_saving')
    for row in report():
        print(*row, sep=',')
