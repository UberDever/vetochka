"""Feed the VF emitter a schema, concatenate its fragments, then run a C client."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from generate import Abort, generate


class DatatypeTests(unittest.TestCase):
    def check_client(self, schema, client):
        with tempfile.TemporaryDirectory() as work:
            Path(work, "tree.h").write_bytes(generate(schema))
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-pedantic-errors", "-I", work, HERE / client,
                            "-o", "check"], cwd=work, check=True)
            subprocess.run(["./check"], cwd=work, check=True, timeout=5)

    def test_november_tree(self):
        source = (HERE / "tree.vf").read_text(encoding="utf-8")
        self.assertEqual(generate(source), (HERE.parent / "generated/tree.h").read_bytes())
        self.check_client(source, "client.c")

    def test_distinct_arity_count_and_field_order(self):
        self.check_client("datatype[Pair[x(.i64), y(.i64)], Link[node(~)], Both[n(.i64), x(~), y(~)]]", "alternate.c")

    def test_spelling_cannot_introduce_c(self):
        data = "datatype[Leaf[value({ignored\n#error oops\n})]]"
        self.assertEqual(generate(data), generate("datatype[Leaf[value(.i64)]]"))

    def test_bad_c_token(self):
        with self.assertRaisesRegex(Abort, "invalid C name"):
            generate("datatype[User-Tag[value(.i64)]]")

    def test_empty_and_malformed_schemas(self):
        for source in ("datatype[]", "datatype[Box[]]", "datatype[Box[v([.unknown])]]"):
            with self.subTest(source=source), self.assertRaises(Abort):
                generate(source)


if __name__ == "__main__":
    unittest.main()
