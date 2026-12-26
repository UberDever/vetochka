# v0 entities and piths

Working inventory for 25 December. The [decisions](../../devlog/log.md#251226) establish that initialization and specialization can happen independently. Initialization gives a tree private execution state. Specialization changes how cells store a tree while preserving its pith and behavior.

`M` stands for `[private, ...meta]`, with `~` in the first position when there is no private state. The shortest such metadata list is `[~]`. Application omits the entire list. An asterisk marks a proposed layout or behavior. The cell names illustrate possible implementations.

| Entity | Pith or structural observation | Initialization | Cell specialization |
|---|---|---|---|
| Leaf | `~` | None | Primitive, immediate |
| Fork | `~(left, right)` | None | Primitive, two references |
| Fruit | Its bytes, e.g. `~{61}` or `{a}` | None | Primitive, inline or out of line |
| Identifier | `[.id, M, {x}]` for a hole. A binding leads to the target. | Issue identity during resolution or via `unique`. No new identity on lookup. | Eligible, `ID` |
| Lambda | `[.lambda, M, param, body]`* | A binder constructs the lambda, establishing its parameter links. Reuse preserves them. | Eligible, `LAMBDA` |
| Application | `[.$, callee, operand]` | None | Eligible, `APPLY` |
| Binder | `[.binder, M, ~(par, val), body]`* | None | Parse time, e.g. direct references to the declaration, value and body |
| Triage | `[.triage, M, onLeaf, onFork, onFruit]`* | None. All three branches must already be initialized lambdas. | Optional proposal*, three branch references |
| Intrinsic | `[.intrinsic, M, name]`*, e.g. `[.intrinsic, [~], .unique]` | None | Parse time, e.g. a dispatch index for a known intrinsic |

## Storage only

References and closures have no v0 tag or pith of their own. A reference leads to a term. A closure also supplies the saved environment. This handles the definition environment of a triage.

## Construction and use

```vf
=[leaf,  \(a) ~]
=[fork,  \(l, r) l]
=[fruit, \(b) b]
=[t, ?(leaf, fork, fruit)]
t(~(.left, .right))             # .left
```

Only a binder forces an operation. When it constructs a lambda, the declaration links only matching holes in the body. Existing bindings survive. A bound identifier can lead to a tree containing matching holes of its own. Each call supplies the linked position for that call. Triage selects an already constructed lambda. Neither triage nor direct application initializes a lambda implicitly.

A lambda tree carried as data retains the bindings of its saved environment until construction. A binder whose right-hand side is a call performs that call once. If the result is lambda syntax, constructing it takes another binder.

```vf
=[make, \(x) \(y) x]          # Construct make. The inner tree is data.
=[tree, make(.a)]             # Return the tree with x bound to .a.
=[f, tree]                    # Construct f and link y.
f(.b)                         # .a
```

The timing matters for temporal coherence. The call supplies a link established at construction. It does not search separately captured subtrees for matching identities to rebind.

## What the parser can specialize

These are proposed cell contents. Each specialization must preserve enough information to recover the original public fields, including spelling and metadata.

- **Identifier.** After name resolution, put the issued lookup key directly in the cell. The evaluator can look up the key without walking the identifier tree. Repeated occurrences may share the key and still have different source spans. The lookup result depends on the environment.
- **Lambda.** For an inline declaration, store whole or split mode, one or two issued parameter keys and a reference to the body. Initialization can use these fields directly. A supplied parameter tree whose meaning depends on its environment still requires resolution at its saved site. Specialization must leave arbitrary constructed trees usable.
- **Example.** In `=[swap, \(l, r) ~(r, l)]`, the parser can record the split and both keys. The two occurrences in the body use those keys. Each call supplies fresh bindings. Sharing the parsed cells across calls must never share the last call's operands.

## Boundaries

- A whole parameter is `[x]`, equivalent to `~(x, ~)`. A split parameter is `~(l, r)`. Both describe one operand. A split lambda is used through triage. Each branch supplies an initialized lambda. A lambda has no case rows.
- Proper lists, parameter pairs, binder clauses and metadata are built from forks and leaves. Symbols are fruit shorthand. Other tagged data can use the general layout without acquiring a core execution rule. Library types and individual native operations are outside this inventory.
- Hole, linked, bound and undefined describe identifier occurrences in an environment. A demanded undefined occurrence aborts. Environments, continuation frames, lookup stacks and slot markers are machine bookkeeping. They have no independently specified public pith.
- Private state belongs to the tag's implementation. A program can construct the public tree. Copying an extracted private term into a rebuilt tree carries no guarantee about identity or execution.

## Basis

The [v0 chapter](../../docs/spec/02_v0.md) supplies the primitive and control families. The [December machine](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261216-183922/machine.md#reading-the-notation) supplies the unary parameter, binder clause and intrinsic example. Its case rows and metadata convention predate the [25 December decisions](../../devlog/log.md#251226). The [introduction](../../docs/spec/01_introduction.md) describes piths and storage.
