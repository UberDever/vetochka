# Compile forms to executable VF

The [November compiler](https://github.com/UberDever/vetochka/blob/2c3b972e72d1c28717118c45c3ecaaad13b7d3ce/artifacts/20261122-095953/case-lambdas/compile_v0.py)
compiled a tree of definitions and calls using a host fruit comparison. The
[port](compile.vf) uses the current evaluator's ordinary applications, triage,
binders and `unique`. Its target is a VF closure. The compiler finishes before
that closure is called.

```sh
python3 -B ../demo.py nested.vf
python3 -B ../demo.py sequence.vf
python3 -B test_compiler.py -v
```

[Nested](nested.vf) compiles two identities and `g(f({42}))`, yielding `{42}`.
[Sequence](sequence.vf) calls the earlier function twice and returns `{7}`.
A separate negative test makes the first call fail. That failure occurs only
when entering the generated code, proving that compilation did not execute it
and that the sequence did not drop it.

## Read the source

```vf
\[lit,ref,fn,call,let,seq,pair] [
    let[f, fn[x, ref[x]], call[ref[f], lit[{42}]]]
]
```

The source takes seven compilation rules and returns a singleton list.
Its inner form stays inert. The compiler walks the lowered application
`[.$, operator, arguments]`, calls the operator's rule and passes its children
as syntax. Consequently dispatch needs no host string comparisons.

| Form | Code generated |
|---|---|
| `lit[value]` | Return the value. Even an application can be literal data. |
| `ref[key]` | Project a slot from the lexical stack. |
| `fn[key,body]` | Build a unary lambda tree with a fresh parameter and a captured stack. |
| `call[f,x]` | Generate a lambda tree with two sequential ANF bindings followed by application. |
| `let[key,value,body]` | Compile the value in the old scope and the body in the extended scope. |
| `seq[a,b]` | Execute both codes in order, returning the second result. |
| `pair[a,b]` | Produce a fork of both results. |

A temporary binder maps one source identity to a leaf. Looking up the same
identity returns that leaf. A different free identity remains a fork. The
compiler uses this test to generate projections through zero or more tails
followed by a head. A miss in the empty scope aborts during compilation, even
inside an uncalled function. The compiled program starts with the empty stack.

The rules assume well-shaped forms with identifier keys and fixed arities.
The source is trusted VF. There is no general type checker. The stack is an
ordinary VF list. Compiled closures still run on the CESK.

## Splicing a saved suffix

November collected a flat list of generated clauses. [Splice](splice.vf)
exercises the original construction. Both forms bind an identity function
to `f`, call it with `{42}` into `t`, and return `t`. Change only the list construction.

```vf
[~[f,identity], ~[t,[.$,f,{42}]]]       # returns {42}
~[~[f,identity], suffix]                  # returns {42}
```

Here `suffix` was built earlier as `[~[t,[.$,f,{42}]]]`. The saved suffix
keeps its construction scope. The completed prefix supplies the hole for
`f` when the evaluator enters the suffix. Earlier versions lost that binding
and aborted on the callee. The compiler still emits a local binder tree per call.
The regression checks that flat clause splicing works independently.
