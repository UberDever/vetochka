# Extracting a function through triage

```vf
=[h, ?(\(a) ~, \(l, r) l, \(b) ~)]
=[p, ~(x, .a)]
[.binder, [~], p,
    =[f, \(u) p]
    =[g, h([f])]
    =[q, g(~)]
    h(q)]
```

The pair `p` doubles as the binder clause, so the binder supplies `.a` for exactly the identity in the pair. Both calls to `h` select its fork branch. The other branches are unused.

[Read the side-by-side execution trace](trace.md).

Run `python3 -B triage.py` here. The [probe](triage.py) builds the lowered term directly, adds explicit triage to the [unary experiment](../20261225-121949/replay.py) and rejects a direct call to a split lambda.

| How f is obtained | Call | Prepared | Deferred | Deferred, protect every lambda |
|---|---|---|---|---|
| Evaluate | Direct | .a | .a | .a |
| Evaluate | After extraction | .a | hole | .a |
| Return through identity | Direct | .a | .a | .a |
| Return through identity | After extraction | hole | hole | .a |

Under the December rules, extracting an initialized lambda preserves its environment. With deferred setup, extraction marks the saved closure. Returning `p` then skips the intervening binding of `x`. The final selector observes the hole.
