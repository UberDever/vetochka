# What can we build in VF?

**The same VF evaluator can run a language implementation, inspect and check
a module, build executable functions and emit C that a separate client uses.**
Three small programs also show where rebuilding syntax changes execution.
That matters for any compiler pass that needs to leave untouched code alone.

These are experiments against [the December CESK](../20261213-175805/) at
[b6c7b90](https://github.com/UberDever/vetochka/commit/b6c7b90768e283d3dc5f6f13c48820d7cee33840).
No evaluator changes, Python callbacks inside the language or new intrinsics
were needed. [Survey](survey.md) maps the 2026 experiments to these ports.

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

The 48 checks include three named `test_gap_*` cases. They pass **when the
difference reproduces**. Each compares two paths on the same machine.

| Change to the program | Original | After the change |
|---|---|---|
| [Copy a lambda's outer fork](reflection/split.vf) with `\[~[h,t]] ~[h,t]` | `.x` | `expected an identifier` |
| [Copy just a supplied row](reflection/installed.vf) that already captures its parameter | `.new` | `.old` |
| [Splice an earlier clause list](compiler/splice.vf) into a generated binder | `{42}` | `callee is not a lambda` |

The first two changes preserve the visible tree but alter which closure
gets installed. The third loses access to a completed prefix binding.
This is why the compiler emits local ANF bindings per call. The open
question is which transformations should preserve behavior when a
subtree already carries an environment. The [reflection notes](reflection/)
and [compiler notes](compiler/) trace the differences. No precedence change
is assumed here.
