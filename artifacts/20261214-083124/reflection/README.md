# Does rebuilding a fork preserve its behavior?

Run `python3 -B test_reflection.py -v` here. Each file contains one VF term. Python loads the term, calls the returned functions when needed and checks the results. The two `test_gap_*` checks pin **differences** observed on [b6c7b90](https://github.com/UberDever/vetochka/tree/b6c7b90/artifacts/20261213-175805). A green run means the differences reproduced.

## Two counterexamples

Both use the same one-level copy, `\[~[h,t]] ~[h,t]`.

1. [split.vf](split.vf) binds `p = .outer` and constructs `f = [.lambda, ~, [[p]], ~[[.*], p]]`. The program returns a selector. Passing `~` applies `f(.x)` and returns `.x`. Passing `.copy` applies the copied function to the same argument and aborts with `expected an identifier`. Crossing the copied tail's closure makes the [header reader](../../20261213-175805/cells.py#L178-L196) see a supplied slot. It reads `.outer` as the declaration.
2. [installed.vf](installed.vf) takes a header from a lambda and a row from an invocation that bound its parameter to `.old`. The row body reads `.old` before and after the experiment. A new lambda built with that row returns `.new`. Substituting a one-level copy of just the row returns `.old`. In [apply](../../20261213-175805/cesk.py#L100-L115), a direct row gets the new declaration over its saved environment. A copied row body goes through the tail variable back into the old closure.

The [December Lean model](https://github.com/UberDever/vetochka/blob/d18d3729abc59553bb4df172ae15be4f139b3700/artifacts/20261201-175000/RowClosures.lean#L260-L267) reconstructed a fork from its two raw children. Here VF triage also carries each child's environment. [The installed-row example](https://github.com/UberDever/vetochka/blob/d18d3729abc59553bb4df172ae15be4f139b3700/artifacts/20261201-175000/RowClosures.lean#L372-L374) kept `.old`. Whether an already bound occurrence in an imported row may be rebound is a live question for transformations that rebuild code.

## Controls and changed expectations

These ports revisit the [23 November catalogue](https://github.com/UberDever/vetochka/blob/2c3b972e72d1c28717118c45c3ecaaad13b7d3ce/artifacts/20261122-095953/solutions/catalogue.py#L334-L383) under the current closure rules.

| VF | Earlier case | What the check establishes |
|---|---|---|
| [rebuild](rebuild.vf) | E2–E3 and [buildTrace](https://github.com/UberDever/vetochka/blob/d18d3729abc59553bb4df172ae15be4f139b3700/artifacts/20261201-175000/RowClosures.lean#L332-L345) | Extract the actual header and row of a closure. Reassemble directly and by two curried helpers in opposite orders. Copy each partial helper as well. All six calls retain `.captured` and receive distinct arguments. |
| [reflected](reflected.vf) | F3 | Feed a reflected split parameter back through the same function. The partial and its copy keep the very same issued identity free while binding the local parameter to different values. |
| [linked](linked.vf) | F2 | A leaf does not supply the left child. Focusing it aborts before the attempted second call. |
| [captured](captured.vf) | C6 | An assembled binder sees `.nine` directly. A function created earlier keeps its hole. November's substitution experiment expected the function to see the later binding too. |
| [parity](parity.vf) | G2, G3 depth | Two functions pass each other explicitly. Inputs of lengths 0, 1, 2, 3 and 300 take at most two continuation entries. This measures stack use only. |
| [arithmetic](arithmetic.vf) | G4 | A VF fixpoint supplies recursive addition, multiplication, factorial and Fibonacci over unary lists. The harness checks every successor and the final leaf for 3! and Fibonacci(6). |

[Size and first](size.vf) adapts the [English](../../20261124-214647/corpus/en/05-core-rows.vf),
[Russian](https://github.com/UberDever/vetochka/blob/9e4891dd7d6e3d9170d8ab258a69c1158269465b/artifacts/20261124-214647/corpus/ru/05-core-rows.vf)
and [Chinese](https://github.com/UberDever/vetochka/blob/9e4891dd7d6e3d9170d8ab258a69c1158269465b/artifacts/20261124-214647/corpus/zh/05-core-rows.vf)
syntax examples into one executable program. Its accumulator counts a successor for every
fork and fruit. The old input counts two, an empty fruit counts one, and a leaf counts zero.
