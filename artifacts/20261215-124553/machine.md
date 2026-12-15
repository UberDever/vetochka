# The unary v0 machine

Calls and binders use the same environment rule. A later binding can fill a hole with the same issued identity. Existing links and bindings take precedence.

## 1. Cells and trees

`r: v` names the cell at reference `r`. Cells are immutable and may be shared.

```text
~                    leaf, reference 0
{abc}                fruit
~[a,b]               fork
[a,b]                ~[a,~[b,~]]

Closure(v,E)         value and saved environment
Lambda(t,E)          prepared lambda tree and definition environment
```

`Closure` and `Lambda` are private cells holding two references each. `.a` denotes `{.a}`. A name like `x` abbreviates an identifier tree. Check that the store issued `ix` for `{x}`. Lookup uses `ix`.

```text
identifier     [.id,{x},ix]
application    [.$,callee,operand]
lambda tree    [.lambda,parameter,case,...]
parameter      [x]  or  ~[l,r]
case           ~[pattern,body]
pattern        .*  or  .leaf  or  .fruit  or  .fork
binder tree    [.binder,~[x,rhs],body]
intrinsic      [.intrinsic,.unique]
```

An application has exactly three elements. Other tags may be followed by metadata pairs and `.term` before the payload.

## 2. Environments

```text
environment    ~  or  ~[parent,block]
block          ~  or  [slot,...]
slot           [ix]  or  [ix,V]
```

`parent` references an environment. `V` references a supplied value. A nonempty block holds one slot per introduced identity. Distinguish the empty environment `~` from the extracted view `~[E,~]`.

| Lookup for `ix` | State | Read as a value | Inspect shape | Extract |
|---|---|---|---|---|
| No visible slot | Hole | Return `x` | Fork | Same hole |
| `[ix]` | Linked | Abort | Fork | Hole with the same identity |
| `[ix,V]` | Bound | Follow `V` | Inspect `V` | Keep the binding |

`[ix,~]` supplies a leaf. `[ix]` reserves the identity without supplying a value.

**Lookup** starts with a hole. Follow parents to `0`, then read the blocks from oldest to newest.

* A nonempty block supplies its matching slot only while the result is a hole.
* An empty block turns a link into a hole. For a bound closure, extract the closure. Keep all other results.

A value’s **site** is the environment where it was found. **Close** `v` at its site `E` as `Closure(v,E)`. Keep existing closures and lambdas unchanged.

**Extract** a subtree by closing it at its site. Keep a lambda, a closure in `0` or an already extracted closure unchanged. Otherwise return `Closure(v,~[E,~])` for `Closure(v,E)`. Read descendants on demand.

## 3. Machine state

```text
C   reference to the selected value
E   reference to the installed environment
S   store of cells and issued identities
K   stack of closure references, top first
```

Start at the selected tree in its environment with `K = []`. Each step emits `~` and yields the next state or an answer reference. An abort ends the run and discards `K`.

**Select** sets `C` and `E` for the next step. **Return** delivers a reference to `K` in this step.

**Read** through closures at their saved sites. [Follow bindings](#6-following-a-binding) even in tags, list tails and declarations. Keep each field with its site. Reading never executes a tree. Inspecting a lambda exposes its prepared tree.

## 4. Execution

| At `C` | Action |
|---|---|
| `Closure(v,e)` | Select `v` in `e`. |
| `Lambda(t,e)` | Return `C`. |
| `[.$,f,a]` | Push `Closure(C,E)`. Select `f` in `E`. Leave `a` in the saved application. |
| `[.binder,~[x,rhs],body]` | Push `Closure(C,E)`. Select `rhs` at the clause’s site. |
| Other | Read the value. Return a lambda intact, evaluate a lambda tree, extract any other fork or close a leaf or fruit. |

An application or binder reached through an identifier returns as data.

### Evaluate a lambda tree

Resolve the parameter to one or two issued identities. `[x]` is `~[x,~]`. In `~[l,r]` the right child is `r` itself. Check all patterns. Leave the bodies unread.

**Reserve the parameter in every case.** For body `b` and parent environment `P`, save the corresponding closure.

```text
[x]      Closure(b,~[P,[[ix]]])
~[l,r]   Closure(b,~[P,[[il],[ir]]])
```

Normally `P` is the definition environment. For a closed body or a case from another site, extract the body and use its underlying value and environment. For an existing lambda, keep it as `b` and use its definition environment as `P`.

Close each pattern at the case’s site. Keep the head and parameter, replace each case with `~[closed_pattern,case_closure]` and return `Lambda(prepared_tree,definition_env)`.

### Return a value

With an empty stack, return the answer `V`. Otherwise pop `Closure(t,E)` and read `t` in `E`.

* **Binder.** Resolve the declaration at the clause’s site to `ix`. Select the body in `~[E,[[ix,V]]]`.
* **Application.** Close the operand in `E`. Apply `V` to it.

### Apply a lambda

Choose the first matching case. `.*` always matches. Inspect the operand’s shape only for a split or a shape test.

Build a fresh block for the selected case. `A` is the closed operand. For a fork, `L` and `R` are its extracted children.

| Parameter | Operand | Block |
|---|---|---|
| `[x]` | Any | `[[ix,A]]` |
| `~[l,r]` | Leaf | `[[il],[ir]]` |
| `~[l,r]` | Fruit | `[[il,A],[ir]]` |
| `~[l,r]` | Fork | `[[il,L],[ir,R]]` |

Create `Closure(b,~[P,block])` with the same parent `P`. The new block **replaces** the case’s reservation block for this call. The saved case stays intact. Select this closure in the lambda’s definition environment. The next step installs the case environment.

### Apply an intrinsic

`[.intrinsic,.unique]` reads a UTF-8 fruit, issues a fresh identity and returns the identifier closed in `0`.

## 5. Execution trace

Start at `T`. Bind `f` to a lambda, then call it with the pair `R`. Both occurrences of `y` have identity `iy`.

```text
R: ~[y,.z]
B: [.binder,~[y,.b],p]
L: [.lambda,[p],~[.*,B]]
A: [.$,f,R]
T: [.binder,~[f,L],A]
```

Each numbered line gives the installed environment, control and stack **before** the step. Indented lines show additions to `S`. `f >$ R` marks the application `A`.

```text
   E     C         K
1  >0,   >T        []     # save the outer binder, select L
          C0: Closure(T,0)

2  >0,   >L        [C0]   # reserve p, return F to C0, bind f
          E1: ~[0,[[ip]]]
          C2: Closure(B,E1)
          C3: Closure(.*,0)
          F:  Lambda([.lambda,[p],~[C3,C2]],0)
          E2: ~[0,[[if,F]]]

3  >E2,  f >$ R    []     # save A, select f
          C4: Closure(A,E2)

4  >E2,  >f        [C4]   # apply F to R closed in E2
          C5: Closure(R,E2)
          E3: ~[0,[[ip,C5]]]
          C6: Closure(B,E3)

5  >0,   >C6       []     # install E3, select B

6  >E3,  >B        []     # reuse C6 on the stack, select .b

7  >E3,  >.b       [C6]   # return C7 to C6, bind y
          C7: Closure(.b,E3)
          E4: ~[E3,[[iy,C7]]]

8  >E4,  >p        []     # follow p, carry the y block, extract R
          E5: ~[E2,[[iy,C7]]]
          C8: Closure(R,E5)
          E6: ~[E5,~]
          C9: Closure(R,E6)
          return C9
```

### Inside step 8

```text
E4                  E3                 C5
y ↦ C7  ──parent──▶ p ↦ C5 ──────────▶ R in E2
  │                                       │
  └── carry [[iy,C7]] ──▶ E5 ◀── keep E2 ─┘
                          │
                     C8 = R in E5
                          │ extract
                     C9 = R in E6
```

Lookup crosses `E4` and finds `p` in `E3`. Follow `C5` back to `E2`. Attach only the block from `E4`. The same fork `R` reads as `~[y,.z]` through `C5` and `~[.b,.z]` through `C9`.

## 6. Following a binding

Follow the target at its own site. Keep a temporary stack of blocks for the duration of this read, separate from `K`.

1. When lookup finds a binding, walk from the current site toward the supplying block. Push each intervening nonempty block, newest first. Exclude the supplying block itself.
2. After crossing an empty block on this walk, mark each subsequent push in this lookup as extracted.
3. If the target is a hole, pop blocks until a slot matches or the stack is empty. Ignore reservations in marked blocks. A matching reservation attaches its block to the hole’s site. Follow a matching value at its own site.
4. For a returned fork, attach the remaining unmarked blocks in pop order. Skip this for lambda trees and shape inspection. A supplied binder clause takes all remaining blocks in pop order, dropping reservations from marked ones.

Attaching a nonempty block `D` at site `E` gives `~[E,D]`. If filtering removes every slot, keep `E`.

## 7. Corner cases

| Situation | Result |
|---|---|
| `[.$,[.lambda,[x],~[.*,x]],x]` with a hole as operand. | The result is the hole `x`. The call’s own block cannot capture its operand. |
| In the trace, `R` was closed with `y` bound to `.old`. | `~[.old,.z]`. The saved binding wins. |
| The two `y` trees have different issued identities. | `~[y,.z]`. Spelling alone cannot link them. |
| Extract `B` from the prepared case of `F`. | `p` becomes a hole with identity `ip`. In `C2` it stays linked. |
| Call `F` separately with `.a` and `.c`. | The calls return `.a` and `.c`. Both start from the same prepared case. |
| `[.$,[.lambda,~[l,r],~[.leaf,r]],~]` | The case matches. Reading `r` aborts. Shape inspection would see a fork. |
| `[.binder,~[t,.lambda],[.$,[t,[x],~[.*,x]],.ok]]` | The computed tag gives a lambda tree. The call returns `.ok`. |
| In `L`, `p` already denotes the identifier `x`. | The parameter declares `ix`. If `p` denotes `.a` instead, evaluating `L` aborts. |
| A supplied clause `~[y,x]` captured `x` as `.a`. The binder’s site supplies `.b` for `x`. | The body `~[x,y]` returns `~[.b,.a]`. |

## 8. Errors

Abort on a malformed required field, invalid identifier, invalid declaration, linked identifier read as a value or invalid stack entry.

* An application rejects a directly nested application or binder in either field. A closed application can be operand data.
* A lambda tree requires at least one case. A split requires distinct identities. An explicit `.fork` requires a split.
* The callee must be a lambda with a matching case or a known intrinsic.

Unused operands and unselected bodies are never executed.
