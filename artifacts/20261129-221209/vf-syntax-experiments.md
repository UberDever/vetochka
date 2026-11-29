# Block delimiter and symbol experiments

The 24 November studies used throwaway parsers and 17 programs in each of English, Russian, and Chinese. The examples include localized identifiers and type names. The Chinese examples and delimiter candidates still need native-speaker review.

| Experiment | Result |
| --- | --- |
| Pipe blocks and word delimiters | All 357 renderings reproduced the corresponding pipe-form parse tree. For punctuation, 394 of 396 gluing mutations reported on the edited line. For each word design, 253 of 397 did. Word runs could merge into adjacent identifiers. |
| Delimiter vocabulary | The probes found collisions with English `end`, Russian `все`, and Chinese `开始` / `结束`. The narrower pairs `тут всё` and `始 终` passed the probes. The same layout produced identical runs of closer-only lines across designs. |
| Colon blocks and tilde symbols | All 51 programs and 3 probes parsed. The programs had the same tree shapes across languages after erasing names and literal values. In each language, 336 of 337 gluing mutations reported on the edited line. The remaining form, `;;,:`, was admitted by the adjacency rule. |
| Relaxed colon rules | Allowing a bare identifier to touch `:` let 9 of 147 old `else:` slips parse silently. Also allowing implicit closing at the end of the opener's line hid 12 of 21 missing closers before `~else`. |

The tilde-symbol prototype also accepted 42 of 108 missing-sigil mutations per language away from block openers, in positions where a bare identifier was valid. Moving `~else:` to the next line produced a separate statement. The colon figures are from rerunning the shared PR head, whose corpus added symbols before bare-name block openers after the initial report. The merged syntax chapter uses dot symbols and a single application chain.

## Retained files

- [Pipe branching example](../20261124-123200/corpus/en/02-branching.vf)
- Colon branching examples in [English](../20261124-214647/corpus/en/02-branching.vf), [Russian](../20261124-214647/corpus/ru/02-branching.vf), and [Chinese](../20261124-214647/corpus/zh/02-branching.vf)
- [Case-lambda example](../20261124-214647/corpus/en/05-core-rows.vf)
- [Colon parser](../20261124-214647/vfs.py) and [its checks](../20261124-214647/test_vfs.py). From the repository root, run `python3 -I artifacts/20261124-214647/test_vfs.py`.

The shared head of PRs #10 and #13 retains the full reports, inputs, scripts, and generated results. [Pipe study](https://github.com/UberDever/vetochka/tree/9e4891dd7d6e3d9170d8ab258a69c1158269465b/artifacts/20261124-123200) · [Colon study](https://github.com/UberDever/vetochka/tree/9e4891dd7d6e3d9170d8ab258a69c1158269465b/artifacts/20261124-214647) · [Merged syntax chapter](https://github.com/UberDever/vetochka/blob/4d83194e6886d284d016225b76f6aa652e49c3b2/docs/spec/04_syntax.md)
