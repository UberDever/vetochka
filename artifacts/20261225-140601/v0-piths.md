# v0 entities and piths

Initialization establishes private state for use. Specialization gives the machine a faster way to access a tree. A specialized lambda can still be syntax, and a lambda built from ordinary forks can be initialized.

`M` stands for `[private, ...meta]`. Its smallest form without private state is `[~]`. Application has no metadata slot. The payload layouts for lambda, binder, triage and intrinsic are working proposals. The last column gives examples of optional cell layouts when the parser or resolver knows the structure.

| Entity | Pith or primitive | Initialization | Possible specialization |
|---|---|---|---|
| Leaf | `~` | None | Primitive |
| Fork | `~(left, right)` | None | Primitive |
| Fruit | Bytes, e.g. `{a}` | None | Primitive |
| Identifier | `[.id, M, {x}]` for an open identifier | Issue an identity during resolution or through `unique` | Store the lookup key directly |
| Lambda | `[.lambda, M, param, body]` | A binder establishes parameter links in the body once | Store the parameter mode, known keys and body reference |
| Application | `[.$, callee, operand]` | None | Store callee and operand references |
| Binder | `[.binder, M, clause, body]` | None | Store declaration, value and body references for an inline clause |
| Triage | `[.triage, M, onLeaf, onFork, onFruit]` | None | Three branch references, proposed |
| Intrinsic | `[.intrinsic, M, name]` | None | Store a dispatch index for a known name |

## Binding and calling

- An identifier retains its issued identity. A bound occurrence leads to its target. The environment determines the result of lookup.
- A binder clause is `~(par, val)`. A unary lambda takes a whole operand with `[x]`. A split parameter `~(l, r)` belongs in the fork branch of a triage. Supply a dynamic declaration as a whole pair. The parser can retain a reference to that pair until its contents can be resolved.
- Lambda initialization links matching holes in the body, including holes inside previously bound values. Existing targets survive. The declaration itself remains unreserved. A later binding can still fill other holes. Each call supplies its argument to the established links.
- Direct application requires an initialized lambda when calling a lambda. Triage selects among three initialized lambdas by operand shape. Only the binder forces initialization. A call returning lambda syntax leaves construction to a subsequent binder.

## Storage

References and closures exist only in cells. A closure supplies a saved environment, including for triage. Neither has a language pith. A specialized representation must preserve the observable tree, including public metadata. Reusing an extracted private term gives no guarantee of recovering its meaning.

This inventory updates the [earlier table](../20261225-132005/v0-piths.md) with the [25 December decisions](../../devlog/log.md#251226), especially entries 18, 23 and 24.
