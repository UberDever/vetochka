# A small ML in lexical v0

**The compiler can produce new callable functions without creating a single v0 identifier at runtime.** The guest has names. The v0 program implementing it has lexical bindings. The compiler translates between them by resolving names to positions and returning functions that capture code and values.

This is an experiment against the [lexical v0 proposal](../20261225-145208/v0.md), with no piths. It uses a small executable model in this directory. The repository evaluator and spec are unchanged.

## Try it

Run from this directory with Python 3.10+ and its standard library.

```sh
python3 -B run.py -e 'let id = fun x -> x in id .hello'
python3 -B run.py examples/map.ml
python3 -B run.py examples/closures.ml
python3 -B run.py examples/accessor.ml --stats
python3 -B -m unittest -v
```

By default both paths run and compare printed observations. Use `--mode interpret` or `--mode compile` for one path. Functions print as `<fn>`. The tests call functions to check their behavior.

[The accessor example](examples/accessor.ml) goes one level deeper. It is an ML compiler for a tiny path language. It folds a list of instructions into a function, then uses that one function on three different records. The result is `[.read; .admin; .missing]`. The example uses an empty list for head and any nonempty list for tail.

## What lives where

| Component | Responsibility |
|---|---|
| [terms.py](terms.py) | Read ML syntax into inert trees. Expand list notation. Preserve spelling as data. |
| [common.vf](common.vf) | Shared v0 definitions for self-application, bit comparison, projections, lexical search, dispatch and guest values. |
| [interpret.vf](interpret.vf) | Evaluate a term directly. Each binding extends a closure that answers name queries. |
| [compile.vf](compile.vf) | Translate a term to a v0 function over a stack of guest values. Resolve names during compilation, generate closures, compile both arms of a match. |
| [v0.py](v0.py) | Read and execute the v0 subset. It knows nothing about ML. |
| [run.py](run.py) | Load files, run phases, compare observations and print results. |
| [test_vmeta.py](test_vmeta.py) | Scope, recursion, staging, differential checks and error timing. |

The two VF files are alternative continuations of the shared binder prefix. To bypass the ML reader completely, [this v0 client](examples/client.vf) constructs the term for `fun x -> x`, compiles it, and applies the resulting guest function twice.

```sh
{ echo '=[compiler,'; cat common.vf compile.vf; echo ']'; cat examples/client.vf; } | python3 -B v0.py
# ~(.left, .right)
```

To see the entire input to the machine, including the tree and driver, use the following command. The raw machine prints the encoded guest value. This bundle contains the compiler and input, so it compiles when run.

```sh
python3 -B run.py --mode compile --emit-vf examples/nested.ml | python3 -B v0.py
# .42
```

## Terms only

```ml
let rec map f =
  fun xs ->
    match xs with
      [] -> []
    | h :: t -> f h :: map f t
in
let prefix = .before in
let mark = fun x -> [prefix; x] in
let prefix = .after in
map mark [.a; .b; prefix]
```

This returns `[[.before; .a]; [.before; .b]; [.before; .after]]`. The inner function keeps the first binding of `prefix`.

| Form | Meaning |
|---|---|
| `[]`, `.red`, `.42` | Empty list and literal atoms. Digits here spell bytes. |
| `x` | Lexically scoped name |
| `fun x -> e` | Unary function. Nest for currying. |
| `f x y` | Left-associated, eager calls |
| `let x = e in body` | Evaluate e before introducing x |
| `let rec f x = e in body` | f is in scope in both e and body. x is local to e. |
| `h :: t`, `[a; b]` | Right-associated pairs. Lists end in `[]`. |
| `match xs with [] -> e \| h :: t -> b` | Evaluate xs once. Run only the chosen arm. The second arm binds h then t. |

Use parentheses for grouping. Application binds more tightly than cons. Comments start with `#`. There are no type declarations, inference, arithmetic or general pattern language. Calls on data and matches on atoms or functions fail when executed. The compiler rejects unresolved names even in an unused arm or uncalled function. The direct evaluator encounters them only on demand. Compare `--mode interpret` and `--mode compile` on `fun x -> missing`.

## How the compiler works

The compiler for `fun x -> e` compiles e once in a scope extended by x. The following is the resulting code template from [compile.vf](compile.vf).

```vf
\(stack)
    =[fn, \(arg)
        =[job, code(~(arg,stack))]
        =[v, job] v]
    ~(.fn,fn)
```

The two lambdas already have lexical declarations. Applying the first creates a guest function capturing the current stack. Applying the second adds a new argument to that stack. The body code already knows the offsets to use. The compiler constructs an arbitrary program by composing these fixed templates. No tree surgery on executable scopes is involved.

An application in this v0 model returns the closed body. It can return an operation. In `=[job, code(...)] =[v, job] v`, the first binder obtains a suspended binder and the second requests its execution. This convention is explicit throughout the VF sources. The guest is eager even though v0 performs one requested operation at a time. No host loop repeatedly forces guest terms.

The model accepts a lexical VF subset with unary calls, inline triage, split parameters only in the fork branch, binders, lists, forks and fruits. The only intrinsic used is provisional `.terminate` for errors. V0 lexical references address an environment slot. A split preserves both children's contexts. The model inspects data only. It leaves inspection of executable syntax outside the experiment.

### Tree protocol

A guest term is `~(opcode,payload)`. The opcode is a proper list of n leaves. Its length indexes the rule table in each pass. Fields below are right-nested pairs ending in the last field itself. The reader supplies well-formed trees.

| n | Rule | Fields |
|---|---|---|
| 0 | literal | leaf or fruit |
| 1 | reference | name |
| 2 | lambda | parameter, body |
| 3 | application | operator, operand |
| 4 | let | name, value, body |
| 5 | cons | first, rest |
| 6 | match | subject, empty arm, head name, tail name, cons arm |
| 7 | recursive let | function name, parameter, function body, continuation |

Names are UTF-8 bytes encoded as lists of bits, most significant first. Zero is a leaf and one is a fruit. The host supplies no binding identities. Two equal spellings are compared structurally in VF. Guest values use a leaf for nil, a fruit for an atom, `~(~, ~(h,t))` for a cons and `~(.fn,fn)` for a function. These wrappers let the guest report invalid operations without inspecting a callable.

## Evidence and limits

Counts below are iterations of the small v0 machine's control loop per phase, excluding loading, parsing and output. They measure this implementation, including its calling convention. They do not predict native performance.

| Program | Interpret | Compile once | Run compiled |
|---|---:|---:|---:|
| [Nested calls](examples/nested.ml) | 3,663 | 3,701 | 201 |
| [Sequencing](examples/sequence.ml) | 3,355 | 2,831 | 201 |
| [Extracted closures](examples/closures.ml) | 23,723 | 17,701 | 1,099 |
| [Recursive map](examples/map.ml) | 47,335 | 22,265 | 2,321 |
| [Generated getter](examples/accessor.ml) | 94,553 | 40,525 | 3,657 |

- **Staging.** The test suite guards the original input forks during execution. Direct interpretation trips the guard. The compiled getter runs twice under it. A bad call in a strict unused let fails at execution even after successful compilation.
- **Cost.** Renaming x to longidentifier in `(fun x -> x) .ok` raises compilation from 923 steps to 6,123. Compiled execution stays at 59. Byte equality would be the first native operation I would evaluate for compiler work. The current representation intentionally shows the cost without it.
- **Limits.** The target is a graph of closures inside this machine. Closures retain whole environments, which can retain source data even when execution never reads it. There is no serialization, C backend or proof for arbitrary programs. The step limit and host reader depth bound the experiments. The interpreter and compiler share a VM and helper library. Known answers and negative cases complement their agreement.

## Earlier experiments

- The [September vmeta sketches](../20260903-120000/picture.md#ii10-vmeta--a-pass-is-a-function-over-terms) proposed compiler passes over trees and generated accessors. They were illustrative.
- The [December module pass](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261214-083124/vmeta/README.md) used issued identities for keys and generated a selector. The new path example exercises generation and reuse. It does not repeat the export checks.
- The [December compiler](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261214-083124/compiler/compile.vf) used bindings as identity tests and `unique` to build lambda headers. The new compiler replaces both mechanisms. Nested calls and sequencing reproduce the payloads 42 and 7 as dot atoms.
- The [December interpreter](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261214-083124/interpreter/README.md) tested a different guest calculus and distinguished returning a call from running it. The present comparison runs both paths on the same ML terms.

**Assessment.** This supports keeping v0 small for writing guest-language compilers. It establishes a viable path for generating behavior through higher-order functions. It leaves a different requirement open, namely transforming arbitrary v0 syntax into newly linked executable v0 functions. That would need a separate route for lexical resolution.
