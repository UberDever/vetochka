# Bootstrapping the VF guest

The [compiler](compiler.vf) and [code constructors](target.vf) are ordinary vmeta programs. The [seed](../20261225-161819/compile.vf) is written in v0. All three produce executable closures. Across six programs, rebuilding both vmeta modules multiplied execution cost by roughly 8.9 each generation after G1. Keeping the original executable constructors made execution costs identical from G1 through G4.

## What ran

G0 is the seed. It compiles both modules. Running those closures and supplying the library arguments gives G1. G1 compiles the same modules to make G2, and so on. Every generation also compiles and runs the same six programs. The driver checks the entire result of each. The two runs differ in one choice.

- **Rebuild** compiles both modules at every transition.
- **Fixed** compiles the compiler at every transition and keeps the executable target library produced by G0. This is a control with a persistent seed dependency.

Each compiler resolves names before execution. For instance, a variable one scope out compiles to a projection equivalent to this vmeta expression.

~~~vf
fn[stack, match[stack, [], x, xs, topOfStack(xs)]]
~~~

In the rebuild run, the current compiler emits code for this projection by compiling the implementation of the projection itself. Each layer performs the previous layer's function calls, list matching and stack accesses. With a fixed target, the same executable constructor assembles the projection each time. This explains why execution stabilizes one generation before compilation. The compiler producing G1's programs was built by G0. The compiler producing G2's programs was itself built with the fixed target.

## Measurements

One step is one iteration of the [reference v0 machine](../20261225-161819/v0.py) dispatch loop, including the usual invocation driver. These counts measure work on this machine. They do not measure elapsed time or establish asymptotic complexity in program size.

Each row uses the compiler in that generation. The first column of figures sums the cost of compiling and starting the next compiler, including supplying its arguments and rebuilding the target when applicable. The remaining columns sum six compilations and six executions separately. G4 was exercised on all programs. G5 was not built.

| Rebuild | Build next compiler | Compile six | Execute six | Execution vs previous |
|---|---:|---:|---:|---:|
| G0 | 251,948 | 69,052 | 7,402 | — |
| G1 | 8,889,118 | 1,596,164 | 75,112 | 10.15× |
| G2 | 73,908,448 | 13,288,508 | 669,006 | 8.91× |
| G3 | 656,996,352 | 118,104,248 | 5,968,484 | 8.92× |
| G4 | — | 1,053,219,914 | 53,246,516 | 8.92× |

| Fixed | Build next compiler | Compile six | Execute six |
|---|---:|---:|---:|
| G0 | 251,948 | 69,052 | 7,402 |
| G1 | 7,685,132 | 1,596,164 | 75,112 |
| G2 | 63,423,534 | 13,242,876 | 75,112 |
| G3 | 63,423,534 | 13,242,876 | 75,112 |
| G4 | — | 13,242,876 | 75,112 |

[Raw records](results.csv) include peak pending binder frames. G0 compilation rows marked **common** are shared by both runs. For [map](../20261225-161819/examples/map.vf), rebuilt execution takes 2,321 / 22,713 / 202,541 / 1,807,039 / 16,121,301 steps, with 40 / 84 / 170 / 340 / 678 peak frames. Fixed execution stays at 22,713 steps and 84 frames after G0. The other cases are an atom, identity, shadowing, [functions extracted from lists](../20261225-161819/examples/closures.vf) and a [generated accessor](../20261225-161819/examples/accessor.vf).

## Boundary

The [driver](bench.py) moves the seed's term_parse call outside the counted region. It parses each source once. The [v0 interface](interface.vf) wraps every raw fork as a guest cons, retaining the VF tree including metadata. Neither parsing nor this one-time conversion is counted. The same interface supplies fruit recognition, byte equality and termination as guest functions. The compiler handles the guest syntax, lexical resolution and code generation. It uses no new v0 intrinsics.

The experiment covers the untyped guest core on valid programs with ordinary identifiers, functions, let, rec, match, applications, lists, forks and literals. The separate macro expansion and hygiene experiment is outside the bootstrap. Malformed input diagnostics can differ from G0. This is an in-memory bootstrap with an external VF reader and v0 machine. The fixed version retains about 10.15× seed execution cost over this suite. There is no optimizer here.

## Reproduce

Run from this directory with Python 3.10+ and the sibling seed directory. The reference path uses the seed's unmodified Python VM. The second command performs an actual self-compilation and tests its output.

~~~sh
python3 -B -m unittest -v
python3 -B bench.py --mode rebuild --generations 2 --cases identity map
~~~

For the full run, compile the optional faster v0 counter with a C++17 compiler.

~~~sh
g++ -std=c++17 -O3 -Wall -Wextra runner.cpp -o /tmp/vmeta-count
python3 -B bench.py --runner /tmp/vmeta-count --generations 4 > reproduced.csv
diff -u results.csv reproduced.csv
~~~

[fast.py](fast.py) transfers the closed seed snapshot to [runner.cpp](runner.cpp). The counter implements the v0 instructions used after parsing and preserves the dispatch count. The snapshot includes public forks and declaration identities for structural reads. Rebuild the counter when updating the snapshot format. It handles only the intrinsics needed after parsing. Use it with this trusted benchmark. The original Python machine independently matched all six cases through G1 and the identity and map cases through G2, including steps and peak frames. Deeper measurements use the counter.
