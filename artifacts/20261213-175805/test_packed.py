"""Run CESK on one packed two-byte-ref window from the November layout."""
import struct
import unittest

from cells import CALLABLE, CLOSURE, INDIRECT, KIND_BITS, NIL, Fork, kind
from cesk import run
from packed import PackedStore
from vf import display, inject


class PackedCells(unittest.TestCase):
    def test_partial_survives_direct_and_indirect_refs(self):
        s = PackedStore()
        state = inject(r"=[a = .outer, f = \[x,y] ~[a,~[x,y]]] f(.one)", s)
        partial = run(state)
        self.assertEqual(kind(partial), CALLABLE)
        self.assertEqual(s.shape(partial)[0], b".fork")
        tree, env = s[partial].value, s[partial].env
        closed = s.close(tree, env)
        self.assertEqual(kind(closed), CLOSURE)
        self.assertNotEqual(env, NIL)
        pair = s.put(Fork(closed, partial))
        self.assertEqual(s[pair], Fork(closed, partial))
        for ref in (closed, partial):
            # Identical four-byte records. The incoming ref tells them apart.
            offset = ref >> KIND_BITS
            self.assertEqual(s.heap.read(offset, 4), struct.pack("<HH", tree, env))
            self.assertEqual(s.read_ref(offset, 0), tree)
            self.assertEqual(s.read_ref(offset + 2, 0), env)

        # A foreign window jumps backwards to this window's terminal
        # long ref. Its address supplies the base of both child refs.
        other = s.heap.ref_range
        s.heap.data.extend(bytes(other + 6 - len(s.heap.data)))
        for ref in (closed, partial):
            s.heap.data[:4] = s.heap.long_ref(kind(ref), ref >> KIND_BITS, 0)
            s.heap.data[other:other + 2] = s.heap.ref(INDIRECT, other + 2, other)
            s.heap.data[other + 2:other + 6] = s.heap.long_ref(INDIRECT, 0, other + 2)
            recovered = s.read_ref(other, other)
            self.assertEqual(recovered, ref)
        for arg in (".two", ".three"):
            call = inject(f"p({arg})", s, bindings={"p": recovered})
            self.assertEqual(display(s, run(call)), f"~[.outer, ~[.one, {arg}]]")

    def test_window_overflow_preserves_existing_cells(self):
        s = PackedStore()
        value = s.put(b".ok")
        with self.assertRaises(OverflowError):
            s.put(bytes(s.heap.ref_range))
        self.assertEqual(s[value], b".ok")

    def test_cyclic_long_ref_is_rejected(self):
        s = PackedStore()
        s.heap.data.extend(s.heap.ref(INDIRECT, 0, 0))
        s.heap.data[:4] = s.heap.long_ref(INDIRECT, 0, 0)
        with self.assertRaisesRegex(ValueError, "cycle"):
            s.read_ref(4, 0)


if __name__ == "__main__":
    unittest.main()
