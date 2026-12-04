# v0 closure-relation evaluator

The [v0 CESK draft](cesk.md) records the current application, triage, binder, and effect transition rules.

This experiment covers lambda application, case selection, and contextual tree data. It uses direct lowering and runtime links under (04.12.26, 1), (04.12.26, 3), and (04.12.26, 4). Each case has a body closure. One argument step updates the declaration links in all body closures, and saturation enters the first matching body. The operand retains the application-site relations. A focused hole returns as an identifier in its context, and a focused linked declaration with no argument aborts.

## Run

From the repository root:

```sh
python3 -B -m unittest discover -s artifacts/20261204-135350 -v
python3 -B artifacts/20261204-135350/evaluator.py --execute example.vf
```

For example, `example.vf` can contain `(\[x] x)(.data)`. Pass `--execute` to install the source expression at the program counter. Omit it to inspect the lowered tree. The API can retain a partial lambda or a contextual application result across separate calls to `execute`.

## Cases revisited

- The December execution trace runs with `a=5` supplied by the harness. A separate case gives the application site `a=7` and its outer scope `a=5`.
- The 22 November cases cover all three tree shapes, independent reuse of a partial application, two inspected positions, the first matching row, and malformed or unmatched rows.
- The runtime construction cases assemble a header and a case from contextual data. One case supplies the same UTF-8 bytes to both ends of a declaration link at runtime. Another opens a constructed lambda whose declaration masks an enclosing binding of the same name.
- Dot-symbol tests cover `.*`, `.data`, `.::`, the left-to-right postfix chain, multiline case rows, and continuation trivia.

The retained November [case-lambda experiment](../20261122-095953/case-lambdas/notes.md) also has binder and parser-issued identifier tests. This run uses the December rules and seeds ambient bindings in the harness. Application trees returned through identifier links remain contextual data. Binder execution and appliance-specific operator semantics are outside the experiment.

The raw construction examples use a singleton tag head, including `[[{:id}], {x}]`, `[[{$}], f, x]`, and `[[{:lambda}], ~, header, row, ...]`. Source symbols lower to fruits that include the dot. This representation lets the experiment use primitive trees in the construction tests while the unified syntax chapter's full lowering is still open.

## Follow-up audit

### Inspecting a case body crosses its closure boundary

Fork inspection enters the lambda in `C0`. Its case arm is visible in that context. Inspection that reaches the body must then install `C1`, just as execution does when it reaches the same occurrence. With `C0[y=.outer]` and a live body `C1[x=.first,y=y,ext=C0]{y}`, the body occurrence is linked through `C1`. The prototype projects the original body in `C0` instead, which exposes `.outer`. This is a prototype bug. Entering the linked `y` with `C1` installed aborts under (04.12.26, 6).

### Resolve a constructed identifier's payload in its context

The discussion writes a raw identifier as `~[.id,{name}]`. With both identifiers written explicitly, the constructed case row in the audit is `~[[.*],~[.id,~[.id,{name}]]]`. Reading the inner identifier in the builder's context yields the byte fruit `{name}`. This supplies the spelling for the outer identifier. Later, the outer occurrence follows its case link `name={hello}`. The prototype can defer the payload read into the case context and instead use `{hello}` as the spelling. The payload read and the outer occurrence need their respective contexts.

### Constructing an application returns it

The selected builder application returns the constructed application tree as its result. That is the expected end of that step. To obtain `.ok` from the constructed application, separately place the program counter on that application. The construction result itself behaves as intended.

### ANF self-call and link shortening

Each selected application in this example has a lambda or identifier as callee and a lambda or identifier as operand. The prefix shows the environment consulted or selected in each move. `>$` stays on the application being handled until the substitution enters the next body. Two consecutive lines may show the same active term when a lookup or body preparation changes the execution state.

<!-- anf-self-trace -->
```text
>0,  C0[]{\self.self $ self} >$ (\self.self $ self)                     # select the opening application
>0,  C0[]{\self.C1[self=self,ext=C0]{self $ self}} >$ (\self.self $ self) # prepare C1 with its declaration link
>0,  C0[]{\self.C1[self=self,ext=C0]{self $ self}} >$ C2[]{\self.self $ self} # close the operand lambda in the empty context
>C0, C1[self=C2,ext=C0]{self >$ self}                                  # bind C1.self to C2 and enter C1
>C2, C1[self=C2,ext=C0]{self >$ self}                                  # follow the left self to callee C2
>C2, C1[self=C2,ext=C0]{self >$ self}                                  # prepare C3[self=self,ext=C2]{self $ self}
>C4, C1[self=C2,ext=C0]{self >$ C4[ext=C1]{self}}                       # close the right self in C1
>C4, C3[self=C4,ext=C2]{self >$ self}                                  # bind C3.self to C4 and enter C3
>C4, C3[self=C4,ext=C2]{self >$ self}                                  # start the callee lookup at C3.self, which leads to C4
>C1, C3[self=C4,ext=C2]{self >$ self}                                  # C4 reads self through ext=C1
>C2, C3[self=C4,ext=C2]{self >$ self}                                  # C1.self leads to callee C2
>C2, C3[self=C4,ext=C2]{self >$ self}                                  # prepare C5[self=self,ext=C2]{self $ self}
>C6, C3[self=C4,ext=C2]{self >$ C6[ext=C3]{self}}                       # close the right self in C3
>C6, C5[self=C6,ext=C2]{self >$ self}                                  # bind C5.self to C6 and enter C5
>C6, C5[self=C6,ext=C2]{self >$ self}                                  # start the callee lookup at C5.self, which leads to C6
>C3, C5[self=C6,ext=C2]{self >$ self}                                  # C6 reads self through ext=C3
>C4, C5[self=C6,ext=C2]{self >$ self}                                  # C3.self leads to C4
>C1, C5[self=C6,ext=C2]{self >$ self}                                  # C4 reads self through ext=C1
>C2, C5[self=C6,ext=C2]{self >$ self}                                  # C1.self leads to callee C2
```
<!-- /anf-self-trace -->

After the first lookup of `(C3, self)` reaches `C2`, a shortcut keyed by that closure and identifier can record the contextual result `C2`. The later walk through `C6` can use that result as soon as it reaches `C3`. A shortcut over stable links can cut repeat lookup work while retaining the original relations for inspection. Reclaiming the older closures also requires removing their original indirection edges where the inspection contract allows it. A collector can reclaim closures after those edges are removed.

## Binder rules

A binder carries its clauses and body in its defining closure `C0`. Inspection installs the closure boundaries it crosses. Inspecting the unentered binder exposes its clauses and body in `C0`, with the usual boundary rule for contextual children. The binder contributes no declaration links during inspection. An occurrence of `a` sees the binding in `C0` if present and is a hole otherwise.

Entering a binder selects its first right-hand side at the program counter in `C0`. For clause `i`, the right-hand side runs in the prefix context `C_(i-1)`, and execution waits for its contextual result `V_i`. The declaration contributes a new binding only after that result returns. Create `C_i[x_i=V_i,ext=C_(i-1)]` by inheriting the prefix first and then installing the local binding. The next clause runs in `C_i`. Thus a right-hand side sees earlier clauses, including any earlier binding of its own spelling.

Selecting a right-hand side is explicit execution. If that computation returns an application closure, the binder stores it as the result, with its own context. An abort ends the binder at the current clause.

After the final clause, place the program counter on the body in `C_N`. For an empty clause list, `C_N` is `C0`. An intermediate prefix is execution state. The binder has no partially applied value. Any retained reference to the original binder still carries `C0`. A value created during a clause can retain that clause's prefix and carry it out through the body.

In `=[a = (\[x] x)(.ok), b = a] b`, the first clause runs the application and binds `a` to `.ok`. The second clause reads `a` in the resulting prefix. The body then reads `b` in the completed context.

In `=[a = .first, f = \[unused] ~[a,b], b = .last] f`, the lambda bound to `f` captures the prefix where `a` is bound and `b` is a hole. The binder returns the lambda, and a later call to it returns a contextual pair whose left child resolves to `.first` and whose right child remains a hole `b`.
