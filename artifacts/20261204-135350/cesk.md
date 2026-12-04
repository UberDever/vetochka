# v0 CESK

Presentation follows [Matt Might’s CESK machine](https://matt.might.net/articles/cesk-machines/).

## State space

~~~text
Name    = UTF8
Tree    = Leaf | Fruit(bytes) | Fork(Tree, Tree) | Ref(Address)
Slot    = Linked | Bound(Address)
Env     = Name ⇀ Slot
Cursor  = (Tree, Env)
Field   = Relative(Tree) | Captured(Cursor)
Store   = Address ⇀ (Tree or OpenLambda, Env)

Control = Enter(Tree)
        | ReadCallee(Cursor)
        | Next(Clauses, Tree)
        | Return(Address)
        | Abort

Frame   = Apply(operand: Address)
        | Bind(name: Name, rest: Clauses, body: Tree, prefix: Env)

State   = (Control, Env, Store, List(Frame))
Step    = (Effect, State)
Effect  = ε | event
~~~

~~~text
Position   = One(Name) | Two(Name, Name)
Pattern    = .* | .leaf | .fruit | .fork
Case       = (patterns: List(Pattern), row: Address, body: Address)
OpenLambda = (definition: Env, header: Address, parameters: List(Position),
              cases: List(Case), arguments: List(Address))
~~~

A failed **require**, a match with no case, and **undefined** all make the current helper undefined. Calls propagate undefined unless matched explicitly. **step** maps it to terminal abort.

## Reading a contextual tree

### Closures and environments

~~~text
install(S, (Ref(r), _)) = install(S, S[r])
install(S, (t, E))      = (t, E)                  when t is raw

close(S, (Ref(r), _))   = (r, S)
close(S, (t, E))        = allocate(S, (t, E))     when t is raw

allocate(S, record)    = (r, S + {r ↦ record})    where r is fresh

env(S, r)              = second(S[r])

lookup(E, x)           = E[x]                    when x ∈ keys(E)
lookup(E, x)           = Hole                    otherwise

ext(E, D)[x]           = D[x]                    when x ∈ keys(D)
                                                       and lookup(E, x) ∈ {Hole, Linked}
ext(E, D)[x]           = lookup(E, x)            otherwise

shad(E, D)[x]          = D[x]                    when x ∈ keys(D)
shad(E, D)[x]          = lookup(E, x)            otherwise

positionNames(Declare(x))    = [x]
positionNames(Declare(x, y)) = [x, y]
~~~

Each environment equation describes a fresh map. A result of **Hole** in a map equation means the key is absent.

### Names, links, and shape

~~~text
identifierName(S, q) =
  match install(S, q):
    (Fork(tag, payload), E):
      match inspect(S, (tag, E)):
        (Fruit(".id"), _):
          match inspect(S, (payload, E)):
            (Fruit(x), _) when x ∈ UTF8 → x
            _                            → NoName
        _ → NoName
    _ → NoName

follow(S, q) =
  let (t, E) = install(S, q)
  match identifierName(S, (t, E)):
    x: Name when lookup(E, x) = Bound(r)  → follow(S, (Ref(r), E))
    _                                     → q

inspect(S, q) = install(S, follow(S, q))

shape(S, q) =
  match inspect(S, q):
    (Leaf, _)        → .leaf
    (Fruit(_), _)    → .fruit
    (Fork(_, _), _)  → .fork
    (OpenLambda, _)  → .fork

parts(S, q) =
  match inspect(S, q):
    (Fork(l, r), E)  → ((l, E), (r, E))
    (F: OpenLambda, E) → parts(S, (lambdaView(F), E))
    _               → undefined

project(S, q, left)  = close(S, first(parts(S, q)))
project(S, q, right) = close(S, second(parts(S, q)))
~~~

An unsupplied identifier remains a fork under **inspect**. **Follow** returns the final cursor with its closure boundary intact.

### Read tree fields

~~~text
first((x, y))  = x
second((x, y)) = y

listFields(S, q) =
  match inspect(S, q):
    (Leaf, _)       → []
    (Fork(h, t), E) → (h, E) :: listFields(S, (t, E))
    _                → undefined

tagOf(S, q) =
  match install(S, q):
    (F: OpenLambda, _) → :lambda
    (Fork(h, _), E):
      match inspect(S, (h, E)):
        (Fruit(".id"), _) → .id
        (Fork(k, _), H):
          match inspect(S, (k, H)):
            (Fruit(tag), _) → tag
            _                → DataTag
        _                 → DataTag
    _                     → DataTag

fields(S, q) =
  match install(S, q):
    (Fork(_, tail), E) → listFields(S, (tail, E))
    _                  → undefined

applicationFields(S, q) =
  require tagOf(S, q) = $
  let [callee, operand] = fields(S, q)
  require anfAtom(S, callee) and anfAtom(S, operand)
  (callee, operand)

anfAtom(S, (Ref(_), _)) = true
anfAtom(S, (t, E))       = tagOf(S, (t, E)) ∉ {$, :binder}
    when t is raw

resume(Relative(t), E) = (t, E)
resume(Captured(q), E) = q

defer(q, true)       = Captured(q)
defer((t, _), false) = Relative(t)

inspectField(S, field, E) =
  let q = follow(S, resume(field, E))
  let fixed = field is Captured or first(q) is Ref
  (install(S, q), fixed)

nextField(S, field, E) =
  match inspectField(S, field, E):
    ((Leaf, _), _)          → End
    ((Fork(h, t), D), fixed) → More(defer((h, D), fixed), defer((t, D), fixed))
    _                       → undefined

deferredList(S, field, E) =
  match nextField(S, field, E):
    End              → []
    More(head, tail) → head :: deferredList(S, tail, E)

binderFields(S, q) =
  require tagOf(S, q) = :binder
  let (Fork(_, tail), E) = install(S, q)
  let [clauses, body] = deferredList(S, Relative(tail), E)
  (clauses, body)

clauseFields(S, clause, prefix) =
  let (declaration, rhs) = parts(S, resume(clause, prefix))
  let x = identifierName(S, declaration)
  require x is a Name
  (x, rhs)
~~~

### Read lambda fields

~~~text
lambdaFields(S, q) =
  require tagOf(S, q) = :lambda
  let (Fork(_, tail), E) = install(S, q)
  let [private, header, ...rows] = deferredList(S, Relative(tail), E)
  require inspect(S, resume(private, E)) has tree Leaf
  let headerCursor = resume(header, E)
  let positions = map(namesOfPosition(S), listFields(S, headerCursor))
  require positions is nonempty and rows is nonempty
  (headerCursor, positions, map(decodeRow(S, E, positions), rows))

namesOfPosition(S, position) =
  match map(identifierName(S), listFields(S, position)):
    [x]     when x is a Name        → Declare(x)
    [x, y]  when x and y are Names  → Declare(x, y)
    _                               → undefined

readPattern(S, q) =
  match inspect(S, q):
    (Fruit(p), _) when p ∈ {.*, .leaf, .fruit, .fork} → p
    _                                                → undefined

decodeRow(S, E, positions, row) =
  let ((Fork(shapes, body), D), fixed) = inspectField(S, row, E)
  let shapeRow = (shapes, D)
  let patterns = map(readPattern(S), listFields(S, shapeRow))
  require length(patterns) = length(positions)
  require ∀i. patterns[i] = .fork ⇒ length(positionNames(positions[i])) = 2
  (patterns, shapeRow, defer((body, D), fixed))
~~~

## Application

### Open and update

~~~text
openLambda(S, f) =
  match S[f]:
    (L: OpenLambda, _) → (L, S)
    (raw, E):
      let (header, positions, rows) = lambdaFields(S, (raw, E))
      let (h, S1) = close(S, header)
      let links = {x ↦ Linked | p ∈ positions, x ∈ positionNames(p)}
      let bodyEnv = shad(ext({}, E), links)
      let (cases, S2) = mapStore(S1, prepareCase(bodyEnv), rows)
      (OpenLambda(E, h, positions, cases, []), S2)

preserve(S, Relative(t)) = (t, S)
preserve(S, Captured(q)) =
  let (r, S1) = close(S, q)
  (Ref(r), S1)

prepareCase(bodyEnv)(S, (patterns, row, body)) =
  let (rowRef, S1) = close(S, row)
  let (t, S2) = preserve(S1, body)
  let (bodyRef, S3) = allocate(S2, (t, bodyEnv))
  ((patterns, rowRef, bodyRef), S3)

linksFor(S, Declare(x), a) = ({x ↦ Bound(a)}, S)

linksFor(S, Declare(x, y), a) =
  let q = (Ref(a), env(S, a))
  match shape(S, q):
    .leaf  → ({}, S)
    .fruit → ({x ↦ Bound(a)}, S)
    .fork  →
      let (l, S1) = project(S, q, left)
      let (r, S2) = project(S1, q, right)
      ({x ↦ Bound(l), y ↦ Bound(r)}, S2)

extendCase(links)(S, (patterns, row, r)) =
  let (body, E) = S[r]
  let (r1, S1) = allocate(S, (body, shad(E, links)))
  ((patterns, row, r1), S1)

supply(S, f, a) =
  let (OpenLambda(E, h, positions, cases, args), S1) = openLambda(S, f)
  require length(args) < length(positions)
  let position = positions[length(args)]
  let (links, S2) = linksFor(S1, position, a)
  let (updated, S3) = mapStore(S2, extendCase(links), cases)
  (OpenLambda(E, h, positions, updated, args ++ [a]), S3)

mapStore(S, f, []) = ([], S)
mapStore(S, f, x :: rest) =
  let (y, S1) = f(S, x)
  let (ys, S2) = mapStore(S1, f, rest)
  (y :: ys, S2)
~~~

### Observe the open lambda

~~~text
lambdaView(OpenLambda(_, header, _, cases, args)) =
  [[Fruit(":lambda")], privateView(length(args)), Ref(header),
   ...[Fork(Ref(row), Ref(body)) for (_, row, body) in cases]]
~~~

Notation parameter: **privateView : Count → Tree**. The private byte encoding belongs to the v0 record format.

### Select the case

~~~text
matches(S, patterns, args) =
  ∀i. patterns[i] = .* or patterns[i] = shape(S, (Ref(args[i]), env(S, args[i])))

selectCase(S, OpenLambda(_, _, positions, cases, args)) =
  require length(args) = length(positions)
  let matching = [body for (row, _, body) in cases where matches(S, row, args)]
  require matching is nonempty
  first(matching)
~~~

## Injection and machine step

### Initial and final states

~~~text
inject(S, q) =
  let (t, E) = install(S, q)
  require tagOf(S, (t, E)) = $
  (Enter(t), E, S, [])

final((Return(r), E, S, [])) = Value(r, S)
final((Abort, E, S, []))     = Error
~~~

### Step

Final states have no successor. A failed requirement or an undefined helper in **stepCase** takes the abort step.

~~~text
step(C, E, S, K) =
  match final((C, E, S, K)):
    Value(_, _) or Error → NoStep
    undefined:
      match stepCase(C, E, S, K):
        undefined → (ε, (Abort, E, S, []))
        result    → result
~~~

~~~text
stepCase(Enter(Ref(r)), E, S, K) =
  let (t, captured) = S[r]
  (ε, (Enter(t), captured, S, K))

stepCase(Enter(t), E, S, K) =
  match tagOf(S, (t, E)):
    .id:
      require identifierName(S, (t, E)) is a Name
      let q = follow(S, (t, E))
      let (u, U) = install(S, q)
      match identifierName(S, (u, U)):
        x: Name when lookup(U, x) = Linked → undefined
        _ →
          let (r, S1) = close(S, q)
          (ε, (Return(r), env(S1, r), S1, K))

    $:
      let (callee, operand) = applicationFields(S, (t, E))
      let (a, S1) = close(S, operand)
      (ε, (ReadCallee(callee), E, S1, Apply(a) :: K))

    :binder:
      let (clauses, body) = binderFields(S, (t, E))
      (ε, (Next(clauses, body), E, S, K))

    _:
      let (r, S1) = close(S, (t, E))
      (ε, (Return(r), env(S1, r), S1, K))

stepCase(ReadCallee(q), E, S, Apply(a) :: K) =
  let callee = follow(S, q)
  require tagOf(S, callee) = :lambda
  let (f, S1) = close(S, callee)
  (ε, (Return(f), env(S1, f), S1, Apply(a) :: K))

stepCase(Return(r), E, S, frame :: K) =
  applyKont(frame, r, S, K)

stepCase(Next(clauses, body), E, S, K) =
  match nextField(S, clauses, E):
    End:
      let (t, bodyEnv) = resume(body, E)
      (ε, (Enter(t), bodyEnv, S, K))
    More(clause, rest):
      let (x, (rhs, rhsEnv)) = clauseFields(S, clause, E)
      (ε, (Enter(rhs), rhsEnv, S, Bind(x, rest, body, E) :: K))
~~~

### Apply a continuation

~~~text
applyKont(Apply(a), f, S, K) =
  let (updated, S1) = supply(S, f, a)
  match updated:
    OpenLambda(E, _, positions, _, args) when length(args) < length(positions):
      let (p, S2) = allocate(S1, (updated, E))
      (ε, (Return(p), E, S2, K))

    OpenLambda(_, _, positions, _, args) when length(args) = length(positions):
      let r = selectCase(S1, updated)
      let (body, caseEnv) = S1[r]
      (ε, (Enter(body), caseEnv, S1, K))

applyKont(Bind(x, rest, body, prefix), r, S, K) =
  let E = shad(prefix, {x ↦ Bound(r)})
  (ε, (Next(rest, body), E, S, K))
~~~

A return through an identifier carries the contextual value even when its tree is an application. A binder continuation stores that result and runs the next clause in its saved prefix extended with the binding. Passive inspection of a binder uses the context already installed at its fields.

### Effects

~~~text
effectTrace([(η1, s1), ..., (ηn, sn)]) =
  [ηi | i in 1..n and ηi ≠ ε]
~~~
