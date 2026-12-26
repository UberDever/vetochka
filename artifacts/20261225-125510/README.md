# Can an intervening binder capture a lambda parameter?

```vf
=[p, [x]]                   # Save ~(x, ~) while x is a hole.
=[f, [.lambda, [~], p, x]]  # Supply p as the parameter. Save f.
[.binder, [~], p,           # Bind that same x to ~.
    =[g, f]                 # Read f as a result.
    g(.arg)]                # .arg under either initialization strategy
```

The parameter comes from a saved pair. Both references to the free name `x` share one issued identity. An inline parameter would introduce a fresh identity. The binder reads the same pair as a declaration and a value.

[The reader](../20261225-121949/cesk.py#L155) excludes lambda trees when carrying pending blocks onto returned forks. Thus the later binding cannot reach the saved body through `=[g, f]`. Calling `f` directly reads it as a field, which also skips propagation.

| Order | Prepared | Deferred | Prepared, allow carry into lambda syntax | Deferred, allow carry into lambda syntax |
|---|---|---|---|---|
| Bind x before saving f | `~` | `~` | `~` | `~` |
| Bind x after saving f, call f | `.arg` | `.arg` | `.arg` | `.arg` |
| Bind x after saving f, read through g | `.arg` | `.arg` | `.arg` | `~` |

In the first row the header still resolves at the saved site of `p`. The body already sees the older binding when the lambda is created. That binding takes precedence over the call argument. In the last column of the last row, allowing carry extends the body's environment during the read of `f`, before application. Early preparation also protects that case because the checkpoint treats a prepared lambda separately from an ordinary fork.

Run `python3 -B capture.py` or add `--trace`. The [probe](capture.py) constructs lowered trees and tests both orders under reservation-only extraction. No split occurs. The result is specific to these paths and the saved-site lookup rules.
