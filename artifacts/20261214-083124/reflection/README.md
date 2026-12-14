# Does rebuilding a fork preserve its behavior?

Run `python3 -B test_reflection.py -v` here. Each file contains one VF term. Python loads the term, calls the returned functions when needed and checks the results.

## Reconstruction

Both [split](split.vf) and [installed](installed.vf) use
`\[~[h,t]] ?[.fork] ~[h,t]`. The [original results](https://github.com/UberDever/vetochka/tree/06b8664485a8ec10f66206bd7423ea1441c75c17/artifacts/20261214-083124/reflection)
differed after this one operation.

1. In `split`, both headers resolve `p` at its saved site. Evaluation of both lambda trees
   aborts because `.outer` is a fruit where the header requires an identifier.
   The second branch passes the raw tree as an operand so it can be copied
   before the program counter reaches the reconstructed lambda tree.
   An authored `\[p] p` gets its fresh parameter during lowering.
2. In `installed`, the row already binds its parameter to `.old`. The two
   calls with `.new` leave that occurrence alone. The program returns
   `[.old, .old, .old, .old]`, consistent with the earlier
   [installed-row example](https://github.com/UberDever/vetochka/blob/d18d3729abc59553bb4df172ae15be4f139b3700/artifacts/20261201-175000/RowClosures.lean#L372-L374).
3. In [escaped](escaped.vf), `p = f(.first)` leaves the second parameter
   `y` linked. The program copies the body identifier into a list before
   calling `p(.left)` and `p(.right)`. Each call supplies its own body closure.
   The test checks both answers and verifies that the saved occurrence
   is a hole when focused outside the original closure.
4. [relink](relink.vf) extracts a whole body with one bound occurrence,
   one link and one free occurrence. The new header can link `y` again.
   The bound value of `x` wins and the unrelated hole `z` stays free.

## Controls and changed expectations

These ports revisit the [23 November catalogue](https://github.com/UberDever/vetochka/blob/2c3b972e72d1c28717118c45c3ecaaad13b7d3ce/artifacts/20261122-095953/solutions/catalogue.py#L334-L383) under the current closure rules.

| VF | Earlier case | What the check establishes |
|---|---|---|
| [rebuild](rebuild.vf) | E2–E3 and [buildTrace](https://github.com/UberDever/vetochka/blob/d18d3729abc59553bb4df172ae15be4f139b3700/artifacts/20261201-175000/RowClosures.lean#L332-L345) | Extract the actual header and row of a closure. Reassemble directly and by two curried helpers in opposite orders. Copy each partial helper as well. All six calls retain `.captured` and receive distinct arguments. |
| [reflected](reflected.vf) | F3 | Feed a reflected split parameter back through the same function. The partial and its copy keep the very same issued identity free while binding the local parameter to different values. |
| [linked](linked.vf) | F2 | A leaf does not supply the left child. Focusing it aborts before the attempted second call. |
| [captured](captured.vf) | C6 | An assembled binder tree sees `.nine` directly. A function created earlier keeps its hole. November's substitution experiment expected the function to see the later binding too. |
| [parity](parity.vf) | G2, G3 depth | Two functions pass each other explicitly. Inputs of lengths 0, 1, 2, 3 and 300 take at most two continuation entries. This measures stack use only. |
| [arithmetic](arithmetic.vf) | G4 | A VF fixpoint supplies recursive addition, multiplication, factorial and Fibonacci over unary lists. The harness checks every successor and the final leaf for 3! and Fibonacci(6). |

[Size and first](size.vf) adapts the [English](../../20261124-214647/corpus/en/05-core-rows.vf),
[Russian](https://github.com/UberDever/vetochka/blob/9e4891dd7d6e3d9170d8ab258a69c1158269465b/artifacts/20261124-214647/corpus/ru/05-core-rows.vf)
and [Chinese](https://github.com/UberDever/vetochka/blob/9e4891dd7d6e3d9170d8ab258a69c1158269465b/artifacts/20261124-214647/corpus/zh/05-core-rows.vf)
syntax examples into one executable program. Its accumulator counts a successor for every
fork and fruit. The old input counts two, an empty fruit counts one, and a leaf counts zero.
