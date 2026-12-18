# Six v0 traces

Use the [eleven rules](machine.md#rules). Try each term before opening its trace.

- [1. Does case order matter?](#does-case-order-matter)
- [2. Which child can I read?](#which-child-can-i-read)
- [3. When does the application run?](#when-does-the-application-run)
- [4. Which environment does a binder resume?](#which-environment-does-a-binder-resume)
- [5. Which x wins?](trace-5.md)
- [6. What survives extraction?](#what-survives-extraction)

Each exercise starts fresh. Uppercase names abbreviate store references.
Inline declarations in source get fresh identities. A machine trace can
also start with an explicitly shared identity, as in exercises 4 and 6.
`F >$ a` selects `[.$,F,a]`.

Numbered lines start machine steps. Indented lines show work inside
that step. Comments cite rules. `K` and `P` have their tops on the right.
`P` starts and ends each step empty. `[]` *inside* `P` is an extraction block.
When a run ends at a saved tree, a line marked `new run` explicitly
selects it again. The host can do this with `m.run(saved)`.

## Does case order matter?

```text
G = [.lambda,[x],~[.*,.safe],~[.fruit,.other]]
B = [.$,G,r]
F = [.lambda,~[l,r],~[.fruit,B]]

>0, F >$ .b   K=[]   P=[]
```

Inspect the returned tree, then run it once. Swap the cases of `G`.
Then try `[.$,G,l]` in both orders.

<details>
<summary>Trace</summary>

```text
1  >0, F >$ .b           K=[]
   C0[0]{.b}                       # 5,1  close the operand
   E1[0|l=nil,r=nil]               # 4,3  prepare F
   C1[E1]{B}
   >0, C0[0]{>.b}                  # 5,2  fruit
   E2[0|l=C0,r=undefined]          # 5,3  a fruit supplies only l
   C2[E2]{B}                       # 5,11 return B with r still unread

2  >0, >C2               K=[]      # 2    new run
3  >E2, G >$ r           K=[]
   C3[E2]{r}                       # 5,1  closing r succeeds
   E3[E2|x=nil]                    # 4,3  prepare both cases of G
   C4[E3]{.safe}   C5[E3]{.other}
   >E2, C3[E2]{>r}                 # 5,2  find the operand's shape
   P=[[l=C0,r=undefined]]          # 7
   abort                           # 8    r is undefined
```

Both orders stop before `G` selects a case. There is no call block for `x`.

With `l` instead, step 3 closes `C3[E2]{l}` and continues from the shape check.

```text
   >E2, C3[E2]{>l}
   P=[[l=C0,r=undefined]] -> []    # 7,8  l supplies C0
   >0, C0[0]{>.b}                  # 2,5  fruit
   E4[E2|x=C3]                     # 5,3  x gets the original C3
   C6[E4]{.safe}                   # 5,11 .* comes first, return C6
```

With `.fruit` first, copy `.other` from its template and return `.other`.

| Operand of G | Shape | `.*` first | `.fruit` first |
|---|---|---|---|
| `r` | Abort | Abort | Abort |
| `l` | Fruit | `.safe` | `.other` |
| `~[.safe,r]` | Fork | `.safe` | `.safe` |
| `~[r,.safe]` | Fork | `.safe` | `.safe` |
| `z` with no slot | Fork | `.safe` | `.safe` |
| `~` | Leaf | `.safe` | `.safe` |

</details>

## Which child can I read?

```text
R = ~[.safe,r]
M = [.lambda,~[l,r],~[.leaf,R]]
A = [.$,M,~]
D = [.lambda,~[a,b],~[.fork,a]]
U = [.$,D,p]
T = [.binder,~[p,A],U]

>0, >T   K=[]   P=[]
```

Change only the body of `D` from `a` to `b`. Where do the runs diverge?

<details>
<summary>Trace</summary>

```text
1  >0, >T                K=[]
   C0[0]{T}                        # 6,1  push C0 and select A

2  >0, M >$ ~            K=[C0]
   C1[0]{~}                        # 5,1
   E1[0|l=nil,r=nil]               # 4,3
   C2[E1]{R}
   >0, C1[0]{>~}                   # 5,2  leaf
   E2[0|l=undefined,r=undefined]   # 5,3  neither child exists
   C3[E2]{R}                       # 5,11 return the pair as it stands
   E3[0|p=C3]                      # 6,3  pop C0 and bind p

3  >E3, D >$ p           K=[]
   C4[E3]{p}                       # 5,1
   E4[E3|a=nil,b=nil]              # 4,3
   C5[E4]{a}
   >E3, C4[E3]{>p}
   P=[[p=C3]] -> []                # 7,8
   >E2, C3[E2]{>R}                 # 2,5  fork
   E5[E2|]                         # 10,3 split R where it was found
   C6[E5]{.safe}   C7[E5]{r}       # 10   neither child is read
   E6[E3|a=C6,b=C7]                # 5,3  parent of E4 is E3
   C8[E6]{a}                       # 5,2  copy a from C5

   >E6, >a                         # 11   read the result in this step
   P=[[a=C6,b=C7],[p=C3]] -> []   # 7,8
   >E5, C6[E5]{>.safe}             # 2,11 return C6
```

With `b` in the template and its copy, step 3 reads the other child.

```text
   >E6, >b
   P=[[a=C6,b=C7],[p=C3]] -> []   # 7,8
   >E5, C7[E5]{>r}                 # 2
   P=[[],[l=undefined,r=undefined]]
   # 7  r is undefined in E2. The empty block in E5 preserves it.
   abort                           # 8
```

</details>

## When does the application run?

```text
I = [.lambda,[x],~[.*,x]]
A = [.$,I,.ok]
R = ~[A,~]
S = [.lambda,~[h,t],~[.fork,h]]

>0, S >$ R   K=[]   P=[]
```

What is the first result? Start another run with that result as control.

<details>
<summary>Trace</summary>

```text
1  >0, S >$ R            K=[]
   C0[0]{R}                        # 5,1
   E1[0|h=nil,t=nil]               # 4,3
   C1[E1]{h}
   >0, C0[0]{>~[A,~]}              # 5,2  fork
   C2[0]{A}   C3[0]{~}             # 10   no empty block above 0
   E2[0|h=C2,t=C3]                 # 5,3
   C4[E2]{h}                       # 5,2

   >E2, >h                         # 11   read the result
   P=[[h=C2,t=C3]] -> []          # 7,8
   >0, C2[0]{>A}                   # 2,11 return C2 as data
```

The first run ends here. Start a new run at `C2`.

```text
1  >0, >C2               K=[]      # 2    install 0 and select A

2  >0, I >$ .ok          K=[]
   C5[0]{.ok}                      # 5,1
   E3[0|x=nil]                     # 4,3
   C6[E3]{x}
   >0, C5[0]{>.ok}                 # 5,2  fruit matches .*
   E4[0|x=C5]                      # 5,3
   C7[E4]{x}                       # 5,2

   >E4, >x                         # 11   read the result
   P=[[x=C5]] -> []                # 7,8
   >0, C5[0]{>.ok}                 # 2,11 return C5
```

</details>

## Which environment does a binder resume?

```text
R = ~[x,p]
L = [.lambda,[p],~[.*,R]]
U = [.binder,~[x,.def],L]
V = [.binder,~[x,.arg],[.$,f,x]]
T = [.binder,~[f,U],V]

>0, >T   K=[]   P=[]
```

Both binders use the same `ix`. Can the second one bind it?
Read the two children of the result separately.

<details>
<summary>Trace</summary>

```text
1  >0, >T                K=[]
   C0[0]{T}                        # 6,1  push C0 and select U

2  >0, >U                K=[C0]
   C1[0]{U}                        # 6,1  push C1 and select .def

3  >0, >.def             K=[C0,C1]
   C2[0]{.def}                     # 11,1
   E1[0|x=C2]                      # 6,3  pop C1 and select L

4  >E1, >L               K=[C0]
   E2[E1|p=nil]                    # 11,4,3
   C3[E2]{R}
   F = Lambda[E1]{[.lambda,[p],~[.*,C3]]}
   E3[0|f=F]                       # 6,3  pop C0, whose saved env is 0

5  >E3, >V               K=[]
   C4[E3]{V}                       # 6,1  push C4 and select .arg

6  >E3, >.arg            K=[C4]
   C5[E3]{.arg}                    # 11,1
   P=[[f=F]] -> []                 # 6,7  x is a hole here
   E4[E3|x=C5]                     # 6,3  pop C4 and bind x

7  >E4, f >$ x           K=[]
   C6[E4]{x}                       # 5,1  close x at the call site
   P=[[x=C5],[f=F]] -> [[x=C5]]    # 7,8  f supplies F
   >E1, >F   P=[]                  # 9,5  F keeps its definition env
   >E4, C6[E4]{>x}                 # 5,2  triage the operand
   P=[[x=C5],[f=F]] -> []          # 7,8
   >E3, C5[E3]{>.arg}              # 2,5  fruit
   E5[E1|p=C6]                     # 5,3  E1 is the parent of E2
   C7[E5]{R}                       # 5,11 copy R from C3 and return C7
```

`E1` and `E4` lie on separate paths. Reading through `C7` gives
`~[.def,.arg]`. These are two independent reads after the run.

```text
>E5, >x       P=[[p=C6],[x=C2]] -> [[p=C6]]
>0,  C2[0]{>.def}      P=[]        # 8,9  fruit, discard pending p

>E5, >p       P=[[p=C6],[x=C2]] -> []
>E4, C6[E4]{>x}
              P=[[x=C5],[f=F]] -> []
>E3, C5[E3]{>.arg}     P=[]
```

</details>

## Which x wins?

[Trace 5 with lexical declarations](trace-5.md) follows the free `x` in
`q = x`. It stays a hole. To choose the [caller](trace-5.md#caller) or
[callee](trace-5.md#callee), pass a clause through `c` using the result
of one call to `unique`.

<details>
<summary>Earlier experiment with one identity shared across all three positions</summary>

The following trees are already in the store. Every `x` below denotes
the same issued identifier. Reading these spellings as fresh source
declarations gives the [first run of the revised trace](trace-5.md#neither).

```text
B = [.binder,~[x,.callee],p]
L = [.lambda,[p],~[.*,B]]
A = [.$,f,q]
V = [.binder,~[x,.caller],A]
U = [.binder,~[q,x],V]
T = [.binder,~[f,L],U]

>0, >T   K=[]   P=[]
```

Track `P` when the machine reads `p`, then `q`, then `x`.
Try again with `U = [.binder,~[q,x],A]`.

<details>
<summary>Trace</summary>

```text
 1  >0, >T               K=[]
    C0[0]{T}                       # 6,1  push C0

 2  >0, >L               K=[C0]
    E1[0|p=nil]                    # 11,4,3
    C1[E1]{B}
    F = Lambda[0]{[.lambda,[p],~[.*,C1]]}
    E2[0|f=F]                      # 6,3  pop C0

 3  >E2, >U              K=[]
    C2[E2]{U}                      # 6,1  push C2

 4  >E2, >x              K=[C2]
    P=[[f=F]] -> []                # 7,8  hole
    C3[E2]{x}                      # 11,1
    E3[E2|q=C3]                    # 6,3  pop C2

 5  >E3, >V              K=[]
    C4[E3]{V}                      # 6,1  push C4

 6  >E3, >.caller        K=[C4]
    C5[E3]{.caller}                # 11,1
    E4[E3|x=C5]                    # 6,3  pop C4

 7  >E4, f >$ q          K=[]
    C6[E4]{q}                      # 5,1
    P=[[x=C5],[q=C3],[f=F]] -> [[x=C5],[q=C3]]
    >0, >F    P=[]                 # 8,9  f supplies the lambda

    >E4, C6[E4]{>q}                # 5,2  find the shape
    P=[[x=C5],[q=C3],[f=F]] -> [[x=C5]]
    >E2, C3[E2]{>x}                # 8,2  q supplies C3
    P=[[x=C5],[f=F]] -> [[x=C5]]   # 7,8  x is a hole in E2
    >E3, C5[E3]{>.caller}   P=[]   # 9,2  x=C5 supplies a fruit

    E5[0|p=C6]                     # 5,3  p gets q as closed in E4
    C7[E5]{B}                      # 5,11 copy B from C1 and return C7

 8  >0, >C7              K=[]      # 2    new run
 9  >E5, >B              K=[]      # 6,1  push C7

10  >E5, >.callee        K=[C7]
    C8[E5]{.callee}                # 11,1
    E6[E5|x=C8]                    # 6,3  pop C7

11  >E6, >p              K=[]
    P=[[x=C8],[p=C6]]
    P=[[x=C8]]                     # 8    pop through p=C6

    >E4, C6[E4]{>q}                # 2    cross C6
    P=[[x=C8],[x=C5],[q=C3],[f=F]]
    P=[[x=C8],[x=C5]]              # 8    pop through q=C3

    >E2, C3[E2]{>x}                # 2    cross C3
    P=[[x=C8],[x=C5],[f=F]]
    P=[[x=C8],[x=C5]]              # 7,8  x is a hole in E2
    P=[[x=C8]]                     # 9    pop x=C5 first
    >E3, C5[E3]{>.caller}          # 2    fruit
    P=[]                           # 9,11 discard x=C8 and return C5
```

Without `V`, step 7 closes `q` in `E3`. Triage follows `q` to a hole,
which has fork shape. At the final read there is only one pending `x`.

```text
>E6, >p            P=[[x=C8],[p=C6]] -> [[x=C8]]
>E3, C6[E3]{>q}    P=[[x=C8],[q=C3],[f=F]] -> [[x=C8]]
>E2, C3[E2]{>x}    P=[[x=C8],[f=F]] -> [[x=C8]]
>E5, C8[E5]{>.callee}   P=[]       # 9,11 return C8
```

The variant skips steps 5 and 6. Here `C6` saves `E3`. The other cells keep their labels.

</details>

</details>

## What survives extraction?

Start with a case already in the store. Its template `C0` is the one
rule 4 makes for the body of `[.lambda,[x],~[.*,x]]`.
The binder below reuses the template's issued `x`. A separately authored
inline declaration would have a fresh identity and leave the extracted hole open.

```text
E1[0|x=nil]
C0[E1]{x}
R = ~[.*,C0]

B = [.binder,~[x,.new],t]
D = [.lambda,~[h,t],~[.fork,B]]

>0, D >$ R   K=[]   P=[]
```

Change only the saved slot in `E1`. Try `x=undefined` and `x=C9`
where `C9[0]{.old}`. These last two inputs are saved subtrees from
calls. Only the first input is a template.

<details>
<summary>Trace</summary>

```text
1  >0, D >$ R            K=[]
   C1[0]{R}                        # 5,1
   E2[0|h=nil,t=nil]               # 4,3
   C2[E2]{B}
   >0, C1[0]{>~[.*,C0]}            # 5,2  fork
   C3[0]{.*}                       # 10   left child
   E3[E1|]                         # 10,3 right child already has E1
   C4[E3]{x}                       # 10   same x, extracted view
   E4[0|h=C3,t=C4]                 # 5,3
   C5[E4]{B}                       # 5,11 return the binder

2  >0, >C5               K=[]      # 2    new run
3  >E4, >B               K=[]      # 6,1  push C5

4  >E4, >.new            K=[C5]
   C6[E4]{.new}                    # 11,1
   E5[E4|x=C6]                     # 6,3  pop C5 and bind x

5  >E5, >t               K=[]
   P=[[x=C6],[h=C3,t=C4]] -> [[x=C6]]
   >E3, C4[E3]{>x}                 # 8,2  follow t
   P=[[x=C6],[],[x=nil]]
   # 7  E1 reserves x. The empty block in E3 exposes a hole.
   P=[[x=C6]]                      # 8    pop this lookup's two blocks
   >E4, C6[E4]{>.new}    P=[]      # 9,2,11 pending x fills the hole
```

| Slot in E1 | After the empty block | What happens to `x=C6`? | Result |
|---|---|---|---|
| `x=nil` | Hole | Supplies `C6` | `.new` |
| `x=undefined` | Undefined | Abort before retry | Abort |
| `x=C9` | Bound to `C9` | Discard on reaching the fruit | `.old` |

</details>
