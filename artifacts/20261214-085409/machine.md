# The v0 machine

Implementation draft · 14 December 2026 · [reference interpreter](../20261213-175805/)

The machine executes one selected expression. When given an application, start at the outer application. Put its reference in `C`, install its environment in `E`, and start with an empty stack `K`. Each step reads the cell at `C`. It either gives you the next state, finishes with a reference, or aborts the run.

**Putting a reference in control and returning that reference are different operations.** Putting an application tree in control executes it. Returning a reference to the same tree hands it to the waiting computation. With an empty stack the tree is the answer.

Start with [one call](#one-call). For the dispatch loop, see [one step](#one-step), [application](#applying-a-lambda) and [binder trees](#binder-trees). For generated code, see [reading a value](#reading-a-value), [ordered lookup](#ordered-lookup) and [reading a tree](#reading-a-tree). The [checks](#implementation-checks) give observable results.

## State

```text
State = (C, E, S, K)

C    reference to the current value
E    reference to the installed environment
S    store of cells and private records
K    stack of references to suspended computations, top first
```

`C` and `E` are registers. `K` lives in the machine. Its entries point into `S`. Throughout this draft `r: value` means that `S` holds the value at reference `r`. A trace line starts with `>E`, the installed environment, followed by `C` and `K`. Only new store entries relevant to the step are shown.

| Cell in `S` | Contents |
|---|---|
| `~` | The leaf. Its reference is zero. |
| `Fruit(bytes)` | An arbitrary byte string. |
| `Fork(left, right)` | Two value references. |
| `Closure(value, env)` | A value reference with the environment to install when crossing the closure. |
| `Lambda(tree, env)` | An evaluated lambda tree with its definition environment. Its rows carry their own case closures. |

Environments, their entries and program trees use the first three kinds. The last two kinds are private to the machine. With two-byte references, each has the same four-byte payload. The [packed experiment](../20261213-175805/packed.py) uses reference kinds `110` for a closure and `111` for a lambda. The reference encoding can change without changing execution.

Cells are immutable. Allocate new cells or reuse equal ones. Updating a case produces a new closure and can share the body. An earlier lambda, an earlier partial and a subtree already returned must all keep their behavior. The reference interpreter interns equal cells. If you allocate duplicates, compare the relevant contents wherever the interpreter relies on interning.

Two store-local records support the machine. One associates each issued identifier identity with its UTF-8 spelling. The other associates a private progress reference with a proper list of supplied operands. Both survive for as long as their references are usable.

## One call

Start with `(\[x] x)(5)`. For this trace, `A` names the application tree, `L` the lambda tree, `X` the identifier occurrence in the body and `N` the tree for `5`. The declaration and `X` share identity `i`. `0` is the empty environment. Letters stand for references.

```text
 E      C    K          action in this step
>0      A    []         save the application and select L
>0      L    [P]        evaluate L, return to P, supply the operand
>0      B    []         install the selected case closure
>Ex     X    []         look up i and return its bound value
                        answer V
```

1. Save `P: Closure(A, 0)`. The operand is still a field of `A`.
2. Evaluate `L`. Its case initially extends `D: Closure(L, 0)` and declares `i`. The result is a lambda. The waiting application consumes that result in this same step. Close the operand as `V: Closure(N, 0)`. Allocate the updated case and select it.

   ```text
   Ex: [[.extend,D], [.declare,i], [.bind,i,V]]
   B:  Closure(X, Ex)
   ```

3. `B` is in control. Replace `C` with `X` and `E` with `Ex`.
4. Lookup finds `V`. The stack is empty. Return `V`. Displaying it prints `5`.

There is no fifth step entering `V`. The machine also never rewrites `X`. Substitution changed the case environment.

## Trees the machine recognizes

The following layouts use the current dot-symbol notation. Angle brackets describe fields. A list is a chain of forks ending in `~`. A pair `~[a,b]` has exactly the two children `a` and `b`.

```text
identifier        [.id, <spelling>, <private identity>]
application       [.$, <callee>, <operand>]
lambda tree       [.lambda, <progress>, <header>, <row>, ...]
case row          ~[<list of patterns>, <body>]
binder tree       [.binder, <list of clauses>, <body>]
clause            ~[<declaration>, <right-hand side>]
intrinsic         [.intrinsic, .unique]
```

A header is a proper list of positions. `[[x],[l,r]]` has two positions. The first takes one operand as a whole. The second can bind up to two parts of one operand. Here `x`, `l` and `r` stand for identifier trees. A row for this header has exactly two patterns.

For example, write `X` for `[.id,{x},<private identity>]`. Lowering `\[x] x` gives the following tree.

```text
[.lambda, ~, [[X]], ~[[.*],X]]
```

The machine calls this a *lambda tree*. Evaluating it produces a *lambda*. VF inspection sees a fork headed by `.lambda` in either case. The distinction lives in the reference kind.

An application has exactly one operand. The front end lowers `f()` with the leaf as its operand. For a sequence of calls use explicit bindings, for example `=[p = f(.a)] p(.b)`. A directly nested application or binder tree in an atomic application position is an error. A closed application can travel as operand data.

### Where identities come from

When lowering authored VF, issue a fresh identity for each declaration. Use it at every lexical occurrence in its scope. Lambda parameters are in scope in the cases. For a binder, lower each right-hand side before introducing its declaration. Free occurrences of the same spelling share an identity within one parse. Different parses issue independently.

Raw lists are data. Lowering a list that happens to start with `.lambda` does not introduce new lexical declarations. Runtime code can obtain a fresh identifier with `unique({x})`, then use that same identifier in a header and a body.

An identifier is valid when its two fields resolve to a spelling and an identity issued together. Check this when the machine needs the identifier. A reconstructed pair of fields retains the identity. Equal spelling alone gives no link. Never prime or rename an occurrence on a call.

## One step

```text
step(C, E, S, K) → (effect, next state or answer reference)
```

A step includes any allocations it performs in the resulting store. The answer reference also belongs to this store. All successful steps here label the transition with `~`. An abort ends the run and discards `K`. There is no handler. A run can also go on forever.

Use the following cases in order. **Select** means put the indicated reference and environment in the registers for the next step. **Return** means follow [the stack rule](#returning-to-the-stack) immediately. These words describe actions within a step. Neither requires an extra control value.

| What is at `C` | Action |
|---|---|
| `Lambda(tree, env)` | Return `C` itself. |
| `Closure(value, env)` | Select `value` in `env`. Leave `K` alone. |
| Application tree | Check its two fields. Push the closure of this application in `E`. Select the callee in `E`. |
| Binder tree | Follow [the binder rule](#binder-trees). |
| Anything else | Read the value at the current position as described below. |

An identifier is a **hole** when it has no visible declaration or binding. It is **linked** when its declaration is visible but has no supplied value. It is **bound** when lookup finds a value. These are properties of the occurrence in its environment.

Read the last case in **focus**, where the machine needs the value itself. Follow bound identifiers and cross their closure boundaries. A lambda reached this way returns unchanged. A lambda tree reached directly or through an identifier evaluates to a lambda. A linked identifier with no binding aborts. For a hole, return an extracted view of the identifier in its context.

For any other fork, return an extracted view in the environment where the read ended. For a leaf or fruit, return its closure there. This path includes an application or binder tree obtained as a value through an identifier. Do not start dispatch again on the resulting tag.

### Returning to the stack

If `K` is empty, the answer is the returned reference. Otherwise pop one reference. Its closure contains the suspended tree and its saved environment. Inspect that tree at its saved site to discover what was waiting.

* An **application** was waiting for its callee. Read the operand from this application. Close it in the saved application environment and [apply](#applying-a-lambda) the returned value to it.
* A **binder tree** was waiting for the result of its first remaining clause. [Complete that clause](#binder-trees) with the returned value.
* Any other entry is a machine error.

When an application returns a partial, deliver it to the remaining stack in the same step. An implementation can do this with a loop. The only suspended computations in this machine are the two just described.

## Evaluating a lambda tree

Read the tree where it was found. Call that environment its *definition environment*. Resolve the header, the case rows and their pattern lists there. When a field has its own closure, use its own environment.

1. Require at least one position and one row. Each position must declare one or two identifiers. Resolve a declaration slot in focus, then require a valid identifier. If an occurrence already denotes `.outer`, trying to use it as a declaration fails. An occurrence bound to an issued identifier can supply that identifier.
2. Reject a repeated **identity** anywhere in the header, including the two slots of one position. Different identities with the same spelling are valid.
3. Require one pattern per position in every row. The legal patterns are `.*`, `.leaf`, `.fruit` and `.fork`. An explicit `.fork` requires a two-name position. A missing pattern list in VF shorthand lowers to wildcards.
4. Read progress. `~` means no supplied operands. Otherwise recover the proper list from its private reference. Its length must be strictly less than the number of positions. For a nonempty list follow [the reconstruction rule](#rebuilding-a-partial).
5. For a fresh tree, prepare every row as described below. Keep the header and the tree head, including any metadata. Replace each row with a pair of its closed pattern list and its case closure. Return `Lambda(prepared_tree, definition_env)`.

For an ordinary row, put a closure around the original lambda tree in the definition environment. Use it as the parent of the case. Create the case environment in this order.

```text
[[.extend, parent], [.declare, first_identity], ..., [.declare, last_identity]]
```

Store `Closure(body, case_env)` for the body. This is where linkage is established. The body can still contain undeclared identifiers, malformed data or code that never runs. Do not visit its children.

When a row came from elsewhere, preserve the site it came from. If its body is already an ordinary closure or the row's site differs from the definition environment, extract the body at that site. Use the extracted closure as the parent and its value as the case body. If the body is already a runtime lambda, use it as the parent and keep that reference as the body. In all cases allocate the case wrapper explicitly. The wrapper must carry the new case environment even when the body is already closed.

## Applying a lambda

The callee has returned. If it is the [intrinsic](#intrinsics-and-errors), use its own rule. Otherwise require a runtime lambda. The operand is closed at the application site. A previously closed operand keeps its own environment. The caller's outer bindings never shadow the operand's saved bindings.

A lambda consumes one position per call. Count the supplied operands in progress and take the next position in the original header. Produce the following bindings.

| Position | Operand as seen by triage | Bindings added |
|---|---|---|
| `[x]` | No inspection needed to bind it | `x` gets the whole closed operand |
| `[l,r]` | Leaf | Neither gets a value |
| `[l,r]` | Fruit | `l` gets the whole closed operand |
| `[l,r]` | Fork | `l` and `r` get the extracted left and right children |

Append these bindings to **every** case environment in one step. Keep each body reference. Append the closed operand to the supplied list, even if it supplied no bindings.

If any positions remain, return a new lambda with the same definition environment, updated rows and a private reference to the new list. The original lambda remains usable. No row has been selected.

Otherwise scan the rows in source order. A wildcard matches without inspecting the operand. Each other pattern must equal the observed shape of the corresponding operand. Stop at the first row that matches every position. Select that row's updated body closure in the definition environment with the application already popped. The next step installs the case environment. Abort if no row matches.

For example, `(\[~[l,r]] ?[.leaf] r)(~)` matches its row, then aborts when control reaches the linked but unbound `r`. The match itself succeeds.

### Rebuilding a partial

The progress field is a private reference to a proper list. A program can pass it along unchanged. The reference interpreter represents it as an opaque fruit. Its contents have no portable interpretation.

On evaluating a rebuilt tree with progress, derive the expected sequence of declarations from the header and of bindings from the supplied operands, in order. Use the same position rule as application. This is a check. Do not append the same bindings again.

For each row, recover its saved case closure. A copied row such as `~[h,t]` may have an identifier in the tail. Follow that identifier at the row's site. An extraction view leads back to its original closure. Accept a case whose environment starts with `.extend` and whose remaining entries match the expected declarations and bindings. Preserve its parent and reuse the closure. For another ordinary wrapper, continue at its enclosed value and environment. Abort if a link is missing or the expected case cannot be recovered.

Installing a second copy of the declarations could capture an earlier operand that happens to carry a later parameter's identity. Reuse keeps that operand in its original scope.

## Binder trees

A binder executes its clauses in order. The current **prefix** is the environment containing just the bindings completed so far, together with the original context. Inspecting an unentered binder tree sees only its defining context. A binder has no partial object.

For an empty clause list, select the body in the current prefix. Otherwise push a closure of the **remaining binder tree, including its current clause**, in the current prefix. Select the first right-hand side. That expression must return before the binder can advance. Its declaration is still absent.

When the right-hand side returns `V`, pop the saved binder `P`. Read its first clause again at the saved prefix. Resolve the declaration there and obtain its identity `i`. Make a new prefix.

```text
next_prefix = [[.extend,P], [.bind,i,V]]
```

If clauses remain, select a binder tree with the same head and body and the remaining list after dropping the completed clause. Otherwise select the body directly. Use `next_prefix` for both. The saved suffix tells you exactly which clause finished. No clause index is needed.

### A binder waiting for a call

```vf
=[a = (\[x] x)(5), b = a] b
```

Use the references from [one call](#one-call). `T` is the whole binder tree and `U` is `=[b = a] b`. `Pa` closes `T` in `0`. `Pb` closes `U` in `Ea`. Each line shows the state **before** a step.

```text
>0     T    []          save Pa, select the first right-hand side
>0     A    [Pa]        save P, select the callee
>0     L    [P,Pa]      evaluate the lambda tree and supply 5
>0     B    [Pa]        install Ex
>Ex    X    [Pa]        return V to Pa, bind a, select U
>Ea    U    []          save Pb, select the second right-hand side
>Ea    a    [Pb]        return V to Pb, bind b, select the body
>Eb    b    []          return V as the answer
```

```text
Ea: [[.extend,Pa], [.bind,identity_of_a,V]]
Eb: [[.extend,Pb], [.bind,identity_of_b,V]]
```

The binder never re-enters `V` to see whether it contains more work. A closure created while evaluating the first clause can escape and retain its earlier prefix.

## Reading a value

A read starts with a reference and an environment. The environment at which a value is found is its **site**. It returns a reference together with the environment in which that reference makes sense. Keep these together whenever a read crosses a boundary. A temporary read never changes the caller's registers.

**Close.** Given a raw value and an environment, return a reference to `Closure(value, env)`. If the value is already a closure or lambda, return the original reference.

**Inspect.** Cross a closure by replacing the local reference and environment with its fields. Repeat as needed. A structural read crosses a lambda too, exposing its tree and definition environment. A focused read stops at the runtime lambda itself. Following a bound identifier continues the same read at its target. Reading a value never executes an application.

**Extract.** Close the selected subtree at its site. Keep a runtime lambda, an empty-environment closure or an existing extraction view as it is. Otherwise produce a closure over the same value with the one-entry environment `[[.extract, original]]`. This delays all work on descendants until they are read.

| State of an occurrence | Focus | Structural inspection | After extraction |
|---|---|---|---|
| Hole | Return the hole | Identifier fork | Same hole |
| Linked | Abort as unbound | Identifier fork | Hole with the same identity |
| Bound | Follow the target | Inspect the target | Preserve the binding |

Triage is a structural read. Observe the leaf, fruit or fork at the resulting site. A fork supplies two children extracted there. A fruit supplies the original operand. A leaf supplies none. An identifier fork includes its spelling and private identity. Calling a lambda later cannot retroactively change an occurrence already extracted from it.

## Ordered lookup

An environment is a proper list of entries. A key `i` is the private identity of an identifier. A parent `p` is a reference to a closed value whose environment is being consulted. Follow the environment field only. The parent's value never runs during lookup.

```text
[.extend,  p]
[.shadow,  p]
[.extract, p]
[.declare, i]
[.bind,    i, value_ref]
```

Look up one identity at a time. Scan left to right with a current answer, initially **hole**, and a flag saying whether that answer is protected from local entries, initially **false**. Each recursive lookup starts with its own empty answer and clear flag.

| Entry | Action for the requested identity |
|---|---|
| `.declare` | If the key matches and the flag is clear, set the answer to linked. |
| `.bind` | If the key matches and the flag is clear, set the answer to the supplied reference. Zero is a valid bound reference. |
| `.extend` | Skip the entry entirely if the current answer is already linked or bound. Otherwise consult the parent. |
| `.shadow` | Always consult the parent. A subsequent local entry may override the result. |
| `.extract` | Consult the parent. Turn a linked answer into a hole. For a bound ordinary closure, extract the target in its own environment. |

After consulting a parent, use its answer if it is linked or bound. Otherwise keep the previous answer. Clear the flag for `.shadow`. For either other relation set the flag exactly when the resulting answer is linked or bound. Resume scanning after the relation.

For example, suppose `p` binds `i` to `7`. A declaration followed by an extension stays linked. An extension followed by a declaration keeps `7`. A binding of `5` followed by shadowing gives `7`. Reversing those two entries gives `5`.

### When a binding leads to another identifier

A binding can point at an occurrence which is itself a hole. Consider a generated row whose body is the builder's parameter `p`. The builder received the hole `x`. The row is then installed under a declaration of `x`. Looking up `p` finds the argument, and the hole `x` must be allowed to link in the new row. The same mechanism must never let a call capture its own operand.

The following procedure specifies the interpreter's handling of these cases. Its temporary lists belong to a read. They never go on `K`.

1. Start a read with an empty list of pending environment suffixes. While descending through a relation, remember the tail **after** that relation, the previous answer and the relation kind. Remove that record on return from the parent.
2. Whenever a matching `.bind` supplies a target, append the nonempty tails of the active relation records, outermost first. Exclude the current binding's own list. From the first `.extract` record inward, strip leading `.declare` entries from each tail before saving it. Keep the bindings.
3. Continue the read at the bound target. If an identifier now gives a hole, try the saved tails, most recently appended first. Consume one tail per attempt. These retry lookups collect no further tails. Stop on a link or binding. If a tail supplied a link, retain it by extending the current site with that tail. In focus, a remaining link aborts.
4. If the read reaches a fork through aliases, some tails may still be pending. For a focused ordinary fork, attach only tails beginning with declarations. Leave a lambda tree at its definition site. For a binder clause or clause list being inserted into another binder, attach all remaining tails. Ordinary structural inspection attaches none. Process tails newest first.

To **attach** a tail, close the current value in its current environment and put `[.extend, that_closure]` at the front of the tail. Use this list as the new environment for the value. Already bound descendants keep their lexical values. Only holes can acquire the later context.

A useful check is `=[build = \[p] =[h = [[p]]] [.lambda, ~, h, ~[[.*], ~[p,x]]], f = build(x), x = .caller] f(.ok)`. The result is `~[.ok,.ok]`. The later authored declaration of `x` has a different identity.

## Reading a tree

The rules below pin down the [Python tree readers](../20261213-175805/cells.py). They matter when a program supplies a tag, a list tail or a case at runtime.

**Fields and list tails.** Read a tag by inspecting the left child of a fork at its own site. Read a proper list one fork at a time. At each step inspect the spine, retain the site for the element and continue along the right child at that site. Stop at the leaf. Abort on an improper spine where a list is required. If a field leaves its supplying site, close it there before retaining it. Do not evaluate elements merely to traverse a list.

For the prototype's exact structural check, unwrap closures first. A fork in a structural position can be an identifier when its right child is a closure, or when that child is a fork with a nonempty right child. In those cases try identifier resolution. Otherwise keep the fork. This prevents a short list suffix beginning with the fruit `.id` from being mistaken for a full identifier. A focused malformed identifier still aborts.

**Metadata.** The short form starts with the tag and continues with the payload. The longer form inserts one or more key/value pairs and the fruit `.term` between them. The reader probes possible markers at zero-based indices 3, 5, 7 and so on, using the first resolved `.term`. Keep the entire head when building a partial or a binder suffix. The prototype accepts both `.$` and `$` as application tag bytes. Its VF front end emits `.$`.

**Application fields.** Check the callee after unwrapping its closures without following its identifier. Check the operand as stored, leaving any closure around it intact. Reject a visible application or binder tag in either position. For example, `f(g(x))` fails. To execute `g(x)` first, write `=[a = g(x)] f(a)`.

**Declarations.** Resolve the declaration slot in focus. Read the resulting identifier's spelling and private field at its own site. In particular, `[[p]]` in a generated header reads the value of `p` if bound. It never silently issues a replacement identity.

**Supplied binder clauses.** Resolve both the clause-list spine and the first clause with the binder insertion rule above. Keep the declaration and right-hand side at the clause's site when the clause or its list was supplied indirectly. Leave a raw tail to run in the next prefix. Close a nonempty tail at the spine's site when the spine or its site changed during the read.

When a saved tail is already closed, also form `[[.extend,closed_tail],[.bind,i,V]]` on return from the right-hand side. Reclose the tail's underlying value in that environment. Keep the normal next prefix for the binder itself. Preserve a computed binder tag by closing it at its original site before rebuilding the suffix.

## Intrinsics and errors

The only implemented intrinsic is `[.intrinsic,.unique]`. The VF driver supplies it for a free `unique` unless the host supplies a binding. Applying it reads the operand in focus, requires a valid UTF-8 fruit, issues a fresh identity and returns the new identifier closed in the empty environment. Issuance changes the store and emits the empty effect.

Applying any other value besides a lambda or this intrinsic aborts. So do unknown intrinsics, invalid fields required by a rule, an unmatched row, or an unbound linked occurrence in focus. An unused operand or unselected body does not fail merely because entering it would fail. A host step limit is a testing aid.

## Implementation checks

| VF input | Expected observation |
|---|---|
| `(\[x] x)(5)` | Four steps, answer displays `5` |
| `=[a = (\[x] x)(5), b = a] b` | Eight steps, answer displays `5` |
| `(\[x] z)(~)` | Hole `z` |
| `(\[~[l,r]] ?[.leaf] r)(~)` | Abort on `r` |
| `(\[~[l,r]] (\[x] .ok)(r))(~)` | `.ok` |
| `=[a = .first, f = \[u] ~[a,b], b = .last] f(~)` | `~[.first,b]` |
| `=[i = unique({x})] [.lambda, ~, [[i],[i]], ~[[.*,.*],i]]` | Abort while evaluating the header |
| `=[p = (\[x,y] ~[x,y])(.a)] p(.b)` | `~[.a,.b]` |
| `=[tag = .lambda, f = [tag, ~, [[x]], ~[[.*], x]]] f(.ok)` | `.ok` |
| `=[end = [~[out, ~[a,b]]], rest = ~[~[b,.two],end]] [.binder, ~[~[a,.one],rest], out]` | `~[.one,.two]` |

See [machine tests](../20261213-175805/test_cesk.py) for the corresponding checks on references, [cell tests](../20261213-175805/test_cells.py) for private kinds and [reflection examples](../20261214-083124/reflection/) for extracted and rebuilt code.

### Scope of this draft

This describes the [14 December interpreter at 53f2bfb](https://github.com/UberDever/vetochka/tree/53f2bfb1df07d68a74499f77948b14f4b2a4d4cc/artifacts/20261213-175805/). It covers one run in one store. The concrete metadata reader, private fruit encoding, interning and packed window size are reference implementation choices. General host effects, further intrinsics, first-class continuations and object serialization are outside this draft. The [devlog checkpoint](../../devlog/log.md#L613) indexes the underlying decisions.
