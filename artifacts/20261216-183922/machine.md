# The unary v0 machine

Substitution completes a call. Its result is the selected body with
its bindings. The body can itself be an application or a binder.
Only binders push onto the continuation.

Try the [standalone machine](../20261218-141148/cesk.py) with
`python3 cesk.py -s 1` and `python3 cesk.py -s 2`. In both examples
the first call binds `p` to `[.binder,c,t]` closed over `c` and `t`.

```text
first = [.lambda,~(l,r),~(.fork,l)]
[.$,first,p]                      # inspect p, get .binder
[.binder,~(q,p),[.$,first,q]]     # run p once, inspect q, get .ok
```

An application or binder tree can travel as data without `quote`.
A library `force` can inspect each result and request another operation.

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
The reader accepts both `~(a,b)` and the older `~[a,b]` used below.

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

The [source reader](reader.py) distinguishes inline declarations from
supplied clauses before execution.

| Inline declaration | Supplied clause |
|---|---|
| `[.lambda,[x],row]` declares one fresh `x` shared by all case bodies. | `[.lambda,c,row]` reads the header through `c`. |
| `[.binder,~(x,r),b]` declares a fresh `x` in `b`. The right-hand side `r` sees the outer scope. | `[.binder,c,b]` reads the pair through `c`. |

In a split `~(l,r)` both names are fresh. Patterns keep the outer scope.
In an ordinary value position, `[x]` and `~(x,r)` use the existing `x`.
If no declaration is visible, `x` is a hole. [Trace 5](trace-5.md) uses
this distinction to bind an identifier issued by `unique`.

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
returning the body. Extracting a reserved occurrence from the template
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

Start at `step(t,0,[])`. One call gives the next `[t,E,K]` or a closed
result. The store and the pure effect `~` are implicit.

- `fn[args]` defines a function. The first matching `on[triage]` row wins.
- Put multiple expressions in a `: ... ;;` block. The last expression
  gives the result.
- `a = b` binds `a` for the rest of the block. A pattern can bind several
  names at once, as in `[s,Q] = lookup(...)`.
- Patterns can match trees and machine records. `.*` is a wildcard.
  `_` discards a result. `...cases` collects the remaining cases.
- `K ++ [c]` pushes `c`. Matching it pops `c`. The same goes for `P`.
- A failed binding, a failed `require` or no matching row aborts.

```text
step = fn[t,E,K]:
    on[C[D]{u},.*,.*]        install(t,K)
    on[[.$,f,a],.*,.*]       apply(f,a,K)
    on[[.binder,c,b],.*,.*]  bind(t,E,c,K)
    on[[.lambda,...],.*,.*]  deliver(evaluate(t,E),K)
    on[.*,.*,.*]             return(t,E,K)
;;
```

### 1. Close

`[t,E]` pairs a reference with the environment where we found it.
`C[E]{t}` saves that pair in the store. Reuse an identical closure.

```text
close = fn[t,E]:
    on[C[D]{u},.*]       t
    on[Lambda[D]{u},.*]  t
    on[.*,.*]            C[E]{t}
;;
```

### 2. Install and decompose

`install` selects control. `open` reads a saved site without selecting
control. `parts` gives both children the site of their fork.

```text
install = fn[C[D]{u},K] [u,D,K]

open = fn[t,E]:
    on[C[D]{u},.*]       [u,D]
    on[Lambda[D]{u},.*]  [t,D]
    on[.*,.*]            [t,E]
;;

parts = fn[t,E]:
    on[Lambda[D]{u},.*]  parts(u,D)
    on[~[l,r],.*]        [[l,E],[r,E]]
;;

move = fn[t,from,to] if(from == to): t ;; .else: close(t,from) ;;
```

[`fields(t,E)`](machine.py) reads a tagged list. Read the tag and list
tails in `.field` mode (8). Skip metadata. Each remaining element keeps
its reference and the environment of the list cell that supplied it.
The tag tells the caller how to unpack the result.

```text
fields([.$,f,a],E)                 = [.$,[f,E],[a,E]]
fields([.lambda,[x],~[.*,x]],E)    = [.lambda,[[x],E],[~[.*,x],E]]
fields([.binder,~[x,r],b],E)       = [.binder,[~[x,r],E],[b,E]]
fields(~[.$,~[f,C[D]{[a]}]],E)     = [.$,[f,E],[a,D]]
```

The last line crosses `C[D]` after `f`. Only `a` comes from `D`.
A raw fork pattern `~[l,r]` gives bare references.

Keep metadata and unchanged fields when rebuilding. If a tail came
from another site, `move` that tail once at its root.

### 3. Extend

`B` is a list of slots `[i,V]`. `B[i]` gives the value for issued
identity `i` or `hole` if absent. `keys(B)` gives the identities in
order. An empty block marks extraction.

```text
extend = fn[E,B] ~[E,B]
```

### 4. Evaluate a lambda tree

`identity(id,D)` reads both `.id` fields at their sites. It returns
the issued identity if the spelling agrees and aborts otherwise.
Only case bodies get a reservation block.

```text
declare = fn[x,E]:
    [id,D] = read(x,E,.field)
    identity(id,D)
;;

parameters = fn[[h,H]]:
    [~[x,y],D] = read(h,H,.field)
    i = declare(x,D)
    [right,R] = read(y,D,.field)
    if(right == ~): [i] ;; ...
    .else:
        j = identity(right,R)
        require(i != j)
        [i,j]
    ;;
;;

evaluate = fn[tree,E]:
    [.lambda,h,...cases] = fields(tree,E)
    ids = parameters(h)
    require(cases != [])
    reserved = map(fn[i] [i,nil],ids)
    rows = map(prepare(reserved),cases)
    Lambda[E]{tree with cases = rows}
;;

prepare = fn[reserved] fn[[c,D]]:
    [~[pattern,b],R] = read(c,D,.field)
    [p,_] = read(pattern,R,.field)
    require(p in [.*, .leaf, .fruit, .fork])
    require(p != .fork or length(reserved) == 2)

    [body,base] = open(b,R)
    T = extend(base,reserved)
    move(~[pattern,C[T]{body}],R,D)
;;
```

### 5. Apply

`A` is the closed operand. `[root,D]` is what triage sees.
`shape` gives `.leaf`, `.fruit` or `.fork`. A hole and a lambda
both have fork shape. Read the root even when the first case is `.*`.
`atomic` rejects a directly nested application or binder.

```text
apply = fn[[f,F],[a,E],K]:
    require(atomic(f,F) and atomic(a,E))
    A = close(a,E)
    [g,G] = read(f,F,.field)
    call(g,G,A,K)
;;

call = fn[g,G,A,K]:
    on[Lambda[E]{tree},.*,.*,.*]:
        [.lambda,h,...cases] = fields(tree,E)
        [root,D] = read(A,0,.field)
        kind = shape(root)
        C[T]{body} = choose(cases,kind)

        ~[parent,reserved] = T
        slots = supply(keys(reserved),kind,A,[root,D])
        call-env = extend(parent,slots)
        case = C[call-env]{body}
        return(case,0,K)
    ;;

    on[[.lambda,...],.*,.*,.*]:
        lambda = evaluate(g,G)
        call(lambda,G,A,K)
    ;;

    on[[.intrinsic,[op,U]],.*,.*,.*]:
        [.unique,_] = read(op,U,.field)
        [bytes,_] = read(A,0,.field)
        id = issue(utf8(bytes))
        deliver(close(id,0),K)
    ;;

    on[.*,.*,.*,.*] abort
;;

choose = fn[cases,kind]:
    on[[],.*] abort
    on[~[[c,E],rest],.*]:
        [~[pattern,template],R] = read(c,E,.field)
        [p,_] = read(pattern,R,.field)
        if(p == .* or p == kind): template ;; ...
        .else: choose(rest,kind) ;;
    ;;
;;

supply = fn[ids,kind,A,operand]:
    on[[i],.*,.*,.*]        [[i,A]]
    on[[i,j],.leaf,.*,.*]   [[i,undefined],[j,undefined]]
    on[[i,j],.fruit,.*,.*]  [[i,A],[j,undefined]]
    on[[i,j],.fork,.*,[root,D]]:
        [[l,L],[r,R]] = parts(root,D)
        left = extract(close(l,L))
        right = extract(close(r,R))
        [[i,left],[j,right]]
    ;;
;;
```

### 6. Bind

The clause's site `D` supplies the right-hand side and the declaration.
The saved binder's environment `E` is the parent for the body.
Read the right-hand side to select one operation. An identifier there
can name a saved tree. Bind what that operation returns, then select
the binder body. A nested binder has its own request.

```text
bind = fn[t,E,[c,H],K]:
    saved = close(t,E)
    [~[x,rhs],D] = read(c,H,.clause)
    [t1,E1] = read(rhs,D,.result)
    [t1,E1,K ++ [saved]]
;;

resume = fn[C[E]{t},V,K]:
    [.binder,[c,H],[b,F]] = fields(t,E)
    [~[x,rhs],D] = read(c,H,.clause)
    i = declare(x,D)
    body-env = extend(E,[[i,V]])
    [move(b,F,E),body-env,K]
;;
```

### 7. Look up

`lookup` gives `[slot,remaining-stack]`. Push each block on the way
to `0`. On the way back, the oldest block gets the first chance to
fill a hole. `marked` records whether the climb crossed an empty block.

```text
lookup = fn[i,E,P,marked]:
    on[.*,0,.*,.*] [hole,P]
    on[.*,~[parent,B],.*,.*]:
        path = P ++ [[B,marked]]     # traces omit the mark
        [s,Q] = lookup(i,parent,path,marked or B == [])
        merge = fn[slot,block]:
            on[hole,.*]       [block[i],P]
            on[nil,[]]        [hole,P]
            on[nil,.*]        [nil,P]
            on[C[D]{u},[]]    [extract(slot),Q]
            on[.*,.*]         [slot,Q]   # includes undefined
        ;;
        merge(s,B)
    ;;
;;
```

`P` ends just below `B`. If `B` supplies the binding, returning `P`
pops through `B`. If an older block supplied it, keep that block's
answer `Q`.

### 8. Follow a binding

Each `read` owns its part of the stack. A nested field read starts
with `[]`. Following a binding continues with the remaining stack.
A `nil` slot stays linked inside its template. A supplied value saves
its own site, so `walk(slot,0,...)` starts in `0` and installs that site.

```text
read = fn[t,E,use] walk(t,E,[],use)

walk = fn[t,E,P,use]:
    on[C[D]{u},.*,.*,.*]       walk(u,D,P,use)
    on[Lambda[D]{u},.*,.*,.*]  [t,D]
    on[[.id,...],.*,.*,.*]:
        i = identity(t,E)
        [s,Q] = lookup(i,E,P,false)
        follow = fn[slot,rest]:
            on[undefined,.*]  abort
            on[nil,.*]        [t,E]
            on[hole,[]]       [t,E]
            on[hole,R ++ [[B,m]]]:
                v = visible(B,m)[i]
                if(v == nil): [t,extend(E,B)] ;; ...
                .else: follow(v,R) ;;
            ;;
            on[.*,.*]         walk(slot,0,rest,use)
        ;;
        follow(s,Q)
    ;;

    on[[.lambda,...],.*,.*,.*] [t,E]
    on[~[l,r],.*,.*,.*]        [t,carry(E,P,use)]
    on[.*,.*,.*,.*]            [t,E]
;;
```

```text
C2[E2]{~[y,.z]}    E3[0|p=C2]    E4[E3|y=C4]

>E4, >p                  P=[]
# climb E4 -> E3 -> 0    P=[[y=C4],[p=C2]]
# pop through p=C2       P=[[y=C4]]
>E2, C2[E2]{>~[y,.z]}    P=[[y=C4]]
```

### 9. Carry

A marked block can supply a value but cannot reserve an exposed hole.
For a fork, attach blocks in pop order. A shape test uses `.field`.

```text
visible = fn[B,marked]:
    on[.*,true]  filter(fn[[i,v]] v != nil,B)
    on[.*,false] B
;;

carry = fn[E,P,use]:
    on[.*,[],.*]                   E
    on[.*,.*,.field]               E
    on[.*,Q ++ [[B,true]],.result] carry(E,Q,use)
    on[.*,Q ++ [[B,m]],.*]:
        slots = visible(B,m)
        if(slots == []): carry(E,Q,use) ;; ...
        .else: carry(extend(E,slots),Q,use) ;;
    ;;
;;
```

### 10. Extract

Only splitting a fork starts extraction. An empty block propagates
it across a bound closure in rule 7.

```text
extract = fn[V]:
    on[Lambda[D]{u}]   V
    on[C[0]{u}]        V
    on[C[~[D,[]]]{u}]  V
    on[C[D]{u}]        C[extend(D,[])]{u}
;;
```

### 11. Return

```text
return = fn[t,E,K]:
    [u,D] = read(t,E,.result)
    deliver(close(u,D),K)
;;

deliver = fn[V,K]:
    on[.*,[]]           V
    on[.*,rest ++ [c]]  resume(c,V,rest)
;;
```

Return follows an identifier at the root. It never calls `step` on
the tree it finds. A returned lambda tree also stays a tree until
selected for evaluation or used as a callee.

## Trace

These trees are already in the store. Both occurrences of `y` have the
same issued identity. Start at `T`.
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
   C3[E3]{B}              # 5,11 copy B's reference from C1 and return C3
```

The run ends with the binder tree `B`. Its clause has yet to run.
Start a second run with `C3` as control.

```text
4  >0,  >C3      K=[]     # 2    install E3 and select B

5  >E3, >B       K=[]     # 6,1  reuse C3 and select .b

6  >E3, >.b      K=[C3]   # 11,1  close .b
   C4[E3]{.b}
   E4[E3|y=C4]            # 6,3  pop C3 and bind y

7  >E4, >p       K=[]     # 11,7  climb E4 -> E3 -> 0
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
