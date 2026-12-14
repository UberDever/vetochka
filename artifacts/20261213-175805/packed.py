"""Small CESK exercise using the November layout, with one allocation window.

Records start after the terminal long ref at offset zero. External refs can
reach that window through indirect hops. Fruit uses the out-of-line encoding.
"""
from pathlib import Path
import struct
import sys

from cells import (CALLABLE, CLOSURE, FORK, FRUIT, INDIRECT, KIND_BITS, NIL,
                   Abort, Callable, Closure, Fork, kind)
from cesk import Store

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "20261119-140102"))
try:
    from cells_layout import Buffer, uleb128
finally:
    sys.path.pop(0)


class PackedStore(Store):
    def __init__(self):
        super().__init__()
        self.heap = Buffer(2, bytearray(4))
        self.end = 4
        self.cells = {NIL}  # valid record starts, payloads live in the buffer

    def put(self, cell):
        if cell is None:
            return NIL
        if cell in self.refs:
            return self.refs[cell]
        if isinstance(cell, bytes):
            tag, data = FRUIT, uleb128(len(cell)) + cell
        elif isinstance(cell, Fork):
            tag, data = FORK, struct.pack("<HH", cell.left, cell.right)
        else:
            tag = CALLABLE if isinstance(cell, Callable) else CLOSURE
            data = struct.pack("<HH", cell.value, cell.env)
        offset = self.end
        end = offset + len(data)
        if end > self.heap.ref_range:
            raise OverflowError("packed CESK exercise exceeded one window")
        self.heap.data[offset:end] = data
        self.end = end
        ref = (offset << KIND_BITS) | tag
        self.refs[cell] = ref
        self.cells.add(ref)
        return ref

    def read_ref(self, slot, base):
        word = int.from_bytes(self.heap.read(slot, 2), "little")
        if word == NIL:
            return NIL
        target = base + (word >> KIND_BITS)
        seen = set()
        while kind(word) == INDIRECT:
            if target in seen:
                raise ValueError("cycle in long refs")
            seen.add(target)
            base = target
            word = int.from_bytes(self.heap.read(base, 4), "little", signed=True)
            target = base + (word >> KIND_BITS)
        ref = (target << KIND_BITS) | kind(word)
        if ref == NIL or ref not in self.cells or (base and kind(word) != FRUIT):
            raise Abort("invalid target or record base")
        return ref

    def __getitem__(self, ref):
        if ref == NIL:
            return None
        if ref not in self.cells:
            raise Abort(f"invalid packed reference {ref}")
        offset = ref >> KIND_BITS
        if kind(ref) == FRUIT:
            return self.heap.fruit(offset)
        record = {FORK: Fork, CLOSURE: Closure, CALLABLE: Callable}[kind(ref)]
        return record(self.read_ref(offset, 0), self.read_ref(offset + 2, 0))
