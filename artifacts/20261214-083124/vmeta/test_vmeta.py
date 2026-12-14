"""Load VF passes as separate parse units in one CESK store."""
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "20261213-175805"))
from cesk import Abort, NIL, Store, run
from vf import display, inject


def execute(program):
    store = Store()
    imports = {}
    for name in ("module", "accessor"):
        source = (HERE / (name + ".vf")).read_text(encoding="utf-8")
        imports[name] = run(inject(source, store))
    return store, run(inject(program, store, bindings=imports))


class VmetaTests(unittest.TestCase):
    def check_term(self, program, expected):
        store, result = execute(program)
        self.assertEqual(display(store, result), display(store, inject(expected, store).c))

    def test_nested_access_and_generated_getter(self):
        self.check_term((HERE / "example.vf").read_text(encoding="utf-8"),
                        "[[{greet}], ~[.before,.student], ~[.before,.teacher]]")

    def test_public_names_follow_source_order(self):
        self.check_term("""=[x = unique({x}), y = unique({y}), z = unique({z}),
                             m = module[member[.public,y](.two), member[~,z](bad(~)),
                                        member[.public,x](.one)]] m[]""", "[{y},{x}]")
        self.check_term("=[m = module[]] m[]", "[]")

    def test_preflight_rejects_nonadjacent_duplicate_before_use(self):
        self.check_term("""=[x = unique({x}), y = unique({y})]
                             module[member[.public,x](.one), member[.public,y](bad(~)),
                                    member[.public,x](.two)]""", "[.duplicate,{x}]")

    def test_identity_survives_reconstruction(self):
        self.check_term(r"""=[x = unique({x}), copy = \[~[tag,fields]] ~[tag,fields],
                              y = copy(x)]
                              module[member[.public,x](.one),member[.public,y](.two)]""",
                        "[.duplicate,{x}]")

    def test_spelling_is_not_a_selector(self):
        self.check_term("""=[x = unique({x}), y = unique({x}), z = unique({x}),
                             m = module[member[.public,x](.one),member[.public,y](.two)],
                             a = m[x], b = m[y], c = m[z], d = m[.x]]
                             [a,b,c,d]""",
                        "[.one,.two,[.missing,{x}],[.selector,.x]]")

    def test_hidden_and_missing_members(self):
        self.check_term("""=[x = unique({x}), k = unique({k}),
                             m = module[member[~,x](bad(~))],
                             root = module[member[.public,k](m)]] root[k,x]""",
                        "[.missing,{x}]")

    def test_getter_reusable_across_different_modules(self):
        self.check_term("""=[key = unique({self}), get = accessor[key],
                             a = module[member[.public,key](.a)],
                             b = module[member[.public,key](.b)],
                             x = get(a), y = get(b)] ~[x,y]""", "~[.a,.b]")

    def test_application_body_survives_selection_as_data(self):
        store, result = execute("""=[k = unique({unsafe}),
                                     m = module[member[.public,k](bad(.payload))]] m[k]""")
        call, site = store.inspect(result, NIL)
        _, arg = store.application(call, site)
        self.assertEqual(display(store, arg, site), ".payload")

    def test_direct_chained_execution_is_outside_anf(self):
        with self.assertRaisesRegex(Abort, "expected ANF fields"):
            execute(r"""=[k = unique({k}), m = module[member[.public,k](\[x] x)]]
                         m[k](.payload)""")


if __name__ == "__main__":
    unittest.main()
