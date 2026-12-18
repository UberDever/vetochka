# Trace 5. Which x wins?

Each application of `f` returns the closed binder `B`. The table shows
the result of a second request, `m.run(saved)`, on that binder.

| Declaration receiving the identity carried by `q` | Second result |
|---|---|
| Neither | The original hole `[.id,{x},ix]` |
| Caller | `.caller` |
| Callee | `.callee` |

Each example starts at `>0, >S` with empty `K` and `P`. Uppercase letters
abbreviate subtrees. Expand them before parsing. `P` shows pending
blocks during a read, with the next block to pop on the right.

## Neither

```text
B = [.binder,~(x,.callee),p]
L = [.lambda,[p],~(.*,B)]
A = [.$,f,q]
V = [.binder,~(x,.caller),A]
U = [.binder,~(q,x),V]
S = [.binder,~(f,L),U]
```

The free `x` in `U` has identity `ix`. The inline declarations in `V`
and `B` get fresh identities `iCaller` and `iCallee`.

```text
 1  >0, >S                 K=[]
    C0[0]{S}

 2  >0, >L                 K=[C0]
    E1[0|p=nil]
    C1[E1]{B}
    F = Lambda[0]{[.lambda,[p],~(.*,C1)]}
    E2[0|f=F]

 3  >E2, >U                K=[]
    C2[E2]{U}

 4  >E2, >x                K=[C2]
    C3[E2]{x}                         # ix has no slot
    E3[E2|q=C3]

 5  >E3, >V                K=[]
    C4[E3]{V}

 6  >E3, >.caller          K=[C4]
    C5[E3]{.caller}
    E4[E3|iCaller=C5]

 7  >E4, f >$ q            K=[]
    C6[E4]{q}
    >0, >F
    >E4, C6[E4]{>q}        P=[[iCaller=C5]]
    >E2, C3[E2]{>x}        P=[]       # iCaller misses ix. A hole has fork shape.
    E5[0|p=C6]                        # .* accepts the fork
    C7[E5]{B}                         # return C7

 8  >0, >C7                K=[]       # new run
 9  >E5, >B                K=[]
    # save C7

10  >E5, >.callee          K=[C7]
    C8[E5]{.callee}
    E6[E5|iCallee=C8]

11  >E6, >p                K=[]
    P=[[iCallee=C8],[p=C6]] -> [[iCallee=C8]]
    >E4, C6[E4]{>q}
    P=[[iCallee=C8],[iCaller=C5],[q=C3],[f=F]]
    P=[[iCallee=C8],[iCaller=C5]]
    >E2, C3[E2]{>x}
    P=[[iCallee=C8]]                  # iCaller misses ix
    P=[]                              # iCallee misses ix
    C3[E2]{[.id,{x},ix]}
```

The result is the same closure that `q` received in step 4.

## Caller

Issue `X` once. Give it to `q` and use it in a pair stored in `c`.
In `~(c,~(k,.caller))` only `c` declares a name. The inner pair
is data, so `k` refers to the outer binding. The binder `D` takes
that pair through `c`.

```text
G = [.$,[.intrinsic,.unique],{x}]
B = [.binder,~(x,.callee),p]
L = [.lambda,[p],~(.*,B)]
A = [.$,f,q]
D = [.binder,c,A]
V = [.binder,~(c,~(k,.caller)),D]
U = [.binder,~(q,k),V]
T = [.binder,~(f,L),U]
S = [.binder,~(k,G),T]
```

```text
 1  >0, >S                 K=[]
    C0[0]{S}

 2  >0, >G                 K=[C0]
    C1[0]{{x}}                        # argument of .unique
    X = [.id,{x},ix]
    C2[0]{X}
    E1[0|k=C2]

 3  >E1, >T                K=[]
    C3[E1]{T}

 4  >E1, >L                K=[C3]
    E2[E1|p=nil]
    C4[E2]{B}
    F = Lambda[E1]{[.lambda,[p],~(.*,C4)]}
    E3[E1|f=F]

 5  >E3, >U                K=[]
    C5[E3]{U}
    >E3, >k                           # select the RHS at its saved site
    >0, C2[0]{>X}          P=[[f=F]] -> []

 6  >0, >X                 K=[C5]
    E4[E3|q=C2]                       # q and k share C2

 7  >E4, >V                K=[]
    C6[E4]{V}

 8  >E4, >~(k,.caller)     K=[C6]
    C7[E4]{~(k,.caller)}              # save the pair without reading k
    E5[E4|c=C7]

 9  >E5, >D                K=[]
    C8[E5]{D}                         # save the binder in E5
    >E4, C7[E4]{>~(k,.caller)}        # c supplies the clause in E4

10  >E4, >.caller          K=[C8]
    C9[E4]{.caller}
    >E4, >k                           # read the declaration in E4
    >0, C2[0]{>X}          P=[[q=C2],[f=F]] -> []
    E6[E5|ix=C9]                      # extend the saved binder's E5

11  >E6, f >$ q            K=[]
    C10[E6]{q}
    >E1, >F
    >E6, C10[E6]{>q}       P=[[ix=C9],[c=C7]]
    >0, C2[0]{>X}          P=[[ix=C9]]
    >E4, C9[E4]{>.caller}  P=[]       # triage sees a fruit
    E7[E1|p=C10]                      # p receives the original operand
    C11[E7]{B}                        # return C11

12  >0, >C11               K=[]       # new run
13  >E7, >B                K=[]
    # save C11

14  >E7, >.callee          K=[C11]
    C12[E7]{.callee}
    E8[E7|iCallee=C12]                # B declares its own x

15  >E8, >p                K=[]
    P=[[iCallee=C12],[p=C10],[k=C2]] -> [[iCallee=C12]]
    >E6, C10[E6]{>q}
    P=[[iCallee=C12],[ix=C9],[c=C7],[q=C2],[f=F],[k=C2]]
    P=[[iCallee=C12],[ix=C9],[c=C7]]
    >0, C2[0]{>X}
    P=[[iCallee=C12],[ix=C9]]         # skip c
    P=[[iCallee=C12]]                 # ix supplies C9
    >E4, C9[E4]{>.caller}  P=[]
    C9[E4]{.caller}
```

Replacing `V` with `[.binder,~(k,.caller),A]` declares a fresh `k`.
Then `q` still holds the hole `X`.

## Callee

Move the supplied clause into the lambda. Keep `G`, `L`, `A`, `U`, `T`
and `S` from the caller run. Rebuild them using these definitions.

```text
D = [.binder,c,p]
B = [.binder,~(c,~(k,.callee)),D]
V = [.binder,~(x,.caller),A]
```

Steps 1 through 6 have the same transitions with the new body `B`.
At step 9 the caller has no binding for `ix`. Triage sees a hole.
The callee supplies that identity in step 14.

```text
 7  >E4, >V                K=[]
    C6[E4]{V}

 8  >E4, >.caller          K=[C6]
    C7[E4]{.caller}
    E5[E4|iCaller=C7]

 9  >E5, f >$ q            K=[]
    C8[E5]{q}
    >E1, >F
    >E5, C8[E5]{>q}        P=[[iCaller=C7]]
    >0, C2[0]{>X}          P=[]       # fork shape, .* matches
    E6[E1|p=C8]
    C9[E6]{B}                         # return C9

10  >0, >C9                K=[]       # new run
11  >E6, >B                K=[]
    # save C9

12  >E6, >~(k,.callee)     K=[C9]
    C10[E6]{~(k,.callee)}
    E7[E6|c=C10]

13  >E7, >D                K=[]
    C11[E7]{D}
    >E6, C10[E6]{>~(k,.callee)}

14  >E6, >.callee          K=[C11]
    C12[E6]{.callee}
    >E6, >k
    >0, C2[0]{>X}          P=[[p=C8]] -> []
    E8[E7|ix=C12]

15  >E8, >p                K=[]
    P=[[ix=C12],[c=C10],[p=C8],[k=C2]] -> [[ix=C12],[c=C10]]
    >E5, C8[E5]{>q}
    P=[[ix=C12],[c=C10],[iCaller=C7]]
    >0, C2[0]{>X}
    P=[[ix=C12],[c=C10]]              # skip iCaller
    P=[[ix=C12]]                      # skip c
    P=[]                              # ix supplies C12
    >E6, C12[E6]{>.callee}
    C12[E6]{.callee}
```
