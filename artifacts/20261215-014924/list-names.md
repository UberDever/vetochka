# Fork and list operations in v0 and VF

VF adds strict library functions for constructing and inspecting trees. The same selectors work on arbitrary forks and proper lists. The existing v0 forms suffice for structural inspection and construction.

| Operation | v0 structure or case body | Strict VF call |
| --- | --- | --- |
| Make a fork | `~[x,y]` | `cons(x,y)` |
| Make a proper list | `[x,y]` expands to `~[x,~[y,~]]` | `list(x,y)` |
| Take the left branch | Return `h` in the fork case | `h/(xs)` |
| Take the right branch | Return `t` in the fork case | `t/(xs)` |
| Take the second element | Split `xs`, then split its tail and return that head | `th/(xs)` |

## v0

The following examples use VF spelling for the existing v0 forms. A two-name parameter exposes one level. The case selects the shape. An empty list matches `.leaf`, a nonempty list matches `.fork`, and a fruit matches `.fruit`. A fork match alone says nothing about whether the tail is a proper list.

```vf
\[~[h,t]] ?[.fork] h
\[~[h,t]] ?[.fork] t

\[~[h,t]] ?[.fork]
    (\[~[second,rest]] ?[.fork] second)(t)
```

The last lambda requires two forks along the right branch. Add explicit leaf or fruit cases to handle other shapes. A missing match aborts. These lambdas can be defined locally. No separate primitive selectors or constructors are needed.

## VF

The initial VF library will provide all 30 selectors with one through four steps, read left to right. For example, `ttth/` selects the fourth element. Longer paths can use nested calls.

Standard function calls evaluate their arguments before applying the function. Read each selector from left to right. Thus `thh/` means tail, head, head. The equivalent nested VF call is `h/(h/(t/(xs)))`. Strict argument evaluation alone does not imply recursively executing code stored in a tree.

For example, the v0 head lambda applied to `[f({a}),{b}]` returns the application tree for `f({a})`. In VF, `h/(list(f({a}),g({b})))` requires both calls to return before `list` constructs the list. The head is the result of `f({a})`. This example leaves relative evaluation order open.

## Evidence and scope

Checked against the [December evaluator](../20261204-135350/notes.md) using its test harness. The three lambdas on `[{a},{b}]` returned `{a}`, `~[{b},~]` and `{b}`. The first preserved an application as described above. Head on `[]` and second on `[{a}]` each aborted with `no case matches`. The [grammar](../../docs/spec/04_syntax.md) admits two identifiers in a split parameter, so deeper splits require another match. VF calls above illustrate the library design. VF failure behavior and variadic calling mechanics remain unspecified.
