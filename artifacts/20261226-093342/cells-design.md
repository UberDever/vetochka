# Cells and their allocator

> Historical snapshot. The [corrected design](../20261226-093639/cells-design.md) incorporates the 22 November removal of inline fruits.

Working design · 26 December 2026

**Current direction.** Keep one growable array of two-byte cells. Store variable-length fruit separately. Support both a physical scan of allocated cells and traversal from a root. Reuse freed space. The main open choice is whether the allocator ever hands out a single cell.

## 1. What occupies space

A **cell** is a two-byte slot. A **short ref** is a value that fits in one slot. A fork occupies two consecutive slots, even though a ref to that fork fits in one.

| Value or record | Representation | Additional storage |
|---|---|---|
| Leaf `~` | All-zero short ref | None |
| In-place fruit | Length and up to one byte inside the short ref | None |
| Fork | Ref to a headerless pair | Left ref, then right ref |
| `CLOSURE` | Ref to a headerless pair | Tree ref, then environment ref |
| Out-of-line fruit | Ref into the fruit store | ULEB128 byte count followed by the bytes |
| Known fruit | Offset into a retained registry | One shared copy of the payload |
| Indirection | Ref to a long ref | One four-byte word |

The collector follows both fields of a closure. The [v0 machine model](../../docs/spec/02_v0.md#L111-L145) describes environment entries and leaves their physical addresses to the implementation.

The [November layout](../../devlog/log.md#L406-L459) put variable-length fruit in the same buffer as the records. The [December decision](../../devlog/log.md#L746) moves those bytes out. The known-fruit registry already had its own addressing rule.

## 2. Reference encoding

The selected widths are two bytes for a short ref and four bytes for a long ref, fork or closure. The bit assignments below come from the **November proposal** at (19.11.26, 4). Its examples use little-endian words and byte offsets.

```text
Short ref    15                              3 2     0
             +--------------------------------+-------+
             |         13-bit payload         | kind  |
             +--------------------------------+-------+

Long ref     31                              3 2     0
             +--------------------------------+-------+
             |     29-bit signed displacement | kind  |
             +--------------------------------+-------+
```

| Kind | Short ref payload | Long ref target |
|---|---|---|
| `000` | Leaf, all bits zero | — |
| `001` | Fork offset | Fork |
| `010` | Out-of-line fruit location | Fruit in the original single-buffer layout |
| `011` | Long ref offset | Another long ref |
| `100` | Length in bits 3–5, data in the second byte | — |
| `101` | Byte offset from the registry start | — |
| `110` | Closure offset | Closure |
| `111` | Unassigned | — |

**Following a ref.** Start with the array base. A direct fork ref adds its unsigned offset to the current base. Its children retain that base. An indirect ref leads to a long ref whose signed displacement is measured from the long ref itself. Long refs can chain in either direction and must terminate. The final long ref to a fork supplies the base for its children.

All paths to a shared fork must agree on that base. A ref held outside its slot carries its base with it. Copying the same bits into a slot with a different base can change the target.

**What the split changes.** The November short offset covers 8 KiB. Counting two-byte cells instead would cover 16 KiB and change the encoding. Neither unit has been selected for the revised array. Kind `010` also needs a rule for reaching a separately growing fruit store, including distant payloads. A displacement between two independently movable buffers would become stale when either moves.

## 3. A fork in memory

For `~[~{61}, ~]`, place the fork at byte offset 32 with base zero. Under the November encoding, the root ref is `(32 << 3) | 1`.

```text
Location             Bytes      Meaning
root                 01 01      fork at byte offset 32
data[16]             0c 61      left child, one-byte fruit 61
data[17]             00 00      right child, leaf
```

The root tells the walker that slots 16 and 17 form a fork. A physical scan sees two words. It cannot infer that the pair is a fork or that slot 17 is allocated from those words alone. **Zero is a valid leaf.** Clearing a freed cell to zero cannot serve as the allocation test.

## 4. Operations the allocator must support

| Operation | Information it needs |
|---|---|
| Acquire | How many consecutive cells are required and which targets they must reach |
| Read or replace a slot | Its index and the base used to interpret its ref |
| Follow a ref | Its bits and base, with bounds and termination checks for indirection |
| Scan allocated cells | Which slots are in use, including unreachable ones |
| Traverse from a root | The root ref and base, then the kinds and fields encountered |
| Release | The allocation boundary and permission to reclaim it |

Replacing a parent slot redirects one edge. Editing the referenced fork changes what every parent of that fork sees. The runtime still needs a rule for writes after sharing. Releasing a slot also invalidates any saved index to that slot, even if the array stays in place.

An occupancy bitmap suffices for a scan of allocated **slots**. A scan that identifies **records** independently of roots also needs their boundaries and kinds. Following refs found by such a scan requires recovering their bases.

## 5. Recycling cells

The [bootstrap sketch](../../bootstrap/bootstrap.c#L97-L120) currently contains the following fields.

```c
typedef struct {
  u16* data;
  da_size_t free_slots;
  fruits_t fruits;
  size_t capacity;
} cells_t;
```

The user proposed recycling indices through `free_slots`. One implementation would keep a `next_unused` index. Allocation pops a recycled index when available, otherwise it takes fresh space at the end. Release pushes an index. A stack of individual indices can contain plenty of free cells without yielding a consecutive pair.

| Candidate | Cost and constraint |
|---|---|
| Stack of free indices | Simple push and pop. On a 64-bit host each stored `size_t` takes eight bytes. The stack can also retain unused capacity. |
| Free list inside freed pairs | A freed pair can hold a 32-bit next index. Requires pair allocations, a representable index range and an end marker. |
| Ordered list of free spans | Reuses the older allocator’s split and merge strategy. Supports mixed allocation sizes at the cost of searching for a suitable span. |

These are options for finding space. For physical iteration, a separate occupancy bit per cell costs 6.25% of cell storage. If allocations are always aligned pairs, one bit per pair costs 3.125%. Neither figure includes kind or base metadata.

The bootstrap currently creates and destroys the container. Allocation, traversal and recycling are still open. If `capacity` counts cells, the current `calloc(1, capacity)` reserves half the required bytes. It would need `calloc(capacity, sizeof *(*self)->data)` and a failure check.

## 6. What to carry forward

The [older cells implementation](../../old/public/cells/cells.c) returns indices, considers child locations when placing a parent and merges adjacent free spans. Its [tree builder](../../old/public/bytecode/tree.c#L84-L139) tracks allocations for rollback. Its [debug view](../../old/public/cells/debug.c#L100-L145) combines occupancy with node headers. The new headerless records remove that source of boundary information.

Placement matters. In the [native experiment](../20261119-142158/results.md), grouping 6,291,456 forks took 24 MiB with two-byte refs and no long-ref hops. Interleaving 16-fork fragments took 25.5 MiB and two hops per 32 visits. The experiment measured traversal with predetermined placement. It leaves the cost of finding and reusing nearby free space unmeasured.

## 7. Decisions still needed

1. **Allocation unit.** Does any caller need a standalone slot, for example to hold a root? Forks, closures and long refs all fit pairs.
2. **Physical iteration.** Is a slot index and its raw word enough, or must the iterator return a typed record with a usable base?
3. **Addressing.** What units do offsets use, and how does an out-of-line fruit ref reach its payload after either store grows?
4. **Lifetime.** Which slots can be changed after publication, and who establishes that an allocation can be reused?

The [allocator dialogue](../20261226-091402/cells-allocator.md) and [devlog entries (26.12.26, 0–2)](../../devlog/log.md#L744) record the starting requirements and proposal.
