# Inspecting a captured variable

After applying the outer lambda to .a, the inner lambda still awaits y.

~~~vf
=[make, \(x) \(y) [x, y]]
=[f, make(.a)]
~~~

Inspecting the body now gives [.a, y]. Calling f(.b) gives [.a, .b]. The [regression tests](../20261225-161819/test_inspection.py) use triage to read the fourth field of the lambda. They also cover shadowing, separate calls, nested scopes, extracted functions and pending applications.

At execution, x normally occupies slot 1 behind y. During inspection, no call supplied y, so x occupies slot 0. The Python prototype now checks the precomputed slot first and searches by declaration identity only on a mismatch. The C++ counter stores linked environments and checks each entry's declaration while walking the chain. An occurrence without a supplied value remains an identifier tree. Both machines return an existing value with its own environment intact.

The corrected runs match the saved records byte for byte. All six expected program results passed at G0 through G4 in all three configurations.

- [Direct v0 target](direct.csv) covers the Python VM and the C++ counter. Both matched all 85 records from the [prior run](../20261225-173916/results.csv).
- [Fixed and rebuilt vmeta targets](bootstrap.csv) cover the updated counter. All 170 records match the [prior run](../20261225-172908/results.csv).

The counts are dispatch steps and peak continuation frames. An environment lookup happens inside a dispatch step. Matching counts do not imply equal elapsed time. The bootstrap suite uses intact functions and ordinary lists. Its outputs alone would miss this bug.

## Reproduce from this directory

~~~sh
(cd ../20261225-161819 && python3 -B -m unittest -q)
(cd ../20261225-172908 && python3 -B -m unittest -q)
g++ -std=c++17 -O3 ../20261225-172908/runner.cpp -o /tmp/v0-inspection
python3 -B ../20261225-173916/compare.py > reference.csv
python3 -B ../20261225-173916/compare.py --runner /tmp/v0-inspection > accelerated.csv
python3 -B ../20261225-172908/bench.py --runner /tmp/v0-inspection --generations 4 > replay.csv
diff -u ../20261225-173916/results.csv reference.csv
diff -u reference.csv accelerated.csv
diff -u ../20261225-172908/results.csv replay.csv
~~~
