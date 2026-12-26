# Cells

One growable array of **two-byte slots**. All fruit bytes live separately. No inline fruit.

| Low bits | Short ref | Storage |
|---|---|---|
| `000` | Leaf `~` | Zero word |
| `001` | Fork | Left ref, right ref |
| `010` | Unknown fruit | ULEB128 length, then bytes |
| `011` | Indirect | Four-byte long ref |
| `101` | Known fruit | Byte offset into the registry |
| `110` | Closure | Tree ref, environment ref |

Forks and closures occupy two consecutive slots without headers. The [November layout](../../devlog/log.md#L522) leaves `100` and `111` unassigned.

**Following.** Carry the base with each short ref. Only `011` continues a long-ref chain. A terminal long ref to a fork supplies its children’s base.

**Allocation proposal.** Reuse freed indices before growing. If every allocation takes two slots, a freed pair can store the next free index.

**Iteration.** Scan every allocated slot, including unreachable ones, or walk from a root. Track occupancy separately because zero is a leaf.

**Open.** Single-slot allocations, unknown-fruit addressing and writes to shared records.
