# v0 CESK

## State

$$
\begin{gathered}
\langle C,E,S,K\rangle \xrightarrow{\eta} \langle C',E',S',K'\rangle,
\qquad \eta\in\{\varepsilon\}\cup\mathsf{Effects}\\
q=(t,E),\qquad S(r)=(t_r,E_r),\qquad E_r=\pi_2 S(r)\\
E:\mathrm{UTF8}\rightharpoonup \{\mathsf{linked}\}\cup\mathrm{Ref},\qquad E(x)=\bot\ (x\notin\operatorname{dom}E)\\
C ::= \mathsf{Enter}(t)\mid\mathsf{Read}(q)\mid\mathsf{Return}(r)
       \mid\mathsf{Next}(B,t)\mid\mathsf{Abort}\\
K ::= []\mid\mathsf{Apply}(r)::K\mid\mathsf{Bind}(x,B,t,E)::K\\
\mathsf{final}(\langle\mathsf{Return}(r),E,S,[]\rangle)=r,
\qquad \mathsf{final}(\langle\mathsf{Abort},E,S,[]\rangle)=\mathsf{error}
\end{gathered}
$$

$$
\begin{aligned}
S\preceq S'
&\iff \operatorname{dom}S\subseteq\operatorname{dom}S'
 \land \forall r\in\operatorname{dom}S,\ S'(r)=S(r),\\
\mathsf{trace}&=\operatorname{filter}_{\ne\varepsilon}(\eta_1,\eta_2,\ldots).
\end{aligned}
$$

## Context

$$
\begin{aligned}
\operatorname{install}_S(\mathsf{ref}\,r,E)&=\operatorname{install}_S(S(r)),\\
\operatorname{install}_S(t,E)&=(t,E) &&(t\text{ raw}),\\
\operatorname{close}_S(\mathsf{ref}\,r,E)&=(r,S),\\
\operatorname{close}_S(t,E)&=(r,S[r\mapsto(t,E)])
 &&(t\text{ raw},\ r\notin\operatorname{dom}S).
\end{aligned}
$$

$$
\frac{S(r)=(t_r,E_r)}
{\langle\mathsf{Enter}(\mathsf{ref}\,r),E,S,K\rangle
 \xrightarrow{\varepsilon}\langle\mathsf{Enter}(t_r),E_r,S,K\rangle}
$$

$$
\begin{aligned}
(t,E_t)&=\operatorname{view}_S(q),\qquad t=\operatorname{fork}(u,v)\\
\operatorname{parts}_S(q)&=((u,E_t),(v,E_t)),\\
\operatorname{project}_S(q,i)&=\operatorname{close}_S(\pi_i\operatorname{parts}_S(q)).
\end{aligned}
$$

The field accessors below inspect v0 trees through these cursors. They preserve explicit references. For a contextual accessor, $r$ abbreviates $(\mathsf{ref}\,r,E_r)$.

## Names

$$
\begin{aligned}
\operatorname{name}_S(q)=x
&\iff \operatorname{install}_S(q)=(\operatorname{fork}(h,n),E_t),\\
&\phantom{\iff}\land\ \operatorname{view}_S(h,E_t)=(\mathtt{.id},E_h)\\
&\phantom{\iff}\land\ \operatorname{view}_S(n,E_t)=(x,E_n)
 \land x\in\mathrm{UTF8}.
\end{aligned}
$$

$$
\begin{gathered}
\operatorname{slot}_S(q)=
\begin{cases}
E_t(x) & \operatorname{install}_S(q)=(t,E_t),\
          \operatorname{name}_S(q)=x,\\
\bot & \text{otherwise},
\end{cases}\\
\bot\quad\text{hole for an identifier},\qquad
\mathsf{linked}\quad x=x,\qquad
r\quad x=r.
\end{gathered}
$$

$$
\begin{aligned}
\operatorname{resolve}_S(q)&=
\begin{cases}
\operatorname{resolve}_S(\mathsf{ref}\,r,E_r) &
 \operatorname{slot}_S(q)=r,\ S(r)=(t_r,E_r),\\
q & \operatorname{slot}_S(q)\in\{\bot,\mathsf{linked}\},
\end{cases}\\
\operatorname{view}_S(q)&=\operatorname{install}_S(\operatorname{resolve}_S(q)),\\
\operatorname{shape}_S(q)&=
\begin{cases}
\mathtt{.leaf} & \operatorname{view}_S(q)=(\mathsf{leaf},E_t),\\
\mathtt{.fruit} & \operatorname{view}_S(q)=(b,E_t),\ b\text{ bytes},\\
\mathtt{.fork} & \operatorname{view}_S(q)=(\operatorname{fork}(u,v),E_t).
\end{cases}
\end{aligned}
$$

$$
\frac{
 \begin{gathered}
 \operatorname{name}_S(t,E)=x\quad q=\operatorname{resolve}_S(t,E)\\
 \operatorname{slot}_S(q)\ne\mathsf{linked}\quad \operatorname{close}_S(q)=(r,S')
 \end{gathered}
}{
 \langle\mathsf{Enter}(t),E,S,K\rangle \xrightarrow{\varepsilon}
 \langle\mathsf{Return}(r),E_r,S',K\rangle
}
$$

$$
\operatorname{name}_S(t,E)\downarrow
\quad\land
\operatorname{slot}_S(\operatorname{resolve}_S(t,E))=\mathsf{linked}
\quad\Longrightarrow\quad
\mathsf{error}
$$

## Environment composition

$$
\begin{aligned}
(E\operatorname{ext}D)(x)&=
\begin{cases}
D(x)&x\in\operatorname{dom}D,\ E(x)\in\{\bot,\mathsf{linked}\},\\
E(x)&\text{otherwise},
\end{cases}\\
(E\operatorname{shad}D)(x)&=
\begin{cases}
D(x)&x\in\operatorname{dom}D,\\
E(x)&\text{otherwise}.
\end{cases}
\end{aligned}
$$

$$
\begin{aligned}
E[x\mapsto r]&=E\operatorname{shad}\{x\mapsto r\},\\
E_{\mathrm{case}}&=(\varnothing\operatorname{ext}E_{\lambda})
  \operatorname{shad}\{x\mapsto\mathsf{linked}\mid x\in\mathrm{params}\}.
\end{aligned}
$$

## Entry and application

Explicit entry selects the outer $\mathtt{\$}$ only. Application fields are ANF positions.

$$
\frac{
 \operatorname{app}_S(t,E)=(q_f,q_a)\qquad
 \operatorname{close}_S(q_a)=(a,S')
}{
 \langle\mathsf{Enter}(t),E,S,K\rangle \xrightarrow{\varepsilon}
 \langle\mathsf{Read}(q_f),E,S',\mathsf{Apply}(a)::K\rangle
}
$$

$$
\frac{
 q=\operatorname{resolve}_S(q_f)\qquad
 \operatorname{view}_S(q)\text{ is a lambda}\qquad
 \operatorname{close}_S(q)=(f,S')
}{
 \langle\mathsf{Read}(q_f),E,S,\mathsf{Apply}(a)::K\rangle
 \xrightarrow{\varepsilon}
 \langle\mathsf{Return}(f),E_f,S',\mathsf{Apply}(a)::K\rangle
}
$$

$$
\frac{
 t\text{ is ordinary data or a lambda value}\qquad
 \operatorname{close}_S(t,E)=(r,S')
}{
 \langle\mathsf{Enter}(t),E,S,K\rangle\xrightarrow{\varepsilon}
 \langle\mathsf{Return}(r),E_r,S',K\rangle
}
$$

## Case-lambdas

Runtime record and opening rule, with stores threaded through allocations:

$$
\begin{aligned}
F &= \big\langle E_{\lambda},(p_1,\ldots,p_n),
     ((m_1,r_1),\ldots,(m_k,r_k)),(a_1,\ldots,a_\ell)\big\rangle,\\
n&\ge 1,\qquad k\ge 1,\qquad |p_i|\in\{1,2\},\\
m_j&\in\{\mathtt{.*},\mathtt{.leaf},\mathtt{.fruit},\mathtt{.fork}\}^{n},\\
m_{ji}=\mathtt{.fork}&\implies |p_i|=2.
\end{aligned}
$$

$$
\begin{aligned}
\operatorname{open}_S(f)&=(F,S) &&\bigl(S(f)=(F,E_f)\bigr),\\
\operatorname{lambda}_S(f)&=(E_\lambda,\bar p,((m_j,b_j))_{j=1}^k) &&\text{raw lambda},\\
S_0&=S[r_j\mapsto(b_j,E_{\mathrm{case}})]_{j=1}^k,\qquad r_j\text{ fresh},\\
\operatorname{open}_S(f)&=
  \left(\langle E_\lambda,\bar p,((m_j,r_j))_{j=1}^k,()\rangle,S_0\right)
  &&\text{raw lambda}.
\end{aligned}
$$

An opened lambda's case rows refer to its live $r_j$. A reference already inside $b_j$ retains its own boundary.

$$
\begin{aligned}
\beta_S((x),a)&=(\{x\mapsto a\},S),\\
\beta_S((x,y),a)&=
\begin{cases}
(\{x\mapsto u,\ y\mapsto v\},S_v) & \operatorname{shape}_S(a)=\mathtt{.fork},\\
(\{x\mapsto a\},S) & \operatorname{shape}_S(a)=\mathtt{.fruit},\\
(\varnothing,S) & \operatorname{shape}_S(a)=\mathtt{.leaf},
\end{cases}\\
(u,S_u)&=\operatorname{project}_S(a,1),\qquad
(v,S_v)=\operatorname{project}_{S_u}(a,2)
\quad(\mathtt{.fork}).
\end{aligned}
$$

$$
\begin{aligned}
(F,S_0)&=\operatorname{open}_S(f),\qquad
(\Delta,S_b)=\beta_{S_0}(p_{\ell+1},a),\\
\bar a'&=(a_1,\ldots,a_\ell,a),\\
S_0(r_j)&=(b_j,E_j),\qquad r'_j\text{ fresh for all }j,\\
S_1&=S_b[r'_j\mapsto(b_j,E_j\operatorname{shad}\Delta)]_{j=1}^{k},\\
F'&=\big\langle E_{\lambda},\bar p,((m_j,r'_j))_{j=1}^{k},\bar a'\big\rangle,\\
\operatorname{supply}_S(f,a)&=(F',S_1),\\
i_*&=\min\{j\mid \forall i,\
 m_{ji}=\mathtt{.*}\ \lor\ m_{ji}=\operatorname{shape}_{S_1}(a'_i)\}
 \qquad(|\bar a'|=n).
\end{aligned}
$$

Each $\mathsf{Apply}$ transition opens a raw lambda or resumes its existing record, then performs the update above.

$$
\frac{
 (F',S_1)=\operatorname{supply}_S(f,a)\qquad |\bar a'|<n\qquad
 S'=S_1[p\mapsto(F',E_\lambda)],\ p\text{ fresh}
}{
 \langle\mathsf{Return}(f),E_f,S,\mathsf{Apply}(a)::K\rangle
 \xrightarrow{\varepsilon}
 \langle\mathsf{Return}(p),E_\lambda,S',K\rangle
}
$$

$$
\frac{
 (F',S')=\operatorname{supply}_S(f,a)\qquad |\bar a'|=n\qquad i_*\downarrow\qquad
 S'(r'_{i_*})=(b_{i_*},E'_{i_*})
}{
 \langle\mathsf{Return}(f),E_f,S,\mathsf{Apply}(a)::K\rangle
 \xrightarrow{\varepsilon}
 \langle\mathsf{Enter}(b_{i_*}),E'_{i_*},S',K\rangle
}
$$

## Binders

$$
\frac{\operatorname{binder}_S(t,E)=(B,b)}
{\langle\mathsf{Enter}(t),E,S,K\rangle\xrightarrow{\varepsilon}
 \langle\mathsf{Next}(B,b),E,S,K\rangle}
$$

$$
\frac{\operatorname{clause}_S(c,E)=(x,t,E_t)}
{\langle\mathsf{Next}(c::B,b),E,S,K\rangle\xrightarrow{\varepsilon}
 \langle\mathsf{Enter}(t),E_t,S,\mathsf{Bind}(x,B,b,E)::K\rangle}
$$

$$
\frac{E'=E_p[x\mapsto r]}
{\langle\mathsf{Return}(r),E_r,S,\mathsf{Bind}(x,B,b,E_p)::K\rangle
 \xrightarrow{\varepsilon}\langle\mathsf{Next}(B,b),E',S,K\rangle}
$$

$$
\langle\mathsf{Next}([],b),E,S,K\rangle
 \xrightarrow{\varepsilon}\langle\mathsf{Enter}(b),E,S,K\rangle
$$

$$
\begin{gathered}
E_0=E_{\mathrm{def}},\qquad E_i=E_{i-1}[x_i\mapsto r_i],\\
\underbrace{E_0}_{\text{unentered binder view}},\qquad
\underbrace{E_{i-1}}_{\text{RHS }i},\qquad
\underbrace{E_n}_{\text{entered body}}.
\end{gathered}
$$

## Abort

It is an error if an entered reserved form is malformed, a callee is inapplicable, a selected identifier has an unsupplied link, or a saturated lambda has no matching case.

$$
\frac{\mathsf{error}(C,E,S,K)}
{\langle C,E,S,K\rangle\xrightarrow{\varepsilon}
 \langle\mathsf{Abort},E,S,[]\rangle}
$$
