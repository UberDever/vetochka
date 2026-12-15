# Unary v0 with VF shorthand

**A partial application can be the inner lambda.** The [machine](unary.py)
has no arity counter, saved operand list or operation for updating every row
of a partial. [VF](lower.py) takes care of multi-argument calls, several
bindings and joint triage. The [December machine](../20261213-175805/) stays
available as the control.

```vf
=[f = \[x,y] ~[x,y]] f(.a,.b)
```

VF emits the equivalent of

```vf
=[f = \[x] \[y] ~[x,y]] =[p = f(.a)] p(.b)
```

`p` is fresh. Each operand retains its call site. The intermediate call runs
because it is the right-hand side of a binder. `f[.a,.b]` still supplies a
single proper list. `f()` supplies `~`.

## What v0 executes

| VF | Lowered tree, with metadata omitted |
| --- | --- |
| `f(a)` | `[.$,f,a]` |
| `\[x] x` | `[.lambda,[x],~[.*,x]]` |
| `\[~[l,r]] ?[.fork] l` | `[.lambda,[l,r],~[.fork,l]]` |
| `=[x = rhs] body` | `[.binder,~[x,rhs],body]` |

A two-name parameter splits **one** operand. A lambda can still have multiple
ordered cases, each with a single pattern. Evaluating a lambda tree checks
its parameter and cases and closes each body without entering it. A call
binds the supplied operand or its parts in the first matching case and
enters that body. A returned inner lambda can be reused or disassembled.
The inner declaration is checked when its own tree is evaluated.

The continuation is still a stack of references. For a binder, the machine
saves the binder closure, enters the right-hand side and resumes at the body
with one more binding. The body itself can be the next binder. No clause
cursor is required. An empty VF binder lowers to its body.

The experiment reuses the parser, identifier issuance and lookup, extraction,
cell formats and stores. The shared store still initializes the old progress
table with its empty sentinel. The unary evaluator never reads or extends that
table. Runtime-built trees must use the layouts above. Only `unique` is
implemented among intrinsics. No ZINC optimization is active.

## What happens to joint triage

```vf
\[~[a,b],~[c,d]]
  ?[.leaf,.fork] c
  ?[.fork,.leaf] b
  ?[.*,.*] .fallback
```

* Wildcards in all earlier columns give ordinary nesting. The final lambda
  tests the last column.
* With one earlier tested split, the split already observes the shape.
  Keep all matching rows in order, including wildcards. In this example a
  first fork leaves the second and third rows. If no row survives, the
  generated branch consumes the remaining operands before a failing match.
* A whole operand can stay unread. In `?[.*,.leaf]` followed by `?[.fruit,.*]`,
  a leaf in the second position wins without inspecting the first argument.
  VF delays the tests and shares the next row by reference. This path also
  handles multiple earlier tested columns. A split still happens at its
  original call boundary.

[The oracle](triage.py) scans rows in order. It checks every one- and two-row
table over two split positions, plus a four-row table over three positions.
Both machines agreed on 2,475 inputs across 273 tables. Every proper prefix
returned a lambda, including prefixes that cannot match any row. This checks
shape selection and failure timing. It cannot establish scope equivalence.

## A difference you can observe

Use the **same issued identity** for the hole passed first and the declaration
introduced second. Equal UTF-8 spellings alone cannot trigger this.

```vf
=[i = unique({y}),
  f = [.lambda,[x],~[.*,[.lambda,[i],~[.*,~[x,i]]]]],
  p = f(i)
] p(.b)
```

| Interpretation | Result |
| --- | --- |
| Old grouped header `[[x],[i]]` | `~[y,.b]` |
| Explicitly nested lambdas on the old machine | `~[.b,.b]` |
| Unary v0 above | `~[.b,.b]` |

In the grouped version both declarations are already in one case environment
when `x` receives the hole. With nesting, `x` receives the hole before the
inner lambda introduces a new declaration layer. That matching identity can
link to the inner declaration. Both copies then see `.b`.

[Direct reflection](examples/direct.vf) extracts a declaration from a real
inner lambda and reuses it with a copied partial. [The port](ports/reflection/reflected.vf)
preserves the previous result by closing the pair builder before `l` is introduced.

```vf
f = \[x] =[pair = \[v] ~[x,v]] \[~[l,r]] ?[.fork] pair(l)
```

That is a deliberate scope change in the client. The experiment defines the
simple VF form by exact nesting. Adopting that behavior for reflective programs
is the open language decision.

## Cost

The [small workloads](results.csv) use identical sequences of calls with
explicit intermediate bindings. The first four select `x1` after all calls.
The middle column runs explicit nesting on the old machine. All byte counts
include the loaded tree and allocations during execution.

| Workload | Grouped B | Nested B | Unary B | Unary CPU change, median [Q1, Q3] |
| --- | ---: | ---: | ---: | ---: |
| 2 arguments | 582 | 580 | 548 | −9.8% [−26.9, +8.6] |
| 3 arguments | 860 | 840 | 796 | −20.5% [−31.1, −9.2] |
| 4 arguments | 1,154 | 1,100 | 1,044 | −28.5% [−35.2, −15.9] |
| 8 arguments | 2,490 | 2,140 | 2,036 | −47.9% [−61.1, −38.1] |
| Two splits, fallback row | 835 | — | 816 | −23.1% [−35.1, −11.0] |
| Two splits, uncovered prefix | 734 | — | 825 | −13.6% [−26.3, −3.7] |
| Delayed whole-operand test | 636 | — | 858 | +9.2% [−8.4, +38.6] |

For eight arguments, unary takes **41 steps vs 27** and reads the store
5,180 times vs 9,848. Each machine allocates eight lambda cells. Removing
progress makes transitions cheaper here even while entering more bodies.
The last call alone allocates 36 vs 92 bytes. A delayed test costs extra
code and an extra lambda. Its timing varies enough to leave the sign open.

The unmodified [recursive VF client](../20261214-083124/reflection/arithmetic.vf)
computes `fact(3)` and `fib(6)` together. Both returned 6 and 8 with a maximum
continuation depth of eight. It exceeds the packed store's single window.
[On the ordinary store](arithmetic.csv), cumulative distinct cells fell from
9,903 to 9,733 (−1.7%), steps rose from 1,531 to 1,879, and median process
CPU time fell 20.4% [−22.7%, −18.5%].

### Measurement boundaries

* `pre_B` counts packed records before execution, excluding four reserved
  bytes. `run_B` counts bytes added, including generated closures and frames.
  Their sum measures cumulative packed storage. Peak live memory, Python
  object overhead, side tables and garbage collection are outside this metric.
* `full` includes ANF binders. `direct` builds a fresh application per call
  in the host. `last` starts with the partial already prepared. `binders`
  isolates sequential binding. `reads` counts store indexing operations.
* CPython 3.12.14 on a Xeon Platinum 8573C. Separate ordinary-store runs
  use process CPU time, fresh states, cyclic GC disabled, one warmup and 20
  paired batches in alternating order. Parsing, lowering, setup and result
  checks are outside the clock. Each percentage compares with the grouped
  run in its batch. Quartiles describe variation on this host. These
  measurements cannot predict a native implementation.

## Reproduce

From this directory with Python 3.10+ and a C11 compiler named `cc`, run

```sh
python3 -B unary.py --packed --trace '(\[x,y] ~[x,y])(.a,.b)'
python3 -B unary.py "$(cat examples/direct.vf)"
python3 -B -m unittest
python3 -B triage.py
python3 -B replay.py
python3 -B bench.py --rounds 20
python3 -B bench.py --arithmetic --rounds 20
```

Omit `--rounds 20` for just the deterministic counts.
[Replay](replay.py) runs the [December suite](../20261214-083124/) in a
temporary copy, changing the machine imports and overlaying [11 VF files](ports/).
All 50 tests pass with their original assertions, including the 285 guest
terms checked against October, the module pass, the VF compiler, recursion,
reflection and generated C probes.

For the migration check use `python3 -B replay.py --original`. It deliberately
exits unsuccessfully. Only 26 of 50 tests pass without the VF ports. Code
that emits or inspects old headers and clause lists depends on the layout.
The module port probes one member per binder. The reflected partial above
also needs an explicit choice of scope.
