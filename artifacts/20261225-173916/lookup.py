"""Measure the incremental cost of reading a variable instead of a literal."""
from compare import BASE, HERE, Reference, prepare, v0


def probe():
    vm = Reference()
    invoke = vm.machine.invoke
    fn = vm.fn
    programs = {'compiler': (BASE / 'compiler.vf').read_bytes(),
                'target': (BASE / 'target.vf').read_bytes()}
    for depth in (0, 1, 2, 4, 8, 16):
        for result in ('x', '.ok'):
            text = 'let[x,.ok,' + 'let[y,.other,' * depth + result + ']' * (1+depth)
            programs[depth, result] = text.encode()

    _, nil, fruit, same, fail, *rest = prepare(programs, lambda *args: None)
    inputs = dict(zip(programs, rest[::2]))
    seed = dict(zip(programs, rest[1::2]))
    direct = v0.Value(v0.Reader((HERE / 'target.vf').read_text()).read())

    def build(target):
        entry = invoke(seed['compiler'], nil)
        for arg in (fruit, same, fail, invoke(target, nil)):
            entry = invoke(fn(entry), arg)
        compiler = fn(entry)
        return lambda key: fn(invoke(compiler, inputs[key]))

    compilers = [seed.__getitem__, build(seed['target']), build(direct)]

    def cost(compile_program, key):
        code = compile_program(key)
        value, steps, _, _ = vm.invoke(code, nil)
        assert vm.result(value) == '.ok'
        return steps

    for depth, _ in list(programs)[2::2]:
        yield [depth] + [cost(c, (depth, 'x')) - cost(c, (depth, '.ok'))
                         for c in compilers]


if __name__ == '__main__':
    print('depth,seed,vmeta_target,v0_target')
    for row in probe():
        print(*row, sep=',')
