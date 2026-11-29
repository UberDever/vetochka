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
[1234, {text}, stuff1234, empty?, x-y']

# some applications
(f + g)(x)                  # an application of a grouped expression
f[x, y,]                    # list application
f.bytes                     # symbol application
(~)[x]                      # list application to a leaf, since ~[x] is a stem
~[~[.name, x], : y ;;,]      # forks can contain anything
# TODO: remove string application, since we have symbols now

# on operators
x :: y                      # an infix form
::x                         # a prefix form
x#|left|#+#|right|#y        # infix operators require whitespace, comments suffice too
-123                        # this is a prefix application, not an integer literal with a sign
x + -y                      # an infix operator followed by a prefix expression
# TODO: forbid dot as an operator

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
query .select(x, y) .where: x > 10 ;;

### v0 syntax sugar constructions
### these bear actual runtime semantics
### so these have special syntactic properties

# lambdas, a named substitution and triage mechanism
\[x, y] x
\[x] \[y] x  # same from the point of execution, but previous is more performant
# a triage
\[whole-node, ~[lhs, rhs]]
    ?[.*, .leaf] ~    # here we match second arg to be a leaf
    ?[.*, .fork] ~    # here we match it to be a fork and bind lhs and rhs
    ?[.*, .fruit] ~   # here we match it to be a fruit and match only lhs
    ?[.*, .*] ~       # in this branch we match whole nodes
(\[x] x)(.data)       # apply as usual

# bindings, the main forcing mechanism
=[a = 12, b = f()] use(a, b)
=[x = f32({1.2}), y = x + f32({1.5})]
    =[z = x ** y] plot(0.to(100), x, y, z)

# TODO: if we live up to that we can introduce annotations @[foo] x later

# some syntax niceties
expr .at-toplevel   # usually don't need a semicolon, see ASI
f:                  # colon could be both glued and standalonw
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
t_hws ::= 09 | 0B | 0C | 20
t_nl  ::= 0A | 0D 0A | 0D

line_comment       ::= "#" <until newline or eof>
block_comment      ::= "#|" <nestable contents> "|#"
line_continue      ::= "..." t_hws* line_comment? t_nl

trivia_no_nl ::= t_hws | block_comment
trivia       ::= trivia_no_nl | t_nl | line_comment | line_continue
```

## Tokens

```ebnf
leaf            ::= "~"
utf8bytes       ::= "{" balanced_utf8_bytes "}"
hex_digit       ::= [0-9a-fA-F]
hex_byte        ::= hex_digit hex_digit
bytearray       ::= "~{" (t_hws | t_nl)* (hex_byte (t_hws | t_nl)*)* "}"
integer         ::= [1-9][0-9]* | "0"
(* Floating-point syntax: task 20261020-103514. *)
literal         ::= utf8bytes
                | bytearray
                | integer
                | leaf

identifier ::= identifier_start identifier_continue*
TODO: sane utf8 identifiers
identifier_start ::= [a-zA-Z_$]
identifier_continue ::= [a-zA-Z0-9_$]
  | "?" | "'" | "+" | "-" | "*" | "/" | "%" | "<" | ">"
  | "!" | "&"

operator_run ::= operator_char+
operator_char ::= "=" | "+" | "-" | "*" | "/" | "%" | "<" | ">"
                | "!" | "&" | "|" | ":" | "^"
```

We exclude a lone `:`:
it is punctuation, not an operator, and operators may contain `:` (e.g. `::`).

Identifiers and operator runs consume the longest matching sequence of characters.
Thus, `x-y` is one identifier, and `!!x` starts with one operator run, `!!`.

`balanced_utf8_bytes` permits balanced braces without escape syntax. The exact
scanner algorithm is an implementation detail.

`~{...}` contains hexadecimal byte pairs in source order. Letters could be
of any case and separated by arbitrary amount of whitespace.

## Automatic semicolon insertion

At source level and inside `: ... ;;` blocks, a newline inserts `;` when the current expression is complete. When the expression still needs syntax, the newline is trivia. Inside parentheses and brackets, newlines are trivia. An example could be a `v0` expression,
like binder or triage.
Basically, the innermost enclosing construct determines which rule applies.

`...` keeps the following newline as whitespace. Use it to continue a complete
expression onto the next line. Otherwise, the newline ends that expression even
if the next line could extend it.

## Grammar

The `NO_WS` marker requires tokens to touch, with no trivia (generally a whitespace) between them.
Conversely, `WS` requires at least one trivia item.

```ebnf
source ::= block_list? eof
block_list ::= expression (";" expression)* ";"?
comma_list ::= expression ("," expression)* ","?

expression ::= block | infix

block ::= ":" block_list? ";;"

infix   ::= prefix (WS operator_run WS prefix)*
prefix  ::= (operator_run NO_WS)* postfix
postfix ::= primary ((NO_WS postfix_glued) | postfix_free)*

postfix_glued ::= 
            "(" comma_list? ")"
            | "[" comma_list? "]"
postfix_free ::=
            symbol
            | block

primary ::= literal
        |   symbol
        |   identifier
        |   fork
        |   lambda
        |   binder
        |   "[" comma_list? "]"
        |   "(" expression ")"

symbol ::= "." NO_WS (identifier | operator_run)

fork ::= "~" NO_WS "[" expression ( "," expression )? ","? "]"

lambda ::= "\" NO_WS "["
             (identifier | "~[" identifier "," identifier "]")
             ("," (identifier | "~[" identifier "," identifier "]"))* ","?
           "]"
           (expression | ("?" NO_WS "[" symbol ("," symbol)* ","? "]" expression)+)

binder ::= "=" NO_WS "["
             (identifier "=" expression ("," identifier "=" expression)* ","?)?
           "]" expression

```

Clarifications, in arbitrary order:

`f()` is equivalent to `f(~)`.

Here, `-x` is a prefix expression, and `x - y` is an infix expression.
We use trivia to distinguish between the two.

Body of the lambda, as usual, extends as far to the right as possible.

Glued forms always precede non-glued ones, so `~[x, y]` is a fork, not an application
of `~` to `[x, y]`.

TODO: block formatting rules

TODO: lowering
