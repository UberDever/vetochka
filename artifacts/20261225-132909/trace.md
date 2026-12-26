# One identifier, three reads

`x` below names the identifier issued by `unique`. Every read of `k` first reaches that same identifier. Its environment determines what happens next.

```vf
=[k, unique({x})]          # E1  k → x. The issued x is a hole.
=[p, [k]]                  # E2  p → C4, the list [k] saved in E1.
=[c, ~(k, p)]              # E3  c → the clause ~(k, p) saved in E2.
[.binder, [~], c,          # E4  k supplies the key x. Bind x → C4.
    =[f, [.lambda, [~], p, k]]
                           #     Header p → C4. Read its k in E1 → x (hole).
                           # E5  Reserve x for the body. Leave k unread.
                           # E6  Bind f to the constructed lambda.
    f(.arg)]               # E8  Supply .arg for the reserved x.
                           #     Body k → x → C4 via E4. Carry E8 onto E1.
                           # E9  Read the list element k → x → .arg.
                           #     Returns [.arg]
```

## Why the reads differ

| Read | Lookup in the probe | Outcome |
|---|---|---|
| Header | In `E4`, `p` leads to `C4[E1]{[k]}`. A field read keeps the list's saved environment. Reading its element starts a fresh lookup in `E1`. | `k → x`. No binding for `x` yet. The header declares that identity. |
| Body | In `E8`, following `k` leaves pending blocks `[E8,E4,E3,E2]`. The older binding of `x` in `E4` supplies `C4`, leaving `[E8]` pending. | `k → x → [k]`. Returning the list carries the call binding onto its saved environment. |
| Result element | `E9` extends `E1` with `x → .arg`. The outer binding from `E4` has already been consumed. | `k → x → .arg`. The original list in `E1` still has a hole. |

The [probe](holes.py) includes an extra inspection between construction and application. It reads the body in `E5` and carries the reservation onto `E1`, creating `E7`. This checks that the list element is linked before the call. Construction itself never reads the body.

Run `python3 -B holes.py --trace` to see these environment numbers in the first case.
