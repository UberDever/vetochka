"""Render fragments emitted by datatype.vf. Input files are trusted VF programs."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "20261213-175805"))
from vf import Abort, NIL, Store, inject, run


def generate(schema):
    store = Store()
    emitter = (HERE / "datatype.vf").read_text(encoding="utf-8")
    binding = run(inject(emitter, store))
    result = run(inject(schema, store, bindings={"datatype": binding}))

    fragments = []
    stack = [result]
    while stack:
        tag, parts = store.shape(stack.pop())
        if tag == b".fruit":
            ref, _ = store.inspect(parts[0], NIL)
            fragments.append(store[ref])
        elif tag == b".fork":
            left, right = parts
            if store.inspect(left, NIL)[0] == NIL and store.shape(right)[0] == b".fruit":
                name = store[store.inspect(right, NIL)[0]]
                if not re.fullmatch(rb"[A-Za-z][A-Za-z0-9_]*", name):
                    raise Abort("invalid C name")
                fragments.append(name)
            else:
                stack.extend((right, left))
    return b"".join(fragments)


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "tree.vf"
    sys.stdout.buffer.write(generate(path.read_text(encoding="utf-8")))
