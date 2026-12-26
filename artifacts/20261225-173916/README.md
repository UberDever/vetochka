# A fixed target in v0

[The nine constructors](target.vf) implement the same interface as the [vmeta library](../20261225-172908/target.vf) for compiled programs. They still use guest functions and guest lists. The target unwraps child code once when assembling a closure. Function applications in the program still check their callee. Stack projections assume a valid lexical address, guaranteed by compilation of closed terms.

[The driver](compare.py) supplies the direct target to the [previous benchmark](../20261225-172908/bench.py). The seed compiles the unchanged vmeta compiler to make G1. G1 compiles that same source to make G2, and so on through G4. Each generation uses the same fixed executable target. Only G0 runs the seed's own output for the six samples. No new intrinsics or optimizer were introduced.

## Counts

One step is one iteration of the experimental v0 machine's dispatch loop. Each row totals the same six programs. Parsing, source wrapping and compiler initialization are outside the two measured phases. All six full outputs matched at every generation. The original Python VM and the optional C++ counter agreed on every row of [results.csv](results.csv), including peak frames.

| Compiler | Compile six | Execute six |
|---|---:|---:|
| G0 seed | 69,052 | 7,402 |
| G1 with v0 target | 1,595,092 | 3,226 |
| G2 through G4 with v0 target | 566,704 | 3,226 |
| G2 through G4 with fixed vmeta target | 13,242,876 | 75,112 |

The last row comes from the [prior control](../20261225-172908/results.csv). The direct target uses 4.3% of the execution steps of that control and 56.4% fewer than G0. Compiling the six still costs 8.21 times G0 once stable. The compiler generating G1's output was compiled by G0. G2 is the first compiler itself built with the direct target. G2 and G3 each used 2,741,558 steps to compile and initialize their successor.

## Why execution beats the seed

[Paired probes](lookup.py) replace the last expression of otherwise identical programs with a variable or a literal of the same value. [The differences](lookup.csv) measure the extra steps for a variable read at depth d, where zero is the nearest binding.

| Implementation | Extra steps relative to returning the literal |
|---|---:|
| Seed | 22 + 26d |
| Fixed vmeta target | 58 + 210d |
| Direct v0 target | 8d |

The seed computes an offset at compile time and traverses it alongside the stack at runtime. The vmeta compiler already builds a projection from topOfStack and one deeper per skipped binding. The v0 implementation makes those projections cheap. Both approaches still take linear time in the depth.

[Counting the seed's actual variable reads](attribution.py) gives 98 reads spanning 106 skipped bindings. Applying the measured differences gives 98 × 22 + 106 × 18 = 4,064 steps of the 4,176 saved. The remaining 112 steps are outside this estimate. [Breakdown by program](attribution.csv).

## Reproduce

Run from this directory with Python 3.10+ and the two sibling experiment directories. The default uses the original v0 Python machine.

~~~sh
python3 -B compare.py > replay.csv
diff -u results.csv replay.csv
python3 -B lookup.py > probes.csv
diff -u lookup.csv probes.csv
python3 -B attribution.py > counts.csv
diff -u attribution.csv counts.csv
~~~

Optional cross-check with the faster counter from the bootstrap experiment.

~~~sh
g++ -std=c++17 -O3 ../20261225-172908/runner.cpp -o /tmp/vmeta-count
python3 -B compare.py --runner /tmp/vmeta-count > fast.csv
diff -u results.csv fast.csv
~~~
