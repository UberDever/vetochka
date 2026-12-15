# Can we make v0 environments smaller?

**Keep three answers to lookup. Store no state on the identifier.** One private slot format suffices for both declaration and binding. A binding can exist as data before its body exists.

The [current machine](../20261215-124553/machine.md) uses Uniform. The comparisons below use the [earlier machine](../20261215-102046/machine.md) as the baseline. In these v0 trees, repeated `x` means the *same issued identity* `ix`. Spelling alone never links two occurrences.

## Run Uniform

```sh
python3 -B check.py --uniform '[.binder,~[f,[.lambda,[p],~[.*,[.binder,~[y,.b],p]]]],[.$,f,~[y,.z]]]'
# ~[.b, .z]
```

In [step 8](../20261215-124553/machine.md#inside-step-8), lookup finds `p` in `E3`. Only the block from `E4` remains pending. Popping it attaches `y` to the pair's saved environment. The original pair still reads `~[y,.z]`.

The [reader](layers.py) reuses the parent path as a stack of block references with an extraction flag. Each read restores its starting depth, even on abort. Each store keeps enough space for its deepest read so far. The stack is independent of `K`.

## What can a program tell apart?

| Visible slot for `ix` | v0 tree | Result |
|---|---|---|
| None | `x` | Return the hole `x` |
| `[ix]` | `[.$,[.lambda,~[l,x],~[.leaf,x]],~]` | Abort on reading `x` |
| `[ix,V]` | `[.$,[.lambda,[x],~[.*,x]],~]` | Return `~` |

The split matches a leaf but receives no children. The whole parameter receives that very leaf. A missing target must therefore be distinct from every v0 value, including `~`. The length of the slot already tells us which we have.

A lookup can return just **no slot** or **a slot reference**. Reading the slot still has to distinguish those last two rows. A private sentinel works too, provided shape inspection sees the missing identifier as a fork, extraction exposes the original hole, and only reading it as a value aborts.

There is no mandatory sequence of changes to `x`. A binder can supply a value immediately. A prepared case can reserve `ix`. Two calls can supply different values while the original case stays untouched.

## Where the five entries went

[Compact implementation](layers.py) for environments produced by the unary machine from an empty environment and imports.

```text
environment    ~ | ~[parent_env,block]
block          [.call,slot,...] | [.local,slot,...] | ~
slot           [ix] | [ix,V]
```

| Old entry | Representation and rule |
|---|---|
| `.extend` | Follow the parent environment directly. Lookup never needs the parent's tree. An older link or value wins. |
| `.shadow` | No unary transition emits it. With an arbitrary parent supplying `.a` followed by a local `.b`, shadow gives `.b` and extend gives `.a`. |
| `.declare`, `.bind` | One slot per key in a block. A call replaces the prepared block in a fresh environment. An unsupplied child keeps `[ix]`. |
| `.extract` | `~[E,~]` is a lazy view. Preserve bindings, project their closures when read and let missing targets become holes. |

**Order matters.** Start with `[ix]`. Add a later `[ix,V]`, then extract. The first slot wins and becomes a hole. Extract first, add `[ix,V]` and extract again. Now the result is `V`. A single flag on the final environment loses which happened first.

### Why keep the call and binder apart?

```text
[.binder,~[p,~[y,.z]],[.$,[.lambda,[y],~[.*,p]],.b]]    # ~[.b,.z]
[.binder,~[p,~[y,.z]],[.binder,~[y,.b],p]]              # ~[y,.z]
```

Both save the same pair first. Both can look up `y` as `.b` when reading `p`. Only a call carries its new slots into the children of the previously saved pair. Replace the pair by just `y` and **both** return `.b`.

The [old reader](../20261213-175805/cesk.py#L228-L238) recognizes a call by the leading `.declare` in a saved list tail. That is a second job for a declaration. Removing it exposes a language choice.

* **Compact** preserves the distinction. Follow a binding at its own site. Retry a hole in later blocks, starting with the one immediately after the binding. On a returned fork carry the remaining call blocks, except across extraction or into a lambda tree. A supplied binder clause also takes local bindings.
* **Uniform** omits both tags. Every nonempty block acts like a call. Both programs return `~[.b,.z]`. This changes v0 behavior.
* **Late** keeps the two tags but delays slot allocation until the selected call. Evaluation still validates the header and patterns. A debugger inspecting a fresh private case sees a hole. Extracting the body gives a hole on either machine. This requires private case lookup before a call to be unobservable.

## Can a binding precede its body?

Yes. In current v0, build `~[x,.a]` first. [Reuse that clause](examples/clause.v0) as `b` in `[.binder,b,x]` and `[.binder,b,~[x,.b]]`. The results are `.a` and `~[.a,.b]`. Creating `b` leaves `x` alone everywhere else.

A clause runs its right-hand side on **each** use. With `[.$,[.intrinsic,.unique],{k}]` the two results have distinct identities. Bind that result once and store it in the clause to share it. A [lambda used as an environment](examples/function.v0) can fill holes in returned data but leaves a supplied lambda tree at its own site.

### An optional first-class operation

The [separate probe](under.py) accepts ordinary lists of pairs. It exposes no private machine environment. Here `u` names `[.intrinsic,.under]` and `e` was saved as `[~[x,.a]]`.

```text
x                                         # x
[.$,u,~[e,x]]                             # .a
[.$,u,~[e,[.$,[.lambda,[p],~[.*,p]],x]]]  # .a
x                                         # x
```

[Run both uses with a fresh identity](examples/under.v0). Resolve each key at the pair's site. Reject duplicate keys. Close each operand there without executing it. Select the body once with one call block filling its holes. Existing links and bindings win. An application reached through a binding remains data.

**Building the list and installing it are separate.** Install `e` before evaluating `[.lambda,[x],~[.*,x]]` and its declaration reads `.a`. That aborts. Evaluate the lambda first, save it as `f`, then select `[.$,f,.b]` under `e`. The result is `.b`. Saving a binding requires no fourth identifier state.

### Disjoint keys still interact

[Save both lists](examples/compose.v0) before installing either. Let `e` hold `[~[x,y]]` and `f` hold `[~[y,.b]]`.

```text
[.$,u,~[e,[.$,u,~[f,x]]]]           # .b
[.$,u,~[f,[.$,u,~[e,x]]]]           # y
[.$,u,~[[~[x,y],~[y,.b]],x]]        # y
```

Only the first puts the `y` binding *after* the binding that supplies `x`. A block cannot capture its own operands. Flattening to a map of keys and original operands loses this boundary.

## Related calculi

* [λcapenv, reduction rules](https://github.com/nisizaki/lambda-capenv-public/blob/71ade5f75605bb7ab358049ecbab052469811bff/isabelle/Reduction.thy) separates constructing an extension from running a term in it. The rule `x ∘ ((M/x)·N) → M` is the direct analogue. Lookup in the empty environment gets stuck. The [PCF environment machine](https://github.com/nisizaki/pcf-env-interpreter-public/blob/5ec86becf599a5f4ab61007d8075e59995bd1ee7/src/machine.ml) runs `M @ E` in `E` alone. v0 preserves the original site and fills holes.
* [Ancona, Giannini & Zucca, Incremental Rebinding with Name Polymorphism](https://doi.org/10.1016/j.entcs.2016.03.003) treats rebindings as values that can themselves mention free variables. That makes it a close comparison for the two lists above. v0 uses issued identities as keys.
* [Tan & Oliveira, A Case for First-Class Environments](https://doi.org/10.1145/3689800) gives a small-step semantics and abstract machine for first-class environments. Making environments available to programs is independent of how the machine stores a missing argument.

## Checks and cost

```sh
python3 -B check.py
python3 -B check.py --expr "$(cat examples/under.v0)"
python3 -B check.py --full
```

Run here with Python 3.10+, `patch` and a C compiler. [The runner](check.py) applies the [paired parameter patch](../20261215-025624/paired.patch) and the [experiment](machine.patch) in temporary copies. Only the extra copy for `.under` receives [its patch](under.patch).

| Variant | Nine steps, total packed bytes | Packed bytes allocated during the nine steps | Factorial and Fibonacci, total ordinary cells |
|---|---:|---:|---:|
| Original | 485 | 252 | 9,732 |
| Compact | 422 | 189 | 8,019 |
| Late | 398 | 165 | 7,808 |
| Uniform | 389 | 156 | 7,406 |

All variants followed the same [nine steps](../20261215-102046/machine.md#5-execution-trace), installed the corresponding environments and returned `~[.a,.b]`. The recursive client took 1,879 steps with maximum stack depth eight. Totals include loading and cumulative allocations, excluding reserved space and Python overhead. Peak live memory and CPU time remain unmeasured.

* [Targeted checks](probes.py) use both ordinary and packed cells. Negative controls discard missing slots, projection or propagation into pairs. Each changes an answer.
* [Differential checks](compare.py) compare lookup category, reading, inspection and clause insertion for two identities across nine operations. Compact matched the original for all 66,430 histories of length zero through five. Uniform differed on 4,620. The quick run stops at four. These are bounded checks of materialized layers, including collisions that source programs may never generate.
* With `--full` each of the four machines passed 11 unary tests, 2,475 triage inputs and 50 ported client tests. Those suites alone cannot settle the binder rule.
