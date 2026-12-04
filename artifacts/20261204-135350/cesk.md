# v0 CESK draft

This machine runs v0 trees directly. Application, binder execution, and the entry into a selected lambda body are control operations on contextual trees. Structural inspection uses the same closure boundaries as execution.

## State and effects

```text
Control, Environment, Store, Kontinuation
--- : Effect
Control', Environment', Store', Kontinuation'
```

- **Control** selects a tree to enter, reads a callee, returns a contextual value, continues a binder, or records an abort.
- **Environment** is the context currently installed at the selected occurrence.
- **Store** contains closure records and immutable environment snapshots. A closure carries a tree and its environment. A lambda activation also carries its supplied argument positions and the current closure for each case body.
- **Kontinuation** contains pending application and binder frames. A frame retains any contextual operand or environment it needs when execution returns to it.

The rules below emit `ε`, the empty effect. A transition that emits a side effect puts that effect on the label. The effect trace collects the emitted labels in step order. Concrete effect-producing operations can extend this transition relation.

`Return(V)` with an empty continuation completes execution with `V`. `Abort` is terminal. Allocation uses a fresh store address. The choice of address has no bearing on the transitions apart from consistent reference identity.

## Contextual access

An internal tree cursor consists of an occurrence and its installed environment. A raw child continues in that environment. Crossing a closure reference installs the referenced environment and moves to its tree. This applies when entering an expression, reading a tag, reading an identifier payload, and taking a fork apart in triage.

```text
S[r] = closure(t, E_r)
Enter(ref r), E, S, K
--- : ε
Enter(t), E_r, S, K
```

A projected case body with a closure reference crosses this same boundary. A contextual subtree within the body keeps its own reference when the body is opened or applied.

When a child is carried out as a value, retain its context. A child already represented by a closure reference retains that reference. A raw child carried outside its parent becomes a closure with the environment installed at the child. Thus a projected identifier travels with its closure boundary.

In the rules, `close(t,E)` denotes this operation and may allocate in `S`. `view` means contextual structural inspection. It can cross closure boundaries, follow bound links, and project fields. It leaves application-shaped data in place. The rules describe `view` as an auxiliary operation. An implementation can expose its individual traversal moves in a trace.

An identifier is the pair `~[.id,{name}]`. Lookup uses its UTF-8 bytes in the installed environment. When a name payload itself contains a contextual reference, read the payload through that reference. Reading a declaration obtains the name bytes from its identifier pair. Looking up an occurrence uses those bytes as the key. Neither operation changes the bytes in the tree.

There are three lookup states:

| State | Structural view | At the program counter |
| --- | --- | --- |
| Hole | The identifier fork in its context | Return the contextual identifier |
| Linked | The identifier fork in its context | Abort because the declaration has no supplied value |
| Bound | Follow the link and inspect the resulting contextual value | Follow the link and return the resulting contextual value |

A fork case can therefore take apart a hole or a linked identifier. An application-shaped value reached through a link returns as that value. It is eligible for execution on a separate explicit entry.

## Environments

`ext` adds absent entries and fills unfilled entries. `shad` installs incoming entries, including at a name that already has an entry. Construct new environments by applying these operations in order. Published snapshots and their retained links stay immutable.

Write `E[x ↦ V]` for a fresh environment formed by inheriting `E` and then shadowing `x` with the contextual value `V`. Write `x=x` for a linked declaration awaiting an argument. During lambda opening, install the defining extension before installing declaration links, so the local declaration masks an inherited entry of the same spelling.

## Entry and application

To execute an application tree, select its outer `$` at the program counter. Contextually read the tag and fields of that occurrence. The callee and operand are ANF positions. A nested computation cannot be entered from either position. An application closure can occupy an operand position as data.

On an entered `$`, carry the operand from the application site with its context. Then read the callee. Reading the callee follows its links to a value without entering its tree. The saved operand keeps the application-site context while the callee lookup crosses its own boundaries.

```text
A = close(operand, E_site)
Enter($[callee, operand]), E_site, S, K
--- : ε
ReadCallee(callee), E_site, S', Apply(A) :: K
```

`$[callee, operand]` here names the fields of the selected application. It describes the transition on the v0 tree. The `Apply` frame waits for the contextual callee. A hole at this position, an unsupplied linked callee, or a resulting value without a lambda application contract is an error.

```text
V = view(close(callee, E))
ReadCallee(callee), E, S, Apply(A) :: K
--- : ε                                  when V is a lambda value
Return(V), E_V, S', Apply(A) :: K
```

Ordinary contextual results have their own return paths.

```text
V = close(t, E)
Enter(t), E, S, K
--- : ε                                  when t is an ordinary value, including lambda data
Return(V), E_V, S', K

Enter(identifier x), E, S, K
--- : ε                                  when following x yields contextual value V
Return(V), E_V, S', K
```

For a hole, `V` is the contextual identifier itself. For a bound `x`, `V` is the contextual target. A linked identifier at the program counter aborts. Returning through an identifier link leaves an application-shaped target in `Return` mode. Opening the clauses of a lambda happens when the pending application supplies an argument.

## Lambda application and triage

Opening a lambda reads its header through the defining context. Its case bodies have separate closures. Each case closure extends the defining context and installs links for the declared parameters. During inspection, traversing a case row uses the current context until the walk reaches a case body closure. Crossing that boundary installs the body closure. The live case relations are therefore visible from the live body of a partial application.

An application supplies one position. A single-name position gets a link to the entire operand closure. At a paired position, inspect the operand's contextual shape. A fork supplies both children, a fruit supplies the first name, and a leaf leaves both links pending. Each projected child retains the environment present at that child. A wildcard matches all three shapes.

Install the resulting argument links in fresh versions of **all** the case closures in one application step. The previous lambda activation remains reusable. When positions remain, return the updated partial application. When all positions have been supplied, select the first matching case in written order and enter its body. The program counter enters one body closure with the accumulated links.

```text
Return(F), E_F, S, Apply(A) :: K
--- : ε                                 when supply(F,A) yields a partial P
Return(P), E_P, S', K

Return(F), E_F, S, Apply(A) :: K
--- : ε                                 when supply(F,A) selects body B in E_B
Enter(B), E_B, S', K
```

The `Apply` frame is consumed before body entry. A tail application in the selected body therefore continues with the enclosing `K`. The existing shape-row contract requires one shape per position and a paired position for `.fork`. It is an error if a row is malformed or every row fails to match.

## Binders

Inspection of an unentered binder exposes its clauses and body under its defining closure, with the ordinary rules for crossing any contextual children. An inspection installs no prefix bindings. Execution starts with that defining context and carries the current prefix in a continuation frame.

`Next(clauses, body)` is an administrative control for an entered binder. It selects the next right-hand side at the program counter. Read the declaration name in the clause's context and remember the prefix for the continuation.

```text
Enter(binder(clauses, body)), E, S, K
--- : ε
Next(clauses, body), E, S, K

Next((x = rhs) :: rest, body), E, S, K
--- : ε
Enter(rhs), E, S, Bind(x, rest, body, E) :: K

E' = E_prefix[x ↦ V]
Return(V), E_V, S, Bind(x, rest, body, E_prefix) :: K
--- : ε
Next(rest, body), E', S', K

Next(empty, body), E, S, K
--- : ε
Enter(body), E, S, K
```

The selected right-hand side runs in the prefix before its own declaration is installed. Its returned value keeps its context, including when it is an application closure. The saved prefix supplies the environment for the next clause. The body gets the completed prefix. A binder publishes no partial binder value. A value created during a clause can retain that clause's prefix and escape through the body.

## Abort

It is an error if an entered reserved form has malformed required fields. This includes a selected `$` with invalid application fields. Structural inspection can expose such a tree as data without taking its execution transition.

```text
C, E, S, K
--- : ε                  when execution of C encounters an error
Abort, E, S, empty
```

An abort ends the current execution and discards all pending frames. Previously emitted effects remain in the trace.

## Checks for an implementation

- A lambda's free occurrence sees its defining relations even when the caller uses the same bytes for a binding of its own.
- A projected partial case body retains its pending declaration links. A later application creates a fresh version and leaves the projected closure unchanged.
- A constructed application can return as data and have its contextual tag recognized when separately entered.
- A binder evaluates each right-hand side in the old prefix and stores the result in the new prefix. A closure created by a clause retains that old prefix when it escapes.
- Lookup memoization returns the same contextual target under the same immutable environment and identifier bytes. It preserves the distinction between structural reading and control entry.
