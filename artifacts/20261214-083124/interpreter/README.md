# Two ways to run code in VF

[The 20 October question](../../20260926-091318/2026-10-23-application-inspection-transcript.md#L698) separates two jobs. When the operand and function are already VF values, extract them and call `fn(arg)`. When they describe a different calculus, a VF program can choose that calculus’s reduction rules.

Run from this directory. Both VF files return unary functions.

```sh
python3 -B test_interpreter.py -v
python3 -B ../../20261213-175805/vf.py "=[drive = $(cat drive.vf)] drive(~[.step, (\[x] ~[~,x])(.ok)])"
python3 -B ../../20261213-175805/vf.py "=[execute = $(cat exec.vf)] execute(~[[.app], ~[~, ~]])"
```

The two expressions return `.ok` and `~[~, ~]` respectively.

## Enter a saved VF call

[drive.vf](drive.vf) adapts [November’s force loop](../../20261122-095953/force-flat.vf) and [the original tests](../../20261120-172943/test_force.py). A producer returns `~[~, answer]` to stop or `~[.step, fn(arg)]` to continue. Triage splits the saved application and the driver applies its fields in VF. The callee keeps the scope where the call was built.

- Returning a saved call to a function that uses `unique` issues zero identities. Entering the same call form issues one.
- Both one and 128 further requests reached `.done` with at most three continuation entries. This measures K only. The store still grows.
- The prototype lacks fruit equality. The driver trusts producers to supply bare unary calls without metadata. Any fruit flag means continue. It checks the field count but cannot authenticate the application tag. A lambda can run a binder in its body. The driver has no general rule to execute a supplied binder tree.

## Interpret quoted triage

[exec.vf](exec.vf) implements [October’s seven rules](../../20260926-091318/exec.md#evaluator) with self-application. VF trees replace the old Scott quotation. Tag **shape** selects the constructor.

| Guest expression | VF data |
| --- | --- |
| Leaf | `~` |
| Stem | `~[~, p]` |
| Fork | `~[.fork, ~[p, q]]` |
| Application | `~[[.app], ~[f, x]]` |

Only rule 3 demands the operand root. Rule 2 distributes the raw operand to both branches. A call inside a returned constructor can be extracted and passed through the interpreter again.

The [tests](test_interpreter.py) reproduce all 11 original quotation and result examples, exercise [transparent wrapper projection and forwarding](../../20260926-091318/tagging_scratchpad.py), and compare all 285 ordered terms through seven nodes with [the archived interpreter](../../20260926-091318/exec_scratchpad.py). Each guest constructor, including application, counts once. All results agreed. The archived Python code supplies expected results only. The unselected diverging term survives as data. A direct run of that term exhausts 1,000 CESK steps, bounded evidence only.

This guest language covers pure triage, with no names or host effects. Its quotation format is local to this experiment.
