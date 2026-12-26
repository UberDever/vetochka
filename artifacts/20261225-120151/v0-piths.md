# v0 entities and piths

Working inventory for 25 December. The [decisions](../../devlog/log.md#251226) establish that initialization and specialization can happen independently. Initialization gives a tree private execution state. Specialization changes how cells store a tree while preserving its pith and behavior.

`M` stands for `[private, ...meta]`, with `~` in the first position when there is no private state. The shortest such metadata list is `[~]`. Application omits the entire list. An asterisk marks a proposed layout or behavior. The cell names illustrate possible implementations.

| Entity | Pith or structural observation | Initialization | Cell specialization |
|---|---|---|---|
| Leaf | `~` | None | Primitive, immediate |
| Fork | `~(left, right)` | None | Primitive, two references |
| Fruit | Its bytes, e.g. `~{61}` or `{a}` | None | Primitive, inline or out of line |
| Identifier | `[.id, M, {x}]` for a hole. A binding leads to the target. | Issue identity during resolution or via `unique`. No new identity on lookup. | Eligible, `ID` |
| Lambda | `[.lambda, M, param, body]`* | Yes. Prepare the parameter in the definition environment. The same public fields survive initialization. | Eligible, `LAMBDA` |
| Application | `[.$, callee, operand]` | None | Eligible, `APPLY` |
| Binder | `[.binder, M, ~(par, val), body]`* | None proposed. Execution requests one operation on `val` and binds its result. | Candidate*, `BINDER` |
| Triage | `[.triage, M, onLeaf, onFork, onFruit]`* | None of its own proposed. Retain the definition environment and prepare the selected lambda if needed. | Candidate*, `TRIAGE` |
| Intrinsic | `[.intrinsic, M, name]`*, e.g. `[.intrinsic, [~], .unique]` | Open. A fixed name can dispatch directly. | Candidate*, cache a dispatch index if useful |
| Closure | Triage follows the enclosed term in its saved environment. Exact encoding of the closure itself is open. | Capture the environment when closing a term. No separate source initialization specified. | Eligible, `CLOSURE` |
| Reference | Follows the target with the current environment | None | Storage indirection, no separate public tag |

## Boundaries

- A whole parameter is `[x]`, equivalent to `~(x, ~)`. A split parameter is `~(l, r)`. Both describe one operand. Each triage branch supplies its own lambda or lambda syntax. A lambda has no case rows.
- Proper lists, parameter pairs, binder clauses and metadata are built from forks and leaves. Symbols are fruit shorthand. Other tagged data can use the general layout without acquiring a core execution rule. Library types and individual native operations are outside this inventory.
- Hole, linked, bound and undefined describe identifier occurrences in an environment. A demanded undefined occurrence aborts. Environments, continuation frames, lookup stacks and slot markers are machine bookkeeping. They have no independently specified public pith.
- Private state belongs to the tag's implementation. A program can construct the public tree. Copying an extracted private term into a rebuilt tree carries no guarantee about identity or execution.

## Two questions that affect the table

1. **When does triage prepare its branches?** Consider a leaf call whose fork branch has an invalid lambda parameter. Preparing every branch up front can abort the leaf call. Preparing only the selected branch avoids that read. The latter is my recommendation, provided a saved triage retains its definition environment and an already initialized branch keeps its own.
2. **How is a closed term encoded?** A closure must retain the environment even when its target is a leaf or an application with no metadata slot. Its transparent observation alone does not specify a constructible closure encoding. An ordinary tree and its specialized cell must agree on which environment applies to both children of a fork.

## Basis

The [v0 chapter](../../docs/spec/02_v0.md) supplies the primitive and control families. The [December machine](https://github.com/UberDever/vetochka/blob/cf947240b232ddca016f0322ed93936679456de5/artifacts/20261216-183922/machine.md#reading-the-notation) supplies the unary parameter, binder clause and intrinsic example. Its case rows and metadata convention predate the [25 December decisions](../../devlog/log.md#251226). The [introduction](../../docs/spec/01_introduction.md) describes piths and storage.
