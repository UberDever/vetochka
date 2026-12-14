# A VF compiler for binary decisions

[The September picture, §§14–15 and II.13](../../20260903-120000/picture.md)
calls for ordinary C and a build-time driver. [The November datatype exercise](../../20260529-103915/2026-11-05-datatype.md#a-concrete-c-target)
compiled a hand-derived C target. Its closing correction asks to run the generator
itself. Here the [CESK evaluator](../../20261213-175805/cesk.py) executes
[emit.vf](emit.vf) to produce the entire body of a callable C function.

## Try it

From this directory, compile a prefix decoder. The generated source contains
nested branches and static strings. The separate [probe](probe.c) links through
[choose.h](choose.h) and prints one hex result per path.

```sh
out=$(mktemp -d)
python3 -B emit.py '~[{go}, ~[~, {stop}]]' > "$out/choose.c"
cat "$out/choose.c"
cc -std=c11 -I. "$out/choose.c" probe.c -o "$out/probe"
"$out/probe" 0 10 11 1
```

```text
676f
-
73746f70
-
```

Each fork consumes one byte, 0 for left or 1 for right. A missing or
invalid decision, or reaching a leaf, returns a null pointer and size zero.
A fruit returns its bytes and size, ignoring any remaining path. An empty
fruit is a hit with size zero. Its pointer is non-null and has static lifetime.

## Division of work

- `compile_term(source)` parses one VF term as data. The CLI takes it from an
  argument or stdin. `emit_c(store, closed_ref)` also accepts an earlier
  computation's result with its bindings intact.
- VF triages the input, recursively compiles both children using a shared
  partial application, and emits the signature, tests, indentation, and
  returns. The new decision language gives a meaning to each of the three
  shapes. An application inside the input is traversed as a tree.
- [emit.py](emit.py) concatenates output fragments and quotes `~[~, bytes]`
  as C literals. All input bytes travel through this quoting operation.
  The C consumer needs only the header and an ordinary C11 compiler.

Run `python3 -B -m unittest -v test_to_c.py`. The tests compile and run
the output against a separate path walker. They cover 121 paths through an
asymmetric tree, every byte value, empty and missing results, a captured
value under shadowing, and an inert application of an unknown intrinsic.

Scope is finite, triage-readable trees within the evaluator's step limit
and the C compiler's nesting and literal limits. Compiling a tree that
exposes private identifier bytes can yield different literals between runs.
The output implements path selection. Compiling the execution semantics
of arbitrary VF procedures and checking the November datatype contracts
remain separate problems.
