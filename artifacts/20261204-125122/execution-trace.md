# v0 execution trace

## Original trace

```ruby
# assume we inside a binder, previously we had a binding saying `a = 5` and later we have `b = ...`
# arrow beside $ shows that we are handling it at the current step
# closure contains bindings and a term in effect
# ext is a relation that says that current closure extends with a specified one; extend rules are that only holes are replaced
# shad is a standard relation: extend with shadowing
# x=x means that we bind id x to its declaration x, verbatim
C0[a=5]{\x.x $ a} >$ \x.x            # handle outer apply, cur = null
C0[a=5]{\x.C1[x=x,ext=C0]{x $ a}} >$ \x.x   # see a lambda we are applying, construct inner closure and close over decl x, cur = null
C0[a=5]{\x.C1[x=x]{x $ a}} >$ C2[a=5]{\x.x} # construct closure for the arg, cur = null
C0[a=5]{\x.C1[x=C2]{x >$ a}} $ C2[a=5]{\x.x} # do actual substitution and jump into body of C0 lambda, C1; cur = C0
C0[a=5]{\x.C1[x=C2]{x >$ a}} $ C2[a=5]{\x.C3[x=x,ext=C2]{x}} # construct other lambda s closure; cur = C0
C0[a=5]{\x.C1[x=C2]{x $ C4[shad=C0]{a}}} $ C2[a=5]{\x.C3[x=x,ext=C2]{x}} # construct closure for the arg, do shadowing; cur = C4
C0[a=5]{\x.C1[x=C2]{x $ C4[shad=C0]{>a}}} $ C2[a=5]{\x.C3[x=C4,ext=C2]{x}} # do actual substitution and jump into body of C4 lambda
5
```

## Revised trace

```ruby
# assume we inside a binder, previously we had a binding saying `a = 5` and later we have `b = ...`
# arrow beside $ shows that we are handling it at the current step
# closure contains bindings and a term in effect
# ext is a relation that says that current closure extends with a specified one; extend rules are that only holes are replaced
# shad is a standard relation: extend with shadowing
# x=x means that we bind id x to its declaration x, verbatim
>0,   C0[a=5]{\x.x $ a} >$ \x.x            # handle outer apply
>0,   C0[a=5]{\x.C1[x=x,ext=C0]{x $ a}} >$ \x.x   # see a lambda we are applying, construct inner closure and close over decl x
>0,   C0[a=5]{\x.C1[x=x,ext=C0]{x $ a}} >$ C2[a=5]{\x.x} # construct closure for the arg
>C0,  C0[a=5]{\x.C1[x=C2,ext=C0]{x >$ a}} $ C2[a=5]{\x.x} # do actual substitution and jump into body of C0 lambda, C1
>C2,  C0[a=5]{\x.C1[x=C2,ext=C0]{x >$ a}} $ C2[a=5]{\x.C3[x=x,ext=C2]{x}} # construct other lambda s closure
>C4,  C0[a=5]{\x.C1[x=C2,ext=C0]{x $ C4[shad=C0,ext=C1]{a}}} $ C2[a=5]{\x.C3[x=x,ext=C2]{x}} # construct closure for the arg, do shadowing, install ext=C1 on C4
>C4,  C0[a=5]{\x.C1[x=C2,ext=C0]{x $ C4[shad=C0,ext=C1]{a}}} $ C2[a=5]{\x.C3[x=C4,ext=C2]{>x}} # substitute x=C4 and enter C3 s body at x
5
```
