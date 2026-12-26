# What does a lambda declaration outrank?

The time when triage accepts a branch and the precedence of its declarations are separate choices. Requiring initialized branches puts the responsibility on the caller. Accepting syntax and initializing it on triage introduction establishes links at that point. A binder can still have reached syntax passed around before introduction.

## Test

```vf
=[p, [x]]                       # Supply the parameter from its original site.
=[c, ~(x, .old)]                # Reuse the same issued identity.
[.binder, [~], c,
    =[f, [.lambda, [~], p, ~(x, .old)]]
    =[g, f]
    g(.arg)]
```

For the other order move the binding of f above the supplied binder. The intermediate binding of g reads f as a result, allowing pending bindings to propagate. No lambda exception is in force. Both columns give the observed left child. The literal right child always stays `.old`.

| Policy | Bind x before saving f | Bind x after saving f, before g |
|---|---|---|
| Link at introduction, preserve earlier bindings | `.old` | `.arg` |
| Link at call, preserve earlier bindings | `.old` | `.old` |
| Give the parameter priority in the body | `.arg` | `.arg` |

Under parameter priority, an occurrence of x and a literal `.old` can read alike before application and behave differently inside the call. Replacing a bound occurrence by its visible value could therefore change a program. An operand supplied as x still reads `.old` at its own site.

Run `python3 -B precedence.py` here. The [probe](precedence.py) uses the [introduction experiment](../20261225-130104/link.py) with supplied headers and flat bodies. It checks scalar, literal, pair and caller-operand variants for each ordering and policy. It isolates precedence after the parameter identity is known. It does not model triage dispatch, nested declarations, separately closed body fragments or arbitrary computed headers.
