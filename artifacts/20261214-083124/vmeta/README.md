# A module pass in VF

[September’s picture](../../20260903-120000/picture.md) sketches a reflection
table (§II.6), a function-name pass (§II.10), a mandatory check (§II.12)
and generated accessors (§II.14). [November’s field-access direction](../../../devlog/log.md#L484)
adds path selection followed by a call. This experiment combines those ideas
under the [December identifier rules](../../../devlog/log.md#L591-L593).

Run from this directory with `python3 -B -m unittest -v`. The harness loads
the two VF functions as independent parse units in one CESK store and binds
them to `module` and `accessor` in each client. All passes run in VF.

```vf
=[k = unique({greet}),
  m = module[member[.public,k](\[x] ~[.hello,x])],
  fields = m[],
  greet = m[k],
  result = greet(.world)]
[fields, result]
```

The result is `[[{greet}], ~[.hello,.world]]`. [The full example](example.vf)
uses two modules, an invalid private call and an exported closure. Both direct
selection and the generated getter preserve the captured `.before` value.

* [module.vf](module.vf) reads the two application nodes in each declaration
  without running them. It collects exported spellings in source order and
  builds binder clauses from the keys and values. A leaf flag hides a member.
  A fruit flag exports it.
* The check uses a binder as a set. A previously seen key resolves to a leaf.
  An unseen identifier remains a fork. A repeated identity returns
  `[.duplicate, name]` before the module becomes callable. Rebuilding an
  identifier by triage preserves this collision. Two fresh keys spelled
  `{x}` select independently.
* [accessor.vf](accessor.vf) builds a lambda with a fresh receiver and a
  generated application. One getter can select the same path on different
  modules. A path such as `root[api,greet]` follows each selected module.
  Unknown keys return `[.missing, name]`.

## Limits

The pass expects well-shaped declarations and inspects positions. The
evaluator has no fruit comparison, so the pass cannot validate the spelling
of `member` or dispatch on literal `.greet`. It accepts issued keys and
reports `[.selector,.greet]` for that literal. Intermediate receivers must
be callable modules. The current ANF evaluator rejects `m[k](arg)` in
control position, so the client binds the result of `m[k]` first.
