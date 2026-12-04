# v0 closure-relation evaluator

This experiment covers lambda application, case selection, and contextual tree data. It uses direct lowering and runtime links under (04.12.26, 1), (04.12.26, 3), and (04.12.26, 4). Each case has a body closure. One argument step updates the declaration links in all body closures, and saturation enters the first matching body. The operand retains the application-site relations. A focused hole returns as an identifier in its context, and a focused linked declaration with no argument aborts.

## Run

From the repository root:

```sh
python3 -B -m unittest discover -s artifacts/20261204-135350 -v
python3 -B artifacts/20261204-135350/evaluator.py --execute example.vf
```

For example, `example.vf` can contain `(\[x] x)(.data)`. Pass `--execute` to install the source expression at the program counter. Omit it to inspect the lowered tree. The API can retain a partial lambda or a contextual application result across separate calls to `execute`.

## Cases revisited

- The December execution trace runs with `a=5` supplied by the harness. A separate case gives the application site `a=7` and its outer scope `a=5`.
- The 22 November cases cover all three tree shapes, independent reuse of a partial application, two inspected positions, the first matching row, and malformed or unmatched rows.
- The runtime construction cases assemble a header and a case from contextual data. One case supplies the same UTF-8 bytes to both ends of a declaration link at runtime. Another opens a constructed lambda whose declaration masks an enclosing binding of the same name.
- Dot-symbol tests cover `.*`, `.data`, `.::`, the left-to-right postfix chain, multiline case rows, and continuation trivia.

The retained November [case-lambda experiment](../20261122-095953/case-lambdas/notes.md) also has binder and parser-issued identifier tests. This run uses the December rules and seeds ambient bindings in the harness. Application trees returned through identifier links remain contextual data. Binder execution and appliance-specific operator semantics are outside the experiment.

The raw construction examples use a singleton tag head, including `[[{:id}], {x}]`, `[[{$}], f, x]`, and `[[{:lambda}], ~, header, row, ...]`. Source symbols lower to fruits that include the dot. This representation lets the experiment use primitive trees in the construction tests while the unified syntax chapter's full lowering is still open.
