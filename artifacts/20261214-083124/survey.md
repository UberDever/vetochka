# 2026 experiment review

The selection criterion was whether a previous example could distinguish
two observable behaviors on today's machine, or connect a claim in the
[project introduction](../../docs/spec/01_introduction.md) to a running
program. The [September picture](../20260903-120000/picture.md) is a set
of hypotheses under [the September follow-up](../../devlog/log.md#L251).
It supplies questions for the tests.

I checked the dated experiments in the [devlog](../../devlog/log.md), the
artifact directories and the 26 retained `.v0` and `.vf` files at b6c7b90.
The survey also covered examples embedded in notes, Python programs and the
branch-only material linked below. The ports keep the task and distinguishing
observations. They use current dot symbols, unary ANF calls, explicit binder
sequencing and issued identities. Older spellings, historical host stubs and
expected outcomes have no special status in this suite.

| Period and source | What carried forward |
|---|---|
| January–June [history](../20261124-192408/2026.md), [machine](../20260613-120000/minimal-machine.md), [scope and C integration](../20260529-103915/porosity.md) | Separate data from control, consume results in order, and keep reflection at build time. The interpreter, sequencing test and standalone C clients exercise these. Earlier opcode encodings and manual storage experiments concern a different machine. |
| July [layers](../20260711-120000/v0_layers.md), [basis](../20260717-120000/basis-experiment.md) and [lexical identities](../20260717-120000/lexical-reference-models.md) | Recognize function interfaces, keep lexical captures, reuse a closure in independent calls and derive recursion by self-application. See reflection, arithmetic and compiler tests. |
| August–September [binders](../20241225-140425/binders.md), [picture](../20260903-120000/picture.md#part-ii--illustrated-appliances-imagined) and [status](../20260924-120000/2026-09-24.md) | Of the fourteen sketches, the most transferable were generated variants, build-time execution, reflection tables, validation before publishing, code walkers and emitted C. Layout and ownership passes still need a richer target model. |
| October [tagging](../20260926-091318/tagging_scratchpad.py), [closed exec](../20260926-091318/exec.md), [discussion](../20260926-091318/2026-10-23-application-inspection-transcript.md) | Run guest applications, observe an unentered operand, discriminate a computed head, unwrap a tag, and deliberately select or discard divergence. The guest keeps its own syntax. The current VF driver uses the native application tree. |
| November 5 [goal and corrections](../20260529-103915/2026-11-05.md#corrections-to-the-synthetic-assessment), [Tree example](../20260529-103915/2026-11-05-datatype.md) | Actually execute the generator in VF. The port changes the surface declaration and uses shapes for field kinds. C type, constructors and fold come from that one input. Native integers and pointer traversal live in C. |
| November 12–22 [closure requirements](../20261112-132609/closure-requirements.md), [lowering](../20261119-171635/lambda-lowering.md), [force](../20261120-172943/force.vf), [case lambdas](../20261122-095953/case-lambdas/notes.md) | Explicit requests replace the old force loop's fruit comparison. Rebuild functions and supply clauses through data. The current machine also has its own [tests](../20261213-175805/test_cesk.py) for the basic cases. |
| November 23 [compiler](https://github.com/UberDever/vetochka/blob/2c3b972e72d1c28717118c45c3ecaaad13b7d3ce/artifacts/20261122-095953/case-lambdas/compile_v0.py) and [37-case catalogue](https://github.com/UberDever/vetochka/blob/2c3b972e72d1c28717118c45c3ecaaad13b7d3ce/artifacts/20261122-095953/solutions/cas-results.md) | Port both compiler examples and selected A–G interactions. C6 now preserves an earlier closure's hole. E2/E3 test both builder orders. F2/F3 distinguish a missing binding from an extracted header identifier. G tests recursion. H's host store operations have no counterpart in the current evaluator. |
| November 24–29 [syntax studies](../20261129-221209/vf-syntax-experiments.md) and [17 programs per language](https://github.com/UberDever/vetochka/tree/9e4891dd7d6e3d9170d8ab258a69c1158269465b/artifacts/20261124-214647/corpus/en) | Higher-order composition, size and first, module walking and a build pipeline can run now. The multilingual row test turns a parser example into execution. Query grouping, resource cleanup and actors would need further library or effect semantics. Translations and punctuation mutations count as parser evidence. |
| December [row model](https://github.com/UberDever/vetochka/blob/d18d3729abc59553bb4df172ae15be4f139b3700/artifacts/20261201-175000/RowClosures.lean), [relation evaluator](../20261204-135350/notes.md) and [CESK](../20261213-175805/cesk.py) | Compare rebuilding with applying the original. The Lean theorem rebuilds raw children. The VF copy carries their sites, so the two copy counterexamples concern the transfer of that theorem to this machine. |

The [November integer probe](../20261110-000003/probe.md), [cell layout](../20261119-140102/cells_layout.py),
[locality benchmark](../20261119-142158/results.md), build changes, migration
scripts and delimiter reports test storage, tools or syntax. Their numbers
cannot establish semantic coverage or speed for this evaluator. The C
clients here check observable behavior only.
