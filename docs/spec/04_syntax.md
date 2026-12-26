# Unified syntax

## Motivation and examples

This syntax provides a common notation for different `vetochka` branches (called `vf`).
It mainly consists of shorthands and syntax sugar that simplify writing programs
and express the programmer's intent more clearly.

Most of this syntax is deliberately **not** executable. Some native operations
and objects have defined semantics (see [v0](TODO:)), but overall, other constructs are just sugar, and their meaning is assigned by the interpreter.

Examples:

```vf
# literals
1234
{outer {inner} text}        # balanced braces inside a string
{веточка}                   # UTF-8 string content
~{}                         # empty raw bytes, distinct from ~
~{00 7f ff}                 # three raw bytes
~{007fFF}                   # the same bytes without whitespace

# different forms in one list; `empty?` and `x-y'` are also identifiers
[1234, {text}, stuff1234, empty?, x-y', .длина, веточка?, λ2, 变量,]

# some applications
(f + g)(x)                  # an application of a grouped expression
f[x, y,]                    # list application
f.bytes                     # symbol application
f{name}                     # string application 
~(~(.name, x), : y ;;,)     # forks can contain anything

# on operators
x :: y                      # an infix form
::x                         # a prefix form
x#|left|#+#|right|#y        # infix operators require whitespace, comments suffice too
-123                        # this is a prefix application, not an integer literal with a sign
x + -y                      # an infix operator followed by a prefix expression

# symbols
.a-symbol                  # a symbol is just a string that follows operator or identifier grammar
.result(x + y)             # you can apply to the symbol
foo.bar                    # and the symbol itself
pointer .*                 # operator grammar
# symbols allow whitespace on application
if(x > 10): #|if-branch|# ;; .else: #|else-branch|# ;;

# blocks
: x; y ;;                   # blocks are first-class and contain expressions
foo : x; y ;;               # you can also apply to them
[: ;;, : print({a}) ;;]
# combining stuff together => rich DSL
query.select(x, y).where : x > 10 ;;

### v0 syntax sugar constructions
### these bear actual runtime semantics
### so these have special syntactic properties

# lambdas, a named substitution mechanism
\(x, y) x       # a lambda that destructures a fork, usable only in triage
\(x) \(y) x     # a two-param lambda, expressed via currying
# triage, a pattern matching mechanism
?(
    \(x) x, # on leaf
    \(l, r) l, # on fork
    \(f) f # on fruit
)
# triage is applied as lambda
?(~, \(l,r) cons(l,r), ~)(~(.a, .b))

# bindings, the main forcing mechanism
=[a, 12] =[b, f()] use(a, b)
# statements are implemented via nested binders
=[x, f32({1.2})] 
=[y, x + f32({1.5})]
=[z, x ** y]
    plot(0.to(100), x, y, z)

# TODO: if we live up to that we can introduce annotations @[foo] x later

# some syntax niceties
expr .at-toplevel   # usually don't need a semicolon, see ASI
f():                        # the block opener may touch the closing parenthesis
    inner1
    inner2
;;
# a continuation suppresses semicolon insertion
x ...
    + y

# comments
x # a line comment
f(#| a block comment |# x)
f(#| outer #| nested |# comment |# x)
# TODO: if we live up to that we can introduce structural comments
```

## Source text and trivia

Source text is UTF-8.

```ebnf
t_hws         ::= 09 | 0B | 0C | 20
t_nl          ::= 0D 0A | 0A | 0D
line_comment  ::= "#" <unless followed by "|", up to newline or eof>
block_comment ::= "#|" <nestable contents> "|#"
line_continue ::= "..." t_hws* line_comment? t_nl
trivia        ::= t_hws | t_nl | line_comment | block_comment | line_continue
```

## Tokens

```ebnf
literal     ::= "~" | utf8bytes | bytearray | integer
utf8bytes   ::= "{" (<UTF-8 character other than a brace> | utf8bytes)* "}"
bytearray   ::= "~{" (t_hws | t_nl | hex_byte)* "}"
hex_byte    ::= [0-9a-fA-F] [0-9a-fA-F]
integer     ::= "0" | [1-9][0-9]*
identifier  ::= (XID_Start | [_$]) (XID_Continue | [$?'+*/%<>!&-])*
operator_run ::= [=+*/%<>!&|:^-]+ # but not lone `:`
symbol      ::= "." NO_WS (identifier | operator_run)

```

Clarifications, in arbitrary order:

We support unicode fully.
`XID_Start` and `XID_Continue` in identifier grammar each
match one code point with the corresponding Unicode property.

Identifiers and operator runs consume the longest matching sequence of characters.
Thus, `x-y` is one identifier, and `!!x` starts with one operator run, `!!`.

The `NO_WS` marker requires tokens to touch, with no trivia (generally a whitespace) between them.
Conversely, `WS` requires at least one trivia item.


## Automatic semicolon insertion

At source level and inside `: ... ;;` blocks, a newline inserts `;` when the current expression is complete. When the expression still needs syntax, the newline is trivia.
An example could be a `v0` expression, like binder or triage. 
Inside parentheses and brackets, newlines are trivia.
Basically, the innermost enclosing construct determines which rule applies.

`...` keeps the following newline as whitespace. Use it to continue a complete
expression onto the next line. Otherwise, the newline ends that expression even
if the next line could extend it.

## Grammar

```ebnf

source      ::= block_list? eof
block_list  ::= expression (";" expression)* ";"?
comma_list  ::= expression ("," expression)* ","?
expression  ::= block | infix
block       ::= ":" block_list? ";;"

infix       ::= prefix (WS operator_run WS prefix)*
prefix      ::= (operator_run NO_WS)* postfix
postfix     ::= primary (NO_WS call | NO_WS list | NO_WS utf8bytes | WS? symbol | block)*
call        ::= "(" comma_list? ")"
list        ::= "[" comma_list? "]"
primary     ::= literal | identifier | symbol | list | "(" expression ")"
              | fork | lambda | binder | triage

fork        ::= "~(" expression "," expression ","? ")"
# bind either single param or two params, but only for forks
lambda      ::= "\(" identifier ("," identifier)? ","? ")" expression
# bind an expression to identifier and enter body expression
binder      ::= "=[" identifier "," expression ","? "]" expression
# match either leaf, fork, or fruit
triage      ::= "?(" expression "," expression "," expression ","? ")"
```

Clarifications, in arbitrary order:

`f()` is equivalent to `f(~)`.

Application associates to the left.

A block requires at least one trivia item immediately after `:` and immediately
before `;;`. In an empty block, the same trivia satisfies both requirements.

Before `:`, put trivia, except when the block starts the program or immediately
follows: a symbol, `(`, `[`, `,`, `)`, `]` or `}`.
After `;;`, put trivia, except when the block ends the program or immediately
precedes `)`, `]` or `,`.

Here, `-x` is a prefix expression, and `x - y` is an infix expression.
We use trivia to distinguish between the two.

Body of lambda and binder, as usual, extends as far to the right as possible.

Reserved sequences `~(, ~{, \(, =[ and ?(` take precedence over 
their constituent tokens, so `~(x, y)` is a fork, not an application of `~` to `(x, y)`.



TODO: lowering
