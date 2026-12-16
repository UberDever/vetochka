# The unary v0 machine

Only binders push onto the continuation. A lambda call goes straight
to the selected body. Triage and case preparation read forks the same way.

## Reading the notation

```text
~                    leaf, reference 0
{abc}                fruit
~[a,b]               fork
[a,b]                ~[a,~[b,~]]
[.id,{x},ix]         identifier x with issued identity ix
[.$,f,a]             application
[.binder,~[x,r],b]   binder
[.lambda,h,c,...]    lambda tree
[x] or ~[l,r]        parameter h
~[pattern,body]      case c
[.intrinsic,.unique] intrinsic
```

`.a` abbreviates `{.a}`. An application has no metadata. Other tagged
trees may include metadata pairs followed by `.term` before the payload.

`>E, >t` selects control `t` in environment `E`. The store holds immutable
cells. `C[E]{t}` names a closure in the store. `Lambda[E]{t}` is a distinct
runtime value holding a prepared tree and its definition environment.

Start in `0` with an empty continuation `K` and an empty temporary lookup
stack `P`. The top of each stack is on the right. A pure step emits `~`.
An error aborts the run and discards both stacks.

## Identifiers

`[.id,{x},ix]` keeps the same issued identity `ix` throughout execution.
Its state depends on the environment of this occurrence. Two calls can
share the same body and see different states for the same `ix`.

| State | Slot for `ix` | Meaning |
|---|---|---|
| Hole | Absent | No visible declaration |
| Linked | `[ix,nil]` | A template reserves the parameter |
| Bound | `[ix,V]` | A value was supplied |
| Undefined | `[ix,undefined]` | A split supplied no such child |

`nil` and `undefined` are private machine markers. Neither is a v0 tree.
The leaf `~` is a value. Supplying it gives a binding.

### Operations

Linked belongs to the case template. A call supplies every slot before
entering the body. Extracting a reserved occurrence from the template
exposes a hole with the same identity. Ordinary execution therefore
has three outcomes when it resolves an identifier.

| Result | Read | Triage | Declare | Call |
|---|---|---|---|---|
| Hole | Return the identifier | Fork | Use its identity | Abort |
| Bound | Follow the value | Inspect it | Resolve it | Apply it |
| Undefined | Abort | Abort | Abort | Abort |

A declaration must resolve to an issued identifier. Every use of an
undefined identifier aborts. Closing, moving or returning a tree leaves
its unread children alone.

```text
[.$,f,[.id,{x},ix]]   # pass x to f, even if x is a hole
[.$,[.id,{x},ix],f]   # call x, abort if x is a hole
```

### Argument slots

The template reserves each parameter with `nil`. The call gets a fresh
block. The operand determines its slots, even in a wildcard case.

| Operand | Whole `[x]` | Split `~[l,r]` left | Split right |
|---|---|---|---|
| Leaf | Closed leaf | `undefined` | `undefined` |
| Fruit | Closed fruit | Closed fruit | `undefined` |
| Fork | Closed fork | Extracted left child | Extracted right child |

A whole parameter takes the original closed operand, even when triage
followed an identifier to find its shape. Only splitting a fork starts
extraction (10).

### When a missing child matters

```text
[.$,[.lambda,~[l,r],~[.fruit,~[r,.a]]],.b]

E1[0|l=nil,r=nil]          # template
E2[0|l=.b,r=undefined]     # call
C1[E2]{~[r,.a]}            # return the pair without reading r
```

Splitting the returned pair preserves the saved state of `r`. Reading
only the right child gives `.a`. Reading the left child or testing its
shape aborts. A later declaration cannot fill the missing argument.

## Rules

Dispatch on control. Enter a closure (2), handle an application (5),
start a binder (6) or return a value (11). Reading a field follows bound
identifiers (7-9) without executing the field.

**1. Close.** Save a value with the environment where you found it.
Keep an existing closure or lambda. Reuse an identical closure if available.

**2. Install and decompose.** Crossing a closure installs its saved
environment. At control, continue with its contents. During a read,
both children start in the environment where you reached the fork.
Crossing a closure on one path leaves its sibling alone. Reuse unchanged
children. When moving a subtree to another environment, retain its
original environment once at the subtree root (1).

**3. Extend.** `E2[E1|x=V]` adds a block to parent `E1`. Its representation
is `~[E1,[[ix,V]]]`. Use the slots in the identifier table. An empty
block `E2[E1|]` marks extraction. Compare issued identities throughout.
Leave the parent intact.

**4. Evaluate a lambda tree.** A `Lambda` saves the definition
environment once for the whole tree. The tag, metadata, `.term`,
parameter and cases inherit it by rule 2. Resolve one or two distinct
parameter identities and validate every pattern. Leave the bodies unread.

For each case, keep its pattern. If the body is already closed, take
its underlying body reference and saved environment. Otherwise use the
case's environment. Extend that environment with a `nil` slot for each
parameter (3). Save the body reference and this extended environment
as a template closure. Preparing a case does not extract the body.

**5. Apply.** Close the operand at its site. Read the callee in place
(2, 7-9). For an intrinsic see below. Abort if the callee resolves to
an application or binder. Evaluate a lambda tree if needed (4). Read the
lambda in its definition environment.

Determine the operand's shape once, even for `[x]` with `.*`. Follow
closures and bound identifiers at the root (2, 7-9). A hole is a fork.
An undefined identifier aborts here. Leave the children unread.
Pick the first case that matches the shape.

Use the selected case closure as a template. Take the parent of its
saved environment. Extend that parent with the [argument slots](#argument-slots) (3).
Copy the body reference into a new closure with this call's environment.
Enter the new closure (2) in this step with `K` unchanged.

**6. Bind.** Close the binder, push it onto `K` and select the right-hand
side in the clause's environment. When a value returns, pop the binder.
Resolve the declaration in the clause's environment. Extend the saved
**binder** environment with that binding and select the body there.

**7. Look up.** Start with a hole. Follow parents to `0`, pushing blocks
onto `P`. Read the blocks collected by this lookup from oldest to newest.
Only a hole can take the state of a matching slot.

At an empty block, update only the lookup result so far.

- **Hole.** Keep the hole.
- **Linked.** Expose a hole with the same identity.
- **Bound.** Keep the binding. For a closure, carry extraction into its
  saved environment (10) for this read.
- **Undefined.** Keep it undefined.

A later slot can fill an exposed hole. It cannot change a binding or
an undefined result. The stored blocks remain unchanged.

**8. Follow a binding.** Abort if the result is undefined.
For a binding, pop blocks from `P` through the block that supplied it.
Follow the bound value in its saved environment. Rule 9 uses the blocks
still on `P`.
If rule 7 found no binding, pop only the blocks this lookup pushed.

```text
C2[E2]{~[y,.z]}    E3[0|p=C2]    E4[E3|y=C4]

>E4, >p                  P=[]
# climb E4 -> E3 -> 0    P=[[y=C4],[p=C2]]
# pop through p=C2       P=[[y=C4]]
>E2, C2[E2]{>~[y,.z]}    P=[[y=C4]]
```

The pair keeps its own environment `E2`. The binding of `p` cannot
capture its own argument. Only `y=C4` was added after `p`, so only
that block travels with this read.

**9. Carry.** Pop only above this read's starting depth. For a hole,
pop until a slot matches or none remain. Follow a value, attach a
reservation's block or abort on `undefined`. For an ordinary fork
being returned, attach the remaining blocks in pop order. Skip this
during shape tests and for lambda trees. Each read restores its initial
stack depth, including on abort.

**10. Extract.** When a split takes the children of a fork, close each
child where it was found (1, 2). Keep a lambda unchanged. Keep a closure
unchanged if its environment is `0` or its newest block is empty.
Otherwise make a closure over the same subtree with an empty block
above its saved environment. Rule 7 propagates this boundary through
bound closures on demand. Leave descendants unread.

**11. Return.** Follow identifiers (7-9). A hole returns its identifier.
Keep a lambda, evaluate a lambda tree or close any other result at
its site (1). An application or binder reached through an identifier
returns as data. Returning a fork adds no extraction block. With empty
`K`, finish. Otherwise deliver the result to rule 6 in the same step.

## Trace

Both occurrences of `y` have the same issued identity. Start at `T`.
`f >$ R` marks the active application `A`.

```text
R: ~[y,.z]
B: [.binder,~[y,.b],p]
L: [.lambda,[p],~[.*,B]]
A: [.$,f,R]
T: [.binder,~[f,L],A]
```

Numbered lines start steps. `P` is empty between steps. Comments cite rules.

```text
1  >0,  >T       K=[]     # 6,1  save T and select L
   C0[0]{T}

2  >0,  >L       K=[C0]   # 11,4,2,3,1  prepare the case
   E1[0|p=nil]
   C1[E1]{B}
   F = Lambda[0]{[.lambda,[p],~[.*,C1]]}
   E2[0|f=F]              # 11,6,3  pop C0 and bind f

3  >E2, f >$ R   K=[]     # 5,1  save R at its site
   C2[E2]{R}
   P=[[f=F]] -> []        # 7,8  f supplies F
   >E2, C2[E2]{>R}        # 5,2  R is a fork
   C1[E1]{B}              # 5    .* selects C1 as the template
   E3[0|p=C2]             # 5,3  take parent 0 from E1, bind p to C2
   C3[E3]{B}              # 5,2  copy B's reference from C1, enter C3

4  >E3, >B       K=[]     # 6,1  reuse C3 and select .b

5  >E3, >.b      K=[C3]   # 11,1  close .b
   C4[E3]{.b}
   E4[E3|y=C4]            # 6,3  pop C3 and bind y

6  >E4, >p       K=[]     # 11,7  climb E4 -> E3 -> 0
   P=[[y=C4],[p=C2]]
   P=[[y=C4]]             # 8  p supplies C2
   >E2, C2[E2]{>R}        # 2  cross C2 with y still pending
   E5[E2|y=C4]            # 9,3  pop y and attach it to E2
   C5[E5]{R}    P=[]      # 11,1 close at E5 and return C5
```

The same `R` reads as `~[y,.z]` through `C2` and `~[.b,.z]` through `C5`.
The call used `[p]`, so it never split `R`.

[Six more traces](traces.md) have separate starting terms and solutions.

## Two paths through a fork

```text
E1[0|x=.a]   E2[0|x=.b]   E3[0|x=.c]
>E1, >C1[E2]{~[C2[E3]{x},x]}
```

Triage reaches the fork in `E2`. Only the left path crosses `C2`, so it
reads `.c` in `E3`. The right reads `.b` in `E2`. A case splits the same
way. Only its body receives the parameter reservations.

In `~[.lambda,t]` the tail `t` can itself supply `[[p],~[.*,B]]`.
If `t` is closed, its environment applies to that entire list.

## Why keep a later binding?

```text
C1[0]{~[x,.z]}
E1[0|x=.old]
E2[E1|p=C1]
E3[E2|x=.new]

>E3, >x    # .old
>E3, >p    # ~[.new,.z]
>E2, >p    # ~[x,.z]
```

Read each line independently. Reading `p` from `E3` carries only the
block younger than `p` across `C1`. Its `x` fills the hole in the pair.

## Details for other inputs

- `.*` matches all three shapes. `.leaf`, `.fruit` and `.fork` each
  match one. An explicit `.fork` pattern requires a split.
- For each lookup, mark blocks pushed after crossing an empty block.
  Ignore marked `nil` slots when filling a hole. A matching `undefined`
  still aborts. Skip marked blocks when returning an ordinary fork.
  A supplied binder clause takes the remaining blocks in pop order.
  Omit marked `nil` slots and skip blocks left empty by this filtering.
- `[.intrinsic,.unique]` reads a UTF-8 fruit and returns a fresh issued
  identifier closed in `0`. Deliver it by rule 11.
- Abort on malformed required fields, invalid identities, a non-identifier
  declaration, a lambda without cases, an unknown callee or no matching
  case. An application allows exactly two atomic fields. Directly nested
  applications and binders are invalid. Closed code can be operand data.
