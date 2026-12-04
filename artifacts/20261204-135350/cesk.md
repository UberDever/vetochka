# v0 CESK

A **definition** describes a kind of value. An **abbreviation** expands to another expression. A **helper function** computes a result from its inputs. Only the **transition rules** advance the machine.

## 1. Definitions

| Name | Meaning |
| --- | --- |
| **Name** | UTF-8 bytes used to name a link |
| **Tree** | A leaf, a fruit, a fork, or a reference to a stored closure |
| **Cursor** | A pair of a tree and the environment installed for inspection |
| **Closure** | A stored pair of a tree and its captured environment |
| **Reference** | The address of a stored closure |
| **Environment** | An immutable map from names to declaration slots |
| **Store** | A map from references to stored records |
| **Effect** | The label emitted by a step. The empty effect is ε. |

~~~text
Slot            = Linked | Bound(reference)
LookupResult    = Hole | Linked | Bound(reference)
Cursor          = (tree, environment)
Closure         = (tree, environment)
State           = (control, environment, store, continuation)

Control         = Enter(tree)
                | ReadCallee(cursor)
                | Return(reference)
                | Next(clauses, body)
                | Abort

Frame           = Apply(operand reference)
                | Bind(name, remaining clauses, body, prefix environment)
Continuation    = list of frames, innermost first

Case            = (shape row, body reference)
OpenLambda      = (defining environment, parameter positions,
                   ordered cases, supplied argument references)

Position        = (name) | (name, name)
Shape           = .leaf | .fruit | .fork
Pattern         = .* | Shape
~~~

An open lambda is stored as a contextual lambda value. Its case rows refer to the current body closures. An existing reference within a body still marks a closure boundary.

## 2. Abbreviations and notation

~~~text
C, E, S, K      = control, environment, store, continuation
S[r]            = the record at reference r
first((a, b))   = a
second((a, b))  = b
frame :: K      = frame pushed onto K
[]              = empty list
E[x ↦ r]        = shad(E, {x ↦ Bound(r)})
~~~

## 3. Helper functions

### Install and close

~~~text
install(S: Store, q: Cursor) → Cursor

install(S, (ref r, E)) = install(S, S[r])
install(S, (t, E))     = (t, E)                   if t is a raw tree


close(S: Store, q: Cursor) → (Reference, Store)

close(S, (ref r, E)) = (r, S)
close(S, (t, E))     = (r, S extended with r ↦ (t, E))
                                                  if t is raw and r is fresh
~~~

### Read names and follow links

~~~text
lookup(E: Environment, x: Name) → LookupResult

lookup(E, x) = E[x]         if x has an entry
lookup(E, x) = Hole         otherwise


identifierName(S: Store, q: Cursor) → Name or no match

1. Install q.
2. If the tree is a fork, inspect its two fields in that environment.
3. If the head is .id and the payload is a UTF-8 fruit, return its bytes.
4. Otherwise return no match.


follow(S: Store, q: Cursor) → Cursor

Let (t, E) = install(S, q).
If identifierName(S, (t, E)) gives x and lookup(E, x) gives Bound(r),
    follow(S, q) = follow(S, (ref r, E)).
Otherwise,
    follow(S, q) = q.


inspect(S: Store, q: Cursor) → Cursor

inspect(S, q) = install(S, follow(S, q))
~~~

Reading a declaration uses **identifierName** to obtain its bytes. Reading an occurrence uses **lookup** on those bytes.

### Observe and project

~~~text
shape(S: Store, q: Cursor) → Shape

Inspect q and read the outer tree:
    leaf       → .leaf
    fruit      → .fruit
    fork       → .fork


parts(S: Store, q: Cursor) → (Cursor, Cursor)

If inspect(S, q) gives (fork(l, r), E),
    parts(S, q) = ((l, E), (r, E)).


project(S: Store, q: Cursor, side: left or right) → (Reference, Store)

project(S, q, left)  = close(S, first(parts(S, q)))
project(S, q, right) = close(S, second(parts(S, q)))
~~~

An identifier in state **Hole** or **Linked** exposes its identifier fork. Inspecting an application exposes its structure.

### Combine environments

~~~text
ext(E: Environment, D: Environment) → Environment

For each name x:
    take D[x] if D has x and lookup(E, x) is Hole or Linked
    otherwise take the entry from E


shad(E: Environment, D: Environment) → Environment

For each name x:
    take D[x] if D has x
    otherwise take the entry from E
~~~

### Decode v0 fields

These helpers read immediate v0 fields in context. The outer tag selects the form. Field reads preserve explicit closure references. An entered reserved form with invalid fields takes the abort rule.

| Function | Successful result | Required form |
| --- | --- | --- |
| **applicationFields(S, cursor)** | (callee cursor, operand cursor) | An outer $ with two ANF positions |
| **lambdaFields(S, cursor)** | (defining environment, positions, ordered rows) | A lambda with at least one position and one row. Each row has one valid pattern per position, and .fork requires a pair of names. |
| **binderFields(S, cursor)** | (clauses, body) | A binder with an ordered clause list and a body |
| **clauseFields(S, cursor)** | (declaration name, RHS cursor) | A clause with a valid declaration identifier and a right-hand side |

### Open a lambda

~~~text
openLambda(S: Store, f: Reference) → (OpenLambda, Store)

Case 1. f is already open.
    Return its stored record and S.

Case 2. f is a raw lambda closure.
    Read its defining environment, positions, and ordered rows.
    Form the case environment by extending an empty environment
        with the defining environment, then shadowing each declared
        name with Linked.
    Allocate one body closure per row in that case environment.
    Return the resulting open lambda with zero supplied arguments,
        and the store containing the new body closures.
~~~

A case row of an open lambda refers to its current body closure. A contextual subtree within a body keeps its own reference.

### Supply one argument

~~~text
argumentLinks(S: Store, position: Position, a: Reference)
    → (new links, Store)

One name (x):
    ({x ↦ Bound(a)}, S)

Two names (x, y), by shape(S, a):
    .leaf:  ({}, S)
    .fruit: ({x ↦ Bound(a)}, S)
    .fork:  let (l, S1) = project(S, a, left)
            let (r, S2) = project(S1, a, right)
            ({x ↦ Bound(l), y ↦ Bound(r)}, S2)


supply(S: Store, f: Reference, a: Reference) → (OpenLambda, Store)

1. Open or resume f. Let i be its next argument position.
2. Compute the argument links for position i.
3. Create a fresh version of every case body closure.
   Each new body keeps its tree and shadows its environment with the links.
4. Append a to the supplied arguments and return the updated record.


selectCase(S: Store, f: OpenLambda) → Reference or no match

A row matches when, at every position i, its pattern is .*
or equals the shape of the supplied argument at i.

Return the body reference of the first matching row in written order.
~~~

## 4. Transition rules

Each rule gives its **premises**, followed by the **state transition**. Entering a raw tree selects one of identifier, application, binder, lambda, or ordinary data. Stores only gain fresh records. The symbol ε labels a pure step.

### Enter a closure

**Premise.** `S[r] = (t, captured)`.

~~~text
Enter(ref r), E, S, K
--- : ε
Enter(t), captured, S, K
~~~

### Enter ordinary data

**Premises.** The current raw tree is ordinary data or a lambda value. `close(S, (t, E)) = (r, S1)`.

~~~text
Enter(t), E, S, K
--- : ε
Return(r), second(S1[r]), S1, K
~~~

### Enter an identifier

**Premises.** The current raw tree is an identifier. `follow(S, (t, E)) = q` ends at a value or a hole. `close(S, q) = (r, S1)`.

~~~text
Enter(t), E, S, K
--- : ε
Return(r), second(S1[r]), S1, K
~~~

If following ends at **Linked**, take the abort rule. An application-shaped value reached by following a link is returned.

### Enter an application

**Premises.** The program counter selects the outer $. `applicationFields(S, (t, E)) = (callee, operand)`. `close(S, operand) = (a, S1)`.

~~~text
Enter(t), E, S, K
--- : ε
ReadCallee(callee), E, S1, Apply(a) :: K
~~~

### Read the callee

**Premises.** `follow(S, callee) = q` leads to a lambda value. `close(S, q) = (f, S1)`.

~~~text
ReadCallee(callee), E, S, Apply(a) :: K
--- : ε
Return(f), second(S1[f]), S1, Apply(a) :: K
~~~

### Return a partial application

**Premises.** `supply(S, f, a) = (updated, S0)` leaves positions to fill. Allocate `updated` at fresh reference `p` in store `S1`.

~~~text
Return(f), E, S, Apply(a) :: K
--- : ε
Return(p), second(S1[p]), S1, K
~~~

### Enter the selected case

**Premises.** `supply(S, f, a) = (updated, S1)` fills the last position. `selectCase(S1, updated) = r`. `S1[r] = (body, caseEnvironment)`.

~~~text
Return(f), E, S, Apply(a) :: K
--- : ε
Enter(body), caseEnvironment, S1, K
~~~

### Enter a binder

**Premise.** `binderFields(S, (t, E)) = (clauses, body)`.

~~~text
Enter(t), E, S, K
--- : ε
Next(clauses, body), E, S, K
~~~

### Enter the next right-hand side

**Premise.** `clauseFields(S, (clause, E)) = (x, (rhs, rhsEnvironment))`.

~~~text
Next(clause :: rest, body), E, S, K
--- : ε
Enter(rhs), rhsEnvironment, S, Bind(x, rest, body, E) :: K
~~~

### Install the binding

~~~text
Return(r), E, S, Bind(x, rest, body, prefix) :: K
--- : ε
Next(rest, body), prefix[x ↦ r], S, K
~~~

### Enter the binder body

~~~text
Next([], body), E, S, K
--- : ε
Enter(body), E, S, K
~~~

Inspection of an unentered binder uses its defining environment. During execution, each Bind frame keeps its prefix, and the final Next enters the body in the completed environment.

### Abort

**Premise.** It is an error if execution reaches a malformed reserved form, an inapplicable callee, a linked identifier awaiting a value, or a saturated lambda with no matching case.

~~~text
C, E, S, K
--- : ε
Abort, E, S, []
~~~

## 5. Terminal states and effects

| State | Outcome |
| --- | --- |
| Return(r), E, S, [] | Return contextual value r |
| Abort, E, S, [] | Abort the execution |

The effect trace is the sequence of nonempty transition labels in order.
