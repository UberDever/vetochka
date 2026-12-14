# A declaration that generates a C tagged union

In [November's exercise](../../20260529-103915/2026-11-05-datatype.md) a person wrote
[the target C](../../20260529-103915/2026-11-05-datatype-example.c).
Here the [VF library](datatype.vf) reads [this declaration](tree.vf) through triage.

```vf
datatype[
    Leaf[value(.i64)],
    Node[left(~), value(.i64), right(~)]
]
```

The parser preserves the applications inside the argument list. VF reads their callee
identifiers for the C names. Each field contributes a member, constructor parameter,
initializer and summand. A fruit marker means an `int64_t` field. A leaf means a
`Tree *` child and a recursive visit. One traversal generates the discriminants,
union, constructors and switch in [tree.h](../generated/tree.h). Adding a variant
to the declaration also adds its branch in the fold.

Run here with Python 3.10+ and a C11 compiler.

```sh
out=$(mktemp -d)
python3 -B generate.py tree.vf > "$out/tree.h"
cc -std=c11 -Wall -Wextra -Werror -pedantic-errors -I"$out" client.c -o "$out/check"
"$out/check"
python3 -B test_datatype.py -v
```

[The first client](client.c) checks November's 2, 10 and 20, including a shared
child. [Another client](alternate.c) requires a three-variant schema with different
names, arities and field order. Its sums are 3, 3 and 16. The tests regenerate
the header in a temporary directory, compare the first output byte for byte
with the saved example, compile both schemas and run both clients.

[The driver](generate.py) runs trusted VF, joins fragments and checks the lexical
shape of C names marked by VF. C keywords, collisions and duplicate fields remain
the C compiler's responsibility. The emitter rejects empty schemas, empty variants
and fork-shaped field markers. It cannot compare fruit spellings. It implements
one fold on live acyclic trees with representable sums. General match syntax,
custom types and ownership checking remain open.
