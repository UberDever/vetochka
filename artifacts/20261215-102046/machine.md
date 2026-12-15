# The unary v0 machine

## 1. Representation

`r: v` names the cell at reference `r`. Cells are immutable and may be shared.

```text
~                    leaf, reference 0
{abc}                fruit
~[a,b]               fork
[a,b]                ~[a,~[b,~]]

Closure(v,E)         value and saved environment
Lambda(t,E)          prepared lambda tree and definition environment
```

`Closure` and `Lambda` are private cells holding two references each.

`.a` denotes `{.a}`. Names like `x` abbreviate identifier trees. Validate that the store issued identity `ix` with spelling `{x}`. Lookup uses `ix`.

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

Applications have exactly three elements. Other tags may be followed by metadata pairs and `.term` before the payload.

Environments are ordered lists. `[]` is empty, with reference `0`.

```text
[.extend,parent]   [.shadow,parent]   [.extract,parent]
[.declare,ix]      [.bind,ix,value]
```

## 2. Machine state

```text
C   reference to the selected value
E   reference to the installed environment
S   store of cells and issued identities
K   stack of closure references, top first
```

Start at the selected tree in its environment with `K = []`. Each successful step emits `~` and yields the next state or an answer reference. Aborting discards `K` and ends the run.

**Select** sets `C` and `E` for the next step. **Return** delivers a reference to `K` in the current step.

## 3. Reading values

**Close** `v` in `E` as `Closure(v,E)`. Keep existing closures and lambdas unchanged.

**Read** through closures using their saved environments. Follow bindings even in tags, list tails and declarations. Keep each field with its *site*, the environment where it was found. Reading never executes a tree.

| Identifier state | Read as a value | Inspect its shape | Extract |
|---|---|---|---|
| Hole, no declaration or binding | Return the hole | Fork | Same hole |
| Linked, declared without a value | Abort | Fork | Hole with the same identity |
| Bound | Follow the binding | Inspect the target | Preserve the binding |

A lambda returns intact. Inspection exposes its prepared tree.

**Extract** a subtree by closing it at its site. Keep a lambda, a closure in `0` or an existing extraction view unchanged. Otherwise, for `P: Closure(v,E)` return `Closure(v,[[.extract,P]])`. Read descendants on demand.

### Lookup

Scan left to right for one identity, starting with a hole. A parent lookup reads only its environment.

| Entry | Action |
|---|---|
| `.declare` | Link the matching identity. |
| `.bind` | Bind the matching identity to the given reference. |
| `.extend` | Consult the parent only for a hole. |
| `.shadow` | Consult the parent even for a link or binding. |
| `.extract` | Consult the parent. Convert a link to a hole and extract a bound closure. |

A parent hole leaves the answer unchanged. After `.extend` or `.extract`, local entries cannot override a resulting link or binding. After `.shadow`, they can.

### Following a binding

Follow the target at its own site first. For each parent relation crossed to find the binding, save the entries after that relation. Exclude the binding’s own list. From the first `.extract` inward, drop leading declarations.

* For a hole, retry lookup in the saved tails innermost first. Stop at a link or binding. Retries save no further tails.
* Keep a link by attaching the tail that supplied it.
* For a returned fork, attach remaining tails beginning with declarations. Skip this for lambda trees. For a supplied binder clause, attach all remaining tails. Shape inspection alone attaches none.

To attach a tail, close the value at its site as `P`. Prepend `[.extend,P]` to the tail and use it as the new environment. Process tails newest first.

## 4. Execution rules

### Control

| At `C` | Action |
|---|---|
| `Closure(v,e)` | Select `v` in `e`. |
| `Lambda(t,e)` | Return `C`. |
| `[.$,f,a]` | Push `Closure(C,E)`. Select `f` in `E`. Leave `a` in the saved tree. |
| `[.binder,~[x,rhs],body]` | Push `Closure(C,E)`. Select `rhs` in the clause’s environment. |
| Other | Read the value. Evaluate a lambda tree, extract any other fork, or close a leaf or fruit. Return the result. |

An identifier can return a lambda unchanged or an application or binder tree as data.

### Evaluate a lambda tree

Read one parameter pair. `[x]` is `~[x,~]`. In `~[l,r]` the right child is `r` itself. Resolve declarations to issued identifiers. Check every pattern. Leave the bodies unread.

For each case, close its pattern and wrap its body in a closure with this environment.

```text
[x]      [[.extend,parent],[.declare,ix]]
~[l,r]   [[.extend,parent],[.declare,il],[.declare,ir]]
```

The parent is the lambda tree closed where it was found. For a closed body or a case from another site, extract the body. Use the extracted closure as parent and wrap its underlying value. If the body is a lambda, use it as both parent and body.

Keep the head and parameter. Store each case as `~[closed_pattern,case_closure]`. Return `Lambda(prepared_tree,definition_env)`.

### Return to the stack

With `K = []`, the returned reference is the answer. Otherwise pop `P` and read its tree at its saved site.

* **Application.** Close the operand there. Apply the returned callee to it.
* **Binder.** Resolve the declaration at the clause’s site. For identity `ix` and result `V`, select the body in `[[.extend,P],[.bind,ix,V]]`.

### Apply a lambda

Take the first matching case. `.*` always matches. Other patterns test the shape.

* `[x]` binds `x` to the whole closed operand. Inspect only if a pattern requires it.
* `~[l,r]` always inspects the operand. A leaf binds neither name. A fruit binds `l` to the operand. A fork binds `l` and `r` to its extracted children.

Append bindings to a copy of the matching case environment. Select the new body closure in the lambda’s definition environment. The next step installs the case environment.

### Apply an intrinsic

`[.intrinsic,.unique]` reads a UTF-8 fruit, issues a fresh identity and returns the identifier closed in the empty environment.

## 5. Execution trace

Start at `T`. The first call returns a lambda. The binder names it `p` for the second call.

```text
R: ~[x,y]
M: [.lambda,[y],~[.*,R]]
L: [.lambda,[x],~[.*,M]]
A: [.$,L,.a]
B: [.$,p,.b]
T: [.binder,~[p,A],B]
```

Each line shows the registers and stack **before** the step.

```text
 E    C    K         Step
>0    T    []        1  save Pt, select A
>0    A    [Pt]      2  save Pa, select L
>0    L    [Pa,Pt]   3  return G to Pa, bind x, select Cx
>0    Cx   [Pt]      4  install Ex, select M
>Ex   M    [Pt]      5  return F to Pt, bind p, select B
>Ep   B    []        6  save Pb, select p
>Ep   p    [Pb]      7  return F to Pb, bind y, select Cy
>Ex   Cy   []        8  install Ey, select R
>Ey   R    []        9  return V
```

New cells by step. Steps 4 and 8 only change registers.

```text
1  Pt: Closure(T,0)
2  Pa: Closure(A,0)

3  D:  Closure(L,0)
   Ux: [[.extend,D],[.declare,ix]]
   Hx: Closure(M,Ux)
   Wx: Closure(.*,0)
   G:  Lambda([.lambda,[x],~[Wx,Hx]],0)
   Va: Closure(.a,0)
   Ex: [[.extend,D],[.declare,ix],[.bind,ix,Va]]
   Cx: Closure(M,Ex)

5  Uy: [[.extend,Cx],[.declare,iy]]
   Hy: Closure(R,Uy)
   Wy: Closure(.*,Ex)
   F:  Lambda([.lambda,[y],~[Wy,Hy]],Ex)
   Ep: [[.extend,Pt],[.bind,ip,F]]

6  Pb: Closure(B,Ep)

7  Vb: Closure(.b,Ep)
   Ey: [[.extend,Cx],[.declare,iy],[.bind,iy,Vb]]
   Cy: Closure(R,Ey)

9  Q:  Closure(R,Ey)
   V:  Closure(R,[[.extract,Q]])
```

`V` exposes `~[.a,.b]`. Lookup finds `x` through `Cx` and `y` in `Ey`.

## 6. Corner cases

These examples reuse the names from the trace.

| Situation | Result |
|---|---|
| `p` is bound to `Closure(A,0)`. Select `p`. | Return the application as data. Selecting `A` directly runs it. |
| `[.$,[.lambda,~[l,r],~[.leaf,r]],~]` | The case matches. Reading `r` aborts. Shape inspection would see a fork. |
| `[.binder,~[t,.lambda],[.$,[t,[x],~[.*,x]],.ok]]` | `t` supplies the tag. The call returns `.ok`. |
| In `L`, replace `[x]` with `[p]`. | If `p` denotes the identifier `x`, it declares `x`. If it denotes `.a`, evaluation aborts. |
| In `A`, replace `.a` with the hole `y`. Run `T`. | The inner declaration links the same identity. The result is `~[.b,.b]`. |
| Extract `R` from the prepared case of `F`. | `x` retains `.a`. `y` becomes a hole. Rebuilding `M` with that body links `y` again. |
| Apply `F` independently to `.b` and `.c`. | The results are `~[.a,.b]` and `~[.a,.c]`. |
| An operand `x` or a clause `~[y,x]` was closed with `x` bound to `.a`. The caller binds `x` to `.b`. | The operand still denotes `.a`. With the supplied clause, a binder body `~[x,y]` yields `~[.b,.a]`. |

## 7. Error conditions

Abort on a malformed required field, an invalid identifier or declaration, a linked identifier read as a value, or an invalid stack entry.

* An application rejects a directly nested application or binder in either field. A closed application can be operand data.
* A lambda tree requires at least one case. A split requires distinct identities. An explicit `.fork` requires a split.
* The callee must be a lambda with a matching case or a known intrinsic.

Unused operands and unselected bodies are never executed.
