import Std

/-! Executable case-lambda reference fragment. Run with Lean 4.19:
    lean RowClosures.lean
    The examples at the end use kernel reduction.

    This is the case-application transition, through entry to the selected body.
    Identifiers have synthetic tags and private keys; byte encoding and vf parsing
    are abstracted. Row environments are materialized by single-step rewriting.
    The input fragment uses a concrete header and a proper list of case slots, or
    builds these as tree data. Progress and supplied shapes occupy the private slot.
    This is a candidate representation. It exposes values at their row occurrences.
    Fuel bounds recursive inspection; exhaustion is distinct from invalid application.

    The mixedRows example fixes an explicit interpretation for simultaneous edits:
    a newly filled row joins its siblings under the common renamed declaration.
    Reconstruction in this model copies the public tree. Proving equivalence to a
    separate runtime with deferred environments would require a second semantics. -/
set_option maxRecDepth 8192
set_option maxHeartbeats 8000000

namespace Vetochka

structure Id where
  run : Nat
  serial : Nat
  prime : Nat := 0
  deriving BEq, DecidableEq, Repr, Inhabited

inductive Bytes where
  | text (s : String)
  | identity (i : Id)
  deriving BEq, DecidableEq, Repr, Inhabited

inductive Tree where
  | leaf
  | fruit (b : Bytes)
  | fork (left right : Tree)
  deriving BEq, DecidableEq, Repr, Inhabited

open Tree
def sym (s : String) := fruit (.text s)
def seq (xs : List Tree) : Tree := xs.foldr fork leaf
def hole (i : Id) := seq [seq [sym ".id"], fork (sym ".private") (fruit (.identity i))]
def asId : Tree → Option Id
  | .fork (.fork (.fruit (.text ".id")) .leaf)
      (.fork (.fork (.fruit (.text ".private")) (.fruit (.identity i))) .leaf) => some i
  | _ => none

def list? : Tree → Option (List Tree)
  | .leaf => some []
  | .fork h t => (list? t).map (h :: ·)
  | _ => none

def identifiers : Tree → List Id
  | .fruit (.identity i) => [i]
  | .fork l r => identifiers l ++ identifiers r
  | _ => []

abbrev Env := List (Id × Tree)
def lookup : Env → Id → Option Tree
  | [], _ => none
  | (key, value) :: tail, i => if key == i then some value else lookup tail i
def resolve (e : Env) (i : Id) : Tree := (lookup e i).getD (hole i)
-- Local bindings are first in the actual substitution used by assemble.
theorem installed_wins (localEnv extension : Env) (i : Id) (old : Tree)
    (h : lookup localEnv i = some old) : lookup (localEnv ++ extension) i = some old := by
  induction localEnv with
  | nil => simp [lookup] at h
  | cons p tail ih =>
    rcases p with ⟨k, v⟩
    by_cases same : (k == i) = true
    · simpa [lookup, same] using h
    · simp [lookup, same] at h ⊢
      exact ih h

theorem lookup_is_one_step (e : Env) (i : Id) (v : Tree)
    (h : lookup e i = some v) : resolve e i = v := by simp [resolve, h]

inductive Shape where
  | leaf | fork | fruit
  deriving BEq, DecidableEq, Repr
def shape : Tree → Shape
  | .leaf => .leaf
  | .fruit _ => .fruit
  | .fork _ _ => .fork
def shapeTag : Shape → Tree
  | .leaf => sym ".leaf"
  | .fork => sym ".fork"
  | .fruit => sym ".fruit"
def wildcard := sym ".*"
def history : List Shape → Tree
  | [] => leaf
  | ss => fork (sym ".private") (seq (ss.map shapeTag))
def history? : Tree → Option (List Tree)
  | .leaf => some []
  | .fork (.fruit (.text ".private")) t => do
    let ss ← list? t
    guard (ss.all fun s => [sym ".leaf", sym ".fork", sym ".fruit"].contains s)
    return ss
  | _ => none

abbrev Header := List (List Id)
def headerTree (h : Header) := seq (h.map fun slot => seq (slot.map hole))
def header? (t : Tree) : Option Header := do
  let groups ← list? t
  let h ← groups.mapM fun group => do
    let ns ← list? group
    guard (ns.length == 1 || ns.length == 2)
    ns.mapM asId
  guard (!h.isEmpty && h.flatten.eraseDups.length == h.flatten.length)
  return h

def fn (state hdr : Tree) (rows : List Tree) :=
  seq ([seq [sym ".lambda"], state, hdr] ++ rows)
def authored (h : Header) (rows : List Tree) := fn leaf (headerTree h) rows
def row (p : List Tree) (body : Tree) := fork (seq p) body
structure Form where
  state : Tree
  header : Header
  rows : List Tree
def form? (t : Tree) : Option Form := do
  let tag :: state :: hdr :: rows ← list? t | none
  guard (tag == seq [sym ".lambda"])
  return ⟨state, ← header? hdr, rows⟩
def row? (h : Header) (t : Tree) : Option (List Tree × Tree) := do
  let .fork pat body := t | none
  let ps ← list? pat
  guard (h.length == ps.length)
  guard ((h.zip ps).all fun (ns, p) =>
    [wildcard, sym ".leaf", sym ".fruit"].contains p || (ns.length == 2 && p == sym ".fork"))
  return (ps, body)

-- Scope is present only where both the header and that row exist.
-- Depth is explicit; exhausting it propagates failure, including in freshness analysis.
def freeIds : Nat → Tree → Option (List Id)
  | 0, _ => none
  | n+1, t => do
    if let some i := asId t then return [i]
    if let some f := form? t then
      let pieces ← f.rows.mapM fun r => do
        if let some (_, b) := row? f.header r then
          return (← freeIds n b).filter fun i => !f.header.flatten.contains i
        freeIds n r
      return pieces.flatten
    match t with
    | .fork a b => return (← freeIds n a) ++ (← freeIds n b)
    | _ => return []

def nextPrime (i : Id) (used : List Id) : Id :=
  let attempts := (List.range (used.length + 1)).map fun k => {i with prime := k+1}
  (attempts.find? fun j => !used.contains j).getD {i with prime := used.length + 2}

def usedBindings (n : Nat) (body : Tree) (e : Env) : Option Env := do
  let uses ← freeIds n body
  return e.filter fun p => uses.contains p.1

abbrev Plan := List (Id × Id)
def renamed (p : Plan) (i : Id) := ((p.find? (fun q => q.1 == i)).map Prod.snd).getD i
def renv (p : Plan) : Env := p.map fun (a,b) => (a, hole b)
def changeHeader (p : Plan) (h : Header) : Header := h.map (List.map (renamed p))

def plan (n : Nat) (keys : List Id) (whole : Tree) (entering : Env) (reserved : Env := []) : Option Plan := do
  let sets ← entering.mapM fun x => freeIds n x.2
  let used := identifiers whole ++ (entering ++ reserved).flatMap (fun x => x.1 :: identifiers x.2)
  let mut chosen : Plan := []
  for i in keys do
    if sets.flatten.contains i then
      chosen := (i, nextPrime i (used ++ chosen.map Prod.snd)) :: chosen
  return chosen

-- Installing a row argument uses one substitution for every extant row.
-- Filling a missing row replaces that data slot directly.
def rewrite : Nat → Env → Tree → Option Tree
  | 0, _, _ => none
  | n+1, e, t => do
    if e.isEmpty then return t
    if let some i := asId t then return resolve e i
    if let some f := form? t then
      let inner := e.filter fun p => !f.header.flatten.contains p.1
      let active ← f.rows.mapM fun r => do
        if let some (_, b) := row? f.header r then usedBindings n b inner else pure []
      let p ← plan n f.header.flatten t active.flatten e
      let rs ← f.rows.mapM fun r => do
        if let some (ps, b) := row? f.header r then
          let b' ← rewrite n (renv p) b
          return row ps (← rewrite n inner b')
        let filled ← rewrite n e r
        if let some (ps, b) := row? f.header filled then
          -- A newly assembled row uses the same common declaration as its siblings.
          return row ps (← rewrite n (renv p) b)
        return filled
      return fn f.state (headerTree (changeHeader p f.header)) rs
    match t with
    | .fork a b => return fork (← rewrite n e a) (← rewrite n e b)
    | _ => return t

theorem rewrite_hole_once (n : Nat) (e : Env) (i : Id) :
    rewrite (n+1) e (hole i) = some (resolve e i) := by cases e <;> rfl

def bindSlot : List Id → Tree → Env
  | [i], v => [(i,v)]
  | [i,j], .fork a b => [(i,a), (j,b)]
  | [i,_], v@(.fruit _) => [(i,v)]
  | _, _ => []

def unset : List Id → Tree → List Id
  | [i,j], .fruit (.text ".leaf") => [i,j]
  | [_,j], .fruit (.text ".fruit") => [j]
  | _, _ => []

inductive Result where
  | partialApp (t : Tree)
  | entered (body : Tree)
  | invalid
  | exhausted
  deriving BEq, DecidableEq, Repr

-- An executable row closure is represented here by its materialized substitutions.
-- The header stores declarations; progress/shapes survive a fork split and rebuild.
def applyCase (fuel : Nat) (t arg : Tree) : Result := _root_.Id.run do
  let some f := form? t | return .invalid
  let some past := history? f.state | return .invalid
  let some rows := f.rows.mapM (row? f.header) | return .invalid
  if rows.isEmpty then return .invalid
  let some slot := f.header[past.length]? | return .invalid
  let supplied := bindSlot slot arg
  let some p := plan fuel f.header.flatten t supplied | return .exhausted
  let h := changeHeader p f.header
  let e := supplied.map fun (i,v) => (renamed p i,v)
  let updated := rows.mapM fun (ps,b) => do
    let b' ← rewrite fuel (renv p) b
    return (ps, ← rewrite fuel e b')
  let some rs := updated | return .exhausted
  let seen := past ++ [shapeTag (shape arg)]
  if seen.length < h.length then
    return .partialApp (fn (fork (sym ".private") (seq seen)) (headerTree h)
                             (rs.map fun (ps,b) => row ps b))
  let some (_, body) := rs.find? (fun (ps,_) =>
    (ps.zip seen).all fun (pat,s) => pat == wildcard || pat == s) | return .invalid
  let some uses := freeIds fuel body | return .exhausted
  if (h.zip seen).any (fun (ns,s) => (unset ns s).any uses.contains) then return .invalid
  return .entered body

-- Assemble row parts that already have local bindings. One plan spans all rows.
-- Each row's existing bindings take precedence for that row's own occurrences.
structure ClosedRow where
  pat : List Tree
  body : Tree
  env : Env
def assemble (fuel : Nat) (h : Header) (rs : List ClosedRow) : Option Tree := do
  let raw := authored h (rs.map fun r => row r.pat r.body)
  let active ← rs.mapM fun r => usedBindings fuel r.body r.env
  let p ← plan fuel h.flatten raw active.flatten (rs.flatMap ClosedRow.env)
  let rows ← rs.mapM fun r => do
    let replacements := r.env ++ renv p
    return row r.pat (← rewrite fuel replacements r.body)
  return authored (changeHeader p h) rows

def rebuild : Tree → Tree
  | .fork a b => fork a b
  | t => t

theorem fork_rebuild (a b : Tree) : rebuild (fork a b) = fork a b := rfl
theorem reconstruction_preserves_apply (fuel : Nat) (t arg : Tree) :
    applyCase fuel (rebuild t) arg = applyCase fuel t arg := by cases t <;> rfl

namespace Examples
def a : Id := ⟨0, 0, 0⟩
def x : Id := ⟨0, 1, 0⟩
def v : Id := ⟨0, 2, 0⟩
def right : Id := ⟨0, 3, 0⟩
def hdr : Id := ⟨0, 4, 0⟩
def arm : Id := ⟨0, 5, 0⟩
def oneCase (ids : List Id) (body : Tree) :=
  authored (ids.map fun i => [i]) [row (ids.map fun _ => wildcard) body]

def result? : Result → Option Tree
  | .entered t | .partialApp t => some t
  | _ => none
def runTwo (f u w : Tree) (copy : Bool) : Option Tree := do
  let .partialApp g := applyCase 48 f u | none
  result? (applyCase 48 (if copy then rebuild g else g) w)

-- Extract the identifier by reading the actual public header.
def reflectAt (t : Tree) (slot : Nat) : Option Tree := do
  let f ← form? t
  let ns ← f.header[slot]?
  return hole (← ns[0]?)

-- keep = \[v] \[a] v. Pass the inner declaration back as data.
def keep := oneCase [v] (oneCase [a] (hole v))
def keepTrace : Option (Tree × Tree) := do
  let .entered seed := applyCase 48 keep leaf | none
  let id ← reflectAt seed 0
  let .entered g := applyCase 48 keep id | none
  let newDecl ← reflectAt g 0
  let .entered answer := applyCase 48 g (sym "p") | none
  return (newDecl, answer)
example : keepTrace = some (hole {a with prime := 1}, hole a) := by decide

-- A leaf leaves both split names unset. The selected case is the identity on x.
def byShape := authored [[a,right], [x]]
  [row [sym ".leaf", wildcard] (hole x),
   row [sym ".fork", wildcard] (fork (hole a) (hole right)),
   row [sym ".fruit", wildcard] (hole a)]
def identityTrace : Option Tree := do
  let id ← reflectAt byShape 0
  runTwo byShape leaf id false
example : identityTrace = some (hole a) := by decide
example : runTwo byShape (fork (sym "l") leaf) (sym "unused") true =
    some (fork (sym "l") leaf) := by decide
example : runTwo byShape (sym "fruit") leaf false = some (sym "fruit") := by decide
example : applyCase 48 (authored [[a,right]] [row [sym ".leaf"] (hole a)]) leaf =
    .invalid := by decide

-- The public partial keeps the header as holes and shows the supplied value at its use.
example : applyCase 48 (oneCase [x,a] (hole x)) (sym "saved") =
    .partialApp (fn (history [.fruit]) (headerTree [[x],[a]])
      [row [wildcard,wildcard] (sym "saved")]) := by decide

-- First-match wins even when both cases match.
example : applyCase 48 (authored [[a]] [row [wildcard] (sym "first"),
    row [sym ".leaf"] (sym "second")]) leaf = .entered (sym "first") := by decide

def pairFn := oneCase [x,a] (fork (hole x) (hole a))
example : runTwo pairFn (hole a) (sym "p") true =
    some (fork (hole a) (sym "p")) := by decide
example : runTwo (oneCase [x,a] (hole x)) (sym "saved") leaf true =
    some (sym "saved") := by decide

-- make = \[hdr, arm] [[{.lambda}], ~, hdr, arm].
-- The two builders differ only in which argument they receive first.
def builder (headerFirst : Bool) :=
  oneCase (if headerFirst then [hdr, arm] else [arm, hdr])
          (fn leaf (hole hdr) [hole arm])
def buildTrace (headerFirst copy : Bool) : Option Tree := do
  let h := headerTree [[a]]
  let r := row [wildcard] (fork (sym "r") (hole a))
  let lam ← runTwo (builder headerFirst) (if headerFirst then h else r)
                    (if headerFirst then r else h) copy
  let .entered answer := applyCase 48 lam (sym "1") | none
  return answer
example : ∀ first copy : Bool, buildTrace first copy = some (fork (sym "r") (sym "1")) := by
  intro first copy
  cases first <;> cases copy <;> decide

-- One row has installed v -> free a; a sibling uses the common declaration a.
-- Inspection shows a single primed declaration. Selection keeps the two meanings apart.
def closures := assemble 48 [[a]]
  [⟨[sym ".leaf"], fork (hole v) (hole a), [(v, hole a)]⟩,
   ⟨[wildcard], hole a, []⟩]
def closureTrace : Option (Tree × Tree × Tree) := do
  let f ← closures
  let decl ← reflectAt f 0
  let .entered left := applyCase 48 f leaf | none
  let .entered other := applyCase 48 f (sym "p") | none
  return (decl, left, other)
example : closureTrace = some (hole {a with prime := 1}, fork (hole a) leaf, sym "p") := by decide

-- A rename must also avoid an otherwise unused substitution key. That key would
-- become reachable if the first available-looking prime were chosen blindly.
def reservedPrime : Option (Tree × Tree) := do
  let a1 := {a with prime := 1}
  let source := oneCase [a] (fork (hole a) (hole v))
  let g ← rewrite 48 [(v, hole a), (a1, sym "unrelated")] source
  let decl ← reflectAt g 0
  let .entered answer := applyCase 48 g (sym "p") | none
  return (decl, answer)
example : reservedPrime = some (hole {a with prime := 2}, fork (sym "p") (hole a)) := by decide

-- Previously installed a wins over the argument for the header's a.
example : (assemble 48 [[a]] [⟨[wildcard], hole a, [(a, sym "old")]⟩]).map
    (fun f => applyCase 48 f (sym "new")) = some (.entered (sym "old")) := by decide

-- Fill a whole missing row while substituting a reflected a into an existing row.
-- That existing occurrence must keep the original a free. The incoming row declares
-- its use together with the common header and must follow the common rename.
def mixedRows : Option (Tree × Tree) := do
  let template := fn leaf (headerTree [[a]]) [row [sym ".leaf"] (hole v), hole arm]
  let g ← rewrite 48 [(v, hole a), (arm, row [wildcard] (hole a))] template
  let .entered old := applyCase 48 g leaf | none
  let .entered fresh := applyCase 48 g (sym "p") | none
  return (old, fresh)
example : mixedRows = some (hole a, sym "p") := by decide

end Examples

end Vetochka
