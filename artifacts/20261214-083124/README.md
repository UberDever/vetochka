# What can we build in VF?

**The same VF evaluator can run a language implementation, inspect and check
a module, build executable functions and emit C that a separate client uses.**
The [survey](survey.md) maps the 2026 experiments to these ports.
The [original run](https://github.com/UberDever/vetochka/tree/06b8664485a8ec10f66206bd7423ea1441c75c17/artifacts/20261214-083124)
exposed three reconstruction bugs in the [December CESK](../20261213-175805/).
The same programs now check that both paths agree.

## Try the whole path

Use Python 3.10+ and a C11 compiler named `cc`. From this directory run

```sh
python3 -B check.py
python3 -B demo.py
out=$(mktemp -d)
python3 -B demo.py --emit-c > "$out/routes.c"
cc -std=c11 -Ito_c "$out/routes.c" to_c/probe.c -o "$out/probe"
"$out/probe" 00 01 10 11
```

[The build program](build.vf) publishes [a small source program](routes.vf)
as a checked module member. A generated accessor selects it. A VF compiler
turns the source into a closure. Calling that closure computes the table

```vf
~[~[{GET}, ~], ~[{GET}, {POST}]]
```

The left value of both branches remains `GET` because a function captured
it before a local redefinition. The VF backend specializes the table into
[nested C branches](generated/routes.c). The probe prints `474554`, `-`,
`474554`, `504f5354` on separate lines, meaning GET, miss, GET, POST.
The executable needs only the C function and its [header](to_c/choose.h).

## What the checks establish

| Experiment | Observation |
|---|---|
| [Compiler](compiler/) | Seven forms, lexical resolution, higher-order calls and sequencing. The two November programs return `{42}` and `{7}`. An invalid reference fails at compile time. An invalid call fails at run time. |
| [Interpreter](interpreter/) | A VF interpreter implements October's seven guest rules. All 285 terms through seven nodes agree with the archived interpreter. Another VF driver distinguishes saving a call from executing it. |
| [Primitive vmeta](vmeta/) | Read inert declarations, detect duplicate identities before publishing, collect exported names and generate a callable selector. An invalid private call stays inert. |
| [Datatype library](datatype/) | From one declaration VF derives a [tagged union, constructors and recursive sum](generated/tree.h). C clients verify two distinct layouts, including November's sums 2, 10 and 20. |
| [Tree to C](to_c/) | Give any finite triage-readable tree a path-selection meaning. Compile and run the generated C against 121 paths, every byte value, empty payloads and missing branches. |
| [Reflection and recursion](reflection/) | Reuse partial functions, reflect parameters across activations, run mutual recursion to depth 300, compute factorial and Fibonacci, and execute a multilingual tree fold. |

The host loads trusted VF files, links their values in one store, prints
results, renders fragments and runs `cc`. VF chooses the operations, walks
trees and emits the C. The two backends target specific languages. Arbitrary
VF function translation, cross-store persistence, host effects, general
ownership checking and performance claims remain outside this evidence.

## Three discrepancies to keep visible

The compiler rule in (14.12.26, 13) distinguishes identity from linkage.

> Decomposing and reconstructing a tree must preserve identifier identities, captured bindings and observable behavior. Linkage is established by construction.

| Transformation | Before the fix, direct / rebuilt | Now, both paths |
|---|---|---|
| [Copy a lambda tree's outer fork](reflection/split.vf) with `\[~[h,t]] ?[.fork] ~[h,t]` | `.x` / abort | Abort during evaluation because `p` already denotes `.outer` |
| [Copy a supplied row](reflection/installed.vf) | `.new` / `.old` | `.old` because the row captured a bound occurrence |
| [Splice a saved clause list](compiler/splice.vf) | `{42}` / callee error | `{42}` because the prefix binds the hole in the suffix |

[An additional check](reflection/escaped.vf) copies a linked identifier from
a partial application and saves it in a list. Calling the partial twice yields
`.left` and `.right`. The external copy is a hole with the same private
identity. Focusing the original unsupplied occurrence inside its declaring
scope still aborts.

[Rebuilding a partial body](reflection/relink.vf) exercises all three states.
After binding `x` to `.a`, the extracted body is `~[.a,~[y,z]]`. A new lambda
with the same header supplies `.new` to `y`. The original partial independently
accepts `.old`. Both retain `.a` and leave `z` free.
