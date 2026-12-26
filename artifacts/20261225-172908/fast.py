"""Export a closed seed snapshot to the optional v0 counter."""
from subprocess import Popen, PIPE
import v0


class Image:
    def __init__(self):
        self.terms = [(0, 0, 0, 0, 0)]
        self.keys = {}
        self.fruits = {}
        self.ids = {}
        self.heap = [(0, 0, 0, 0)]
        self.envs = {id(()): 0}

    def key(self, declaration):
        return self.keys.setdefault(declaration, len(self.keys) + 1)

    def term(self, t):
        if t is None:
            return 0
        if isinstance(t, bytes):
            if t not in self.fruits:
                self.fruits[t] = len(self.terms)
                self.terms.append((1, 0, 0, 0, 0))
            return self.fruits[t]
        if id(t) in self.ids:
            return self.ids[id(t)]
        # Retain the public fork alongside the executable instruction.
        # An unsupplied reference can thus be returned as ordinary syntax.
        pair = (2, self.term(t[1]), self.term(t[2]), 0, 0)
        tree = len(self.terms)
        self.terms.append(pair)
        if t == v0.FRUIT_EQ:
            op = (9,)
        elif t == v0.TERMINATE:
            op = (10,)
        elif isinstance(t, v0.Linked) and t.instruction[0] != 'decl':
            kind, *args = t.instruction
            if kind == 'ref':
                op = (3, self.key(args[1]))
            elif kind == 'bind':
                op = (4, self.term(args[0]), self.term(args[1]), self.key(args[2]))
            elif kind == 'call':
                op = (5, self.term(args[0]), self.term(args[1]))
            elif kind == 'lambda':
                op = (5 + len(args[0]), self.term(args[1]), *map(self.key, args[0]))
            elif kind == 'triage':
                op = (8, *map(self.term, args))
            else:
                raise ValueError(kind)
        else:
            self.ids[id(t)] = tree
            return tree
        i = len(self.terms)
        self.ids[id(t)] = i
        self.terms.append(op + (0,) * (4 - len(op)) + (tree,))
        return i

    def value(self, v):
        # The seed stores a full lexical tuple. Reuse shared suffixes.
        if id(v.env) not in self.envs:
            e = 0
            for key, x in reversed(v.env):
                k = (id(key), id(x), e)
                if k not in self.envs:
                    cell = (*self.value(x), e, self.key(key))
                    self.envs[k] = len(self.heap)
                    self.heap.append(cell)
                e = self.envs[k]
            self.envs[id(v.env)] = e
        return self.term(v.term), self.envs[id(v.env)]

    def write(self, stream, values):
        roots = [self.value(v) for v in values]
        no, fn = self.term(b'.no'), self.term(b'.fn')
        print(len(self.terms), len(self.heap), len(roots), no, fn, file=stream)
        for group in (self.terms, self.heap, roots):
            stream.writelines(' '.join(map(str, row))+'\n' for row in group)


class Fast:
    def __init__(self, path, values):
        self.p = Popen([path], stdin=PIPE, stdout=PIPE, text=True)
        img = Image()
        img.write(self.p.stdin, values)
        self.fruits = {i:x for x, i in img.fruits.items()}

    def ask(self, *args):
        print(*args, file=self.p.stdin, flush=True)
        line = self.p.stdout.readline()
        if not line:
            raise RuntimeError(f'counter exited during {args}')
        return line.split()

    def fn(self, v):
        return int(self.ask('fn', v)[0])

    def invoke(self, f, x):
        v, n, k, t = self.ask('invoke', f, x)
        return int(v), int(n), int(k), float(t)

    def data(self, v):
        ids = iter(map(int, self.ask('data', v)))
        def read():
            i = next(ids)
            if i == -1:
                return ('pair', None, ('pair', read(), read()))
            return self.fruits[i] if i else None
        value = read()
        assert next(ids, None) is None
        return value

    def result(self, v):
        from run import render
        return render(v0.Value(self.data(v)))

    def close(self):
        self.p.stdin.close()
        self.p.stdout.close()
        if self.p.wait():
            raise RuntimeError('counter failed')
