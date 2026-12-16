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

## Rules

Dispatch on control. Enter a closure (2), handle an application (5),
start a binder (6) or return a value (11). Reading a field follows bound
identifiers (7-9) without executing the field.

**1. Close.** Save a value with the environment where you found it.
Keep an existing closure or lambda. Reuse an identical closure if available.

**2. Install and decompose.** Crossing a closure installs its saved
environment. At control, continue with its contents. During a read, the
installation lasts for that path. At a fork, start **both** children
in the environment where you reached the fork. A child's own closure
takes over on that path alone. When rebuilding a fork, close each
relocated child where you found it (1). This applies to tags, list
tails, declarations, cases and triage. Leave unused children unread.

**3. Extend.** `E2[E1|x=V]` adds a block to parent `E1`. Its representation
is `~[E1,[[ix,V]]]`. A reservation `x=x` uses `[ix]`. A supplied leaf uses
`[ix,~]`. An empty block `E2[E1|]` marks extraction. Compare issued
identities throughout. Leave the parent intact.

**4. Evaluate a lambda tree.** Resolve the parameter to one or two
distinct identifiers. Decompose each case (2) and validate its pattern.
Leave the body unread. If the body is a closure or the case came from
another environment, extract the body first (10). Extend the body's
own environment with parameter reservations. Make a fresh case closure
over the underlying body in this environment. Rebuild the case (2)
with that closure on the right. The result is a `Lambda` holding the
rebuilt tree and the definition environment.

**5. Apply.** Close the operand at its site. Read the callee in place
(2, 7-9). For an intrinsic see below. Use a lambda directly or evaluate
a lambda tree (4). Pick the first matching case. Inspect the operand only
for a split or a shape test. Copy the case closure, replacing its
reservation block with the supplied slots and keeping its parent.
Enter the copy (2) in this step with `K` unchanged. Abort if the callee
resolves to an application or binder.

**6. Bind.** Close the binder, push it onto `K` and select the right-hand
side in the clause's environment. When a value returns, pop the binder.
Resolve the declaration in the clause's environment. Extend the saved
**binder** environment with that binding and select the body there.
Entering the popped binder again would restart its right-hand side.

**7. Look up.** Start with a hole. Walk to `0`, pushing blocks onto `P`.
Read this stretch oldest first. Accept a matching slot only while the
result is a hole. A reservation gives a link. A supplied slot gives a
binding. An empty block turns a link into a hole, extracts a bound closure
(10) and otherwise leaves the result alone.

**8. Follow a binding.** Drop the supplying block and its ancestors from
this lookup. Keep the younger blocks. Follow the value at its saved site.
Never carry the supplying block into its own operand. If no binding was
found, drop just the blocks pushed by this lookup.

**9. Carry.** Pop only above this read's starting depth.
For a hole, pop until a slot matches or none remain. Follow a supplied
value or attach a matching reservation's block. For an ordinary fork
being returned, attach the remaining blocks in pop order. Skip this
during shape tests and for lambda trees.
Each read restores its initial stack depth, including on abort.

**10. Extract.** Close the subtree at its site. Keep a lambda, a closure
in `0` or an already extracted closure. Otherwise put an empty block above
the saved environment. This exposes unsupplied links as holes on later
reads. Bindings survive. Internal decomposition alone adds no empty block.

**11. Return.** Follow identifiers (7-9). An unresolved hole stays a hole.
Reading a link as a result aborts. Keep a lambda, evaluate a lambda tree,
close a leaf or fruit, or extract another fork. An application or binder
reached through an identifier returns as data. With empty `K`, finish.
Otherwise deliver the result to rule 6 in the same step.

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
   E1[0|p=p]
   C1[E1]{B}
   C2[0]{.*}
   F = Lambda[0]{[.lambda,[p],~[C2,C1]]}
   E2[0|f=F]              # 11,6,3  pop C0 and bind f

3  >E2, f >$ R   K=[]     # 5,1  save R at its site
   C3[E2]{R}
   P=[[f=F]] -> []        # 7,8  f supplies F
   E3[0|p=C3]             # 5,3  .* matches, replace E1's block
   C4[E3]{B}              # 2  enter C4, leave C1 intact

4  >E3, >B       K=[]     # 6,1  reuse C4 and select .b

5  >E3, >.b      K=[C4]   # 11,1  close .b
   C5[E3]{.b}
   E4[E3|y=C5]            # 6,3  pop C4 and bind y

6  >E4, >p       K=[]     # 11,7  climb E4 -> E3 -> 0
   P=[[y=C5],[p=C3]]
   P=[[y=C5]]             # 8  p supplies C3
   >E2, C3[E2]{>R}        # 2  cross C3 with y still pending
   E5[E2|y=C5]            # 9,3  pop y and attach it to E2
   C6[E5]{R}    P=[]      # 10,1  close at E5
   E6[E5|]                # 10,3  extract
   C7[E6]{R}              # 11  K is empty, return C7
```

The same `R` reads as `~[y,.z]` through `C3` and `~[.b,.z]` through `C7`.

## Two paths through a fork

```text
E1[0|x=.a]   E2[0|x=.b]   E3[0|x=.c]
>E1, >C1[E2]{~[C2[E3]{x},x]}
```

Triage reaches the fork in `E2`. Only the left path crosses `C2`, so it
reads `.c` in `E3`. The right reads `.b` in `E2`. A case splits the same
way. Only its body receives the parameter reservations.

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

- `.*` matches anything. `.leaf`, `.fruit` and `.fork` test shape.
  Triage sees both a hole and a link as a fork. A binding has its target's
  shape. An explicit `.fork` pattern requires a split.
- `[x]` receives the closed operand. For `~[l,r]`, a leaf supplies
  neither slot, a fruit supplies only the left, and a fork supplies
  its two extracted children (2, 10). Keep unsupplied slots reserved.
- For each lookup, mark blocks pushed after crossing an empty block.
  Ignore marked reservations when filling a hole. Skip marked blocks
  when returning an ordinary fork. A supplied binder clause takes all
  remaining blocks in pop order, omitting marked reservations and
  skipping blocks left empty by this filtering.
- `[.intrinsic,.unique]` reads a UTF-8 fruit and returns a fresh issued
  identifier closed in `0`. Deliver it by rule 11.
- Abort on malformed required fields, invalid identities, a non-identifier
  declaration, a lambda without cases, an unknown callee or no matching
  case. An application allows exactly two atomic fields. Directly nested
  applications and binders are invalid. Closed code can be operand data.
