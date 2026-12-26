# VF lexer and parser

## Framing

What does the C parser hand to its caller? The answer determines who owns the source bytes, when cells are allocated and what remains available for diagnostics. A lightweight design pass is proposed.

## Constraints

- The working syntax is in `docs/spec/04_syntax.md`. It includes glued string application, two-child forks and nested blocks. The user confirmed greedy operators and that newlines within block comments do not end expressions.
- Infix chains carry no operator policy at parse time (30.08.26, 1). Postfix applications associate left (29.11.26, 8).
- Statement boundaries depend on expression completion in the innermost context (27.10.26, 1). Parsing runs no code (25.12.26, 31).

## Proposed split

1. Borrow the source byte span. Scan one token at a time with its kind, half-open byte range and leading trivia classified as absent, present or containing an uncontinued newline. Comments count as trivia. A newline inside a block comment or consumed by `...` contributes no break.
2. Use recursive descent with one pending token. The parser knows whether it needs an operand, a body or a delimiter. It checks adjacency and handles statement boundaries. Calls, lists and grouping suppress newline separators. A nested block enables them again.
3. Use loops for postfix chains, infix chains and lists. Keep an infix chain flat. Consume lambda and binder bodies as full expressions. Preserve the byte span of a failing token, including EOF.
4. Candidate output is an indexed syntax tree with source spans. The caller retains the source until lowering finishes. Direct cell construction is an alternative if the only consumer needs lowered terms.

## Evidence

The December reader in `artifacts/20261225-161819/syntax.py` produced two expressions for the left column and one for the right. The same closing token precedes the newline in each row.

| Complete | Still needs a body |
|---|---|
| `f[x]` then newline then `y` | `=[a, x]` then newline then `y` |
| `f(x)` then newline then `y` | `\(x)` then newline then `y` |

The old C lexer in `old/public/source/tokenize.c` decides from the previous token and a layout stack. Reuse the byte ranges and the indexed tree idea from `old/public/source/ast.c`. The current grammar also needs expression state.

## Open

Does any consumer need the source tree independently of lowering? The parser output and the proposed division of work remain open.

## Bootstrap scope

- [fact] The user limits the bootstrap reader to v0 syntax. The general VF design above is background.
- [evidence] Parsing the 25 December compiler and interpreter with their common prefix and the separate interface produced one top-level expression each. All 353 calls were unary. The examples also use lists, forks, symbols, fruits, leaves, identifiers, lambdas, binders and triage. The bundle driver embeds the guest source as raw bytes.
- [assumption] A single expression followed by EOF suffices. Newlines then count as trivia and token offsets preserve adjacency. The guest source consumed by term_parse is a separate input.
- [proposal] Use a streaming lexer and recursive descent. Consider emitting cells directly while retaining a stack of lexical declarations. Decide whether an intermediate tree has another consumer.

## Direct construction

- [decision] The user chose direct construction of cells during parsing, without an intermediate AST (26.12.26, 12).
- [proposal] Pass a destination slot and its base into the expression parser. For a fork, reserve the pair, parse each child into its slot and let the cells layer encode the parent ref. For a chain of calls, retain the previous result with its base while building the next application.
- [open] A fresh store per parse allows the caller to discard it on failure. Parsing into a shared store needs a way to undo partial allocations.
