# Extracting a function through triage

**Scope of the result.** The [checkpoint](../20261225-121949/cesk.py#L155-L166) skips a whole marked block on return. With only reservations filtered, the deferred run also carries `E3`, so both runs return `.a`. This example distinguishes the two initialization strategies only under the extra skip rule.

## Execution trace

```vf
                                    # Initialized                       Deferred
=[h, ?(\(a) ~, \(l, r) l, \(b) ~)]  # Bind h to the triage.             Same.
=[p, ~(x, .a)]                      # Save the pair in E1. x is free.   Same.
[.binder, [~], p,                   # E3 binds that x to .a.            Same.
    =[f, \(u) p]                    # Reserve u. Save F0 in E3.         Save the syntax in E3.
    =[g, h([f])]                    # Fork branch returns F0 intact.    Fork branch marks the closure in E7.
    =[q, g(~)]                      # Bind u to ~. Carry x = .a.        Bind u to ~. Skip marked E3.
    h(q)]                           # Left child resolves to .a.        Left child is the hole x.
```

The pair stored in `p` stays `~(x, .a)` in both runs. The difference is which bindings reach `q` when `g(~)` returns that pair.

| Step | Initialized | Deferred |
|---|---|---|
| 10 · Extract `f` from `[f]` | `g` receives the prepared lambda `F0` with definition environment `E3`. | Extraction adds the empty block `E7` above `E3`. |
| 12 · Look up `p` | `P=[E10,E3]` | `P=[E9,E7,E3*]` |
| 12 · Return the pair | Carry `E3` and `E10`. The pair sees `x = .a` and `u = ~`. | Crossing `E7` marks `E3`. Carry only `E9`, which binds `u = ~`. |
| 13 · Select the left child | **`.a`** | **`x` (hole)** |

`P` lists pending environment blocks. The star marks a block skipped when returning the pair. Environment numbers match the [lowered-term probe](triage.py) within each run.
