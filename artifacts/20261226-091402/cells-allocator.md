# Cells allocator dialogue

## Framing

Which operations should the allocator expose for acquiring, editing, iterating and following two-byte slots in one large array? Which of these operations need allocation boundaries or reference bases? The caller contract affects every tree builder. The free-space policy can change behind it. A lightweight first pass is proposed.

## Model and assumptions

- [preference] The user wants one large array and reuse of the good parts of the old cells implementation.
- [fact] The two-byte choice at (19.11.26, 10) applies to short refs. The sketch at (19.11.26, 4) also stores four-byte records and variable-length fruit. A copied short ref needs its base.
- [fact] At (26.12.26, 1) the user chose a uniform two-byte array with separate variable-length fruit storage and both physical iteration and traversal from roots.
- [fact] The same four bytes can be a pair of short refs in a fork or a closure. A physical walk needs more information than occupied bytes to distinguish them. A root walk has incoming kinds but misses unreachable allocations.

## Reuse evidence

Inspected the working tree under `old/public/`. Its cells sources match `36e99e4:public/cells/`.

- `cells/cells.c` returns byte indices, considers child placement in `cells_alloc_chunk_with_refs`, and coalesces adjacent free spans in `cells_node_free`. The old free-list decision is (09.02.26, 1).
- `bytecode/tree.c` computes displacements again after allocation, writes the parts individually and unwinds allocations on failure. Preserve rollback and consider moving the arithmetic inside cells.
- `cells/node.c` separates dereference and child access. The old index alone loses the new base. The C experiment at `../20261119-142158/cells_locality.c` carries both in its roots.
- `cells/debug.c` uses occupancy together with decodable headers to find boundaries. In `cells/impl.h` each bitmap word uses eight of its 64 bits, costing eight bytes per eight heap bytes before rounding. Neither occupancy alone nor a two-byte stride identifies allocations in the packed sketch.

## Open questions

Can callers allocate a single slot independently, or do they always allocate pairs? The answer affects how physical iteration recovers boundaries. The separate fruit store needs an addressing rule. Shared writes remain open.
