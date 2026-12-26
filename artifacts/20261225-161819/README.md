# A guest language over VF trees

The [interpreter](interpret.vf) and [compiler](compile.vf) are v0 programs. Each receives **VF source bytes** and calls `term_parse(source)` exactly once. They consume the resulting VF tree directly. The guest has ML-style evaluation, lexical functions, recursive bindings and list matching. It has no separate grammar or type system.

## Try it

Run from this directory using Python 3.10+ and its standard library.

```sh
python3 -B run.py --mode parse -e 'fn[x,x]'
python3 -B run.py -e 'let[id, fn[x,x], id(.ok)]'
python3 -B run.py examples/map.vf --stats
python3 -B run.py examples/closures.vf
python3 -B run.py examples/accessor.vf
python3 -B v0.py < examples/mixed.vf
python3 -B -m unittest -v
```

The default driver checks both paths. Use `--mode interpret` or `--mode compile` to run one. The host passes bytes and prints results. To see the whole executable VF program including the guest source as a byte literal, use `--emit-vf`. The output still calls the intrinsic at runtime.

```sh
python3 -B run.py --mode compile --emit-vf examples/nested.vf | python3 -B v0.py
# {42}
{ echo '=[compiler,'; cat common.vf compile.vf; echo ']'; cat examples/client.vf; } | python3 -B v0.py
# ~(.left, .right)
```

## Where a name acquires meaning

[The mixed example](examples/mixed.vf) runs as v0.

```vf
=[term_parse, [.intrinsic, [~], .term_parse]]
=[guest, .caller]
=[f, term_parse({\(x) =[y, x] [y, guest]})]
=[work, f(.ok)]
=[answer, work]
answer                            # [.ok, [.id, [~], {guest}]]
```

The intrinsic starts with an empty lexical scope. It links x to the lambda and y to the binder. A binder's right-hand side sees the outer scope. The caller's binding of guest is irrelevant. The unmatched name remains an ordinary identifier tree. Parsing never runs the parsed code. Calling f returns a suspended binder, which the next binder runs.

Now consider `fn[x,x]`. This is a VF list application. The same intrinsic returns

```vf
[.$, [.id, [~], {fn}], [[.id, [~], {x}], [.id, [~], {x}]]]
```

All three identifiers are inert. Only the guest rules in [common.vf](common.vf) recognize fn and its arguments. The guest compiler resolves the second x to lexical slot zero. The interpreter extends a name lookup function when applying the guest function. The v0 parser knows neither rule. If a v0 parameter surrounds guest syntax, v0 resolves its matching occurrences first, even inside ordinary applications.

[syntax.py](syntax.py) adapts the repository reader from `artifacts/20261204-135350/syntax.py` to the current lambda, binder, triage and fork notation. [resolve.py](resolve.py) lowers shared syntax and links lexical occurrences. The same reader and resolver load v0 implementation files with a stricter undeclared-name check. Linked forks retain their VF fields. Internal lexical addresses and declaration keys direct execution and prevent accidental capture when inspecting a fragment. A hand-built identifier-shaped list carries no link.

## Guest conventions implemented in v0

```vf
rec[map, f, fn[xs,
    match[xs, [], h, t, ~(f(h), map(f)(t))]],

    let[prefix, .before,
    let[mark, fn[x, [prefix, x]],
    let[prefix, .after,
        map(mark)[.a, .b, prefix]]]]]
```

Result: `[[.before, .a], [.before, .b], [.before, .after]]`.

| VF term | Guest meaning |
|---|---|
| `~`, `[]`, `.a`, `{42}` | Nil or literal bytes |
| `x` | Read a guest variable |
| `fn[x, body]` | Unary function, with lexical capture |
| `f(x)`, `f(x)(y)`, `f[x,y]` | Eager application, curried calls, or one list operand |
| `let[x, value, body]` | Evaluate value in the outer scope, then bind x in body |
| `rec[f, x, rhs, body]` | Bind the recursive function f with parameter x and body rhs, then evaluate body |
| `~(h,t)`, `[a,b]` | Pair or proper list |
| `match[xs, empty, h, t, more]` | Inspect xs once. Run empty for nil or bind h and t and run more for a pair. |

The four special names are reserved in operator position. Raw VF lists with heads such as `.id` and `.lambda` have structural meaning. The guest accepts a subset of VF. Native binding forms, blocks, integer records and operator records are outside its term language. The guest expects well-shaped inputs with distinct match binders. Calls on data and matches on atoms or functions fail. Unbound guest variables fail during compilation, or on demand in the interpreter.

## Evidence

The [getter](examples/accessor.vf) compiles a path into a function in the guest language itself. It runs that function on three records and produces `[.read, .admin, .missing]`. The [closure example](examples/closures.vf) returns functions in lists and verifies independent captures. The [tests](test_vmeta.py) also guard access to every original parsed fork during two executions of the compiled getter. Direct interpretation trips that guard.

| Program | Interpret | Compile once | Execute compiled |
|---|---:|---:|---:|
| Nested calls | 4,185 | 4,223 | 201 |
| Sequence | 3,857 | 3,651 | 201 |
| Closures | 22,761 | 16,891 | 1,099 |
| Map | 29,839 | 14,733 | 2,321 |
| Getter | 52,093 | 29,741 | 3,657 |

These are iterations of the experimental machine loop. Parsing counts as one native call, so these numbers omit its internal cost. The compiler returns a v0 closure over a lexical stack. It creates behavior through higher-order functions without creating new v0 declarations at runtime. Whole environments can retain source data. The experiment demonstrates neither portable code emission nor arbitrary rebuilding of executable scopes.

[The machine](v0.py) is a Python experiment. It adds `term_parse` and a provisional `fruit_eq` for raw byte comparison alongside `terminate`. Equality returns a leaf on equal bytes and `.no` otherwise. This choice replaces the first experiment's bit-list representation. Native equality, form names and diagnostic conventions are experimental. The repository's main runtime and spec are unchanged.

This revision replaces the guest-specific reader from `artifacts/20261225-150434`. It revisits the [December compiler](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261214-083124/compiler/compile.vf) and [vmeta accessors](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261214-083124/vmeta/README.md).
