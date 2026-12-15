# The unary v0 machine

Implementation draft · 15 December 2026

**One application supplies one operand. One binder waits for one result.** A call can return another lambda. A binder can have another binder as its body. The tree itself tells the machine what comes next.

Start with [one call](#one-call). The [dispatch loop](#one-step) uses two stack rules, [application](#applying-a-lambda) and [binding](#binder-trees). [Two calls](#two-calls) shows exactly when an inner lambda captures its environment. The [lookup rules](#ordered-lookup) cover generated and reconstructed trees.

## Trees

```text
identifier    [.id, <spelling>, <private identity>]
application   [.$, <callee>, <operand>]
lambda tree   [.lambda, <parameter>, <case>, ...]
parameter     [x]  or  ~[l,r]
case          ~[<pattern>, <body>]
pattern       .*  or  .leaf  or  .fruit  or  .fork
binder tree   [.binder, ~[x,<rhs>], <body>]
intrinsic     [.intrinsic, .unique]
```

`x`, `l` and `r` stand for identifier trees. A list ends in `~`. A pair `~[a,b]` holds exactly the children `a` and `b`. Read a parameter as **one pair**.

| Parameter | Left child | Right child | Meaning |
|---|---|---|---|
| `[x]`, also written `~[x,~]` | `x` | `~` | Bind the whole operand to `x` |
| `~[l,r]` | `l` | `r` | Split one operand between `l` and `r` |

The split is the dotted pair `(l . r)`. The proper list `[l,r]` would put `[r]` in the right child. Read `r` directly, even though the identifier tree itself is a list.

The layouts above omit optional metadata. With metadata, insert key/value pairs and the fruit `.term` after the tag. Preserve this head when preparing a lambda. **An application always has exactly three elements**, including its tag. Only its children can carry metadata.

```vf
[.lambda, [x], ~[.*,x]]
[.lambda, ~[l,r], ~[.leaf,~], ~[.fruit,l], ~[.fork,r]]
[.binder, ~[x,.a], x]
[.$, [.lambda,[x],~[.*,x]], .a]
```

## State

```text
State = (C, E, S, K)

C    reference to the selected value
E    reference to the installed environment
S    store of immutable cells and issued identities
K    stack of closure references, top first
```

`C` and `E` are registers. `K` lives in the machine. Its entries point into `S`. In a trace, `r: value` describes the cell at reference `r`. Each line starts with `>E` and shows the state **before** the step. The store is shown separately where it changes.

| Cell in `S` | Contents |
|---|---|
| `~` | Leaf, reference zero |
| `Fruit(bytes)` | A byte string |
| `Fork(left, right)` | Two value references |
| `Closure(value, env)` | A value reference and the environment to install |
| `Lambda(tree, env)` | A prepared lambda tree and its definition environment |

Trees and environment lists use leaves, fruits and forks. The last two cell kinds are private. The [packed store](../20261213-175805/packed.py) uses reference kinds `110` and `111` respectively. Each holds two references.

Evaluating a *lambda tree* produces a *lambda*. Structural inspection sees a fork headed by `.lambda` in either case. The reference kind tells the machine whether the cases are already prepared.

The store associates each issued identity with its UTF-8 spelling. It can share equal cells. A call allocates a fresh case environment or reuses an equal one. Earlier results keep their meaning. A lambda needs no argument count, saved operand list or private progress field.

## One call

Start with `(\[x] x)(5)`. Use these names for references. `0` is the empty environment. `i` is the private identity of `X`.

```text
X: [.id,{x},i]
N: the tree for 5
L: [.lambda,[X],~[.*,X]]
A: [.$,L,N]
```

```text
 E     C    K       action
>0     A    []      save P and select L
>0     L    [P]     evaluate L, return to P, supply the operand
>0     B    []      install the selected case closure
>Ex    X    []      follow the binding of i and return V
                    answer V
```

1. Save `P: Closure(A,0)`. The operand is still a field of `A`.
2. Prepare the case with parent `D: Closure(L,0)` and declaration `i`. The waiting application consumes the lambda in this same step. Close the operand as `V: Closure(N,0)`. The wildcard matches. Select `B`.

   ```text
   Ex: [[.extend,D], [.declare,i], [.bind,i,V]]
   B:  Closure(X,Ex)
   ```

3. Crossing `B` puts `X` in `C` and `Ex` in `E`.
4. Lookup finds `V`. The stack is empty. The answer displays as `5`.

Substitution added a binding to the case environment. The occurrence `X` is unchanged. There is no fifth step entering `V`.

## One step

```text
step(C, E, S, K) → (effect, next state or answer reference)
```

Start with the selected expression, its environment and an empty stack. Choose the outer application when executing a call. Each successful step emits `~` and keeps any allocations in `S`. An abort ends the run and discards `K`.

**Select** sets `C` and `E` for the next step. **Return** immediately delivers a reference to the stack. Selecting an application tree executes it. Returning that same tree with an empty stack makes it the answer.

Read the cell at `C` and take the first applicable action.

| Cell or tree | Action |
|---|---|
| `Lambda(tree,env)` | Return `C` unchanged. |
| `Closure(value,env)` | Select `value` in `env`. Keep `K`. |
| Application | Check the fields. Push `Closure(C,E)`. Select the callee in `E`. |
| Binder tree | Push the binder closure and select its right-hand side as [below](#binder-trees). |
| Anything else | Read the value in [focus](#reading-a-value). |

On the last path, follow bound identifiers at their own sites. Return an existing lambda unchanged. Evaluate a lambda tree and return the resulting lambda. A linked identifier without a value aborts. Return an extracted view of any other fork, including a hole. Close a leaf or fruit at the site where it was found.

An application or binder reached **through an identifier** on this path is a fork being returned. Do not restart dispatch on its tag. This is how code can travel as data.

### Returning to the stack

With an empty `K`, finish with the returned reference. Otherwise pop one closure reference and inspect the saved tree in its saved environment.

* An **application** was waiting for its callee. Close its operand at the saved application site. Apply the returned value to that operand.
* A **binder** was waiting for its right-hand side. Bind the returned value and select the body.
* Any other saved tree is a machine error.

The pop and the action it triggers belong to the returning step. A closure selected by that action is entered on the next step.

## Evaluating a lambda tree

Call the site where the tree was found its *definition environment*. Read its parameter pair and at least one case there. Follow any fields that carry their own environments.

1. Resolve the left declaration in focus. Require a valid identifier. Resolve the right child in focus. A leaf ends the parameter. Otherwise require a second valid identifier with a different private identity. Equal spellings are allowed.
2. Check each case pair. Its left child must resolve to one of `.*`, `.leaf`, `.fruit` or `.fork`. An explicit `.fork` requires a split parameter. Keep the body unread.
3. For each case, close the pattern at its site and wrap the body in a case closure. Keep the tree head and parameter. Return `Lambda(prepared_tree,definition_env)`.

For an ordinary case, the parent is the original lambda tree closed in its definition environment. Create the case environment in this order, using the identities of the declarations.

```text
[x]      [[.extend,parent], [.declare,ix]]
~[l,r]   [[.extend,parent], [.declare,il], [.declare,ir]]
```

Store `Closure(body,case_env)` as the right child of the prepared case. This establishes linkage without walking the body. An inner lambda tree gets its own declarations only when execution reaches it.

For a supplied case, preserve the site where its body came from.

* If the body is already a runtime lambda, use it as the parent and keep it as the body.
* Otherwise, if the body is already closed or the case came from a different site, [extract](#reading-a-value) the body there. Use that closure as the parent and its enclosed value as the body.

Always wrap the resulting body in the new case environment. The ordinary close operation would leave an existing closure unchanged.

## Applying a lambda

The callee has returned. Handle `unique` by [its own rule](#intrinsics-and-errors). Otherwise require a runtime lambda. The operand is closed in the caller's saved environment. A previously closed operand keeps its own site.

Read the parameter at the lambda's definition site. For `[x]`, keep the operand whole. For `~[l,r]`, inspect its shape immediately, even for a wildcard.

| Parameter | Shape | Bindings for the selected case |
|---|---|---|
| `[x]` | Any | `x` gets the closed operand |
| `~[l,r]` | Leaf | Both declarations stay linked |
| `~[l,r]` | Fruit | `l` gets the closed operand, `r` stays linked |
| `~[l,r]` | Fork | `l` and `r` get the extracted children at the fork's site |

Scan cases in order. A wildcard succeeds immediately. A specific pattern inspects the operand if needed and succeeds on the corresponding shape. An earlier wildcard can therefore leave a whole operand completely unread. Abort if no case matches.

Append the bindings to the **first matching case** in declaration order. Reuse its body reference in a new closure with that environment. Select the closure in the lambda's definition environment, leaving the rest of `K` alone. The following step installs the case environment.

For example, `(\[~[l,r]] ?[.leaf] r)(~)` matches. Entering `r` then aborts because the leaf supplied no right child. Returning `.ok` from that case instead succeeds.

## Binder trees

```text
[.binder, ~[x,rhs], body]
```

A binder executes one right-hand side. Resolve the clause pair at the binder site. Push `P: Closure(binder,E)` and select `rhs` at the clause's site. The new binding is still absent. A supplied pair can carry its own environment.

When `rhs` returns `V`, pop `P`. Read its clause again and resolve the declaration at the clause's site. Let `i` be its identity. Select `body` in this environment.

```text
[[.extend,P], [.bind,i,V]]
```

The body inherits the binder's saved environment and the new binding. A closed body still installs its own environment when entered. The machine never re-enters `V` just because it has been bound.

### A binder waiting for a call

```vf
=[a = (\[x] x)(5), b = a] b
```

VF gives the first binder a second binder as its body. Use the references from [one call](#one-call).

```text
T: [.binder,~[a,A],U]
U: [.binder,~[b,a],b]

Pa: Closure(T,0)       Ea: [[.extend,Pa], [.bind,ia,V]]
Pb: Closure(U,Ea)      Eb: [[.extend,Pb], [.bind,ib,V]]
```

```text
>0     T    []          save Pa, select A
>0     A    [Pa]        save P, select L
>0     L    [P,Pa]      evaluate L and supply 5
>0     B    [Pa]        install Ex
>Ex    X    [Pa]        return V to Pa, bind a, select U
>Ea    U    []          save Pb, select a
>Ea    a    [Pb]        return V to Pb, bind b, select the body
>Eb    b    []          return V as the answer
```

`U` was already in `T` before execution began. The saved binder identifies both the declaration to bind and the body to select. There is no clause index or reconstruction of a remaining binder.

## Two calls

In VF, `(\[x,y] ~[x,y])(.a,.b)` introduces a fresh intermediate name `p`. Its explicit form is

```vf
=[p = (\[x] \[y] ~[x,y])(.a)] p(.b)
```

The corresponding v0 tree is

```vf
[.binder,
    ~[p, [.$,
        [.lambda, [x], ~[.*,
            [.lambda, [y], ~[.*, ~[x,y]]]
        ]],
        .a]],
    [.$,p,.b]]
```

Let `T` be the binder, `A` and `B` the calls, `Lx` and `Ly` the lambda trees, and `R` the pair `~[x,y]`. `P`, `Pa` and `Pb` close the suspended trees. `Cx` and `Cy` close the selected case bodies.

```text
>0     T    []          save P, select A
>0     A    [P]         save Pa, select Lx
>0     Lx   [Pa,P]      supply .a, select Cx
>0     Cx   [P]         install Ex, select Ly
>Ex    Ly   [P]         evaluate Ly, return F to P, bind p, select B
>Ep    B    []          save Pb, select p
>Ep    p    [Pb]        return F to Pb, supply .b, select Cy
>Ex    Cy   []          install Ey, select R
>Ey    R    []          return the extracted pair
                        answer displays as ~[.a,.b]
```

```text
Ex: [[.extend,Dx], [.declare,ix], [.bind,ix,Va]]
Ep: [[.extend,P],  [.bind,ip,F]]
Ey: [[.extend,Dy], [.declare,iy], [.bind,iy,Vb]]

Dx: Closure(Lx,0)       Va: Closure(.a,0)       Cx: Closure(Ly,Ex)
Dy: Closure(Ly,Ex)      Vb: Closure(.b,Ep)      Cy: Closure(R,Ey)
F:  Lambda(prepared_Ly,Ex)
```

**The partial result is `F`.** The first call has finished. The second call finds `x` through `Dy` and supplies `y` from its own call site. Calling `F` again reuses `Ex` and creates a separate `Ey`. Copying its visible tree and evaluating the copy follows the usual case preparation rules.

### What belongs to VF

* `f()` supplies `~`. `f[a,b]` supplies one proper list. `f(a,b)` lowers to `=[p = f(a)] p(b)` with fresh `p`.
* Several bindings nest in source order. An empty binder lowers to its body.
* Several parameters nest in source order. A body without a condition gets `.*`. Joint triage lowers to unary cases. Preserve row order, including overlapping wildcards. A split can test its shape as soon as its operand arrives. Delay a whole-operand test if an earlier row might ignore that operand. An impossible prefix still yields a lambda until the last operand arrives.

The [VF experiment](../20261215-022054/lower.py) shows how to share fallback rows and delay failure. The machine only sees a single pattern per case.

## Reading a value

A read starts with a reference and an environment. The **site** of a value is the environment where the read found it. Keep the two together. A local read can cross several closures without changing the machine's registers.

**Close.** Given a raw value and an environment, return a reference to `Closure(value,env)`. An existing closure or lambda keeps its reference.

**Inspect.** Cross a closure by replacing the local reference and environment with its fields. Follow a bound identifier to its target. A structural read crosses a runtime lambda too, exposing its tree and definition environment. A focused read stops at the runtime lambda itself. Inspection never executes an application.

**Extract.** Close the selected subtree at its site. Keep a runtime lambda, an empty-environment closure or an existing extraction view as it is. Otherwise close the same underlying value in the one-entry environment `[[.extract,original]]`. Descendants are read only as needed.

An identifier's state depends on the environment of the occurrence.

| Lookup result | In focus | Structural inspection | After extraction |
|---|---|---|---|
| Hole, no visible declaration or binding | Return the hole | Identifier fork | Same hole |
| Linked, declared without a supplied value | Abort as unbound | Identifier fork | Hole with the same identity |
| Bound to a reference | Follow the target | Inspect the target | Preserve the binding |

Triage uses structural inspection. Both a hole and a linked identifier look like forks. Applying a lambda cannot retroactively change an occurrence already extracted from it.

### Where identities come from

When lowering authored VF, issue a fresh identity for each declaration. Use it at every lexical occurrence in scope. A parameter is in scope in its cases. Lower a binder's right-hand side before introducing its declaration. Free occurrences of the same spelling share an identity within one parse. Different parses issue independently.

Raw lists introduce no lexical declarations during lowering. A program can call `unique({x})`, then use the returned identifier in both a parameter and a body. An identifier is valid when its two fields resolve to a spelling and a private identity issued together. Reconstructing the fields preserves the identity. Equal spelling alone gives no link.

Resolve a declaration in focus before checking its identity. A slot bound to an issued identifier supplies that identifier. A slot bound to `.outer` fails. A call never renames occurrences or issues replacement identities.

## Ordered lookup

An environment is a proper list of entries. A key `i` is a private identity. A parent `p` is a closed value reference. Consult only its environment during lookup.

```text
[.extend,  p]
[.shadow,  p]
[.extract, p]
[.declare, i]
[.bind,    i, value_ref]
```

Scan left to right with a current answer, initially **hole**, and a flag saying whether that answer is protected from local entries, initially **false**. Each parent lookup starts with its own empty answer and clear flag.

| Entry | Action for the requested identity |
|---|---|
| `.declare` | If the key matches and the flag is clear, set the answer to linked. |
| `.bind` | If the key matches and the flag is clear, set the answer to the supplied reference. Zero is a valid bound reference. |
| `.extend` | Skip this entry if the answer is already linked or bound. Otherwise consult the parent. |
| `.shadow` | Always consult the parent. A subsequent local entry may override the result. |
| `.extract` | Consult the parent. Turn a linked answer into a hole. For a bound ordinary closure, extract the target in its own environment. |

After consulting a parent, use its answer if linked or bound. Otherwise keep the previous answer. Clear the flag for `.shadow`. For either other relation set the flag exactly when the result is linked or bound. Continue after the relation.

For example, suppose `p` binds `i` to `7`. A declaration followed by an extension stays linked. An extension followed by a declaration keeps `7`. A binding of `5` followed by shadowing gives `7`. Reversing those two entries gives `5`.

### When a binding leads to another identifier

Consider an operand that is itself a hole. This program supplies the very identity that the inner lambda will declare.

```vf
=[i = unique({y}),
  f = [.lambda,[x],~[.*,[.lambda,[i],~[.*,~[x,i]]]]],
  p = f(i)
] p(.b)
```

The result is `~[.b,.b]`. The first call binds `x` to the hole. Evaluating the inner lambda introduces a new declaration layer. When the second call supplies `.b`, a read through `x` can reach that later binding. An already bound value keeps its original meaning.

Use the following procedure to preserve this behavior across aliases, extraction and reconstruction. The temporary lists belong to the read. They never go on `K`.

1. Begin with an empty list of pending environment tails. While descending through a relation, remember the tail **after** it, the previous answer and the relation kind. Remove that record on return from the parent.
2. Whenever a matching `.bind` supplies a target, append the nonempty tails of the active relation records, outermost first. Exclude the current binding's own list. From the first `.extract` record inward, strip leading `.declare` entries from each tail before saving it. Keep the bindings.
3. Continue at the bound target. If an identifier now gives a hole, try the saved tails newest first. Consume one tail per attempt. These retry lookups collect no further tails. Stop on a link or binding. If a tail supplied a link, attach that tail to the current site. In focus, a remaining link aborts.
4. If the read reaches a fork through aliases, some tails may still be pending. For a focused ordinary fork, attach only tails beginning with declarations. Leave a lambda tree at its definition site. For a clause pair supplied to a binder, attach all remaining tails. Ordinary structural inspection attaches none. Process tails newest first.

To **attach** a tail, close the current value in its current environment and put `[.extend,that_closure]` at the front of the tail. Use this list as the new environment for the value. Already bound descendants keep their lexical values.

## Reading a tree

**Fields.** Inspect the left child of a fork at its own site to read a tag. Walk a proper list one fork at a time, retaining each element's site. Stop at the leaf. Abort on an improper spine where a list is required. Close any field that leaves its supplying site. Traversing the list never executes its elements.

**Structural identifiers.** The [Python reader](../20261213-175805/cells.py) unwraps closures first. It tries identifier resolution on a fork in a structural position when its right child is a closure or a fork with a nonempty right child. This prevents a short list suffix beginning with the fruit `.id` from being mistaken for a full identifier. A focused malformed identifier still aborts.

**Metadata.** For forms that admit metadata, the short form begins with the tag followed by payload. The longer form inserts one or more key/value pairs and `.term` between them. The prototype probes for the first resolved marker at zero-based indices 3, 5, 7 and so on. Read an application directly as tag, callee and operand.

**Application fields.** Check the callee after unwrapping its closures without following its identifier. Check the operand as stored, leaving any closure around it intact. Reject a visible application or binder tag in either position. To execute `g(x)` first in `f(g(x))`, write `=[a = g(x)] f(a)`. A closed application can travel as data.

**Supplied pairs.** Resolve the parameter, case or binder clause at its own site before reading its two children. Use the insertion rule above for a supplied binder clause. Both its declaration and its right-hand side retain that site. The body belongs to the enclosing binder.

## Intrinsics and errors

The only implemented intrinsic is `[.intrinsic,.unique]`. The VF driver supplies it for a free `unique` unless the host supplies a binding. Applying it reads the operand in focus, requires a valid UTF-8 fruit, issues a fresh identity and returns the new identifier closed in the empty environment. Issuance changes the store and emits the empty effect.

Applying any other value besides a lambda or this intrinsic aborts. So do unknown intrinsics, invalid fields required by a rule, an unmatched case or an unbound linked occurrence in focus. An unused operand or unselected body can contain code that would fail if entered. A run can also go on forever. A host step limit is a testing aid.

## Implementation checks

Each line in the input column is a complete VF expression. The raw lists exercise v0 directly.

| Input | Observation |
|---|---|
| `(\[x] x)(5)` | `5` in four steps |
| `=[a = (\[x] x)(5), b = a] b` | `5` in eight steps |
| `(\[x,y] ~[x,y])(.a,.b)` | `~[.a,.b]` in nine steps |
| `=[p = (\[x,y] ~[x,y])(.a), a = p(.b), b = p(.c)] ~[a,b]` | `~[~[.a,.b],~[.a,.c]]` |
| `(\[x] z)(~)` | Hole `z` |
| `(\[~[l,r]] ?[.leaf] r)(~)` | Abort on unbound `r` |
| `(\[~[l,r]] (\[x] .ok)(r))(~)` | `.ok` |
| `[.$,[.lambda,~[l,r],~[.fork,r]],~[.a,.b]]` | `.b` |
| `[.$,[.lambda,~[l,r],~[.fruit,l]],.a]` | `.a` |
| `=[i = unique({x})] [.lambda,~[i,i],~[.*,i]]` | Abort on duplicate identity |
| `=[tag = .lambda, f = [tag,[x],~[.*,x]]] f(.ok)` | `.ok` |
| `=[a = .first, f = \[u] ~[a,b], b = .last] f(~)` | `~[.first,b]` |
| `=[clause = ~[x,.ok]] [.binder,clause,x]` | `.ok` |
| `[.binder,~[a,.one],[.binder,~[b,.two],~[a,b]]]` | `~[.one,.two]` |
| `[.$,.source-id,~,.term,\[x] x,.a]` | Abort on extra application fields |

### Reproducing a trace

The [archived unary experiment](../20261215-022054/) used a proper list for a split and the shared metadata reader for applications. The [companion patch](paired.patch) adapts its VF lowering and tree readers to the two layouts in this draft. From the repository root, use a temporary copy under `artifacts` so the interpreter can find its sibling dependencies.

```sh
trial=$(mktemp -d artifacts/unary.XXXXXX)
cp artifacts/20261215-022054/*.py "$trial/"
patch -d "$trial" -p1 < artifacts/20261215-025624/paired.patch
python3 -B "$trial/unary.py" --packed --trace '(\[x,y] ~[x,y])(.a,.b)'
```

### Scope

This draft covers one run in one store. The [earlier draft](../20261214-085409/machine.md) describes the grouped machine. The [unary experiment and subsequent decisions](../../devlog/log.md#151226) give the migration history. General host effects, further intrinsics, first-class continuations and object serialization remain open.
