# v0 CESK experiment

The [implementation draft](../20261214-085409/machine.md) describes the runtime values, dispatch rules and worked traces.

Run from this directory with Python 3.10 or later.

```sh
python3 -B vf.py --packed --trace '(\[x,y] x)(.ok)'
python3 -B vf.py --packed --trace '(\[x] x)(5)'
python3 -B -m unittest discover
```

Source forms are trees. Evaluating a lambda tree yields a **lambda**.
A binder tree runs its clauses in order and returns its body’s result.

The first trace ends in `Lambda [111]`. The second ends in `Closure [110]` holding `5`.
In both cases the low three bits belong to the incoming reference.

| Kind | Machine value | When control reaches it |
| --- | --- | --- |
| `001` | Fork | A lambda tree evaluates to a lambda. Evaluation links all cases and leaves their bodies untouched. |
| `110` | Closure(value, env) | Install the environment and enter the value. |
| `111` | Lambda(tree, env) | Return the reference to the continuation. A pending application supplies one argument to every case. |

An application with parameters remaining returns another lambda.
The progress field starts at `~`. A partial carries an opaque fruit that
references the proper list of supplied operands in this store. The list
determines the next parameter and supplies the arguments for final triage.
When rebuilding a partial, copy the progress field unchanged. A copied row
can reach its saved case closure through an identifier. The evaluator
reuses that closure so earlier operands keep their original scope.

VF inspection sees a fork headed by `.lambda` for both the tree and the lambda.

The default store uses Python slots. `--packed` runs the same interpreter on one
8 KiB allocation window with two-byte references and out-of-line fruits.
Each closure or lambda occupies four bytes, with the value reference first.
The first four bytes of the window are reserved for a long reference.
`test_packed.py` also reads the records from a second window through a signed
backward hop and reuses the recovered partial in two calls.
