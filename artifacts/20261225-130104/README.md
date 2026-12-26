# Link the parameter at introduction

The user expects `.arg` in the [intervening binder example](../20261225-125510/README.md) with deferred allocation and ordinary propagation into lambda trees. The proposal gives the parameter its place in binding order when the machine introduces the lambda. Application supplies its value in that place. A later binding may fill other holes.

```vf
=[p, [x]]                       # Saved parameter and binder clause
=[c, ~(y, .free)]               # Independent binder clause
=[f, [.lambda, [~], p, ~(x, y)]] # Link x in the body. Leave y open.
[.binder, [~], p,               # Supply x = ~
    [.binder, [~], c,           # Supply y = .free
        =[g, f]                 # Both bindings propagate
        g(.arg)]]               # Observe ~(.arg, .free)
```

The [probe](link.py) takes introduction to mean evaluating the lambda as the right-hand side for `f`. It records the resolved parameter identity and the position in the environment where the link belongs. It builds the call environment only at application. Reading `f` for `g` preserves the original link. The same reader carries bindings into ordinary forks and lambda syntax.

| Order | Link at introduction | Link only at call |
|---|---|---|
| Introduce f, then bind x | `~(.arg, .free)` | `~(~, .free)` |
| Bind x, then introduce f | `~(~, .free)` | `~(~, .free)` |

Run `python3 -B link.py`. The probe also checks the single occurrence `x` and repeats the cases with `.other`. It uses the unary experiment's lowered terms, one supplied parameter, an inline body and an environment extended along a single path. It leaves the treatment of unevaluated syntax, separately saved body fragments and extraction open.
