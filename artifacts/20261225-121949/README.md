# Does moving lambda setup to application change the result?

Yes, under the December extraction rules. The difference appears when a program extracts a whole function from a pair before calling it. It requires no invalid declaration, private-state manipulation or conflict with the function's parameter.

## Witness

In the current VF notation, with one supplied binder clause:

```vf
=[p, [x]]
=[c, ~(x, .a)]
[.binder, [~], c,
    =[f, \(u) p]
    =[h, \(l, r) l]
    =[g, h([f])]
    =[q, g(~)]
    h(q)]
```

The two free occurrences of `x` share one issued identity. The binder receives the pair through `c` so it binds precisely that identity. Writing an inline declaration `=[x, .a]` would issue a fresh identity and spoil the test. The replay builds the lowered term directly and checks the corresponding older spelling with the checkpoint reader too.

1. Save `p` while `x` is a hole. Later, supply `.a` for that identity. The original pair stays unchanged.
2. Define `f` in the later environment. Extract it as the first child of `[f]`. Only the whole function crosses this boundary. Its body stays inside.
3. Call the extracted function. Returning `p` normally carries the intervening binding into the pair, so the final head is `.a`.
4. The checkpoint's rule 10 leaves a prepared lambda intact. With preparation deferred, the same extraction reaches an ordinary closure and marks its saved environment. Rule 9 skips the marked binding when returning `p`. The final head is the hole `x`, observable as a fork instead of a fruit.

## Controls

| How the binder obtains f | Before calling f | Checkpoint | Delay until call | Delay and protect all lambda trees |
|---|---|---|---|---|
| Evaluate the lambda | Use directly | `.a` | `.a` | `.a` |
| Evaluate the lambda | Extract from `[f]` | `.a` | hole | `.a` |
| Return the same syntax via identity | Use directly | `.a` | `.a` | `.a` |
| Return the same syntax via identity | Extract from `[f]` | hole | hole | `.a` |

For the last two rows the right-hand side for `f` is `(\(t) t)(\(u) p)`. A binder requests one operation. This call returns the lambda syntax without evaluating it. Deferring all setup collapses the two ways of obtaining `f` into the same saved term and environment. Exempting every lambda from extraction changes the last row.

Preserving both results requires retaining the distinction by extraction time. This example does not require allocating parameter reservations early. A separate validation test binds an unused lambda with a fruit in the parameter position. Eager validation aborts, while delayed validation returns `.ok`.

## Replay

Run `python3 -B replay.py` here. Add `--trace` to see the lookup stacks. In the first split example the pending block for `x` is `E3` in the checkpoint and `E3*` in the delayed run. The star marks a block skipped on return.

- [cesk.py](cesk.py) is a copy of the project's [18 December checkpoint](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261218-141148/cesk.py). [Rules 7–10](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261216-183922/machine.md#7-look-up) define the interaction.
- [replay.py](replay.py) compares that machine with one change to defer evaluation. It then repeats the comparison for a single-body unary subset with the proposed metadata layout, including direct application without reservation slots and the alternative extraction policy. The subset covers these inputs only. It retains the checkpoint's identifier encoding and environment machinery.
